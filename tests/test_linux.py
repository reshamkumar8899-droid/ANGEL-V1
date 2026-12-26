"""Her hands on Linux. Most of it runs on every computer, with pretend programs; the last part needs a real Linux screen."""
import os
import subprocess
import sys
import time

import pytest

import hands_linux as h
from hands_linux import _Win

real = pytest.mark.skipif(not sys.platform.startswith("linux") or not os.getenv("DISPLAY"), reason="needs a Linux screen")


def test_everything_hands_asks_for_is_there():
    import re
    with open(os.path.join(os.path.dirname(h.__file__), "hands.py"), encoding="utf-8") as f:
        wanted = re.findall(r'"(\w+)"', re.search(r"^from_system = \((.*?)\)", f.read(), re.S | re.M)[1])
    assert len(wanted) > 30 and all(hasattr(h, name) for name in wanted)


# ── Names ─────────────────────────────────────────────────
@pytest.mark.parametrize("title, program, app, want", [
    ("Practice", "Files", "nautilus", "Practice - Files"),
    ("letter.txt (~/) - Text Editor", "Text Editor", "gnome-text-editor", "letter.txt (~/) - Text Editor"),
    ("Practice - Thunar", "Thunar File Manager", "thunar", "Practice - Thunar"),
    ("Shop — Mozilla Firefox", "Firefox", "firefox", "Shop — Mozilla Firefox"),
    ("Page - Microsoft\u200b Edge", "Microsoft Edge", "microsoft-edge", "Page - Microsoft Edge"),
    ("", "KCalc", "kcalc", "KCalc"),
    ("Files", "Files", "nautilus", "Files"),
])
def test_titles_end_with_the_program(title, program, app, want):
    assert h._title(title, program, app) == want


def test_names_of_programs(monkeypatch):
    monkeypatch.setattr(h, "_known", lambda: {"org.gnome.nautilus": ("Files", False), "nautilus": ("Files", False), "org.gnome.terminal": ("Terminal", True), "newterm": ("New Term", True)})
    assert h._app("org.gnome.Nautilus") == "nautilus" and h._friendly("org.gnome.Nautilus") == "Files"
    assert h._app("Google-chrome") == "google-chrome"                       # screen.py knows that one
    assert h._app("org.gnome.Terminal") == "org.gnome.terminal"             # and that one
    assert h._app("NewTerm") == "terminal"                                  # nobody has heard of it, but it says that commands run there
    assert h._app("jetbrains-idea-ce") == "jetbrains-idea"
    assert h._friendly("some-new_app") == "Some New App"


# ── Keyboards ─────────────────────────────────────────────
US = {10: [0x31, 0x21] * 2, 24: [0x71, 0x51] * 2, 54: [0x63, 0x43] * 2, 21: [0x3D, 0x2B] * 2, 20: [0x2D, 0x5F] * 2, 65: [0x20] * 4, 9: [0xFF1B, 0], 37: [0xFFE3, 0], 50: [0xFFE1, 0]}
GERMAN = {24: [0x71, 0x51, 0x71, 0x51, 0x40, 0x7D9], 35: [0x2B, 0x2A] * 2, 19: [0x30, 0x3D, 0x30, 0x3D, 0x7D], 34: [0xFC, 0xDC] * 2, 21: [0xFE51, 0xFE50] * 2, 92: [0xFE03]}
US_HINDI = {54: [0x63, 0x43, 0x100092E, 0x1000923], 24: [0x71, 0x51, 0x100094C, 0x1000914]}


def test_letters_on_the_keyboard():
    assert h._where(US, 0)["q"] == (24, 0) and h._where(US, 0)["Q"] == (24, 1)
    german = h._where(GERMAN, 0)
    assert german["@"] == (24, 2) and german["}"] == (19, 2) and german["Ü"] == (34, 1) and "´" not in german     # that key waits for a second one
    assert h._where(US_HINDI, 1)["म"] == (54, 0) and "c" not in h._where(US_HINDI, 1)


