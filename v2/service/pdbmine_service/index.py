"""Build the query index for a release, and open it.

Every chain of every model is written out as one run of residues, back to back, in one long
sequence. A GAP (one position) marks residues missing from the structure, as in v1, and an END
closes each run, so a fragment can never cross a gap or a chain end. Each per-residue value is a
plain array over those positions, memory-mapped by the service: the operating system keeps the
parts in use in its file cache and can take the memory back.

`sa` holds every residue position sorted by the sequence that starts there, so all occurrences of
a fragment, of any length, sit side by side and are found by binary search.

Residues whose alternate conformation is not the first one are few (about 0.5%); they live in a
separate small table (`alt_*`) keyed by position.
"""
import json
import logging
import os
import shutil

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

log = logging.getLogger("pdbmine.service")

INDEX_VERSION = 1
END, GAP = 0, 1
LETTER0 = 2                      # 'A' -> 2 ... 'Z' -> 27
KEY_LEN = 12                     # residues packed into one 60-bit sort key
NULL16 = -32768
UNULL16 = 65535
SS_CODES = "\0-HBEGITSP"         # index 0 = no value
FLAG_MODIFIED, FLAG_ALT, FLAG_MICROHET = 1, 2, 4
CLUSTER_LEVELS = (30, 50, 70, 90, 95, 100)

# name -> (dtype, scale, null). Angles in hundredths of a degree, accessibility in tenths of A^2.
RESIDUE_ARRAYS = {
    "phi": (np.int16, 100, NULL16), "psi": (np.int16, 100, NULL16), "omega": (np.int16, 100, NULL16),
    "chi1": (np.int16, 100, NULL16), "chi2": (np.int16, 100, NULL16),
    "chi3": (np.int16, 100, NULL16), "chi4": (np.int16, 100, NULL16),
    "acc": (np.uint16, 10, UNULL16), "occupancy": (np.uint16, 10000, UNULL16),
    "bfactor": (np.float32, 1, np.nan),
}
READ = ["pdb_id", "model", "label_asym_id", "label_seq", "altloc", "n_conformers", "is_first_conformer",
        "is_major_conformer", "conformer_occupancy", "microheterogeneity", "auth_seq_id", "ins_code", "resname",
        "aa", "is_modified", "ss", *RESIDUE_ARRAYS]


def encode(seq):
    """One-letter sequence -> residue codes (uint8)."""
    a = np.frombuffer(seq.encode("ascii"), np.uint8)
    return (a - ord("A") + LETTER0).astype(np.uint8)


DECODE = np.array(["", "-"] + [chr(ord("A") + i) for i in range(26)], dtype="U1")


def _scaled(col, dtype, scale, null):
    v = col.to_numpy(zero_copy_only=False).astype(np.float64)
    if dtype is np.float32:
        return v.astype(np.float32)
    info = np.iinfo(dtype)
    lo, hi = (info.min + 1, info.max) if null == NULL16 else (0, info.max - 1)
    out = np.clip(np.rint(np.nan_to_num(v) * scale), lo, hi).astype(dtype)
    out[np.isnan(v)] = null
    return out


def _coded(col):
    """Text column -> (sorted distinct values, code of each row); nulls count as ''.

    Values stay Python strings: a fixed-width array would pad every sequence to the longest one."""
    d = pc.fill_null(col, "").combine_chunks().dictionary_encode()
    names = d.dictionary.to_pylist()
    order = sorted(range(len(names)), key=names.__getitem__)
    rank = np.empty(len(names), np.int64)
    rank[order] = np.arange(len(names))
    return [names[i] for i in order], rank[d.indices.to_numpy()]


def _strings(col):
    """Short text column as a fixed-width array."""
    values, code = _coded(col)
    return np.array(values, dtype=np.str_)[code]


