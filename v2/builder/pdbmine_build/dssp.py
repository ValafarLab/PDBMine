"""Secondary structure and accessibility (tier 2) with DSSP 4 on mmCIF."""
import os
import shutil
import subprocess

import gemmi

from .metadata import table_rows


def dssp_version(dssp_bin="mkdssp"):
    exe = shutil.which(dssp_bin)
    if not exe:
        return None
    out = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.splitlines()
    return out[0].strip() if out else None


def run_dssp(struct, tmpdir, dssp_bin="mkdssp", timeout=3600):
    """DSSP on a one-model structure. Returns {(label_asym_id, label_seq): (ss, accessibility)}."""
    inp = os.path.join(tmpdir, "m.cif")
    out = os.path.join(tmpdir, "m.dssp.cif")
    for p in (inp, out):
        if os.path.exists(p):
            os.remove(p)
    struct.make_mmcif_document().write_file(inp)
    r = subprocess.run([dssp_bin, "--output-format", "mmcif", "--calculate-accessibility", inp, out],
                       capture_output=True, text=True, timeout=timeout or None)
    if r.returncode != 0 or not os.path.exists(out):
        msg = (r.stderr.strip().splitlines() or ["no output"])[-1]
        raise RuntimeError(f"dssp exit {r.returncode}: {msg[:200]}")
    block = gemmi.cif.read(out).sole_block()
    res = {}
    for asym, seq, ss, acc in table_rows(block, "_dssp_struct_summary.",
                                         ["label_asym_id", "label_seq_id", "secondary_structure", "?accessibility"]):
        if seq is None:
            continue
        try:
            acc_v = float(acc) if acc is not None else None
        except ValueError:
            acc_v = None
        res[(asym, int(seq))] = (ss or "-", acc_v)
    return res
