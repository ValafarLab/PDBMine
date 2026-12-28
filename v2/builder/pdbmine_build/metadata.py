"""Entry, entity and chemical-component metadata read straight from the mmCIF block."""
import gemmi


def cif_str(v):
    if v is None:
        return None
    s = gemmi.cif.as_string(v)
    return None if s in ("", "?", ".") else s


def cif_float(v):
    s = cif_str(v)
    try:
        return float(s) if s is not None else None
    except ValueError:
        return None


def first_val(block, tag):
    vals = list(block.find_values(tag))
    return vals[0] if vals else None


def table_rows(block, prefix, cols):
    t = block.find(prefix, cols)
    return [[cif_str(row[i]) for i in range(len(cols))] for row in t] if t else []


def revision_dates(block):
    return sorted(d for d in (cif_str(v) for v in block.find_values("_pdbx_audit_revision_history.revision_date")) if d)


def entry_metadata(block, pdb_id, n_models):
    methods = sorted({m for m in (cif_str(v) for v in block.find_values("_exptl.method")) if m})
    res = cif_float(first_val(block, "_refine.ls_d_res_high"))
    if res is None:
        res = cif_float(first_val(block, "_em_3d_reconstruction.resolution"))
    if res is None:
        res = cif_float(first_val(block, "_reflns.d_resolution_high"))
    revs = revision_dates(block)
    return {
        "pdb_id": pdb_id,
        "method": ";".join(methods) or None,
        "resolution": res,
        "r_free": cif_float(first_val(block, "_refine.ls_R_factor_R_free")),
        "r_work": cif_float(first_val(block, "_refine.ls_R_factor_R_work")),
        "deposition_date": cif_str(first_val(block, "_pdbx_database_status.recvd_initial_deposition_date")),
        "initial_release_date": revs[0] if revs else None,
        "latest_revision_date": revs[-1] if revs else None,
        "n_models": n_models,
        "title": cif_str(first_val(block, "_struct.title")),
    }


def entity_annotations(block):
    """entity_id -> {organism, taxonomy_id, uniprot}, and chem_comp id -> upper-case type."""
    ann = {}
    for pre, name_tag, tax_tag in (
        ("_entity_src_gen.", "pdbx_gene_src_scientific_name", "pdbx_gene_src_ncbi_taxonomy_id"),
        ("_entity_src_nat.", "pdbx_organism_scientific", "pdbx_ncbi_taxonomy_id"),
        ("_pdbx_entity_src_syn.", "organism_scientific", "ncbi_taxonomy_id"),
    ):
        for ent, name, tax in table_rows(block, pre, ["entity_id", "?" + name_tag, "?" + tax_tag]):
            a = ann.setdefault(ent, {})
            a.setdefault("organism", name)
            a.setdefault("taxonomy_id", tax)
    for ent, db, acc in table_rows(block, "_struct_ref.", ["entity_id", "db_name", "pdbx_db_accession"]):
        if db == "UNP":
            ann.setdefault(ent, {}).setdefault("uniprot", acc)
    comp_type = {cid: (ctype or "").upper() for cid, ctype in table_rows(block, "_chem_comp.", ["id", "type"])}
    return ann, comp_type
