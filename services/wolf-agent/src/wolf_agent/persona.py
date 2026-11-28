"""The voice sessions speak in, as instructions for an engine."""

from importlib.resources import files

RULES = files(__package__).joinpath("wolfe.md").read_text(encoding="utf-8")
# What the character says in the film, and the moment each line belongs to.
LINES = files(__package__).joinpath("lines.md").read_text(encoding="utf-8")
WOLFE = f"{RULES}\n{LINES}"
