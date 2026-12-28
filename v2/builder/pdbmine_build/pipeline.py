"""Run tier 1 / tier 2 over many entries in parallel, writing each result to the cache."""
import logging
import multiprocessing as mp
import os
import time

import gemmi
import pyarrow as pa

from . import cache
from .dssp import dssp_version
from .entry import pdb_id_from_path, tier1, tier2
from .schema import RES_T1, RES_T2

log = logging.getLogger("pdbmine")


def versions(stage):
    v = {"gemmi": gemmi.__version__, "pyarrow": pa.__version__}
    if stage == "t2":
        v["dssp"] = dssp_version()
    return v


def _t1_job(args):
    path, cache_dir, last_modified, ver = args
    pdb_id = pdb_id_from_path(path)
    try:
        fp = cache.file_fingerprint(path)
        entry, chains, rows, stats = tier1(path)
        entry["pdb_last_modified"] = last_modified
        cache.write(cache_dir, "t1", pdb_id, cache.to_table(rows, RES_T1),
                    {"entry": entry, "chains": chains, "source": fp, "versions": ver, "stats": stats})
        return pdb_id, "ok", stats["seconds"], None
    except Exception as e:
        return pdb_id, "error", 0.0, repr(e)[:300]


def _t2_job(args):
    path, cache_dir, ver, timeout = args
    pdb_id = pdb_id_from_path(path)
    try:
        fp = cache.file_fingerprint(path)
        cols, err, stats = tier2(path, timeout=timeout)
        cache.write(cache_dir, "t2", pdb_id, cache.to_table(cols, RES_T2),
                    {"source": fp, "versions": ver, "error": err, "stats": stats})
        return pdb_id, ("partial" if err else "ok"), stats["seconds"], err
    except Exception as e:
        return pdb_id, "error", 0.0, repr(e)[:300]


def run_stage(stage, files, cache_dir, workers, last_modified=None, dssp_timeout=3600, force=False,
              retry_failed=False, progress_every=60.0):
    """Process `files` for a stage, skipping entries whose cache is current. Returns a summary dict."""
    ver = versions(stage)
    if stage == "t2" and not ver["dssp"]:
        raise RuntimeError("mkdssp not found; tier 2 needs DSSP 4")
    todo = [f for f in files if force or not cache.is_current(cache_dir, stage, pdb_id_from_path(f), f, ver,
                                                                       retry_failed=retry_failed)]
    log.info("%s: %d files, %d need processing (%d current)", stage, len(files), len(todo), len(files) - len(todo))
    if stage == "t1":
        lm = last_modified or {}
        jobs = [(f, cache_dir, lm.get(pdb_id_from_path(f)), ver) for f in todo]
        fn = _t1_job
    else:
        jobs = [(f, cache_dir, ver, dssp_timeout) for f in todo]
        fn = _t2_job
    # Largest files first: the giant complexes then don't end up running alone at the end.
    jobs.sort(key=lambda j: -os.path.getsize(j[0]))
    counts = {"ok": 0, "partial": 0, "error": 0}
    problems = []
    t0 = last = time.perf_counter()
    if not jobs:
        return {"stage": stage, "processed": 0, **counts, "problems": [], "seconds": 0.0}
    with mp.Pool(workers, maxtasksperchild=200) as pool:
        for i, (pid, status, secs, err) in enumerate(pool.imap_unordered(fn, jobs, chunksize=1), 1):
            counts[status] += 1
            if err:
                problems.append((pid, status, err))
            now = time.perf_counter()
            if now - last >= progress_every or i == len(jobs):
                rate = i / (now - t0)
                eta = (len(jobs) - i) / rate if rate else 0
                log.info("%s: %d/%d (%.1f%%) ok=%d partial=%d error=%d, %.1f/s, eta %.1f h",
                         stage, i, len(jobs), 100 * i / len(jobs), counts["ok"], counts["partial"], counts["error"],
                         rate, eta / 3600)
                last = now
    return {"stage": stage, "processed": len(jobs), **counts, "problems": problems,
            "seconds": time.perf_counter() - t0}
