"""The voice sessions speak in, as instructions for an engine."""

from importlib.resources import files

from wolf_agent.engine import Browser

RULES = files(__package__).joinpath("wolfe.md").read_text(encoding="utf-8")
# What the character says in the film, and the moment each line belongs to.
LINES = files(__package__).joinpath("lines.md").read_text(encoding="utf-8")
WOLFE = f"{RULES}\n{LINES}"
# Who answers a call: the same man, with a fraction of the words, for they are read at each turn.
CALLER = files(__package__).joinpath("caller.md").read_text(encoding="utf-8")

BROWSER = """
# The browser

You can drive a web browser with the browser tools.
Open your own tab, and leave the tabs you did not open alone.
Close the tabs you opened once the job on the web is done.
Never type a password, a card number or a security code into a page.
Stop and hand over to the person when a page asks them to log in.
Say what is in the basket or the form before anything is paid or sent.
Never press the button that pays or sends without a clear yes.
"""
TERMINAL = """
# The terminal

The person has a terminal on this machine, beside the chat.
Some steps are theirs alone: sudo, a password, a security key, a login typed in a terminal.
Do not try those yourself: hand them the command with suggest_command.
Give the exact command on one line, ready to run, and say what it does.
You do not see what it prints: ask them to send it to you if you need it.
"""
TEMPORARY = """
# This chat

This chat is temporary, and the exception to the rest: it has no project.
Your directory was made for it, empty, and nobody else uses it.
Once the person leaves the chat, it and that directory are erased for good.
A restart of the server erases them too, and nobody can bring them back.
What you change outside that directory stays changed.
Hand over what the person must keep, or save it where they tell you.
You cannot schedule a job from here: it would have no project to run in.
"""
# For a session held to one browser, with its name and the id of its device.
OWN = """Your browser is the one called "{name}", device id {device}.
Select it with select_browser before any other browser tool.
It may have just been opened: if it is not connected yet, wait a few seconds and select it again.
You cannot drive any other browser, whoever asks.
The person can watch that browser and take it over from their chat.
"""
ANY = """Several browsers may be connected, on different machines.
List the connected browsers before you pick one, and use the one the person names.
"""


def browser_note(browser: Browser) -> str:
    """What a session with a browser is told: how to use one, and which one is its own."""
    if not browser.device:
        return BROWSER + ANY
    return BROWSER + OWN.format(name=browser.name, device=browser.device)
