"""A session on disk: who it is in `meta.json`, and every frame it recorded in `frames.jsonl`."""

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

from pydantic import ValidationError

from wolf_contracts.api import Frame, SessionInfo

META, FRAMES, MEDIA, READ = "meta.json", "frames.jsonl", "media", "read"


class Journal:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def start(self, info: SessionInfo, frames: list[Frame]) -> None:
        # What the agent read from a project ends up here: nobody else's to see.
        self._directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.describe(info)
        (self._directory / FRAMES).touch()
        for frame in frames:
            self.append(frame)

    def describe(self, info: SessionInfo) -> None:
        """Writes who the session is, again when that changes."""
        meta = info.model_dump(
            include={"id", "project", "model", "effort", "job", "browser", "title", "archived"}
        )
        (self._directory / META).write_text(json.dumps(meta))

    def append(self, frame: Frame) -> None:
        """Frames only ever get added, one a line, so a reader of the file is never wrong."""
        with (self._directory / FRAMES).open("a") as file:
            file.write(frame.model_dump_json() + "\n")

    def read(self) -> tuple[SessionInfo, list[Frame]]:
        meta = json.loads((self._directory / META).read_text())
        frames: list[Frame] = []
        # Only a line feed ends a line: `splitlines` also cuts at what a text may hold, as U+2028.
        lines = [line for line in (self._directory / FRAMES).read_bytes().split(b"\n") if line]
        for line in lines:
            try:
                frames.append(Frame.model_validate_json(line))
            except ValidationError:
                break
        if len(frames) < len(lines):
            # A line cut short by a crash. What came before it stands, and the file is cut
            # back to it, or the next frame would be written onto the broken line.
            kept = "".join(frame.model_dump_json() + "\n" for frame in frames)
            (self._directory / FRAMES).write_text(kept)
        return SessionInfo(state="idle", **meta), frames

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
