"""Downstream selection from a release: date cutoff, exclusions, conformation choice.

The release always holds everything; these filters only shape what a user takes out.
"""
import json
import os

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

CONFORMERS = ("first", "major", "all")


def read_ids(path):
    ids = set()
    with open(path) as f:
        for line in f:
            tok = line.split("#")[0].strip().upper()
            if tok:
                ids.add(tok)
    return ids


def select_entries(release, cutoff=None, cutoff_field="release", exclude=()):
    """PDB IDs kept by the date cutoff (strictly before) and exclusion list."""
    e = pq.read_table(os.path.join(release, "entries.parquet"),
                      columns=["pdb_id", "initial_release_date", "deposition_date"])
    mask = pa.array([True] * e.num_rows)
    if cutoff:
        col = "initial_release_date" if cutoff_field == "release" else "deposition_date"
        d = e[col]
        # No date -> cannot show it predates the cutoff -> excluded
        mask = pc.and_(mask, pc.fill_null(pc.less(d, pa.scalar(cutoff)), False))
    if exclude:
        mask = pc.and_(mask, pc.invert(pc.is_in(e["pdb_id"], value_set=pa.array(sorted(exclude)))))
    return e.filter(mask)["pdb_id"]


def conformer_filter(mode):
    if mode == "first":
        return ds.field("is_first_conformer")
    if mode == "major":
        return ds.field("is_major_conformer")
    if mode == "all":
        return None
    raise ValueError(f"conformers must be one of {CONFORMERS}")


def export(release, out, cutoff=None, cutoff_field="release", exclude_file=None, conformers="first", columns=None):
    exclude = read_ids(exclude_file) if exclude_file else set()
    keep = select_entries(release, cutoff, cutoff_field, exclude)
    flt = ds.field("pdb_id").isin(keep)
    cf = conformer_filter(conformers)
    if cf is not None:
        flt = flt & cf
    dset = ds.dataset(os.path.join(release, "residues"), format="parquet")
    os.makedirs(out, exist_ok=True)
    scanner = dset.scanner(filter=flt, columns=columns)
    with pq.ParquetWriter(os.path.join(out, "residues.parquet"), scanner.projected_schema, compression="zstd") as w:
        n = 0
        for batch in scanner.to_batches():
            if batch.num_rows:
                w.write_batch(batch)
                n += batch.num_rows
    for name in ("entries", "chains"):
        t = pq.read_table(os.path.join(release, f"{name}.parquet"))
        pq.write_table(t.filter(pc.is_in(t["pdb_id"], value_set=keep)), os.path.join(out, f"{name}.parquet"))
    with open(os.path.join(release, "build_info.json")) as f:
        info = json.load(f)
    sel = {"source_release": info.get("release"), "cutoff": cutoff, "cutoff_field": cutoff_field if cutoff else None,
           "excluded_ids": sorted(exclude), "conformers": conformers, "n_entries": len(keep), "n_residue_rows": n}
    with open(os.path.join(out, "selection.json"), "w") as f:
        json.dump(sel, f, indent=2)
    return sel
