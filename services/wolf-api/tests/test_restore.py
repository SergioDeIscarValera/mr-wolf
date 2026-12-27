import json
import time
from pathlib import Path
from unittest.mock import ANY

import pytest
from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import aftermath, sessions
from wolf_api.app import create_app
from wolf_api.sessions import INTERRUPTED, TASK_INTERRUPTED
from wolf_api.settings import Settings
from wolf_contracts.engine import (
    Prompt,
    SessionStarted,
    TaskFinished,
    TaskStarted,
    Text,
    TurnFinished,
    UsageReported,
    Window,
)

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
PROMPT = {"type": "prompt", "text": "Clean the car."}


def process(root: Path) -> tuple[TestClient, FakeEngine]:
    """One life of the API over the same projects and the same data."""
    (root / "projects" / "car").mkdir(parents=True, exist_ok=True)
    settings = Settings(projects_root=root / "projects", data_dir=root / "data", model="haiku")
    engine = FakeEngine(*[USAGE] * 20)
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    return TestClient(create_app(guarded, settings)), engine


def frames(client: TestClient, session_id: str, count: int) -> list[dict[str, object]]:
    with client.websocket_connect(f"/sessions/{session_id}/stream") as stream:
        return [stream.receive_json()["event"] for _ in range(count)]


