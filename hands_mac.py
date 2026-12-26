"""Angel's hands on a Mac: the windows, what is in them, and the mouse and keyboard.
Buttons and text boxes come from the Mac's accessibility, the same information VoiceOver reads out.
hands.py decides what she may do; hands_windows.py and hands_linux.py have the same functions.

The Mac asks the user first: System Settings > Privacy & Security > Accessibility, and Screen Recording for pictures.
Everything is counted in points, as the Mac does itself: on a sharp screen a point is two pixels wide."""
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

import ApplicationServices as ax
import objc
import Quartz

from screen import Element, Window, program_name, secret

SYSTEM = "Your Mac"
_everything = ax.AXUIElementCreateSystemWide()
ax.AXUIElementSetMessagingTimeout(_everything, 1.5)         # for all programs: the Mac itself waits 6 seconds for a stuck one
_window_number = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework/HIServices")._AXUIElementGetWindow
_window_number.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
_own = set()                    # Angel's own programs. Her window lies over all others, but clicks go through it


def _on_the_list() -> str:
    """How the Mac calls her in its list of permissions: Angel, or the terminal she was started from"""
    from AppKit import NSWorkspace
    started = os.environ.get("__CFBundleIdentifier", "")
    place = started and NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(started)
    return os.path.basename(place.path()).removesuffix(".app") if place else "Angel"


def trouble() -> str:
    """Why she can't use the mouse yet, in words for the user, or ''."""
    if ax.AXIsProcessTrusted():
        return ""
    ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True})
    return (f"Your Mac wants you to allow it first, Daddy. Open System Settings, Privacy and Security, Accessibility, and switch on {_on_the_list()}. "
            "Then ask me again.")


# ── Asking programs ───────────────────────────────────────
def _get(e, name):
    if e is None:
        return None
    error, value = ax.AXUIElementCopyAttributeValue(e, name, None)
    return value if not error else None


def _set(e, name, value) -> bool:
    return e is not None and ax.AXUIElementSetAttributeValue(e, name, value) == 0


def _many(e, names) -> dict:
    """Many answers with one question: that is much faster."""
    error, values = ax.AXUIElementCopyMultipleAttributeValues(e, names, 0, None)
    if error or not values:
        return {}
    return {n: v for n, v in zip(names, values) if v is not None and not (isinstance(v, ax.AXValueRef) and ax.AXValueGetType(v) == ax.kAXValueAXErrorType)}


def _rect(got: dict):
    at, size = got.get("AXPosition"), got.get("AXSize")
    if at is None or size is None:
        return None
    (_, p), (_, s) = ax.AXValueGetValue(at, ax.kAXValueCGPointType, None), ax.AXValueGetValue(size, ax.kAXValueCGSizeType, None)
    try:
        return round(p.x), round(p.y), round(p.x + s.width), round(p.y + s.height)
    except (AttributeError, ValueError, OverflowError):     # a web page can be endlessly wide
        return None


def _program(pid):
    return ax.AXUIElementCreateApplication(pid)


def _number(e) -> int:
    """The number the screen has for a window."""
    n = ctypes.c_uint32()
    return n.value if e is not None and not _window_number(objc.pyobjc_id(e), ctypes.byref(n)) else 0


# ── Windows ───────────────────────────────────────────────
def _listed(every=False) -> list:
    """What is on the screen, front to back: (number, pid, program, layer, rect, name). Ordinary windows are in layer 0."""
    which = Quartz.kCGWindowListOptionAll if every else Quartz.kCGWindowListOptionOnScreenOnly
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(which, Quartz.kCGNullWindowID) or ():
        if w.get("kCGWindowAlpha", 1) == 0:
            continue
        b = w["kCGWindowBounds"]
        x, y = int(b["X"]), int(b["Y"])
        out.append((int(w["kCGWindowNumber"]), int(w.get("kCGWindowOwnerPID", 0)), str(w.get("kCGWindowOwnerName", "")), int(w.get("kCGWindowLayer", 0)),
                    (x, y, x + int(b["Width"]), y + int(b["Height"])), str(w.get("kCGWindowName") or "")))
    return out


