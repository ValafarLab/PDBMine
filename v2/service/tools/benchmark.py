"""Time typical and worst-case requests against a running service.

Usage: python benchmark.py URL
"""
import sys
import time

import httpx

c = httpx.Client(base_url=sys.argv[1], timeout=600)
RUB = "AKYVCKICGYIYDEDAGDPDNGVSPG"


def go(what, path, body=None):
    t = time.time()
    r = c.post(path, json=body) if body is not None else c.get(path)
    dt = time.time() - t
    n = ""
    if r.status_code != 200:
        n = r.text[:120]
    elif path.endswith("/search"):
        n = f"{sum(f['matches'] for f in r.json()['frames'])} matches"
    elif path.endswith("/density"):
        n = f"{r.json()['matches']} matches"
    print(f"{dt:8.2f} s  {r.status_code}  {len(r.content) / 1e6:7.2f} MB  {what}  {n}", flush=True)


for again in ("first", "repeat"):
    print(again)
    go("info", "/v2/api/info")
    for w in (7, 5, 3, 1):
        go(f"search, window {w}", "/v2/api/search", {"sequence": RUB, "window": w})
    go("search, window 7, filters", "/v2/api/search", {"sequence": RUB, "window": 7, "filters": {
        "before": "2020-05-01", "max_resolution": 2.5, "nonredundant": 90}})
    go("search, window 3, nonredundant 30", "/v2/api/search", {"sequence": RUB, "window": 3, "filters": {"nonredundant": 30}})
    go("search, window 5, all conformers", "/v2/api/search", {"sequence": RUB, "window": 5, "filters": {"conformers": "all"}})
    go("matches, window 5, 100 of them", "/v2/api/matches", {"sequence": RUB, "window": 5, "limit": 100})
    for w in (7, 5, 3, 2, 1):
        go(f"density, window {w}", "/v2/api/density", {"sequence": RUB, "window": w, "residue": 0})
    go("density, one leucine", "/v2/api/density", {"sequence": "L", "window": 1, "residue": 0})
    go("export csv, window 7", "/v2/api/export", {"sequence": RUB, "window": 7})
    go("export csv, window 5", "/v2/api/export", {"sequence": RUB, "window": 5})
    go("protein 1RWD", "/v2/api/protein/1RWD")
    go("v1 protein 1D3Z", "/v1/api/protein/1D3Z")
    for w in (7, 4):
        t = time.time()
        r = c.post("/v1/api/query", json={"residueChain": RUB, "codeLength": 1, "windowSize": w})
        uid = r.json().get("queryID")
        while uid and c.get(f"/v1/api/query/{uid}", params={"show": "status"}).json()["status"] == "Running":
            time.sleep(0.1)
        print(f"{time.time() - t:8.2f} s  v1 query, window {w}")
        go(f"v1 answer, window {w}", f"/v1/api/query/{uid}")
