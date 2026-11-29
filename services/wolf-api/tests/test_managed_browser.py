import asyncio
import json
from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.http11 import Request, Response

from wolf_api import browser as module
from wolf_api.browser import ManagedBrowser
from wolf_api.errors import ApiError


class FakeBrowser:
    """What a browser answers on its debugging port: its pages, and calls on each of them."""

    def __init__(self) -> None:
        self.returncode: int | None = None
        self._gone = asyncio.Event()
        self.started: list[tuple[Sequence[str], Path]] = []
        self.calls: list[str] = []
        self.stopped = False
        self.silent = False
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
        pages: Any = {
            "/json/version": {"Browser": "Fake/1", "webSocketDebuggerUrl": f"{socket}/browser"},
            "/json": [
                {"id": "t1", "type": "page", "title": "Wolf", "url": "https://example.com/"}
                | {"webSocketDebuggerUrl": f"{socket}/page/t1"},
                {"id": "w1", "type": "service_worker", "title": "", "url": "chrome-extension://x"},
            ],
        }
        if request.path not in pages:
            return None
        return connection.respond(HTTPStatus.OK, json.dumps(pages[request.path]))

    async def _talk(self, connection: ServerConnection) -> None:
        async for raw in connection:
            call = json.loads(raw)
            self.calls.append(call["method"])
            await connection.send(json.dumps({"id": call["id"], "result": {"data": "aGk="}}))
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


@pytest.fixture
def fake() -> FakeBrowser:
    return FakeBrowser()


def managed(fake: FakeBrowser, tmp_path: Path, idle: float = 120) -> ManagedBrowser:
    return ManagedBrowser(["brave"], tmp_path / "browser", idle, fake.start)


async def test_it_is_started_once_on_its_own_profile_and_lists_its_pages(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    assert not browser.running
    await browser.open()
    await browser.open()
    assert fake.started == [(["brave"], tmp_path / "browser")]
    assert [(tab["id"], tab["title"]) for tab in await browser.tabs()] == [("t1", "Wolf")]

    page = await browser.attach("t1")
    assert await page.call("Page.captureScreenshot", format="jpeg") == {"data": "aGk="}
    await page.close()
    with pytest.raises(ApiError, match="not open any more"):
        await browser.attach("gone")
    await browser.close()


async def test_it_is_asked_to_close_and_then_made_to(fake: FakeBrowser, tmp_path: Path) -> None:
    browser = managed(fake, tmp_path)
    await browser.open()
    await browser.close()
    assert fake.calls == ["Browser.close"] and fake.stopped
    assert not browser.running
    # Wanted again, it starts again.
    await browser.open()
    assert len(fake.started) == 2
    await browser.close()


async def test_it_closes_once_nobody_has_needed_it_for_a_while(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path, idle=0.05)
    await browser.open()
    wanted = True
    tending = asyncio.create_task(browser.tend(lambda: wanted, every=0.02))
    await asyncio.sleep(0.15)
    # A session is at work on it.
    assert browser.running
    wanted = False
    with browser.held():
        await asyncio.sleep(0.15)
        # Somebody is watching it.
        assert browser.running
    await asyncio.sleep(0.3)
    tending.cancel()
    assert (browser.running, fake.stopped) == (False, True)


async def test_a_browser_that_never_answers_is_stopped_and_said_to_have_failed(
    fake: FakeBrowser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "STARTS_WITHIN", 0.4)
    fake.silent = True
    browser = managed(fake, tmp_path)
    with pytest.raises(ApiError, match="did not start"):
        await browser.open()
    assert fake.stopped and not browser.running
