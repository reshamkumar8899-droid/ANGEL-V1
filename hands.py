"""Angel's hands: she finds buttons and text boxes through Windows accessibility (the same
information screen readers use), and works the real mouse and keyboard.

Nothing here takes a picture of the screen or sends anything anywhere."""
import ctypes
import difflib
import re
import time
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
for _f in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW"):
    getattr(user32, _f).argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))    # work in real pixels


class Stopped(Exception):
    """The user said stop, pressed Esc or took the mouse back."""


# ── Windows ───────────────────────────────────────────────
@dataclass
class Window:
    hwnd: int
    title: str
    pid: int
    rect: tuple        # left, top, right, bottom

    @property
    def program(self) -> str:
        """'chrome' for chrome.exe"""
        import psutil
        try:
            return psutil.Process(self.pid).name().lower().removesuffix(".exe")
        except Exception:
            return ""

    @property
    def label(self) -> str:
        return self.title if not self.terminal or _TERMINAL.search(self.title) else f"Terminal: {self.title}"

    @property
    def terminal(self) -> bool:
        return self.program in _TERMINALS or bool(_TERMINAL.search(self.title))


_TERMINALS = {"windowsterminal", "openconsole", "conhost", "cmd", "powershell", "pwsh", "wezterm-gui", "alacritty", "mintty", "putty"}
_PRECIOUS = _TERMINALS | {"claude", "code", "cursor", "windsurf", "devenv", "pycharm64", "idea64", "studio64"}     # work may be running in there
_BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "opera_gx", "vivaldi", "arc", "zen", "chromium"}
_PROGRAMS = {"edge": "msedge", "microsoft edge": "msedge", "google chrome": "chrome", "word": "winword", "powerpoint": "powerpnt", "vs code": "code",
             "vscode": "code", "visual studio code": "code", "file explorer": "explorer", "files": "explorer", "opera": "opera", "terminal": "windowsterminal",
             "command prompt": "cmd", "task manager": "taskmgr", "paint": "mspaint", "obs": "obs64", "vlc": "vlc"}


def called_so(what: str, found: list) -> list:
    """The open windows the user could mean by "browser", "chrome", "notepad" or "youtube", front to back.
    Only the program or the end of the title counts: a page about Chrome is not Chrome."""
    low = what.lower().strip()
    if low in ("browser", "web browser", "internet", "internet browser"):
        return [w for w in found if w.program in _BROWSERS]
    exact = [w for w in found if w.program in (_PROGRAMS.get(low, low), low.replace(" ", ""))]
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


_SHELL = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow",
          "XamlExplorerHostIslandWindow", "TopLevelWindowForOverflowXamlIsland"}


def windows(skip_pids=()) -> list:
    """Visible windows, front to back, without the desktop, the taskbar and Angel herself."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if not n or user32.GetWindowLongW(hwnd, -20) & 0x80:        # tool windows
            return True
        cloaked = wintypes.DWORD()
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if cloaked.value or cls.value in _SHELL or pid.value in skip_pids:
            return True
        title = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, title, n + 1)
        if title.value.startswith("A.N.G.E.L"):                     # her own console
            return True
        r = wintypes.RECT()
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), 16):
            user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left < 60 or r.bottom - r.top < 40:
            return True
        found.append(Window(hwnd, title.value, pid.value, (r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(each, 0)
    return found


def focus(hwnd) -> bool:
    if user32.GetForegroundWindow() != hwnd:
        user32.keybd_event(0x12, 0, 0, 0)        # Windows allows the switch right after an Alt press
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
        for _ in range(20):
            if user32.GetForegroundWindow() == hwnd:
                break
            time.sleep(0.02)
    return user32.GetForegroundWindow() == hwnd


# ── What's on screen ──────────────────────────────────────
@dataclass
class Element:
    name: str
    role: str
    rect: tuple
    password: bool = False
    state: str = ""         # what is typed in it, or "on" / "off" / "selected"

    @property
    def center(self):
        left, top, right, bottom = self.rect
        return (left + right) // 2, (top + bottom) // 2


_ROLES = {50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "text box", 50005: "link",
          50007: "item", 50011: "menu item", 50013: "option", 50015: "slider", 50019: "tab",
          50024: "item", 50029: "item", 50030: "document", 50031: "button", 50035: "header"}
_uia = None


def _automation():
    global _uia
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    if _uia is None:
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient
        _uia = UIAutomationClient
    return comtypes.client.CreateObject(_uia.CUIAutomation, interface=_uia.IUIAutomation)


def _state(e, role) -> str:
    try:
        if e.CachedIsPassword:
            return ""
        if role in ("text box", "dropdown"):
            return re.sub(r"\s+", " ", str(e.GetCachedPropertyValue(30045) or ""))[:60]
        if role == "checkbox":
            return {0: "off", 1: "on"}.get(e.GetCachedPropertyValueEx(30086, True), "")
        if role in ("tab", "option") and e.GetCachedPropertyValueEx(30079, True) is True:
            return "selected"
    except Exception:
        pass
    return ""


def elements(hwnd, limit=400) -> list:
    """What is in a window. Empty when it closed or didn't answer."""
    try:
        return _elements(hwnd)
    except Stopped:
        raise
    except Exception as e:
        print(f"[Angel] Reading the window: {type(e).__name__}")
        return []


