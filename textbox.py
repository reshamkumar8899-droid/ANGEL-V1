"""What Angel is writing in: the text around the cursor, what is selected there, and whether it can be changed.
It comes from the same place as the buttons she finds (see hands.py), and it stays on this computer."""
import os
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
        if not patient or _silent.get(window, 0) > time.time() - 60 or time.time() > until:
            _silent.setdefault(window, time.time())
            if len(_silent) > 50:
                _silent.clear()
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
            box.writable = not value.QueryInterface(uia.IUIAutomationValuePattern).CurrentIsReadOnly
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
                if box.writable is None:
                    locked = ranges[0].GetAttributeValue(40015)
                    box.writable = not locked if isinstance(locked, bool) else None
        elif not value and kind in _BUTTONS:
            box.writable = False
        about = str(e.GetCurrentPropertyValue(30102) or "").lower()        # web pages tell it here
        r = e.CurrentBoundingRectangle
        box.lines = True if "multiline=true" in about else None if r.bottom - r.top > 60 or kind == 50030 else False if kind == 50004 else None
        if box.lines is None and (kind == 50030 or r.bottom - r.top > 60):
            box.lines = True
        return box

    def _held() -> bool:
        return any(system.user32.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92, 32))

elif MAC:
    def _here():
        ax, e = system.ax, system._focused()
        if e is None:
            return None
        got = system._many(e, [*system._ASKED, "AXSelectedText", "AXSelectedTextRange", "AXNumberOfCharacters"])
        name, role, password = system._what(e, got)
        box = Box(name, role or "item", password)
        if password:
            return box
        kind, place = got.get("AXRole"), got.get("AXSelectedTextRange")
        if role in ("button", "checkbox", "dropdown", "link", "menu item", "option", "slider", "item") and place is None:
            box.writable = False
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
        box.before = part(max(0, start - NEAR), min(start, NEAR))
        box.after = part(start + size, min(NEAR, total - start - size)) if total is not None else None
        return box

    def _held() -> bool:
        q = system.Quartz
        flags = q.CGEventSourceFlagsState(q.kCGEventSourceStateHIDSystemState)
        return bool(flags & (q.kCGEventFlagMaskShift | q.kCGEventFlagMaskControl | q.kCGEventFlagMaskAlternate | q.kCGEventFlagMaskCommand))

else:
    _PART = "\ufffc"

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
        # A letter in a web page is made of parts, and the place of a part is held by this sign: the cursor can be inside of it
        above, parts = "", False
        for _ in range(8):
            at, total = map(system._plain, system._many([system._get(node, text, "CaretOffset"), system._get(node, text, "CharacterCount")]))
            if at is None or total is None:
                return box
            around = _words(node, max(0, at - NEAR), min(total, at + NEAR))
            if around is None:
                return box
            split = min(at, NEAR)
            parts = parts or _PART in around
            inside = split if around[split:split + 1] == _PART else split - 1 if around[:split].endswith(_PART) else -1
            if inside < 0:
                break
            above = (above + around[:inside]).replace(_PART, "\n")
            inner = system._many([(*node, system._A, "GetChildAtIndex", "i", (_words(node, 0, at - split + inside + 1).count(_PART) - 1,))])[0]
            if not inner:
                break
            node = tuple(inner)
        if parts:
            ends = "" if not above or above.endswith("\n") or around[:split] == _PART else "\n"
            box.before, box.after = (above + ends + around[:split]).replace(_PART, "")[-NEAR:], around[split:].replace(_PART, "")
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


def select_before(words: str) -> bool:
    """Select the words right before the cursor, when they are exactly these. False when that can't be done or isn't sure."""
    try:
        return bool(words) and _select_before(words) and here(False).selected == words
    except Exception as e:
        print(f"[Angel] Selecting: {type(e).__name__}: {str(e)[:80]}")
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
                return True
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
        if here(False).selected != words:
            system._set(e, "AXSelectedTextRange", ax.AXValueCreate(ax.kAXValueCFRangeType, (start + size, 0)))
        return True

else:
    def _select_before(words):
        t = system._focused()
        at = t and system._plain(system._many([system._get(t.node, system._T, "CaretOffset")])[0])
        if not at or at < len(words) or _words(t.node, at - len(words), at) != words:
            return False
        done = system._many([(*t.node, system._T, "AddSelection", "ii", (at - len(words), at))])[0]
        time.sleep(0.08)
        return bool(done)


def _clusters(words: str) -> int:
    """As the cursor walks: a letter and the signs on it are one"""
    import unicodedata
    return sum(not unicodedata.combining(c) and unicodedata.category(c) not in ("Mn", "Mc") for c in words)
