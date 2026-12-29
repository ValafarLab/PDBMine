"""The HTTP API on a small release: fields, filters, downloads and errors."""
import csv
import hashlib
import io
import os
import re
import shutil
import tarfile
import threading
import time
from contextlib import contextmanager
from dataclasses import replace

import numpy as np
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from pdbmine_service.app import web
from pdbmine_service.config import Config
from pdbmine_service.index import build
from pdbmine_service.search import THREE_TO_ONE

RUBREDOXIN = "AKYVCKICGYIYDEDAGDPDNGVSPG"


@pytest.fixture(scope="module")
def setup(release, tmp_path_factory):
    d = tmp_path_factory.mktemp("service")
    rel = d / "releases" / "test"
    shutil.copytree(release, rel)
    build(str(rel), str(d / "index"))
    cfg = Config(index=str(d / "index"), releases=str(d / "releases"), results=str(d / "results"), max_body=100_000, warm="all")
    app = web(cfg)
    return TestClient(app, raise_server_exceptions=False), app.app.state.pdbmine, d


@pytest.fixture(scope="module")
def c(setup):
    return setup[0]


def test_v1_api_is_gone(c):
    assert c.post("/v1/api/query", json={"residueChain": RUBREDOXIN, "codeLength": 1, "windowSize": 7}).status_code == 404
    assert c.get("/v1/api/protein/1D3Z").status_code == 404
    assert all(p.startswith("/v2/api/") for p in c.get("/openapi.json").json()["paths"])


def test_matches_name_their_cluster(c):
    q = {"sequence": "TLTG", "window": 4}
    got = c.post("/v2/api/matches", json={**q, "limit": 1000}).json()["matches"]
    groups = {m["cluster_90"] if m["cluster_90"] is not None else (m["entry"], m["label_chain"]) for m in got}
    assert len(groups) == c.post("/v2/api/density", json={**q, "residue": 0}).json()["clusters_90"]


def test_wrong_values_are_refused(c):
    r = c.post("/v2/api/search", json={"sequence": RUBREDOXIN, "filters": {"date_field": "bogus"}})
    assert r.status_code == 400 and "date_field" in r.json()["error"]
    r = c.get("/v2/api/protein/1RWD?chain=Z")
    assert r.status_code == 404 and "no protein chain Z" in r.json()["error"]
    assert c.get("/v2/api/protein/1RWD?chain=A").json()["chains"][0]["chain"] == "A"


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


def test_exclude_identity_widens_an_exclusion(c):
    seq = "".join(c.get("/v2/api/protein/7EFD").json()["chains"][0]["residues"]["aa"])
    q = {"sequence": seq[20:27], "window": 7}
    ask = lambda **f: c.post("/v2/api/search", json={**q, "filters": f})
    count = lambda **f: ask(**f).json()["frames"][0]["entries"]
    assert count() == 2 and count(exclude_ids=["7EFD"]) == 1       # its homolog 1SRE is left
    assert count(exclude_ids=["7EFD"], exclude_identity=30) == 0
    for path in ("search", "structure", "matches", "density", "export"):
        r = c.post("/v2/api/" + path, json={**q, **({"residue": 0} if path == "density" else {}), "filters": {"exclude_identity": 30}})
        assert r.status_code == 400 and "exclude_ids or exclude_targets" in r.json()["error"], path


def test_unknown_ids_are_listed(c):
    q = {"sequence": "TLTG", "window": 4}
    for path in ("search", "structure", "matches", "density"):
        ask = lambda **f: c.post("/v2/api/" + path, json={**q, **({"residue": 0} if path == "density" else {}), "filters": f}).json()
        assert ask()["unknown_ids"] == ask(exclude_ids=["1ejg", " 7EFD "])["unknown_ids"] == []
        assert ask(include_ids=["1D3Z", "9zzz"], exclude_ids=["9ZZZ", "typo", "1EJG"])["unknown_ids"] == ["9ZZZ", "TYPO"]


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
    again = [c.post("/v2/api/targets", json={"fasta": f">T1 streptavidin\n{seq}\n"}, headers={"x-forwarded-for": x}).json()["id"]
             for x in ("1.1.1.1", "1.1.1.1", "2.2.2.2")]
    assert again[0] == again[1] and len({r["id"], *again}) == 3       # nobody can tell what someone else uploaded
    for bad in ({"fasta": ""}, {"fasta": ">a\nAC-D"}, {"fasta": "ACD", "identity": 5}):
        assert c.post("/v2/api/targets", json=bad).status_code == 400


