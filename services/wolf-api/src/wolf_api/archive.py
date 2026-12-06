"""The projects put away as concluded: kept whole on disk, listed apart from the rest."""

import json
from pathlib import Path

from wolf_api.files import write_whole


class Archive:
    """The names of the archived projects, in memory, and in one file when given a path."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._names: set[str] = set()
        if path is not None and path.exists():
            self._names = set(json.loads(path.read_text()))

    def __contains__(self, name: str) -> bool:
        return name in self._names

    def mark(self, name: str, archived: bool) -> None:
        if archived:
            self._names.add(name)
        else:
            self._names.discard(name)
        self._save()

    def moved(self, name: str, new: str) -> None:
        """Takes the mark of a project along to its new name."""
        if name in self._names:
            self._names.remove(name)
            self.mark(new, True)

    def _save(self) -> None:
        if self._path is not None:
            write_whole(self._path, json.dumps(sorted(self._names)))
