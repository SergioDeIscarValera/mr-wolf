from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
import pytest

from wolf_agent import claude
from wolf_agent.claude import ClaudeSession
from wolf_agent.claude_terminal import suggester
from wolf_agent.engine import SessionSpec
from wolf_contracts import engine as wire


async def test_the_agent_hands_the_person_a_command_for_their_terminal() -> None:
    seen: list[wire.Event] = []
    suggest = suggester(seen.append).handler

    done = await suggest({"command": " sudo apt install jq ", "note": "jq needs root."})
    assert "is_error" not in done
    assert seen == [wire.CommandSuggested(command="sudo apt install jq", note="jq needs root.")]
    # A second line would run on the key that runs the first: it is refused, and said why.
    for broken in ("cd /tmp\nrm -rf build", "  "):
        refused = await suggest({"command": broken})
        assert refused["is_error"] and "one line" in refused["content"][0]["text"]
    assert len(seen) == 1


@pytest.mark.parametrize("terminal", [True, False])
def test_only_a_session_whose_person_has_a_terminal_can_hand_them_a_command(
    terminal: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[object] = []

    def counted(emit: Any) -> sdk.SdkMcpTool[Any]:
        built.append(emit)
        return suggester(emit)

    monkeypatch.setattr(claude, "suggester", counted)

    class Client:
        def __init__(self, options: sdk.ClaudeAgentOptions) -> None:
            self.options = options

    ClaudeSession(SessionSpec(cwd=Path("/srv/project"), terminal=terminal), client=Client)  # type: ignore[arg-type]
    assert len(built) == (1 if terminal else 0)
