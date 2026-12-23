import asyncio
import os
import socket
import sys
from pathlib import Path

import pytest
from websockets.exceptions import ConnectionClosedError

from wolf_api import browser as module
from wolf_api.browser import ManagedBrowser
from wolf_api.cdp import Cdp
from wolf_api.errors import ApiError
from wolf_api.fake import FakeBrowser


@pytest.fixture
def fake() -> FakeBrowser:
    return FakeBrowser()


def managed(fake: FakeBrowser, tmp_path: Path, idle: float = 120) -> ManagedBrowser:
    return ManagedBrowser(["brave"], tmp_path / "browser", idle, fake.start, sign_out_settles=0.2)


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


async def test_a_page_is_closed_and_the_last_one_too_with_the_browser_left_open(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    fake.pages.append({"id": "t2", "title": "Oil", "url": "https://oil.example/"})
    await browser.open()
    await browser.shut("t1")
    await browser.shut("t2")
    assert await browser.tabs() == []
    assert browser.running
    await browser.close()


async def test_a_page_is_opened_where_somebody_goes(fake: FakeBrowser, tmp_path: Path) -> None:
    browser = managed(fake, tmp_path)
    fake.pages = []
    await browser.open()
    tab = await browser.visit("https://oil.example/")
    assert [(page["id"], page["url"]) for page in await browser.tabs()] == [
        (tab, "https://oil.example/")
    ]
    await browser.close()


async def test_the_empty_pages_it_comes_up_with_are_closed_every_one(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    blank = {"title": "", "url": "about:blank"}
    fake.pages += [blank | {"id": "b1"}, {"id": "b2", "title": "", "url": "chrome://newtab/"}]
    await browser.open()
    assert [page["id"] for page in await browser.tabs()] == ["t1"]
    await browser.close()

    fake.pages = [blank | {"id": "b1"}]
    await browser.open()
    assert await browser.tabs() == []
    await browser.close()


async def test_a_browser_an_earlier_run_left_open_is_taken_over_and_not_started_again(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    await managed(fake, tmp_path).open()
    again = FakeBrowser()
    browser = managed(again, tmp_path)
    await browser.open()
    assert again.started == [] and browser.running
    assert [tab["id"] for tab in await browser.tabs()] == ["t1"]

    await browser.close()
    assert ("Browser.close", {}) in fake.calls and not browser.running


async def test_nothing_is_started_over_a_profile_a_window_of_this_machine_holds(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    profile = tmp_path / "browser"
    profile.mkdir()
    # The person's own browser, on the same profile, with no port to drive it by: one more
    # started over it would only open a window in it.
    (profile / module.LOCK).symlink_to(f"{socket.gethostname()}-{os.getpid()}")
    with pytest.raises(ApiError, match="open in a window") as raised:
        await managed(fake, tmp_path).open()
    assert raised.value.problem.code == "browser_busy" and fake.started == []


async def test_a_lock_left_by_a_browser_that_is_gone_does_not_hold_the_profile(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    profile = tmp_path / "browser"
    profile.mkdir()
    (profile / module.LOCK).symlink_to(f"{socket.gethostname()}-{2**22 + 1}")
    (profile / module.PORT_FILE).write_text("1\n/devtools/browser/gone\n")
    browser = managed(fake, tmp_path)
    await browser.open()
    assert len(fake.started) == 1 and await browser.tabs()
    await browser.close()


async def test_it_starts_on_a_port_of_its_choosing_on_no_screen_and_with_no_page_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_keyring", dict)
    said = tmp_path / "said"
    record = f"import sys; open({str(said)!r}, 'w').write('\\n'.join(sys.argv[1:]))"
    started = await module.start([sys.executable, "-c", record], tmp_path / "browser")
    await started.wait()
    given = said.read_text().splitlines()
    assert "--remote-debugging-port=0" in given and "--no-startup-window" in given
    assert "--ozone-platform=headless" in given
    # Any address given to it opens a page: in a browser already on the profile, one more.
    assert [one for one in given if not one.startswith("--")] == []


async def test_a_person_signs_in_on_a_browser_not_saying_it_is_driven_and_no_agent_drives_it(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    # With no extension to say it signed in, all that is told is how it runs.
    fake.signed_in = None
    browser = managed(fake, tmp_path)
    told: list[bool] = []
    browser.changed = lambda: told.append(browser.signing_in)
    await browser.open()
    tab = await browser.sign_in()
    assert (fake.started[-1][0], browser.signing_in) == (["brave", module.UNDECLARED], True)
    assert {page["id"]: page["url"] for page in await browser.tabs()}[tab] == module.SIGN_IN_PAGE
    # A person who watches it keeps it as it is.
    await browser.open(keep=True)
    assert len(fake.started) == 2
    # An agent that needs it has it started again, saying it is driven.
    await browser.open()
    assert (fake.started[-1][0], browser.signing_in) == (["brave"], False)
    assert told == [True, False]
    # Closed while a person signs in, it starts again as always.
    await browser.sign_in()
    await browser.close()
    await browser.open(keep=True)
    assert (fake.started[-1][0], browser.signing_in) == (["brave"], False)
    await browser.close()


async def test_a_browser_left_open_for_signing_in_is_known_by_how_it_was_started(
    fake: FakeBrowser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = (sys.executable, "-c", "import time; time.sleep(30)")
    signing = await asyncio.create_subprocess_exec(*started, module.UNDECLARED)
    plain = await asyncio.create_subprocess_exec(*started)
    try:
        assert module._undeclared(signing.pid) and not module._undeclared(plain.pid)
    finally:
        for one in (signing, plain):
            one.kill()
            await one.wait()
    assert not module._undeclared(2**22 + 1)

    await managed(fake, tmp_path).open()
    monkeypatch.setattr(module, "_undeclared", lambda _pid: True)
    again = FakeBrowser()
    browser = managed(again, tmp_path)
    await browser.open(keep=True)
    assert (again.started, browser.signing_in) == ([], True)
    await browser.open()
    assert (again.started[-1][0], browser.signing_in) == (["brave"], False)
    await browser.close()


async def test_it_hears_its_claude_extension_sign_in_and_out_as_it_happens(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    told: list[bool | None] = []
    heard = asyncio.Event()

    def tell() -> None:
        told.append(browser.signed_in)
        heard.set()

    browser.changed = tell
    await browser.open()
    # Said by the extension as soon as it is listened to, and again when it signs out.
    await asyncio.wait_for(heard.wait(), 3)
    heard.clear()
    await fake.sign(False)
    await asyncio.wait_for(heard.wait(), 3)
    await browser.close()
    assert (told, browser.signed_in) == ([True, False], False)


async def test_a_sign_out_its_extension_takes_back_at_once_is_never_told(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    told: list[bool | None] = []
    heard = asyncio.Event()

    def tell() -> None:
        told.append(browser.signed_in)
        heard.set()

    browser.changed = tell
    await browser.open()
    await asyncio.wait_for(heard.wait(), 3)
    # The token it kept is traded for a new one: for a moment it holds neither.
    await fake.sign(False)
    await fake.sign(True)
    await asyncio.sleep(0.4)
    await browser.close()
    assert (told, browser.signed_in) == ([True], True)


async def test_a_sign_out_said_just_before_the_browser_closes_is_not_told_after(
    fake: FakeBrowser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser = managed(fake, tmp_path)
    heard, said = asyncio.Event(), asyncio.Event()
    browser.changed = heard.set
    hear = browser._heard

    def listened(signed_in: bool) -> None:
        hear(signed_in)
        said.set()

    monkeypatch.setattr(browser, "_heard", listened)
    await browser.open()
    await asyncio.wait_for(heard.wait(), 3)
    heard.clear()
    said.clear()
    await fake.sign(False)
    await asyncio.wait_for(said.wait(), 3)
    await browser.close()
    await asyncio.sleep(0.4)
    assert (heard.is_set(), browser.signed_in) == (False, True)


async def test_a_browser_that_leaves_by_itself_is_listened_to_no_more(
    fake: FakeBrowser, tmp_path: Path
) -> None:
    browser = managed(fake, tmp_path)
    heard = asyncio.Event()
    browser.changed = heard.set
    await browser.open()
    # Listening, as the extension has said.
    await asyncio.wait_for(heard.wait(), 3)
    listening = browser._listening
    assert listening is not None
    fake.stop()
    await asyncio.wait_for(listening, 3)
    await browser.close()


async def test_it_is_asked_to_close_and_then_made_to(fake: FakeBrowser, tmp_path: Path) -> None:
    browser = managed(fake, tmp_path)
    await browser.open()
    await browser.close()
    # What it was asked by whoever listens to it is no part of closing it.
    listening = ("Target.setDiscoverTargets", "Page.enable")
    asked = [method for method, _ in fake.calls if method not in listening]
    assert asked == ["Browser.close"] and fake.stopped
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


@pytest.mark.parametrize("then", ["exec sleep 9", "exit 1"], ids=["stays", "leaves"])
async def test_why_a_browser_did_not_start_is_in_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, then: str
) -> None:
    monkeypatch.setattr(module, "STARTS_WITHIN", 0.6)
    # More than a pipe holds, before the reason: one nobody reads stops the browser there.
    says = f"head -c 200000 /dev/zero | tr '\\0' . >&2; echo no port for you >&2; {then}"
    browser = ManagedBrowser(["sh", "-c", says], tmp_path / "browser")
    with pytest.raises(ApiError, match="did not start"):
        await browser.open()
    (record,) = [one for one in caplog.records if one.levelname == "ERROR"]
    assert record.getMessage().endswith("no port for you")
    assert len(record.getMessage()) < module.SAID + 100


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
    page = Cdp(Cut())  # type: ignore[arg-type]

    with pytest.raises(ApiError, match="left"):
        await page.call("Page.enable")

    await page._reading


async def test_asking_a_tab_that_closed_says_the_browser_left() -> None:
    class Closed(Cut):
        async def send(self, _: str) -> None:
            raise ConnectionClosedError(None, None)

    page = Cdp(Closed())  # type: ignore[arg-type]

    with pytest.raises(ApiError, match="left"):
        await page.call("Page.enable")
    page._reading.cancel()
