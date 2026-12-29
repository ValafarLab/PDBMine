"""Tests on small real PDB entries (tests/data):

  1d3z  NMR, 10 models, no altlocs
  7efd  X-ray, altlocs A/B on a stretch of residues
  1ejg  crambin at 0.54 A: altlocs A/B/C, microheterogeneity PRO/SER 22 and LEU/ILE 25
  1aw4  DNA only (no protein rows)
  2rh1  a receptor with T4 lysozyme inside: one chain, two proteins, two organisms
  1rwd  NMR entry that crashed DSSP in the v1 pipeline
"""
import json
import os
import shutil
import sys
from collections import Counter

import pandas as pd
import pyarrow.parquet as pq
import pytest

from pdbmine_build import cache
from pdbmine_build.assemble import assemble
from pdbmine_build.entry import tier1, tier2
from pdbmine_build.export import export
from pdbmine_build.pipeline import run_stage

DATA = os.path.join(os.path.dirname(__file__), "data")
HAVE_DSSP = shutil.which("mkdssp") is not None


def f(pid):
    return os.path.join(DATA, f"{pid}.cif.gz")


def t1_df(pid):
    entry, chains, rows, _ = tier1(f(pid))
    return entry, chains, pd.DataFrame(rows)


KEY = ["model", "label_asym_id", "label_seq"]


def test_nmr_all_models():
    entry, chains, df = t1_df("1d3z")
    assert entry["n_models"] == 10
    assert sorted(df.model.unique()) == list(range(1, 11))
    assert (df.groupby("model").size() == 76).all()
    assert (df.altloc == "").all() and df.is_first_conformer.all() and df.is_major_conformer.all()
    assert entry["method"] == "SOLUTION NMR"
    assert chains[0]["uniprot"] == "P62988" and chains[0]["seqres_len"] == 76


def test_every_conformation_once():
    _, _, df = t1_df("7efd")
    per_pos = df.groupby(KEY).size()
    alt_pos = df[df.n_conformers > 1].groupby(KEY).size()
    assert len(alt_pos) > 0
    assert (alt_pos == 2).all()  # A and B
    assert (per_pos[per_pos.index.isin(alt_pos.index) == False] == 1).all()  # noqa: E712
    # exactly one first and one major row per position
    assert (df.groupby(KEY).is_first_conformer.sum() == 1).all()
    assert (df.groupby(KEY).is_major_conformer.sum() == 1).all()
    first = df[df.is_first_conformer & (df.n_conformers > 1)]
    assert (first.altloc == "A").all()
    assert not df.duplicated(KEY + ["altloc"]).any()
    # conformers really differ somewhere (side chains at least)
    a = df[df.altloc == "A"].set_index(KEY)
    b = df[df.altloc == "B"].set_index(KEY)
    both = a.join(b, rsuffix="_b", how="inner")
    assert ((both.chi1 - both.chi1_b).abs() > 1).any() or ((both.psi - both.psi_b).abs() > 1).any()


def test_microheterogeneity():
    _, _, df = t1_df("1ejg")
    r22 = df[df.auth_seq_id == 22].sort_values("altloc")
    assert list(r22.altloc) == ["A", "B", "C"]
    assert list(r22.resname) == ["PRO", "SER", "SER"]
    assert r22.microheterogeneity.all() and (r22.n_conformers == 3).all()
    assert list(r22.is_first_conformer) == [True, False, False]
    r25 = df[df.auth_seq_id == 25].sort_values("altloc")
    assert list(r25.resname) == ["LEU", "ILE", "ILE"]
    assert set(df.aa[df.auth_seq_id == 22]) == {"P", "S"}


def test_water_reusing_residue_number():
    # 8TLW: GLN A 559 (alternates A/B) and water A 559 share author chain and number
    rows = pd.DataFrame(tier1(f("8tlw"))[2])
    r = rows[(rows.label_asym_id == "A") & (rows.label_seq == 433)]
    assert list(r.altloc) == ["A", "B"]
    assert list(r.is_first_conformer) == [True, False] and r.is_major_conformer.sum() == 1


