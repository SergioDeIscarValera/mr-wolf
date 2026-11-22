"""What every route depends on, handed over in one piece."""

from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends
from starlette.requests import HTTPConnection

from wolf_agent.guarded import GuardedEngine
from wolf_api.registry import SessionRegistry
from wolf_api.settings import Settings


@dataclass(frozen=True)
class Context:
    engine: GuardedEngine
    settings: Settings
    registry: SessionRegistry


def _context(connection: HTTPConnection) -> Context:
    return cast(Context, connection.app.state.context)


Wolf = Annotated[Context, Depends(_context)]
