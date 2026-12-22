"""The directories temporary chats work in: each made for one, and erased with it."""

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

from wolf_agent.engine import Engine
from wolf_api.files import write_whole

# On disk, where `/tmp` is often memory: what an agent clones or installs may be large.
ROOT = Path("/var/tmp")  # noqa: S108


class Workspaces:
    """Given a path, it writes there which ones are in use: the next process erases what one
    that died left behind."""

    def __init__(self, engine: Engine, path: Path | None = None) -> None:
        self._engine, self._path = engine, path
        self._used: set[Path] = set()
        if path is not None and path.exists():
            self._used = {Path(used) for used in json.loads(path.read_text())}

    def make(self) -> Path:
        directory = Path(tempfile.mkdtemp(prefix="wolf-chat-", dir=ROOT)).resolve()
        self._used.add(directory)
        self._save()
        return directory

    async def erase(self, directory: Path) -> None:
        """Erases the directory and all the engine kept of who worked in it."""
        await self._engine.forget(directory)
        await asyncio.to_thread(shutil.rmtree, directory, ignore_errors=True)
        self._used.discard(directory)
        self._save()

    async def clear(self) -> None:
        for directory in list(self._used):
            await self.erase(directory)

    def _save(self) -> None:
        if self._path is not None:
            write_whole(self._path, json.dumps(sorted(map(str, self._used))))
