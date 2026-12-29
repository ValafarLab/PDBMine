"""Fragment search over an opened index: find, filter, and read out matches."""
import datetime as dt
import hashlib
from collections import OrderedDict
from dataclasses import dataclass, fields
from functools import cached_property
from threading import Lock

import numpy as np

from .index import (CLUSTER_LEVELS, DECODE, FLAG_MODIFIED, KEY_LEN, LETTER0, RESIDUE_ARRAYS, SS_CODES,
                    UNULL16, encode)

THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "ASX": "B", "CYS": "C", "GLU": "E", "GLN": "Q", "GLX": "Z",
    "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P", "SER": "S",
    "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V", "SEC": "U", "PYL": "O",
}
ONE_TO_THREE = {v: k for k, v in THREE_TO_ONE.items()}
MAX_ASA = {  # Tien et al. 2013, theoretical; the same table the builder uses
    "A": 129.0, "R": 274.0, "N": 195.0, "D": 193.0, "C": 167.0, "Q": 225.0, "E": 223.0, "G": 104.0, "H": 224.0,
    "I": 197.0, "L": 201.0, "K": 236.0, "M": 224.0, "F": 240.0, "P": 159.0, "S": 155.0, "T": 172.0, "W": 285.0,
    "Y": 263.0, "V": 174.0,
}
ASA_BY_CODE = np.full(LETTER0 + 26, np.nan)
for _aa, _v in MAX_ASA.items():
    ASA_BY_CODE[ord(_aa) - ord("A") + LETTER0] = _v

COMMON_NAMES = {
    "9606": "human", "10090": "mouse", "10116": "rat", "9913": "cow, bovine", "9823": "pig", "9986": "rabbit",
    "9940": "sheep", "9796": "horse", "9031": "chicken", "7955": "zebrafish", "8355": "frog", "7227": "fruit fly",
    "3702": "thale cress", "562": "e. coli", "83333": "e. coli k-12", "1423": "b. subtilis",
    "4932": "yeast, baker's yeast", "559292": "yeast s288c",
}

ANGLES = ("phi", "psi", "omega", "chi1", "chi2", "chi3", "chi4")
CONFORMERS = ("first", "major", "all")
FIRST, MAJOR = -1, -2            # conformation codes; >= 0 is an alternate label
CHUNK = 200_000                  # matches read at a time, for windows of up to 7 residues
KEEP_MATCHES = 4_000_000         # matches kept from recent searches, about 72 MB


def chunk(w):
    """How many matches of w residues to read at a time."""
    return CHUNK * 7 // max(w, 7)


class NotFound(LookupError):
    pass


class BadRequest(ValueError):
    """A request the user can fix; the message is shown to them."""


def parse_sequence(text, code_length=1):
    """Query text -> list of one-letter codes. Unknown 3-letter codes become X, as in v1."""
    s = "".join(text.split()).upper()
    if not s:
        raise BadRequest("the sequence is empty")
    if not (s.isascii() and s.isalpha()):
        raise BadRequest("the sequence may only contain letters")
    if code_length == 1:
        return s
    if code_length != 3:
        raise BadRequest("the amino acid code length must be 1 or 3")
    if len(s) % 3:
        raise BadRequest("the length of the residue chain does not match 3 character codes")
    return "".join(THREE_TO_ONE.get(s[i:i + 3], "X") for i in range(0, len(s), 3))


def _date(value, name):
    if value is None:
        return None
    try:
        d = dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a date like 2022-05-01") from None
    return d.year * 10000 + d.month * 100 + d.day