def test_odd_numbers_and_text(c):
    q = '{"sequence": "TLTG", "window": 4, "filters": {"%s": %s}}'
    for field in ("min_occupancy", "max_bfactor", "max_resolution"):
        for value in ("NaN", "Infinity", "1e999"):
            assert c.post("/v2/api/search", content=q % (field, value)).status_code == 400
    assert c.post("/v2/api/search", content=q % ("min_occupancy", "1e308")).status_code == 400
    assert c.post("/v2/api/search", content='{"sequence": "TLTG", "\\ud800": 1}').status_code == 400


def test_limits_are_shared(c, setup):
    from pdbmine_service.state import CLIENT
    state, q = setup[1], {"sequence": "TLTG", "window": 4}
    old = state.cfg.max_waiting, state.cfg.max_disk, state.cfg.max_scan
    code = lambda path="search", **kw: c.post("/v2/api/" + path, json={**q, **kw}).status_code
    turns = []
    for i in range(state.cfg.max_concurrent):
        CLIENT.set(f"visitor {i}")
        turns.append(state.slot())
        turns[-1].__enter__()
    try:                                    # every turn taken and no room to wait: refused at once, pages still work
        state.cfg.max_waiting = 0
        assert code() == 503 and c.get("/healthz").status_code == 200
    finally:
        state.cfg.max_waiting = old[0]
        [t.__exit__(None, None, None) for t in turns]
    assert code() == 200
    CLIENT.set("visitor 1")
    with state.exporting():
        CLIENT.set("visitor 2")
        with state.exporting():
            assert code("export") == 503
    state.cfg.max_disk = -1
    assert code("export") == 503
    state.cfg.max_disk = old[1]
    assert code("export") == 200
    state.cfg.max_scan = 3                  # a repeated window counts each time it is read
    assert c.post("/v2/api/density", json={"sequence": "AAAAAA", "window": 1, "residue": 0}).status_code == 400
    state.cfg.max_scan = old[2]
    assert state._reading == 0 and not state._waiting and not state._running and not state._doing


@pytest.mark.parametrize("who, expected", [("aaaa", "0123"), ("aaab", "3012"), ("abab", "1032"), ("bbaa", "0213")])
def test_addresses_take_turns_reading(setup, who, expected):
    """While `a` is reading, four more ask; the address served longest ago goes first."""
    import threading
    import time

    from pdbmine_service.state import CLIENT
    state, order = setup[1], []
    most = state.cfg.max_scan

    def read(name, n):
        CLIENT.set(who[name])
        with state.reading(n):
            order.append(name)
            time.sleep(0.02)
    jobs = [threading.Thread(target=read, args=(i, most)) for i in range(4)]
    CLIENT.set("a")
    with state.reading(most):
        for i, j in enumerate(jobs):
            j.start()
            while len(state._line) <= i:
                time.sleep(0.001)
    [j.join() for j in jobs]
    assert "".join(map(str, order)) == expected and state._reading == 0 and not state._line
    assert not state._readers and not state._served


def test_one_address_leaves_room_for_others(c, setup):
    import contextlib

    from pdbmine_service.state import CLIENT, Busy
    state, q = setup[1], {"sequence": "TLTG", "window": 4}
    ask = lambda who, path="search": c.post("/v2/api/" + path, json=q, headers={"x-forwarded-for": who}).status_code
    CLIENT.set("9.9.9.9")
    with contextlib.ExitStack() as held:
        for _ in range(state.cfg.max_concurrent - 1):
            held.enter_context(state.slot())
        with pytest.raises(Busy), state.slot(wait=0.01):
            pass
        assert ask("8.8.8.8") == 200
        held.enter_context(state.exporting())
        assert ask("9.9.9.9", "export") == 503 and ask("8.8.8.8", "export") == 200
        state._waiting["9.9.9.9"] = state.cfg.max_waiting / 2          # half of the queue
        assert ask("9.9.9.9") == 503 and ask("8.8.8.8") == 200
        del state._waiting["9.9.9.9"]
    assert ask("9.9.9.9", "export") == 200 and not state._running and not state._doing


