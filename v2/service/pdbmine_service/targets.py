"""Find every PDB chain similar to uploaded target sequences (e.g. CASP targets), with MMseqs2.

The result is a list of chains to leave out of searches. Only that list is kept, never the sequences.
"""
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

import numpy as np

from .search import BadRequest

log = logging.getLogger("pdbmine.service")
MAX_TARGETS, MAX_LENGTH = 200, 10_000


def parse_fasta(text):
    """FASTA, or bare sequence -> [(name, sequence)]."""
    out, name, seq = [], None, []

    def flush():
        s = "".join(seq).upper().rstrip("*")
        if name is None and not s:
            return
        label = name or f"target {len(out) + 1}"
        if not s:
            raise BadRequest(f"{label}: no sequence")
        if not (s.isascii() and s.isalpha()):
            raise BadRequest(f"{label}: the sequence may only contain letters")
        if len(s) > MAX_LENGTH:
            raise BadRequest(f"{label}: longer than {MAX_LENGTH} residues")
        out.append((label, s))

    for line in text.splitlines():
        line = line.strip()
        if line.startswith(">"):
            flush()
            name, seq = (line[1:].split() or [f"target {len(out) + 1}"])[0][:80], []
        elif line and not line.startswith("#"):
            seq.append("".join(line.split()))
    flush()
    if not out:
        raise BadRequest("no sequences found; paste or upload FASTA")
    if len(out) > MAX_TARGETS:
        raise BadRequest(f"at most {MAX_TARGETS} sequences at a time")
    return out


class SearchFailed(RuntimeError):
    pass


class Targets:
    def __init__(self, state):
        self.state, self.cfg = state, state.cfg
        self._one = threading.Lock()        # one similarity search at a time

    def available(self):
        return shutil.which(self.cfg.mmseqs) is not None

    def _database(self, ix):
        """MMseqs2 database of the release's unique sequences, made once per release."""
        d = os.path.join(self.cfg.results, "mmseqs")
        db = os.path.join(d, ix.release, "seqs")
        if not os.path.exists(db + ".dbtype"):
            shutil.rmtree(d, ignore_errors=True)
            tmp = os.path.join(d, ix.release + ".partial")
            os.makedirs(tmp)
            self._run("createdb", os.path.join(ix.path, "sequences.fasta"), os.path.join(tmp, "seqs"),
                      "--dbtype", "1")       # protein; left to guess, it can decide on DNA
            os.replace(tmp, os.path.dirname(db))
        return db

    def _run(self, *args, timeout=900):
        r = subprocess.run([self.cfg.mmseqs, *map(str, args), "-v", "1"], capture_output=True, text=True,
                           timeout=timeout)
        if r.returncode:
            log.error("mmseqs %s failed: %s", args[0], (r.stdout + r.stderr)[-2000:])
            raise SearchFailed("the sequence search failed")

    def search(self, fasta, identity=30, coverage=0.5):
        if not self.available():
            raise SearchFailed("sequence search is not installed on this server")
        if not 20 <= identity <= 100:
            raise BadRequest("identity must be between 20 and 100 percent")
        if not 0.1 <= coverage <= 1:
            raise BadRequest("coverage must be between 0.1 and 1")
        seqs = parse_fasta(fasta)
        s = self.state.get()
        digest = hashlib.sha256(json.dumps([s.ix.release, identity, coverage, seqs]).encode()).hexdigest()
        uid = str(uuid.uuid5(uuid.NAMESPACE_URL, digest))
        path = self.state.result_path(uid, "targets")
        if not os.path.exists(path):
            if not self._one.acquire(timeout=120):
                from .state import Busy
                raise Busy("another target search is running; try again in a moment")
            try:
                self.state.clean_results()
                hits = self._search(s, seqs, identity, coverage)
            finally:
                self._one.release()
            with open(path + ".tmp", "w") as f:
                json.dump({"release": s.ix.release, "identity": identity, "coverage": coverage,
                           "targets": [{"name": n, "length": len(q), "hits": h} for (n, q), h in zip(seqs, hits)]}, f)
            os.replace(path + ".tmp", path)
        os.utime(path)
        return uid

    def _search(self, s, seqs, identity, coverage):
        ix, t = s.ix, time.time()
        db = self._database(ix)
        with tempfile.TemporaryDirectory(prefix="targets_", dir=self.cfg.results) as d:
            q = os.path.join(d, "q.fasta")
            with open(q, "w") as f:
                f.writelines(f">{i}\n{x}\n" for i, (_, x) in enumerate(seqs))
            self._run("createdb", q, os.path.join(d, "q"), "--dbtype", "1")
            self._run("search", os.path.join(d, "q"), db, os.path.join(d, "r"), os.path.join(d, "tmp"),
                      "-s", "7.5", "-e", "0.001", "--max-seqs", "20000", "--min-seq-id", identity / 100,
                      "--alignment-mode", "3", "--threads", self.cfg.mmseqs_threads,
                      "--split-memory-limit", self.cfg.mmseqs_memory)
            self._run("convertalis", os.path.join(d, "q"), db, os.path.join(d, "r"), os.path.join(d, "out.tsv"),
                      "--format-output", "query,target,fident,alnlen,qlen,tlen")
            hits = [[] for _ in seqs]
            with open(os.path.join(d, "out.tsv")) as f:
                for line in f:
                    qi, ti, ident, aln, ql, tl = line.split("\t")
                    # Coverage of the shorter of the two, so a domain inside a longer chain still counts
                    if int(aln) >= coverage * min(int(ql), int(tl)):
                        hits[int(qi)].append([int(ti), round(100 * float(ident), 1)])
        log.info("target search: %d sequences, %d hits, %.1f s", len(seqs), sum(map(len, hits)), time.time() - t)
        return hits

    def load(self, uid):
        """(result, chain indices to leave out)."""
        path = self.state.result_path(uid, "targets")
        if path is None or not os.path.exists(path):
            raise BadRequest("the uploaded targets have expired; upload them again")
        with open(path) as f:
            r = json.load(f)
        s = self.state.get()
        if r["release"] != s.ix.release:
            raise BadRequest("the database was updated after these targets were uploaded; upload them again")
        seqs = [h[0] for t in r["targets"] for h in t["hits"]]
        return r, np.flatnonzero(np.isin(s.a["chain_seq"], seqs))
