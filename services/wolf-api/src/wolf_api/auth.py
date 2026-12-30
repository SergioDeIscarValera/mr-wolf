"""Passwords, as their hashes; the cookie a login is remembered by; and the pass of `./wolf`."""

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

LIFETIME = 30 * 24 * 3600
# For how long a pass that `./wolf` signs for itself is good: one request.
PASS_LIFETIME = 60


def cookie_of(deployment: str) -> str:
    """A browser keeps one cookie of a name for a machine, whatever the port: with a name of its
    own, logging in to one deployment does not log anybody out of the one beside it."""
    return f"{deployment}_session"


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def hash_password(password: str) -> str:
    """`scrypt:salt:hash` in hex: no character an environment file would read as its own."""
    salt = secrets.token_bytes(16)
    return f"scrypt:{salt.hex()}:{_derive(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split(":")
        expected = bytes.fromhex(digest)
        derived = _derive(password, bytes.fromhex(salt))
    except ValueError:
        return False
    return scheme == "scrypt" and hmac.compare_digest(derived, expected)


def _sign(secret: str, expires: int) -> str:
    return hmac.new(secret.encode(), str(expires).encode(), hashlib.sha256).hexdigest()


def issue(secret: str, now: float | None = None) -> str:
    """A pass for the command of the deployment, signed with the key only it and the API have."""
    expires = int(now if now is not None else time.time()) + PASS_LIFETIME
    return f"{expires}.{_sign(secret, expires)}"


def valid(token: str | None, secret: str, now: float | None = None) -> bool:
    expires, _, signature = (token or "").partition(".")
    left = int(expires) - (now if now is not None else time.time()) if expires.isdigit() else 0
    if not 0 < left <= PASS_LIFETIME:
        return False
    return hmac.compare_digest(signature, _sign(secret, int(expires)))


@dataclass
class Attempts:
    """Five wrong passwords for one person close the login to them for a minute, whoever sent
    them."""

    limit: int = 5
    window: float = 60
    _failures: deque[float] = field(default_factory=deque)

    def locked(self, now: float | None = None) -> bool:
        moment = now if now is not None else time.monotonic()
        while self._failures and self._failures[0] <= moment - self.window:
            self._failures.popleft()
        return len(self._failures) >= self.limit

    def failed(self, now: float | None = None) -> None:
        self._failures.append(now if now is not None else time.monotonic())


class Door:
    """The attempts at each person: one who mistypes does not shut the rest out."""

    def __init__(self) -> None:
        self._attempts: defaultdict[str, Attempts] = defaultdict(Attempts)

    def of(self, person: str) -> Attempts:
        return self._attempts[person]