def test_a_session_comes_back_with_its_transcript_and_resumes_its_engine(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car", "effort": "low"}).json()
        first.post(f"/sessions/{opened['id']}/commands", json=PROMPT)
        for event in (
            SessionStarted(session_id="engine-1", engine="fake", model="haiku"),
            Text(text="It's handled."),
            TurnFinished(outcome="completed"),
        ):
            engine.session.queue.put_nowait(event)
        assert len(frames(first, opened["id"], 4)) == 4

    second, engine = process(tmp_path)
    with second:
        (back,) = second.get("/sessions").json()
        # The same session, now named by its first prompt and dated by its last frame.
        assert back == opened | {"title": "Clean the car.", "active_at": back["active_at"]}
        assert back["active_at"] >= opened["active_at"]
        assert engine.opened == []
        kinds = [event["type"] for event in frames(second, opened["id"], 4)]
        assert kinds == ["prompt", "session.started", "text", "turn.finished"]

        second.post(f"/sessions/{opened['id']}/commands", json=PROMPT)
        spec = engine.opened[0][0]
        assert (spec.resume, spec.model, spec.effort) == ("engine-1", "haiku", "low")
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        assert frames(second, opened["id"], 6)[4:] == [
            PROMPT
            | {
                "media": [],
                "sender": "",
                "job": False,
                "restart": False,
                "id": ANY,
                "queued": False,
                "author": "admin",
            },
            {"type": "turn.finished", "outcome": "completed", "detail": None, "dropped": []},
        ]


def test_a_turn_the_restart_cut_is_ended_in_the_transcript(tmp_path: Path) -> None:
    first, _ = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()
        first.post(f"/sessions/{opened['id']}/commands", json=PROMPT)

    second, _ = process(tmp_path)
    with second:
        assert second.get(f"/sessions/{opened['id']}").json()["state"] == "idle"
        assert frames(second, opened["id"], 2)[1] == {
            "type": "turn.finished",
            "outcome": "failed",
            "detail": INTERRUPTED,
            "dropped": [],
        }
    third, _ = process(tmp_path)
    # Ended once: another restart adds nothing.
    with third, third.websocket_connect(f"/sessions/{opened['id']}/stream?after=2") as stream:
        third.delete(f"/sessions/{opened['id']}")
        assert stream.receive()["type"] == "websocket.close"


def test_a_closed_session_leaves_nothing_on_disk(tmp_path: Path) -> None:
    first, _ = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()
        kept = tmp_path / "data" / "sessions" / opened["id"]
        assert (kept / "meta.json").is_file() and oct(kept.stat().st_mode)[-3:] == "700"
        assert first.delete(f"/sessions/{opened['id']}").status_code == 204
        assert not kept.exists()
    second, _ = process(tmp_path)
    with second:
        assert second.get("/sessions").json() == []


def test_a_cut_line_and_a_vanished_project_do_not_stop_the_rest(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        (tmp_path / "projects" / "house").mkdir()
        car = first.post("/sessions", json={"project": "car"}).json()
        house = first.post("/sessions", json={"project": "house"}).json()
        first.post(f"/sessions/{car['id']}/commands", json=PROMPT)
    (tmp_path / "projects" / "house").rmdir()
    with (tmp_path / "data" / "sessions" / car["id"] / "frames.jsonl").open("a") as file:
        file.write('{"seq": 3, "event": {"type": "te')

    second, _ = process(tmp_path)
    with second:
        assert [session["id"] for session in second.get("/sessions").json()] == [car["id"]]
        assert (tmp_path / "data" / "sessions" / house["id"]).is_dir()
        assert len(frames(second, car["id"], 2)) == 2
    # The broken line is gone: what the second life wrote sits on a line of its own.
    kept = (tmp_path / "data" / "sessions" / car["id"] / "frames.jsonl").read_text().splitlines()
    assert [json.loads(line)["seq"] for line in kept] == [1, 2]
    assert engine.opened


def test_a_line_separator_in_a_text_does_not_cut_the_transcript(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()["id"]
        first.post(f"/sessions/{opened}/commands", json=PROMPT)
        # Written as they are in JSON, and a line break to `str.splitlines`.
        for event in (Text(text="One\u2028two\x85three."), TurnFinished(outcome="completed")):
            engine.session.queue.put_nowait(event)
        said = frames(first, opened, 3)

    second, _ = process(tmp_path)
    with second:
        assert frames(second, opened, 3) == said


def test_a_changed_session_comes_back_on_what_it_was_changed_to(tmp_path: Path) -> None:
    first, _ = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car", "effort": "low"}).json()
        changed = first.patch(f"/sessions/{opened['id']}", json={"model": "opus", "effort": "high"})
        assert changed.json() == opened | {"model": "opus", "effort": "high"}
        kept = changed.json() | {"active_at": 0}
        assert first.patch("/sessions/nope", json={}).json()["code"] == "session_not_found"
    second, _ = process(tmp_path)
    with second:
        assert [session | {"active_at": 0} for session in second.get("/sessions").json()] == [kept]


def test_a_named_session_comes_back_under_its_name(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()
        first.post(f"/sessions/{opened['id']}/commands", json=PROMPT)
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        assert len(frames(first, opened["id"], 2)) == 2
        first.patch(f"/sessions/{opened['id']}", json={"title": "The Bonnie situation"})
    second, _ = process(tmp_path)
    with second:
        (back,) = second.get("/sessions").json()
        assert back["title"] == "The Bonnie situation"


def test_what_a_person_had_read_is_still_read_after_a_restart(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()["id"]
        first.post(f"/sessions/{opened}/commands", json=PROMPT)
        engine.session.queue.put_nowait(Text(text="It's handled."))
        frames(first, opened, 2)
        assert first.get(f"/sessions/{opened}").json()["unread"] is False
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))

    second, _ = process(tmp_path)
    with second:
        # The end of the turn came with nobody looking.
        assert second.get(f"/sessions/{opened}").json()["unread"] is True
        frames(second, opened, 3)
        assert second.get(f"/sessions/{opened}").json()["unread"] is False

    third, _ = process(tmp_path)
    with third:
        assert third.get(f"/sessions/{opened}").json()["unread"] is False


def test_what_was_archived_comes_back_archived(tmp_path: Path) -> None:
    first, _ = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()["id"]
        first.patch(f"/sessions/{opened}", json={"archived": True})
        first.patch("/projects/car", json={"archived": True})
    second, _ = process(tmp_path)
    with second:
        assert second.get(f"/sessions/{opened}").json()["archived"] is True
        assert second.get("/projects").json() == [
            {"name": "car", "archived": True, "owner": "admin", "members": []}
        ]


def test_a_transcript_is_kept_on_disk_and_never_in_memory(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = first.post("/sessions", json={"project": "car"}).json()["id"]
        held = first.app.state.context.registry.get(opened)  # type: ignore[attr-defined]
        first.post(f"/sessions/{opened}/commands", json=PROMPT)
        for event in (
            SessionStarted(session_id="engine-1", engine="fake", model="haiku"),
            Text(text="It's handled."),
            TurnFinished(outcome="completed"),
        ):
            engine.session.queue.put_nowait(event)
        said = frames(first, opened, 4)
        assert held._lines == []
        first.patch(f"/sessions/{opened}", json={"archived": True})
        assert frames(first, opened, 4) == said
        assert held._lines == []

    second, engine = process(tmp_path)
    with second:
        held = second.app.state.context.registry.get(opened)  # type: ignore[attr-defined]
        assert held._lines == []
        assert second.get(f"/sessions/{opened}").json()["unread"] is False
        second.post(f"/sessions/{opened}/commands", json=PROMPT)
        assert engine.opened[-1][0].resume == "engine-1"
        engine.session.queue.put_nowait(Text(text="Again."))
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        for _ in range(500):
            if second.get(f"/sessions/{opened}").json()["state"] == "idle":
                break
            time.sleep(0.01)
        assert held._lines == []
        assert [event["type"] for event in frames(second, opened, 7)] == [
            "prompt",
            "session.started",
            "text",
            "turn.finished",
            "prompt",
            "text",
            "turn.finished",
        ]


AGENT = TaskStarted(task_id="t1", kind="agent", description="Compose the violin part")
LEFT = (
    SessionStarted(session_id="engine-1", engine="fake", model="haiku"),
    AGENT,
    TurnFinished(outcome="completed"),
)


def left_working(client: TestClient, engine: FakeEngine) -> str:
    """A session whose turn is over and whose sub-agent goes on."""
    opened = str(client.post("/sessions", json={"project": "car"}).json()["id"])
    client.post(f"/sessions/{opened}/commands", json=PROMPT)
    for event in LEFT:
        engine.session.queue.put_nowait(event)
    frames(client, opened, 4)
    return opened


def nobody_told(client: TestClient, engine: FakeEngine) -> bool:
    """Whether there is no session to tell of the restart that began this life."""
    assert client.portal is not None
    client.portal.call(aftermath.tell, client.app.state.context)  # type: ignore[attr-defined]
    return engine.opened == []


def test_a_session_whose_sub_agent_a_restart_cut_is_told_with_nobody_asking(tmp_path: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = left_working(first, engine)

    second, engine = process(tmp_path)
    with second:
        cut, told = frames(second, opened, 6)[4:]
        assert cut == {
            "type": "task.finished",
            "task_id": "t1",
            "outcome": "stopped",
            "summary": TASK_INTERRUPTED,
        }
        assert (told["restart"], told["text"]) == (True, "- Compose the violin part")
        assert second.get(f"/sessions/{opened}").json()["state"] == "busy"
        assert engine.opened[0][0].resume == "engine-1"
        (heard,) = engine.session.received
        assert isinstance(heard, Prompt)
        assert "restarted" in heard.text and heard.text.endswith("- Compose the violin part")


@pytest.mark.parametrize("ended", ["by itself", "by a person"])
def test_work_that_ended_before_the_restart_is_not_told_as_lost(tmp_path: Path, ended: str) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = left_working(first, engine)
        if ended == "by itself":
            engine.session.queue.put_nowait(TaskFinished(task_id="t1", outcome="completed"))
        else:
            first.patch(f"/sessions/{opened}", json={"model": "opus"})
        assert frames(first, opened, 5)[4]["type"] == "task.finished"

    second, engine = process(tmp_path)
    with second:
        assert nobody_told(second, engine)


@pytest.mark.parametrize("away", ["the session", "its project"])
def test_what_is_archived_is_not_told_of_the_restart(tmp_path: Path, away: str) -> None:
    first, engine = process(tmp_path)
    with first:
        opened = left_working(first, engine)
        path = f"/sessions/{opened}" if away == "the session" else "/projects/car"
        assert first.patch(path, json={"archived": True}).status_code == 200

    second, engine = process(tmp_path)
    with second:
        assert nobody_told(second, engine)
        assert frames(second, opened, 5)[4]["type"] == "task.finished"


@pytest.mark.parametrize("again", [3600, 0])
def test_a_session_is_told_of_another_restart_only_after_a_while(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, again: int
) -> None:
    monkeypatch.setattr(sessions, "TOLD_AGAIN", again)
    first, engine = process(tmp_path)
    with first:
        opened = left_working(first, engine)
    second, engine = process(tmp_path)
    with second:
        frames(second, opened, 6)
        for event in LEFT:
            engine.session.queue.put_nowait(event)
        frames(second, opened, 9)

    third, engine = process(tmp_path)
    with third:
        assert frames(third, opened, 10)[9]["summary"] == TASK_INTERRUPTED
        if again:
            assert nobody_told(third, engine)
        else:
            assert frames(third, opened, 11)[10]["restart"] is True
