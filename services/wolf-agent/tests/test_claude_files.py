import base64
from pathlib import Path
from typing import Any

from wolf_agent.claude_files import Inbox, message, sender
from wolf_contracts import engine as wire

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def media(name: str, mime: str, data: bytes = PNG) -> wire.Media:
    return wire.Media(mime=mime, name=name, size=len(data), data=base64.b64encode(data).decode())


async def test_a_prompt_without_files_is_its_text_under_the_uuid_its_turn_will_name() -> None:
    said = message(wire.Prompt(text="Clean the car."), Inbox(), "u1")
    assert (said["uuid"], said["message"]["content"]) == ("u1", "Clean the car.")


async def test_attached_files_are_written_down_named_and_images_shown() -> None:
    inbox = Inbox()
    prompt = wire.Prompt(
        text="What are these?",
        media=[media("shot.png", "image/png"), media("notes.pdf", "application/pdf", b"%PDF-1.7")],
    )
    only: Any = message(prompt, inbox, "u1")
    text, *shown = only["message"]["content"]
    paths = [
        Path(line[2:].split(" (")[0]) for line in text["text"].splitlines() if line[:2] == "- "
    ]
    assert text["text"].startswith("What are these?\n\nFiles attached to this message:\n")
    assert [path.name for path in paths] == ["shot.png", "notes.pdf"]
    assert (paths[0].read_bytes(), paths[1].read_bytes()) == (PNG, b"%PDF-1.7")
    # The image goes to the model as an image too. The document only as a file to open.
    assert [(block["type"], block["source"]["media_type"]) for block in shown] == [
        ("image", "image/png")
    ]
    inbox.close()
    assert not paths[0].exists()


async def test_a_name_cannot_leave_the_folder_and_two_alike_do_not_collide() -> None:
    inbox = Inbox()
    first = inbox.take(media("../../etc/passwd", "text/plain", b"a"))
    second = inbox.take(media("passwd", "text/plain", b"b"))
    assert first is not None and second is not None
    assert first.parent == second.parent and first.name == "passwd" and second.name == "passwd-1"
    assert inbox.take(wire.Media(mime="image/png", data="not base64!")) is None
    inbox.close()


async def test_the_agent_hands_a_file_over_by_its_path(tmp_path: Path) -> None:
    (tmp_path / "invoice.pdf").write_bytes(b"%PDF-1.7")
    seen: list[wire.Event] = []
    send = sender(tmp_path, seen.append).handler

    done = await send({"path": "invoice.pdf", "note": "The invoice of March."})
    assert "is_error" not in done
    assert seen == [
        wire.MediaShared(
            media=[media("invoice.pdf", "application/pdf", b"%PDF-1.7")],
            note="The invoice of March.",
        )
    ]
    missing = await send({"path": str(tmp_path / "nope.txt")})
    assert missing["is_error"] and len(seen) == 1
