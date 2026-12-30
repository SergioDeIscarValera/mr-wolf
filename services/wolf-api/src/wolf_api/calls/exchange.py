"""The calls under way: one for each person, held for them when their link drops."""

import asyncio
from collections.abc import Awaitable, Callable

from wolf_api.calls.call import Call
from wolf_api.sessions import Entry, LiveSession
from wolf_contracts.api import CallEnded
from wolf_voice.listener import Listener


class Exchange:
    def __init__(self, listener: Callable[[], Listener] = Listener) -> None:
        """`listener`: what notices a voice in each call."""
        self.listener = listener
        self._calls: dict[str, tuple[Call, asyncio.Task[None]]] = {}

    @property
    def busy(self) -> bool:
        return bool(self._calls)

    def held(self, person: str, call: str) -> Call | None:
        """The call of that id, when it is theirs and goes on."""
        one, _ = self._calls.get(person, (None, None))
        return one if one and one.line.call == call else None

    def hear(self, session: LiveSession, entry: Entry) -> None:
        for call, _ in self._calls.values():
            call.overhear(session, entry)

    async def start(self, person: str, call: Call, after: Callable[[], Awaitable[None]]) -> None:
        """Has the call go on until it ends, whatever its link does, and then does what is left to
        do `after` it. Another the person was in ends."""
        await self.leave(person)

        async def go() -> None:
            try:
                await call.line.end(CallEnded(why=await call.run()))
            finally:
                if self.held(person, call.line.call):
                    del self._calls[person]
                await after()

        self._calls[person] = call, asyncio.create_task(go())

    async def leave(self, person: str) -> None:
        if person in self._calls:
            call, going = self._calls[person]
            call.end("elsewhere")
            await going

    async def close(self) -> None:
        for person in list(self._calls):
            await self.leave(person)
