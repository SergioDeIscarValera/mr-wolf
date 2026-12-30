"""The settings of the deployment, for its administrator to read and change while it runs."""

import logging

from fastapi import APIRouter

from wolf_agent.guarded import GuardedEngine
from wolf_api.context import ADMIN_ONLY, Context, Wolf
from wolf_api.preferences import windows
from wolf_api.settings import Settings
from wolf_contracts.api import DeploymentSettings, SettingsChange, SpeechAbility
from wolf_voice.ability import Ability, Tool

router = APIRouter(prefix="/settings", dependencies=ADMIN_ONLY)
log = logging.getLogger(__name__)


def _told[T: Tool](ability: Ability[T]) -> SpeechAbility:
    return SpeechAbility(
        on=ability.on,
        state=ability.state,
        megabytes=ability.model.megabytes,
        fetched=ability.fetched,
    )


def _standing(wolf: Context) -> DeploymentSettings:
    settings = wolf.settings
    return DeploymentSettings(
        limits=dict(windows(settings)),
        hears=_told(wolf.hearing),
        speaks=_told(wolf.speaking),
        model=settings.model or "",
        effort=settings.effort,
        levels=list(settings.levels),
        permissions=settings.permissions,
        coauthor=settings.coauthor is not None,
        terminal=settings.terminal,
        browser=settings.default_browser,
        idle_seconds=settings.idle_seconds,
        changed=wolf.preferences.changed,
    )


def hold(engine: GuardedEngine, settings: Settings) -> None:
    """Holds the engine to the limits: a turn already past them ends at the next measurement."""
    engine.guard.limits = settings.limits
    engine.guard.head_starts = settings.head_starts


async def _apply(wolf: Context) -> DeploymentSettings:
    hold(wolf.engine, wolf.settings)
    wolf.changes.tell("settings")
    return _standing(wolf)


@router.get("")
async def settings(wolf: Wolf) -> DeploymentSettings:
    return _standing(wolf)


@router.patch("")
async def change(change: SettingsChange, wolf: Wolf) -> DeploymentSettings:
    wolf.preferences.change(change)
    log.info("settings changed: %s", change.model_dump_json(exclude_none=True))
    return await _apply(wolf)


@router.delete("")
async def reset(wolf: Wolf) -> DeploymentSettings:
    """Back to what the environment sets."""
    wolf.preferences.reset()
    log.info("settings are again those of the environment")
    return await _apply(wolf)
