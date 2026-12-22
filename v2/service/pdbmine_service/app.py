"""The web application."""
import logging
import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from . import __version__, v1, v2
from .config import Config
from .search import BadRequest, NotFound
from .state import Busy, State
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
                elif "/api/" not in path:
                    extra["cache-control"] = "no-cache"      # check for a new version each time
                msg["headers"] = [*msg["headers"], *((k.encode(), v.encode()) for k, v in extra.items())]
            await send(msg)
        await self.app(scope, receive, with_headers if scope["type"] == "http" else send)


class BodyLimit:
    """Refuse oversized request bodies, whether or not they declare their length."""

    def __init__(self, app, limit):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, chunks, more = 0, [], scope["method"] in ("POST", "PUT", "PATCH")
        while more:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            size += len(msg.get("body", b""))
            if size > self.limit:
                return await JSONResponse({"error": "the request is too large"}, 413)(scope, receive, send)
            chunks.append(msg.get("body", b""))
            more = msg.get("more_body", False)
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
    app.add_middleware(BodyLimit, limit=cfg.max_body)
    app.add_middleware(Headers)
    app.include_router(v1.router(state))
    app.include_router(v2.router(state))
    app.add_exception_handler(v1.V1Error, v1.v1_error_response)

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
        where = ".".join(str(x) for x in first["loc"] if x != "body")
        return JSONResponse({"error": f"{where}: {first['msg']}" if where else first["msg"]}, 400)

    @app.get("/healthz", include_in_schema=False)
    def health():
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