@dataclass(frozen=True)
class Filters:
    """What to keep. Everything is optional; the default keeps all of the PDB."""
    before: str | None = None                    # entries strictly before this date ...
    date_field: str = "release"                  # ... by release (default) or deposition date
    methods: tuple = ()                          # any of the experimental methods
    max_resolution: float | None = None          # drops entries that have no resolution (e.g. NMR)
    max_r_free: float | None = None              # drops entries that have no R-free
    include_ids: tuple = ()
    exclude_ids: tuple = ()
    exclude_identity: int | None = None          # also drop every chain in the same cluster as an excluded entry
    exclude_chains: tuple = ()                   # chain indices, from a target upload
    taxonomy_ids: tuple = ()
    uniprot: tuple = ()
    nonredundant: int | None = None              # one chain per sequence cluster at this identity
    models: str = "all"                          # all | first
    conformers: str = "first"                    # first | major | all
    max_bfactor: float | None = None
    min_occupancy: float | None = None
    exclude_modified: bool = False

    @cached_property
    def chain_key(self):
        """Stands for the fields that decide which chains are kept."""
        skip = {"models", "conformers", "max_bfactor", "min_occupancy", "exclude_modified", "nonredundant"}
        return self._digest(skip)

    @cached_property
    def key(self):
        """Stands for all the fields. Lists of ids can be long, so caches keep this and not the filters."""
        return self._digest(())

    def _digest(self, skip):
        return hashlib.sha256(repr([(f.name, getattr(self, f.name)) for f in fields(self)
                                    if f.name not in skip]).encode("utf-8", "backslashreplace")).digest()


class Matches:
    """Matching fragments: start position, conformation code, and the run (chain + model) of each."""

    __slots__ = ("pos", "conf", "run")

    def __init__(self, pos, conf, run):
        self.pos, self.conf, self.run = pos, conf, run

    def __len__(self):
        return len(self.pos)

    def __getitem__(self, s):
        return Matches(self.pos[s], self.conf[s], self.run[s])


