"""Tools for a Claude session to schedule work that runs by itself, later or again and again."""

from datetime import datetime
from typing import Any

import claude_agent_sdk as sdk

from wolf_agent.claude_peers import Asker
from wolf_contracts import engine as wire

SCHEDULE = (
    "Five cron fields, `minute hour day-of-month month day-of-week`, in the local time of "
    "this machine: `0 9 * * 1-5` is nine in the morning on weekdays, `*/30 * * * *` every "
    "half hour. Or one moment, for a job that runs once: `2026-12-01T09:00`."
)


def _said(text: str, failed: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "is_error": failed}


def _moment(at: float | None) -> str:
    return datetime.fromtimestamp(at).strftime("%a %Y-%m-%d %H:%M") if at else "never"


def _line(job: wire.Job) -> str:
    runs = "paused" if job.paused else f"next {_moment(job.next_at)}"
    return (
        f"{job.id}  {job.name}  [{job.schedule}]  {runs}  last {_moment(job.last_at)}  "
        f"project {job.project}\n    {job.prompt}"
    )


def job_tools(ask: Asker) -> list[sdk.SdkMcpTool[Any]]:
    async def order(action: str, **fields: Any) -> dict[str, Any]:
        reply = await ask(
            lambda request_id: wire.JobOrder.model_validate(
                {"request_id": request_id, "action": action, **fields}
            )
        )
        if not isinstance(reply, wire.JobReply):
            return _said("The order could not be handed over.", failed=True)
        return _said(reply.text, failed=reply.failed)

    @sdk.tool(
        "list_jobs",
        "List the scheduled jobs of this control room, with the time it is now. Each has an "
        "id, a name, its schedule, when it runs next and last ran, its project and its prompt.",
        {"type": "object", "properties": {}},
    )
    async def list_jobs(_arguments: dict[str, Any]) -> dict[str, Any]:
        answer = await ask(lambda request_id: wire.JobsRequest(request_id=request_id))
        now = f"It is {_moment(datetime.now().timestamp())}."
        if not isinstance(answer, wire.JobsAnswer) or not answer.jobs:
            return _said(f"{now} There is no job.")
        return _said("\n".join([now, *(_line(job) for job in answer.jobs)]))

    @sdk.tool(
        "schedule_job",
        "Schedule a job: a prompt that runs by itself when it is due, each time in a new "
        "session of the project you are working in, with nobody watching and none of this "
        "conversation. Write the prompt so it stands alone: what to do, where, and what to "
        "leave behind. Use it when the person asks for something later or regularly. Check "
        "the time with list_jobs first when the person says it relative to now.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "A few words a person knows it by."},
                "prompt": {"type": "string", "description": "What the session is told to do."},
                "schedule": {"type": "string", "description": SCHEDULE},
            },
            "required": ["name", "prompt", "schedule"],
        },
    )
    async def schedule_job(arguments: dict[str, Any]) -> dict[str, Any]:
        return await order(
            "create",
            name=str(arguments["name"]),
            prompt=str(arguments["prompt"]),
            schedule=str(arguments["schedule"]),
        )

    @sdk.tool(
        "change_job",
        "Change a scheduled job: its name, its prompt, its schedule, or whether it is paused. "
        "Only what you set changes.",
        {
            "type": "object",
            "properties": {
                "job": {"type": "string", "description": "Its id, from list_jobs."},
                "name": {"type": "string"},
                "prompt": {"type": "string"},
                "schedule": {"type": "string", "description": SCHEDULE},
                "paused": {"type": "boolean"},
            },
            "required": ["job"],
        },
    )
    async def change_job(arguments: dict[str, Any]) -> dict[str, Any]:
        names = ("name", "prompt", "schedule", "paused")
        changes = {name: arguments[name] for name in names if name in arguments}
        return await order("change", job=str(arguments["job"]), **changes)

    @sdk.tool(
        "delete_job",
        "Delete a scheduled job. It never runs again. The sessions it opened stay.",
        {
            "type": "object",
            "properties": {"job": {"type": "string", "description": "Its id, from list_jobs."}},
            "required": ["job"],
        },
    )
    async def delete_job(arguments: dict[str, Any]) -> dict[str, Any]:
        return await order("delete", job=str(arguments["job"]))

    return [list_jobs, schedule_job, change_job, delete_job]
