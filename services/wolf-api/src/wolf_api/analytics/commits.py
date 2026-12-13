"""The commits of each project, a person's and Mr. Wolf's, as git tells them."""

import asyncio
import os
from collections.abc import Mapping
from pathlib import Path

from wolf_api.analytics.fold import hour_of
from wolf_contracts.api import CommitTally

# How far back a project's history is read.
SINCE = "1.year"
# Histories read at once: enough to wait on the slowest alone, few enough not to swamp the host.
AT_ONCE = 8
COMMIT, FIELD = "\x1e", "\x1f"
# Each commit opens with its time and the co-authors it names, then a line a file it changed.
FORMAT = f"{COMMIT}%at{FIELD}%(trailers:key=Co-authored-by,valueonly,separator=%x1f)"


async def _git(directory: Path, *arguments: str) -> str:
    # A `GIT_DIR` inherited from a hook would point every project at the one repository.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    process = await asyncio.create_subprocess_exec(
        "git",
        "-C",
        str(directory),
        *arguments,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    output, _ = await process.communicate()
    return output.decode(errors="replace") if process.returncode == 0 else ""


def _tally(project: str, log: str, wolf: str) -> list[CommitTally]:
    counts: dict[tuple[int, bool], list[int]] = {}
    for commit in log.split(COMMIT)[1:]:
        head, *changes = commit.strip("\n").split("\n")
        at, *authors = head.split(FIELD)
        held = counts.setdefault(
            (hour_of(int(at)), any(wolf in author.lower() for author in authors)), [0, 0, 0]
        )
        held[0] += 1
        for change in changes:
            added, removed, *_ = [*change.split("\t"), "", ""]
            held[1] += int(added) if added.isdigit() else 0
            held[2] += int(removed) if removed.isdigit() else 0
    return [
        CommitTally(hour=hour, project=project, wolf=by_wolf, commits=n, added=a, removed=r)
        for (hour, by_wolf), (n, a, r) in sorted(counts.items())
    ]


class Commits:
    """Reads a project's history again only once one of its refs moved."""

    def __init__(self, coauthor: str | None) -> None:
        self._wolf = (coauthor or "Mr. Wolf").split("<")[0].strip().lower()
        self._read: dict[tuple[str, Path], tuple[str, list[CommitTally]]] = {}
        self._slots = asyncio.Semaphore(AT_ONCE)

    async def tally(self, projects: Mapping[str, Path]) -> list[CommitTally]:
        tallies = await asyncio.gather(
            *(
                self._project(project, directory)
                for project, directory in projects.items()
                if (directory / ".git").exists()
            )
        )
        return [tally for each in tallies for tally in each]

    async def _project(self, project: str, directory: Path) -> list[CommitTally]:
        async with self._slots:
            return await self._history(project, directory)

    async def _history(self, project: str, directory: Path) -> list[CommitTally]:
        refs = await _git(directory, "for-each-ref", "--format=%(refname) %(objectname)")
        known = self._read.get((project, directory))
        if known is None or known[0] != refs:
            log = await _git(
                directory,
                "log",
                "--all",
                "--no-merges",
                f"--since={SINCE}",
                f"--format={FORMAT}",
                "--numstat",
            )
            known = self._read[project, directory] = (refs, _tally(project, log, self._wolf))
        return known[1]
