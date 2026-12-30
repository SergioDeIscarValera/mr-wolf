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
