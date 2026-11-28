from pathlib import Path

from fastapi.testclient import TestClient


def names(client: TestClient) -> list[str]:
    return [project["name"] for project in client.get("/projects").json()]


def root(client: TestClient) -> Path:
    return client.app.state.context.settings.projects_root  # type: ignore[attr-defined, no-any-return]


def test_a_project_is_made_renamed_and_put_in_the_bin(client: TestClient) -> None:
    made = client.post("/projects", json={"name": "The Bonnie situation"})
    assert (made.status_code, made.json()) == (201, {"name": "The Bonnie situation"})
    assert names(client) == ["The Bonnie situation", "car", "house"]

    (root(client) / "car" / "keys.txt").write_text("in the ignition")
    renamed = client.patch("/projects/car", json={"name": "chevy-nova"})
    assert (renamed.status_code, renamed.json()) == (200, {"name": "chevy-nova"})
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


def test_a_project_with_an_open_session_stays_as_it_is(client: TestClient) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()
    for reply in (
        client.patch("/projects/car", json={"name": "van"}),
        client.delete("/projects/car"),
    ):
        assert (reply.status_code, reply.json()["code"]) == (409, "project_in_use")
    client.delete(f"/sessions/{session['id']}")
    assert client.delete("/projects/car").status_code == 204
