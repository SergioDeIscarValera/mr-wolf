"""The voice sessions speak in, as instructions for an engine."""

from importlib.resources import files

WOLFE = files(__package__).joinpath("wolfe.md").read_text(encoding="utf-8")
