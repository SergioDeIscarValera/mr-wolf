import asyncio
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from wolf_voice import ability
from wolf_voice.ability import Ability, State
from wolf_voice.model import Model

SMALL = Model("small", "", {"encoder": ""}, megabytes=2)
# Brings the one file of a model, in two halves.
BRINGS = """
import pathlib, sys
print(1_000_000, flush=True)
{pause}
pathlib.Path(sys.argv[2]).mkdir(parents=True)
(pathlib.Path(sys.argv[2]) / "encoder").touch()
print(2_000_000, flush=True)
"""


class Tool:
    def __init__(self) -> None:
        self.closed = 0

    async def _close(self) -> None:
        self.closed += 1

    @property
    def close(self) -> Callable[[], Awaitable[None]]:
        return self._close


type Fetching = Callable[[str], None]


@pytest.fixture
def fetching(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Fetching:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def by(script: str) -> None:
        # The name of the model comes after what is given here, so its folder goes first.
        run = f"import sys; sys.argv.insert(1, ''); sys.argv[2] = {str(SMALL.folder())!r}\n"
        monkeypatch.setattr(ability, "FETCH", (sys.executable, "-c", run + script))

    return by


async def settled(one: Ability[Tool]) -> None:
    async with asyncio.timeout(10):
        while one.state == "fetching":  # noqa: ASYNC110
            await asyncio.sleep(0.01)


async def test_it_is_there_once_it_is_on_and_its_model_was_fetched(fetching: Fetching) -> None:
    fetching(BRINGS.format(pause=""))
    told: list[State] = []
    voice = Ability(Tool(), SMALL)
    voice.changed = lambda: told.append(voice.state)
    before = (voice.state, voice.tool)
    await voice.turn(True)
    during = (voice.state, voice.tool)
    assert (before, during) == (("absent", None), ("fetching", None))
    await settled(voice)
    assert (voice.state, voice.fetched, told) == ("ready", 1.0, ["ready"])
    assert voice.tool is not None


async def test_turned_off_it_is_gone_and_lets_go_of_the_memory_it_held(fetching: Fetching) -> None:
    fetching(BRINGS.format(pause=""))
    tool = Tool()
    voice = Ability(tool, SMALL)
    await voice.turn(True)
    await settled(voice)
    await voice.turn(False)
    assert (voice.state, voice.tool, tool.closed) == ("ready", None, 1)


async def test_turned_off_halfway_it_stops_fetching_and_may_start_again(fetching: Fetching) -> None:
    fetching(BRINGS.format(pause="import time; time.sleep(60)"))
    voice = Ability(Tool(), SMALL)
    await voice.turn(True)
    await voice.turn(False)
    assert (voice.state, voice.fetched) == ("absent", 0.0)
    await voice.turn(True)
    async with asyncio.timeout(10):
        while not voice.fetched:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    assert voice.fetched == 0.5
    await voice.turn(False)
    left = voice.state
    fetching(BRINGS.format(pause=""))
    await voice.turn(True)
    await settled(voice)
    assert (left, voice.state) == ("absent", "ready")


async def test_a_model_that_cannot_be_fetched_says_so_and_is_tried_again(
    fetching: Fetching,
) -> None:
    fetching("sys.exit('no network')")
    voice = Ability(Tool(), SMALL)
    await voice.turn(True)
    await settled(voice)
    assert (voice.state, voice.tool) == ("failed", None)
    fetching(BRINGS.format(pause=""))
    await voice.turn(True)
    await settled(voice)
    assert voice.state == "ready"