def test_shortcuts_find_their_key():
    assert h._shortcut_key(US, ord("C")) == 54 and h._shortcut_key(US, 27) == 9 and h._shortcut_key(US, 17) == 37
    assert h._shortcut_key(US, 187) == 21 and h._shortcut_key(GERMAN, 187) == 35        # ctrl+plus: = and + are on one key in the US, + has its own in Germany
    assert h._shortcut_key(US_HINDI, ord("C"), group=1) == 54                           # ctrl+c while she writes Hindi
    assert h._shortcut_key({24: [0x6CA, 0x6EA]}, ord("Q")) == 24                        # only Russian letters: the place it has in the US


def test_letters_that_are_not_on_the_keyboard():
    rows = {**US, 200: [0] * 4, 201: [0] * 4}
    assert h._places(rows, set(), list("आप")) == (["आ", "प"], [200, 201], False)
    rows[200] = [h._sym("आ"), h._sym("प")] * 2
    assert h._places(rows, {200}, list("आपकी")) == (["क", "ी"], [201], False)           # the first two are there already
    missing, free, wait = h._places(rows, {200}, list("कखगघङ"))                         # more than there is room for: the next ones first
    assert missing == list("कखगघ") and set(free) == {200, 201} and wait
    assert h._places({**US, 200: [h._sym("आ"), h._sym("क")] * 2}, {200}, list("खआ")) == (["ख", "आ"], [200], True)      # never without a place for the next one


def test_signs_and_emoji():
    for ch in "aé€\t🙂भ﷽":
        assert h._char(h._sym(ch)) == ch


# ── Seeing ────────────────────────────────────────────────
SHOWN = 1 << 25 | 1 << 24 | 1 << 8 | 1 << 30


class Tree:
    """A pretend program. things: {path: (role, name, (x, y, wide, high), more bits, children, more)}"""

    def __init__(self, monkeypatch, things, window, kit="gtk", menus=()):
        self.things, self.done = things, []
        monkeypatch.setattr(h, "_many", lambda calls, wait=1.5: [self.answer(*c) for c in calls])
        monkeypatch.setattr(h, "_programs", lambda: [(":1", "/root", 7, kit)])
        monkeypatch.setattr(h, "_listed", lambda: [window])
        monkeypatch.setattr(h, "_ask_x", lambda ask, otherwise: [(n, 7, r) for n, r in menus] if ask is h._popups else otherwise)
        monkeypatch.setattr(h, "in_front", lambda: window.number)

    def answer(self, bus, path, about, method, sig=None, args=()):
        if path == "/root":
            return [(":1", p) for p, t in self.things.items() if len(t) > 6] if method == "GetChildren" else None
        role, name, place, bits, children, *more = self.things[path]
        more = more[0] if more else {}
        bits |= SHOWN if not more.get("hidden") else SHOWN ^ 1 << 25
        got = {"GetRole": role, "GetState": [bits & 0xFFFFFFFF, bits >> 32], "GetExtents": place, "GetChildren": [(":1", c) for c in children]}
        if method == "Get":
            value = {"Name": name, "ChildCount": len(children), "Description": more.get("help", ""), "CharacterCount": len(more.get("text", "")), "NActions": len(more.get("actions", ()))}.get(args[1])
            return None if value is None else ("v", value)
        if method == "GetText":
            return more.get("text", "")[args[0]:args[1]]
        if method == "GetName":
            return more["actions"][args[0]]
        if method == "GetRelationSet":
            return [(2, [(":1", more["label"])])] if "label" in more else []
        if method in ("DoAction", "GrabFocus"):
            self.done.append((path, method, *args))
            return True
        return got.get(method)


def window(rect=(100, 100, 500, 400), kinds=("NORMAL",), title="Letter"):
    return _Win(5, 7, "Test", title, rect, rect, set(kinds), set(), True)


