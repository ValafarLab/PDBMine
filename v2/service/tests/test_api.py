"""The HTTP API on a small release: v1's shapes and conventions, v2's fields, filters and errors."""
import csv
import io
import os
import shutil
import tarfile
import time

import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from pdbmine_service.app import create_app
from pdbmine_service.config import Config
from pdbmine_service.index import build

RUBREDOXIN = "AKYVCKICGYIYDEDAGDPDNGVSPG"


@pytest.fixture(scope="module")
def setup(release, tmp_path_factory):
    d = tmp_path_factory.mktemp("service")
    rel = d / "releases" / "test"
    shutil.copytree(release, rel)
    build(str(rel), str(d / "index"))
    cfg = Config(index=str(d / "index"), releases=str(d / "releases"), results=str(d / "results"), max_body=100_000, warm="all")
    app = create_app(cfg)
    return TestClient(app, raise_server_exceptions=False), app.state.pdbmine, d


@pytest.fixture(scope="module")
def c(setup):
    return setup[0]


def v1_query(c, **body):
    r = c.post("/v1/api/query", json=body)
    assert r.status_code in (200, 201), r.text
    uid = r.json()["queryID"]
    for _ in range(200):
        if c.get(f"/v1/api/query/{uid}", params={"show": "status"}).json() != {"status": "Running"}:
            break
        time.sleep(0.05)
    return uid


def test_v1_query(c):
    uid = v1_query(c, residueChain=RUBREDOXIN, codeLength=1, windowSize=7)
    r = c.get(f"/v1/api/query/{uid}").json()
    assert r["status"] == "Complete" and r["queryID"] == uid and len(r["frames"]) == 20
    first = r["frames"]["000_AKYVCKI"]["1RWD_A"][0]
    assert first[0] == {"residueName": "A", "phi": 360, "psi": -54.2} and "".join(x["residueName"] for x in first) == "AKYVCKI"
    assert set(c.get(f"/v1/api/query/{uid}", params={"show": "queryid"}).json()) == {"queryID"}
    # the same request again returns the same stored query
    assert c.post("/v1/api/query", json={"residueChain": RUBREDOXIN, "codeLength": 1, "windowSize": 7}).json() == \
        {"status": "Complete", "queryID": uid}
    tar = tarfile.open(fileobj=io.BytesIO(c.get(f"/v1/api/query/{uid}/tarball").content))
    names = tar.getnames()
    assert "fragment_data/000_AKYVCKI/1RWD_A_00.csv" in names and "residue_data/000_A.csv" in names
    assert tar.extractfile("fragment_data/000_AKYVCKI/1RWD_A_00.csv").read().decode().splitlines()[:2] == \
        ["Residue,Phi,Psi", "A,360.0,-54.2"]
    assert tar.extractfile("fragment_data/000_AKYVCKI_summary.csv").read().decode().startswith("1RWD,A,00,A,K,Y,V,C,K,I,360.0,-54.2,")


def test_v1_three_letter_and_errors(c):
    uid = v1_query(c, residueChain="ala lys TYR", codeLength=3, windowSize=2)
    assert list(c.get(f"/v1/api/query/{uid}").json()["frames"]) == ["000_ALALYS", "003_LYSTYR"]
    for body, text in (({"residueChain": "AA", "codeLength": 2, "windowSize": 1}, "must be 1 or 3"),
                       ({"residueChain": "AAAA", "codeLength": 3, "windowSize": 1}, "does not match 3 character"),
                       ({"residueChain": "AA", "codeLength": 1, "windowSize": 3}, "cannot be larger"),
                       ({"residueChain": "AA", "codeLength": 1, "windowSize": 0}, "at least 1"),
                       ({"residueChain": 5, "codeLength": 1, "windowSize": 1}, "must be text")):
        r = c.post("/v1/api/query", json=body)
        assert r.status_code == 400 and r.json()["status"] == "Invalid request" and text in r.json()["error"]
    for path in ("query/nope", "query/00000000-0000-0000-0000-000000000000", "protein/ZZZZ", "database/chain/9999",
                 "database/pdbdata/ZZZZ", "database/jumptable/residue/A/index/99999", "database/nope"):
        r = c.get("/v1/api/" + path)
        assert r.status_code == 404 and r.json()["status"] == "Record Not Found", path
    assert c.get("/v1/api/database/chain/x").status_code == 400


