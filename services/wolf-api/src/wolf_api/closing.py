"""How a session ends for good, whoever asks for it."""

import logging

from wolf_api.context import Context
from wolf_api.people.github import typed_in
from wolf_api.sessions import LiveSession

log = logging.getLogger(__name__)
# How long, in seconds, a temporary chat waits for a person whose page went without a word: a
# phone may only be locked.
ABANDONED = 3600


async def close(wolf: Context, session_id: str) -> None:
    session = wolf.registry.remove(session_id)
    await session.end()
    if wolf.terminals is not None:
        await wolf.terminals.close(session_id)
    if wolf.github is not None:
        wolf.github.leave(session_id)
        wolf.github.leave(typed_in(session_id))
    if session.project is None:
        await wolf.workspaces.erase(session.spec.cwd)


async def close_left(wolf: Context, session: LiveSession) -> None:
    """Its page is gone: a temporary chat ends with it, unless the page already asked for that."""
    if session.project is None and session in wolf.registry.all():
        await close(wolf, session.id)


async def close_abandoned(wolf: Context, after: float = ABANDONED) -> None:
    for session in wolf.registry.all():
        if session.project is None and session.abandoned(after):
            log.info("temporary chat %s was abandoned: it is erased", session.id)
            await close(wolf, session.id)
