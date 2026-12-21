from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_api.journal import Journal
from wolf_contracts.engine import Event, Text, ToolCall, ToolResult, TurnFinished

DONE = TurnFinished(outcome="completed")


def emit(client: TestClient, engine: FakeEngine, *events: Event) -> None:
    for event in events:
        client.portal.call(engine.session.queue.put_nowait, event)  # type: ignore[union-attr]


def test_the_stream_carries_the_events_and_resumes_after_a_frame(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/stream") as socket:
        emit(client, engine, Text(text="On it."), DONE)
        first = socket.receive_json()
        assert first.pop("at") > 0
        assert first == {"seq": 1, "event": {"type": "text", "text": "On it.", "parent": None}}
        assert socket.receive_json()["seq"] == 2

    with client.websocket_connect(f"/sessions/{session}/stream?after=1") as socket:
        assert socket.receive_json() | {"at": None} == {
            "seq": 2,
            "event": DONE.model_dump(),
            "at": None,
        }
        emit(client, engine, Text(text="Anything else?"))
        assert socket.receive_json()["seq"] == 3


def test_a_stream_in_batches_sends_the_transcript_in_one_message_then_what_comes_after(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/stream") as socket:
        emit(client, engine, Text(text="On it."), DONE)
        assert [socket.receive_json()["seq"] for _ in range(2)] == [1, 2]

    with client.websocket_connect(f"/sessions/{session}/stream?batch=true") as socket:
        said = socket.receive_json()
        assert [(frame["seq"], frame["event"]["type"]) for frame in said] == [
            (1, "text"),
            (2, "turn.finished"),
        ]
        emit(client, engine, Text(text="Anything else?"))
        assert [frame["seq"] for frame in socket.receive_json()] == [3]


def test_a_stream_in_batches_says_at_once_when_there_is_nothing_to_send(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/stream?batch=true") as socket:
        assert socket.receive_json() == []
        emit(client, engine, Text(text="On it."), DONE)
        assert socket.receive_json()[0]["seq"] == 1

    with client.websocket_connect(f"/sessions/{session}/stream?batch=true&after=2") as socket:
        assert socket.receive_json() == []


@pytest.mark.parametrize("disk", [False, True])
def test_a_brief_stream_cuts_the_work_and_each_frame_of_it_is_read_whole(
    disk: bool, client: TestClient, engine: FakeEngine, tmp_path: Path
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    if disk:
        held = client.app.state.context.registry.get(session)  # type: ignore[attr-defined]
        held.keep(Journal(tmp_path / "journal"))
    long = "Ñ" * 5000
    said: list[Event] = [
        Text(text=long),
        ToolCall(call_id="1", tool="Write", input={"file_path": "a.md", "edits": [{"new": long}]}),
        ToolResult(call_id="1", output=long),
        ToolCall(call_id="2", tool="Bash", input={"command": "ls " * 90}),
    ]
    with client.websocket_connect(f"/sessions/{session}/stream?batch=true&brief=true") as socket:
        assert socket.receive_json() == []
        emit(client, engine, *said)
        frames: list[dict[str, Any]] = []
        while len(frames) < len(said):
            frames += socket.receive_json()
    text, call, result, short = frames
    # What is said to the person is never cut, nor what is short already.
    assert text["event"]["text"] == long and "cut" not in text
    assert short["event"] == said[3].model_dump() and "cut" not in short
    assert call["cut"] and call["event"]["input"]["file_path"] == "a.md"
    assert len(call["event"]["input"]["edits"][0]["new"]) < 400
    assert result["cut"] and len(result["event"]["output"]) < 400

    whole = [client.get(f"/sessions/{session}/frames/{seq}").json() for seq in (2, 3)]
    assert [frame["event"] for frame in whole] == [said[1].model_dump(), said[2].model_dump()]
    for seq in (0, 5):
        missing = client.get(f"/sessions/{session}/frames/{seq}")
        assert (missing.status_code, missing.json()["code"]) == (404, "frame_not_found")


def test_the_stream_ends_when_the_session_closes(client: TestClient) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/stream") as socket:
        client.delete(f"/sessions/{session}")
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1000


def test_the_stream_of_an_unknown_session_closes_with_its_reason(client: TestClient) -> None:
    socket = client.websocket_connect("/sessions/nobody/stream")
    with socket, pytest.raises(WebSocketDisconnect) as closed:
        socket.receive_json()
    assert (closed.value.code, closed.value.reason) == (4404, "session_not_found")
