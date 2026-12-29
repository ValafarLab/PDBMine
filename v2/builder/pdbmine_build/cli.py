"""pdbmine-build: build, update, assemble and export PDBMine v2 datasets.

  build     full build from a local mmCIF mirror (the one-off initial build)
  update    incremental update from the PDB website: fetch new/changed entries, drop removed ones
  assemble  publish a release from the cache
  relabel   apply a new parents.tsv to the cache, without reading the PDB files again; the next update publishes it
  reannotate  read the organisms and UniProt accessions of the cached entries again; the next update publishes them
  export    take a filtered copy of a release (date cutoff, exclusions, conformations)
  status    show what the cache and current release contain
"""
import argparse
import functools
import gzip
import json
import logging
import multiprocessing as mp
import os
import shutil
import sys
import tempfile

import gemmi

from . import cache
from .assemble import assemble, prune
from .defs import SCHEMA_VERSION
from .entry import pdb_id_from_path
from .export import CONFORMERS, export
from .geometry import PARENTS
from .metadata import entity_annotations
from .pipeline import run_stage, versions
from .sources import download_entry, holdings_last_modified, sequence_clusters

log = logging.getLogger("pdbmine")


def setup_logging(logfile=None):
    handlers = [logging.StreamHandler(sys.stdout)]
    if logfile:
        os.makedirs(os.path.dirname(os.path.abspath(logfile)), exist_ok=True)
        handlers.append(logging.FileHandler(logfile))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


def mirror_files(mirror):
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(mirror) for f in fs if f.endswith((".cif.gz", ".cif")))


def _report(summary):
    log.info("%s done: processed %d, ok %d, partial %d, error %d in %.0f s", summary["stage"], summary["processed"],
             summary["ok"], summary["partial"], summary["error"], summary["seconds"])
    for pid, status, err in summary["problems"][:50]:
        log.warning("%s %s %s: %s", summary["stage"], status, pid, err)
    if len(summary["problems"]) > 50:
        log.warning("... %d more problems", len(summary["problems"]) - 50)


def _clusters(args):
    if args.no_clusters:
        return None
    try:
        return sequence_clusters()
    except Exception as e:  # clusters are an annotation; a release without them is still valid
        if args.cmd == "update":        # but it must not replace one that has them
            raise
        log.warning("could not fetch sequence clusters: %s", e)
        return None


def _publish(args, extra):
    final, info = assemble(args.cache, args.releases, clusters=_clusters(args), extra_info=extra)
    prune(args.releases, keep=args.keep)
    print(json.dumps(info, indent=2))


def cmd_build(args):
    files = mirror_files(args.mirror)
    if args.limit:
        files = files[: args.limit]
    lm = {}
    if not args.offline:
        lm = holdings_last_modified()
        log.info("holdings: %d released entries", len(lm))
    s1 = run_stage("t1", files, args.cache, args.workers, last_modified=lm, force=args.force)
    _report(s1)
    if not args.tier1_only:
        s2 = run_stage("t2", files, args.cache, args.workers, dssp_timeout=args.dssp_timeout, force=args.force,
                       retry_failed=args.retry_failed)
        _report(s2)
    if not args.no_assemble:
        _publish(args, {"source": "mirror", "versions_t1": versions("t1"),
                        "versions_t2": None if args.tier1_only else versions("t2")})


def _cached(cache_dir):
    """{PDB ID: last-modified date} of the entries in the cache, and those whose tier 2 an interrupted run left out."""
    dates, unfinished = {}, set()
    for pid in cache.cached_ids(cache_dir, "t1"):
        m1, m2 = (cache.read_meta(cache_dir, stage, pid) or {} for stage in ("t1", "t2"))
        dates[pid] = m1.get("entry", {}).get("pdb_last_modified")
        if m1.get("source", {}).get("sha256") != m2.get("source", {}).get("sha256"):
            unfinished.add(pid)
    return dates, unfinished


