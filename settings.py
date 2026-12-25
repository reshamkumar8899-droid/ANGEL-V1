"""Everything the user can choose. Each choice is one line in .env, and the settings window (web/settings.html) shows the rows below.
Also here: what she answers to "call me Sam" or "talk slower", and the messages of the settings window (the longer ones are in panel.py)."""

import os
import re
import sys
import threading
from dataclasses import dataclass

import languages
import soul
import starting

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
MEN = (("en-US-BrianMultilingualNeural", "Brian", "relaxed and sincere"), ("en-AU-WilliamMultilingualNeural", "William", "friendly, a little Australian"))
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
    host = re.match(r"(?i)http://(?:[^/@]*@)?(\[[^\]]*\]|[^/:]*)", text)
    if host and not re.fullmatch(r"\[.*\]|[\d.]+|[^.]+|.+\.(?:local|lan|home|internal|localhost|home\.arpa)", host[1], re.I):
        raise ValueError("Start with https:// here. With http:// everybody on the way could read your key and your questions.")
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
    Row("PLACE", "you", "text", "Your city", "For the weather. Only the name of the city goes to open-meteo.com.",
        clean=lambda value: re.sub(r"\s+", " ", value).strip()[:80], apply=lambda engine, value: None),
    Row("DEGREES", "you", "choice", "Temperature", "", "Auto", (("Auto", "Like my computer"), ("C", "Celsius (°C)"), ("F", "Fahrenheit (°F)")), apply=lambda engine, value: None),

    Row("SPEAK", "voice", "switch", "Talks out loud", "Off: her words are only in her speech bubble.", "on", apply=lambda engine, value: value == "on" or engine.hush()),
    Row("ANGEL_VOICE", "voice", "choice", "Her voice", "Each of them speaks most languages. They come from Microsoft and need the internet.", WOMEN[0][0], _voices,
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
    Row("OPENAI_MODEL", "brain", "text", "Model", "The name of the model, as the service writes it.", "gpt-4o-mini", clean=lambda value: value.strip()[:120], apply=lambda engine, value: engine.use_backend(),
        group="Backup brain", when=("LLM_BACKEND", "openai")),

    Row("SIZE", "looks", "choice", "Her size", "", "Medium", tuple((s, s) for s in ("Tiny", "Small", "Medium", "Large", "Extra large")), apply=_no_apply),
    Row("AVATAR", "looks", "choice", "Who she is", "Drop a .vrm file on her or on this window, and she can wear it. It stays on this computer.", "Angel", lambda: __import__("looks").avatars(), apply=_no_apply),
    Row("THEME", "looks", "choice", "Colors", "Of this window, her speech bubble and her board.", "system", (("system", "Like the system"), ("dark", "Dark"), ("light", "Light")), apply=_no_apply),
    Row("TEXT_SIZE", "looks", "choice", "Text size", "In her speech bubble and on her board.", "normal", (("normal", "Normal"), ("large", "Large"), ("larger", "Larger")), apply=_no_apply),

    Row("KEEP_JOBS", "activity", "switch", "Remember what she did", "The last 500 jobs, only on this computer. Off: nothing new is written down.", "on", apply=_no_apply),
    Row("WELCOMED", "you", "text", "Has seen the welcome", shown=False, apply=_no_apply),
]
ROWS.append(Row("UPDATES", "computer", "switch", "Looks for new versions once a day", "She only asks GitHub for the newest version number. Nothing about you or your computer is sent. She never changes without your yes.", "on",
                apply=lambda engine, value: None))
if os.name == "nt" or sys.platform == "darwin":                          # Linux has nothing for it
    ROWS.append(Row("PRIVATE_WINDOW", "privacy", "switch", "Hide her from screen sharing and recordings",
                    "In a call or a recording nobody sees her or her words. Your own screenshots don't show her either.", "off", apply=lambda engine, value: None))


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
    return _sound(r, starting.KEYS.get(name, os.getenv(name, r.default)))


def on(name: str) -> bool:
    return value(name) == "on"


def number(name: str) -> int:
    return int(value(name))


def only_me(*paths):
    """Other people who use this computer cannot read these files. On Windows the folder of the user already sees to that."""
    for path in paths:
        try:
            if os.name != "nt":
                os.chmod(path, 0o600)
        except OSError:                             # not there yet, or a disk that knows no rights
            pass


