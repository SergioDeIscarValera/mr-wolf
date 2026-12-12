import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_contracts.engine import Event, Text, TurnFinished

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
