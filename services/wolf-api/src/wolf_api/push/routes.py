"""How a device asks to be told, and to be left alone."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from wolf_api.context import Me, Wolf, require_login, token_of
from wolf_api.people.logins import entry_of
from wolf_contracts.api import Device, PushKey

router = APIRouter(prefix="/push", dependencies=[Depends(require_login)])
# The name a browser gives itself, the same for as long as it keeps it.
type Name = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")]


@router.get("/key")
async def key(wolf: Wolf) -> PushKey:
    return PushKey(key=wolf.herald.devices.public_key)


@router.put("/devices/{name}", status_code=204)
async def put(name: Name, device: Device, me: Me, request: Request, wolf: Wolf) -> None:
    if wolf.herald.devices.put(name, device, me, entry_of(token_of(request))):
        wolf.herald.greet(name, device)


@router.delete("/devices/{name}", status_code=204)
async def drop(name: Name, wolf: Wolf) -> None:
    wolf.herald.devices.drop(name)