def save(name: str, text: str):
    """Write one setting to .env and keep everything else in it."""
    with _writing:
        try:
            with open(ENV_PATH, encoding="utf-8", newline="") as f:
                old = f.read()
        except OSError:
            old = ""
        end = "\r\n" if "\r\n" in old else "\n"
        lines = [line for line in re.split(r"\r\n|\r|\n", old) if not re.match(rf"\s*(?:export\s+)?{name}\s*=", line)]
        while lines and not lines[-1].strip():
            lines.pop()
        # "Sam #1" or a key with a $ in it must come back the same
        kept = text if re.fullmatch(r"(?:[^\s'\"#$\\`](?:[^'\"#$\\`\r\n]*[^\s'\"#$\\`])?)?", text) else "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
        with open(ENV_PATH + ".new", "w", encoding="utf-8", newline="") as f:
            only_me(ENV_PATH + ".new")                  # there can be keys in it
            f.write(end.join([*lines, f"{name}={kept}", ""]))
        os.replace(ENV_PATH + ".new", ENV_PATH)         # never half a file
        if name.endswith("_API_KEY"):
            starting.KEYS[name] = text
        else:
            os.environ[name] = text


def chosen() -> dict:
    """What her window needs to know"""
    return {name: value(name) for name in ("CALL_ME", "CHATTY", "SPEAK", "LISTEN", "SIZE", "MANNER", "TALK_KEY", "AVATAR", "THEME", "TEXT_SIZE")}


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


# ── The settings window ───────────────────────────────────
MESSAGES = {"settings": lambda engine, msg, tell: tell(view(engine)), "welcomed": lambda engine, msg, tell: change(engine, "WELCOMED", "on"),
            **{name: name for name in ("listen_to", "level", "look_for_microphones", "brain", "get_model", "try_service", "permissions", "ask_permission", "memory", "remember", "tick", "forget",
                                       "chats", "forget_chats", "save_chats", "jobs", "forget_jobs", "show_file", "licences")},
            "avatar_piece": lambda engine, msg, tell: __import__("looks").piece(engine, msg, tell), "avatar_failed": lambda engine, msg, tell: __import__("looks").failed(engine, msg, tell)}


def message(engine, msg: dict, tell):
    """One of MESSAGES from the settings window, in a thread of its own. tell(data) answers this window only."""
    kind = msg["type"]
    try:
        do = MESSAGES[kind]
        if isinstance(do, str):
            import panel
            do = getattr(panel, do)
        do(engine, msg, tell)
    except ValueError as e:                         # said in words for the user
        tell({"type": "trouble", "of": kind, "text": str(e)})
    except Exception as e:
        print(f"[Angel] Settings window, {kind}: {type(e).__name__}: {str(e)[:160]}")
        tell({"type": "trouble", "of": kind, "text": "That didn't work. Try it once more."})


# ── The first time ────────────────────────────────────────
def begin():
    """Who had her before the settings window existed has no line CALL_ME in .env: they know her, so no welcome, also not after an update."""
    if "CALL_ME" not in os.environ and value("WELCOMED") != "on":
        try:
            save("WELCOMED", "on")
        except OSError:
            os.environ["WELCOMED"] = "on"


def welcome_due() -> bool:
    """New here, and not seen to the end yet. After two times she doesn't insist."""
    return "CALL_ME" in os.environ and value("WELCOMED") in ("", "1")


def show_welcome(engine):
    if welcome_due():
        try:
            save("WELCOMED", "2" if value("WELCOMED") else "1")
        except OSError:
            return
        engine._emit("open_settings", {"page": "welcome"})


# ── "call me Sam", "talk slower" ──────────────────────────
def man(voice="") -> bool:
    """Is it the voice of a man?"""
    return (voice or value("ANGEL_VOICE")) in [v[0] for v in MEN]


_NAME = r"(?P<name>[^\W\d_][^\s,!?;:\"“”()<>@#/\\]*(?: [^\W\d_][^\s,!?;:\"“”()<>@#/\\]*){0,2}?)"        # \w alone would break Hindi names apart
# "call me later", "call me a taxi", "call me when you're done"
_NO_NAME = re.compile(r"(?:a|an|the|my|your|when|if|once|as|after|before|until|later|back|again|now|soon|today|tonight|tomorrow|at|in|on|by|from|to|for|with|about|every|maybe|please|or|and|because|but|so|not|anything|something|"
                      r"crazy|old|stupid|names?|whatever|what|that|this|it|up|over|out|right|sometime|anytime|whenever|first|next|any|some|one|asap|immediately|mom|instead|is|was|are|spelled|wrong|misspelled|on|unknown|secret)", re.I)
