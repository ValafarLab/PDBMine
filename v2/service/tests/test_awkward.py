"""Things some PDB entries contain that the ordinary test entries do not, written into a copy of the test release."""
import os
import shutil

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from pdbmine_service.app import web
from pdbmine_service.config import Config
from pdbmine_service.index import build
from pdbmine_service.targets import Targets

LEVELS = (30, 50, 70, 90, 95, 100)


def edit(path, change):
    t = pq.read_table(path)
    rows = t.to_pylist()
    for r in rows:
        change(r)
    pq.write_table(pa.Table.from_pylist(rows, schema=t.schema), path)


@pytest.fixture(scope="module")
def app(release, tmp_path_factory):
    d = tmp_path_factory.mktemp("awkward")
    rel = str(d / "releases" / "test")
    shutil.copytree(release, rel)

    def chain(c):
        key = c["pdb_id"], c["label_asym_id"]
        if key in (("1D3Z", "A"), ("1RWD", "A")):       # one sequence, and no cluster, as for a peptide
            c.update({f"cluster_{x}": None for x in LEVELS}, seqres="GILGFVFTL")
        if key in (("205L", "A"), ("1EJG", "A")):       # nothing known about either
            c.update({f"cluster_{x}": None for x in LEVELS}, seqres="XXXXXXXXX")
        if key == ("1RWD", "A"):
            c["taxonomy_id"] = "2261 , 9606"
        if key == ("205L", "A"):        # a fusion protein
            c.update(organism="Tequatrovirus T4, Bos taurus", taxonomy_id="10665,9913", uniprot="P00720,P01116-2")
        if c["pdb_id"] == "1SRE":       # the author's B is the PDB's A
            c["auth_asym_id"] = {"A": "B", "B": "C"}[c["label_asym_id"]]
    edit(os.path.join(rel, "chains.parquet"), chain)

    def residue(r):
        if r["pdb_id"] == "1RWD" and r["label_seq"] == 5:
            r.update(resname="SEC", aa="U")
        if r["pdb_id"] == "1RWD" and r["label_seq"] == 6:
            r.update(resname="A1BEB", is_modified=True)
    edit(os.path.join(rel, "residues", "rw.parquet"), residue)
    build(rel, str(d / "index"))
    a = web(Config(index=str(d / "index"), releases=str(d / "releases"), results=str(d / "results")))
    return TestClient(a, raise_server_exceptions=False), a.app.state.pdbmine


@pytest.fixture(scope="module")
def c(app):
    return app[0]


def count(c, seq, **filters):
    r = c.post("/v2/api/search", json={"sequence": seq, "window": len(seq), "filters": filters}).json()
    return r["frames"][0]["matches"]


def test_long_names_and_selenocysteine(c):
    m = c.post("/v2/api/matches", json={"sequence": "AKYVUKI", "window": 7}).json()["matches"][0]
    assert m["residues"]["name"] == ["ALA", "LYS", "TYR", "VAL", "SEC", "A1BEB", "ILE"]
    three = {"sequence": "ALALYSTYRVALSECLYSILE", "code_length": 3, "window": 7}
    assert c.post("/v2/api/search", json=three).json()["frames"][0]["matches"] == 1


def test_taxonomy_with_blanks(c):
    for tax in ("2261", "9606"):
        assert count(c, "AKYV", taxonomy_ids=[tax], include_ids=["1RWD"]) == 1
    assert c.get("/v2/api/protein/1RWD").json()["chains"][0]["taxonomy_id"] == "2261,9606"


def test_fusion_is_found_by_every_source(c):
    seq = c.get("/v2/api/protein/205L").json()["chains"][0]["residues"]["aa"]
    seq = "".join(seq)[:4]
    n = count(c, seq, include_ids=["205L"])
    assert n > 0
    for f in ({"taxonomy_ids": ["10665"]}, {"taxonomy_ids": ["9913"]}, {"uniprot": ["P00720"]}, {"uniprot": ["P01116"]},
              {"uniprot": ["p01116-2"]}):
        assert count(c, seq, include_ids=["205L"], **f) == n
    for f in ({"uniprot": ["P01116-1"]}, {"uniprot": ["P0111"]}, {"taxonomy_ids": ["991"]}):
        assert count(c, seq, include_ids=["205L"], **f) == 0
    cow = {"taxonomy_id": "9913", "name": "Bos taurus", "chains": 1}
    assert c.get("/v2/api/organisms?q=bos").json()["organisms"] == [cow] == c.get("/v2/api/organisms?q=cow").json()["organisms"]


def test_same_sequence_without_a_cluster(app):
    c, state = app
    assert count(c, "TLTG", include_ids=["1D3Z"]) > 0 == count(c, "TLTG", include_ids=["1D3Z"], exclude_ids=["1RWD"],
                                                               exclude_identity=30)
    assert count(c, "TLTG", include_ids=["1D3Z"], exclude_ids=["1EJG"], exclude_identity=30) > 0
    s = state.get()
    at = {f"{s.ix.entry_ids[e]}{x.decode()}": i for i, (e, x) in enumerate(zip(s.a["chain_entry"], s.a["chain_label"]))}
    group = s.cluster_of(list(at.values()), 90)
    group = dict(zip(at, group.tolist()))
    assert group["1D3ZA"] == group["1RWDA"] != group["205LA"] != group["1EJGA"]
    assert group["1SREA"] == group["7EFDA"] >= 0


def test_uploaded_peptide_finds_itself(app):
    ix = app[1].get().ix

    def found(*seqs):
        q, t = Targets._exact(ix, seqs)
        return [(int(a), ix.sequences[b]) for a, b in zip(q, t)]
    assert found("GILGFVFTL") == [(0, "GILGFVFTL")]
    assert found("ILGFV", "XXXX", "AAGILGFVFTLAA") == [(0, "GILGFVFTL"), (2, "GILGFVFTL")]      # inside, either way
    assert found("GILGFVFTV") == found("GIL") == found("G") == []


def test_chain_names(c):
    def chains(query):
        return [(x["chain"], x["label_chain"]) for x in c.get("/v2/api/protein/1SRE?residues=false&" + query).json()["chains"]]
    assert chains("chain=B") == [("B", "A")]            # the author's name first
    assert chains("chain=A") == [("B", "A")]            # no author's A
    assert chains("label_chain=B") == [("C", "B")]
    assert c.get("/v2/api/protein/1SRE?label_chain=C").status_code == 404


def test_narrow_region(c):
    def total(lo, hi):
        r = c.post("/v2/api/matches", json={"sequence": "TLTG", "window": 4, "region": {
            "residue": 1, "x_range": [lo, hi], "y_range": [-180, 180]}})
        return r.json().get("total", r.status_code)
    assert total(-60.001, -60.002) == total(10.001, 10.002) == 400
    assert total(180, -180) == total(-180, 180) > total(-60.01, -60) >= 0