def test_v1_protein(c):
    r = c.get("/v1/api/protein/1d3z").json()
    assert r["proteinName"] == "1D3Z" and list(r["chains"]) == ["A"] and len(r["chains"]["A"]) == 10
    assert "".join(x["residueName"] for x in r["chains"]["A"][0]).startswith("MQIFVKTLTG")
    assert c.get("/v1/api/protein/1D3Z", params={"chain": "Q"}).json()["chains"] == {}
    assert "1AW4" not in c.get("/v1/api/protein").json()       # DNA only
    names = tarfile.open(fileobj=io.BytesIO(c.get("/v1/api/protein/1D3Z/tarball").content)).getnames()
    assert names == [f"1D3Z_A_{i:02d}.csv" for i in range(10)]


def test_v1_database_records_agree(c):
    """Chains, residues, dihedrals and sets all describe the same data, as in v1's file."""
    get = lambda p: c.get("/v1/api/database/" + p).json()  # noqa: E731
    n = get("chain")["length"]
    chains = [get(f"chain/{i}") for i in range(n)]
    entry = get("pdbdata/1D3Z")
    ch = chains[entry["chainIndex"]]
    assert ch["sourcePDB"] == "1D3Z" and ch["numModels"] == 10
    model3 = c.get("/v1/api/protein/1D3Z").json()["chains"]["A"][3]
    at = ch["modelIndex"] + 3 * ch["modelLength"]
    assert get(f"residue/{at}/length/5") == [x["residueName"] for x in model3[:5]]
    assert get(f"dihedral/{at + 4}") == {k: model3[4][k] for k in ("phi", "psi")}
    seqs = [get(f"residue/{x['residueIndex']}/length/{x['numResidues']}") for x in chains]
    keys = {(k["resIndex"], k["residueName"]) for k in get("jumptable/keys")}
    assert keys == {(i, a) for s in seqs for i, a in enumerate(s)}
    for i, a in ((0, seqs[0][0]), (5, "K"), (40, next(x[40] for x in seqs if len(x) > 40))):
        want = [k for k, s in enumerate(seqs) if len(s) > i and s[i] == a]
        e = get(f"jumptable/residue/{a.lower()}/index/{i}")
        assert e["setNumMembers"] == len(want)
        assert get(f"setmember/{e['setStartIndex']}/length/{len(want)}") == want
    assert get("setmember")["length"] == sum(map(len, seqs))
    assert get("manifest")[3]["numEntries"] == n and get("header")["signature"] == "AngleDat"


def test_v2_search_matches_and_pages(c):
    q = {"sequence": RUBREDOXIN, "window": 7}
    r = c.post("/v2/api/search", json=q).json()
    assert [f["sequence"] for f in r["frames"]] == [RUBREDOXIN[i:i + 7] for i in range(20)]
    q = {"sequence": "TLTG", "window": 4}
    total = c.post("/v2/api/search", json=q).json()["frames"][0]["matches"]
    whole = c.post("/v2/api/matches", json=q).json()
    assert whole["total"] == total == len(whole["matches"]) >= 10
    paged = [m for at in range(0, total, 3) for m in c.post("/v2/api/matches", json={**q, "offset": at, "limit": 3}).json()["matches"]]
    assert paged == whole["matches"]
    m = whole["matches"][0]
    assert m["entry"] == "1D3Z" and m["residues"]["name"] == ["THR", "LEU", "THR", "GLY"] and len(m["residues"]["chi1"]) == 4


def test_v2_density(c):
    q = {"sequence": "TLTGK", "window": 4, "residue": 2}
    r = c.post("/v2/api/density", json=q).json()
    assert r["windows"] == [0, 1] and sum(map(sum, r["counts"])) == r["with_angles"] <= r["matches"]
    assert sum(r["ss"].values()) + r["ss_missing"] == r["matches"]
    one = c.post("/v2/api/density", json={**q, "frame": 0}).json()
    assert one["windows"] == [0] and one["matches"] < r["matches"]
    assert c.post("/v2/api/density", json={**q, "frame": 0, "residue": 4}).status_code == 400


