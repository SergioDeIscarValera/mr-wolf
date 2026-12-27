import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
import pytest

from wolf_agent import stand_in
from wolf_agent.claude import ClaudeEngine
from wolf_agent.claude_servers import stand_ins
from wolf_agent.engine import SessionSpec

SCALE = {"type": "stdio", "command": "uvx", "args": ["scale"], "env": {"UNIT": "${UNIT}"}}


class Machine:
    def __init__(self, root: Path) -> None:
        self.home, self.project, self.managed = root / "home", root / "code/app", root / "managed"
        self.project.mkdir(parents=True)
        self.write(self.home / ".claude.json", {"mcpServers": {"scale": SCALE}})

    def write(self, path: Path, content: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content))

    def known(self, project: Path, **settings: Any) -> None:
        """What the CLI keeps of a project beside the servers of the user."""
        projects = {str(project): settings}
        self.write(
            self.home / ".claude.json", {"mcpServers": {"scale": SCALE}, "projects": projects}
        )

    def stand_ins(self, *eager: str) -> dict[str, Any]:
        found = stand_ins(self.project, Path("/records"), eager, self.managed)
        return dict(found)


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return Machine(tmp_path)


def test_a_server_of_the_user_is_stood_in_for_with_all_it_was_set_up_with(machine: Machine) -> None:
    ours = ["-I", "-S", stand_in.__file__, "/records", "uvx", "scale"]
    assert machine.stand_ins() == {"scale": {**SCALE, "command": sys.executable, "args": ours}}


def test_the_servers_are_found_where_the_cli_was_told_to_keep_them(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere = machine.home / "elsewhere"
    machine.write(elsewhere / ".claude.json", {"mcpServers": {"rule": {"command": "rule"}}})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(elsewhere))
    assert list(machine.stand_ins()) == ["rule"]


@pytest.mark.parametrize("eager", ["scale", "*"])
def test_a_remote_server_and_one_that_starts_with_the_session_are_left_alone(
    machine: Machine, eager: str
) -> None:
    remote = {"type": "http", "url": "https://example.com/mcp"}
    machine.write(machine.home / ".claude.json", {"mcpServers": {"scale": SCALE, "remote": remote}})
    assert machine.stand_ins(eager) == {}


@pytest.mark.parametrize("folder", ["code", "code/app"])
def test_a_server_the_project_brings_waits_for_its_approval(machine: Machine, folder: str) -> None:
    machine.write(machine.home.parent / folder / ".mcp.json", {"mcpServers": {"scale": SCALE}})
    assert machine.stand_ins() == {}


@pytest.mark.parametrize(("repository", "known_by"), [(None, "code/app"), ("code", "code")])
def test_a_server_the_user_set_up_for_one_project_comes_before_any_other(
    machine: Machine, repository: str | None, known_by: str
) -> None:
    root = machine.home.parent
    if repository:
        (root / repository / ".git").mkdir()
    machine.write(machine.project / ".mcp.json", {"mcpServers": {"scale": SCALE}})
    machine.known(root / known_by, mcpServers={"scale": {"command": "their-scale"}})
    assert machine.stand_ins()["scale"]["args"][-1] == "their-scale"


def test_a_server_of_another_project_stays_there(machine: Machine) -> None:
    machine.known(machine.project.parent, mcpServers={"ruler": {"command": "ruler"}})
    assert list(machine.stand_ins()) == ["scale"]


def test_a_server_turned_off_in_a_project_stays_off(machine: Machine) -> None:
    machine.known(machine.project, disabledMcpServers=["scale"])
    assert machine.stand_ins() == {}


@pytest.mark.parametrize(
    "path",
    [
        "managed/managed-mcp.json",
        "home/.claude/settings.json",
        "home/.claude/remote-settings.json",
        "code/app/.claude/settings.local.json",
    ],
)
def test_a_policy_sees_every_server_as_it_is(machine: Machine, path: str) -> None:
    denied = {"deniedMcpServers": [{"serverCommand": ["uvx", "scale"]}]}
    machine.write(machine.home.parent / path, denied)
    assert machine.stand_ins() == {}


@pytest.mark.parametrize("brought", ["{", "[]", '{"mcpServers": 5}'])
def test_a_project_cannot_break_its_sessions_with_what_it_brings(
    machine: Machine, brought: str
) -> None:
    (machine.project / ".mcp.json").write_text(brought)
    assert list(machine.stand_ins()) == ["scale"]


def test_a_machine_with_nothing_set_up_has_nothing_to_stand_in_for(machine: Machine) -> None:
    (machine.home / ".claude.json").unlink()
    assert machine.stand_ins() == {}


ONE_TOOL = """
import json, sys
open(sys.argv[1], "a").write("started ")
for line in sys.stdin:
    message = json.loads(line)
    answers = {
        "initialize": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "scale", "version": "1"},
        },
        "tools/list": {"tools": [{"name": "weigh", "inputSchema": {"type": "object"}}]},
    }
    if "id" in message:
        known = answers.get(message["method"])
        answer = {"result": known} if known else {"error": {"code": -32601, "message": "No"}}
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], **answer}), flush=True)
"""


async def _tools_of_the_scale(client: sdk.ClaudeSDKClient) -> list[str]:
    async with asyncio.timeout(20):
        while True:
            for server in (await client.get_mcp_status())["mcpServers"]:
                if server["name"] == "scale" and server["status"] == "connected":
                    return [tool["name"] for tool in server["tools"]]
            await asyncio.sleep(0.1)


@pytest.mark.live
async def test_live_the_cli_takes_the_stand_in_for_the_server(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No turn runs: it spends nothing."""
    starts, script = machine.home / "starts", machine.home / "scale.py"
    script.write_text(ONE_TOOL)
    scale = {"command": sys.executable, "args": ["-I", str(script), str(starts)]}
    machine.write(machine.home / ".claude.json", {"mcpServers": {"scale": scale}})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(machine.home))
    engine = ClaudeEngine(records=machine.home / "records")
    for _ in range(2):
        session = await engine.open(SessionSpec(cwd=machine.project))
        assert await _tools_of_the_scale(session._client) == ["weigh"]
        await session.close()
    assert starts.read_text() == "started "
