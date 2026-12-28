"""Assemble the per-entry cache into a published, dated release, then switch `current` to it.

  RELEASES/<name>/residues/<mid>.parquet   one file per ID group, tier 1 joined with tier 2, plus rsa
  RELEASES/<name>/entries.parquet
  RELEASES/<name>/chains.parquet           with sequence-cluster ids
  RELEASES/<name>/build_info.json
  RELEASES/current -> <name>               swapped atomically after the release checks pass
"""
import datetime as dt
import json
import logging
import os
import shutil
from collections import defaultdict

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from . import cache
from .defs import MAX_ASA, SCHEMA_VERSION
from .schema import CHAIN, ENTRY, JOIN_KEYS, RES_T2

log = logging.getLogger("pdbmine")

_ASA = pa.array(list(MAX_ASA.keys())), pa.array(list(MAX_ASA.values()), pa.float32())


def _with_rsa(t):
    idx = pc.index_in(t["aa"], value_set=_ASA[0])
    maxasa = pc.take(_ASA[1], idx)
    return t.append_column("rsa", pc.divide(t["acc"], maxasa))


def assemble(cache_dir, releases_dir, name=None, clusters=None, extra_info=None, min_ratio=0.98):
    name = name or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    ids = cache.cached_ids(cache_dir, "t1")
    if not ids:
        raise RuntimeError("cache has no tier 1 entries")
    by_mid = defaultdict(list)
    for pid in ids:
        by_mid[cache.mid(pid)].append(pid)
    tmp = os.path.join(releases_dir, f".{name}.partial")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "residues"))
    entries, chains = [], []
    n_rows = n_t2_missing = 0
    for m in sorted(by_mid):
        t1s, t2s = [], []
        for pid in by_mid[m]:
            meta1 = cache.read_meta(cache_dir, "t1", pid)
            meta2 = cache.read_meta(cache_dir, "t2", pid)
            t2_ok = bool(meta2 and meta2.get("source", {}).get("sha256") == meta1["source"]["sha256"])
            e = dict(meta1["entry"])
            e["tier2_status"] = ("partial" if meta2.get("error") else "ok") if t2_ok else "missing"
            e["dssp_error"] = meta2.get("error") if t2_ok else None
            entries.append(e)
            chains.extend(meta1["chains"])
            t1 = cache.read_table(cache_dir, "t1", pid)
            if t1 is not None and t1.num_rows:
                t1s.append(t1)
                if t2_ok:
                    t2 = cache.read_table(cache_dir, "t2", pid)
                    if t2 is not None and t2.num_rows:
                        t2s.append(t2)
                else:
                    n_t2_missing += 1
        if not t1s:
            continue
        res = pa.concat_tables(t1s)
        t2 = pa.concat_tables(t2s) if t2s else RES_T2.empty_table()
        res = res.join(t2, keys=JOIN_KEYS, join_type="left outer")
        res = _with_rsa(res).sort_by([(k, "ascending") for k in JOIN_KEYS])
        pq.write_table(res, os.path.join(tmp, "residues", f"{m}.parquet"), compression="zstd")
        n_rows += res.num_rows
    if clusters:
        for c in chains:
            for level, mapping in clusters.items():
                c[f"cluster_{level}"] = mapping.get(f"{c['pdb_id']}_{c['entity_id']}")
    pq.write_table(pa.Table.from_pylist(entries, schema=ENTRY), os.path.join(tmp, "entries.parquet"))
    pq.write_table(pa.Table.from_pylist(chains, schema=CHAIN), os.path.join(tmp, "chains.parquet"))
    info = {
        "release": name, "schema_version": SCHEMA_VERSION,
        "built_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "n_entries": len(entries), "n_chains": len(chains), "n_residue_rows": n_rows,
        "n_entries_tier2_missing": n_t2_missing,
        "latest_release_date": max((e["initial_release_date"] or "" for e in entries), default=None),
        **(extra_info or {}),
    }
    _check_against_current(releases_dir, info, min_ratio)
    with open(os.path.join(tmp, "build_info.json"), "w") as f:
        json.dump(info, f, indent=2)
    final = os.path.join(releases_dir, name)
    os.replace(tmp, final)
    link_tmp = os.path.join(releases_dir, ".current.tmp")
    if os.path.lexists(link_tmp):
        os.remove(link_tmp)
    os.symlink(name, link_tmp)
    os.replace(link_tmp, os.path.join(releases_dir, "current"))  # atomic switch
    log.info("published release %s: %d entries, %d residue rows", name, len(entries), n_rows)
    return final, info


def _check_against_current(releases_dir, info, min_ratio):
    """Refuse to publish a release that shrank unexpectedly (e.g. a broken sync)."""
    cur = os.path.join(releases_dir, "current", "build_info.json")
    if not os.path.exists(cur):
        return
    with open(cur) as f:
        prev = json.load(f)
    for k in ("n_entries", "n_residue_rows"):
        if prev.get(k) and info[k] < min_ratio * prev[k]:
            raise RuntimeError(f"release check failed: {k} {info[k]} < {min_ratio:.0%} of current {prev[k]}")


def prune(releases_dir, keep=3):
    """Delete old releases, keeping the newest `keep` and whatever `current` points to."""
    cur = os.path.realpath(os.path.join(releases_dir, "current"))
    rels = sorted(d for d in os.listdir(releases_dir)
                  if not d.startswith(".") and d != "current" and os.path.isdir(os.path.join(releases_dir, d)))
    for d in rels[:-keep]:
        p = os.path.join(releases_dir, d)
        if os.path.realpath(p) != cur:
            shutil.rmtree(p)
            log.info("pruned release %s", d)