_seen = {}      # pid -> (when, its windows): asked again and again while she waits for something to open


def _own_windows(pid) -> dict:
    """The windows a program says it has: {number: (element, title, is it minimized)}"""
    when, have = _seen.get(pid, (0, {}))
    if time.time() - when < 0.4:
        return have
    have = {}
    for e in _get(_program(pid), "AXWindows") or ():
        got = _many(e, ["AXTitle", "AXMinimized", "AXRole"])
        n = _number(e)
        if n and got.get("AXRole") == "AXWindow":
            have[n] = e, str(got.get("AXTitle") or ""), bool(got.get("AXMinimized"))
    _seen[pid] = time.time(), have
    return have


def _title(title: str, program: str) -> str:
    """'Downloads - Finder': with the name of the program at the end, like on Windows"""
    title = re.sub(r"(?: [-–—] )?(Google Chrome|Microsoft Edge|Brave)(?: [-–—] .*)?$", "", re.sub(r"\s+", " ", title)).strip()
    return f"{title} - {program}" if title and title.lower() != program.lower() else program


def _is_program(pid) -> bool:
    """Something with a place in the Dock, not a helper that runs in the background"""
    from AppKit import NSRunningApplication
    program = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return bool(program) and program.activationPolicy() == 0


_PEOPLE_SAY = {"CoreServicesUIAgent": "Message from your Mac", "UserNotificationCenter": "Message from your Mac", "SecurityAgent": "Password for your Mac"}


def windows(skip_pids=(), small=False) -> list:
    """Visible windows, front to back, without the desktop, the Dock and Angel herself. With small: only the minimized ones."""
    _own.update(skip_pids)
    found = []
    if small:
        names = {pid: name for _, pid, name, layer, *_ in _listed(every=True) if layer == 0 and pid not in skip_pids}
        for pid, name in names.items():
            if _is_program(pid):
                hidden = bool(_get(_program(pid), "AXHidden"))
                found += [Window(n, _title(title, name), pid, (0, 0, 0, 0), app=name) for n, (_, title, little) in _own_windows(pid).items() if little or hidden]
        return found
    for n, pid, name, layer, rect, seen in _listed():
        if not 0 <= layer <= 8 or pid in skip_pids or rect[2] - rect[0] < 60 or rect[3] - rect[1] < 40:       # up to 8: questions that stay in front
            continue
        have = _own_windows(pid)
        if n not in have and (have or layer or not seen):   # a shadow, a tooltip or another helper
            continue
        found.append(Window(n, _title(have[n][1] if n in have else seen, _PEOPLE_SAY.get(name, name)), pid, rect, app=name))
    return found


def _owner(hwnd):
    """(pid, element of the window), or (0, None)"""
    for n, pid, *_ in _listed(every=True):
        if n == hwnd:
            have = _own_windows(pid)
            if hwnd not in have:
                _seen.pop(pid, None)                        # a new one
                have = _own_windows(pid)
            return pid, have[hwnd][0] if hwnd in have else None
    return 0, None


_DESKTOP, _MENU_BAR = -2147483603, 24       # the layers of the icons on the desktop, and of the bar at the top
_PARTS = {"spotlight", "control center", "control centre", "notification center", "notification centre", "launchpad", "siri"}


def _front_pid() -> int:
    e = _get(_everything, "AXFocusedApplication")
    if e is not None:
        error, pid = ax.AXUIElementGetPid(e, None)
        if not error:
            return pid
    for pid in dict.fromkeys(p for _, p, _, layer, *_ in _listed() if layer == 0):      # some programs don't tell the Mac
        if _get(_program(pid), "AXFrontmost"):
            return pid
    return 0


