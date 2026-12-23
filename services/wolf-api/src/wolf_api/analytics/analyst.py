"""The analytics of a deployment, gathered from its ledger, its engine and its projects."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from wolf_agent.engine import Engine
from wolf_api.analytics.commits import Commits
from wolf_api.analytics.ledger import Ledger
from wolf_api.analytics.tokens import by_project
from wolf_api.sessions import projects
from wolf_api.settings import Settings
from wolf_contracts.api import Analytics

# Every open page asks: one gathering serves them all for this many seconds.
FRESH = 30


class Analyst:
    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        fresh: float = FRESH,
        clock: Callable[[], float] = time.time,
    ) -> None:
        data = settings.data_dir
        self._engine, self._settings = engine, settings
        self._ledger = Ledger(
            data / "sessions" if data else None, data / "analytics.json" if data else None
        )
        self._commits = Commits(settings.coauthor, data / "commits.json" if data else None)
        self._fresh, self._clock = fresh, clock
        self._last: Analytics | None = None
        self._lock = asyncio.Lock()

    async def analytics(self) -> Analytics:
        async with self._lock:
            last = self._last
            if last is None or self._clock() - last.generated_at >= self._fresh:
                last = self._last = await self._gather()
            return last

    async def _gather(self) -> Analytics:
        root: Path = self._settings.projects_root
        folded = await asyncio.to_thread(self._ledger.refresh)
        spends = await self._engine.spending(root)
        return Analytics(
            generated_at=self._clock(),
            sessions=[one.session for one in folded],
            turns=[turn for one in folded for turn in one.turns],
            tokens=by_project(spends, root),
            tools=[use for one in folded for use in one.tool_uses()],
            files=[touch for one in folded for touch in one.file_touches()],
            commits=await self._commits.tally(projects(self._settings)),
            pulls=[pull for one in folded for pull in one.pulls],
        )
