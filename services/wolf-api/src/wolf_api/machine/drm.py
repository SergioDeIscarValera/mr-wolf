"""The share of a GPU each process takes, from what the kernel says of the DRM files it holds
open: every driver that keeps `drm-engine-*` in their `fdinfo` (amdgpu, i915, xe, msm...).

Which files those are is looked for again only every `RESCAN` seconds, since a process opens
its GPU once: looking through every file of a process each second would cost more than the
rest of a reading.
"""

import os
from collections.abc import Callable, Iterable
from pathlib import Path

from wolf_api.machine.processes import Task
from wolf_api.machine.system import ROOT, text

RESCAN = 5.0
DEVICES = "/dev/dri/"
ENGINE = "drm-engine-"
CAPACITY = "drm-engine-capacity-"

type Client = tuple[str, str]


def held(pid: int, root: Path = ROOT) -> list[int]:
    """The file descriptors of a process open on a GPU."""
    found = []
    try:
        with os.scandir(root / "proc" / str(pid) / "fd") as entries:
            for entry in entries:
                try:
                    target = os.readlink(entry.path)  # noqa: PTH115 - half the cost
                except OSError:
                    continue
                if target.startswith(DEVICES):
                    found.append(int(entry.name))
    except OSError:
        return []
    return found


def engine_time(info: str) -> tuple[Client, int] | None:
    """The GPU client an fdinfo names, by its device and id, and the nanoseconds its engines
    worked. None: it is not a GPU client, or its driver does not count that."""
    fields = dict(line.split(":", 1) for line in info.splitlines() if ":" in line)
    client = fields.get("drm-client-id", "").strip()
    if not client:
        return None
    spent = [
        int(value.split()[0])
        for name, value in fields.items()
        if name.startswith(ENGINE) and not name.startswith(CAPACITY) and value.split()
    ]
    return ((fields.get("drm-pdev", "").strip(), client), sum(spent)) if spent else None


class DrmClients:
    def __init__(self, clock: Callable[[], float], root: Path = ROOT) -> None:
        self._clock, self._root = clock, root
        self._held: dict[tuple[int, int], tuple[float, list[int]]] = {}
        self._before: dict[Client, int] = {}

    def busy(self, tasks: Iterable[Task], seconds: float) -> dict[int, float]:
        """The share of a GPU each process took over the last `seconds`, by pid: only the
        processes that hold one. A client two processes share counts for the one that started
        first, which opened it."""
        now, spent, shares = self._clock(), {}, {}
        alive = set()
        for task in sorted(tasks, key=lambda task: task.key[::-1]):
            alive.add(task.key)
            scanned, fds = self._held.get(task.key, (float("-inf"), []))
            if now - scanned >= RESCAN:
                self._held[task.key] = now, (fds := held(task.pid, self._root))
            clients = set()
            for fd in fds:
                found = engine_time(text(self._root / "proc" / str(task.pid) / "fdinfo" / str(fd)))
                if found and found[0] not in spent:
                    spent[found[0]] = found[1]
                    clients.add(found[0])
            if clients:
                worked = sum(spent[c] - self._before.get(c, spent[c]) for c in clients)
                shares[task.pid] = min(max(worked / (seconds * 1e9), 0.0), 1.0)
        self._held = {key: value for key, value in self._held.items() if key in alive}
        self._before = spent
        return shares