def in_front():
    """The number of the window that has the keyboard, or 0."""
    listed = _listed()
    for n, _, name, layer, (left, top, right, bottom), _ in listed:
        if layer > 0 and (name.lower() in _PARTS and right - left > 200 and bottom - top > 45 or layer <= 8 and name in _PEOPLE_SAY):
            return n                                        # Spotlight is open, or the Mac itself asks something
    pid = _front_pid()
    if not pid:
        return 0
    program = _program(pid)
    for which in ("AXFocusedWindow", "AXMainWindow"):
        e = _get(program, which)
        if e is not None and _get(e, "AXRole") == "AXSheet":    # "Do you want to save?" hangs on its window and belongs to it
            e = _get(e, "AXParent")
        n = _number(e)
        if n:
            return n
    return next((n for n, p, _, layer, *_ in listed if p == pid and layer in (0, _DESKTOP)), 0)


def shell_window(hwnd):
    """The desktop, Spotlight, the Control Center and the like, or None when this is an ordinary window."""
    for n, pid, name, layer, rect, _ in _listed() if hwnd else ():
        if n == hwnd and layer == _DESKTOP:
            return Window(n, "Desktop", pid, rect, "desktop", name)
        if n == hwnd and layer > 0 and name.lower() in _PARTS:
            return Window(n, name, pid, rect, "menu", name)
    return None


def show_desktop() -> bool:
    """Hide all programs and go to the desktop. A click on them in the Dock brings them back."""
    from AppKit import NSRunningApplication
    finder = 0
    for pid, name in {pid: name for _, pid, name, layer, *_ in _listed() if layer in (0, _DESKTOP) and pid not in _own}.items():
        if name == "Finder":
            finder = pid
            for e, _, _ in _own_windows(pid).values():
                _set(e, "AXMinimized", True)
        elif _is_program(pid):
            _set(_program(pid), "AXHidden", True)
    if not finder:
        return False
    _seen.clear()
    _set(_program(finder), "AXFrontmost", True)
    NSRunningApplication.runningApplicationWithProcessIdentifier_(finder).activateWithOptions_(2)
    for _ in range(30):
        time.sleep(0.05)
        if shell_window(in_front()):
            return True
    return False


def open_menus(pid) -> list:
    """Menus that are open in a program. They are windows of their own."""
    return [n for n, p, _, layer, rect, _ in _listed() if p == pid and layer == 101 and rect[3] - rect[1] > 20]


def fills_screen(hwnd) -> bool:
    """Does this window cover its whole monitor, menu bar too?"""
    r = next((rect for n, *_, rect, _ in _listed() if n == hwnd), None)
    screens = [Quartz.CGDisplayBounds(i) for i in Quartz.CGGetActiveDisplayList(8, None, None)[1] or ()]
    return bool(r) and any(r[0] <= s.origin.x and r[1] <= s.origin.y and r[2] >= s.origin.x + s.size.width and r[3] >= s.origin.y + s.size.height for s in screens)


def _at(x, y, own=()):
    """The window under a point: (number, pid), or (0, 0). Angel's own and the invisible ones don't count."""
    for n, pid, name, layer, (left, top, right, bottom), _ in _listed():
        if left <= x < right and top <= y < bottom and pid not in own and pid not in _own and layer < 1000 and not (
                layer > 0 and name.lower() in _PARTS | {"window server", "dock"} and bottom - top > 200 and right - left > 1000):
            return n, pid
    return 0, 0


def covered(hwnd, x, y, own=()) -> bool:
    """Would a click there land in another window, or next to the screen? Menus of the same program are fine, and so is Angel."""
    n, pid = _at(x, y, own)
    mine = next((p for m, p, *_ in _listed(every=True) if m == hwnd), 0)
    if any(m == n and layer == _MENU_BAR for m, _, _, layer, *_ in _listed()):      # it belongs to the program in front
        return mine != _front_pid()
    return not n or n != hwnd and pid != mine


def exists(hwnd) -> bool:
    return any(n == hwnd for n, *_ in _listed(every=True))


def on_top(hwnd) -> bool:
    """Is it one of those windows that stay in front of all others?"""
    return any(n == hwnd and layer > 0 for n, _, _, layer, *_ in _listed())


def ask_to_close(hwnd):
    """The same as its red button: the program may still ask to save something."""
    button = _get(_owner(hwnd)[1], "AXCloseButton")
    if button is not None:
        threading.Thread(target=ax.AXUIElementPerformAction, args=(button, "AXPress"), daemon=True).start()      # some programs answer only after their question
    _seen.clear()