_LEAD = r"(?:(?:please|angel|hey|ok(?:ay)?|from now on|so|and|no|can you|could you|will you|you (?:can|may|should)|i(?: want|'d like| would like) you to|just)[ ,]+)*"
_CALL_ME = re.compile(_LEAD + r"(?:call me|(?:always )?address me as|refer to me as) (?:by the name )?[\"“']?" + _NAME + r"[\"”']?(?: (?:from now on|please|instead|always|now|okay))*", re.I)
_MY_NAME = re.compile(r"(?:(?:hi|hello|hey|angel|by the way|btw|well|so|and|no)[ ,]+)*(?:my (?:first |real )?name(?:'s| is)|i am called|i'm called|people call me|everyone calls me|my friends call me) " + _NAME, re.I)
_NO_CALL = re.compile(_LEAD + r"(?:don['’]?t|do not|stop|never|quit)(?: ever)? (?:call(?:ing)?|us(?:e|ing)|say(?:ing)?) (?:me )?(?P<name>[\w'’ .-]{1,40}?)(?: (?:any ?more|again|please|all the time|so often|now))*", re.I)
_WHO_AM_I = re.compile(r"(?:what(?:'s| is) my name|do you (?:know|remember) my name|what do you call me|who am i)", re.I)

_A_BIT = r"(?: (?:a (?:little|bit|little bit|lot|tiny bit)|much|even|way|far|some|too|so))*"
_VOICE = r"(?:your (?:speech|speaking|talking|own )?(?: ?voice)|your voice(?:'s)?(?: volume| speed| pitch)?|your (?:speech|speaking|talking))"
_WAYS = {"faster": ("VOICE_SPEED", 1), "quicker": ("VOICE_SPEED", 1), "slower": ("VOICE_SPEED", -1), "louder": ("VOICE_VOLUME", 1), "quieter": ("VOICE_VOLUME", -1), "softer": ("VOICE_VOLUME", -1), "lower": ("VOICE_PITCH", -1),
         "higher": ("VOICE_PITCH", 1), "deeper": ("VOICE_PITCH", -1), "fast": ("VOICE_SPEED", -1), "slow": ("VOICE_SPEED", 1), "slowly": ("VOICE_SPEED", -1), "quickly": ("VOICE_SPEED", 1), "loudly": ("VOICE_VOLUME", 1), "loud": ("VOICE_VOLUME", -1),
         "quiet": ("VOICE_VOLUME", 1), "quietly": ("VOICE_VOLUME", -1), "softly": ("VOICE_VOLUME", -1), "high": ("VOICE_PITCH", -1), "low": ("VOICE_PITCH", 1), "deep": ("VOICE_PITCH", 1)}
_MORE = r"faster|quicker|slower|louder|quieter|softer|lower|higher|deeper"
_SO = r"(?: (?:please|now|to me|for me|from now on|than that|next time|angel|when you (?:talk|speak)))*"
_TALK = re.compile(_LEAD + r"(?:(?:talk|speak)(?: up)?(?: to me)?" + _A_BIT + rf"(?: more)? (?P<a>{_MORE}|slowly|quickly|loudly|quietly|softly)|(?:make|turn|set|change|put) {_VOICE}{_A_BIT} (?:to be )?(?P<b>{_MORE}|up|down)"
                   rf"|(?:raise|increase|lower|decrease) {_VOICE}(?P<c>)|(?:turn (?P<d>up|down) {_VOICE}){_A_BIT})" + _SO, re.I)
