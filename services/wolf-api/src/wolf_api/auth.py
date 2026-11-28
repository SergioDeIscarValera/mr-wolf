"""One password for one user: a hash to check it and a signed cookie to remember it."""

import hashlib
import hmac
import secrets
import time
from collections import deque
from dataclasses import dataclass, field

COOKIE = "wolf_session"
LIFETIME = 30 * 24 * 3600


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
    """A token that says until when its holder is logged in, signed so nobody else can write one."""
    expires = int(now if now is not None else time.time()) + LIFETIME
    return f"{expires}.{_sign(secret, expires)}"


def valid(token: str | None, secret: str, now: float | None = None) -> bool:
    expires, _, signature = (token or "").partition(".")
    if not expires.isdigit() or int(expires) <= (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(signature, _sign(secret, int(expires)))


@dataclass
class Attempts:
    """Five wrong passwords close the login for a minute, whoever sent them."""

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
