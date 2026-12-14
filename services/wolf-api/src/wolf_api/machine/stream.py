"""The machine for whoever watches it: one `MachineReading` a second, until they leave."""

import asyncio

from fastapi import APIRouter, Depends, WebSocket

from wolf_api.context import Wolf, require_login
from wolf_contracts.api import MachineReading

router = APIRouter(dependencies=[Depends(require_login)])


@router.websocket("/machine")
async def machine(socket: WebSocket, wolf: Wolf) -> None:
    await socket.accept()
    with wolf.machine.watch() as readings:
        sending = asyncio.create_task(_send(socket, readings))
        try:
            while (await socket.receive())["type"] != "websocket.disconnect":
                pass
        finally:
            sending.cancel()


async def _send(socket: WebSocket, readings: asyncio.Queue[MachineReading]) -> None:
    while True:
        await socket.send_text((await readings.get()).model_dump_json())
