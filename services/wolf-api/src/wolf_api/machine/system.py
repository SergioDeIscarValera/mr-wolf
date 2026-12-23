"""What the kernel counts for the whole machine, read from `/proc` and `/sys` under `root`.

Counters only go up: what a second did is the difference of two readings, worked out by the
reader. A file the machine lacks reads as nothing, never as an error.
"""

import contextlib
from dataclasses import dataclass
from functools import lru_cache
from itertools import takewhile
from pathlib import Path

ROOT = Path("/")
SECTOR = 512
# Sensors that read the CPU package itself, by the name of their driver.
CPU_SENSORS = ("k10temp", "zenpower", "coretemp", "cpu_thermal")


@dataclass(frozen=True)
class Ticks:
    busy: int
    total: int


@dataclass(frozen=True)
class Counters:
    """The machine's counters at one moment: the CPU as a whole and core by core, bytes in and
    out of its network cards and its disks."""

    cpu: Ticks
    cores: list[Ticks]
    received: int
    sent: int
    read: int
    written: int


def text(path: Path) -> str:
    try:
        # Without the buffer and the decoder a file is opened with, which cost more than
        # these few lines do.
        with path.open("rb", buffering=0) as file:
            return file.read().decode(errors="replace")
    except OSError:
        return ""


def _ticks(fields: list[str]) -> Ticks:
    # user nice system idle iowait irq softirq steal: guest time is already inside user.
    spent = [int(field) for field in fields[:8]]
    return Ticks(busy=sum(spent) - spent[3] - spent[4], total=sum(spent))


@lru_cache(maxsize=512)
def _physical(root: Path, kind: str, name: str) -> bool:
    """Whether a network card or a disk is backed by a device: no loopback, bridge, loop or
    mapper twice. Asked once: what is given a name keeps it."""
    return (root / "sys/class" / kind / name / "device").exists()


def _traffic(root: Path) -> tuple[int, int]:
    received = sent = 0
    for line in text(root / "proc/net/dev").splitlines()[2:]:
        name, _, rest = line.partition(":")
        if _physical(root, "net", name.strip()):
            fields = rest.split()
            received, sent = received + int(fields[0]), sent + int(fields[8])
    return received, sent


def _disks(root: Path) -> tuple[int, int]:
    read = written = 0
    for line in text(root / "proc/diskstats").splitlines():
        fields = line.split()
        if len(fields) > 9 and _physical(root, "block", fields[2]):
            read, written = read + int(fields[5]) * SECTOR, written + int(fields[9]) * SECTOR
    return read, written


def counters(root: Path = ROOT) -> Counters:
    # They come first; what follows counts every interrupt, by the thousand.
    lines = takewhile(lambda line: line.startswith("cpu"), text(root / "proc/stat").splitlines())
    cpu = [_ticks(line.split()[1:]) for line in lines]
    received, sent = _traffic(root)
    read, written = _disks(root)
    return Counters(
        cpu=cpu[0] if cpu else Ticks(0, 0),
        cores=cpu[1:],
        received=received,
        sent=sent,
        read=read,
        written=written,
    )


def memory(root: Path = ROOT) -> dict[str, int]:
    """`/proc/meminfo` in bytes, by its own names."""
    found = {}
    for line in text(root / "proc/meminfo").splitlines():
        name, _, value = line.partition(":")
        with contextlib.suppress(ValueError, IndexError):
            found[name] = int(value.split()[0]) * 1024
    return found


def load(root: Path = ROOT) -> tuple[float, float, float]:
    fields = text(root / "proc/loadavg").split()
    return (float(fields[0]), float(fields[1]), float(fields[2])) if len(fields) >= 3 else (0, 0, 0)


def uptime(root: Path = ROOT) -> float:
    fields = text(root / "proc/uptime").split()
    return float(fields[0]) if fields else 0.0


def stalled(resource: str, root: Path = ROOT) -> float | None:
    """The share of the last ten seconds some process waited for `resource`. None: the
    kernel does not say."""
    for line in text(root / "proc/pressure" / resource).splitlines():
        if line.startswith("some "):
            return float(line.split()[1].removeprefix("avg10=")) / 100
    return None


def cpu_model(root: Path = ROOT) -> str:
    for line in text(root / "proc/cpuinfo").splitlines():
        name, _, value = line.partition(":")
        if name.strip() in ("model name", "Model"):
            return value.strip()
    return ""


def degrees(path: Path) -> float | None:
    """A sensor's reading in Celsius, from the thousandths `hwmon` gives."""
    value = text(path).strip()
    return int(value) / 1000 if value.lstrip("-").isdigit() else None


def cpu_sensor(root: Path = ROOT) -> Path | None:
    """Where the temperature of the CPU package is read, looked for once."""
    sensors = {
        text(entry / "name").strip(): entry for entry in (root / "sys/class/hwmon").glob("*")
    }
    found = (sensors[name] / "temp1_input" for name in CPU_SENSORS if name in sensors)
    return next(found, None)
