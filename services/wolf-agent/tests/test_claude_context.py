import asyncio
from typing import Any

from wolf_agent.claude_context import Limits, filled, limit
from wolf_agent.engine import EngineError


def test_a_reply_fills_the_context_with_all_it_read_and_all_it_wrote() -> None:
    usage = {
        "input_tokens": 4,
        "cache_creation_input_tokens": 405,
        "cache_read_input_tokens": 30653,
        "output_tokens": 44,
        "service_tier": "standard",
    }
    assert filled(usage) == 31106
    assert filled({"input_tokens": None}) == 0


def test_the_limit_is_where_the_cli_compacts_or_the_whole_window_when_it_never_does() -> None:
    # As the CLI answered for a model of a million tokens.
    on = {"isAutoCompactEnabled": True, "autoCompactThreshold": 967000, "maxTokens": 1000000}
    assert limit(on) == 967000
    assert limit({**on, "isAutoCompactEnabled": False}) == 1000000


async def test_the_cli_is_asked_once_for_each_model_however_many_wait() -> None:
    asked: list[str] = []

    async def ask(model: str) -> dict[str, Any]:
        asked.append(model)
        await asyncio.sleep(0.01)
        return {"isAutoCompactEnabled": False, "maxTokens": 200000}

    limits = Limits(ask)
    assert await asyncio.gather(*(limits.of("haiku") for _ in range(3))) == [200000] * 3
    assert await limits.of("haiku") == 200000
    assert asked == ["haiku"]


async def test_a_model_the_cli_cannot_size_has_no_limit_and_is_not_asked_again() -> None:
    asked: list[str] = []

    async def ask(model: str) -> dict[str, Any]:
        asked.append(model)
        raise EngineError("No such model.")

    limits = Limits(ask)
    assert [await limits.of("<synthetic>"), await limits.of("<synthetic>")] == [None, None]
    assert asked == ["<synthetic>"]


async def test_a_running_cli_answers_for_its_own_model_and_none_is_started() -> None:
    started: list[str] = []

    async def ask(model: str) -> dict[str, Any]:
        started.append(model)
        return {"model": model, "isAutoCompactEnabled": False, "maxTokens": 200000}

    async def near(model: str) -> dict[str, Any]:
        return {"model": "opus", "isAutoCompactEnabled": False, "maxTokens": 10**6}

    limits = Limits(ask)
    assert await limits.of("opus", near) == 10**6
    assert started == []


async def test_a_cli_is_started_when_the_running_one_fails_or_runs_another_model() -> None:
    started: list[str] = []

    async def ask(model: str) -> dict[str, Any]:
        started.append(model)
        return {"model": model, "isAutoCompactEnabled": False, "maxTokens": 200000}

    async def broken(model: str) -> dict[str, Any]:
        raise RuntimeError("Control request timeout: get_context_usage")

    async def elsewhere(model: str) -> dict[str, Any]:
        return {"model": "fable", "isAutoCompactEnabled": False, "maxTokens": 10**6}

    limits = Limits(ask)
    assert await limits.of("opus", broken) == 200000
    assert await limits.of("haiku", elsewhere) == 200000
    assert started == ["opus", "haiku"]
