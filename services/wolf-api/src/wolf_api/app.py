"""The application, built from what it depends on."""

import asyncio
import logging
import os
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from wolf_agent.guarded import GuardedEngine
from wolf_api import (
    aftermath,
    closing,
    console,
    control,
    dictation,
    errors,
    memory,
    routes,
    runs,
    speech,
    stream,
    view,
)
from wolf_api.analytics.analyst import Analyst
from wolf_api.archive import Archive
from wolf_api.browser import ManagedBrowser
from wolf_api.calls import routes as calls
from wolf_api.calls.exchange import Exchange
from wolf_api.calls.recordings import Recordings
from wolf_api.changes import Changes
from wolf_api.context import Context
from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs
from wolf_api.machine import stream as machine_stream
from wolf_api.machine.reader import Machine
from wolf_api.machine.watch import Watch
from wolf_api.people import routes as people_routes
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.github import GitHub
from wolf_api.people.introductions import Introductions
from wolf_api.people.logins import Logins
from wolf_api.people.sharing import Sharing
from wolf_api.preferences import Preferences
from wolf_api.push import routes as push
from wolf_api.push.devices import Devices
from wolf_api.push.herald import Herald
from wolf_api.registry import DiskRegistry, MemoryRegistry, SessionRegistry
from wolf_api.saying import gist
from wolf_api.sessions import Entry, LiveSession
from wolf_api.settings import Settings
from wolf_api.terminal import Terminals
from wolf_api.workspaces import Workspaces
from wolf_contracts.api import Changed, DiskRole
from wolf_voice.ability import Ability
from wolf_voice.model import HEARING, NOTICING, SPEAKING, Model
from wolf_voice.speaker import Speaker
from wolf_voice.transcriber import Transcriber

log = logging.getLogger(__name__)


# What comes with a tool that needs no model fetched for it.
NO_MODEL = Model("none", "", {})
# How often, in seconds, the sessions are looked over for an engine to let go, what they started
# is set to be ended before the API, and the memory the API freed is given back.
TICK = 10


async def let_go(registry: SessionRegistry, after: float, taken: float) -> None:
    """Lets go of the engine of each session left alone for `after` seconds, or of every
    idle one when memory runs short: better an engine that starts again than a process
    ended for memory in the middle of its work."""
    short = taken >= memory.SHORT
    for session in registry.all():
        if await session.rest(0 if short else after):
            log.info(
                "session %s rests: its engine is released%s",
                session.id,
                f", {taken:.0%} of the memory is taken" if short else "",
            )


async def _rest(wolf: Context) -> None:
    while True:
        await asyncio.sleep(TICK)
        await let_go(wolf.registry, wolf.settings.idle_seconds, memory.taken())
        await closing.close_abandoned(wolf)
        memory.go_last()
        memory.give_back()


def _machine(settings: Settings) -> Machine:
    places: dict[DiskRole, Path] = {
        "projects": settings.projects_root,
        "temporary": Path(tempfile.gettempdir()),
    }
    if settings.data_dir:
        places["data"] = settings.data_dir
    try:
        group: Path | None = memory.own()
    except OSError:
        group = None
    # As its processes inherit it, before it is resolved.
    return Machine(places, group, data=os.environ.get("WOLF_DATA_DIR"))


