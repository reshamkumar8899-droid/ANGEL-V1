"""Angel's hands: she finds buttons and text boxes through accessibility (the same
information screen readers use), and works the real mouse and keyboard.

What she understands, what she may do and what needs a yes is here, for every computer.
How a window is found or a key is pressed is in hands_windows.py, hands_mac.py and hands_linux.py.
Nothing here sends anything anywhere."""
import difflib
import os
import re
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass

from screen import TERMINAL as _TERMINAL, TERMINALS as _TERMINALS, Element, Window, secret  # noqa: F401

MAC, ALSO = sys.platform == "darwin", {}
if os.name == "nt":
    import hands_windows as system
else:
    from desk import ALSO                       # what people call a program there: "file explorer" is the Finder
    if MAC:
        import hands_mac as system
    else:
        import hands_linux as system
from_system = ("SYSTEM", "trouble", "windows", "shell_window", "show_desktop", "open_menus", "in_front", "fills_screen", "covered", "frozen", "as_admin", "focus", "exists", "on_top",
               "ask_to_close", "arrange", "is_folder", "things", "quiet_way", "focused", "writing_in", "name_at", "snapshot", "ready_to_type", "key", "letter", "done_typing", "cursor", "move_mouse",
               "mouse_button", "wheel", "escape_pressed", "forget_escape")
globals().update({name: getattr(system, name) for name in from_system})


class Stopped(Exception):
    """The user said stop, pressed Esc or took the mouse back."""


class Moved(Stopped):
    """The user took the mouse, or went to another window: a longer job waits and goes on afterwards."""


class Changed(Stopped):
    """The user said something new about the job: look again, with the new words."""


class Playing(Stopped):
    """A game is in front: the mouse and the keys belong to the user."""


# ── Windows ───────────────────────────────────────────────
_PRECIOUS = _TERMINALS | {"claude", "code", "cursor", "windsurf", "devenv", "pycharm64", "idea64", "studio64"}     # work may be running in there
_BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "opera_gx", "vivaldi", "arc", "zen", "chromium", "safari", "epiphany", "librewolf"}
FILE_PROGRAMS = {"explorer", "finder", "nautilus", "dolphin", "thunar", "nemo", "caja", "pcmanfm", "pcmanfm-qt"}      # they show the files and folders
_PROGRAMS = {"edge": "msedge", "microsoft edge": "msedge", "google chrome": "chrome", "word": "winword", "powerpoint": "powerpnt", "vs code": "code",
             "vscode": "code", "visual studio code": "code", "file explorer": "explorer", "files": "explorer", "opera": "opera", "terminal": "windowsterminal",
             "command prompt": "cmd", "task manager": "taskmgr", "paint": "mspaint", "obs": "obs64", "vlc": "vlc"}


def called_so(what: str, found: list) -> list:
    """The open windows the user could mean by "browser", "chrome", "notepad" or "youtube", front to back.
    Only the program or the end of the title counts: a page about Chrome is not Chrome."""
    low = what.lower().strip()
    if low in ("browser", "web browser", "internet", "internet browser"):
        return [w for w in found if w.program in _BROWSERS]
    exact = [w for w in found if w.program in (_PROGRAMS.get(low, low), low.replace(" ", ""), *ALSO.get(low, ()))]
    if exact:
        return exact
    named = []
    for w in found:
        parts = [p.strip().lower() for p in re.split(r"\s[-–—|·]\s", w.title)]
        if w.program in _BROWSERS:              # the page that is open in it: "YouTube - Google Chrome"
            parts = parts[:-1]
        if any(re.fullmatch(rf"(?:\(\d+\) )?{re.escape(low)}(?: \w+)?", p) for p in (parts if w.program in _BROWSERS else parts[-1:])):
            named.append(w)
    return sorted(named, key=lambda w: w.program in _BROWSERS)      # the app before a page with the same name


def minimized(skip_pids=()) -> list:
    return windows(skip_pids, small=True)


# ── What's on screen ──────────────────────────────────────
def elements(hwnd) -> list:
    """What is in a window. Empty when it closed or didn't answer."""
    try:
        return [] if frozen(hwnd) else things(hwnd)
    except Stopped:
        raise
    except Exception as e:
        print(f"[Angel] Reading the window: {type(e).__name__}")
        return []


# ── Pressing without the mouse ────────────────────────────
class QuietPress(threading.Thread):
    """Finds the button first (`way`), and presses it when told to. In its own thread, because
    some programs only answer when the window they opened is closed again."""

    def __init__(self, hwnd, element):
        super().__init__(daemon=True)
        self.hwnd, self.element = hwnd, element
        self.way, self.error, self.wanted = "", "", False
        self._found, self._go, self._done = threading.Event(), threading.Event(), threading.Event()
        self.start()

    def run(self):
        act = None
        try:
            self.way, act = quiet_way(self.hwnd, self.element)
        except Exception as problem:
            self.way = ""
            print(f"[Angel] Pressing quietly: {type(problem).__name__}")
        finally:
            self._found.set()
        if not self.way or not self._go.wait(60) or not self.wanted:
            return
        try:
            act()
        except Exception as problem:
            self.error = type(problem).__name__
        finally:
            self._done.set()

    def possible(self) -> bool:
        self._found.wait(4)
        return bool(self.way) and self._found.is_set()

    def press(self) -> str:
        """'' when it was pressed. A program that doesn't answer has probably opened a question."""
        self.wanted = True
        self._go.set()
        self._done.wait(2.5)
        return self.error

    def forget(self):
        self._go.set()


# Enter in these only looks something up or finishes a name. Anywhere else it can send a message, so she asks.
_HARMLESS_ENTER = re.compile(r"\b(?:search|find|filter|look ?up|address(?: and search)? bar|where to|go to)\b|खोज|تلاش", re.I)


def on_a_page() -> bool:
    """Is the keyboard in something big to write in, like an empty letter? Then it's clear where words go."""
    now = focused()
    return bool(now and not now[0] and now[1][2] - now[1][0] > 250 and now[1][3] - now[1][1] > 150)


def enter_is_harmless(w, box) -> bool:
    name, role = writing_in()
    if MAC and w.program == "finder" and is_folder(w):  # it gives a file its name there, and never opens one
        return True
    if role != "text box" or w.shell == "menu" or w.terminal or w.program in _PRECIOUS:     # the Start menu, Run and VS Code can start things there
        return False
    if w.program in FILE_PROGRAMS:                      # so can the address bar of File Explorer; a new name for a file can't
        return is_folder(w) and not re.search(r"address|^$", name, re.I)
    return bool(_HARMLESS_ENTER.search(name or (box.name if box else "")))


# ── A picture of one window ───────────────────────────────
_PRIVATE = re.compile(r"password|1password|bitwarden|keepass|lastpass|authenticator|incognito|inprivate|private browsing", re.I)


def private(window) -> bool:
    """A password manager or a private browser window: what is in it stays on this computer."""
    if not window:
        return False
    if _PRIVATE.search(window.title):
        return True
    import dictation
    if dictation.password_manager(window):
        return True
    if window.program not in _BROWSERS:
        return False
    import textbox
    import writing
    return writing.private_name(textbox.window_name(window), window.title)       # Chrome only says it there, not in the title


@dataclass
class View:
    """A picture of a window, and where its points are on the screen."""
    jpeg: bytes
    size: tuple
    origin: tuple
    scale: float

    def to_screen(self, x, y):
        return round(self.origin[0] + x / self.scale), round(self.origin[1] + y / self.scale)

    def holds(self, x, y):
        return 0 <= x < self.size[0] and 0 <= y < self.size[1]


