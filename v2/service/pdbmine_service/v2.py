"""The v2 API: every field, with filters. Nothing here keeps state except uploaded target lists."""
import asyncio
import os
import tempfile
import time
from contextlib import contextmanager
from functools import wraps
from typing import Annotated

import numpy as np
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, FailFast, Field, model_validator
from pydantic_core import PydanticCustomError

from .index import CLUSTER_LEVELS, DECODE, GAP, LETTER0, SS_CODES
from .search import ANGLES, CONFORMERS, FIRST, MAJOR, BadRequest, Filters, Matches, NotFound, parse_sequence
from .state import CLIENT
from .targets import Targets
from .v1_format import frame_matches, write_tar

NUMERIC = (*ANGLES, "acc", "bfactor", "occupancy")
DECIMALS = {**{k: 2 for k in ANGLES}, "acc": 1, "bfactor": 2, "occupancy": 4}
MAX_IDS = 20_000
Texts = Annotated[list[str], FailFast()]       # one error, not one for each wrong item: collecting those holds up everyone


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def few_fields(cls, data):
        if isinstance(data, dict) and len(data) > 100:      # each unknown one would be an error of its own
            raise PydanticCustomError("too_many_fields", "too many fields")
        return data


class FilterModel(Strict):
    before: str | None = Field(None, description="Keep entries strictly before this date (YYYY-MM-DD)")
    date_field: str = Field("release", description="release or deposition")
    methods: Texts = Field([], max_length=100)
    max_resolution: float | None = None
    max_r_free: float | None = None
    include_ids: Texts = Field([], max_length=MAX_IDS)
    exclude_ids: Texts = Field([], max_length=MAX_IDS)
    exclude_identity: int | None = Field(None, description="Also drop chains sharing a sequence cluster at this "
                                                           "percent identity with anything excluded; needs "
                                                           "exclude_ids or exclude_targets")
    exclude_targets: str | None = Field(None, description="id returned by /targets")
    taxonomy_ids: Texts = Field([], max_length=1000)
    uniprot: Texts = Field([], max_length=1000)
    nonredundant: int | None = Field(None, description="Keep one chain per sequence cluster at this identity")
    models: str = Field("all", description="all or first")
    conformers: str = Field("first", description="first, major or all")
    max_bfactor: float | None = Field(None, description="For every residue of the match, not only the one asked about")
    min_occupancy: float | None = Field(None, ge=0, le=1, description="For every residue of the match")
    exclude_modified: bool = Field(False, description="Drop matches with a modified residue anywhere in the window")


class Query(Strict):
    sequence: str
    code_length: int = 1
    window: int = 5
    filters: FilterModel = FilterModel()


class Region(Strict):
    """The matches whose angles at one residue lie in a rectangle of the plot. /matches and /export return only those;
    /density still counts all matches, and describes those in the rectangle as `selected`."""
    residue: int = Field(ge=0, description="Residue of the sequence, counted from 0")
    x: str = "phi"
    y: str = "psi"
    x_range: tuple[float, float] = Field(description="From, to, in degrees; [170, -170] crosses 180")
    y_range: tuple[float, float]


class FrameQuery(Query):
    frame: int = Field(0, ge=0, description="Which window of the sequence, counted from 0")


class MatchQuery(FrameQuery):
    region: Region | None = None
    offset: int = Field(0, ge=0)
    limit: int = Field(50, ge=1, le=1000)


class DensityQuery(Query):
    residue: int = Field(ge=0, description="Residue of the sequence, counted from 0")
    frame: int | None = Field(None, ge=0, description="One window; left out, all windows covering the residue, and "
                                                             "a residue found through several of them counts once for each")
    x: str = "phi"
    y: str = "psi"
    bins: int = 72
    fine_bins: int | None = Field(None, description="Also count in this many bins, as `fine_counts`, for smoothing")
    points: int = Field(0, ge=0, le=5000, description="Also list the angle pairs, when there are at most this many; "
                                                          "null when there are more")
    region: Region | None = Field(None, description="Also describe the matches in this region, as `selected`, with their own "
                                                    "`counts`. `counts`, `fine_counts` and `points` stay over all matches")


class StructureQuery(Query):
    angles: Texts = Field([], max_length=2, description="Two angles, such as phi and psi: also count each of them "
                                                            "at every residue, over the matches that have both")
    bins: int = 72


