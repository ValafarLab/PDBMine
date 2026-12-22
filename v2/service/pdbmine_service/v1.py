"""The v1 (DiReDB) API on top of the v2 index: same paths, same request and response shapes.

What v1 returned is what comes back here: the first conformation, every model, angles to one decimal,
360 where an angle is undefined, and "-" with angles of 500 where residues are missing.
"""
import csv
import io
import json
import logging
import os
import tarfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from .index import DECODE, GAP, LETTER0
from .search import BadRequest, parse_sequence

log = logging.getLogger("pdbmine.service")
UNDEFINED, MISSING = 3600, 5000          # tenths of a degree


class V1Error(Exception):
    def __init__(self, code, status, error):
        self.code, self.status, self.error = code, status, str(error)


def v1_error_response(_, e):
    return JSONResponse({"status": e.status, "error": e.error}, e.code)


def invalid(e):
    return V1Error(400, "Invalid request", e)


def not_found(e):
    return V1Error(404, "Record Not Found", e)


def tenths(raw, gap=None):
    """Stored angles (hundredths, null = -32768) -> tenths of a degree, v1 conventions."""
    v = raw.astype(np.int32)
    out = np.rint(v / 10).astype(np.int16)
    out[v == -32768] = UNDEFINED
    if gap is not None:
        out[gap] = MISSING
    return out


class V1View:
    """v1's data model: a chain is one author chain of an entry with all its models."""

    def __init__(self, s):
        a = self.a = s.a
        self.s, self.ix = s, s.ix
        chain = a["run_chain"]
        new = np.ones(len(chain), bool)
        new[1:] = chain[1:] != chain[:-1]
        self.first_run = np.flatnonzero(new)                  # v1 chain -> its first run
        self.n_models = np.diff(np.append(self.first_run, len(chain)))
        self.run_v1chain = np.cumsum(new) - 1
        self.chain = chain[self.first_run]
        self.entry = a["chain_entry"][self.chain]
        # An entry's chains are contiguous, but entries are not in ID order
        self.entry_with_chain, self.entry_first, self.entry_chains = np.unique(
            self.entry, return_index=True, return_counts=True)
        self.start, self.length = a["run_start"][self.first_run], a["run_len"][self.first_run]
        self.set_ends = np.cumsum(a["v1_counts"].ravel())     # ordered by offset, then residue letter

    def tag(self, c):
        return f"{self.ix.entry_ids[self.entry[c]]}_{self.auth(c)}"

    def auth(self, c):
        return self.a["chain_auth"][self.chain[c]].decode()

    def protein(self, pdb_id):
        e = self.ix.entry_lookup.get(pdb_id.upper())
        i = np.searchsorted(self.entry_with_chain, e) if e is not None else len(self.entry_with_chain)
        if i == len(self.entry_with_chain) or self.entry_with_chain[i] != e:
            raise not_found(f"{pdb_id.upper()} not found")
        return i

    def models(self, c):
        """(letters, phi, psi) in tenths, for each model of a v1 chain."""
        for r in range(self.first_run[c], self.first_run[c] + self.n_models[c]):
            p = slice(self.a["run_start"][r], self.a["run_start"][r] + self.a["run_len"][r])
            aa = self.a["aa"][p]
            yield DECODE[aa], tenths(self.a["phi"][p], aa == GAP), tenths(self.a["psi"][p], aa == GAP)

    # The jump table and its sets are not stored; they follow from the chains themselves.
    def set_members(self, offset, code):
        c = np.flatnonzero(self.length > offset)
        return c[self.a["aa"][self.start[c] + offset] == code]

    def set_entry(self, offset, code):
        i = offset * (LETTER0 + 26) + code
        return int(self.set_ends[i] - (self.set_ends[i - 1] if i else 0)), int(self.set_ends[i - 1] if i else 0)

    def set_slice(self, index, length):
        out = []
        while length > 0:
            i = int(np.searchsorted(self.set_ends, index, "right"))
            at = index - (int(self.set_ends[i - 1]) if i else 0)
            got = self.set_members(*divmod(i, LETTER0 + 26))[at:at + length].tolist()
            out += got
            index, length = index + len(got), length - len(got)
        return out


