"""The program around her: window, tray, menu, icon, notices, files that work without internet, and orders about herself."""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LUNA"] = os.environ["LUNA_EYES"] = "off"
import angel  # noqa: E402

HOME = angel.BASE_DIR
read = lambda *path: open(os.path.join(HOME, *path), encoding="utf-8", newline="").read().replace("\r\n", "\n")  # noqa: E731


# ── Without internet ──────────────────────────────────────
def test_her_page_needs_nothing_from_outside():
    page = read("web", "index.html")
    rules = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
    assert not re.search(r"https?:", rules) and re.findall(r"wss?://[^\s;]+", rules) == ["ws://127.0.0.1:7772"]
    assert not re.search(r'(?:src|href)="(?:https?:)?//', page)
    assert not re.search(r"@import|url\((?!fonts/)", read("web", "vendor", "fonts.css"))
    for name in re.findall(r"url\(([^)]+)\)", read("web", "vendor", "fonts.css")):
        assert os.path.getsize(os.path.join(HOME, "web", "vendor", name)) > 1000


def test_only_her_own_scripts_run():
    page = read("web", "index.html")
    allowed = re.search(r"script-src ([^;]+);", page)[1]
    assert "unsafe" not in allowed
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
    assert len(inline) == 1 and not re.search(r"<[^>]+\son\w+=", page)              # onclick="..." would not work
    assert base64.b64encode(hashlib.sha256(inline[0].encode()).digest()).decode() in allowed
    for path in json.loads(inline[0])["imports"].values():
        assert os.path.exists(os.path.join(HOME, "web", path))


def test_every_import_is_there():
    known = json.loads(re.search(r'<script type="importmap">(.*?)</script>', read("web", "index.html"), re.S)[1])["imports"]
    seen, todo = set(), ["web/mate.js", "web/avatar.js"]
    while todo:
        file = todo.pop()
        if file in seen:
            continue
        seen.add(file)
        for name in re.findall(r"""(?:^|[;}])\s*import\b[^'"();]*?["']([^'"]+)["']""", read(file), re.M):
            place = os.path.join(os.path.dirname(file), name.split("?")[0])
            for short, path in known.items():
                if name == short or short.endswith("/") and name.startswith(short):
                    place = os.path.join("web", path + name[len(short):])
            place = os.path.normpath(place).replace("\\", "/")
            assert os.path.exists(os.path.join(HOME, place)), f"{file} asks for {name}"
            todo.append(place)
    assert len(seen) == 8


def test_the_files_of_others_are_small_and_have_their_licences():
    size, licences = 0, []
    for folder, _, files in os.walk(os.path.join(HOME, "web", "vendor")):
        size += sum(os.path.getsize(os.path.join(folder, f)) for f in files)
        licences += [f for f in files if f.startswith("LICENSE")]
    assert size < 2.5e6 and len(licences) == 5


def test_the_page_gets_the_right_kinds_of_files():
    kinds = angel.SilentHandler.extensions_map
    assert kinds[".js"] == "text/javascript" and kinds[".css"] == "text/css" and kinds[".svg"] == "image/svg+xml"


# ── Her icon ──────────────────────────────────────────────
def test_icon():
    with open(os.path.join(HOME, "art", "angel.ico"), "rb") as f:
        ico = f.read()
    n = struct.unpack("<HHH", ico[:6])[2]
    sizes = [struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i]) for i in range(n)]
    assert [s[0] or 256 for s in sizes] == [16, 20, 24, 32, 40, 48, 64, 128, 256]
    assert all(ico[s[7]:s[7] + 8] == b"\x89PNG\r\n\x1a\n" and s[7] + s[6] <= len(ico) for s in sizes)

    def png(name):
        with open(os.path.join(HOME, "art", name), "rb") as f:
            return struct.unpack(">II", f.read(24)[16:])
    assert png("angel.png") == (512, 512)
    assert png("tray.png") == (16, 16) and png("tray@2x.png") == (32, 32)
    assert png("trayTemplate.png") == (18, 18) and png("trayTemplate@2x.png") == (36, 36)


# ── Orders about herself ──────────────────────────────────
import herself  # noqa: E402
import settings  # noqa: E402
import update  # noqa: E402


