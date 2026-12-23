"""The DevTools protocol of a browser, over one connection to it or to one of its pages."""

import asyncio
import json
from collections.abc import Callable
from itertools import count
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from wolf_api.errors import ApiError


class Cdp:
    """One connection: each call is answered by its id. What the other
    end says unasked goes to `heard`, and `gone` is set once it is not there any more."""

    def __init__(self, link: ClientConnection) -> None:
        self._link, self._ids = link, count(1)
        self._waiting: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self.heard: Callable[[str, dict[str, Any]], None] = lambda _method, _params: None
        self.gone = asyncio.Event()
        self._reading = asyncio.create_task(self._read())

    @classmethod
    async def open(cls, url: str) -> Cdp:
        try:
            # Pictures come compressed already: doing it again is work for both ends.
            return cls(await connect(url, max_size=None, compression=None))
        except WebSocketException as error:
            # A tab that closed between being listed and being asked for.
            raise ApiError(502, "browser_failed", "The browser left.") from error

    async def call(self, method: str, **params: Any) -> dict[str, Any]:
        number = next(self._ids)
        answer: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._waiting[number] = answer
        try:
            await self._send(number, method, params)
        except ApiError:
            del self._waiting[number]
            raise
        return await answer

    async def post(self, method: str, **params: Any) -> None:
        """Asks and does not wait for the answer. What is asked is done in the order it was."""
        await self._send(next(self._ids), method, params)

    async def _send(self, number: int, method: str, params: dict[str, Any]) -> None:
        try:
            await self._link.send(json.dumps({"id": number, "method": method, "params": params}))
        except ConnectionClosed as error:
            raise ApiError(502, "browser_failed", "The browser left.") from error

    async def close(self) -> None:
        self._reading.cancel()
        await self._link.close()

    async def _read(self) -> None:
        try:
            async for raw in self._link:
                message = json.loads(raw)
                if "method" in message:
                    self.heard(message["method"], message.get("params", {}))
                    continue
                answer = self._waiting.pop(message.get("id", 0), None)
                if answer is None or answer.done():
                    continue
                if "error" in message:
                    answer.set_exception(ApiError(502, "browser_failed", str(message["error"])))
                else:
                    answer.set_result(message.get("result", {}))
        except ConnectionClosed:
            # Cut without a goodbye, as when the browser is killed: the same as gone.
            pass
        finally:
            self.gone.set()
            # The tab or the browser is gone: nobody is left waiting for an answer.
            for answer in self._waiting.values():
                if not answer.done():
                    answer.set_exception(ApiError(502, "browser_failed", "The browser left."))
