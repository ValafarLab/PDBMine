"""The open index, and switching to a new one when the weekly update publishes it."""
import logging
import os
import re
import threading
import time
from contextlib import contextmanager

from .index import Index
from .search import Searcher

log = logging.getLogger("pdbmine.service")
SAFE_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


class Busy(RuntimeError):
    pass


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        if cfg.warm not in ("none", "core", "all"):
            raise ValueError("PDBMINE_WARM must be none, core or all")
        os.makedirs(cfg.results, exist_ok=True)
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(cfg.max_concurrent)
        self._checked = time.monotonic()
        self.searcher = self._open()

    def _open(self):
        ix = Index(os.path.join(self.cfg.index, "current"))
        t = time.time()
        if self.cfg.warm != "none":
            ix.warm()
        log.info("loaded release %s in %.0f s", ix.release, time.time() - t)
        if self.cfg.warm == "all":
            threading.Thread(target=self._warm_rest, args=(ix,), daemon=True).start()
        return Searcher(ix)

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
    def slot(self, wait=20):
        if not self._slots.acquire(timeout=wait):
            raise Busy("the server is busy; try again in a moment")
        try:
            yield
        finally:
            self._slots.release()

    def result_path(self, uid, ext):
        """Path of a stored result, or None for anything that is not one of our ids."""
        return os.path.join(self.cfg.results, f"{uid}.{ext}") if SAFE_ID.match(uid) else None

    def clean_results(self):
        limit = time.time() - self.cfg.results_days * 86400
        for d in os.scandir(self.cfg.results):
            try:
                if d.is_file(follow_symlinks=False) and d.stat().st_mtime < limit:
                    os.remove(d.path)
            except FileNotFoundError:
                pass
