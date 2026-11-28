from datetime import datetime, timedelta
from pathlib import Path

import pytest

from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs

# A Tuesday.
START = datetime(2026, 12, 1, 8, 0)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def at(self, hour: int, minute: int = 0, day: int = 1) -> float:
        return datetime(2026, 12, day, hour, minute).timestamp()


def test_a_job_is_due_when_its_moment_comes_and_then_at_its_next_one() -> None:
    clock = Clock()
    jobs = Jobs(now=clock)
    job = jobs.create("car", "Morning", "Check the oil.", "0 9 * * *", "haiku", "low")
    assert (job.next_at, job.model, job.effort) == (clock.at(9), "haiku", "low")
    assert jobs.due() == []

    clock.now = START + timedelta(hours=1, seconds=20)
    assert jobs.due() == [job]
    ran = jobs.ran(job.id, "s1")
    assert (ran.last_at, ran.last_session) == (clock.now.timestamp(), "s1")
    assert ran.next_at == clock.at(9, day=2)
    assert jobs.due() == []


def test_a_job_missed_while_nothing_ran_is_due_once_not_once_for_each_time() -> None:
    clock = Clock()
    jobs = Jobs(now=clock)
    job = jobs.create("car", "Often", "Look.", "*/5 * * * *")
    clock.now = START + timedelta(hours=3)
    assert jobs.due() == [job]
    assert jobs.ran(job.id, None).next_at == clock.at(11, 5)
    assert jobs.due() == []


def test_a_job_for_one_moment_runs_once_and_never_again() -> None:
    clock = Clock()
    jobs = Jobs(now=clock)
    once = jobs.create("car", "Once", "Lock up.", "2026-12-01T08:30")
    clock.now = START + timedelta(minutes=30)
    assert jobs.due() == [once]
    assert jobs.ran(once.id, "s1").next_at is None
    assert jobs.due() == []
    with pytest.raises(ApiError, match="already past"):
        jobs.create("car", "Late", "Lock up.", "2026-12-01T08:00")


def test_a_paused_job_is_never_due_and_resumed_it_is_due_from_then_on() -> None:
    clock = Clock()
    jobs = Jobs(now=clock)
    job = jobs.create("car", "Morning", "Check.", "0 9 * * *")
    jobs.change(job.id[:4], paused=True)
    clock.now = START + timedelta(hours=2)
    assert jobs.due() == []
    resumed = jobs.change(job.id, paused=False, name="Dawn", schedule="0 7 * * *")
    assert (resumed.name, resumed.paused, resumed.next_at) == ("Dawn", False, clock.at(7, day=2))
    assert resumed.prompt == "Check."


def test_what_cannot_be_a_job_is_refused_and_one_that_is_not_there_is_not_found() -> None:
    jobs = Jobs(now=Clock())
    with pytest.raises(ApiError, match="five cron fields"):
        jobs.create("car", "Morning", "Check.", "every morning")
    with pytest.raises(ApiError, match="a name and a prompt"):
        jobs.create("car", " ", "Check.", "0 9 * * *")
    for unknown in ("", "zz"):
        with pytest.raises(ApiError, match="No job"):
            jobs.get(unknown)
    job = jobs.create("car", "Morning", "Check.", "0 9 * * *")
    assert jobs.delete(job.id) == job
    assert jobs.all() == []


def test_jobs_kept_in_a_file_are_there_for_the_next_process(tmp_path: Path) -> None:
    path = tmp_path / "data" / "jobs.json"
    jobs = Jobs(path, Clock())
    kept = jobs.ran(jobs.create("car", "Morning", "Check.", "0 9 * * *").id, "s1")
    gone = jobs.create("house", "Evening", "Lock up.", "0 21 * * *")
    jobs.delete(gone.id)
    assert Jobs(path, Clock()).all() == [kept]
