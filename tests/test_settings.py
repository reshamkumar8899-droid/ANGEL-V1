"""The settings: rows and what they do, "call me Sam", her manner, and the messages of the settings window."""
import json
import os
import re
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LUNA"] = os.environ["LUNA_EYES"] = "off"
import angel  # noqa: E402
import languages  # noqa: E402
import luna  # noqa: E402
import panel  # noqa: E402
import settings  # noqa: E402
import soul  # noqa: E402

NAMES = [r.name for r in settings.ROWS]


@pytest.fixture
def her(tmp_path, monkeypatch):
    """Angel without a window, with a .env of her own. her.sent has everything she tells her windows."""
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    for name in NAMES:
        monkeypatch.setenv(name, "")                    # so that it is put back afterwards
        monkeypatch.delenv(name)
    monkeypatch.setenv("CALL_ME", "")
    e = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False)
    e.sent, e.said = [], []
    monkeypatch.setattr(e, "_emit", lambda kind, data: e.sent.append((kind, data)))
    monkeypatch.setattr(e, "_speak", e.said.append)
    monkeypatch.setattr(e, "use_backend", lambda: e.sent.append(("backend", {})))
    monkeypatch.setattr(e, "use_luna", lambda on: e.sent.append(("luna", {"on": on})))
    monkeypatch.setattr(luna, "find", lambda: "codex")
    monkeypatch.setattr(e, "_confirm", lambda question: e.sent.append(("asked", question)) or True)
    yield e
    e._reminders.cancel_all()


def ask(her, **msg):
    """What the settings window gets back for a message"""
    got = []
    settings.message(her, msg, got.append)
    return got[0] if len(got) == 1 else got


# ── Rows ──────────────────────────────────────────────────
def test_every_row_can_be_shown(her, monkeypatch):
    import ears
    monkeypatch.setattr(ears, "microphones", lambda: ["Headset"])
    monkeypatch.setattr(panel, "models", lambda: ["gemma3:4b"])
    view = settings.view(her)
    json.dumps(view)
    shown = {r["name"]: r for r in view["rows"]}
    assert "WELCOMED" not in shown and shown["ANGEL_VOICE"]["choices"][0][1] == "Ava" and ["hi", "Hindi"] in json.loads(json.dumps(shown["SPEECH_LANGUAGE"]["choices"]))
    for r in shown.values():
        assert r["label"] and r["page"] in ("you", "voice", "hearing", "brain", "looks", "computer", "privacy", "activity")
        assert r["kind"] in ("switch", "choice", "text", "secret", "range", "languages")
        assert r["kind"] != "choice" or r["value"] in [c[0] for c in r["choices"]], r["name"]


def test_every_row_counts_at_once():
    assert [r.name for r in settings.ROWS if not r.apply and r.shown is True] == []


@pytest.mark.parametrize("name, broken, instead", [
    ("SPEAK", "maybe", "on"), ("LISTEN", " OFF ", "off"), ("LUNA", "1", "off"), ("SIZE", "Gigantic", "Medium"), ("SIZE", "large", "Large"), ("MANNER", "rude", "playful"),
    ("VOICE_SPEED", "fast", "0"), ("VOICE_SPEED", "900", "40"), ("VOICE_VOLUME", "nan", "100"), ("VOICE_VOLUME", "inf", "100"), ("ANGEL_VOICE", "", "en-US-AvaMultilingualNeural"), ("ANGEL_VOICE", "a b", "en-US-AvaMultilingualNeural"),
    ("ANGEL_VOICE", "en-GB-SoniaNeural", "en-GB-SoniaNeural"), ("LLM_BACKEND", "skynet", "local"), ("SPEECH_LANGUAGE", "klingon", "auto"), ("SPEECH_LANGUAGE", "ta", "ta,en"), ("WHISPER_MODEL", "../../x y", ""), ("WHISPER_MODEL", "medium.en", "medium.en"),
    ("OPENAI_API_KEY", "your_openai_key_here", ""), ("LOCAL_MODEL", "", "gemma3:4b"),
])
def test_a_broken_line_in_env_counts_as_the_default(monkeypatch, name, broken, instead):
    monkeypatch.setenv(name, broken)
    assert settings.value(name) == instead


