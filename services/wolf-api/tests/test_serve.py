import asyncio
import contextlib
import logging
import shutil
import socket
import ssl
import subprocess
import sys
from base64 import b64encode
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.responses import StreamingResponse
from uvicorn.config import create_ssl_context

from wolf_api import serve
from wolf_api.serve import renewing

UPGRADE = (
    b"Connection: Upgrade\r\nUpgrade: websocket\r\n"
    b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + b64encode(bytes(16)) + b"\r\n"
)


def issue(where: Path, name: str) -> tuple[Path, Path]:
    cert, key = where / f"{name}.crt", where / f"{name}.key"
    ask = "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 1"
    subprocess.run(  # noqa: S603 -- written here
        [*ask.split(), "-subj", f"/CN={name}", "-keyout", key, "-out", cert],
        check=True,
        capture_output=True,
    )
    return cert, key


async def test_a_renewed_certificate_is_served_without_a_restart(tmp_path: Path) -> None:
    old, new = issue(tmp_path, "old"), issue(tmp_path, "new")
    live = (tmp_path / "live.crt", tmp_path / "live.key")

    def put(pair: tuple[Path, Path]) -> None:
        for source, target in zip(pair, live, strict=True):
            shutil.copy(source, target)

    put(old)

    def load() -> ssl.SSLContext:
        return create_ssl_context(*live, None, ssl.PROTOCOL_TLS_SERVER, ssl.CERT_NONE, None, None)

    server = await asyncio.start_server(
        lambda _, writer: writer.close(), "127.0.0.1", 0, ssl=renewing(live, load)
    )
    port = server.sockets[0].getsockname()[1]

    async def served() -> str:
        return await asyncio.to_thread(ssl.get_server_certificate, ("127.0.0.1", port))

    async with server:
        assert await served() == old[0].read_text()
        # Half a renewal: the certificate is there and its key is not yet.
        shutil.copy(new[0], live[0])
        assert await served() == old[0].read_text()
        put(new)
        assert await served() == new[0].read_text()


async def test_a_client_that_leaves_halfway_loses_its_connection_once(tmp_path: Path) -> None:
    faults: list[dict[str, Any]] = []
    asyncio.get_running_loop().set_exception_handler(lambda _, fault: faults.append(fault))
    gone = asyncio.Event()

    async def download(_: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                writer.write(bytes(65536))
                await writer.drain()
        except ConnectionError:
            gone.set()

    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(*issue(tmp_path, "server"))
    trusting = ssl.create_default_context(cafile=tmp_path / "server.crt")
    trusting.check_hostname = False

    def join(port: int) -> socket.socket:
        client = socket.create_connection(("127.0.0.1", port))
        return socket.socket(fileno=trusting.wrap_socket(client).detach())

    async with await asyncio.start_server(download, "127.0.0.1", 0, ssl=context) as server:
        client = await asyncio.to_thread(join, server.sockets[0].getsockname()[1])
        await asyncio.sleep(0.1)
        # Emptied while the server cannot run: its next write fits, and the one after finds nobody.
        client.setblocking(False)
        with contextlib.suppress(BlockingIOError):
            while client.recv(1 << 20):
                pass
        client.close()
        await asyncio.wait_for(gone.wait(), 5)
        await asyncio.sleep(0)
    assert faults == []


@pytest.mark.parametrize(
    ("path", "headers", "idle_for"),
    [("/", b"", 5), ("/", b"", 0), ("/slow", b"", 5), ("/", UPGRADE, 5)],
    ids=["idle", "idle for too long", "under way", "websocket"],
)
async def test_a_stop_does_not_wait_for_a_goodbye_that_is_never_said(
    path: str,
    headers: bytes,
    idle_for: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    cert, key = issue(tmp_path, "server")
    given: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda _, **options: given.update(options))
    monkeypatch.setattr(
        sys, "argv", ["wolf-api", "--port", "0", "--cert", str(cert), "--key", str(key)]
    )
    monkeypatch.setattr(serve, "ENDS_WITHIN", 2)
    monkeypatch.setattr(serve, "PARTS_WITHIN", 0.1)
    serve.main()
    given |= {"factory": False, "log_config": None, "timeout_keep_alive": idle_for}

    app = FastAPI()

    @app.get("/slow")
    async def answer() -> StreamingResponse:
        async def parts() -> AsyncIterator[bytes]:
            yield b"on its way"
            await asyncio.sleep(0.5)

        return StreamingResponse(parts())

    @app.websocket("/")
    async def listen(page: WebSocket) -> None:
        await page.accept()
        await page.receive()

    server = uvicorn.Server(uvicorn.Config(app, **given))
    serving = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110, uvicorn has no event to wait on
        await asyncio.sleep(0.01)

    def join(port: int) -> ssl.SSLSocket:
        trusting = ssl.create_default_context(cafile=cert)
        trusting.check_hostname = False
        trusting.minimum_version = ssl.TLSVersion.TLSv1_2
        client = trusting.wrap_socket(socket.create_connection(("127.0.0.1", port), 10))
        client.sendall(f"GET {path} HTTP/1.1\r\nHost: wolf\r\n".encode() + headers + b"\r\n")
        assert client.recv(64).startswith(b"HTTP/1.1 ")
        return client

    # It stays open and never reads again, as an idle connection of a browser does.
    with await asyncio.to_thread(join, server.servers[0].sockets[0].getsockname()[1]):
        await asyncio.sleep(0.1)
        server.should_exit = True
        await serving
    assert [entry for entry in caplog.records if entry.levelno >= logging.ERROR] == []
