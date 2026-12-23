"""The commits of each project, a person's and Mr. Wolf's, as git tells them."""

import asyncio
import os
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ValidationError

from wolf_api.analytics.fold import hour_of
from wolf_api.files import write_whole
from wolf_contracts.api import CommitTally

# How far back a project's history is read.
SINCE = "1.year"
# Histories read at once: enough to wait on the slowest alone, few enough not to swamp the host.
AT_ONCE = 8
COMMIT, FIELD = "\x1e", "\x1f"
# Each commit opens with its name, its time and the co-authors it names, then a line a file it
# changed.
FORMAT = f"{COMMIT}%H{FIELD}%at{FIELD}%(trailers:key=Co-authored-by,valueonly,separator=%x1f)"

# When a commit was made, whether Mr. Wolf signed it, and the lines it added and removed.
type Weight = tuple[int, bool, int, int]


class _Kept(BaseModel):
    """The commits of each directory, by their names, as `wolf` signs them."""

    wolf: str = ""
    commits: dict[str, dict[str, Weight]] = {}


async def _git(directory: Path, *arguments: str, given: str = "") -> str:
    # A `GIT_DIR` inherited from a hook would point every project at the one repository.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    process = await asyncio.create_subprocess_exec(
        "git",
        "-C",
        str(directory),
        *arguments,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    output, _ = await process.communicate(given.encode())
    return output.decode(errors="replace") if process.returncode == 0 else ""


def _weighed(log: str, wolf: str) -> dict[str, Weight]:
    weighed: dict[str, Weight] = {}
    for commit in log.split(COMMIT)[1:]:
        head, *changes = commit.strip("\n").split("\n")
        name, at, *authors = head.split(FIELD)
        added = removed = 0
        for change in changes:
            more, less, *_ = [*change.split("\t"), "", ""]
            added += int(more) if more.isdigit() else 0
            removed += int(less) if less.isdigit() else 0
        weighed[name] = int(at), any(wolf in author.lower() for author in authors), added, removed
    return weighed


def _tally(project: str, commits: Mapping[str, Weight]) -> list[CommitTally]:
    counts: dict[tuple[int, bool], list[int]] = {}
    for at, by_wolf, added, removed in commits.values():
        held = counts.setdefault((hour_of(at), by_wolf), [0, 0, 0])
        for slot, value in enumerate((1, added, removed)):
            held[slot] += value
    return [
        CommitTally(hour=hour, project=project, wolf=by_wolf, commits=n, added=a, removed=r)
        for (hour, by_wolf), (n, a, r) in sorted(counts.items())
    ]


class Commits:
    """Weighs each commit once, since one never changes, and lists those of a project again only
    once one of its refs moved. In the file `path`, if given, they outlive the process."""

    def __init__(self, coauthor: str | None, path: Path | None = None) -> None:
        self._wolf = (coauthor or "Mr. Wolf").split("<")[0].strip().lower()
        self._path = path
        self._kept = self._load()
        self._read: dict[tuple[str, Path], tuple[str, list[CommitTally]]] = {}
        self._slots = asyncio.Semaphore(AT_ONCE)

    async def tally(self, projects: Mapping[str, Path]) -> list[CommitTally]:
        before = self._kept.commits
        here = {str(directory) for directory in projects.values()}
        self._kept.commits = {name: held for name, held in before.items() if name in here}
        tallies = await asyncio.gather(
            *(
                self._project(project, directory)
                for project, directory in projects.items()
                if (directory / ".git").exists()
            )
        )
        if self._path is not None and self._kept.commits != before:
            await asyncio.to_thread(write_whole, self._path, self._kept.model_dump_json())
        return [tally for each in tallies for tally in each]

    async def _project(self, project: str, directory: Path) -> list[CommitTally]:
        async with self._slots:
            return await self._history(project, directory)

    async def _history(self, project: str, directory: Path) -> list[CommitTally]:
        refs = await _git(directory, "for-each-ref", "--format=%(refname) %(objectname)")
        known = self._read.get((project, directory))
        if known is None or known[0] != refs:
            commits = await self._commits(directory)
            known = self._read[project, directory] = (refs, _tally(project, commits))
        return known[1]

    async def _commits(self, directory: Path) -> dict[str, Weight]:
        listed = await _git(directory, "rev-list", "--all", "--no-merges", f"--since={SINCE}")
        names = listed.split()
        held = self._kept.commits.get(str(directory), {})
        if new := [name for name in names if name not in held]:
            log = await _git(
                directory,
                "log",
                "--no-walk=unsorted",
                "--stdin",
                f"--format={FORMAT}",
                "--numstat",
                given="\n".join(new),
            )
            held = held | _weighed(log, self._wolf)
        # What was rewritten or grew older than the range is let go.
        commits = {name: held[name] for name in names if name in held}
        self._kept.commits[str(directory)] = commits
        return commits

    def _load(self) -> _Kept:
        try:
            kept = _Kept.model_validate_json(self._path.read_bytes()) if self._path else None
        except OSError, ValidationError:
            kept = None
        # Whose each one is was told by the name it was looked for.
        return kept if kept and kept.wolf == self._wolf else _Kept(wolf=self._wolf)