def arrange(hwnd, how: str):
    """min, max, or res: back to its normal size"""
    pid, e = _owner(hwnd)
    if how == "min":
        _set(e, "AXMinimized", True)
    elif how == "res":
        _set(_program(pid), "AXHidden", False)
        _set(e, "AXMinimized", False)
    elif e is not None:
        from AppKit import NSScreen
        left, top, right, bottom = _rect(_many(e, ["AXPosition", "AXSize"])) or (0, 0, 0, 0)
        screens = NSScreen.screens()
        high = screens[0].frame().size.height               # AppKit counts from the bottom of the first screen
        free = [(s.visibleFrame().origin.x, high - s.visibleFrame().origin.y - s.visibleFrame().size.height, s.visibleFrame().size.width, s.visibleFrame().size.height) for s in screens]
        x, y, wide, tall = next((f for f in free if f[0] <= (left + right) / 2 < f[0] + f[2]), free[0])
        for _ in range(2):                                  # it can only grow where there is room
            _set(e, "AXPosition", ax.AXValueCreate(ax.kAXValueCGPointType, Quartz.CGPoint(x, y)))
            _set(e, "AXSize", ax.AXValueCreate(ax.kAXValueCGSizeType, Quartz.CGSize(wide, tall)))
    _seen.clear()


def is_folder(w) -> bool:
    return w.program == "finder" and (w.shell == "desktop" or _get(_owner(w.hwnd)[1], "AXSubrole") == "AXStandardWindow")      # not one of its questions


def frozen(hwnd) -> bool:
    pid, _ = _owner(hwnd)
    return bool(pid) and ax.AXUIElementCopyAttributeValue(_program(pid), "AXRole", None)[0] == ax.kAXErrorCannotComplete


def as_admin(pid) -> bool:
    return False


def focus(hwnd) -> bool:
    if in_front() == hwnd:
        return True
    pid, e = _owner(hwnd)
    if e is not None:
        _set(e, "AXMain", True)
        ax.AXUIElementPerformAction(e, "AXRaise")
    if not pid or not _set(_program(pid), "AXFrontmost", True) and e is None:
        return False
    for _ in range(25):
        if in_front() == hwnd:
            return True
        time.sleep(0.03)
    return False


# ── What's on screen ──────────────────────────────────────
_ROLES = {"AXButton": "button", "AXCheckBox": "checkbox", "AXPopUpButton": "dropdown", "AXMenuButton": "button", "AXTextField": "text box", "AXTextArea": "text box",
          "AXComboBox": "text box", "AXLink": "link", "AXMenuItem": "menu item", "AXMenuBarItem": "menu item", "AXRadioButton": "option", "AXSlider": "slider",
          "AXDisclosureTriangle": "button", "AXRow": "item", "AXWebArea": "document", "AXColorWell": "button", "AXDockItem": "item"}
_KINDS = {"AXTabButton": "tab", "AXSortButton": "header", "AXSwitch": "checkbox", "AXToggle": "checkbox"}
_NAMED = {"AXCloseButton": "Close", "AXMinimizeButton": "Minimize", "AXZoomButton": "Zoom", "AXFullScreenButton": "Full screen"}
_ASKED = ["AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXPosition", "AXSize", "AXEnabled", "AXSelected", "AXPlaceholderValue", "AXHelp", "AXChildren",
          "AXVisibleRows", "AXVisibleChildren", "AXFilename"]


def _words(value) -> str:
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


def _text_in(children, deep=3) -> str:
    """The words inside something that has no name itself, such as a line of a list."""
    for e in list(children or ())[:8]:
        got = _many(e, ["AXRole", "AXValue", "AXTitle", "AXDescription", "AXChildren"])
        said = _words(got.get("AXValue")) if got.get("AXRole") in ("AXStaticText", "AXTextField") else _words(got.get("AXTitle")) or _words(got.get("AXDescription"))
        said = said or (_text_in(got.get("AXChildren"), deep - 1) if deep else "")
        if said:
            return said
    return ""


