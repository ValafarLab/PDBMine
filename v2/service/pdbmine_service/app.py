"""The web application."""
import asyncio
import ipaddress
import logging
import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from . import __version__, v2
from .config import Config
from .search import BadRequest, NotFound
from .state import CLIENT, Busy, State
from .targets import SearchFailed

log = logging.getLogger("pdbmine.service")


WEB = os.path.join(os.path.dirname(__file__), "web")
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; "
       "connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")


class Headers:
    """Security headers on every answer. The /docs page starts its viewer from an inline script."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def with_headers(msg):
            if msg["type"] == "http.response.start":
                extra = {"x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "x-frame-options": "DENY"}
                path = scope["path"]
                extra["content-security-policy"] = CSP if not path.endswith("/docs") else \
                    CSP.replace("script-src 'self'; style-src 'self'",
                                "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'")
                if "/fonts/" in path:
                    extra["cache-control"] = "public, max-age=2592000"
                else:       # answers may hold someone's sequence; for the site itself, check for a new version each time
                    extra["cache-control"] = "no-store" if "/api/" in path else "no-cache"
                msg["headers"] = [*msg["headers"], *((k.encode(), v.encode()) for k, v in extra.items())]
            await send(msg)
        await self.app(scope, receive, with_headers if scope["type"] == "http" else send)


PIECE = 65536


def _network(address):
    """An IPv6 visitor has a whole /64 to choose addresses from, so it counts as one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address


class ClientLimit:
    """Refuse an address that already has many requests in progress. An answer counts until it is sent, and a visitor
    who stops taking it, or takes `total` seconds over anything but an export, is disconnected. This has to be outermost: only uvicorn's own `send` leads to the connection.
    The files of a page wait for their turn: people behind one address open the site together, and a page that misses
    one file stays blank. Nobody waits once `room` requests are in progress or waiting: a wait takes a connection too."""

    def __init__(self, app, limit, stall=60, patience=5, room=float("inf"), total=300):
        self.app, self.limit, self.stall, self.patience, self.room, self.total = app, limit, stall, patience, room, total
        self.active, self.waiting = {}, {}

    async def _turn(self, who):
        if self.waiting.get(who, 0) >= self.limit // 2 or sum(self.active.values()) + sum(self.waiting.values()) >= self.room:
            return
        self.waiting[who] = self.waiting.get(who, 0) + 1
        try:
            end = asyncio.get_running_loop().time() + self.patience
            while self.active.get(who, 0) >= self.limit and asyncio.get_running_loop().time() < end:
                await asyncio.sleep(0.02)
        finally:
            self.waiting[who] -= 1
            if not self.waiting[who]:
                del self.waiting[who]

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # The proxy appends the address it saw; anything before that was sent by the visitor
        via = [v for k, v in scope["headers"] if k == b"x-forwarded-for"]
        who = _network(via[-1].rsplit(b",", 1)[-1].strip().decode("latin-1") if via else (scope.get("client") or ("",))[0])

        transport = getattr(getattr(send, "__self__", None), "transport", None)
        clock = asyncio.get_running_loop().time
        end = float("inf")          # set when the answer starts; an export has its own limit

        async def in_pieces(msg):
            # The server waits for the visitor only between pieces; one large piece would be sent after we stop counting
            body = msg.get("body", b"")
            pieces = [msg] if len(body) <= PIECE else [
                {**msg, "body": body[i:i + PIECE], "more_body": msg.get("more_body", False) or i + PIECE < len(body)}
                for i in range(0, len(body), PIECE)]
            nonlocal unfinished, end
            unfinished = True
            if msg["type"] == "http.response.start" and not scope["path"].endswith("/api/export"):
                end = clock() + self.total
            for p in pieces:
                try:
                    async with asyncio.timeout(max(0, min(self.stall, end - clock()))):
                        await send(p)
                except TimeoutError:
                    raise ConnectionResetError("the visitor stopped reading") from None
            if msg["type"] == "http.response.start" or msg.get("more_body", False):
                return
            unfinished = False
        if self.active.get(who, 0) >= self.limit and (scope["path"].endswith("/") or "/web/" in scope["path"]):
            await self._turn(who)
        if self.active.get(who, 0) >= self.limit:
            return await refuse("too many requests at once; wait for some to finish", 429)(scope, receive, send)
        self.active[who], unfinished = self.active.get(who, 0) + 1, False
        CLIENT.set(who)
        try:
            await self.app(scope, receive, in_pieces)
            # The last piece can still be on its way. `in_pieces` cannot wait for it: a file response is cancelled as
            # soon as it has handed over everything
            waited = 0
            while not unfinished and transport and transport.get_write_buffer_size():
                if waited >= self.stall or clock() > end:
                    unfinished = True
                    raise ConnectionResetError("the visitor stopped reading")
                await asyncio.sleep(0.05)
                waited += 0.05
        except ConnectionResetError:
            log.info("dropped a visitor who stopped reading")
        finally:
            if unfinished and transport:
                transport.abort()       # closing would wait for the visitor to take the rest
            self.active[who] -= 1
            if not self.active[who]:
                del self.active[who]


