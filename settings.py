"""Everything the user can choose. Each choice is one line in .env, and the settings window (web/settings.html) shows the rows below.
Also here: what she answers to "call me Sam" or "talk slower", and the messages of the settings window (the longer ones are in panel.py)."""

import os
import re
import threading
from dataclasses import dataclass

import languages
import soul

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
_writing = threading.RLock()


@dataclass
class Row:
    name: str                       # the line in .env
    page: str                       # the page of the settings window: "you", "voice", "hearing", "brain", "looks", "computer", "privacy" or "activity"
    kind: str                       # "switch" (on or off), "choice", "text", "secret" (the window only hears whether there is one), "range" (a number) or "languages"
    label: str
    help: object = ""               # one plain sentence, or a function that gives it
    default: str = ""
    choices: object = ()            # ((value, label), ...), or a function that gives them. ((value, label, "a word about it"), ...) also works. For "range": (lowest, highest, step, unit)
    clean: object = None            # clean(value) gives the value to keep, or raises ValueError("what is wrong, in words for the user")
    apply: object = None            # apply(engine, value) makes it count at once. Without it she has to be started again
    group: str = ""                 # rows with the same group stand together under this heading
    valid: str = ""                 # a pattern for values that are fine although they aren't among the choices
    when: tuple = ()                # ("OTHER_ROW", "value"): only shown while that one is chosen
    shown: object = True            # False, or a function that says so: not in the window


# ── What can be chosen ────────────────────────────────────
WOMEN = (("en-US-AvaMultilingualNeural", "Ava", "bright and expressive"), ("en-US-EmmaMultilingualNeural", "Emma", "cheerful and clear"))
MEN = (("en-US-AndrewMultilingualNeural", "Andrew", "warm and confident"), ("en-US-BrianMultilingualNeural", "Brian", "relaxed and sincere"), ("en-AU-WilliamMultilingualNeural", "William", "friendly, a little Australian"))
MODEL = "gemma3:4b"


def _voices():
    known = [*WOMEN, *MEN]
    now = value("ANGEL_VOICE")
    return known if now in [v[0] for v in known] else [*known, (now, re.sub(r"^\w+-\w+-|(?:Multilingual)?Neural$", "", now), "your own choice")]


def _backends():
    return (("local", "The free one on this computer"), ("openai", "Another AI service"), *([("gemini", "Google Gemini, from your .env file")] if value("LLM_BACKEND") == "gemini" else []))


def _with(name, some, note):
    """The choices, and what is chosen now when it isn't among them"""
    now = value(name)
    return some if not now or now in [c[0] for c in some] else [*some, (now, f"{now} ({note})")]


def _microphones():
    import ears
    return _with("MICROPHONE", [("", "The one my computer uses"), *((name, name) for name in ears.microphones())], "not plugged in")


def _models():
    import panel
    return _with("LOCAL_MODEL", [(name, name) for name in panel.models()], "not downloaded")


def _address(text: str) -> str:
    text = text.strip().rstrip("/")
    if text and not re.fullmatch(r"https?://[^\s/$?#]+\.?[^\s]*", text, re.I):
        raise ValueError("Start with http:// or https://, like http://127.0.0.1:1234/v1")
    return re.sub(r"/chat/completions$", "", text)


def _key(text: str) -> str:
    text = text.strip()
    if text and not re.fullmatch(r"[\x21-\x7e]{8,300}", text):
        raise ValueError("That doesn't look like a key. Copy it once more, without spaces.")
    return text


def _eleven_key(text: str) -> str:
    text = _key(text)
    if text:
        import panel
        panel.eleven_voices(text)               # raises when ElevenLabs doesn't know it
    return text


def _name(text: str) -> str:
    return re.sub(r"[\s\x00-\x1f\x7f]+", " ", text).strip()[:30]


def _codes(text: str) -> str:
    """'hi,ur' -> 'hi,ur,en'. English is always one of them: her name and many orders are English."""
    codes = [c for c in dict.fromkeys(re.split(r"[\s,]+", text.lower())) if c in languages.CODES.values()]
    if text.strip() not in ("", "auto") and not codes:
        raise ValueError("I don't know that language yet.")
    return ",".join(codes if not codes or "en" in codes else [*codes, "en"]) or "auto"


