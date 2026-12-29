"""Find every PDB chain similar to uploaded sequences, with MMseqs2.

The result is a list of chains to leave out of searches. That list is kept with the names and lengths of the uploaded
sequences, never the sequences themselves.
"""
import hashlib
import json
import logging
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid

import numpy as np
import pyarrow.csv as pacsv

from .search import BadRequest
from .state import CLIENT, Busy

log = logging.getLogger("pdbmine.service")
WAIT = 60       # seconds, for the search before
MAX_TARGETS, MAX_LENGTH, MAX_TOTAL = 200, 10_000, 100_000


def parse_fasta(text):
    """FASTA, or bare sequence -> [(name, sequence)]."""
    out, name, seq = [], None, []

    def flush():
        s = "".join(seq).upper().rstrip("*")
        if name is None and not s:
            return
        label = name or f"sequence {len(out) + 1}"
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
            name, seq = (line[1:].split() or [f"sequence {len(out) + 1}"])[0][:80], []
            name = name.encode("utf-8", "replace").decode()
        elif line and not line.startswith("#"):
            seq.append("".join(line.split()))
    flush()
    if not out:
        raise BadRequest("no sequences found; paste or upload FASTA")
    if len(out) > MAX_TARGETS:
        raise BadRequest(f"at most {MAX_TARGETS} sequences at a time")
    if sum(len(s) for _, s in out) > MAX_TOTAL:
        raise BadRequest(f"at most {MAX_TOTAL:,} residues at a time")
    return out


class SearchFailed(RuntimeError):
    pass