def test_v2_export_equals_matches(c, setup):
    q = {"sequence": "TTCCP", "window": 4, "filters": {"conformers": "all"}}
    x = c.post("/v2/api/export", json=q)
    rows = list(csv.DictReader(io.StringIO(x.text)))
    t = pq.read_table(io.BytesIO(c.post("/v2/api/export", json={**q, "format": "parquet"}).content)).to_pylist()
    pages = [c.post("/v2/api/matches", json={**q, "frame": f}).json()["matches"] for f in (0, 1)]
    assert len(rows) == len(t) == 4 * sum(map(len, pages)) > 0
    assert {r["conformation"] for r in t} > {"first"}
    at = 0
    for f, page in enumerate(pages):
        for i, m in enumerate(page):
            for j in range(4):
                r = t[at]
                assert (r["window"], r["match"], r["query_position"], r["entry"], r["conformation"]) == \
                    (f, i, f + j, m["entry"], m["conformation"])
                for k in ("phi", "chi1", "rsa", "bfactor", "conformation_occupancy"):
                    v = m["residues"][k][j]
                    assert r[k] is None if v is None else abs(r[k] - v) < 1e-3
                    assert (rows[at][k] == "") == (v is None)
                assert r["altloc"] == m["residues"]["altloc"][j] and r["residue"] == m["residues"]["name"][j]
                at += 1
    assert "_all-windows." in x.headers["content-disposition"]
    assert "_TTCC_window1." in c.post("/v2/api/export", json={**q, "frame": 0}).headers["content-disposition"]
    empty = c.post("/v2/api/export", json={"sequence": "WWWWWW", "window": 6})
    assert empty.status_code == 200 and len(empty.text.splitlines()) == 1
    assert not [f for f in os.listdir(setup[2] / "results") if f.startswith("export_")]


def test_v2_protein(c, release):
    r = c.get("/v2/api/protein/1ejg", params={"conformers": "all", "coordinates": True}).json()
    res = r["chains"][0]["residues"]
    want = pq.read_table(os.path.join(release, "residues", "ej.parquet")).to_pylist()
    assert len(res["phi"]) == len(want)
    by = {(w["label_seq"], w["altloc"] or None): w for w in want}
    for i in range(len(want)):
        w = by[res["seq_position"][i], res["altloc"][i]]
        assert res["name"][i] == w["resname"] and res["xyz_ca"][i] == [round(w[f"ca_{k}"], 3) for k in "xyz"]
    assert len(c.get("/v2/api/protein/1EJG").json()["chains"][0]["residues"]["phi"]) == 46
    assert len(c.get("/v2/api/protein/1D3Z", params={"models": "all"}).json()["chains"]) == 10
    assert c.get("/v2/api/protein/ZZZZ").status_code == 404
    assert c.get("/v2/api/protein/1AW4").json()["chains"] == []


def test_v2_errors(c):
    q = {"sequence": "TLTG", "window": 4}
    for change in ({"sequence": ""}, {"sequence": "A*C"}, {"window": 0}, {"window": 5}, {"bogus": 1}, {"sequence": "A" * 5000},
                   {"filters": {"before": "soon"}}, {"filters": {"conformers": "x"}}, {"filters": {"nonredundant": 33}},
                   {"filters": {"exclude_targets": "../../etc/passwd"}}, {"filters": {"typo": 1}}):
        r = c.post("/v2/api/search", json={**q, **change})
        assert r.status_code == 400 and r.json()["error"], change
    assert c.post("/v2/api/matches", json={**q, "frame": 7}).status_code == 400
    assert c.post("/v2/api/search", content=b"x" * 100_001).status_code == 413
    assert c.post("/v2/api/export", json={**q, "format": "exe"}).status_code == 400


@pytest.mark.skipif(not shutil.which("mmseqs"), reason="needs mmseqs2 (it is in the Docker image)")
def test_targets(c):
    seq = "".join(c.get("/v2/api/protein/7EFD").json()["chains"][0]["residues"]["aa"])
    r = c.post("/v2/api/targets", json={"fasta": f">T1 streptavidin\n{seq}\n"}).json()
    assert {x["entry"] for x in r["targets"][0]["closest"]} == {"7EFD", "1SRE"}      # itself and its homolog
    q = {"sequence": seq[20:27], "window": 7}
    assert c.post("/v2/api/search", json=q).json()["frames"][0]["matches"] > 0
    q["filters"] = {"exclude_targets": r["id"]}
    assert c.post("/v2/api/search", json=q).json()["frames"][0]["matches"] == 0
    for bad in ({"fasta": ""}, {"fasta": ">a\nAC-D"}, {"fasta": "ACD", "identity": 5}):
        assert c.post("/v2/api/targets", json=bad).status_code == 400


