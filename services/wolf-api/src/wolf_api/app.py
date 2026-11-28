"""The application, built from what it depends on."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from wolf_agent.guarded import GuardedEngine
from wolf_api import errors, routes, stream
from wolf_api.context import Context
from wolf_api.registry import DiskRegistry, MemoryRegistry, SessionRegistry
from wolf_api.settings import Settings

log = logging.getLogger(__name__)


async def _rest(registry: SessionRegistry, after: float) -> None:
    """Every minute, lets go of the engine of each session left alone for `after` seconds."""
    while True:
        await asyncio.sleep(60)
        for session in registry.all():
            if await session.rest(after):
                log.info("session %s rests: its engine is released", session.id)


def create_app(
    engine: GuardedEngine, settings: Settings, registry: SessionRegistry | None = None
) -> FastAPI:
    if registry is None and settings.data_dir is not None:
        registry = DiskRegistry(settings.data_dir / "sessions", settings, engine.open)
    context = Context(engine, settings, registry or MemoryRegistry())

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await context.registry.restore()
        watch = asyncio.create_task(engine.watch(settings.usage_check_seconds))
        resting = asyncio.create_task(_rest(context.registry, settings.idle_seconds))
        yield
        watch.cancel()
        resting.cancel()
        for session in context.registry.all():
            await session.close()

    app = FastAPI(title="Mr. Wolf", lifespan=lifespan)
    app.state.context = context
    errors.install(app)
    app.include_router(routes.door)
    app.include_router(routes.router)
    app.include_router(stream.router)
    return app
