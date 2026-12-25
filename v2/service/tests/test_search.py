"""The index and search are checked against a plain scan of the release's Parquet files."""
import glob
import os
import random
from collections import Counter, defaultdict

import numpy as np
import pyarrow.parquet as pq
import pytest

from pdbmine_service.index import DECODE, SS_CODES
from pdbmine_service.search import ANGLES, BadRequest, Filters, Matches, parse_sequence


@pytest.fixture(scope="module")
def rows(release):
    out = []
    for f in sorted(glob.glob(os.path.join(release, "residues", "*.parquet"))):
        out += pq.read_table(f).to_pylist()
    return out


@pytest.fixture(scope="module")
def runs(rows):
    """{(pdb, asym, model): {label_seq: {label: row}}}, first conformation under None too."""
    d = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        pos = d[r["pdb_id"], r["label_asym_id"], r["model"]][r["label_seq"]]
        pos[r["altloc"]] = r
        if r["is_first_conformer"]:
            pos[None] = r
        if r["is_major_conformer"]:
            pos["major"] = r
    return d


def scan(runs, seq, mode):
    """Brute force: every window of consecutive sequence positions, every conformation."""
    w, out = len(seq), Counter()
    for key, res in runs.items():
        for start in res:
            win = [res.get(start + j) for j in range(w)]
            if None in win:
                continue
            if mode == "major":
                if "".join(p["major"]["aa"] for p in win) == seq:
                    out[key + (start, "major")] += 1
                continue
            if "".join(p[None]["aa"] for p in win) == seq:
                out[key + (start, "first")] += 1
            if mode == "all":
                labels = {k for p in win for k, r in p.items() if k not in (None, "major") and not r["is_first_conformer"]}
                for lab in labels:
                    use = [p[lab] if lab in p and not p[lab]["is_first_conformer"] else p[None] for p in win]
                    if "".join(r["aa"] for r in use) == seq:
                        out[key + (start, lab)] += 1
    return out


def found(s, seq, mode):
    m = s.find(seq, Filters(conformers=mode))
    lab, _, _ = s.numbering(m, len(seq))
    out = Counter()
    for i in range(len(m)):
        c = s.a["run_chain"][m.run[i]]
        conf = {-1: "first", -2: "major"}.get(int(m.conf[i])) or s.labels[m.conf[i]].decode()
        out[(str(s.ix.entry_ids[s.a["chain_entry"][c]]), s.a["chain_label"][c].decode(), int(s.a["run_model"][m.run[i]]),
             int(lab[i, 0]), conf)] += 1
    return out


def queries(runs, n=60):
    rng, keys, out = random.Random(20261222), sorted(runs), []
    while len(out) < n:
        res = runs[rng.choice(keys)]
        w, start = rng.choice([1, 2, 3, 5, 7, 11, 12, 13, 20]), rng.choice(sorted(res))
        win = [res.get(start + j) for j in range(w)]
        if None not in win:
            out.append("".join(rng.choice(list(p.values()))["aa"] for p in win))
    return out


@pytest.mark.parametrize("mode", ["first", "major", "all"])
def test_find_equals_scan(s, runs, mode):
    # windows around every residue whose alternate has another residue type, plus random ones
    het = []
    for res in runs.values():
        for start, p in res.items():
            if len({r["aa"] for r in p.values()}) > 1:
                for r in p.values():
                    left, right = res.get(start - 1), res.get(start + 1)
                    het.append((left[None]["aa"] if left else "") + r["aa"] + (right[None]["aa"] if right else ""))
    assert het
    for seq in queries(runs) + het:
        assert found(s, seq, mode) == scan(runs, seq, mode), seq


def test_every_value_survives(s, rows, ix):
    """Each stored value comes back, for first and alternate conformations."""
    a = ix.a
    n_first = 0
    by_key = {(r["pdb_id"], r["label_asym_id"], r["model"], r["label_seq"], r["altloc"]): r for r in rows}
    run_of = np.repeat(np.arange(len(a["run_start"])), a["run_len"])
    pos = np.concatenate([np.arange(b, b + n) for b, n in zip(a["run_start"], a["run_len"])])
    keep = a["aa"][pos] > 1
    pos, run_of = pos[keep], run_of[keep]
    everything = Matches(pos, np.full(len(pos), -1, np.int16), run_of)
    alt = Matches(s.alt_pos, s.alt_code, np.searchsorted(a["run_start"], s.alt_pos, "right") - 1)
    for m in (everything, alt):
        lab, auth, ins = (x[:, 0] for x in s.numbering(m, 1))
        conf, cocc = (x[:, 0] for x in s.conformations(m, 1))
        aa, names, ss = DECODE[s.read("aa", m, 1)[:, 0]], s.resnames(m, 1)[:, 0], s.read("ss", m, 1)[:, 0]
        rsa = s.rsa(m, 1)[:, 0]
        vals = {k: s.values(k, m, 1)[:, 0] for k in (*ANGLES, "acc", "bfactor", "occupancy")}
        for i in range(len(m)):
            c = a["run_chain"][m.run[i]]
            r = by_key.pop((str(ix.entry_ids[a["chain_entry"][c]]), a["chain_label"][c].decode(),
                            int(a["run_model"][m.run[i]]), int(lab[i]), str(conf[i])))
            assert (auth[i], ins[i] or None, aa[i], names[i]) == (r["auth_seq_id"], r["ins_code"], r["aa"], r["resname"])
            assert SS_CODES[ss[i]] == (r["ss"] or "\0")
            for k, tol in [(k, 0.0051) for k in ANGLES] + [("acc", 0.051), ("bfactor", 0), ("occupancy", 6e-5)]:
                if r[k] is None or np.isnan(r[k]):
                    assert np.isnan(vals[k][i]), (k, r)
                else:
                    assert abs(vals[k][i] - r[k]) <= tol, (k, r)
            if r["rsa"] is not None:
                assert abs(rsa[i] - r["rsa"]) < 1e-3
            if r["conformer_occupancy"] is not None:
                assert abs(cocc[i] - r["conformer_occupancy"]) < 6e-5
        n_first += len(m)
    assert not by_key and n_first == len(rows)


