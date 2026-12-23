"""The GPUs of the machine and the file systems the deployment keeps things on."""

import csv
import os
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from wolf_api.machine.system import ROOT, degrees, text
from wolf_contracts.api import DiskReading, DiskRole, GpuReading

VENDORS = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
# Where distributions keep the names of PCI devices.
PCI_IDS = (Path("/usr/share/misc/pci.ids"), Path("/usr/share/hwdata/pci.ids"))
NVIDIA_QUERY = "name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw"
MEBIBYTE = 1024 * 1024


def pci_name(vendor: str, device: str, lists: Iterable[Path] = PCI_IDS) -> str | None:
    """The marketing name of a device, from the list of PCI ids the machine has, if any."""
    vendor, device = vendor.removeprefix("0x").lower(), device.removeprefix("0x").lower()
    for path in lists:
        under = False
        for line in text(path).splitlines():
            if line.startswith("#"):
                continue
            if not line.startswith("\t"):
                under = line.startswith(f"{vendor} ")
            elif under and line.startswith(f"\t{device} "):
                return line.split(maxsplit=1)[1].strip()
    return None


def _integer(path: Path) -> int | None:
    value = text(path).strip()
    return int(value) if value.isdigit() else None


@dataclass(frozen=True)
class DrmCard:
    """A GPU whose driver says how busy it is in `/sys`: amdgpu does, and others in part."""

    name: str
    device: Path
    sensors: Path | None

    def readings(self) -> list[GpuReading]:
        return [self.read()]

    def read(self) -> GpuReading:
        sensors = self.sensors
        busy = _integer(self.device / "gpu_busy_percent")
        microwatts = sensors and (
            _integer(sensors / "power1_average") or _integer(sensors / "power1_input")
        )
        return GpuReading(
            name=self.name,
            busy=min(busy / 100, 1) if busy is not None else None,
            memory_used=_integer(self.device / "mem_info_vram_used"),
            memory_total=_integer(self.device / "mem_info_vram_total"),
            shared_used=_integer(self.device / "mem_info_gtt_used"),
            shared_total=_integer(self.device / "mem_info_gtt_total"),
            temperature=degrees(sensors / "temp1_input") if sensors else None,
            power=microwatts / 1_000_000 if microwatts else None,
        )


def drm_cards(root: Path = ROOT, lists: Iterable[Path] = PCI_IDS) -> list[DrmCard]:
    cards = []
    for card in sorted((root / "sys/class/drm").glob("card[0-9]*")):
        if "-" in card.name or not (device := (card / "device")).is_dir():
            continue
        vendor, model = text(device / "vendor").strip(), text(device / "device").strip()
        made_by = VENDORS.get(vendor, "GPU")
        name = pci_name(vendor, model, lists)
        sensors = next(device.glob("hwmon/hwmon*"), None)
        cards.append(DrmCard(f"{made_by} {name or model}", device, sensors))
    return cards


def nvidia(answer: str) -> list[GpuReading]:
    """What `nvidia-smi` says of each GPU, as CSV with no header and no units."""

    def number(value: str) -> float | None:
        try:
            return float(value)
        except ValueError:
            return None

    readings = []
    for row in csv.reader(answer.splitlines(), skipinitialspace=True):
        if len(row) < 6:
            continue
        busy, used, total, temperature, power = (number(value) for value in row[1:6])
        readings.append(
            GpuReading(
                name=row[0],
                busy=min(busy / 100, 1) if busy is not None else None,
                memory_used=int(used * MEBIBYTE) if used is not None else None,
                memory_total=int(total * MEBIBYTE) if total is not None else None,
                temperature=temperature,
                power=power,
            )
        )
    return readings


def ask_nvidia() -> list[GpuReading]:
    try:
        done = subprocess.run(  # noqa: S603
            ["nvidia-smi", f"--query-gpu={NVIDIA_QUERY}", "--format=csv,noheader,nounits"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except OSError, subprocess.SubprocessError:
        return []
    return nvidia(done.stdout)


def gpu_readers(root: Path = ROOT) -> list[Callable[[], list[GpuReading]]]:
    """How each GPU of the machine is read: NVIDIA's own driver says nothing in `/sys`."""
    readers: list[Callable[[], list[GpuReading]]] = [
        card.readings for card in drm_cards(root) if not card.name.startswith("NVIDIA")
    ]
    if shutil.which("nvidia-smi"):
        readers.append(ask_nvidia)
    return readers


def _mount(path: Path) -> Path:
    while not path.is_mount() and path != path.parent:
        path = path.parent
    return path


def file_systems(places: Mapping[DiskRole, Path]) -> dict[Path, list[DiskRole]]:
    """The file system each place is on, by where it is mounted, with every place it holds."""
    found: dict[Path, list[DiskRole]] = {}
    for role, place in places.items():
        if place.exists():
            found.setdefault(_mount(place.resolve()), []).append(role)
    return found


def disks(systems: Mapping[Path, list[DiskRole]]) -> list[DiskReading]:
    readings = []
    for path, roles in systems.items():
        try:
            usage = os.statvfs(path)
        except OSError:
            continue
        total = usage.f_blocks * usage.f_frsize
        used = total - usage.f_bfree * usage.f_frsize
        readings.append(DiskReading(path=str(path), total=total, used=used, roles=roles))
    return readings