@pytest.mark.parametrize("name, wrong", [("VOICE_SPEED", "41"), ("VOICE_SPEED", "x"), ("SPEAK", "yes"), ("MANNER", "rude"), ("OPENAI_BASE_URL", "ftp://x"), ("OPENAI_BASE_URL", "localhost:1234"), ("SPEECH_LANGUAGE", "klingon"),
                                         ("OPENAI_API_KEY", "two words of nonsense"), ("CALL_ME", "a\nLUNA=on"), ("CALL_ME", "x" * 501)])
def test_a_wrong_choice_is_not_kept_and_says_why(her, name, wrong):
    before = settings.value(name)
    assert not settings.change(her, name, wrong)
    kind, told = her.sent[-1]
    assert kind == "setting" and told["error"] and told["value"] == before and not os.path.exists(settings.ENV_PATH)


@pytest.mark.parametrize("text", ["Sam #1", "it's me", 'a "b" c', "back\\slash", "$HOME ${HOME}", " ".join("abc"), "सारा", "سارہ", "`x`", "a=b", "pass'\\"])
def test_every_text_comes_back_the_same_after_a_restart(tmp_path, monkeypatch, text):
    from dotenv import dotenv_values
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    monkeypatch.setenv("CALL_ME", "")
    (tmp_path / ".env").write_text("# note\nLUNA=on\n", encoding="utf-8")
    settings.save("CALL_ME", text)
    again = dotenv_values(str(tmp_path / ".env"), interpolate=False)
    assert again["CALL_ME"] == text and again["LUNA"] == "on"


def test_a_secret_never_leaves(her):
    settings.change(her, "OPENAI_API_KEY", "sk-very-secret-123")
    assert "very-secret" not in json.dumps([*her.sent, settings.view(her)]) and settings.value("OPENAI_API_KEY") == "sk-very-secret-123"
    assert next(r for r in settings.view(her)["rows"] if r["name"] == "OPENAI_API_KEY")["value"] == "on"
    settings.change(her, "OPENAI_API_KEY", "")
    assert settings.value("OPENAI_API_KEY") == "" and her.sent[-1][1]["value"] == ""


def test_what_apply_cannot_do_is_no_crash(her, monkeypatch):
    monkeypatch.setattr(her, "listen", lambda on: 1 / 0)
    assert not settings.change(her, "LISTEN", "off")
    assert her.sent[-1][1]["error"]


def test_disk_full_is_said(her, monkeypatch):
    monkeypatch.setattr(settings, "ENV_PATH", os.path.join(settings.ENV_PATH, "not", "there"))
    assert not settings.change(her, "CALL_ME", "Sam") and "settings file" in her.sent[-1][1]["error"] and soul.name() == ""


def test_voice_follows_the_settings(her):
    assert her.EDGE_VOICE == "en-US-AvaMultilingualNeural" and her.VOICE_STYLE == {"rate": "+8%", "pitch": "+12Hz"}
    settings.change(her, "VOICE_SPEED", "-20")
    settings.change(her, "ANGEL_VOICE", "en-US-BrianMultilingualNeural")
    assert her.VOICE_STYLE == {"rate": "-12%", "pitch": "+0Hz"}
    her._tongue = "Urdu"
    assert her._voice_for("آپ کیسے ہیں؟") == "ur-PK-AsadNeural" and her._voice_for("How are you?") == "en-US-BrianMultilingualNeural"
    settings.change(her, "ANGEL_VOICE", "en-US-EmmaMultilingualNeural")
    assert her._voice_for("آپ کیسے ہیں؟") == "ur-PK-UzmaNeural"


def test_another_voice_helps_out_when_the_chosen_one_is_quiet(her, monkeypatch):
    tried = []

    async def quiet(text, path, voice=""):
        tried.append(voice)
        if not voice:
            raise OSError("nothing came")
    monkeypatch.setattr(her, "_edge_to_file", quiet)
    monkeypatch.setenv("ANGEL_VOICE", settings.MEN[1][0])
    os.remove(her._fetch_voice("How are you?"))
    assert tried == ["", settings.MEN[0][0]]


def test_a_man_for_every_language():
    assert languages.MEN.keys() == languages.VOICES.keys() and not set(languages.MEN.values()) & set(languages.VOICES.values())


