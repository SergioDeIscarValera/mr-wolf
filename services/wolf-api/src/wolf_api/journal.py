"""A session on disk: who it is in `meta.json`, and every frame it recorded in `frames.jsonl`."""

import json
import os
import shutil
from collections.abc import Iterable, Iterator
from itertools import islice
from pathlib import Path

from pydantic import ValidationError

from wolf_contracts.api import Frame, SessionInfo

META, FRAMES, MEDIA, READ = "meta.json", "frames.jsonl", "media", "read"


class Journal:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def start(self, info: SessionInfo, lines: Iterable[str]) -> None:
        # What the agent read from a project ends up here: nobody else's to see.
        self._directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.describe(info)
        (self._directory / FRAMES).touch()
        for line in lines:
            self.append(line)

    def describe(self, info: SessionInfo) -> None:
        """Writes who the session is, again when that changes."""
        meta = info.model_dump(
            include={"id", "project", "model", "effort", "job", "browser", "title", "archived"}
        )
        (self._directory / META).write_text(json.dumps(meta))

    def append(self, line: str) -> None:
        """Takes a frame as its JSON. Frames only ever get added, one a line, so a reader of the
        file is never wrong."""
        with (self._directory / FRAMES).open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    def info(self) -> SessionInfo:
        return SessionInfo(state="idle", **json.loads((self._directory / META).read_text()))

    def frames(self) -> Iterator[Frame]:
        """Every frame, one at a time: a transcript may be larger than all else in memory."""
        path, whole = self._directory / FRAMES, 0
        with path.open("rb") as lines:
            for line in lines:
                try:
                    frame = Frame.model_validate_json(line)
                except ValidationError:
                    break
                if not line.endswith(b"\n"):
                    break
                whole += len(line)
                yield frame
            else:
                return
        # A line cut short by a crash. What came before it stands, and the file is cut back to
        # it, or the next frame would be written onto the broken line.
        os.truncate(path, whole)

    def tail(self, after: int, at: int = 0) -> tuple[list[str], int]:
        """The frames from byte `at` on, as they are written, past the first `after` of them;
        and the byte where they end, to go on from. None once the session was deleted."""
        try:
            with (self._directory / FRAMES).open("rb") as file:
                file.seek(at)
                read = file.read()
        except FileNotFoundError:
            return [], at
        # One may be half written: it is read whole the next time.
        whole = read[: read.rfind(b"\n") + 1]
        # Only a line feed ends a line: `splitlines` also cuts at what a text may hold, as U+2028.
        return [line.decode() for line in whole.split(b"\n")[after:-1]], at + len(whole)

    def line(self, seq: int) -> str | None:
        """One frame, as it is written: each sits on the line of its number."""
        with (self._directory / FRAMES).open("rb") as lines:
            found = next(islice(lines, seq - 1, None), None)
        return found.decode() if found else None

    def mark(self, seq: int) -> None:
        """Notes how far a person has read, in a file of its own: it changes with every frame."""
        (self._directory / READ).write_text(str(seq))

    def marked(self) -> int:
        try:
            return int((self._directory / READ).read_text())
        except OSError, ValueError:
            return 0

    def put(self, media_id: str, data: bytes) -> None:
        """Keeps the bytes of a media. Its id is made here, never taken from outside."""
        (self._directory / MEDIA).mkdir(mode=0o700, exist_ok=True)
        (self._directory / MEDIA / media_id).write_bytes(data)

    def path(self, media_id: str) -> Path | None:
        kept = self._directory / MEDIA / media_id
        return kept if kept.is_file() else None

    def written_at(self) -> float:
        """When the last frame was written, as the clock of the machine had it."""
        return (self._directory / FRAMES).stat().st_mtime

    def delete(self) -> None:
        shutil.rmtree(self._directory, ignore_errors=True)


def journals(root: Path) -> Iterator[Journal]:
    """Every session kept under `root`, oldest first."""
    kept = [path for path in root.glob("*/") if (path / META).is_file()]
    for directory in sorted(kept, key=lambda path: (path / META).stat().st_mtime):
        yield Journal(directory)
