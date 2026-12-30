import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from wolf_agent import stand_in

# A tool server that notes each start and what it hears. What it lists and does is in its settings.
SERVER = """
import json, os, signal, sys
from pathlib import Path

here = Path(sys.argv[1])
settings = json.loads((here / "settings.json").read_text())
if settings.get("stubborn"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
with (here / "starts").open("a") as starts:
    starts.write(f"{os.getpid()}\\n")

def say(**message):
    print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)

held = []
for line in sys.stdin:
    message = json.loads(line)
    with (here / "heard").open("a") as heard:
        heard.write(message.get("method", "an answer") + "\\n")
    match message.get("method"):
        case "initialize":
            say(id=message["id"], result={"capabilities": settings["capabilities"]})
        case "notifications/initialized" if settings.get("asks"):
            say(id="roots", method="roots/list")
        case None:
            settings["asks"] = False
            for call in held:
                say(id=call["id"], result={"echo": call["params"]})
        case "tools/call" if settings.get("asks"):
            held.append(message)
        case "subscriptions/listen" if settings.get("closes"):
            say(id=message["id"], result={})
        case "subscriptions/listen":
            mark = {"io.modelcontextprotocol/subscriptionId": message["id"]}
            params = {"_meta": mark, "notifications": message["params"]["notifications"]}
            say(method="notifications/subscriptions/acknowledged", params=params)
        case "tools/list":
            say(id=message["id"], result={"tools": settings["tools"]})
        case "tools/call":
            say(id=message["id"], result={"echo": message["params"]})
"""
STANDING_IN = (sys.executable, "-I", "-S", stand_in.__file__)
IMPATIENT = f"""
import sys
sys.path.insert(0, {str(Path(stand_in.__file__).parent)!r})
import stand_in
stand_in.QUIET = 0.2
sys.exit(stand_in.main(*sys.argv[1:]))
"""
# Its signals come to a thread of its own, so none interrupts what the other one waits for.
UNINTERRUPTED = f"""
import signal, sys, threading, time
sys.path.insert(0, {str(Path(stand_in.__file__).parent)!r})
import stand_in
threading.Thread(target=time.sleep, args=(60,), daemon=True).start()
signal.pthread_sigmask(signal.SIG_BLOCK, {{signal.SIGTERM}})
sys.exit(stand_in.main(*sys.argv[1:]))
"""
OPENING: list[dict[str, Any]] = [
    {"id": 0, "method": "initialize", "params": {"clientInfo": {"name": "cli"}}},
    {"method": "notifications/initialized"},
    {"id": 1, "method": "tools/list"},
]
CALL: dict[str, Any] = {"id": 2, "method": "tools/call", "params": {"name": "weigh"}}


def subscribed(subscription: str) -> list[dict[str, Any]]:
    """An opening as of the 2026-07-28 revision."""
    listen = {"method": "subscriptions/listen", "params": {"notifications": {"tools": True}}}
    return [{"id": subscription, **listen}, {"id": 1, "method": "tools/list"}]