def picture(window, items=(), limit=1280):
    """Only this window (not what is around or on top of it), with password boxes blacked out.
    None when there is no picture, or when the window is a private one."""
    if not window or private(window) or frozen(window.hwnd):
        return None
    import io
    from PIL import Image, ImageDraw
    taken = snapshot(window)
    if not taken:
        return None
    shot, (left, top), dense = taken                # dense: a Mac draws two points for each point of the screen
    place = lambda r: [round((r[0] - left) * dense), round((r[1] - top) * dense), round((r[2] - left) * dense), round((r[3] - top) * dense)]  # noqa: E731
    paint = ImageDraw.Draw(shot)
    for e in items:
        if e.password:
            paint.rectangle(place(e.rect), fill="black")
    shot = shot.crop(place(window.rect))            # without the invisible border Windows puts around a window
    if shot.getbbox() is None:                      # all black: this program doesn't let itself be drawn
        return None
    scale = min(1.0, limit / max(shot.size))
    if scale < 1:
        shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)
    out = io.BytesIO()
    shot.save(out, "JPEG", quality=82)
    return View(out.getvalue(), shot.size, window.rect[:2], scale * dense)


_KIND_WORDS = {"button": "button", "link": "link", "tab": "tab", "checkbox": "checkbox", "box": "text box",
               "field": "text box", "input": "text box", "bar": "text box", "menu": "menu item",
               "icon": "", "option": "option"}


def _plain(text: str) -> str:
    """Only the words. Vowel signs belong to the word: without them भेजें (send) and भाजी (vegetables) are the same."""
    return re.sub(r"[^\w\u0300-\u036f\u0610-\u065f\u0900-\u0963\u0966-\u0dff\u0e00-\u0eff]+", " ", unicodedata.normalize("NFC", text).lower()).strip()


def find(what: str, items: list):
    """The element the user most likely means, or None. Exact names win over partial ones."""
    want = re.sub(r"^(?:the|a|an|on|my) ", "", _plain(what))
    words = want.split()
    if not words:                       # "+" or an emoji: only the button with exactly that on it
        return next((e for e in items if what.strip() and e.name.strip() == what.strip()), None)
    kind = ""
    if len(words) > 1 and words[-1] in _KIND_WORDS:
        kind = _KIND_WORDS[words[-1]]
        words = words[:-1]
        if words[-1] == "text":
            words = words[:-1] or words
    short = " ".join(words)
    best, best_score = None, 0
    for e in items:
        name = _plain(e.name)
        if not name:
            score = 55 if kind == e.role == "text box" else 0
        elif name in (want, short):
            score = 100
        elif name.startswith(short + " "):
            score = 84 - min(len(name) - len(short), 40) * 0.3
        elif all(re.search(rf"(?<!\S){re.escape(w)}", name) for w in words):
            score = 74 - min(len(name) - len(short), 60) * 0.3
        else:
            ratio = difflib.SequenceMatcher(None, short, name).ratio()
            score = ratio * 65 if ratio > 0.78 else 0
        if score and kind:
            score += 12 if e.role == kind else -6
        if score and e.role == "document":
            score -= 30
        if score > best_score:
            best, best_score = e, score
    return best if best_score >= 48 else None


