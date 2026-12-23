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
            "tabs": [
                {"id": "t1", "title": "Wolf", "url": "https://example.com/", "loading": False}
            ],
            "tab": "t1",
            "control": True,
            "dialog": None,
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
        # Where a press lands is known from the picture it is made on.
        viewing.receive_bytes()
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
        fake.calls.clear()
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


def test_what_a_page_asks_is_the_viewers_to_answer_even_while_the_agent_has_the_browser(
    client: TestClient, fake: FakeBrowser
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json()["dialog"] is None
        viewing.receive_bytes()
        assert client.portal is not None
        client.portal.call(fake.ask, "t1", "prompt", "Who solves problems?")
        asks = {"kind": "prompt", "message": "Who solves problems?", "text": "Wolf"}
        assert viewing.receive_json()["dialog"] == asks

        # Whoever comes later is asked too, and by a page that no longer answers anything.
        with client.websocket_connect("/browser") as late:
            assert late.receive_json()["dialog"] == asks

        viewing.send_json({"type": "answer", "accept": True, "text": "Mr. Wolf"})
        answer = {"accept": True, "promptText": "Mr. Wolf"}
        assert done(client, fake, "Page.handleJavaScriptDialog") == answer
        assert viewing.receive_json()["dialog"] is None
        fake.pictures["t1"] = b"after"
        assert viewing.receive_bytes() == b"after"


def test_a_list_pressed_on_the_page_is_the_viewers_to_pick_from(
    client: TestClient, fake: FakeBrowser
) -> None:
    offered = {
        "options": [{"label": "Cream"}, {"label": "Sugar", "group": "Lots of"}],
        "chosen": 0,
        **{"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.05},
    }
    press = {"type": "pointer", "kind": "down", "x": 0.2, "y": 0.2, "button": "left", "clicks": 1}
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        fake.list = offered
        viewing.send_json(press)
        said = viewing.receive_json()
        assert (said["type"], said["options"][1]["group"]) == ("list", "Lots of")
        viewing.send_json({"type": "pick", "option": 1})
        while True:
            picked = done(client, fake, "Runtime.callFunctionOn")
            if picked.get("arguments") == [{"value": 1}]:
                break
            fake.calls.pop(0)
        # The browser never opened its own, which nobody would have seen.
        assert "Input.dispatchMouseEvent" not in [called for called, _ in fake.calls]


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
        assert done(client, fake, "Target.activateTarget") == {"targetId": "t1"}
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


def test_a_tab_the_viewer_opened_by_pressing_the_page_is_the_one_they_see(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        # One that opens by itself, with no hand of theirs on the page, takes them nowhere.
        fake.pages.insert(0, {"id": "t2", "title": "Oil", "url": "https://oil.example/"})
        assert viewing.receive_json()["tab"] == "t1"
        press = {"type": "pointer", "kind": "down", "x": 0.5, "y": 0.5, "button": "left"}
        viewing.send_json(press | {"clicks": 1})
        done(client, fake, "Input.dispatchMouseEvent")
        fake.pages.insert(0, {"id": "t3", "title": "Sign in", "url": "https://sign.example/"})
        shown = viewing.receive_json()
        assert (shown["tab"], len(shown["tabs"])) == ("t3", 3)


def test_a_viewer_closes_a_tab_when_the_browser_is_theirs(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages.append({"id": "t2", "title": "Oil", "url": "https://oil.example/"})
    with client.websocket_connect("/browser") as viewing:
        assert len(viewing.receive_json()["tabs"]) == 2
        viewing.send_json({"type": "close", "id": "t2"})
        done(client, fake, "Page.close")
        assert [page["id"] for page in fake.pages] == ["t1"]


def test_a_tab_that_asks_before_it_closes_is_shown_to_the_viewer_who_closed_it(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages.append({"id": "t2", "title": "Unsaved", "url": "https://oil.example/"})
    fake.unsaved = {"t2"}
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json()["tab"] == "t1"
        viewing.receive_bytes()
        viewing.send_json({"type": "close", "id": "t2"})
        done(client, fake, "Page.close")
        assert client.portal is not None
        client.portal.call(fake.ask, "t2", "beforeunload", "")
        said = viewing.receive_json()
        assert (said["tab"], said["dialog"]["kind"]) == ("t2", "beforeunload")


def test_a_viewer_of_a_browser_with_no_page_opens_one_by_going_somewhere(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages = []
    with client.websocket_connect("/browser") as viewing:
        assert viewing.receive_json()["tab"] == ""
        viewing.send_json({"type": "go", "to": "address", "url": "oil.example"})
        shown = viewing.receive_json()
        assert [(tab["id"], tab["url"]) for tab in shown["tabs"]] == [("n1", "https://oil.example")]
        assert shown["tab"] == "n1"


def test_tabs_keep_their_places_say_when_they_load_and_an_empty_one_is_opened(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.pages.append({"id": "t2", "title": "Slim's", "url": "https://oil.example/"})
    browser: ManagedBrowser = client.app.state.context.browser  # type: ignore[attr-defined]
    with client.websocket_connect("/browser") as viewing:

        def told(what: str) -> Any:
            """The next thing said of the tabs, whatever pictures come before it."""
            while True:
                if (said := viewing.receive().get("text")) and what in (state := json.loads(said)):
                    return state

        assert [tab["id"] for tab in told("tabs")["tabs"]] == ["t1", "t2"]
        while len(browser.pages.tabs) < 2:
            client.get("/health")
        # A browser lists first the one last brought forward: the viewer finds them in place.
        fake.pages.reverse()
        viewing.send_json({"type": "tab", "id": "t2"})
        shown = told("tabs")
        assert ([tab["id"] for tab in shown["tabs"]], shown["tab"]) == (["t1", "t2"], "t2")
        assert shown["tabs"][1]["title"] == "Slim's"

        assert client.portal is not None
        client.portal.call(fake.load, "t2", "Page.frameStartedLoading")
        assert [tab["loading"] for tab in told("tabs")["tabs"]] == [False, True]
        client.portal.call(fake.load, "t2", "Page.frameStoppedLoading")
        assert [tab["loading"] for tab in told("tabs")["tabs"]] == [False, False]

        viewing.send_json({"type": "open"})
        while (shown := told("tabs"))["tab"] != "n1":
            pass
        assert [tab["id"] for tab in shown["tabs"]] == ["t1", "t2", "n1"]
        assert (shown["tab"], shown["tabs"][-1]["url"]) == ("n1", "about:blank")


@pytest.mark.parametrize(
    ("typed", "goes"),
    [
        (" oil.example/a b?c#d ", "https://oil.example/a b?c#d"),
        ("http://oil.example", "http://oil.example"),
        ("about:blank", "about:blank"),
        # A machine nearby.
        ("localhost:3000/wolf", "http://localhost:3000/wolf"),
        ("192.168.1.20:8090", "http://192.168.1.20:8090"),
        ("[::1]:80", "http://[::1]:80"),
        ("printer.local", "http://printer.local"),
        ("car.localhost:3000", "http://car.localhost:3000"),
        ("nas/files", "http://nas/files"),
        # Words.
        ("wolf", "https://duckduckgo.com/?q=wolf"),
        ("who is Mr. Wolf?", "https://duckduckgo.com/?q=who+is+Mr.+Wolf%3F"),
        ("javascript:alert(1)", "https://duckduckgo.com/?q=javascript%3Aalert%281%29"),
    ],
)
def test_what_is_typed_in_the_address_bar_goes_where_any_browser_takes_it(
    typed: str, goes: str
) -> None:
    assert view.address(typed) == goes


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


def test_a_picture_is_no_bigger_than_its_room_and_the_page_fits_it_while_it_is_the_viewers(
    client: TestClient, fake: FakeBrowser, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car", "browser": "server"}).json()["id"]
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        fake.calls.clear()
        room = {"type": "room", "width": 390, "height": 300, "density": 2}
        viewing.send_json(room)
        asked = done(client, fake, "Page.startScreencast")
        assert (asked["maxWidth"], asked["maxHeight"]) == (780, 600)
        assert "Emulation.setDeviceMetricsOverride" not in [called for called, _ in fake.calls]

        viewing.send_json(room | {"fit": True})
        given = done(client, fake, "Emulation.setDeviceMetricsOverride")
        # Never a page so small that no site is made for it.
        assert (given["width"], given["height"]) == (390, 320)
        fake.pictures["t1"] = b"fitted"
        assert viewing.receive_bytes() == b"fitted"

        # The agent takes the browser: it finds the page at the size it has always had.
        assert "Emulation.clearDeviceMetricsOverride" not in [called for called, _ in fake.calls]
        client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Go."})
        done(client, fake, "Emulation.clearDeviceMetricsOverride")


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


def test_a_page_behind_another_tab_is_looked_at_as_it_is_not_drawn(
    client: TestClient, fake: FakeBrowser
) -> None:
    fake.behind = {"t1"}
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        fake.pictures["t1"] = b"second"
        assert viewing.receive_bytes() == b"second"

        # A hand on it brings it forward, where it is drawn and a press lands where it is seen.
        fake.calls.clear()
        press = {"type": "pointer", "kind": "down", "x": 0.5, "y": 0.5, "button": "left"}
        viewing.send_json(press)
        assert done(client, fake, "Target.activateTarget") == {"targetId": "t1"}
        fake.pictures["t1"] = b"third"
        assert viewing.receive_bytes() == b"third"
        assert done(client, fake, "Page.screencastFrameAck")


def test_nothing_is_sent_to_a_viewer_who_does_not_look_until_they_do(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        fake.calls.clear()
        viewing.send_json({"type": "look", "on": False})
        done(client, fake, "Page.stopScreencast")
        fake.pictures["t1"] = b"missed"
        time.sleep(0.2)
        fake.pictures["t1"] = b"now"
        viewing.send_json({"type": "look", "on": True})
        assert viewing.receive_bytes() == b"now"


def test_a_viewer_who_never_looks_again_lets_go_of_the_browser(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(view, "LOOKS_AGAIN_WITHIN", 0.05)
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        viewing.send_json({"type": "look", "on": False})
        with pytest.raises(WebSocketDisconnect) as ended:
            viewing.receive_bytes()
        assert (ended.value.code, ended.value.reason) == (4408, "unwatched")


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


def test_a_viewer_that_says_what_it_drew_is_sent_one_picture_at_a_time_and_always_the_last(
    client: TestClient, fake: FakeBrowser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(view, "SEEN_WITHIN", 30)
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        viewing.send_json({"type": "seen"})
        fake.pictures["t1"] = b"second"
        assert viewing.receive_bytes() == b"second"
        # Not drawn yet, as far as the server knows. The page goes on, and the browser skips
        # what comes of it while it waits, the last one too.
        for later in (b"third", b"fourth", b"fifth", b"last"):
            fake.pictures["t1"] = later
            time.sleep(0.03)
        seen: list[bytes] = []
        while b"last" not in seen:
            viewing.send_json({"type": "seen"})
            seen.append(viewing.receive_bytes())
        # Not a queue of all there was.
        assert len(seen) <= 3


def test_moving_the_pointer_asks_the_browser_for_nothing_but_its_shape_now_and_then(
    client: TestClient, fake: FakeBrowser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(view, "POINTS", 60)
    fake.cursor = "pointer"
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
        # A page that does not change is not looked at, however much the pointer moves over it.
        assert {called for called, _ in fake.calls} <= {
            "Input.dispatchMouseEvent",
            "Page.screencastFrameAck",
            "Runtime.evaluate",
        }
        assert [called for called, _ in fake.calls].count("Runtime.evaluate") == 1
        assert viewing.receive_json() == {"type": "cursor", "shape": "pointer"}


def test_a_view_that_breaks_is_ended_so_the_viewer_asks_for_another(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        assert viewing.receive_bytes() == b"first"
        fake.blind = True
        fake.pictures["t1"] = b"second"
        with pytest.raises(WebSocketDisconnect) as ended:
            viewing.receive_bytes()
        assert ended.value.code == 1011


def test_a_room_that_changes_while_pictures_come_does_not_break_them(
    client: TestClient, fake: FakeBrowser
) -> None:
    with client.websocket_connect("/browser") as viewing:
        viewing.receive_json()
        viewing.receive_bytes()
        # As fast as it goes, across many pictures: one of them is under way.
        for turn in range(60):
            fake.pictures["t1"] = b"turn %d" % turn
            viewing.send_json({"type": "room", "width": 600 + turn, "height": 400, "fit": True})
        fake.pictures["t1"] = b"last"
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
