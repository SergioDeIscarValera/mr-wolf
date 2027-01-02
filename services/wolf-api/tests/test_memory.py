import os
import platform
import signal
import subprocess
import sys
import threading
import weakref
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine
from wolf_api import app, memory
from wolf_api.app import let_go
from wolf_api.registry import MemoryRegistry
from wolf_api.sessions import LiveSession
from wolf_contracts.engine import Prompt


def group(tmp_path: Path, limit: str, anon: int) -> Path:
    (tmp_path / "memory.max").write_text(f"{limit}\n")
    (tmp_path / "memory.stat").write_text(f"anon {anon}\nfile 900\n")
    return tmp_path


def test_what_is_taken_is_what_cannot_be_given_back_against_the_limit(tmp_path: Path) -> None:
    assert memory.taken(group(tmp_path, "1000", 250)) == 0.25


def test_nothing_is_taken_where_there_is_no_limit_to_read(tmp_path: Path) -> None:
    assert memory.taken(group(tmp_path, "max", 250)) == 0
    assert memory.taken(tmp_path / "no-such-group") == 0


def test_the_group_of_this_process_is_one_of_the_machine() -> None:
    assert memory.own().is_relative_to(memory.GROUPS)


async def test_short_of_memory_every_idle_engine_goes_before_its_time() -> None:
    engine, registry = FakeEngine(), MemoryRegistry()
    idle = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    working = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    for session in (idle, working):
        await session.connect()
        registry.add(session)
    await working.send(Prompt(text="Clean the car."))

    await let_go(registry, after=900, taken=0.5)
    # It still held its engine: there was one to let go of.
    assert await idle.rest(after=0)

    await idle.connect()
    await let_go(registry, after=900, taken=0.85)
    assert not await idle.rest(after=0)
    assert working.state == "busy"
    for session in registry.all():
        await session.close()


# The service as it starts, then threads that read a lot at once, as streams do. It prints the
# megabytes it holds before them, and after giving back.
WORK = """
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from wolf_api import main, memory

def held():
    return int(re.search(r"VmRSS:\\s+(\\d+)", Path("/proc/self/status").read_text())[1]) // 1024

def read(_):
    together.wait()
    for _ in range(5):
        lines = [b"x" * (600 + n % 3000) for n in range(8000)]
        together.wait()
    return len(b"".join(lines))

main.app()
before, together = held(), Barrier(8)
with ThreadPoolExecutor(8) as threads:
    list(threads.map(read, range(8)))
memory.give_back()
print(before, held())
"""


@pytest.mark.skipif(platform.libc_ver()[0] != "glibc", reason="only glibc is told to")
def test_what_many_threads_read_at_once_goes_back_to_the_machine(tmp_path: Path) -> None:
    env = {name: value for name, value in os.environ.items() if not name.startswith("WOLF_")}
    done = subprocess.run(  # noqa: S603 -- the script above
        [sys.executable, "-c", WORK],
        capture_output=True,
        text=True,
        check=True,
        env=env | {"WOLF_PROJECTS_ROOT": str(tmp_path)},
    )
    before, after = map(int, done.stdout.split())
    assert after - before < 20


@pytest.mark.parametrize("upkeep", ["give_back", "go_last"])
def test_the_memory_is_looked_after_while_the_service_runs(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, upkeep: str
) -> None:
    given = threading.Event()
    monkeypatch.setattr(memory, upkeep, given.set)
    monkeypatch.setattr(app, "TICK", 0)
    with TestClient(client.app):
        assert given.wait(5)


def test_what_is_held_only_by_itself_is_given_back_too() -> None:
    class Download:
        own: Download

    cut = Download()
    cut.own, held = cut, weakref.ref(cut)
    del cut
    assert held() is not None
    memory.give_back()
    assert held() is None


def score(pid: int | str) -> int:
    return int(Path(f"/proc/{pid}/oom_score_adj").read_text())


# A tool, and one that asked by itself to be ended before anything else.
TOOLS = """
sleep 60 & echo $!
sh -c 'echo 1000 > /proc/$$/oom_score_adj; echo $$; exec sleep 60' &
wait
"""


def test_what_a_session_started_is_ended_before_the_api() -> None:
    own = score("self")
    sooner = min(own + memory.SOONER, memory.MOST)
    with subprocess.Popen(  # noqa: S603 -- the script above
        ["/bin/sh", "-c", TOOLS], stdout=subprocess.PIPE, text=True, start_new_session=True
    ) as shell:
        assert shell.stdout
        tool, first = shell.stdout.readline().strip(), shell.stdout.readline().strip()
        try:
            for _ in range(2):
                memory.go_last()
                scores = [score(pid) for pid in ("self", shell.pid, tool, first)]
                assert scores == [own, sooner, sooner, 1000]
        finally:
            os.killpg(shell.pid, signal.SIGKILL)
