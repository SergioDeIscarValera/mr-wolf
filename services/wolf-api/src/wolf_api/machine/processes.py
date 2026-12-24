"""The processes of the machine, and whose each one is: a session's, the deployment's, or
nobody's here."""

import os
import pwd
from collections.abc import Container, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from wolf_agent.engine import MARK
from wolf_api.machine.system import ROOT

PAGE = os.sysconf("SC_PAGE_SIZE")
TICKS_A_SECOND = os.sysconf("SC_CLK_TCK")
# The ancestors of every process: nothing is anybody's for having been started by them.
ORIGINS = frozenset({0, 1})
# How long a process that sleeps, and is nobody's here, goes without being read again.
RESTS = 5.0


class Task(NamedTuple):
    pid: int
    parent: int
    name: str
    # When it started, in ticks since boot: a pid taken again later is another process.
    started: int
    # The CPU it has used, in ticks.
    ticks: int
    resident: int

    @property
    def key(self) -> tuple[int, int]:
        return self.pid, self.started


@dataclass(frozen=True)
class Owner:
    session: str | None = None
    wolf: bool = False


NOBODY = Owner()


# Longer than any line of `stat`, whose only free field is a name of 64 bytes at most.
STAT = 4096


def _task(proc: str, pid: int) -> Task | None:
    # Read raw: a reading lists every process each second, and the decoding `Path` does for
    # each file costs more than the kernel takes to write it.
    try:
        handle = os.open(f"{proc}/{pid}/stat", os.O_RDONLY)
    except OSError:
        return None
    try:
        line = os.read(handle, STAT)
    except OSError:
        return None
    finally:
        os.close(handle)
    # The name sits between the first "(" and the last ")", and may hold either.
    head, _, rest = line.rpartition(b")")
    fields = rest.split()
    return Task(
        pid=pid,
        parent=int(fields[1]),
        name=head.partition(b"(")[2].decode(errors="replace"),
        started=int(fields[19]),
        ticks=int(fields[11]) + int(fields[12]),
        resident=int(fields[21]) * PAGE,
    )


class _Known(NamedTuple):
    task: Task
    at: float
    # In cores, since the reading before it. None: this was its first, and nothing tells.
    cpu: float | None


class Listing:
    """Every process of the machine, one reading after another, and the CPU each one takes.

    Asking the kernel for each process is most of what a reading costs, and most of them
    sleep: one that does, and that nobody follows, is asked again only every `RESTS` seconds,
    and its CPU is then worked out over the time since it was last asked."""

    def __init__(self, root: Path = ROOT) -> None:
        self._proc = str(root / "proc")
        self._known: dict[int, _Known] = {}
        self._at: float | None = None

    def read(self, at: float, followed: Container[int]) -> tuple[list[Task], dict[int, float]]:
        """The processes at the moment `at` and the CPU of each by pid, in cores. Those in
        `followed` are read whether they sleep or not."""
        try:
            with os.scandir(self._proc) as entries:
                pids = [int(entry.name) for entry in entries if entry.name.isdigit()]
        except OSError:
            pids = []
        known = {
            pid: found
            for pid in pids
            if (found := self._resting(pid, at, followed) or self._ask(pid, at))
        }
        self._known, self._at = known, at
        return [one.task for one in known.values()], {
            pid: one.cpu or 0.0 for pid, one in known.items()
        }

    def _resting(self, pid: int, at: float, followed: Container[int]) -> _Known | None:
        last = self._known.get(pid)
        if last and last.cpu == 0 and at - last.at < RESTS and pid not in followed:
            return last
        return None

    def _ask(self, pid: int, at: float) -> _Known | None:
        """None: it ended while the others were read."""
        if not (task := _task(self._proc, pid)):
            return None
        last = self._known.get(pid)
        if last and last.task.started == task.started:
            since, spent = last.at, task.ticks - last.task.ticks
        elif self._at is not None:
            # Started since the last reading: so was every tick it spent.
            since, spent = self._at, task.ticks
        else:
            return _Known(task, at, None)
        return _Known(task, at, max(spent, 0) / TICKS_A_SECOND / max(at - since, 1e-3))


def _variable(variables: bytes, name: str) -> str | None:
    _, found, rest = variables.partition(f"\0{name}=".encode())
    return os.fsdecode(rest.partition(b"\0")[0]) if found else None


def mark(pid: int, root: Path = ROOT, data: str | None = None) -> str | None:
    """The session that started the process, as its environment says: None where it carries
    no mark, or belongs to a user whose environment this one may not read. None as well for
    the session of another deployment of this machine: what a deployment starts inherits its
    `WOLF_DATA_DIR`, and `data` is the one of this."""
    try:
        # Searched whole, not variable by variable: some environments hold thousands.
        variables = b"\0" + (root / "proc" / str(pid) / "environ").read_bytes()
    except OSError:
        return None
    session = _variable(variables, MARK)
    return session if session and _variable(variables, "WOLF_DATA_DIR") == data else None


def user(pid: int, root: Path = ROOT) -> str:
    try:
        uid = (root / "proc" / str(pid)).stat().st_uid
    except OSError:
        return ""
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def command(pid: int, root: Path = ROOT) -> str:
    try:
        return (
            (root / "proc" / str(pid) / "cmdline")
            .read_bytes()
            .replace(b"\0", b" ")
            .decode(errors="replace")
            .strip()
        )
    except OSError:
        return ""


def owners(
    parents: Mapping[int, int], marks: Mapping[int, str], roots: Mapping[int, str], wolf: int
) -> dict[int, Owner]:
    """Whose each process is: of the sessions its ancestors and itself are marked with, the
    outermost one's. A session that runs a Wolf of its own, as its tests do, starts engines
    marked with sessions nobody knows here. A process without a mark is its ancestor's, since
    `sudo` and its like start with an environment of their own. `roots` are processes a session
    owns without a mark: its terminal. What descends from `wolf` and no session is the
    deployment's own."""
    found = {wolf: Owner(wolf=True)} | dict.fromkeys(ORIGINS, NOBODY)
    for pid in parents:
        chain: list[int] = []
        while pid not in found and len(chain) <= len(parents):
            chain.append(pid)
            pid = parents.get(pid, 0)
        owner = found.get(pid, NOBODY)
        for below in reversed(chain):
            if not owner.session and (session := marks.get(below) or roots.get(below)):
                owner = Owner(session=session)
            found[below] = owner
    return {pid: found[pid] for pid in parents}
