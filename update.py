"""Her version, new versions, and starting together with the computer."""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
MESSAGES = ("about", "check_updates", "update", "autostart", "restart")         # what her windows can ask for


def version() -> str:
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def about() -> dict:
    """newer: the version she can be updated to, "" when there is none. state: what is going on, in words for the user."""
    return {"version": version(), "newer": "", "notes": "", "state": "", "autostart": False, "developer": os.path.isdir(os.path.join(HERE, ".git")), "folder": HERE}


def message(engine, msg: dict):
    """One of MESSAGES from a window. The answer goes to every window as "about"."""
    engine._emit("about", about())
