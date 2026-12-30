import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings
from wolf_contracts.engine import UsageReported, Window
from wolf_voice import ability

LIMITS = {"five_hour": 0.8}
USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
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


@pytest.fixture(autouse=True)
def nothing_is_downloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ability, "FETCH", (sys.executable, "-c", "raise SystemExit(1)"))


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine(*[USAGE] * 20)


@pytest.fixture
def client(engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    for name in ("car", "house", ".hidden"):
        (tmp_path / name).mkdir()
    settings = Settings(projects_root=tmp_path, limits=LIMITS, model="haiku")
    guarded = GuardedEngine(engine, UsageGuard(limits=LIMITS))
    with TestClient(create_app(guarded, settings)) as running:
        yield running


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
