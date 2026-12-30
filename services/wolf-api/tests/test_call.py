"""The conversation itself, with a person made of samples and an agent made of a script."""

import asyncio
import json
from array import array
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import WebSocketDisconnect

from wolf_agent.fake import FakeSession
from wolf_api.calls import call as calls
from wolf_api.calls.call import LINES, Call
from wolf_api.calls.line import Line
from wolf_api.sessions import Entry, LiveSession
from wolf_contracts.engine import Cancel, Prompt, ToolCall, TurnFinished, Words
from wolf_voice.fake import NOTICES, SPEAKS
from wolf_voice.frames import RATE
from wolf_voice.listener import Listener
from wolf_voice.speaker import Speaker

MOMENT = RATE // 20
HUSH = bytes(MOMENT * 2)


class Browser:
    """The other end of the line: what it was sent, and what it sends."""

    def __init__(self) -> None:
        self.told: list[dict[str, Any]] = []
        self.sounds: list[int] = []
        self.sends: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.closed = False

    async def receive(self) -> dict[str, Any]:
        return await self.sends.get()

    async def send_text(self, text: str) -> None:
        if self.closed:
            raise WebSocketDisconnect
        self.told.append(json.loads(text))

    async def send_bytes(self, sound: bytes) -> None:
        assert sound[4:8] == b"RIFF"
        self.sounds.append(int.from_bytes(sound[:4]))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True

    def leave(self) -> None:
        self.sends.put_nowait({"type": "websocket.disconnect"})

    def last(self, kind: str) -> dict[str, Any] | None:
        return next((one for one in reversed(self.told) if one["type"] == kind), None)


class Desk:
    leaving = False
    asked = 0

    def __init__(self) -> None:
        self.sure = asyncio.Event()
        self.sure.set()

    async def look(self) -> str:
        return "All is well."

    def answered(self) -> None:
        self.asked += 1

    def overhears(self, session: LiveSession, entry: Entry) -> str | None:
        return f"{entry} is done."


class Scene:
    def __init__(self, listener: Listener, speaker: Speaker) -> None:
        self.browser, self.mind, self.desk = Browser(), FakeSession(), Desk()
        # What is heard, whatever was said: each voice is told apart by its loudness.
        self.words: dict[int, str] = {}

        async def say(text: str) -> bytes:
            return await speaker.say(text, "en")

        self.call = Call(Line("c1"), self.mind, self.desk, self.hear, say, listener, "en")
        self.carrying = self.connect(self.browser)

    def connect(self, browser: Browser) -> asyncio.Task[None]:
        carried = self.call.line.carry(browser, self.call.take, self.call.told)  # type: ignore[arg-type]
        return asyncio.create_task(carried)

    async def hear(self, sound: bytes) -> str:
        return self.words.get(max(array("h", sound), default=0), "")

    def says(self, words: str, seconds: float = 0.5, silence: float = 2) -> None:
        self.words[len(self.words) + 1] = words
        voice = array("h", [len(self.words)] * MOMENT).tobytes()
        for _ in range(int(seconds * 20)):
            self.browser.sends.put_nowait({"type": "websocket.receive", "bytes": voice})
        self.hushes(silence)

    def hushes(self, seconds: float) -> None:
        for _ in range(int(seconds * 20)):
            self.browser.sends.put_nowait({"type": "websocket.receive", "bytes": HUSH})

    def heard(self, *pieces: int) -> None:
        for piece in pieces:
            played = json.dumps({"type": "played", "piece": piece})
            self.browser.sends.put_nowait({"type": "websocket.receive", "text": played})

    def writes(self, *words: str, ends: bool = True) -> None:
        for word in words:
            self.mind.queue.put_nowait(Words(text=word))
        if ends:
            self.mind.queue.put_nowait(TurnFinished(outcome="completed"))

    def prompts(self) -> list[str]:
        """What the agent was asked, but for what wakes it."""
        return [one.text for one in self.mind.received if isinstance(one, Prompt)][1:]

    def pieces(self) -> list[str]:
        return [one["text"] for one in self.browser.told if one["type"] == "spoken"]