def test_what_is_in_a_window(monkeypatch):
    t = Tree(monkeypatch, {
        "/w": (23, "Letter", (100, 100, 400, 300), 2, ["/ok", "/off", "/far", "/box", "/pw", "/named", "/chk", "/tab"], {}, "top"),
        "/ok": (43, "OK ", (120, 120, 60, 20), 0, [], {"actions": ["click"]}), "/off": (43, "Off", (0, 0, 0, 0), 0, []),
        "/far": (43, "Far away", (120, 900, 60, 20), 0, []), "/box": (61, "", (120, 160, 100, 20), 1 << 7, [], {"text": "hello\nyou", "help": "Your <b>name</b>"}),
        "/pw": (40, "Secret", (120, 200, 100, 20), 1 << 7, [], {"text": "geheim"}), "/named": (61, "Passwort", (120, 240, 100, 20), 1 << 7, [], {"text": "geheim"}),
        "/chk": (7, "News", (120, 280, 60, 20), 1 << 4, []), "/tab": (37, "Page", (480, 300, 60, 20), 1 << 23, [])}, window())
    seen = [(e.name, e.role, e.state, e.password) for e in h.things(5)]
    assert seen == [("OK", "button", "", False), ("Your name", "text box", "hello you", False), ("Secret", "text box", "", True), ("Passwort", "text box", "", True),
                    ("News", "checkbox", "on", False), ("Page", "tab", "selected", False)]
    assert "geheim" not in repr(seen)
    assert h.things(5)[-1].rect == (480, 300, 500, 320)                                 # only the part inside the window
    way, act = h.quiet_way(5, h.things(5)[0])
    act()
    assert way == "DoAction" and t.done == [("/ok", "DoAction", 0)]
    assert h.quiet_way(5, h.things(5)[1]) == ("", None)                                  # there is text in it: a click decides where the typing goes


def test_a_switch_says_whether_it_is_on(monkeypatch):
    Tree(monkeypatch, {"/w": (23, "Settings", (100, 100, 400, 300), 2, ["/a", "/b", "/ok"], {}, "top"), "/a": (62, "Dark mode", (120, 120, 60, 20), 1 << 20, []),
                       "/b": (62, "Wi-Fi", (120, 160, 60, 20), 0, []), "/ok": (43, "OK", (120, 200, 60, 20), 0, [])}, window())
    assert [(e.name, e.role, e.state) for e in h.things(5)] == [("Dark mode", "button", "on"), ("Wi-Fi", "button", "off"), ("OK", "button", "")]


def test_gtk4_counts_from_the_window(monkeypatch):
    Tree(monkeypatch, {
        "/w": (23, "Letter", (0, 0, 400, 300), 2, ["/b"], {}, "top"), "/b": (43, "Main menu", (300, 5, 30, 30), 0, ["/in", "/menu"]),
        "/in": (62, "Main menu", (305, 10, 30, 30), 0, [], {"actions": ["Click"]}), "/menu": (33, "Main menu", (300, 5, 200, 250), 0, ["/item"]),
        "/item": (35, "", (340, 45, 150, 30), 0, [], {"label": "/text"}), "/text": (0, "", (0, 0, 10, 10), 0, [], {"text": "Save As…"})},
        window(), "gtk4", [(9, (350, 130, 550, 380))])
    assert [(e.name, e.role, e.rect) for e in h.things(5)] == [("Main menu", "button", (400, 105, 430, 135))]           # once, not twice
    assert [(e.name, e.role, e.rect) for e in h.things(9)] == [("Save As…", "menu item", (390, 170, 540, 200))]         # where the menu really is
    assert h.quiet_way(5, h.things(5)[0])[0] == "DoAction"                               # the button inside knows how


def test_sharp_screens(monkeypatch):
    Tree(monkeypatch, {"/w": (23, "Letter", (50, 50, 200, 150), 2, ["/ok"], {}, "top"), "/ok": (43, "OK", (60, 60, 30, 10), 0, [])}, window())
    assert h.things(5)[0].rect == (120, 120, 180, 140)


def test_menus_that_only_tell_their_lines(monkeypatch):
    Tree(monkeypatch, {
        "/w": (23, "Letter", (100, 100, 400, 300), 2, ["/bar"], {}, "top"), "/bar": (34, "", (100, 100, 400, 20), 0, ["/edit"]), "/edit": (33, "Edit", (100, 100, 40, 20), 0, ["/copy"]),
        "/copy": (35, "Copy   ", (100, 380, 200, 40), 0, [], {"actions": ["click"]})}, window(), menus=[(9, (100, 120, 300, 430))])
    assert [e.name for e in h.things(5)] == ["Edit"]
    assert [(e.name, e.rect) for e in h.things(9)] == [("Copy", (100, 380, 300, 420))]                                  # it goes on below the window


