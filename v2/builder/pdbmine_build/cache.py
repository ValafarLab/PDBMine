"""Per-entry cache. Each entry's tier 1 and tier 2 results live in their own files, so a
rebuild or weekly update only reprocesses entries whose source file changed.

  CACHE/t1/<mid>/<ID>.parquet + <ID>.json   residues + {entry, chains, source, versions}
  CACHE/t2/<mid>/<ID>.parquet + <ID>.json   DSSP results + {source sha, dssp version, error}

<mid> is the middle two characters of the ID, as in the PDB's divided layout.
"""
import hashlib
import json
import os

import pyarrow as pa
import pyarrow.parquet as pq

from .defs import SCHEMA_VERSION


def mid(pdb_id):
    return pdb_id[1:3].lower() if len(pdb_id) == 4 else pdb_id[-3:-1].lower()


def paths(cache, stage, pdb_id):
    d = os.path.join(cache, stage, mid(pdb_id))
    return os.path.join(d, pdb_id + ".parquet"), os.path.join(d, pdb_id + ".json")


def file_fingerprint(path):
    st = os.stat(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return {"size": st.st_size, "mtime": int(st.st_mtime), "sha256": h.hexdigest()}


def read_meta(cache, stage, pdb_id):
    _, mp = paths(cache, stage, pdb_id)
    try:
        with open(mp) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _write_atomic(path, write):
    tmp = path + ".tmp"
    write(tmp)
    os.replace(tmp, path)


def write(cache, stage, pdb_id, table, meta):
    pp, mp = paths(cache, stage, pdb_id)
    os.makedirs(os.path.dirname(pp), exist_ok=True)
    _write_atomic(pp, lambda p: pq.write_table(table, p, compression="zstd"))
    meta = dict(meta, schema_version=SCHEMA_VERSION)

    def dump(p):
        with open(p, "w") as f:
            json.dump(meta, f)

    _write_atomic(mp, dump)  # meta last: its presence marks the entry complete


def is_current(cache, stage, pdb_id, path, versions, quick=True, retry_failed=False):
    """True if the cached stage result matches this source file and tool versions.
    With retry_failed, a result that recorded an error (e.g. DSSP killed) is not current."""
    meta = read_meta(cache, stage, pdb_id)
    if not meta or meta.get("schema_version") != SCHEMA_VERSION or meta.get("versions") != versions:
        return False
    if retry_failed and meta.get("error"):
        return False
    src = meta.get("source", {})
    st = os.stat(path)
    if quick and src.get("size") == st.st_size and src.get("mtime") == int(st.st_mtime):
        return True
    return src.get("sha256") == file_fingerprint(path)["sha256"]


def remove(cache, pdb_id):
    for stage in ("t1", "t2"):
        for p in paths(cache, stage, pdb_id):
            if os.path.exists(p):
                os.remove(p)


def cached_ids(cache, stage="t1"):
    root = os.path.join(cache, stage)
    if not os.path.isdir(root):
        return []
    return sorted(f[:-5] for d in os.listdir(root) for f in os.listdir(os.path.join(root, d)) if f.endswith(".json"))


def read_table(cache, stage, pdb_id):
    pp, _ = paths(cache, stage, pdb_id)
    return pq.read_table(pp) if os.path.exists(pp) else None


def relabel(cache, pdb_id, parents):
    """Give the modified residues of a cached entry the letters in `parents`. Returns how many changed."""
    pp, _ = paths(cache, "t1", pdb_id)
    t = pq.read_table(pp, columns=["resname", "aa"])
    old = t["aa"].to_pylist()
    new = [parents.get(name, aa) for name, aa in zip(t["resname"].to_pylist(), old)]
    n = sum(a != b for a, b in zip(old, new))
    if n:
        t = pq.read_table(pp)
        i = t.schema.get_field_index("aa")
        t = t.set_column(i, t.schema.field(i), pa.array(new, t.schema.field(i).type))
        _write_atomic(pp, lambda p: pq.write_table(t, p, compression="zstd"))
    return n


ANNOTATIONS = ("organism", "taxonomy_id", "uniprot")


def reannotate(cache, pdb_id, sha256, entities):
    """Give the chains of a cached entry the organisms and accessions in `entities`, {entity id: {...}}. Returns how many
    changed, or None if the entry was built from another file than the one with this checksum."""
    meta = read_meta(cache, "t1", pdb_id)
    if not meta or meta["source"]["sha256"] != sha256:
        return None
    n = 0
    for c in meta["chains"]:
        new = entities.get(c["entity_id"])
        if new is not None and any(c[k] != new.get(k) for k in ANNOTATIONS):
            c.update({k: new.get(k) for k in ANNOTATIONS})
            n += 1
    if n:
        def dump(p):
            with open(p, "w") as f:
                json.dump(meta, f)
        _write_atomic(paths(cache, "t1", pdb_id)[1], dump)
    return n


def to_table(columns, schema):
    return pa.Table.from_pydict(columns, schema=schema)
