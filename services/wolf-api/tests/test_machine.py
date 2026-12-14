from pathlib import Path

import pytest

from wolf_agent.engine import MARK
from wolf_api import memory
from wolf_api.machine import devices, system
from wolf_api.machine.processes import NOBODY, Owner, mark, owners, tasks
from wolf_contracts.api import GpuReading

WOLF = 100


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)


def process(
    root: Path, pid: int, name: str, parent: int, ticks: int, pages: int, mark: str = ""
) -> None:
    fields = ["S", str(parent), *["0"] * 9, str(ticks), "0", *["0"] * 6, "7", "0", str(pages)]
    write(root / f"proc/{pid}/stat", f"{pid} ({name}) {' '.join(fields)}\n")
    write(root / f"proc/{pid}/environ", f"HOME=/\0{MARK}={mark}\0" if mark else "HOME=/\0")
    write(root / f"proc/{pid}/cmdline", f"{name}\0--fast\0")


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


@pytest.mark.parametrize(
    ("pid", "owner"),
    [
        (10, Owner(session="s1")),
        # `sudo` starts what it runs with an environment of its own.
        (11, Owner(session="s1")),
        (12, Owner(session="s1")),
        # What a person runs in the terminal of a session, which carries no mark.
        (21, Owner(session="s2")),
        (30, Owner(wolf=True)),
        (40, NOBODY),
    ],
)
def test_a_process_is_whose_its_mark_or_its_nearest_marked_ancestor_says(
    pid: int, owner: Owner
) -> None:
    parents = {WOLF: 1, 10: WOLF, 11: 10, 12: 11, 20: WOLF, 21: 20, 30: WOLF, 40: 1}
    found = owners(parents, {10: "s1"}, {20: "s2"}, WOLF)
    assert found[pid] == owner


def test_parents_that_loop_into_each_other_are_nobodys_and_end() -> None:
    assert owners({5: 6, 6: 5}, {}, {}, WOLF) == {5: NOBODY, 6: NOBODY}


def test_a_name_with_spaces_and_brackets_is_read_whole(tmp_path: Path) -> None:
    process(tmp_path, 7, "Web Content (2)", 1, 0, 1)
    assert [task.name for task in tasks(tmp_path)] == ["Web Content (2)"]


@pytest.mark.parametrize(
    ("environment", "found"),
    [
        (f"{MARK}=s1\0HOME=/\0", "s1"),
        (f"HOME=/\0{MARK}=s1\0PATH=/bin\0", "s1"),
        (f"HOME=/\0{MARK}=s1", "s1"),
        (f"OLD_{MARK}=s2\0HOME=/{MARK}=s3\0", None),
        ("HOME=/\0", None),
    ],
)
def test_the_mark_is_a_variable_of_its_own_wherever_it_sits(
    tmp_path: Path, environment: str, found: str | None
) -> None:
    write(tmp_path / "proc/7/environ", environment)
    assert mark(7, tmp_path) == found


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
