"""What makes a job happen: when one is due, a new session of its project is told its prompt."""

import asyncio
import logging

from wolf_agent.engine import EngineError
from wolf_api.context import Context
from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession, spec_for
from wolf_contracts.api import SessionRequest
from wolf_contracts.engine import Job, Prompt, TurnFinished

log = logging.getLogger(__name__)
# How often the jobs are looked at, in seconds: a job starts within this of its moment.
EVERY = 20
ALONE = (
    "[Scheduled job “{name}”, started by its schedule: nobody is watching this session now, "
    "and it knows nothing of the conversation that scheduled it. Do the work, then say "
    "plainly what you did and what you found: it is read later. Ask a question only when "
    "you cannot go on without the answer.{who}]\n\n{prompt}"
)


async def run(wolf: Context, job: Job) -> LiveSession | None:
    """Opens the session of one run and starts its turn. A run that cannot start says why in
    its session, when it got as far as having one."""
    prompt = Prompt(text=job.prompt, sender=job.name, job=True, author=job.owner)
    session: LiveSession | None = None
    try:
        request = SessionRequest(project=job.project, model=job.model, effort=job.effort)
        spec = spec_for(wolf.settings, request)
        session = LiveSession(job.project, spec, wolf.engine.open, job=job.name, owner=job.owner)
        wolf.registry.add(session)
        who = session.introduction(job.owner)
        who = f" It was scheduled by {who}." if who else ""
        await session.send(prompt, told=ALONE.format(name=job.name, who=who, prompt=job.prompt))
    except (ApiError, EngineError) as error:
        log.warning("job %s (%s) did not start: %s", job.id, job.name, error)
        if session is not None:
            await session.write(prompt, TurnFinished(outcome="failed", detail=str(error)))
    return session


async def run_due(wolf: Context) -> None:
    for job in wolf.jobs.due():
        session = await run(wolf, job)
        # Noted whatever came of it: a job that cannot start is not tried again every moment.
        wolf.jobs.ran(job.id, session.id if session else None)


async def watch(wolf: Context, every: float = EVERY) -> None:
    while True:
        await asyncio.sleep(every)
        try:
            await run_due(wolf)
        except Exception:
            # One bad job must not stop every other from ever running again.
            log.exception("the jobs could not be run")
