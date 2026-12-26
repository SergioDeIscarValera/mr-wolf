import asyncio
import json
import os
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import terminal
from wolf_api.app import create_app
from wolf_api.console import ENDED, NO_TERMINAL
from wolf_api.settings import Settings
from wolf_api.terminal import Shell, Terminals, Viewer
from wolf_contracts.engine import UsageReported, Window

# A shell with no profile and a prompt of its own, the same on every machine.
SHELL = ("bash", "--norc", "--noprofile", "-i")
ENV = {"PATH": os.environ["PATH"], "PS1": "ready$ ", "WOLF_SECRET": "signing-key", "HOME": "/"}
USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})


async def heard(viewer: Viewer, wanted: bytes, within: float = 3) -> bytes:
    """Everything the viewer is sent until `wanted` is among it."""
    said = b""
    async with asyncio.timeout(within):
        while wanted not in said:
            await viewer.ready.wait()
            said += viewer.take()
    return said


@pytest.fixture
async def shell(tmp_path: Path) -> AsyncIterator[Shell]:
    started = await Shell.start(SHELL, tmp_path, ENV)
    yield started
    await started.close()


async def test_the_shell_works_in_the_project_without_the_settings_of_the_deployment(
    shell: Shell, tmp_path: Path
) -> None:
    with shell.watched() as viewer:
        shell.write(b'echo "in $(pwd) key=${WOLF_SECRET:-none} term=$TERM"\n')
        said = await heard(viewer, b"term=xterm-256color")
    assert f"in {tmp_path} key=none".encode() in said


async def test_the_terminal_is_the_shells_own_so_sudo_can_ask_for_a_password(
    shell: Shell,
) -> None:
    with shell.watched() as viewer:
        # /dev/tty opens only for a process that has a terminal of its own.
        shell.write(b"(exec 3</dev/tty) && echo own-$((6*7))\n")
        assert b"own-42" in await heard(viewer, b"own-42")


async def test_a_command_is_left_at_the_prompt_and_runs_only_on_a_key_of_the_person(
    shell: Shell,
) -> None:
    with shell.watched() as viewer:
        await heard(viewer, b"ready$ ")
        shell.write(b"half typed")
        assert shell.leave_at_prompt("echo ran-$((6*7))")
        said = await heard(viewer, b"echo ran-$((6*7))")
        await asyncio.sleep(0.2)
        assert b"ran-42" not in said + viewer.take()
        shell.write(b"\r")
        said = await heard(viewer, b"ran-42")
        # What the person had half typed was cleared, not run with it.
        assert b"half typed" not in said


async def test_no_command_is_written_into_a_program_open_in_the_shell(shell: Shell) -> None:
    with shell.watched() as viewer:
        await heard(viewer, b"ready$ ")
        # Said by the program itself: it is open.
        shell.write(b"sh -c 'echo open-$((6*7)); cat'\n")
        await heard(viewer, b"open-42")
        assert not shell.leave_at_prompt("sudo apt install jq")
        # The end of its input: unlike a signal, it waits for whoever reads it.
        shell.write(b"\x04")
        await heard(viewer, b"ready$ ")
        assert shell.leave_at_prompt("sudo apt install jq")


async def test_the_size_of_the_viewer_is_the_size_of_the_terminal(shell: Shell) -> None:
    with shell.watched() as viewer:
        shell.resize(cols=132, rows=41)
        shell.write(b"stty size\n")
        assert b"41 132" in await heard(viewer, b"41 132")


async def test_a_viewer_who_comes_later_sees_what_was_said_and_learns_when_it_ends(
    shell: Shell,
) -> None:
    with shell.watched() as first:
        shell.write(b"echo before-$((6*7))\n")
        await heard(first, b"before-42")
    with shell.watched() as later:
        assert b"before-42" in later.take()
        shell.write(b"exit\n")
        async with asyncio.timeout(3):
            await shell.ended.wait()
        assert later.ended
    with shell.watched() as after:
        assert after.ended