def test_a_web_menu_whose_lines_say_that_they_are_hidden(monkeypatch):
    """VS Code draws its menu itself: only the first line says that it can be seen."""
    Tree(monkeypatch, {
        "/w": (95, "Code", (100, 100, 400, 300), 2, ["/bar", "/gone"], {}, "top"), "/bar": (34, "", (100, 100, 400, 20), 0, ["/file"]), "/file": (35, "File", (100, 100, 40, 20), 0, ["/menu"]),
        "/menu": (33, "File", (100, 120, 200, 100), 0, ["/new", "/open", "/below"]), "/new": (35, "New", (100, 120, 200, 40), 0, []),
        "/open": (35, "Open", (100, 160, 200, 40), 0, [], {"hidden": True}), "/below": (35, "Exit", (100, 230, 200, 40), 0, [], {"hidden": True}),
        "/gone": (43, "Gone", (300, 300, 50, 20), 0, [], {"hidden": True})}, window(), "chromium")
    assert [e.name for e in h.things(5) if e.role == "menu item"] == ["File", "New", "Open"]


def test_a_password_that_only_shows_dots(monkeypatch):
    Tree(monkeypatch, {"/w": (23, "Letter", (100, 100, 400, 300), 2, ["/x"], {}, "top"), "/x": (61, "Key", (120, 160, 100, 20), 1 << 7 | 1 << 12, [], {"text": "•••••"})}, window())
    assert [(e.password, e.state) for e in h.things(5)] == [(True, "")] and h.focused() == (True, (120, 160, 220, 180)) and h.writing_in() == ("Key", "text box")


def test_a_program_that_is_gone(monkeypatch):
    Tree(monkeypatch, {}, window())
    monkeypatch.setattr(h, "_silent", {5, 6})
    assert h.things(5) == [] and h.things(6) == [] and h.focused() is None and h.writing_in() == ("", "")
    assert h.quiet_way(5, h.Element("OK", "button", (0, 0, 9, 9))) == ("", None)


def test_folders(monkeypatch):
    for kinds, title, want in (({"NORMAL"}, "Practice", True), ({"DIALOG"}, "New Folder", True), ({"DIALOG"}, "Open With", False)):
        monkeypatch.setattr(h, "_listed", lambda: [window(kinds=kinds, title=title)._replace(app="org.gnome.Nautilus")])     # noqa: B023
        assert h.is_folder(h.Window(5, title, 7, (0, 0, 9, 9), app="nautilus")) is want
    monkeypatch.setattr(h, "_listed", lambda: [window(title="Files")._replace(app="gedit")])
    assert not h.is_folder(h.Window(5, "Files", 7, (0, 0, 9, 9), app="gedit"))


def test_wayland_is_explained(monkeypatch):
    monkeypatch.setattr(h.desk, "WAYLAND", True)
    said = h.trouble()
    assert "Wayland" in said and "Daddy" in said and "open apps" in said and len(said) < 330


def test_the_name_of_a_new_folder(monkeypatch):
    Tree(monkeypatch, {"/w": (23, "Rename", (100, 100, 400, 300), 2, ["/x"], {}, "top"), "/x": (79, "", (120, 160, 100, 20), 1 << 7 | 1 << 12, [], {"text": "old"})},
         window(kinds=("DIALOG",), title='Rename "old" - Thunar')._replace(app="thunar"))
    assert h.writing_in() == ('Rename "old" - Thunar', "text box")                      # Thunar itself gives that box no name


def test_nothing_breaks_without_a_screen(monkeypatch):
    monkeypatch.setattr(h, "_ask_x", lambda ask, otherwise: otherwise)
    monkeypatch.setattr(h, "_many", lambda calls, wait=1.5: [None] * len(calls))
    monkeypatch.setattr(h.desk, "WAYLAND", False)
    assert h.windows() == [] and h.windows(small=True) == [] and h.open_menus(7) == [] and h.covered(5, 1, 1) and not h.exists(5) and h.cursor() == (0, 0)
    assert h.things(5) == [] and h.name_at(5, 5) is None and h.trouble()
    h.ready_to_type("हाँ")
    h.letter("ह")
    h.done_typing()
    h.move_mouse(1, 1)
    h.key(13)


