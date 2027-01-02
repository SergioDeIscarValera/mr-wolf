import asyncio
import os
from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import MARK
from wolf_api import memory
from wolf_api.machine import devices, system
from wolf_api.machine.processes import (
    NOBODY,
    RESTS,
    TICKS_A_SECOND,
    Listing,
    Owner,
    mark,
    owners,
)
from wolf_api.machine.reader import LISTED, Machine
from wolf_api.machine.watch import Watch
from wolf_api.terminal import Terminals
from wolf_contracts.api import GpuReading, MachineReading

WOLF = 100


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)


def process(
    root: Path,
    pid: int,
    name: str,
    parent: int,
    ticks: int,
    pages: int,
    mark: str = "",
    started: int = 7,
) -> None:
    fields = [
        *["S", str(parent), *["0"] * 9, str(ticks), "0", *["0"] * 6],
        *[str(started), "0", str(pages)],
    ]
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
def test_a_process_is_whose_its_mark_or_its_marked_ancestor_says(pid: int, owner: Owner) -> None:
    parents = {WOLF: 1, 10: WOLF, 11: 10, 12: 11, 20: WOLF, 21: 20, 30: WOLF, 40: 1}
    found = owners(parents, {10: "s1"}, {20: "s2"}, WOLF)
    assert found[pid] == owner


def test_the_sessions_of_a_wolf_that_a_session_runs_are_that_sessions() -> None:
    # An engine of s1 (10) runs the tests of a wolf (11), whose own engine (12) carries the
    # mark of a session only that wolf knows.
    parents = {WOLF: 1, 10: WOLF, 11: 10, 12: 11, 13: 12}
    marks = {10: "s1", 11: "s1", 12: "nested", 13: "nested"}
    outside = owners(parents, marks, {}, WOLF)
    assert outside == {WOLF: Owner(wolf=True)} | dict.fromkeys((10, 11, 12, 13), Owner("s1"))
    # The wolf inside tells its sessions from itself, whoever runs it.
    inside = owners(parents, marks, {}, 11)
    assert inside[11] == Owner(wolf=True)
    assert inside[12] == inside[13] == Owner("nested")
    # Left behind by the wolf that started it, it is a closed session's again.
    assert owners({12: 1, 13: 12}, marks, {}, WOLF)[13] == Owner("nested")


def test_parents_that_loop_into_each_other_are_nobodys_and_end() -> None:
    assert owners({5: 6, 6: 5}, {}, {}, WOLF) == {5: NOBODY, 6: NOBODY}


def test_a_name_with_spaces_and_brackets_is_read_whole(tmp_path: Path) -> None:
    process(tmp_path, 7, "Web Content (2)", 1, 0, 1)
    [task], _ = Listing(tmp_path).read(0, ())
    assert task.name == "Web Content (2)"


def test_a_sleeping_process_is_read_again_later_and_a_followed_one_every_time(
    tmp_path: Path,
) -> None:
    listing, followed, stranger = Listing(tmp_path), 7, 8

    def read(at: float, ticks: int) -> dict[int, float]:
        for pid in (followed, stranger):
            process(tmp_path, pid, "worker", 1, ticks, 1)
        return listing.read(at, {followed})[1]

    assert read(0, 0) == read(1, 0) == {followed: 0, stranger: 0}
    assert read(2, TICKS_A_SECOND) == {followed: 1, stranger: 0}
    # Its share is worked out over all the time it was not asked, not over the last second.
    woken = read(1 + RESTS, TICKS_A_SECOND)
    assert woken == {followed: 0, stranger: pytest.approx(1 / RESTS)}
    # Awake, it is read every time.
    assert read(2 + RESTS, 3 * TICKS_A_SECOND) == {followed: 2, stranger: 2}


def test_a_pid_taken_again_is_another_process(tmp_path: Path) -> None:
    listing = Listing(tmp_path)
    process(tmp_path, 7, "old", 1, 9 * TICKS_A_SECOND, 1, started=1)
    listing.read(0, {7})
    process(tmp_path, 7, "new", 1, TICKS_A_SECOND, 1, started=2)
    assert listing.read(1, {7})[1] == {7: 1}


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


