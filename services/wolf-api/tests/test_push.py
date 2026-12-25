import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from wolf_api.push import post as posting
from wolf_api.push.devices import Devices
from wolf_api.push.fake import Phone, claims
from wolf_api.push.seal import CURVE, decode, encode, seal
from wolf_contracts.api import Notice


def test_a_push_is_sealed_as_the_standard_does_it() -> None:
    # The example of RFC 8291, appendix A.
    once = ec.derive_private_key(
        int.from_bytes(decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")), CURVE
    )
    sealed = seal(
        b"When I grow up, I want to be a watermelon",
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg",
        once,
        decode("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert encode(sealed) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLoc"
        "InmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLV"
        "WGNWQexSgSxsj_Qulcy4a-fN"
    )


async def test_a_device_that_is_gone_is_forgotten_and_a_service_that_fails_is_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(posting, "AGAIN", (0, 0))
    phone = Phone(0, 503, 201, 410)
    devices, device = Devices(), phone.device()
    devices.put("a-phone", device)
    await posting.deliver(devices, "a-phone", device, Notice(kind="hello"), phone.post)
    assert len(phone.sent) == 3 and devices.telling("jobs", None)
    assert claims(phone.sent[0], "https://push.test")["sub"]
    await posting.deliver(devices, "a-phone", device, Notice(kind="hello"), phone.post)
    assert len(phone.sent) == 4 and not devices.telling("jobs", None)


def test_the_devices_and_the_key_they_trust_outlive_the_process(tmp_path: Path) -> None:
    before = Devices(tmp_path / "devices.json")
    # A browser signs up for the key it was given.
    key = before.public_key
    assert before.put("a-phone", Phone().device(mine=True))
    before.wrote("a-phone", "s1")
    before.wrote("a-stranger", "s1")
    after = Devices(tmp_path / "devices.json")
    assert after.public_key == key
    assert not after.put("a-phone", Phone().device(mine=True))
    assert list(after.telling("finished", "s1")) == ["a-phone"]
    assert not after.telling("finished", "s2")
    assert after.telling("jobs", "s2")


def test_a_service_nobody_asked_for_notices_does_not_carry_what_seals_them() -> None:
    loaded = "import sys, wolf_api.main; print(*sys.modules)"
    said = subprocess.run(  # noqa: S603 -- the line above
        [sys.executable, "-c", loaded], capture_output=True, text=True, check=True
    )
    assert "wolf_api.push.herald" in said.stdout.split()
    assert not {"jwt", "cryptography.hazmat.primitives.asymmetric.ec"} & {*said.stdout.split()}
