import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.browser import ManagedBrowser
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
        viewing.send_json({"type": "pointer", "kind": "down", "x": 0.5, "y": 0.5})
        assert done(client, fake, "Input.dispatchMouseEvent") == {
            "type": "mousePressed",
            "x": 500,
            "y": 250,
            "button": "left",
            "clickCount": 1,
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


def test_a_deployment_that_opens_no_browser_has_nothing_to_show(tmp_path: Path) -> None:
    (tmp_path / "car").mkdir()
    guarded = GuardedEngine(FakeEngine(*[USAGE] * 20), UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, Settings(projects_root=tmp_path))) as client:
        viewing = client.websocket_connect("/browser")
        with viewing, pytest.raises(WebSocketDisconnect) as closed:
            viewing.receive_json()
    assert (closed.value.code, closed.value.reason) == (4404, "no_browser")
