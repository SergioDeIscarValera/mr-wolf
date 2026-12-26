"""What is worth telling a person who is not looking, and when."""

import asyncio
import shutil
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from wolf_api.people.sharing import Sharing
from wolf_api.push.devices import Devices
from wolf_api.push.post import Post, deliver, over_https
from wolf_api.sessions import Entry, LiveSession
from wolf_contracts.api import Device, Notice, Topic
from wolf_contracts.engine import (
    ADMIN,
    PermissionRequest,
    Prompt,
    QuestionRequest,
    Text,
    TurnFinished,
)

# As much as a phone shows of a notice, and well under what a push may carry.
SHORT = 240
MARKS = str.maketrans("", "", "*`#>")
# How often the disk is looked at, in seconds; how full it is told of, and told of again only
# after it was under the second.
DISK_EVERY = 600
DISK_FULL, DISK_CALM = 0.9, 0.85


def shortened(text: str) -> str:
    """The start of what was said, with no marks of Markdown, cut at a word."""
    plain = " ".join(text.translate(MARKS).split())
    return plain if len(plain) <= SHORT else plain[:SHORT].rsplit(" ", 1)[0] + "…"


def _wanted(request: PermissionRequest) -> str:
    """What a tool asks leave for: the first thing it was given, a command or a file."""
    given: dict[str, Any] = request.input
    first = next((value for value in given.values() if isinstance(value, str)), "")
    return f"{request.tool}: {first}" if first else request.tool


@dataclass
class _Turn:
    job: bool = False
    said: str = ""


@dataclass(frozen=True)
class _Held:
    topic: Topic
    notice: Notice
    at: float


class Herald:
    def __init__(self, devices: Devices, post: Post = over_https) -> None:
        self.devices, self._post = devices, post
        # Who sees each session. None: everybody.
        self.sharing: Sharing | None = None
        self._turns: dict[str, _Turn] = {}
        # How many pages show each session to somebody who is there.
        self._eyes = Counter[str]()
        # What a session said with somebody there, who may not have seen it.
        self._held: dict[str, _Held] = {}
        self._going: set[asyncio.Task[None]] = set()

    def hear(self, session: LiveSession, entry: Entry) -> None:
        """Takes each thing a session records."""
        turn = self._turns.setdefault(session.id, _Turn())
        if isinstance(entry, Prompt):
            turn.job, turn.said = entry.job, ""
        elif isinstance(entry, Text) and entry.parent is None:
            turn.said = entry.text
        elif isinstance(entry, QuestionRequest):
            self._news(session, "waiting", "question", entry.questions[0].question)
        elif isinstance(entry, PermissionRequest):
            self._news(session, "waiting", "permission", _wanted(entry))
        elif isinstance(entry, TurnFinished):
            self._ended(session, entry, self._turns.pop(session.id))

    def look(self, session: LiveSession, on: bool, idle: float = 0) -> None:
        """Somebody is there to see the session, or is no longer; `idle` says for how long they
        had given no sign of being there."""
        self._eyes[session.id] += 1 if on else -1
        if self._eyes[session.id] > 0:
            return
        del self._eyes[session.id]
        held = self._held.pop(session.id, None)
        if held is None:
            return
        # An answer still owed is told, seen or not. Anything else, when nobody saw it.
        if session.info.waiting or (held.topic != "waiting" and time.monotonic() - held.at < idle):
            self._tell(held.topic, held.notice, session)

    def greet(self, name: str, device: Device) -> None:
        """The first notice of a device: the proof that they reach it."""
        self._send(name, device, Notice(kind="hello"))

    async def watch(self, *places: Path) -> None:
        """Tells when a disk of these places is nearly full, once each time it gets there."""
        told = False
        while True:
            used = max(disk.used / disk.total for disk in map(shutil.disk_usage, places))
            if used >= DISK_FULL and not told:
                self._tell("machine", Notice(kind="disk", text=f"{used:.0%}"))
            told = used >= (DISK_CALM if told else DISK_FULL)
            await asyncio.sleep(DISK_EVERY)

    def _ended(self, session: LiveSession, end: TurnFinished, turn: _Turn) -> None:
        self._held.pop(session.id, None)
        topic: Topic = "jobs" if turn.job else "finished"
        if end.outcome == "completed":
            # Not while it goes on with what was said to it meanwhile, nor when another session
            # is who it answered.
            if not session.working and not session.answering:
                self._news(session, topic, "finished", turn.said)
        elif end.outcome != "cancelled" or end.detail:
            self._news(session, topic, "failed", end.detail or "")

    def _news(self, session: LiveSession, topic: Topic, kind: Any, text: str) -> None:
        notice = Notice(
            kind=kind,
            text=shortened(text),
            session=session.id,
            project=session.project,
            title=session.title,
        )
        if self._eyes[session.id] > 0:
            self._held[session.id] = _Held(topic, notice, time.monotonic())
        else:
            self._tell(topic, notice, session)

    def _concerns(self, person: str, session: LiveSession | None) -> bool:
        """The machine is the business of whoever runs it; a session, of those who opened it and
        still see it."""
        if session is None:
            return person == ADMIN
        if self.sharing is None:
            return True
        seen = self.sharing.sees(person, session.project, session.owner)
        return seen and session.followed_by(person)

    def _tell(self, topic: Topic, notice: Notice, session: LiveSession | None = None) -> None:
        told = self.devices.telling(topic, notice.session, lambda one: self._concerns(one, session))
        for name, device in told.items():
            self._send(name, device, notice)

    def _send(self, name: str, device: Device, notice: Notice) -> None:
        going = asyncio.create_task(deliver(self.devices, name, device, notice, self._post))
        self._going.add(going)
        going.add_done_callback(self._going.discard)