_TOO = re.compile(rf"(?:angel[ ,]+)?(?:you(?:'re| are)? (?:talk(?:ing)?|speak(?:ing)?)|your voice is|you sound|you are|you're)(?: (?:way|much|a bit|a little))? too (?P<a>fast|slow|loud|quiet|high|low|deep)(?:ly)?{_SO}", re.I)
_NORMAL = re.compile(_LEAD + r"(?:(?:talk|speak) (?:normal(?:ly)?|at (?:a )?normal (?:speed|volume)|like before|as before)(?: again)?|reset your voice|(?:use|give me) your (?:normal|old|usual|first) voice(?: again| back)?)" + _SO, re.I)
_MUTE = re.compile(_LEAD + r"(?:be (?:quiet|silent)|mute (?:yourself|your voice|your own voice)|(?:don['’]?t|do not|stop) (?:talk(?:ing)?|speak(?:ing)?) out ?loud|(?:stay|keep|go) (?:quiet|silent)|turn (?:off your voice|your voice off)|only (?:write|text)|just (?:write|text) back)" + _SO, re.I)
_UNMUTE = re.compile(_LEAD + r"(?:(?:you (?:can|may) )?(?:talk|speak)(?: out ?loud)? again|unmute(?: yourself| your voice)|(?:talk|speak) out ?loud(?: again)?|turn (?:on your voice|your voice (?:back )?on)(?: again)?|use your voice(?: again)?)" + _SO, re.I)
_USE_VOICE = re.compile(_LEAD + r"(?:(?:use|take|try|have|get|switch to|change to|change your voice to|give yourself|i want|talk (?:in|with)|speak (?:in|with)) (?:an? |the )?(?:other |different )?(?P<who>male|man|men|boy|guy|female|woman|women|girl|lady)(?:['’]?s)?(?:['’])?(?: voice)"
                        r"|(?:use|take|try|switch to|change to|change your voice to|talk (?:in|with)|speak (?:in|with)|sound like) (?:the (?:voice (?:of )?)?)?(?P<name>ava|emma|brian|william)(?:['’]s)?(?: voice)?)" + _SO, re.I)
_BE = re.compile(_LEAD + r"(?:be|act|talk|speak|sound|become)(?: (?:a (?:bit|little)|much|more|less))* (?P<how>professional(?:ly)?|serious(?:ly)?|formal(?:ly)?|business-?like|calm(?:er|ly)?|gentle(?:r)?|relaxed|playful(?:ly)?|cheerful|cute|funny|silly|yourself|normal)(?: again)?" + _SO, re.I)
_BE_NOT = re.compile(_LEAD + r"(?:(?:stop|no more|quit|don['’]?t|enough) (?:teas(?:e|ing)|pout(?:ing)?|flirt(?:ing)?|giggl(?:e|ing)|being (?:silly|cute|childish|playful))(?: me| with me)?|(?:be|act) less (?:silly|cute|playful|childish))" + _SO, re.I)
_BRAIN = re.compile(_LEAD + r"(?:(?:use|switch (?:back )?to|change to|go back to|turn on|activate) (?:the )?(?:your )?(?P<a>luna|gemma|(?:free|little|small|local) (?:brain|ai|model)|smart (?:brain|ai|model)|big brain)(?: (?:brain|again|instead|now|ai|model))*|(?:turn off|switch off|stop using|don['’]?t use|deactivate) (?P<b>luna))" + _SO, re.I)
_DEAF = re.compile(_LEAD + r"(?:stop listening(?: to me| for your name| for \"?angel\"?)?|don['’]?t listen(?: to me)?(?: any ?more)?|close your ears|turn (?:off your ears|your ears off))" + _SO, re.I)
_HEAR = re.compile(_LEAD + r"(?:(?:start listening|listen(?: to me)? again|open your ears|turn (?:on your ears|your ears (?:back )?on))(?: again| to me)*)" + _SO, re.I)
_ALONE = re.compile(_LEAD + r"(?:(?P<off>(?:stop|don['’]?t|quit) (?:talk(?:ing)?|speak(?:ing)?) (?:by yourself|to yourself|on your own|when i (?:didn['’]?t|don['’]?t) ask)|only (?:talk|speak) when (?:i (?:ask|talk|speak)(?: to)?(?: you)?|spoken to))|(?:you (?:can|may) )?(?:talk|speak) (?:by yourself|on your own)(?: again)?)" + _SO, re.I)


def _nice(name: str) -> str:
    """'sam lee' -> 'Sam Lee', but 'SAM' and 'McLee' stay"""
    name = _name(name.strip(" .,!\"'"))
    return name.title() if name == name.lower() and name.isascii() and "'" not in name else name[:1].upper() + name[1:]


def _call(angel, name: str) -> str:
    if not change(angel, "CALL_ME", name):
        return "[gesture:sad] I can't write that down right now, Daddy. Is the disk full?"
    return {"professional": f"[gesture:nod] Understood, {name}.", "calm": f"[gesture:nod] All right, {name}. That's a nice name."}.get(soul.manner(), f"[gesture:excited] Okay, {name}! I like that name.")