def refuse(why, code):
    """An answer to a request that was not read to its end, so the connection cannot be used again."""
    return JSONResponse({"error": why}, code, {"connection": "close"})


class BodyLimit:
    """Refuse oversized request bodies, whether or not they declare their length."""

    def __init__(self, app, limit, seconds=60):
        self.app, self.limit, self.seconds = app, limit, seconds

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, chunks, more = 0, [], scope["method"] in ("POST", "PUT", "PATCH")
        try:
            async with asyncio.timeout(self.seconds):
                while more:
                    msg = await receive()
                    if msg["type"] == "http.disconnect":
                        return
                    size += len(msg.get("body", b""))
                    if size > self.limit:
                        return await refuse("the request is too large", 413)(scope, receive, send)
                    chunks.append(msg.get("body", b""))
                    more = msg.get("more_body", False)
        except TimeoutError:
            return await refuse("the request took too long to arrive", 408)(scope, receive, send)
        body, sent = b"".join(chunks), False

        async def replay():
            nonlocal sent
            if scope["method"] in ("POST", "PUT", "PATCH") and not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()
        await self.app(scope, replay, send)


def create_app(cfg=None):
    cfg = cfg or Config()
    state = State(cfg)
    app = FastAPI(title="PDBMine", version=__version__, root_path=cfg.root_path, docs_url=None, redoc_url=None)
    app.state.pdbmine = state
    app.add_middleware(BodyLimit, limit=cfg.max_body, seconds=cfg.max_stall)
    app.add_middleware(Headers)
    app.include_router(v2.router(state))

    def answer(code):
        return lambda _, e: JSONResponse({"error": str(e)}, code)
    app.add_exception_handler(BadRequest, answer(400))
    app.add_exception_handler(NotFound, answer(404))
    app.add_exception_handler(Busy, answer(503))
    app.add_exception_handler(SearchFailed, answer(503))

    @app.exception_handler(Exception)
    def failed(_, e):       # the traceback goes to the log
        return JSONResponse({"error": "something went wrong on the server"}, 500)

    @app.exception_handler(RequestValidationError)
    def invalid(_, e):
        first = e.errors()[0]
        where = ".".join(str(x) for x in first["loc"] if x != "body")[:200].encode("utf-8", "replace").decode()
        return JSONResponse({"error": f"{where}: {first['msg']}" if where else first["msg"]}, 400)

    @app.get("/healthz", include_in_schema=False)
    async def health():         # answers even when every thread is busy
        return {"status": "ok", "release": state.get().ix.release}

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(os.path.join(WEB, "index.html"))

    @app.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(openapi_url="openapi.json", title="PDBMine API", swagger_favicon_url="web/icon.svg",
                                   swagger_js_url="web/swagger/swagger-ui-bundle.js",
                                   swagger_css_url="web/swagger/swagger-ui.css")
    app.mount("/web", StaticFiles(directory=WEB), name="web")
    return app


def web(cfg=None):
    """What uvicorn runs. Added as a middleware, the limit would be inside one of Starlette's."""
    cfg = cfg or Config()
    return ClientLimit(create_app(cfg), cfg.max_per_client, cfg.max_stall, room=cfg.max_connections * 4 // 5,
                       total=cfg.max_answer)
