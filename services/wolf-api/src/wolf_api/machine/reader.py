"""One reading of the machine after another: what it did between two is the difference of
its counters, so each reading keeps what the next one needs."""

import os
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from wolf_api import memory
from wolf_api.machine import devices, processes, system
from wolf_api.machine.drm import DrmClients
from wolf_api.machine.processes import NOBODY, Listing, Owner, Task
from wolf_api.machine.system import ROOT, Counters, Ticks
from wolf_contracts.api import (
    CpuReading,
    DiskRole,
    GpuReading,
    GroupReading,
    MachineReading,
    MemoryReading,
    Pressure,
    ProcessLoad,
    SessionLoad,
    Traffic,
)

# How many of the busiest processes are listed, by CPU and again by memory.
LISTED = 12
# How much of the command that started a process is told.
COMMAND = 200


@dataclass(frozen=True)
class _Before:
    at: float
    counters: Counters
    group: memory.Held | None


def _share(now: Ticks, before: Ticks) -> float:
    spent = now.total - before.total
    return min(max((now.busy - before.busy) / spent, 0.0), 1.0) if spent > 0 else 0.0


def _rate(now: int, before: int, seconds: float) -> float:
    return max(now - before, 0) / seconds


def _busiest[T](items: Iterable[T], *keys: Callable[[T], float]) -> list[T]:
    """The first `LISTED` by each key, once each, in the order of the first key."""
    items = list(items)
    picked = {id(item): item for key in keys for item in sorted(items, key=key)[-LISTED:]}
    return sorted(picked.values(), key=keys[0], reverse=True)


def _gpu_of(tasks: list[Task], gpu: Mapping[int, float]) -> float | None:
    shares = [gpu[task.pid] for task in tasks if task.pid in gpu]
    return min(sum(shares), 1.0) if shares else None