async def until(true: Callable[[], object]) -> None:
    async with asyncio.timeout(3):
        while not true():  # noqa: ASYNC110
            await asyncio.sleep(0.005)


@asynccontextmanager
async def calling(awake: bool = True) -> AsyncIterator[Scene]:
    listener, speaker = Listener(NOTICES), Speaker(SPEAKS)
    scene = Scene(listener, speaker)
    if awake:
        scene.writes("Ready.")
    running = asyncio.create_task(scene.call.run())
    try:
        await until(lambda: scene.browser.told)
        yield scene
    finally:
        scene.call.end("said")
        await running
        scene.carrying.cancel()
        await listener.close()
        await speaker.close()


@pytest.fixture
async def scene() -> AsyncIterator[Scene]:
    async with calling() as scene:
        yield scene


async def test_what_the_person_says_is_answered_aloud_as_it_is_written(scene: Scene) -> None:
    scene.says("How is the car?")
    await until(scene.prompts)
    assert scene.prompts() == ["[All is well.]\n\nHow is the car?"]
    done = {"type": "heard", "text": "How is the car?", "done": True}
    await until(lambda: scene.browser.last("heard") == done)

    scene.writes("It is clean, ", "and ", "the van", ends=False)
    await until(lambda: len(scene.pieces()) == 1)
    scene.writes(" too.")
    await until(lambda: scene.browser.sounds == [0, 1])
    assert scene.pieces() == ["It is clean,", "and the van too."]


async def test_he_thinks_at_the_first_silence_and_speaks_once_it_is_the_end(scene: Scene) -> None:
    scene.says("How is the car?", silence=0.3)
    await until(scene.prompts)
    scene.writes("It is clean.")
    await until(scene.mind.queue.empty)
    await until(scene.browser.sends.empty)
    assert not scene.desk.sure.is_set()
    assert (scene.pieces(), scene.browser.last("thinking"), scene.desk.asked) == ([], None, 0)

    scene.hushes(1)
    await until(lambda: scene.pieces() == ["It is clean."])
    assert scene.desk.sure.is_set() and scene.desk.asked == 1
    assert len(scene.prompts()) == 1


async def test_nobody_waits_for_him_to_wake() -> None:
    async with calling(awake=False) as scene:
        scene.says("How is the car?")
        await until(scene.prompts)
        assert isinstance(scene.mind.received[1], Cancel)
        scene.writes("It is clean.")
        await until(lambda: scene.pieces() == ["It is clean."])


@pytest.mark.parametrize("ends", [False, True])
async def test_what_he_was_asked_too_soon_is_taken_back(scene: Scene, ends: bool) -> None:
    scene.says("Sell the car.", silence=0.3)
    await until(scene.prompts)
    scene.writes("It is sold. ", ends=ends)
    await until(scene.mind.queue.empty)
    scene.says("Sell the car. No, wash it.", silence=0.3)
    # He guesses once: whoever paused once does it again.
    await until(scene.browser.sends.empty)
    assert len(scene.prompts()) == 1 and not scene.desk.sure.is_set()
    assert isinstance(scene.mind.received[-1], Cancel) != ends

    scene.hushes(2)
    await until(lambda: len(scene.prompts()) == 2)
    assert scene.prompts()[1] == (
        "[All is well. They had not finished: this is all they said.]\n\nSell the car. No, wash it."
    )
    scene.writes("It is washed.")
    await until(lambda: scene.pieces() == ["It is washed."])
    assert scene.desk.asked == 1