class ExportQuery(Query):
    frame: int | None = Field(None, ge=0, description="One window; left out, all of them")
    region: Region | None = Field(None, description="Leaves out the windows that do not contain its residue")
    format: str = Field("csv", description="csv, parquet, or v1: the tar of small files that PDBMine 1 returned")


class TargetUpload(Strict):
    fasta: str
    identity: int = 30
    coverage: float = 0.5


class Download(FileResponse):
    """A temporary file, deleted when it is sent, when the visitor leaves, or when it takes too long."""

    def __init__(self, path, seconds, state, **kw):
        super().__init__(path, **kw)
        self.seconds, self.state = seconds, state
        self.held = CLIENT.get(), os.path.getsize(path)
        state.hold(*self.held)

    async def __call__(self, scope, receive, send):
        try:
            async with asyncio.timeout(self.seconds):
                await super().__call__(scope, receive, send)
        finally:
            os.remove(self.path)
            self.state.hold(self.held[0], -self.held[1])


def _clean(v, digits):
    return [None if x != x else round(x, digits) for x in v]


class Reader:
    """Turns matches into the records the API returns."""

    def __init__(self, s):
        self.s, self.a, self.ix = s, s.a, s.ix

    def conformation(self, code):
        return {FIRST: "first", MAJOR: "major"}.get(code) or self.s.labels[code].decode()

    def entry(self, e):
        a, n = self.a, self.ix.names

        def day(v):
            v = int(v)
            return f"{v // 10000}-{v // 100 % 100:02d}-{v % 100:02d}" if v else None

        def num(v, d):
            return None if np.isnan(v) else round(float(v), d)
        return {"entry": str(self.ix.entry_ids[e]), "method": n["method"][a["entry_method"][e]] or None,
                "resolution": num(a["entry_resolution"][e], 2), "r_free": num(a["entry_r_free"][e], 4),
                "released": day(a["entry_released"][e]), "deposited": day(a["entry_deposited"][e])}

    def chain(self, c):
        a, n = self.a, self.ix.names
        return {"chain": a["chain_auth"][c].decode(), "label_chain": a["chain_label"][c].decode(),
                "organism": n["organism"][a["chain_organism"][c]] or None,
                "taxonomy_id": n["taxonomy_id"][a["chain_taxonomy_id"][c]] or None,
                "uniprot": n["uniprot"][a["chain_uniprot"][c]] or None,
                "cluster_90": int(a["chain_cluster90"][c]) if a["chain_cluster90"][c] >= 0 else None}

    def residues(self, m, w):
        """Per match: {field: [value per residue]}."""
        s = self.s
        seq, auth, ins = s.numbering(m, w)
        conf, cocc = s.conformations(m, w)
        ss = np.array([None, *SS_CODES[1:]], object)[s.read("ss", m, w)]
        cols = {"aa": DECODE[s.read("aa", m, w)], "name": s.resnames(m, w), "seq_position": seq,
                "author_number": auth, "insertion_code": ins, "altloc": conf, "ss": ss}
        nums = {k: s.values(k, m, w) for k in NUMERIC}
        rsa = s.rsa(m, w)
        out = []
        for i in range(len(m)):
            d = {k: v[i].tolist() for k, v in cols.items()}
            for k in ("insertion_code", "altloc"):
                d[k] = [x or None for x in d[k]]
            for k, v in nums.items():
                d[k] = _clean(v[i].tolist(), DECIMALS[k])
            d["rsa"] = _clean(rsa[i].tolist(), 3)
            d["conformation_occupancy"] = _clean(cocc[i].tolist(), 4)
            out.append(d)
        return out

    def residues_flat(self, m):
        """The same for single residues: {field: [value per residue]}."""
        rows = self.residues(m, 1)
        return {k: [r[k][0] for r in rows] for k in rows[0]} if rows else {}

    def matches(self, m, w):
        out = []
        for i, res in enumerate(self.residues(m, w)):
            c = self.a["run_chain"][m.run[i]]
            out.append({**self.entry(self.a["chain_entry"][c]), **self.chain(c),
                        "model": int(self.a["run_model"][m.run[i]]), "conformation": self.conformation(int(m.conf[i])),
                        "residues": res})
        return out

    def table(self, m, w, frame, first):
        """One row per residue of each match, for downloads."""
        s, a, n = self.s, self.a, len(m)
        chain = a["run_chain"][m.run]
        ent = a["chain_entry"][chain]

        def rep(v):
            return np.repeat(v, w)

        def pick(values, codes):
            return pa.DictionaryArray.from_arrays(pa.array(codes.astype(np.int32)), pa.array(values)).cast(pa.string())

        def num(v, d, t=pa.float32()):
            v = np.round(v.ravel(), d)
            return pa.array(v, pa.float64(), mask=np.isnan(v)).cast(t)

        def text(v):
            v = v.ravel()
            return pa.array(v.tolist(), pa.string(), mask=v == "")
        seq, auth, ins = s.numbering(m, w)
        conf, cocc = s.conformations(m, w)
        cols = {
            "window": pa.array(np.full(n * w, frame, np.int32)),
            "query_position": pa.array(np.tile(np.arange(first, first + w, dtype=np.int32), n)),
            "match": None,
            "entry": pa.array(rep(self.ix.entry_ids[ent]).tolist(), pa.string()),
            "chain": pa.array(rep(a["chain_auth"][chain]).astype("U").tolist(), pa.string()),
            "label_chain": pa.array(rep(a["chain_label"][chain]).astype("U").tolist(), pa.string()),
            "model": pa.array(rep(a["run_model"][m.run])),
            "conformation": pa.array(rep(np.array([self.conformation(int(c)) for c in m.conf], object)).tolist(),
                                     pa.string()),
            "seq_position": pa.array(seq.ravel()), "author_number": pa.array(auth.ravel()),
            "insertion_code": text(ins), "altloc": text(conf),
            "residue": text(s.resnames(m, w)), "aa": text(DECODE[s.read("aa", m, w)]),
        }
        cols.update({k: num(s.values(k, m, w), DECIMALS[k]) for k in ANGLES})
        cols["ss"] = pick([None, *SS_CODES[1:]], s.read("ss", m, w).ravel())
        cols["acc"] = num(s.values("acc", m, w), 1)
        cols["rsa"] = num(s.rsa(m, w), 3)
        cols["bfactor"], cols["occupancy"] = num(s.values("bfactor", m, w), 2), num(s.values("occupancy", m, w), 4)
        cols["conformation_occupancy"] = num(cocc, 4)
        for k, d in (("resolution", 2), ("r_free", 4)):
            cols[k] = num(rep(a["entry_" + k][ent]).astype(np.float64), d)
        cols["method"] = pick([x or None for x in self.ix.names["method"]], rep(a["entry_method"][ent]))
        for k, src in (("released", "entry_released"), ("deposited", "entry_deposited")):
            v = rep(a[src][ent])
            cols[k] = pa.array([f"{x // 10000}-{x // 100 % 100:02d}-{x % 100:02d}" if x else None for x in v.tolist()],
                               pa.string())
        for k in ("organism", "uniprot"):
            cols[k] = pick([x or None for x in self.ix.names[k]], rep(a["chain_" + k][chain]))
        return cols


