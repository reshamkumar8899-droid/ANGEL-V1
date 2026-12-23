"""Angel's hands: she finds buttons and text boxes through Windows accessibility (the same
information screen readers use), and works the real mouse and keyboard.

Nothing here takes a picture of the screen or sends anything anywhere."""
import ctypes
import difflib
import re
import threading
import time
import unicodedata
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
user32.FindWindowW.argtypes, user32.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))    # work in real pixels


class Stopped(Exception):
    """The user said stop, pressed Esc or took the mouse back."""


class Moved(Stopped):
    """The user took the mouse, or went to another window: a longer job waits and goes on afterwards."""


class Changed(Stopped):
    """The user said something new about the job: look again, with the new words."""


class Playing(Stopped):
    """A game is in front: the mouse and the keys belong to the user."""


# ── Windows ───────────────────────────────────────────────
@dataclass
class Window:
    hwnd: int
    title: str
    pid: int
    rect: tuple        # left, top, right, bottom
    shell: str = ""         # "desktop" or "menu": a part of Windows itself, never closed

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


def windows(skip_pids=(), small=False) -> list:
    """Visible windows, front to back, without the desktop, the taskbar and Angel herself. With small: only the minimized ones."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or bool(user32.IsIconic(hwnd)) != small:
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
        if not small and (r.right - r.left < 60 or r.bottom - r.top < 40):
            return True
        found.append(Window(hwnd, title.value, pid.value, (r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(each, 0)
    return found


def shell_window(hwnd):
    """The desktop, the Start menu, quick settings and the like, or None when this is an ordinary window."""
    cls = ctypes.create_unicode_buffer(128)
    if not hwnd or not user32.IsWindowVisible(hwnd) or not user32.GetClassNameW(hwnd, cls, 128):
        return None
    if cls.value not in _SHELL and not re.search(r"ControlCenter|NotificationCenter", cls.value) or "TrayWnd" in cls.value:
        return None
    title, r = ctypes.create_unicode_buffer(100), wintypes.RECT()
    user32.GetWindowTextW(hwnd, title, 100)
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    desktop = cls.value in ("Progman", "WorkerW")
    return Window(hwnd, "Desktop" if desktop else title.value or "Windows menu", _pid(hwnd), (r.left, r.top, r.right, r.bottom), "desktop" if desktop else "menu")


def show_desktop() -> bool:
    """Minimize everything and go to the desktop. Unlike Win+D, doing it twice doesn't undo it."""
    user32.SendMessageTimeoutW(user32.FindWindowW("Shell_TrayWnd", None), 0x111, 419, 0, 2, 2000, None)
    time.sleep(0.5)
    desktop = user32.FindWindowW("Progman", None)
    return bool(desktop) and (focus(desktop) or bool(shell_window(user32.GetForegroundWindow())))


_MENUS = {"#32768", "Microsoft.UI.Content.PopupWindowSiteBridge", "Xaml_WindowedPopupClass"}


