"""What a session leaves running after its engine, found by the mark its processes carry."""

import asyncio
import contextlib
import os
import signal
import time
from pathlib import Path

from wolf_agent.engine import MARK

PROCESSES = Path("/proc")
# How long, in seconds, a process asked to end has before it is ended.
GRACE = 5.0


def _carries(process: Path, wanted: bytes) -> bool:
    try:
        return wanted in (process / "environ").read_bytes().split(b"\0")
    except OSError:
        return False


def marked(mark: str, processes: Path = PROCESSES) -> list[int]:
    """The processes that carry the mark, where the machine lists them: none elsewhere."""
    wanted = f"{MARK}={mark}".encode()
    return [int(entry.name) for entry in processes.glob("[0-9]*") if _carries(entry, wanted)]


def _signal(pids: list[int], sent: signal.Signals) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, sent)


def _end(mark: str, grace: float) -> int:
    pids = marked(mark)
    if not pids:
        return 0
    _signal(pids, signal.SIGTERM)
    # Waited on one by one, cheaper than a look at every process of the machine.
    wanted, deadline = f"{MARK}={mark}".encode(), time.monotonic() + grace
    while time.monotonic() < deadline:
        if not any(_carries(PROCESSES / str(pid), wanted) for pid in pids):
            break
        time.sleep(0.1)
    # One last look at them all: a process started while the others ended goes too.
    _signal(marked(mark), signal.SIGKILL)
    return len(pids)


async def end(mark: str, grace: float = GRACE) -> int:
    """Asks every process that carries the mark to end, ends whichever is still there after
    `grace`, and says how many there were."""
    if not mark:
        return 0
    return await asyncio.to_thread(_end, mark, grace)