def router(state):
    r = APIRouter(prefix="/v2/api", tags=["v2"])
    cfg, targets = state.cfg, Targets(state)

    def heavy(f):
        """Takes a turn, and writes the JSON there and not in the thread that serves everyone."""
        @wraps(f)
        def run(*args, **kw):
            with state.slot():
                return JSONResponse(f(*args, **kw))
        return run

    def prepare(q):
        s = state.get()
        seq = parse_sequence(q.sequence, q.code_length)
        if len(seq) > cfg.max_sequence:
            raise BadRequest(f"the sequence can have at most {cfg.max_sequence} residues")
        if not 1 <= q.window <= cfg.max_window:
            raise BadRequest(f"the window must be between 1 and {cfg.max_window}")
        if q.window > len(seq):
            raise BadRequest("the window is longer than the sequence")
        f = q.filters.model_dump()
        uid = f.pop("exclude_targets")
        if f["exclude_identity"] is not None and not f["exclude_ids"] and not uid:
            raise BadRequest("exclude_identity needs exclude_ids or exclude_targets: it also drops the chains similar to "
                             "those excluded")
        chains = tuple(targets.load(uid, s)[1].tolist()) if uid else ()
        flt = Filters(**{k: tuple(v) if isinstance(v, list) else v for k, v in f.items()}, exclude_chains=chains)
        s.chain_mask(flt)                       # reports a bad filter before any searching
        return s, [seq[i:i + q.window] for i in range(len(seq) - q.window + 1)], flt

    def about(s, q):
        """What every answer to a search starts with. Ids that are not entries match nothing, so they are listed."""
        return {"release": s.ix.release, "unknown_ids": s.unknown_ids(q.filters.include_ids + q.filters.exclude_ids)}

    def frame_of(frames, i):
        if i >= len(frames):
            raise BadRequest(f"there are {len(frames)} windows, counted from 0")
        return frames[i]

    def sizes(s, frames):
        """How many fragments each window reads."""
        out = [s.count_unfiltered(f) for f in frames]
        if sum(out) > cfg.max_scan:
            raise BadRequest(f"this would read {sum(out):,} fragments; use a longer window")
        return out

    @contextmanager
    def reading(s, frames, one_by_one=False):
        """Memory for the matches of these windows, or for the largest when they are not kept."""
        n = sizes(s, frames)
        with state.reading(max(n) if one_by_one else sum(n)):
            yield

    def select(s, m, region, frame, w):
        if region is None:
            return m
        if not 0 <= region.residue - frame < w:
            raise BadRequest("that window does not contain the residue of the region")
        return m[s.in_region(m, region.residue - frame, region.x, region.y, region.x_range, region.y_range)]

    def composition(ss):
        return {"ss": {c: int(k) for c, k in zip(SS_CODES[1:], ss[1:]) if k}, "ss_missing": int(ss[0])}

    @r.get("/info")
    def info():
        s = state.get()
        i, a = s.ix.info, s.a
        return {"release": s.ix.release, "built": i.get("built_utc"), "latest_release_date": i.get("latest_release_date"),
                "entries": len(a["entry_id"]), "chains": len(a["chain_entry"]), "chain_models": len(a["run_chain"]),
                "residues": s.ix.meta["n_residues"], "alternate_conformations": len(s.alt_pos),
                "versions": {**(i.get("versions_t1") or {}), **(i.get("versions_t2") or {})},
                "options": {"methods": sorted(m for m in s.ix.names["method"] if m), "conformers": list(CONFORMERS),
                            "models": ["all", "first"], "date_fields": ["release", "deposition"],
                            "identity_levels": list(CLUSTER_LEVELS), "angles": list(ANGLES),
                            "export_formats": ["csv", "parquet", "v1"], "target_search": targets.available()},
                "limits": {"sequence": cfg.max_sequence, "window": cfg.max_window,
                           "page_residues": cfg.max_page, "export_rows": cfg.max_export_rows, "body_bytes": cfg.max_body}}

    @r.get("/organisms")
    def organisms(q: str = "", taxonomy_id: str = "", limit: int = 20):
        """Look up organisms by part of their name, or by taxonomy id; most chains first."""
        text, ids = q.strip().lower()[:100], {x.strip() for x in taxonomy_id.split(",") if x.strip()}
        hit = [o for o in state.get().organisms if (o[0] in ids if ids else text in o[2] or text == o[0])]
        if text and not ids:        # its common or usual name starts with the text; then any other hit
            hit.sort(key=lambda o: not (o[1].lower().startswith(text) or o[0] == text or
                                        any(x.startswith(text) for x in o[2].split("\n", 1)[0].split(", "))))
        return {"organisms": [{"taxonomy_id": t, "name": n, "chains": c} for t, n, _, c in
                              hit[:max(1, min(limit, 100))]]}

    @r.post("/search")
    @heavy
    def search(q: Query):
        """How often each window of the sequence occurs."""
        t = time.perf_counter()
        s, frames, flt = prepare(q)
        seen = dict.fromkeys(frames)
        with reading(s, seen, one_by_one=True):
            for f in seen:
                state.check_time()
                seen[f] = s.counts(s.find(f, flt))
        return {**about(s, q), "window": q.window,
                "frames": [{"frame": i, "sequence": f, **seen[f]} for i, f in enumerate(frames)],
                "seconds": round(time.perf_counter() - t, 3)}

    @r.post("/structure")
    @heavy
    def structure(q: StructureQuery):
        """Secondary structure at every residue of the sequence, over all windows that cover it. With `angles`, the
        distribution of each angle as well."""
        s, frames, flt = prepare(q)
        w, n_res = q.window, len(frames) + q.window - 1
        if len(q.angles) == 1:
            raise BadRequest("angles must be two angles")
        s.check_bins(q.bins)
        n = np.zeros((n_res, len(SS_CODES)), np.int64)
        turns = np.zeros((n_res, 2, q.bins if q.angles else 0), np.int64)
        where = {}
        for i, f in enumerate(frames):
            where.setdefault(f, []).append(i)
        with reading(s, where, one_by_one=True):
            for f, at in where.items():
                state.check_time()
                m = s.find(f, flt)
                ss, t = s.ss_counts(m, w), s.profile(m, w, q.angles, q.bins) if q.angles else 0
                for i in at:
                    n[i:i + w] += ss
                    turns[i:i + w] += t
        out = [composition(x) for x in n]
        if q.angles:
            for r, t in zip(out, turns.tolist()):
                r["angles"] = t
        return {**about(s, q), "residues": out}

    @r.post("/matches")
    @heavy
    def matches(q: MatchQuery):
        """The matches of one window, a page at a time."""
        s, frames, flt = prepare(q)
        frag = frame_of(frames, q.frame)
        with reading(s, [frag]):
            m = select(s, s.find(frag, flt), q.region, q.frame, len(frag))
            page = m[q.offset:q.offset + q.limit]
            if len(page) * len(frag) > cfg.max_page:
                raise BadRequest(f"a page can hold {cfg.max_page:,} residues; use a limit of "
                                 f"{cfg.max_page // len(frag)} or less for this window")
            page = Reader(s).matches(page, len(frag))
        return {**about(s, q), "frame": q.frame, "sequence": frag, "total": len(m), "offset": q.offset, "matches": page}

    @r.post("/density")
    @heavy
    def density(q: DensityQuery):
        """Angle distribution and secondary structure at one residue of the sequence."""
        s, frames, flt = prepare(q)
        w, n_res = q.window, len(frames) + q.window - 1
        if q.residue >= n_res:
            raise BadRequest(f"the sequence has {n_res} residues, counted from 0")
        if q.frame is None:
            use = range(max(0, q.residue - w + 1), min(len(frames), q.residue + 1))
        else:
            frame_of(frames, q.frame)
            if not 0 <= q.residue - q.frame < w:
                raise BadRequest("that window does not contain the residue")
            use = [q.frame]
        with reading(s, [frames[i] for i in use]):
            total, fine, ss, n, points, found, parts, ss_in, inside = 0, 0, 0, 0, [], [], [], 0, 0
            for i in use:
                state.check_time()
                m, off = s.find(frames[i], flt), q.residue - i
                vx, vy = s.angle(q.x, m, off), s.angle(q.y, m, off)
                total = total + s.density(vx, vy, q.bins)
                if q.fine_bins is not None:
                    fine = fine + s.density(vx, vy, q.fine_bins)
                ss = ss + s.ss_counts(Matches(m.pos + off, m.conf, m.run), 1)[0]
                n += len(m)
                found.append(m)
                if q.points and total.sum() <= q.points:
                    ok = (vx > -32768) & (vy > -32768)
                    points += np.stack([vx[ok], vy[ok]], axis=1).tolist()
                if q.region and 0 <= q.region.residue - i < w:
                    m = select(s, m, q.region, i, w)
                    parts.append(m)
                    ss_in = ss_in + s.ss_counts(Matches(m.pos + off, m.conf, m.run), 1)[0]
                    inside = inside + s.density(s.angle(q.x, m, off), s.angle(q.y, m, off), q.bins)
            pairs = int(total.sum())
            out = {**about(s, q), "residue": q.residue, "windows": list(use), "matches": n,
                   "clusters_90": s.distinct(found, 90), "x": q.x,
                   "y": q.y, "bins": q.bins, "with_angles": pairs, "counts": total.tolist(), **composition(ss)}
            if q.fine_bins is not None:
                out["fine_counts"] = fine.tolist()
            if q.points:
                out["points"] = [[a / 100, b / 100] for a, b in points] if pairs <= q.points else None
            if q.region:
                if not parts:
                    raise BadRequest("no window contains both residues")
                both = Matches(*(np.concatenate([getattr(m, k) for m in parts]) for k in Matches.__slots__))
                out["selected"] = {**s.counts(both), "clusters_90": s.distinct(parts, 90),
                                   "counts": inside.tolist(), **composition(ss_in)}
        return out

    @r.post("/export")
    def export(q: ExportQuery):
        """All matches with every field, one row per residue; or phi and psi only, in the layout of PDBMine 1."""
        with state.exporting(), state.slot(5 * cfg.max_seconds):
            return write_export(q)

    def write_export(q):
        s, frames, flt = prepare(q)
        if q.format not in ("csv", "parquet", "v1"):
            raise BadRequest("format must be csv, parquet or v1")
        use = range(len(frames)) if q.frame is None else [q.frame]
        if q.frame is not None:
            frame_of(frames, q.frame)
        if q.region is not None and q.frame is None:
            use = [i for i in use if 0 <= q.region.residue - i < q.window]
            if not use:
                raise BadRequest(f"the sequence has {len(frames) + q.window - 1} residues, counted from 0")
        w, reader, rows = q.window, Reader(s), 0
        ext = "tar" if q.format == "v1" else q.format
        fd, path = tempfile.mkstemp(prefix="export_", suffix="." + ext, dir=cfg.results)

        def found_in(i):
            """The matches to export. Memory is held only while looking: the limits below bound what is kept."""
            state.check_time()
            with state.reading(size_of[i]):
                return select(s, s.find(frames[i], flt), q.region, i, w)

        def v1_frames():
            """The same filters and region, but v1's one file per match."""
            found, n = [], 0
            for i in use:
                found.append((i, found_in(i)))
                n += len(found[-1][1])
                if n * w > cfg.max_v1_residues or n > cfg.max_v1_files:
                    raise BadRequest(f"too many matches for the v1 format, which stops at {cfg.max_v1_files:,} matches or "
                                     f"{cfg.max_v1_residues:,} residues; add filters or export one window at a time")
            for i, m in found:
                state.check_time()
                names, tag, phi, psi = frame_matches(s, m, w)
                # A file name can have 255 characters; the number in front keeps shortened ones apart
                yield (f"{i * q.code_length:03d}_{''.join(spelled[i:i + w])[:200]}", frames[i], i, [names[k] for k in tag],
                       phi.tolist(), psi.tolist())
        os.close(fd)
        try:
            size_of = dict(zip(use, sizes(s, [frames[i] for i in use])))
            writer = None
            if q.format == "v1":
                text = "".join(q.sequence.split()).upper()
                spelled = [text[k:k + q.code_length] for k in range(0, len(text), q.code_length)]
                write_tar(path, v1_frames(), state.check_time)
            for i in use if q.format != "v1" else ():
                m = found_in(i)
                rows += len(m) * w
                if rows > cfg.max_export_rows:
                    raise BadRequest(f"more than {cfg.max_export_rows:,} rows; add filters, use a longer window, "
                                     "or export one window at a time")
                size = max(1, 140_000 // w)
                for at in range(0, max(len(m), 1), size):
                    state.check_time()
                    part = m[at:at + size]
                    cols = reader.table(part, w, i, i)
                    cols["match"] = pa.array(np.repeat(np.arange(at, at + len(part), dtype=np.int32), w))
                    t = pa.table(cols)
                    if writer is None:
                        writer = pacsv.CSVWriter(path, t.schema) if q.format == "csv" else \
                            pq.ParquetWriter(path, t.schema, compression="zstd")
                    writer.write_table(t)
            if writer:
                writer.close()
        except BaseException:
            os.remove(path)
            raise
        media = {"csv": "text/csv", "parquet": "application/vnd.apache.parquet", "v1": "application/x-tar"}[q.format]
        part = (f"_{frames[q.frame][:20]}_window{q.frame + 1}" if q.frame is not None else "_all-windows") + \
            ("_region" if q.region else "") + ("_v1" if q.format == "v1" else "")
        return Download(path, cfg.max_download, state, media_type=media, filename=f"pdbmine_{s.ix.release}_w{w}{part}.{ext}")

    @r.post("/targets")
    def upload_targets(q: TargetUpload):
        """Find all PDB chains similar to the uploaded sequences; pass the id as exclude_targets."""
        uid = targets.search(q.fasta, q.identity, q.coverage)
        return target_result(uid)

    @r.get("/targets/{uid}")
    @heavy
    def target_result(uid: str):
        s = state.get()
        res, chains = targets.load(uid, s)
        entries = np.unique(s.a["chain_entry"][chains])
        return {"id": uid, "release": res["release"], "identity": res["identity"], "coverage": res["coverage"],
                "excluded_chains": len(chains), "excluded_entries": len(entries), "targets": res["targets"]}

    @r.get("/protein/{pdb_id}")
    @heavy
    def protein(pdb_id: str, chain: str | None = None, label_chain: str | None = None, conformers: str = "first",
                models: str = "first", coordinates: bool = False, residues: bool = True):
        """All residues of one entry. Values are listed per residue; gaps appear as jumps in seq_position.
        `residues=false` lists the chains only. `chain` is the author's name of a chain, or the PDB's (label) name where
        no chain has that author name; `label_chain` is only the latter."""
        s = state.get()
        a, rd = s.a, Reader(s)
        e = s.ix.entry_lookup.get(pdb_id.upper())
        if e is None:
            raise NotFound(f"{pdb_id.upper()} is not in this release")
        if conformers not in CONFORMERS or models not in ("all", "first"):
            raise BadRequest("conformers must be first, major or all; models must be all or first")
        lo, hi = np.searchsorted(a["chain_entry"], [e, e + 1])
        out, size, use = [], 0, range(lo, hi)
        if chain is not None:
            use = [c for c in use if a["chain_auth"][c].decode() == chain] or \
                [c for c in use if a["chain_label"][c].decode() == chain]
        if label_chain is not None:
            use = [c for c in use if a["chain_label"][c].decode() == label_chain]
        for c in use:
            runs = s.ix.run_order[s.ix.chain_runs[c]:s.ix.chain_runs[c + 1]]
            if not residues:
                out.append({**rd.chain(c), "models": len(runs),
                            "length": int(a["run_len"][runs[0]]) if len(runs) else 0})
                continue
            for run in runs[:1] if models == "first" else runs:
                start, n = int(a["run_start"][run]), int(a["run_len"][run])
                size += n
                state.check_time()
                if size > cfg.max_page:
                    raise BadRequest(f"more than {cfg.max_page:,} residues; ask for one chain or the first model")
                pos = np.arange(start, start + n)
                pos = pos[a["aa"][pos] >= LETTER0]
                conf = np.full(len(pos), MAJOR if conformers == "major" else FIRST, np.int16)
                if conformers == "all":
                    i, j = np.searchsorted(s.alt_pos, [start, start + n])
                    pos, conf = np.append(pos, s.alt_pos[i:j]), np.append(conf, s.alt_code[i:j])
                    order = np.lexsort((conf, pos))
                    pos, conf = pos[order], conf[order]
                m = Matches(pos, conf, np.full(len(pos), run))
                cols = rd.residues_flat(m)
                if coordinates:
                    cols.update(coords(s, pdb_id.upper(), a["chain_label"][c].decode(), int(a["run_model"][run]),
                                       cols["seq_position"], cols["altloc"]))
                out.append({**rd.chain(c), "model": int(a["run_model"][run]),
                            "gaps": int((a["aa"][start:start + n] == GAP).sum()), "residues": cols})
        if not out and (chain is not None or label_chain is not None):
            raise NotFound(f"{pdb_id.upper()} has no protein chain {label_chain if chain is None else chain}")
        return {"release": s.ix.release, **rd.entry(e), "models": int(a["entry_models"][e]), "chains": out}

    def coords(s, pdb_id, asym, model, seq, altloc):
        mid = (pdb_id[1:3] if len(pdb_id) == 4 else pdb_id[-3:-1]).lower()
        path = os.path.join(cfg.releases, s.ix.release, "residues", mid + ".parquet")
        if not os.path.exists(path):
            raise BadRequest("coordinates are not available on this server")
        names = [f"{x}_{c}" for x in ("n", "ca", "c", "o") for c in "xyz"]
        t = pq.read_table(path, columns=["label_seq", "altloc", *names], filters=[
            ("pdb_id", "=", pdb_id), ("label_asym_id", "=", asym), ("model", "=", model)]).to_pydict()
        at = {(q, l or None): i for i, (q, l) in enumerate(zip(t["label_seq"], t["altloc"]))}
        rows = [at[q, l] for q, l in zip(seq, altloc)]
        return {"xyz_" + x: [[None if t[f"{x}_{c}"][i] is None else round(t[f"{x}_{c}"][i], 3) for c in "xyz"]
                             for i in rows] for x in ("n", "ca", "c", "o")}

    return r
