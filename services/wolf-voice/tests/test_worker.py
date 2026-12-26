import io

from wolf_voice.frames import ANSWERED, ASKED, serve
from wolf_voice.worker import spellable

LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz-3ñ")


def test_a_word_the_model_has_no_letters_for_does_not_silence_the_rest() -> None:
    words = ["worktree", "c++", "3ds-remote", "", " ", "año nuevo", "pull request"]
    assert spellable(words, LETTERS) == ["worktree", "3ds-remote", "año nuevo", "pull request"]


def test_each_frame_is_answered_in_turn_until_the_input_ends() -> None:
    asked = [(b"wolf\ncar", b"\x01\x02"), (b"", b"")]
    source = io.BytesIO(b"".join(ASKED.pack(len(w), len(s)) + w + s for w, s in asked))
    sink = io.BytesIO()
    serve(lambda words, sound: f"{len(sound)} ñ {words!r}".encode(), source, sink)
    replies = ["2 ñ b'wolf\\ncar'".encode(), "0 ñ b''".encode()]
    assert sink.getvalue() == b"".join(ANSWERED.pack(len(one)) + one for one in replies)
