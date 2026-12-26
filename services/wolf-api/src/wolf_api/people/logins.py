"""The browsers people are logged in on: each can be told apart, and turned away."""

import secrets
import sqlite3
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from starlette.websockets import WebSocket, WebSocketState

from wolf_api.auth import LIFETIME
from wolf_api.errors import ApiError
from wolf_api.people.accounts import digest
from wolf_contracts.api import Entry

# How stale, in seconds, what is known of when a browser was last here may get: a write for each
# request would be one for nothing.
SEEN_EVERY = 3600
AGENT = 300
# What a socket is closed with once whoever opened it is not logged in.
UNAUTHENTICATED = 4401


class Logins:
    def __init__(
        self, database: sqlite3.Connection, clock: Callable[[], float] = time.time
    ) -> None:
        self._db, self._clock = database, clock
        self._sockets: defaultdict[str, set[WebSocket]] = defaultdict(set)

    def open(self, person: str, agent: str) -> str:
        """The token a browser is to bring from now on."""
        token, now = secrets.token_urlsafe(32), self._clock()
        with self._db:
            self._db.execute("DELETE FROM logins WHERE created_at <= ?", (now - LIFETIME,))
            self._db.execute(
                "INSERT INTO logins (token, person, agent, created_at, seen_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (digest(token), person, agent[:AGENT], now, now),
            )
        return token

    def person(self, token: str) -> str | None:
        """Who brings that token, by id."""
        held, now = digest(token), self._clock()
        row = self._db.execute(
            "SELECT person, seen_at FROM logins WHERE token = ? AND created_at > ?",
            (held, now - LIFETIME),
        ).fetchone()
        if row is None:
            return None
        if now - row["seen_at"] >= SEEN_EVERY:
            with self._db:
                self._db.execute("UPDATE logins SET seen_at = ? WHERE token = ?", (now, held))
        return str(row["person"])

    def all(self, person: str, token: str) -> list[Entry]:
        """The browsers of a person, the last one here first. `token` is that of the one asking."""
        rows = self._db.execute(
            "SELECT * FROM logins WHERE person = ? AND created_at > ? ORDER BY seen_at DESC",
            (person, self._clock() - LIFETIME),
        )
        return [
            Entry(
                id=_name(row["token"]),
                agent=row["agent"],
                created_at=row["created_at"],
                seen_at=row["seen_at"],
                current=row["token"] == digest(token),
            )
            for row in rows
        ]

    async def close(self, person: str, entry: str) -> None:
        """Turns away one browser of a person."""
        for held in self._tokens(person):
            if _name(held) == entry:
                return await self._end(held)
        raise ApiError(404, "login_not_found", "That browser is not logged in.")

    async def close_all(self, person: str, but: str = "") -> None:
        """Turns away every browser of a person, except the one that brings the token `but`."""
        for held in self._tokens(person):
            if held != digest(but):
                await self._end(held)

    async def leave(self, token: str) -> None:
        await self._end(digest(token))

    @contextmanager
    def through(self, token: str, socket: WebSocket) -> Iterator[None]:
        """The socket lasts no longer than the login it was opened with."""
        held = digest(token)
        self._sockets[held].add(socket)
        try:
            yield
        finally:
            self._sockets[held].discard(socket)
            if not self._sockets[held]:
                del self._sockets[held]

    def _tokens(self, person: str) -> list[str]:
        return [
            row["token"]
            for row in self._db.execute("SELECT token FROM logins WHERE person = ?", (person,))
        ]

    async def _end(self, held: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM logins WHERE token = ?", (held,))
        for socket in list(self._sockets.get(held, ())):
            if socket.application_state is WebSocketState.CONNECTED:
                await socket.close(UNAUTHENTICATED, "unauthenticated")


def entry_of(token: str) -> str:
    """What a login goes by outside: enough to point at it, too little to come in with."""
    return _name(digest(token))


def _name(held: str) -> str:
    return held[:16]
