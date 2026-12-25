"""The devices that take notices, and the key of this deployment they were given for."""

import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)

from wolf_api.files import write_whole
from wolf_api.push.seal import CURVE, encode, public
from wolf_contracts.api import Device, Topic

# How many sessions a device is known to have written to: the last ones.
WRITTEN = 200


class Devices:
    """In memory, and in one file when given a path."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._devices: dict[str, Device] = {}
        self._written: dict[str, list[str]] = {}
        self._pem = ""
        if path is not None and path.exists():
            held = json.loads(path.read_text())
            self._pem, self._written = held["key"], held["written"]
            self._devices = {
                name: Device.model_validate(device) for name, device in held["devices"].items()
            }
        self.key = self._key()

    @property
    def public_key(self) -> str:
        return encode(public(self.key))

    def put(self, name: str, device: Device) -> bool:
        """Says whether it is new here."""
        new = name not in self._devices
        self._devices[name] = device
        self._save()
        return new

    def drop(self, name: str) -> None:
        if self._devices.pop(name, None) is not None:
            self._written.pop(name, None)
            self._save()

    def wrote(self, name: str, session: str) -> None:
        """Notes that a prompt was sent to that session from this device."""
        written = self._written.get(name, [])
        if name in self._devices and session not in written:
            self._written[name] = [*written, session][-WRITTEN:]
            self._save()

    def telling(self, topic: Topic, session: str | None) -> dict[str, Device]:
        """The devices that want to be told of `topic`, when it is about that session. Nobody
        writes to a job: whoever wants to know of them wants them all."""
        return {
            name: device
            for name, device in self._devices.items()
            if topic in device.topics
            and (
                not device.mine
                or topic in ("jobs", "machine")
                or session in self._written.get(name, [])
            )
        }

    def _key(self) -> ec.EllipticCurvePrivateKey:
        if not self._pem:
            pem = ec.generate_private_key(CURVE).private_bytes(
                Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
            )
            self._pem = pem.decode()
        key = load_pem_private_key(self._pem.encode(), None)
        assert isinstance(key, ec.EllipticCurvePrivateKey)
        return key

    def _save(self) -> None:
        if self._path is not None:
            devices = {name: device.model_dump() for name, device in self._devices.items()}
            kept = {"key": self._pem, "devices": devices, "written": self._written}
            write_whole(self._path, json.dumps(kept))
