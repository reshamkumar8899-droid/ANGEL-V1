"""Everything the user can choose. Each choice is one line in .env, and the settings window (web/settings.html) shows the rows below."""

import os
import re
import sys
from dataclasses import dataclass

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


@dataclass
class Row:
    name: str                       # the line in .env
    page: str                       # the page of the settings window: "you", "voice", "hearing", "brain", "looks", "computer" or "privacy"
    kind: str                       # "switch" (on or off), "choice", "text" or "secret" (the window only hears whether there is one)
    label: str
    help: str = ""
    default: str = ""
    choices: object = ()            # ((value, label), ...), or a function that gives them
    clean: object = None            # clean(value) gives the value to keep, or raises ValueError("what is wrong, in words for the user")
    apply: object = None            # apply(engine, value) makes it count at once. Without it she has to be started again


ROWS = [
    Row("CALL_ME", "you", "text", "What should Angel call you?", "Leave it empty and she uses no name.", "Daddy",
        clean=lambda value: re.sub(r"\s+", " ", value).strip()[:30], apply=lambda engine, value: None),
    Row("CHATTY", "you", "switch", "Talks by herself", "Now and then she says something when you haven't talked for a while.", "on",
        apply=lambda engine, value: setattr(engine, "_chatty", value == "on")),
    Row("SPEAK", "voice", "switch", "Talks out loud", "Off: her words are only in her speech bubble.", "on", apply=lambda engine, value: value == "on" or engine.hush()),
    Row("LISTEN", "hearing", "switch", 'Listens for "Angel"', "Off: she only hears you when you press the microphone or hold the talk key.", "on",
        apply=lambda engine, value: engine.listen(value == "on")),
    Row("SIZE", "looks", "choice", "Her size", "", "Medium", (("Small", "Small"), ("Medium", "Medium"), ("Large", "Large")), apply=lambda engine, value: None),
]
ROWS.append(Row("UPDATES", "computer", "switch", "Looks for new versions once a day", "She only asks GitHub for the newest version number. Nothing about you or your computer is sent. She never changes without your yes.", "on",
                apply=lambda engine, value: None))
if os.name == "nt" or sys.platform == "darwin":                          # Linux has nothing for it
    ROWS.append(Row("PRIVATE_WINDOW", "privacy", "switch", "Hide her from screen sharing and recordings",
                    "In a call or a recording nobody sees her or her words. Your own screenshots don't show her either.", "off", apply=lambda engine, value: None))


def row(name: str) -> Row:
    return next(r for r in ROWS if r.name == name)


def value(name: str) -> str:
    return os.getenv(name, row(name).default).strip()


def on(name: str) -> bool:
    return value(name).lower() == "on"


def save(name: str, text: str):
    """Write one setting to .env and keep everything else in it."""
    try:
        with open(ENV_PATH, encoding="utf-8", newline="") as f:
            old = f.read()
    except OSError:
        old = ""
    end = "\r\n" if "\r\n" in old else "\n"
    lines = [line for line in old.splitlines() if not re.match(rf"\s*{name}\s*=", line)]
    while lines and not lines[-1].strip():
        lines.pop()
    with open(ENV_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(end.join([*lines, f"{name}={text}", ""]))
    os.environ[name] = text


def chosen() -> dict:
    """What her window needs to know"""
    return {name: value(name) for name in ("CALL_ME", "CHATTY", "SPEAK", "LISTEN", "SIZE")}


def view(engine) -> dict:
    """For the settings window: every row with what is chosen now. A secret itself never leaves this program."""
    rows = []
    for r in ROWS:
        now = value(r.name)
        rows.append({"name": r.name, "page": r.page, "kind": r.kind, "label": r.label, "help": r.help,
                     "value": "on" if r.kind == "secret" and now else now, "choices": list(r.choices() if callable(r.choices) else r.choices)})
    return {"type": "settings", "rows": rows}


def change(engine, name: str, text: str):
    """The user chose something: keep it, make it count, and tell every window."""
    try:
        r = row(name)
        text = str(text)
        if "\n" in text or "\r" in text or len(text) > 500:
            raise ValueError("That is too long.")
        if r.clean:
            text = r.clean(text)
        elif r.kind == "switch" and text not in ("on", "off") or r.kind == "choice" and text not in [c[0] for c in (r.choices() if callable(r.choices) else r.choices)]:
            raise ValueError("That isn't one of the choices.")
        save(name, text)
        if r.apply:
            r.apply(engine, text)
        engine._emit("setting", {"name": name, "value": "on" if r.kind == "secret" and text else text, "error": "", "again": not r.apply})
    except StopIteration:
        print(f"[Angel] No such setting: {str(name)[:40]}")
    except (ValueError, OSError) as e:
        engine._emit("setting", {"name": name, "value": "on" if r.kind == "secret" and value(name) else value(name), "error": str(e), "again": False})


def answer(angel, message: str):
    """What she says to a message about her settings ("call me Sam"), or None. `angel` is the AngelEngine."""
    return None
