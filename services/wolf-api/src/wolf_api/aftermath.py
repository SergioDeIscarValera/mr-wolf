"""What a restart leaves to do: each session whose work it cut is told, and goes on by itself."""

import logging

from wolf_api.context import Context
from wolf_contracts.engine import Prompt

log = logging.getLogger(__name__)
CUT = (
    "[The service that runs this session restarted, and that ended the work you had left "
    "running, listed below. Nobody is asking you anything: this comes from the service, and "
    "whoever you work for may not know. See what each one left half done, start again what is "
    "still needed, then say plainly what was cut and what you did about it. If a turn of yours "
    "was under way, it was cut too.]\n\n{tasks}"
)


async def tell(wolf: Context) -> None:
    """One session after another: each starts an engine."""
    for session in wolf.registry.all():
        lost = session.lost
        if not lost or session.archived or (session.project or "") in wolf.archive:
            continue
        log.info("session %s is told of %d tasks the restart cut", session.id, len(lost))
        tasks = "\n".join(f"- {task}" for task in lost)
        prompt = Prompt(text=tasks, restart=True, author=session.owner)
        try:
            await session.begin(prompt, CUT.format(tasks=tasks))
        except Exception:
            # One that cannot be told must not keep the rest from it.
            log.exception("session %s could not be told of the restart", session.id)
