import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import view
from wolf_api.app import create_app
from wolf_api.browser import SIGN_IN_PAGE, UNDECLARED, ManagedBrowser
from wolf_api.fake import FakeBrowser
from wolf_api.settings import Settings
from wolf_contracts.engine import PermissionRequest, UsageReported, Window

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})


@pytest.fixture
def fake() -> FakeBrowser:
    return FakeBrowser()


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine(*[USAGE] * 20)


@pytest.fixture
def client(fake: FakeBrowser, engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "car").mkdir()
    settings = Settings(projects_root=tmp_path, browsers={"server": "072d", "laptop": "40cc"})
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    browser = ManagedBrowser(["brave"], tmp_path / "browser", starter=fake.start)
    with TestClient(create_app(guarded, settings, browser=browser)) as running:
        yield running


def jpeg(width: int, height: int, of: bytes = b"") -> bytes:
    """What a JPEG of that size starts with, and `of` to tell one from another."""
    app = b"\xff\xe0" + (16).to_bytes(2) + b"JFIF\0" + bytes(9)
    frame = b"\x08" + height.to_bytes(2) + width.to_bytes(2) + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + app + b"\xff\xc0" + (len(frame) + 2).to_bytes(2) + frame + of


def done(client: TestClient, fake: FakeBrowser, method: str) -> dict[str, Any]:
    """Waits for the browser to be asked that, and returns what it was given."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        for called, given in fake.calls:
            if called == method:
                return given
        # The server of the test runs in a thread of its own: a request is what wakes it.
        client.get("/health")
    raise AssertionError(f"no {method} in {[called for called, _ in fake.calls]}")


def test_a_viewer_is_told_what_the_browser_shows_and_sent_its_picture_when_it_changes(
    client: TestClient, fake: FakeBrowser
) -> None:
    assert client.get("/options").json()["watchable"] is True
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json() == {
            "type": "state",
            "tabs": [{"id": "t1", "title": "Wolf", "url": "https://example.com/"}],
            "tab": "t1",
            "width": 1000,
            "height": 500,
            "control": True,
        }
        assert viewing.receive_bytes() == b"first"
        # Watching is what opened it.
        assert len(fake.started) == 1
        fake.pictures["t1"] = b"second"
        assert viewing.receive_bytes() == b"second"

        fake.pages.append({"id": "t2", "title": "Oil", "url": "https://oil.example/"})
        fake.pictures["t2"] = b"oil"
        assert [tab["id"] for tab in viewing.receive_json()["tabs"]] == ["t1", "t2"]
        viewing.send_json({"type": "tab", "id": "t2"})
        assert viewing.receive_json()["tab"] == "t2"
        assert viewing.receive_bytes() == b"oil"


def test_what_the_viewer_does_on_the_picture_is_done_on_the_page(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        press = {"type": "pointer", "x": 0.5, "y": 0.5, "button": "left"}
        viewing.send_json(press | {"kind": "down", "clicks": 1, "modifiers": 8})
        pressed = {"x": 500, "y": 250, "button": "left", "modifiers": 8}
        assert done(client, fake, "Input.dispatchMouseEvent") == pressed | {
            "type": "mousePressed",
            "clickCount": 1,
        }
        # Dragged: a page takes a move as part of it only when told which button is held.
        fake.calls.clear()
        viewing.send_json(press | {"kind": "move", "modifiers": 8})
        assert done(client, fake, "Input.dispatchMouseEvent") == pressed | {
            "type": "mouseMoved",
            "clickCount": 0,
        }
        viewing.send_json({"type": "key", "kind": "down", "key": "a", "code": "KeyA", "text": "a"})
        assert done(client, fake, "Input.dispatchKeyEvent")["type"] == "keyDown"
        viewing.send_json({"type": "text", "text": "pasted"})
        assert done(client, fake, "Input.insertText") == {"text": "pasted"}
        viewing.send_json({"type": "go", "url": "example.org/wolf"})
        assert done(client, fake, "Page.navigate") == {"url": "https://example.org/wolf"}
        viewing.send_json({"type": "go", "to": "back"})
        assert done(client, fake, "Runtime.evaluate") == {"expression": "history.back()"}
        # Something that is not an input is not acted on and does not end the view.
        viewing.send_json({"type": "pointer", "kind": "down", "x": 5, "y": 0})
        viewing.send_json({"type": "go", "to": "reload"})
        assert done(client, fake, "Page.reload") == {}


def test_what_the_viewer_copies_or_cuts_is_sent_back_for_their_own_clipboard(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.selected = "The Bonnie situation"
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        copy = {"type": "key", "kind": "down", "key": "c", "modifiers": 4, "commands": ["copy"]}
        viewing.send_json(copy)
        assert viewing.receive_json() == {"type": "clipboard", "text": "The Bonnie situation"}
        assert done(client, fake, "Input.dispatchKeyEvent")["commands"] == ["copy"]

        # Nothing selected: what the viewer holds stays theirs.
        fake.selected = ""
        fake.calls.clear()
        viewing.send_json(copy | {"commands": ["cut"]})
        assert done(client, fake, "Input.dispatchKeyEvent")["commands"] == ["cut"]
        fake.pictures["t1"] = b"cut"
        assert viewing.receive_bytes() == b"cut"


def test_the_browser_is_the_agents_while_a_session_works_on_it_and_the_viewers_when_it_asks(
    client: TestClient, fake: FakeBrowser, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    other = client.post("/sessions", json={"project": "car", "browser": "laptop"}).json()["id"]
    client.post(f"/sessions/{other}/commands", json={"type": "prompt", "text": "Go."})
    with client.websocket_connect("/browser") as viewing:
        # A session at work on another browser takes nothing from the viewer.
        assert viewing.receive_json()["control"] is True
        viewing.receive_bytes()
        client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
        assert viewing.receive_json()["control"] is False
        viewing.send_json({"type": "text", "text": "mine"})
        viewing.send_json({"type": "tab", "id": "t1"})
        done(client, fake, "Page.bringToFront")
        assert "Input.insertText" not in [called for called, _ in fake.calls]

        # It stops to ask: now it is the person's turn.
        engine.opened[0][1].queue.put_nowait(PermissionRequest(request_id="r1", tool="x", input={}))
        assert viewing.receive_json()["control"] is True
        viewing.send_json({"type": "text", "text": "mine"})
        assert done(client, fake, "Input.insertText") == {"text": "mine"}


def test_a_viewer_is_taken_to_the_tab_the_agent_opens_unless_they_picked_one(
    client: TestClient, fake: FakeBrowser
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    oil = {"id": "t2", "title": "Oil", "url": "https://oil.example/"}
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json()["tab"] == "t1"
        viewing.receive_bytes()
        client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
        assert viewing.receive_json()["control"] is False
        # The agent opens a tab: a browser lists first the one last brought forward.
        fake.pages.insert(0, oil)
        assert viewing.receive_json()["tab"] == "t2"

        viewing.send_json({"type": "tab", "id": "t1"})
        assert viewing.receive_json()["tab"] == "t1"
        # A tab turned to comes with its picture, the same as before or not.
        assert viewing.receive_bytes() == b"first"
        fake.pages.insert(0, {"id": "t3", "title": "Tyres", "url": "https://tyres.example/"})
        assert viewing.receive_json()["tab"] == "t1"


def test_a_viewer_closes_a_tab_when_the_browser_is_theirs(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages.append({"id": "t2", "title": "Oil", "url": "https://oil.example/"})
    with client.websocket_connect("/browser") as viewing:
        assert len(viewing.receive_json()["tabs"]) == 2
        viewing.send_json({"type": "close", "id": "t2"})
        done(client, fake, "Page.close")
        assert [page["id"] for page in fake.pages] == ["t1"]


def test_a_viewer_of_a_browser_with_no_page_opens_one_by_going_somewhere(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages = []
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json()["tab"] == ""
        viewing.send_json({"type": "go", "to": "address", "url": "oil.example"})
        shown = viewing.receive_json()
        assert shown["tabs"] == [{"id": "n1", "title": "", "url": "https://oil.example"}]
        assert shown["tab"] == "n1"


def test_a_viewer_signs_in_on_a_browser_started_again_for_it(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.send_json({"type": "sign_in"})
        shown: dict[str, Any] = {"tab": ""}
        while {tab["id"]: tab["url"] for tab in shown.get("tabs", [])}.get(
            shown["tab"]
        ) != SIGN_IN_PAGE:
            # Its pictures come between what it says.
            if said := viewing.receive().get("text"):
                shown = json.loads(said)
        assert fake.started[-1][0] == ["brave", UNDECLARED]
        assert client.get("/browser/status").json()["signing_in"] is True


def test_whether_the_claude_extension_is_signed_in_is_told_and_read(client: TestClient) -> None:
    browser: ManagedBrowser = client.app.state.context.browser  # type: ignore[attr-defined]
    assert client.get("/browser/status").json() == {"signed_in": None, "signing_in": False}
    with client.websocket_connect("/changes") as listening:
        browser.signed_in = False
        # Told on the loop of the server, as the browser tells it.
        assert client.portal is not None
        client.portal.call(browser.changed)
        assert listening.receive_json() == {"changed": "browser"}
    assert client.get("/browser/status").json() == {"signed_in": False, "signing_in": False}


def test_a_picture_is_asked_for_the_fast_way_and_smaller_when_the_viewer_says_so(
    client: TestClient, fake: FakeBrowser, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        asked = done(client, fake, "Page.captureScreenshot")
        assert asked == {"format": "jpeg", "quality": 60, "optimizeForSpeed": True}

        # How big it comes is the viewer's to say even while the agent has the browser.
        client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
        assert viewing.receive_json()["control"] is False
        fake.calls.clear()
        viewing.send_json({"type": "scale", "scale": 0.5})
        deadline = time.monotonic() + 3
        while not any("clip" in given for _, given in fake.calls) and time.monotonic() < deadline:
            client.get("/health")
        clip = next(given["clip"] for _, given in fake.calls if "clip" in given)
        assert clip == {"x": 0, "y": 240, "width": 1000, "height": 500, "scale": 0.5}


def test_what_the_viewer_does_is_answered_with_a_picture_at_once(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        # Nothing moves: the looks at the page grow apart, up to half a second.
        time.sleep(1.2)
        fake.pictures["t1"] = b"pressed"
        viewing.send_json({"type": "pointer", "kind": "down", "x": 0.5, "y": 0.5})
        asked = time.monotonic()
        assert viewing.receive_bytes() == b"pressed"
        assert time.monotonic() - asked < 0.3


def test_the_size_of_a_picture_is_read_from_its_header() -> None:
    assert view.shape(jpeg(1273, 832)) == (1273, 832)
    assert view.shape(b"first") == (0, 0)
    assert view.shape(b"") == (0, 0)


def test_a_press_lands_where_the_picture_shows_it_whatever_the_picture_covers(
    client: TestClient, fake: FakeBrowser
) -> None:
    # The whole window, scroll bar and all: 1270 dots across, on a screen of 1.25 to a pixel.
    fake.pictures["t1"] = jpeg(1270, 625)
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        viewing.send_json({"type": "pointer", "kind": "down", "x": 1, "y": 1})
        pressed = done(client, fake, "Input.dispatchMouseEvent")
        assert (pressed["x"], pressed["y"]) == (1016, 500)

        # A smaller picture is cut from the page itself, which the scroll bar is not part of.
        fake.calls.clear()
        fake.pictures["t1"] = jpeg(500, 250)
        viewing.send_json({"type": "scale", "scale": 0.5})
        assert viewing.receive_bytes() == jpeg(500, 250)
        viewing.send_json({"type": "pointer", "kind": "down", "x": 1, "y": 1})
        pressed = done(client, fake, "Input.dispatchMouseEvent")
        assert (pressed["x"], pressed["y"]) == (1000, 500)


def test_a_page_that_answers_nothing_does_not_hold_the_hand_of_the_viewer(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.busy = True
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        for _ in range(30):
            viewing.send_json({"type": "wheel", "x": 0.5, "y": 0.5, "dy": 60})
        viewing.send_json({"type": "text", "text": "after"})
        assert done(client, fake, "Input.insertText") == {"text": "after"}
        assert [called for called, _ in fake.calls].count("Input.dispatchMouseEvent") == 30


def test_what_the_viewer_holds_is_let_go_even_once_the_browser_is_the_agents(
    client: TestClient, fake: FakeBrowser, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
        assert viewing.receive_json()["control"] is False
        press = {"type": "pointer", "x": 0.5, "y": 0.5, "button": "left", "clicks": 1}
        viewing.send_json(press | {"kind": "down"})
        viewing.send_json(press | {"kind": "up"})
        assert done(client, fake, "Input.dispatchMouseEvent")["type"] == "mouseReleased"


def test_a_viewer_who_leaves_in_the_middle_of_a_picture_broke_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    tried = []

    async def gone(_socket: WebSocket, picture: bytes) -> None:
        tried.append(picture)
        raise WebSocketDisconnect(1006)

    monkeypatch.setattr(WebSocket, "send_bytes", gone)
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        deadline = time.monotonic() + 3
        while not tried and time.monotonic() < deadline:
            client.get("/health")
    assert tried and "broke" not in caplog.text


def test_a_viewer_that_says_what_it_drew_is_sent_one_picture_at_a_time(
    client: TestClient, fake: FakeBrowser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(view, "SEEN_WITHIN", 30)

    def taken(seconds: float) -> int:
        """How many pictures the browser was asked for in that long."""
        fake.calls.clear()
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            client.get("/health")
        return [called for called, _ in fake.calls].count("Page.captureScreenshot")

    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        viewing.send_json({"type": "seen"})
        fake.pictures["t1"] = b"second"
        assert viewing.receive_bytes() == b"second"
        # Not drawn yet, as far as the server knows: the browser is left alone.
        assert taken(0.5) == 0
        fake.pictures["t1"] = b"third"
        viewing.send_json({"type": "seen"})
        assert viewing.receive_bytes() == b"third"


def test_moving_the_pointer_does_not_ask_the_browser_what_it_is_again(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        fake.calls.clear()
        for step in range(20):
            viewing.send_json({"type": "pointer", "kind": "move", "x": step / 20, "y": 0.5})
        deadline = time.monotonic() + 5
        while [called for called, _ in fake.calls].count("Input.dispatchMouseEvent") < 20:
            assert time.monotonic() < deadline, "the moves never reached the page"
            client.get("/health")
        # Its tabs and its size are asked once a second, not with every move.
        assert [called for called, _ in fake.calls].count("Page.getLayoutMetrics") <= 1


def test_a_view_that_breaks_is_ended_so_the_viewer_asks_for_another(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        fake.pictures["t1"] = b"second"
        fake.blind = True
        viewing.send_json({"type": "pointer", "kind": "move", "x": 0.5, "y": 0.5})
        with pytest.raises(WebSocketDisconnect) as ended:
            viewing.receive_bytes()
        assert ended.value.code == 1011


def test_the_size_asked_for_while_a_picture_is_taken_does_not_break_it(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        # Back and forth as fast as it goes, across many pictures: one of them is under way.
        for turn in range(60):
            fake.pictures["t1"] = b"turn %d" % turn
            viewing.send_json({"type": "scale", "scale": 0.5 if turn % 2 else 1})
        fake.pictures["t1"] = b"last"
        viewing.send_json({"type": "scale", "scale": 1})
        while viewing.receive_bytes() != b"last":
            pass


def test_a_deployment_that_opens_no_browser_has_nothing_to_show(tmp_path: Path) -> None:
    (tmp_path / "car").mkdir()
    guarded = GuardedEngine(FakeEngine(*[USAGE] * 20), UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, Settings(projects_root=tmp_path))) as client:
        viewing = client.websocket_connect("/browser")
        with viewing, pytest.raises(WebSocketDisconnect) as closed:
            viewing.receive_json()
    assert (closed.value.code, closed.value.reason) == (4404, "no_browser")
