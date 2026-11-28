"""The service as it runs: Claude Code on this machine, held to the limits."""

from starlette.types import ASGIApp

from wolf_agent.claude import ClaudeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings
from wolf_api.site import Site


def app() -> ASGIApp:
    settings = Settings.from_env()
    engine = GuardedEngine(ClaudeEngine(), UsageGuard(limits=settings.limits, paced=settings.paced))
    api = create_app(engine, settings)
    return Site(api, settings.web_dist) if settings.web_dist else api
