"""Whose the commits and the pushes of each turn are."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from wolf_agent.coauthor import git_env
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.github import GitHub
from wolf_contracts.api import Joining
from wolf_contracts.engine import ADMIN

# A line from the film, not a secret.
PASSWORD = "royale with cheese"  # noqa: S105
GIT = shutil.which("git") or "git"
# The GitHub CLI as far as it is used: it hands git the login it keeps.
CLI = """#!/bin/sh
case "$1 $2" in
"auth git-credential")
    [ "$3" != get ] || printf 'username=x\\npassword=%s\\n' "$(cat "$GH_CONFIG_DIR/hosts.yml")" ;;
esac
"""
ASKED = "protocol=https\nhost=github.com\n\n"


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A machine with a login of its own."""
    desk = tmp_path / "desk"
    (desk / "bin").mkdir(parents=True)
    (desk / "bin" / "gh").write_text(CLI)
    (desk / "bin" / "gh").chmod(0o755)
    (desk / "machine").mkdir()
    (desk / "machine" / "hosts.yml").write_text("the-login-of-the-machine")
    config = "[user]\nname = Machine\nemail = machine@example.com\n"
    (desk / "gitconfig").write_text(config + '[credential]\nhelper = "!gh auth git-credential"\n')
    monkeypatch.setenv("PATH", f"{desk / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_CONFIG_DIR", str(desk / "machine"))
    # A commit under way says its author to the hooks that run these tests, over any configuration.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(desk / "gitconfig"))
    return desk


@pytest.fixture
def people() -> People:
    return People(connect())


@pytest.fixture
def github(desk: Path, people: People) -> GitHub:
    return GitHub(desk / "data", people)


def joined(people: People, name: str = "Mia") -> str:
    people._db.execute("UPDATE people SET email = 'wolf@example.com' WHERE id = ?", (ADMIN,))
    token = people.invite(f"{len(people.all())}@example.com").token
    return people.join(Joining(token=token, name=name, password=PASSWORD))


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


def test_whoever_connected_nothing_commits_by_name_and_reaches_no_login(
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


def test_the_administrator_is_the_machine(github: GitHub) -> None:
    github.act("s1", ADMIN)
    acting = github.of("s1")
    assert author(acting) == "Machine <machine@example.com>"
    assert handed(acting) == "the-login-of-the-machine"
