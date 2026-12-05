from pathlib import Path

from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine
from wolf_api import memory
from wolf_api.app import let_go
from wolf_api.registry import MemoryRegistry
from wolf_api.sessions import LiveSession
from wolf_contracts.engine import Prompt


def group(tmp_path: Path, limit: str, anon: int) -> Path:
    (tmp_path / "memory.max").write_text(f"{limit}\n")
    (tmp_path / "memory.stat").write_text(f"anon {anon}\nfile 900\n")
    return tmp_path


def test_what_is_taken_is_what_cannot_be_given_back_against_the_limit(tmp_path: Path) -> None:
    assert memory.taken(group(tmp_path, "1000", 250)) == 0.25


def test_nothing_is_taken_where_there_is_no_limit_to_read(tmp_path: Path) -> None:
    assert memory.taken(group(tmp_path, "max", 250)) == 0
    assert memory.taken(tmp_path / "no-such-group") == 0


def test_the_group_of_this_process_is_one_of_the_machine() -> None:
    assert memory.own().is_relative_to(memory.GROUPS)


async def test_short_of_memory_every_idle_engine_goes_before_its_time() -> None:
    engine, registry = FakeEngine(), MemoryRegistry()
    idle = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    working = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    for session in (idle, working):
        await session.connect()
        registry.add(session)
    await working.send(Prompt(text="Clean the car."))

    await let_go(registry, after=900, taken=0.5)
    # It still held its engine: there was one to let go of.
    assert await idle.rest(after=0)

    await idle.connect()
    await let_go(registry, after=900, taken=0.85)
    assert not await idle.rest(after=0)
    assert working.state == "busy"
    for session in registry.all():
        await session.close()
