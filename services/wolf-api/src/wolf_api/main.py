"""The service as it runs: Claude Code on this machine, held to the limits."""

from fastapi import FastAPI

from wolf_agent.claude import ClaudeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings


def app() -> FastAPI:
    settings = Settings.from_env()
    engine = GuardedEngine(ClaudeEngine(), UsageGuard(limits=settings.limits))
    return create_app(engine, settings)