def _what(e, got: dict) -> tuple:
    """(name, role, is a password box) of one thing"""
    role, kind = got.get("AXRole"), got.get("AXSubrole")
    what = _KINDS.get(kind) or _ROLES.get(role) or ("item" if role == "AXImage" and got.get("AXFilename") else "")       # a file in the Finder
    name = _NAMED.get(kind) or _words(got.get("AXTitle")) or _words(got.get("AXDescription"))
    if not name and what:
        name = _words(got.get("AXPlaceholderValue")) or _words(got.get("AXHelp"))
        if what == "text box":
            label = _get(e, "AXTitleUIElement")
            name = (_words(_get(label, "AXValue")) or _words(_get(label, "AXTitle")) if label is not None else "") or name
        name = name or ("Search" if kind == "AXSearchField" else "") or (_text_in(got.get("AXChildren")) if what in ("item", "button", "link", "tab", "option") else "")
    name = re.sub(r" [-–—] Memory usage [-–—] .*$", "", name)[:90]       # Chrome adds that to its tabs
    return name, what, kind == "AXSecureTextField" or secret(name, what)


def _state(got: dict, role: str) -> str:
    value = got.get("AXValue")
    if role in ("text box", "dropdown"):
        return _words(value)[:60]
    if role == "checkbox":
        return {0: "off", 1: "on"}.get(value, "") if isinstance(value, (int, float)) else ""
    if role in ("tab", "option", "item") and (got.get("AXSelected") is True or role != "item" and value is not True and value == 1 or role != "item" and value is True):
        return "selected"
    return ""


def _start(hwnd):
    """(where to look for the things in a window, its place on the screen)"""
    listed = next((w for w in _listed() if w[0] == hwnd), None)
    if not listed:
        return [], None
    n, pid, _, layer, rect, _ = listed
    program = _program(pid)
    if layer == _DESKTOP:
        return [e for e in _get(program, "AXChildren") or () if _get(e, "AXRole") == "AXScrollArea"], rect
    if layer == 101:                                        # an open menu: ask what is at a place inside it
        for down in (8, 20, 34, 60):
            error, e = ax.AXUIElementCopyElementAtPosition(program, (rect[0] + rect[2]) / 2, rect[1] + down, None)
            for _ in range(3):
                if error or e is None:
                    break
                if _get(e, "AXRole") == "AXMenu":
                    return [e], rect
                e = _get(e, "AXParent")
        return [], rect
    e = _own_windows(pid).get(n, (None,))[0]
    if e is None and layer:                                 # Spotlight and the Control Center
        return list(_get(program, "AXWindows") or _get(program, "AXChildren") or ()), rect
    return [e] if e is not None else [], rect


_pages = {}             # windows of browsers and the like -> is what is in their page known yet?


def things(hwnd, limit=400, want=None):
    """Things that can be clicked or typed into in a window, top to bottom. want: only the real thing behind this one, or None."""
    found, page = _things(hwnd, limit, want)
    if want or _pages.get(hwnd) or not _shows_pages(_owner(hwnd)[0]):
        return found
    until = time.time() + 2.5                               # a browser only starts to tell what is in a page when somebody asks
    while not page and time.time() < until:
        time.sleep(0.2)
        found, page = _things(hwnd, limit)
    if page:                                                # it comes in pieces: wait until there is no more
        for _ in range(4):
            time.sleep(0.15)
            before, (found, page) = len(found), _things(hwnd, limit)
            if len(found) == before:
                break
    if len(_pages) > 200:
        _pages.clear()
    _pages[hwnd] = True
    return found


def _shows_pages(pid) -> bool:
    """Safari, Chrome, Edge and the programs that are made with them (Discord, VS Code, WhatsApp)"""
    from AppKit import NSRunningApplication
    program = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if not program or not program.bundleURL():
        return False
    parts = os.path.join(program.bundleURL().path(), "Contents", "Frameworks")
    if os.path.isdir(os.path.join(parts, "Electron Framework.framework")):
        _set(_program(pid), "AXManualAccessibility", True)  # they want to be asked
        return True
    return program_name(program.localizedName() or "") in ("chrome", "msedge", "brave", "chromium", "vivaldi", "arc", "opera", "safari")


