"""The open index, and switching to a new one when the weekly update publishes it."""
import logging
import os
import re
import shutil
import threading
import time
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar

from .index import Index
from .search import BadRequest, Searcher

log = logging.getLogger("pdbmine.service")
SAFE_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


BUSY = "the server is busy; try again in a moment"
CLIENT = ContextVar("client", default="")       # the address a request came from; set in app.py


class Busy(RuntimeError):
    pass


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        if cfg.warm not in ("none", "core", "all"):
            raise ValueError("PDBMINE_WARM must be none, core or all")
        os.makedirs(cfg.results, exist_ok=True)
        self._lock = threading.Lock()
        self._running, self._waiting, self._doing = Counter(), Counter(), set()     # by address
        self._exports, self._held = threading.BoundedSemaphore(cfg.max_exports), Counter()      # bytes, by address
        self._reading, self._room = 0, threading.Condition()
        self._line, self._readers = [], Counter()        # who waits for memory, and who has some, by address,
        self._turn, self._served = 0, {}        # and the last turn each of these got
        self._local = threading.local()
        self._checked = time.monotonic()
        self._clear_unfinished()
        self.searcher = self._open()
        threading.Thread(target=self._clean_hourly, daemon=True).start()

    def _open(self):
        ix = Index(os.path.join(self.cfg.index, "current"))
        t = time.time()
        if self.cfg.warm != "none":
            ix.warm()
        log.info("loaded release %s in %.0f s", ix.release, time.time() - t)
        if self.cfg.warm == "all":
            threading.Thread(target=self._warm_rest, args=(ix,), daemon=True).start()
        s = Searcher(ix)
        s.check = self.check_time
        return s

    def _warm_rest(self, ix):
        t = time.time()
        try:
            ix.warm(everything=True)
            log.info("read the rest of %s in %.0f s", ix.release, time.time() - t)
        except OSError:
            log.exception("could not preload %s", ix.release)

    def get(self):
        """The current searcher. A request keeps the one it started with if the index changes."""
        now = time.monotonic()
        if now - self._checked > 60 and self._lock.acquire(blocking=False):
            self._checked = now
            threading.Thread(target=self._switch, daemon=True).start()      # it releases the lock
        return self.searcher

    def _switch(self):
        try:
            path = os.path.realpath(os.path.join(self.cfg.index, "current"))
            if path != self.searcher.ix.path and os.path.exists(os.path.join(path, "index.json")):
                self.searcher = self._open()
        except Exception:
            log.exception("could not open the new index; still serving %s", self.searcher.ix.release)
        finally:
            self._lock.release()

    @contextmanager
    def slot(self, seconds=None, wait=20):
        """A turn to do heavy work, for a limited time. The queue is short, so that waiting requests cannot take all
        of the threads that also serve the pages. One address leaves a turn, and half of the queue, for others."""
        who, cfg = CLIENT.get(), self.cfg

        def free():
            return self._running.total() < cfg.max_concurrent and self._running[who] < max(1, cfg.max_concurrent - 1)
        with self._room:
            if not free():
                if self._waiting.total() >= cfg.max_waiting or self._waiting[who] >= cfg.max_waiting / 2:
                    raise Busy(BUSY)
                self._waiting[who] += 1
                try:
                    if not self._room.wait_for(free, wait):
                        raise Busy(BUSY)
                finally:
                    self._less(self._waiting, who)
            self._running[who] += 1
        self._local.until = time.monotonic() + (seconds or self.cfg.max_seconds)
        try:
            yield
        finally:
            self._local.until = float("inf")
            with self._room:
                self._less(self._running, who)
                self._room.notify_all()

    @staticmethod
    def _less(count, who):
        count[who] -= 1
        if not count[who]:
            del count[who]

    @contextmanager
    def one_each(self, what):
        """One at a time from an address, of the work that few can do at once."""
        key = what, CLIENT.get()
        with self._room:
            if key in self._doing:
                raise Busy(f"your last {what} is still being prepared; try again when it is done")
            self._doing.add(key)
        try:
            yield
        finally:
            with self._room:
                self._doing.remove(key)

    def check_time(self):
        """Call between steps of heavy work. There is only a limit inside `slot`."""
        if time.monotonic() > getattr(self._local, "until", float("inf")):
            raise BadRequest("this takes too long; use a shorter sequence, a longer window or one window at a time")

    @contextmanager
    def reading(self, n, wait=20):
        """Memory for n matches: all requests together stay under max_scan. Addresses take turns, so that one with many
        large searches holds up others for one of them at most."""
        who = CLIENT.get()
        me = who, object()

        def my_turn():      # the first in line, of those served longest ago or not at all
            first = min(self._line, key=lambda one: self._served.get(one[0], 0))
            return first is me and self._reading + n <= self.cfg.max_scan
        with self._room:
            self._line.append(me)
            try:
                if not self._room.wait_for(my_turn, wait):
                    raise Busy(BUSY)
                self._reading += n
                self._readers[who] += 1
                self._turn += 1
                self._served[who] = self._turn
            finally:
                self._line.remove(me)
                self._forget(who)
                self._room.notify_all()
        try:
            yield
        finally:
            with self._room:
                self._reading -= n
                self._less(self._readers, who)
                self._forget(who)
                self._room.notify_all()

    def _forget(self, who):
        if not self._readers[who] and all(one[0] != who for one in self._line):
            self._served.pop(who, None)

    @contextmanager
    def exporting(self):
        """Two at once, and no address holds more than half of the disk space when it starts another."""
        with self.one_each("download"):
            if self._held[CLIENT.get()] > self.cfg.max_disk / 2:
                raise Busy("your earlier downloads are still in progress; try again when they are done")
            if not self._exports.acquire(blocking=False):
                raise Busy("other downloads are being prepared; try again in a moment")
            try:
                if self._size("export_") > self.cfg.max_disk:
                    raise Busy("too many downloads are in progress; try again in a few minutes")
                yield
            finally:
                self._exports.release()

    def hold(self, who, size):
        """Count a finished export while it is sent; a negative size when it is deleted."""
        with self._room:
            self._held[who] += size
            if not self._held[who]:
                del self._held[who]

    def _size(self, prefix):
        n = 0
        for d in os.scandir(self.cfg.results):
            try:
                n += d.stat().st_size if d.name.startswith(prefix) else 0
            except FileNotFoundError:
                pass
        return n

    def result_path(self, uid, ext):
        """Path of a stored result, or None for anything that is not one of our ids."""
        return os.path.join(self.cfg.results, f"{uid}.{ext}") if SAFE_ID.match(uid) else None

    def _clear_unfinished(self):
        """Whatever a stopped service left behind: exports, and searches with the uploaded sequences."""
        for d in list(os.scandir(self.cfg.results)):
            if d.name.startswith("targets_") and d.is_dir(follow_symlinks=False):
                shutil.rmtree(d.path, ignore_errors=True)
            elif d.name.startswith("export_") or d.name.endswith(".targets.tmp"):
                os.remove(d.path)

    def _clean_hourly(self):
        while True:
            time.sleep(3600)
            try:
                self.clean_results()
            except OSError:
                log.exception("could not remove old results")

    def clean_results(self):
        """Remove target lists that are old, then the oldest while they take too much room."""
        limit, room, lists = time.time() - self.cfg.results_days * 86400, self.cfg.max_stored, []
        for d in os.scandir(self.cfg.results):
            try:
                if d.name.endswith(".targets"):
                    lists.append((d.stat().st_mtime, d.stat().st_size, d.path))
            except FileNotFoundError:
                pass
        for used, size, path in sorted(lists, reverse=True):
            room -= size
            if used < limit or room < 0:
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
