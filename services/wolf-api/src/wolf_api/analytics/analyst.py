"""The analytics of a deployment, gathered from its ledger, its engine and its projects."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from wolf_agent.engine import Engine
from wolf_api.analytics.commits import Commits
from wolf_api.analytics.ledger import Ledger
from wolf_api.analytics.reach import within
from wolf_api.analytics.tokens import by_project
from wolf_api.sessions import projects
from wolf_api.settings import Settings
from wolf_contracts.api import Analytics
from wolf_contracts.engine import ADMIN

# Every open page asks: one gathering serves them all for this many seconds.
FRESH = 30


class Analyst:
    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        owner: Callable[[str], str] = lambda _: ADMIN,
        fresh: float = FRESH,
        clock: Callable[[], float] = time.time,
    ) -> None:
        data = settings.data_dir
        self._engine, self._settings, self._owner = engine, settings, owner
        self._ledger = Ledger(
            data / "sessions" if data else None, data / "analytics.json" if data else None
        )
        self._commits = Commits(settings.coauthor, data / "commits.json" if data else None)
        self._fresh, self._clock = fresh, clock
        # As its JSON, which every page is sent and takes less than the objects.
        self._last = b""
        self._projects: frozenset[str] = frozenset()
        self._gathered_at = 0.0
        self._lock = asyncio.Lock()

    async def analytics(self, reaches: Callable[[str], bool] = lambda _: True) -> bytes:
        """The `Analytics` of now, or of a moment ago, as JSON, for a reader of the projects
        that `reaches` says."""
        async with self._lock:
            if not self._last or self._clock() - self._gathered_at >= self._fresh:
                gathered = await self._gather()
                self._last = gathered.model_dump_json().encode()
                self._gathered_at = gathered.generated_at
                self._projects = _named(gathered)
            whole, reached = self._last, frozenset(filter(reaches, self._projects))
        if reached == self._projects:
            return whole
        return await asyncio.to_thread(within, whole, reached)

    async def _gather(self) -> Analytics:
        root: Path = self._settings.projects_root
        folded = await asyncio.to_thread(self._ledger.refresh)
        spends = await self._engine.spending(root, self._ledger.person)
        return Analytics(
            generated_at=self._clock(),
            sessions=[one.session for one in folded],
            turns=[
                turn.model_copy(update={"person": turn.person or self._owner(turn.project)})
                for one in folded
                for turn in one.turns
            ],
            tokens=by_project(spends, root, self._owner),
            tools=[use for one in folded for use in one.tool_uses()],
            files=[touch for one in folded for touch in one.file_touches()],
            commits=await self._commits.tally(projects(self._settings)),
            pulls=[pull for one in folded for pull in one.pulls],
        )


def _named(analytics: Analytics) -> frozenset[str]:
    tables = (analytics.sessions, analytics.tokens, analytics.commits)
    return frozenset(row.project for table in tables for row in table)
