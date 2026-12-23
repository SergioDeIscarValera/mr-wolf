"""A scripted browser, for the tests of whatever shows or drives one."""

import asyncio
import base64
import html
import json
import os
import socket
from collections import Counter
from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.http11 import Request, Response

from wolf_api.browser import BINDING, EXTENSION, LOCK, PORT_FILE, UNDECLARED

WORKER = f"{EXTENSION}service-worker-loader.js"


def _hold(profile: Path) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    # A lock left by a browser that is gone is taken, as a real one takes it.
    (profile / LOCK).unlink(missing_ok=True)
    (profile / LOCK).symlink_to(f"{socket.gethostname()}-{os.getpid()}")


def _created(target: str, kind: str, url: str) -> dict[str, Any]:
    info = {"targetId": target, "type": kind, "url": url}
    return {"method": "Target.targetCreated", "params": {"targetInfo": info}}


class FakeBrowser:
    """What a browser answers on its debugging port: its pages, and calls on each of them.

    `start` has the shape of what starts a real one, so a `ManagedBrowser` takes it as is. It
    holds its profile, as a real one does, while it is open.
    """

    def __init__(self) -> None:
        self.returncode: int | None = None
        self.undeclared = False
        self.said = b""
        self._gone = asyncio.Event()
        self.started: list[tuple[Sequence[str], Path]] = []
        # Every call made on itself and its pages, with what it was given.
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.stopped = False
        self.silent = False
        # Sends pictures with no picture in them: what no browser should.
        self.blind = False
        self.pages = [{"id": "t1", "title": "Wolf", "url": "https://example.com/"}]
        # What each page looks like now, by its id.
        self.pictures: dict[str, bytes] = {"t1": b"first"}
        # What a page says is selected on it, whatever it is asked to work out.
        self.selected = ""
        # Whether its Claude extension holds a sign-in, as its worker says. None: it has none.
        self.signed_in: bool | None = True
        # The pages behind another one, which are not drawn; and whether they answer nothing a
        # hand does on them, as a page busy with something else.
        self.behind: set[str] = set()
        self.busy = False
        # The shape a page gives the pointer, wherever it is.
        self.cursor = "default"
        # The list under any press on a page, as the page tells of it.
        self.list: dict[str, Any] | None = None
        # The pages that do not close when they are told to: they `ask` first.
        self.unsaved: set[str] = set()
        # The pages that ask something and stand still, and who hears of each page and of all.
        self._asking: set[str] = set()
        self._hearing: dict[ServerConnection, str] = {}
        self._finding: set[ServerConnection] = set()
        self._workers: set[ServerConnection] = set()
        # Who is sent the pictures of a page, and how many of them the browser waits to hear of.
        self._drawing: dict[ServerConnection, asyncio.Task[None]] = {}
        self._owed: Counter[ServerConnection] = Counter()
        self._server: Server | None = None
        self._port = 0
        self._profile: Path | None = None
        self._opened = 0

    async def start(self, command: Sequence[str], profile: Path) -> FakeBrowser:
        self.started.append((command, profile))
        self.undeclared = UNDECLARED in command
        self.returncode, self._profile = None, profile
        self._gone.clear()
        await asyncio.to_thread(_hold, profile)
        if not self.silent:
            self._server = await serve(self._talk, "127.0.0.1", 0, process_request=self._serve)
            self._port = self._server.sockets[0].getsockname()[1]
            said = f"{self._port}\n/devtools/browser\n"
            await asyncio.to_thread((profile / PORT_FILE).write_text, said)
        return self

    def _serve(self, connection: ServerConnection, request: Request) -> Response | None:
        socket = f"ws://127.0.0.1:{self._port}/devtools"
        worker = {"id": "w1", "type": "service_worker", "title": "", "url": "chrome-extension://x"}
        listed = [
            page
            | {"type": "page", "title": html.escape(page["title"])}
            | {"webSocketDebuggerUrl": f"{socket}/page/{page['id']}"}
            for page in self.pages
        ]
        answers: Any = {
            "/json/version": {"Browser": "Fake/1", "webSocketDebuggerUrl": f"{socket}/browser"},
            "/json": [*listed, worker],
        }
        if request.path not in answers:
            return None
        return connection.respond(HTTPStatus.OK, json.dumps(answers[request.path]))

    def _answer(self, page: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "Target.createTarget":
            self._opened += 1
            tab = f"n{self._opened}"
            self.pages.insert(0, {"id": tab, "title": "", "url": params["url"]})
            return {"targetId": tab}
        if method == "Target.activateTarget":
            self.behind.discard(params["targetId"])
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(self.pictures.get(page, b"")).decode()}
        if (
            method == "Runtime.evaluate"
            and self.list
            and params["expression"].find("closest('select')") > 0
        ):
            return {"result": {"type": "object", "objectId": "list"}}
        if method == "Runtime.evaluate" and "cursor" in params["expression"]:
            return {"result": {"type": "string", "value": self.cursor}}
        if method == "Runtime.callFunctionOn":
            return {"result": {"type": "object", "value": self.list}}
        if method == "Runtime.evaluate":
            return {"result": {"type": "string", "value": self.selected}}
        return {}

    async def _draw(self, connection: ServerConnection, page: str) -> None:
        """Sends the picture of a page as it is and each time it changes. As a real one does, it
        skips the ones that come while it waits to hear of those before."""
        drawn, seen = None, True
        while True:
            if seen != (page not in self.behind):
                seen = not seen
                shown = {"method": "Page.screencastVisibilityChanged", "params": {"visible": seen}}
                await connection.send(json.dumps(shown))
            picture = self.pictures.get(page, b"")
            if picture != drawn and (drawn is None or page not in self.behind):
                drawn = picture
                if self._owed[connection] < 2:
                    self._owed[connection] += 1
                    await connection.send(json.dumps(self._frame(picture)))
            await asyncio.sleep(0.005)

    def _frame(self, picture: bytes) -> dict[str, Any]:
        shown = {"deviceWidth": 1000, "deviceHeight": 500}
        params: dict[str, Any] = {"sessionId": 1, "metadata": shown}
        if not self.blind:
            params["data"] = base64.b64encode(picture).decode()
        return {"method": "Page.screencastFrame", "params": params}

    def _stream(self, connection: ServerConnection, page: str, method: str) -> None:
        if method == "Page.screencastFrameAck":
            self._owed[connection] -= 1
        if method == "Page.startScreencast":
            self._drawing[connection] = asyncio.create_task(self._draw(connection, page))
        # As in a real one, a page that changes size after its pictures started may send none.
        mutes = ("Page.stopScreencast", "Emulation.setDeviceMetricsOverride", "gone")
        if method in mutes and connection in self._drawing:
            self._drawing.pop(connection).cancel()
            del self._owed[connection]

    async def _then(self, connection: ServerConnection, page: str, method: str) -> None:
        """What it says unasked once a call is answered."""
        if method == "Target.setDiscoverTargets":
            self._finding.add(connection)
            targets = [_created(one["id"], "page", one["url"]) for one in self.pages]
            if self.signed_in is not None:
                targets.append(_created("w1", "service_worker", WORKER))
            for target in targets:
                await connection.send(json.dumps(target))
        elif method == "Target.createTarget":
            for finding in self._finding:
                opened = self.pages[0]
                await finding.send(json.dumps(_created(opened["id"], "page", opened["url"])))
        elif method == "Runtime.evaluate" and page == "w1":
            await connection.send(json.dumps(self._says()))
        elif method == "Page.enable":
            self._hearing[connection] = page
        elif method == "Page.handleJavaScriptDialog":
            self._asking.discard(page)
            await self._say(page, "Page.javascriptDialogClosed", {"result": True})

    async def _say(self, page: str, method: str, params: dict[str, Any]) -> None:
        for connection, heard in self._hearing.items():
            if heard == page:
                await connection.send(json.dumps({"method": method, "params": params}))

    async def load(self, page: str, method: str) -> None:
        """A page starts to load or stops: `method` is how a browser says which."""
        while page not in self._hearing.values():  # noqa: ASYNC110
            await asyncio.sleep(0.005)
        await self._say(page, method, {"frameId": page})

    async def ask(self, page: str, kind: str, message: str) -> None:
        """A page opens a dialog and does nothing else until it is answered."""
        while page not in self._hearing.values():  # noqa: ASYNC110
            await asyncio.sleep(0.005)
        self._asking.add(page)
        params = {"type": kind, "message": message, "defaultPrompt": "Wolf"}
        await self._say(page, "Page.javascriptDialogOpening", params)

    def _says(self) -> dict[str, Any]:
        payload = str(self.signed_in).lower()
        return {"method": "Runtime.bindingCalled", "params": {"name": BINDING, "payload": payload}}

    async def sign(self, signed_in: bool) -> None:
        """The extension signs in or out, and its worker says so to whoever listens."""
        self.signed_in = signed_in
        for worker in self._workers:
            await worker.send(json.dumps(self._says()))

    async def _talk(self, connection: ServerConnection) -> None:
        page = (connection.request.path if connection.request else "").rsplit("/", 1)[-1]
        if page == "w1":
            self._workers.add(connection)
        try:
            async for raw in connection:
                call = json.loads(raw)
                result = self._answer(page, call["method"], call.get("params", {}))
                if call["method"] == "Page.close" and page not in self.unsaved:
                    self.pages = [one for one in self.pages if one["id"] != page]
                # Told last: whoever waits for a call finds what it did already done. What is
                # asked of the extension is not done on any page.
                if page != "w1":
                    self.calls.append((call["method"], call.get("params", {})))
                self._stream(connection, page, call["method"])
                if self.busy and call["method"].startswith(("Input.", "Runtime.")):
                    continue
                answered = call["method"] in ("Page.handleJavaScriptDialog", "Page.close")
                if page in self._asking and not answered:
                    continue
                await connection.send(json.dumps({"id": call["id"], "result": result}))
                await self._then(connection, page, call["method"])
                if call["method"] == "Browser.close":
                    self._leave()
        finally:
            self._workers.discard(connection)
            self._finding.discard(connection)
            self._hearing.pop(connection, None)
            self._stream(connection, page, "gone")

    def _leave(self) -> None:
        self.returncode = 0
        self._gone.set()
        if self._profile is not None:
            (self._profile / LOCK).unlink(missing_ok=True)

    async def wait(self) -> int:
        await self._gone.wait()
        return 0

    def stop(self) -> None:
        self.stopped = True
        self._leave()
        if self._server is not None:
            self._server.close()
