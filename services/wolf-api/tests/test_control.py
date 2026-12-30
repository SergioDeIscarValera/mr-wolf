import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import hash_password
from wolf_api.console import ENDED
from wolf_api.settings import COAUTHOR, Settings
from wolf_api.terminal import Terminals
from wolf_contracts.engine import UsageReported, Window
from wolf_voice.model import HEARING

LIMITS = {"five_hour": 0.8, "seven_day": 0.5}
USAGE = UsageReported(windows={"five_hour": Window(used=0.3), "seven_day": Window(used=0.2)})
PASSWORD = "lots of cream, lots of sugar"  # noqa: S105
SHELL = ("bash", "--norc", "--noprofile", "-i")
type Deploy = Callable[..., TestClient]


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine(*[USAGE] * 20)


@pytest.fixture
def deploy(engine: FakeEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Deploy]:
    """The same deployment each time it is called: started again, on another environment if so."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    (tmp_path / "projects" / "car").mkdir(parents=True)
    running: list[TestClient] = []

    def start(**environment: Any) -> TestClient:
        while running:
            running.pop().__exit__(None, None, None)
        given = {"limits": LIMITS, "model": "haiku", "browsers": {"server": "x", "laptop": "y"}}
        settings = Settings(
            projects_root=tmp_path / "projects", data_dir=tmp_path / "data", **given | environment
        )
        guard = UsageGuard(limits=settings.limits, head_starts=settings.head_starts)
        terminals = Terminals({"PATH": os.environ["PATH"], "HOME": "/"}, SHELL)
        client = TestClient(create_app(GuardedEngine(engine, guard), settings, terminals=terminals))
        running.append(client.__enter__())
        return client

    yield start
    for client in running:
        client.__exit__(None, None, None)


def told(client: TestClient, **change: Any) -> dict[str, Any]:
    answer = client.patch("/settings", json=change)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def opened(client: TestClient) -> str:
    return str(client.post("/sessions", json={"project": "car"}).json()["id"])


def test_only_the_administrator_reads_or_changes_the_settings(deploy: Deploy) -> None:
    admin = deploy(password_hash=hash_password(PASSWORD), secret="pretty please")  # noqa: S106
    nobody = TestClient(admin.app)
    nobody.portal = admin.portal
    admin.post("/login", json={"password": PASSWORD})
    admin.patch("/me", json={"name": "Winston", "email": "wolf@example.com"})
    token = admin.post("/people", json={"email": "mia@example.com"}).json()["token"]
    mia = TestClient(admin.app)
    mia.portal = admin.portal
    mia.post("/join", json={"token": token, "name": "Mia", "password": PASSWORD})
    for ask in ("get", "patch", "delete"):
        given = {"json": {"terminal": False}} if ask == "patch" else {}
        assert getattr(nobody, ask)("/settings", **given).status_code == 401
        assert getattr(mia, ask)("/settings", **given).status_code == 403
    assert admin.get("/settings").json()["terminal"] is True


def test_a_limit_holds_from_the_next_prompt_and_the_rest_stays(deploy: Deploy) -> None:
    client = deploy()
    limits = told(client, limits={"five_hour": {"limit": 0.25}})["limits"]
    assert limits["seven_day"] == {"limit": 0.5, "head_start": pytest.approx(1 / 7)}
    assert client.get("/usage").json()["ceilings"] == {"five_hour": 0.25, "seven_day": 0.5}
    session = opened(client)
    client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Clean it."})
    with client.websocket_connect(f"/sessions/{session}/stream") as stream:
        while (event := stream.receive_json()["event"])["type"] != "turn.finished":
            pass
    assert event["outcome"] == "refused"
    assert "its limit is 25%" in event["detail"]


def test_how_a_window_is_earned_is_set_and_unset(deploy: Deploy) -> None:
    client = deploy()
    guard = client.app.state.context.engine.guard  # type: ignore[attr-defined]
    told(client, limits={"five_hour": {"limit": 0.8, "head_start": 0.2}, "seven_day": {"limit": 1}})
    guard.last = UsageReported(
        windows={
            "five_hour": Window(used=0, resets_at=int(time.time()) + 5 * 3600),
            "seven_day": Window(used=0, resets_at=int(time.time()) + 7 * 86400),
        }
    )
    assert guard.allowed("five_hour") == pytest.approx(0.8 * 0.2, abs=1e-2)
    assert guard.allowed("seven_day") == 1


def test_what_is_set_outlives_the_service_until_it_is_undone(deploy: Deploy) -> None:
    before = deploy().get("/settings").json()
    client = deploy()
    set_here = told(client, model="opus", idle_seconds=600, limits={"seven_day": {"limit": 0.9}})
    assert set_here["changed"]
    again = deploy()
    assert again.get("/settings").json() == set_here
    assert again.app.state.context.engine.guard.limits["seven_day"] == 0.9  # type: ignore[attr-defined]
    assert again.delete("/settings").json() == before
    assert deploy().get("/settings").json() == before


def test_what_the_environment_no_longer_has_is_left_out(deploy: Deploy, tmp_path: Path) -> None:
    told(deploy(), browser="laptop", limits={"seven_day": {"limit": 0.9}})
    client = deploy(browsers={"server": "x"}, limits={"five_hour": 0.8})
    settings = client.get("/settings").json()
    assert (settings["browser"], list(settings["limits"])) == ("server", ["five_hour"])
    (tmp_path / "data" / "settings.json").write_text("{half")
    assert deploy().get("/settings").json()["changed"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"limits": {"fortnight": {"limit": 0.5}}},
        {"limits": {"five_hour": {"limit": 1.5}}},
        {"browser": "tablet"},
        {"permissions": "never"},
        {"idle_seconds": 0},
    ],
)
def test_a_setting_that_makes_no_sense_is_refused_and_changes_nothing(
    deploy: Deploy, change: dict[str, Any]
) -> None:
    client = deploy()
    before = client.get("/settings").json()
    assert client.patch("/settings", json=change).status_code == 422
    assert client.get("/settings").json() == before


def test_a_new_session_gets_the_defaults_and_an_open_one_keeps_what_it_runs_on(
    deploy: Deploy,
) -> None:
    client = deploy()
    session = opened(client)
    told(client, model="opus", effort="high", browser="laptop")
    options = client.get("/options").json()
    assert (options["model"], options["effort"], options["browser"]) == ("opus", "high", "laptop")
    [kept, new] = [client.get(f"/sessions/{one}").json() for one in (session, opened(client))]
    assert (kept["model"], kept["browser"]) == ("haiku", "server")
    assert (new["model"], new["browser"]) == ("opus", "laptop")
    assert told(client, model="")["model"] == ""
    assert client.get("/options").json()["model"] is None


def test_what_stands_behind_a_level_is_set_and_the_others_stay(deploy: Deploy) -> None:
    client = deploy()
    levels = told(client, levels=[{"name": "High", "model": "haiku", "effort": "low"}])["levels"]
    assert [(one["name"], one["model"], one["effort"]) for one in levels] == [
        ("Low", "haiku", "medium"),
        ("Medium", "sonnet", "high"),
        ("High", "haiku", "low"),
    ]
    # The engine offers no other model: a level that names one is not there to be picked.
    assert [one["name"] for one in client.get("/options").json()["levels"]] == ["Low", "High"]
    assert deploy().get("/settings").json()["levels"] == levels


def test_what_every_session_has_alike_reaches_those_already_open(
    deploy: Deploy, engine: FakeEngine
) -> None:
    client = deploy()
    session = opened(client)
    first = engine.opened[-1][0]
    assert (first.permissions, first.coauthor, first.terminal) == ("auto", COAUTHOR, True)
    told(client, permissions="ask", coauthor=False, terminal=False)
    client.post(f"/sessions/{session}/wake")
    then = engine.opened[-1][0]
    assert (then.permissions, then.coauthor, then.terminal) == ("ask", None, False)
    assert (then.model, then.browser) == (first.model, first.browser)


def test_with_the_terminals_turned_off_the_open_ones_end(deploy: Deploy) -> None:
    client = deploy()
    session = opened(client)
    with client.websocket_connect(f"/sessions/{session}/terminal") as shell:
        shell.receive_bytes()
        told(client, terminal=False)
        with pytest.raises(WebSocketDisconnect) as ended:
            while True:
                shell.receive_bytes()
    assert ended.value.code == ENDED
    assert client.get("/options").json()["terminal"] is False
    told(client, terminal=True)
    assert client.get("/options").json()["terminal"] is True


def test_it_hears_as_soon_as_it_is_told_to_and_the_model_is_there(deploy: Deploy) -> None:
    client = deploy()
    assert client.get("/settings").json()["hears"]["state"] == "absent"
    with client.websocket_connect("/changes") as changes:
        assert told(client, hears=True)["hears"]["state"] == "fetching"
        # That it was set, and that the fetch, which has nowhere to go here, ended.
        assert [changes.receive_json()["changed"] for _ in range(2)] == ["settings"] * 2
    assert client.get("/settings").json()["hears"]["state"] == "failed"
    assert client.get("/options").json()["voice"] is False
    HEARING.folder().mkdir(parents=True)
    for name in HEARING.files:
        (HEARING.folder() / name).touch()
    assert told(client, hears=True)["hears"]["state"] == "ready"
    options = client.get("/options").json()
    assert (options["voice"], options["speech"]) == (True, False)
    told(client, hears=False)
    assert client.get("/options").json()["voice"] is False
