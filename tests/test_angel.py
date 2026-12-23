"""Run: .venv\\Scripts\\python -m pytest tests"""
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LUNA"] = os.environ["LUNA_EYES"] = "off"      # tests never ask the real Luna
import angel  # noqa: E402
import apps  # noqa: E402
import languages
import hands  # noqa: E402
import luna  # noqa: E402


@pytest.mark.parametrize("message", [
    "how do i fix my phone, im using windows", "what is a microwave", "tell me about singapore",
    "why does winter make people sad", "what is the best youtube channel for maths",
    "what are good morning routine tips", "who made angry birds", "how do i find people on youtube",
    "i need guidance on processing data", "what is display resolution", "is delhi hot", "",
])
def test_ordinary_questions_are_not_commands(message):
    assert angel.parse_pc_command(message) is None


@pytest.mark.parametrize("message, gesture", [
    ("hello", "wave"), ("Hey Angel, wave at me!", "wave"), ("hi angel", "wave"), ("dance for me", "excited"),
    ("I love you", "heart"), ("you’re so cute", "shy"), ("cheer me up please", "clap"), ("Good night, Angel", "wave"),
])
def test_reactions(message, gesture):
    kind, state, reply = angel.parse_pc_command(message)
    assert kind == "reaction" and f"[gesture:{gesture}]" in reply
    assert gesture in angel.AngelEngine._VALID_GESTURES


@pytest.mark.parametrize("message, expected", [
    ("open youtube and play lofi beats", ("youtube", "lofi beats")),
    ("play believer on youtube", ("youtube", "believer")),
    ("open youtube", ("open", "open", "youtube")),
    ("can you open spotify please", ("open", "open", "spotify")),
    ("volume up", ("volume", "up")), ("pause the music", ("media", "pause")),
    ("take a screenshot", ("screenshot",)),
])
def test_commands(message, expected):
    assert angel.parse_pc_command(message) == expected


@pytest.fixture
def engine(tmp_path, monkeypatch):
    e = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False)
    e.sent, e.opened = [], []
    monkeypatch.setattr(e, "_emit", lambda kind, data: e.sent.append((kind, data)))
    monkeypatch.setattr(e, "_launch", e.opened.append)
    return e


def test_open_only_real_things(engine, monkeypatch):
    monkeypatch.setattr(angel, "find_start_menu_app", lambda name: r"C:\menu\Blender.lnk" if name == "blender" else "")
    assert "Opening" in engine._open_app("open", "blender")
    assert "Opening" in engine._open_app("open", "example.com")
    assert engine._open_app("open", "a bank account") == ""
    assert engine._open_app("open", "shutdown") == ""
    assert engine.opened == [r"C:\menu\Blender.lnk", "https://example.com"]


def test_start_menu_prefers_exact_and_skips_uninstallers(tmp_path):
    for n in ("Blender 4.lnk", "Uninstall Blender.lnk", "Steam.lnk", "Steam Support.url"):
        (tmp_path / n).touch()
    find = lambda n: os.path.basename(angel.find_start_menu_app(n, [str(tmp_path)]))  # noqa: E731
    assert find("blender") == "Blender 4.lnk"
    assert find("steam") == "Steam.lnk"
    assert find("uninstall blender") == ""


def test_voice_falls_back_and_skips_emoji(engine):
    said = []
    engine._eleven_ok = engine._edge_tts_ok = engine._tts_ok = True
    engine._speak_eleven = lambda t: False
    engine._speak_edge = lambda t: said.append(t) or True
    engine._speak_pyttsx3 = lambda t: said.append("wrong voice") or True
    engine._speak("Here you go, Daddy~ 😘 💙")
    assert said == ["Here you go, Daddy"]
    assert engine.sent[-1] == ("status", {"state": "LISTENING"})


def test_no_ai_says_what_still_works(engine, monkeypatch):
    monkeypatch.setattr(angel, "LLM_BACKEND", "local")
    monkeypatch.setattr(angel, "LOCAL_BASE_URL", "http://127.0.0.1:9/v1")
    engine._init_gemini()
    engine._process("tell me a joke")
    assert ("message", {"role": "assistant", "content": angel.NO_AI_REPLY}) in engine.sent
    assert engine._history == []


@pytest.mark.parametrize("wanted, key, expected", [
    ("", "", "local"), ("gemini", "", "local"), ("gemini", "your_gemini_api_key_here", "local"),
    ("gemini", "abc", "gemini"), ("openai", "", "openai"), ("local", "abc", "local"),
])
def test_backend_never_needs_a_key(monkeypatch, wanted, key, expected):
    monkeypatch.setenv("LLM_BACKEND", wanted)
    monkeypatch.setenv("GEMINI_API_KEY", key)
    assert angel.choose_backend() == expected


def test_reminder(engine):
    assert engine._reminders.parse_reminder("remind me to drink water in 5 minutes") == (300, "drink water")
    assert engine._reminders.parse_reminder("tell me about 5 minutes") == (None, None)


def test_silent_voice_service_does_not_freeze_her(engine, monkeypatch):
    import asyncio
    import time
    tries = []

    async def stuck(text, path):
        tries.append(path)
        await asyncio.wait_for(asyncio.sleep(60), 0.05)

    monkeypatch.setattr(engine, "_edge_to_file", stuck)
    engine._edge_tts_ok = engine._tts_ok = True
    engine._speak_pyttsx3 = lambda t: True
    start = time.time()
    engine._speak("hello")
    assert len(tries) == 2 and time.time() - start < 3
    assert engine.sent[-1] == ("status", {"state": "LISTENING"})
    assert not os.path.exists(tries[0])


def test_new_message_interrupts_her_voice(engine):
    import threading
    import time
    handled = []

    def process(message):
        handled.append(message)
        if message == "first":
            engine._speaking.set()
            while not engine._interrupt.is_set():
                time.sleep(0.01)
            engine._speaking.clear()

    engine._process = process
    first = threading.Thread(target=engine._send_thread, args=("first",), daemon=True)
    first.start()
    while not engine._speaking.is_set():
        time.sleep(0.01)
    engine._send_thread("second")
    first.join(2)
    assert handled == ["first", "second"] and not engine._interrupt.is_set()