def test_modified_residues_get_the_letter_of_their_parent():
    from pdbmine_build.geometry import one_letter
    assert [one_letter(n, {}) for n in ("LYS", "MSE", "DM0", "PCA", "SEP")] == [
        ("K", False), ("M", True), ("K", True), ("Q", True), ("S", True)]
    # D residue, unknown residue, beta amino acid: phi and psi cannot be compared with those of a normal residue
    assert [one_letter(n, {"DAL": "D-PEPTIDE LINKING"}) for n in ("DAL", "UNK", "B3K")] == [("X", True)] * 3


def test_relabel_changes_only_the_letters(tmp_path, monkeypatch):
    from pdbmine_build import cli
    c = str(tmp_path)
    run_stage("t1", [f("1ejg"), f("1d3z")], c, 1)
    old, meta = cache.read_table(c, "t1", "1EJG"), cache.read_meta(c, "t1", "1EJG")
    monkeypatch.setattr(cli, "PARENTS", {"THR": "Z"})
    cli.main(["relabel", "--cache", c, "--workers", "2"])
    new = cache.read_table(c, "t1", "1EJG")
    assert new.drop(["aa"]) == old.drop(["aa"]) and new.schema == old.schema and cache.read_meta(c, "t1", "1EJG") == meta
    assert [b if n != "THR" else "T" for n, b in zip(new["resname"].to_pylist(), new["aa"].to_pylist())] == old["aa"].to_pylist()
    assert new["aa"].to_pylist().count("Z") == old["resname"].to_pylist().count("THR") > 0
    assert os.path.exists(tmp_path / "unpublished")         # so that the next update publishes it
    assert cache.relabel(c, "1EJG", {"THR": "Z"}) == 0


FUSION = {"organism": "Homo sapiens, Enterobacteria phage T4", "taxonomy_id": "9606,10665", "uniprot": "P07550,P00720"}


def test_fusion_keeps_every_source():
    c = t1_df("2rh1")[1][0]
    assert {k: c[k] for k in FUSION} == FUSION


@pytest.mark.parametrize("rows, want", [
    ([("Homo sapiens", "9606"), ("Escherichia coli", "562"), ("Homo sapiens", "9606")], ("Homo sapiens, Escherichia coli", "9606,562")),
    ([("S. cerevisiae S288c", "559292"), ("Yeast (strain S288c)", "559292")], ("S. cerevisiae S288c", "559292")),
    ([("Mus musculus, Homo sapiens", "10090, 9606")], ("Mus musculus, Homo sapiens", "10090,9606")),
    ([("Influenza A virus (A/X, H1N1)", "11320")], ("Influenza A virus (A/X, H1N1)", "11320")),
    ([(None, None), ("Homo sapiens", None)], ("Homo sapiens", None)),
    ([(None, "9606")], (None, "9606")),
    ([(None, None)], (None, None))])
def test_sources(rows, want):
    from pdbmine_build.metadata import _sources
    assert _sources(rows) == want


