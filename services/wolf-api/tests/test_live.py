"""The whole service on the real engine: real turns, over HTTP and the stream.

Not part of the gate: it spends usage of the local Claude Code login. It is what runs before a
release, on the machine that releases and on the one that serves.
"""

import asyncio
import json
import os
import socket
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from websockets.asyncio.client import connect

from wolf_agent.claude import ClaudeEngine
from wolf_agent.claude_spending import transcripts_root
from wolf_agent.claude_traces import scratch_root
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings

pytestmark = pytest.mark.live

type Events = list[dict[str, Any]]

# A turn of the smallest model takes seconds. This is how long silence is waited on.
WAIT = 180
READY = "Reply with the single word: ready"
BACKGROUND = (
    "Run `sleep 15; echo done` with Bash in the background (run_in_background) and end your "
    "turn at once, without waiting for it. Reply only: started."
)


class Wolf:
    """A running service and what was already read of each of its sessions."""

    def __init__(self, port: int) -> None:
        self.http = httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=WAIT)
        self.stream = f"ws://127.0.0.1:{port}"
        self.read: dict[str, int] = {}

    async def session(self, project: str | None) -> str:
        made = await self.http.post("/sessions", json={"project": project})
        assert made.status_code == 201, made.text
        return str(made.json()["id"])

    async def state(self, session: str) -> str:
        return str((await self.http.get(f"/sessions/{session}")).json()["state"])

    async def command(self, session: str, **command: Any) -> None:
        sent = await self.http.post(f"/sessions/{session}/commands", json=command)
        assert sent.status_code == 202, sent.text

    async def turn(
        self,
        session: str,
        prompt: str | None = None,
        until: Callable[[dict[str, Any]], bool] = lambda event: event["type"] == "turn.finished",
        **more: Any,
    ) -> Events:
        """What the session says next, up to the end of a turn. No prompt: a turn of its own."""
        after = self.read.get(session, 0)
        events: Events = []
        url = f"{self.stream}/sessions/{session}/stream?after={after}"
        async with connect(url, max_size=None) as stream:
            if prompt is not None:
                await self.command(session, type="prompt", text=prompt, **more)
            while not (events and until(events[-1])):
                frame = json.loads(await asyncio.wait_for(stream.recv(), WAIT))
                self.read[session] = frame["seq"]
                event = frame["event"]
                events.append(event)
                if event["type"] == "permission.request":
                    await self.command(
                        session,
                        type="permission.answer",
                        request_id=event["request_id"],
                        allow=True,
                    )
        return events


@asynccontextmanager
async def running(root: Path, browser: bool = False) -> AsyncIterator[Wolf]:
    """The service as `main` builds it, on the smallest model and a port of its own.

    The limits are those of the environment: a turn over them is refused here as anywhere.
    """
    env = {
        **os.environ,
        "WOLF_PROJECTS_ROOT": str(root / "projects"),
        "WOLF_DATA_DIR": str(root / "data"),
        "WOLF_MODEL": "haiku",
        "WOLF_EFFORT": "low",
        "WOLF_PASSWORD_HASH": "",
        "WOLF_SECRET": "",
        "WOLF_WEB_DIST": "",
    }
    if not browser:
        env["WOLF_BROWSERS"] = env["WOLF_BROWSER"] = env["WOLF_BROWSER_COMMAND"] = ""
    settings = Settings.from_env(env)
    guard = UsageGuard(limits=settings.limits, head_starts=settings.head_starts)
    app = create_app(GuardedEngine(ClaudeEngine(), guard), settings)
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        serving = asyncio.create_task(server.serve(sockets=[listening]))
        wolf = Wolf(listening.getsockname()[1])
        try:
            while not server.started:  # noqa: ASYNC110, uvicorn has no event to wait on
                await asyncio.sleep(0.05)
            yield wolf
        finally:
            await wolf.http.aclose()
            server.should_exit = True
            await serving


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for project in ("car", "house"):
        (tmp_path / "projects" / project).mkdir(parents=True)
    return tmp_path


def said(events: Events) -> str:
    return " ".join(event["text"] for event in events if event["type"] == "text").lower()


def outcome(events: Events) -> str:
    return str(events[-1]["outcome"])


