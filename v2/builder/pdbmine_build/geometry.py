"""Per-residue geometry (tier 1) from a single-conformation, single-model structure."""
import math
import os

import gemmi

from .conformers import emit, residue_flags, residue_key
from .defs import CHI_ATOMS, PEPTIDE_BOND_MAX, SYMMETRIC_CHI

RES_T1_FIELDS = [
    "pdb_id", "model", "label_asym_id", "auth_asym_id", "entity_id", "label_seq", "auth_seq_id", "ins_code",
    "altloc", "n_conformers", "is_first_conformer", "is_major_conformer", "conformer_occupancy", "microheterogeneity",
    "resname", "aa", "is_modified", "phi", "psi", "omega", "chi1", "chi2", "chi3", "chi4", "bfactor", "occupancy",
    "n_x", "n_y", "n_z", "ca_x", "ca_y", "ca_z", "c_x", "c_y", "c_z", "o_x", "o_y", "o_z",
]

# Modified residue -> letter of its parent in the PDB's chemical dictionary; written by tools/make_parents.py
with open(os.path.join(os.path.dirname(__file__), "parents.tsv")) as f:
    PARENTS = dict(line.split() for line in f)


def deg(rad):
    return None if rad is None or math.isnan(rad) else math.degrees(rad)


def peptide_bonded(r1, r2):
    c = r1.find_atom("C", "*")
    n = r2.find_atom("N", "*")
    return c is not None and n is not None and c.pos.dist(n.pos) <= PEPTIDE_BOND_MAX


def chi_angles(res):
    out = [None, None, None, None]
    for i, names in enumerate(CHI_ATOMS.get(res.name, ())):
        atoms = [res.find_atom(n, "*") for n in names]
        if any(a is None for a in atoms):
            break  # later chi angles need the earlier atoms
        v = math.degrees(gemmi.calculate_dihedral(*[a.pos for a in atoms]))
        if (res.name, i + 1) in SYMMETRIC_CHI:
            v = (v + 90.0) % 180.0 - 90.0
        out[i] = v
    return out


def one_letter(name, comp_type):
    """(code, is_modified). Modified L residues map to their parent; D residues and unknowns to X."""
    if "D-PEPTIDE" in comp_type.get(name, ""):
        return "X", True
    if name in PARENTS:
        return PARENTS[name], True
    t = gemmi.find_tabulated_residue(name)
    if t is not None and t.is_amino_acid():
        code = t.one_letter_code
        if code.strip() and code.upper() != "X":
            return code.upper(), not t.is_standard()
    return "X", True


def protein_polymers(model):
    for chain in model:
        poly = chain.get_polymer()
        if len(poly) and poly.check_polymer_type() == gemmi.PolymerType.PeptideL:
            yield chain, poly


def residue_rows(pdb_id, model_num, struct, label, chosen, info, comp_type, rows):
    """Append rows for the residues emitted in this conformation pass. Returns emitted keys."""
    emitted = []
    for chain, poly in protein_polymers(struct[0]):
        n = len(poly)
        for i in range(n):
            res = poly[i]
            key = residue_key(res)
            ch_label = chosen.get(key, "")
            if not emit(key, label, ch_label, info):
                continue
            prev = poly[i - 1] if i > 0 and peptide_bonded(poly[i - 1], res) else None
            nxt = poly[i + 1] if i + 1 < n and peptide_bonded(res, poly[i + 1]) else None
            phi, psi = gemmi.calculate_phi_psi(prev, res, nxt)
            omega = gemmi.calculate_omega(res, nxt) if nxt is not None else float("nan")
            aa, modified = one_letter(res.name, comp_type)
            ca = res.find_atom("CA", "*")
            bb = []
            for an in ("N", "CA", "C", "O"):
                at = res.find_atom(an, "*")
                bb += [at.pos.x, at.pos.y, at.pos.z] if at is not None else [None, None, None]
            flags = residue_flags(key, ch_label, info)
            vals = [pdb_id, model_num, res.subchain, chain.name, res.entity_id, res.label_seq, res.seqid.num,
                    res.seqid.icode.strip() or None,
                    flags["altloc"], flags["n_conformers"], flags["is_first_conformer"], flags["is_major_conformer"],
                    flags["conformer_occupancy"], flags["microheterogeneity"],
                    res.name, aa, modified, deg(phi), deg(psi), deg(omega), *chi_angles(res),
                    ca.b_iso if ca else None, ca.occ if ca else None, *bb]
            for k, v in zip(RES_T1_FIELDS, vals):
                rows[k].append(v)
            emitted.append((res.subchain, res.label_seq, flags["altloc"]))
    return emitted
