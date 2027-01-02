"""The events of a session over a WebSocket: one `Frame` per message, or with `batch` a list
of the frames ready together, the whole transcript at once on opening: that first list comes
even when empty, so the reader knows it holds all there was. With `brief`, the long texts of
the tools come cut: each frame is read whole from `/sessions/{id}/frames/{seq}`. The reader may
say with a `Look` whether somebody is there to see it."""

import asyncio
import contextlib
from collections.abc import Coroutine

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter

from wolf_api import closing
from wolf_api.brief import brief
from wolf_api.context import Context, Me, Wolf, require_login, session_for
from wolf_api.errors import ApiError
from wolf_api.push.herald import Herald
from wolf_api.sessions import LiveSession
from wolf_contracts.api import Change, Changed, LastSaid, Look

router = APIRouter(dependencies=[Depends(require_login)])
UNKNOWN_SESSION = 4404
# What a page says as it leaves a session, and a browser as its page goes away. A connection cut,
# by the network or by a lid closed, says neither.
LEFT, PAGE_GONE = 1000, 1001
# For how long, in seconds, one can be cut before it is noticed: a ping, the wait for it and more.
UNNOTICED = 45
SAID = TypeAdapter(list[LastSaid])


@router.websocket("/sessions/{session_id}/stream")
async def stream(
    socket: WebSocket,
    session_id: str,
    me: Me,
    wolf: Wolf,
    after: int = 0,
    batch: bool = False,
    brief: bool = False,
) -> None:
    await socket.accept()
    try:
        session = session_for(wolf, me, session_id)
    except ApiError as error:
        await socket.close(UNKNOWN_SESSION, error.problem.code)
        return
    async with asyncio.TaskGroup() as tasks:
        sending = tasks.create_task(_send(socket, session, me, after, batch, brief))
        code = await _looks(socket, session, wolf.herald)
        sending.cancel()
    if code == PAGE_GONE:
        await closing.close_left(wolf, session)


async def _looks(socket: WebSocket, session: LiveSession, herald: Herald) -> int:
    """Notes whether somebody looks at the session, as its page says it with a `Look`, until
    the page leaves. Returns the code it left with."""
    looking, code = False, LEFT
    try:
        while (message := await socket.receive())["type"] != "websocket.disconnect":
            look = Look.model_validate_json(message["text"])
            if look.on != looking:
                looking = look.on
                herald.look(session, look.on, look.idle)
        code = int(message["code"])
        return code
    finally:
        if looking:
            herald.look(session, False, 0 if code in (LEFT, PAGE_GONE) else UNNOTICED)


def _shortened(lines: list[str]) -> list[str]:
    return [brief(line) for line in lines]


async def _send(
    socket: WebSocket, session: LiveSession, person: str, after: int, batch: bool, short: bool
) -> None:
    # Whoever has the stream open is looking at the session. How they leave, `_looks` hears.
    with contextlib.suppress(WebSocketDisconnect), session.watched(person):
        if batch and after >= session.said:
            await socket.send_text("[]")
        async for ready in session.batches(after):
            after += len(ready)
            if short:
                ready = await asyncio.to_thread(_shortened, ready)
            # A page of before batches came a frame a message: it may still be open.
            for text in [f"[{','.join(ready)}]"] if batch else ready:
                await socket.send_text(text)
            session.read(after, person)
            session.tell()
        await socket.close()


@router.websocket("/changes")
async def changes(socket: WebSocket, wolf: Wolf) -> None:
    """Says which list changed, each time one does, until the listener leaves."""
    await socket.accept()
    with wolf.changes.listen() as heard:
        await until_left(socket, _tell(socket, heard))


@router.websocket("/said")
async def said(socket: WebSocket, me: Me, wolf: Wolf) -> None:
    """The last thing said in every session the caller sees, then in each that says another. It
    counts as reading none of them."""
    await socket.accept()
    with wolf.said.listen() as heard:
        await until_left(socket, _say(socket, me, wolf, heard))


async def until_left(socket: WebSocket, sending: Coroutine[None, None, None]) -> None:
    """Sends for as long as the listener is there."""
    task = asyncio.create_task(sending)
    try:
        while (await socket.receive())["type"] != "websocket.disconnect":
            pass
    finally:
        task.cancel()


async def _say(
    socket: WebSocket, person: str, wolf: Context, heard: asyncio.Queue[LiveSession]
) -> None:
    speaking = set(wolf.registry.all())
    while True:
        lines = [
            session.last
            for session in speaking
            if session.last and wolf.sharing.sees(person, session.project, session.owner)
        ]
        if lines:
            await socket.send_text(SAID.dump_json(lines).decode())
        speaking = {await heard.get()}
        while not heard.empty():
            speaking.add(heard.get_nowait())


async def _tell(socket: WebSocket, heard: asyncio.Queue[Changed]) -> None:
    while True:
        what = await heard.get()
        await socket.send_text(Change(changed=what).model_dump_json())