async def test_what_comes_before_a_tool_is_said_while_it_runs(scene: Scene) -> None:
    scene.says("How is the car?")
    await until(scene.prompts)
    scene.writes("One moment", ends=False)
    scene.mind.queue.put_nowait(ToolCall(call_id="c", tool="mcp__wolf__read_session", input={}))
    await until(lambda: scene.pieces() == ["One moment"])
    assert scene.browser.last("thinking") == {"type": "thinking", "tool": "read_session"}

    # Heard, it still works: it is done once the answer was heard too.
    scene.heard(0)
    scene.writes("It is clean.")
    await until(lambda: len(scene.browser.sounds) == 2)
    assert scene.browser.last("answered") is None
    scene.heard(1)
    await until(lambda: scene.browser.last("answered"))


async def test_nobody_waits_in_silence_for_a_tool(scene: Scene) -> None:
    def uses(tool: str) -> None:
        scene.mind.queue.put_nowait(ToolCall(call_id="c", tool=tool, input={}))

    scene.says("How is the car?")
    await until(scene.prompts)
    uses("mcp__wolf__read_session")
    uses("Read")
    await until(lambda: scene.pieces() == [LINES["en"].wait[0]])
    scene.writes("It is clean.")
    await until(lambda: scene.pieces()[1:] == ["It is clean."])
    scene.heard(0, 1)
    await until(lambda: scene.browser.sends.empty())

    scene.says("Goodbye.")
    await until(lambda: len(scene.prompts()) == 2)
    uses("mcp__wolf__hang_up")
    scene.writes("Goodbye.")
    await until(lambda: scene.pieces()[2:] == ["Goodbye."])


async def speaking(scene: Scene, *words: str, ends: bool = True) -> None:
    """The agent answers at length and is being heard."""
    scene.says("How is the car?")
    await until(scene.prompts)
    scene.writes(*words, ends=ends)
    await until(lambda: scene.browser.sounds)


async def test_a_remark_lowers_the_voice_and_does_not_stop_it(scene: Scene) -> None:
    await speaking(scene, "It is clean. ", "I washed the seats. ")
    scene.says("Uh huh.")
    await until(lambda: scene.browser.last("ducked") == {"type": "ducked", "low": False})
    assert {"type": "ducked", "low": True} in scene.browser.told
    assert scene.browser.last("hushed") is None
    assert len(scene.prompts()) == 1


async def test_whoever_breaks_in_is_let_in_before_they_are_done(scene: Scene) -> None:
    await speaking(scene, "It is clean. ", "I washed the seats. ", ends=False)
    scene.says("Wait, not that one", seconds=1, silence=0)
    await until(lambda: scene.browser.last("hushed"))
    assert isinstance(scene.mind.received[-1], Cancel)

    said = len(scene.pieces())
    scene.says("Wait, not that one, the van.")
    await until(lambda: len(scene.prompts()) == 2)
    assert scene.prompts()[1] == (
        "[All is well. They cut you off at “It is clean.” and heard no more.]\n\n"
        "Wait, not that one, the van."
    )
    scene.writes("The van, then. ")
    await until(lambda: len(scene.pieces()) > said)
    assert scene.pieces()[said:] == ["The van, then."]


async def test_a_yes_to_a_question_is_an_answer(scene: Scene) -> None:
    await speaking(scene, "Shall I start it?")
    await until(lambda: scene.pieces() == ["Shall I start it?"])
    scene.says("Yes.")
    await until(lambda: len(scene.prompts()) == 2)
    assert scene.desk.asked == 2


async def test_a_noise_is_nothing(scene: Scene) -> None:
    scene.says("")
    await until(lambda: scene.browser.last("heard") == {"type": "heard", "text": "", "done": True})
    assert scene.prompts() == []


async def test_a_link_that_drops_comes_back_to_what_was_not_heard(scene: Scene) -> None:
    await speaking(scene, "It is clean. ")
    scene.browser.leave()
    await scene.carrying
    back = Browser()
    scene.carrying = scene.connect(back)
    await until(lambda: back.sounds == [0])
    assert back.told[0] == {"type": "opened", "call": "c1"}


