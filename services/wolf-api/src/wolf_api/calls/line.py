"""The browser at the other end of a call, whose link may drop and come back."""

import time
from collections.abc import Awaitable, Callable
from struct import Struct

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from wolf_contracts.api import (
    CALL_INPUT,
    CallEnded,
    CallHushed,
    CallInput,
    CallOpened,
    CallOutput,
    CallSpoken,
)

PIECE = Struct("!I")


class Line:
    def __init__(self, call: str) -> None:
        self.call = call
        self._socket: WebSocket | None = None
        self._left_at = time.monotonic()
        # What was sent to be heard and was not yet, by piece: a link that comes back gets it again.
        self._unheard: dict[int, tuple[CallSpoken, bytes]] = {}

    @property
    def silent_for(self) -> float:
        """How long, in seconds, nobody has been at the other end."""
        return 0 if self._socket else time.monotonic() - self._left_at

    async def carry(
        self,
        socket: WebSocket,
        sound: Callable[[bytes], None],
        told: Callable[[CallInput], Awaitable[None]],
    ) -> None:
        """Hands over what comes from the browser until its link drops."""
        self._socket = socket
        await self.tell(CallOpened(call=self.call))
        for spoken, wave in list(self._unheard.values()):
            await self._play(spoken, wave)
        try:
            while (message := await socket.receive())["type"] != "websocket.disconnect":
                if heard := message.get("bytes"):
                    sound(heard)
                elif text := message.get("text"):
                    await told(CALL_INPUT.validate_json(text))
        except ValidationError:
            await socket.close(1003, "invalid_request")
        finally:
            if self._socket is socket:
                self._socket, self._left_at = None, time.monotonic()

    async def tell(self, what: CallOutput) -> None:
        await self._send(what.model_dump_json())

    async def play(self, spoken: CallSpoken, wave: bytes) -> None:
        self._unheard[spoken.piece] = spoken, wave
        await self._play(spoken, wave)

    def played(self, piece: int) -> None:
        self._unheard.pop(piece, None)

    async def hush(self) -> None:
        self._unheard.clear()
        await self.tell(CallHushed())

    async def end(self, ended: CallEnded) -> None:
        await self.tell(ended)
        if self._socket is not None:
            await self._socket.close()

    async def _play(self, spoken: CallSpoken, wave: bytes) -> None:
        await self.tell(spoken)
        await self._send(PIECE.pack(spoken.piece) + wave)

    async def _send(self, what: str | bytes) -> None:
        if self._socket is None:
            return
        try:
            if isinstance(what, str):
                await self._socket.send_text(what)
            else:
                await self._socket.send_bytes(what)
        except WebSocketDisconnect, RuntimeError:
            # It dropped while it was written to: whoever reads from it finds out.
            pass
