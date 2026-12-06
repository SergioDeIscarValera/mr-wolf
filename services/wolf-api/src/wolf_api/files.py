"""Files the API keeps whole: never half written."""

from pathlib import Path


def write_whole(path: Path, text: str) -> None:
    """Written beside the file and moved over it: a crash leaves the old one or the new."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    fresh.write_text(text)
    fresh.replace(path)
