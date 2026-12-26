import os
import re
import signal
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from wolf_api import main
from wolf_api.auth import hash_password
from wolf_api.settings import SECRETS


@pytest.fixture(autouse=True)
def deployment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The one this runs in, if any, says nothing here.
    for name in [name for name in os.environ if name.startswith("WOLF_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("WOLF_PROJECTS_ROOT", str(tmp_path))


def test_the_secrets_stay_with_the_api_and_reach_no_process_it_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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


def test_a_request_that_never_ends_does_not_keep_the_service_from_closing_in_order() -> None:
    hurried = "from wolf_api import serve; serve.ENDS_WITHIN = 0; serve.main()"
    server = subprocess.Popen(  # noqa: S603 -- written here
        [sys.executable, "-c", hurried, "--port", "0"], stderr=subprocess.PIPE, text=True
    )
    with server:
        try:
            assert server.stderr
            port = next(int(at[1]) for line in server.stderr if (at := re.search(r":(\d+) ", line)))
            with socket.create_connection(("127.0.0.1", port), 10) as client:
                client.sendall(
                    b"POST /login HTTP/1.1\r\nHost: wolf\r\nContent-Type: application/json\r\n"
                    b"Content-Length: 9\r\nExpect: 100-continue\r\n\r\n"
                )
                # Said once the service waits for the body, which never comes.
                assert b"100 Continue" in client.recv(64)
                server.send_signal(signal.SIGTERM)
                _, said = server.communicate(timeout=10)
        finally:
            server.kill()
    assert "Application shutdown complete" in said
