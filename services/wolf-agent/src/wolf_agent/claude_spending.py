"""What the sessions of the SDK spent, as the CLI wrote it down in its transcripts."""

import json
import os
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from wolf_contracts import engine as wire

# Each reply of the model is a line of this type; one that only quotes it is parsed and let go.
REPLY = b'"type":"assistant"'
# What the CLI writes when it answers for the model without asking it.
SYNTHETIC = "<synthetic>"
PATTERNS = ("*/*.jsonl", "*/*/subagents/*.jsonl")

type Bucket = tuple[str, int, str]


def transcripts_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


@dataclass
class _Transcript:
    inode: int = 0
    offset: int = 0
    # Replies, input, output, cache read and cache write, by directory, hour and model.
    buckets: defaultdict[Bucket, list[int]] = field(
        default_factory=lambda: defaultdict(lambda: [0] * 5)
    )


def _counted(entry: dict[str, Any]) -> tuple[str, Bucket, list[int]] | None:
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
    return str(message.get("id") or entry.get("uuid")), (cwd, int(at) // 3600 * 3600, model), tokens


class Transcripts:
    """Reads each transcript once, and then only what was added to it.

    A reply is counted once wherever it is: a conversation taken up on a branch of its own
    starts its transcript with a copy of what came before. Only the counts are kept.
    """

    def __init__(self, root: Path) -> None:
        self._root = root
        self._read: dict[Path, _Transcript] = {}
        # Which transcript counted each reply.
        self._owner: dict[str, Path] = {}
        self._lock = threading.Lock()

    def spending(self, under: Path) -> list[wire.Spend]:
        with self._lock:
            for pattern in PATTERNS:
                for path in self._root.glob(pattern):
                    self._follow(path)
            return self._spent(under)

    def _follow(self, path: Path) -> None:
        try:
            stat = path.stat()
        except OSError:
            return
        known = self._read.setdefault(path, _Transcript(inode=stat.st_ino))
        if known.inode != stat.st_ino or stat.st_size < known.offset:
            self._owner = {reply: owner for reply, owner in self._owner.items() if owner != path}
            known = self._read[path] = _Transcript(inode=stat.st_ino)
        if stat.st_size == known.offset:
            return
        with path.open("rb") as lines:
            lines.seek(known.offset)
            for line in lines:
                if not line.endswith(b"\n"):
                    break
                known.offset += len(line)
                if REPLY in line:
                    self._count(path, known, line)

    def _count(self, path: Path, known: _Transcript, line: bytes) -> None:
        try:
            counted = _counted(json.loads(line))
        except ValueError:
            return
        if counted is None or counted[0] in self._owner:
            return
        reply, bucket, tokens = counted
        self._owner[reply] = path
        held = known.buckets[bucket]
        for at, value in enumerate(tokens):
            held[at] += value

    def _spent(self, under: Path) -> list[wire.Spend]:
        total: defaultdict[Bucket, list[int]] = defaultdict(lambda: [0] * 5)
        for known in self._read.values():
            for bucket, counts in known.buckets.items():
                if Path(bucket[0]).is_relative_to(under):
                    total[bucket] = [a + b for a, b in zip(total[bucket], counts, strict=True)]
        return [
            wire.Spend(
                cwd=cwd,
                hour=hour,
                model=model,
                replies=replies,
                tokens=wire.Tokens(
                    input=fresh, output=output, cache_read=read, cache_write=written
                ),
            )
            for (cwd, hour, model), (replies, fresh, output, read, written) in sorted(total.items())
        ]
