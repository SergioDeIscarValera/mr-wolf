"""The jobs of a deployment: prompts that run by themselves when their schedule says so."""

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from wolf_api.errors import ApiError
from wolf_api.files import write_whole
from wolf_api.schedule import next_after
from wolf_contracts.engine import ADMIN, Effort, Job


class Jobs:
    """Every job, in memory, and in one file when given a path, so they outlive the process."""

    def __init__(self, path: Path | None = None, now: Callable[[], datetime] = datetime.now):
        self._path, self._now = path, now
        # Called whenever a job is made, changed, run or deleted.
        self.changed: Callable[[], None] | None = None
        self._jobs: dict[str, Job] = {}
        if path is not None and path.exists():
            self._jobs = {
                job["id"]: Job.model_validate(job) for job in json.loads(path.read_text())
            }

    def all(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda job: job.name.lower())

    def get(self, job_id: str) -> Job:
        """A job by its id, or by the start of it when only one starts that way."""
        matching = [job for job in self._jobs.values() if job_id and job.id.startswith(job_id)]
        if len(matching) != 1:
            raise ApiError(404, "job_not_found", f"No job {job_id}.")
        return matching[0]

    def create(
        self,
        project: str,
        name: str,
        prompt: str,
        schedule: str,
        model: str | None = None,
        effort: Effort | None = None,
        owner: str = ADMIN,
    ) -> Job:
        if not name.strip() or not prompt.strip():
            raise ApiError(422, "invalid_request", "A job needs a name and a prompt.")
        due = self._next(schedule)
        if due is None:
            raise ApiError(422, "invalid_schedule", f"`{schedule}` is already past: it never runs.")
        job = Job(
            id=uuid4().hex[:8],
            name=name.strip(),
            project=project,
            prompt=prompt,
            schedule=schedule,
            model=model,
            effort=effort,
            next_at=due,
            owner=owner,
        )
        return self._put(job)

    def change(
        self,
        job_id: str,
        name: str | None = None,
        prompt: str | None = None,
        schedule: str | None = None,
        paused: bool | None = None,
        model: str | None = None,
        effort: Effort | None = None,
    ) -> Job:
        """Sets what is named. A job that is resumed or rescheduled is due from now on."""
        job = self.get(job_id)
        named = {"name": name, "prompt": prompt, "schedule": schedule, "paused": paused}
        named |= {"model": model, "effort": effort}
        job = job.model_copy(
            update={key: value for key, value in named.items() if value is not None}
        )
        return self._put(job.model_copy(update={"next_at": self._next(job.schedule)}))

    def delete(self, job_id: str) -> Job:
        job = self._jobs.pop(self.get(job_id).id)
        self._save()
        return job

    def forget(self, project: str) -> None:
        """Deletes the jobs of a project that is gone: they would have nowhere to run."""
        self._jobs = {key: job for key, job in self._jobs.items() if job.project != project}
        self._save()

    def moved(self, project: str, new: str) -> None:
        """Takes the jobs of a project along to its new name."""
        for job in self.all():
            if job.project == project:
                self._jobs[job.id] = job.model_copy(update={"project": new})
        self._save()

    def hand_over(self, person: str, to: str, project: str | None = None) -> None:
        """Those a person scheduled, in one project or in all, run for somebody else from now on."""
        for job in self.all():
            if job.owner == person and project in (None, job.project):
                self._jobs[job.id] = job.model_copy(update={"owner": to})
        self._save()

    def due(self) -> list[Job]:
        """The jobs whose moment has come. One that was missed while nothing ran is due once."""
        now = self._now().timestamp()
        return [
            job
            for job in self.all()
            if not job.paused and job.next_at is not None and job.next_at <= now
        ]

    def ran(self, job_id: str, session: str | None) -> Job:
        """Notes a run and when the next one is. `session` is the one it opened, if it did."""
        job = self.get(job_id)
        update = {"last_at": self._now().timestamp(), "next_at": self._next(job.schedule)}
        return self._put(job.model_copy(update=update | {"last_session": session}))

    def _next(self, schedule: str) -> float | None:
        try:
            due = next_after(schedule, self._now())
        except ValueError as error:
            raise ApiError(422, "invalid_schedule", str(error)) from None
        return due.timestamp() if due else None

    def _put(self, job: Job) -> Job:
        self._jobs[job.id] = job
        self._save()
        return job

    def _save(self) -> None:
        if self.changed is not None:
            self.changed()
        if self._path is not None:
            write_whole(self._path, json.dumps([job.model_dump() for job in self.all()]))
