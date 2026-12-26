"""The machine for whoever watches it: one `MachineReading` a second, until they leave."""

import asyncio

from fastapi import APIRouter, Depends, WebSocket

from wolf_api.context import Context, Wolf, require_login
from wolf_contracts.api import MachineReading

router = APIRouter(dependencies=[Depends(require_login)])


@router.websocket("/machine")
async def machine(socket: WebSocket, wolf: Wolf) -> None:
    await socket.accept()
    with wolf.machine.watch() as readings:
        sending = asyncio.create_task(_send(socket, wolf, readings))
        try:
            while (await socket.receive())["type"] != "websocket.disconnect":
                pass
        finally:
            sending.cancel()


async def _send(socket: WebSocket, wolf: Context, readings: asyncio.Queue[MachineReading]) -> None:
    while True:
        reading = await readings.get()
        owners = {session.id: session.owner for session in wolf.registry.all()}
        loads = [
            load.model_copy(update={"owner": owners.get(load.session)}) for load in reading.sessions
        ]
        await socket.send_text(reading.model_copy(update={"sessions": loads}).model_dump_json())
