"""The application, built from what it depends on."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from wolf_agent.guarded import GuardedEngine
from wolf_api import errors, routes, stream
from wolf_api.context import Context
from wolf_api.registry import DiskRegistry, MemoryRegistry, SessionRegistry
from wolf_api.settings import Settings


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
        yield
        watch.cancel()
        for session in context.registry.all():
            await session.close()

    app = FastAPI(title="Mr. Wolf", lifespan=lifespan)
    app.state.context = context
    errors.install(app)
    app.include_router(routes.door)
    app.include_router(routes.router)
    app.include_router(stream.router)
    return app