def test_reannotate(tmp_path, monkeypatch):
    """A cache with only the first source of each chain gets the others; nothing else changes."""
    from pdbmine_build import cli
    mirror = tmp_path / "m"
    for x in ("2rh1", "1d3z", "8tlw"):
        os.makedirs(mirror / x[1:3])
        shutil.copy(f(x), mirror / x[1:3])
    caches = [str(tmp_path / x) for x in "ab"]
    run_stage("t1", [f("2rh1"), f("1d3z"), f("8tlw")], caches[0], 1)
    want = {x: cache.read_meta(caches[0], "t1", x) for x in ("2RH1", "1D3Z", "8TLW")}
    pp, mp = cache.paths(caches[0], "t1", "2RH1")
    old = cache.read_meta(caches[0], "t1", "2RH1")
    old["chains"][0].update(organism="Homo sapiens", taxonomy_id="9606", uniprot="P07550")
    with open(mp, "w") as fh:
        json.dump(old, fh)
    shutil.copytree(caches[0], caches[1])
    with open(pp, "rb") as fh:
        residues = fh.read()

    def no_download(*_):
        raise OSError("not needed")
    monkeypatch.setattr(cli, "download_entry", no_download)
    saved = str(tmp_path / "saved.json.gz")
    for _ in range(2):      # the second time from a cache that has them already: the file is as good
        cli.main(["reannotate", "--cache", caches[0], "--mirror", str(mirror), "--save", saved, "--workers", "2"])
    cli.main(["reannotate", "--cache", caches[1], "--use", saved, "--workers", "2"])
    for c in caches:
        assert {x: cache.read_meta(c, "t1", x) for x in want} == want
        assert os.path.exists(os.path.join(c, "unpublished"))
    with open(pp, "rb") as fh:
        assert fh.read() == residues
    assert cache.reannotate(caches[0], "2RH1", "another file", {"1": FUSION}) is None
    os.remove(os.path.join(caches[0], "unpublished"))
    cli.main(["reannotate", "--cache", caches[0], "--use", saved, "--workers", "2"])       # nothing left to change
    assert not os.path.exists(os.path.join(caches[0], "unpublished"))


def test_no_protein():
    entry, chains, df = t1_df("1aw4")
    assert len(df) == 0 and chains == []
    assert entry["n_models"] == 7 and entry["initial_release_date"] == "1998-04-15"


def test_angles_sane():
    _, _, df = t1_df("7efd")
    for c in ("phi", "psi", "omega", "chi1", "chi2", "chi3", "chi4"):
        v = df[c].dropna()
        assert ((v >= -180.0001) & (v <= 180.0001)).all(), c
    # first residue of each chain has no phi, last has no psi
    for _, g in df[df.is_first_conformer].groupby(["model", "label_asym_id"]):
        g = g.sort_values("label_seq")
        assert pd.isna(g.phi.iloc[0]) and pd.isna(g.psi.iloc[-1])
    # folded symmetric chi
    sym = df[df.resname.isin(["ASP", "PHE", "TYR"])].chi2.dropna()
    assert ((sym >= -90) & (sym < 90)).all()


@pytest.mark.skipif(not HAVE_DSSP, reason="mkdssp not installed")
@pytest.mark.parametrize("pid", ["7efd", "1ejg", "1rwd", "1d3z"])
def test_tier2_covers_every_row(pid):
    _, _, df = t1_df(pid)
    cols, err, _ = tier2(f(pid))
    t2 = pd.DataFrame(cols)
    assert err is None
    k = KEY + ["altloc"]
    assert len(t2) == len(df)
    m = df[k].merge(t2, on=k, how="left")
    assert m.ss.notna().all() and m.acc.notna().all()