# ── Hands ─────────────────────────────────────────────────
hands = pytest.importorskip("hands") if os.name == "nt" else None
pytestmark_hands = pytest.mark.skipif(os.name != "nt", reason="Windows only")


def names(*items):
    return [hands.Element(n, r, (0, i * 30, 100, i * 30 + 20)) for i, (n, r) in enumerate(items)]


@pytestmark_hands
@pytest.mark.parametrize("message, does", [
    ("click search", ["click"]), ("open notepad and type salt and pepper, then press enter", ["open", "type", "press"]),
    ("type my name in the search box", ["click", "type"]), ("go to github.com and click sign in", ["goto", "click"]),
    ("Hey Angel, scroll down a lot", ["scroll"]), ("can you close this tab", ["press"]),
])
def test_hand_commands(message, does):
    assert [s["do"] for s in hands.parse(message)] == does


@pytestmark_hands
@pytest.mark.parametrize("message", [
    "write a poem about cats", "what is a click", "open spotify", "salt and pepper", "hello", "play music",
    "open youtube and play lofi", "why does my mouse click twice", "",
])
def test_not_hand_commands(message):
    assert hands.parse(message) is None


@pytestmark_hands
def test_finding_the_right_button():
    items = names(("Search settings", "button"), ("Search", "text box"), ("Sign in to Chrome", "button"),
                  ("Sign in", "link"), ("", "text box"))
    assert hands.find("search box", items).role == "text box"
    assert hands.find("the sign in link", items).name == "Sign in"
    assert hands.find("serch settings", items).name == "Search settings"
    assert hands.find("banana", items) is None


@pytestmark_hands
def test_risky_steps_need_a_yes():
    send, green = names(("Send", "button"), ("Green", "button"))
    click = {"do": "click", "what": "send"}
    assert hands.risk(click, send, asked="click send") == ""          # the user named it
    assert hands.risk(click, send)                                    # the AI chose it
    assert hands.risk({"do": "click", "what": "ok"}, names(("Delete all files", "button"))[0], asked="click ok")
    assert hands.risk(click, green) == ""
    assert hands.risk({"do": "press", "keys": "alt+f4"})
    assert hands.risk({"do": "press", "keys": "enter"}, window_title="Mail")
    assert hands.risk({"do": "type", "text": "x"}, window_title="Windows PowerShell", asked="type x")


@pytestmark_hands
def test_ai_task_uses_ids_and_respects_no(engine, monkeypatch):
    items = names(("Name", "text box"), ("Send", "button"))
    did, answers = [], ["press #1\npress #9", "press #2\ntype \"never\"", 'done "x"']

    class Fake:
        closed, note = [], ""
        stopping = False
        check = staticmethod(lambda: None)
        look = staticmethod(lambda: (hands.Window(1, "Form", 1, (0, 0, 9, 9)), items))

        def do(self, step, asked="", element=None):
            did.append((element.name, asked))
            return "Okay, I didn't press it, Daddy." if element.name == "Send" else ""

    engine._hands = Fake()
    engine._say_aside = lambda t: None
    monkeypatch.setattr(engine, "_ask", lambda s, p: answers.pop(0))
    assert "didn't press" in engine._agent("fill in the form")
    assert did == [("Name", ""), ("Send", "")] and answers == ['done "x"']


def test_yes_no_and_stop_reach_an_open_question(engine):
    import threading
    engine._say_aside = lambda t: None
    for reply, expected in (("yes please", True), ("no", False)):
        got = []
        t = threading.Thread(target=lambda: got.append(engine._confirm('press "Send"')))
        t.start()
        while engine._answer != "waiting":
            pass
        engine.send_message(reply)
        t.join(2)
        assert got == [expected]


@pytestmark_hands
def test_never_types_into_the_wrong_box(monkeypatch):
    typed = []
    win = hands.Window(5, "Form", 1, (0, 0, 500, 500))
    name, secret = hands.Element("Name", "text box", (0, 0, 100, 20)), hands.Element("Pin", "text box", (0, 50, 100, 70), True)
    h = hands.Hands(lambda x, y: None, lambda t: True, None, None, lambda: set())
    for fn, value in {"windows": lambda skip=(): [win], "elements": lambda hwnd: [name, secret], "focus": lambda hwnd: True,
                      "click": lambda *a: None, "type_text": lambda text, check: typed.append(text)}.items():
        monkeypatch.setattr(hands, fn, value)
    click = lambda what: h.do({"do": "click", "what": what}, asked=what)  # noqa: E731
    monkeypatch.setattr(hands, "focused", lambda: (False, name.rect))
    assert click("pin") == "" and "password" in h.do({"do": "type", "text": "x"})     # even if focus went elsewhere
    assert click("name") == "" and h.do({"do": "type", "text": "ok"}) == ""
    monkeypatch.setattr(hands, "focused", lambda: (False, (300, 300, 400, 320)))
    assert "couldn't get into" in h.do({"do": "type", "text": "wrong place"})
    monkeypatch.setattr(hands, "focus", lambda hwnd: False)
    assert "in the way" in h.do({"do": "type", "text": "wrong window"})
    assert typed == ["ok"]


@pytestmark_hands
def test_command_lines_from_the_ai():
    items = names(("Name", "text box"), ("Send", "button"))
    read = lambda s: hands.parse_line(s, items)  # noqa: E731
    assert read("press #2")[0]["do"] == "click" and read("press #2")[1].name == "Send"
    assert read('type #1 "Hello \\"you\\""')[0]["text"] == 'Hello "you"'
    assert read("press ctrl+l")[0]["keys"] == "ctrl+l"
    assert read('open "wikipedia.org"')[0]["do"] == "goto" and read('open "Notepad"')[0]["do"] == "open"
    assert read('type 1 "Sam"')[1].name == "Name" and read('type 1 apple')[0]["text"] == "1 apple"
    assert read("- `scroll up`")[0]["dir"] == "up"
    assert read("press #9")[2] and read("Sure, I will help!")[2]
    assert hands.risk({"do": "type", "text": "hi\n"}) and not hands.risk({"do": "type", "text": "hi"})