def _elements(hwnd, limit=400) -> list:
    """Things that can be clicked or typed into in a window, top to bottom."""
    auto = _automation()
    root = auto.ElementFromHandle(hwnd)
    cache = auto.CreateCacheRequest()
    for prop in (30005, 30003, 30001, 30019, 30010, 30045, 30086, 30079):
        # name, type, rectangle, password, enabled, value, ticked, selected
        cache.AddProperty(prop)
    kinds = None
    for role in _ROLES:
        c = auto.CreatePropertyCondition(30003, role)
        kinds = c if kinds is None else auto.CreateOrCondition(kinds, c)
    shown = auto.CreateAndCondition(auto.CreatePropertyCondition(30022, False), kinds)
    found = root.FindAllBuildCache(_uia.TreeScope_Descendants, shown, cache)
    out = []
    for i in range(min(found.Length, 2000)):
        e = found.GetElement(i)
        r = e.CachedBoundingRectangle
        name = re.sub(r"\s+", " ", e.CachedName or "").strip()
        role = _ROLES.get(e.CachedControlType, "item")
        if r.right - r.left < 4 or r.bottom - r.top < 4 or not e.CachedIsEnabled:
            continue
        if not name and role != "text box":
            continue
        out.append(Element(name[:90], role, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsPassword), _state(e, role)))
        if len(out) >= limit:
            break
    return sorted(out, key=lambda e: (e.rect[1] // 12, e.rect[0]))


def focused():
    """(is a password box, rectangle) of what the keyboard is typing into, or None."""
    try:
        e = _automation().GetFocusedElement()
        r = e.CurrentBoundingRectangle
        return bool(e.CurrentIsPassword), (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def name_at(x, y):
    """(name, role, is a password box) of what is at a point on the screen, or None."""
    try:
        e = _automation().ElementFromPoint(_uia.tagPOINT(int(x), int(y)))
        return re.sub(r"\s+", " ", e.CurrentName or "").strip()[:90], _ROLES.get(e.CurrentControlType, "item"), bool(e.CurrentIsPassword)
    except Exception:
        return None


# ── A picture of one window ───────────────────────────────
_PRIVATE = re.compile(r"password|1password|bitwarden|keepass|lastpass|authenticator|incognito|inprivate|private browsing", re.I)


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


def _drawn_size(hwnd) -> float:
    """Older programs draw themselves small and Windows enlarges them. How big its own drawing is (0.8 at 125%)."""
    try:
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        x, y = wintypes.UINT(), wintypes.UINT()
        ctypes.windll.shcore.GetDpiForMonitor(wintypes.HMONITOR(user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)), 0,
                                              ctypes.byref(x), ctypes.byref(y))
        return min(1.0, user32.GetDpiForWindow(wintypes.HWND(hwnd)) / x.value) or 1.0
    except Exception:
        return 1.0


def picture(window, items=(), limit=1280):
    """Only this window (not what is around or on top of it), with password boxes blacked out.
    None when there is no picture, or when the window is a private one."""
    if not window or _PRIVATE.search(window.title):
        return None
    import io
    from PIL import Image, ImageDraw
    r = wintypes.RECT()
    user32.GetWindowRect(window.hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w < 20 or h < 20:
        return None
    gdi = ctypes.windll.gdi32
    for f, kinds, result in ((user32.GetWindowDC, [wintypes.HWND], wintypes.HDC),
                             (user32.ReleaseDC, [wintypes.HWND, wintypes.HDC], ctypes.c_int),
                             (user32.PrintWindow, [wintypes.HWND, wintypes.HDC, wintypes.UINT], wintypes.BOOL),
                             (gdi.CreateCompatibleDC, [wintypes.HDC], wintypes.HDC),
                             (gdi.CreateCompatibleBitmap, [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP),
                             (gdi.SelectObject, [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ),
                             (gdi.DeleteObject, [wintypes.HGDIOBJ], wintypes.BOOL),
                             (gdi.DeleteDC, [wintypes.HDC], wintypes.BOOL),
                             (gdi.GetDIBits, [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                              ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT], ctypes.c_int)):
        f.argtypes, f.restype = kinds, result
    dc = user32.GetWindowDC(window.hwnd)
    memory = gdi.CreateCompatibleDC(dc)
    bitmap = gdi.CreateCompatibleBitmap(dc, w, h)
    try:
        old = gdi.SelectObject(memory, bitmap)
        ok = user32.PrintWindow(window.hwnd, memory, 2)
        gdi.SelectObject(memory, old)
        head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16)
        data = ctypes.create_string_buffer(w * h * 4)
        if not ok or not gdi.GetDIBits(memory, bitmap, 0, h, data, head, 0):
            return None
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user32.ReleaseDC(window.hwnd, dc)
    shot = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1).copy()
    drawn = _drawn_size(window.hwnd)
    if drawn < 1:
        shot = shot.crop((0, 0, round(w * drawn), round(h * drawn))).resize((w, h), Image.BICUBIC)
    paint = ImageDraw.Draw(shot)
    for e in items:
        if e.password:
            paint.rectangle([e.rect[0] - r.left, e.rect[1] - r.top, e.rect[2] - r.left, e.rect[3] - r.top], fill="black")
    # Leave out the invisible border Windows puts around a window
    shot = shot.crop((window.rect[0] - r.left, window.rect[1] - r.top, window.rect[2] - r.left, window.rect[3] - r.top))
    if shot.getbbox() is None:              # all black: this program doesn't let itself be drawn
        return None
    scale = min(1.0, limit / max(shot.size))
    if scale < 1:
        shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)
    out = io.BytesIO()
    shot.save(out, "JPEG", quality=82)
    return View(out.getvalue(), shot.size, window.rect[:2], scale)


_KIND_WORDS = {"button": "button", "link": "link", "tab": "tab", "checkbox": "checkbox", "box": "text box",
               "field": "text box", "input": "text box", "bar": "text box", "menu": "menu item",
               "icon": "", "option": "option"}


def _plain(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def find(what: str, items: list):
    """The element the user most likely means, or None. Exact names win over partial ones."""
    want = re.sub(r"^(?:the|a|an|on|my) ", "", _plain(what))
    words = want.split()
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
        elif all(re.search(rf"\b{re.escape(w)}", name) for w in words):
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
class _KEY(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEY), ("mi", _MOUSE)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(*inputs):
    user32.SendInput(len(inputs), (_INPUT * len(inputs))(*inputs), ctypes.sizeof(_INPUT))


def _key(vk=0, up=False, char=0):
    return _INPUT(type=1, ki=_KEY(vk, char, (2 if up else 0) | (4 if char else 0)
                                  | (1 if vk in _EXTENDED else 0), 0, 0))


def _mouse(flags, data=0):
    return _INPUT(type=0, mi=_MOUSE(0, 0, data & 0xFFFFFFFF, flags, 0, 0))


KEYS = {"enter": 13, "return": 13, "esc": 27, "escape": 27, "tab": 9, "space": 32, "backspace": 8,
        "delete": 46, "del": 46, "insert": 45, "home": 36, "end": 35, "page up": 33, "pageup": 33,
        "page down": 34, "pagedown": 34, "left": 37, "up": 38, "right": 39, "down": 40,
        "ctrl": 17, "control": 17, "shift": 16, "alt": 18, "win": 91, "windows": 91,
        "plus": 187, "minus": 189, **{f"f{i}": 111 + i for i in range(1, 13)},
        **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
_EXTENDED = {33, 34, 35, 36, 37, 38, 39, 40, 45, 46, 91}


def parse_keys(text: str):
    """'ctrl+shift+t' or 'control t' → key codes, or None."""
    text = text.lower().strip().replace(" plus ", "+")
    text = re.sub(r"^the\b|\b(arrow|key|keys)\b", "", text).strip()
    parts = [p.strip() for p in (text.split("+") if "+" in text else [text]) if p.strip()]
    if len(parts) == 1 and parts[0] not in KEYS:
        parts = text.split()
    codes = [KEYS.get(p) for p in parts]
    if not codes or None in codes or len(codes) > 4:
        return None
    if any(c not in (16, 17, 18, 91) for c in codes[:-1]):
        return None
    return codes


def press(codes):
    _send(*[_key(c) for c in codes])
    time.sleep(0.03)
    _send(*[_key(c, up=True) for c in reversed(codes)])


def type_text(text: str, check=lambda: None):
    for ch in text:
        check()
        if ch == "\n":
            press([13])
        else:
            units = ch.encode("utf-16-le")
            for i in range(0, len(units), 2):
                code = int.from_bytes(units[i:i + 2], "little")
                _send(_key(char=code), _key(char=code, up=True))
        time.sleep(0.012)


def cursor():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def click(button="left", double=False):
    down, up = (8, 16) if button == "right" else (2, 4)
    for _ in range(2 if double else 1):
        _send(_mouse(down))
        time.sleep(0.03)
        _send(_mouse(up))
        time.sleep(0.05)


def drag(points, check=lambda: None):
    """Hold the left button along a path. The button is always let go again, and she stops when the user grabs the mouse."""
    user32.SetCursorPos(*points[0])
    at = points[0]
    time.sleep(0.05)
    _send(_mouse(2))
    try:
        time.sleep(0.06)
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 14))
            for i in range(1, n + 1):
                check()
                x, y = cursor()
                if abs(x - at[0]) + abs(y - at[1]) > 24:
                    raise Stopped()
                at = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
                user32.SetCursorPos(*at)
                time.sleep(0.008)
        time.sleep(0.06)
    finally:
        _send(_mouse(4))


def scroll(direction: str, amount: int):
    sideways = direction in ("left", "right")
    step = 120 if direction in ("up", "right") else -120
    for _ in range(amount):
        _send(_mouse(0x1000 if sideways else 0x0800, step))
        time.sleep(0.025)


# ── Understanding commands (no AI needed) ─────────────────
_SHORTCUTS = {
    r"(?:open (?:a )?)?new tab": "ctrl+t", r"close (?:this |the )?tab": "ctrl+w",
    r"next tab": "ctrl+tab", r"(?:previous|last) tab": "ctrl+shift+tab", r"reopen (?:the )?tab": "ctrl+shift+t",
    r"go back|back": "alt+left", r"go forward": "alt+right", r"refresh|reload(?: the page)?": "f5",
    r"zoom in": "ctrl+plus", r"zoom out": "ctrl+minus", r"copy(?: that| this| it)?": "ctrl+c",
    r"paste(?: that| this| it)?": "ctrl+v", r"undo(?: that| it)?": "ctrl+z", r"redo": "ctrl+y",
    r"select (?:all|everything)": "ctrl+a", r"save(?: this| it| the file)?": "ctrl+s",
    r"show (?:me )?(?:the )?desktop": "win+d",
}
_NUMBER = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_AMOUNT = {"a little": 2, "a bit": 2, "a lot": 15, "to the top": 60, "to the bottom": 60}


_PIECE = (r"(?:poem|essay|story|letter|e-?mail|message|paragraphs?|sentences?|lines|words|song|script|summary|report|speech|review|"
          r"tweet|caption|joke|note|code|article|notes)\b")
_COMPOSE = {        # a request to make something up, not the text itself
    "write": re.compile(r"(?:me|an?|some|the|about|my|something|anything|everything|your name)\b|(?:it|this|that)(?: (?:down|again|out|better)\b|$)"
                        r"|down |(?:back )?to (?:my|him|her|them)\b|what (?:i|you|he|she)\b|like |(?:one )?more$|again$|better$"
                        r"|(?:(?:one|two|three|four|five|\d+|short|long|funny|nice|little|love|birthday|happy birthday|python|html) )*" + _PIECE, re.I),
    "type": re.compile(r"(?:out )?an? (?:[\w-]+ ){0,2}?" + _PIECE + r" (?:about|to|for|on|of|saying)\b", re.I),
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
                return {"do": "press", "keys": "ctrl+a"}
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
        # "write a poem about cats" is a request for the AI, not text to type
        if text[:1] not in "\"'“" and _COMPOSE[low.split()[0]].match(text):
            return None
        return {"do": "type", "text": text.strip("\"'") if text[:1] in "\"'" else text}
    m = re.fullmatch(r"scroll(?:\s+(up|down|left|right))?(?:\s+(a little|a bit|a lot|to the top|to the bottom))?", low)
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
        return [{"do": "press", "keys": "ctrl+f"}, {"do": "type", "text": m.group(1).strip("\"'")}]
    m = re.fullmatch(r"(?:switch|go back|change) to (?:the )?(.+?)(?: window| app)?", t, re.I)
    if m and not re.search(r"\b(?:mode|theme|tab|settings?|page|language|song|track|topic|account|screen)\b"
                             r"|^(?:sleep|bed|work|school|home|what|where|when|the|a|an|my|your|me|you|being|normal|something|someone|plan|headphones|speakers?|"
                             r"english|hindi|spanish|french|german|tamil|telugu|urdu|punjabi|bengali|marathi|gujarati|luna|gemma)\b", m.group(1), re.I):
        return {"do": "switch", "what": m.group(1)}
    m = re.fullmatch(r"(minimi[sz]e|maximi[sz]e|restore|close)(?: (?:the|this|that|it))?(?: (?:window|one))?", low)
    if m and (low != "close"):
        return {"do": "window", "op": m.group(1)[:3]}
    m = re.fullmatch(r"(?:close|quit|exit)(?: out of)? (?:the |my |this |that )?((?:[\w.+-]+ ?){1,4}?)(?: (?:window|app|application|program))?(?: now)?", low)
    if m and not re.search(r"\b(?:pop-?ups?|dialogu?e?s?|menus?|tabs?|notifications?|messages?|banners?|ads?|box|panels?|sidebar|full ?screen|files?(?! explorer)|door|window|"
                           r"eyes|mouth|your|to|enough|by|call|it|playing|job|deal|account)\b", m.group(1)):
        return {"do": "close", "what": m.group(1).strip()}
    m = re.fullmatch(r"(?:go to|visit|open)\s+((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)", low)
    if m:
        return {"do": "goto", "what": m.group(1)}
    m = re.fullmatch(r"(?:google|search google for|search the web for)\s+(.+)", t, re.I)
    if m:
        return {"do": "google", "what": m.group(1)}
    for pattern, keys in _SHORTCUTS.items():
        if re.fullmatch(pattern, low):
            return {"do": "press", "keys": keys}
    m = re.fullmatch(r"(?:open|launch|start|run)\s+(?:the\s+)?(.+)", t, re.I)
    if m:
        return {"do": "open", "what": m.group(1)}
    return None


def parse(message: str):
    """Turn 'open notepad and type hello' into steps, or None when it isn't a hands command."""
    text = message.strip()
    text = re.sub(r"^(?:hey\s+)?angel[\s,]+", "", text, flags=re.I)
    text = re.sub(r"^(?:can|could|will|would) you\s+|^please\s+", "", text, flags=re.I)
    pieces = re.split(r"(\s*[,.!?]?\s+(?:and then|then|and)\s+|\s*,\s+(?=\w))", text, flags=re.I)
    steps, i = [], 0
    while i < len(pieces):
        step = _parse_step(pieces[i])
        if steps and steps[-1]["do"] == "type" and pieces[i - 1].strip() == ",":     # "type dear team, save this"
            step = None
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
    m = re.match(r"(press|double|type|scroll|open|google|say|done|point|wait|focus|click|drag|switch)\b\s*(.*)$", line, re.I | re.S)
    if not m:
        return None, None, "not a command"
    verb, rest = m.group(1).lower(), m.group(2).strip()
    element = None
    if verb == "drag" or verb in ("click", "press", "double") and re.match(r"\(?-?\d+(?:\.\d+)?[ ,]+-?\d", rest):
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
        return {"do": "click_at", "at": points[0], "what": label, "double": verb == "double"}, None, ""
    n = re.match(r"\[?#\s*(\d+)\]?\s*", rest)
    if not n and verb in ("press", "click", "double", "point") and re.match(r"\d{1,3}\b", rest):
        n = re.match(r"(\d+)\s*", rest)       # small models forget the #
    if not n and verb == "type":
        n = re.match(r"(\d{1,3})\s+(?=[\"'“])", rest)
    if n:
        if not 1 <= int(n.group(1)) <= len(items):
            return None, None, f"#{n.group(1)} is not in the list"
        element, rest = items[int(n.group(1)) - 1], rest[n.end():].strip()
    text = rest[1:-1] if len(rest) > 1 and rest[0] in "\"'“" and rest[-1] in "\"'”" else rest.strip("\"“”")
    text = text.replace('\\"', '"').replace("\\n", "\n")
    if verb in ("press", "click", "double", "focus") and element:
        return {"do": "click", "what": element.name, "button": "left", "double": verb == "double"}, element, ""
    if verb == "press" and parse_keys(text):
        return {"do": "press", "keys": text}, None, ""
    if verb == "type" and text:
        return {"do": "type", "text": text}, element, ""
    if verb == "scroll":
        way = re.search(r"up|down|left|right", rest.lower())
        return {"do": "scroll", "dir": way.group(0) if way else "down", "amount": 6}, None, ""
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


def closing_keys(codes) -> bool:
    """ctrl+w, ctrl+f4, alt+f4, ctrl+shift+w, ctrl+q: they close a page or a window"""
    return frozenset(codes) in {frozenset(k) for k in ((17, 87), (17, 115), (18, 115), (17, 16, 87), (17, 81), (17, 16, 81))}


def risky(text: str) -> bool:
    return bool(_RISKY.search(text) or _RISKY_MORE.search(text))


_RISKY_KEYS = {(18, 115), (17, 46), (16, 46), (46,), (91, 82), (91, 88), (17, 13), (91, 76)}
_TERMINAL = re.compile(r"powershell|command prompt|terminal|cmd\.exe|registry editor|^run$|administrator:", re.I)


def risk(step: dict, target=None, window_title="", asked="") -> str:
    """Why a step needs the user's yes first, or ''. `asked` is what the user said, or '' when the AI chose
    the step: text on a web page could trick the AI, so there the user always decides."""
    if step["do"] == "click" and target:
        if risky(target.name) and not re.search(rf"(?<!\w){re.escape(_plain(target.name))}(?!\w)", _plain(asked)):
            return f"press \"{target.name}\""
    if step["do"] == "click_at":            # the AI's own words, and what Windows says is there
        there = target.name if target else ""
        if risky(step["what"]) or risky(there):
            return f"press \"{there or step['what']}\""
        if target is None and _TERMINAL.search(window_title):
            return f"click in \"{window_title[:50]}\""
    if step["do"] == "drag" and re.search(r"file explorer|recycle bin|outlook|gmail", window_title, re.I):
        return f"drag something in \"{window_title[:50]}\""
    if step["do"] == "press":
        codes = tuple(parse_keys(step["keys"]) or ())
        if _TERMINAL.search(window_title) and set(codes) in ({17, 67}, {17, 86}, {17, 68}, {17, 90}):
            return f"press {step['keys']} in \"{window_title[:50]}\""       # ctrl+c stops what runs there, ctrl+v can run commands
        if codes in _RISKY_KEYS and not asked:
            return f"press {step['keys']}"
        if codes == (13,) and not asked:
            return f"press Enter in \"{window_title[:50]}\""
    if step["do"] == "type" and _TERMINAL.search(window_title):
        return f"type a command into \"{window_title[:50]}\""
    if step["do"] == "type" and "\n" in step["text"] and not asked:       # a new line can send a message
        return f"type that and press Enter in \"{window_title[:50]}\""
    return ""


_CLOSE = re.compile(r"(?:close|exit|quit)(?: window| app)?|schließen|fermer|cerrar|chiudi|fechar|закрыть|बंद करें|kapat|sluiten|zamknij|閉じる|닫기|关闭|關閉|إغلاق", re.I)


def closes_window(name: str, at: tuple, rect: tuple) -> bool:
    """Is this the X of the whole window? (A "Close" inside the page only closes a message.)"""
    left, top, right, _ = rect
    corner = right - 70 <= at[0] <= right + 8 and top - 8 <= at[1] <= top + 50
    return corner and (not name.strip() or bool(_CLOSE.fullmatch(name.strip())) or "close" in name.lower())


class Hands:
    """Carries out steps. The engine supplies the callbacks:
      glide(x, y)  — Angel flies there and brings the mouse with her
      confirm(txt) — asks the user, True for yes
      open_app(n)  — opens an app, returns a sentence or ''
      open_url(u)
      own_pids()   — Angel's own processes, never a target"""

    def __init__(self, glide, confirm, open_app, open_url, own_pids, point=lambda x, y, label: None):
        self.glide, self.confirm = glide, confirm
        self.open_app, self.open_url, self.own_pids = open_app, open_url, own_pids
        self.point = point
        self.stopping = False
        self.hwnd = self.box = None      # the window and text box she is working in
        self.seen, self.lost = None, ""
        self.goal, self.closed, self.note = "", [], ""   # what the AI is working on, and the windows closed on the way

    def begin(self, goal=""):
        """Forget the last request."""
        self.stopping = False
        user32.GetAsyncKeyState(0x1B)    # forget an Esc from before
        self.hwnd = self.box = self.seen = None
        self.lost = ""                   # an app or page that should have come to the front, but didn't
        self.goal, self.closed, self.note = goal, [], ""

    # ── Closing: one window per request, never the next one that comes to the front ──
    def _may_close(self, w, asked="") -> bool:
        """The user's own words are enough for one window. A second one, a terminal, or the AI's own idea needs a yes."""
        if re.match(r"(?:(?:angel|please|can you)[, ]+)*(?:type|write|enter)\b", asked.strip(), re.I):
            return self.confirm(f"close \"{w.title[:50]}\"")            # "close" may be part of the words to type
        wished = asked or re.search(r"\b(?:close|quit|exit)\b", self.goal, re.I)
        return bool(wished and not self.closed and not w.terminal and w.program not in _PRECIOUS) or self.confirm(f"close \"{w.title[:50]}\"")

    def _is_open(self, hwnd) -> bool:
        return any(o.hwnd == hwnd for o in windows())

    def _notice_closed(self, w):
        if not self._is_open(w.hwnd):
            self.closed.append(w.title)
            self.hwnd = self.box = None

    def _close(self, w) -> str:
        user32.PostMessageW(w.hwnd, 0x10, 0, 0)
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
        if not found:
            return f"I don't see {what} open, Daddy, so I didn't close anything."
        w = found[0]
        if not self._may_close(w, asked):
            return "Okay, I left it open, Daddy."
        self.check()
        low = what.lower()
        if w.program in _BROWSERS and w.program not in (low, _PROGRAMS.get(low)) and "browser" not in low and "internet" not in low:
            if not focus(w.hwnd):                       # only that page, not the whole browser
                return "Another window is in the way, Daddy."
            press(parse_keys("ctrl+w"))
            self.closed.append(w.title)
            return ""
        problem = self._close(w)
        if not problem and len(found) > 1:
            self.note = f"I closed one, Daddy. There's another {what} window still open."
        return problem

    def check(self):
        if self.stopping or user32.GetAsyncKeyState(0x1B) & 0x8001:
            raise Stopped()

    def target(self):
        found, front = windows(self.own_pids()), user32.GetForegroundWindow()
        return next((w for w in found if w.hwnd == front), None) or next(
            (w for w in found if not user32.GetWindowLongW(w.hwnd, -20) & 8), found[0] if found else None)

    def look(self):
        """The window she would act on, and what is in it."""
        w = self.target()
        if not w or w.hwnd != self.hwnd:
            self.box = None
        self.hwnd, self.seen, self.lost = (w.hwnd, (w.hwnd, tuple(w.rect)), "") if w else (None, None, "")
        return (w, elements(w.hwnd)) if w else (None, [])

    def do(self, step: dict, asked="", element=None) -> str:
        """Carry out one step. Returns '' when it worked, or a sentence about what went wrong."""
        self.check()
        kind = step["do"]
        if kind in ("open", "goto", "google"):
            self.hwnd = self.box = self.seen = None
            self.lost = ""
        if kind == "open":
            before = {w.hwnd for w in windows(self.own_pids())}
            front = self.target()
            said = self.open_app(step["what"])
            if not said or said.startswith("Couldn't"):
                return said or f"I couldn't find an app called {step['what']}, Daddy."
            for _ in range(80):                     # wait for its window
                self.check()
                time.sleep(0.1)
                now = self.target()
                if now and (now.hwnd not in before or (front and now.hwnd != front.hwnd)):
                    time.sleep(0.6)
                    self.hwnd = now.hwnd
                    return ""
            now = self.target()
            if now and called_so(step["what"], [now]):          # it was open and in front already
                self.hwnd = now.hwnd
            else:
                self.lost = step["what"]                        # nothing may be typed or pressed now
            return ""
        if kind in ("goto", "google"):
            from urllib.parse import quote_plus
            what = step["what"]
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
        if kind == "switch":
            found = find(step["what"], [Element(o.title, "window", o.rect) for o in windows(self.own_pids())])
            there = next((o for o in windows(self.own_pids()) if found and o.title == found.name), None)
            if not there:
                return self.do({"do": "open", "what": step["what"]}, asked)
            if not focus(there.hwnd):
                return "Windows didn't let me switch, Daddy, so I stopped there."
            self.hwnd, self.box, self.seen, self.lost = there.hwnd, None, None, ""
            return ""

        if kind == "close":
            return self._close_named(step["what"], asked)

        w = self.target()
        if not w:
            return "There's no window open for me to use, Daddy."
        if self.lost:
            return f"{self.lost[:1].upper() + self.lost[1:]} didn't come to the front, Daddy, so I stopped there."
        if self.seen and self.seen != (w.hwnd, tuple(w.rect)) and (element or kind in ("click_at", "drag")):
            return "The window changed, so I need to look again."
        if self.hwnd and w.hwnd != self.hwnd and kind in ("type", "press"):
            # Another window came to the front since her last step: go back, or don't touch the keys
            w = next((o for o in windows(self.own_pids()) if o.hwnd == self.hwnd), None)
            if not w:
                return "That window is gone, Daddy, so I stopped."
        if kind == "window":
            if step["op"] == "clo":
                return self._close(w) if self._may_close(w, asked) else "Okay, I left it alone, Daddy."
            else:
                user32.ShowWindow(w.hwnd, {"min": 6, "max": 3, "res": 9}[step["op"]])
            return ""

        if kind == "click":
            if not step.get("what") and element is None:
                click(step.get("button", "left"), step.get("double", False))
                return ""
            focus(w.hwnd)
            element = element or find(step["what"], elements(w.hwnd))
            if not element:
                return f"I can't see \"{step['what']}\" in this window, Daddy."
            why = risk(step, element, w.label, asked)
            if why and not self.confirm(why):
                return "Okay, I didn't press it, Daddy."
            if closes_window(element.name, element.center, w.rect) and not self._may_close(w, asked):
                return "Okay, I left it open, Daddy."
            if not focus(w.hwnd):                       # something else came to the front meanwhile
                return "Another window is in the way, Daddy, so I didn't press it."
            same = [e for e in elements(w.hwnd) if (e.name, e.role) == (element.name, element.role)]
            if not same:
                return "The page changed, so I need to look again."
            x, y = element.center
            element = min(same, key=lambda e: abs(e.center[0] - x) + abs(e.center[1] - y))
            self.glide(*element.center)
            self.check()
            click(step.get("button", "left"), step.get("double", False))
            time.sleep(0.35)
            front = self.target()
            self.hwnd = front.hwnd if front and front.pid == w.pid else w.hwnd
            self.box = element if element.role == "text box" and self.hwnd == w.hwnd else None
            self._notice_closed(w)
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
            left, top, right, bottom = next((o.rect for o in windows(self.own_pids()) if o.hwnd == w.hwnd), w.rect)
            if (left, top, right, bottom) != tuple(w.rect) or not all(left <= x < right and top <= y < bottom for x, y in points):
                return "The window moved, so I need to look again."
            self.glide(*points[0])
            self.check()
            if kind == "drag":
                drag(points, self.check)
                time.sleep(0.6)             # let the program draw it before the next picture
            else:
                click("left", step.get("double", False))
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
            scroll(step["dir"], int(step.get("amount", 6)))
            return ""
        if kind in ("type", "press"):
            why = risk(step, None, w.label, asked)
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
                    user32.GetAsyncKeyState(0x1B)       # her own Esc is not a stop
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

                def still_here():
                    self.check()
                    if user32.GetForegroundWindow() != w.hwnd:
                        raise Stopped()
                type_text(step["text"], still_here)
            time.sleep(0.15)
            return ""
        return f"I don't know how to {kind}, Daddy."