class Searcher:
    def __init__(self, index):
        self.ix = index
        self.check = lambda: None        # called between steps; may raise to stop a long search
        a = self.a = index.a
        self.run_first = np.zeros(len(a["run_chain"]), bool)
        self.run_first[index.run_order[index.chain_runs[:-1][np.diff(index.chain_runs) > 0]]] = True
        self.labels = np.unique(np.concatenate([a["alt_label"], a["first_label"]]))
        self.alt_code = np.searchsorted(self.labels, a["alt_label"]).astype(np.int16)
        self.first_code = np.searchsorted(self.labels, a["first_label"]).astype(np.int16)
        self.alt_pos = a["alt_pos"].astype(np.int64)
        # Alternates with a different residue type, where the sequence itself changes
        self.het = np.flatnonzero(a["alt_aa"] != a["aa"][self.alt_pos])
        self._chain_masks, self._lock = OrderedDict(), Lock()
        self._found, self._n_found = OrderedDict(), 0

    def steps(self, n, size):
        for i in range(0, n, size):
            self.check()
            yield i

    # ------------------------------------------------------------ finding ---
    def _prefix(self, rank, k):
        p = int(self.a["sa"][rank])
        s = self.a["aa"][p:p + k].tobytes()
        for i, c in enumerate(s):
            if c < LETTER0:
                return s[:i]
        return s

    def _range(self, q):
        """Ranks in `sa` whose sequence starts with q (at most KEY_LEN residues)."""
        k, n = len(q), len(self.a["sa"])
        lo, hi = 0, n
        while lo < hi:
            mid = (lo + hi) // 2
            if self._prefix(mid, k) < q:
                lo = mid + 1
            else:
                hi = mid
        start, hi = lo, n
        step = 1
        while lo + step < n and self._prefix(lo + step, k) == q:   # gallop: ranges are short
            step *= 2
        hi = min(n, lo + step)
        while lo < hi:
            mid = (lo + hi) // 2
            if self._prefix(mid, k) == q:
                lo = mid + 1
            else:
                hi = mid
        return start, lo

    def count_unfiltered(self, seq):
        lo, hi = self._range(encode(seq[:KEY_LEN]).tobytes())
        return hi - lo

    def _positions(self, codes):
        lo, hi = self._range(codes[:KEY_LEN].tobytes())
        p = np.sort(self.a["sa"][lo:hi]).astype(np.int64)
        for k in range(KEY_LEN, len(codes)):
            p = p[p + k < self.ix.n]
            p = p[self.a["aa"][p + k] == codes[k]]
        return p

    def _alternates_in(self, pos, w):
        """(match number, alternate row) for every alternate residue inside each window."""
        lo = np.searchsorted(self.alt_pos, pos)
        n = np.searchsorted(self.alt_pos, pos + w) - lo
        m = np.repeat(np.arange(len(pos)), n)
        row = np.arange(len(m)) - np.repeat(np.cumsum(n) - n, n) + np.repeat(lo, n)
        return m, row

    def _het_starts(self, codes, rows):
        """Window starts that match only because of an alternate of another residue type."""
        out_p, out_r = [], []
        aa, pos = self.a["alt_aa"][rows], self.alt_pos[rows]
        for j, c in enumerate(codes):
            hit = aa == c
            out_p.append(pos[hit] - j)
            out_r.append(rows[hit])
        p, r = np.concatenate(out_p), np.concatenate(out_r)
        ok = (p >= 0) & (p + len(codes) <= self.ix.n)
        return p[ok], r[ok]

    def find(self, seq, flt=Filters()):
        """All matches of `seq` that pass the filters, in database order. Recent ones are kept, because one search
        on the website asks for the same matches several times. Do not change the arrays."""
        key = seq, flt.key
        with self._lock:
            if key in self._found:
                self._found.move_to_end(key)
                return self._found[key]
        m = self._find(seq, flt)
        if len(m) <= KEEP_MATCHES // 4:
            with self._lock:
                if key not in self._found:
                    self._found[key] = m
                    self._n_found += len(m) + 100
                while self._n_found > KEEP_MATCHES:
                    self._n_found -= len(self._found.popitem(last=False)[1]) + 100
        return m

    def _find(self, seq, flt):
        codes = encode(seq)
        w = len(codes)
        pos = self._positions(codes)
        if flt.conformers == "first":
            conf = np.full(len(pos), FIRST, np.int16)
        elif flt.conformers == "major":
            p2, _ = self._het_starts(codes, self.het[self.a["alt_major"][self.het]])
            pos = np.union1d(pos, p2)
            conf = np.full(len(pos), MAJOR, np.int16)
            pos, conf = self._verify(pos, conf, codes)
        elif flt.conformers == "all":
            m, row = self._alternates_in(pos, w)
            p2, r2 = self._het_starts(codes, self.het)
            pairs = np.unique(np.stack([np.concatenate([pos[m], p2]),
                                        np.concatenate([self.alt_code[row], self.alt_code[r2]])]), axis=1)
            ap, ac = self._verify(pairs[0], pairs[1].astype(np.int16), codes)
            allp = np.concatenate([pos, ap])
            conf = np.concatenate([np.full(len(pos), FIRST, np.int16), ac])
            order = np.lexsort((conf, allp))
            pos, conf = allp[order], conf[order]
        else:
            raise BadRequest(f"conformers must be one of {', '.join(CONFORMERS)}")
        run = np.searchsorted(self.a["run_start"], pos, "right") - 1
        return self._filter(Matches(pos, conf, run), w, flt)

    def _verify(self, pos, conf, codes):
        m = Matches(pos, conf, pos)      # runs are not known yet and not needed
        size = chunk(len(codes))
        ok = np.concatenate([(self.read("aa", m[i:i + size], len(codes)) == codes).all(axis=1)
                             for i in self.steps(len(pos), size)] or [np.zeros(0, bool)])
        return pos[ok], conf[ok]

    # ---------------------------------------------------------- filtering ---
    def chain_mask(self, flt):
        """Chains kept by the entry- and chain-level filters."""
        key = flt.chain_key
        with self._lock:
            if key in self._chain_masks:
                self._chain_masks.move_to_end(key)
                return self._chain_masks[key]
        a, ix = self.a, self.ix
        e = np.ones(len(a["entry_id"]), bool)
        cut = _date(flt.before, "before")
        if flt.date_field not in ("release", "deposition"):
            raise BadRequest("date_field must be release or deposition")
        if cut is not None:
            d = a["entry_released" if flt.date_field == "release" else "entry_deposited"]
            e &= (d > 0) & (d < cut)      # no date: cannot show it is early enough
        if flt.methods:
            known = {m.upper(): i for i, m in enumerate(ix.names["method"])}
            bad = [m for m in flt.methods if m.upper() not in known]
            if bad:
                raise BadRequest(f"unknown method {bad[0]!r}")
            e &= np.isin(a["entry_method"], [known[m.upper()] for m in flt.methods])
        for value, name in ((flt.max_resolution, "entry_resolution"), (flt.max_r_free, "entry_r_free")):
            if value is not None:
                e &= a[name] <= np.float32(value)      # NaN compares false
        if flt.include_ids:
            keep = np.zeros(len(e), bool)
            keep[self.entry_numbers(flt.include_ids)] = True
            e &= keep
        ent = a["chain_entry"]
        mask = e[ent]
        out = np.zeros(len(e), bool)
        out[self.entry_numbers(flt.exclude_ids)] = True
        drop = out[ent]
        drop[np.asarray(flt.exclude_chains, np.int64)] = True
        if flt.exclude_identity is not None:
            cl = self.cluster_of(np.arange(len(ent)), flt.exclude_identity)
            drop |= np.isin(cl, np.unique(cl[drop]))
        mask &= ~drop
        for values, name in ((flt.taxonomy_ids, "taxonomy_id"), (flt.uniprot, "uniprot")):
            if values:
                want = {str(v).upper() for v in values}
                # A fusion chain lists several, comma separated. P01116 also stands for its isoforms, such as P01116-2.
                codes = [i for i, v in enumerate(ix.names[name]) if v and
                         not want.isdisjoint([y for x in v.upper().split(",") for y in (x, x.split("-")[0])])]
                mask &= np.isin(a["chain_" + name], codes)
        with self._lock:
            self._chain_masks[key] = mask
            while len(self._chain_masks) > 32:
                self._chain_masks.popitem(last=False)
        return mask

    @cached_property
    def organisms(self):
        """(taxonomy id, usual name, all its names in lower case, one per line, chains), most chains first."""
        a, n = self.a, self.ix.names
        pair = a["chain_taxonomy_id"].astype(np.int64) * len(n["organism"]) + a["chain_organism"]
        names, fused, chains = {}, {}, {}
        for p, k in zip(*(x.tolist() for x in np.unique(pair, return_counts=True))):
            taxes, name = n["taxonomy_id"][p // len(n["organism"])].split(","), n["organism"][p % len(n["organism"])]
            for t in taxes:
                chains[t] = chains.get(t, 0) + k
            parts = [name] if len(taxes) == 1 else name.split(", ")
            if name and len(parts) == len(taxes):
                for t, x in zip(taxes, parts):
                    (names if len(taxes) == 1 else fused).setdefault(t, []).append((k, x))
        names = {**fused, **names}      # names from fusion proteins only where no other chain has any
        out = [(t, max(v)[1], "\n".join([COMMON_NAMES.get(t, "")] + [x.lower() for _, x in v]), chains[t])
               for t, v in names.items() if t]
        return sorted(out, key=lambda x: (-x[3], x[1]))

    def clusters(self, level):
        if level not in CLUSTER_LEVELS:
            raise BadRequest(f"identity must be one of {', '.join(map(str, CLUSTER_LEVELS))}")
        return self.a[f"chain_cluster{level}"]

    def entry_numbers(self, ids):
        found = (self.ix.entry_lookup.get(str(i).strip().upper()) for i in ids)
        return np.array([i for i in found if i is not None], np.int64)

    def unknown_ids(self, ids):
        """The ids that are not entries of this release, each once."""
        ids = dict.fromkeys(str(i).strip().upper() for i in ids)
        return [i for i in ids if i not in self.ix.entry_lookup]

    def _filter(self, m, w, flt):
        a = self.a
        if flt.models not in ("all", "first"):
            raise BadRequest("models must be all or first")
        if flt.nonredundant is not None:
            self.clusters(flt.nonredundant)
        keep = self.chain_mask(flt)[a["run_chain"][m.run]]
        if flt.models == "first":
            keep &= self.run_first[m.run]
        m = m[keep]
        if flt.max_bfactor is not None or flt.min_occupancy is not None or flt.exclude_modified:
            ok = np.ones(len(m), bool)
            size = chunk(w)
            for i in self.steps(len(m), size):
                part, k = m[i:i + size], ok[i:i + size]
                if flt.max_bfactor is not None:
                    k &= (self.read("bfactor", part, w) <= flt.max_bfactor).all(axis=1)
                if flt.min_occupancy is not None:
                    v = self.read("occupancy", part, w)
                    k &= ((v != UNULL16) & (v >= round(flt.min_occupancy * 10000))).all(axis=1)
                if flt.exclude_modified:
                    k &= ((self.read("flags", part, w) & FLAG_MODIFIED) == 0).all(axis=1)
            m = m[ok]
        if flt.nonredundant is not None and len(m):
            m = self._one_per_cluster(m, flt.nonredundant)
        return m

    @cached_property
    def unclustered(self):
        """A number below 0 for each chain, used where the PDB gives it no cluster, as for peptides of 10 residues or
        fewer: the same for chains of the same sequence, and its own for one without a known residue."""
        known = np.array([bool(s.strip("X")) for s in self.ix.sequences] or [False])
        seq = self.a["chain_seq"].astype(np.int64)
        return np.where(known[seq], -1 - seq, -1 - len(known) - np.arange(len(seq)))

    def cluster_of(self, chain, level):
        cl = self.clusters(level)[chain].astype(np.int64)
        return np.where(cl < 0, self.unclustered[chain], cl)

    def distinct(self, parts, level):
        """Sequence clusters among the chains of several sets of matches, each counted once."""
        seen = np.zeros(len(self.a["run_chain"]), bool)
        for m in parts:
            seen[m.run] = True
        return len(np.unique(self.cluster_of(np.unique(self.a["run_chain"][seen]), level)))

    def _one_per_cluster(self, m, level):
        """Keep the best-resolved chain of each cluster among the matches (its first matching model)."""
        a = self.a
        runs = np.unique(m.run)
        chain = a["run_chain"][runs]
        cl = self.cluster_of(chain, level)
        res = np.nan_to_num(a["entry_resolution"][a["chain_entry"][chain]], nan=np.inf)
        order = np.lexsort((runs, res, cl))
        lead = np.ones(len(order), bool)
        lead[1:] = cl[order][1:] != cl[order][:-1]
        return m[np.isin(m.run, runs[order[lead]])]

    # ------------------------------------------------------------ reading ---
    def read(self, name, m, w):
        """Raw values of one per-residue array for each match: shape (matches, w)."""
        idx = m.pos[:, None] + np.arange(w)
        out = self.a[name][idx]
        if len(m) and (m.conf != FIRST).any():
            i, row = self._alternates_in(m.pos, w)
            use = np.where(m.conf[i] == MAJOR, self.a["alt_major"][row], self.alt_code[row] == m.conf[i])
            i, row = i[use], row[use]
            out[i, self.alt_pos[row] - m.pos[i]] = self.a["alt_" + name][row]
        return out

    def values(self, name, m, w):
        """The same as floats in natural units, NaN where undefined."""
        raw = self.read(name, m, w)
        _, scale, null = RESIDUE_ARRAYS[name]
        if raw.dtype == np.float32:
            return raw.astype(np.float64)
        v = raw / scale
        v[raw == null] = np.nan
        return v

    def rsa(self, m, w):
        return self.values("acc", m, w) / ASA_BY_CODE[self.read("aa", m, w)]

    def numbering(self, m, w):
        """(sequence position, author number, insertion code), each (matches, w)."""
        p = (m.pos[:, None] + np.arange(w)).ravel()
        out = []
        for kind in ("label", "auth"):
            at = np.searchsorted(self.a[kind + "run_pos"], p, "right") - 1
            out.append((self.a[kind + "run_val"][at] + (p - self.a[kind + "run_pos"][at])).reshape(-1, w))
        return out[0], out[1], self.a["authrun_ins"][at].astype("U1").reshape(-1, w)

    def conformations(self, m, w):
        """Per residue: altloc label in use ('' where there is only one) and its occupancy."""
        lab = np.zeros((len(m), w), "S4")
        occ = np.full((len(m), w), np.nan)
        p = (m.pos[:, None] + np.arange(w)).ravel()
        if len(self.a["first_pos"]):
            at = np.minimum(np.searchsorted(self.a["first_pos"], p), len(self.a["first_pos"]) - 1)
            hit = self.a["first_pos"][at] == p
            lab.ravel()[hit] = self.a["first_label"][at[hit]]
            occ.ravel()[hit] = self.a["first_cocc"][at[hit]] / 10000
        i, row = self._alternates_in(m.pos, w)
        use = np.where(m.conf[i] == MAJOR, self.a["alt_major"][row], self.alt_code[row] == m.conf[i])
        i, row = i[use], row[use]
        lab[i, self.alt_pos[row] - m.pos[i]] = self.a["alt_label"][row]
        occ[i, self.alt_pos[row] - m.pos[i]] = self.a["alt_cocc"][row] / 10000
        return lab.astype("U4"), occ

    def resnames(self, m, w):
        aa = DECODE[self.read("aa", m, w)]
        out = np.vectorize(lambda c: ONE_TO_THREE.get(c, "UNK"), otypes=["U5"])(aa).astype("U5") if len(m) else aa
        p = (m.pos[:, None] + np.arange(w)).ravel()
        if len(self.a["mod_pos"]):
            at = np.minimum(np.searchsorted(self.a["mod_pos"], p), len(self.a["mod_pos"]) - 1)
            hit = self.a["mod_pos"][at] == p
            out.ravel()[hit] = self.a["mod_resname"][at[hit]].astype("U5")
        i, row = self._alternates_in(m.pos, w)
        use = np.where(m.conf[i] == MAJOR, self.a["alt_major"][row], self.alt_code[row] == m.conf[i])
        i, row = i[use], row[use]
        out[i, self.alt_pos[row] - m.pos[i]] = self.a["alt_resname"][row].astype("U5")
        return out

    def counts(self, m):
        chains = np.unique(self.a["run_chain"][m.run])
        return {"matches": len(m), "chains": len(chains), "entries": len(np.unique(self.a["chain_entry"][chains]))}

    def ss_counts(self, m, w):
        """Secondary structure composition at each position of the fragment."""
        n = np.zeros((w, len(SS_CODES)), np.int64)
        for i in self.steps(len(m), chunk(w)):
            ss = self.read("ss", m[i:i + chunk(w)], w)
            for j in range(w):
                n[j] += np.bincount(ss[:, j], minlength=len(SS_CODES))
        return n

    def angle(self, name, m, offset):
        """One angle at one position of the fragment, in hundredths of a degree; -32768 where undefined."""
        if name not in ANGLES:
            raise BadRequest(f"angles must be among {', '.join(ANGLES)}")
        out = [self.read(name, Matches(m.pos[i:i + CHUNK] + offset, m.conf[i:i + CHUNK], m.run[i:i + CHUNK]), 1)[:, 0]
               for i in self.steps(len(m), CHUNK)]
        return np.concatenate(out).astype(np.int64) if out else np.zeros(0, np.int64)

    def in_region(self, m, offset, x, y, x_range, y_range):
        """Which matches have both angles in the ranges, start included and end not. A range may cross 180."""
        keep = np.ones(len(m), bool)
        for name, (lo, hi) in ((x, x_range), (y, y_range)):
            if not (-180 <= lo <= 180 and -180 <= hi <= 180) or lo == hi:
                raise BadRequest("a range must be two different angles between -180 and 180")
            v, lo, hi = self.angle(name, m, offset), round(lo * 100), round(hi * 100)
            if lo == hi:        # the modulo below would take it for the whole circle
                raise BadRequest("a range must be at least 0.01 degrees wide")
            keep &= (v > -32768) & ((v - lo) % 36000 < ((hi - lo) % 36000 or 36000))
        return keep

    def profile(self, m, w, angles, bins=72):
        """Counts of each of two angles at each position of the fragment, over the matches that have both there:
        shape (w, 2, bins). These are the sums of the rows and columns of `density`."""
        self.check_bins(bins)
        if any(a not in ANGLES for a in angles):
            raise BadRequest(f"angles must be among {', '.join(ANGLES)}")
        n = np.zeros((w, 2, bins), np.int64)
        for i in self.steps(len(m), chunk(w)):
            v = [self.read(a, m[i:i + chunk(w)], w).astype(np.int64) for a in angles]
            ok = (v[0] > -32768) & (v[1] > -32768)
            for k in range(2):
                b = ((v[k] + 18000) % 36000) // (36000 // bins)
                for j in range(w):
                    n[j, k] += np.bincount(b[ok[:, j], j], minlength=bins)
        return n

    @staticmethod
    def check_bins(bins):
        if not (4 <= bins <= 360 and 360 % bins == 0):
            raise BadRequest("bins must divide 360 and be between 4 and 360")

    def density(self, vx, vy, bins=72):
        """Counts of (x, y) angle pairs. Row = y bin, column = x bin."""
        self.check_bins(bins)
        ok = (vx > -32768) & (vy > -32768)
        bx, by = (((v[ok] + 18000) % 36000) // (36000 // bins) for v in (vx, vy))     # +180 and -180 are one angle
        return np.bincount(by * bins + bx, minlength=bins * bins).reshape(bins, bins)