# ── Mouse and keyboard ────────────────────────────────────
KEYS = {"enter": 13, "return": 13, "esc": 27, "escape": 27, "tab": 9, "space": 32, "backspace": 8,
        "delete": 46, "del": 46, "insert": 45, "home": 36, "end": 35, "page up": 33, "pageup": 33,
        "page down": 34, "pagedown": 34, "left": 37, "up": 38, "right": 39, "down": 40,
        "ctrl": 17, "control": 17, "shift": 16, "alt": 18, "win": 91, "windows": 91,
        "plus": 187, "minus": 189, **{f"f{i}": 111 + i for i in range(1, 13)},
        **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
_SIGNS = {"[": 219, "]": 221, ",": 188, ".": 190, "/": 191, ";": 186, "'": 222, "\\": 220, "`": 192, "=": 187, "-": 189}      # only together with ctrl and the like
if MAC:         # Command does there what Ctrl does on Windows, so it has Ctrl's number. The real Control is 162
    KEYS.update({"cmd": 17, "command": 17, "⌘": 17, "win": 17, "windows": 17, "ctrl": 162, "control": 162, "option": 18, "opt": 18, "⌥": 18})
else:
    KEYS.update({"super": 91, "meta": 91})
_HOLD = (16, 17, 18, 91, 162)


def parse_keys(text: str):
    """'ctrl+shift+t' or 'control t' → key codes, or None."""
    text = text.lower().strip().replace(" plus ", "+")
    text = re.sub(r"^the\b|\b(arrow|key|keys)\b", "", text).strip()
    parts = [p.strip() for p in (text.split("+") if "+" in text else [text]) if p.strip()]
    if len(parts) == 1 and parts[0] not in KEYS:
        parts = text.split()
    codes = [KEYS.get(p) or len(parts) > 1 and _SIGNS.get(p) or None for p in parts]
    if not codes or None in codes or len(codes) > 4:
        return None
    if any(c not in _HOLD for c in codes[:-1]):
        return None
    return codes


def for_here(keys: str) -> str:
    """The same shortcut on this computer: ctrl+c is cmd+c on a Mac."""
    if not MAC or not re.match(r"(?:ctrl|control|alt|f5$)", keys) or re.search(r"cmd|command|⌘", keys):      # with cmd in it, it is meant for a Mac already
        return keys
    return {"ctrl+tab": keys, "ctrl+shift+tab": keys, "alt+left": "cmd+[", "alt+right": "cmd+]", "f5": "cmd+r", "ctrl+y": "cmd+shift+z"}.get(
        keys, re.sub(r"^(?:ctrl|control)\b(?=.*(?:\+| )(?:.|plus|minus|enter|return|backspace|delete)$)", "cmd", keys))


def press(codes):
    for c in codes:
        key(c)
    time.sleep(0.03)
    for c in reversed(codes):
        key(c, up=True)


def type_text(text: str, check=lambda: None):
    ready_to_type(text)
    try:
        for ch in text:
            check()
            if ch == "\n":
                press([13])
            else:
                letter(ch)
            time.sleep(0.012)
    finally:
        done_typing()


def click(button="left", double=False):
    for n in range(2 if double else 1):
        mouse_button(True, button, n + 1)
        time.sleep(0.03)
        mouse_button(False, button, n + 1)
        time.sleep(0.05)


def drag(points, check=lambda: None):
    """Hold the left button along a path. The button is always let go again, and she stops when the user grabs the mouse."""
    move_mouse(*points[0])
    at = points[0]
    time.sleep(0.05)
    mouse_button(True)
    try:
        time.sleep(0.06)
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            n = max(10 if len(points) == 2 else 2, int(max(abs(x1 - x0), abs(y1 - y0)) / 14))      # with only two steps the Explorer never begins to carry a file
            for i in range(1, n + 1):
                check()
                x, y = cursor()
                if abs(x - at[0]) + abs(y - at[1]) > 24:
                    raise Moved()
                at = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
                move_mouse(*at)
                time.sleep(0.008)
        time.sleep(0.06)
    finally:
        mouse_button(False)


def scroll(direction: str, amount: int, check=lambda: None):
    for _ in range(amount):
        check()
        wheel(direction)
        time.sleep(0.025)


# ── Understanding commands (no AI needed) ─────────────────
_SHORTCUTS = {
    r"(?:open (?:a )?)?new tab": "ctrl+t", r"close (?:this |the )?(?:current )?tab": "ctrl+w",
    r"next tab": "ctrl+tab", r"(?:previous|last) tab": "ctrl+shift+tab", r"reopen (?:the )?tab": "ctrl+shift+t",
    r"go back|back": "alt+left", r"go forward": "alt+right", r"(?:refresh|reload)(?: (?:the|this) page)?": "f5",
    r"zoom in": "ctrl+plus", r"zoom out": "ctrl+minus", r"copy(?: that| this| it)?": "ctrl+c",
    r"paste(?: that| this| it)?": "ctrl+v", r"undo(?: that| it)?": "ctrl+z", r"redo": "ctrl+y",
    r"select (?:all|everything)": "ctrl+a", r"save(?: this| it| the file)?": "ctrl+s",
    r"show (?:me )?(?:the )?desktop|minimi[sz]e (?:all|everything|all (?:the )?windows)": "win+d",
}
_NUMBER = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_AMOUNT = {"a little": 2, "a bit": 2, "a lot": 15, "to the top": 60, "to the bottom": 60}


_PIECE = (r"(?:poem|essay|story|letter|e-?mail|message|paragraphs?|sentences?|lines|words|song|script|summary|report|speech|review|"
          r"tweet|caption|joke|note|code|article|notes|lyrics|titles?|application|"
          r"(?:table|differences?|uses?|history|introduction|definition|features?|(?:dis)?advantages?|formula|numbers|laws?|importance|steps|examples?) (?:of|between|from|for))\b")
_COMPOSE = {        # a request to make something up, not the text itself
    "write": re.compile(r"(?:me|him|her|them|us|whatever|an?|some|the|about|my|something|anything|everything|your name)\b|(?:it|this|that)(?: (?:down|again|out|better)\b|$)"
                        r"|(?:it|this|that) in (?:\w+|\w+ (?:words|language|points|lines))$|down |(?:back )?to (?:me|my|him|her|them)\b|what (?:i|you|he|she)\b|like |(?:one )?more$|again$|better$"
                        r"|(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+|short|long|funny|nice|little|love|birthday|happy birthday|python|html) )*" + _PIECE, re.I),
    "type": re.compile(r"(?:out )?an? (?:[\w-]+ ){0,2}?" + _PIECE + r" (?:about|to|for|on|of|saying)\b|a message$|(?:something|anything|whatever)\b|(?:it|this|that)(?: (?:again|in|out|here))?$"
                       r"|faster$|(?:my|your) name$|what (?:i|you) |of\b", re.I),
    "enter": re.compile(r"(?:the|my|your|it|an?|password)\b", re.I)}


def _parse_step(text: str):
    t = re.sub(r"^(?:please|now|then|and|also|just)\s+", "", text.strip(" .,!?"), flags=re.I)
    t = re.sub(r"\s+(?:please|for me)$", "", t, flags=re.I)
    low = t.lower()
    m = re.fullmatch(r"(double[ -]?click|right[ -]?click|click|tap|press|select|choose|hit)"
                     r"(?:\s+(?:on|at))?(?:\s+(.+))?", t, re.I)
    if m:
        verb, what = m.group(1).lower(), (m.group(2) or "").strip("\"' ")
        if verb in ("press", "hit"):
            keys = parse_keys(what)
            if keys:
                return {"do": "press", "keys": what.lower()}
        if verb in ("select", "choose", "hit", "tap") and re.match(r"(?:me|us|for|between|an?|one|the (?:best|gym|road|bed|sack)|dance|wisely)\b", what, re.I):
            return None                     # "choose a name for my cat"
        if what.lower() in ("here", "it", "this", "that"):
            what = ""
        if what or "click" in verb:
            if verb in ("select", "choose") and what.lower() in ("all", "everything"):
                return {"do": "press", "keys": for_here("ctrl+a")}
            return {"do": "click", "what": what, "button": "right" if "right" in verb else "left",
                    "double": verb.startswith("double")}
        return None
    m = re.fullmatch(r"(?:type|write|enter)(?: in| out)?\s+(.+?)", t, re.I | re.S)
    if m:
        text = m.group(1)
        into = re.fullmatch(r"(.+?)\s+(?:in|into|on)\s+(?:the\s+)?(.+?\s(?:box|field|bar|input))", text, re.I | re.S)
        if into:
            return [{"do": "click", "what": into.group(2), "button": "left", "double": False},
                    {"do": "type", "text": into.group(1).strip("\"'")}]
        if re.search(r"\bin(?:to)? (?:the |this |my )?(?:(?:\w+ )?chat|notepad|word|excel|vs ?code|whatsapp|discord|chrome|google|youtube)$|^([\"'“]).+[\"'”] in(?:to)? [^\"'”]+$", text, re.I):
            return None                     # "type hello in the chat": the AI finds the chat first
        # "write a poem about cats" is a request for the AI, not text to type
        if text[:1] not in "\"'“" and _COMPOSE[low.split()[0]].match(text):
            return None
        return {"do": "type", "text": text.strip("\"'") if text[:1] in "\"'" else text}
    m = re.fullmatch(r"scroll(?: the page)?(?:\s+(up|down|left|right))?(?: the page| more)?(?:\s+(a little|a bit|a lot|to the top|to the bottom))?(?: more)?", low)
    if m:
        how = m.group(2) or ""
        way = m.group(1) or ("up" if "top" in how else "down")
        return {"do": "scroll", "dir": way, "amount": _AMOUNT.get(how, 6)}
    m = re.fullmatch(r"(?:scroll |go |move )?(?:page )?(up|down)(?: by)?(?: (half) a page| (a|one|two|three|four|five|\d)? ?pages?)?", low)
    if m and "page" in low:
        n = 0.5 if m.group(2) else _NUMBER.get(m.group(3) or "a") or int(m.group(3))
        return {"do": "scroll", "dir": m.group(1), "amount": max(3, round(7 * n))}
    m = re.fullmatch(r"(?:find|search for|look for) (.+) (?:on|in) (?:this|the) page", t, re.I)
    if m:
        return [{"do": "press", "keys": for_here("ctrl+f")}, {"do": "type", "text": m.group(1).strip("\"'")}]
    m = re.fullmatch(r"(?:switch|go back|change) to (?:the )?(.+?)(?: window| app)?", t, re.I)
    if m and not re.search(r"\b(?:mode|theme|tab|settings?|page|language|song|track|topic|account|screen)\b"
                             r"|^(?:sleep|bed|work|school|home|what|where|when|the|a|an|my|your|me|you|being|normal|something|someone|plan|headphones|speakers?|"
                             r"english|hindi|spanish|french|german|tamil|telugu|urdu|punjabi|bengali|marathi|gujarati|luna|gemma)\b", m.group(1), re.I):
        return {"do": "switch", "what": m.group(1)}
    m = re.fullmatch(r"(minimi[sz]e|maximi[sz]e|restore|close)(?: (?:the|this|that|it))?(?: (?:(?:current )?window|one))?", low)
    if m and low not in ("close", "close one"):
        return {"do": "window", "op": m.group(1)[:3]}
    m = re.fullmatch(r"(?:close|quit|exit)(?: out of)? (?:the |my |this |that )?((?:[\w.+-]+ ?){1,4}?)(?: (?:window|app|application|program))?(?: now)?", low)
    if m and not re.search(r"\b(?:pop-?ups?|dialogu?e?s?|menus?|tabs?|notifications?|messages?|banners?|ads?|box|panels?|sidebar|full ?screen|files?(?! explorer)|door|window|"
                           r"eyes|mouth|your|to|enough|by|call|it|playing|job|deal|account|one|friends?|are|is|was)\b", m.group(1)):
        return {"do": "close", "what": m.group(1).strip()}
    m = re.fullmatch(r"(?:go to|visit|open)\s+((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)", low)
    if m:
        return {"do": "goto", "what": m.group(1)}
    m = re.fullmatch(r"(?:google|search google for|search the web for)\s+(.+)", t, re.I)
    if m:
        return {"do": "google", "what": m.group(1)}
    for pattern, keys in _SHORTCUTS.items():
        if re.fullmatch(pattern, low):
            return {"do": "press", "keys": for_here(keys)} if keys != "win+d" or os.name == "nt" else {"do": "switch", "what": "Desktop"}
    m = re.fullmatch(r"(?:open|launch|start|run)\s+(?:the\s+)?(.+)", t, re.I)
    if m:
        return {"do": "open", "what": m.group(1)}
    return None


def parse(message: str):
    """Turn 'open notepad and type hello' into steps, or None when it isn't a hands command."""
    text = message.strip()
    text = re.sub(r"^(?:hey\s+)?angel[\s,]+", "", text, flags=re.I)
    text = re.sub(r"^(?:can|could|will|would) you\s+|^please\s+", "", text, flags=re.I)
    pieces = re.split(r"(\s*[,.!?]?\s+(?:and then|then|and)\s+|\s*,\s+(?=\w)"
                      r"|\.\s+(?=(?:please |now )?(?:open|close|click|press|hit|type|write|scroll|go to|switch to|search|google|minimi[sz]e|maximi[sz]e|save|copy|paste)\b))", text, flags=re.I)
    steps, i = [], 0
    while i < len(pieces):
        step = _parse_step(pieces[i])
        if steps and steps[-1]["do"] == "type" and pieces[i - 1].strip() in (",", ".") and not re.fullmatch(r"(?:press|hit) enter[ .!]*", pieces[i], re.I):
            step = None                                    # "type dear team, save this"
        if step is None:
            if steps and steps[-1]["do"] == "type" and re.fullmatch(r"send(?: (?:it|this|that|the message))?[ .!]*", pieces[i], re.I):
                return None                                # the AI finds the send button, and asks first
            if steps and steps[-1]["do"] == "type":        # "type salt and pepper"
                steps[-1]["text"] += pieces[i - 1] + pieces[i]
                i += 2
                continue
            return None
        steps += step if isinstance(step, list) else [step]
        i += 2
    # A single "open ..." is handled by the app launcher
    return None if not steps or (len(steps) == 1 and steps[0]["do"] == "open") else steps


# ── Command lines from the AI (the format comes from Freefall) ──
def parse_line(line: str, items: list, view=None):
    """'press #3' or 'type #2 "hello"' -> (step, element, problem). items is the list the AI was shown.
    With a picture (view) also: click X Y "what it is", double X Y "...", drag X1 Y1 X2 Y2 ..."""
    line = re.sub(r"^[\s>*`-]+|[\s`]+$", "", line)
    m = re.match(r"(press|double|right|type|replace|scroll|open|close|google|say|done|point|wait|focus|click|drag|switch)\b\s*(.*)$", line, re.I | re.S)
    if not m:
        return None, None, "not a command"
    verb, rest = m.group(1).lower(), m.group(2).strip()
    element = None
    if verb == "drag" or verb in ("click", "press", "double", "right") and re.match(r"\(?-?\d+(?:\.\d+)?[ ,]+-?\d", rest):
        spot = re.match(r"[\d\s,.()>-]*", rest)
        n = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", spot.group(0))]
        label = rest[spot.end():].strip().strip("\"'“”")[:60]
        points = list(zip(n[::2], n[1::2]))
        if not view:
            return None, None, "there is no picture this time: use the numbers from the list"
        if len(n) % 2 or not (2 <= len(points) <= 60 if verb == "drag" else len(points) == 1):
            return None, None, "write it as: drag X1 Y1 X2 Y2" if verb == "drag" else 'write it as: click X Y "what it is"'
        if not all(view.holds(*p) for p in points):
            return None, None, f"that is outside the picture, which is {view.size[0]} by {view.size[1]}"
        points = [view.to_screen(*p) for p in points]
        if verb == "drag":
            return {"do": "drag", "points": points, "what": label}, None, ""
        if not label:
            return None, None, 'say what it is: click X Y "what it is"'
        return {"do": "click_at", "at": points[0], "what": label, "double": verb == "double", **({"button": "right"} if verb == "right" else {})}, None, ""
    n = re.match(r"\[?#\s*(\d+)\]?\s*", rest)
    if not n and verb in ("press", "click", "double", "right", "point") and re.match(r"\d{1,3}\b", rest):
        n = re.match(r"(\d+)\s*", rest)       # small models forget the #
    if not n and verb in ("type", "replace"):
        n = re.match(r"(\d{1,3})\s+(?=[\"'“])", rest)
    if n:
        if not 1 <= int(n.group(1)) <= len(items):
            return None, None, f"#{n.group(1)} is not in the list"
        element, rest = items[int(n.group(1)) - 1], rest[n.end():].strip()
    text = rest[1:-1] if len(rest) > 1 and rest[0] in "\"'“" and rest[-1] in "\"'”" else rest.strip("\"“”")
    text = text.replace('\\"', '"').replace("\\n", "\n")
    if verb in ("press", "click", "double", "right", "focus") and element:
        return {"do": "click", "what": element.name, "button": "right" if verb == "right" else "left", "double": verb == "double"}, element, ""
    if verb == "press" and parse_keys(text):
        return {"do": "press", "keys": text}, None, ""
    if verb == "type" and text:
        return {"do": "type", "text": text}, element, ""
    if verb == "replace" and text:
        if not element or element.role != "text box":
            return None, None, 'say which text box: replace #N "text"'
        return {"do": "type", "text": text, "clear": bool(element.state)}, element, ""
    if verb == "scroll":
        way = re.search(r"up|down|left|right", rest.lower())
        return {"do": "scroll", "dir": way.group(0) if way else "down", "amount": 6}, None, ""
    if verb == "open" and re.fullmatch(r"(?:the |my )?desktop", text.strip().lower()):
        return {"do": "switch", "what": "Desktop"}, None, ""
    if verb == "open" and re.fullmatch(r"(?:ms-)?settings:[a-z-]*", text.lower()):       # one page of the Settings app
        return {"do": "open", "what": "settings", "page": text.lower()}, None, ""
    if verb == "open" and text:
        web = re.fullmatch(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?", text, re.I)
        return {"do": "goto" if web else "open", "what": text}, None, ""
    if verb == "close" and text:
        return {"do": "close", "what": text}, None, ""
    if verb == "google" and text:
        return {"do": "google", "what": text}, None, ""
    if verb == "switch" and text:
        return {"do": "switch", "what": text}, None, ""
    if verb == "point" and element:
        return {"do": "point", "label": text[:40]}, element, ""
    if verb in ("say", "done"):
        return {"do": verb, "say": text}, None, ""
    if verb == "wait":
        return {"do": "wait"}, None, ""
    return None, None, "that line was not complete"


# ── Safety ────────────────────────────────────────────────
_RISKY = re.compile(
    r"\b(send|submit|post|publish|share|tweet|reply all|delete|remove|erase|discard|trash|format|reset|uninstall"
    r"|buy|pay|purchase|order|checkout|check out|subscribe|donate|transfer|withdraw|bid|place order"
    r"|confirm|agree|accept|allow|authori[sz]e|grant|sign out|log ?out|deactivate|unsubscribe|block|report"
    r"|install|run anyway|shut ?down|restart|sign up|create account)\b", re.I)
_RISKY_MORE = re.compile(
    r"\bdon.?t save\b|\b(overwrite|replace|empty|clear (?:all|history|browsing|data)|log ?off|sign-out|log-out|end task|payment|proceed|book now|"
    r"complete booking|unfriend|recycle bin|merge|upload|turn off|yes)\b"
    r"|löschen|senden|bezahlen|supprimer|envoyer|payer|eliminar|borrar|enviar|pagar|comprar|удалить|отправить|купить|हटा|भेज|भुगतान|मिटा|खरीद|削除|送信|购买|删除|发送|حذف|إرسال", re.I)


# More that others notice or that costs money. Only for things to press: in a chat list these are just somebody's words.
_RISKY_TOO = re.compile(
    r"\b(call|dial|answer|approve|comment|reply|recharge|top ?up|renew|rent|upgrade|invite|wipe|terminate|destroy|deploy|kick|ban|go live"
    r"|start (?:\w+ )?trial|move to (?:bin|junk|spam)|(?:cancel|end) (?:\w+ )?(?:order|subscription|membership|plan|booking|trial)"
    r"|(?:leave|exit) (?:\w+ )?(?:group|server|channel|meeting|community)|clear (?:chat|messages|conversation)|(?:join|ask to join) (?:now|call|meeting))\b"
    r"|कॉल|डायल|स्वीकार|अनुमति|सहमत|पोस्ट|शेयर|साझा|डिलीट|सेंड|सबमिट|जमा कर|ऑर्डर|आर्डर|खरीद|साइन आउट|लॉग ?आउट|इंस्टॉल|पुष्टि|प्रकाशित|जवाब|टिप्पणी|रिचार्ज"
    r"|بھیج|ارسال|مٹا|ادائیگی|ادا کر|خرید|شیئر|پوسٹ|\bکال\b|قبول|اجازت|متفق|منظور|جمع کر|آرڈر|ڈیلیٹ|سائن آؤٹ|لاگ ?آؤٹ|انسٹال|تصدیق|شائع|\bجواب\b|تبصرہ|ریچارج", re.I)
_GO_ON = re.compile(r"ok|okay|continue|next|finish|apply")       # what these do is in the title of the window


def closing_keys(codes) -> bool:
    """ctrl+w, ctrl+f4, alt+f4, ctrl+shift+w, ctrl+q: they close a page or a window. On a Mac with cmd, and cmd+option+w closes all."""
    return frozenset(codes) in {frozenset(k) for k in ((17, 87), (17, 115), (18, 115), (17, 16, 87), (17, 81), (17, 16, 81), (17, 18, 87))}


def risky(text: str, role="button") -> bool:
    # "send_button" and "check-out" too, and Hindi and Urdu letters that can be written in two ways
    pressed = role in ("button", "link", "menu item") or role != "text box" and len(text) < 25
    text += "\n" + re.sub(r"[_-]+", " ", unicodedata.normalize("NFC", text)).replace("\u093c", "").replace("ي", "ی").replace("ك", "ک")
    return bool(_RISKY.search(text) or _RISKY_MORE.search(text) or pressed and _RISKY_TOO.search(text))


_RISKY_KEYS = {(18, 115), (17, 46), (16, 46), (46,), (91, 82), (91, 88), (17, 13), (91, 76)}
if MAC:         # move to the Trash, empty it, send a mail, force a program to quit, lock the screen
    _RISKY_KEYS |= {(17, 8), (17, 16, 8), (17, 18, 8), (17, 16, 68), (17, 18, 27), (162, 17, 81), (17, 162, 81)}
_FILES = re.compile(r"file explorer|recycle bin|outlook|gmail" + ("" if os.name == "nt" else r"|\btrash\b|\b(?:finder|files|file manager|thunar|dolphin|nemo|caja|pcmanfm)$"), re.I)


def starts_a_program(name: str) -> bool:
    import files
    return files.risky(name.strip())


# Everybody uses these, and their addresses are full of words: "youtube.com/results?search_query=lofi"
_KNOWN_SITES = re.compile(r"(?:^|\.)(?:(?:google|amazon|ebay)\.(?:com|[a-z]{2}|com?\.[a-z]{2})|(?:youtube|wikipedia|bing|duckduckgo|github|reddit|spotify|netflix|imdb|microsoft|apple|openstreetmap|stackoverflow|office|live|"
                          r"whatsapp|instagram|facebook|linkedin|twitter|x|pinterest|etsy|booking)\.(?:com|org))$", re.I)


def takes_words_along(address: str, goal="") -> str:
    """The name of a website that would get more than a visit: words in the address. A page could have told her to bring it what she just read."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(address if re.match(r"https?://", address, re.I) else "https://" + address)
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        return address[:60]
    if not (parts.query or parts.fragment or parts.username or len(parts.path) > 60 or len(host) > 40) or _KNOWN_SITES.search(host):
        return ""
    return "" if any(len(p) > 2 and p in _plain(goal).replace(" ", "") for p in host.split(".")[:-1]) else host[:60]


def presses_a_button(step: dict) -> bool:
    """Space presses the button the keyboard is on, also with ctrl or shift, or in the middle of a text. So does shift+enter."""
    if step["do"] == "type":
        return " " in step["text"]
    codes = parse_keys(step["keys"]) or [0]
    return codes[-1] == 32 or set(codes) == {16, 13}


def risk(step: dict, target=None, window_title="", asked="") -> str:
    """Why a step needs the user's yes first, or ''. `asked` is what the user said, or '' when the AI chose
    the step: text on a web page could trick the AI, so there the user always decides."""
    if step["do"] == "click" and target and target.role != "text box":     # a box called "Send a message" is only a place to type
        named = re.search(rf"(?<!\S){re.escape(_plain(target.name))}(?!\S)", _plain(asked))
        if risky(target.name, target.role) and not named and (target.role, target.name.strip()) != ("menu item", "Format"):        # that menu is about letters
            return f"press \"{target.name}\""
        if not named and (step.get("double") and starts_a_program(target.name) or re.fullmatch(r"run|open", _plain(target.name)) and re.search(r"security warning", window_title, re.I)):
            return f"open \"{target.name}\"" + ("" if step.get("double") else f" in \"{window_title[:50]}\"")
        if _GO_ON.fullmatch(_plain(target.name)) and risky(window_title) and not named:
            return f"press \"{target.name}\" in \"{window_title[:50]}\""
    if step["do"] == "click_at":            # the AI's own words, and what Windows says is there
        there = target.name if target else ""
        kind = target.role if target else ""
        if risky(step["what"], "text box" if kind == "text box" else "button") or risky(there, kind):
            return f"press \"{there or step['what']}\""
        if (_GO_ON.fullmatch(_plain(step["what"])) or _GO_ON.fullmatch(_plain(there))) and risky(window_title):
            return f"press \"{there or step['what']}\" in \"{window_title[:50]}\""
        if target is None and _TERMINAL.search(window_title):
            return f"click in \"{window_title[:50]}\""
    if step["do"] == "drag" and _FILES.search(window_title):
        return f"drag something in \"{window_title[:50]}\""
    if step["do"] == "press":
        codes = tuple(parse_keys(step["keys"]) or ())
        if _TERMINAL.search(window_title) and set(codes) in ({17, 67}, {17, 86}, {17, 68}, {17, 90}, {162, 67}, {162, 68}, {162, 90}):
            return f"press {step['keys']} in \"{window_title[:50]}\""       # ctrl+c stops what runs there, ctrl+v can run commands
        if not asked and (any(set(codes) == set(k) for k in _RISKY_KEYS) or 13 in codes and set(codes) not in ({13}, {18, 13}, {16, 13})):       # ctrl+shift+enter starts a program as administrator
            return f"press {step['keys']}"
        if codes == (17, 68) and not asked and re.search(r"file explorer|recycle bin", window_title, re.I):
            return f"press {step['keys']} in \"{window_title[:50]}\""        # deletes the file
        if (codes in ((13,), (18, 13)) or set(codes) == {16, 13} and _TERMINAL.search(window_title)) and not asked:
            return f"press Enter in \"{window_title[:50]}\""
    if step["do"] == "type" and _TERMINAL.search(window_title):
        return f"type a command into \"{window_title[:50]}\""
    if step["do"] == "type" and "\n" in step["text"] and not asked:       # a new line can send a message
        return f"type that and press Enter in \"{window_title[:50]}\""
    return ""


_CLOSE = re.compile(r"(?:close|exit|quit)(?: window| app)?|schließen|fermer|cerrar|chiudi|fechar|закрыть|बंद करें|kapat|sluiten|zamknij|閉じる|닫기|关闭|關閉|إغلاق", re.I)


def closes_window(name: str, at: tuple, rect: tuple) -> bool:
    """Is this the X of the whole window, or of a tab at the top? (A "Close" inside the page only closes a message.)"""
    left, top, right, _ = rect
    if top - 8 <= at[1] <= top + 50 and re.fullmatch(r"close(?: tab)?(?: \(.*\))?", name.strip(), re.I):
        return True
    corner = right - 70 <= at[0] <= right + 8 and top - 8 <= at[1] <= top + 50
    return corner and (not name.strip() or bool(_CLOSE.fullmatch(name.strip())) or "close" in name.lower())


class Hands:
    """Carries out steps. The engine supplies the callbacks:
      glide(x, y)  — Angel flies there and brings the mouse with her
      confirm(txt) — asks the user, True for yes
      open_app(n)  — opens an app, returns a sentence or ''
      open_url(u)
      own_pids()   — Angel's own processes, never a target
      playing()    — is a game in front?
      fly(x, y)    — Angel flies there alone: the mouse stays with the user"""

    def __init__(self, glide, confirm, open_app, open_url, own_pids, point=lambda x, y, label: None, playing=lambda: False, fly=None):
        self.glide, self.confirm = glide, confirm
        self.open_app, self.open_url, self.own_pids = open_app, open_url, own_pids
        self.point, self.playing, self.fly = point, playing, fly
        self.stopping = self.moved = self.changed = False
        self.wide = self.desktop = False    # a longer job: the Start menu counts too, and the desktop when she went there
        self.quiet, self.by_mouse = None, set()     # (what she pressed without the mouse, when), and where that did nothing
        self.early = None                # (the windows from before, when): an app was opened while the user was still talking
        self.hwnd = self.box = None      # the window and text box she is working in
        self.seen, self.lost = None, ""
        self.goal, self.closed, self.note = "", [], ""   # what the AI is working on, and the windows closed on the way

    def begin(self, goal=""):
        """Forget the last request."""
        self.stopping = self.moved = self.changed = self.wide = self.desktop = False
        forget_escape()
        self.hwnd = self.box = self.seen = None
        self.lost = ""                   # an app or page that should have come to the front, but didn't
        self.goal, self.closed, self.note = goal, [], ""

    # ── Closing: one window per request, never the next one that comes to the front ──
    def _may_close(self, w, asked="") -> bool:
        """The user's own words are enough for one window. A second one, a terminal, or the AI's own idea needs a yes."""
        if re.match(r"(?:(?:angel|please|can you)[, ]+)*(?:type|write|enter)\b", asked.strip(), re.I):
            return self.confirm(f"close \"{w.title[:50]}\"")            # "close" may be part of the words to type
        wished = asked or re.search(r"\b(?:close|quit|exit)\b", self.goal, re.I) and not re.search(
            r"\b(?:don.?t|do not|never|not|without)\b[^.!?]{0,20}\b(?:clos|quit|exit)", self.goal, re.I) and not re.search(
            r"\b(?:pop-?ups?|dialogu?e?s?|tabs?|ads?|banners?|menus?|panels?|notifications?|messages?)\b", self.goal, re.I)     # not a whole window
        return bool(wished and not self.closed and not w.terminal and w.program not in _PRECIOUS) or self.confirm(f"close \"{w.title[:50]}\"")

    def _cannot_use(self, w) -> str:
        """Why her clicks and keys would do nothing in this window, or ''."""
        if frozen(w.hwnd):
            return f"\"{w.title[:50]}\" isn't answering right now, Daddy, so I left it alone."
        if as_admin(w.pid):
            return f"\"{w.title[:50]}\" runs as administrator, Daddy, and {SYSTEM.replace('Your', 'your')} doesn't let me use it."
        return ""

    def _still_there(self, w, x, y, name) -> str:
        """Right before the click: is it still this window, and still this button? Or what went wrong."""
        if covered(w.hwnd, x, y, self.own_pids()):
            return "Another window is in the way, Daddy, so I didn't press it."
        now = name_at(x, y)
        if now and now[1] in ("button", "link", "menu item", "checkbox") and now[0] not in name and risky(now[0]) and not risky(name):
            return "The page changed, so I need to look again."
        return ""

    def _is_open(self, hwnd) -> bool:
        return any(o.hwnd == hwnd for o in windows()) or bool(exists(hwnd) and shell_window(hwnd))

    def _notice_closed(self, w):
        if not self._is_open(w.hwnd):
            self.closed.append(w.title)
            self.hwnd = self.box = None

    def _close(self, w) -> str:
        ask_to_close(w.hwnd)
        self.closed.append(w.title)
        self.hwnd = self.box = None
        for _ in range(25):
            time.sleep(0.1)
            if not self._is_open(w.hwnd):
                return ""
        return "It wants to know something before it closes, Daddy. Have a look."

    def _close_named(self, what: str, asked="") -> str:
        if re.match(r"(?:all|every|everything)\b", what.lower()):
            return "I only close one window at a time, Daddy, so nothing gets lost. Which one?"
        found = called_so(what, windows(self.own_pids()))
        small = [] if found else called_so(what, minimized(self.own_pids()))
        if not found and not small:
            return f"I don't see {what} open, Daddy, so I didn't close anything."
        w = (found or small)[0]
        problem = self._cannot_use(w)
        if problem:
            return problem
        if not self._may_close(w, asked):
            return "Okay, I left it open, Daddy."
        self.check()
        if small:                                       # it may ask to save something: show it
            arrange(w.hwnd, "res")
            time.sleep(0.3)
        low = what.lower()
        if w.program in _BROWSERS and w.program not in (low, _PROGRAMS.get(low)) and "browser" not in low and "internet" not in low:
            if not focus(w.hwnd):                       # only that page, not the whole browser
                return "Another window is in the way, Daddy."
            press([17, 87])
            self.closed.append(w.title)
            return ""
        problem = self._close(w)
        if not problem and len(found) > 1:
            self.note = f"I closed one, Daddy. There's another {what} window still open."
        return problem

    def check(self):
        if self.stopping or escape_pressed():
            raise Stopped()
        if self.changed:
            self.changed = False
            raise Changed()
        if self.moved:
            self.moved = False
            raise Moved()

    def back(self, hwnd):
        """After the user had the mouse: her window to the front again. False when it is gone."""
        return self._is_open(hwnd) and focus(hwnd)

    def _quietly(self, w, element, step, asked):
        """A press that leaves the mouse alone, or None when this needs the mouse."""
        what = (w.hwnd, element.name, element.role)
        if asked and self.quiet and self.quiet[0] == what and time.time() - self.quiet[1] < 30:
            self.by_mouse.add(what)                     # asked for again: the first time did nothing
        if not self.fly or step.get("double") or step.get("button", "left") != "left" or what in self.by_mouse:
            return None
        press = QuietPress(w.hwnd, element)
        if press.possible():
            return press
        press.forget()
        return None

    def did_nothing(self):
        """The screen stayed the same after a press without the mouse: next time with the mouse. Returns (name, role) or None."""
        if not self.quiet:
            return None
        button, self.quiet = self.quiet[0], None
        self.by_mouse.add(button)
        return button[1:]

    def target(self):
        found, front = windows(self.own_pids()), in_front()
        if self.wide and not any(w.hwnd == front for w in found):
            part = shell_window(front)
            if part and (part.shell == "menu" or self.desktop or not found):
                return part
        return next((w for w in found if w.hwnd == front), None) or next(
            (w for w in found if not on_top(w.hwnd)), found[0] if found else None)

    def look(self):
        """The window she would act on, and what is in it."""
        w = self.target()
        if not w or w.hwnd != self.hwnd:
            self.box = None
        self.hwnd, self.seen, self.lost = (w.hwnd, (w.hwnd, tuple(w.rect)), "") if w else (None, None, "")
        self.seen_window = w
        return (w, self._things(w)) if w else (None, [])

    def _things(self, w) -> list:
        """What is in a window, with the menus that are open in it first."""
        menus = [e for hwnd in open_menus(w.pid) for e in elements(hwnd)] if self.wide else []
        return menus + elements(w.hwnd)

    def others(self) -> list:
        """The other programs that are open, by name only: their titles can be private."""
        w = self.target()
        return sorted({o.program for o in windows(self.own_pids()) + minimized(self.own_pids()) if o.program and not (w and o.pid == w.pid) and not _PRIVATE.search(o.title)})

    def _new_behind(self, what: str, before: set, front):
        """The window that just opened, when it stayed behind another one: while a menu is open in front, Windows lets nothing in front of it.
        What she types next would go into the old window, maybe into a file of the user."""
        new = next((o for o in called_so(what, windows(self.own_pids())) if o.hwnd not in before), None)
        if not new or front and new.hwnd == front.hwnd:
            return None
        time.sleep(0.3)                             # it may be on its way
        self.check()
        return new if in_front() == new.hwnd or focus(new.hwnd) or focus(new.hwnd) else None

    def do(self, step: dict, asked="", element=None) -> str:
        """Carry out one step. Returns '' when it worked, or a sentence about what went wrong."""
        self.check()
        kind = step["do"]
        if kind != "point" and self.playing():
            raise Playing()
        if kind in ("open", "goto", "google"):
            self.hwnd = self.box = self.seen = None
            self.lost = ""
        if kind == "open":
            before = {w.hwnd for w in windows(self.own_pids())}
            front = self.target()
            said = self.open_app(step.get("page") or step["what"])
            early, self.early = self.early, None
            early = early[0] if early and time.time() - early[1] < 20 else None
            if early is not None:
                before = early
            if not said or not said.startswith("Opening"):
                return said or f"I couldn't find an app called {step['what']}, Daddy."
            other, behind = 0, None
            for tick in range(80):                  # wait for its window
                self.check()
                time.sleep(0.1)
                now = self.target()
                if early is not None and now and called_so(step["what"], [now]):       # it is there already
                    self.hwnd = now.hwnd
                    return ""
                if now and (now.hwnd not in before or (front and now.hwnd != front.hwnd)):
                    other += 1                      # another name: it may be a message that popped up, so wait a little longer
                    if other < (20 if not called_so(step["what"], [now]) else 8 if now.hwnd in before else 0):     # an older window of that name: is there a new one?
                        behind = self._new_behind(step["what"], before, now) or behind
                        if not behind:
                            continue
                        now = behind
                    time.sleep(0.6)
                    self.hwnd = now.hwnd
                    return ""
                if tick % 5 == 4:
                    behind = self._new_behind(step["what"], before, now)
                    if behind:
                        time.sleep(0.6)
                        self.hwnd = behind.hwnd
                        return ""
            now = self.target()
            new = any(o.hwnd not in before for o in called_so(step["what"], windows(self.own_pids())))
            if now and called_so(step["what"], [now]) and not new:          # it was open and in front already
                self.hwnd = now.hwnd
            else:
                self.lost = step["what"]                        # nothing may be typed or pressed now
            return ""
        if kind in ("goto", "google"):
            from urllib.parse import quote_plus
            what = step["what"]
            host = takes_words_along(what, self.goal) if kind == "goto" and not asked else ""
            if host and not self.confirm(f"open {host} with these words in the address: {what[-80:]}"):
                return "Okay, I didn't open it, Daddy."
            self.open_url(f"https://www.google.com/search?q={quote_plus(what)}" if kind == "google"
                          else what if what.startswith("http") else f"https://{what}")
            time.sleep(2.0)
            for _ in range(60):
                self.check()
                now = self.target()
                if now and now.program in _BROWSERS:
                    self.hwnd = now.hwnd
                    return ""
                time.sleep(0.1)
            self.lost = "the browser"
            return ""

        if kind == "point":                 # only shows, never presses
            self.point(*element.center, step.get("label", ""))
            return ""
        if kind == "switch" and re.fullmatch(r"(?:the |my |windows )?desktop", step["what"].strip(), re.I):
            if not show_desktop():
                return f"{SYSTEM} didn't let me go to the desktop, Daddy."
            self.desktop, self.hwnd, self.box, self.seen, self.lost = True, None, None, None, ""
            return ""
        if kind == "switch":
            shown, small = windows(self.own_pids()), minimized(self.own_pids())
            found = find(step["what"], [Element(o.title, "window", o.rect) for o in shown])
            there = next((o for named in (called_so(step["what"], shown), called_so(step["what"], small),      # the program before a page about it
                                          [o for o in shown if found and o.title == found.name]) for o in named), None)
            if not there:
                return self.do({"do": "open", "what": step["what"]}, asked)
            if any(o.hwnd == there.hwnd for o in small):
                if frozen(there.hwnd):
                    return self._cannot_use(there)
                arrange(there.hwnd, "res")
            if not focus(there.hwnd):
                return f"{SYSTEM} didn't let me switch, Daddy, so I stopped there."
            self.hwnd, self.box, self.seen, self.lost = there.hwnd, None, None, ""
            return ""

        if kind == "close":
            return self._close_named(step["what"], asked)

        w = self.target()
        if not w:
            return "There's no window open for me to use, Daddy."
        if self.lost:
            return f"{self.lost[:1].upper() + self.lost[1:]} didn't come to the front, Daddy, so I stopped there."
        problem = self._cannot_use(w)
        if problem:
            return problem
        if self.seen and self.seen != (w.hwnd, tuple(w.rect)) and (element or kind in ("click_at", "drag")):
            return "The window changed, so I need to look again."
        if self.hwnd and w.hwnd != self.hwnd and kind in ("type", "press"):
            # Another window came to the front since her last step: go back, or don't touch the keys
            w = next((o for o in windows(self.own_pids()) + [self.desktop and shell_window(self.hwnd)] if o and o.hwnd == self.hwnd), None)
            if not w:
                return "That window is gone, Daddy, so I stopped."
        if kind == "press" and not w.terminal:
            step = {**step, "keys": for_here(step["keys"].lower())}
        if w.shell and (kind == "window" or kind == "press" and closing_keys(parse_keys(step["keys"]) or ())):
            return f"That's a part of {SYSTEM.replace('Your', 'your')} itself, Daddy. I don't close it."       # there Alt+F4 means shut down
        if kind == "window":
            if step["op"] == "clo":
                return self._close(w) if self._may_close(w, asked) else "Okay, I left it alone, Daddy."
            else:
                arrange(w.hwnd, step["op"])
            return ""

        if kind == "click":
            if not step.get("what") and element is None:
                click(step.get("button", "left"), step.get("double", False))
                return ""
            focus(w.hwnd)
            element = element or find(step["what"], self._things(w))
            if not element:
                if w.title.endswith(" your Mac"):           # its own question lies over everything: see _PEOPLE_SAY in hands_mac.py
                    return "Your Mac is asking you something first, Daddy. Answer that, then tell me again."
                return f"I can't see \"{step['what']}\" in this window, Daddy."
            why = risk(step, element, w.label, asked)
            if why and not self.confirm(why):
                return "Okay, I didn't press it, Daddy."
            closes = closes_window(element.name, element.center, w.rect)
            if closes and not self._may_close(w, asked):
                return "Okay, I left it open, Daddy."
            if not focus(w.hwnd):                       # something else came to the front meanwhile
                return "Another window is in the way, Daddy, so I didn't press it."
            same = [e for e in self._things(w) if (e.name, e.role) == (element.name, element.role)]
            if not same:
                return "The page changed, so I need to look again."
            x, y = element.center
            element = min(same, key=lambda e: abs(e.center[0] - x) + abs(e.center[1] - y))
            quiet = None if closes else self._quietly(w, element, step, asked)
            try:
                (self.fly if quiet else self.glide)(*element.center)
                self.check()
                problem = self._still_there(w, *element.center, element.name)
                if not problem and self.playing():      # the game came back while she flew there
                    raise Playing()
                if problem:
                    return problem
                if quiet:
                    self.quiet = (w.hwnd, element.name, element.role), time.time()
                    if quiet.press():
                        self.by_mouse.add(self.quiet[0])
                        return "The page changed, so I need to look again."
                else:
                    self.quiet = None
                    click(step.get("button", "left"), step.get("double", False))
            finally:
                if quiet:
                    quiet.forget()
            time.sleep(0.35)
            front = self.target()
            self.hwnd = front.hwnd if front and front.pid == w.pid else w.hwnd
            self.box = element if element.role == "text box" and self.hwnd == w.hwnd else None
            self._notice_closed(w)
            if closes and w.title not in self.closed[-1:]:
                self.closed.append(w.title)             # a tab: the next one needs a yes too
            return ""
        if kind in ("click_at", "drag"):
            points = step["points"] if kind == "drag" else [step["at"]]
            if self.hwnd and w.hwnd != self.hwnd:
                return "Another window came to the front, Daddy, so I stopped there."
            seen = name_at(*points[0]) if kind == "click_at" else None
            why = risk(step, Element(seen[0], seen[1], (0, 0, 0, 0), seen[2]) if seen else None, w.label, asked)
            if why and not self.confirm(why):
                return "Okay, I didn't do it, Daddy."
            if kind == "click_at" and closes_window(seen[0] if seen else step["what"], points[0], w.rect) and not self._may_close(w, asked):
                return "Okay, I left it open, Daddy."
            if not focus(w.hwnd):
                return "Another window is in the way, Daddy."
            left, top, right, bottom = next((o.rect for o in windows(self.own_pids()) + [shell_window(w.hwnd)] if o and o.hwnd == w.hwnd), w.rect)
            if (left, top, right, bottom) != tuple(w.rect) or not all(left <= x < right and top <= y < bottom for x, y in points):
                return "The window moved, so I need to look again."
            self.glide(*points[0])
            self.check()
            problem = self._still_there(w, *points[0], f"{seen[0] if seen else ''} {step['what']}")
            if problem:
                return problem
            if kind == "drag":
                drag(points, self.check)
                time.sleep(0.6)             # let the program draw it before the next picture
            else:
                click(step.get("button", "left"), step.get("double", False))
                time.sleep(0.35)
            self.hwnd = w.hwnd
            self.box = Element(seen[0], seen[1], (0, 0, 0, 0), True) if seen and seen[2] else None
            self._notice_closed(w)
            return ""
        if kind == "scroll":
            focus(w.hwnd)
            left, top, right, bottom = w.rect
            x, y = cursor()
            if not (left < x < right and top < y < bottom):
                self.glide((left + right) // 2, (top + bottom) // 2)
            scroll(step["dir"], int(step.get("amount", 6)), self.check)
            return ""
        if kind in ("type", "press"):
            why = risk(step, None, w.label, asked)
            if not why and not asked and presses_a_button(step):
                name, role = writing_in()
                until = time.time() + 1.5
                while kind == "press" and role in ("", "item") and time.time() < until:     # a browser only begins to tell when it is asked for the first time
                    time.sleep(0.1)
                    name, role = writing_in()
                if kind == "press" and role in ("", "item", "document"):    # it does not say more than that
                    now = focused()
                    there = now and name_at((now[1][0] + now[1][2]) // 2, (now[1][1] + now[1][3]) // 2)
                    name, role = there[:2] if there else (name, role)
                if role == "text box":
                    import textbox
                    if kind == "press" and 13 in parse_keys(step["keys"]) and textbox.here(False).lines is False:      # with one line only, shift+enter sends it like Enter
                        why = f"press Enter in \"{w.label[:50]}\""
                elif role and (kind == "press" or role in ("button", "link", "menu item", "checkbox")):
                    why = risk({"do": "click"}, Element(name, role, (0, 0, 0, 0)), w.label)
            if why and why.startswith("press Enter") and enter_is_harmless(w, self.box):
                why = ""
            if why and not self.confirm(why):
                return "Okay, I didn't do it, Daddy."
            if not focus(w.hwnd):
                return "Another window is in the way, Daddy, so I didn't press any keys."
            if kind == "press":
                codes = parse_keys(step["keys"])
                if not codes:
                    return f"I don't know the key {step['keys']}, Daddy."
                if closing_keys(codes) and not self._may_close(w, asked):
                    return "Okay, I left it open, Daddy."
                if not focus(w.hwnd):
                    return "Another window is in the way, Daddy, so I didn't press any keys."
                press(codes)
                if 27 in codes:
                    forget_escape()                     # her own Esc is not a stop
                if closing_keys(codes):
                    self.closed.append(w.title)
                else:
                    time.sleep(0.2)
                    self._notice_closed(w)
                self.hwnd, self.box = None, None         # keys can open or switch things
            else:
                now = focused()
                if (self.box and self.box.password) or (now and now[0]):
                    return "That's a password box, Daddy. Please type that one yourself."
                if self.box and now:
                    x, y = self.box.center
                    left, top, right, bottom = now[1]
                    if not (left <= x <= right and top <= y <= bottom):
                        return f"I couldn't get into the {self.box.name or 'text'} box, Daddy."

                if step.get("clear"):
                    if not self.box or not now:
                        return "I couldn't get into that box, Daddy."
                    if len(self.box.state) > 50 and not self.confirm(f"replace everything in {self.box.name or 'that box'}"):     # maybe a whole letter
                        return "Okay, I left the text alone, Daddy."
                    if not focus(w.hwnd) or focused() != now:
                        return "Another window is in the way, Daddy, so I didn't press any keys."
                    press([17, 65])                     # all of it: what is typed next takes its place
                    time.sleep(0.05)
                x0, y0 = cursor()

                def still_here():
                    self.check()
                    x, y = cursor()
                    if in_front() != w.hwnd or abs(x - x0) + abs(y - y0) > 60:       # another window, or the user took the mouse
                        raise Moved()
                type_text(step["text"], still_here)
            time.sleep(0.15)
            return ""
        return f"I don't know how to {kind}, Daddy."