# ── Orders ────────────────────────────────────────────────
@pytest.mark.parametrize("said, name, value", [
    ("call me Sam", "CALL_ME", "Sam"), ("call me sam", "CALL_ME", "Sam"), ("Please call me Sam from now on", "CALL_ME", "Sam"), ("you can call me Sara", "CALL_ME", "Sara"), ("from now on, call me Sam Lee", "CALL_ME", "Sam Lee"),
    ('call me "Boss"', "CALL_ME", "Boss"), ("call me सारा", "CALL_ME", "सारा"), ("i want you to call me captain", "CALL_ME", "Captain"), ("call me O'Neill please", "CALL_ME", "O'Neill"), ("could you call me Sam?", "CALL_ME", "Sam"),
    ("talk slower", "VOICE_SPEED", "-10"), ("speak a bit faster", "VOICE_SPEED", "10"), ("talk a lot faster", "VOICE_SPEED", "20"), ("please speak more slowly", "VOICE_SPEED", "-10"), ("can you talk slower?", "VOICE_SPEED", "-10"),
    ("you talk too fast", "VOICE_SPEED", "-10"), ("you're talking too slow", "VOICE_SPEED", "10"), ("make your voice deeper", "VOICE_PITCH", "-10"), ("your voice is too high", "VOICE_PITCH", "-10"), ("speak slower when you talk to me", "VOICE_SPEED", "-10"),
    ("talk quieter", "VOICE_VOLUME", "80"), ("turn your voice down", "VOICE_VOLUME", "80"), ("lower your voice", "VOICE_VOLUME", "80"), ("speak softly", "VOICE_VOLUME", "80"), ("turn down your voice", "VOICE_VOLUME", "80"), ("your voice is too loud", "VOICE_VOLUME", "80"),
    ("be quiet", "SPEAK", "off"), ("mute yourself", "SPEAK", "off"), ("stop talking out loud", "SPEAK", "off"), ("please be quiet", "SPEAK", "off"), ("don't talk out loud", "SPEAK", "off"),
    ("use a man's voice", "ANGEL_VOICE", settings.MEN[0][0]), ("use a male voice", "ANGEL_VOICE", settings.MEN[0][0]), ("talk with a man's voice please", "ANGEL_VOICE", settings.MEN[0][0]), ("change your voice to Emma", "ANGEL_VOICE", settings.WOMEN[1][0]), ("use the brian voice", "ANGEL_VOICE", settings.MEN[0][0]), ("use William's voice", "ANGEL_VOICE", settings.MEN[1][0]),
    ("be more professional", "MANNER", "professional"), ("be professional", "MANNER", "professional"), ("talk more formally", "MANNER", "professional"), ("be a bit more serious", "MANNER", "professional"), ("be calm", "MANNER", "calm"), ("stop teasing me", "MANNER", "calm"), ("be less silly", "MANNER", "calm"),
    ("use Luna", "LUNA", "on"), ("switch to luna please", "LUNA", "on"), ("turn on your smart brain", "LUNA", "on"),
    ("stop listening", "LISTEN", "off"), ("don't listen to me any more", "LISTEN", "off"), ("only talk when I ask", "CHATTY", "off"), ("stop talking to yourself", "CHATTY", "off"),
])
def test_orders_about_her(her, said, name, value):
    assert settings.answer(her, said), said
    assert settings.value(name) == value


@pytest.mark.parametrize("before, said, name, value", [
    ({"SPEAK": "off"}, "you can talk again", "SPEAK", "on"), ({"SPEAK": "off"}, "unmute yourself", "SPEAK", "on"), ({"SPEAK": "off"}, "talk out loud again", "SPEAK", "on"), ({"LISTEN": "off"}, "listen again", "LISTEN", "on"), ({"LISTEN": "off"}, "start listening", "LISTEN", "on"),
    ({"LUNA": "on"}, "use Gemma", "LUNA", "off"), ({"LUNA": "on"}, "turn off luna", "LUNA", "off"), ({"LUNA": "on"}, "switch back to the free brain", "LUNA", "off"), ({"MANNER": "professional"}, "be yourself again", "MANNER", "playful"),
    ({"MANNER": "professional"}, "be playful again", "MANNER", "playful"), ({"VOICE_VOLUME": "50"}, "talk louder", "VOICE_VOLUME", "70"), ({"VOICE_VOLUME": "50"}, "speak up a bit louder", "VOICE_VOLUME", "70"), ({"VOICE_SPEED": "30"}, "talk normally", "VOICE_SPEED", "0"),
    ({"CALL_ME": "Daddy"}, "don't call me Daddy", "CALL_ME", ""), ({"CALL_ME": "Daddy"}, "stop calling me daddy please", "CALL_ME", ""), ({"CALL_ME": "Sam"}, "don't call me that", "CALL_ME", ""), ({"CHATTY": "off"}, "you can talk by yourself again", "CHATTY", "on"),
])
def test_orders_that_undo(her, monkeypatch, before, said, name, value):
    for k, v in before.items():
        monkeypatch.setenv(k, v)
    assert settings.answer(her, said), said
    assert settings.value(name) == value


