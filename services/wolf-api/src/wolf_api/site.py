"""The built web and the API on one port, for a deployment with no proxy in front."""

from pathlib import Path

from starlette.middleware.exceptions import ExceptionMiddleware
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

PREFIX = "/api"


class Site:
    """Everything under `/api` is the API, as the web calls it; the rest are the built files."""

    def __init__(self, api: ASGIApp, dist: Path) -> None:
        self._api = api
        # A missing file is raised, not answered: this turns it into the 404.
        self._files = ExceptionMiddleware(StaticFiles(directory=dist, html=True))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not scope["path"].startswith(f"{PREFIX}/"):
            await self._files(scope, receive, send)
        elif scope["type"] == "lifespan":
            await self._api(scope, receive, send)
        else:
            # The API routes on what follows the prefix, as it does behind a proxy that strips it.
            await self._api(
                {**scope, "root_path": scope.get("root_path", "") + PREFIX}, receive, send
            )
