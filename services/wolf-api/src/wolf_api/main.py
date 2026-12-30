"""The service as it runs: Claude Code on this machine, held to the limits."""

import os

from starlette.types import ASGIApp

from wolf_agent.claude import ClaudeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import memory
from wolf_api.app import create_app
from wolf_api.settings import SECRETS, Settings
from wolf_api.site import Site


def app() -> ASGIApp:
    memory.share_one_heap()
    settings = Settings.from_env()
    # An agent, a terminal or a browser started from here could print them, or send them away.
    for name in SECRETS:
        os.environ.pop(name, None)
    data = settings.data_dir
    claude = ClaudeEngine(
        spending=data / "spending.json" if data else None,
        records=data / "servers" if data else None,
        eager=settings.eager_servers,
    )
    guard = UsageGuard(limits=settings.limits, head_starts=settings.head_starts)
    engine = GuardedEngine(claude, guard)
    api = create_app(engine, settings)
    return Site(api, settings.web_dist) if settings.web_dist else api
