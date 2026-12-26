import asyncio
import contextlib
import shutil
import socket
import ssl
import subprocess
from pathlib import Path
from typing import Any

from uvicorn.config import create_ssl_context

from wolf_api.serve import renewing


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
