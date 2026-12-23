import pytest
from pydantic import ValidationError

from wolf_contracts.api import (
    BROWSER_INPUT,
    TERMINAL_INPUT,
    Analytics,
    Answer,
    BrowserClipboard,
    BrowserDialog,
    BrowserState,
    BrowserTab,
    CloseTab,
    Frame,
    JobChange,
    Key,
    MachineReading,
    OpenTab,
    Pointer,
    ProjectChange,
    ProjectRequest,
    Rewound,
    Room,
    Seen,
    SessionChange,
    SessionInfo,
    SessionRequest,
    SignIn,
    TerminalCommand,
    TerminalSize,
    schema,
)
from wolf_contracts.engine import Prompt, Text, Tokens


def test_a_frame_carries_any_event_with_its_place_in_the_stream() -> None:
    frame = Frame.model_validate({"seq": 3, "event": {"type": "text", "text": "It's handled."}})
    assert frame == Frame(seq=3, event=Text(text="It's handled."))
    assert Frame.model_validate_json(frame.model_dump_json()) == frame


def test_a_session_is_idle_busy_or_closed() -> None:
    with pytest.raises(ValidationError):
        SessionInfo.model_validate({"id": "a1", "project": "car", "state": "waiting"})


def test_the_schema_defines_what_a_client_sends_and_receives() -> None:
    definitions = schema()["$defs"]
    assert {"Frame", "SessionInfo", "Problem", "Event", "Command", "Prompt"} <= definitions.keys()
    assert {"Access", "Login", "Job", "JobChange", "Change"} <= definitions.keys()
    assert "$defs" not in definitions["Command"]


def test_a_frame_also_carries_the_prompt_a_session_was_sent() -> None:
    frame = Frame.model_validate({"seq": 1, "event": {"type": "prompt", "text": "Clean the car."}})
    assert frame.event == Prompt(text="Clean the car.")


def test_a_frame_says_when_the_conversation_went_back_and_what_it_left() -> None:
    went = {"type": "rewound", "prompt_id": "p2", "left": "engine-1", "files": True}
    frame = Frame.model_validate({"seq": 9, "event": went})
    assert frame.event == Rewound(prompt_id="p2", left="engine-1", files=True)
    assert Frame.model_validate_json(frame.model_dump_json()) == frame
    assert {"RewindRequest", "VersionRequest", "Rewound"} <= schema()["$defs"].keys()


def test_a_session_request_only_takes_a_known_effort() -> None:
    request = SessionRequest(project="car", model="haiku", effort="low")
    assert SessionRequest.model_validate_json(request.model_dump_json()) == request
    with pytest.raises(ValidationError):
        SessionRequest.model_validate({"project": "car", "effort": "heroic"})


def test_a_question_and_its_answer_are_both_part_of_the_transcript() -> None:
    asked = {
        "type": "question.request",
        "request_id": "q1",
        "questions": [{"question": "Cans or bottles?", "options": [{"label": "Cans"}]}],
    }
    answered = {
        "type": "question.answer",
        "request_id": "q1",
        "answers": {"Cans or bottles?": "Cans"},
    }
    for seq, event in enumerate((asked, answered), start=1):
        frame = Frame.model_validate({"seq": seq, "event": event})
        assert Frame.model_validate_json(frame.model_dump_json()) == frame
    assert {"QuestionRequest", "QuestionAnswer", "Question", "Choice"} <= schema()["$defs"].keys()


@pytest.mark.parametrize("model", [ProjectRequest, ProjectChange])
def test_a_project_name_is_one_visible_path_segment(
    model: type[ProjectRequest] | type[ProjectChange],
) -> None:
    for name in ("car", "The Bonnie situation", "wolf-web_2.0"):
        assert model(name=name).name == name
    for name in ("", ".hidden", "..", "a/b", "../etc", "-rf", " car", "x" * 65):
        with pytest.raises(ValidationError):
            model(name=name)


def test_a_session_change_names_only_what_changes() -> None:
    assert SessionChange().model_dump(exclude_none=True) == {}
    assert SessionChange(effort="high").effort == "high"
    with pytest.raises(ValidationError):
        SessionChange.model_validate({"effort": "heroic"})
    assert {"SessionChange", "Level"} <= schema()["$defs"].keys()