def test_filters(s, release):
    ent = {e["pdb_id"]: e for e in pq.read_table(os.path.join(release, "entries.parquet")).to_pylist()}
    ch = pq.read_table(os.path.join(release, "chains.parquet")).to_pylist()

    def ids(**kw):
        m = s.find("AL", Filters(**kw))
        c = s.a["run_chain"][m.run]
        return {str(x) for x in s.ix.entry_ids[s.a["chain_entry"][c]]}, m, c
    everything = ids()[0]
    for fld, col in (("release", "initial_release_date"), ("deposition", "deposition_date")):
        assert ids(before="2010-01-01", date_field=fld)[0] == {i for i in everything if ent[i][col] < "2010-01-01"}
    # strictly before
    day = sorted(ent[i]["initial_release_date"] for i in everything)[len(everything) // 2]
    assert ids(before=day)[0] == {i for i in everything if ent[i]["initial_release_date"] < day}
    assert ids(max_resolution=2.0)[0] == {i for i in everything if ent[i]["resolution"] and ent[i]["resolution"] <= 2.0}
    assert ids(max_r_free=0.25)[0] == {i for i in everything if ent[i]["r_free"] and ent[i]["r_free"] <= 0.25}
    method = ent[sorted(everything)[0]]["method"]
    assert ids(methods=(method.lower(),))[0] == {i for i in everything if ent[i]["method"] == method}
    gone = sorted(everything)[0]
    assert ids(exclude_ids=(gone.lower(), "ZZZZ"))[0] == everything - {gone}
    assert ids(include_ids=(gone,))[0] == {gone}
    # identity-based exclusion drops all chains sharing a cluster with the excluded entry
    bad = {c["cluster_30"] for c in ch if c["pdb_id"] == gone} - {None}
    _, _, c = ids(exclude_ids=(gone,), exclude_identity=30)
    assert not bad & set(s.a["chain_cluster30"][c].tolist())
    # one chain per cluster, and no cluster lost
    _, m0, c0 = ids()
    _, m1, c1 = ids(nonredundant=30)
    cl = s.a["chain_cluster30"]
    assert set(cl[c0]) == set(cl[c1])
    per = defaultdict(set)
    for r, c in zip(m1.run, c1):
        per[cl[c]].add(int(r))
    assert all(len(v) == 1 for k, v in per.items() if k >= 0)
    # clusters over two sets of matches; a chain in no cluster counts as its own
    two = [m0, s.find("GK", Filters())]
    found = {int(c) for m in two for c in s.a["run_chain"][m.run]}
    assert s.distinct(two, 30) == len({("cluster", int(cl[c])) if cl[c] >= 0 else ("chain", c) for c in found})
    nmr = [len(s.find("TLTG", Filters(models=m, include_ids=("1D3Z",)))) for m in ("first", "all")]
    assert nmr[0] > 0 and nmr[1] == 10 * nmr[0]      # 1D3Z has ten models
    m = s.find("AL", Filters(max_bfactor=20.0, min_occupancy=1.0, exclude_modified=True))
    assert 0 < len(m) < len(m0)
    assert (s.values("bfactor", m, 2) <= 20).all() and (s.values("occupancy", m, 2) == 1).all()


def test_density_counts_every_pair(s):
    m = s.find("GA")
    h = s.density(s.angle("phi", m, 1), s.angle("psi", m, 1))
    phi, psi = s.values("phi", m, 2)[:, 1], s.values("psi", m, 2)[:, 1]
    ok = ~np.isnan(phi) & ~np.isnan(psi)
    assert h.shape == (72, 72) and h.sum() == ok.sum() > 0
    want, _, _ = np.histogram2d(psi[ok], phi[ok], bins=72, range=[[-180, 180], [-180, 180]])
    assert abs(want - h).sum() <= 4      # only values rounded onto a bin edge may move


def test_bad_input(s):
    for text, n in (("", 1), ("AL-V", 1), ("ALAV", 3), ("AAA", 2)):
        with pytest.raises(BadRequest):
            parse_sequence(text, n)
    assert parse_sequence("ala gly\nXYZ", 3) == "AGX"
    for kw in ({"before": "May 2022"}, {"conformers": "best"}, {"nonredundant": 42}, {"methods": ("magic",)}):
        with pytest.raises(BadRequest):
            s.find("AL", Filters(**kw))