def test_one_address_cannot_take_every_connection():
    import asyncio

    from pdbmine_service.app import ClientLimit
    codes, hold = [], asyncio.Event()

    async def app(scope, receive, send):
        await hold.wait()
        codes.append(200)

    async def send(msg):
        if msg["type"] == "http.response.start":
            codes.append(msg["status"])

    async def run():
        limit = ClientLimit(app, 2)

        def call(via, path="/v2/api/search"):
            return asyncio.create_task(limit({"type": "http", "path": path, "headers": [(b"x-forwarded-for", via)]}, None, send))
        # the first part is whatever the visitor sent, and must not help
        jobs = [call(b"1.1.1.1, 9.9.9.9"), call(b"2.2.2.2, 9.9.9.9"), call(b"3.3.3.3, 9.9.9.9"), call(b"8.8.8.8"),
                call(b"9.9.9.9", "/PDBMine/web/app.js"), call(b"9.9.9.9", "/")]     # a page's file waits; only so many may
        await asyncio.sleep(0.01)
        assert codes == [429, 429]
        hold.set()
        await asyncio.gather(*jobs)
        assert codes == [429, 429, 200, 200, 200, 200] and not limit.active and not limit.waiting
        hold.clear()
        limit.patience = 0.05
        jobs = [call(b"9.9.9.9"), call(b"9.9.9.9"), call(b"9.9.9.9", "/")]
        await asyncio.wait_for(jobs[2], 2)          # not forever
        assert codes[6:] == [429]
        limit.patience, limit.room = 5, 2           # the site is nearly full: nobody waits
        await asyncio.wait_for(call(b"9.9.9.9", "/"), 1)
        assert codes[7:] == [429]
        hold.set()
        await asyncio.gather(*jobs)
        assert not limit.active and not limit.waiting
    asyncio.run(run())
    from pdbmine_service.app import _network
    assert _network("2001:db8::1") == _network("2001:db8::ffff") != _network("2001:db8:0:1::1")
    assert _network("8.8.8.8") == "8.8.8.8" and _network("nonsense") == "nonsense"


def test_large_answer_counts_until_it_is_taken():
    import asyncio

    from pdbmine_service.app import ClientLimit
    got, body, scope = [], bytes(range(256)) * 1000, {"type": "http", "path": "/", "headers": [], "client": ("1.1.1.1", 1)}

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})

    class Connection:           # like uvicorn's: `send` belongs to an object with the transport
        def __init__(self, stuck):
            self.stuck, self.transport, self.aborted, self.left = stuck, self, False, 0

        def abort(self):
            self.aborted = True

        def get_write_buffer_size(self):
            return self.left

        async def send(self, msg):
            if msg["type"] == "http.response.body":
                got.append(msg)
                if self.stuck and len(got) > 1:
                    await asyncio.sleep(60)

    async def run():
        limit, good, bad = ClientLimit(app, 2, stall=0.05), Connection(False), Connection(True)
        await limit(scope, None, good.send)
        assert b"".join(m["body"] for m in got) == body and max(len(m["body"]) for m in got) <= 65536
        assert [m["more_body"] for m in got] == [True] * (len(got) - 1) + [False] and not good.aborted
        got.clear()
        task = asyncio.create_task(limit(scope, None, bad.send))
        await asyncio.sleep(0.01)
        assert limit.active == {"1.1.1.1": 1}
        await task
        assert bad.aborted and not limit.active
        last = Connection(False)
        last.left = 1000            # everything is handed over, but the visitor does not take the end
        await limit(scope, None, last.send)
        assert last.aborted and not limit.active
    asyncio.run(run())


@contextmanager
def serving(app):
    """The app behind the real web server, as `serve` runs it."""
    import socket

    import uvicorn
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", server_header=False))
        t = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        t.start()
        while not server.started:
            time.sleep(0.01)
        try:
            yield sock.getsockname()[1], server
        finally:
            server.should_exit = server.force_exit = True
            t.join()


def test_a_visitor_who_stops_reading_is_disconnected(setup):
    import socket

    from fastapi import Response

    cfg = replace(setup[1].cfg, max_stall=1, results=str(setup[2] / "results_stall"))
    app = web(cfg)
    app.app.get("/large")(lambda: Response(b"x" * 20_000_000))
    with serving(app) as (port, server):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            s.connect(("127.0.0.1", port))
            s.sendall(b"GET /large HTTP/1.1\r\nHost: x\r\n\r\n")
            time.sleep(0.5)
            assert app.active == {"127.0.0.1": 1}
            time.sleep(1.5)
            assert not app.active and not server.server_state.connections


