"""What Angel is writing in: the text around the cursor, what is selected there, and whether it can be changed.
It comes from the same place as the buttons she finds (see hands.py), and it stays on this computer."""
import os
import re
import sys
import time
from dataclasses import dataclass

NEAR = 200          # so many letters around the cursor are enough
MOST = 60000        # a longer selection isn't read any further

MAC = sys.platform == "darwin"
if os.name == "nt":
    import hands_windows as system
elif MAC:
    import hands_mac as system
else:
    import hands_linux as system


@dataclass
class Box:
    """None means: the program doesn't tell."""
    name: str = ""
    role: str = ""
    password: bool = False
    writable: bool | None = None
    before: str | None = None       # the last letters before the cursor or the selection
    after: str | None = None
    selected: str | None = None     # "" when nothing is selected
    lines: bool | None = None       # can there be more than one line in it?


_silent = {}        # windows that told nothing the last time


def here(patient=True) -> Box:
    """The box that has the keyboard. Browsers only begin to tell when they are asked for the first time: until then
    even a password box looks like nothing at all, so she asks again for a moment."""
    until, window = time.time() + 1.5, system.in_front()
    while True:
        try:
            box = _here() or Box()
        except Exception as e:
            print(f"[Angel] The text here: {type(e).__name__}: {str(e)[:80]}")
            box = Box()
        if box.role not in ("", "item") or box.password or box.writable is not None or box.before is not None:
            _silent.pop(window, None)
            return box
        if not patient or _silent.get(window, 0) > time.time() - 60:
            return box
        if time.time() > until:
            _silent[window] = time.time()
            return box
        time.sleep(0.12)


def _even(text: str) -> str:
    """The same sign for the end of a line everywhere"""
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n").replace("\x0b", "\n")


if os.name == "nt":
    _BUTTONS = {50000, 50002, 50003, 50005, 50007, 50011, 50012, 50013, 50014, 50015, 50019, 50020, 50024, 50027, 50029, 50031, 50035, 50006}

    def _here():
        auto = system._automation()
        uia, e = system._uia, auto.GetFocusedElement()
        kind = e.CurrentControlType
        box = Box(" ".join((e.CurrentName or "").split())[:90], system._ROLES.get(kind, "item"))
        box.password = bool(e.CurrentIsPassword) or system.secret(box.name, box.role)
        if box.password:
            return box
        value, words = e.GetCurrentPattern(10002), e.GetCurrentPattern(10014)
        for _ in range(3):                      # some programs give the keyboard to a part of the box
            if words or kind in _BUTTONS:
                break
            e = auto.ControlViewWalker.GetParentElement(e)
            if not e or e.CurrentControlType in (50032, 50033):
                break
            words, value = e.GetCurrentPattern(10014), value or e.GetCurrentPattern(10002)
        if value:
            value = value.QueryInterface(uia.IUIAutomationValuePattern)
            box.writable = not value.CurrentIsReadOnly
        if words:
            words = words.QueryInterface(uia.IUIAutomationTextPattern)
            found, whole = words.GetSelection(), words.DocumentRange
            ranges = [found.GetElement(i) for i in range(found.Length)] if found else []
            if ranges:
                box.selected = _even("\n".join(r.GetText(MOST) for r in ranges))
                for start, attribute in ((True, "before"), (False, "after")):
                    r = ranges[0 if start else -1].Clone()
                    r.MoveEndpointByRange(1 if start else 0, r, 0 if start else 1)          # only the place where the selection starts, or ends
                    r.MoveEndpointByUnit(0 if start else 1, 0, -NEAR if start else NEAR)
                    if (r.CompareEndpoints(0, whole, 0) < 0) if start else (r.CompareEndpoints(1, whole, 1) > 0):       # a web page goes on outside of its box
                        r.MoveEndpointByRange(0 if start else 1, whole, 0 if start else 1)
                    setattr(box, attribute, _even(r.GetText(NEAR + 50)))
                if value and box.writable and box.role == "text box" and not value.CurrentValue:
                    box.before = box.after = ""         # an empty box in a web page: what is near belongs to the page
                if box.writable is None:
                    locked = ranges[0].GetAttributeValue(40015)
                    box.writable = not locked if isinstance(locked, bool) else None
        elif not value or kind not in (50003, 50029):       # a file in a folder can be "written" too: that's its name. The cells of a table are for writing.
            box.writable = False if kind in _BUTTONS else box.writable
        about = str(e.GetCurrentPropertyValue(30102) or "").lower()        # web pages tell it here
        r = e.CurrentBoundingRectangle
        box.lines = True if "multiline=true" in about else None if r.bottom - r.top > 60 or kind == 50030 else False if kind == 50004 else None
        if box.lines is None and (kind == 50030 or r.bottom - r.top > 60):
            box.lines = True
        return box

    def _held() -> bool:
        return any(system.user32.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92, 32))