@pytest.mark.skipif(not HAVE_DSSP, reason="mkdssp not installed")
def test_pipeline_cache_release_export(tmp_path):
    files = [f(p) for p in ("1d3z", "7efd", "1ejg", "1aw4", "1rwd")]
    c, r = str(tmp_path / "cache"), str(tmp_path / "releases")
    os.makedirs(r)
    s1 = run_stage("t1", files, c, 2)
    s2 = run_stage("t2", files, c, 2)
    assert s1["error"] == 0 and s2["error"] == 0 and s1["processed"] == 5
    # second run: everything current, nothing reprocessed
    assert run_stage("t1", files, c, 2)["processed"] == 0
    assert run_stage("t2", files, c, 2)["processed"] == 0
    # a recorded DSSP failure stays cached unless retry_failed is set, which reruns only that entry
    meta_path = cache.paths(c, "t2", "1D3Z")[1]
    with open(meta_path) as fh:
        meta = json.load(fh)
    meta["error"] = "model 1 pass first: dssp exit -9: no output"
    with open(meta_path, "w") as fh:
        json.dump(meta, fh)
    assert run_stage("t2", files, c, 2)["processed"] == 0
    assert run_stage("t2", files, c, 2, retry_failed=True)["processed"] == 1
    assert cache.read_meta(c, "t2", "1D3Z")["error"] is None
    final, info = assemble(c, r, name="test1")
    assert os.path.realpath(os.path.join(r, "current")) == os.path.realpath(final)
    res = pq.read_table(os.path.join(final, "residues")).to_pandas()
    ent = pq.read_table(os.path.join(final, "entries.parquet")).to_pandas()
    assert info["n_entries"] == 5 and len(res) == info["n_residue_rows"]
    assert (ent.tier2_status == "ok").all()
    assert res.ss.notna().all() and res.rsa.notna().any()
    # export: cutoff on release date keeps only entries released before 2000 with protein (1D3Z)
    sel = export(os.path.join(r, "current"), str(tmp_path / "ex"), cutoff="2000-01-01", conformers="first")
    ex = pq.read_table(str(tmp_path / "ex" / "residues.parquet")).to_pandas()
    assert set(ex.pdb_id) == {"1D3Z"} and sel["n_entries"] == 2  # 1AW4 (DNA) kept as an entry, no residues
    # conformer modes
    for mode, check in (("first", "is_first_conformer"), ("major", "is_major_conformer")):
        export(os.path.join(r, "current"), str(tmp_path / mode), conformers=mode)
        d = pq.read_table(str(tmp_path / mode / "residues.parquet")).to_pandas()
        assert d[check].all() and not d.duplicated(["pdb_id"] + KEY).any()
    export(os.path.join(r, "current"), str(tmp_path / "all"), conformers="all")
    assert len(pq.read_table(str(tmp_path / "all" / "residues.parquet"))) == len(res)
    # exclusion list
    (tmp_path / "ex.txt").write_text("# test\n7efd\n")
    export(os.path.join(r, "current"), str(tmp_path / "ex2"), exclude_file=str(tmp_path / "ex.txt"))
    assert "7EFD" not in set(pq.read_table(str(tmp_path / "ex2" / "residues.parquet")).to_pandas().pdb_id)
    # a release that shrinks a lot is refused, current stays
    cache.remove(c, "7EFD")
    cache.remove(c, "1EJG")
    with pytest.raises(RuntimeError, match="release check failed"):
        assemble(c, r, name="test2")
    assert os.path.realpath(os.path.join(r, "current")) == os.path.realpath(final)
    with open(os.path.join(r, "current", "build_info.json")) as fh:
        assert json.load(fh)["release"] == "test1"


def test_counts_match_conformer_rule():
    """Rows = residues (first pass) + residues having each further label."""
    _, _, df = t1_df("1ejg")
    first = df[df.is_first_conformer]
    extra = df[~df.is_first_conformer]
    assert len(first) == first.groupby(KEY).ngroups
    assert Counter(extra.altloc) and set(extra.altloc) <= {"B", "C"}


@pytest.fixture
def web(tmp_path, monkeypatch):
    """The PDB as `update` sees it, with the entries in tests/data."""
    from pdbmine_build import cli
    pdb = {"1D3Z": "a", "7EFD": "a", "1EJG": "a"}

    def fetch(pid, dest):
        return shutil.copy(f(pid.lower()), dest)
    monkeypatch.setattr(cli, "holdings_last_modified", lambda: dict(pdb))
    monkeypatch.setattr(cli, "download_entry", fetch)
    monkeypatch.setattr(cli, "sequence_clusters", lambda: {90: {"1D3Z_1": 7}})

    def run(*more):
        cli.main(["update", "--cache", str(tmp_path / "c"), "--releases", str(tmp_path / "r"), "--workers", "2",
                  "--staging", str(tmp_path / "s"), *more])
        return json.load(open(tmp_path / "r" / "current" / "build_info.json"))
    os.makedirs(tmp_path / "r")
    return pdb, run, str(tmp_path / "c"), monkeypatch, cli