@pytest.mark.parametrize(
    ("data", "sessions"), [("/srv/one", ["s1"]), ("/srv/two", ["s2"]), (None, ["s3"])]
)
def test_the_sessions_of_another_deployment_are_nobodys_here(
    tmp_path: Path, data: str | None, sessions: list[str]
) -> None:
    machine(tmp_path, busy=0, idle=0, received=0)
    for pid, environment in {
        10: f"WOLF_DATA_DIR=/srv/one\0{MARK}=s1\0",
        20: f"{MARK}=s2\0WOLF_DATA_DIR=/srv/two\0",
        30: f"{MARK}=s3\0",
    }.items():
        process(tmp_path, pid, "claude", 1, ticks=0, pages=10)
        write(tmp_path / f"proc/{pid}/environ", environment)
    reading = Machine({}, None, wolf=WOLF, root=tmp_path, data=data).read({})
    assert [load.session for load in reading.sessions] == sessions
    # Still listed among the processes of the machine, as anybody else's.
    assert len(reading.processes) == 3


def test_a_second_reading_tells_what_the_machine_and_each_session_did_since_the_first(
    tmp_path: Path,
) -> None:
    clock = Clock()
    machine(tmp_path, busy=100, idle=900, received=0)
    process(tmp_path, WOLF, "uvicorn", 1, ticks=0, pages=10)
    process(tmp_path, 10, "claude", WOLF, ticks=0, pages=10, mark="s1")
    process(tmp_path, 11, "blender", 10, ticks=0, pages=100)
    reader = Machine({}, None, wolf=WOLF, root=tmp_path, clock=clock)
    first = reader.read({})
    assert first.cpu.used == 0
    assert all(load.cpu == 0 for load in first.processes)

    clock.now = 2.0
    machine(tmp_path, busy=600, idle=1400, received=4000)
    process(tmp_path, 11, "blender", 10, ticks=3 * 2 * TICKS_A_SECOND, pages=100)
    # Started between the two readings: every tick it spent was spent since the first.
    process(tmp_path, 12, "ffmpeg", 11, ticks=TICKS_A_SECOND, pages=50)
    reading = reader.read({})

    assert reading.cpu.used == pytest.approx(500 / 1000)
    assert reading.cpu.cores == [1.0]
    # The loopback is the machine talking to itself, not traffic.
    assert reading.traffic.received == 2000
    assert reading.processes[0].name == "blender"
    assert reading.processes[0].cpu == pytest.approx(3.0)
    assert reading.processes[0].session == "s1"
    assert reading.processes[0].command == "blender --fast"
    [session] = reading.sessions
    assert session.session == "s1"
    assert session.processes == 3
    assert session.cpu == pytest.approx(3.5)
    assert session.busiest == "blender"
    assert {load.name: load.wolf for load in reading.processes}["uvicorn"]


def test_a_machine_at_rest_lists_its_largest_processes_and_not_whatever_just_started(
    tmp_path: Path,
) -> None:
    machine(tmp_path, busy=0, idle=0, received=0)
    for pid in range(100, 120):
        process(tmp_path, pid, f"p{pid}", 1, ticks=0, pages=200 - pid)
    reading = Machine({}, None, wolf=WOLF, root=tmp_path).read({})
    assert [load.pid for load in reading.processes] == list(range(100, 100 + LISTED))


def test_the_group_of_the_deployment_tells_its_cpu_and_what_the_kernel_ended(
    tmp_path: Path,
) -> None:
    clock, group = Clock(), tmp_path / "group"
    write(group / "memory.max", "1000\n")
    write(group / "memory.stat", "anon 900\nfile 50\n")
    write(group / "memory.events", "oom 1\noom_kill 2\n")
    write(group / "cpu.stat", "usage_usec 1000000\n")
    reader = Machine({}, group, wolf=WOLF, root=tmp_path, clock=clock)
    reader.read({})
    clock.now = 1.0
    write(group / "cpu.stat", "usage_usec 2500000\n")
    reading = reader.read({}).group
    assert reading is not None
    assert (reading.memory, reading.limit, reading.oom_kills) == (900, 1000, 2)
    assert reading.cpu == pytest.approx(1.5)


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


def test_nvidia_smi_is_read_with_what_it_cannot_tell_left_unknown() -> None:
    answer = (
        "NVIDIA GeForce RTX 4090, 87, 20480, 24564, 71, 402.5\n"
        "Tesla T4, [N/A], 0, 15360, 40, [N/A]\n"
    )
    rtx, tesla = devices.nvidia(answer)
    assert (rtx.busy, rtx.memory_used, rtx.power) == (0.87, 20480 * 2**20, 402.5)
    assert (tesla.busy, tesla.power) == (None, None)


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


