"""A conversation aloud: who speaks, who is let in, and what each is told of the other."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from itertools import cycle
from typing import Any, Literal, Protocol

from wolf_agent.engine import Session
from wolf_api.calls.line import Line
from wolf_api.sessions import Entry, LiveSession
from wolf_contracts.api import (
    CallAnswered,
    CallDucked,
    CallHeard,
    CallInput,
    CallPlayed,
    CallSpoken,
    CallThinking,
    Language,
)
from wolf_contracts.engine import Cancel, Event, Prompt, ToolCall, TurnFinished, Words
from wolf_voice.dictation import Dictation
from wolf_voice.frames import BYTES_A_SECOND
from wolf_voice.listener import Listener
from wolf_voice.phrases import Phrases
from wolf_voice.turns import breaks_in, meant, patience

log = logging.getLogger(__name__)
type Why = Literal["said", "quiet", "refused", "elsewhere", "failed"]
# A voice is noticed once it has started: this much from before it, in seconds, goes with it.
BEFORE = 0.5
# How often, in seconds of speech, what is being said is heard: sooner when it may be to break in.
PACE, SOON = 0.8, 0.35
# How long a silence is, in seconds, when the agent is asked what was said so far: what it answers
# is told if it proves to be all, and most of the wait is over by then.
HUNCH = 0.2
# How long, in seconds, nobody speaks before he asks whether they are there, and then asks again.
QUIET, AGAIN = 30, 12
# How long, in seconds, a call lasts with nobody at the other end, or whose page plays nothing.
GONE = 60
# The first turn of an agent takes twice as long as any other: this one is over by the time the
# greeting is.
WAKE = "[The call begins, and nobody hears this. Write “Ready.” and nothing else.]"
TENDED = 0.5
# How many of the last pieces the microphone may still be hearing.
ECHOING = 3


@dataclass(frozen=True)
class Lines:
    """What is said without asking the agent."""

    refused: str
    failed: str
    # While a tool runs that the agent said nothing before.
    wait: tuple[str, ...]
    # To somebody who says nothing, one after another, and then goodbye.
    there: tuple[str, ...]
    quiet: str


LINES: dict[Language, Lines] = {
    "en": Lines(
        "The account is at its usage limit. Call me later.",
        "Something broke at my end. Say it again, please.",
        ("One moment.", "Let me see.", "Give me a second."),
        (
            "Are you still there?",
            "I do not hear you. Are you there?",
            "I ask for the last time. Is anybody there?",
        ),
        "I have not heard you for a while. I am hanging up.",
    ),
    "es": Lines(
        "La cuenta ha llegado a su límite de uso. Llámeme más tarde.",
        "Algo se ha roto por mi lado. Repítamelo, por favor.",
        ("Un momento.", "Déjeme ver.", "Deme un segundo."),
        (
            "¿Sigue usted ahí?",
            "No le oigo. ¿Está usted ahí?",
            "Se lo pregunto por última vez. ¿Hay alguien?",
        ),
        "Hace rato que no le oigo. Cuelgo.",
    ),
}


class Desk(Protocol):
    """What the agent of a call has at hand."""

    # Whether it has said goodbye.
    leaving: bool
    # Set while what the agent answers is all the person said: it does nothing before that.
    sure: asyncio.Event

    async def look(self) -> str:
        """How everything is now, in a few words."""
        ...

    def answered(self) -> None:
        """The person spoke: what was proposed to them before may be confirmed."""
        ...

    def overhears(self, session: LiveSession, entry: Entry) -> str | None:
        """What to tell the person of what a session just did, when it is worth it."""
        ...


class Call:
    def __init__(
        self,
        line: Line,
        mind: Session,
        desk: Desk,
        hear: Callable[[bytes], Awaitable[str]],
        say: Callable[[str], Awaitable[bytes]],
        listener: Listener,
        language: Language,
        greeting: str = "",
    ) -> None:
        """`greeting`: what the page is already playing by itself."""
        self.line, self._mind, self._desk = line, mind, desk
        self._hear, self._voice, self._listener = hear, say, listener
        self._language, self._lines = language, LINES[language]
        self._sound: asyncio.Queue[bytes] = asyncio.Queue()
        self._ended: asyncio.Future[Why] = asyncio.get_running_loop().create_future()
        # What is being said, from when it is written until it was heard, by piece.
        self._saying: dict[int, str] = {}
        self._to_say: asyncio.Queue[int] = asyncio.Queue()
        self._pieces = 0
        self._lately: deque[str] = deque([greeting], maxlen=ECHOING)
        self._phrases = Phrases()
        self._thinking = False
        # Whether the agent said something in this turn, and what is said when it did not.
        self._spoke = False
        self._waits = cycle(self._lines.wait)
        # How many times the person was asked whether they are there, since they last spoke.
        self._asked = 0
        # Whether what the agent still says is of a turn that was cut, or of the one that wakes it.
        self._cutting = True
        # What the person did not let it finish.
        self._cut = ""
        # What the agent did about something that may not be all the person says.
        self._held: list[Event] = []
        self._speaking = False
        self._spoke_at = time.monotonic()
        self._news: list[str] = []
        self._looking: asyncio.Future[str]
        # Why it ends, once its last words are heard.
        self._parting: Why | None = None

    def take(self, sound: bytes) -> None:
        self._sound.put_nowait(sound)

    async def told(self, what: CallInput) -> None:
        if isinstance(what, CallPlayed):
            self.line.played(what.piece)
            await self._heard(what.piece)
        else:
            self.end("said")

    def overhear(self, session: LiveSession, entry: Entry) -> None:
        if news := self._desk.overhears(session, entry):
            self._news.append(news)

    def end(self, why: Why) -> None:
        if not self._ended.done():
            self._ended.set_result(why)

    async def run(self) -> Why:
        """The whole call, from when he picks up. Says why it ended."""
        await self._mind.send(Prompt(text=WAKE))
        works = [
            asyncio.create_task(work())
            for work in (self._listen, self._think, self._speak, self._tend)
        ]
        try:
            going: list[asyncio.Future[Any]] = [self._ended, *works]
            await asyncio.wait(going, return_when=asyncio.FIRST_COMPLETED)
            # None of them ends by itself: one that did broke.
            self.end("failed")
            return self._ended.result()
        finally:
            for work in works:
                work.cancel()
            broken = await asyncio.gather(*works, return_exceptions=True)
            for error in broken:
                if isinstance(error, Exception):
                    log.error("a call broke", exc_info=error)

    @property
    def _engaged(self) -> bool:
        """Whether the agent has the floor: it speaks, or is about to."""
        return self._thinking or bool(self._saying)

    async def _listen(self) -> None:
        # All comes up while the greeting plays: nobody is heard until it is over.
        await asyncio.gather(self._hear(b""), self._voice(""), self._desk.look())
        before: deque[bytes] = deque()
        while True:
            moment = await self._sound.get()
            before.append(moment)
            if await self._listener.notices(moment):
                self._speaking = True
                await self._attend(before)
                self._speaking = False
                before.clear()
            while sum(map(len, before)) > BEFORE * BYTES_A_SECOND:
                before.popleft()

    async def _attend(self, opening: deque[bytes]) -> None:
        """Follows what somebody says until they are done, and lets them in when it is for that."""
        speech = Dictation(self._hear)
        for moment in opening:
            speech.add(moment)
        self._looking = asyncio.create_task(self._desk.look())
        over, let_in = self._engaged, False
        if over:
            await self.line.tell(CallDucked(low=True))
        text, unheard, quiet = "", 0.0, 0.0
        guess: asyncio.Task[None] | None = None
        wrong = False
        while not quiet or quiet < patience(text):
            moment = await self._sound.get()
            lasted = len(moment) / BYTES_A_SECOND
            speech.add(moment)
            unheard += lasted
            quiet = 0.0 if await self._listener.notices(moment) else quiet + lasted
            waiting = over and not let_in
            # At the first silence too: the words are there by the time it proves to be the end.
            if quiet == lasted or (not quiet and unheard >= (SOON if waiting else PACE)):
                text, unheard = meant(await speech.text(), self._language), 0.0
                await self.line.tell(CallHeard(text=text))
                if waiting and self._breaks_in(text, done=False):
                    let_in = True
                    await self._hush()
            if guess and not quiet:
                await guess
                await self._withdraw()
                guess, wrong = None, True
            # One word alone, such as a hello, mostly has more after it.
            elif quiet >= HUNCH and not (guess or wrong) and " " in text and let_in >= over:
                self._desk.sure.clear()
                guess = asyncio.create_task(self._ask(text))
        if over and not let_in and self._breaks_in(text, done=True):
            let_in = True
            await self._hush()
        if text and let_in >= over:
            await self.line.tell(CallHeard(text=text, done=True))
            await (guess or self._ask(text, whole=wrong))
            await self._settle()
            return
        self._desk.sure.set()
        await self.line.tell(CallHeard(text="", done=True))
        await self.line.tell(CallDucked(low=False))

    def _breaks_in(self, text: str, done: bool) -> bool:
        asked = not self._thinking and bool(self._lately) and self._lately[-1].endswith("?")
        return bool(breaks_in(text, " ".join(self._lately), done, asked))

    async def _hush(self) -> None:
        self._cut = next(iter(self._saying.values()), "")
        self._saying.clear()
        await self.line.hush()
        if self._thinking:
            self._thinking, self._cutting = False, True
            await self._mind.send(Cancel(reason="The person broke in."))

    async def _withdraw(self) -> None:
        """Takes back what was asked: the person goes on."""
        if not any(isinstance(event, TurnFinished) for event in self._held):
            self._cutting = True
            await self._mind.send(Cancel(reason="The person went on."))
        self._held.clear()
        self._thinking = False

    async def _settle(self) -> None:
        """What was asked is all the person said: it holds, with what the agent did meanwhile."""
        self._desk.answered()
        self._desk.sure.set()
        await self.line.tell(CallThinking())
        held, self._held = self._held, []
        for event in held:
            await self._follow(event)

    async def _ask(self, said: str, whole: bool = False) -> None:
        note = await self._looking
        if self._cutting:
            # Nobody waits for the end of a turn that is not heard.
            await self._mind.send(Cancel(reason="The person spoke."))
        if whole:
            note += " They had not finished: this is all they said."
        if self._cut:
            note += f" They cut you off at “{self._cut}” and heard no more."
            self._cut = ""
        if self._asked:
            note += " You had asked whether they were still there."
            self._asked = 0
        await self._prompt(f"[{note}]\n\n{said}")

    async def _prompt(self, text: str) -> None:
        self._thinking, self._spoke = True, False
        await self._mind.send(Prompt(text=text))

    async def _think(self) -> None:
        async for event in self._mind.events():
            if self._cutting or self._desk.sure.is_set():
                await self._follow(event)
            else:
                self._held.append(event)

    async def _follow(self, event: Event) -> None:
        match event:
            case TurnFinished():
                await self._over(event)
            case _ if self._cutting:
                pass
            # After its goodbye it has nothing to say, and would take a while to say so.
            case _ if self._desk.leaving:
                self._thinking = False
                await self._rest()
            case Words(text=text):
                for phrase in self._phrases.add(text):
                    self._say(phrase)
            case ToolCall(tool=tool):
                self._finish_phrase()
                name = tool.rpartition("__")[-1]
                if not self._spoke and name != "hang_up":
                    self._say(next(self._waits))
                await self.line.tell(CallThinking(tool=name))

    async def _over(self, end: TurnFinished) -> None:
        if self._cutting:
            self._cutting = False
            self._phrases.rest()
            return
        self._finish_phrase()
        self._thinking = False
        # Nobody but the usage limit cancels a turn that was not cut here.
        if end.outcome in ("refused", "cancelled"):
            self._part("refused", self._lines.refused)
        elif end.outcome != "completed":
            self._say(self._lines.failed)
        await self._rest()

    def _finish_phrase(self) -> None:
        for phrase in self._phrases.rest():
            self._say(phrase)

    def _say(self, phrase: str) -> None:
        self._spoke, self._spoke_at = True, time.monotonic()
        self._saying[self._pieces] = phrase
        self._lately.append(phrase)
        self._to_say.put_nowait(self._pieces)
        self._pieces += 1

    async def _speak(self) -> None:
        while True:
            piece = await self._to_say.get()
            if (text := self._saying.get(piece)) is None:
                continue
            wave = await self._voice(text)
            if piece not in self._saying:
                continue
            if wave:
                await self.line.play(CallSpoken(piece=piece, text=text), wave)
            else:
                await self._heard(piece)

    async def _heard(self, piece: int) -> None:
        # One that was cut may have been heard all the same.
        if self._saying.pop(piece, None) is not None:
            self._spoke_at = time.monotonic()
            await self._rest()

    def _part(self, why: Why, last_words: str) -> None:
        self._parting = why
        self._say(last_words)

    async def _rest(self) -> None:
        """Gives the floor back once there is nothing left to do or to say, or leaves."""
        if self._engaged:
            return
        await self.line.tell(CallAnswered())
        if why := self._parting or ("said" if self._desk.leaving else None):
            self.end(why)

    async def _tend(self) -> None:
        """Tells the news once nobody speaks, and ends a call nobody is in."""
        while True:
            await asyncio.sleep(TENDED)
            silence = time.monotonic() - self._spoke_at
            unheard = bool(self._saying) and not self._thinking and silence > GONE
            if self.line.silent_for > GONE or unheard:
                self.end("quiet")
            elif self._engaged or self._speaking:
                continue
            elif self._news:
                news, self._news = " ".join(self._news), []
                await self.line.tell(CallThinking())
                await self._prompt(f"[{news} The caller has said nothing: tell them.]")
            elif silence > (AGAIN if self._asked else QUIET):
                self._call_out()

    def _call_out(self) -> None:
        """Asks somebody who says nothing whether they are there, and hangs up on nobody."""
        if self._asked == len(self._lines.there):
            self._part("quiet", self._lines.quiet)
            return
        self._say(self._lines.there[self._asked])
        self._asked += 1
