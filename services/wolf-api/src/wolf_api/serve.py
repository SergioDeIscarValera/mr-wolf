"""The command `wolf-api`: the service on an address, over TLS when it is given a certificate."""

import argparse
import logging
import ssl
from collections.abc import Callable
from pathlib import Path

import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol
from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol

log = logging.getLogger("uvicorn.error")
# How long, in seconds, a stop waits for the requests under way. A phone out of reach or a video
# on pause never ends its own, and the sessions are closed only after them.
ENDS_WITHIN = 5
# How long, in seconds, a stop waits for the goodbye of a connection with nothing left to do. Over
# TLS a browser leaves it unsaid on an idle one, and a phone out of reach never says it.
PARTS_WITHIN = 1


def renewing(files: tuple[Path, Path], load: Callable[[], ssl.SSLContext]) -> ssl.SSLContext:
    """A context that serves the certificate on disk as it is renewed: a restart would end
    every turn that is running. One that cannot be read leaves the last good one in use."""

    def stamp() -> list[int]:
        return [file.stat().st_mtime_ns for file in files]

    seen, current = stamp(), load()
    front = current

    def pick(connection: ssl.SSLSocket | ssl.SSLObject, _name: str | None, _: object) -> None:
        nonlocal seen, current
        try:
            if (now := stamp()) != seen:
                current = load()
                seen = now
                log.info("serving the renewed certificate")
        except OSError as error:
            log.warning("the certificate cannot be read, the last one stays: %s", error)
        connection.context = current

    front.sni_callback = pick
    return front


class PromptHTTP(H11Protocol):
    def shutdown(self) -> None:
        # Closed twice, a TLS transport lets go of its connection and can no longer abort it.
        if not self.transport.is_closing():
            super().shutdown()
        self.part()

    def part(self) -> None:
        over = self.transport.is_closing()
        self.loop.call_later(PARTS_WITHIN, self.transport.abort if over else self.part)


class PromptWebSocket(WebSocketsSansIOProtocol):
    """Cuts whoever leaves a ping without an answer, and everybody on a stop, instead of waiting
    for their goodbye: over TLS that is 30 seconds more of taking them for present."""

    def keepalive_timeout(self) -> None:
        self.transport.abort()

    def shutdown(self) -> None:
        super().shutdown()
        self.transport.abort()


def main() -> None:
    parser = argparse.ArgumentParser(prog="wolf-api", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cert", type=Path, help="the certificate and its chain, in PEM")
    parser.add_argument("--key", type=Path, help="its private key, in PEM")
    args = parser.parse_args()
    if bool(args.cert) != bool(args.key):
        parser.error("--cert and --key go together")
    uvicorn.run(
        "wolf_api.main:app",
        factory=True,
        host=args.host,
        port=args.port,
        timeout_graceful_shutdown=ENDS_WITHIN,
        ssl_certfile=args.cert,
        ssl_keyfile=args.key,
        ssl_context_factory=(lambda _, load: renewing((args.cert, args.key), load))
        if args.cert
        else None,
        http=PromptHTTP,
        ws=PromptWebSocket,
    )