async def test_a_viewer_that_falls_behind_holds_the_shell_until_it_catches_up(
    shell: Shell, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(terminal, "BACKLOG", 64 * 1024)
    with shell.watched() as slow:
        shell.write(b"head -c 2000000 /dev/zero | tr '\\0' x; echo; echo done-$((6*7))\n")
        await asyncio.sleep(0.3)
        # Held: nothing more is read while it waits, so what waits stays about that size.
        assert shell._paused
        assert len(slow.pending) < 64 * 1024 + terminal.READ
        said = await heard(slow, b"done-42", within=10)
    assert said.count(b"x") >= 2000000


async def test_closing_hangs_up_on_the_shell_and_what_it_runs(tmp_path: Path) -> None:
    terminals = Terminals(ENV, SHELL)
    shell = await terminals.open("s1", tmp_path)
    assert await terminals.open("s1", tmp_path) is shell
    with shell.watched() as viewer:
        shell.write(b"sleep 300 & echo job=$!\n")
        said = await heard(viewer, b"\njob=")
    job = int(said.split(b"job=")[-1].split()[0]) if b"job=" in said else 0
    await asyncio.sleep(0.1)
    started = time.monotonic()
    await terminals.close("s1")
    assert time.monotonic() - started < terminal.HANGUP_WITHIN + 1
    assert not shell.alive
    await asyncio.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(job, 0)
    # The next one asked for is a new shell.
    again = await terminals.open("s1", tmp_path)
    assert again is not shell
    await terminals.close_all()


def test_the_terminal_of_the_shell_leaves_out_the_settings_of_the_deployment() -> None:
    env = terminal.environment({"WOLF_PASSWORD_HASH": "x", "WOLF_SECRET": "y", "LANG": "C"})
    assert env == {"LANG": "C", "TERM": "xterm-256color", "COLORTERM": "truecolor"}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "car").mkdir()
    settings = Settings(projects_root=tmp_path, model="haiku")
    guarded = GuardedEngine(FakeEngine(*[USAGE] * 20), UsageGuard(limits={"five_hour": 0.8}))
    app = create_app(guarded, settings, terminals=Terminals(ENV, SHELL))
    with TestClient(app) as running:
        yield running


def received_until(socket: WebSocketTestSession, wanted: bytes) -> bytes:
    said = b""
    while wanted not in said:
        said += socket.receive_bytes()
    return said


def test_a_session_has_a_terminal_that_outlives_its_viewer_until_it_closes(
    client: TestClient,
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/terminal") as socket:
        socket.send_text(json.dumps({"type": "resize", "cols": 100, "rows": 30}))
        socket.send_bytes(b"echo first-$((6*7)) && stty size\n")
        received_until(socket, b"30 100")
    with client.websocket_connect(f"/sessions/{session}/terminal") as socket:
        said = b""
        # Once its prompt follows, the shell has no more to say: what comes next is the answer.
        while b"ready$ " not in said.partition(b"30 100")[2]:
            said += socket.receive_bytes()
        assert b"first-42" in said
        socket.send_text(json.dumps({"type": "command", "command": "ls"}))
        assert json.loads(socket.receive_text()) == {"type": "written", "written": True}
        # A command of two lines would run its first: it is not taken at all.
        socket.send_text(json.dumps({"type": "command", "command": "ls\nrm -rf ~"}))
        socket.send_bytes(b"\x05\x15exit\n")
        with pytest.raises(WebSocketDisconnect) as ended:
            while True:
                socket.receive_bytes()
        assert ended.value.code == ENDED
    assert client.delete(f"/sessions/{session}").status_code == 204
    opened = client.websocket_connect(f"/sessions/{session}/terminal")
    with pytest.raises(WebSocketDisconnect) as gone, opened as socket:
        socket.receive_bytes()
    assert gone.value.code == NO_TERMINAL


def test_a_deployment_can_give_its_sessions_no_terminal(tmp_path: Path) -> None:
    (tmp_path / "car").mkdir()
    settings = Settings(projects_root=tmp_path, model="haiku", terminal=False)
    guarded = GuardedEngine(FakeEngine(*[USAGE] * 20), UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, settings, terminals=Terminals(ENV, SHELL))) as client:
        assert client.get("/options").json()["terminal"] is False
        session = client.post("/sessions", json={"project": "car"}).json()["id"]
        opened = client.websocket_connect(f"/sessions/{session}/terminal")
        with pytest.raises(WebSocketDisconnect) as refused, opened as socket:
            socket.receive_bytes()
        assert (refused.value.code, refused.value.reason) == (NO_TERMINAL, "no_terminal")


def test_a_burst_of_output_goes_out_in_few_frames_and_a_key_at_once(client: TestClient) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    with client.websocket_connect(f"/sessions/{session}/terminal") as socket:
        received_until(socket, b"ready$ ")
        socket.send_bytes(b"head -c 4000000 /dev/zero | tr '\\0' x; echo; echo done-$((6*7))\n")
        frames, said = 0, b""
        # The answer and the prompt after it: the shell waits for a key again.
        while b"ready$ " not in said.partition(b"done-42")[2]:
            said = said[-64:] + socket.receive_bytes()
            frames += 1
        # Read by read, it would be a thousand frames of four kilobytes, each one a write to
        # the screen of the viewer.
        assert frames < 100, frames
        socket.send_bytes(b"z")
        assert socket.receive_bytes() == b"z"
