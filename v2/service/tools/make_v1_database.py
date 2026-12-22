"""Write a v2 release (first conformations) in v1's Database.dat format.

Only for comparing the two services on identical data. v1's format has one-character chain names and
one residue list per chain for all models, so entries that do not fit are left out.

Usage: python make_v1_database.py RELEASE OUT.dat
"""
import glob
import math
import os
import struct
import sys
from collections import defaultdict

import pyarrow.parquet as pq

release, out = sys.argv[1:3]
entries = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
for f in sorted(glob.glob(os.path.join(release, "residues", "*.parquet"))):
    t = pq.read_table(f, columns=["pdb_id", "auth_asym_id", "model", "label_seq", "aa", "phi", "psi",
                                  "is_first_conformer"], filters=[("is_first_conformer", "=", True)])
    for r in t.to_pylist():
        entries[r["pdb_id"]][r["auth_asym_id"]][r["model"]].append((r["label_seq"], r["aa"], r["phi"], r["psi"]))


def tenths(x):
    if x is None or math.isnan(x):
        return 3600
    return round(round(x * 100) / 10)      # by way of hundredths, as the index does


def layout(rows):
    seq, ang, prev = [], [], None
    for n, aa, phi, psi in sorted(rows):
        if prev is not None and n != prev + 1:
            seq.append("-"), ang.append((5000, 5000))
        seq.append(aa), ang.append((tenths(phi), tenths(psi)))
        prev = n
    return "".join(seq), ang


pdbs, chains, residues, angles, sets, skipped = [], [], [], [], defaultdict(list), []
n_res = n_ang = 0
for pdb in sorted(entries):
    laid = {c: [layout(m) for _, m in sorted(ms.items())] for c, ms in sorted(entries[pdb].items())}
    if any(len(c) != 1 or len({s for s, _ in ms}) != 1 for c, ms in laid.items()):
        skipped.append(pdb)
        continue
    pdbs.append(struct.pack("<4sII", pdb.encode(), len(laid), len(chains)))
    for c, ms in laid.items():
        seq = ms[0][0]
        for i, aa in enumerate(seq):
            sets[i, aa].append(len(chains))
        chains.append(struct.pack("<4sI1sBHHHQQ", pdb.encode(), len(pdbs) - 1, c.encode(), 0, len(ms), len(seq),
                                  len(seq), n_ang, n_res))
        residues.append(seq)
        n_res += len(seq)
        for _, ang in ms:
            angles += [struct.pack("<HH", p + 3600, q + 3600) for p, q in ang]
            n_ang += len(ang)
jump, members = [], []
for (i, aa), s in sorted(sets.items()):
    jump.append(struct.pack("<1sBHIQ", aa.encode(), 0, i, len(s), len(members)))
    members += s
sections = [("JumpTable", 16, jump), ("SetMembers", 4, [struct.pack("<I", m) for m in members]), ("PDBData", 12, pdbs),
            ("Chains", 32, chains), ("Dihedrals", 4, angles), ("Residues", 1, [r.encode() for r in residues])]
with open(out, "wb") as f:
    f.write(struct.pack("<8s3B1sHH", b"AngleDat", 3, 0, 1, b"L", 32, len(sections)).ljust(32, b"\0"))
    start = 32 + 32 * len(sections)
    for i, (label, size, items) in enumerate(sections):
        n = n_res if label == "Residues" else len(items)
        f.write(struct.pack("<16sHHIQ", label.encode(), i, size, n, start))
        start += n * size
    for _, _, items in sections:
        f.write(b"".join(items))
print(f"{len(pdbs)} entries, {len(chains)} chains, {n_res} residues; {len(skipped)} left out: {' '.join(skipped)}")