def test_no_typing_while_something_else_takes_every_key(monkeypatch):
    """The window that asks for the password of the keyring isn't in front, but every key goes there: dictation ended up in it"""
    import textbox
    monkeypatch.setattr(h, "_grabbed", lambda: True)
    monkeypatch.setattr(h, "_see", lambda hwnd: pytest.fail("nobody needs to look"))
    assert h.focused()[0] and h.writing_in() == ("", "text box")
    monkeypatch.setattr(h, "in_front", lambda: 7)
    assert not h.focus(7)                                       # "Another window is in the way", and no key is pressed
    if textbox.system is h:                                     # on Linux
        assert textbox.here().password


# ── On a real screen ──────────────────────────────────────
@pytest.fixture
def entry():
    """A real window with a text box and a hidden one"""
    p = subprocess.Popen(["zenity", "--forms", "--title=Angel test", "--add-entry=Name", "--add-password=Password"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    until = time.time() + 10
    while time.time() < until and not any(w.title.startswith("Angel test") for w in h.windows()):
        time.sleep(0.1)
    time.sleep(0.5)
    yield next(w for w in h.windows() if w.title.startswith("Angel test"))
    p.kill()
    p.wait()


@real
def test_out_of_the_taskbar(entry):
    pytest.importorskip("Xlib")
    import desk
    state = lambda: subprocess.run(["xprop", "-id", str(entry.hwnd), "_NET_WM_STATE"], capture_output=True, text=True).stdout  # noqa: E731
    desk.no_taskbar(entry.hwnd, {1})                            # another program: hands off
    assert "SKIP_TASKBAR" not in state()
    desk.no_taskbar(entry.hwnd, {entry.pid})
    assert "SKIP_TASKBAR" in state() or not h.focus(entry.hwnd)  # without a window manager there is no taskbar either


@real
def test_somebody_takes_the_keyboard():
    pytest.importorskip("Xlib")
    from Xlib import X, display
    if h._grabbed():
        pytest.skip("something here has the keyboard already")
    d = display.Display()
    w = d.screen().root.create_window(0, 0, 9, 9, 0, X.CopyFromParent, override_redirect=True)
    w.map()
    d.sync()
    time.sleep(0.3)
    assert w.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime) == 0
    assert h._grabbed() and h.focused()[0]
    d.ungrab_keyboard(X.CurrentTime)
    d.sync()
    assert not h._grabbed()
    d.close()


@real
def test_a_real_window(entry):
    pytest.importorskip("Xlib")
    if h.trouble() or not h.focus(entry.hwnd):
        pytest.skip("no window manager or no accessibility here")
    found = [e for e in h.things(entry.hwnd) if e.role == "text box"]
    assert [e.password for e in sorted(found, key=lambda e: e.rect[1])] == [False, True]
    boxes = {e.name: e for e in found}
    if "Password" not in boxes:
        pytest.skip("the zenity of Ubuntu 22.04 gives its boxes no names")
    assert boxes["Password"].password and not boxes["Name"].password
    assert h.exists(entry.hwnd) and not h.frozen(entry.hwnd) and not h.covered(entry.hwnd, *boxes["Name"].center) and h.name_at(*boxes["Name"].center)[0] == "Name"
    h.move_mouse(*boxes["Name"].center)
    h.mouse_button(True)
    h.mouse_button(False)
    time.sleep(0.4)
    text = "Hi Sam, नमस्ते 🙂 é"
    h.ready_to_type(text)
    for ch in text:
        h.letter(ch)
        time.sleep(0.012)
    h.done_typing()
    time.sleep(0.4)
    assert next(e.state for e in h.things(entry.hwnd) if e.name == "Name") == text
    picture, corner, dense = h.snapshot(entry)
    assert picture.width >= entry.rect[2] - entry.rect[0] and dense == 1 and len(picture.getcolors(1 << 24)) > 5


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="only on Linux")
def test_small_programs_answer_in_english(monkeypatch, tmp_path):
    """She looks for "yes" in "Mute: yes". A German computer says "Mute: ja"."""
    import machine
    (tmp_path / "pactl").write_text('#!/bin/sh\ncase "$1$LC_ALL" in\nget-sink-volume*) echo "Volume: 50%";;\nget-sink-muteC*) echo "Mute: yes";;\nget-sink-mute*) echo "Mute: ja";;\nesac\n', encoding="utf-8")
    (tmp_path / "pactl").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    assert machine._linux_volume() == (50, True)