class Targets:
    def __init__(self, state):
        self.state, self.cfg = state, state.cfg
        self._one = threading.Lock()        # one similarity search at a time,
        self._queue = threading.BoundedSemaphore(4)     # and three waiting
        self._rest = {}         # when an address may start another, after one longer than others wait
        self._secret = os.urandom(32)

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

    def _run(self, *args, until=None):
        timeout = 900 if until is None else max(1, until - time.monotonic())
        p = subprocess.Popen([self.cfg.mmseqs, *map(str, args), "-v", "1"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            out, _ = p.communicate(timeout=timeout)
        except BaseException as e:
            os.killpg(p.pid, signal.SIGKILL)        # a search is a script with workers of its own
            p.communicate()
            if isinstance(e, subprocess.TimeoutExpired):
                raise SearchFailed("the sequence search took too long; upload fewer sequences") from None
            raise
        if p.returncode:
            log.error("mmseqs %s failed: %s", args[0], out[-2000:])
            raise SearchFailed("the sequence search failed")

    def search(self, fasta, identity=30, coverage=0.5):
        if not self.available():
            raise SearchFailed("sequence search is not installed on this server")
        if not 20 <= identity <= 100:
            raise BadRequest("identity must be between 20 and 100 percent")
        if not 0.1 <= coverage <= 1:
            raise BadRequest("coverage must be between 0.1 and 1")
        coverage = round(coverage, 2)
        seqs = parse_fasta(fasta)
        s = self.state.get()
        # The same upload by the same visitor is found again. The secret keeps anyone else from working out its id
        made_of = json.dumps([CLIENT.get(), s.ix.release, identity, coverage, seqs]).encode()
        uid = str(uuid.UUID(bytes=hashlib.blake2b(made_of, key=self._secret, digest_size=16).digest(), version=4))
        path = self.state.result_path(uid, "targets")
        if not os.path.exists(path):
            busy = "other similarity searches are running; try again in a moment"
            if not self._queue.acquire(blocking=False):
                raise Busy(busy)
            try:
                with self.state.one_each("sequence search"):
                    who = CLIENT.get()
                    left = self._rest.get(who, 0) - time.monotonic()
                    if left > 0:
                        raise Busy(f"your last sequence search was a long one; try again in {left:.0f} seconds")
                    if not self._one.acquire(timeout=WAIT):
                        raise Busy(busy)
                    began = time.monotonic()
                    try:
                        chains, found = self._search(s, seqs, identity, coverage)
                    finally:
                        now = time.monotonic()
                        self._rest = {k: t for k, t in self._rest.items() if t > now}
                        if now - began > WAIT:
                            self._rest[who] = 2 * now - began
                        self._one.release()
            finally:
                self._queue.release()
            with open(path + ".tmp", "w") as f:
                json.dump({"release": s.ix.release, "identity": identity, "coverage": coverage,
                           "chains": chains, "targets": [{"name": n, "length": len(q), **x}
                                                         for (n, q), x in zip(seqs, found)]}, f)
            os.replace(path + ".tmp", path)
            self.state.clean_results()
        os.utime(path)
        return uid

    def _search(self, s, seqs, identity, coverage):
        ix, t = s.ix, time.time()
        db = self._database(ix)
        until = time.monotonic() + self.cfg.mmseqs_seconds      # for the steps below together
        with tempfile.TemporaryDirectory(prefix="targets_", dir=self.cfg.results) as d:
            q = os.path.join(d, "q.fasta")
            with open(q, "w") as f:
                f.writelines(f">{i}\n{x}\n" for i, (_, x) in enumerate(seqs))
            self._run("createdb", q, os.path.join(d, "q"), "--dbtype", "1", until=until)
            self._run("search", os.path.join(d, "q"), db, os.path.join(d, "r"), os.path.join(d, "tmp"),
                      "-s", "7.5", "-e", "0.001", "--max-seqs", "20000", "--min-seq-id", identity / 100,
                      "--alignment-mode", "3", "--threads", self.cfg.mmseqs_threads,
                      "--split-memory-limit", self.cfg.mmseqs_memory, until=until)
            self._run("convertalis", os.path.join(d, "q"), db, os.path.join(d, "r"), os.path.join(d, "out.tsv"),
                      "--format-output", "query,target,fident,alnlen,qlen,tlen", until=until)
            names = ["query", "target", "ident", "aln", "qlen", "tlen"]
            path = os.path.join(d, "out.tsv")
            hit = {k: np.zeros(0, np.int64) for k in names} if not os.path.getsize(path) else {
                k: v.to_numpy() for k, v in zip(names, pacsv.read_csv(
                    path, pacsv.ReadOptions(column_names=names), pacsv.ParseOptions(delimiter="\t")).columns)}
        # Coverage of the shorter of the two, so a domain inside a longer chain still counts
        ok = hit["aln"] >= coverage * np.minimum(hit["qlen"], hit["tlen"])
        q2, t2 = self._exact(ix, [x for _, x in seqs], until)
        query, target = np.append(hit["query"][ok], q2), np.append(hit["target"][ok], t2)
        ident = np.append(np.round(100 * hit["ident"][ok], 1), np.full(len(q2), 100.0))
        _, one = np.unique(np.stack([query, target]), axis=1, return_index=True)     # found both ways: counted once
        query, target, ident = query[one], target[one], ident[one]
        order = np.argsort(s.a["chain_seq"], kind="stable")
        by_seq = s.a["chain_seq"][order]
        found = [self._closest(s, order, by_seq, target[query == i], ident[query == i]) for i in range(len(seqs))]
        chains = np.flatnonzero(np.isin(s.a["chain_seq"], target)).tolist()
        log.info("target search: %d sequences, %d hits, %.1f s", len(seqs), len(target), time.time() - t)
        return chains, found

    @staticmethod
    def _exact(ix, seqs, until=float("inf")):
        """(query, sequence) numbers where one holds the other whole. MMseqs2 finds no peptide shorter than about 18
        residues, and takes X for a mismatch. Fewer than 5 residues are in most proteins, so those must be all of it."""
        starts, number = np.cumsum([0] + [len(x) + 1 for x in ix.sequences]), {x: i for i, x in enumerate(ix.sequences)}
        text = "\n".join(ix.sequences)
        short = [(i, x) for x, i in number.items() if 5 <= len(x) <= 50 and x.strip("X")]
        out = set()
        for q, x in enumerate(seqs):
            if time.monotonic() > until:
                raise SearchFailed("the sequence search took too long; upload fewer sequences")
            if not x.strip("X"):
                continue
            if len(x) < 5:
                out.update((q, i) for i in [number.get(x)] if i is not None)
                continue
            at = text.find(x)
            while at >= 0:
                i = int(np.searchsorted(starts, at, "right")) - 1
                out.add((q, i))
                at = text.find(x, int(starts[i + 1]))
            out.update((q, i) for i, s in short if s in x)
        return np.array(sorted(out), np.int64).reshape(-1, 2).T

    @staticmethod
    def _closest(s, order, by_seq, seq, ident):
        """How many entries hold one of the sequences found, and the 20 most similar."""
        lo = np.searchsorted(by_seq, seq)
        n = np.searchsorted(by_seq, seq, "right") - lo
        at = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + np.repeat(lo, n)
        entries, i = np.unique(s.a["chain_entry"][order[at]], return_inverse=True)
        best = np.zeros(len(entries))
        np.maximum.at(best, i, np.repeat(ident, n))
        names = s.ix.entry_ids[entries]
        top = np.lexsort((names, -best))[:20]
        return {"entries": len(entries), "closest": [{"entry": str(names[k]), "identity": float(best[k])} for k in top]}

    def load(self, uid, s):
        """(result, chain indices of searcher `s` to leave out)."""
        path = self.state.result_path(uid, "targets")
        if path is None or not os.path.exists(path):
            raise BadRequest("the uploaded sequences have expired; upload them again")
        with open(path) as f:
            r = json.load(f)
        if r["release"] != s.ix.release or "chains" not in r:
            raise BadRequest("the database was updated after these sequences were uploaded; upload them again")
        return r, np.array(r["chains"], np.int64)
