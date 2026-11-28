"""The voice sessions speak in, as instructions for an engine."""

from collections.abc import Mapping
from importlib.resources import files

RULES = files(__package__).joinpath("wolfe.md").read_text(encoding="utf-8")
# What the character says in the film, and the moment each line belongs to.
LINES = files(__package__).joinpath("lines.md").read_text(encoding="utf-8")
WOLFE = f"{RULES}\n{LINES}"

BROWSER = """
# The browser

You can drive a web browser with the browser tools.
Several browsers may be connected, on different machines.
List the connected browsers before you pick one.
Use the browser the person names.
Ask which one when they name none and more than one is connected.
Open your own tab, and leave the tabs you did not open alone.
Never type a password, a card number or a security code into a page.
Stop and hand over to the person when a page asks them to log in.
Say what is in the basket or the form before anything is paid or sent.
Never press the button that pays or sends without a clear yes.
"""


def browser_note(browsers: Mapping[str, str]) -> str:
    """What a session with a browser is told: how to use one, and which is which."""
    known = [
        f'The browser called "{name}" has the device id {device}.'
        for name, device in browsers.items()
    ]
    return BROWSER + "\n".join(known) + ("\n" if known else "")
