"""pdbmine-build: build, update, assemble and export PDBMine v2 datasets.

  build     full build from a local mmCIF mirror (the one-off initial build)
  update    incremental update from the PDB website: fetch new/changed entries, drop removed ones
  assemble  publish a release from the cache
  export    take a filtered copy of a release (date cutoff, exclusions, conformations)
  status    show what the cache and current release contain
"""
import argparse
import json
import logging
import os
import shutil
import sys

from . import cache
from .assemble import assemble, prune
from .defs import SCHEMA_VERSION
from .entry import pdb_id_from_path
from .export import CONFORMERS, export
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


def cmd_update(args):
    lm = holdings_last_modified()
    cached = {}
    for pid in cache.cached_ids(args.cache, "t1"):
        meta = cache.read_meta(args.cache, "t1", pid)
        cached[pid] = (meta or {}).get("entry", {}).get("pdb_last_modified")
    changed = sorted(pid for pid, ts in lm.items() if cached.get(pid) != ts)
    removed = sorted(set(cached) - set(lm))
    log.info("update: %d released, %d cached, %d new or changed, %d removed", len(lm), len(cached), len(changed),
             len(removed))
    if len(changed) > args.max_changed:
        raise SystemExit(f"{len(changed)} entries changed (limit {args.max_changed}). This looks like a PDB-wide "
                         f"remediation or a missing cache: run a full build instead, or raise --max-changed.")
    os.makedirs(args.staging, exist_ok=True)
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
        _report(run_stage("t1", files, args.cache, args.workers, last_modified=lm))
        _report(run_stage("t2", files, args.cache, args.workers, dssp_timeout=args.dssp_timeout))
    for pid in removed:
        cache.remove(args.cache, pid)
    if changed or removed or args.always_publish:
        _publish(args, {"source": "update", "changed": len(files), "removed": len(removed),
                        "download_failures": len(failed)})
    else:
        log.info("nothing changed; current release kept")
    if not args.keep_staging:
        shutil.rmtree(args.staging, ignore_errors=True)


def cmd_assemble(args):
    _publish(args, {"source": "assemble"})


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
    u.add_argument("--keep-staging", action="store_true")
    u.add_argument("--always-publish", action="store_true")
    u.set_defaults(fn=cmd_update)

    a = sub.add_parser("assemble", help="publish a release from the cache")
    common(a)
    a.set_defaults(fn=cmd_assemble)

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