def open_menus(pid) -> list:
    """Menus that are open in a program. They are windows of their own."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        cls = ctypes.create_unicode_buffer(128)
        if user32.IsWindowVisible(hwnd) and user32.GetClassNameW(hwnd, cls, 128) and cls.value in _MENUS and _pid(hwnd) == pid:
            found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return found


def minimized(skip_pids=()) -> list:
    return windows(skip_pids, small=True)


def in_front():
    return user32.GetForegroundWindow()


def fills_screen(hwnd) -> bool:
    """Does this window cover its whole monitor, taskbar too?"""
    r, info = wintypes.RECT(), (wintypes.DWORD * 10)(40)            # MONITORINFO: size, monitor, work area, flags
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW(wintypes.HMONITOR(user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)), ctypes.byref(info))
    left, top, right, bottom = (ctypes.c_int32(n).value for n in info[1:5])
    return r.left <= left and r.top <= top and r.right >= right and r.bottom >= bottom


def _pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _window_at(x, y):
    user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    return user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(int(x), int(y))), 2)


def covered(hwnd, x, y, own=()) -> bool:
    """Would a click there land in another window, or next to the screen? Menus of the same program are fine, and so is Angel."""
    there = _window_at(x, y)
    return not there or there != hwnd and _pid(there) != _pid(hwnd) and _pid(there) not in own


def frozen(hwnd) -> bool:
    return bool(user32.IsHungAppWindow(wintypes.HWND(hwnd)))


def as_admin(pid) -> bool:
    """Does it run as administrator while Angel doesn't? Then Windows silently drops her clicks and keys."""
    if ctypes.windll.shell32.IsUserAnAdmin():
        return False
    advapi32 = ctypes.WinDLL("advapi32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    process, token = wintypes.HANDLE(kernel32.OpenProcess(0x1000, False, pid)), wintypes.HANDLE()
    if not process:
        return False
    try:
        if not advapi32.OpenProcessToken(process, 8, ctypes.byref(token)):
            return True
        raised, size = wintypes.DWORD(), wintypes.DWORD()
        advapi32.GetTokenInformation(token, 20, ctypes.byref(raised), 4, ctypes.byref(size))
        kernel32.CloseHandle(token)
        return bool(raised.value)
    finally:
        kernel32.CloseHandle(process)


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
    auto = comtypes.client.CreateObject(_uia.CUIAutomation8, interface=_uia.IUIAutomation2)
    auto.TransactionTimeout = 8000          # Windows waits 20 seconds for a stuck program
    return auto


# A password that is being shown looks like any other box to Windows, so its name counts too
_SECRET = re.compile(r"\b(?:password|passcode|passphrase|passwort|contraseña|mot de passe)\b|पासवर्ड|پاس ?ورڈ", re.I)


def _secret(name, kind) -> bool:
    return kind == 50004 and bool(_SECRET.search(name or ""))


def _state(e, role) -> str:
    try:
        if e.CachedIsPassword or _secret(e.CachedName, e.CachedControlType):
            return ""
        if role in ("text box", "dropdown"):
            return re.sub(r"\s+", " ", str(e.GetCachedPropertyValue(30045) or ""))[:60]
        if role == "checkbox":
            return {0: "off", 1: "on"}.get(e.GetCachedPropertyValueEx(30086, True), "")
        if role in ("tab", "option", "item") and e.GetCachedPropertyValueEx(30079, True) is True:
            return "selected"
    except Exception:
        pass
    return ""


def elements(hwnd, limit=400) -> list:
    """What is in a window. Empty when it closed or didn't answer."""
    try:
        return [] if frozen(hwnd) else _elements(hwnd)
    except Stopped:
        raise
    except Exception as e:
        print(f"[Angel] Reading the window: {type(e).__name__}")
        return []


def _elements(hwnd, limit=400, want=None) -> list:
    """Things that can be clicked or typed into in a window, top to bottom. want: only the real thing behind this one, or None."""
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
        if want:
            if (name[:90], role, (r.left, r.top, r.right, r.bottom)) == (want.name, want.role, want.rect):
                return e
            continue
        out.append(Element(name[:90], role, (r.left, r.top, r.right, r.bottom),
                           bool(e.CachedIsPassword) or _secret(name, e.CachedControlType), _state(e, role)))
        if len(out) >= limit:
            break
    return None if want else sorted(out, key=lambda e: (e.rect[1] // 12, e.rect[0]))


# ── Pressing without the mouse ────────────────────────────
# Windows can press most buttons for her, so the user keeps the mouse. In a list one press only selects,
# and a slider needs a real drag: those are not here.
_WAYS = {"button": ("Invoke", "Toggle", "ExpandCollapse"), "link": ("Invoke",), "menu item": ("Invoke", "ExpandCollapse"),
         "checkbox": ("Toggle",), "tab": ("SelectionItem",), "option": ("SelectionItem",), "dropdown": ("ExpandCollapse",)}
_PATTERNS = {"Invoke": 10000, "ExpandCollapse": 10005, "SelectionItem": 10010, "Toggle": 10015}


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
        try:
            e = _elements(self.hwnd, want=self.element)
            pattern = None
            if e and self.element.role == "text box":
                self.way = "" if self.element.state else "SetFocus"     # text in it: a click decides where the typing goes
            for name in _WAYS.get(self.element.role, ()) if e else ():
                found = e.GetCurrentPattern(_PATTERNS[name])
                if found:
                    pattern, self.way = found.QueryInterface(getattr(_uia, f"IUIAutomation{name}Pattern")), name
                    break
        except Exception as problem:
            self.way = ""
            print(f"[Angel] Pressing quietly: {type(problem).__name__}")
        finally:
            self._found.set()
        if not self.way or not self._go.wait(60) or not self.wanted:
            return
        try:
            if self.way == "SetFocus":
                e.SetFocus()
            elif self.way == "Invoke":
                pattern.Invoke()
            elif self.way == "Toggle":
                pattern.Toggle()
            elif self.way == "SelectionItem":
                pattern.Select()
            elif pattern.CurrentExpandCollapseState == 1:
                pattern.Collapse()
            else:
                pattern.Expand()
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


def focused():
    """(is a password box, rectangle) of what the keyboard is typing into, or None."""
    try:
        e = _automation().GetFocusedElement()
        r = e.CurrentBoundingRectangle
        return bool(e.CurrentIsPassword) or _secret(e.CurrentName, e.CurrentControlType), (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def writing_in():
    """(name, role) of what has the keyboard, or ('', '')."""
    try:
        e = _automation().GetFocusedElement()
        return re.sub(r"\s+", " ", e.CurrentName or "").strip()[:90], _ROLES.get(e.CurrentControlType, "item")
    except Exception:
        return "", ""


# Enter in these only looks something up or finishes a name. Anywhere else it can send a message, so she asks.
_HARMLESS_ENTER = re.compile(r"\b(?:search|find|filter|look ?up|address(?: and search)? bar|where to|go to)\b|खोज|تلاش", re.I)


def enter_is_harmless(w, box) -> bool:
    name, role = writing_in()
    if role != "text box" or w.shell == "menu" or w.terminal or w.program in _PRECIOUS:     # the Start menu, Run and VS Code can start things there
        return False
    if w.program == "explorer":                         # so can the address bar of File Explorer; a new name for a file can't
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(w.hwnd, cls, 128)
        return (w.shell == "desktop" or cls.value == "CabinetWClass") and not re.search(r"address|^$", name, re.I)
    return bool(_HARMLESS_ENTER.search(name or (box.name if box else "")))


def name_at(x, y):
    """(name, role, is a password box) of what is at a point on the screen, or None."""
    try:
        e = _automation().ElementFromPoint(_uia.tagPOINT(int(x), int(y)))
        name = re.sub(r"\s+", " ", e.CurrentName or "").strip()[:90]
        return name, _ROLES.get(e.CurrentControlType, "item"), bool(e.CurrentIsPassword) or _secret(name, e.CurrentControlType)
    except Exception:
        return None


# ── A picture of one window ───────────────────────────────
_PRIVATE = re.compile(r"password|1password|bitwarden|keepass|lastpass|authenticator|incognito|inprivate|private browsing", re.I)


def private(window) -> bool:
    """A password manager or a private browser window: what is in it stays on this computer."""
    return bool(window and _PRIVATE.search(window.title))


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
    if not window or private(window) or frozen(window.hwnd):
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
                    raise Moved()
                at = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
                user32.SetCursorPos(*at)
                time.sleep(0.008)
        time.sleep(0.06)
    finally:
        _send(_mouse(4))


def scroll(direction: str, amount: int, check=lambda: None):
    sideways = direction in ("left", "right")
    step = 120 if direction in ("up", "right") else -120
    for _ in range(amount):
        check()
        _send(_mouse(0x1000 if sideways else 0x0800, step))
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
        return [{"do": "press", "keys": "ctrl+f"}, {"do": "type", "text": m.group(1).strip("\"'")}]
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
    if verb == "open" and re.fullmatch(r"ms-settings:[a-z-]*", text.lower()):       # one page of the Settings app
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
    """ctrl+w, ctrl+f4, alt+f4, ctrl+shift+w, ctrl+q: they close a page or a window"""
    return frozenset(codes) in {frozenset(k) for k in ((17, 87), (17, 115), (18, 115), (17, 16, 87), (17, 81), (17, 16, 81))}


def risky(text: str, role="button") -> bool:
    # "send_button" and "check-out" too, and Hindi and Urdu letters that can be written in two ways
    pressed = role in ("button", "link", "menu item") or role != "text box" and len(text) < 25
    text += "\n" + re.sub(r"[_-]+", " ", unicodedata.normalize("NFC", text)).replace("\u093c", "").replace("ي", "ی").replace("ك", "ک")
    return bool(_RISKY.search(text) or _RISKY_MORE.search(text) or pressed and _RISKY_TOO.search(text))


_RISKY_KEYS = {(18, 115), (17, 46), (16, 46), (46,), (91, 82), (91, 88), (17, 13), (91, 76)}
_TERMINAL = re.compile(r"powershell|command prompt|terminal|cmd\.exe|registry editor|^run$|administrator:", re.I)


def risk(step: dict, target=None, window_title="", asked="") -> str:
    """Why a step needs the user's yes first, or ''. `asked` is what the user said, or '' when the AI chose
    the step: text on a web page could trick the AI, so there the user always decides."""
    if step["do"] == "click" and target and target.role != "text box":     # a box called "Send a message" is only a place to type
        named = re.search(rf"(?<!\S){re.escape(_plain(target.name))}(?!\S)", _plain(asked))
        if risky(target.name, target.role) and not named:
            return f"press \"{target.name}\""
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
    if step["do"] == "drag" and re.search(r"file explorer|recycle bin|outlook|gmail", window_title, re.I):
        return f"drag something in \"{window_title[:50]}\""
    if step["do"] == "press":
        codes = tuple(parse_keys(step["keys"]) or ())
        if _TERMINAL.search(window_title) and set(codes) in ({17, 67}, {17, 86}, {17, 68}, {17, 90}):
            return f"press {step['keys']} in \"{window_title[:50]}\""       # ctrl+c stops what runs there, ctrl+v can run commands
        if codes in _RISKY_KEYS and not asked:
            return f"press {step['keys']}"
        if codes == (17, 68) and not asked and re.search(r"file explorer|recycle bin", window_title, re.I):
            return f"press {step['keys']} in \"{window_title[:50]}\""        # deletes the file
        if codes in ((13,), (18, 13)) and not asked:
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
        user32.GetAsyncKeyState(0x1B)    # forget an Esc from before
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
            return f"\"{w.title[:50]}\" runs as administrator, Daddy, and Windows doesn't let me use it."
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
        return any(o.hwnd == hwnd for o in windows()) or bool(user32.IsWindow(hwnd) and shell_window(hwnd))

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
            user32.ShowWindow(w.hwnd, 9)
            time.sleep(0.3)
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
        found, front = windows(self.own_pids()), user32.GetForegroundWindow()
        if self.wide and not any(w.hwnd == front for w in found):
            part = shell_window(front)
            if part and (part.shell == "menu" or self.desktop or not found):
                return part
        return next((w for w in found if w.hwnd == front), None) or next(
            (w for w in found if not user32.GetWindowLongW(w.hwnd, -20) & 8), found[0] if found else None)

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
        return sorted({o.program for o in windows(self.own_pids()) + minimized(self.own_pids()) if o.program and not (w and o.pid == w.pid) and not private(o)})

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
            other = 0
            for _ in range(80):                     # wait for its window
                self.check()
                time.sleep(0.1)
                now = self.target()
                if early is not None and now and called_so(step["what"], [now]):       # it is there already
                    self.hwnd = now.hwnd
                    return ""
                if now and (now.hwnd not in before or (front and now.hwnd != front.hwnd)):
                    other += 1                      # another name: it may be a message that popped up, so wait a little longer
                    if other < 20 and not called_so(step["what"], [now]):
                        continue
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
        if kind == "switch" and re.fullmatch(r"(?:the |my |windows )?desktop", step["what"].strip(), re.I):
            if not show_desktop():
                return "Windows didn't let me go to the desktop, Daddy."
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
                user32.ShowWindow(there.hwnd, 9)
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
        if w.shell and (kind == "window" or kind == "press" and closing_keys(parse_keys(step["keys"]) or ())):
            return "That's a part of Windows itself, Daddy. I don't close it."       # there Alt+F4 means shut down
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
            element = element or find(step["what"], self._things(w))
            if not element:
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
            if kind == "press" and parse_keys(step["keys"]) == [32] and not asked:       # Space presses the button the keyboard is on
                now = focused()
                there = now and name_at((now[1][0] + now[1][2]) // 2, (now[1][1] + now[1][3]) // 2)
                why = risk({"do": "click"}, Element(there[0], there[1], now[1]), w.label) if there else ""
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

                if step.get("clear"):
                    if not self.box or not now:
                        return "I couldn't get into that box, Daddy."
                    if len(self.box.state) > 50 and not self.confirm(f"replace everything in {self.box.name or 'that box'}"):     # maybe a whole letter
                        return "Okay, I left the text alone, Daddy."
                    if not focus(w.hwnd) or focused() != now:
                        return "Another window is in the way, Daddy, so I didn't press any keys."
                    press(parse_keys("ctrl+a"))         # what is typed next takes its place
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
