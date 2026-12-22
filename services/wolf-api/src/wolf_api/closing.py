"""How a session ends for good, whoever asks for it."""

from wolf_api.context import Context


async def close(wolf: Context, session_id: str) -> None:
    session = wolf.registry.remove(session_id)
    await session.end()
    if wolf.terminals is not None:
        await wolf.terminals.close(session_id)
    if session.project is None:
        await wolf.workspaces.erase(session.spec.cwd)
