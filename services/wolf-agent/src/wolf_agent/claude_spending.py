"""What the sessions of the SDK spent, as the CLI wrote it down in its transcripts."""

import json
import os
import re
import threading
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
from pydantic import BaseModel, RootModel, ValidationError

from wolf_agent.engine import AskedBy, nobody_else
from wolf_contracts import engine as wire
from wolf_contracts.engine import ADMIN

# Each reply of the model is a line of this type; one that only quotes it is parsed and let go.
REPLY = b'"type":"assistant"'
# What the CLI writes when it answers for the model without asking it.
SYNTHETIC = "<synthetic>"
PATTERNS = ("*/*.jsonl", "*/*/subagents/*.jsonl")
# The id of a reply comes before what it says, where the same words could come again.
ID = re.compile(rb'"message":\{[^{}\[\]]*?"id":"([^"]+)"')
# The CLI cuts the name of a directory of transcripts here, and adds a mark to it.
LONGEST = 200

# Where, when, on which model and for whom.
type Bucket = tuple[str, int, str, str]


def transcripts_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


class _Transcript(BaseModel):
    inode: int = 0
    offset: int = 0
    # The replies counted here: one is counted once, wherever it is copied.
    replies: set[str] = set()
    # Replies, input, output, cache read and cache write, by `hour model person directory`.
    spent: dict[str, list[int]] = {}


class _Kept(RootModel[dict[str, _Transcript]]):
    """Every transcript read, by where it is under the root."""


def _counted(
    entry: dict[str, Any], asked_by: Callable[[float], str]
) -> tuple[str, Bucket, list[int]] | None:
    """The id of a reply of a session the SDK started, where and when it was given, and its
    tokens. None for anything else: the person's own CLI says `cli`."""
    message = entry.get("message") or {}
    model, cwd = message.get("model"), entry.get("cwd")
    if entry.get("type") != "assistant" or not model or model == SYNTHETIC or not cwd:
        return None
    if not str(entry.get("entrypoint", "")).startswith("sdk"):
        return None
    try:
        at = datetime.fromisoformat(entry["timestamp"]).timestamp()
    except KeyError, TypeError, ValueError:
        return None
    usage = message.get("usage") or {}
    tokens = [
        1,
        usage.get("input_tokens") or 0,
        usage.get("output_tokens") or 0,
        usage.get("cache_read_input_tokens") or 0,
        usage.get("cache_creation_input_tokens") or 0,
    ]
    bucket = cwd, int(at) // 3600 * 3600, model, asked_by(at)
    return str(message.get("id") or entry.get("uuid")), bucket, tokens


def _bucket(kept: str) -> Bucket:
    hour, model, rest = kept.split(" ", 2)
    # Before there were people the directory, which is absolute, came right after the model.
    person, cwd = (ADMIN, rest) if rest.startswith("/") else rest.split(" ", 1)
    return cwd, int(hour), model, person


class Transcripts:
    """Reads each transcript once, and then only what was added to it.

    A reply is counted once wherever it is: a conversation taken up on a branch of its own
    starts its transcript with a copy of what came before. Only the counts are kept. In the
    file `kept`, if given, they outlive this process, and the transcripts too: the CLI deletes
    each some weeks after its last word.
    """

    def __init__(self, root: Path, kept: Path | None = None) -> None:
        self._root, self._kept = root, kept
        self._read = self._load()
        for name, known in self._read.items():
            if not (root / name).exists():
                # Nobody takes up a conversation that is gone, so none comes copied again.
                known.replies.clear()
        self._counted = {reply for known in self._read.values() for reply in known.replies}
        self._lock = threading.Lock()

    def spending(self, under: Path, asked_by: AskedBy = nobody_else) -> list[wire.Spend]:
        # The CLI files a session by the directory it started in, and cuts short a long name.
        key = sdk.project_key_for_directory(under)[:LONGEST]
        with self._lock:
            changed = [
                self._follow(path, asked_by)
                for pattern in PATTERNS
                for path in self._root.glob(f"{key}{pattern}")
            ]
            if any(changed):
                self._save()
            return self._spent(under)

    def _follow(self, path: Path, asked_by: AskedBy) -> bool:
        try:
            stat = path.stat()
        except OSError:
            return False
        name = str(path.relative_to(self._root))
        known = self._read.setdefault(name, _Transcript(inode=stat.st_ino))
        if known.inode != stat.st_ino or stat.st_size < known.offset:
            self._counted -= known.replies
            known = self._read[name] = _Transcript(inode=stat.st_ino)
        if stat.st_size == known.offset:
            return False
        # A sub-agent writes in a directory named as the session that sent it.
        session = Path(name).parts[1].removesuffix(".jsonl")
        with path.open("rb") as lines:
            lines.seek(known.offset)
            for line in lines:
                if not line.endswith(b"\n"):
                    break
                known.offset += len(line)
                if REPLY in line:
                    self._count(known, line, partial(asked_by, session))
        return True

    def _count(self, known: _Transcript, line: bytes, asked_by: Callable[[float], str]) -> None:
        # Each part of a reply is a line that says its id and its tokens again.
        if (named := ID.search(line)) and named[1].decode() in self._counted:
            return
        try:
            counted = _counted(json.loads(line), asked_by)
        except ValueError:
            return
        if counted is None or counted[0] in self._counted:
            return
        reply, (cwd, hour, model, person), tokens = counted
        self._counted.add(reply)
        known.replies.add(reply)
        held = known.spent.setdefault(f"{hour} {model} {person} {cwd}", [0] * 5)
        for at, value in enumerate(tokens):
            held[at] += value

    def _spent(self, under: Path) -> list[wire.Spend]:
        total: defaultdict[Bucket, list[int]] = defaultdict(lambda: [0] * 5)
        for known in self._read.values():
            for bucket, counts in known.spent.items():
                held = total[_bucket(bucket)]
                for at, value in enumerate(counts):
                    held[at] += value
        inside = {cwd for cwd in {cwd for cwd, *_ in total} if Path(cwd).is_relative_to(under)}
        return [
            wire.Spend(
                cwd=cwd,
                hour=hour,
                model=model,
                replies=replies,
                tokens=wire.Tokens(
                    input=fresh, output=output, cache_read=read, cache_write=written
                ),
                person=person,
            )
            for (cwd, hour, model, person), (replies, fresh, output, read, written) in sorted(
                total.items()
            )
            if cwd in inside
        ]

    def _load(self) -> dict[str, _Transcript]:
        try:
            return _Kept.model_validate_json(self._kept.read_bytes()).root if self._kept else {}
        except OSError, ValidationError:
            return {}

    def _save(self) -> None:
        if self._kept is None:
            return
        # Beside it, and moved over it: a crash leaves the old one or the new.
        self._kept.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fresh = self._kept.with_suffix(".new")
        fresh.write_text(_Kept(self._read).model_dump_json())
        fresh.replace(self._kept)