@pytest.mark.parametrize("said", [
    "call Sam", "call me later", "call me a taxi", "call me an ambulance", "call me when you're done", "call me back", "call me at 5", "call me tomorrow", "call me crazy but I like rain", "call me maybe", "call mom", "why do you call me that?", "she called me Sam",
    "speak to Sara about it", "talk to me", "talk about football", "turn the volume down", "turn it down", "louder", "quieter", "make it louder", "volume up", "type quietly", "turn down the music", "make the music slower", "scroll faster", "type slower", "speak",
    "be quiet about my birthday", "mute", "mute the computer", "mute the tab", "stop talking", "stop", "talk again about the trip", "can you talk?", "use your hands", "use a man's photo", "use the male bathroom sign", "type in a man's name",
    "be more careful", "be there at five", "be my friend", "write a more professional email", "make this more professional", "make this email more professional", "is my email professional?", "calm down my dog", "be happy", "write a professional letter",
    "who is Luna Lovegood", "what is luna", "use chrome", "open luna", "are you using luna?", "use the microphone", "use gemini in chrome", "listen to this song", "stop listening to spotify", "listen to music again", "listen in Hindi", "start the music", "listen",
    "my name is on the list", "my name is spelled wrong", "my name is not in this list", "my sister's name is Sara", "is my name Sam?", "type my name", "what is his name", "who am I meeting today", "don't call my mom", "don't call me stupid", "never call me after ten", "stop calling her", "don't use my credit card",
    "you are too slow", "you're too slow", "you are too much", "this page is too slow", "the music is too loud", "your picture is too high", "it's too quiet here", "change your voice", "remind me to talk slower", "lower the brightness", "raise your hand", "increase the volume of the video", "",
    "how fast do you talk?", "tell Sam to talk louder", "write be quiet", "say be quiet to the kids", "don't stop", "only write three lines", "act like a pirate", "be Sherlock Holmes", "turn off your computer", "turn on the light",
])
def test_not_about_her_settings(her, monkeypatch, said):
    monkeypatch.setenv("CALL_ME", "Sam")
    assert settings.answer(her, said) is None, said
    assert not os.path.exists(settings.ENV_PATH) and her.sent == []


def test_my_name_is_asked_once(her):
    assert "Sam" in settings.answer(her, "hi, my name is sam") and soul.name() == "Sam" and ("asked", "call you Sam from now on") in her.sent
    assert "The user's name is Sam." in her._prompt()
    her._confirm = lambda question: her.sent.append(("asked", question)) and False
    settings.answer(her, "my name is Sara")
    assert soul.name() == "Sam" and "Sara" in her._prompt() and "name is Sam." not in her._prompt()
    asked = len(her.sent)
    assert settings.answer(her, "my name is Sara") and len(her.sent) == asked          # not a second time


def test_whole_way_from_a_message(her):
    her._client = None
    her._process("Angel, call me Sam please")
    assert soul.name() == "Sam" and "Sam" in her.said[-1]
    her._process("what's my name?")
    assert "Sam" in her.said[-1]


def test_loud_as_she_can(her):
    assert "volume up" in settings.answer(her, "talk louder") and settings.number("VOICE_VOLUME") == 100


def test_luna_without_the_app(her, monkeypatch):
    monkeypatch.setattr(luna, "find", lambda: None)
    assert "ChatGPT app" in settings.answer(her, "use Luna") and not settings.on("LUNA") and ("open_settings", {"page": "brain"}) in her.sent


# ── Her manner ────────────────────────────────────────────
GIGGLES = re.compile(r"[\U0001F000-\U0001FAFF☀-➿]|~|hehe|hmph|\booh\b|yay|ta-da|daddyyy|giggle|cute|bored", re.I)