def test_new_release_is_picked_up(setup, release):
    c, state, d = setup
    rel = d / "releases" / "test2"
    shutil.copytree(release, rel)
    p = rel / "build_info.json"
    p.write_text(p.read_text().replace('"release": "test"', '"release": "test2"'))
    assert c.get("/healthz").json()["release"] == "test"
    build(str(rel), str(d / "index"))
    state._checked = float("-inf")
    for _ in range(100):        # it switches in the background
        if c.get("/healthz").json()["release"] == "test2":
            break
        time.sleep(0.05)
    assert c.get("/healthz").json()["release"] == "test2"
    assert c.post("/v2/api/search", json={"sequence": "TLTG", "window": 4}).json()["frames"][0]["matches"] >= 10


def test_organisms(c):
    r = c.get("/v2/api/organisms", params={"q": "homo sap"}).json()["organisms"]
    assert r[0] == {"taxonomy_id": "9606", "name": "Homo sapiens", "chains": r[0]["chains"]}
    assert c.get("/v2/api/organisms", params={"q": "Human"}).json()["organisms"][0]["taxonomy_id"] == "9606"
    assert [o["taxonomy_id"] for o in c.get("/v2/api/organisms", params={"taxonomy_id": "9606"}).json()["organisms"]] == ["9606"]
    assert c.get("/v2/api/organisms", params={"q": "no such thing"}).json() == {"organisms": []}


def test_chain_list(c):
    r = c.get("/v2/api/protein/1D3Z", params={"residues": False}).json()
    assert [(x["label_chain"], x["models"]) for x in r["chains"]] == [("A", 10)] and "residues" not in r["chains"][0]


def test_pages_and_headers(c):
    r = c.get("/")
    assert r.status_code == 200 and "PDBMine" in r.text and "script-src 'self';" in r.headers["content-security-policy"]
    refs = [x.split('"')[1] for x in r.text.replace("src=", "href=").split("href=")[1:]]
    for ref in [x for x in refs if x.startswith("web/")] + ["docs", "openapi.json", "web/ui.js", "web/fonts/libre-franklin.woff2"]:
        assert c.get("/" + ref).status_code == 200, ref
    assert "cdn." not in c.get("/docs").text
    assert c.get("/web/../app.py").status_code == 404 and c.get("/web/%2e%2e/app.py").status_code == 404
    assert c.get("/v2/api/info").headers["x-content-type-options"] == "nosniff"


def test_region(c):
    q = {"sequence": "TLTGK", "window": 4}
    whole = c.post("/v2/api/matches", json={**q, "frame": 0}).json()["matches"]

    def inside(v, lo, hi):
        return v is not None and (lo <= v < hi if lo < hi else v >= lo or v < hi)
    some = 0
    for x, y, xr, yr in (("phi", "psi", [-120, -60], [-60, 160]), ("phi", "psi", [100, -70], [-180, 180]),
                         ("chi1", "phi", [150, -60], [-180, 0])):
        region = {"residue": 1, "x": x, "y": y, "x_range": xr, "y_range": yr}
        want = [m for m in whole if inside(m["residues"][x][1], *xr) and inside(m["residues"][y][1], *yr)]
        some += 0 < len(want) < len(whole)
        got = c.post("/v2/api/matches", json={**q, "frame": 0, "region": region}).json()
        assert got["matches"] == want and got["total"] == len(want)
        d = c.post("/v2/api/density", json={**q, "frame": 0, "residue": 1, "x": x, "y": y, "region": region}).json()
        assert d["selected"]["matches"] == len(want) and d["matches"] == len(whole)
        assert sum(d["selected"]["ss"].values()) + d["selected"]["ss_missing"] == len(want)
        assert d["selected"]["entries"] == len({m["entry"] for m in want})
        both = c.post("/v2/api/density", json={**q, "residue": 1, "region": region}).json()["selected"]["matches"]
        rows = list(csv.DictReader(io.StringIO(c.post("/v2/api/export", json={**q, "region": region}).text)))
        assert len(rows) == 4 * both
    assert some >= 2
    bad = {"residue": 4, "x_range": [0, 1], "y_range": [0, 1]}
    assert c.post("/v2/api/matches", json={**q, "frame": 0, "region": bad}).status_code == 400
    for xr in ([5, 5], [0, 200]):
        assert c.post("/v2/api/matches", json={**q, "region": {**bad, "residue": 0, "x_range": xr}}).status_code == 400
    assert c.post("/v2/api/export", json={**q, "region": {**bad, "residue": 9}}).status_code == 400


