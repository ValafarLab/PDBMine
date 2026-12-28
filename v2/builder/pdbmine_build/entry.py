"""Process one PDB entry: tier 1 (geometry + metadata) and tier 2 (DSSP)."""
import os
import shutil
import tempfile
import time

import gemmi

from .conformers import altloc_info, make_conformer
from .dssp import run_dssp
from .geometry import RES_T1_FIELDS, protein_polymers, residue_rows
from .metadata import entity_annotations, entry_metadata


def pdb_id_from_path(path):
    return os.path.basename(path).split(".")[0].upper()


def load(path):
    block = gemmi.cif.read(path).sole_block()
    st = gemmi.make_structure_from_block(block)
    st.setup_entities()
    return block, st


def empty_template(st):
    t = st.clone()
    for i in range(len(t) - 1, -1, -1):
        del t[i]
    return t


def passes(model):
    info, labels = altloc_info(model)
    return info, [None] + labels


def tier1(path):
    """Returns (entry_row, chain_rows, residue_columns, stats)."""
    t0 = time.perf_counter()
    pdb_id = pdb_id_from_path(path)
    block, st = load(path)
    ann, comp_type = entity_annotations(block)
    entry = entry_metadata(block, pdb_id, len(st))
    template = empty_template(st)
    rows = {k: [] for k in RES_T1_FIELDS}
    chains = {}
    n_passes = 0
    for model in st:
        info, labels = passes(model)
        for label in labels:
            struct, chosen = make_conformer(template, model, label)
            residue_rows(pdb_id, model.num, struct, label, chosen, info, comp_type, rows)
            n_passes += 1
            if label is None:
                for chain, poly in protein_polymers(struct[0]):
                    asym = poly.subchain_id()
                    if asym in chains:
                        continue
                    ent = st.get_entity_of(poly)
                    a = ann.get(poly[0].entity_id, {})
                    chains[asym] = {
                        "pdb_id": pdb_id, "label_asym_id": asym, "auth_asym_id": chain.name,
                        "entity_id": poly[0].entity_id, "organism": a.get("organism"),
                        "taxonomy_id": a.get("taxonomy_id"), "uniprot": a.get("uniprot"),
                        "seqres": gemmi.one_letter_code(ent.full_sequence) if ent else None,
                        "seqres_len": len(ent.full_sequence) if ent else None,
                        "n_observed": len(poly),
                    }
    entry["n_conformer_passes"] = n_passes
    stats = {"seconds": time.perf_counter() - t0, "n_rows": len(rows["pdb_id"])}
    return entry, list(chains.values()), rows, stats


T2_FIELDS = ["pdb_id", "model", "label_asym_id", "label_seq", "altloc", "ss", "acc"]


def tier2(path, dssp_bin="mkdssp", timeout=3600):
    """DSSP for every model and conformation pass. Returns (columns, error or None, stats)."""
    t0 = time.perf_counter()
    pdb_id = pdb_id_from_path(path)
    _, st = load(path)
    template = empty_template(st)
    out = {k: [] for k in T2_FIELDS}
    errors = []
    tmpdir = tempfile.mkdtemp(prefix="pdbmine_dssp_")
    try:
        for model in st:
            info, labels = passes(model)
            if not any(True for _ in protein_polymers(model)):
                continue
            for label in labels:
                struct, chosen = make_conformer(template, model, label)
                # The residues this pass owns, by the same rule tier 1 uses (geometry is cheap next to DSSP)
                scratch = {k: [] for k in RES_T1_FIELDS}
                owned = residue_rows(pdb_id, model.num, struct, label, chosen, info, {}, scratch)
                if not owned:
                    continue
                try:
                    d = run_dssp(struct, tmpdir, dssp_bin, timeout)
                except Exception as e:  # keep the entry; tier-2 values stay null for this pass
                    errors.append(f"model {model.num} pass {label or 'first'}: {e}"[:300])
                    d = {}
                for asym, seq, alt in owned:
                    ss, acc = d.get((asym, seq), (None, None)) if seq is not None else (None, None)
                    for k, v in zip(T2_FIELDS, (pdb_id, model.num, asym, seq, alt, ss, acc)):
                        out[k].append(v)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    stats = {"seconds": time.perf_counter() - t0, "n_rows": len(out["pdb_id"])}
    return out, ("; ".join(errors) or None), stats
