"""Who may call whom, and how a call starts, drops and ends."""

import json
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
from wolf_api.calls.exchange import Exchange
from wolf_api.calls.routes import NO_PROJECT, OVER
from wolf_api.dictation import NO_VOICE
from wolf_api.settings import Settings
from wolf_contracts.engine import UsageReported, Window
from wolf_voice.fake import COMMAND, NOTICES, SPEAKS
from wolf_voice.listener import Listener
from wolf_voice.speaker import Speaker
from wolf_voice.transcriber import Transcriber

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine(*[USAGE] * 20)


@pytest.fixture
def client(engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    for name in ("car", "the-bonnie"):
        (tmp_path / name).mkdir()
    app = create_app(
        GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8})),
        Settings(projects_root=tmp_path, limits={"five_hour": 0.8}, hears=True, speaks=True),
        voice=Transcriber(COMMAND),
        speaker=Speaker(SPEAKS),
        exchange=Exchange(lambda: Listener(NOTICES)),
    )
    with TestClient(app) as running:
        yield running


def test_a_project_picks_up_and_the_call_goes_on_through_a_drop(
    client: TestClient, engine: FakeEngine, tmp_path: Path
) -> None:
    greeting = client.get("/call/greetings?language=es").json()[0]
    call = f"/call?project=car&language=es&greeting={greeting['id']}"
    with client.websocket_connect(call) as socket:
        opened = socket.receive_json()
    ((spec, _),) = engine.calls
    assert (spec.cwd, spec.reads, spec.model, spec.effort) == (
        tmp_path / "car",
        (tmp_path / "car", tmp_path / "the-bonnie"),
        "haiku",
        "low",
    )
    assert "Speak Spanish" in spec.instructions and greeting["text"] in spec.instructions
    assert client.get("/working").json() is True

    with client.websocket_connect(f"/call?held={opened['call']}") as socket:
        assert socket.receive_json() == opened
        socket.send_json({"type": "hang.up"})
        while (told := socket.receive_json())["type"] != "ended":
            if told["type"] == "spoken":
                socket.receive_bytes()
        assert told["why"] == "said"
    assert len(engine.calls) == 1
    assert client.get("/working").json() is False
    assert closed(client, f"/call?held={opened['call']}") == OVER


def closed(client: TestClient, path: str) -> int:
    with client.websocket_connect(path) as socket, pytest.raises(WebSocketDisconnect) as gone:
        socket.receive_json()
    return gone.value.code


def test_the_next_call_is_answered_by_whom_the_administrator_set(
    client: TestClient, engine: FakeEngine
) -> None:
    told = client.patch("/settings", json={"call_model": "sonnet", "call_effort": "medium"}).json()
    assert (told["call_model"], told["call_effort"]) == ("sonnet", "medium")
    with client.websocket_connect("/call") as socket:
        socket.receive_json()
    ((spec, _),) = engine.calls
    assert (spec.model, spec.effort) == ("sonnet", "medium")
    assert client.delete("/settings").json()["call_model"] == "haiku"


def test_calls_end_with_what_hears_them(client: TestClient) -> None:
    with client.websocket_connect("/call") as socket:
        socket.receive_json()
        client.patch("/settings", json={"hears": False})
        assert client.get("/working").json() is False
    assert closed(client, "/call") == NO_VOICE


def test_calls_nobody_wants_are_not_offered_and_the_voice_stays(client: TestClient) -> None:
    assert client.get("/options").json()["calls"] is True
    with client.websocket_connect("/call") as socket:
        socket.receive_json()
        assert client.patch("/settings", json={"calls": False}).json()["calls"] is False
        assert client.get("/working").json() is False
    offered = client.get("/options").json()
    assert (offered["calls"], offered["voice"], offered["speech"]) == (False, True, True)
    assert closed(client, "/call") == NO_VOICE
    client.patch("/settings", json={"calls": True})
    assert client.get("/options").json()["calls"] is True


def test_a_general_call_reads_every_project_and_leaves_no_directory(
    client: TestClient, engine: FakeEngine, tmp_path: Path
) -> None:
    with client.websocket_connect("/call") as socket:
        socket.receive_json()
        ((spec, _),) = engine.calls
        assert spec.reads == (tmp_path / "car", tmp_path / "the-bonnie")
        assert spec.cwd.is_dir()
        socket.send_json({"type": "hang.up"})
        with pytest.raises(WebSocketDisconnect):
            while True:
                socket.receive()
                if engine.forgotten:
                    raise WebSocketDisconnect
    client.get("/health")
    assert not spec.cwd.exists()


def test_he_knows_who_calls_even_when_nobody_else_comes_in(
    client: TestClient, engine: FakeEngine
) -> None:
    client.patch("/me", json={"name": "Jules"})
    for path in ("/call?project=car", "/call"):
        with client.websocket_connect(path) as socket:
            socket.receive_json()
    in_project, general = (spec.instructions for spec, _ in engine.calls)
    known = "The caller is “Jules”, administrator of this server"
    assert f"{known} and owner of this project." in in_project
    assert f"{known}." in general


def test_a_second_call_of_a_person_ends_the_first(client: TestClient) -> None:
    with client.websocket_connect("/call?project=car") as first:
        first.receive_json()
        with client.websocket_connect("/call?project=the-bonnie") as second:
            assert second.receive_json()["type"] == "opened"
            told: dict[str, Any] = {}
            while told.get("type") != "ended":
                message = first.receive()
                told = json.loads(message.get("text") or "{}")
            assert told["why"] == "elsewhere"


def test_nobody_calls_a_project_they_do_not_reach(client: TestClient) -> None:
    assert closed(client, "/call?project=the-wolf-lair") == NO_PROJECT


def test_what_he_picks_up_with_is_had_before_anybody_calls(client: TestClient) -> None:
    (first, *others) = client.get("/call/greetings?language=en").json()
    assert others and first["text"] == "I'm Winston Wolfe. I solve problems."
    sound = client.get(f"/call/greetings/{first['id']}")
    assert sound.content[:4] == b"RIFF" and "immutable" in sound.headers["cache-control"]
    assert client.get("/call/greetings/nobody").json()["code"] == "greeting_not_found"