class _Appender:
    """Raw little-endian array files, appended block by block, reopened later with their dtype."""

    def __init__(self, out):
        self.out, self.files, self.meta = out, {}, {}

    def add(self, name, arr):
        if name not in self.files:
            self.files[name] = open(os.path.join(self.out, name + ".bin"), "wb", buffering=1 << 20)
            self.meta[name] = {"dtype": arr.dtype.str, "n": 0}
        assert self.meta[name]["dtype"] == arr.dtype.str, name
        self.files[name].write(arr.tobytes())
        self.meta[name]["n"] += len(arr)

    def close(self):
        for f in self.files.values():
            f.close()


def _factor(*cols):
    """Rows of already sorted columns -> index of the group each row belongs to."""
    new = np.zeros(len(cols[0]), bool)
    new[0] = True
    for c in cols:
        new[1:] |= c[1:] != c[:-1]
    return np.cumsum(new) - 1, np.flatnonzero(new)


def _write_block(w, t, base, chain_ids):
    """Append one residue table (one ID group) starting at global position `base`."""
    (pdb_names, pdb), (asym_names, asym) = _coded(t["pdb_id"]), _coded(t["label_asym_id"])      # codes sort as text
    model = t["model"].to_numpy().astype(np.int32)
    seq = pc.fill_null(t["label_seq"], -1).to_numpy().astype(np.int64)
    first = t["is_first_conformer"].to_numpy(zero_copy_only=False).astype(bool)
    if (seq < 0).any():
        raise RuntimeError(f"residue without a sequence position in {pdb_names[pdb[seq < 0][0]]}")
    order = np.lexsort((~first, seq, model, asym, pdb))
    t = t.take(pa.array(order))
    pdb, asym, model, seq, first = pdb[order], asym[order], model[order], seq[order], first[order]
    run, run_at = _factor(pdb, asym, model)
    res, res_at = _factor(run, seq)
    if not first[res_at].all() or first.sum() != len(res_at):
        raise RuntimeError("every residue needs exactly one first conformation")

    # Global positions of the first-conformation rows: one extra slot after each run, one per gap.
    r_run, r_seq = run[res_at], seq[res_at]
    gap = np.zeros(len(res_at), np.int64)
    gap[1:] = (r_run[1:] == r_run[:-1]) & (r_seq[1:] != r_seq[:-1] + 1)
    pos = np.arange(len(res_at)) + r_run + np.cumsum(gap)
    n = int(pos[-1]) + 2

    aa_names, aa_col = _coded(t["aa"])
    if any(len(x) != 1 or not "A" <= x <= "Z" for x in aa_names):
        raise RuntimeError("every residue needs a one-letter code")
    aa_row = np.array([ord(x) - ord("A") + LETTER0 for x in aa_names], np.uint8)[aa_col]
    ss_names, ss_col = _coded(t["ss"])
    if set(ss_names) - {""} - set(SS_CODES):
        raise RuntimeError(f"unknown secondary structure code {set(ss_names) - set(SS_CODES)}")
    ss_row = np.array([SS_CODES.index(x) if x else 0 for x in ss_names], np.uint8)[ss_col]
    flag_row = (t["is_modified"].to_numpy(zero_copy_only=False).astype(np.uint8) * FLAG_MODIFIED
                | (t["n_conformers"].to_numpy() > 1).astype(np.uint8) * FLAG_ALT
                | t["microheterogeneity"].to_numpy(zero_copy_only=False).astype(np.uint8) * FLAG_MICROHET)

    aa = np.zeros(n, np.uint8)
    aa[pos[gap > 0] - 1] = GAP
    aa[pos] = aa_row[res_at]
    w.add("aa", aa)
    for name, src in (("ss", ss_row), ("flags", flag_row)):
        a = np.zeros(n, np.uint8)
        a[pos] = src[res_at]
        w.add(name, a)
    alt = np.flatnonzero(~first)
    alt_pos = (pos[res[alt]] + base).astype(np.uint32)
    for name, (dtype, scale, null) in RESIDUE_ARRAYS.items():
        v = _scaled(t[name], dtype, scale, null)
        a = np.full(n, null, dtype)
        a[pos] = v[res_at]
        w.add(name, a)
        w.add("alt_" + name, v[alt])

    # Numbering, stored as runs: value = start value + distance from the run start.
    auth = t["auth_seq_id"].to_numpy().astype(np.int64)[res_at]
    ins = _strings(t["ins_code"])[res_at]
    for name, val, extra in (("label", r_seq, None), ("auth", auth, ins)):
        brk = np.ones(len(pos), bool)
        brk[1:] = (pos[1:] != pos[:-1] + 1) | (val[1:] != val[:-1] + 1)
        if extra is not None:
            brk[1:] |= extra[1:] != extra[:-1]
        w.add(f"{name}run_pos", (pos[brk] + base).astype(np.uint32))
        w.add(f"{name}run_val", val[brk].astype(np.int32))
        if extra is not None:
            w.add("authrun_ins", extra[brk].astype("S1"))

    # Alternate conformations, and the label/occupancy of first conformations that have a label.
    names, code = _coded(t["altloc"])
    label = np.array(names, "S4")[code]
    occ = _scaled(t["conformer_occupancy"], np.uint16, 10000, UNULL16)
    major = t["is_major_conformer"].to_numpy(zero_copy_only=False).astype(bool)
    names, code = _coded(t["resname"])
    resname = np.array(names, "S5")[code]
    w.add("alt_pos", alt_pos)
    for name, v in (("aa", aa_row), ("ss", ss_row), ("flags", flag_row), ("label", label), ("cocc", occ),
                    ("major", major), ("resname", resname)):
        w.add("alt_" + name, v[alt])
    has = np.flatnonzero(label[res_at] != b"")      # some residues have a label but no alternates
    w.add("first_pos", (pos[has] + base).astype(np.uint32))
    w.add("first_label", label[res_at][has])
    w.add("first_cocc", occ[res_at][has])
    # Names of residues the one-letter code does not give away
    mod = np.flatnonzero((flag_row[res_at] & FLAG_MODIFIED) | (aa_row[res_at] == LETTER0 + 23))
    w.add("mod_pos", (pos[mod] + base).astype(np.uint32))
    w.add("mod_resname", resname[res_at][mod])

    # Runs (one chain of one model)
    row0 = run_at
    keys = [f"{pdb_names[p]}_{asym_names[a]}" for p, a in zip(pdb[row0], asym[row0])]
    w.add("run_chain", np.array([chain_ids[k] for k in keys], np.int32))
    w.add("run_model", model[row0].astype(np.int16))
    first_res = np.searchsorted(r_run, np.arange(len(run_at)))
    w.add("run_start", (pos[first_res] + base).astype(np.int64))
    last_res = np.append(first_res[1:], len(pos)) - 1
    w.add("run_len", (pos[last_res] - pos[first_res] + 1).astype(np.int32))
    return n


