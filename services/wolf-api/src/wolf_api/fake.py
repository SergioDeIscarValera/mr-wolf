"""A scripted browser, for the tests of whatever shows or drives one."""

import asyncio
import base64
import json
from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.http11 import Request, Response


class FakeBrowser:
    """What a browser answers on its debugging port: its pages, and calls on each of them.

    `start` has the shape of what starts a real one, so a `ManagedBrowser` takes it as is.
    """

    def __init__(self) -> None:
        self.returncode: int | None = None
        self._gone = asyncio.Event()
        self.started: list[tuple[Sequence[str], Path]] = []
        # Every call made on any of its connections, with what it was given.
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.stopped = False
        self.silent = False
        # Answers a call for a picture with no picture in it: what no browser should.
        self.blind = False
        self.pages = [{"id": "t1", "title": "Wolf", "url": "https://example.com/"}]
        # What each page looks like now, by its id.
        self.pictures: dict[str, bytes] = {"t1": b"first"}
        self._server: Server | None = None
        self._port = 0

    async def start(self, command: Sequence[str], profile: Path, port: int) -> FakeBrowser:
        self.started.append((command, profile))
        self.returncode, self._port = None, port
        self._gone.clear()
        if not self.silent:
            self._server = await serve(self._talk, "127.0.0.1", port, process_request=self._serve)
        return self

    def _serve(self, connection: ServerConnection, request: Request) -> Response | None:
        socket = f"ws://127.0.0.1:{self._port}/devtools"
        worker = {"id": "w1", "type": "service_worker", "title": "", "url": "chrome-extension://x"}
        listed = [
            page | {"type": "page", "webSocketDebuggerUrl": f"{socket}/page/{page['id']}"}
            for page in self.pages
        ]
        answers: Any = {
            "/json/version": {"Browser": "Fake/1", "webSocketDebuggerUrl": f"{socket}/browser"},
            "/json": [*listed, worker],
        }
        if request.path not in answers:
            return None
        return connection.respond(HTTPStatus.OK, json.dumps(answers[request.path]))

    def _answer(self, page: str, method: str) -> dict[str, Any]:
        if method == "Page.captureScreenshot":
            if self.blind:
                return {}
            return {"data": base64.b64encode(self.pictures.get(page, b"")).decode()}
        if method == "Page.getLayoutMetrics":
            seen = {"clientWidth": 1000, "clientHeight": 500, "pageX": 0, "pageY": 240}
            # A screen with five dots to every four pixels of the page.
            dots = {"clientWidth": 1250, "clientHeight": 625}
            return {"cssVisualViewport": seen, "visualViewport": dots}
        return {}

    async def _talk(self, connection: ServerConnection) -> None:
        page = (connection.request.path if connection.request else "").rsplit("/", 1)[-1]
        async for raw in connection:
            call = json.loads(raw)
            self.calls.append((call["method"], call.get("params", {})))
            result = self._answer(page, call["method"])
            await connection.send(json.dumps({"id": call["id"], "result": result}))
            if call["method"] == "Page.close":
                self.pages = [one for one in self.pages if one["id"] != page]
            if call["method"] == "Browser.close":
                self._leave()

    def _leave(self) -> None:
        self.returncode = 0
        self._gone.set()

    async def wait(self) -> int:
        await self._gone.wait()
        return 0

    def stop(self) -> None:
        self.stopped = True
        self._leave()
        if self._server is not None:
            self._server.close()
