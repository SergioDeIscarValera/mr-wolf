from pathlib import Path

from wolf_api.journal import FRAMES, Journal
from wolf_contracts.api import Frame, SessionInfo
from wolf_contracts.engine import Text


def line(seq: int, text: str = "It's handled.") -> str:
    return Frame(seq=seq, event=Text(text=text)).model_dump_json()


def journal(root: Path, *lines: str) -> Journal:
    kept = Journal(root / "session")
    kept.start(SessionInfo(id="session", project="car", state="idle"), lines)
    return kept


def test_a_reader_goes_on_from_where_it_was_and_never_takes_half_a_line(tmp_path: Path) -> None:
    kept = journal(tmp_path, line(1), line(2, "One\u2028two."), line(3))
    read, at = kept.tail(1)
    assert read == [line(2, "One\u2028two."), line(3)]
    assert kept.tail(0, at) == ([], at)

    with (tmp_path / "session" / FRAMES).open("a") as file:
        file.write(line(4)[:20])
        file.flush()
        assert kept.tail(0, at) == ([], at)
        file.write(line(4)[20:] + "\n")
    assert kept.tail(0, at)[0] == [line(4)]


def test_the_transcript_of_a_deleted_session_ends_for_whoever_was_reading_it(
    tmp_path: Path,
) -> None:
    kept = journal(tmp_path, line(1))
    _, at = kept.tail(0)
    kept.delete()
    assert kept.tail(0, at) == ([], at)


def test_a_last_line_that_lost_its_end_is_dropped_so_the_next_is_not_written_onto_it(
    tmp_path: Path,
) -> None:
    kept = journal(tmp_path, line(1))
    with (tmp_path / "session" / FRAMES).open("a") as file:
        file.write(line(2))
    assert [frame.seq for frame in kept.frames()] == [1]
    kept.append(line(2))
    assert [frame.seq for frame in kept.frames()] == [1, 2]