@pytest.fixture
def girl(tmp_path, monkeypatch):
    """The engine, with her desktop window there"""
    e = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False)
    e.sent, e.told, e.ended, e._shell = [], [], [], object()
    monkeypatch.setattr(e, "_emit", lambda kind, data: e.sent.append((kind, data)))
    monkeypatch.setattr(e, "_confirm", lambda action: e.told.append(action) or e.says)
    monkeypatch.setattr(update, "message", lambda engine, msg: e.told.append(msg))
    monkeypatch.setattr(herself, "_later", lambda engine, what: e.ended.append(what))
    monkeypatch.setattr(herself, "appear", lambda engine, seconds=8: setattr(engine, "_hidden", False))
    monkeypatch.setattr(e, "hands", lambda: object())
    e.says = True
    return e


def did(girl, message):
    """What such a message sets off, in one word"""
    girl.sent.clear(), girl.told.clear(), girl.ended.clear()
    says = herself.answer(girl, message)
    if says is None:
        return ""
    assert says and re.search(r"[.!?]$", says)
    kinds = [k if k != "open_settings" else f"settings {d['page']}".strip() for k, d in girl.sent] + [m["type"] if isinstance(m, dict) else "asks" for m in girl.told]
    return " ".join(kinds + ["ends"] * len(girl.ended)) or "says"


@pytest.mark.parametrize("want, orders", [
    ("hide", ["hide", "Hide!", "hide yourself", "go away for a while", "Angel, can you hide please?", "go away", "leave me alone for now", "hide for a bit", "make yourself invisible", "disappear", "hide until I call you", "hide for 10 minutes"]),
    ("come_back", ["come back", "come back please", "Angel, come back!", "show yourself", "where are you?", "where did you go", "are you still there?", "come back to my screen", "I can't see you", "come out", "unhide"]),
    ("ends", ["restart", "restart yourself", "reboot yourself", "Angel, restart yourself please", "close yourself", "goodbye angel", "Goodbye!", "go to sleep for today", "shut yourself down", "turn yourself off", "that's all for today", "quit angel", "close angel"]),
    ("asks ends", ["bye", "bye bye angel", "see you tomorrow"]),
    ("settings", ["open your settings", "show me your settings", "your settings", "open angel's settings", "can you open your settings window"]),
    ("settings voice", ["change your voice", "open your voice settings", "I don't like your voice", "use another voice", "talk in a different voice"]),
    ("settings about check_updates", ["check for updates", "check for a new version", "is there a new version of you?", "are you up to date", "update yourself", "look for updates"]),
    ("says", ["what version are you?", "which version are you", "what's your version", "your version number"]),
    ("settings help", ["what can you do?", "What can you do for me", "what else can you do", "help", "what can I say to you?", "show me what you can do"]),
])
def test_orders_about_herself(girl, want, orders):
    for order in orders:
        girl._hidden = False
        assert did(girl, order) == want, order


@pytest.mark.parametrize("on, orders", [
    (True, ["start with my computer", "start when I turn on my computer", "always start with the computer", "open yourself when my pc starts", "start yourself when windows starts", "launch at startup", "turn on autostart", "come with my computer automatically"]),
    (False, ["don't start with my computer", "do not start when I turn on my laptop", "stop starting with my computer", "never start with windows", "turn autostart off"]),
])
def test_starting_with_the_computer(girl, monkeypatch, on, orders):
    for order in orders:
        monkeypatch.setattr(update, "about", lambda: {"autostart": on})
        assert did(girl, order) == "autostart" and girl.told == [{"type": "autostart", "on": on}], order
        monkeypatch.setattr(update, "about", lambda: {"autostart": not on})            # it did not work: she doesn't claim it did
        assert "settings about" in did(girl, order) and "didn't work" in herself.answer(girl, order)