async def test_the_news_wait_until_nobody_speaks(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(calls, "TENDED", 0.02)
    await speaking(scene, "It is clean. ")
    scene.call.overhear(None, "The van")  # type: ignore[arg-type]
    await asyncio.sleep(0.6)
    assert len(scene.prompts()) == 1
    scene.heard(0)
    await until(lambda: len(scene.prompts()) == 2)
    assert "The van is done." in scene.prompts()[1]


@pytest.mark.parametrize(
    ("outcome", "why"),
    [
        ("refused", LINES["en"].refused),
        ("cancelled", LINES["en"].refused),
        ("failed", LINES["en"].failed),
    ],
)
async def test_a_turn_that_does_not_go_well_is_said_aloud(
    scene: Scene, outcome: Any, why: str
) -> None:
    scene.says("How is the car?")
    await until(scene.prompts)
    scene.mind.queue.put_nowait(TurnFinished(outcome=outcome))
    await until(lambda: scene.pieces() == [why])


async def test_it_ends_once_its_goodbye_was_heard() -> None:
    async with calling() as scene:
        await speaking(scene, "Goodbye, then. ")
        scene.desk.leaving = True
        scene.writes("The call is over now.", ends=False)
        assert not scene.call._ended.done()
        scene.heard(0)
        await until(scene.call._ended.done)
        assert scene.call._ended.result() == "said"
        assert scene.pieces() == ["Goodbye, then."]


@pytest.fixture
def hasty(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, seconds in (("TENDED", 0.01), ("QUIET", 0.1), ("AGAIN", 0.1)):
        monkeypatch.setattr(calls, name, seconds)


@pytest.mark.usefixtures("hasty")
async def test_somebody_who_says_nothing_is_called_out_to_and_then_hung_up_on() -> None:
    async with calling() as scene:
        said = (*LINES["en"].there, LINES["en"].quiet)
        for piece in range(len(said)):
            await until(lambda piece=piece: len(scene.pieces()) > piece)  # type: ignore[misc]
            assert not scene.call._ended.done()
            scene.heard(piece)
        await until(scene.call._ended.done)
        assert tuple(scene.pieces()) == said
        assert scene.call._ended.result() == "quiet"
        assert scene.prompts() == []


@pytest.mark.usefixtures("hasty")
async def test_whoever_answers_is_asked_from_the_start_the_next_time() -> None:
    async with calling() as scene:
        first, second, _ = LINES["en"].there
        await until(lambda: scene.pieces() == [first])
        scene.heard(0)
        await until(lambda: scene.pieces() == [first, second])
        scene.heard(1)
        scene.says("I am here.", silence=1)
        await until(scene.prompts)
        assert scene.prompts() == [
            "[All is well. You had asked whether they were still there.]\n\nI am here."
        ]
        scene.writes("Good.")
        await until(lambda: "Good." in scene.pieces())
        scene.heard(2)
        await until(lambda: scene.pieces()[3:] == [first])


@pytest.mark.usefixtures("hasty")
async def test_a_noise_is_nobody() -> None:
    async with calling() as scene:
        for _ in LINES["en"].there:
            scene.says("", seconds=0.1, silence=0.8)
            scene.heard(*range(len(scene.pieces())))
        await until(lambda: scene.pieces()[:1] == [LINES["en"].there[0]])


async def test_a_page_that_plays_nothing_does_not_hold_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(calls, "TENDED", 0.01)
    monkeypatch.setattr(calls, "GONE", 0.3)
    async with calling() as scene:
        await speaking(scene, "It is clean. ")
        await until(scene.call._ended.done)
        assert scene.call._ended.result() == "quiet"


async def test_a_call_nobody_is_in_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(calls, "TENDED", 0.01)
    monkeypatch.setattr(calls, "GONE", 0.05)
    async with calling() as scene:
        scene.browser.leave()
        await until(scene.call._ended.done)
        assert scene.call._ended.result() == "quiet"


async def test_a_call_whose_agent_dies_says_it_broke() -> None:
    async with calling() as scene:
        await scene.mind.close()
        await until(scene.call._ended.done)
        assert scene.call._ended.result() == "failed"