def _sort_positions(out, n):
    """Sort all residue positions by the sequence starting there, one leading residue at a time."""
    aa = np.fromfile(os.path.join(out, "aa.bin"), np.uint8)
    padded = np.concatenate([aa, np.zeros(KEY_LEN, np.uint8)])
    total = 0
    with open(os.path.join(out, "sa.bin"), "wb") as f:
        for first in range(LETTER0, LETTER0 + 26):
            p = np.flatnonzero(aa == first).astype(np.uint32)
            if not len(p):
                continue
            key = np.zeros(len(p), np.uint64)
            live = np.ones(len(p), bool)
            for k in range(KEY_LEN):
                c = padded[p.astype(np.int64) + k]
                live &= c >= LETTER0          # nothing past a gap or chain end counts
                key = (key << np.uint64(5)) | np.where(live, c, 0).astype(np.uint64)
            p[np.argsort(key, kind="stable")].tofile(f)
            total += len(p)
    return total


def _with_blank(col):
    """_coded, with code 0 always meaning ''."""
    values, code = _coded(col)
    if values[0] != "":
        values, code = ["", *values], code + 1
    return code.astype(np.int32), values


def _write_tables(w, release, out):
    """Entry and chain tables, in ID order. Returns {pdb_asym: chain index}."""
    e = pq.read_table(os.path.join(release, "entries.parquet")).sort_by("pdb_id")
    c = pq.read_table(os.path.join(release, "chains.parquet")).sort_by(
        [("pdb_id", "ascending"), ("label_asym_id", "ascending")])
    ids = _strings(e["pdb_id"])
    w.add("entry_id", ids.astype("S12"))
    for name in ("resolution", "r_free", "r_work"):
        w.add("entry_" + name, e[name].to_numpy(zero_copy_only=False).astype(np.float32))
    for name, src in (("released", "initial_release_date"), ("deposited", "deposition_date")):
        w.add("entry_" + name, np.array([int((d or "0").replace("-", "")) for d in e[src].to_pylist()], np.int32))
    names = {}
    code, names["method"] = _with_blank(e["method"])
    w.add("entry_method", code)
    w.add("entry_models", pc.fill_null(e["n_models"], 0).to_numpy().astype(np.int32))
    c_pdb, c_asym = _strings(c["pdb_id"]), _strings(c["label_asym_id"])
    w.add("chain_entry", np.searchsorted(ids, c_pdb).astype(np.int32))
    w.add("chain_label", c_asym.astype("S8"))
    w.add("chain_auth", _strings(c["auth_asym_id"]).astype("S8"))
    for name in ("organism", "taxonomy_id", "uniprot"):
        code, names[name] = _with_blank(c[name])
        w.add("chain_" + name, code)
    for lv in CLUSTER_LEVELS:
        w.add(f"chain_cluster{lv}", pc.fill_null(c[f"cluster_{lv}"], -1).to_numpy().astype(np.int32))
    with open(os.path.join(out, "names.json"), "w") as f:
        json.dump(names, f)
    # Full sequences, unique ones only, for the target similarity search
    uniq, inv = _coded(c["seqres"])
    w.add("chain_seq", inv.astype(np.int32))
    with open(os.path.join(out, "sequences.fasta"), "w") as f:
        for i, s in enumerate(uniq):
            if s:
                f.write(f">{i}\n{s}\n")
    return {f"{p}_{a}": i for i, (p, a) in enumerate(zip(c_pdb, c_asym))}


