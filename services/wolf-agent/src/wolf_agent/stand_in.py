"""Stands in for a tool server until something is asked of it.

The CLI starts every server of its user with each session, and most sessions call none. This
process takes the place of one: it answers the questions a session opens with by what the server
said the last time, and starts the server at the first thing it has no answer for. From there on
it carries what the two say. A server started only to learn what it answers is let go again.

It runs on its own, once for each server of a session: it imports nothing of the package, and
little else.
"""

import contextlib
import json
import os
import select
import signal
import sys
import time
from collections import deque
from hashlib import sha256

type Message = dict[str, object]

DISCOVER, INITIALIZED = "server/discover", "notifications/initialized"
# A subscription is a question that stays open: a notification that names it is its answer.
LISTEN, LISTENING = "subscriptions/listen", "notifications/subscriptions/acknowledged"
SUBSCRIPTION = "io.modelcontextprotocol/subscriptionId"
# What a session lists of a server, and how the server says that the list is another.
LISTS = {
    "tools/list": "notifications/tools/list_changed",
    "prompts/list": "notifications/prompts/list_changed",
    "resources/list": "notifications/resources/list_changed",
    "resources/templates/list": "notifications/resources/list_changed",
}
OPENING = {DISCOVER, "initialize", LISTEN, *LISTS}
# How long, in seconds, what a server said is taken for what it would say.
FRESH = 24 * 3600
# How long, in seconds, a server nobody called is quiet before it is let go: as long as the CLI
# waits for one, for those that go on loading what they list.
QUIET = 30
# How long, in seconds, a server has to end by itself: less than the CLI gives this process.
ENDING = 0.4
# The variables that tell a process which session it is in, and which start of the service:
# they change nothing of a server.
PASSING = (
    "CLAUDE_CODE_",
    "AI_AGENT",
    "WOLF_SESSION",
    "INVOCATION_ID",
    "JOURNAL_STREAM",
    "SYSTEMD_EXEC_PID",
)
CLIENT_IN, CLIENT_OUT = 0, 1
CHUNK = 1 << 16


def identity(command: list[str]) -> str:
    """Names a server by all that may change what it says. A digest: variables hold secrets."""
    variables = sorted(pair for pair in os.environ.items() if not pair[0].startswith(PASSING))
    return sha256(json.dumps([command, os.getcwd(), variables]).encode()).hexdigest()


def parsed(line: bytes) -> Message:
    try:
        message = json.loads(line)
    except ValueError:
        return {}
    return message if isinstance(message, dict) else {}


def speaks_first(answer: Message) -> bool:
    """Whether a server says it does more than answer, as a channel does."""
    result = answer.get("result")
    capabilities = result.get("capabilities") if isinstance(result, dict) else None
    return isinstance(capabilities, dict) and bool(capabilities.get("experimental"))


def answered(message: Message) -> object:
    """The id of the question a message answers, if it answers one."""
    if message.get("method") != LISTENING:
        return None if "method" in message else message.get("id")
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    return meta.get(SUBSCRIPTION) if isinstance(meta, dict) else None


def write(descriptor: int, data: bytes) -> None:
    while data:
        data = data[os.write(descriptor, data) :]


class Record:
    """What a server answered to the opening of a session, by the question."""

    def __init__(self, directory: str, name: str) -> None:
        self._directory, self._path = directory, os.path.join(directory, name)
        self._answers: dict[str, Message] = {}
        with contextlib.suppress(OSError, ValueError):
            if not self._old(self._path):
                with open(self._path) as file:
                    self._answers = json.load(file)

    def answer(self, question: Message) -> Message | None:
        return self._answers.get(self._key(question))

    def keep(self, question: Message, answer: Message) -> None:
        if speaks_first(answer):
            self.forget()
        elif "error" not in answer or question["method"] == DISCOVER:
            self._answers[self._key(question)] = answer
            # A server runs as well with nothing written down.
            with contextlib.suppress(OSError):
                self._write()

    def forget(self) -> None:
        self._answers = {}
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self._path)

    @staticmethod
    def _key(question: Message) -> str:
        return json.dumps([question["method"], question.get("params")], sort_keys=True)

    @staticmethod
    def _old(path: str) -> bool:
        return time.time() - os.stat(path).st_mtime > FRESH

    def _write(self) -> None:
        os.makedirs(self._directory, mode=0o700, exist_ok=True)
        for name in os.listdir(self._directory):
            with contextlib.suppress(FileNotFoundError):
                if self._old(other := os.path.join(self._directory, name)):
                    os.unlink(other)
        draft = f"{self._path}.{os.getpid()}"
        with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(self._answers, file)
        os.replace(draft, self._path)


