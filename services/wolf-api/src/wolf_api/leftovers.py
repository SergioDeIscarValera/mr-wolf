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


def marked(mark: str, processes: Path = PROCESSES) -> list[int]:
    """The processes that carry the mark, where the machine lists them: none elsewhere."""
    wanted = f"{MARK}={mark}".encode()
    found = []
    for entry in processes.glob("[0-9]*"):
        try:
            environment = (entry / "environ").read_bytes()
        except OSError:
            continue
        if wanted in environment.split(b"\0"):
            found.append(int(entry.name))
    return found


def _signal(pids: list[int], sent: signal.Signals) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, sent)


def _end(mark: str, grace: float) -> int:
    pids = marked(mark)
    _signal(pids, signal.SIGTERM)
    deadline = time.monotonic() + grace
    while (left := marked(mark)) and time.monotonic() < deadline:
        time.sleep(0.1)
    _signal(left, signal.SIGKILL)
    return len(pids)


async def end(mark: str, grace: float = GRACE) -> int:
    """Asks every process that carries the mark to end, ends whichever is still there after
    `grace`, and says how many there were."""
    if not mark:
        return 0
    return await asyncio.to_thread(_end, mark, grace)