def _louder(name: str, way: int, much: int) -> tuple:
    """(the new value or "", what to say) for more or less speed, volume or pitch"""
    low, high, *_ = row(name).choices
    now = number(name)
    new = max(low, min(high, now + way * {"VOICE_SPEED": 10, "VOICE_VOLUME": 20, "VOICE_PITCH": 10}[name] * much))
    if new == now:
        return "", ("This is as loud as my own voice goes, Daddy. Say \"volume up\" for the whole computer." if name == "VOICE_VOLUME" and way > 0
                    else "That's as far as my voice goes, Daddy.")
    return str(new), {("VOICE_SPEED", 1): "[gesture:nod] Okay, I'll talk faster.", ("VOICE_SPEED", -1): "[gesture:nod] Okay, I'll talk slower.", ("VOICE_VOLUME", 1): "[gesture:nod] Okay, I'll talk louder.",
                      ("VOICE_VOLUME", -1): "[gesture:nod] Okay, I'll talk more quietly.", ("VOICE_PITCH", 1): "[gesture:nod] Okay, a little higher.", ("VOICE_PITCH", -1): "[gesture:nod] Okay, a little lower."}[name, way]


def _set(angel, name: str, new: str, said: str) -> str:
    return said if change(angel, name, new) else "[gesture:sad] I couldn't change that, Daddy. Try it in my settings."


def _brain(angel, luna: bool) -> str:
    if not luna:
        if not on("LUNA"):
            return "Luna is off already, Daddy. I'm using my free brain."
        return _set(angel, "LUNA", "off", "[gesture:nod] Okay, Luna is off. From now on nothing you ask goes to OpenAI.")
    import luna as mind
    if not mind.find():
        angel._emit("open_settings", {"page": "brain"})
        return "For Luna I need the ChatGPT app on this computer, Daddy, and you signed in to it. I opened my settings: they show you how."
    if on("LUNA"):
        return "[gesture:nod] I'm using Luna already, Daddy." if angel._luna_ready() else "Luna is on, Daddy, but she is resting right now. I'll try her again by myself."
    return _set(angel, "LUNA", "on", "[gesture:excited] Okay, Luna is my brain now. What you ask me goes to OpenAI from now on, and it uses your ChatGPT plan.")


def meant(message: str) -> bool:
    """Is this surely an order about her voice, her manner, her ears or her name for the user?"""
    text = re.sub(r"\s+", " ", message.replace("’", "'")).strip(" .!")
    name = _CALL_ME.fullmatch(text)
    return any(p.fullmatch(text) for p in (_TALK, _NORMAL, _MUTE, _UNMUTE, _USE_VOICE, _BE, _BE_NOT, _BRAIN, _DEAF, _HEAR, _ALONE)) or bool(name and len(name["name"].split()) == 1 and not _NO_NAME.fullmatch(name["name"]))


