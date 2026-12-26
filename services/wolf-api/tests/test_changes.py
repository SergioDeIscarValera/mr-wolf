from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine
from wolf_api.sessions import LiveSession
from wolf_contracts.engine import JobOrder, Prompt, Text, TurnFinished


def heard(listening: WebSocketTestSession, what: str) -> None:
    """Reads what the listener is told until it is told that."""
    while listening.receive_json() != {"changed": what}:
        pass


def test_a_listener_is_told_which_list_changed_when_it_does(
    client: TestClient, engine: FakeEngine
) -> None:
    with client.websocket_connect("/changes") as listening:
        session = client.post("/sessions", json={"project": "car"}).json()["id"]
        assert listening.receive_json() == {"changed": "sessions"}
        client.post("/projects", json={"name": "garage"})
        heard(listening, "projects")

        order: dict[str, Any] = {"name": "Morning", "prompt": "Check.", "schedule": "0 9 * * *"}
        engine.session.queue.put_nowait(JobOrder(request_id="j1", action="create", **order))
        heard(listening, "jobs")
        (job,) = client.get("/jobs").json()
        client.patch(f"/jobs/{job['id']}", json={"paused": True})
        heard(listening, "jobs")

        client.delete(f"/sessions/{session}")
        heard(listening, "sessions")
        client.delete("/projects/car")
        heard(listening, "projects")


async def test_a_session_tells_when_what_it_says_of_itself_changes_not_at_every_frame() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    told: list[tuple[str, bool]] = []
    session.changed = lambda: told.append((session.info.state, session.info.unread))
    await session.connect()
    frames = session.frames()

    await session.send(Prompt(text="Clean the car."))
    for word in ("On", "it", "now"):
        engine.session.queue.put_nowait(Text(text=word))
    engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
    assert [(await anext(frames)).seq for _ in range(5)] == [1, 2, 3, 4, 5]
    # Busy with something unread, then idle: the three texts between said nothing new.
    assert told == [("busy", True), ("idle", True)]

    # Somebody opens the stream and reads it all.
    with session.watched():
        session.read(5)
        session.tell()
        engine.session.queue.put_nowait(Text(text="One more thing."))
        assert (await anext(frames)).seq == 6
        # What is recorded with a stream open is on its way to somebody: not unread.
        assert told == [("busy", True), ("idle", True), ("idle", False), ("busy", False)]