# ── Ears ──────────────────────────────────────────────────
@pytest.mark.parametrize("said, ask", [
    ("Hey Angel, open notepad.", "open notepad."), ("Angel, scroll down.", "scroll down."), ("Hey angle open Chrome", "open Chrome"),
    ("Hey Anjal, what's the time?", "what's the time?"), ("Hey, Angel.", ""), ("Angel!", ""), ("Hey Enjil, play music", "play music"),
    ("Open notepad, Angel.", "Open notepad"), ("OK Angel click sign in", "click sign in"), ("Hi, hey Angel, hello", "hello"),
])
def test_she_knows_her_name(said, ask):
    from ears import called
    assert called(said) == (True, ask)


@pytest.mark.parametrize("said", [
    "I will go to the market tomorrow.", "Angel investors are rich.", "An angle of 90 degrees.", "Hey Andrew, come here.",
    "Hey guys, welcome back.", "She sings like an angel.", "Hello?", "Angles are measured in degrees.",
])
def test_not_her_name(said):
    from ears import called
    assert called(said)[0] is False


def test_ears_stay_closed_without_speech():
    import numpy as np
    from ears import CHUNK, Sentences
    s, rng = Sentences(), np.random.default_rng(0)
    assert not any(s.feed(rng.normal(0, level, CHUNK).astype(np.float32)) for level in (0.0001, 0.003, 0.05) for _ in range(150))


def test_who_she_answers(engine):
    import time
    sent, spoken = [], []
    engine.send_message = sent.append
    engine._speak = spoken.append
    engine._locked = lambda: False
    now = time.time
    engine.heard("we should buy milk", False, now())
    assert not sent                                         # not for her
    engine.heard("Angel, open notepad", False, now())
    assert sent.pop() == "open notepad"
    engine.heard("Hey Angel", False, now())
    time.sleep(0.5)
    assert spoken and not sent                              # "Yes, Daddy?" ...
    engine.heard("what time is it", False, now())
    assert sent.pop() == "what time is it"                  # ... and the next sentence needs no name
    engine.heard("we should buy milk", False, now())
    assert not sent
    engine.heard("scroll down", True, now())                # talk key
    assert sent.pop() == "scroll down"
    engine._saying = "I'm opening notepad for you"
    engine._last_spoke = now() + 1
    engine.heard("Opening notepad for you", False, now())   # her own voice from the speakers
    assert not sent
    engine._last_spoke, engine._locked = 0, lambda: True
    engine.heard("Angel, open notepad", False, now())       # a locked computer obeys nobody
    assert not sent


# ── Character ─────────────────────────────────────────────
def test_moods_and_lines():
    import soul
    mood = soul.Mood()
    mood.hear("you are so cute, thank you")
    happy = mood.now()
    mood.hear("shut up, you're stupid")
    mood.hear("useless")
    assert happy > 1 and mood.now() < 0
    mood.when -= 3600
    assert mood.now() == 0.5                                # she forgives
    said = [soul.line("called") for _ in range(20)]
    assert all(a != b for a, b in zip(said, said[1:]))
    assert "sulking" not in soul.prompt(mood) and "Angel" in soul.prompt(mood)


def test_sums():
    from soul import plain, sum_up
    assert "391" in sum_up("what is 17 times 23?") and "36!" in sum_up("what's 15% of 240")
    for other in ("what is love", "call 98765-43210", "2024-12-22", "10/0", "9**9**9", "why 2 + 2"):
        assert sum_up(other) == ""
    assert plain("You *need* to rest. *giggles softly*") == "You need to rest."


@pytest.mark.parametrize("message, kind", [
    ("what's on my screen?", "LOOK"), ("what does this window say", "LOOK"), ("read this page", "LOOK"),
    ("where's the save button", "SHOW"), ("show me how to change the font", "SHOW"),
    ("fill in the form", "DO"), ("turn on dark mode", "DO"),
    ("what is photosynthesis", "TALK"), ("my name is Sam", "TALK"), ("tell me a joke", "TALK"),
])
def test_what_kind_of_request(engine, monkeypatch, message, kind):
    monkeypatch.setattr(engine, "_client", object())
    monkeypatch.setattr(engine, "_ask", lambda *a: pytest.fail("needed the AI"))
    assert engine._sort(message) == kind


def test_speaks_in_sentences():
    from angel import AngelEngine
    cut = AngelEngine._sentences
    text = "Canberra! It's a really cool city, Daddy. Pi is 3.14 by the way. Ooh, I'm sleepy now."
    assert " ".join(cut(text)) == text and len(cut(text)) == 3
    assert cut("Hi!") == ["Hi!"] and cut("no dots at all") == ["no dots at all"]


def test_voice_falls_back_only_when_nothing_was_said(engine, monkeypatch, tmp_path):
    played = []
    monkeypatch.setattr(engine, "_play", played.append)

    def fetch(piece):
        if "bad" in piece:
            raise OSError("offline")
        f = tmp_path / f"{len(piece)}.mp3"
        f.write_bytes(b"x")
        return str(f)
    monkeypatch.setattr(engine, "_fetch_voice", fetch)
    assert engine._speak_edge("This is a good sentence. This one is a bad sentence.") and len(played) == 1
    assert not engine._speak_edge("This one is a bad sentence.")


@pytestmark_hands
def test_never_claims_what_was_not_done(engine, monkeypatch):
    import soul
    items = names(("Name", "text box"), ("Send", "button"))
    did, asked = [], []

    class Fake:
        closed, note = [], ""
        check = staticmethod(lambda: None)
        look = staticmethod(lambda: (hands.Window(1, "Form", 1, (0, 0, 9, 9)), items))

        def do(self, step, asked="", element=None):
            did.append(step["do"])
            return ""
    engine._hands = Fake()
    engine._say_aside = lambda t: None

    def ai(system, prompt):
        asked.append(prompt)
        return 'type #1 "Sam"'
    monkeypatch.setattr(engine, "_ask", ai)
    assert engine._agent("fill in Sam and send it") in soul.LINES["unsure"]
    assert did == ["click", "type"] and "still left" in asked[2]