def test_a_slow_visitor_gets_the_end_of_a_file(tmp_path):
    """A file response is cancelled once everything is handed over, which is not a reason to disconnect."""
    import asyncio

    from fastapi.responses import FileResponse

    from pdbmine_service.app import ClientLimit
    (tmp_path / "file").write_bytes(b"x" * 1000)

    class Connection:
        def __init__(self):
            self.transport, self.aborted, self.polls, self.done = self, False, 0, asyncio.Event()

        def abort(self):
            self.aborted = True

        def get_write_buffer_size(self):        # the end leaves only after a while
            self.polls += 1
            return 1000 if self.polls < 4 else 0

        async def send(self, msg):
            if msg["type"] == "http.response.body":
                self.done.set()

        async def receive(self):        # like uvicorn, which reports a finished answer as a disconnect
            await self.done.wait()
            return {"type": "http.disconnect"}

    async def run():
        c = Connection()
        scope = {"type": "http", "method": "GET", "path": "/", "headers": [], "client": ("1.1.1.1", 1), "asgi": {"spec_version": "2.3"}}
        limit = ClientLimit(FileResponse(tmp_path / "file"), 2)
        await limit(scope, c.receive, c.send)
        assert c.polls == 4 and not c.aborted and not limit.active
    asyncio.run(run())


def test_a_long_list_of_wrong_values_is_one_error(setup, monkeypatch):
    """Collecting an error for each would hold up everyone, before any other limit applies."""
    from fastapi.exceptions import RequestValidationError
    seen, errors = [], RequestValidationError.errors
    monkeypatch.setattr(RequestValidationError, "errors", lambda e: seen.append(len(errors(e))) or errors(e))
    c, bad, q = setup[0], [1] * 20_000, {"sequence": RUBREDOXIN}
    many = {f"k{i}": 1 for i in range(5000)}
    lists = [k for k, v in setup[0].get("/openapi.json").json()["components"]["schemas"]["FilterModel"]["properties"].items() if v.get("type") == "array"]
    assert len(lists) >= 5
    bodies = [("search", {**q, "filters": {k: bad}}) for k in lists]
    bodies += [("search", {**q, **many}), ("search", {**q, "filters": many}), ("search", bad), ("search", {**q, "filters": bad}),
               ("structure", {**q, "angles": bad}), ("targets", many),
               ("matches", {**q, "region": {"residue": 0, "x_range": bad, "y_range": bad}}),
               ("matches", {**q, "region": many}), ("search", {**q, "filters": {"methods": ["X"] * 101}})]
    for path, body in bodies:
        r = c.post("/v2/api/" + path, json=body)
        assert r.status_code == 400 and r.json()["error"] and len(r.text) < 300, (path, r.text)
    assert len(seen) == len(bodies) and max(seen) <= 5


@pytest.mark.parametrize("path, whole", [("/v2/api/search", False), ("/PDBMine/v2/api/export", True)])
def test_a_trickling_reader_is_disconnected(path, whole):
    """Taking each piece just in time would hold a connection for hours. An export has its own, longer limit."""
    import asyncio

    from fastapi import Response

    from pdbmine_service.app import ClientLimit
    got = []

    class Connection:
        def __init__(self):
            self.transport, self.aborted = self, False

        def abort(self):
            self.aborted = True

        def get_write_buffer_size(self):
            return 0

        async def send(self, msg):
            got.append(msg)
            await asyncio.sleep(0.03)

    async def run():
        c = Connection()
        limit = ClientLimit(Response(b"x" * 65536 * 20), 2, stall=10, total=0.2)
        await limit({"type": "http", "path": path, "headers": [], "client": ("1.1.1.1", 1)}, None, c.send)
        assert (len(got) == 21) == whole and c.aborted != whole and not limit.active
    asyncio.run(run())


