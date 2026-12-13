"""The built web and the API on one port, for a deployment with no proxy in front."""

from pathlib import Path

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.exceptions import ExceptionMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

PREFIX = "/api"


class Site:
    """Everything under `/api` is the API, as the web calls it; the rest are the built files."""

    def __init__(self, api: ASGIApp, dist: Path) -> None:
        self._api = api
        # A missing file is raised, not answered: this turns it into the 404.
        # Compressed, because the person may be far away on a slow private network.
        self._files = GZipMiddleware(ExceptionMiddleware(Web(directory=dist, html=True)))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not scope["path"].startswith(f"{PREFIX}/"):
            await self._files(scope, receive, _cached(scope, send))
        elif scope["type"] == "lifespan":
            await self._api(scope, receive, send)
        else:
            # The API routes on what follows the prefix, as it does behind a proxy that strips it.
            await self._api(
                {**scope, "root_path": scope.get("root_path", "") + PREFIX}, receive, send
            )


class Web(StaticFiles):
    """The built files. A page asked for at an address with no file is the web, which reads
    what to show from the address: a project, and a session of it."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as missing:
            if missing.status_code != 404 or not _page(scope):
                raise
            return await super().get_response("index.html", scope)


def _page(scope: Scope) -> bool:
    """A browser opening an address, not a page asking for a file it needs."""
    return scope["method"] in ("GET", "HEAD") and "text/html" in Headers(scope=scope).get(
        "accept", ""
    )


def _cached(scope: Scope, send: Send) -> Send:
    """The build names its assets by their content, so a browser may keep them for good."""
    if not scope["path"].startswith("/assets/") or _page(scope):
        return send

    async def sending(message: Message) -> None:
        if message["type"] == "http.response.start" and message["status"] == 200:
            headers = MutableHeaders(scope=message)
            headers["cache-control"] = "public, max-age=31536000, immutable"
        await send(message)

    return sending