def cmd_update(args):
    lm = holdings_last_modified()
    cached, unfinished = _cached(args.cache)
    changed = sorted(pid for pid, ts in lm.items() if cached.get(pid) != ts or pid in unfinished)
    removed = sorted(set(cached) - set(lm))
    log.info("update: %d released, %d cached, %d new or changed, %d of them unfinished, %d removed", len(lm), len(cached),
             len(changed), len(unfinished), len(removed))
    if len(removed) > args.max_removed:
        raise SystemExit(f"{len(removed)} cached entries are not in the PDB's list (limit {args.max_removed}). The list "
                         f"looks incomplete; nothing was changed.")
    if len(changed) > args.max_changed:
        raise SystemExit(f"{len(changed)} entries changed (limit {args.max_changed}). This looks like a PDB-wide "
                         f"remediation or a missing cache: run a full build instead, or raise --max-changed.")
    os.makedirs(args.staging, exist_ok=True)
    os.makedirs(args.cache, exist_ok=True)
    pending = os.path.join(args.cache, "unpublished")       # until a release has what this run, or one before, changed
    if changed or removed:
        open(pending, "w").close()
    files, failed = [], []
    for i, pid in enumerate(changed, 1):
        try:
            files.append(download_entry(pid, args.staging))
        except Exception as e:
            failed.append((pid, repr(e)[:200]))
        if i % 200 == 0:
            log.info("downloaded %d/%d", i, len(changed))
    for pid, err in failed:
        log.warning("download failed %s: %s", pid, err)
    if files:
        memory = args.max_memory and int(args.max_memory * 1e9)
        # Every file, so that the date is stored even if only the date changed
        s1 = run_stage("t1", files, args.cache, args.workers, last_modified=lm, force=True, max_memory=memory)
        _report(s1)
        failed_t1 = {pid for pid, status, _ in s1["problems"] if status == "error"}      # these keep what they had
        files = [f for f in files if pdb_id_from_path(f) not in failed_t1]
        _report(run_stage("t2", files, args.cache, args.workers, dssp_timeout=args.dssp_timeout, max_memory=memory))
    for pid in removed:
        cache.remove(args.cache, pid)
    if os.path.exists(pending) or args.always_publish:
        _publish(args, {"source": "update", "changed": len(files), "removed": len(removed),
                        "download_failures": len(failed)})
        if os.path.exists(pending):
            os.remove(pending)
    else:
        log.info("nothing changed; current release kept")
    if not args.keep_staging:
        shutil.rmtree(args.staging, ignore_errors=True)


def cmd_assemble(args):
    _publish(args, {"source": "assemble"})


def cmd_relabel(args):
    ids = cache.cached_ids(args.cache, "t1")
    with mp.Pool(args.workers) as pool:
        counts = pool.map(functools.partial(cache.relabel, args.cache, parents=PARENTS), ids, chunksize=200)
    if any(counts):
        open(os.path.join(args.cache, "unpublished"), "w").close()
    log.info("relabel: %d residues in %d of %d entries", sum(counts), sum(map(bool, counts)), len(ids))


def _reannotate_one(job, cache_dir, mirror):
    """(entry, checksum, {entity: annotations}, chains changed; None if the PDB has a newer file, or the error)"""
    pid, saved = job
    try:
        meta = cache.read_meta(cache_dir, "t1", pid)
        sha = meta["source"]["sha256"]
        if saved and saved[0] == sha:
            return pid, sha, saved[1], cache.reannotate(cache_dir, pid, sha, saved[1])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(mirror or tmp, pid[1:3].lower(), pid.lower() + ".cif.gz")
            if not os.path.exists(path) or cache.file_fingerprint(path)["sha256"] != sha:
                path = download_entry(pid, tmp)
                if cache.file_fingerprint(path)["sha256"] != sha:
                    return pid, None, {}, None
            ann, _ = entity_annotations(gemmi.cif.read(path).sole_block())
        ann = {e: {k: ann.get(e, {}).get(k) for k in cache.ANNOTATIONS} for e in {c["entity_id"] for c in meta["chains"]}}
        return pid, sha, ann, cache.reannotate(cache_dir, pid, sha, ann)
    except Exception as e:
        return pid, None, {}, repr(e)[:200]


def cmd_reannotate(args):
    known = {}
    if args.use:
        with gzip.open(args.use, "rt") as f:
            known = json.load(f)
    ids = cache.cached_ids(args.cache, "t1")
    read = functools.partial(_reannotate_one, cache_dir=args.cache, mirror=args.mirror)
    out, chains, entries, newer, failed = {}, 0, 0, 0, []
    with mp.Pool(args.workers) as pool:
        for i, (pid, sha, ann, n) in enumerate(pool.imap_unordered(read, ((x, known.get(x)) for x in ids), chunksize=50), 1):
            if isinstance(n, str):
                failed.append((pid, n))
            elif n is None:
                newer += 1      # the next update reads it whole
            else:
                out[pid], chains, entries = (sha, ann), chains + n, entries + bool(n)
            if i % 20000 == 0:
                log.info("reannotate: %d/%d", i, len(ids))
    if chains:
        open(os.path.join(args.cache, "unpublished"), "w").close()
    if args.save:
        with gzip.open(args.save, "wt") as f:
            json.dump(out, f, sort_keys=True)
    log.info("reannotate: %d chains in %d of %d entries; %d with a newer file at the PDB, %d failed", chains, entries,
             len(ids), newer, len(failed))
    for pid, err in failed[:50]:
        log.warning("reannotate failed %s: %s", pid, err)


