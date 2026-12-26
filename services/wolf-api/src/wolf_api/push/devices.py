"""The devices that take notices, and the key of this deployment they were given for."""

import json
from collections.abc import Callable
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from wolf_api.files import write_whole
from wolf_contracts.api import Device, Topic
from wolf_contracts.engine import ADMIN

if TYPE_CHECKING:
    from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePrivateKey

# How many sessions a device is known to have written to: the last ones.
WRITTEN = 200


class Devices:
    """In memory, and in one file when given a path."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._devices: dict[str, Device] = {}
        self._written: dict[str, list[str]] = {}
        # Whose each one is, by id. One nobody is written down for is the administrator's.
        self._people: dict[str, str] = {}
        # The login each one asked through: turned away, it hears no more either.
        self._logins: dict[str, str] = {}
        self._pem = ""
        if path is not None and path.exists():
            held = json.loads(path.read_text())
            self._pem, self._written = held["key"], held["written"]
            self._people, self._logins = held.get("people", {}), held.get("logins", {})
            self._devices = {
                name: Device.model_validate(device) for name, device in held["devices"].items()
            }

    @cached_property
    def key(self) -> EllipticCurvePrivateKey:
        # Not before a device asks for it: what it needs is more memory than all of this.
        from wolf_api.push import seal

        if not self._pem:
            self._pem = seal.new_key()
            self._save()
        return seal.read_key(self._pem)

    @property
    def public_key(self) -> str:
        from wolf_api.push import seal

        return seal.encode(seal.public(self.key))

    def put(self, name: str, device: Device, person: str = ADMIN, login: str = "") -> bool:
        """Says whether it is new here."""
        new = name not in self._devices
        self._devices[name] = device
        self._people[name], self._logins[name] = person, login
        self._save()
        return new

    def drop(self, name: str) -> None:
        if self._devices.pop(name, None) is not None:
            self._written.pop(name, None)
            self._people.pop(name, None)
            self._logins.pop(name, None)
            self._save()

    def drop_all(self, person: str, but: str | None = None) -> None:
        """Those of a person, except the one that asked through the login `but`."""
        for name in [name for name in self._devices if self._person(name) == person]:
            if but is None or self._logins.get(name) != but:
                self.drop(name)

    def drop_from(self, login: str) -> None:
        for name in [name for name, through in self._logins.items() if through == login]:
            self.drop(name)

    def wrote(self, name: str, session: str) -> None:
        """Notes that a prompt was sent to that session from this device."""
        written = self._written.get(name, [])
        if name in self._devices and session not in written:
            self._written[name] = [*written, session][-WRITTEN:]
            self._save()

    def telling(
        self, topic: Topic, session: str | None, concerns: Callable[[str], bool] = lambda _: True
    ) -> dict[str, Device]:
        """The devices that want to be told of `topic`, when it is about that session, of the
        people it `concerns`. Nobody writes to a job: whoever wants to know of them wants them
        all."""
        return {
            name: device
            for name, device in self._devices.items()
            if topic in device.topics
            and concerns(self._person(name))
            and (
                not device.mine
                or topic in ("jobs", "machine")
                or session in self._written.get(name, [])
            )
        }

    def _person(self, name: str) -> str:
        return self._people.get(name, ADMIN)

    def _save(self) -> None:
        if self._path is not None:
            devices = {name: device.model_dump() for name, device in self._devices.items()}
            kept = {"key": self._pem, "devices": devices, "written": self._written}
            kept |= {"people": self._people, "logins": self._logins}
            write_whole(self._path, json.dumps(kept))