elif MAC:
    _woken = {}

    def _secret_keys() -> bool:
        """macOS itself knows when some program is taking a password."""
        import ctypes
        try:
            return bool(ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon").IsSecureEventInputEnabled())
        except (OSError, AttributeError):
            return False

    def _here():
        ax, e = system.ax, system._focused()
        if e is None:
            window = system.in_front()
            if window and window not in _woken:             # Chrome begins to tell once somebody has looked at its page
                _woken[window] = True
                system._shows_pages(system._front_pid())
                system._things(window, 60)
                e = system._focused()
        if e is None:
            return Box(password=_secret_keys())
        got = system._many(e, [*system._ASKED, "AXSelectedText", "AXSelectedTextRange", "AXNumberOfCharacters"])
        name, role, password = system._what(e, got)
        box = Box(name, role or "item", password)
        if password:
            return box
        kind, place = got.get("AXRole"), got.get("AXSelectedTextRange")
        if role in ("button", "checkbox", "link", "menu item", "option", "slider") or role in ("dropdown", "item") and place is None:
            box.writable, selected = False, got.get("AXSelectedText")
            box.selected = _even(selected)[:MOST] if isinstance(selected, str) and selected else None      # "" isn't sure: a button has the keyboard, and the page has the selection
            return box
        settable = [ax.AXUIElementIsAttributeSettable(e, what, None) for what in ("AXValue", "AXSelectedText")]
        if role == "text box" or kind == "AXWebArea":
            box.writable = any(not error and yes for error, yes in settable)
        rect = system._rect(got)
        box.lines = kind == "AXTextArea" or (None if kind != "AXTextField" and kind != "AXComboBox" else bool(rect and rect[3] - rect[1] > 60))
        selected = got.get("AXSelectedText")
        if place is None:
            box.selected = _even(selected)[:MOST] if isinstance(selected, str) else None
            return box
        ok, span = ax.AXValueGetValue(place, ax.kAXValueCFRangeType, None)
        start, size = (span.location, span.length) if hasattr(span, "location") else tuple(span)
        whole = got.get("AXValue") if isinstance(got.get("AXValue"), str) else None
        total = got.get("AXNumberOfCharacters")
        total = int(total) if total is not None else len(whole.encode("utf-16-le")) // 2 if whole is not None else None

        def part(at, n):
            if n <= 0:
                return ""
            error, words = ax.AXUIElementCopyParameterizedAttributeValue(e, "AXStringForRange", ax.AXValueCreate(ax.kAXValueCFRangeType, (at, n)), None)
            if not error and isinstance(words, str):
                return _even(words)
            return _even(whole.encode("utf-16-le")[2 * at:2 * (at + n)].decode("utf-16-le", "ignore")) if whole is not None else None
        box.selected = _even(selected)[:MOST] if isinstance(selected, str) and (selected or not size) else part(start, min(size, MOST))
        if not box.selected and role != "text box":
            box.selected = None
        box.before = part(max(0, start - NEAR), min(start, NEAR))
        box.after = part(start + size, min(NEAR, total - start - size)) if total is not None else None
        return box

    def _held() -> bool:
        q = system.Quartz
        flags = q.CGEventSourceFlagsState(q.kCGEventSourceStateHIDSystemState)
        return bool(flags & (q.kCGEventFlagMaskShift | q.kCGEventFlagMaskControl | q.kCGEventFlagMaskAlternate | q.kCGEventFlagMaskCommand))

else:
    def _here():
        t = system._focused()
        if not t:
            return None
        box = Box(t.name, t.role or "item", t.password)
        if box.password:
            return box
        text, node = system._T, t.node
        box.writable = t.is_(system._EDITABLE) and not t.bits >> 44 & 1 if t.role in ("text box", "document") or t.is_(system._EDITABLE) else False if t.role in ("button", "checkbox", "link", "menu item", "tab", "option", "slider") else None
        box.lines = True if t.bits >> 17 & 1 else False if t.bits >> 26 & 1 else None
        if t.rect and box.lines is None and box.role == "text box":
            box.lines = t.rect[3] - t.rect[1] > 60
        at, total = map(system._plain, system._many([system._get(node, text, "CaretOffset"), system._get(node, text, "CharacterCount")]))
        around = _words(node, max(0, at - NEAR), min(total, at + NEAR)) if at is not None and total is not None else None
        if around is None or "\ufffc" in around:         # a letter in a web page is made of parts, and Chrome isn't sure in which one the cursor is
            return box
        start = end = at
        n = system._many([(*node, text, "GetNSelections")])[0]
        if n:
            start, end = sorted(_span(node) or (at, at))
        box.before, box.after = _words(node, max(0, start - NEAR), start), _words(node, end, min(total, end + NEAR))
        box.selected = _words(node, start, min(end, start + MOST))
        return box

    def _words(node, a, b):
        got = system._many([(*node, system._T, "GetText", "ii", (a, b))])[0] if b > a else ""
        return _even(got) if isinstance(got, str) else None

    def _inside() -> str:
        """All the text of the box, with that of its parts in the right order"""
        t = system._focused()
        budget = [400]

        def of(node, deep=0):
            budget[0] -= 1
            if budget[0] < 0 or deep > 12:
                return ""
            size, kids = system._many([system._get(node, system._T, "CharacterCount"), (*node, system._A, "GetChildren")])
            own = _words(node, 0, min(system._plain(size) or 0, MOST)) or ""
            kids = iter([tuple(k) for k in kids or ()])
            return re.sub("\ufffc", lambda _: of(k, deep + 1) + "\n" if (k := next(kids, None)) else "", own)
        return of(t.node) if t and not t.password else ""

    def _span(node):
        """Where the selection starts and ends"""
        from jeepney import DBusAddress, MessageType, new_method_call
        with system._line() as conn:
            got = conn.send_and_get_reply(new_method_call(DBusAddress(node[1], node[0], system._T), "GetSelection", "i", (0,)), timeout=1.5)
        return got.body if got.header.message_type == MessageType.method_return and len(got.body) == 2 else None

    def _held() -> bool:
        def ask(d):
            down = d.query_keymap()
            codes = [code for code, syms in system._rows(d).items() if any(0xFFE1 <= s <= 0xFFEE and s != 0xFFE5 for s in syms)]
            return any(down[c // 8] >> c % 8 & 1 for c in codes)
        return bool(system._ask_x(ask, False))


def keys_free(seconds=2.5) -> bool:
    """Wait until the user holds no shift, ctrl or the like: with one of them down her own shortcut would be another one."""
    until = time.time() + seconds
    while True:
        try:
            if not _held():
                return True
        except Exception:
            return True
        if time.time() > until:
            return False
        time.sleep(0.03)


def window_name(w) -> str:
    """The name of a window as blind people hear it: browsers say there that it is a private one."""
    try:
        if os.name == "nt":
            auto = system._automation()
            window = auto.ElementFromHandle(w.hwnd)
            names, part = [window.CurrentName or ""], auto.ControlViewWalker.GetFirstChildElement(window)
            while part and len(names) < 6:              # Chrome only tells it one step further in
                names.append(part.CurrentName or "")
                part = auto.ControlViewWalker.GetNextSiblingElement(part)
            return max((n for n in names if n.startswith(names[0])), key=len)
        if MAC:
            return next((title for number, (_, title, _) in system._own_windows(w.pid).items() if number == w.hwnd), "") or ""
        top = system._tops(system._window(w.hwnd))[0]
        said = system._plain(system._many([system._get(top, system._A, "Name")])[0]) if top else ""
        return said or system._ask_x(lambda d: system._text(d, d.create_resource_object("window", w.hwnd), "_NET_WM_NAME"), "") or ""
    except Exception as e:
        print(f"[Angel] The name of the window: {type(e).__name__}")
    return ""


def holds(words: str) -> bool:
    """Is this text in the box, when only its parts can be asked? That is so for a letter with more lines in Chrome on Linux."""
    try:
        return os.name != "nt" and not MAC and "".join(words.split()) in "".join(_inside().split())
    except Exception as e:
        print(f"[Angel] What is in the box: {type(e).__name__}: {str(e)[:80]}")
        return False


def select_before(words: str) -> bool:
    """Select the words right before the cursor, when they are exactly these. False when that can't be done or isn't sure."""
    try:
        return bool(words) and (_select_before(words) or os.name != "nt" and _by_keys(words))
    except Exception as e:
        print(f"[Angel] Selecting: {type(e).__name__}: {str(e)[:80]}")
        return False


def _by_keys(words: str) -> bool:
    """With shift and the arrow key, for programs that let nobody else select. She looks after what she got, because one press can take more than one letter."""
    import hands
    box, left = here(False), _clusters(words)
    if box.selected != "" or box.before is None or not box.before.endswith(words[-NEAR:]) or left > 3000 or not keys_free():
        return False
    for _ in range(8):
        hands.key(16)
        try:
            for i in range(abs(left)):
                hands.key(37 if left > 0 else 39)
                hands.key(37 if left > 0 else 39, up=True)
                if not i % 20:
                    time.sleep(0.01)
        finally:
            hands.key(16, up=True)
        time.sleep(0.12 + abs(left) / 3000)
        got = here(False).selected
        if got == words:
            return True
        if got is None or not (words.endswith(got) or got.endswith(words)):
            break
        left = _clusters(words[:-len(got)] if got else words) if len(got) < len(words) else -_clusters(got[:-len(words)])
    hands.press(hands.parse_keys("right"))
    return False


def _letters(words: str) -> int:
    return len(words.encode("utf-16-le")) // 2


if os.name == "nt":
    def _select_before(words):
        auto = system._automation()
        uia, e = system._uia, auto.GetFocusedElement()
        pattern = e.GetCurrentPattern(10014)
        if not pattern:
            return False
        found = pattern.QueryInterface(uia.IUIAutomationTextPattern).GetSelection()
        if not found or found.Length != 1:
            return False
        r = found.GetElement(0)
        r.MoveEndpointByRange(0, r, 1)
        for size in dict.fromkeys((len(words), _letters(words), _clusters(words))):        # programs count in different ways
            one = r.Clone()
            one.MoveEndpointByUnit(0, 0, -size)
            if _even(one.GetText(-1)) == words:
                one.Select()
                time.sleep(0.05)
                if here(False).selected == words:
                    return True
                r.Select()
        return False

elif MAC:
    def _select_before(words):
        ax, e = system.ax, system._focused()
        ok, span = ax.AXValueGetValue(system._get(e, "AXSelectedTextRange"), ax.kAXValueCFRangeType, None)
        start, size = (span.location, span.length) if hasattr(span, "location") else tuple(span)
        n = _letters(words)
        if start + size < n or not system._set(e, "AXSelectedTextRange", ax.AXValueCreate(ax.kAXValueCFRangeType, (start + size - n, n))):
            return False
        time.sleep(0.08)
        if here(False).selected == words:
            return True
        system._set(e, "AXSelectedTextRange", ax.AXValueCreate(ax.kAXValueCFRangeType, (start + size, 0)))
        return False

else:
    def _select_before(words):
        t = system._focused()
        at = t and system._plain(system._many([system._get(t.node, system._T, "CaretOffset")])[0])
        if not at or at < len(words) or _words(t.node, at - len(words), at) != words:
            return False
        more = _letters(words) - len(words)                 # Chrome counts an emoji as two
        for ask in (("AddSelection", "ii", (at - len(words), at)), ("SetSelection", "iii", (0, at - len(words), at)), *([("SetSelection", "iii", (0, at - len(words), at + more))] if more else [])):
            if system._many([(*t.node, system._T, *ask)])[0]:
                time.sleep(0.08)
                if here(False).selected == words:
                    return True
        system._many([(*t.node, system._T, "RemoveSelection", "i", (0,)), (*t.node, system._T, "SetCaretOffset", "i", (at,))])
        time.sleep(0.05)
        return False


def _clusters(words: str) -> int:
    """As the cursor walks: a letter and the signs on it are one"""
    import unicodedata
    return sum(not unicodedata.combining(c) and unicodedata.category(c) not in ("Mn", "Mc") for c in words)