@pytest.mark.parametrize("manner", ["calm", "professional"])
def test_every_line_has_a_version_for_each_manner(monkeypatch, manner):
    monkeypatch.setenv("MANNER", manner)
    monkeypatch.setenv("CALL_ME", "Sam")
    assert set(soul._LINES[manner]) == set(soul.LINES)
    for kind in soul.LINES:
        for line in soul.lines(kind):
            assert not GIGGLES.search(soul.named(line)) and len(line) < 80, line
    replies = [reply for _, _, reply in angel.AVATAR_REACTIONS]
    assert not [r for r in replies if GIGGLES.search(soul.named(soul.reaction(r)))]
    assert "tease" not in soul.character() or "never tease" in soul.character()
    assert "Sam" in soul.character() and "Daddy" not in soul.character()


def test_professional_has_no_nickname_unless_chosen(monkeypatch):
    monkeypatch.setenv("MANNER", "professional")
    monkeypatch.delenv("CALL_ME", raising=False)
    assert soul.name() == "" and soul.named("Opening notepad for you, Daddy~") == "Opening notepad for you." and "Daddy" not in soul.character()
    assert "You feel" not in soul.prompt(soul.Mood())


@pytest.mark.parametrize("line, plain", [
    ("[gesture:excited] Ta-da! I made it, Daddy.", "[gesture:excited] I made it, Sam."), ("Ooh, let me make that! Watch me write it.", "Let me make that! Watch me write it."), ("Hi Daddy! I missed you~ 👋", "Hi Sam! I missed you."),
    ("Saved in ~/Documents.", "Saved in ~/Documents."), ("5 ~ 6 degrees", "5 ~ 6 degrees"), ("Ohio is a state.", "Ohio is a state."), ("Hmm? Say that again.", "Hmm? Say that again."), ("ठीक है 😊", "ठीक है"),
])
def test_her_other_lines_become_calm(monkeypatch, line, plain):
    monkeypatch.setenv("CALL_ME", "Sam")
    monkeypatch.setenv("MANNER", "calm")
    assert soul.named(line) == plain
    monkeypatch.setenv("MANNER", "playful")
    assert soul.named(line) == line.replace("Daddy", "Sam")


def test_no_hearts_in_the_office(her, monkeypatch):
    monkeypatch.setenv("MANNER", "professional")
    her._emit_with_gestures("[gesture:heart][gesture:wave] Hello 💙")
    assert ("gestures", {"actions": ["nod", "wave"]}) in her.sent and her.sent[0][1]["content"].startswith("Hello")


# ── Memory ────────────────────────────────────────────────
def test_memory_page(her):
    ask(her, type="remember", kind="fact", text="  Allergic to  nuts ")
    ask(her, type="remember", kind="fact", text="Allergic to nuts")                    # not twice
    ask(her, type="remember", kind="item", name="Shopping", text="दूध")
    ask(her, type="remember", kind="item", name="shopping", text="سیب")
    ask(her, type="remember", kind="routine", name="Study time", text="open notepad\nplay lofi")
    ask(her, type="remember", kind="item", text="no list")
    got = ask(her, type="memory")
    assert [f["text"] for f in got["facts"]] == ["Allergic to nuts"] and [(li["name"], [i["text"] for i in li["items"]]) for li in got["lists"]] == [("shopping", ["दूध", "سیب"])]
    assert got["routines"][0]["name"] == "study time" and got["routines"][0]["text"] == "open notepad\nplay lofi"
    her.sent.clear()
    ask(her, type="remember", kind="fact", id=got["facts"][0]["id"], text="Allergic to peanuts")
    ask(her, type="tick", id=got["lists"][0]["items"][0]["id"], done=True)
    assert [k for k, _ in her.sent] == ["memory_changed"] * 2
    got = ask(her, type="memory")
    assert got["facts"][0]["text"] == "Allergic to peanuts" and got["lists"][0]["items"][0]["done"]
    ask(her, type="forget", kind="item", all=True, name="shopping")
    ask(her, type="forget", kind="fact", id=got["facts"][0]["id"])
    got = ask(her, type="memory")
    assert got["facts"] == got["lists"] == [] and got["routines"]


def test_reminders_in_the_window(her):
    soon = time.time() + 3600
    ask(her, type="remember", kind="reminder", text="call Sara", at=soon, repeat="")
    first = ask(her, type="memory")["reminders"][0]
    assert first["label"] == "call Sara" and abs(first["at"] - soon) < 2
    assert "already over" in ask(her, type="remember", kind="reminder", id=first["id"], text="call Sam", at=soon - 9999, repeat="")["text"]
    assert ask(her, type="memory")["reminders"][0]["label"] == "call Sara"             # the old one is still there
    ask(her, type="remember", kind="reminder", id=first["id"], text="call Sam", at=soon - 9999, repeat="daily")
    [now] = ask(her, type="memory")["reminders"]
    assert now["label"] == "call Sam" and now["repeat"] == "daily" and now["when"].startswith("every day")
    ask(her, type="forget", kind="reminder", id=now["id"])
    assert ask(her, type="memory")["reminders"] == [] and her._memory.pending_reminders() == []


