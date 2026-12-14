"""The processes of the machine, and whose each one is: a session's, the deployment's, or
nobody's here."""

import os
import pwd
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from wolf_agent.engine import MARK
from wolf_api.machine.system import ROOT

PAGE = os.sysconf("SC_PAGE_SIZE")
TICKS_A_SECOND = os.sysconf("SC_CLK_TCK")
# The ancestors of every process: nothing is anybody's for having been started by them.
ORIGINS = frozenset({0, 1})


@dataclass(frozen=True)
class Task:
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


def _task(entry: Path) -> Task | None:
    try:
        line = (entry / "stat").read_text()
    except OSError:
        return None
    # The name sits between the first "(" and the last ")", and may hold either.
    head, _, rest = line.rpartition(")")
    fields = rest.split()
    return Task(
        pid=int(entry.name),
        parent=int(fields[1]),
        name=head.partition("(")[2],
        started=int(fields[19]),
        ticks=int(fields[11]) + int(fields[12]),
        resident=int(fields[21]) * PAGE,
    )


def tasks(root: Path = ROOT) -> list[Task]:
    """Every process the machine lists, but the ones that ended while it was read."""
    return [task for entry in (root / "proc").glob("[0-9]*") if (task := _task(entry))]


def mark(pid: int, root: Path = ROOT) -> str | None:
    """The session that started the process, as its environment says: None where it carries
    no mark, or belongs to a user whose environment this one may not read."""
    wanted = f"{MARK}=".encode()
    try:
        variables = (root / "proc" / str(pid) / "environ").read_bytes().split(b"\0")
    except OSError:
        return None
    found = next((each for each in variables if each.startswith(wanted)), None)
    return found[len(wanted) :].decode(errors="replace") if found else None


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
    """Whose each process is. A mark in its environment says it; without one, it is whose its
    nearest marked ancestor is, since `sudo` and its like start with an environment of their
    own. `roots` are processes a session owns without a mark: its terminal. What descends from
    `wolf` and nothing closer is the deployment's own."""
    found: dict[int, Owner] = dict.fromkeys(ORIGINS, NOBODY)
    for pid in parents:
        chain: list[int] = []
        while pid not in found and len(chain) <= len(parents):
            if session := marks.get(pid) or roots.get(pid):
                found[pid] = Owner(session=session)
            elif pid == wolf:
                found[pid] = Owner(wolf=True)
            else:
                chain.append(pid)
                pid = parents.get(pid, 0)
        owner = found.get(pid, NOBODY)
        found.update(dict.fromkeys(chain, owner))
    return {pid: found[pid] for pid in parents}