def _things(hwnd, limit=400, want=None) -> tuple:
    """(the things in a window, does it have a page with something in it)"""
    tops, area = _start(hwnd)
    if area is None:
        return None if want else [], False
    left, top, right, bottom = area
    out, waiting, asked, until, page = [], tops[::-1], 0, time.time() + 4, False
    bar = None if want and want.role != "menu item" else _get(_program(_owner(hwnd)[0]), "AXMenuBar") if tops and _is_window(tops[0]) else None
    if bar is not None:
        waiting = list(_get(bar, "AXChildren") or ())[:0:-1] + waiting
    while waiting and asked < 4000 and time.time() < until:
        e = waiting.pop()
        got = _many(e, _ASKED)
        asked += 1
        role, r = got.get("AXRole"), _rect(got)
        if not role:
            continue
        in_bar = role == "AXMenuBarItem"
        page = page or role == "AXWebArea" and len(got.get("AXChildren") or ()) > 0
        if r and not in_bar and r[2] - r[0] > 0 and r[3] - r[1] > 0 and (r[2] <= left or r[0] >= right or r[3] <= top or r[1] >= bottom):
            continue                                        # scrolled away: so is everything in it
        name, what, hidden = _what(e, got)
        if what and r and r[2] - r[0] >= 4 and r[3] - r[1] >= 4 and got.get("AXEnabled") is not False and (name or what == "text box"):
            r = r if in_bar else (max(r[0], left), max(r[1], top), min(r[2], right), min(r[3], bottom))
            if want:
                if (name, what, r) == (want.name, want.role, tuple(want.rect)):
                    return e, page
            else:
                out.append(Element(name, what, r, hidden, "" if hidden else _state(got, what)))
                if len(out) >= limit:
                    break
        if not in_bar and role not in ("AXMenuItem", "AXButton", "AXStaticText", "AXScrollBar", "AXTextField", "AXPopUpButton"):
            inside = got.get("AXVisibleRows") if role in ("AXTable", "AXOutline") and got.get("AXVisibleRows") else got.get("AXVisibleChildren") if role in ("AXList", "AXCollection") and got.get("AXVisibleChildren") else got.get("AXChildren")
            waiting += list(inside or ())[::-1]
    return None if want else sorted(out, key=lambda e: (e.rect[1] // 12, e.rect[0])), page


def _is_window(e) -> bool:
    return _get(e, "AXRole") == "AXWindow"


def quiet_way(hwnd, element) -> tuple:
    """How something can be pressed without the mouse: (name of the way, what to call), or ('', None)."""
    if element.role not in ("button", "link", "menu item", "checkbox", "tab", "option", "dropdown", "text box"):
        return "", None
    e = things(hwnd, want=element)
    if e is None:
        return "", None
    if element.role == "text box":                          # text in it: a click decides where the typing goes
        can = not element.state and ax.AXUIElementIsAttributeSettable(e, "AXFocused", None)[1]
        return ("AXFocused", lambda: _set(e, "AXFocused", True)) if can else ("", None)
    if "AXPress" not in (ax.AXUIElementCopyActionNames(e, None)[1] or ()):
        return "", None

    def press():
        error = ax.AXUIElementPerformAction(e, "AXPress")
        if error and error != ax.kAXErrorCannotComplete:    # that one means: it opened something, and answers later
            raise OSError(error)
    return "AXPress", press


def _focused():
    e = _get(_everything, "AXFocusedUIElement")
    if e is None:
        pid = _front_pid()
        e = _get(_program(pid), "AXFocusedUIElement") if pid else None
    return e


def focused():
    """(is a password box, rectangle) of what the keyboard is typing into, or None."""
    e = _focused()
    if e is None:
        return None
    got = _many(e, _ASKED)
    r = _rect(got)
    return (_what(e, got)[2], r) if r else None


def writing_in():
    """(name, role) of what has the keyboard, or ('', '')."""
    e = _focused()
    if e is None:
        return "", ""
    name, role, _ = _what(e, _many(e, _ASKED))
    return name, role or "item"


def name_at(x, y):
    """(name, role, is a password box) of what is at a point on the screen, or None."""
    n, pid = _at(x, y)
    if not n:
        return None
    error, e = ax.AXUIElementCopyElementAtPosition(_program(pid), x, y, None)
    first = None
    for _ in range(6):
        if error or e is None:
            break
        name, role, hidden = _what(e, _many(e, _ASKED))
        first = first or (name, role or "item", hidden)
        if role and role != "document":
            return name, role, hidden
        e = _get(e, "AXParent")
    return first


# ── A picture of one window ───────────────────────────────
def may_look() -> bool:
    return bool(Quartz.CGPreflightScreenCaptureAccess())


def snapshot(window):
    """(picture of only this window, where its corner is on the screen, points of the picture per point of the screen), or None"""
    if not may_look():
        Quartz.CGRequestScreenCaptureAccess()               # the Mac asks the user, once
        return None
    from PIL import Image
    file, path = tempfile.mkstemp(".png", "angel")
    os.close(file)
    try:
        subprocess.run(["screencapture", "-x", "-o", f"-l{int(window.hwnd)}", path], capture_output=True, timeout=10)
        if not os.path.getsize(path):
            return None
        with Image.open(path) as shot:
            shot = shot.convert("RGB")
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        os.remove(path)
    return shot, window.rect[:2], shot.width / max(1, window.rect[2] - window.rect[0])


# ── Mouse and keyboard ────────────────────────────────────
# hands.py names keys by their Windows numbers. 17 is the key for shortcuts, which is Command here; 162 is the real Control.
_KEYS = {13: 36, 27: 53, 9: 48, 32: 49, 8: 51, 46: 117, 45: 114, 36: 115, 35: 119, 33: 116, 34: 121, 37: 123, 38: 126, 39: 124, 40: 125, 17: 55, 91: 55, 162: 59, 16: 56, 18: 58,
         112: 122, 113: 120, 114: 99, 115: 118, 116: 96, 117: 97, 118: 98, 119: 100, 120: 101, 121: 109, 122: 103, 123: 111}
_ON_A_US_KEYBOARD = dict(zip("asdfhgzxcvbqweryt123465=97-80]ou[ip", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35)),
                          **dict(zip("lj'k;\\,/nm.`", (37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 50))))
_SIGNS = {187: "=", 189: "-", 188: ",", 190: ".", 191: "/", 186: ";", 222: "'", 219: "[", 221: "]", 220: "\\", 192: "`"}
_FLAGS = {55: Quartz.kCGEventFlagMaskCommand, 59: Quartz.kCGEventFlagMaskControl, 56: Quartz.kCGEventFlagMaskShift, 58: Quartz.kCGEventFlagMaskAlternate}
_source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
_held, _pushed, _layout = set(), set(), {}

# Where the letters are on this keyboard: on a French one, A is where Q is. The Mac only tells the first thread of a program, so another one asks.
_ASK_LAYOUT = """
import ctypes, json
c = ctypes.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon'); f = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
for g in (c.TISCopyCurrentASCIICapableKeyboardLayoutInputSource, c.TISGetInputSourceProperty, f.CFDataGetBytePtr): g.restype = ctypes.c_void_p
c.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]; f.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
data = c.TISGetInputSourceProperty(c.TISCopyCurrentASCIICapableKeyboardLayoutInputSource(), ctypes.c_void_p.in_dll(c, 'kTISPropertyUnicodeKeyLayoutData'))
layout, out = f.CFDataGetBytePtr(data), {}
for code in range(51):
    dead, n, text = ctypes.c_uint32(), ctypes.c_ulong(), (ctypes.c_uint16 * 4)()
    if not c.UCKeyTranslate(ctypes.c_void_p(layout), code, 3, 0, c.LMGetKbdType(), 1, ctypes.byref(dead), 4, ctypes.byref(n), text) and n.value == 1: out.setdefault(chr(text[0]), code)
print(json.dumps(out))
"""


def _where(ch: str):
    if not _layout:
        _layout.update(_ON_A_US_KEYBOARD)
        try:
            r = subprocess.run([sys.executable, "-c", _ASK_LAYOUT], capture_output=True, text=True, timeout=8)
            _layout.update(json.loads(r.stdout))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return _layout.get(ch)


def key(code, up=False):
    real = _KEYS.get(code)
    if real is None:
        real = _where(_SIGNS.get(code) or chr(code).lower())
    if real is None:
        return
    if real in _FLAGS:
        (_held.discard if up else _held.add)(real)
    e = Quartz.CGEventCreateKeyboardEvent(_source, real, not up)
    flags = 0
    for m in _held:
        flags |= _FLAGS[m]
    if 123 <= real <= 126:                                  # the arrows are marked, as on a real keyboard
        flags |= Quartz.kCGEventFlagMaskNumericPad | Quartz.kCGEventFlagMaskSecondaryFn
    Quartz.CGEventSetFlags(e, flags)
    Quartz.CGEventPost(Quartz.kCGSessionEventTap, e)
    time.sleep(0.008)


def ready_to_type(text):
    """Only Linux has to get ready: see hands_linux.py"""


def done_typing():
    pass


def letter(ch):
    """Type one character, whatever the keyboard looks like."""
    for down in (True, False):
        e = Quartz.CGEventCreateKeyboardEvent(_source, 0, down)
        Quartz.CGEventSetFlags(e, 0)
        Quartz.CGEventKeyboardSetUnicodeString(e, len(ch.encode("utf-16-le")) // 2, ch)
        Quartz.CGEventPost(Quartz.kCGSessionEventTap, e)


def cursor():
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return round(p.x), round(p.y)


def move_mouse(x, y):
    kind = Quartz.kCGEventLeftMouseDragged if "left" in _pushed else Quartz.kCGEventRightMouseDragged if "right" in _pushed else Quartz.kCGEventMouseMoved
    Quartz.CGEventPost(Quartz.kCGSessionEventTap, Quartz.CGEventCreateMouseEvent(_source, kind, (x, y), Quartz.kCGMouseButtonLeft))
    late = time.time() + 0.05                               # the mouse gets there a moment later: until then it looks as if somebody else moved it
    while cursor() != (round(x), round(y)) and time.time() < late:
        time.sleep(0.0005)


def mouse_button(down: bool, button="left", count=1):
    kind = {("left", True): Quartz.kCGEventLeftMouseDown, ("left", False): Quartz.kCGEventLeftMouseUp,
            ("right", True): Quartz.kCGEventRightMouseDown, ("right", False): Quartz.kCGEventRightMouseUp}[button, down]
    (_pushed.add if down else _pushed.discard)(button)
    e = Quartz.CGEventCreateMouseEvent(_source, kind, cursor(), Quartz.kCGMouseButtonRight if button == "right" else Quartz.kCGMouseButtonLeft)
    Quartz.CGEventSetIntegerValueField(e, Quartz.kCGMouseEventClickState, count)
    Quartz.CGEventPost(Quartz.kCGSessionEventTap, e)


def wheel(direction: str):
    up, side = {"up": (3, 0), "down": (-3, 0), "left": (0, 3), "right": (0, -3)}[direction]
    Quartz.CGEventPost(Quartz.kCGSessionEventTap, Quartz.CGEventCreateScrollWheelEvent(_source, Quartz.kCGScrollEventUnitLine, 2, up, side))


# A Mac only tells whether Esc is down right now, so somebody has to look all the time while she works. Her own Esc doesn't count.
_esc = {"asked": 0.0, "pressed": False, "watching": False}


def _watch_escape():
    while time.time() - _esc["asked"] < 5:
        if Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateHIDSystemState, 53):
            _esc["pressed"] = True
        time.sleep(0.03)
    _esc["watching"] = False


def escape_pressed() -> bool:
    """Was Esc pressed since the last time she looked?"""
    _esc["asked"] = time.time()
    if not _esc["watching"]:
        _esc["watching"] = True
        threading.Thread(target=_watch_escape, daemon=True).start()
    pressed, _esc["pressed"] = _esc["pressed"], False
    return pressed


forget_escape = escape_pressed
_known = program_name           # what a program is called everywhere: see screen.py
