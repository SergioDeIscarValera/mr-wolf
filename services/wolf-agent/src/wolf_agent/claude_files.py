"""Files to and from a Claude session: what the person attaches, and what the agent hands back."""

import asyncio
import base64
import binascii
import mimetypes
import shutil
import tempfile
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk

from wolf_contracts import engine as wire

# The largest file that goes either way.
LIMIT = 25 * 1024 * 1024
# The largest image the model is shown directly. A larger one is still there as a file.
SHOWN = 4 * 1024 * 1024
SEND = "send_file"


class Inbox:
    """Where the files a person attaches are put for the agent: a directory of the session's
    own, outside any project, gone when the session closes."""

    def __init__(self) -> None:
        self._directory: Path | None = None

    def take(self, media: wire.Media) -> Path | None:
        """Writes the file down and says where. None when its bytes cannot be read."""
        try:
            data = base64.b64decode(media.data or "", validate=True)
        except binascii.Error:
            return None
        if not data or len(data) > LIMIT:
            return None
        if self._directory is None:
            self._directory = Path(tempfile.mkdtemp(prefix="wolf-attached-"))
        # Only the last part of the name: nothing a person types picks the directory.
        name = Path(media.name).name or f"file{mimetypes.guess_extension(media.mime) or ''}"
        target = self._directory / name
        count = 1
        while target.exists():
            target = self._directory / f"{Path(name).stem}-{count}{Path(name).suffix}"
            count += 1
        target.write_bytes(data)
        return target

    def close(self) -> None:
        if self._directory is not None:
            shutil.rmtree(self._directory, ignore_errors=True)


def message(prompt: wire.Prompt, inbox: Inbox) -> str | AsyncIterator[dict[str, Any]]:
    """The prompt as the CLI takes it: plain, or with its files named and its images shown."""
    taken = [(path, media) for media in prompt.media if (path := inbox.take(media)) is not None]
    if not taken:
        return prompt.text
    listed = "\n".join(f"- {path} ({media.mime})" for path, media in taken)
    content: list[dict[str, Any]] = [
        {"type": "text", "text": f"{prompt.text}\n\nFiles attached to this message:\n{listed}"}
    ]
    for _, media in taken:
        if media.mime.startswith("image/") and len(media.data or "") * 3 // 4 <= SHOWN:
            source = {"type": "base64", "media_type": media.mime, "data": media.data}
            content.append({"type": "image", "source": source})

    async def one() -> AsyncIterator[dict[str, Any]]:
        yield {
            "type": "user",
            "message": {"role": "user", "content": content},
            "parent_tool_use_id": None,
            "session_id": "default",
        }

    return one()


def _pick(cwd: Path, asked: str) -> wire.Media | str:
    """The file the agent named, ready to hand over, or why it cannot be."""
    path = Path(asked).expanduser()
    path = path if path.is_absolute() else cwd / path
    if not path.is_file():
        return f"There is no file at {path}."
    size = path.stat().st_size
    if size > LIMIT:
        return f"{path.name} is {size} bytes and the most is {LIMIT}."
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    data = base64.b64encode(path.read_bytes()).decode()
    return wire.Media(mime=mime, name=path.name, size=size, data=data)


def sender(cwd: Path, emit: Callable[[wire.Event], None]) -> sdk.SdkMcpTool[Any]:
    """A tool for the agent to hand the person a file: it appears in their chat."""

    @sdk.tool(
        SEND,
        "Hand a file on this machine to the person you work for. It appears in their chat, "
        "where they can see it, play it or download it. Use it for anything you made or found "
        "that they asked to have: a document, an image, a sound, a film, an archive.",
        {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The file, absolute or from the project.",
                },
                "note": {"type": "string", "description": "A few words on what it is."},
            },
            "required": ["path"],
        },
    )
    async def send_file(arguments: dict[str, Any]) -> dict[str, Any]:
        picked = await asyncio.to_thread(_pick, cwd, str(arguments["path"]))
        if isinstance(picked, str):
            return {"content": [{"type": "text", "text": picked}], "is_error": True}
        emit(wire.MediaShared(media=[picked], note=str(arguments.get("note") or "")))
        return {"content": [{"type": "text", "text": f"{picked.name} is in their chat."}]}

    return send_file


def outbox(cwd: Path, emit: Callable[[wire.Event], None]) -> sdk.McpSdkServerConfig:
    return sdk.create_sdk_mcp_server("wolf", tools=[sender(cwd, emit)])