class Setup:
    """A server, and the sessions that open it through what stands in for it."""

    def __init__(self, directory: Path) -> None:
        self.directory, self.records = directory, directory / "records"
        self.script = directory / "server.py"
        self.script.write_text(SERVER)
        self.standing_in: tuple[str, ...] = STANDING_IN
        self.running: list[subprocess.Popen[bytes]] = []
        self.serve()

    def serve(self, *tools: str, capabilities: dict[str, Any] | None = None, **does: bool) -> None:
        settings = {"tools": tools or ["weigh"], "capabilities": capabilities or {}, **does}
        (self.directory / "settings.json").write_text(json.dumps(settings))

    def open(self, **variables: str) -> Session:
        process = subprocess.Popen(  # noqa: S603
            [
                *self.standing_in,
                *(str(self.records), sys.executable, "-I", self.script, self.directory),
            ],
            env={**os.environ, **variables},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.running.append(process)
        return Session(process)

    @property
    def starts(self) -> list[int]:
        noted = self.directory / "starts"
        return [int(line) for line in noted.read_text().split()] if noted.exists() else []

    @property
    def heard(self) -> list[str]:
        return (self.directory / "heard").read_text().splitlines()


class Session:
    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self.process = process

    def say(self, *messages: dict[str, Any]) -> None:
        assert self.process.stdin
        for message in messages:
            self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.process.stdin.flush()

    def hears(self, count: int = 1) -> list[dict[str, Any]]:
        assert self.process.stdout
        return [json.loads(self.process.stdout.readline()) for _ in range(count)]

    def leaves(self) -> bytes:
        """Hangs up and returns whatever else was said."""
        return self.process.communicate(timeout=10)[0]


@pytest.fixture
def setup(tmp_path: Path) -> Iterator[Setup]:
    setup = Setup(tmp_path)
    yield setup
    for process in setup.running:
        process.kill()
        process.communicate()


def opened(setup: Setup, **variables: str) -> Session:
    session = setup.open(**variables)
    session.say(*OPENING)
    return session


def test_a_session_that_calls_nothing_hears_the_same_and_starts_no_server(setup: Setup) -> None:
    first = opened(setup)
    said = first.hears(2)
    assert first.leaves() == b""

    second = opened(setup)

    assert second.hears(2) == said
    assert second.leaves() == b""
    assert len(setup.starts) == 1


def test_a_call_starts_the_server_which_hears_the_whole_session_in_order(setup: Setup) -> None:
    opened(setup).leaves()
    (setup.directory / "heard").unlink()
    session = opened(setup)
    session.hears(2)

    session.say(CALL)

    assert session.hears() == [{"jsonrpc": "2.0", "id": 2, "result": {"echo": CALL["params"]}}]
    assert setup.heard == [message["method"] for message in [*OPENING, CALL]]
    assert session.leaves() == b""


def test_a_list_that_changed_is_told_and_is_what_the_next_session_hears(setup: Setup) -> None:
    opened(setup).leaves()
    setup.serve("weigh", "measure")
    session = opened(setup)
    session.hears(2)

    session.say(CALL)

    assert session.hears(2)[0]["method"] == "notifications/tools/list_changed"
    session.leaves()
    assert opened(setup).hears(2)[1]["result"] == {"tools": ["weigh", "measure"]}
    assert len(setup.starts) == 2


def running(process: int) -> bool:
    try:
        os.kill(process, 0)
    except ProcessLookupError:
        return False
    return True


def gone(process: int) -> bool:
    deadline = time.monotonic() + 5
    while running(process) and time.monotonic() < deadline:
        time.sleep(0.02)
    return not running(process)


@pytest.fixture
def impatient(setup: Setup) -> Setup:
    setup.standing_in = (sys.executable, "-I", "-S", "-c", IMPATIENT)
    return setup


@pytest.mark.parametrize("stubborn", [False, True])
def test_a_server_that_only_told_what_it_answers_is_let_go_until_a_call(
    impatient: Setup, stubborn: bool
) -> None:
    impatient.serve(stubborn=stubborn)
    session = opened(impatient)
    session.hears(2)
    assert gone(impatient.starts[0])
    (impatient.directory / "heard").unlink()

    session.say(CALL)

    assert session.hears()[0]["result"] == {"echo": CALL["params"]}
    assert impatient.heard == [message["method"] for message in [*OPENING, CALL]]
    assert session.leaves() == b""
    assert len(impatient.starts) == 2


@pytest.mark.parametrize(
    ("does", "says", "hears"),
    [
        ({}, [CALL], 3),
        ({"asks": True}, [], 3),
        ({"capabilities": {"experimental": {"claude/channel": {}}}}, [], 2),
    ],
    ids=["was called", "spoke first", "may speak first"],
)
def test_a_server_that_may_be_at_something_is_not_let_go(
    impatient: Setup, does: dict[str, Any], says: list[dict[str, Any]], hears: int
) -> None:
    impatient.serve(**does)
    session = opened(impatient)
    session.say(*says)
    session.hears(hears)
    time.sleep(1)
    assert running(impatient.starts[0])


def test_a_subscription_is_answered_under_its_own_name_and_once(setup: Setup) -> None:
    for subscription in ("listen:0", "listen:1"):
        session = setup.open()
        session.say(*subscribed(subscription))
        answer, _ = session.hears(2)
        mark = {"io.modelcontextprotocol/subscriptionId": subscription}
        assert answer["params"] == {"_meta": mark, "notifications": {"tools": True}}
    assert len(setup.starts) == 1
    setup.serve("weigh", "measure")

    session.say(CALL)

    changed, called = session.hears(2)
    assert changed["method"] == "notifications/tools/list_changed"
    assert changed["params"] == {"_meta": mark}
    assert called["id"] == CALL["id"]
    assert session.leaves() == b""


def test_a_subscription_the_server_ends_at_once_is_ended_in_its_place(setup: Setup) -> None:
    setup.serve(closes=True)
    for _ in range(2):
        session = setup.open()
        session.say(*subscribed("listen:0"))
        assert session.hears(2)[0] == {"jsonrpc": "2.0", "id": "listen:0", "result": {}}
    assert len(setup.starts) == 1


def test_a_server_that_asks_as_it_starts_gets_its_answer(setup: Setup) -> None:
    opened(setup).leaves()
    setup.serve(asks=True)
    session = opened(setup)
    session.hears(2)

    session.say(CALL)
    assert session.hears()[0]["method"] == "roots/list"
    session.say({"id": "roots", "result": {"roots": []}})

    assert session.hears()[0]["id"] == 2


def test_more_than_a_pipe_holds_goes_both_ways(setup: Setup) -> None:
    session = opened(setup)
    session.hears(2)
    heavy = {**CALL, "params": {"text": "x" * 1_000_000}}

    # As the CLI does: it reads while it writes.
    with ThreadPoolExecutor(1) as speaking:
        speaking.submit(session.say, heavy, heavy, heavy)
        said = session.hears(3)

    assert all(answer["result"]["echo"] == heavy["params"] for answer in said)


def test_a_server_that_may_speak_first_starts_with_every_session(setup: Setup) -> None:
    setup.serve(capabilities={"experimental": {"claude/channel": {}}})
    for _ in range(2):
        opened(setup).leaves()
    assert len(setup.starts) == 2


def a_day_later(record: Path) -> None:
    os.utime(record, (0, time.time() - stand_in.FRESH - 1))


def cut_short(record: Path) -> None:
    record.write_text("{")


@pytest.mark.parametrize("spoil", [a_day_later, cut_short])
def test_a_record_that_cannot_be_trusted_starts_the_server(
    setup: Setup, spoil: Callable[[Path], None]
) -> None:
    opened(setup).leaves()
    (record,) = setup.records.iterdir()
    spoil(record)
    opened(setup).leaves()
    assert len(setup.starts) == 2


def test_the_same_command_with_other_variables_is_another_server(setup: Setup) -> None:
    opened(setup, API_TOKEN="one").leaves()  # noqa: S106
    opened(setup, API_TOKEN="two").leaves()  # noqa: S106
    assert len(setup.starts) == 2


@pytest.mark.parametrize("name", ["CLAUDE_CODE_SESSION_ID", "WOLF_SESSION", "INVOCATION_ID"])
def test_another_session_or_a_restart_of_the_service_makes_no_other_server(
    setup: Setup, name: str
) -> None:
    opened(setup, **{name: "one"}).leaves()
    opened(setup, **{name: "two"}).leaves()
    assert len(setup.starts) == 1


def test_only_the_user_reads_the_records(setup: Setup) -> None:
    opened(setup, API_TOKEN="secret-value").leaves()  # noqa: S106
    (record,) = setup.records.iterdir()
    assert (setup.records.stat().st_mode & 0o777, record.stat().st_mode & 0o777) == (0o700, 0o600)
    assert "secret-value" not in record.read_text() + record.name


def test_a_server_that_no_longer_starts_fails_and_is_asked_again(setup: Setup) -> None:
    opened(setup).leaves()
    setup.script.unlink()
    session = opened(setup)
    session.hears(2)

    session.say(CALL)

    assert session.leaves() == b""
    assert session.process.returncode != 0
    assert not list(setup.records.iterdir())


def test_a_command_that_is_not_there_says_so(tmp_path: Path) -> None:
    session = Session(
        subprocess.Popen(  # noqa: S603
            [*STANDING_IN, str(tmp_path), "no-such-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    )
    session.say(*OPENING)
    _, complaint = session.process.communicate(timeout=10)
    assert b"no-such-server: No such file or directory" in complaint
    assert session.process.returncode == 1


def test_a_server_that_will_not_end_goes_with_its_session(setup: Setup) -> None:
    setup.serve(stubborn=True)
    session = opened(setup)
    session.hears(2)

    session.process.send_signal(signal.SIGTERM)

    session.process.wait(timeout=5)
    assert not running(*setup.starts)


def test_a_session_ends_when_told_even_as_its_wait_begins(setup: Setup) -> None:
    setup.standing_in = (sys.executable, "-I", "-S", "-c", UNINTERRUPTED)
    session = opened(setup)
    session.hears(2)

    session.process.send_signal(signal.SIGTERM)

    session.process.wait(timeout=5)
    assert not running(*setup.starts)
