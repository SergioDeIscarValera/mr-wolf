from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import cookie_of, hash_password
from wolf_api.settings import Settings

# Lines from the film, not secrets.
PASSWORD = "lots of cream, lots of sugar"  # noqa: S105
SECRET = "pretty please"  # noqa: S105
OPEN = {"login": False, "authenticated": True, "shared": False, "person": None}
SHUT = {"login": True, "authenticated": False, "shared": False, "person": None}


@pytest.fixture
def locked(engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "car").mkdir()
    settings = Settings(
        projects_root=tmp_path, password_hash=hash_password(PASSWORD), secret=SECRET
    )
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, settings)) as running:
        yield running


def test_a_deployment_with_no_password_is_open(client: TestClient) -> None:
    assert client.get("/access").json() == OPEN
    assert client.get("/projects").status_code == 200


def test_nothing_but_the_door_answers_before_the_login(locked: TestClient) -> None:
    assert locked.get("/health").status_code == 200
    assert locked.get("/access").json() == SHUT
    for refused in (
        locked.get("/projects"),
        locked.get("/sessions"),
        locked.get("/usage"),
        locked.get("/options"),
        locked.post("/sessions", json={"project": "car"}),
        locked.post("/sessions/a1/commands", json={"type": "cancel"}),
        locked.delete("/sessions/a1"),
    ):
        assert (refused.status_code, refused.json()["code"]) == (401, "unauthenticated")
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        locked.websocket_connect("/sessions/a1/stream"),
    ):
        pass
    assert closed.value.code == 4401


def test_the_password_opens_it_with_a_cookie_scripts_cannot_read(locked: TestClient) -> None:
    wrong = locked.post("/login", json={"password": "please"})
    assert (wrong.status_code, wrong.json()["code"]) == (401, "wrong_password")
    assert not locked.cookies

    opened = locked.post("/login", json={"password": PASSWORD})
    access = opened.json()
    assert (access["authenticated"], access["person"]["id"]) == (True, "admin")
    cookie = opened.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "max-age=2592000" in cookie
    assert locked.get("/projects").json() == [
        {"name": "car", "archived": False, "owner": "admin", "members": []}
    ]
    with locked.websocket_connect("/sessions/nope/stream") as stream:
        assert stream.receive()["code"] == 4404

    assert locked.post("/logout").status_code == 204
    assert locked.get("/projects").status_code == 401


def test_a_login_to_the_deployment_beside_it_closes_none(
    locked: TestClient, engine: FakeEngine, tmp_path: Path
) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path), "WOLF_NAME": "trial"}
    env |= {"WOLF_PASSWORD_HASH": hash_password(PASSWORD), "WOLF_SECRET": "another"}
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, Settings.from_env(env))) as trial:
        # One browser for both, on one machine: it tells their cookies apart by name alone.
        for opened in (locked, trial, locked):
            opened.cookies.update(locked.cookies)
            assert opened.post("/login", json={"password": PASSWORD}).status_code == 200
            locked.cookies.update(opened.cookies)
        trial.cookies.update(locked.cookies)
        assert locked.get("/projects").status_code == trial.get("/projects").status_code == 200


def test_a_forged_cookie_opens_nothing(locked: TestClient) -> None:
    locked.cookies.set(cookie_of("wolf"), "99999999999.deadbeef")
    assert locked.get("/projects").status_code == 401


def test_five_wrong_passwords_refuse_even_the_right_one(locked: TestClient) -> None:
    for _ in range(5):
        assert locked.post("/login", json={"password": "please"}).status_code == 401
    refused = locked.post("/login", json={"password": PASSWORD})
    assert (refused.status_code, refused.json()["code"]) == (429, "too_many_attempts")


def test_a_password_without_a_secret_does_not_start(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="go together"):
        Settings(projects_root=tmp_path, password_hash=hash_password(PASSWORD))