def answer(angel, message: str):
    """What she says to a message about her settings ("call me Sam"), or None. `angel` is the AngelEngine."""
    text = re.sub(r"\s+", " ", message.replace("’", "'")).strip(" .!")
    if len(text) > 90:
        return None
    if _WHO_AM_I.fullmatch(text.rstrip("?")) and "who am i" not in text.lower():
        who = soul.name()
        return f"[gesture:nod] {who}! I call you {who}." if who and who != "Daddy" else "You haven't told me yet. Say \"call me\" and your name." if not who else "I call you Daddy. Say \"call me\" and your name if you want another one."
    if text.endswith("?") and not re.match(r"(?:can|could|will|would) you\b", text, re.I):
        return None
    text = text.rstrip("? ")
    m = _CALL_ME.fullmatch(text)
    if m and not _NO_NAME.fullmatch(m["name"].split()[0]) and not (m["name"] == m["name"].lower() and len(m["name"].split()) > 2):
        name = _nice(m["name"])
        return f"I do that already, {name}." if name == soul.name() else _call(angel, name)
    m = _NO_CALL.fullmatch(text)
    if m:
        what = m["name"].strip().lower()
        if soul.name() and (what in (soul.name().lower(), "that", "by my name", "my name", "a name", "by name", "names", "anything", "by any name") or what == "daddy" == soul.name().lower()):
            return _set(angel, "CALL_ME", "", {"professional": "[gesture:nod] Understood."}.get(soul.manner(), "[gesture:nod] Okay, I won't any more. Say \"call me\" and a name if you want one."))
        return None
    m = _MY_NAME.fullmatch(text)
    if m and not _NO_NAME.fullmatch(m["name"].split()[0]):
        return _my_name(angel, _nice(m["name"]))
    if _NORMAL.fullmatch(text):
        for name in ("VOICE_SPEED", "VOICE_PITCH", "VOICE_VOLUME"):
            change(angel, name, row(name).default)
        return "[gesture:nod] Okay, my normal voice."
    m = _TALK.fullmatch(text)
    if m:
        word = (m["a"] or m["b"] or m["d"] or ("louder" if re.search(r"\b(?:raise|increase)\b", text, re.I) else "quieter")).lower()
        name, way = _WAYS.get({"up": "louder", "down": "quieter"}.get(word, word))
        new, said = _louder(name, way, 2 if re.search(r"\b(?:a lot|much|way|far)\b", text, re.I) else 1)
        return _set(angel, name, new, said) if new else said
    m = _TOO.fullmatch(text)
    if m:
        if re.match(r"(?:angel[ ,]+)?you(?:'re| are) too", text, re.I) and m["a"].lower() not in ("loud", "quiet"):
            return None                             # "you are too slow" is about her work
        name, way = _WAYS[m["a"].lower()]
        new, said = _louder(name, way, 1)
        return _set(angel, name, new, said) if new else said
    if _MUTE.fullmatch(text):
        return _set(angel, "SPEAK", "off", "[gesture:nod] Okay, I only write from now on. Say \"you can talk again\" when you miss my voice.")
    if _UNMUTE.fullmatch(text):
        return _set(angel, "SPEAK", "on", "[gesture:excited] I can talk again! Did you miss me?" if soul.manner() == "playful" else "[gesture:nod] Okay, I'm talking again.")
    m = _USE_VOICE.fullmatch(text)
    if m:
        want = (m["name"] or m["who"]).lower()
        new = next((v for v in (*WOMEN, *MEN) if v[1].lower() == want), None) or (MEN if want in ("male", "man", "men", "boy", "guy") else WOMEN)[0]
        if value("ELEVENLABS_API_KEY"):
            angel._emit("open_settings", {"page": "voice"})
            return "My voice comes from your ElevenLabs account, Daddy. I opened my settings, so you can pick another one there."
        return _set(angel, "ANGEL_VOICE", new[0], f"[gesture:nod] Okay, this is my {new[1]} voice. How do I sound?")
    m = _BE.fullmatch(text)
    if m or _BE_NOT.fullmatch(text):
        how = m["how"].lower() if m else "calm"
        less = bool(m) and re.search(r"\bless\b", text, re.I) is not None
        new = "professional" if re.match(r"prof|seri|form|busi", how) else "calm" if re.match(r"calm|gent|relax", how) else "playful"
        if less:
            new = "playful" if new == "professional" else "calm"
        if new == soul.manner():
            return "[gesture:nod] That's how I am already, Daddy."
        return change(angel, "MANNER", new) and {"professional": "[gesture:nod] Understood. I'll keep it short and professional.", "calm": "[gesture:nod] All right. I'll be calm and gentle.",
                                                 "playful": "[gesture:excited] Yay, I'm myself again!"}[new] or None
    m = _BRAIN.fullmatch(text)
    if m:
        return _brain(angel, bool(m["a"]) and re.match(r"luna|smart|big", m["a"], re.I) is not None)
    if _DEAF.fullmatch(text):
        key = talk_key()
        return _set(angel, "LISTEN", "off", "[gesture:nod] Okay, my ears are closed. " + (f"Hold {key} to talk to me, or press the microphone." if key and on("TALK_KEY") else "Press the microphone to talk to me."))
    if _HEAR.fullmatch(text):
        return _set(angel, "LISTEN", "on", "[gesture:nod] I'm listening again, Daddy. Just say my name.")
    m = _ALONE.fullmatch(text)
    if m:
        return _set(angel, "CHATTY", "off" if m["off"] else "on", "[gesture:nod] Okay, I only talk when you talk to me." if m["off"] else "[gesture:nod] Okay! Now and then I'll say something by myself.")
    return None


def _my_name(angel, name: str) -> str:
    """"my name is Sam": she keeps it, and asks once whether to use it."""
    if soul.name() == name:
        return f"[gesture:nod] I know, {name}!"
    fact, known = f"The user's name is {name}.", [text for _, _, text, *_ in angel._memory.kept("fact")]
    if fact not in known:
        angel._memory.drop(*(i for i, _, text, *_ in angel._memory.kept("fact") if text.startswith("The user's name is ")))
        angel._memory.keep("fact", fact)
        if angel._confirm(f"call you {name} from now on"):
            return _call(angel, name)
        return "[gesture:nod] Okay. I'll remember your name, and call you what I always do." if soul.name() else "[gesture:nod] Okay. I'll remember it."
    return f"[gesture:nod] I remember. Say \"call me {name}\" if I should use it."