def test_comes_back_after_a_crash_but_not_after_closing():
    crashes = []
    assert not angel.come_back(0, crashes, 0) and not crashes
    assert [angel.come_back(1, crashes, t) for t in (0, 10, 20, 30)] == [True, True, True, False]
    assert angel.come_back(1, crashes, 1000)          # long ago is forgotten


class TwoBrains:
    """A pretend Luna that can break, and a pretend local AI."""
    def __init__(self, engine):
        self.model, self.error, self.asked, self.answers = "luna", None, 0, []
        reply = lambda **k: types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="local"))])  # noqa: E731
        engine._client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=reply)))
        engine._openai_mode, engine._luna = True, self

    def ask(self, system, prompt, **more):
        self.asked += 1
        self.prompt = prompt
        if self.error:
            raise self.error
        return self.answers.pop(0) if self.answers else "luna"


def test_switches_to_the_local_ai_and_back(engine, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(angel.time, "time", lambda: now[0])
    brain = TwoBrains(engine)
    assert engine._ask("s", "q") == "luna" and "Luna right now" in engine.which_brain()
    brain.error = luna.LunaError("gone")
    assert engine._ask("s", "q") == "local" and "resting" in engine.which_brain()
    assert engine._ask("s", "q") == "local" and brain.asked == 2         # not asked again while resting
    brain.error = None
    now[0] += 61
    assert engine._ask("s", "q") == "luna"
    brain.error = luna.LunaError("usage limit", limit=True)
    engine._ask("s", "q")
    now[0] += 600
    assert not engine._luna_ready()
    now[0] += 301
    assert engine._luna_ready()
    assert [d["text"] for k, d in engine.sent if k == "notice"][:2] == ["Luna is resting, so I'm using my little brain", "Luna is back"]
    assert engine._ask("s", "q", quick=True) == "local"


@pytest.mark.parametrize("message, makes", [
    ("make a calculator", True), ("can you make me a pink to-do list", True), ("code a snake game", True),
    ("Angel, build me a simple website", True), ("create a timer app", True),
    ("make me happy", False), ("make the window bigger", False), ("open the calculator", False),
    ("set a timer for 5 minutes", False), ("write a poem about rain", False), ("what is a calculator", False),
])
def test_when_to_make_an_app(message, makes):
    assert bool(angel.MAKE_RE.match(message)) is makes


def test_apps_are_checked_closed_off_and_never_overwritten(tmp_path, monkeypatch):
    good = "Sure!\n```html\n<!DOCTYPE html><html><head><title>My: Calc?</title></head><body>hi</body></html>\n```"
    page = apps.clean(good)
    assert page.startswith("<!DOCTYPE") and page.endswith("</html>") and page.count("default-src 'none'") == 1
    assert apps.clean(page) == page and apps.clean("<!DOCTYPE html><html><head>cut off") == ""
    monkeypatch.setattr(apps, "FOLDER", str(tmp_path))
    names = [os.path.basename(apps.save(page)) for _ in range(2)]
    assert names == ["My Calc.html", "My Calc 2.html"]


def test_app_with_a_mistake_gets_one_repair_then_is_dropped(engine, monkeypatch):
    brain, opened = TwoBrains(engine), []
    page = "<!DOCTYPE html><html><head><title>A</title></head><body>%s</body></html>"
    monkeypatch.setattr(apps, "test", lambda p: "x is not defined" if "bad" in p else "")
    monkeypatch.setattr(apps, "save", lambda p, path=None: opened.append("bad" in p) or __file__)
    monkeypatch.setattr(apps, "show", lambda p: None)
    monkeypatch.setattr(engine, "_speak", lambda t: None)
    monkeypatch.setattr(engine, "_reply_aside", lambda t: None)
    brain.answers = [page % "bad", page % "fine"]
    engine._make("make a calculator")
    assert opened == [False] and "x is not defined" in brain.prompt
    brain.answers = [page % "bad", page % "bad"]
    engine._make("make a calculator")
    assert opened == [False]


def test_luna_gets_no_keys_and_no_tools(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    assert "secret" not in luna._env().values()
    assert "commandExecution" not in luna.ALLOWED and "shell_tool" in luna.OFF
    assert luna.LunaError and luna.Luna._problem({"message": "You've hit your usage limit"}).limit


def test_using_what_is_only_in_the_picture():
    view = hands.View(b"", (800, 600), (100, 50), 0.5)
    read = lambda line, v=view: hands.parse_line(line, [], v)  # noqa: E731
    assert read('click 40 20 "Green"')[0] == {"do": "click_at", "at": (180, 90), "what": "Green", "double": False}
    assert read("drag 0 0 10 10 20 0")[0]["points"] == [(100, 50), (120, 70), (140, 50)]
    assert "what it is" in read("click 40 20")[2] and "outside" in read('click 900 20 "x"')[2]
    assert "drag X1" in read("drag 1 2 3")[2] and "no picture" in read('click 40 20 "Green"', None)[2]
    assert hands.risk({"do": "click_at", "what": "Delete all"}) and hands.risk({"do": "drag"}, None, "Photos - File Explorer")
    trick = hands.Element("Pay now", "button", (0, 0, 9, 9))
    assert hands.risk({"do": "click_at", "what": "the blue picture"}, trick)       # Windows knows better than the AI
    assert not hands.risk({"do": "click_at", "what": "brush"}) and not hands.risk({"do": "drag"}, None, "Paint")
    assert hands.picture(hands.Window(1, "My vault - Bitwarden", 1, (0, 0, 500, 500))) is None


def test_drag_lets_go_when_the_user_takes_the_mouse(monkeypatch):
    sent, at = [], [0, 0]
    monkeypatch.setattr(hands, "_send", lambda *i: sent.append(i[0].mi.flags))
    monkeypatch.setattr(hands, "user32", types.SimpleNamespace(SetCursorPos=lambda x, y: at.__setitem__(slice(None), [x, y])))
    monkeypatch.setattr(hands, "cursor", lambda: tuple(at))
    hands.drag([(0, 0), (60, 0)])
    assert sent == [2, 4] and at == [60, 0]
    monkeypatch.setattr(hands, "cursor", lambda: (500, 500))
    with pytest.raises(hands.Stopped):
        hands.drag([(0, 0), (60, 0)])
    assert sent == [2, 4, 2, 4]


def test_pictures_only_leave_with_permission(engine, monkeypatch):
    brain = TwoBrains(engine)
    monkeypatch.setattr(hands, "picture", lambda w, i: "view")
    engine._hands = types.SimpleNamespace(target=lambda: types.SimpleNamespace(hwnd=1), seen=(1, (0, 0, 9, 9)))
    monkeypatch.setattr(angel, "LUNA_EYES", False)
    assert engine._see([]) is None
    monkeypatch.setattr(angel, "LUNA_EYES", True)
    assert engine._see([]) == "view"
    engine._hands.seen = (2, (0, 0, 9, 9))          # another window than the one in the list
    assert engine._see([]) is None
    engine._hands.seen = (1, (0, 0, 9, 9))
    brain.error = luna.LunaError("gone")
    engine._ask("s", "q")
    assert engine._see([]) is None                  # resting: nothing is even photographed


# ── Every language ────────────────────────────────────────
@pytest.mark.parametrize("said, ask", [
    ("एंजल, यूट्यूब खोलो!", "यूट्यूब खोलो!"), ("हे एंजल, तुम कैसी हो?", "तुम कैसी हो?"), ("एंजल", ""), ("एंग्जल, सुनो", "सुनो"), ("यूट्यूब खोलो एंजल", "यूट्यूब खोलो"),
    ("أنجل افتحي يوتيوب", "افتحي يوتيوب"), ("ஏன்ஜல் எப்படி இருக்கிறாய்?", "எப்படி இருக்கிறாய்?"), ("Энджел, открой Ютуб.", "открой Ютуб."),
    ("エンジェル youtube を開いて", "youtube を開いて"), ("엔젤 유튜브 열어줘", "유튜브 열어줘"), ("Angel 打开YouTube", "打开YouTube"),
    ("Ángel, ¿cómo estás?", "¿cómo estás?"), ("Angèle, comment vas-tu?", "comment vas-tu?"), ("Hola Angel, abre YouTube", "abre YouTube")])
def test_her_name_in_every_alphabet(said, ask):
    from ears import called
    yes, rest = called(said)
    assert yes and rest.lstrip("¿ ") == ask.lstrip("¿ ")


@pytest.mark.parametrize("said", ["अंग्रेजी बोलो", "इंजन खराब है", "अंगूर लाओ", "अंजलि मेरी बहन है", "англия большая страна", "انگلش بولو", "जंगल में",
                                  "엔진 소리", "エンジンがかからない", "are angels real", "naranjas y manzanas"])
def test_words_that_only_sound_like_her_name(said):
    from ears import called
    assert called(said)[0] is False


def test_yes_no_stop_in_every_language():
    from angel import is_stop, yes_or_no
    assert all(yes_or_no(w) is True for w in ("हाँ", "Sí!", "oui", "да", "はい", "yes please", "haan"))
    assert all(yes_or_no(w) is False for w in ("नहीं", "no", "nein", "нет", "いいえ", "don't", "nahi"))
    assert all(yes_or_no(w) is None for w in ("हाँ पर अभी नहीं", "sí pero no", "maybe", "open youtube"))
    assert not languages.YES & languages.NO
    assert is_stop("रुको!") and is_stop("stop") and is_stop("para") and not is_stop("stop the music later")


def test_knows_english_from_other_languages():
    for text in ("open youtube", "how are you", "close all these popups", "youtube", "what's on my screen", "make me a calculator"):
        assert languages.english(text), text
    for text in ("यूट्यूब खोलो", "youtube kholo", "abre youtube", "wie geht es dir", "aaj main thak gaya hoon", "打开YouTube"):
        assert not languages.english(text), text


def test_reads_the_brains_two_lines():
    assert languages.understood('LANGUAGE: Hindi\nDO: open notepad and type "नमस्ते"') == ("Hindi", 'open notepad and type "नमस्ते"', "")
    assert languages.understood("LANGUAGE: Spanish\nSAY: ¡Muy bien!\n¿Y tú?") == ("Spanish", "", "¡Muy bien!\n¿Y tú?")
    assert languages.understood("TALK") == ("", "", "")


def test_choosing_languages():
    assert languages.wanted("Listen in Tamil and English.") == ["ta", "en"]
    assert languages.wanted("listen in every language") == []
    assert languages.wanted("I speak Hindi") == ["hi"]
    assert languages.wanted("listen to me") is None and languages.wanted("I speak loudly") is None


class PretendLuna:
    def __init__(self, answers):
        self.answers = answers

    def ask(self, system, text, timeout=25, image=None):
        for key, answer in self.answers.items():
            if key in system:
                return answer
        raise RuntimeError("not expected")


def speaking(engine, monkeypatch, answers):
    said = []
    monkeypatch.setattr(engine, "_speak", said.append)
    monkeypatch.setattr(engine, "_learn_lines", lambda tongue: None)
    monkeypatch.setattr(engine, "_luna", PretendLuna(answers), raising=False)
    monkeypatch.setattr(engine, "_luna_ready", lambda: True)
    monkeypatch.setattr(engine, "_client", object())
    monkeypatch.setattr(engine, "_openai_mode", True, raising=False)
    monkeypatch.setattr(engine, "_known_lines", {})
    return said


def test_order_in_hindi_is_done_and_answered_in_hindi(engine, monkeypatch):
    said = speaking(engine, monkeypatch, {"NOT IN ENGLISH": "LANGUAGE: Hindi\nDO: open YouTube", "Translate what Angel": "यूट्यूब खोल रही हूँ, Daddy"})
    done = []
    monkeypatch.setattr(engine, "_handle_pc_command", lambda text: done.append(text) or "Opening YouTube for you, Daddy~")
    engine._process("यूट्यूब खोलो")
    assert done == ["open YouTube"] and said == ["यूट्यूब खोल रही हूँ, Daddy"] and engine._tongue == "Hindi"


def test_talk_in_hindi_is_answered_in_one_go(engine, monkeypatch):
    said = speaking(engine, monkeypatch, {"NOT IN ENGLISH": "LANGUAGE: Hindi\nSAY: मैं अच्छी हूँ! [gesture:nod]"})
    engine._process("तुम कैसी हो?")
    assert said == ["मैं अच्छी हूँ!"] and engine._history[-1]["content"].startswith("मैं")
    assert engine._local("On it!", wait=False) == ""          # not learned yet: better silent than late
    engine._known_lines = {"Hindi": {"On it!": "अभी करती हूँ!"}}
    assert engine._local("[gesture:nod] On it!", wait=False) == "[gesture:nod] अभी करती हूँ!"


def test_saving_a_setting_keeps_the_others(tmp_path, monkeypatch):
    import angel
    monkeypatch.setattr(angel, "BASE_DIR", str(tmp_path))
    monkeypatch.setenv("SPEECH_LANGUAGE", "auto")
    (tmp_path / ".env").write_bytes(b"LUNA=on\r\nSPEECH_LANGUAGE=en\r\n# note\r\n")
    angel.save_setting("SPEECH_LANGUAGE", "ta,en")
    assert (tmp_path / ".env").read_bytes() == b"LUNA=on\r\n# note\r\nSPEECH_LANGUAGE=ta,en\r\n"


# ── Closing windows ───────────────────────────────────────
@pytest.fixture
def desk(monkeypatch):
    """A pretend desktop: a browser in front, a terminal and Notepad behind it."""
    programs = {1: "chrome", 2: "windowsterminal", 3: "notepad", 4: "chrome"}
    monkeypatch.setattr(hands.Window, "program", property(lambda w: programs[w.pid]))
    open_ = [hands.Window(1, "YouTube - Google Chrome", 1, (0, 0, 900, 700)), hands.Window(2, "working on it", 2, (0, 0, 900, 700)),
             hands.Window(3, "notes - Notepad", 3, (0, 0, 900, 700))]
    monkeypatch.setattr(hands, "windows", lambda skip=(): list(open_))
    monkeypatch.setattr(hands, "focus", lambda hwnd: True)
    monkeypatch.setattr(hands, "elements", lambda hwnd: [hands.Element("Close", "button", (860, 5, 890, 30))])
    monkeypatch.setattr(hands.time, "sleep", lambda s: None)

    def front_closes(*_):
        open_.pop(0)
    monkeypatch.setattr(hands, "click", front_closes)
    monkeypatch.setattr(hands, "press", front_closes)
    monkeypatch.setattr(hands.user32, "PostMessageW", lambda hwnd, *_: open_.remove(next(w for w in open_ if w.hwnd == hwnd)), raising=False)
    asked = []
    h = hands.Hands(lambda x, y: None, lambda q: asked.append(q) or False, None, None, lambda: ())
    monkeypatch.setattr(h, "check", lambda: None)
    return types.SimpleNamespace(h=h, open=open_, asked=asked)


@pytestmark_hands
def test_close_the_browser_closes_only_the_browser(desk):
    desk.h.begin("close the browser")
    step = hands.parse("close the browser")[0]
    assert desk.h.do(step, asked="close the browser") == ""
    assert [w.hwnd for w in desk.open] == [2, 3] and not desk.asked
    assert "don't see browser open" in desk.h.do(step, asked="close the browser")       # again: nothing else is touched
    assert [w.hwnd for w in desk.open] == [2, 3]


@pytestmark_hands
def test_the_ai_cannot_press_x_on_window_after_window(desk):
    x = hands.Element("Close", "button", (860, 5, 890, 30))
    press_x = {"do": "click", "what": "Close", "button": "left", "double": False}
    desk.h.begin("close the browser")
    assert desk.h.do(press_x, element=x) == "" and desk.h.closed == ["YouTube - Google Chrome"]
    assert desk.h.do(press_x, element=x) == "Okay, I left it open, Daddy."             # the terminal: asked, not closed
    assert desk.h.do({"do": "press", "keys": "alt+f4"}).startswith("Okay, I") and desk.h.do({"do": "press", "keys": "ctrl+w"}).startswith("Okay, I")
    assert [w.hwnd for w in desk.open] == [2, 3] and len(desk.asked) == 3


@pytestmark_hands
def test_the_ai_asks_before_closing_what_nobody_mentioned(desk):
    desk.h.begin("open spotify")
    assert desk.h.do({"do": "close", "what": "notepad"}).startswith("Okay, I") and len(desk.open) == 3
    desk.h.begin("close this")                                                          # a terminal in front always asks
    desk.open.pop(0)
    assert desk.h.do({"do": "window", "op": "clo"}, asked="close this").startswith("Okay, I") and len(desk.open) == 2


@pytestmark_hands
def test_which_window_is_meant(desk):
    names = lambda what: [w.hwnd for w in hands.called_so(what, desk.open)]
    assert names("browser") == names("chrome") == names("youtube") == [1] and names("notepad") == [3] and names("terminal") == [2]
    assert names("spotify") == [] and names("notes") == []
    desk.h.begin("close all windows")
    assert "one window at a time" in desk.h.do(hands.parse("close all windows")[0], asked="close all windows") and len(desk.open) == 3


@pytestmark_hands
@pytest.mark.parametrize("message", ["close the popup", "close your eyes", "I am close to finishing", "exit full screen", "close"])
def test_not_a_close_command(message):
    assert hands.parse(message) is None


# ── Never the wrong window ────────────────────────────────
@pytest.mark.parametrize("said", ["stop", "stop stop", "please stop", "stop now", "stop that", "no stop", "hey stop", "cancel that", "Angel, stop it!", "okay stop"])
def test_stop_in_many_wordings(said):
    assert angel.is_stop(said)


@pytest.mark.parametrize("said", ["stop the music", "stop by the shop", "wait for me at home", "don't stop", "cancel my order"])
def test_not_stop(said):
    assert not angel.is_stop(said)


@pytestmark_hands
def test_types_nothing_when_the_app_does_not_open(desk, monkeypatch):
    typed = []
    monkeypatch.setattr(hands, "type_text", lambda text, check: typed.append(text))
    monkeypatch.setattr(hands, "focused", lambda: None)
    for answer in ("Couldn't open excel, Daddy: error", "Opening excel for you, Daddy~"):       # failed, or never came to the front
        desk.h.begin()
        desk.h.open_app = lambda name: answer
        for step in hands.parse("open excel and type hello"):
            said = desk.h.do(step, asked="open excel and type hello")
            if said:                                # _use_hands stops at the first problem
                break
        assert said and not typed


@pytestmark_hands
def test_looks_again_when_another_window_came(desk):
    save = hands.Element("Close", "button", (400, 300, 440, 320))
    desk.h.begin("save the form")
    desk.h.look()
    desk.open.reverse()                                      # something else is in front now
    assert "look again" in desk.h.do({"do": "click", "what": "Close", "button": "left", "double": False}, element=save)
    assert len(desk.open) == 3


@pytestmark_hands
def test_more_things_need_a_yes():
    click = {"do": "click", "what": "x"}
    for name in ("Don't Save", "Overwrite", "Empty Recycle Bin", "Clear browsing data", "Log off", "Proceed to payment", "Löschen", "हटाएं", "भेजें", "削除"):
        assert hands.risk(click, names((name, "button"))[0]), name
    assert hands.risk(click, names(("Post", "button"))[0], asked="click posts") and not hands.risk(click, names(("Post", "button"))[0], asked="click post")
    assert hands.risk({"do": "press", "keys": "ctrl+c"}, window_title="Windows PowerShell", asked="copy that")
    assert hands.closing_keys(hands.parse_keys("ctrl+shift+w")) and not hands.closing_keys(hands.parse_keys("ctrl+s"))


@pytestmark_hands
def test_dictated_text_stays_text():
    assert hands.parse("type dear team, save this, undo that") == [{"do": "type", "text": "dear team, save this, undo that"}]
    assert [s["do"] for s in hands.parse("type hello and press enter")] == ["type", "press"]


def test_a_laugh_is_not_a_yes():
    assert all(angel.yes_or_no(w) is None for w in ("Ha!", "Oo", "Da", "Haha"))


def test_ears_move_to_the_processor_when_the_graphics_card_is_full(monkeypatch):
    import ears
    w = ears.Writer.__new__(ears.Writer)
    loaded = []

    class Full:
        encode = None

        def transcribe(self, *a, **k):
            raise RuntimeError("CUDA failed with error out of memory")

    class Fine:
        encode = None

        def transcribe(self, *a, **k):
            return [], "info"
    w.model = Full()
    monkeypatch.setattr(ears.Writer, "_load", staticmethod(lambda *a: loaded.append(a) or Fine()))
    assert w._words([0], None) == ("", "info") and loaded == [("small", "cpu", "int8")]
    w._words([0], None)
    assert len(loaded) == 1


def test_only_one_angel(monkeypatch, capsys):
    import socket
    first = socket.socket()
    first.bind(("127.0.0.1", 0))
    monkeypatch.setattr(angel, "HERE_PORT", first.getsockname()[1])
    monkeypatch.setattr(angel, "AngelEngine", lambda: pytest.fail("a second Angel started"))
    monkeypatch.setattr(angel.time, "sleep", lambda s: None)
    angel.main()
    assert "already here" in capsys.readouterr().out
    first.close()


# ── Understood the right way ──────────────────────────────
@pytest.mark.parametrize("said, want", [
    ("haan?", None), ("हाँ?", None), ("okay no", None), ("yes wait", None), ("yeah right", None),
    ("yes yes", True), ("Yes, go ahead.", True), ("no, no, no!", False), ("don't send it", False), ("not yet", False), ("no don't", False)])
def test_answers_to_a_question(said, want):
    assert angel.yes_or_no(said) is want


def test_calling_her_is_not_a_yes(engine):
    engine._answer = "waiting"
    engine._locked = lambda: False
    engine.heard("Okay, Angel.", False, angel.time.time())
    assert engine._answer == "waiting"
    engine.heard("Yes, Angel.", False, angel.time.time())
    assert engine._answer == "yes"


def shorter(text):
    return angel.TAIL_RE.sub(r"\1", angel.LEAD_RE.sub("", text))


@pytestmark_hands
@pytest.mark.parametrize("said", ["Close the browser, please.", "Okay, close the browser.", "close the browser now", "I want you to close the browser"])
def test_polite_words_change_nothing(said):
    assert hands.parse(shorter(said)) == [{"do": "close", "what": "browser"}]


@pytestmark_hands
@pytest.mark.parametrize("said", ["write something nice", "write three sentences about dogs", "enter the room", "type a letter to my boss",
                                  "choose one", "choose a name for my cat", "hit me with a joke", "go back to english", "type hi mom and send it"])
def test_not_typed_or_clicked(said):
    assert hands.parse(said) is None


@pytestmark_hands
def test_full_stops_from_speech():
    assert hands.parse("Type hello. Then press enter.") == [{"do": "type", "text": "hello"}, {"do": "press", "keys": "enter"}]
    assert hands.parse("write happy birthday mom") == [{"do": "type", "text": "happy birthday mom"}]


def test_microphone_is_not_the_speaker():
    assert angel.parse_pc_command("mute") and angel.parse_pc_command("mute the sound")
    assert not angel.parse_pc_command("mute my microphone") and not angel.parse_pc_command("continue")


def test_writing_about_an_app_is_not_making_one():
    assert not angel.MAKE_RE.match("write me a story about a clock") and not angel.MAKE_RE.match("create a calendar event for tomorrow")
    assert angel.MAKE_RE.match("make me a to-do list") and angel.MAKE_RE.match("write code for a calculator")


@pytest.mark.parametrize("said, seconds, label", [
    ("remind me in 1 hour and 30 minutes to sleep", 5400, "sleep"), ("remind me in half an hour to eat", 1800, "eat"),
    ("can you remind me to call mom in ten minutes", 600, "call mom"), ("don't remind me in 5 minutes", None, None), ("remind me tomorrow to eat", None, None)])
def test_reminder_wordings(engine, said, seconds, label):
    assert engine._reminders.parse_reminder(said) == (seconds, label)


def test_reminder_at_a_clock_time(engine):
    r, now = engine._reminders, angel.datetime.datetime(2026, 1, 5, 14, 0)
    assert r._until(5, 0, "p", now) == 3 * 3600 and r._until(5, 0, "a", now) == 15 * 3600
    assert r._until(5, 30, "", now) == 3.5 * 3600 and r._until(1, 0, "", now) == 11 * 3600 and r._until(12, 0, "p", now) == 22 * 3600
    seconds, label = r.parse_reminder("remind me at 5:30 pm to call mom")
    assert 0 < seconds <= 86400 and label == "call mom"


@pytest.mark.parametrize("said, yes", [("Pause the music, Angel.", True), ("Angel are you there?", True), ("I love you, Angel.", True), ("What is a right angle?", False),
                                       ("Hi Anjali, please send me the file", False), ("So Angela said she would delete the file", False), ("Hey Daniel", False)])
def test_who_is_being_called(said, yes):
    from ears import called
    assert called(said)[0] is yes


# ── Not every sound is for her ────────────────────────────
def writer(home, answers):
    """A Writer whose Whisper guesses answers[None] first, and writes answers[code] when the language is given."""
    import ears
    w = ears.Writer.__new__(ears.Writer)
    w.home, w.languages, w.lock, w.clear = home, [], angel.threading.Lock(), True

    def words(sound, language):
        text, code, sure, w.score = answers[language]
        return text, types.SimpleNamespace(language=code, language_probability=sure, all_language_probs=[(code, sure)])
    w._words, w._anyone = words, lambda sound: True
    return w


HELLO = {"en": ("Hello?", "en", 1, -0.39), "ur": ("ہلو", "ur", 1, -0.48), "hi": ("हलो", "hi", 1, -0.77), "de": ("Hallo?", "de", 1, -0.1)}
ACHA = {"en": ("A-cha!", "en", 1, -0.82), "ur": ("اچھا", "ur", 1, -0.10), "hi": ("अच्चा", "hi", 1, -0.31)}


@pytest.mark.parametrize("guess, home, rest, want", [                       # numbers from real clips
    (("Hallo?", "de", 0.75, -0.1), ["en", "ur", "hi"], HELLO, "Hello?"),    # a short English word that sounded German
    (("Hallo?", "de", 0.75, -0.1), ["en", "de"], HELLO, "Hallo?"),          # but not on a German computer
    (("アチャ", "ko", 0.69, -0.5), ["en", "ur", "hi"], ACHA, "اچھا"),
    (("A chock.", "en", 0.33, -0.8), ["en", "ur", "hi"], ACHA, "اچھا"),
    (("Wie geht es dir", "de", 0.99, -0.1), ["en", "ur", "hi"], {}, "Wie geht es dir"),
    (("தமிழ்", "ta", 0.4, -0.3), ["en", "hi"], {}, "தமிழ்"),
    (("okay", "en", 0.9, -0.1), ["en"], {}, "okay")])
def test_the_language_that_fits_best(guess, home, rest, want):
    import numpy as np
    w = writer(home, {None: guess, **rest})
    assert w(np.ones(16000, np.float32)) == want and w.clear


def test_noise_does_not_keep_a_talk_going(engine, monkeypatch):
    got = []
    monkeypatch.setattr(engine, "send_message", got.append)
    engine._locked = lambda: False
    now = angel.time.time

    def says(text, **more):
        engine._awake_until = now() + 8
        engine.heard(text, False, now(), **more)
    says("mumble mumble", clear=False)
    assert got == []
    for i in range(9):
        says(f"and sentence {i}")
    assert len(got) == 5                                    # a TV can't talk with her forever
    engine.heard("Angel, are you there?", False, now())
    says("nice to hear")
    assert len(got) == 7
    with engine._busy:
        says("somebody else in the room")
    assert len(got) == 7


def test_new_words_replace_the_old_request(engine, monkeypatch):
    done = []
    monkeypatch.setattr(engine, "_process", done.append)
    engine._busy.acquire()                                  # she is thinking
    threads = []
    for text in ("first", "second", "third"):
        threads.append(angel.threading.Thread(target=engine._send_thread, args=(text,)))
        threads[-1].start()
        angel.time.sleep(0.05)
    angel.time.sleep(0.7)
    engine._busy.release()
    for t in threads:
        t.join(5)
    assert done == ["third"] and not engine._interrupt.is_set()


def test_listens_only_once_to_a_sentence():
    import ears
    w, count = ears.Writer.__new__(ears.Writer), []
    model = w._listen_once(types.SimpleNamespace(encode=lambda f: count.append(f) or f"heard {f}"))
    w._listened, w._short = None, True
    assert model.encode("a") == "heard a" and model.encode("a again") == "heard a" and count == ["a"]
    w._listened, w._short = None, False                     # a very long one comes in parts
    assert model.encode("part 1") == "heard part 1" and model.encode("part 2") == "heard part 2"


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_sprint_and_jump_is_not_the_talk_key(engine, monkeypatch):
    import ctypes
    keys, playing = {"down": True}, {"now": True}

    class Done(Exception):
        pass
    steps = iter(range(12))

    def sleep(_):
        i = next(steps, None)
        if i is None:
            raise Done
        if i == 4:                                          # keys released, and the game is closed
            keys["down"], playing["now"] = False, False
        if i == 6:
            assert not engine._ears.holding
            keys["down"] = True
    engine._ears = types.SimpleNamespace(holding=False)
    monkeypatch.setattr(engine, "_in_game", lambda: playing["now"])
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(user32=types.SimpleNamespace(GetAsyncKeyState=lambda k: 0x8000 if keys["down"] else 0)))
    monkeypatch.setattr(angel.time, "sleep", sleep)
    with pytest.raises(Done):
        engine._talk_key()
    assert engine._ears.holding                             # outside the game it works


def test_noise_is_not_a_sentence_in_any_language():
    import ears
    import numpy as np
    noise = np.random.default_rng(3).normal(0, 0.1, ears.RATE * 2).astype(np.float32)
    assert not ears.Writer._anyone(noise) and not ears.Writer._anyone(np.zeros(ears.RATE, np.float32))
    w = writer(["en", "ur", "hi"], {None: ("Yeah.", "en", 0.4, -1.1), "ur": ("موسیقی", "ur", 1, -0.1)})
    w._anyone = lambda sound: False
    assert w(noise) == "" and not w.clear
