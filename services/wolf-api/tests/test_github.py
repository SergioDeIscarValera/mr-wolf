"""Whose the commits and the pushes of each turn are."""

import asyncio
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from wolf_agent.coauthor import git_env
from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import hash_password
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.github import GitHub
from wolf_api.sessions import LiveSession
from wolf_api.settings import Settings
from wolf_contracts.api import Joining
from wolf_contracts.engine import ADMIN, Prompt, PromptTaken, TurnFinished

# A line from the film, not a secret.
PASSWORD = "royale with cheese"  # noqa: S105
GIT = shutil.which("git") or "git"
# The GitHub CLI as far as it is used: it gives a code, waits for it to be typed and keeps a login.
CLI = """#!/bin/sh
case "$1 $2" in
"auth login")
    [ -z "$GH_TOKEN" ] || { echo "GH_TOKEN is being used" >&2; exit 1; }
    [ ! -e "$DESK/down" ] || { echo "no route to host" >&2; exit 1; }
    echo "! First copy your one-time code: ABCD-1234" >&2
    while [ ! -e "$DESK/typed" ]; do sleep 0.01; done
    grep -q yes "$DESK/typed" && echo a-login > "$GH_CONFIG_DIR/hosts.yml" ;;
"api user") echo '{"login": "mia-w", "id": 42, "name": null}' ;;
"auth git-credential")
    [ "$3" != get ] || printf 'username=x\\npassword=%s\\n' "$(cat "$GH_CONFIG_DIR/hosts.yml")" ;;
esac
"""
ASKED = "protocol=https\nhost=github.com\n\n"


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A machine with a login of its own, and where the code is typed."""
    desk = tmp_path / "desk"
    (desk / "bin").mkdir(parents=True)
    (desk / "bin" / "gh").write_text(CLI)
    (desk / "bin" / "gh").chmod(0o755)
    (desk / "machine").mkdir()
    (desk / "machine" / "hosts.yml").write_text("the-login-of-the-machine")
    config = "[user]\nname = Machine\nemail = machine@example.com\n"
    (desk / "gitconfig").write_text(config + '[credential]\nhelper = "!gh auth git-credential"\n')
    monkeypatch.setenv("PATH", f"{desk / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("DESK", str(desk))
    monkeypatch.setenv("GH_CONFIG_DIR", str(desk / "machine"))
    # A commit under way says its author to the hooks that run these tests, over any configuration.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(desk / "gitconfig"))
    monkeypatch.setenv("GH_TOKEN", "wins over every login")
    return desk


@pytest.fixture
def people() -> People:
    return People(connect())


@pytest.fixture
def github(desk: Path, people: People) -> GitHub:
    return GitHub(desk / "data", people, lambda: None)


def joined(people: People, name: str = "Mia") -> str:
    people._db.execute("UPDATE people SET email = 'wolf@example.com' WHERE id = ?", (ADMIN,))
    token = people.invite(f"{len(people.all())}@example.com").token
    return people.join(Joining(token=token, name=name, password=PASSWORD))


async def connected(github: GitHub, desk: Path, person: str, typed: str = "yes") -> None:
    assert (await github.connect(person)).code == "ABCD-1234"
    (desk / "typed").write_text(typed)
    await asyncio.wait_for(asyncio.wait([github._logins[person].ending]), 10)


def git(acting: Path, *args: str, said: str = "") -> subprocess.CompletedProcess[str]:
    env = os.environ | git_env(acting=acting) | {"GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(  # noqa: S603
        [GIT, *args], cwd="/", env=env, input=said, capture_output=True, text=True, check=False
    )


def handed(acting: Path) -> str:
    """The login git is given for GitHub, if any."""
    said = git(acting, "credential", "fill", said=ASKED).stdout
    return dict(line.split("=", 1) for line in said.splitlines()).get("password", "")


def author(acting: Path) -> str:
    return git(acting, "var", "GIT_AUTHOR_IDENT").stdout.rsplit(" ", 2)[0]


async def test_what_a_person_connected_is_who_git_acts_for(
    github: GitHub, desk: Path, people: People
) -> None:
    mia = joined(people)
    assert github.account(mia).state == "disconnected"
    await connected(github, desk, mia)
    assert github.account(mia).login == "mia-w"
    github.act("s1", mia)
    acting = github.of("s1")
    # GitHub knows the commit by the address: no name there is the login.
    assert author(acting) == "mia-w <42+mia-w@users.noreply.github.com>"
    assert handed(acting) == "a-login"
    # The key of the machine is not hers.
    git(acting, "init", "-q", str(desk / "car"))
    git(acting, "-C", str(desk / "car"), "remote", "add", "origin", "git@github.com:mia/car.git")
    url = git(acting, "-C", str(desk / "car"), "remote", "get-url", "origin").stdout.strip()
    assert url == "https://github.com/mia/car.git"


async def test_whoever_connected_nothing_commits_by_name_and_reaches_no_login(
    github: GitHub, people: People
) -> None:
    mia = joined(people, 'M"i\\a')
    github.act("s1", mia)
    # Never the address she comes in with.
    assert author(github.of("s1")) == f'M"i\\a <{mia}@mr-wolf.invalid>'
    asked = git(github.of("s1"), "credential", "fill", said=ASKED)
    assert asked.returncode != 0
    assert "password" not in asked.stdout
    assert "GitHub is not connected" in asked.stderr
    # Nor through the CLI, which looks in the keyring when it finds nothing.
    assert "not-connected" in (github.of("s1") / "gh" / "hosts.yml").read_text()


async def test_the_administrator_is_the_machine_until_they_connect_another(
    github: GitHub, desk: Path
) -> None:
    github.act("s1", ADMIN)
    acting = github.of("s1")
    assert author(acting) == "Machine <machine@example.com>"
    assert handed(acting) == "the-login-of-the-machine"
    await connected(github, desk, ADMIN)
    assert author(acting).startswith("mia-w ")
    assert handed(acting) == "a-login"
    await github.disconnect(ADMIN)
    assert author(acting) == "Machine <machine@example.com>"
    assert handed(acting) == "the-login-of-the-machine"


async def test_a_login_refused_or_given_up_leaves_the_one_before(
    github: GitHub, desk: Path, people: People
) -> None:
    mia = joined(people)
    await connected(github, desk, mia)
    (desk / "typed").unlink()
    await connected(github, desk, mia, typed="no")
    assert github.account(mia).state == "connected"
    (desk / "typed").unlink()
    await github.connect(mia)
    await github.close()
    assert github.account(mia).state == "connected"
    (desk / "down").touch()
    with pytest.raises(Exception, match="no route to host"):
        await github.connect(mia)
    await github.forget(mia)
    assert github.account(mia).state == "disconnected"


async def test_a_prompt_that_waits_changes_who_it_is_only_once_taken(
    github: GitHub, people: People, tmp_path: Path
) -> None:
    mia, jules = joined(people), joined(people, "Jules")
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=tmp_path), engine.open)
    session.github = github
    acting = github.of(session.id)
    await session.send(Prompt(text="Clean the car.", author=mia))
    assert engine.opened[-1][0].acting == acting
    await session.send(Prompt(text="And the garage.", author=jules))
    assert author(acting).startswith("Mia ")
    [waiting] = session._queued
    taken = asyncio.Event()
    session.hearing = lambda _session, entry: taken.set() if entry.type == "turn.finished" else None
    for event in (PromptTaken(prompt_id=waiting), TurnFinished(outcome="completed")):
        engine.session.queue.put_nowait(event)
    await asyncio.wait_for(taken.wait(), 5)
    assert author(acting).startswith("Jules ")


@pytest.fixture
def admin(desk: Path, engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "projects" / "car").mkdir(parents=True)
    settings = Settings(
        projects_root=tmp_path / "projects",
        data_dir=tmp_path / "data",
        password_hash=hash_password(PASSWORD),
        secret="pretty please",  # noqa: S106
    )
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, settings)) as running:
        running.post("/login", json={"password": PASSWORD})
        running.patch("/me", json={"name": "Winston", "email": "wolf@example.com"})
        yield running


@pytest.fixture
def mia(admin: TestClient) -> TestClient:
    hers = TestClient(admin.app)
    hers.portal = admin.portal
    token = admin.post("/people", json={"email": "mia@example.com"}).json()["token"]
    joining = {"token": token, "name": "Mia", "password": PASSWORD}
    assert hers.post("/join", json=joining).status_code == 200
    return hers


def wolf(client: TestClient) -> GitHub:
    app: Any = client.app
    github: GitHub = app.state.context.github
    return github


def until(done: Callable[[], bool]) -> None:
    limit = time.monotonic() + 10
    while not done():
        assert time.monotonic() < limit
        time.sleep(0.02)


def test_each_person_connects_their_own_from_the_web(
    admin: TestClient, mia: TestClient, desk: Path
) -> None:
    def state(who: TestClient) -> Any:
        return who.get("/me/github").json()["state"]

    begun = mia.post("/me/github")
    assert begun.status_code == 201
    assert begun.json()["code"] == "ABCD-1234"
    assert begun.json()["address"] == "https://github.com/login/device"
    assert (state(mia), state(admin)) == ("connecting", "disconnected")
    (desk / "typed").write_text("yes")
    until(lambda: state(mia) == "connected")
    assert state(admin) == "disconnected"
    assert mia.delete("/me/github").status_code == 204
    assert state(mia) == "disconnected"


def test_a_server_without_the_cli_says_so(mia: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/nowhere")
    assert mia.get("/me/github").json()["state"] == "unavailable"
    assert mia.post("/me/github").json()["code"] == "no_github_cli"


def test_a_terminal_is_of_whoever_opens_it_and_goes_with_its_session(
    admin: TestClient, mia: TestClient
) -> None:
    mine = admin.post("/sessions", json={"project": "car"}).json()["id"]
    admin.post("/projects/car/members", json={"email": "mia@example.com"})
    link = wolf(admin).of(f"{mine}-terminal")
    with mia.websocket_connect(f"/sessions/{mine}/terminal"):
        until(link.is_symlink)
        assert "Mia" in (link / "gitconfig").read_text()
    assert admin.delete(f"/sessions/{mine}").status_code < 300
    assert not link.is_symlink()