@pytest.mark.parametrize("message", """hide this window|hide the taskbar|hide my desktop icons|hide the message|go away party ideas|leave me a note|hide and seek|where are you from?|where are you going on holiday|where are my files|are you there yet with the report
close the browser|close this|close the window|close it|close notepad|close all tabs|quit chrome|exit the game|exit full screen|shut down|shut down the computer|turn off the lights|turn off the screen|turn off wifi|go to sleep|go to sleep mode|sleep|good night|sleep well|goodbye my lover lyrics|bye bye birdie|type goodbye|say goodbye to Sara
restart my computer|restart the computer|restart windows|restart the song|restart chrome|restart the router|reboot|reboot the pc|restart the video
open settings|open windows settings|open the settings|open chrome settings|open bluetooth settings|settings|change the settings|change the voice of the video|change my voice|open your eyes|show me your moves|change your mind|change your clothes
come back to the last page|come back at 5|go back|come on|come here|remind me to come back|show me|show the desktop|show my files|come back home lyrics
check for updates in chrome|check for windows updates|check my email|is there a new version of minecraft|update chrome|update my drivers|update windows|update the list|install the update for discord|what version of windows do i have|what version is this|what is a version|which version of python is installed
start my computer|start chrome with my computer|open spotify when i start my computer|don't start the video|start with the first one|start the timer|start a new line|when does my computer start|start when i say go
what can you do with a drill|what can you do about noise|help me with my homework|help me write an email|what can i cook|how do i use excel|how can i use this app|what are your hobbies|what are you doing|how are you|i want you to write a poem|i need a new voice recorder|see you later alligator meaning""".replace("\n", "|").split("|"))
def test_not_about_herself(girl, message):
    assert did(girl, message) == "", message


def test_hiding_for_some_minutes_and_ways_back(girl):
    m = herself.HIDE.fullmatch("hide for half an hour")
    assert herself._seconds(m) == 1800 and herself._seconds(herself.HIDE.fullmatch("go away for 20 minutes")) == 1200
    girl._wake_active = True
    assert "come back" in herself.answer(girl, "hide")
    girl._hidden, girl._wake_active = False, False
    assert "come back" not in herself.answer(girl, "hide")                      # she wouldn't hear it
    girl._hidden = True
    assert "already" in herself.answer(girl, "hide")
    girl._hidden = True
    assert did(girl, "come here") == "come_back"                                # when she can be seen it belongs to "looks"
    girl._shell, girl._hidden = None, False
    assert did(girl, "hide") == "says"                                          # in a browser there is nothing to hide


def test_closing_asks_when_something_would_be_missed(girl):
    t = angel.threading.Timer(1, print)
    t.fire_at = angel.time.time() + 1800
    girl._reminders.pending = lambda: [t]
    assert did(girl, "close yourself") == "asks ends" and "remind you" in girl.told[0]
    girl.says = False
    assert did(girl, "goodbye angel") == "asks" and "staying" in herself.answer(girl, "close yourself")
    t.fire_at += 7200
    assert did(girl, "close yourself") == "ends"
    girl._working = True
    assert did(girl, "close yourself") == "asks"


def test_hidden_from_screen_sharing(girl, monkeypatch):
    changed = []
    monkeypatch.setattr(settings, "change", lambda e, name, value: changed.append((name, value)))
    for order in ("hide yourself from screen sharing", "hide from recordings", "hide during calls", "don't hide from screen sharing"):
        assert herself.answer(girl, order)
    if os.name == "nt" or sys.platform == "darwin":
        assert changed == [("PRIVATE_WINDOW", "on")] * 3 + [("PRIVATE_WINDOW", "off")]
        assert settings.row("PRIVATE_WINDOW").default == "off"
    else:
        assert not changed


def test_her_window_gets_what_it_missed(girl):
    girl._memory.save("user", "tell me a joke")
    girl._memory.save("assistant", "[gesture:nod] Here is one, Daddy!")
    history, = herself.missed(girl)
    assert [who for who, _ in history["messages"]] == ["user", "assistant"] and "gesture" not in history["messages"][1][1]
    girl._answer, girl._question = "waiting", "Should I delete it?"
    assert [m["type"] for m in herself.missed(girl)] == ["history", "message", "confirm"]


def test_games_are_noticed_while_she_is_hidden(girl, monkeypatch):
    games = [False, True, True, False]
    monkeypatch.setattr(girl, "_in_game", lambda: games.pop(0) if len(games) > 1 else setattr(girl, "_hidden", False) or games[0])
    monkeypatch.setattr(herself.time, "sleep", lambda s: None)
    herself.shell(girl, girl._shell, True)
    for _ in range(100):
        if not girl._watching:
            break
        angel.threading.Event().wait(0.02)
    assert [d["on"] for k, d in girl.sent if k == "game"] == [False, True, False]


def test_settings_open_in_the_browser_without_her_window(tmp_path, monkeypatch):
    e, opened = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False), []
    monkeypatch.setattr(angel.webbrowser, "open", opened.append)
    e._emit("open_settings", {"page": "voice"})
    e._shell = object()
    e._emit("open_settings", {"page": "voice"})
    assert opened == ["http://127.0.0.1:7771/settings.html?page=voice"]
