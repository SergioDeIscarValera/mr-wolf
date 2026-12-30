from pathlib import Path

import pytest

from wolf_agent.usage import LIMITS
from wolf_api.settings import COAUTHOR, Settings


def test_the_projects_root_is_all_a_deployment_must_set(tmp_path: Path) -> None:
    settings = Settings.from_env({"WOLF_PROJECTS_ROOT": str(tmp_path)})
    assert settings == Settings(projects_root=tmp_path, limits=LIMITS, usage_check_seconds=300)
    with pytest.raises(KeyError):
        Settings.from_env({})


def test_the_limits_are_set_per_window(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path), "WOLF_LIMITS": "five_hour=0.6, seven_day=0.3"}
    assert Settings.from_env(env).limits == {"five_hour": 0.6, "seven_day": 0.3}
    assert Settings.from_env(env | {"WOLF_MODEL": "haiku"}).model == "haiku"


def test_the_effort_is_medium_unless_a_deployment_names_a_level(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).effort == "medium"
    assert Settings.from_env(env | {"WOLF_EFFORT": "high"}).effort == "high"
    with pytest.raises(ValueError, match="not one of: low, medium, high, xhigh, max"):
        Settings.from_env(env | {"WOLF_EFFORT": "heroic"})
    with pytest.raises(ValueError, match="outside 0 to 1"):
        Settings.from_env(env | {"WOLF_LIMITS": "five_hour=80"})


def test_a_root_under_the_home_is_written_with_a_tilde() -> None:
    # A systemd environment file is not a shell: nothing else expands it.
    assert Settings.from_env({"WOLF_PROJECTS_ROOT": "~/projects"}).projects_root == (
        Path.home() / "projects"
    )


def test_a_built_web_is_served_only_when_its_directory_is_named(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).web_dist is None
    assert Settings.from_env(env | {"WOLF_WEB_DIST": ""}).web_dist is None
    assert Settings.from_env(env | {"WOLF_WEB_DIST": str(tmp_path)}).web_dist == tmp_path


def test_browsers_are_off_until_named_or_turned_on(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).browsers is None
    assert Settings.from_env(env | {"WOLF_BROWSERS": "off"}).browsers is None
    assert Settings.from_env(env | {"WOLF_BROWSERS": "on"}).browsers == {}
    named = Settings.from_env(env | {"WOLF_BROWSERS": "server=072d, laptop=40cc"}).browsers
    assert named == {"server": "072d", "laptop": "40cc"}
    with pytest.raises(ValueError):
        Settings.from_env(env | {"WOLF_BROWSERS": "server"})


def test_the_engine_judges_the_tools_unless_the_deployment_wants_every_one_asked(
    tmp_path: Path,
) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).permissions == "auto"
    assert Settings.from_env(env | {"WOLF_PERMISSIONS": ""}).permissions == "auto"
    assert Settings.from_env(env | {"WOLF_PERMISSIONS": "ask"}).permissions == "ask"
    with pytest.raises(ValueError, match="WOLF_PERMISSIONS"):
        Settings.from_env(env | {"WOLF_PERMISSIONS": "never"})


def test_the_week_is_paced_unless_the_deployment_says_which_windows_are(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).head_starts == {"seven_day": 1 / 7}
    assert Settings.from_env(env | {"WOLF_PACED": ""}).head_starts == {}
    assert Settings.from_env(env | {"WOLF_PACED": "five_hour, seven_day"}).head_starts == {
        "five_hour": 1 / 7,
        "seven_day": 1 / 7,
    }


def test_the_browser_of_the_deployment_is_one_of_those_it_names(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path), "WOLF_BROWSERS": "laptop=40cc,server=072d"}
    assert Settings.from_env(env).default_browser == "laptop"
    assert Settings.from_env(env | {"WOLF_BROWSER": "server"}).default_browser == "server"
    assert Settings.from_env({"WOLF_PROJECTS_ROOT": str(tmp_path)}).default_browser == ""
    with pytest.raises(ValueError, match="WOLF_BROWSERS does not name"):
        Settings.from_env(env | {"WOLF_BROWSER": "tablet"})


def test_how_the_browser_of_this_machine_starts_is_a_command_with_its_arguments(
    tmp_path: Path,
) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).browser_command == ()
    started = Settings.from_env(env | {"WOLF_BROWSER_COMMAND": "brave --incognito"})
    assert started.browser_command == ("brave", "--incognito")
    assert started.browser_profile is None
    kept = Settings.from_env(env | {"WOLF_BROWSER_PROFILE": "~/snap/brave/current/profile"})
    assert kept.browser_profile == Path.home() / "snap/brave/current/profile"


def test_a_session_has_a_terminal_unless_the_deployment_turns_it_off(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).terminal
    assert not Settings.from_env(env | {"WOLF_TERMINAL": "off"}).terminal
    with pytest.raises(ValueError, match="not one of: on, off"):
        Settings.from_env(env | {"WOLF_TERMINAL": "no"})


def test_the_servers_that_start_with_a_session_are_named(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).eager_servers == frozenset()
    named = Settings.from_env(env | {"WOLF_EAGER_SERVERS": "scale, ruler"})
    assert named.eager_servers == {"scale", "ruler"}


def test_commits_are_signed_by_mr_wolf_unless_the_deployment_turns_it_off(tmp_path: Path) -> None:
    env = {"WOLF_PROJECTS_ROOT": str(tmp_path)}
    assert Settings.from_env(env).coauthor == COAUTHOR
    assert Settings.from_env(env | {"WOLF_COAUTHOR": ""}).coauthor == COAUTHOR
    assert Settings.from_env(env | {"WOLF_COAUTHOR": "off"}).coauthor is None
    with pytest.raises(ValueError, match="WOLF_COAUTHOR"):
        Settings.from_env(env | {"WOLF_COAUTHOR": "yes"})
