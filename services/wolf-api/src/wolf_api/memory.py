"""How much of the memory the deployment may hold is taken, giving back what is not used, and who
goes first when there is none left."""

import contextlib
import ctypes
import gc
import os
from dataclasses import dataclass
from pathlib import Path

GROUPS = Path("/sys/fs/cgroup")
# The share of its memory a deployment may hold before its idle engines go at once.
SHORT = 0.8
# `M_ARENA_MAX` of malloc.h.
ARENA_MAX = -8
# How much sooner than the API the kernel ends what its sessions run, in its own points: each is
# a thousandth of the memory there is.
SOONER = 100
MOST = 1000


@dataclass(frozen=True)
class Held:
    """What a control group holds: memory it cannot give back, against its limit if it has
    one, the CPU it used in microseconds, and how many of its processes the kernel ended for
    want of memory."""

    memory: int
    limit: int | None
    cpu: int
    oom_kills: int


def own() -> Path:
    """The control group this process runs in: the deployment and what its sessions started."""
    return GROUPS / Path("/proc/self/cgroup").read_text().strip().rpartition("::")[2].lstrip("/")


def _pairs(path: Path) -> dict[str, int]:
    lines = path.read_text().splitlines()
    return {name: int(value) for name, value in (line.split() for line in lines)}


def _counter(path: Path, name: str) -> int:
    """A counter of a file a kernel built without its controller lacks: none counted there."""
    try:
        return _pairs(path).get(name, 0)
    except OSError:
        return 0


def held(group: Path) -> Held | None:
    """None where the group cannot be read: the files it read do not count as held."""
    try:
        limit = (group / "memory.max").read_text().strip()
        return Held(
            memory=_pairs(group / "memory.stat")["anon"],
            limit=int(limit) if limit.isdigit() else None,
            cpu=_counter(group / "cpu.stat", "usage_usec"),
            oom_kills=_counter(group / "memory.events", "oom_kill"),
        )
    except OSError, ValueError, KeyError:
        return None


def taken(group: Path | None = None) -> float:
    """The share of its limit the deployment holds and cannot give back. 0 where there is no
    limit to read, since nothing runs short there."""
    try:
        found = held(group or own())
    except OSError:
        return 0.0
    return found.memory / found.limit if found and found.limit else 0.0


def share_one_heap() -> None:
    """Has every thread allocate from one heap. By default glibc opens more as threads compete,
    and each keeps the most it ever held. Before the first thread starts, or it has its own."""
    with contextlib.suppress(AttributeError):
        ctypes.CDLL(None).mallopt(ARENA_MAX, 1)


def settle() -> None:
    """Sets apart what the service is made of, which stays for as long as it is up: the collector
    looks at it no more, and what it has left to look at takes it milliseconds."""
    gc.collect()
    gc.freeze()


def give_back() -> None:
    """Returns to the machine what is not used. A download its reader cuts short leaves a
    megabyte in a cycle, which Python by itself may take an hour to collect. What was freed glibc
    keeps for itself otherwise: another C library has no such call, and nothing is done there."""
    gc.collect()
    with contextlib.suppress(AttributeError):
        ctypes.CDLL(None).malloc_trim(0)


def _children(pid: int) -> list[int]:
    found: list[int] = []
    for thread in Path(f"/proc/{pid}/task").glob("*/children"):
        # A thread may end while its process is looked at.
        with contextlib.suppress(OSError):
            found += map(int, thread.read_text().split())
    return found


def go_last() -> None:
    """Has the kernel end whatever this process started before this process. A child starts with
    the score of its parent, so below one already above ours there is nothing left to raise."""
    own = int(Path("/proc/self/oom_score_adj").read_text())
    parents = [os.getpid()]
    for parent in parents:
        for child in _children(parent):
            score = Path(f"/proc/{child}/oom_score_adj")
            # It may have ended by now, and what `sudo` runs is not ours to move.
            with contextlib.suppress(OSError):
                if int(score.read_text()) <= own:
                    score.write_text(str(min(own + SOONER, MOST)))
                    parents.append(child)