def test_website_under_a_prefix(setup):
    """What the README tells the proxy to do: it keeps the prefix."""
    cfg = replace(setup[1].cfg, root_path="/PDBMine", results=str(setup[2] / "results_prefix"))
    c = TestClient(web(cfg))
    page = c.get("/PDBMine/")
    links = re.findall(r'(?:src|href)="([^":#]+\.(?:js|css|svg))"', page.text)
    assert page.status_code == 200 and len(links) >= 3
    for x in ["docs", "v2/api/info", *links]:
        assert c.get("/PDBMine/" + x).status_code == 200, x
    assert c.get("/PDBMine/openapi.json").json()["servers"] == [{"url": "/PDBMine"}]
    assert c.get("/healthz").status_code == 200         # the container's own check does not use the proxy


def test_one_address_cannot_hold_all_download_space(setup):
    from pdbmine_service.state import CLIENT, Busy
    state, half = setup[1], setup[1].cfg.max_disk // 2
    CLIENT.set("a")
    state.hold("a", half + 1)
    try:
        with pytest.raises(Busy, match="your earlier downloads"), state.exporting():
            pass
        CLIENT.set("b")
        with state.exporting():
            pass
    finally:
        state.hold("a", -half - 1)
        CLIENT.set("")
    assert not state._held


def test_a_long_sequence_search_is_followed_by_a_rest(setup, monkeypatch):
    from pdbmine_service import targets
    from pdbmine_service.state import CLIENT, Busy
    t, now = targets.Targets(setup[1]), [1000.0]
    monkeypatch.setattr(t, "available", lambda: True)
    monkeypatch.setattr(targets.time, "monotonic", lambda: now[0])
    took = [30]

    def search(s, seqs, identity, coverage):
        now[0] += took[0]
        return [], [{} for _ in seqs]
    monkeypatch.setattr(t, "_search", search)
    try:
        CLIENT.set("a")
        t.search("MKVAAAC")
        took[0] = 200
        t.search("MKVAAAD")         # a short one asks for no rest
        with pytest.raises(Busy, match="200 seconds"):
            t.search("MKVAAAE")
        t.search("MKVAAAD")         # already answered
        CLIENT.set("b")
        took[0] = 30
        t.search("MKVAAAF")
        CLIENT.set("a")
        now[0] += 171
        t.search("MKVAAAG")
        assert not t._rest
    finally:
        CLIENT.set("")


def test_slow_request_is_given_up():
    import asyncio

    from pdbmine_service.app import BodyLimit
    codes = []

    async def receive():
        await asyncio.sleep(0.02)
        return {"type": "http.request", "body": b"x", "more_body": True}

    async def send(msg):
        codes.append(msg.get("status"))
    asyncio.run(BodyLimit(None, 1000, 0.1)({"type": "http", "method": "POST", "path": "/web/x"}, receive, send))
    assert codes[0] == 408


def test_oldest_target_lists_go_first(setup):
    state = setup[1]
    old, state.cfg.max_stored = state.cfg.max_stored, 25
    for name in os.listdir(state.cfg.results):       # from the tests before this one
        if name.endswith(".targets"):
            os.remove(os.path.join(state.cfg.results, name))
    paths = [os.path.join(state.cfg.results, f"{k}.targets") for k in "abc"]
    for i, p in enumerate(paths):
        with open(p, "w") as f:
            f.write("x" * 10)
        os.utime(p, (time.time() - 100 + i,) * 2)
    state.clean_results()
    state.cfg.max_stored = old
    assert [os.path.exists(p) for p in paths] == [False, True, True]
    [os.remove(p) for p in paths[1:]]


def test_long_searches_stop_between_steps(setup):
    from pdbmine_service.search import BadRequest
    state = setup[1]
    s = state.searcher
    with state.slot(seconds=-1), pytest.raises(BadRequest, match="too long"):
        s.angle("phi", s.find("A"), 0)
    s.angle("phi", s.find("A"), 0)          # no limit outside a turn


def test_two_large_searches_take_turns(setup):
    state, order = setup[1], []
    first = state.reading(state.cfg.max_scan)
    first.__enter__()

    def second():
        with state.reading(1):
            order.append("second")
    t = threading.Thread(target=second)
    t.start()
    time.sleep(0.2)
    order.append("first")
    first.__exit__(None, None, None)
    t.join(5)
    assert order == ["first", "second"]


