"""Hands a notice to the service that delivers it: the one of the browser of each device."""

import asyncio
import logging
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping

from wolf_api.push.devices import Devices
from wolf_contracts.api import Device, Notice

log = logging.getLogger(__name__)
type Post = Callable[[str, bytes, Mapping[str, str]], Awaitable[int]]
# For how long a service holds a notice for a device that is off.
HELD = 24 * 3600
TIMEOUT = 20
# When it is tried again, in seconds, after the network or the service failed.
AGAIN = (5, 30)
GONE = (404, 410)
URGENT = ("question", "permission")


async def over_https(url: str, body: bytes, headers: Mapping[str, str]) -> int:
    """The status it was answered with, or 0 when nobody answered."""

    def ask() -> int:
        request = urllib.request.Request(url, body, dict(headers))  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310
                return int(answer.status)
        except urllib.error.HTTPError as refused:
            return refused.code
        except OSError:
            return 0

    return await asyncio.to_thread(ask)


async def deliver(
    devices: Devices, name: str, device: Device, notice: Notice, post: Post = over_https
) -> None:
    # Not before there is something to send: see `Devices.key`.
    from wolf_api.push.seal import seal, signature

    body = seal(notice.model_dump_json().encode(), device.p256dh, device.auth)
    headers = {
        "Authorization": signature(device.endpoint, devices.key),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(HELD),
        "Urgency": "high" if notice.kind in URGENT else "normal",
    }
    if notice.session:
        # Of what waits for a device that is off, the last word of each session is enough.
        headers["Topic"] = notice.session[:32]
    for wait in (*AGAIN, None):
        status = await post(device.endpoint, body, headers)
        if status in GONE:
            devices.drop(name)
        if 0 < status < 500 and status != 429:
            break
        if wait is not None:
            await asyncio.sleep(wait)
    log.info("notice %s to device %s: %d", notice.kind, name, status)