class Lines:
    """Whole lines, out of what arrives in pieces."""

    def __init__(self) -> None:
        self._pieces: list[bytes] = []

    def feed(self, piece: bytes) -> list[bytes]:
        head, found, rest = piece.rpartition(b"\n")
        if not found:
            self._pieces.append(piece)
            return []
        whole = b"".join((*self._pieces, head))
        self._pieces = [rest] if rest else []
        return [line + b"\n" for line in whole.split(b"\n")]


class Server:
    """The server itself, once it is started."""

    def __init__(self, command: list[str]) -> None:
        ours, theirs = os.pipe(), os.pipe()
        self.pid = os.posix_spawnp(
            command[0],
            command,
            os.environ,
            file_actions=[
                (os.POSIX_SPAWN_DUP2, ours[0], CLIENT_IN),
                (os.POSIX_SPAWN_DUP2, theirs[1], CLIENT_OUT),
            ],
            # Python ignores it, and what it starts would too.
            setsigdef=[signal.SIGPIPE],
        )
        os.close(ours[0])
        os.close(theirs[1])
        self.input, self.output, self.said = ours[1], theirs[0], Lines()
        # A server that writes before it reads must not hold up whoever reads what it writes.
        os.set_blocking(self.input, False)
        self.unsent = bytearray()
        self._hung_up = False

    def send(self, line: bytes) -> None:
        self.unsent += line

    def flush(self) -> None:
        try:
            del self.unsent[: os.write(self.input, self.unsent)]
        except BlockingIOError:
            pass
        except BrokenPipeError:
            # It is on its way out: the end of its output says so.
            self.unsent.clear()

    def hang_up(self) -> None:
        if not self._hung_up:
            self._hung_up = True
            os.close(self.input)

    def signal(self, number: int) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.kill(self.pid, number)

    def let_go(self) -> None:
        """Ends it as the CLI does: it hangs up, and insists with whoever stays."""
        self.hang_up()
        poll = select.poll()
        poll.register(end := os.pidfd_open(self.pid), select.POLLIN)
        for number in (signal.SIGTERM, signal.SIGKILL):
            if not poll.poll(ENDING * 1000):
                self.signal(number)
        self.ended()
        os.close(end)
        os.close(self.output)

    def ended(self) -> int:
        return abs(os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1]))