@pytest.mark.skipif(not HAVE_DSSP, reason="mkdssp not installed")
def test_update_finishes_what_was_interrupted(web, tmp_path):
    pdb, run, c, monkeypatch, cli = web
    real = cli.run_stage

    def stop_before_t2(stage, *a, **k):
        if stage == "t2":
            raise KeyboardInterrupt
        return real(stage, *a, **k)
    monkeypatch.setattr(cli, "run_stage", stop_before_t2)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert cache.cached_ids(c, "t1") and not cache.cached_ids(c, "t2")
    monkeypatch.setattr(cli, "run_stage", real)

    def down():
        raise OSError("no clusters")
    monkeypatch.setattr(cli, "sequence_clusters", down)      # stops after the entries are done, before the release
    with pytest.raises(OSError):
        run()
    assert not os.path.exists(tmp_path / "r" / "current") and len(cache.cached_ids(c, "t2")) == 3
    monkeypatch.setattr(cli, "sequence_clusters", lambda: {90: {"1D3Z_1": 7}})
    info = run()
    assert info["n_entries"] == 3 and info["n_entries_tier2_missing"] == 0 and info["changed"] == 0
    assert run() == info        # nothing new: no new release
    pdb["1D3Z"] = "b"           # a new date with the same content is stored, and seen once only
    assert cache.read_meta(c, "t1", "1D3Z")["entry"]["pdb_last_modified"] == "a"
    shutil.rmtree(tmp_path / "r")       # releases are named by the minute
    os.makedirs(tmp_path / "r")
    run("--no-clusters")
    assert cli._cached(c) == (pdb, set())


@pytest.mark.skipif(not HAVE_DSSP, reason="mkdssp not installed")
def test_update_refuses_an_incomplete_list(web):
    pdb, run, c, *_ = web
    run()
    del pdb["1D3Z"], pdb["7EFD"]
    with pytest.raises(SystemExit, match="looks incomplete"):
        run("--max-removed", "1")
    assert len(cache.cached_ids(c)) == 3


@pytest.mark.skipif(not HAVE_DSSP or not sys.platform.startswith("linux"), reason="needs mkdssp and Linux memory limits")
def test_memory_limit(tmp_path, monkeypatch):
    from pdbmine_build import pipeline
    c, files = str(tmp_path / "c"), [f("7efd"), f("1ejg")]
    assert run_stage("t1", files, c, 2, max_memory=4e9)["ok"] == 2
    monkeypatch.setattr(pipeline, "LARGE", os.path.getsize(f("1ejg")))        # 7efd is large
    s = run_stage("t2", files, c, 2, max_memory=1e7)        # too little for either
    assert s["partial"] == 2 and all(cache.read_meta(c, "t2", x)["error"] for x in ("7EFD", "1EJG"))
    assert run_stage("t2", files, c, 2, max_memory=1e7)["processed"] == 0       # not tried again


@pytest.mark.skipif(not HAVE_DSSP, reason="mkdssp not installed")
def test_an_entry_that_fails_keeps_its_old_data(web, tmp_path):
    pdb, run, c, monkeypatch, cli = web
    run()
    before = cache.read_meta(c, "t1", "7EFD"), cache.read_meta(c, "t2", "7EFD")

    def broken(pid, dest):
        path = os.path.join(dest, pid.lower() + ".cif.gz")
        with open(path, "wb") as fh:
            fh.write(b"not an entry")
        return path
    monkeypatch.setattr(cli, "download_entry", broken)
    shutil.rmtree(tmp_path / "r")
    os.makedirs(tmp_path / "r")
    pdb["7EFD"] = "b"
    assert run()["n_entries"] == 3
    assert (cache.read_meta(c, "t1", "7EFD"), cache.read_meta(c, "t2", "7EFD")) == before


def _killed(job):
    os.kill(os.getpid(), 9)


def _same(job):
    return job


LINUX = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs Linux memory limits")


@LINUX
def test_more_jobs_than_one_batch():
    from pdbmine_build.pipeline import _run
    assert sorted(_run(_same, range(950), 2, 4e9)) == list(range(950))


@LINUX
def test_a_killed_worker_does_not_hang():
    from concurrent.futures.process import BrokenProcessPool

    from pdbmine_build.pipeline import _run
    with pytest.raises(BrokenProcessPool):
        list(_run(_killed, [1, 2, 3], 2, 4e9))