class Machine:
    """Reads the machine whole, each time the difference since it was last read."""

    def __init__(
        self,
        places: Mapping[DiskRole, Path],
        group: Path | None,
        wolf: int | None = None,
        root: Path = ROOT,
        clock: Callable[[], float] = time.monotonic,
        data: str | None = None,
    ) -> None:
        self._root, self._group, self._wolf = root, group, wolf or os.getpid()
        self._data = data
        self._clock = clock
        self._model = system.cpu_model(root)
        self._sensor = system.cpu_sensor(root)
        self._gpus = devices.gpu_readers(root)
        self._systems = devices.file_systems(places)
        self._drm = DrmClients(clock, root)
        self._listing = Listing(root)
        # The processes that were somebody's at the last reading.
        self._followed: set[int] = set()
        # The environment, the command and the user of a process do not change: read once.
        self._marks: dict[tuple[int, int], str | None] = {}
        self._described: dict[tuple[int, int], tuple[str, str]] = {}
        self._before: _Before | None = None
        # A reading given up on may still run in its thread while the next one starts.
        self._reading = threading.Lock()

    def read(self, roots: Mapping[int, str]) -> MachineReading:
        """`roots`: processes a session owns without a mark on them, by pid."""
        with self._reading:
            return self._read(roots)

    def _read(self, roots: Mapping[int, str]) -> MachineReading:
        at, root = self._clock(), self._root
        counters = system.counters(root)
        tasks, cpu = self._listing.read(at, self._followed)
        group = memory.held(self._group) if self._group else None
        before = self._before or _Before(at, counters, group)
        self._before = _Before(at, counters, group)
        seconds = max(at - before.at, 1e-3)
        owners = processes.owners(
            {task.pid: task.parent for task in tasks}, self._session_marks(tasks), roots, self._wolf
        )
        self._followed = {pid for pid, owner in owners.items() if owner != NOBODY}
        load, held = (lambda task: cpu[task.pid]), (lambda task: task.resident)
        # Only the processes looked at closely are asked whether they hold a GPU.
        closely = {task.pid: task for task in _busiest(tasks, load, held)} | {
            task.pid: task for task in tasks if task.pid in self._followed
        }
        gpu = self._drm.busy(closely.values(), seconds)
        listed = _busiest(tasks, load, held, lambda task: gpu.get(task.pid, 0.0))
        return MachineReading(
            at=time.time(),
            uptime=system.uptime(root),
            cpu=self._cpu(counters, before.counters),
            memory=self._memory(),
            group=self._group_reading(group, before.group, seconds),
            pressure=self._pressure(),
            gpus=self._gpu_readings(),
            disks=devices.disks(self._systems),
            traffic=Traffic(
                received=_rate(counters.received, before.counters.received, seconds),
                sent=_rate(counters.sent, before.counters.sent, seconds),
                read=_rate(counters.read, before.counters.read, seconds),
                written=_rate(counters.written, before.counters.written, seconds),
            ),
            process_count=len(tasks),
            processes=[
                self._load(task, cpu[task.pid], gpu.get(task.pid), owners[task.pid])
                for task in listed
            ],
            sessions=self._sessions(tasks, cpu, gpu, owners),
        )

    def _session_marks(self, tasks: list[Task]) -> dict[int, str]:
        alive = {task.key for task in tasks}
        self._marks = {key: mark for key, mark in self._marks.items() if key in alive}
        self._described = {key: told for key, told in self._described.items() if key in alive}
        for task in tasks:
            if task.key not in self._marks:
                self._marks[task.key] = processes.mark(task.pid, self._root, self._data)
        return {task.pid: mark for task in tasks if (mark := self._marks[task.key])}

    def _cpu(self, now: Counters, before: Counters) -> CpuReading:
        cores = [
            _share(core, before.cores[at] if at < len(before.cores) else core)
            for at, core in enumerate(now.cores)
        ]
        return CpuReading(
            model=self._model,
            used=_share(now.cpu, before.cpu),
            cores=cores,
            load=system.load(self._root),
            temperature=system.degrees(self._sensor) if self._sensor else None,
        )

    def _memory(self) -> MemoryReading:
        found = system.memory(self._root)
        return MemoryReading(
            total=found.get("MemTotal", 0),
            available=found.get("MemAvailable", 0),
            cached=found.get("Cached", 0) + found.get("Buffers", 0),
            swap_total=found.get("SwapTotal", 0),
            swap_used=max(found.get("SwapTotal", 0) - found.get("SwapFree", 0), 0),
        )

    @staticmethod
    def _group_reading(
        now: memory.Held | None, before: memory.Held | None, seconds: float
    ) -> GroupReading | None:
        if now is None:
            return None
        used = (now.cpu - before.cpu) / 1_000_000 / seconds if before else 0.0
        return GroupReading(
            memory=now.memory,
            limit=now.limit,
            release_at=memory.SHORT,
            cpu=max(used, 0.0),
            oom_kills=now.oom_kills,
        )

    def _pressure(self) -> Pressure | None:
        stalled = [system.stalled(resource, self._root) for resource in ("cpu", "memory", "io")]
        if any(share is None for share in stalled):
            return None
        cpu, ram, io = (min(share or 0.0, 1.0) for share in stalled)
        return Pressure(cpu=cpu, memory=ram, io=io)

    def _gpu_readings(self) -> list[GpuReading]:
        return [reading for read in self._gpus for reading in read()]

    def _load(self, task: Task, cpu: float, gpu: float | None, owner: Owner) -> ProcessLoad:
        if task.key not in self._described:
            started = processes.command(task.pid, self._root)[:COMMAND]
            self._described[task.key] = started, processes.user(task.pid, self._root)
        started, user = self._described[task.key]
        return ProcessLoad(
            pid=task.pid,
            name=task.name,
            command=started or f"[{task.name}]",
            user=user,
            cpu=cpu,
            memory=task.resident,
            gpu=gpu,
            session=owner.session,
            wolf=owner.wolf,
        )

    @staticmethod
    def _sessions(
        tasks: list[Task],
        cpu: Mapping[int, float],
        gpu: Mapping[int, float],
        owners: Mapping[int, Owner],
    ) -> list[SessionLoad]:
        by_session: dict[str, list[Task]] = defaultdict(list)
        for task in tasks:
            if (owner := owners.get(task.pid, NOBODY)).session:
                by_session[owner.session].append(task)
        loads = [
            SessionLoad(
                session=session,
                processes=len(held),
                cpu=sum(cpu[task.pid] for task in held),
                memory=sum(task.resident for task in held),
                gpu=_gpu_of(held, gpu),
                busiest=max(held, key=lambda task: (cpu[task.pid], task.resident)).name,
            )
            for session, held in by_session.items()
        ]
        return sorted(loads, key=lambda load: (load.cpu, load.memory), reverse=True)