def _v1_position_counts(out, meta):
    """How many chains have residue R at offset i (first models): the table behind v1's jump table."""
    aa = np.memmap(os.path.join(out, "aa.bin"), np.uint8, "r")
    start = np.fromfile(os.path.join(out, "run_start.bin"), np.int64)
    length = np.fromfile(os.path.join(out, "run_len.bin"), np.int32)
    chain = np.fromfile(os.path.join(out, "run_chain.bin"), np.int32)
    keep = np.ones(len(chain), bool)
    keep[1:] = chain[1:] != chain[:-1]
    start, length = start[keep], length[keep]
    counts = np.zeros((int(length.max()), LETTER0 + 26), np.int64)
    for a in range(0, len(start), 20000):
        s, n = start[a:a + 20000], length[a:a + 20000]
        off = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        lo = int(s[0])
        block = np.asarray(aa[lo:int(s[-1] + n[-1])])
        np.add.at(counts, (off, block[np.repeat(s, n) + off - lo]), 1)
    counts.tofile(os.path.join(out, "v1_counts.bin"))
    meta["v1_counts"] = {"dtype": counts.dtype.str, "n": counts.size}


def build(release, index_dir, keep=1):
    """Build INDEX_DIR/<release name> and point INDEX_DIR/current at it."""
    release = os.path.realpath(release)
    with open(os.path.join(release, "build_info.json")) as f:
        info = json.load(f)
    name = info["release"]
    os.makedirs(index_dir, exist_ok=True)
    tmp, final = os.path.join(index_dir, f".{name}.partial"), os.path.join(index_dir, name)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    w = _Appender(tmp)
    chain_ids = _write_tables(w, release, tmp)
    files = sorted(os.listdir(os.path.join(release, "residues")))
    log.info("tables written: %d chains", len(chain_ids))
    # One ID group at a time, in entry order inside each group.
    base = 0
    for i, fn in enumerate(files, 1):
        t = pq.read_table(os.path.join(release, "residues", fn), columns=READ).combine_chunks()
        if t.num_rows:
            base += _write_block(w, t, base, chain_ids)
        if i % 200 == 0 or i == len(files):
            log.info("residues: %d/%d files, %d positions", i, len(files), base)
    w.close()
    if not base:
        raise RuntimeError("release has no residues")
    if base >= 2 ** 32:
        raise RuntimeError("more than 2^32 positions; the index needs 64-bit positions")
    log.info("sorting %d positions", base)
    n_res = _sort_positions(tmp, base)
    w.meta["sa"] = {"dtype": np.dtype(np.uint32).str, "n": n_res}
    _v1_position_counts(tmp, w.meta)
    meta = {"index_version": INDEX_VERSION, "release": name, "release_info": info, "n_positions": base,
            "n_residues": n_res, "arrays": w.meta}
    with open(os.path.join(tmp, "index.json"), "w") as f:
        json.dump(meta, f, indent=1)
    shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp, final)
    link = os.path.join(index_dir, ".current.tmp")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(name, link)
    os.replace(link, os.path.join(index_dir, "current"))
    old = sorted(d for d in os.listdir(index_dir) if not d.startswith(".") and d not in ("current", name))
    for d in old[:len(old) - keep] if keep else old:
        shutil.rmtree(os.path.join(index_dir, d))
    log.info("index %s ready: %d residues", name, n_res)
    return final