def test_time_limit(c, setup):
    state = setup[1]
    old, state.cfg.max_seconds = state.cfg.max_seconds, -1
    for path in ("search", "structure", "export"):
        r = c.post("/v2/api/" + path, json={"sequence": "TLTG", "window": 4})
        assert r.status_code == 400 and "too long" in r.json()["error"]
    state.cfg.max_seconds = old
    assert not [f for f in os.listdir(state.cfg.results) if f.startswith("export_")]


def test_unfinished_files_are_removed_at_start(setup):
    state = setup[1]
    d = state.cfg.results
    os.makedirs(os.path.join(d, "targets_abc"))
    for f in ("targets_abc/q.fasta", "export_abc.csv", "x.targets.tmp", "keep.targets"):
        open(os.path.join(d, f), "w").close()
    state._clear_unfinished()
    left = os.listdir(d)
    assert "keep.targets" in left and not {"targets_abc", "export_abc.csv", "x.targets.tmp"} & set(left)
    os.remove(os.path.join(d, "keep.targets"))


def test_default_window(c):
    assert c.post("/v2/api/search", json={"sequence": RUBREDOXIN}).json()["window"] == 5


def test_long_window_in_v1_layout(c, release):
    seq = "".join(c.get("/v2/api/protein/7EFD").json()["chains"][0]["residues"]["aa"])[:100]
    r = c.post("/v2/api/export", json={"sequence": seq, "window": 100, "format": "v1"})
    assert r.status_code == 200
    names = tarfile.open(fileobj=io.BytesIO(r.content)).getnames()
    assert f"fragment_data/000_{seq}_summary.csv" in names
    three = "".join({v: k for k, v in THREE_TO_ONE.items()}[a] for a in seq)
    r = c.post("/v2/api/export", json={"sequence": three, "code_length": 3, "window": 100, "format": "v1"})
    names = tarfile.open(fileobj=io.BytesIO(r.content)).getnames()
    assert f"fragment_data/000_{three[:200]}_summary.csv" in names
    assert max(len(part) for n in names for part in n.split("/")) <= 255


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
    assert c.get("/v2/api/info").headers["cache-control"] == "no-store" and r.headers["cache-control"] == "no-cache"


