"""Alternate conformations (altlocs) and microheterogeneity.

PDBMine v2 stores every conformation. For each model the builder makes one
single-conformation structure per pass:

  * the default pass (label None): every residue uses its *first* conformation
    in file order. This matches v1 (and DSSP's own choice) and is the default
    view downstream.
  * one pass per altloc label L seen in the model: residues that have L use L,
    every other residue uses its first conformation. Rows are emitted only for
    the residues that actually have L (and where L is not already their first),
    so each (residue, conformation) appears exactly once.

Grouping by label (all "B" atoms together) follows the crystallographic
convention that alternates sharing a label belong to the same state; the PDB
does not guarantee it.

Microheterogeneity (two residue types at one position, e.g. SER/THR) appears in
gemmi as consecutive residues with the same sequence id, each with its own
altloc label. The pass for label L picks the variant carrying L.
"""
from collections import OrderedDict


def residue_key(res):
    """Residue position. Uses the subchain (label_asym_id), because a water can reuse the
    author chain and number of a protein residue (8TLW: GLN A 559 and HOH A 559)."""
    return (res.subchain, res.seqid.num, res.seqid.icode)


def _groups(chain):
    """Yield lists of residue indices sharing one sequence position."""
    i, n = 0, len(chain)
    while i < n:
        j = i
        while j + 1 < n and chain[j + 1].seqid.num == chain[i].seqid.num and chain[j + 1].seqid.icode == chain[i].seqid.icode:
            j += 1
        yield list(range(i, j + 1))
        i = j + 1


def altloc_info(model):
    """Per residue position: ordered altloc labels, mean occupancy per label, variant count.

    Returns (info, labels) where labels is the ordered set of labels used in the model.
    """
    info, labels = {}, OrderedDict()
    for chain in model:
        for grp in _groups(chain):
            occ = OrderedDict()
            for k in grp:
                for a in chain[k]:
                    if a.altloc != "\0":
                        occ.setdefault(a.altloc, []).append(a.occ)
            if occ or len(grp) > 1:
                mean = {lab: sum(v) / len(v) for lab, v in occ.items()}
                info[residue_key(chain[grp[0]])] = {
                    "labels": list(occ.keys()),
                    "occ": mean,
                    "n_variants": len(grp),
                }
                for lab in occ:
                    labels[lab] = True
    return info, list(labels)


def make_conformer(template, model, label):
    """One-model copy of `model` reduced to a single conformation.

    Returns (structure, chosen) where chosen maps residue position key ->
    altloc label used ('' when the residue had no altlocs).
    """
    s = template.clone()
    s.add_model(model)
    m = s[0]
    m.num = 1  # DSSP 4 only reads model 1
    chosen = {}
    for chain in m:
        # Walk groups from the end so deletions don't shift indices still to visit.
        for grp in reversed(list(_groups(chain))):
            pick = grp[0]
            if label is not None and len(grp) > 1:
                for k in grp:
                    if any(a.altloc == label for a in chain[k]):
                        pick = k
                        break
            if len(grp) > 1:
                # Atoms without an altloc are shared by every variant at this position, but the
                # file stores each only once (e.g. 1EJG 22: the N sits in the PRO record, not SER).
                kept = chain[pick]
                have = {a.name for a in kept}
                for k in grp:
                    if k == pick:
                        continue
                    for a in chain[k]:
                        if a.altloc == "\0" and a.name not in have:
                            kept.add_atom(a)
                            have.add(a.name)
            for k in reversed(grp):
                if k != pick:
                    del chain[k]
            res = chain[grp[0]]  # the kept variant now sits at the group's first index
            labs = list(OrderedDict.fromkeys(a.altloc for a in res if a.altloc != "\0"))
            target = label if (label is not None and label in labs) else (labs[0] if labs else None)
            if target is not None:
                for i in range(len(res) - 1, -1, -1):
                    if res[i].altloc not in ("\0", target):
                        del res[i]
                for a in res:
                    a.altloc = "\0"
            chosen[residue_key(res)] = target or ""
    _resolve_sequence_variants(s)
    return s, chosen


def _resolve_sequence_variants(s):
    """Microheterogeneous positions are listed as "PRO,SER" in the entity sequence. DSSP keeps
    only the first name and then drops a residue of the other type, so make the sequence name
    the variant this pass kept."""
    picked = {}
    for chain in s[0]:
        for res in chain:
            if res.label_seq is not None:
                picked.setdefault((res.entity_id, res.label_seq), res.name)
    for ent in s.entities:
        seq = list(ent.full_sequence)
        changed = False
        for i, name in enumerate(seq):
            if "," in name:
                seq[i] = picked.get((ent.name, i + 1), name.split(",")[0])
                changed = True
        if changed:
            ent.full_sequence = seq


def residue_flags(key, chosen_label, info):
    """Conformation columns for one emitted residue."""
    i = info.get(key)
    if not i or not i["labels"]:
        return {"altloc": chosen_label, "n_conformers": 1, "is_first_conformer": True,
                "is_major_conformer": True, "conformer_occupancy": None,
                "microheterogeneity": bool(i and i["n_variants"] > 1)}
    labs, occ = i["labels"], i["occ"]
    best = max(occ.values())
    major = next(lab for lab in labs if occ[lab] == best)  # ties -> first in file order
    return {"altloc": chosen_label, "n_conformers": len(labs),
            "is_first_conformer": chosen_label == labs[0],
            "is_major_conformer": chosen_label == major,
            "conformer_occupancy": occ.get(chosen_label),
            "microheterogeneity": i["n_variants"] > 1}


def emit(key, label, chosen_label, info):
    """Should this residue get a row in the pass for `label`?"""
    if label is None:
        return True
    i = info.get(key)
    return bool(i and label in i["labels"] and i["labels"][0] != label and chosen_label == label)