def language_names() -> list:
    """[(code, name)] for the window, each code once"""
    return sorted({code: name.title() for name, code in reversed(languages.CODES.items())}.items(), key=lambda x: x[1])


def talk_key() -> str:
    if os.name == "nt":
        return "Ctrl+Space"
    import desk
    return desk.TALK_KEY


def _no_apply(engine, value):
    """Read again every time it is used"""


ROWS = [
    Row("CALL_ME", "you", "text", "What should Angel call you?", "Leave it empty and she uses no name.", "Daddy", clean=_name, apply=lambda engine, value: engine.new_lines()),
    Row("MANNER", "you", "choice", "Her manner", "How she talks to you, in every language.", "playful",
        (("playful", "Playful", "teases, giggles, pouts a little"), ("calm", "Calm", "gentle, no teasing"), ("professional", "Professional", "short and polite, no emoji, no small talk")),
        apply=lambda engine, value: engine.new_lines()),
    Row("CHATTY", "you", "switch", "Talks by herself", lambda: "Now and then she says something when you haven't talked for a while." + (" In the professional manner she doesn't." if soul.manner() == "professional" else ""), "on",
        apply=lambda engine, value: setattr(engine, "_chatty", value == "on")),

    Row("SPEAK", "voice", "switch", "Talks out loud", "Off: her words are only in her speech bubble.", "on", apply=lambda engine, value: value == "on" or engine.hush()),
    Row("ANGEL_VOICE", "voice", "choice", "Her voice", "Each of them speaks every language. They come from Microsoft and need the internet.", WOMEN[0][0], _voices,
        valid=r"[a-z]{2,3}-[A-Za-z-]+-\w+Neural", apply=lambda engine, value: engine.new_lines()),
    Row("VOICE_SPEED", "voice", "range", "Speed", "", "0", (-40, 40, 5, "%"), apply=lambda engine, value: engine.new_lines()),
    Row("VOICE_PITCH", "voice", "range", "Pitch", "Lower or higher.", "0", (-40, 40, 5, ""), apply=lambda engine, value: engine.new_lines()),
    Row("VOICE_VOLUME", "voice", "range", "Volume", "Only her voice. Your music and films stay as they are.", "100", (10, 100, 5, "%"), apply=_no_apply),
    Row("ELEVENLABS_API_KEY", "voice", "secret", "ElevenLabs key", "Very lifelike voices, with an account of your own at elevenlabs.io. What she says out loud then goes to ElevenLabs instead of Microsoft.",
        clean=_eleven_key, apply=lambda engine, value: engine.use_eleven(), group="ElevenLabs"),
    Row("ELEVENLABS_VOICE", "voice", "choice", "ElevenLabs voice", "", "21m00Tcm4TlvDq8ikWAM", lambda: __import__("panel").eleven_choices(), valid=r"[A-Za-z0-9]{10,40}", apply=_no_apply,
        group="ElevenLabs", when=("ELEVENLABS_API_KEY", "on")),

    Row("LISTEN", "hearing", "switch", 'Listens for "Angel"', lambda: "Off: she only hears you when you press the microphone" + (f" or hold {talk_key()}." if talk_key() else "."), "on",
        apply=lambda engine, value: engine.listen(value == "on")),
    Row("MICROPHONE", "hearing", "choice", "Microphone", "", "", _microphones, valid=r".{0,200}", apply=lambda engine, value: engine._ears and engine._ears.use(value)),
    Row("SPEECH_LANGUAGE", "hearing", "languages", "Languages you speak to her", "She understands every language by herself. If she often mixes them up, choose yours.", "auto", language_names,
        clean=_codes, apply=lambda engine, value: engine._ears and hasattr(engine._ears, "write") and engine._ears.write.listen_in(value)),
    Row("TALK_KEY", "hearing", "switch", "Hold a key to talk", lambda: f"Hold {talk_key()} in any program, talk, and let go. Switch it off if you need these keys for something else.", "on",
        apply=_no_apply, shown=lambda: bool(talk_key())),
    Row("WHISPER_MODEL", "hearing", "choice", "Her ears", "Bigger ears understand more, above all outside English, but they need a faster computer. They are downloaded once and work without internet.", "",
        (("", "Automatic", "what fits this computer"), ("base", "Small", "150 MB, quick on every computer, fine for English"), ("small", "Medium", "500 MB, better, about 2 seconds a sentence"),
         ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", "Big", "1.6 GB, best. Slow without an NVIDIA graphics card")),
        valid=r"[\w.-]+(?:/[\w.-]+)?", apply=lambda engine, value: engine.other_ears()),

    Row("LUNA", "brain", "switch", "Use Luna", "GPT-6 Luna through your own ChatGPT app, no key needed. Your questions go to OpenAI, and for jobs on the screen also the names and texts in that window.", "off",
        apply=lambda engine, value: engine.use_luna(value == "on"), group="Smart brain: Luna"),
    Row("LUNA_EYES", "brain", "switch", "Luna may see", "During a job on the screen she also gets a picture of that one window, never the rest, and never password boxes, password managers or private browser windows.", "off",
        apply=lambda engine, value: engine.use_eyes(value == "on"), group="Smart brain: Luna", when=("LUNA", "on")),
    Row("LLM_BACKEND", "brain", "choice", "When Luna is off or resting, use", "", "local", _backends, valid="local|openai|gemini", apply=lambda engine, value: engine.use_backend(), group="Backup brain"),
    Row("LOCAL_MODEL", "brain", "choice", "Free model", "Runs in Ollama on this computer. Nothing you ask leaves it.", MODEL, _models, valid=r"[\w./:-]{1,120}", apply=lambda engine, value: engine.use_backend(),
        group="Backup brain", when=("LLM_BACKEND", "local")),
    Row("OPENAI_BASE_URL", "brain", "text", "Address", "Of any service that speaks the language of OpenAI, such as LM Studio on this computer. Your questions go to this address.", "", ("http://127.0.0.1:1234/v1",),
        clean=_address, apply=lambda engine, value: engine.use_backend(), group="Backup brain", when=("LLM_BACKEND", "openai")),
    Row("OPENAI_API_KEY", "brain", "secret", "Key", "Leave it empty for a service on your own computer.", clean=_key, apply=lambda engine, value: engine.use_backend(), group="Backup brain", when=("LLM_BACKEND", "openai")),
    Row("OPENAI_MODEL", "brain", "text", "Model", "The name of the model, as the service writes it.", "gpt-4o-mini", clean=lambda value: _name(value * (len(value) <= 30)) or value.strip()[:120], apply=lambda engine, value: engine.use_backend(),
        group="Backup brain", when=("LLM_BACKEND", "openai")),

    Row("SIZE", "looks", "choice", "Her size", "", "Medium", (("Small", "Small"), ("Medium", "Medium"), ("Large", "Large")), apply=_no_apply),

    Row("KEEP_JOBS", "activity", "switch", "Remember what she did", "The last 500 jobs, only on this computer. Off: nothing new is written down.", "on", apply=_no_apply),
    Row("WELCOMED", "you", "text", "Has seen the welcome", shown=False, apply=_no_apply),
]


def row(name: str) -> Row:
    return next(r for r in ROWS if r.name == name)


def _choices(r: Row) -> list:
    return list(r.choices() if callable(r.choices) else r.choices)


def _sound(r: Row, text: str) -> str:
    """The value when she can use it. What someone wrote into .env by mistake counts as the default."""
    text = text.strip()
    if r.kind == "switch":
        return text.lower() if text.lower() in ("on", "off") else r.default
    if r.kind == "range":
        low, high = r.choices[:2]
        try:
            return str(min(high, max(low, round(float(text)))))
        except (ValueError, OverflowError):
            return r.default
    if r.kind == "languages":
        try:
            return r.clean(text)
        except ValueError:
            return r.default
    if r.kind == "choice":
        known = [] if callable(r.choices) else [c[0] for c in r.choices]
        same = next((k for k in known if k.lower() == text.lower()), None)
        return same if same is not None else text if (r.valid and re.fullmatch(r.valid, text)) or callable(r.choices) and not r.valid else r.default
    return "" if r.kind == "secret" and re.fullmatch(r"your_\w*here", text) else text


def value(name: str) -> str:
    r = row(name)
    return _sound(r, os.getenv(name, r.default))


def on(name: str) -> bool:
    return value(name) == "on"


def number(name: str) -> int:
    return int(value(name))


def save(name: str, text: str):
    """Write one setting to .env and keep everything else in it."""
    with _writing:
        try:
            with open(ENV_PATH, encoding="utf-8", newline="") as f:
                old = f.read()
        except OSError:
            old = ""
        end = "\r\n" if "\r\n" in old else "\n"
        lines = [line for line in old.splitlines() if not re.match(rf"\s*(?:export\s+)?{name}\s*=", line)]
        while lines and not lines[-1].strip():
            lines.pop()
        # "Sam #1" or a key with a $ in it must come back the same
        kept = text if re.fullmatch(r"(?:[^\s'\"#$\\`](?:[^'\"#$\\`\r\n]*[^\s'\"#$\\`])?)?", text) else "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
        with open(ENV_PATH + ".new", "w", encoding="utf-8", newline="") as f:
            f.write(end.join([*lines, f"{name}={kept}", ""]))
        os.replace(ENV_PATH + ".new", ENV_PATH)         # never half a file
        os.environ[name] = text


def chosen() -> dict:
    """What her window needs to know"""
    return {name: value(name) for name in ("CALL_ME", "CHATTY", "SPEAK", "LISTEN", "SIZE", "MANNER", "TALK_KEY")}


def view(engine) -> dict:
    """For the settings window: every row with what is chosen now. A secret itself never leaves this program."""
    rows = []
    for r in ROWS:
        if not (r.shown() if callable(r.shown) else r.shown):
            continue
        now = value(r.name)
        rows.append({"name": r.name, "page": r.page, "kind": r.kind, "label": r.label, "help": r.help() if callable(r.help) else r.help, "group": r.group, "when": list(r.when),
                     "default": "" if r.kind == "secret" else r.default, "value": "on" if r.kind == "secret" and now else now, "choices": _choices(r)})
    return {"type": "settings", "rows": rows, "system": "windows" if os.name == "nt" else "mac" if soul._HERE == "mac" else "linux", "talk_key": talk_key(), "welcome": welcome_due(),
            "own_voice": bool(getattr(engine, "_xtts", None))}


def change(engine, name: str, text: str):
    """The user chose something: keep it, make it count, and tell every window. True when it worked."""
    try:
        r = row(name)
    except StopIteration:
        print(f"[Angel] No such setting: {str(name)[:40]}")
        return False
    try:
        text = str(text)
        if "\n" in text or "\r" in text or "\0" in text or len(text) > 500:
            raise ValueError("That is too long.")
        if r.clean:
            text = r.clean(text)
        elif r.kind == "range":
            if not re.fullmatch(r"-?\d{1,4}", text) or not r.choices[0] <= int(text) <= r.choices[1]:
                raise ValueError(f"Choose a number from {r.choices[0]} to {r.choices[1]}.")
        elif r.kind == "switch" and text not in ("on", "off") or r.kind == "choice" and text not in [c[0] for c in _choices(r)]:
            raise ValueError("That isn't one of the choices.")
        old = value(name)
        try:
            save(name, text)
        except OSError:
            raise ValueError("I can't write my settings file. Is the disk full, or is my folder write-protected?") from None
        if r.apply and text != old:
            r.apply(engine, text)
        elif r.apply and r.kind == "switch":
            r.apply(engine, text)                   # asked twice: make sure it is so
        engine._emit("setting", {"name": name, "value": "on" if r.kind == "secret" and text else text, "error": "", "again": not r.apply})
        return True
    except Exception as e:                          # what apply couldn't do must not end her
        if not isinstance(e, ValueError):
            print(f"[Angel] Setting {name}: {type(e).__name__}: {str(e)[:120]}")
        now = value(name)
        engine._emit("setting", {"name": name, "value": "on" if r.kind == "secret" and now else now, "error": str(e) if isinstance(e, ValueError) else "That didn't work. Try it once more.", "again": False})
        return False


def answer(angel, message: str):
    """What she says to a message about her settings ("call me Sam"), or None. `angel` is the AngelEngine."""
    return None