def create_app(
    engine: GuardedEngine,
    settings: Settings,
    registry: SessionRegistry | None = None,
    jobs: Jobs | None = None,
    browser: ManagedBrowser | None = None,
    terminals: Terminals | None = None,
    voice: Transcriber | None = None,
    speaker: Speaker | None = None,
    herald: Herald | None = None,
    exchange: Exchange | None = None,
) -> FastAPI:
    data = settings.data_dir
    preferences = Preferences(settings, data / "settings.json" if data else None)
    settings = preferences.current
    if registry is None and data is not None:
        registry = DiskRegistry(data / "sessions", settings, engine.open)
    registry = registry or MemoryRegistry()
    database = connect(data / "people.db" if data else None)
    # The first: every other table names one of them.
    people = People(database, settings.password_hash)
    sharing = Sharing(database)
    registry.sharing = sharing
    registry.introductions = Introductions(people, sharing)
    registry.jobs = jobs or Jobs(data / "jobs.json" if data else None)
    registry.changes = changes = Changes[Changed]()
    said = Changes[LiveSession]()
    registry.jobs.changed = lambda: changes.tell("jobs")
    github = GitHub(data / "github", people, lambda: changes.tell("people")) if data else None
    registry.github = github
    if browser is None and settings.browser_command:
        own = (data or Path(tempfile.gettempdir()) / "mr-wolf") / "browser"
        profile = settings.browser_profile or own
        browser = ManagedBrowser(settings.browser_command, profile)
    if browser is not None:
        browser.changed = lambda: changes.tell("browser")
    if terminals is None and Terminals.available():
        terminals = Terminals()
    elif terminals is None:
        log.warning("no terminal for the sessions: this machine has no setsid")
    hearing = Ability(voice or Transcriber(), NO_MODEL if voice else HEARING, settings.hears)
    speaking = Ability(speaker or Speaker(), NO_MODEL if speaker else SPEAKING, settings.speaks)
    herald = herald or Herald(Devices(data / "devices.json" if data else None))
    herald.sharing = sharing
    listener = NO_MODEL if exchange else NOTICING
    exchange = exchange or Exchange()
    calling = Ability(exchange, listener, settings.takes_calls)
    hearing.changed = speaking.changed = calling.changed = lambda: changes.tell("settings")
    listening = (herald.hear, exchange.hear)

    def hear(session: LiveSession, entry: Entry) -> None:
        for one in listening:
            one(session, entry)
        if gist(entry) is not None:
            said.tell(session)

    registry.hearing = hear
    archive = Archive(data / "archive.json" if data else None)
    analyst = Analyst(engine, settings, sharing.owner)
    machine = Watch(lambda: _machine(settings), terminals.shells if terminals else dict)
    workspaces = Workspaces(engine, data / "temporary.json" if data else None)
    context = Context(
        engine,
        preferences,
        registry,
        registry.jobs,
        changes,
        said,
        analyst,
        machine,
        workspaces,
        herald,
        people,
        Logins(database),
        sharing,
        hearing,
        speaking,
        calling,
        browser,
        terminals,
        github,
        Recordings(data / "recordings" if data else None),
        archive,
    )
    sessions = registry

    def mine(session: LiveSession) -> bool:
        """Whether a session drives the browser this machine opens."""
        return (
            bool(session.info.browser) and session.info.browser == context.settings.default_browser
        )

    async def wake(session: LiveSession) -> None:
        if browser is not None and mine(session):
            try:
                await browser.open()
            except ApiError as error:
                # The turn goes on: the agent finds no browser and says so.
                log.warning("session %s starts with no browser: %s", session.id, error)

    registry.waking = wake

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await workspaces.clear()
        await context.registry.restore()
        memory.settle()
        if preferences.changed:
            control.hold(engine, preferences.current)
        await hearing.turn(hearing.on)
        await speaking.turn(speaking.on)
        await calling.turn(calling.on)
        watch = asyncio.create_task(engine.watch(settings.usage_check_seconds))
        resting = asyncio.create_task(_rest(context))
        tasks = [watch, resting, asyncio.create_task(runs.watch(context))]
        tasks.append(asyncio.create_task(aftermath.tell(context)))
        kept_on = [settings.projects_root, *([settings.data_dir] if settings.data_dir else [])]
        tasks.append(asyncio.create_task(herald.watch(*kept_on)))
        if browser is not None:
            at_work = lambda: any(s.state == "busy" and mine(s) for s in sessions.all())  # noqa: E731
            tasks.append(asyncio.create_task(browser.tend(at_work)))
        yield
        for task in tasks:
            task.cancel()
        await calling.close()
        for session in context.registry.all():
            await session.close()
        if browser is not None:
            await browser.close()
        if terminals is not None:
            await terminals.close_all()
        if github is not None:
            await github.close()
        await hearing.close()
        await speaking.close()
        await workspaces.clear()
        database.close()

    app = FastAPI(title="Mr. Wolf", lifespan=lifespan)
    app.state.context = context
    errors.install(app)
    app.include_router(routes.door)
    app.include_router(routes.router)
    app.include_router(control.router)
    app.include_router(stream.router)
    app.include_router(view.router)
    app.include_router(console.router)
    app.include_router(dictation.router)
    app.include_router(speech.router)
    app.include_router(calls.router)
    app.include_router(machine_stream.router)
    app.include_router(push.router)
    app.include_router(people_routes.door)
    app.include_router(people_routes.router)
    return app
