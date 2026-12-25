"""What a push carries, closed so only the browser it goes to can read it (RFC 8291), and the
signature the service that delivers it asks for (RFC 8292)."""

import base64
import os
import time
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)

CURVE = ec.SECP256R1()
# The one record of the message holds all of it, and ends with this mark.
RECORD = (4096).to_bytes(4)
LAST = b"\x02"
SIGNED_FOR = 12 * 3600
# A service wants an address of whoever sends, and none here is its business.
SENDER = "mailto:mr-wolf@example.org"


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_key() -> str:
    key = ec.generate_private_key(CURVE)
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()


def read_key(pem: str) -> ec.EllipticCurvePrivateKey:
    key = load_pem_private_key(pem.encode(), None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    return key


def public(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(hashes.SHA256(), length, salt, info).derive(secret)


def seal(
    message: bytes,
    p256dh: str,
    auth: str,
    once: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """`once` and `salt` are new for each message: they are given only to check it."""
    once, salt = once or ec.generate_private_key(CURVE), salt or os.urandom(16)
    reader, sender = decode(p256dh), public(once)
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, reader))
    secret = _derive(shared, decode(auth), b"WebPush: info\0" + reader + sender, 32)
    key = _derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _derive(secret, salt, b"Content-Encoding: nonce\0", 12)
    closed = AESGCM(key).encrypt(nonce, message + LAST, None)
    return salt + RECORD + bytes([len(sender)]) + sender + closed


def signature(endpoint: str, key: ec.EllipticCurvePrivateKey) -> str:
    place = urlsplit(endpoint)
    claims = {
        "aud": f"{place.scheme}://{place.netloc}",
        "exp": int(time.time()) + SIGNED_FOR,
        "sub": SENDER,
    }
    return f"vapid t={jwt.encode(claims, key, algorithm='ES256')}, k={encode(public(key))}"
