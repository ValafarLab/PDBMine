"""Settings, all from environment variables."""
import os
from dataclasses import dataclass


def _int(name, default):
    return int(os.environ.get(name) or default)


@dataclass
class Config:
    index: str = os.environ.get("PDBMINE_INDEX", "/data/index")            # holds <release>/ and current
    releases: str = os.environ.get("PDBMINE_RELEASES", "/data/releases")   # optional: coordinates only
    results: str = os.environ.get("PDBMINE_RESULTS", "/data/results")      # target searches, exports in progress
    root_path: str = os.environ.get("PDBMINE_ROOT_PATH", "")               # e.g. /PDBMine behind Apache
    results_days: int = _int("PDBMINE_RESULTS_DAYS", 7)
    max_concurrent: int = _int("PDBMINE_MAX_CONCURRENT", 4)                # searches running at once
    max_sequence: int = _int("PDBMINE_MAX_SEQUENCE", 3000)                 # residues in one query
    max_window: int = _int("PDBMINE_MAX_WINDOW", 100)
    max_connections: int = _int("PDBMINE_MAX_CONNECTIONS", 60)             # in all; keep well under the proxy's limit
    max_per_client: int = _int("PDBMINE_MAX_PER_CLIENT", 24)               # requests at once from one address
    max_waiting: int = _int("PDBMINE_MAX_WAITING", 20)                     # requests queued for a turn; more get 503
    max_exports: int = _int("PDBMINE_MAX_EXPORTS", 2)                      # exports being written at once
    max_seconds: int = _int("PDBMINE_MAX_SECONDS", 60)                     # one request; exports get five times this
    max_scan: int = _int("PDBMINE_MAX_SCAN", 30_000_000)                   # matches read at once, by all requests together
    max_page: int = _int("PDBMINE_MAX_PAGE", 50_000)                       # residues in one JSON answer
    max_v1_residues: int = _int("PDBMINE_MAX_V1_RESIDUES", 5_000_000)      # residues in one export in the v1 format
    max_v1_files: int = _int("PDBMINE_MAX_V1_FILES", 1_000_000)            # matches in one, each a file
    max_export_rows: int = _int("PDBMINE_MAX_EXPORT_ROWS", 5_000_000)
    max_disk: int = _int("PDBMINE_MAX_DISK", 4_000_000_000)                # bytes of exports waiting to be downloaded
    max_stored: int = _int("PDBMINE_MAX_STORED", 1_000_000_000)            # bytes of target lists; the oldest go first
    max_download: int = _int("PDBMINE_MAX_DOWNLOAD", 1800)                 # seconds one download may take
    max_answer: int = _int("PDBMINE_MAX_ANSWER", 300)                      # seconds a visitor may take over any other answer
    max_stall: int = _int("PDBMINE_MAX_STALL", 60)                         # seconds to send a request, or take 64 KB
    max_body: int = _int("PDBMINE_MAX_BODY", 1_000_000)                    # bytes
    mmseqs: str = os.environ.get("PDBMINE_MMSEQS", "mmseqs")
    mmseqs_seconds: int = _int("PDBMINE_MMSEQS_SECONDS", 300)
    mmseqs_threads: int = _int("PDBMINE_MMSEQS_THREADS", 2)
    mmseqs_memory: str = os.environ.get("PDBMINE_MMSEQS_MEMORY", "2G")
    # Read into memory at start: nothing, the arrays every search uses (core), or the whole index (all).
    # "all" is for slow disks, and needs a memory limit well above the size of the index.
    warm: str = os.environ.get("PDBMINE_WARM", "core")
