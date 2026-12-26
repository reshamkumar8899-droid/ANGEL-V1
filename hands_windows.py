"""Angel's hands on Windows: the windows, what is in them, and the mouse and keyboard.
Buttons and text boxes come from Windows accessibility, the same information screen readers use.
hands.py decides what she may do; hands_mac.py and hands_linux.py have the same functions."""
import ctypes
import re
import time
from ctypes import wintypes

from screen import Element, Window, secret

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

user32.IsWindow.argtypes = [wintypes.HWND]
SYSTEM = "Windows"


def trouble() -> str:
    """Windows needs no permission first: see hands_mac.py"""
    return ""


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


def exists(hwnd) -> bool:
    return bool(user32.IsWindow(hwnd))


def on_top(hwnd) -> bool:
    """Is it one of those windows that stay in front of all others?"""
    return bool(user32.GetWindowLongW(hwnd, -20) & 8)


def ask_to_close(hwnd):
    """The same as its X: the program may still ask to save something."""
    user32.PostMessageW(hwnd, 0x10, 0, 0)


def arrange(hwnd, how: str):
    """min, max, or res: back to its normal size"""
    user32.ShowWindow(hwnd, {"min": 6, "max": 3, "res": 9}[how])


def is_folder(w) -> bool:
    """Does it show files? The Run box belongs to the same program, but it starts things."""
    cls = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(w.hwnd, cls, 128)
    return w.shell == "desktop" or cls.value == "CabinetWClass"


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
        for up in (0, 2):                           # a key that nobody uses: Alt alone would open the menu there, and then the next letters choose in it
            user32.keybd_event(0xE8, 0, up, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        for _ in range(20):
            if user32.GetForegroundWindow() == hwnd:
                break
            time.sleep(0.02)
    return user32.GetForegroundWindow() == hwnd


# ── What's on screen ──────────────────────────────────────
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


def _state(e, role) -> str:
    try:
        if e.CachedIsPassword or secret(e.CachedName, role):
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


_asked = set()              # browser windows that know already that somebody reads them


def _page_program(hwnd) -> bool:
    """A browser, or a program made of web pages"""
    cls = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls, 128)
    return cls.value.startswith("Chrome_WidgetWin") or cls.value == "MozillaWindowClass"


