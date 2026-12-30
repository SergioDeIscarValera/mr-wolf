"""What the agent of a call can do: look at everything, and have sessions work once the person says
yes."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any

from wolf_agent.engine import EngineError, Tool, ToolError
from wolf_api.calls import state
from wolf_api.calls.line import Line
from wolf_api.context import Context, require_project
from wolf_api.errors import ApiError
from wolf_api.push.herald import shortened
from wolf_api.sessions import Entry, LiveSession, projects, spec_for
from wolf_contracts.api import CallActed, SessionRequest
from wolf_contracts.engine import PermissionRequest, Prompt, QuestionRequest, Text, TurnFinished

LISTED = 15
SPOKEN = (
    "[Asked aloud, in a call, and written down by the agent who answered it: a name may be "
    "misspelled. Nobody watches this session now, so do the work and then say in a few lines what "
    "you did and what you found.{who}]\n\n{text}"
)
type Run = Callable[[Mapping[str, Any]], Awaitable[str]]


def _explained(run: Run, sure: asyncio.Event) -> Run:
    """Done once the person has said all they had to. What cannot be is said to the agent, who says
    it to them."""

    @wraps(run)
    async def explained(asked: Mapping[str, Any]) -> str:
        await sure.wait()
        try:
            return await run(asked)
        except (ApiError, EngineError) as error:
            raise ToolError(str(error)) from error

    return explained


@dataclass
class _Proposal:
    act: Callable[[], Awaitable[str]]
    # Whether the person has spoken since it was put to them.
    answered: bool = False


class SessionsDesk:
    def __init__(self, wolf: Context, line: Line, person: str, project: str | None) -> None:
        self._wolf, self._line, self._person, self._project = wolf, line, person, project
        self._proposal: _Proposal | None = None
        # The sessions this call set to work: their news matter wherever they are.
        self._followed: set[str] = set()
        # What each session at work last said, for whoever is told that it ended.
        self._last: dict[str, str] = {}
        self.leaving = False
        self.sure = asyncio.Event()
        self.sure.set()

    def tools(self) -> tuple[Tool, ...]:
        offered: list[tuple[str, str, Run, dict[str, str]]] = [
            (
                "look_at_sessions",
                "Lists the sessions the caller sees, the last active first, with their state.",
                self._sessions,
                {},
            ),
            (
                "read_session",
                "Tells the model and effort of a session, what it was asked and what it does.",
                self._read,
                {"session": "Its title, or part of it."},
            ),
            (
                "look_at_project",
                "Tells what a project is, its files, its branch and its last commits.",
                self._look_at_project,
                {"project": "Its name."},
            ),
            (
                "look_at_changes",
                "Shows, line by line, what a commit changed or what is not committed yet.",
                self._look_at_changes,
                {
                    "project": "Its name.",
                    "commit": f"Part of its message, or “{state.LAST}”. Empty for the uncommitted.",
                },
            ),
            ("look_at_projects", "Lists the projects of the caller.", self._projects, {}),
            (
                "look_at_services",
                "Lists the services and containers of the server, and the ones that failed.",
                self._services,
                {},
            ),
            (
                "look_at_log",
                "Shows the last lines a service or a container of the server wrote.",
                self._log,
                {"service": "Its name, as look_at_services gives it."},
            ),
            (
                "propose_session",
                "Readies a new session in a project. Nothing starts until confirm.",
                self._propose_session,
                {
                    "project": "The name of the project.",
                    "task": "All the session needs to know: it hears nothing of this call.",
                },
            ),
            (
                "propose_message",
                "Readies a message to a session that exists. Nothing is sent until confirm.",
                self._propose_message,
                {"session": "Its title, or part of it.", "message": "The whole message."},
            ),
            (
                "confirm",
                "Does what was last proposed. Only once the caller said yes to it.",
                self._confirm,
                {},
            ),
            ("hang_up", "Ends the call once what you say now is heard.", self._hang_up, {}),
        ]
        return tuple(
            Tool(name, description, _explained(run, self.sure), takes)
            for name, description, run, takes in offered
        )

    async def look(self) -> str:
        return await state.now(self._wolf, self._near())

    def answered(self) -> None:
        if self._proposal is not None:
            self._proposal.answered = True

    def overhears(self, session: LiveSession, entry: Entry) -> str | None:
        if session.answering or session not in self._near():
            return None
        match entry:
            case Text(text=text, parent=None):
                self._last[session.id] = text
            case PermissionRequest() | QuestionRequest():
                return f"The session {state.named(session)} waits for an answer of the caller."
            case TurnFinished(outcome=outcome) if outcome != "cancelled":
                said = shortened(self._last.pop(session.id, ""))
                how = "is done" if outcome == "completed" else "failed"
                return f"The session {state.named(session)} {how}. It said: {said}"
        return None

    def _seen(self) -> list[LiveSession]:
        sees = self._wolf.sharing.sees
        seen = [
            one
            for one in self._wolf.registry.all()
            if sees(self._person, one.project, one.owner) and not one.archived
        ]
        return sorted(seen, key=lambda session: session.active_at, reverse=True)

    def _near(self) -> list[LiveSession]:
        """The sessions the call is about: those of its project, or all when it has none."""
        return [
            one
            for one in self._seen()
            if self._project in (None, one.project) or one.id in self._followed
        ]

    def _called(self, name: str) -> LiveSession:
        wanted = name.strip().casefold()
        for session in self._seen():
            if wanted and wanted in (session.title or "").casefold():
                return session
        titles = ", ".join(state.named(one) for one in self._seen()[:LISTED]) or "none"
        raise ToolError(f"No session is called {name}. There are: {titles}.")

    def reached(self) -> dict[str, Path]:
        """The projects of the caller, and where they are."""
        reaches = self._wolf.sharing.reaches
        known = projects(self._wolf.settings)
        return {name: place for name, place in known.items() if reaches(self._person, name)}

    def _place(self, name: str) -> str:
        """The project somebody names aloud, however it is written."""

        def plain(text: str) -> str:
            return "".join(filter(str.isalnum, text.casefold()))

        reached = self.reached()
        for project in reached:
            if plain(project) == plain(name):
                return project
        raise ToolError(f"No project is called {name}. There are: {', '.join(reached)}.")

    async def _sessions(self, _: Mapping[str, Any]) -> str:
        lines = [f"{state.named(one)}: {state.doing(one)}" for one in self._seen()[:LISTED]]
        return "\n".join(lines) or "There is no session."

    async def _read(self, asked: Mapping[str, Any]) -> str:
        return await state.last_said(self._called(asked["session"]))

    async def _projects(self, _: Mapping[str, Any]) -> str:
        return ", ".join(self.reached())

    async def _look_at_project(self, asked: Mapping[str, Any]) -> str:
        return await state.project(self.reached()[self._place(asked["project"])])

    async def _look_at_changes(self, asked: Mapping[str, Any]) -> str:
        return await state.changes(self.reached()[self._place(asked["project"])], asked["commit"])

    async def _services(self, _: Mapping[str, Any]) -> str:
        return await state.services()

    async def _log(self, asked: Mapping[str, Any]) -> str:
        return await state.written(asked["service"])

    async def _propose_session(self, asked: Mapping[str, Any]) -> str:
        project, task = self._place(asked["project"]), asked["task"]

        async def act() -> str:
            require_project(self._wolf, self._person, project)
            spec = spec_for(self._wolf.settings, SessionRequest(project=project))
            session = LiveSession(project, spec, self._wolf.engine.open, owner=self._person)
            self._wolf.registry.add(session)
            await self._hand(session, task, started=True)
            return f"The session {state.named(session)} is at work."

        return self._propose(act)

    async def _propose_message(self, asked: Mapping[str, Any]) -> str:
        session, message = self._called(asked["session"]), asked["message"]

        async def act() -> str:
            await self._hand(session, message, started=False)
            return f"The session {state.named(session)} has the message."

        return self._propose(act)

    def _propose(self, act: Callable[[], Awaitable[str]]) -> str:
        self._proposal = _Proposal(act)
        return "Ready, and not done. Tell the caller what it is and ask for a yes."

    async def _hand(self, session: LiveSession, text: str, started: bool) -> None:
        self._followed.add(session.id)
        who = session.introduction(self._person)
        told = SPOKEN.format(who=f" The caller is {who}." if who else "", text=text)
        await session.begin(Prompt(text=text, author=self._person), told)
        acted = CallActed(session=session.id, title=session.title or "", started=started)
        await self._line.tell(acted)

    async def _confirm(self, _: Mapping[str, Any]) -> str:
        proposal = self._proposal
        if proposal is None:
            raise ToolError("Nothing is proposed. Propose it now, and ask them once more.")
        if not proposal.answered:
            raise ToolError("The caller has not answered yet. Ask them, and wait for their yes.")
        self._proposal = None
        return await proposal.act()

    async def _hang_up(self, _: Mapping[str, Any]) -> str:
        self.leaving = True
        return "The call ends now. You have said goodbye: write nothing more."
