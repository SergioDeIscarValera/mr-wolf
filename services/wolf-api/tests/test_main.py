import os
import subprocess
import sys
from pathlib import Path

import pytest

from wolf_api import main
from wolf_api.auth import hash_password
from wolf_api.settings import SECRETS


def test_the_secrets_stay_with_the_api_and_reach_no_process_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The deployment this runs in, if any, says nothing here.
    for name in [name for name in os.environ if name.startswith("WOLF_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("WOLF_PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("WOLF_PASSWORD_HASH", hash_password("open sesame"))
    monkeypatch.setenv("WOLF_SECRET", "a" * 64)

    app = main.app()

    assert app.state.context.settings.login  # type: ignore[attr-defined]
    assert not set(SECRETS) & set(os.environ)
    child = subprocess.run(
        [sys.executable, "-c", "import os; print(sorted(os.environ))"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert not any(name in child.stdout for name in SECRETS)
