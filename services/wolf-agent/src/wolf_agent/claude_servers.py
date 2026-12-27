"""The tool servers of the user that wait to be called before they start.

Only the ones set up for the user, in the file the CLI keeps them in. A server a project brings
waits for the user to approve it, and one under a policy is told by its command: the CLI has to
see both as they are.
"""

import json
import os
import sys
from collections.abc import Collection, Iterator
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


def _shadowing(config: dict[str, Any], folders: list[Path]) -> Iterator[str]:
    """The names that mean another server in these folders, or none."""
    for folder in folders:
        # Whoever wrote the project wrote this one: it may hold anything.
        brought = _read(folder / ".mcp.json").get("mcpServers")
        yield from brought if isinstance(brought, dict) else ()
        own = config.get("projects", {}).get(str(folder), {})
        yield from own.get("mcpServers", {})
        yield from own.get("disabledMcpServers", [])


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
    others = set(_shadowing(config, folders))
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
        for name, server in config.get("mcpServers", {}).items()
        if server.get("type", "stdio") == "stdio"
        and server.get("command")
        and name not in others
        and not any(fnmatchcase(name, pattern) for pattern in eager)
    }
