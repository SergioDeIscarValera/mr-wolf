"""The events of a session over a WebSocket, one `Frame` per message."""

import asyncio

from fastapi import APIRouter, Depends, WebSocket

from wolf_api.context import Wolf, require_login
from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession

router = APIRouter(dependencies=[Depends(require_login)])
UNKNOWN_SESSION = 4404


@router.websocket("/sessions/{session_id}/stream")
async def stream(socket: WebSocket, session_id: str, wolf: Wolf, after: int = 0) -> None:
    await socket.accept()
    try:
        session = wolf.registry.get(session_id)
    except ApiError as error:
        await socket.close(UNKNOWN_SESSION, error.problem.code)
        return
    sending = asyncio.create_task(_send(socket, session, after))
    leaving = asyncio.create_task(socket.receive())
    done, pending = await asyncio.wait({sending, leaving}, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    if sending in done:
        await socket.close()


async def _send(socket: WebSocket, session: LiveSession, after: int) -> None:
    async for frame in session.frames(after):
        await socket.send_text(frame.model_dump_json())
        # Whoever has the stream open is looking at the session.
        session.read(frame.seq)
