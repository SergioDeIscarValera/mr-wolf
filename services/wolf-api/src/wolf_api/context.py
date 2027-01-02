"""What every route depends on, handed over in one piece."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Annotated, cast

from fastapi import Depends, WebSocketException
from starlette.requests import HTTPConnection
from starlette.websockets import WebSocket

from wolf_agent.guarded import GuardedEngine
from wolf_api import auth
from wolf_api.analytics.analyst import Analyst
from wolf_api.archive import Archive
from wolf_api.browser import ManagedBrowser
from wolf_api.calls.exchange import Exchange
from wolf_api.calls.recordings import Recordings
from wolf_api.changes import Changes
from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs
from wolf_api.machine.watch import Watch
from wolf_api.people.accounts import People
from wolf_api.people.github import GitHub
from wolf_api.people.logins import UNAUTHENTICATED, Logins
from wolf_api.people.sharing import Sharing
from wolf_api.preferences import Preferences
from wolf_api.push.herald import Herald
from wolf_api.registry import SessionRegistry
from wolf_api.sessions import LiveSession
from wolf_api.settings import Settings
from wolf_api.terminal import Terminals
from wolf_api.workspaces import Workspaces
from wolf_contracts.api import Changed
from wolf_contracts.engine import ADMIN
from wolf_voice.ability import Ability
from wolf_voice.speaker import Speaker
from wolf_voice.transcriber import Transcriber


@dataclass(frozen=True)
class Context:
    engine: GuardedEngine
    preferences: Preferences
    registry: SessionRegistry
    jobs: Jobs
    changes: Changes[Changed]
    # The sessions that have just said something.
    said: Changes[LiveSession]
    analyst: Analyst
    machine: Watch
    workspaces: Workspaces
    herald: Herald
    people: People
    logins: Logins
    sharing: Sharing
    hearing: Ability[Transcriber]
    speaking: Ability[Speaker]
    # The calls people have with it, while it both hears and speaks.
    calling: Ability[Exchange]
    # The browser of this machine, when the deployment says how to start one.
    browser: ManagedBrowser | None = None
    # The terminals of the sessions, where the machine can have them.
    shells: Terminals | None = None
    # The accounts of GitHub of the people, when there is a directory to keep them in.
    github: GitHub | None = None
    recordings: Recordings = field(default_factory=Recordings)
    archive: Archive = field(default_factory=Archive)
    door: auth.Door = field(default_factory=auth.Door)

    @property
    def settings(self) -> Settings:
        """As they stand now: whoever holds them for later holds those of before."""
        return self.preferences.current

    @property
    def terminals(self) -> Terminals | None:
        return self.shells if self.settings.terminal else None

    @property
    def voice(self) -> Transcriber | None:
        return self.hearing.tool

    @property
    def speaker(self) -> Speaker | None:
        return self.speaking.tool

    @property
    def exchange(self) -> Exchange | None:
        """The calls, while there is all that one takes."""
        return self.calling.tool if self.voice and self.speaker else None


def _context(connection: HTTPConnection) -> Context:
    return cast(Context, connection.app.state.context)


Wolf = Annotated[Context, Depends(_context)]


def token_of(connection: HTTPConnection) -> str:
    return connection.cookies.get(_context(connection).settings.cookie, "")


def caller(connection: HTTPConnection, wolf: Wolf) -> str | None:
    """Who is asking, by id. A deployment with no password is open: it listens on this machine
    only, and whoever is there is its administrator."""
    secret, token = wolf.settings.secret, token_of(connection)
    if secret is None or auth.valid(token, secret):
        return ADMIN
    return wolf.logins.person(token)


async def require_login(connection: HTTPConnection, wolf: Wolf) -> AsyncIterator[str]:
    person = caller(connection, wolf)
    if isinstance(connection, WebSocket):
        if person is None:
            raise WebSocketException(UNAUTHENTICATED, "unauthenticated")
        with wolf.logins.through(token_of(connection), connection):
            yield person
    elif person is None:
        raise ApiError(401, "unauthenticated", "Log in first.")
    else:
        yield person


# The person asking, by id.
Me = Annotated[str, Depends(require_login)]


def session_for(wolf: Context, person: str, session_id: str) -> LiveSession:
    """The session, for somebody who sees it. For anybody else there is none."""
    session = wolf.registry.get(session_id)
    if not wolf.sharing.sees(person, session.project, session.owner):
        raise ApiError(404, "session_not_found", f"No session {session_id}.")
    return session


def _reached(session_id: str, me: Me, wolf: Wolf) -> LiveSession:
    return session_for(wolf, me, session_id)


# The session a route names, when the person asking sees it.
Reached = Annotated[LiveSession, Depends(_reached)]


def require_project(wolf: Context, person: str, project: str) -> None:
    if not wolf.sharing.reaches(person, project):
        raise ApiError(404, "project_not_found", f"No project {project}.")


def require_owner(wolf: Context, person: str, project: str) -> None:
    require_project(wolf, person, project)
    if wolf.sharing.owner(project) != person:
        raise ApiError(403, "not_the_owner", "Only whoever owns the project can do that.")


async def require_admin(me: Me) -> None:
    if me != ADMIN:
        raise ApiError(403, "not_the_admin", "Only the administrator can do that.")


ADMIN_ONLY = [Depends(require_admin)]
