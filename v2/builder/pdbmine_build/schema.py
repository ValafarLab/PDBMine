"""Arrow schemas for the cache and the published dataset."""
import pyarrow as pa

F32 = pa.float32()
STR = pa.string()

RES_T1 = pa.schema([
    ("pdb_id", STR), ("model", pa.int16()), ("label_asym_id", STR), ("auth_asym_id", STR), ("entity_id", STR),
    ("label_seq", pa.int32()), ("auth_seq_id", pa.int32()), ("ins_code", STR),
    ("altloc", STR), ("n_conformers", pa.int8()), ("is_first_conformer", pa.bool_()),
    ("is_major_conformer", pa.bool_()), ("conformer_occupancy", F32), ("microheterogeneity", pa.bool_()),
    ("resname", STR), ("aa", STR), ("is_modified", pa.bool_()),
    ("phi", F32), ("psi", F32), ("omega", F32), ("chi1", F32), ("chi2", F32), ("chi3", F32), ("chi4", F32),
    ("bfactor", F32), ("occupancy", F32),
    *[(f"{a}_{c}", F32) for a in ("n", "ca", "c", "o") for c in "xyz"],
])

RES_T2 = pa.schema([
    ("pdb_id", STR), ("model", pa.int16()), ("label_asym_id", STR), ("label_seq", pa.int32()), ("altloc", STR),
    ("ss", STR), ("acc", F32),
])

JOIN_KEYS = ["pdb_id", "model", "label_asym_id", "label_seq", "altloc"]

ENTRY = pa.schema([
    ("pdb_id", STR), ("method", STR), ("resolution", F32), ("r_free", F32), ("r_work", F32),
    ("deposition_date", STR), ("initial_release_date", STR), ("latest_revision_date", STR),
    ("n_models", pa.int16()), ("n_conformer_passes", pa.int32()), ("title", STR),
    ("pdb_last_modified", STR), ("tier2_status", STR), ("dssp_error", STR),
])

CHAIN = pa.schema([
    ("pdb_id", STR), ("label_asym_id", STR), ("auth_asym_id", STR), ("entity_id", STR),
    ("organism", STR), ("taxonomy_id", STR), ("uniprot", STR), ("seqres", STR),
    ("seqres_len", pa.int32()), ("n_observed", pa.int32()),
    *[(f"cluster_{p}", pa.int32()) for p in (30, 50, 70, 90, 95, 100)],
])