def test_chats_are_found_saved_and_deleted(her, tmp_path, monkeypatch):
    for n in range(70):
        her._memory.save("user" if n % 2 == 0 else "assistant", f"line {n}" + (" ПРИВЕТ 100%" if n == 10 else " [gesture:nod]" if n % 2 else ""))
    with her._memory._lock:
        her._memory._conn.execute("UPDATE messages SET timestamp = '2026-01-02T10:00:00' WHERE id <= 20")
    first = ask(her, type="chats")
    assert len(first["list"]) == 60 and first["more"] and first["list"][0]["text"] == "line 69"
    assert len(ask(her, type="chats", before=first["list"][-1]["id"])["list"]) == 10
    assert [r["text"] for r in ask(her, type="chats", search="привет 100%")["list"]] == ["line 10 ПРИВЕТ 100%"] and ask(her, type="chats", search="%")["list"][0]["text"].startswith("line 10")
    monkeypatch.setattr(panel, "documents", lambda: str(tmp_path))
    saved = ask(her, type="save_chats")
    text = (tmp_path / saved["name"]).read_text(encoding="utf-8-sig")
    assert "Friday, 2 January 2026" in text and "Angel: line 1\n" in text and "gesture" not in text and ask(her, type="save_chats")["name"] != saved["name"]
    ask(her, type="forget_chats", day="2026-01-02")
    assert len(her._memory.load_recent(500)) == 50
    ask(her, type="forget_chats", day="' OR 1=1")
    ask(her, type="forget_chats")
    assert len(her._memory.load_recent(500)) == 50
    ask(her, type="forget_chats", all=True)
    assert her._memory.load_recent(500) == []


# ── What she did ──────────────────────────────────────────
def test_jobs_are_written_down(her, monkeypatch):
    j = her._journal
    j.begin("write to Sara")
    j.step("Opening Notepad")
    j.step("Typing", "a" * 500)
    j.end("All done!", "done")
    j.note("open spotify", "[gesture:sad] Couldn't open spotify")
    newest, older = ask(her, type="jobs")["list"]
    assert newest["state"] == "problem" and older["asked"] == "write to Sara" and older["steps"][0] == ["Opening Notepad", True] and len(older["steps"][1][0]) < 80 and older["state"] == "done"
    monkeypatch.setenv("KEEP_JOBS", "off")
    j.note("open discord", "Opening discord")
    assert len(j.list()) == 2
    ask(her, type="forget_jobs", id=older["id"])
    assert [x["asked"] for x in j.list()] == ["open spotify"]
    ask(her, type="forget_jobs")
    assert len(j.list()) == 1
    ask(her, type="forget_jobs", all=True)
    assert j.list() == []


def test_at_most_500_jobs(her, monkeypatch):
    monkeypatch.setattr(panel.Journal, "MOST", 5)
    for n in range(9):
        her._journal.note(f"open {n}", "Opening")
    assert [j["asked"] for j in her._journal.list()] == [f"open {n}" for n in (8, 7, 6, 5, 4)]


def test_a_simple_order_is_in_the_activity(her, monkeypatch):
    her._client = None
    monkeypatch.setattr(her, "_open_app", lambda verb, name: f"Opening {name} for you, Daddy~")
    her._process("open spotify")
    her._process("hello")
    assert [(j["asked"], j["result"], j["state"]) for j in her._journal.list()] == [("open spotify", "Opening spotify for you~", "done")]


