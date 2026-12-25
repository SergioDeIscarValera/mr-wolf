"""A device that takes notices, for the tests: it reads what only it can read."""

import asyncio
from collections.abc import Mapping

import jwt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from wolf_api.push.seal import CURVE, decode, encode, public
from wolf_contracts.api import Device, Notice, Topic

ALL: tuple[Topic, ...] = ("waiting", "finished", "jobs", "machine")


class Phone:
    """The device and the service that delivers to it, in one: `post` is what the API calls."""

    def __init__(self, *answers: int, place: str = "https://push.test/phone") -> None:
        self.place, self._key, self._auth = place, ec.generate_private_key(CURVE), bytes(range(16))
        self._answers = list(answers)
        self.sent: list[Mapping[str, str]] = []
        self.told: asyncio.Queue[Notice] = asyncio.Queue()

    def device(self, *topics: Topic, mine: bool = False) -> Device:
        return Device(
            endpoint=self.place,
            p256dh=encode(public(self._key)),
            auth=encode(self._auth),
            topics=list(topics or ALL),
            mine=mine,
        )

    async def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> int:
        self.sent.append(headers)
        if url == self.place:
            self.told.put_nowait(Notice.model_validate_json(self.read(body)))
        return self._answers.pop(0) if self._answers else 201

    def read(self, body: bytes) -> bytes:
        def derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
            return HKDF(hashes.SHA256(), length, salt, info).derive(secret)

        salt, sender, closed = body[:16], body[21:86], body[86:]
        point = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, sender)
        info = b"WebPush: info\0" + public(self._key) + sender
        secret = derive(self._key.exchange(ec.ECDH(), point), self._auth, info, 32)
        key = derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
        nonce = derive(secret, salt, b"Content-Encoding: nonce\0", 12)
        return AESGCM(key).decrypt(nonce, closed, None).rstrip(b"\x02")

    async def next(self) -> Notice:
        return await asyncio.wait_for(self.told.get(), 5)

    async def quiet(self) -> bool:
        await asyncio.sleep(0.05)
        return self.told.empty()


def claims(headers: Mapping[str, str], audience: str) -> dict[str, object]:
    """What the signature of a push says, once it is checked with the key it comes with."""
    token, _, key = headers["Authorization"].removeprefix("vapid t=").partition(", k=")
    signer = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, decode(key))
    said: dict[str, object] = jwt.decode(token, signer, algorithms=["ES256"], audience=audience)
    return said