class StandIn:
    def __init__(self, command: list[str], record: Record) -> None:
        self._command, self._record = command, record
        self._server: Server | None = None
        # What the client said, while it is no more than the opening and the server only answered.
        self._opening: list[bytes] | None = []
        # What the client said that the server has not been told.
        self._untold: deque[bytes] = deque()
        # What was answered in place of the server, by the id of the question.
        self._answered: dict[object, Message] = {}
        # The questions of the opening the server was put and has not answered, by id.
        self._asked: dict[object, Message] = {}
        # The one already answered in its place that it must answer before it hears more.
        self._awaited: object = None
        # What marks a notification as one the client subscribed to.
        self._mark: Message = {}
        # A signal that comes as the wait begins does not end it: what it writes here does.
        self._woken, self._waker = os.pipe()
        os.set_blocking(self._waker, False)

    def run(self) -> int:
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, self._end)
        signal.signal(signal.SIGALRM, self._kill)
        signal.set_wakeup_fd(self._waker)
        from_client = Lines()
        listening = True
        while True:
            idle = listening and self._not_needed()
            ready = self._ready(listening, QUIET if idle else None)
            if not ready:
                self._let_go()
            for descriptor in ready:
                if self._server and descriptor == self._server.input:
                    self._server.flush()
                    continue
                piece = os.read(descriptor, CHUNK)
                if descriptor == self._woken:
                    continue
                if descriptor == CLIENT_IN:
                    listening = bool(piece)
                    for line in from_client.feed(piece):
                        self._hear_client(line)
                elif piece:
                    assert self._server is not None
                    for line in self._server.said.feed(piece):
                        self._hear_server(line)
                else:
                    return self._over()
            if not listening:
                if self._server is None:
                    return 0
                if not self._server.unsent and not self._untold:
                    self._server.hang_up()

    def _ready(self, listening: bool, patience: float | None) -> list[int]:
        poll = select.poll()
        poll.register(self._woken, select.POLLIN)
        if listening:
            poll.register(CLIENT_IN, select.POLLIN)
        if self._server is not None:
            poll.register(self._server.output, select.POLLIN)
            if self._server.unsent:
                poll.register(self._server.input, select.POLLOUT)
        return [descriptor for descriptor, _ in poll.poll(patience and patience * 1000)]

    def _not_needed(self) -> bool:
        """Whether the record could have answered all the server was asked."""
        if self._server is None or self._opening is None or self._asked or self._untold:
            return False
        return all(
            message["method"] == INITIALIZED or self._record.answer(message) is not None
            for message in map(parsed, self._opening)
        )

    def _let_go(self) -> None:
        """Back to standing in: the next server is told the opening again."""
        assert self._server is not None and self._opening is not None
        for message in map(parsed, self._opening):
            if (answer := self._record.answer(message)) is not None:
                self._answered[message["id"]] = answer
        self._untold.extend(self._opening)
        server, self._server = self._server, None
        server.let_go()

    def _hear_client(self, line: bytes) -> None:
        message = parsed(line)
        if message.get("method") not in {INITIALIZED, *OPENING}:
            self._opening = None
        elif self._opening is not None:
            self._opening.append(line)
        if message.get("method") == LISTEN:
            self._mark = {"_meta": {SUBSCRIPTION: message["id"]}}
        if self._server is None:
            if self._stands_in(message):
                self._untold.append(line)
                return
            self._server = Server(self._command)
        if "method" in message:
            self._untold.append(line)
            self._tell()
        else:
            # An answer to the server, which may be waiting for it to go on.
            self._server.send(line)

    def _stands_in(self, message: Message) -> bool:
        """Answers in place of the server. Whether it could."""
        if message.get("method") == INITIALIZED:
            return True
        if message.get("method") not in OPENING:
            return False
        answer = self._record.answer(message)
        if answer is None:
            return False
        self._answered[message["id"]] = answer
        if "params" in answer:
            self._notify(LISTENING, answer["params"])
        else:
            self._say({"id": message["id"], **answer})
        return True

    def _notify(self, method: str, params: object = None) -> None:
        params = {**(params if isinstance(params, dict) else {}), **self._mark}
        self._say({"method": method, **({"params": params} if params else {})})

    def _say(self, message: Message) -> None:
        write(CLIENT_OUT, json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")

    def _tell(self) -> None:
        """Tells the server what the client said, as fast as the client could have."""
        assert self._server is not None
        while self._untold and self._awaited is None:
            line = self._untold.popleft()
            message = parsed(line)
            if message.get("method") in OPENING:
                self._asked[message["id"]] = message
                if message["id"] in self._answered:
                    self._awaited = message["id"]
            self._server.send(line)

    def _hear_server(self, line: bytes) -> None:
        message = parsed(line) if self._asked else {}
        if (asked := answered(message)) not in self._asked:
            self._opening = None
            write(CLIENT_OUT, line)
            return
        question = self._asked.pop(asked)
        parts = ("result", "error", "params")
        answer: Message = {part: message[part] for part in parts if part in message}
        self._record.keep(question, answer)
        said = self._answered.pop(asked, None)
        if said is None:
            write(CLIENT_OUT, line)
            return
        changed = LISTS.get(str(question["method"]))
        if changed and answer != said:
            self._notify(changed)
        self._awaited = None
        self._tell()

    def _over(self) -> int:
        assert self._server is not None
        if self._asked:
            # It did not get to say again what is on record: the next session asks it.
            self._record.forget()
        return self._server.ended()

    def _end(self, number: int, _frame: object) -> None:
        if self._server is None:
            os._exit(0)
        self._server.signal(number)
        if not signal.getitimer(signal.ITIMER_REAL)[0]:
            signal.setitimer(signal.ITIMER_REAL, ENDING)

    def _kill(self, _number: int, _frame: object) -> None:
        if self._server is not None:
            self._server.signal(signal.SIGKILL)


def main(directory: str, *command: str) -> int:
    server = list(command)
    record = Record(directory, identity(server))
    try:
        return StandIn(server, record).run()
    except OSError as error:
        record.forget()
        print(f"{server[0]}: {error.strerror}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