def things(hwnd, limit=400, want=None) -> list:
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
    if hwnd not in _asked and _page_program(hwnd):
        _asked.add(hwnd)
        for _ in range(8):                  # the first question only wakes it up: what is in the page comes a moment later
            time.sleep(0.1)
            before, found = found.Length, root.FindAllBuildCache(_uia.TreeScope_Descendants, shown, cache)
            if found.Length == before and any(found.GetElement(i).CachedControlType == 50030 for i in range(before)):
                break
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
                           bool(e.CachedIsPassword) or secret(name, role), _state(e, role)))
        if len(out) >= limit:
            break
    return None if want else sorted(out, key=lambda e: (e.rect[1] // 12, e.rect[0]))


# ── Pressing without the mouse ────────────────────────────
# Windows can press most buttons for her, so the user keeps the mouse. In a list one press only selects,
# and a slider needs a real drag: those are not here.
_WAYS = {"button": ("Invoke", "Toggle", "ExpandCollapse"), "link": ("Invoke",), "menu item": ("Invoke", "ExpandCollapse"),
         "checkbox": ("Toggle",), "tab": ("SelectionItem",), "option": ("SelectionItem",), "dropdown": ("ExpandCollapse",)}
_PATTERNS = {"Invoke": 10000, "ExpandCollapse": 10005, "SelectionItem": 10010, "Toggle": 10015}


def _do(name, pattern):
    if name == "Invoke":
        pattern.Invoke()
    elif name == "Toggle":
        pattern.Toggle()
    elif name == "SelectionItem":
        pattern.Select()
    elif pattern.CurrentExpandCollapseState == 1:
        pattern.Collapse()
    else:
        pattern.Expand()


def quiet_way(hwnd, element) -> tuple:
    """How something can be pressed without the mouse: (name of the way, what to call), or ('', None)."""
    e = things(hwnd, want=element)
    if e and element.role == "text box":
        return ("", None) if element.state else ("SetFocus", e.SetFocus)        # text in it: a click decides where the typing goes
    for name in _WAYS.get(element.role, ()) if e else ():
        found = e.GetCurrentPattern(_PATTERNS[name])
        if found:
            pattern = found.QueryInterface(getattr(_uia, f"IUIAutomation{name}Pattern"))
            return name, lambda: _do(name, pattern)
    return "", None


def focused():
    """(is a password box, rectangle) of what the keyboard is typing into, or None."""
    try:
        e = _automation().GetFocusedElement()
        r, role = e.CurrentBoundingRectangle, _ROLES.get(e.CurrentControlType, "item")
        return bool(e.CurrentIsPassword) or secret(e.CurrentName, role), (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


_told = set()               # Firefox windows that got the keyboard once more


def keyboard_in(auto):
    """The element that has the keyboard. Firefox says nothing about a box that had it before anybody began to read the window,
    and a click into the same box doesn't help. When the window gets the keyboard once more, it does: that takes a moment, once for every window."""
    e, hwnd = auto.GetFocusedElement(), in_front()
    if hwnd and hwnd not in _told and e.CurrentControlType == 50030 and e.CurrentFrameworkId == "Gecko":
        _told.add(hwnd)
        for wait in (0.2, 0.5):                 # the first question only wakes it up: too early, and it misses this too
            time.sleep(wait)
            desktop = user32.FindWindowW("Progman", None)
            if in_front() != hwnd or not desktop or not focus(desktop):
                break
            time.sleep(0.1)                     # Firefox doesn't notice a shorter while
            focus(hwnd) or focus(hwnd)
            for _ in range(6):
                time.sleep(0.05)
                e = auto.GetFocusedElement()
                if e.CurrentControlType != 50030:
                    return e
    return e


def writing_in():
    """(name, role) of what has the keyboard, or ('', '')."""
    try:
        e = _automation().GetFocusedElement()
        return re.sub(r"\s+", " ", e.CurrentName or "").strip()[:90], _ROLES.get(e.CurrentControlType, "item")
    except Exception:
        return "", ""


def name_at(x, y):
    """(name, role, is a password box) of what is at a point on the screen, or None."""
    try:
        e = _automation().ElementFromPoint(_uia.tagPOINT(int(x), int(y)))
        name = re.sub(r"\s+", " ", e.CurrentName or "").strip()[:90]
        role = _ROLES.get(e.CurrentControlType, "item")
        return name, role, bool(e.CurrentIsPassword) or secret(name, role)
    except Exception:
        return None


# ── A picture of one window ───────────────────────────────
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


def snapshot(window):
    """(picture of only this window, where its corner is on the screen, points of the picture per point of the screen), or None"""
    from PIL import Image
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
    return shot, (r.left, r.top), 1.0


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


_EXTENDED = {33, 34, 35, 36, 37, 38, 39, 40, 45, 46, 91}


def key(code, up=False):
    _send(_key(code, up))


def ready_to_type(text):
    """Only Linux has to get ready: see hands_linux.py"""


def done_typing():
    pass


def letter(ch):
    """Type one character, whatever the keyboard looks like."""
    units = ch.encode("utf-16-le")
    for i in range(0, len(units), 2):
        code = int.from_bytes(units[i:i + 2], "little")
        _send(_key(char=code), _key(char=code, up=True))


def cursor():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def move_mouse(x, y):
    user32.SetCursorPos(int(x), int(y))


def mouse_button(down: bool, button="left", count=1):
    _send(_mouse({"left": (4, 2), "right": (16, 8)}[button][down]))


def wheel(direction: str):
    _send(_mouse(0x1000 if direction in ("left", "right") else 0x0800, 120 if direction in ("up", "right") else -120))


def escape_pressed() -> bool:
    """Was Esc pressed since the last time she looked?"""
    return bool(user32.GetAsyncKeyState(0x1B) & 0x8001)


forget_escape = escape_pressed
