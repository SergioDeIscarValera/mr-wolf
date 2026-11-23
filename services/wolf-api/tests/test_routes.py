from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.persona import WOLFE
from wolf_contracts.engine import Prompt


def test_projects_are_the_visible_directories_under_the_root(client: TestClient) -> None:
    assert client.get("/projects").json() == [{"name": "car"}, {"name": "house"}]


def test_a_session_opens_in_its_project_as_wolfe_and_closes(
    client: TestClient, engine: FakeEngine
) -> None:
    opened = client.post("/sessions", json={"project": "car", "resume": "s1"})
    info = opened.json()
    assert (opened.status_code, info) == (
        201,
        {"id": info["id"], "project": "car", "state": "idle"},
    )
    spec = engine.opened[0][0]
    assert (spec.cwd.name, spec.resume, spec.instructions) == ("car", "s1", WOLFE)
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
    assert engine.session.received == [Prompt(text="Clean the car.")]
    assert client.get(f"/sessions/{session}").json()["state"] == "busy"

    again = client.post(f"/sessions/{session}/commands", json=prompt)
    assert (again.status_code, again.json()["code"]) == (409, "turn_running")
    unknown = client.post(f"/sessions/{session}/commands", json={"type": "dance"})
    assert (unknown.status_code, unknown.json()["code"]) == (422, "invalid_request")


def test_usage_is_a_new_reading_beside_the_limits(client: TestClient) -> None:
    assert client.get("/usage").json() == {
        "usage": {"type": "usage", "windows": {"five_hour": {"used": 0.3, "resets_at": None}}},
        "limits": {"five_hour": 0.8},
    }
