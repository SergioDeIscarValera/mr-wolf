"""The terminal of a session in a chat: what its shell says going out, what is typed coming in.

What the shell says and what is typed go as bytes. The rest is text: the size of the terminal
and a command to leave at its prompt, coming in; whether it was left there, going out.
"""

import asyncio

from fastapi import APIRouter, Depends, WebSocket
from pydantic import ValidationError

from wolf_api.context import Me, Wolf, require_login, session_for
from wolf_api.errors import ApiError
from wolf_api.people.github import typed_in
from wolf_api.terminal import Shell, Viewer
from wolf_contracts.api import TERMINAL_INPUT, TerminalCommand, TerminalSize, TerminalWritten

router = APIRouter(dependencies=[Depends(require_login)])
# More than a key and its echo: a burst, whose next reads are a few milliseconds away. It goes
# out in one frame once they are in, not as hundreds of small ones each the viewer handles.
BURST = 1024
GATHER = 0.002
NO_TERMINAL = 4404
# The shell ended: another starts when the viewer asks again.
ENDED = 4410


async def _show(socket: WebSocket, viewer: Viewer) -> None:
    while True:
        await viewer.ready.wait()
        if len(viewer.pending) >= BURST:
            await asyncio.sleep(GATHER)
        if data := viewer.take():
            await socket.send_bytes(data)
        elif viewer.ended:
            return


async def _take(socket: WebSocket, shell: Shell) -> None:
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if typed := message.get("bytes"):
            shell.write(typed)
            continue
        try:
            asked = TERMINAL_INPUT.validate_json(message.get("text") or "")
        except ValidationError:
            continue
        match asked:
            case TerminalSize(cols=cols, rows=rows):
                shell.resize(cols, rows)
            case TerminalCommand(command=command):
                written = TerminalWritten(written=shell.leave_at_prompt(command))
                await socket.send_text(written.model_dump_json())


@router.websocket("/sessions/{session_id}/terminal")
async def terminal(socket: WebSocket, session_id: str, me: Me, wolf: Wolf) -> None:
    await socket.accept()
    try:
        session = session_for(wolf, me, session_id)
    except ApiError as error:
        await socket.close(NO_TERMINAL, error.problem.code)
        return
    if wolf.terminals is None:
        await socket.close(NO_TERMINAL, "no_terminal")
        return
    acting = None
    if wolf.github is not None:
        wolf.github.act(typed_in(session.id), me)
        acting = wolf.github.of(typed_in(session.id))
    shell = await wolf.terminals.open(session.id, session.spec.cwd, acting)
    with shell.watched() as viewer:
        showing = asyncio.create_task(_show(socket, viewer))
        taking = asyncio.create_task(_take(socket, shell))
        try:
            await asyncio.wait({showing, taking}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            showing.cancel()
            taking.cancel()
        if showing.done() and not showing.cancelled() and showing.exception() is None:
            await socket.close(ENDED, "ended")