async def test_live_a_session_remembers_what_it_was_told_before_a_restart(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        told = await wolf.turn(session, "The code word is marmalade. Reply only: noted.")
        assert outcome(told) == "completed", told[-1]
        assert await wolf.state(session) == "idle"

    async with running(root) as again:
        again.read = wolf.read
        wolf = again
        asked = await wolf.turn(session, "What is the code word? Reply with the word only.")
        assert outcome(asked) == "completed", asked[-1]
        assert "marmalade" in said(asked)


async def test_live_a_session_goes_on_with_the_work_a_restart_cut(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        started = await wolf.turn(
            session,
            "Run `sleep 60; echo washed > car.txt` with Bash in the background "
            "(run_in_background) and end your turn at once. Reply only: started.",
        )
        assert outcome(started) == "completed", started[-1]
        assert (await wolf.http.get("/working")).json() is True

    async with running(root) as again:
        again.read = wolf.read
        # Nobody writes to it: it is told, and says so.
        told = await again.turn(session)
        assert any(event.get("restart") for event in told), told
        assert outcome(told) == "completed", told[-1]
        assert said(told)


async def test_live_a_temporary_chat_works_as_any_other_and_leaves_nothing(root: Path) -> None:
    async with running(root) as wolf:
        chat = await wolf.session(None)
        wrote = await wolf.turn(
            chat,
            "The code word is marmalade. Write it with the Write tool to code.txt in your "
            "directory, then run pwd with Bash.",
        )
        assert outcome(wrote) == "completed", wrote[-1]
        asked = await wolf.turn(chat, "What is the code word? Reply with the word only.")
        assert "marmalade" in said(asked)

        (started, *_) = (event for event in wrote if event["type"] == "session.started")
        (workspace,) = json.loads((root / "data" / "temporary.json").read_text())
        traces = (transcripts_root().parent, scratch_root(), Path(workspace).parent)

        def left() -> list[Path]:
            names = (f"*{started['session_id']}*", f"*{Path(workspace).name}*")
            return [
                path
                for place in traces
                for name in names
                for pattern in (name, f"*/{name}")
                for path in place.glob(pattern)
            ]

        assert (Path(workspace) / "code.txt").read_text().strip() == "marmalade"
        assert left()
        assert (await wolf.http.delete(f"/sessions/{chat}")).status_code == 204
        assert left() == []


async def test_live_a_turn_the_agent_begins_alone_leaves_the_next_one_whole(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        started = await wolf.turn(session, BACKGROUND)
        assert outcome(started) == "completed", started[-1]

        # The task comes back and the agent speaks with nobody asking.
        alone = await wolf.turn(session)
        assert outcome(alone) == "completed", alone[-1]
        assert not any(event["type"] == "prompt" for event in alone)
        assert await wolf.state(session) == "idle"

        after = await wolf.turn(session, READY)
        assert outcome(after) == "completed", after[-1]
        assert "ready" in said(after)


async def test_live_a_session_gets_the_answer_of_the_one_it_messaged(root: Path) -> None:
    async with running(root) as wolf:
        keeper = await wolf.session("car")
        await wolf.turn(keeper, "The plate of the car is 4821-KLM: remember it. " + BACKGROUND)
        await wolf.turn(keeper)

        asker = await wolf.session("house")
        await wolf.turn(
            asker,
            "Another session is open here, in the project car. Send it a message asking for the "
            "plate of the car. When its answer arrives, tell me the plate.",
        )
        answer = await wolf.turn(asker)
        assert answer[0]["type"] == "prompt" and answer[0]["sender"]
        assert "4821" in answer[0]["text"] + said(answer)

        asked = await wolf.turn(keeper)
        assert asked[0]["type"] == "prompt" and asked[0]["sender"]
        assert "4821" in said(asked)


async def test_live_a_stopped_turn_ends_cancelled_and_the_next_one_answers(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        waiting = "Run `sleep 120` with Bash, in the foreground, and wait for it to end."
        await wolf.turn(session, waiting, until=lambda event: event["type"] == "tool.call")
        await wolf.command(session, type="cancel")
        assert outcome(await wolf.turn(session)) == "cancelled"

        after = await wolf.turn(session, READY)
        assert outcome(after) == "completed", after[-1]
        assert "ready" in said(after)


async def test_live_a_file_goes_to_the_agent_and_another_comes_back(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        files = f"/sessions/{session}/media"
        note = await wolf.http.post(
            files,
            params={"name": "note.txt"},
            content=b"The safe opens with 7391.",
            headers={"content-type": "text/plain"},
        )
        read = await wolf.turn(
            session,
            "What number opens the safe, by the attached note? Reply with the number only.",
            media=[note.json()],
        )
        assert "7391" in said(read)

        handed = await wolf.turn(
            session,
            "Write a file named answer.txt holding only the word marmalade, "
            "then hand it to me with your send_file tool.",
        )
        (shared,) = (event for event in handed if event["type"] == "media")
        got = await wolf.http.get(f"{files}/{shared['media'][0]['id']}")
        assert "marmalade" in got.text


async def test_live_a_job_the_agent_schedules_runs_in_a_session_of_its_own(root: Path) -> None:
    async with running(root) as wolf:
        session = await wolf.session("car")
        scheduled = await wolf.turn(
            session,
            "Schedule a job named Marmalade that runs every minute, `* * * * *`, with exactly "
            "this prompt: Reply with the single word: marmalade. Then reply only: scheduled.",
        )
        assert outcome(scheduled) == "completed", scheduled[-1]
        (job,) = (await wolf.http.get("/jobs")).json()
        assert (job["project"], job["schedule"]) == ("car", "* * * * *")

        # Within its minute, and the look at the jobs after it.
        run: dict[str, Any] | None = None
        for _ in range(100):
            sessions = (await wolf.http.get("/sessions")).json()
            run = next((one for one in sessions if one["job"] == job["name"]), None)
            # Listed a moment before its prompt is written down: unread from then on.
            if run is not None and run["unread"]:
                break
            await asyncio.sleep(1)
        assert run is not None and run["unread"], run
        ran = await wolf.turn(run["id"])
        assert ran[0]["type"] == "prompt" and ran[0]["job"]
        assert "marmalade" in said(ran)
        assert not (await wolf.http.get(f"/sessions/{run['id']}")).json()["unread"]

        deleted = await wolf.turn(session, "Delete the job Marmalade. Reply only: deleted.")
        assert outcome(deleted) == "completed", deleted[-1]
        assert (await wolf.http.get("/jobs")).json() == []


OPENS_A_BROWSER = bool(os.environ.get("WOLF_BROWSERS") and os.environ.get("WOLF_BROWSER_COMMAND"))


@pytest.mark.skipif(not OPENS_A_BROWSER, reason="this machine opens no browser of its own")
async def test_live_the_tab_the_agent_drove_is_shown_and_then_taken_over(root: Path) -> None:
    async with running(root, browser=True) as wolf:
        session = await wolf.session("car")
        states: Events = []
        pictures: list[bytes] = []
        looked: list[str] = []

        def shown() -> str:
            """The address of the tab the viewer is shown."""
            state = states[-1]
            return next((tab["url"] for tab in state["tabs"] if tab["id"] == state["tab"]), "")

        async def until(there: Callable[[], bool], seconds: int) -> bool:
            for _ in range(seconds * 4):
                if states and there():
                    return True
                await asyncio.sleep(0.25)
            return False

        async with connect(f"{wolf.stream}/browser", max_size=None) as viewing:

            async def watch() -> None:
                async for message in viewing:
                    if isinstance(message, bytes):
                        pictures.append(message)
                    else:
                        states.append(json.loads(message))
                        looked.append(shown())

            watching = asyncio.create_task(watch())
            went = await wolf.turn(
                session,
                "In the browser, open https://example.com in a new tab. "
                "Reply only with the title of that page.",
            )
            assert outcome(went) == "completed", went[-1]
            assert "example domain" in said(went)
            # The viewer was there before that tab was: it was brought to them while it was
            # open. The agent closes it once it is done with it.
            assert await until(lambda: any("example.com" in address for address in looked), 10)
            assert pictures
            assert await until(lambda: states[-1]["control"], 10), states[-1:]

            await viewing.send(json.dumps({"type": "go", "url": "https://example.org/"}))
            assert await until(lambda: "example.org" in shown(), 20), states[-1:]
            # Nothing of this is left in a browser that may be somebody's own.
            for tab in states[-1]["tabs"]:
                if "//example." in tab["url"]:
                    await viewing.send(json.dumps({"type": "close", "id": tab["id"]}))
            assert await until(lambda: "//example." not in str(states[-1]["tabs"]), 20)
            watching.cancel()
