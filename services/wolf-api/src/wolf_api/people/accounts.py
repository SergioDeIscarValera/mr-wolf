"""The people of a deployment, and the invitations that bring them in."""

import hashlib
import secrets
import sqlite3
import time
from collections.abc import Callable
from uuid import uuid4

from wolf_api import auth
from wolf_api.errors import ApiError
from wolf_contracts.api import Invitation, Joining, Person, PersonChange
from wolf_contracts.engine import ADMIN

INVITED_FOR = 7 * 24 * 3600
# Checked when nobody has the address given, so an unknown one takes as long as a wrong password.
# No password has this hash.
NOBODY = f"scrypt:{'0' * 32}:{'0' * 64}"


def digest(token: str) -> str:
    """What is kept of a token: whoever reads the database cannot come in with it."""
    return hashlib.sha256(token.encode()).hexdigest()


def _person(row: sqlite3.Row) -> Person:
    return Person(
        id=row["id"],
        name=row["name"],
        email=row["email"] or "",
        invited=row["id"] != ADMIN and not row["password"] and not row["gone"],
        gone=bool(row["gone"]),
    )


class People:
    """`admin_password` is the hash of the password of the deployment, which its administrator
    comes in with: it is set on the machine, so nobody is ever locked out of their own."""

    def __init__(
        self,
        database: sqlite3.Connection,
        admin_password: str | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._db, self._clock = database, clock
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO people (id) VALUES (?)", (ADMIN,))
            changed = self._db.execute(
                "UPDATE people SET password = ? WHERE id = ? AND password IS NOT ?",
                (admin_password, ADMIN, admin_password),
            )
            if changed.rowcount:
                # Whoever came in with the last one is out.
                self._db.execute("DELETE FROM logins WHERE person = ?", (ADMIN,))

    def all(self) -> list[Person]:
        """Everybody, those who left too: what they did still names them."""
        return [_person(row) for row in self._db.execute("SELECT * FROM people ORDER BY name")]

    def get(self, person: str) -> Person:
        return _person(self._row(person))

    def find(self, email: str) -> Person | None:
        """Whoever has that address, if anybody."""
        row = self._db.execute("SELECT * FROM people WHERE email = ?", (email,)).fetchone()
        return _person(row) if row else None

    @property
    def shared(self) -> bool:
        [others] = self._db.execute(
            "SELECT count(*) FROM people WHERE id != ? AND NOT gone", (ADMIN,)
        ).fetchone()
        return bool(others)

    def check(self, email: str, password: str) -> str | None:
        """Who comes in with that address and that password, by id."""
        person = self.find(email) if email else self.get(ADMIN)
        stored = self._password(person.id) if person else None
        right = auth.verify_password(password, stored or NOBODY)
        return person.id if person and stored and right else None

    def invite(self, email: str) -> Invitation:
        if not self.get(ADMIN).email:
            raise ApiError(409, "no_address", "Say your own name and address first.")
        if self.find(email) is not None:
            raise ApiError(409, "person_exists", f"{email} is already here.")
        person = uuid4().hex[:12]
        with self._db:
            self._db.execute("INSERT INTO people (id, email) VALUES (?, ?)", (person, email))
        return self.readmit(person)

    def readmit(self, person: str) -> Invitation:
        """A new invitation, for one that was lost or a password forgotten. The last one made
        for a person is the only one that works."""
        if person == ADMIN:
            raise ApiError(409, "is_admin", "The password of the administrator is set by ./wolf.")
        found, token = self.get(person), secrets.token_urlsafe(32)
        expires_at = self._clock() + INVITED_FOR
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO invitations (token, person, expires_at) VALUES (?, ?, ?)",
                (digest(token), person, expires_at),
            )
        return Invitation(person=found, token=token, expires_at=expires_at)

    def invited(self, token: str) -> Person:
        """Whose invitation it is."""
        row = self._db.execute(
            "SELECT person FROM invitations WHERE token = ? AND expires_at > ?",
            (digest(token), self._clock()),
        ).fetchone()
        if row is None:
            raise ApiError(404, "invitation_not_found", "That invitation is used or too old.")
        return self.get(row["person"])

    def join(self, joining: Joining) -> str:
        """Takes an invitation up, once. Returns who came in, by id."""
        person = self.invited(joining.token).id
        with self._db:
            self._db.execute("DELETE FROM invitations WHERE person = ?", (person,))
            self._db.execute(
                "UPDATE people SET name = ?, password = ? WHERE id = ?",
                (joining.name, auth.hash_password(joining.password), person),
            )
        return person

    def change(self, person: str, change: PersonChange) -> Person:
        held = self.find(change.email) if change.email else None
        if held is not None and held.id != person:
            raise ApiError(409, "person_exists", f"{change.email} is already here.")
        password = None
        if change.password is not None:
            password = self._replaced(person, change.current, change.password)
        with self._db:
            self._db.execute(
                "UPDATE people SET name = coalesce(?, name), email = coalesce(?, email),"
                " password = coalesce(?, password) WHERE id = ?",
                (change.name, change.email, password, person),
            )
        return self.get(person)

    def remove(self, person: str) -> None:
        """They no longer come in, and their address may be invited again."""
        if person == ADMIN:
            raise ApiError(409, "is_admin", "The administrator cannot be removed.")
        self.get(person)
        with self._db:
            self._db.execute("DELETE FROM invitations WHERE person = ?", (person,))
            self._db.execute(
                "UPDATE people SET gone = 1, password = NULL, email = NULL,"
                " name = CASE name WHEN '' THEN coalesce(email, '') ELSE name END WHERE id = ?",
                (person,),
            )

    def _replaced(self, person: str, current: str, password: str) -> str:
        if person == ADMIN:
            raise ApiError(409, "is_admin", "The password of the administrator is set by ./wolf.")
        if not auth.verify_password(current, self._password(person) or NOBODY):
            raise ApiError(403, "wrong_password", "That is not the password.")
        return auth.hash_password(password)

    def _password(self, person: str) -> str | None:
        stored: str | None = self._row(person)["password"]
        return stored

    def _row(self, person: str) -> sqlite3.Row:
        row: sqlite3.Row | None = self._db.execute(
            "SELECT * FROM people WHERE id = ? AND NOT gone", (person,)
        ).fetchone()
        if row is None:
            raise ApiError(404, "person_not_found", "There is nobody here by that name.")
        return row
