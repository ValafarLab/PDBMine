"""The download of PDBMine 1: a tar with one small file per match, in v1's layout and number format.

It holds phi and psi to one decimal, and 360 where an angle is undefined.
"""
import csv
import io
import tarfile

import numpy as np

UNDEFINED = 3600          # tenths of a degree


def tenths(raw):
    """Stored angles (hundredths, null = -32768) -> tenths of a degree."""
    v = raw.astype(np.int32)
    out = np.rint(v / 10).astype(np.int16)
    out[v == -32768] = UNDEFINED
    return out


_NUM = {}


def _num(t):
    s = _NUM.get(t)
    if s is None:
        s = _NUM[t] = f"{t / 10:.1f}"
    return s


def _csv(rows):
    f = io.StringIO()
    csv.writer(f, lineterminator="\n").writerows(rows)
    return f.getvalue().encode()


def _model_csv(letters, phi, psi):
    return _csv([("Residue", "Phi", "Psi"), *((a, _num(x), _num(y)) for a, x, y in zip(letters, phi, psi))])


def _add(tar, name, data):
    h = tarfile.TarInfo(name)
    h.size, h.mode = len(data), 0o600
    tar.addfile(h, io.BytesIO(data))


def frame_matches(s, m, w):
    """One window's matches in v1's order: (chain tag names, tag number of each match, phi, psi)."""
    a = s.a
    m = m[np.lexsort((m.run, m.pos - a["run_start"][m.run]))]
    chains, code = np.unique(a["run_chain"][m.run], return_inverse=True)
    tags = [f"{s.ix.entry_ids[a['chain_entry'][c]]}_{a['chain_auth'][c].decode()}" for c in chains]
    return tags, code.astype(np.int32), tenths(s.read("phi", m, w)), tenths(s.read("psi", m, w))


def write_tar(path, frames):
    """frames: (name, fragment, first residue, tag of each match, phi, psi), in tenths."""
    residues = {}
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as tar:
        for name, frag, first, tags, phi, psi in frames:
            seen, summary = {}, []
            for i in sorted(range(len(tags)), key=tags.__getitem__):
                pdb, chain = tags[i].split("_", 1)
                n = seen[tags[i]] = seen.get(tags[i], -1) + 1
                row = [pdb, chain, f"{n:02d}", *frag]
                summary.append(row + [_num(v) for xy in zip(phi[i], psi[i]) for v in xy])
                for j, a in enumerate(frag):
                    residues.setdefault(f"{first + j:03d}_{a}", []).append(row + [_num(phi[i][j]), _num(psi[i][j])])
                _add(tar, f"fragment_data/{name}/{tags[i]}_{n:02d}.csv", _model_csv(frag, phi[i], psi[i]))
            _add(tar, f"fragment_data/{name}_summary.csv", _csv(summary))
        for key in sorted(residues):
            _add(tar, f"residue_data/{key}.csv", _csv(residues[key]))
