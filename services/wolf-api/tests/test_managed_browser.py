import asyncio
from pathlib import Path

import pytest
from websockets.exceptions import ConnectionClosedError

from wolf_api import browser as module
from wolf_api.browser import ManagedBrowser
from wolf_api.errors import ApiError
from wolf_api.fake import FakeBrowser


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
    assert await page.call("Page.captureScreenshot", format="jpeg") == {"data": "Zmlyc3Q="}
    await page.close()
    with pytest.raises(ApiError, match="not open any more"):
        await browser.attach("gone")
    await browser.close()


async def test_a_page_is_closed_and_the_last_one_only_emptied(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    fake.pages.append({"id": "t2", "title": "Oil", "url": "https://oil.example/"})
    await browser.open()
    await browser.shut("t1")
    assert [tab["id"] for tab in await browser.tabs()] == ["t2"]
    await browser.shut("t2")
    assert [tab["id"] for tab in await browser.tabs()] == ["t2"]
    assert fake.calls[-1] == ("Page.navigate", {"url": "about:blank"})
    await browser.close()


async def test_closing_takes_the_empty_pages_with_it_so_they_do_not_come_back(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    blank = {"title": "", "url": "about:blank"}
    fake.pages += [blank | {"id": "b1"}, blank | {"id": "b2"}]
    await browser.open()
    await browser.close()
    assert [page["id"] for page in fake.pages] == ["t1"]

    # With nothing else open, one of them stays: a browser needs a page.
    fake.pages = [blank | {"id": "b1"}, blank | {"id": "b2"}]
    await browser.open()
    await browser.close()
    assert [page["id"] for page in fake.pages] == ["b1"]


async def test_it_is_asked_to_close_and_then_made_to(fake: FakeBrowser, tmp_path: Path) -> None:
    browser = managed(fake, tmp_path)
    await browser.open()
    await browser.close()
    assert [method for method, _ in fake.calls] == ["Browser.close"] and fake.stopped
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


class Cut:
    """A connection that ends without a goodbye, as when the browser is killed."""

    def __init__(self) -> None:
        self.asked = asyncio.Event()

    async def send(self, _: str) -> None:
        self.asked.set()

    def __aiter__(self) -> Cut:
        return self

    async def __anext__(self) -> str:
        await self.asked.wait()
        raise ConnectionClosedError(None, None)


async def test_a_connection_cut_short_is_the_browser_leaving_and_nothing_more() -> None:
    page = module.Cdp(Cut())  # type: ignore[arg-type]

    with pytest.raises(ApiError, match="left"):
        await page.call("Page.enable")

    await page._reading


async def test_asking_a_tab_that_closed_says_the_browser_left() -> None:
    class Closed(Cut):
        async def send(self, _: str) -> None:
            raise ConnectionClosedError(None, None)

    page = module.Cdp(Closed())  # type: ignore[arg-type]

    with pytest.raises(ApiError, match="left"):
        await page.call("Page.enable")
    page._reading.cancel()
