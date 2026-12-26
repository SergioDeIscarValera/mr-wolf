"""Every session folded, kept on disk: a closed session's history outlives its journal."""

import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel, ValidationError

from wolf_api.analytics.fold import Folded
from wolf_api.journal import FRAMES, META
from wolf_contracts.api import SessionRecord
from wolf_contracts.engine import ADMIN


class _Kept(BaseModel):
    sessions: dict[str, Folded] = {}


class Ledger:
    """Folds what each journal under `sessions` added since it was last read.

    With a `path` it is kept there between processes; without one, in memory alone.
    """

    def __init__(self, sessions: Path | None, path: Path | None = None) -> None:
        self._sessions, self._path = sessions, path
        self._kept = self._load()
        self._by_engine: dict[str, Folded] = {}

    def refresh(self) -> list[Folded]:
        changed = False
        for directory in self._journals():
            changed |= self._fold(directory)
        if changed:
            self._save()
        folded = list(self._kept.sessions.values())
        self._by_engine = {engine: one for one in folded for engine in one.engines}
        return folded

    def person(self, engine: str, at: float) -> str:
        """Who had that engine session work at that moment, by id."""
        folded = self._by_engine.get(engine)
        return folded.person_at(at) if folded else ADMIN

    def _journals(self) -> list[Path]:
        if self._sessions is None or not self._sessions.is_dir():
            return []
        return [path for path in self._sessions.iterdir() if (path / META).is_file()]

    def _fold(self, directory: Path) -> bool:
        try:
            meta = json.loads((directory / META).read_text())
            size = (directory / FRAMES).stat().st_size
        except OSError, ValueError:
            return False
        record = SessionRecord(
            id=meta["id"],
            project=meta["project"],
            title=meta.get("title") or "",
            job=bool(meta.get("job")),
        )
        folded = self._kept.sessions.get(record.id)
        if folded is None or size < folded.offset:
            folded = Folded(session=record, model=meta.get("model") or "")
        changed = folded.session != record
        folded.session = record
        self._kept.sessions[record.id] = folded
        if size == folded.offset:
            return changed
        with (directory / FRAMES).open("rb") as frames:
            frames.seek(folded.offset)
            for line in frames:
                if not line.endswith(b"\n"):
                    break
                folded.offset += len(line)
                try:
                    folded.add(json.loads(line))
                except ValueError:
                    continue
        return True

    def _load(self) -> _Kept:
        if self._path is None:
            return _Kept()
        try:
            return _Kept.model_validate_json(self._path.read_bytes())
        except OSError, ValidationError:
            return _Kept()

    def _save(self) -> None:
        if self._path is None:
            return
        handle, written = tempfile.mkstemp(dir=self._path.parent, prefix=".analytics.")
        with os.fdopen(handle, "w") as file:
            file.write(self._kept.model_dump_json())
        Path(written).replace(self._path)