def gpu_client(root: Path, pid: int, fd: int, client: int, nanoseconds: int) -> None:
    (root / f"proc/{pid}/fd").mkdir(parents=True, exist_ok=True)
    link = root / f"proc/{pid}/fd/{fd}"
    if not link.is_symlink():
        link.symlink_to("/dev/dri/renderD128")
    write(
        root / f"proc/{pid}/fdinfo/{fd}",
        f"drm-driver:\tamdgpu\ndrm-client-id:\t{client}\ndrm-pdev:\t0000:05:00.0\n"
        f"drm-engine-gfx:\t{nanoseconds} ns\ndrm-engine-capacity-gfx:\t4\n",
    )


def test_gpu_time_counts_for_the_process_and_its_session_and_a_shared_client_once(
    tmp_path: Path,
) -> None:
    clock = Clock()
    machine(tmp_path, busy=0, idle=0, received=0)
    process(tmp_path, 10, "blender", WOLF, ticks=0, pages=1, mark="s1")
    process(tmp_path, 9, "worker", 10, ticks=0, pages=1, started=8)
    gpu_client(tmp_path, 10, 5, client=7, nanoseconds=0)
    # The same client, handed to a child: its time is the parent's, not counted twice.
    gpu_client(tmp_path, 9, 3, client=7, nanoseconds=0)
    reader = Machine({}, None, wolf=WOLF, root=tmp_path, clock=clock)
    reader.read({})
    clock.now = 2.0
    gpu_client(tmp_path, 10, 5, client=7, nanoseconds=1_500_000_000)
    gpu_client(tmp_path, 9, 3, client=7, nanoseconds=1_500_000_000)
    reading = reader.read({})
    shares = {load.name: load.gpu for load in reading.processes}
    assert shares["blender"] == pytest.approx(0.75)
    assert not shares["worker"]
    assert reading.sessions[0].gpu == pytest.approx(0.75)


class Counted:
    """A machine that says how many times it was read."""

    def __init__(self, tmp_path: Path) -> None:
        machine(tmp_path, busy=0, idle=0, received=0)
        self.reads = 0
        self._machine = Machine({}, None, wolf=WOLF, root=tmp_path)

    def read(self, roots: Mapping[int, str]) -> MachineReading:
        self.reads += 1
        return self._machine.read(roots)


async def test_the_machine_is_read_while_somebody_watches_and_never_after(tmp_path: Path) -> None:
    counted = Counted(tmp_path)
    watch = Watch(lambda: cast(Machine, counted), dict, every=0.01)
    with watch.watch() as one, watch.watch() as other:
        await asyncio.wait_for(one.get(), 2)
        await asyncio.wait_for(other.get(), 2)
    await asyncio.sleep(0.05)
    left = counted.reads
    await asyncio.sleep(0.1)
    assert counted.reads == left


async def test_a_watcher_slow_to_take_gets_the_newest_reading_not_a_queue(tmp_path: Path) -> None:
    watch = Watch(lambda: cast(Machine, Counted(tmp_path)), dict, every=0.01)
    with watch.watch() as slow:
        await asyncio.sleep(0.4)
        assert slow.qsize() == 1


async def test_the_machine_is_read_as_often_as_the_most_eager_watcher_asks(tmp_path: Path) -> None:
    counted = Counted(tmp_path)
    watch = Watch(lambda: cast(Machine, counted), dict, every=0.01)
    with watch.watch(every=60) as calm:
        await asyncio.wait_for(calm.get(), 2)
        read = counted.reads
        await asyncio.sleep(0.1)
        assert counted.reads == read
        with watch.watch(every=60) as late:
            assert late.qsize() == 1
        with watch.watch(every=0.01) as eager:
            for _ in range(3):
                await asyncio.wait_for(eager.get(), 2)
        assert counted.reads >= read + 2


def test_the_machine_streams_to_whoever_is_logged_in(client: TestClient) -> None:
    with client.websocket_connect("/machine") as socket:
        reading = MachineReading.model_validate_json(socket.receive_text())
    assert reading.process_count > 0


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="no /proc to read")
async def test_what_a_person_runs_in_the_terminal_of_a_session_counts_for_it(
    tmp_path: Path,
) -> None:
    terminals = Terminals({"PATH": os.environ["PATH"], "HOME": "/"}, ("bash", "--norc", "-i"))
    shell = await terminals.open("s1", tmp_path)
    try:
        shell.write(b"sleep 30 &\n")
        reader, held = Machine({}, None), 0
        for _ in range(50):
            sessions = {load.session: load for load in reader.read(terminals.shells()).sessions}
            if (held := sessions["s1"].processes if "s1" in sessions else 0) == 2:
                break
            await asyncio.sleep(0.1)
        # The shell, and what it started.
        assert held == 2
    finally:
        await terminals.close_all()
