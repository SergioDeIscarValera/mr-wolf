"""What every route depends on, handed over in one piece."""

from dataclasses import dataclass, field
from typing import Annotated, cast

from fastapi import Depends, WebSocketException
from starlette.requests import HTTPConnection

from wolf_agent.guarded import GuardedEngine
from wolf_api import auth
from wolf_api.analytics.analyst import Analyst
from wolf_api.archive import Archive
from wolf_api.browser import ManagedBrowser
from wolf_api.changes import Changes
from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs
from wolf_api.machine.watch import Watch
from wolf_api.push.herald import Herald
from wolf_api.registry import SessionRegistry
from wolf_api.settings import Settings
from wolf_api.terminal import Terminals
from wolf_api.workspaces import Workspaces
from wolf_voice.transcriber import Transcriber


@dataclass(frozen=True)
class Context:
    engine: GuardedEngine
    settings: Settings
    registry: SessionRegistry
    jobs: Jobs
    changes: Changes
    analyst: Analyst
    machine: Watch
    workspaces: Workspaces
    herald: Herald
    # The browser of this machine, when the deployment says how to start one.
    browser: ManagedBrowser | None = None
    # The terminals of the sessions, when the deployment gives them one.
    terminals: Terminals | None = None
    # What hears the person, when the deployment has a model for it.
    voice: Transcriber | None = None
    archive: Archive = field(default_factory=Archive)
    attempts: auth.Attempts = field(default_factory=auth.Attempts)


def _context(connection: HTTPConnection) -> Context:
    return cast(Context, connection.app.state.context)


Wolf = Annotated[Context, Depends(_context)]

UNAUTHENTICATED = 4401


def logged_in(connection: HTTPConnection, wolf: Wolf) -> bool:
    """A deployment with no password is open: it listens on this machine only."""
    secret = wolf.settings.secret
    return secret is None or auth.valid(connection.cookies.get(auth.COOKIE), secret)


def require_login(connection: HTTPConnection, wolf: Wolf) -> None:
    if logged_in(connection, wolf):
        return
    if connection.scope["type"] == "websocket":
        raise WebSocketException(UNAUTHENTICATED, "unauthenticated")
    raise ApiError(401, "unauthenticated", "Log in first.")
