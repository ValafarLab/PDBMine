"""Send the same requests to v1's own Go service and to v2, and compare the answers.

Usage: python compare_with_v1.py V1_URL V2_URL [number of queries]
Both must serve the same data (see make_v1_database.py). Exits non-zero on any difference.
"""
import io
import random
import sys
import tarfile
import time

import httpx

v1, v2 = (httpx.Client(base_url=u, timeout=120, follow_redirects=True) for u in sys.argv[1:3])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 60
THREE = dict(A="ALA", R="ARG", N="ASN", D="ASP", C="CYS", E="GLU", Q="GLN", G="GLY", H="HIS", I="ILE", L="LEU", K="LYS",
             M="MET", F="PHE", P="PRO", S="SER", T="THR", W="TRP", Y="TYR", V="VAL")
rng, bad, compared = random.Random(20261222), [], 0


def first_difference(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return next((first_difference(a[k], b[k], f"{path}/{k}") for k in a if a[k] != b[k]), "")
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        return next((first_difference(x, y, f"{path}/{i}") for i, (x, y) in enumerate(zip(a, b)) if x != y), "")
    if isinstance(a, dict) and isinstance(b, dict):
        return f"{path} keys only in v1 {sorted(a.keys() - b.keys())[:5]} only in v2 {sorted(b.keys() - a.keys())[:5]}"
    return f"{path} v1 {str(a)[:200]!r} v2 {str(b)[:200]!r}"


def check(what, a, b):
    global compared
    compared += 1
    if a != b:
        bad.append(what)
        print("DIFFERENT", what, first_difference(a, b))


def run(c, body):
    r = c.post("/v1/api/query", json=body)
    if r.status_code >= 400:
        return r.status_code, r.json(), None
    uid = r.json()["queryID"]
    for _ in range(600):
        r = c.get(f"/v1/api/query/{uid}")
        if r.status_code == 200 and r.json().get("status") == "Complete":
            break
        time.sleep(0.1)
    size = -1               # v1 serves the archive while still writing it, so wait until it stops growing
    for _ in range(100):
        t = c.get(f"/v1/api/query/{uid}/tarball")
        if t.status_code == 200 and len(t.content) == size:
            break
        size = len(t.content) if t.status_code == 200 else -1
        time.sleep(0.3)
    # v1 cuts its archives short: the last file's padding and the closing blocks are missing
    files = {}
    with tarfile.open(fileobj=io.BytesIO(t.content + bytes(2048))) as tar:
        for m in tar:
            files[m.name] = tar.extractfile(m).read().decode()
    return 200, r.json()["frames"], files


ids = sorted(v1.get("/v1/api/protein/").json())
known = set(ids)
check("protein list (v2 has all of v1's)", [], sorted(known - set(v2.get("/v1/api/protein").json())))
seqs = {}
for pid in rng.sample(ids, min(len(ids), 80)):
    a, b = (c.get(f"/v1/api/protein/{pid.lower()}").json() for c in (v1, v2))
    check(f"protein {pid}", a, b)
    seqs[pid] = max(("".join(r["residueName"] for r in m[0]) for m in a["chains"].values()), key=len)
    ch = sorted(a["chains"])[0]
    check(f"protein {pid} chain", *(c.get(f"/v1/api/protein/{pid}", params={"chain": ch}).json() for c in (v1, v2)))
for pid in ("ZZZZ",):
    a, b = (c.get(f"/v1/api/protein/{pid}") for c in (v1, v2))
    check("unknown protein", (a.status_code, a.json()), (b.status_code, b.json()))
bodies = [{"residueChain": "AKYVCKICGYIYDEDAGDPDNGVSPG", "codeLength": 1, "windowSize": 7},
          {"residueChain": "ala lys\tTYR XYZ", "codeLength": 3, "windowSize": 2}]
while len(bodies) < n:
    s = rng.choice(list(seqs.values()))
    w = rng.choice([1, 2, 3, 4, 5, 7, 9])
    at = rng.randrange(max(1, len(s) - w - 6))
    frag = s[at:at + w + (0 if w < 3 else 6)]
    if "-" in frag or "X" in frag or len(frag) < w:
        continue
    if rng.random() < 0.3:
        bodies.append({"residueChain": "".join(THREE[c] for c in frag), "codeLength": 3, "windowSize": w})
    else:
        bodies.append({"residueChain": frag, "codeLength": 1, "windowSize": w})
# v1's loop stops one short of the last position of the longest chain in the database, so a one-residue
# window never finds that residue. v2 does; set it aside.
chains = [v1.get(f"/v1/api/database/chain/{i}").json() for i in range(v1.get("/v1/api/database/chain").json()["length"])]
top = max(c["numResidues"] for c in chains)
unseen = {f"{c['sourcePDB']}_{c['chainID']}": c for c in chains if c["numResidues"] == top}
for c in unseen.values():
    c["last"] = v1.get(f"/v1/api/database/residue/{c['residueIndex'] + top - 1}").json()[0]


def drop_unseen(frames, files):
    for frame, tags in frames.items():
        for tag, c in unseen.items():
            if tag in tags and len(tags[tag][0]) == 1 and tags[tag][0][0]["residueName"] == c["last"]:
                lost, keep = tags[tag][-c["numModels"]:], tags[tag][:-c["numModels"]]
                tags[tag] = keep
                for i in range(len(keep), len(keep) + len(lost)):
                    pre, num = tag.replace("_", ",") + f",{i:02d},", f"{i:02d}"
                    files.pop(f"fragment_data/{frame}/{tag}_{num}.csv")
                    for name in files:
                        if name.count("/") == 1:
                            files[name] = "\n".join(x for x in files[name].splitlines() if not x.startswith(pre))


matches = 0
for body in bodies:
    (sa, fa, ta), (sb, fb, tb) = run(v1, body), run(v2, body)
    # v2 also holds the entries v1's format cannot; drop those before comparing
    fb = {f: {t: m for t, m in tags.items() if t[:4] in known} for f, tags in fb.items()}
    drop_unseen(fb, tb)
    matches += sum(len(m) for tags in fa.values() for m in tags.values())
    check(f"query {body}", (sa, fa), (sb, fb))

    def tidy(files):        # v1 writes lines in random order
        out = {}
        for name, text in files.items():
            if name.count("/") == 2:
                if name.split("/")[2][:4] in known:
                    out[name] = text
            else:
                lines = sorted(x for x in text.splitlines() if x[:4] in known)
                if lines or name.startswith("fragment"):
                    out[name] = lines
        return out
    check(f"tarball {body}", tidy(ta), tidy(tb))
for body in ({"residueChain": "AAA", "codeLength": 2, "windowSize": 2}, {"residueChain": "AAAA", "codeLength": 3, "windowSize": 1},
             {"residueChain": "AA", "codeLength": 1, "windowSize": 9}):
    check(f"error {body}", *((r.status_code, r.json()) for r in (c.post("/v1/api/query", json=body) for c in (v1, v2))))
print(f"{compared} comparisons, {matches} fragment matches in v1, {len(bad)} different")
sys.exit(bool(bad))
