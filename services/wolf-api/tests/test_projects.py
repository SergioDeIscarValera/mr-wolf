from pathlib import Path

from fastapi.testclient import TestClient


def names(client: TestClient) -> list[str]:
    return [project["name"] for project in client.get("/projects").json()]


def root(client: TestClient) -> Path:
    return client.app.state.context.settings.projects_root  # type: ignore[attr-defined, no-any-return]


def test_a_project_is_made_renamed_and_put_in_the_bin(client: TestClient) -> None:
    made = client.post("/projects", json={"name": "The Bonnie situation"})
    assert (made.status_code, made.json()) == (
        201,
        {"name": "The Bonnie situation", "archived": False},
    )
    assert names(client) == ["The Bonnie situation", "car", "house"]

    (root(client) / "car" / "keys.txt").write_text("in the ignition")
    renamed = client.patch("/projects/car", json={"name": "chevy-nova"})
    assert (renamed.status_code, renamed.json()) == (200, {"name": "chevy-nova", "archived": False})
    assert (root(client) / "chevy-nova" / "keys.txt").read_text() == "in the ignition"

    assert client.delete("/projects/chevy-nova").status_code == 204
    assert names(client) == ["The Bonnie situation", "house"]
    # Out of sight, not gone: a click must never destroy work.
    (binned,) = (root(client) / ".trash").iterdir()
    assert binned.name.startswith("chevy-nova.")
    assert (binned / "keys.txt").read_text() == "in the ignition"


def test_a_name_that_is_taken_unknown_or_unsafe_changes_nothing(client: TestClient) -> None:
    before = names(client)
    refused = (
        (client.post("/projects", json={"name": "car"}), 409, "project_exists"),
        (client.post("/projects", json={"name": ".hidden"}), 422, "invalid_request"),
        (client.patch("/projects/car", json={"name": "house"}), 409, "project_exists"),
        (client.patch("/projects/nowhere", json={"name": "x"}), 404, "project_not_found"),
        (client.delete("/projects/nowhere"), 404, "project_not_found"),
        (client.delete("/projects/.hidden"), 404, "project_not_found"),
        (client.post("/projects", json={"name": "../escape"}), 422, "invalid_request"),
        (client.post("/projects", json={"name": "a/b"}), 422, "invalid_request"),
        (client.patch("/projects/car", json={"name": ".."}), 422, "invalid_request"),
    )
    for reply, status, code in refused:
        assert (reply.status_code, reply.json()["code"]) == (status, code)
    assert names(client) == before
    assert not (root(client).parent / "escape").exists()


def jobs(client: TestClient) -> list[tuple[str, str]]:
    return [(job["name"], job["project"]) for job in client.get("/jobs").json()]


def test_a_project_with_an_open_session_keeps_its_name(client: TestClient) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()
    renamed = client.patch("/projects/car", json={"name": "van"})
    assert (renamed.status_code, renamed.json()["code"]) == (409, "project_in_use")
    client.delete(f"/sessions/{session['id']}")
    assert client.patch("/projects/car", json={"name": "van"}).status_code == 200


def test_the_jobs_of_a_project_follow_it_to_its_new_name(client: TestClient) -> None:
    held = client.app.state.context.jobs  # type: ignore[attr-defined]
    held.create("car", "Morning", "Check the oil.", "0 9 * * *")
    client.patch("/projects/car", json={"name": "van"})
    assert jobs(client) == [("Morning", "van")]


def test_binning_a_project_closes_its_sessions_and_deletes_its_jobs(client: TestClient) -> None:
    held = client.app.state.context.jobs  # type: ignore[attr-defined]
    held.create("car", "Morning", "Check the oil.", "0 9 * * *")
    held.create("house", "Evening", "Lock up.", "0 21 * * *")
    gone = client.post("/sessions", json={"project": "car"}).json()["id"]
    client.post(f"/sessions/{gone}/commands", json={"type": "prompt", "text": "Clean it."})
    kept = client.post("/sessions", json={"project": "house"}).json()["id"]

    assert client.delete("/projects/car").status_code == 204
    assert [session["id"] for session in client.get("/sessions").json()] == [kept]
    assert jobs(client) == [("Evening", "house")]
    assert names(client) == ["house"]
    (binned,) = (root(client) / ".trash").iterdir()
    assert binned.name.startswith("car.")
