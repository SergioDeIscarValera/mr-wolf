"""The machine for whoever watches it: a `MachineReading` as often as they ask, until they leave."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket

from wolf_api.context import Context, Wolf, require_login
from wolf_api.machine.watch import EVERY
from wolf_api.stream import until_left
from wolf_contracts.api import MachineReading

router = APIRouter(dependencies=[Depends(require_login)])


@router.websocket("/machine")
async def machine(
    socket: WebSocket, wolf: Wolf, every: Annotated[float, Query(ge=EVERY, le=60)] = EVERY
) -> None:
    await socket.accept()
    with wolf.machine.watch(every) as readings:
        await until_left(socket, _send(socket, wolf, readings))


async def _send(socket: WebSocket, wolf: Context, readings: asyncio.Queue[MachineReading]) -> None:
    while True:
        reading = await readings.get()
        owners = {session.id: session.owner for session in wolf.registry.all()}
        loads = [
            load.model_copy(update={"owner": owners.get(load.session)}) for load in reading.sessions
        ]
        await socket.send_text(reading.model_copy(update={"sessions": loads}).model_dump_json())
