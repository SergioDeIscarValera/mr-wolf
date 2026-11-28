from collections.abc import Callable
from datetime import datetime

from wolf_agent.claude_jobs import job_tools
from wolf_contracts import engine as wire


def answering(command: Callable[[str], wire.Command]) -> tuple[list[wire.Event], object]:
    asked: list[wire.Event] = []

    async def ask(asking: Callable[[str], wire.Event]) -> wire.Command:
        asked.append(asking("r1"))
        return command("r1")

    return asked, ask


def done(request_id: str) -> wire.JobReply:
    return wire.JobReply(request_id=request_id, text="Done.")


async def test_the_jobs_are_listed_with_the_time_it_is_and_when_each_runs() -> None:
    nine = datetime(2026, 12, 1, 9, 0).timestamp()
    jobs = [
        wire.Job(
            id="a1",
            name="Morning",
            project="car",
            prompt="Check the oil.",
            schedule="0 9 * * *",
            next_at=nine,
        ),
        wire.Job(
            id="a2", name="Once", project="house", prompt="Lock up.", schedule="x", paused=True
        ),
    ]
    asked, ask = answering(lambda request_id: wire.JobsAnswer(request_id=request_id, jobs=jobs))
    listed = await job_tools(ask)[0].handler({})  # type: ignore[arg-type]
    now, *lines = listed["content"][0]["text"].splitlines()
    assert asked == [wire.JobsRequest(request_id="r1")]
    assert now.startswith("It is ")
    assert lines == [
        "a1  Morning  [0 9 * * *]  next Tue 2026-12-01 09:00  last never  project car",
        "    Check the oil.",
        "a2  Once  [x]  paused  last never  project house",
        "    Lock up.",
    ]

    _, none = answering(lambda request_id: wire.JobsAnswer(request_id=request_id, jobs=[]))
    empty = await job_tools(none)[0].handler({})  # type: ignore[arg-type]
    assert empty["content"][0]["text"].endswith("There is no job.")


async def test_an_order_carries_only_what_the_agent_set_and_says_what_became_of_it() -> None:
    asked, ask = answering(done)
    _, schedule, change, delete = job_tools(ask)  # type: ignore[arg-type]
    made = await schedule.handler({"name": "Morning", "prompt": "Check.", "schedule": "0 9 * * *"})
    await change.handler({"job": "a1", "paused": True})
    await delete.handler({"job": "a1"})
    assert asked == [
        wire.JobOrder(
            request_id="r1", action="create", name="Morning", prompt="Check.", schedule="0 9 * * *"
        ),
        wire.JobOrder(request_id="r1", action="change", job="a1", paused=True),
        wire.JobOrder(request_id="r1", action="delete", job="a1"),
    ]
    assert (made["content"][0]["text"], made["is_error"]) == ("Done.", False)

    _, refused = answering(
        lambda request_id: wire.JobReply(request_id=request_id, text="No job a9.", failed=True)
    )
    unknown = await job_tools(refused)[3].handler({"job": "a9"})  # type: ignore[arg-type]
    assert (unknown["content"][0]["text"], unknown["is_error"]) == ("No job a9.", True)