def test_the_name_given_to_a_session_is_one_short_line_that_says_something() -> None:
    assert SessionChange(title="  The Bonnie situation ").title == "The Bonnie situation"
    for refused in ("", "   ", "x" * 61):
        with pytest.raises(ValidationError):
            SessionChange(title=refused)


def test_a_session_says_what_opened_it_and_what_it_holds_for_a_person() -> None:
    plain = SessionInfo(id="a1", project="car", state="idle")
    assert (plain.job, plain.unread, plain.waiting) == (None, False, False)
    run = SessionInfo(id="a2", project="car", state="busy", job="Morning", waiting=True)
    assert SessionInfo.model_validate_json(run.model_dump_json()) == run


def test_a_job_change_names_only_what_changes() -> None:
    assert JobChange(effort="high").model_dump(exclude_none=True) == {"effort": "high"}
    with pytest.raises(ValidationError):
        JobChange.model_validate({"effort": "enormous"})


def test_a_session_names_the_one_browser_it_may_drive_or_none() -> None:
    assert SessionInfo(id="a1", project="car", state="idle").browser == ""
    pinned = SessionInfo(id="a1", project="car", state="idle", browser="server")
    assert SessionInfo.model_validate_json(pinned.model_dump_json()) == pinned
    # Left out, it stays as it is. Empty, the session has none.
    assert SessionChange(browser="").model_dump(exclude_none=True) == {"browser": ""}
    assert SessionChange(model="opus").browser is None


def test_a_viewer_is_told_what_the_browser_shows_and_says_what_to_do_with_it() -> None:
    tab = BrowserTab(id="t1", title="Wolf")
    asks = BrowserDialog(kind="prompt", message="Who?", text="Wolf")
    state = BrowserState(tabs=[tab], tab="t1", control=False, dialog=asks)
    assert BrowserState.model_validate_json(state.model_dump_json()) == state
    click = BROWSER_INPUT.validate_python({"type": "pointer", "kind": "down", "x": 0.5, "y": 0.25})
    assert click == Pointer(kind="down", x=0.5, y=0.25)
    assert BROWSER_INPUT.validate_python(
        {"type": "key", "kind": "down", "key": "a", "text": "a"}
    ) == (Key(kind="down", key="a", text="a"))
    # The pointer is somewhere on the picture, never off it.
    with pytest.raises(ValidationError):
        BROWSER_INPUT.validate_python({"type": "pointer", "kind": "move", "x": 1.2, "y": 0})
    assert BROWSER_INPUT.validate_python({"type": "close", "id": "t1"}) == CloseTab(id="t1")
    assert BROWSER_INPUT.validate_python({"type": "seen"}) == Seen()
    assert BROWSER_INPUT.validate_python({"type": "answer", "accept": True}) == Answer(accept=True)
    with pytest.raises(ValidationError):
        BROWSER_INPUT.validate_python({"type": "pick", "option": -1})
    assert BROWSER_INPUT.validate_python({"type": "sign_in"}) == SignIn()
    # A room with no size is no room: a hidden view has none to say.
    room = {"type": "room", "width": 700, "height": 400}
    assert BROWSER_INPUT.validate_python(room) == Room(width=700, height=400)
    with pytest.raises(ValidationError):
        BROWSER_INPUT.validate_python(room | {"width": 0})
    assert BROWSER_INPUT.validate_python({"type": "open"}) == OpenTab()
    said = {"BrowserState", "BrowserClipboard", "BrowserList", "BrowserCursor"}
    assert said | {"BrowserInput"} <= schema()["$defs"].keys()


def test_a_key_carries_what_it_edits_and_only_what_a_page_knows_how_to() -> None:
    copy = {"type": "key", "kind": "down", "key": "c", "modifiers": 4, "commands": ["copy"]}
    assert BROWSER_INPUT.validate_python(copy) == Key(
        kind="down", key="c", modifiers=4, commands=["copy"]
    )
    with pytest.raises(ValidationError):
        BROWSER_INPUT.validate_python(copy | {"commands": ["deleteEverything"]})
    told = BrowserClipboard(text="The Bonnie situation").model_dump_json()
    assert '"type":"clipboard"' in told
    assert '"type":"state"' in BrowserState(tabs=[], tab="", control=False).model_dump_json()


