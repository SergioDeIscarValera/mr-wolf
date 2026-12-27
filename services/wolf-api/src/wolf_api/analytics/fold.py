"""A session's frames, folded into what it did: its turns, tools, files and pull requests."""

import re
from bisect import bisect_right
from pathlib import PurePath
from typing import Any, Literal, get_args

from pydantic import BaseModel

from wolf_contracts.api import FileTouch, PullRecord, SessionRecord, ToolUse, TurnRecord

WRITES, EDITS = {"Write"}, {"Edit", "MultiEdit", "NotebookEdit"}
PULL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")

type Sender = Literal["person", "job", "session", "restart"]
type Outcome = Literal["completed", "cancelled", "failed", "refused"]
OUTCOMES: tuple[Outcome, ...] = get_args(Outcome.__value__)


def hour_of(at: float) -> int:
    return int(at) // 3600 * 3600


class Asked(BaseModel):
    at: float
    sender: Sender
    tools: int = 0
    person: str = ""


class Called(BaseModel):
    """A tool call waiting for its result: when it was made, and whether it opens a pull request."""

    tool: str
    hour: int
    pull: bool


class Folded(BaseModel):
    """What one session did, up to `offset` bytes into its frames."""

    session: SessionRecord
    offset: int = 0
    model: str = ""
    asked: Asked | None = None
    called: dict[str, Called] = {}
    turns: list[TurnRecord] = []
    pulls: list[PullRecord] = []
    # Calls and errors, by `hour tool`; written and edited, by `hour extension`.
    tools: dict[str, list[int]] = {}
    files: dict[str, list[int]] = {}
    # The engine sessions it ran on, and who had it work from each moment on.
    engines: list[str] = []
    askers: list[tuple[float, str]] = []
    # Who said each prompt that waits behind the work, by its id: theirs once it is taken in.
    waiting: dict[str, str] = {}

    def add(self, frame: dict[str, Any]) -> None:
        event, at = frame.get("event") or {}, frame.get("at")
        match event.get("type"):
            case "session.started":
                self.model = event.get("model") or self.model
                if (engine := event.get("session_id")) and engine not in self.engines:
                    self.engines.append(engine)
            case "context" if event.get("parent") is None:
                self.model = event.get("model") or self.model
            case "prompt" if at is not None:
                self._ask(at, event)
            case "prompt.taken" if at is not None:
                if (person := self.waiting.pop(str(event.get("prompt_id")), None)) is not None:
                    self._works_for(at, person)
            case "turn.finished" if at is not None and self.asked is not None:
                self._finish(at, event.get("outcome"))
            case "tool.call" if at is not None:
                self._call(hour_of(at), event)
            case "tool.result":
                self._result(at, event)

    def person_at(self, at: float) -> str:
        """Who had it work at that moment, if it was noted."""
        before = bisect_right(self.askers, at, key=lambda asker: asker[0])
        return self.askers[before - 1][1] if before else ""

    def _ask(self, at: float, prompt: dict[str, Any]) -> None:
        person = prompt.get("author") or ""
        if prompt.get("queued"):
            self.waiting[str(prompt.get("id"))] = person
        else:
            self._works_for(at, person)
        if self.asked is None:
            self.asked = Asked(at=at, sender=_sender(prompt), person=person)

    def _works_for(self, at: float, person: str) -> None:
        if not self.askers or self.askers[-1][1] != person:
            self.askers.append((at, person))

    def _finish(self, at: float, outcome: str | None) -> None:
        assert self.asked is not None
        self.turns.append(
            TurnRecord(
                session=self.session.id,
                project=self.session.project,
                model=self.model,
                at=self.asked.at,
                seconds=max(0.0, at - self.asked.at),
                outcome=next((known for known in OUTCOMES if known == outcome), "failed"),
                tools=self.asked.tools,
                sender=self.asked.sender,
                person=self.asked.person,
            )
        )
        self.asked = None

    def _call(self, hour: int, event: dict[str, Any]) -> None:
        tool, given = str(event.get("tool", "")), event.get("input") or {}
        if self.asked is not None:
            self.asked.tools += 1
        _tally(self.tools, f"{hour} {tool}", 0)
        if tool in WRITES | EDITS:
            path = str(given.get("file_path") or given.get("notebook_path") or "")
            _tally(self.files, f"{hour} {PurePath(path).suffix[1:].lower()}", tool in EDITS)
        pull = tool == "Bash" and "gh pr create" in str(given.get("command", ""))
        self.called[str(event.get("call_id"))] = Called(tool=tool, hour=hour, pull=pull)

    def _result(self, at: float | None, event: dict[str, Any]) -> None:
        called = self.called.pop(str(event.get("call_id")), None)
        if called is None:
            return
        if event.get("is_error"):
            self.tools[f"{called.hour} {called.tool}"][1] += 1
        elif called.pull and at is not None and (url := PULL.search(event.get("output", ""))):
            self.pulls.append(
                PullRecord(session=self.session.id, project=self.session.project, at=at, url=url[0])
            )

    def tool_uses(self) -> list[ToolUse]:
        return [
            ToolUse(hour=int(hour), project=self.session.project, tool=tool, calls=n, errors=e)
            for hour, tool, (n, e) in _keyed(self.tools)
        ]

    def file_touches(self) -> list[FileTouch]:
        return [
            FileTouch(
                hour=int(hour), project=self.session.project, extension=ext, written=w, edited=e
            )
            for hour, ext, (w, e) in _keyed(self.files)
        ]


def _sender(prompt: dict[str, Any]) -> Sender:
    if prompt.get("job"):
        return "job"
    if prompt.get("restart"):
        return "restart"
    return "session" if prompt.get("sender") else "person"


def _tally(counts: dict[str, list[int]], key: str, slot: int) -> None:
    counts.setdefault(key, [0, 0])[slot] += 1


def _keyed(counts: dict[str, list[int]]) -> list[tuple[str, str, list[int]]]:
    keyed = []
    for key, value in counts.items():
        hour, _, name = key.partition(" ")
        keyed.append((hour, name, value))
    return keyed
