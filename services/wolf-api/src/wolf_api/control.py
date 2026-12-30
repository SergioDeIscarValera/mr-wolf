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
        calls=settings.calls,
        call_model=settings.call_model,
        call_effort=settings.call_effort,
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


def _of_sessions(settings: Settings) -> tuple[object, ...]:
    """What every session has alike, whatever was chosen for it."""
    return settings.permissions, settings.terminal, settings.coauthor


async def _apply(wolf: Context, before: Settings) -> DeploymentSettings:
    now = wolf.settings
    hold(wolf.engine, now)
    await wolf.calling.turn(now.takes_calls)
    await wolf.hearing.turn(now.hears)
    await wolf.speaking.turn(now.speaks)
    if wolf.shells is not None and not now.terminal:
        await wolf.shells.close_all()
    if _of_sessions(now) != _of_sessions(before):
        for session in wolf.registry.all():
            await session.follow(now)
    wolf.changes.tell("settings")
    return _standing(wolf)


@router.get("")
async def settings(wolf: Wolf) -> DeploymentSettings:
    return _standing(wolf)


@router.patch("")
async def change(change: SettingsChange, wolf: Wolf) -> DeploymentSettings:
    before = wolf.settings
    wolf.preferences.change(change)
    log.info("settings changed: %s", change.model_dump_json(exclude_none=True))
    return await _apply(wolf, before)


@router.delete("")
async def reset(wolf: Wolf) -> DeploymentSettings:
    """Back to what the environment sets."""
    before = wolf.settings
    wolf.preferences.reset()
    log.info("settings are again those of the environment")
    return await _apply(wolf, before)