def test_a_terminal_is_sized_and_given_one_line_to_leave_at_its_prompt() -> None:
    assert TERMINAL_INPUT.validate_python({"type": "resize", "cols": 80, "rows": 24}) == (
        TerminalSize(cols=80, rows=24)
    )
    asked = TERMINAL_INPUT.validate_python({"type": "command", "command": "sudo apt install jq"})
    assert asked == TerminalCommand(command="sudo apt install jq")
    # A second line would run the first: whatever is left at the prompt waits for its key.
    for broken in ("ls\nrm -rf ~", "ls\r", ""):
        with pytest.raises(ValidationError):
            TERMINAL_INPUT.validate_python({"type": "command", "command": broken})
    with pytest.raises(ValidationError):
        TERMINAL_INPUT.validate_python({"type": "resize", "cols": 0, "rows": 24})
    assert {"TerminalInput", "TerminalWritten"} <= schema()["$defs"].keys()


def test_analytics_are_tables_whose_counts_never_go_below_zero() -> None:
    tokens = {"input": 3, "output": 90, "cache_read": 4000, "cache_write": 700}
    analytics = Analytics.model_validate(
        {
            "generated_at": 1795365000.0,
            "sessions": [{"id": "s1", "project": "car", "title": "Clean it", "job": False}],
            "turns": [
                {
                    "session": "s1",
                    "project": "car",
                    "model": "claude-opus-5-5",
                    "at": 1795361400.5,
                    "seconds": 42.0,
                    "outcome": "completed",
                    "tools": 7,
                    "sender": "person",
                }
            ],
            "tokens": [
                {
                    "hour": 1795359600,
                    "project": "car",
                    "model": "claude-opus-5-5",
                    "replies": 12,
                    "tokens": tokens,
                }
            ],
            "tools": [
                {"hour": 1795359600, "project": "car", "tool": "Bash", "calls": 5, "errors": 1}
            ],
            "files": [
                {"hour": 1795359600, "project": "car", "extension": "py", "written": 1, "edited": 3}
            ],
            "commits": [
                {
                    "hour": 1795359600,
                    "project": "car",
                    "wolf": True,
                    "commits": 2,
                    "added": 40,
                    "removed": 9,
                }
            ],
            "pulls": [
                {
                    "session": "s1",
                    "project": "car",
                    "at": 1795362000.0,
                    "url": "https://github.com/o/car/pull/7",
                }
            ],
        }
    )
    assert analytics.tokens[0].tokens.cache_read == 4000
    with pytest.raises(ValidationError):
        Tokens.model_validate(tokens | {"output": -1})


def test_a_machine_reading_counts_cores_beyond_one_and_shares_never_past_whole() -> None:
    blender = {"pid": 4242, "name": "blender", "command": "blender -b car.blend -a", "user": "wolf"}
    cpu = {"model": "Ryzen", "used": 0.5, "cores": [0.9, 0.1], "load": [1.0, 0.8, 0.5]}
    reading = {
        "at": 1795365000.0,
        "uptime": 86400.0,
        "cpu": cpu,
        "memory": {"total": 16, "available": 8, "cached": 4, "swap_total": 4, "swap_used": 0},
        "gpus": [],
        "disks": [{"path": "/", "total": 10, "used": 5, "roles": ["projects", "data"]}],
        "traffic": {"received": 1.5, "sent": 0, "read": 0, "written": 0},
        "process_count": 1,
        "processes": [blender | {"cpu": 3.8, "memory": 2**31, "gpu": 0.7, "session": "s1"}],
        "sessions": [
            {"session": "s1", "processes": 1, "cpu": 3.8, "memory": 2**31, "busiest": "blender"}
        ],
    }
    parsed = MachineReading.model_validate(reading)
    assert parsed.processes[0].cpu == 3.8
    assert MachineReading.model_validate_json(parsed.model_dump_json()) == parsed
    with pytest.raises(ValidationError):
        MachineReading.model_validate(reading | {"cpu": cpu | {"used": 1.2}})
    assert "MachineReading" in schema()["$defs"]