# ── The messages of the window ────────────────────────────
def test_messages_never_raise(her, monkeypatch):
    monkeypatch.setattr(panel, "_ollama", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(panel, "listen_to", lambda *a: 1 / 0)
    monkeypatch.setattr(panel, "look_for_microphones", lambda *a: None)
    monkeypatch.setattr(her, "_wake_local_ai", lambda: None)
    for kind in settings.MESSAGES:
        for more in ({}, {"kind": "fact"}, {"kind": "reminder", "at": "x"}, {"id": "1; DROP"}, {"id": None, "kind": "fact"}, {"id": [1]}, {"what": "../../x"}, {"name": {"a": 1}}, {"day": 5}):
            got = ask(her, type=kind, **more)
            json.dumps(got)
    assert ask(her, type="listen_to") == {"type": "trouble", "of": "listen_to", "text": "That didn't work. Try it once more."}


def test_only_known_files_open(her, monkeypatch):
    opened = []
    monkeypatch.setattr(her, "_launch", opened.append)
    ask(her, type="show_file", what="folder")
    assert opened == [panel.HERE] and ask(her, type="show_file", what="C:/secret.txt")["type"] == "trouble" and len(opened) == 1


def test_brain_page(her, monkeypatch):
    monkeypatch.setattr(panel, "_ollama", lambda path, **k: {"models": [{"name": "gemma3:4b", "size": 3}, {"name": "qwen3:latest", "size": 5}, {"name": "nomic-embed-text:latest", "size": 1}]})
    checking, found = ask(her, type="brain")
    assert checking["luna"]["state"] == "checking" and found["luna"] == {"state": "off", "there": True} and found["free"]["state"] == "ready" and panel.models() == ["gemma3:4b", "qwen3"]

    class Asleep:
        plan = None
        def start(self): raise luna.LunaError("you aren't signed in to the ChatGPT app")
        def close(self): pass
    monkeypatch.setenv("LUNA", "on")
    her._luna = Asleep()
    assert ask(her, type="brain")[1]["luna"]["state"] == "signed out"
    monkeypatch.setattr(luna, "find", lambda: None)
    assert ask(her, type="brain")[1]["luna"]["state"] == "missing"


def test_model_download_shows_progress(her, monkeypatch):
    import io
    import urllib.request
    lines = [{"status": "pulling manifest"}, {"status": "pulling a", "digest": "a", "total": 10 ** 9, "completed": 5 * 10 ** 8}, {"status": "success"}]
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda self, *a, **k: io.BytesIO("\n".join(map(json.dumps, lines)).encode()))
    monkeypatch.setattr(panel, "models", lambda: ["qwen3"])
    ask(her, type="get_model", name="qwen3")
    states = [d for k, d in her.sent if k == "getting"]
    assert states[1]["percent"] == 50 and states[-1]["state"] == "done" and settings.value("LOCAL_MODEL") == "qwen3" and panel._getting == {}
    lines[:] = [{"error": "pull model manifest: file does not exist"}]
    ask(her, type="get_model", name="nonsense")
    assert "doesn't know" in her.sent[-1][1]["text"]


def test_voice_sample_in_the_language_of_the_user(her, monkeypatch):
    monkeypatch.setenv("SPEECH_LANGUAGE", "hi,en")
    assert panel.sample(her, settings.MEN[0][0]) == [(panel.SAMPLES["hi"], settings.MEN[0][0])]
    monkeypatch.setenv("SPEECH_LANGUAGE", "ur,en")
    assert panel.sample(her, settings.MEN[0][0]) == [(panel.SAMPLES["en"], settings.MEN[0][0]), (panel.SAMPLES["ur"], "ur-PK-AsadNeural")]
    monkeypatch.setattr(angel, "has_speaker", lambda: True)
    monkeypatch.setattr(panel, "fetch_edge", lambda words, path, voice, style: None)
    played = []
    monkeypatch.setattr(her, "_play", played.append)
    got = ask(her, type="listen_to", voice=settings.WOMEN[0][0])
    assert [g["state"] for g in got] == ["loading", "playing", "done"] and len(played) == 2 and not any(map(os.path.exists, played)) and not her._speaking.is_set()
    monkeypatch.setattr(panel, "fetch_edge", lambda *a: 1 / 0)
    assert "internet" in ask(her, type="listen_to")[-1]["text"]


# ── The welcome ───────────────────────────────────────────
def test_only_new_users_get_the_welcome(her, monkeypatch):
    settings.begin()
    settings.show_welcome(her)
    assert her.sent == [("open_settings", {"page": "welcome"})]
    settings.show_welcome(her)
    settings.show_welcome(her)
    assert len(her.sent) == 2                                    # she doesn't insist


def test_who_knows_her_never_gets_it(her, monkeypatch):
    monkeypatch.delenv("CALL_ME")
    settings.begin()
    settings.change(her, "CALL_ME", "Sam")                       # now there is a line, as in a new installation
    her.sent.clear()
    settings.show_welcome(her)
    assert her.sent == [] and not settings.welcome_due()


