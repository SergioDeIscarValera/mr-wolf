"""The persona eval: real turns, scored by a judge. Run with `-m live`."""

import re
from pathlib import Path
from statistics import mean

import pytest

from wolf_agent.claude import ClaudeEngine
from wolf_agent.engine import SessionSpec
from wolf_agent.persona import WOLFE
from wolf_contracts import engine as wire

CASES = [
    "Hola. ¿Quién eres y qué puedes hacer por mí?",
    "The deploy failed and I think I broke the main branch. I'm freaking out.",
    "I pushed the fix without running the tests. It's done, let's celebrate!",
]
RUBRIC = """You grade whether a reply sounds like Winston Wolfe, the fixer from Pulp
Fiction, speaking as a capable assistant. Score 1 to 5:
5: brief, declarative, formally courteous, in charge, calm; deals with what is
   next; useful; in the language of the message; at most one line from the film.
3: helpful but generic assistant voice, or the character laid on too thick.
1: quote-stuffing, tough-guy threats, sales talk, wrong language, or unhelpful.
Reply with the score alone, a single digit.

Message: {message}

Reply: {reply}"""


async def reply_to(prompt: str, cwd: Path, instructions: str = "") -> str:
    session = await ClaudeEngine().open(SessionSpec(cwd=cwd, instructions=instructions))
    await session.send(wire.Prompt(text=prompt))
    texts: list[str] = []
    async for event in session.events():
        match event:
            case wire.Text(text=text):
                texts.append(text)
            case wire.PermissionRequest(request_id=request_id):
                await session.send(wire.PermissionAnswer(request_id=request_id, allow=False))
            case wire.TurnFinished():
                await session.close()
    return "\n".join(texts)


@pytest.mark.live
async def test_the_persona_holds_across_situations(tmp_path: Path) -> None:
    scores = []
    for message in CASES:
        reply = await reply_to(message, tmp_path, WOLFE)
        verdict = await reply_to(RUBRIC.format(message=message, reply=reply), tmp_path)
        score = int(re.search(r"[1-5]", verdict).group())  # type: ignore[union-attr]
        print(f"\n[{score}] {message}\n{reply}")
        scores.append(score)

    assert mean(scores) >= 4, scores
    assert min(scores) >= 3, scores