def test_points_and_structure(c):
    q = {"sequence": "TLTGK", "window": 4}
    d = c.post("/v2/api/density", json={**q, "residue": 2, "points": 5000}).json()
    pages = [c.post("/v2/api/matches", json={**q, "frame": f}).json()["matches"] for f in (0, 1)]
    want = [[m["residues"]["phi"][2 - f], m["residues"]["psi"][2 - f]] for f in (0, 1) for m in pages[f]]
    assert d["points"] == [p for p in want if None not in p] and len(d["points"]) == d["with_angles"] > 5
    assert c.post("/v2/api/density", json={**q, "residue": 2, "points": 5}).json()["points"] is None
    fine = c.post("/v2/api/density", json={**q, "residue": 2, "fine_bins": 180}).json()
    assert fine["fine_counts"] == c.post("/v2/api/density", json={**q, "residue": 2, "bins": 180}).json()["counts"]
    assert fine["counts"] == d["counts"]
    s = c.post("/v2/api/structure", json=q).json()["residues"]
    assert len(s) == 5
    for i, r in enumerate(s):
        one = c.post("/v2/api/density", json={**q, "residue": i}).json()
        assert (r["ss"], r["ss_missing"]) == (one["ss"], one["ss_missing"])


def test_export_in_v1_layout(c, setup):
    def files(r):
        assert r.status_code == 200, r.text
        t = tarfile.open(fileobj=io.BytesIO(r.content))
        return {m.name: t.extractfile(m).read() for m in t.getmembers()}
    uid = v1_query(c, residueChain=RUBREDOXIN, codeLength=1, windowSize=7)
    q = {"sequence": RUBREDOXIN, "window": 7, "format": "v1"}
    r = c.post("/v2/api/export", json=q)
    assert r.headers["content-disposition"].endswith('_w7_all-windows_v1.tar"')
    assert files(r) == files(c.get(f"/v1/api/query/{uid}/tarball"))          # without filters, byte for byte v1's
    uid = v1_query(c, residueChain="ala lys TYR", codeLength=3, windowSize=2)
    assert files(c.post("/v2/api/export", json={"sequence": "ala lys TYR", "code_length": 3, "window": 2, "format": "v1"})) \
        == files(c.get(f"/v1/api/query/{uid}/tarball"))
    # filters, one window and a region give the same matches as the CSV
    q["window"] = 3
    region = {"residue": 3, "x_range": [-180, 0], "y_range": [100, 180]}
    for extra in ({"filters": {"exclude_ids": ["1RWD"]}}, {"frame": 2}, {"region": region}, {"frame": 1, "region": region}):
        rows = list(csv.DictReader(io.StringIO(c.post("/v2/api/export", json={**q, **extra, "format": "csv"}).text)))
        want = sorted((int(x["window"]), x["entry"], x["chain"]) for x in rows if int(x["query_position"]) == int(x["window"]))
        got = files(c.post("/v2/api/export", json={**q, **extra}))
        have = [n.split("/")[1:] for n in got if n.startswith("fragment_data/") and n.count("/") == 2]
        assert want, extra
        assert sorted((int(d[:3]), *f.rsplit("_", 1)[0].split("_")) for d, f in have) == want
    state = setup[1]
    old, state.cfg.max_v1_residues = state.cfg.max_v1_residues, 3
    r = c.post("/v2/api/export", json=q)
    state.cfg.max_v1_residues = old
    assert r.status_code == 400 and "too many for the v1 format" in r.json()["error"]
    assert not [f for f in os.listdir(setup[2] / "results") if f.startswith("export_")]
