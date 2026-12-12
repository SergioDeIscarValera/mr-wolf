from pathlib import Path

from fastapi.testclient import TestClient

from wolf_agent.engine import Browser
from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.browser import ManagedBrowser
from wolf_api.settings import Settings
from wolf_contracts.engine import UsageReported, Window

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
BROWSERS = {"server": "072d", "laptop": "40cc"}


def process(root: Path, browsers: dict[str, str] | None = None) -> tuple[TestClient, FakeEngine]:
    (root / "projects" / "car").mkdir(parents=True, exist_ok=True)
    settings = Settings(
        projects_root=root / "projects", data_dir=root / "data", browsers=browsers or BROWSERS
    )
    engine = FakeEngine(*[USAGE] * 20)
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    return TestClient(create_app(guarded, settings)), engine


def test_a_session_holds_the_browser_it_asked_for_and_changes_it_between_turns(
    tmp_path: Path,
) -> None:
    client, engine = process(tmp_path)
    with client:
        offered = client.get("/options").json()
        assert (offered["browsers"], offered["browser"]) == (["server", "laptop"], "server")

        session = client.post("/sessions", json={"project": "car", "browser": "laptop"}).json()
        assert session["browser"] == "laptop"
        assert engine.opened[-1][0].browser == Browser("laptop", "40cc")

        # Only the effort is named: the browser stays.
        kept = client.patch(f"/sessions/{session['id']}", json={"effort": "high"}).json()
        assert (kept["browser"], kept["effort"]) == ("laptop", "high")
        none = client.patch(f"/sessions/{session['id']}", json={"browser": ""}).json()
        assert (none["browser"], none["effort"]) == ("", "high")
        client.post(f"/sessions/{session['id']}/commands", json={"type": "prompt", "text": "Go."})
        assert [spec.browser for spec, _ in engine.opened][-1] is None

        unknown = client.post("/sessions", json={"project": "car", "browser": "tablet"})
        assert (unknown.status_code, unknown.json()["code"]) == (422, "unknown_browser")


def test_a_session_comes_back_with_its_browser_or_with_none_when_it_is_gone(
    tmp_path: Path,
) -> None:
    first, _ = process(tmp_path)
    with first:
        kept = first.post("/sessions", json={"project": "car", "browser": "laptop"}).json()["id"]
    second, _ = process(tmp_path)
    with second:
        assert second.get(f"/sessions/{kept}").json()["browser"] == "laptop"
    third, _ = process(tmp_path, {"server": "072d"})
    with third:
        assert third.get(f"/sessions/{kept}").json()["browser"] == ""


class Counting(ManagedBrowser):
    def __init__(self, profile: Path) -> None:
        super().__init__(["brave"], profile)
        self.opened = 0

    async def open(self, keep: bool = False) -> None:
        self.opened += 1


def test_the_browser_of_this_machine_is_opened_for_the_turns_of_the_sessions_that_drive_it(
    tmp_path: Path,
) -> None:
    (tmp_path / "car").mkdir()
    settings = Settings(projects_root=tmp_path, browsers=BROWSERS, browser="server")
    guarded = GuardedEngine(FakeEngine(*[USAGE] * 20), UsageGuard(limits={"five_hour": 0.8}))
    browser = Counting(tmp_path / "browser")
    with TestClient(create_app(guarded, settings, browser=browser)) as client:
        for name, opened in (("laptop", 0), ("", 0), ("server", 1)):
            session = client.post("/sessions", json={"project": "car", "browser": name}).json()
            # Opening a session opens nothing: only a turn needs the browser.
            assert browser.opened == max(opened - 1, 0)
            sent = client.post(
                f"/sessions/{session['id']}/commands", json={"type": "prompt", "text": "Go."}
            )
            assert (sent.status_code, browser.opened) == (202, opened)