CORE = ("sa", "aa", "phi", "psi", "flags", "ss")


class Index:
    """An opened index. Residue arrays are memory-mapped; the small tables are read into memory."""

    MAPPED = {"aa", "ss", "flags", "sa", *RESIDUE_ARRAYS}

    def __init__(self, path):
        self.path = os.path.realpath(path)
        with open(os.path.join(self.path, "index.json")) as f:
            self.meta = json.load(f)
        if self.meta["index_version"] != INDEX_VERSION:
            raise RuntimeError("index was built by a different version of the service; rebuild it")
        with open(os.path.join(self.path, "names.json")) as f:
            self.names = json.load(f)
        self.a = {}
        for name, m in self.meta["arrays"].items():
            p, dt = os.path.join(self.path, name + ".bin"), np.dtype(m["dtype"])
            if os.path.getsize(p) != m["n"] * dt.itemsize:
                raise RuntimeError(f"index file {name}.bin has the wrong size")
            if name in self.MAPPED:
                self.a[name] = np.memmap(p, dt, "r", shape=(m["n"],)).view(np.ndarray)
            else:
                self.a[name] = np.fromfile(p, dt)
        self.a["v1_counts"] = self.a["v1_counts"].reshape(-1, LETTER0 + 26)
        self.release = self.meta["release"]
        self.info = self.meta["release_info"]
        self.n = self.meta["n_positions"]
        self.entry_ids = self.a["entry_id"].astype("U")
        self.entry_lookup = {e: i for i, e in enumerate(self.entry_ids.tolist())}
        # chain -> its runs; chain -> its entry
        rc = self.a["run_chain"]
        n_chain = len(self.a["chain_entry"])
        self.run_order = np.argsort(rc, kind="stable")
        self.chain_runs = np.searchsorted(rc[self.run_order], np.arange(n_chain + 1))

    def warm(self, everything=False):
        """Read the arrays every search touches, or all the others, front to back into the file cache."""
        names = [f[:-4] for f in sorted(os.listdir(self.path)) if f.endswith(".bin") and f[:-4] not in CORE] \
            if everything else CORE
        for name in names:
            with open(os.path.join(self.path, name + ".bin"), "rb") as f:
                while f.read(1 << 24):
                    pass
