"""Remote PDB sources: the holdings list (for incremental sync), single-entry downloads, RCSB clusters."""
import gzip
import http.client
import json
import logging
import os
import re
import time
import urllib.request

from .defs import CLUSTER_LEVELS, HOLDINGS_LAST_MODIFIED, MMCIF_PATH, PDB_FILES, RCSB_CLUSTERS

log = logging.getLogger("pdbmine")
PDB_ID = re.compile(r"[0-9A-Za-z_]{4,12}")       # ids become file names, so nothing else is accepted
UA = {"User-Agent": "pdbmine-build"}
PAUSE = 20      # seconds before trying a download again


def _get(url, timeout=120, tries=3):
    req = urllib.request.Request(url, headers=UA)
    for left in range(tries - 1, -1, -1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:
            if not left or getattr(e, "code", 0) == 404:
                raise
            time.sleep(PAUSE)


def holdings_last_modified():
    """{PDB ID: last-modified ISO timestamp} for every released entry."""
    out = json.loads(gzip.decompress(_get(HOLDINGS_LAST_MODIFIED)))
    bad = [i for i in out if not PDB_ID.fullmatch(i)]
    if bad:
        raise ValueError(f"unexpected entry id in the holdings list: {bad[0][:40]!r}")
    return out


def entry_url(pdb_id):
    p = pdb_id.lower()
    return f"{PDB_FILES}/{MMCIF_PATH}/{p[1:3]}/{p}.cif.gz"


def download_entry(pdb_id, dest_dir):
    if not PDB_ID.fullmatch(pdb_id):
        raise ValueError(f"not an entry id: {pdb_id[:40]!r}")
    p = pdb_id.lower()
    d = os.path.join(dest_dir, p[1:3])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{p}.cif.gz")
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(_get(entry_url(pdb_id)))
    os.replace(tmp, path)
    return path


def sequence_clusters(levels=CLUSTER_LEVELS):
    """{level: {"PDBID_entity": cluster number}} from RCSB's weekly clustering."""
    out = {}
    for pct in levels:
        text = _get(RCSB_CLUSTERS.format(pct=pct), timeout=300).decode()
        m = {}
        for i, line in enumerate(text.splitlines()):
            for member in line.split():
                m[member.upper()] = i
        if not m:
            raise ValueError(f"the {pct}% cluster file is empty")
        out[pct] = m
        log.info("clusters %d%%: %d clusters, %d entities", pct, i + 1, len(m))
    return out
