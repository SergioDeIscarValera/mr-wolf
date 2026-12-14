from pathlib import Path

from wolf_api import memory
from wolf_api.machine import devices, system
from wolf_contracts.api import GpuReading

WOLF = 100


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)


def machine(root: Path, busy: int, idle: int, received: int) -> None:
    write(root / "proc/stat", f"cpu  {busy} 0 0 {idle} 0 0 0 0 0 0\ncpu0 {busy} 0 0 0 0 0 0 0\n")
    write(
        root / "proc/net/dev",
        "Inter-|\n face |\n"
        f"    lo: 999999 0 0 0 0 0 0 0 999999 0\n"
        f"  eth0: {received} 0 0 0 0 0 0 0 {received // 2} 0\n",
    )
    (root / "sys/class/net/eth0/device").mkdir(parents=True, exist_ok=True)
    (root / "sys/class/net/lo").mkdir(parents=True, exist_ok=True)
    write(root / "proc/meminfo", "MemTotal: 1000 kB\nMemAvailable: 400 kB\nSwapTotal: 0 kB\n")


def test_a_drm_card_says_how_busy_it_is_its_memory_heat_and_power(tmp_path: Path) -> None:
    for name, value in {
        "vendor": "0x1002",
        "device": "0x15e7",
        "gpu_busy_percent": "42",
        "mem_info_vram_used": "300",
        "mem_info_vram_total": "512",
        "hwmon/hwmon5/temp1_input": "61000",
        "hwmon/hwmon5/power1_input": "13000000",
    }.items():
        write(tmp_path / f"sys/class/drm/card1/device/{name}", f"{value}\n")
    # A connector of the card, not a card.
    (tmp_path / "sys/class/drm/card1-HDMI-A-1").mkdir()
    # The list of PCI ids is not all UTF-8.
    ids = tmp_path / "pci.ids"
    write(ids, b"1002  AMD [AMD/ATI]\n# A comment\n\t15e7  Barcelo \xe9\n1003  Other\n")
    [card] = devices.drm_cards(tmp_path, [ids])
    assert card.read() == GpuReading(
        name="AMD Barcelo �",
        busy=0.42,
        memory_used=300,
        memory_total=512,
        temperature=61.0,
        power=13.0,
    )


def test_places_on_one_file_system_are_one_disk_with_every_role(tmp_path: Path) -> None:
    (tmp_path / "projects").mkdir()
    (tmp_path / "data").mkdir()
    systems = devices.file_systems({"projects": tmp_path / "projects", "data": tmp_path / "data"})
    [(_, roles)] = systems.items()
    assert roles == ["projects", "data"]
    [disk] = devices.disks(systems)
    assert 0 < disk.used <= disk.total


def test_traffic_is_counted_on_cards_and_disks_with_a_device_only(tmp_path: Path) -> None:
    machine(tmp_path, busy=1, idle=1, received=4000)
    write(
        tmp_path / "proc/diskstats",
        "259 0 nvme0n1 1 0 8 0 1 0 16 0\n7 0 loop0 1 0 800 0 1 0 800 0\n",
    )
    (tmp_path / "sys/class/block/nvme0n1/device").mkdir(parents=True)
    (tmp_path / "sys/class/block/loop0").mkdir(parents=True)
    counted = system.counters(tmp_path)
    # The loopback is the machine talking to itself; a loop device, a file read twice.
    assert (counted.received, counted.sent) == (4000, 2000)
    assert (counted.read, counted.written) == (8 * 512, 16 * 512)


def test_a_group_with_no_cpu_controller_still_tells_its_memory(tmp_path: Path) -> None:
    group = tmp_path / "group"
    write(tmp_path / "group/memory.max", "max\n")
    write(tmp_path / "group/memory.stat", "anon 900\nfile 50\n")
    assert memory.held(group) == memory.Held(memory=900, limit=None, cpu=0, oom_kills=0)