def cmd_export(args):
    rel = os.path.realpath(args.release)
    print(json.dumps(export(rel, args.out, args.cutoff, args.cutoff_field, args.exclude, args.conformers,
                            args.columns.split(",") if args.columns else None), indent=2))


def cmd_status(args):
    t1 = cache.cached_ids(args.cache, "t1")
    t2 = cache.cached_ids(args.cache, "t2")
    print(f"schema {SCHEMA_VERSION}; cache: {len(t1)} tier-1 entries, {len(t2)} tier-2 entries")
    cur = os.path.join(args.releases, "current", "build_info.json") if args.releases else None
    if cur and os.path.exists(cur):
        with open(cur) as f:
            print(f.read())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pdbmine-build", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", help="also write the log to this file")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, releases=True):
        p.add_argument("--cache", required=True, help="per-entry cache directory")
        if releases:
            p.add_argument("--releases", required=True, help="directory holding dated releases and `current`")
            p.add_argument("--keep", type=int, default=3, help="releases to keep")
            p.add_argument("--no-clusters", action="store_true", help="skip RCSB sequence clusters")

    def workers(p):
        p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
        p.add_argument("--dssp-timeout", type=int, default=3600, help="seconds per DSSP run (0 = no limit)")

    b = sub.add_parser("build", help="full build from a local mirror")
    common(b)
    workers(b)
    b.add_argument("--mirror", required=True, help="mmCIF mirror (divided layout or flat)")
    b.add_argument("--tier1-only", action="store_true")
    b.add_argument("--no-assemble", action="store_true")
    b.add_argument("--offline", action="store_true", help="don't fetch the PDB holdings list")
    b.add_argument("--force", action="store_true", help="reprocess even if the cache is current")
    b.add_argument("--retry-failed", action="store_true", help="rerun DSSP for entries whose cached tier 2 recorded an error")
    b.add_argument("--limit", type=int, help="only the first N files (testing)")
    b.set_defaults(fn=cmd_build)

    u = sub.add_parser("update", help="incremental update from the PDB website")
    common(u)
    workers(u)
    u.add_argument("--staging", required=True, help="temporary download directory")
    u.add_argument("--max-changed", type=int, default=20000)
    u.add_argument("--max-removed", type=int, default=1000)
    u.add_argument("--max-memory", type=float, help="GB for all workers and DSSP together; an entry that needs more is "
                                                    "left out, or left without secondary structure")
    u.add_argument("--keep-staging", action="store_true")
    u.add_argument("--always-publish", action="store_true")
    u.set_defaults(fn=cmd_update)

    a = sub.add_parser("assemble", help="publish a release from the cache")
    common(a)
    a.set_defaults(fn=cmd_assemble)

    r = sub.add_parser("relabel", help="apply a new table of modified residues to the cache")
    common(r, releases=False)
    r.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    r.set_defaults(fn=cmd_relabel)

    n = sub.add_parser("reannotate", help="read organisms and UniProt accessions again")
    common(n, releases=False)
    n.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    n.add_argument("--mirror", help="mmCIF mirror, divided layout; entries not in it are downloaded")
    n.add_argument("--save", help="write what was read to this file (.json.gz)")
    n.add_argument("--use", help="take it from such a file; only entries not in it are read")
    n.set_defaults(fn=cmd_reannotate)

    e = sub.add_parser("export", help="filtered copy of a release")
    e.add_argument("--release", required=True, help="a release directory, e.g. RELEASES/current")
    e.add_argument("--out", required=True)
    e.add_argument("--cutoff", help="YYYY-MM-DD; keep entries strictly before this date")
    e.add_argument("--cutoff-field", choices=["release", "deposition"], default="release")
    e.add_argument("--exclude", help="file of PDB IDs to drop (one per line, # comments)")
    e.add_argument("--conformers", choices=CONFORMERS, default="first")
    e.add_argument("--columns", help="comma-separated residue columns to keep")
    e.set_defaults(fn=cmd_export)

    s = sub.add_parser("status")
    common(s, releases=False)
    s.add_argument("--releases")
    s.set_defaults(fn=cmd_status)

    args = ap.parse_args(argv)
    setup_logging(args.log)
    if getattr(args, "cutoff", None):
        import datetime
        datetime.date.fromisoformat(args.cutoff)  # fail fast on a malformed date
    args.fn(args)


if __name__ == "__main__":
    main()
