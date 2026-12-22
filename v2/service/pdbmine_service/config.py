"""Settings, all from environment variables."""
import os
from dataclasses import dataclass


def _int(name, default):
    return int(os.environ.get(name) or default)


@dataclass
class Config:
    index: str = os.environ.get("PDBMINE_INDEX", "/data/index")            # holds <release>/ and current
    releases: str = os.environ.get("PDBMINE_RELEASES", "/data/releases")   # optional: coordinates only
    results: str = os.environ.get("PDBMINE_RESULTS", "/data/results")      # v1 query results, target searches
    root_path: str = os.environ.get("PDBMINE_ROOT_PATH", "")               # e.g. /PDBMine behind Apache
    results_days: int = _int("PDBMINE_RESULTS_DAYS", 7)
    max_concurrent: int = _int("PDBMINE_MAX_CONCURRENT", 4)                # searches running at once
    max_sequence: int = _int("PDBMINE_MAX_SEQUENCE", 3000)                 # residues in one query
    max_window: int = _int("PDBMINE_MAX_WINDOW", 100)
    max_scan: int = _int("PDBMINE_MAX_SCAN", 30_000_000)                   # matches looked at by one request
    max_v1_residues: int = _int("PDBMINE_MAX_V1_RESIDUES", 5_000_000)      # residues in one v1 result
    max_v1_matches: int = _int("PDBMINE_MAX_V1_MATCHES", 100_000)         # files in one v1-format export
    max_export_rows: int = _int("PDBMINE_MAX_EXPORT_ROWS", 5_000_000)
    max_body: int = _int("PDBMINE_MAX_BODY", 1_000_000)                    # bytes
    mmseqs: str = os.environ.get("PDBMINE_MMSEQS", "mmseqs")
    mmseqs_threads: int = _int("PDBMINE_MMSEQS_THREADS", 2)
    mmseqs_memory: str = os.environ.get("PDBMINE_MMSEQS_MEMORY", "2G")
    # Read into memory at start: nothing, the arrays every search uses (core), or the whole index (all).
    # "all" is for slow disks, and needs a memory limit well above the size of the index.
    warm: str = os.environ.get("PDBMINE_WARM", "core")