_NUM = {}


def _num(t):
    s = _NUM.get(t)
    if s is None:
        s = _NUM[t] = f"{t / 10:.1f}"
    return s


def _records(letters, phi, psi):
    return "[" + ",".join(f'{{"residueName":"{a}","phi":{_num(x)},"psi":{_num(y)}}}'
                          for a, x, y in zip(letters, phi, psi)) + "]"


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


def frame_matches(s, view, m, w):
    """One window's matches in v1's order: (chain tag names, tag number of each match, phi, psi)."""
    m = m[np.lexsort((m.run, m.pos - s.a["run_start"][m.run]))]
    tags, code = np.unique(view.run_v1chain[m.run], return_inverse=True)
    return [view.tag(c) for c in tags], code.astype(np.int32), tenths(s.read("phi", m, w)), tenths(s.read("psi", m, w))


def write_tar(path, frames):
    """The download of v1. frames: (name, fragment, first residue, tag of each match, phi, psi), in tenths."""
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


class Queries:
    """v1 queries: run in the background, kept on disk in compact form, rendered on request."""

    def __init__(self, state):
        self.state, self.cfg = state, state.cfg
        self.pool = ThreadPoolExecutor(max(1, state.cfg.max_concurrent // 2), "v1query")
        self.pending = 0

    def frames(self, req):
        """(name, one-letter fragment, first residue) for each window, named exactly as v1 did."""
        text = "".join(req["residueChain"].split())
        size = req["codeLength"]
        seq, w = parse_sequence(text, size), req["windowSize"]
        return [(f"{i * size:03d}_{text[i * size:(i + w) * size].upper()}", seq[i:i + w], i)
                for i in range(len(seq) - w + 1)]

    def create(self, req):
        frames = self.frames(req)       # reports a bad sequence before anything is queued
        cfg = self.cfg
        if len(frames) + req["windowSize"] - 1 > cfg.max_sequence or req["windowSize"] > cfg.max_window:
            raise BadRequest(f"at most {cfg.max_sequence} residues and a window of {cfg.max_window}")
        release = self.state.get().ix.release
        uid = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([release, req], sort_keys=True)))
        known = self.status(uid)
        if known and known["status"] != "Error":
            return uid, known["status"], False
        if self.pending >= 50:
            raise V1Error(503, "Busy", "too many queries are waiting; try again in a moment")
        self.state.clean_results()
        self._set(uid, status="Running", started=time.time())
        self.pending += 1
        self.pool.submit(self._run, uid, frames)
        return uid, "Running", True

    def _set(self, uid, **kw):
        p = self.state.result_path(uid, "status")
        with open(p + ".tmp", "w") as f:
            json.dump(kw, f)
        os.replace(p + ".tmp", p)

    def status(self, uid):
        p = self.state.result_path(uid, "status")
        if p is None or not os.path.exists(p):
            return None
        with open(p) as f:
            st = json.load(f)
        if st["status"] == "Running" and time.time() - st["started"] > 3600:     # lost in a restart
            return {"status": "Error", "error": "the query did not finish"}
        return st

    def _run(self, uid, frames):
        try:
            with self.state.slot(wait=3000):
                s = self.state.get()
                view = view_of(s)
                out, names, total = {}, {}, 0
                for k, (name, frag, _) in enumerate(frames):
                    if (total + s.count_unfiltered(frag)) * len(frag) > self.cfg.max_v1_residues:
                        raise BadRequest("this query has too many matches for the v1 API; use a longer window, "
                                         "or the v2 API, which returns results in pages")
                    m = s.find(frag)
                    total += len(m)
                    names[str(k)], out[f"t{k}"], out[f"phi{k}"], out[f"psi{k}"] = frame_matches(s, view, m, len(frag))
                p = self.state.result_path(uid, "npz")
                with open(p + ".tmp", "wb") as f:
                    np.savez_compressed(f, meta=json.dumps({"frames": frames, "tags": names}), **out)
                os.replace(p + ".tmp", p)
            self._set(uid, status="Complete", started=time.time())
        except Exception as e:
            log.exception("v1 query %s failed", uid)
            self._set(uid, status="Error", started=time.time(),
                      error=str(e) if isinstance(e, BadRequest) else "the query failed")
        finally:
            self.pending -= 1

    def _load(self, uid):
        """Yield (name, fragment, first residue, tag of each match, phi, psi) per frame."""
        with np.load(self.state.result_path(uid, "npz")) as z:
            meta = json.loads(str(z["meta"]))
            for k, (name, frag, first) in enumerate(meta["frames"]):
                t = meta["tags"][str(k)]
                yield name, frag, first, [t[i] for i in z[f"t{k}"]], z[f"phi{k}"].tolist(), z[f"psi{k}"].tolist()

    def stream_json(self, uid, head):
        yield "{" + "".join(f"{json.dumps(k)}:{json.dumps(v)}," for k, v in head.items()) + '"frames":{'
        for n, (name, frag, _, tags, phi, psi) in enumerate(self._load(uid)):
            yield ("," if n else "") + f'"{name}":{{'
            order = sorted(range(len(tags)), key=tags.__getitem__)       # stable: keeps v1's order in a tag
            prev, buf = None, []
            for i in order:
                buf.append(("," if tags[i] == prev else ("]," if prev else "") + f'"{tags[i]}":[')
                           + _records(frag, phi[i], psi[i]))
                prev = tags[i]
                if len(buf) > 2000:
                    yield "".join(buf)
                    buf = []
            yield "".join(buf) + ("]}" if prev else "}")
        yield "}}"

    def tarball(self, uid):
        path = self.state.result_path(uid, "tar")
        if os.path.exists(path):
            return path
        tmp = f"{path}.{uuid.uuid4().hex}.tmp"
        write_tar(tmp, self._load(uid))
        os.replace(tmp, path)
        return path


