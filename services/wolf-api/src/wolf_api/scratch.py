"""Where the media of a session without a journal are kept: files, as a journal keeps them."""

import shutil
import tempfile
from pathlib import Path


class Scratch:
    """A directory of the session's own, made with its first media and gone when it closes."""

    def __init__(self) -> None:
        self._directory: Path | None = None

    def put(self, media_id: str, data: bytes) -> None:
        if self._directory is None:
            self._directory = Path(tempfile.mkdtemp(prefix="wolf-media-"))
        (self._directory / media_id).write_bytes(data)

    def path(self, media_id: str) -> Path | None:
        if self._directory is None:
            return None
        kept = self._directory / media_id
        return kept if kept.is_file() else None

    def kept(self) -> list[Path]:
        return sorted(self._directory.iterdir()) if self._directory else []

    def delete(self) -> None:
        if self._directory is not None:
            shutil.rmtree(self._directory, ignore_errors=True)
            self._directory = None
