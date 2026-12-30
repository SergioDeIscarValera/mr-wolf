from unittest.mock import ANY

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import EngineError
from wolf_agent.fake import FakeEngine
from wolf_agent.persona import TERMINAL, WOLFE
from wolf_contracts.engine import Prompt, TaskFinished, TaskStarted, TurnFinished


def test_projects_are_the_visible_directories_under_the_root(client: TestClient) -> None:
    assert client.get("/projects").json() == [
        {"name": "car", "archived": False, "owner": "admin", "members": []},
        {"name": "house", "archived": False, "owner": "admin", "members": []},
    ]


def test_a_session_opens_in_its_project_as_wolfe_and_closes(
    client: TestClient, engine: FakeEngine
) -> None:
    opened = client.post("/sessions", json={"project": "car", "resume": "s1"})
    info = opened.json()
    assert (opened.status_code, info) == (
        201,
        {
            "id": info["id"],
            "project": "car",
            "state": "idle",
            "model": "haiku",
            "effort": "medium",
            "title": None,
            "active_at": info["active_at"],
            "browser": "",
            "job": None,
            "unread": False,
            "waiting": False,
            "background": False,
            "archived": False,
            "owner": "admin",
        },
    )
    spec = engine.opened[0][0]
    assert (spec.cwd.name, spec.resume, spec.instructions) == ("car", "s1", WOLFE + TERMINAL)
    assert (spec.model, spec.effort) == ("haiku", "medium")
    assert client.get("/sessions").json() == [info]
    assert client.get(f"/sessions/{info['id']}").json() == info

    assert client.delete(f"/sessions/{info['id']}").status_code == 204
    assert client.get("/sessions").json() == []
    assert client.get(f"/sessions/{info['id']}").json()["code"] == "session_not_found"


def test_a_session_only_opens_in_a_listed_project(client: TestClient) -> None:
    for project in ("garage", ".hidden", "../car", ""):
        refused = client.post("/sessions", json={"project": project})
        assert (refused.status_code, refused.json()["code"]) == (404, "project_not_found")
    assert client.post("/sessions", json={}).json() == {
        "code": "invalid_request",
        "message": "body.project: Field required",
    }


def test_a_command_reaches_the_session_and_a_second_prompt_waits_its_turn(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    prompt = {"type": "prompt", "text": "Clean the car."}
    assert client.post(f"/sessions/{session}/commands", json=prompt).status_code == 202
    assert engine.session.received == [
        Prompt(text="Clean the car.", author="admin").model_copy(update={"id": ANY})
    ]
    assert client.get(f"/sessions/{session}").json()["state"] == "busy"

    # Whatever it says, the session names a prompt that waits.
    again = prompt | {"id": "mine", "queued": False, "author": "somebody-else"}
    assert client.post(f"/sessions/{session}/commands", json=again).status_code == 202
    waiting = engine.session.received[-1]
    assert isinstance(waiting, Prompt) and waiting.queued and waiting.id != "mine"
    unknown = client.post(f"/sessions/{session}/commands", json={"type": "dance"})
    assert (unknown.status_code, unknown.json()["code"]) == (422, "invalid_request")


def test_usage_is_a_new_reading_beside_the_limits(client: TestClient) -> None:
    assert client.get("/usage").json() == {
        "usage": {"type": "usage", "windows": {"five_hour": {"used": 0.3, "resets_at": None}}},
        "limits": {"five_hour": 0.8},
        "ceilings": {"five_hour": 0.8},
    }


def test_a_session_runs_on_the_model_and_effort_it_asks_for(
    client: TestClient, engine: FakeEngine
) -> None:
    asked = {"project": "car", "model": "opus", "effort": "high"}
    info = client.post("/sessions", json=asked).json()
    spec = engine.opened[0][0]
    assert (spec.model, spec.effort) == (info["model"], info["effort"]) == ("opus", "high")
    refused = client.post("/sessions", json=asked | {"effort": "heroic"})
    assert (refused.status_code, refused.json()["code"]) == (422, "invalid_request")


def test_options_are_the_models_of_the_engine_and_the_defaults(client: TestClient) -> None:
    assert client.get("/options").json() == {
        "models": [
            {"id": "haiku", "name": "Haiku", "description": "", "efforts": ["low", "medium"]}
        ],
        "model": "haiku",
        "effort": "medium",
        # The other levels name models this engine does not offer.
        "levels": [{"name": "Low", "model": "haiku", "effort": "medium"}],
        "browsers": [],
        "browser": "",
        "watchable": False,
        "terminal": True,
        "voice": False,
        "speech": False,
        "calls": False,
    }


def test_a_failure_of_the_engine_leaves_as_a_problem_with_its_reason(
    client: TestClient, engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_args: object) -> None:
        raise EngineError("Not logged in.")

    monkeypatch.setattr(engine, "models", broken)
    monkeypatch.setattr(engine, "open", broken)
    for failed in (client.get("/options"), client.post("/sessions", json={"project": "car"})):
        assert (failed.status_code, failed.json()) == (
            502,
            {"code": "engine_failed", "message": "Not logged in."},
        )
    assert client.get("/sessions").json() == []


def test_an_unexpected_failure_is_a_problem_too(
    client: TestClient, engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken() -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(engine, "models", broken)
    failed = TestClient(client.app, raise_server_exceptions=False).get("/options")
    assert (failed.status_code, failed.json()["code"]) == (500, "internal_error")
    assert "secret" not in failed.text


def test_asking_for_the_usage_again_does_not_measure_again(
    client: TestClient, engine: FakeEngine
) -> None:
    left = len(engine.readings)
    first = client.get("/usage").json()
    assert first["usage"]["windows"]["five_hour"]["used"] == 0.3
    assert [client.get("/usage").json() for _ in range(5)] == [first] * 5
    assert len(engine.readings) == left - 1


def test_a_restart_waits_for_a_sub_agent_that_outlives_the_turn_of_its_session(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Clean the car."})
    says = engine.session.queue.put_nowait
    says(TaskStarted(task_id="a1", kind="agent", description="Clean the back seat."))
    says(TurnFinished(outcome="completed"))
    while (seen := client.get(f"/sessions/{session}").json())["state"] == "busy":
        pass
    assert seen["background"] is True
    assert client.get("/working").json() is True

    says(TaskFinished(task_id="a1", outcome="completed"))
    while client.get(f"/sessions/{session}").json()["background"]:
        pass
    assert client.get("/working").json() is False
