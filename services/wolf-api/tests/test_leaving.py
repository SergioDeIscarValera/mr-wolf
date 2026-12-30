import asyncio
import sys
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import pytest

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.browser import ManagedBrowser
from wolf_api.settings import Settings
from wolf_voice.transcriber import Transcriber

FAILS = (sys.executable, "-c", "")


@pytest.mark.parametrize("path", ["/dictation", "/browser"])
async def test_whoever_left_before_a_door_failed_to_open_makes_no_error(
    path: str, tmp_path: Path
) -> None:
    app = create_app(
        GuardedEngine(FakeEngine(), UsageGuard(limits={})),
        Settings(projects_root=tmp_path, hears=True),
        browser=ManagedBrowser(FAILS, tmp_path / "browser"),
        voice=Transcriber(FAILS),
    )
    tried: list[str] = []

    async def receive() -> MutableMapping[str, Any]:
        if not tried:
            return {"type": "websocket.connect"}
        return await asyncio.Future()

    async def send(message: MutableMapping[str, Any]) -> None:
        tried.append(message["type"])
        if message["type"] != "websocket.accept":
            # What a server raises once the connection is lost.
            raise OSError

    scope = {"type": "websocket", "path": path, "query_string": b"", "headers": []}
    await app(scope, receive, send)
    assert tried == ["websocket.accept", "websocket.close"]