def view_of(s):
    if getattr(s, "_v1", None) is None:
        s._v1 = V1View(s)
    return s._v1


def router(state):
    r = APIRouter(prefix="/v1/api", tags=["v1"])
    queries = Queries(state)

    def view():
        return view_of(state.get())

    # ---------------------------------------------------------- proteins ---
    @r.get("/protein")
    def proteins():
        v = view()
        return v.ix.entry_ids[v.entry_with_chain].tolist()

    def _protein(pdb_id, request):
        v = view()
        i = v.protein(pdb_id)
        chains = {}
        for c in range(v.entry_first[i], v.entry_first[i] + v.entry_chains[i]):
            chains.setdefault(v.auth(c), []).append(c)
        want = request.query_params.getlist("chain")
        if want:                         # v1 upper-cased the name; an exact match comes first here
            chains = {k: chains[k] for k in (w if w in chains else w.upper() for w in want) if k in chains}
        return v, v.ix.entry_ids[v.entry_with_chain[i]], chains

    @r.get("/protein/{pdb_id}")
    def protein(pdb_id: str, request: Request):
        v, name, chains = _protein(pdb_id, request)
        body = ",".join(json.dumps(k) + ":[" + ",".join(
            _records(aa, phi.tolist(), psi.tolist()) for c in cs for aa, phi, psi in v.models(c)) + "]"
            for k, cs in sorted(chains.items()))
        return Response(f'{{"proteinName":"{name}","chains":{{{body}}}}}', media_type="application/json")

    @r.get("/protein/{pdb_id}/tarball")
    def protein_tarball(pdb_id: str, request: Request):
        v, name, chains = _protein(pdb_id, request)
        f = io.BytesIO()
        with tarfile.open(fileobj=f, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for k, cs in sorted(chains.items()):
                n = 0
                for c in cs:
                    for aa, phi, psi in v.models(c):
                        _add(tar, f"{name}_{k}_{n:02d}.csv", _model_csv(aa, phi.tolist(), psi.tolist()))
                        n += 1
        return Response(f.getvalue(), media_type="application/tar",
                        headers={"Content-Disposition": f"attachment; filename={name}.tar"})

    # ----------------------------------------------------------- queries ---
    @r.post("/query")
    async def create(request: Request):
        try:
            body = json.loads(await request.body())
            req = {"residueChain": body.get("residueChain", ""), "codeLength": body.get("codeLength", 0),
                   "windowSize": body.get("windowSize", 0)}
            if not isinstance(req["residueChain"], str) or type(req["codeLength"]) is not int \
                    or type(req["windowSize"]) is not int:
                raise ValueError("residueChain must be text; codeLength and windowSize whole numbers")
        except (ValueError, AttributeError) as e:
            raise invalid(e) from None
        if req["windowSize"] > len(req["residueChain"]):
            raise invalid("the window length cannot be larger that the length of the residue chain")
        if req["windowSize"] < 1:
            raise invalid("the window length must be at least 1")
        try:
            uid, status, new = queries.create(req)
        except BadRequest as e:
            raise invalid(e) from None
        return JSONResponse({"status": status, "queryID": uid}, 201 if new else 200)

    @r.get("/query/{uid}")
    def result(uid: str, request: Request):
        st = queries.status(uid)
        if st is None:
            raise not_found("no such query, or its results have expired")
        show = {x.lower() for x in request.query_params.getlist("show")} or {"status", "queryid", "frames"}
        head = {}
        if "status" in show:
            head["status"] = st["status"]
        if "queryid" in show:
            head["queryID"] = uid
        if st.get("error"):
            head["error"] = st["error"]
        if "frames" not in show or st["status"] != "Complete":
            return JSONResponse(head)
        return StreamingResponse(queries.stream_json(uid, head), media_type="application/json")

    @r.get("/query/{uid}/tarball")
    def tarball(uid: str):
        st = queries.status(uid)
        if st is None or st["status"] != "Complete":
            raise not_found("no finished query with this id")
        with state.slot():
            path = queries.tarball(uid)
        return FileResponse(path, media_type="application/x-tar", filename=uid + ".tar")

    # ---------------------------------------------------------- database ---
    # Browsing endpoints. v1 exposed its file layout here; the same records are derived from the index.
    FIELDS = {
        "jumptable": ("JumpTableEntry", ["residueName", "padding", "resIndex", "setNumMembers", "setStartIndex"]),
        "setmember": ("SetMember", []), "pdbdata": ("PDBRec", ["name", "numChains", "chainIndex"]),
        "chain": ("Chain", ["sourcePDB", "sourceIndex", "chainID", "padding", "numModels", "numResidues",
                            "modelLength", "modelIndex", "residueIndex"]),
        "dihedral": ("Dihedral", ["phi", "psi"]), "residue": ("Residue", []),
    }

    def lengths(v):
        return {"jumptable": int(np.count_nonzero(v.a["v1_counts"])), "setmember": int(v.set_ends[-1]),
                "pdbdata": len(v.entry_with_chain), "chain": len(v.chain), "dihedral": v.ix.n, "residue": v.ix.n}

    def manifest_of(v):
        out, start = [], 32 + 6 * 32
        for i, ((kind, n), size) in enumerate(zip(lengths(v).items(), (16, 4, 12, 32, 4, 1))):
            label = ("JumpTable", "SetMembers", "PDBData", "Chains", "Dihedrals", "Residues")[i]
            out.append({"label": label, "sectionID": i, "size": size, "numEntries": n, "start": start})
            start += n * size
        return out

    def number(text):
        try:
            return int(text)
        except ValueError as e:
            raise invalid(e) from None

    def index_in(text, n):
        i = number(text)
        if not 0 <= i < n:
            raise not_found(f"Index {i} is not in range")
        return i

    def span(index, length, n):
        i, k = index_in(index, n), number(length)
        if k < 0 or k > 100_000 or i + k > n:
            raise not_found(f"Index {i} is not in range")
        return i, k

    @r.get("/database/header")
    def header():
        return {"signature": "AngleDat", "versionInfo": "2.0.0", "endianType": "Little", "manifestStart": 32,
                "manifestEntries": 6}

    @r.get("/database/manifest")
    def manifest():
        return manifest_of(view())

    @r.get("/database/manifest/{index}")
    def manifest_at(index: str):
        return manifest_of(view())[index_in(index, 6)]

    @r.get("/database/jumptable/keys")
    def jump_keys():
        off, code = np.nonzero(view().a["v1_counts"])
        return [{"resIndex": o, "residueName": n} for o, n in zip(off.tolist(), DECODE[code].tolist())]

    @r.get("/database/jumptable/residue/{residue}/index/{index}")
    def jump_entry(residue: str, index: str):
        v, i = view(), number(index)
        hit = np.flatnonzero(DECODE == residue.upper())
        if len(hit) and 0 <= i < len(v.a["v1_counts"]):
            n, start = v.set_entry(i, int(hit[0]))
            if n:
                return {"residueName": residue.upper(), "padding": 0, "resIndex": i, "setNumMembers": n,
                        "setStartIndex": start}
        raise not_found(f"Record &{{{i} {residue.upper()}}} was not found")

    @r.get("/database/setmember/{index}")
    def set_member(index: str):
        v = view()
        return v.set_slice(index_in(index, int(v.set_ends[-1])), 1)[0]

    @r.get("/database/setmember/{index}/length/{length}")
    def set_members(index: str, length: str):
        v = view()
        return v.set_slice(*span(index, length, int(v.set_ends[-1])))

    @r.get("/database/pdbdata/{pdb_id}")
    def pdb_entry(pdb_id: str):
        v = view()
        i = v.protein(pdb_id)
        return {"name": pdb_id.upper(), "numChains": int(v.entry_chains[i]), "chainIndex": int(v.entry_first[i])}

    @r.get("/database/chain/{index}")
    def chain(index: str):
        v = view()
        c = index_in(index, len(v.chain))
        n = int(v.length[c])
        # Models follow one another with one separator, so model j starts at modelIndex + j * modelLength
        return {"sourcePDB": str(v.ix.entry_ids[v.entry[c]]),
                "sourceIndex": int(np.searchsorted(v.entry_with_chain, v.entry[c])), "chainID": v.auth(c),
                "padding": 0, "numModels": int(v.n_models[c]), "numResidues": n, "modelLength": n + 1,
                "modelIndex": int(v.start[c]), "residueIndex": int(v.start[c])}

    @r.get("/database/dihedral/{index}")
    def dihedral(index: str):
        v = view()
        p = index_in(index, v.ix.n)
        gap = v.a["aa"][p:p + 1] < LETTER0
        return {k: float(tenths(v.a[k][p:p + 1], gap)[0]) / 10 for k in ("phi", "psi")}

    @r.get("/database/residue/{index}")
    def residue(index: str):
        v = view()
        p = index_in(index, v.ix.n)
        return DECODE[v.a["aa"][p:p + 1]].tolist()

    @r.get("/database/residue/{index}/length/{length}")
    def residues(index: str, length: str):
        v = view()
        p, k = span(index, length, v.ix.n)
        return DECODE[v.a["aa"][p:p + k]].tolist()

    @r.get("/database/{kind}")
    def summary(kind: str):
        if kind not in FIELDS:
            raise not_found(f"no such record type: {kind}")
        name, fields = FIELDS[kind]
        out = {"recordType": name, "fieldNames": fields, "length": lengths(view())[kind]}
        if not fields:
            del out["fieldNames"]
        return out

    return r
