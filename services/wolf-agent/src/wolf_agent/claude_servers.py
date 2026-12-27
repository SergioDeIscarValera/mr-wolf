"""The tool servers of the user that wait to be called before they start.

Only the ones the user set up, for every project or for one, in the file the CLI keeps them in. A
server a project brings waits for the user to approve it, and one under a policy is told by its
command: the CLI has to see both as they are.
"""

import json
import os
import sys
from collections.abc import Collection
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, cast

from claude_agent_sdk.types import McpStdioServerConfig

from wolf_agent import stand_in

MANAGED = Path("/etc/claude-code")
POLICIES = {
    "allowedMcpServers",
    "allowManagedMcpServersOnly",
    "deniedMcpServers",
    "managedMcpServers",
}
SETTINGS = ("settings.json", "settings.local.json", "remote-settings.json")


def _read(path: Path) -> dict[str, Any]:
    try:
        read = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return read if isinstance(read, dict) else {}


def _policed(places: list[Path], managed: Path) -> bool:
    return managed.exists() or any(
        POLICIES & _read(place / name).keys() for place in places for name in SETTINGS
    )


def _brought(folders: list[Path]) -> set[str]:
    """The names of the servers a project brings. Whoever wrote it wrote them: they may be
    anything."""
    files = [_read(folder / ".mcp.json").get("mcpServers") for folder in folders]
    return {name for servers in files if isinstance(servers, dict) for name in servers}


def _project(folders: list[Path]) -> Path:
    """The folder the CLI knows a project by: its repository, or the one it works in."""
    return next((folder for folder in folders if (folder / ".git").is_dir()), folders[0])


def stand_ins(
    cwd: Path, records: Path, eager: Collection[str] = (), managed: Path = MANAGED
) -> dict[str, McpStdioServerConfig]:
    """What stands in for each server of the user in a session of `cwd`, by the name it takes
    the place of. `records`: where what the servers say is kept. `eager`: the names, or
    patterns of them, of those that start with the session all the same."""
    moved = os.environ.get("CLAUDE_CONFIG_DIR")
    home = Path(moved) if moved else Path.home() / ".claude"
    folders = [cwd, *cwd.parents]
    if _policed([home, *(folder / ".claude" for folder in folders)], managed):
        return {}
    config = _read((home if moved else Path.home()) / ".claude.json")
    own = config.get("projects", {}).get(str(_project(folders)), {})
    brought, disabled = _brought(folders), own.get("disabledMcpServers", [])
    everywhere = config.get("mcpServers", {}).items()
    # As the CLI ranks them: those of this project, then what it brings, then those of all.
    servers = {name: server for name, server in everywhere if name not in brought}
    servers |= own.get("mcpServers", {})
    return {
        name: cast(
            McpStdioServerConfig,
            {
                **server,
                "command": sys.executable,
                "args": [
                    "-I",
                    "-S",
                    stand_in.__file__,
                    str(records),
                    server["command"],
                    *server.get("args", []),
                ],
            },
        )
        for name, server in servers.items()
        if server.get("type", "stdio") == "stdio"
        and server.get("command")
        and name not in disabled
        and not any(fnmatchcase(name, pattern) for pattern in eager)
    }