def test_density_inside_a_region(c):
    """`selected.counts` is the distribution of the matches in the region; `counts` stays over all of them."""
    q = {"sequence": "TLTGK", "window": 4, "residue": 1}
    some = other = 0
    for xr, yr in (([-65, -60], [-20, -15]), ([170, -65], [-180, 180]), ([-180, 0], [-15, -25])):
        region = {"residue": 1, "x_range": xr, "y_range": yr}
        plain = c.post("/v2/api/density", json=q).json()
        d = c.post("/v2/api/density", json={**q, "region": region}).json()
        assert {**d, "selected": 0} == {**plain, "selected": 0}
        # The edges lie on the 5 degree bins: inside the rectangle the two are equal, and outside there is nothing
        x_in, y_in = ([(-180 + 5 * k - lo) % 360 < ((hi - lo) % 360 or 360) for k in range(72)] for lo, hi in (xr, yr))
        assert d["selected"]["counts"] == [[n if x_in[i] and y_in[j] else 0 for i, n in enumerate(row)]
                                           for j, row in enumerate(plain["counts"])]
        assert sum(map(sum, d["selected"]["counts"])) == d["selected"]["matches"]
        some += 0 < d["selected"]["matches"] < d["matches"]
        # Other angles, another residue: the pairs of the matches that /matches returns for the same region
        far = {**region, "residue": 2}
        d = c.post("/v2/api/density", json={**q, "x": "chi1", "y": "psi", "region": far}).json()["selected"]
        want = np.zeros((72, 72), int)
        for f in (0, 1):
            page = {"sequence": "TLTGK", "window": 4, "frame": f, "limit": 1000, "region": far}
            for m in c.post("/v2/api/matches", json=page).json()["matches"]:
                x, y = (m["residues"][k][1 - f] for k in ("chi1", "psi"))
                if x is not None and y is not None:
                    want[int((y + 180) % 360 // 5), int((x + 180) % 360 // 5)] += 1
        assert d["counts"] == want.tolist()
        other += int(want.sum())
    assert some == 3 and other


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


def test_angle_profiles(c):
    """The profile of every residue is the row and column sums of its density."""
    q = {"sequence": "TLTGK", "window": 4}
    for angles in (["phi", "psi"], ["chi1", "psi"]):
        got = c.post("/v2/api/structure", json={**q, "angles": angles}).json()["residues"]
        plain = c.post("/v2/api/structure", json=q).json()["residues"]
        seen = 0
        for i, r in enumerate(got):
            assert {k: r[k] for k in ("ss", "ss_missing")} == plain[i]
            d = c.post("/v2/api/density", json={**q, "residue": i, "x": angles[0], "y": angles[1]}).json()["counts"]
            assert r["angles"] == [[sum(col) for col in zip(*d)], [sum(row) for row in d]]
            seen += sum(r["angles"][0])
        assert seen
    for bad in (["phi"], ["phi", "nope"]):
        assert c.post("/v2/api/structure", json={**q, "angles": bad}).status_code == 400
    assert c.post("/v2/api/structure", json={**q, "angles": ["phi", "psi"], "bins": -1}).status_code == 400


def test_distinct_proteins(c):
    """Clusters counted for one window, all windows and a region equal what the match lists and the filter give."""
    q = {"sequence": "TLTGK", "window": 4}
    one = c.post("/v2/api/search", json={**q, "filters": {"nonredundant": 90}}).json()["frames"]
    every = c.post("/v2/api/search", json=q).json()["frames"]
    n = [c.post("/v2/api/density", json={**q, "residue": 2, "frame": f}).json()["clusters_90"] for f in (0, 1)]
    assert n == [f["chains"] for f in one] and all(0 < k <= f["chains"] for k, f in zip(n, every))
    both = c.post("/v2/api/density", json={**q, "residue": 2}).json()["clusters_90"]
    assert max(n) <= both <= sum(n)
    region = {"residue": 2, "x_range": [-180, 180], "y_range": [-180, 0]}
    d = c.post("/v2/api/density", json={**q, "residue": 2, "frame": 0, "region": region}).json()
    assert 0 < d["selected"]["clusters_90"] <= min(d["clusters_90"], d["selected"]["chains"])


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

    def digest(got):
        h = hashlib.sha256()
        for name in sorted(got):
            h.update(name.encode() + b"\0" + got[name] + b"\0")
        return len(got), h.hexdigest()
    q = {"sequence": RUBREDOXIN, "window": 7, "format": "v1"}
    r = c.post("/v2/api/export", json=q)
    assert r.headers["content-disposition"].endswith('_w7_all-windows_v1.tar"')
    got = files(r)
    assert got["fragment_data/000_AKYVCKI/1RWD_A_00.csv"].decode().splitlines()[:2] == ["Residue,Phi,Psi", "A,360.0,-54.2"]
    assert got["fragment_data/000_AKYVCKI_summary.csv"].decode().startswith("1RWD,A,00,A,K,Y,V,C,K,I,360.0,-54.2,")
    three = files(c.post("/v2/api/export", json={"sequence": "ala lys TYR", "code_length": 3, "window": 2, "format": "v1"}))
    if "PDBMINE_TEST_RELEASE" not in os.environ:      # the archives v1's own API gave for these two queries
        assert digest(got) == (66, "0ca1f280d78dcf4ab39b6c7c078ace10bd0df2a97e10e542d9aea32bb08ebeac")
        assert digest(three) == (27, "94c20f09b84714ebb66a2547d435cb397802b030f48bd63531f5f7d74bf36a6c")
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
    assert r.status_code == 400 and "too many matches for the v1 format" in r.json()["error"]
    assert not [f for f in os.listdir(setup[2] / "results") if f.startswith("export_")]


def test_api_page_lists_every_field():
    """The API page documents every field the requests take, and no other filter."""
    import re
    from pathlib import Path
    from pdbmine_service import v2
    text = (Path(v2.__file__).parent / "web" / "pages.js").read_text()
    names = {n for group in re.findall(r'\["([a-z_0-9, ]+)", ', text) for n in group.split(", ")}
    models = (v2.FilterModel, v2.Query, v2.Region, v2.MatchQuery, v2.DensityQuery, v2.StructureQuery, v2.ExportQuery,
              v2.TargetUpload)
    assert not {f for m in models for f in m.model_fields} - names
    filters = text[text.index("const FILTERS"):text.index("const REGION")]
    assert set(re.findall(r'^    \["([a-z_]+)"', filters, re.M)) == set(v2.FilterModel.model_fields)