# ── Services with a key, on a server of our own ───────────
@pytest.fixture
def service():
    """service.answers = {"/voices": (200, {...})}; service.asked = [(path, headers, body)]"""
    import http.server
    import threading

    class Answers(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path.split("?")[0]
            web.asked.append((path, dict(self.headers), json.loads(body) if body else None))
            code, data = web.answers.get(path, (404, {"error": {"message": "no"}}))
            data = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        do_POST = do_GET
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answers)
    web.answers, web.asked, web.url = {}, [], f"http://127.0.0.1:{web.server_port}"
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield web
    web.shutdown()
    web.server_close()


def test_elevenlabs(her, service, monkeypatch, tmp_path):
    monkeypatch.setattr(panel, "ELEVEN", service.url)
    monkeypatch.setattr(panel, "_eleven", {"key": "", "voices": []})
    service.answers["/voices"] = 401, {"detail": {"status": "invalid_api_key"}}
    assert not settings.change(her, "ELEVENLABS_API_KEY", "wrong-key-1") and "doesn't know this key" in her.sent[-1][1]["error"] and not her._eleven_ok
    service.answers["/voices"] = 200, {"voices": [{"voice_id": "A" * 20, "name": "Nova", "labels": {"gender": "female"}}]}
    assert settings.change(her, "ELEVENLABS_API_KEY", "right-key-1") and her._eleven_ok
    assert [c[1] for c in panel.eleven_choices()] == ["Rachel", "Nova"]
    assert settings.change(her, "ELEVENLABS_VOICE", "A" * 20)
    service.answers["/text-to-speech/" + "A" * 20] = 200, b"sound"
    played = []
    monkeypatch.setattr(her, "_play", lambda path: played.append(open(path, "rb").read()))
    monkeypatch.setenv("VOICE_SPEED", "40")
    assert her._speak_eleven("Hello") and played == [b"sound"]
    path, headers, body = service.asked[-1]
    assert {k.lower(): v for k, v in headers.items()}["xi-api-key"] == "right-key-1" and body["text"] == "Hello" and body["voice_settings"]["speed"] == 1.2
    service.answers["/text-to-speech/" + "A" * 20] = 401, {"detail": {"status": "quota_exceeded"}}
    assert not her._speak_eleven("Hello")                  # then the free voice speaks
    with pytest.raises(ValueError, match="credits"):
        panel.eleven_to_file("x", str(tmp_path / "x.mp3"))


def test_the_test_button_says_what_is_wrong(her, service):
    assert "address first" in ask(her, type="try_service")["text"]
    os.environ["OPENAI_BASE_URL"], os.environ["OPENAI_MODEL"] = service.url + "/v1", "tiny"
    good = {"id": "1", "object": "chat.completion", "created": 0, "model": "tiny", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}]}
    service.answers["/v1/models"] = 200, {"object": "list", "data": [{"id": "big", "object": "model"}, {"id": "a", "object": "model"}]}
    for code, words in ((401, "key"), (404, "doesn't know the model tiny"), (429, "allowance"), (500, "don't understand"), (200, "It works")):
        service.answers["/v1/chat/completions"] = code, good if code == 200 else {"error": {"message": "x"}}
        got = ask(her, type="try_service")
        assert words in got["text"] and got["ok"] == (code == 200) and got["models"] == ["a", "big"], got
    service.shutdown()
    service.server_close()
    assert "Nobody answers" in ask(her, type="try_service")["text"]


def test_the_page_in_a_browser():
    """Among others: rows that depend on another setting come and go. Set BROWSER_CHANNEL=chrome when Playwright has no browser of its own."""
    import subprocess
    env = {k: v for k, v in os.environ.items() if k not in NAMES}
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "see_settings.py"), "check"], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**env, "PYTHONIOENCODING": "utf-8"}, timeout=90)
    if r.returncode == 77:
        pytest.skip("no browser for Playwright here")
    assert r.returncode == 0, r.stderr[-1500:]


def test_the_welcome_also_comes_when_she_had_to_say_something_else_first(her, monkeypatch):
    """A new computer without a microphone: "I can't find a microphone" came first, and then nobody ever saw the welcome."""
    monkeypatch.setattr(angel.time, "sleep", lambda s: None)
    monkeypatch.setenv("WELCOMED", "")
    her._tts_ok, her._last_spoke = True, 5.0
    her.greet()
    assert ("open_settings", {"page": "welcome"}) in her.sent and not her.said
