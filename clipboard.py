"""The clipboard: what is on it, and keeping it safe while Angel copies or pastes something herself.
Nothing of it is written down anywhere, and it is only kept for as long as she needs the clipboard."""
import contextlib
import os
import sys
import threading
import time

MOST = 64 * 1024 * 1024         # bigger things than this aren't kept: copying them would take too long
NT, MAC = os.name == "nt", sys.platform == "darwin"
# Password managers mark what they copy like this
_SECRET = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore", "org.nspasteboard.ConcealedType", "com.agilebits.onepassword", "x-kde-passwordManagerHint")


# ── Windows ───────────────────────────────────────────────
class _Windows:
    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.c, self.user, self.kernel = ctypes, ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        for lib, name, args, result in (
                (self.user, "OpenClipboard", (w.HWND,), w.BOOL), (self.user, "GetClipboardData", (w.UINT,), w.HANDLE), (self.user, "SetClipboardData", (w.UINT, w.HANDLE), w.HANDLE),
                (self.user, "EnumClipboardFormats", (w.UINT,), w.UINT), (self.user, "GetClipboardFormatNameW", (w.UINT, w.LPWSTR, ctypes.c_int), ctypes.c_int),
                (self.user, "RegisterClipboardFormatW", (w.LPCWSTR,), w.UINT), (self.user, "GetClipboardOwner", (), w.HWND), (self.user, "GetClipboardSequenceNumber", (), w.DWORD), (self.user, "IsHungAppWindow", (w.HWND,), w.BOOL),
                (self.user, "CreateWindowExW", (w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID), w.HWND), (self.user, "DestroyWindow", (w.HWND,), w.BOOL),
                (self.kernel, "GlobalAlloc", (w.UINT, ctypes.c_size_t), w.HGLOBAL), (self.kernel, "GlobalLock", (w.HGLOBAL,), w.LPVOID), (self.kernel, "GlobalUnlock", (w.HGLOBAL,), w.BOOL),
                (self.kernel, "GlobalSize", (w.HGLOBAL,), ctypes.c_size_t), (self.kernel, "GlobalFree", (w.HGLOBAL,), w.HGLOBAL)):
            f = getattr(lib, name)
            f.argtypes, f.restype = args, result

    @contextlib.contextmanager
    def _open(self):
        """Another program may hold it for a moment"""
        window = self.user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, -3, None, None, None)      # it needs an owner that nobody sees
        try:
            for _ in range(40):
                if self.user.OpenClipboard(window):
                    break
                time.sleep(0.03)
            else:
                raise OSError("the clipboard is in use")
            try:
                yield
            finally:
                self.user.CloseClipboard()
        finally:
            self.user.DestroyWindow(window)

    def count(self) -> int:
        return self.user.GetClipboardSequenceNumber()

    def _name(self, kind: int) -> str:
        name = self.c.create_unicode_buffer(200)
        return name.value if kind >= 0xC000 and self.user.GetClipboardFormatNameW(kind, name, 200) else ""

    def _kinds(self) -> list:
        """The numbers of what is on it. It has to be open."""
        out, kind = [], self.user.EnumClipboardFormats(0)
        while kind:
            out.append(kind)
            kind = self.user.EnumClipboardFormats(kind)
        return out

    def _get(self, kind: int):
        place = self.user.GetClipboardData(kind)
        size = self.kernel.GlobalSize(place) if place else 0
        if not size or size > MOST:
            return None
        at = self.kernel.GlobalLock(place)
        try:
            return self.c.string_at(at, size) if at else None
        finally:
            self.kernel.GlobalUnlock(place)

    def _put(self, kind: int, data: bytes) -> bool:
        place = self.kernel.GlobalAlloc(2, len(data))
        self.c.memmove(self.kernel.GlobalLock(place), data, len(data))
        self.kernel.GlobalUnlock(place)
        if self.user.SetClipboardData(kind, place):
            return True
        self.kernel.GlobalFree(place)
        return False

    def names(self) -> list:
        with self._open():
            return [{13: "text", 15: "files", 2: "picture", 8: "picture", 17: "picture"}.get(k) or self._name(k) for k in self._kinds()]

    def text(self):
        with self._open():
            data = self._get(13)
        return None if data is None else data.decode("utf-16-le", "replace").split("\0")[0].replace("\r\n", "\n")

    def files(self) -> list:
        with self._open():
            data = self._get(15)
        if not data or len(data) < 20:
            return []
        words = data[int.from_bytes(data[:4], "little"):].decode("utf-16-le" if data[16] else "mbcs", "replace")
        return [f for f in words.split("\0\0")[0].split("\0") if f]

    def keep(self) -> list:
        """[(what kind, the bytes)]. Only what is plain memory: the rest (handles of drawings, links to a program) can't be kept."""
        if self.user.IsHungAppWindow(self.user.GetClipboardOwner()):        # it would have to hand the things over first
            return []
        out, until = [], time.time() + 1.5
        with self._open():
            kinds = self._kinds()
            picture = next((k for k in kinds if k in (8, 17)), 0)           # the other one is made by Windows
            kinds = [k for k in kinds if not (k in (2, 3, 9, 14) or 0x80 <= k <= 0x8F or 0x200 <= k <= 0x3FF or k in (1, 7) and 13 in kinds or k in (8, 17) and k != picture
                                              or self._name(k) in ("DataObject", "Ole Private Data", "Link Source", "ObjectLink", "OwnerLink", "Native"))]
            for kind in sorted(kinds, key=lambda k: k not in (13, 15, picture)):        # what matters most comes first
                data = self._get(kind) if time.time() < until else None
                if data is not None:
                    out.append((kind, data))
        return sorted(out, key=lambda one: kinds.index(one[0]))

    def _marks(self, secret: bool):
        """Not in the history of Windows (Win+V), and not in the cloud"""
        for name in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard", *(_SECRET[:1] if secret else ())):
            self._put(self.user.RegisterClipboardFormatW(name), bytes(4))

    def restore(self, kept: list):
        with self._open():
            self.user.EmptyClipboard()
            for kind, data in kept:
                self._put(kind, data)
            if kept:
                self._marks(False)

    def put(self, text: str, for_now: bool):
        with self._open():
            self.user.EmptyClipboard()
            if for_now:
                self._marks(True)
            if not self._put(13, text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le", "surrogatepass") + b"\0\0"):
                raise OSError("the clipboard is in use")

    def clear(self):
        with self._open():
            self.user.EmptyClipboard()

    def extra(self) -> str:
        """What code editors add: they copy the whole line when nothing is selected."""
        with self._open():
            for kind in self._kinds():
                name = self._name(kind)
                if name in ("Chromium Web Custom MIME Data Format", "chromium/x-web-custom-data", "vscode-editor-data"):
                    return (self._get(kind) or b"").decode("utf-16-le", "replace") + (self._get(kind) or b"").decode("latin-1")
                if "LineCutCopy" in name:           # Visual Studio
                    return '"isFromEmptySelection":true'
        return ""


# ── Mac ───────────────────────────────────────────────────
class _Mac:
    def __init__(self):
        import objc
        from AppKit import NSPasteboard
        self.pool, self.board = objc.autorelease_pool, NSPasteboard.generalPasteboard()

    def count(self) -> int:
        return self.board.changeCount()

    def names(self) -> list:
        with self.pool():
            kinds = [str(k) for k in self.board.types() or ()]
        same = {"public.utf8-plain-text": "text", "NSStringPboardType": "text", "public.file-url": "files", "NSFilenamesPboardType": "files", "public.png": "picture", "public.tiff": "picture"}
        return [same.get(k, k) for k in kinds]

    def text(self):
        with self.pool():
            words = self.board.stringForType_("public.utf8-plain-text")
            return None if words is None else str(words).replace("\r\n", "\n").replace("\r", "\n")

    def files(self) -> list:
        with self.pool():
            return [str(f) for f in self.board.propertyListForType_("NSFilenamesPboardType") or ()]

    def keep(self) -> list:
        out, room = [], MOST
        with self.pool():
            for item in self.board.pasteboardItems() or ():
                one = []
                for kind in item.types():
                    data = item.dataForType_(kind) if "promise" not in str(kind) else None
                    if data is not None and data.length() <= room:
                        room -= data.length()
                        one.append((str(kind), bytes(data)))
                out.append(one)
        return out

    def restore(self, kept: list):
        from AppKit import NSPasteboardItem
        from Foundation import NSData
        with self.pool():
            items = []
            for one in kept:
                item = NSPasteboardItem.alloc().init()
                for kind, data in one:
                    item.setData_forType_(NSData.dataWithBytes_length_(data, len(data)), kind)
                items.append(item)
            self.board.clearContents()
            if items:
                self.board.writeObjects_(items)

    def put(self, text: str, for_now: bool):
        with self.pool():
            marks = ["org.nspasteboard.TransientType", "org.nspasteboard.ConcealedType"] if for_now else []        # programs that keep a history leave these out
            self.board.declareTypes_owner_(["public.utf8-plain-text", *marks], None)
            if not self.board.setString_forType_(text, "public.utf8-plain-text"):
                raise OSError("the clipboard is in use")
            for mark in marks:
                self.board.setString_forType_("", mark)

    def clear(self):
        with self.pool():
            self.board.clearContents()

    def extra(self) -> str:
        with self.pool():
            data = self.board.dataForType_("org.chromium.web-custom-data")
            return bytes(data).decode("utf-16-le", "replace") + bytes(data).decode("latin-1") if data else ""


# ── Linux ─────────────────────────────────────────────────
class _Linux:
    """There the clipboard belongs to a program, and that program hands things over when somebody asks. So one thread
    has a window of its own that nobody sees: it notices every change, and gives out what Angel put there."""

    def __init__(self):
        import queue
        self.ask, self.changes, self.mine, self.failed = queue.Queue(), 0, None, ""
        self.wake, self._out = os.pipe()
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), daemon=True).start()
        if not ready.wait(5) or self.failed:
            raise OSError(self.failed or "the screen doesn't answer")

    # ── the thread ──
    def _run(self, ready):
        import select
        try:
            from Xlib import X, display
            from Xlib.ext import xfixes
            self.X, self.d = X, display.Display()
            self.d.set_error_handler(lambda *_: None)                   # a window that has just closed is no news
            self.window = self.d.screen().root.create_window(-10, -10, 1, 1, 0, X.CopyFromParent, event_mask=X.PropertyChangeMask)
            self.atom = self.d.intern_atom
            self.board = self.atom("CLIPBOARD")
            self.d.xfixes_query_version()
            self.d.xfixes_select_selection_input(self.window, self.board, xfixes.XFixesSetSelectionOwnerNotifyMask)
            self.d.sync()
        except Exception as e:
            self.failed = f"no clipboard: {type(e).__name__}"
            ready.set()
            return
        self.waiting, self.parts, self.number = [], None, 0         # a question that somebody else has to answer
        ready.set()
        while True:
            try:
                while self.d.pending_events():
                    self._event(self.d.next_event())
                select.select([self.d, self.wake], [], [], 5)
                if select.select([self.wake], [], [], 0)[0]:
                    os.read(self.wake, 1)
                    self.ask.get()()
            except Exception as e:
                print(f"[Angel] Clipboard: {type(e).__name__}: {str(e)[:100]}")
                time.sleep(0.2)
                if self.d.display.socket is None or self.d.display.socket.fileno() < 0:
                    self.failed = "no clipboard any more"
                    return

    def _event(self, e):
        X = self.X
        if e.type == X.SelectionRequest:
            self._hand_over(e)
        elif e.type == X.SelectionClear and e.window.id == self.window.id:
            self.mine = None
        elif e.type == X.SelectionNotify and self.waiting and e.target == self.wanted and e.property in (0, None, self.place):      # not a late answer to an older question
            self._arrived(e)
        elif e.type == X.PropertyNotify and self.parts is not None and e.state == X.PropertyNewValue and e.window.id == self.window.id and e.atom == self.place:
            part = self._take()                     # a big thing comes in pieces, the last one is empty
            self.parts.append(part)
            if not part or sum(map(len, self.parts)) > MOST:
                whole, self.parts = b"".join(self.parts), None
                self._answer(whole)
        elif type(e).__name__ == "SetSelectionOwnerNotify":
            self.changes += 1

    def _hand_over(self, e):
        from Xlib.protocol import event
        name, place = self.d.get_atom_name(e.target), e.property or e.target
        have, ok = self.mine or {}, True
        if name == "TARGETS":
            e.requestor.change_property(place, self.atom("ATOM"), 32, [self.atom("TARGETS"), *(self.atom(k) for k in have)])
        elif name in have:
            data = have[name]
            e.requestor.change_property(place, e.target, 8, data[:200000])
            for at in range(200000, len(data), 200000):
                e.requestor.change_property(place, e.target, 8, data[at:at + 200000], mode=self.X.PropModeAppend)
        else:
            ok = False
        e.requestor.send_event(event.SelectionNotify(time=e.time, requestor=e.requestor, selection=e.selection, target=e.target, property=place if ok else 0))
        self.d.flush()

    def _take(self) -> bytes:
        got = self.window.get_full_property(self.place, self.X.AnyPropertyType)
        self.window.delete_property(self.place)
        self.d.flush()
        value = got.value if got else b""
        return value if isinstance(value, bytes) else value.encode("latin-1", "replace") if isinstance(value, str) else bytes().join(int(n).to_bytes(4, "little") for n in value)

    def _arrived(self, e):
        if not e.property:
            return self._answer(None)
        got = self.window.get_property(self.place, self.X.AnyPropertyType, 0, 0)
        if got and got.property_type == self.atom("INCR"):
            self.parts = []
            self.window.delete_property(self.place)
            self.d.flush()
        else:
            self._answer(self._take())

    def _answer(self, data):
        if self.waiting:
            box, done = self.waiting.pop(0)
            box.append(data)
            done.set()

    # ── for the others ──
    def _do(self, what, wait=3.0):
        """Let the thread do it. what(box, done)"""
        if self.failed:
            raise OSError(self.failed)
        box, done = [], threading.Event()
        self.ask.put(lambda: what(box, done))
        os.write(self._out, b"x")
        done.wait(wait)
        return box[0] if box else None

    def _fetch(self, target: str, wait=3.0):
        mine = self.mine
        if mine is not None:
            return mine.get(target)

        def go(box, done):
            self.number = (self.number + 1) % 16
            self.waiting, self.parts, self.place, self.wanted = [(box, done)], None, self.atom(f"ANGEL_CLIPBOARD_{self.number}"), self.atom(target)
            self.window.convert_selection(self.board, self.wanted, self.place, self.X.CurrentTime)
            self.d.flush()
        return self._do(go, wait)

    def _targets(self) -> list:
        if self.mine is not None:
            return list(self.mine)
        data = self._fetch("TARGETS") or b""
        return self._do(lambda box, done: (box.append([self.d.get_atom_name(n) for n in (int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data) - 3, 4)) if n]), done.set())) or []

    def count(self) -> int:
        return self.changes

    def names(self) -> list:
        return ["files" if k in ("text/uri-list", "x-special/gnome-copied-files") else "picture" if k.startswith("image/") else "text" if k in ("UTF8_STRING", "STRING", "text/plain;charset=utf-8") else k for k in self._targets()]

    def text(self):
        for kind, code in (("UTF8_STRING", "utf-8"), ("text/plain;charset=utf-8", "utf-8"), ("STRING", "latin-1")):
            data = self._fetch(kind)
            if data is not None:
                return data.decode(code, "replace").rstrip("\0").replace("\r\n", "\n")
        return None

    def files(self) -> list:
        from urllib.parse import unquote
        lines = (self._fetch("text/uri-list") or b"").decode("utf-8", "replace").splitlines()
        return [unquote(x[7:]) for x in lines if x.startswith("file://")]

    def keep(self) -> list:
        if self.mine is not None:
            return list(self.mine.items())
        kinds = [k for k in self._targets() if k not in ("TARGETS", "TIMESTAMP", "MULTIPLE", "SAVE_TARGETS", "DELETE", "INSERT_SELECTION", "INSERT_PROPERTY", "COMPOUND_TEXT")]
        pictures = [k for k in kinds if k.startswith("image/")]
        best = next((k for k in ("image/png", "image/bmp", "image/jpeg") if k in pictures), pictures[0] if pictures else "")        # one is enough: they are all the same picture
        out, until = [], time.time() + 3
        for kind in kinds:
            if kind in pictures and kind != best or time.time() > until:
                continue
            data = self._fetch(kind, 2.0)
            if data is not None:
                out.append((kind, data))
        return out

    def _own(self, things):
        def go(box, done):
            self.mine = things
            self.window.set_selection_owner(self.board, self.X.CurrentTime)
            self.d.sync()
            box.append(True)
            done.set()
        before = self.changes
        self._do(go)
        for _ in range(100):
            if self.changes > before:
                break
            time.sleep(0.01)

    def restore(self, kept: list):
        self._own(dict(kept))

    def put(self, text: str, for_now: bool):
        data = text.encode("utf-8", "replace")
        self._own({"UTF8_STRING": data, "text/plain;charset=utf-8": data, "text/plain": data, "STRING": text.encode("latin-1", "replace"), "TEXT": data,
                   **({"x-kde-passwordManagerHint": b"secret"} if for_now else {})})        # programs that keep a history leave it out

    def clear(self):
        self._own({})

    def extra(self) -> str:
        data = self._fetch("chromium/x-web-custom-data") or b""
        return data.decode("utf-16-le", "replace") + data.decode("latin-1")


# ── The same for all of them ──────────────────────────────
_board, _making = None, threading.Lock()


def board():
    global _board
    with _making:
        if _board is None:
            _board = (_Windows if NT else _Mac if MAC else _Linux)()
        return _board


def _safely(do, otherwise):
    """A clipboard that can't be reached is no reason to stop."""
    try:
        return do()
    except Exception as e:
        print(f"[Angel] Clipboard: {type(e).__name__}: {str(e)[:100]}")
        return otherwise


def count() -> int:
    """This number changes whenever somebody copies something."""
    return _safely(lambda: board().count(), 0)


def text():
    """The words on it, or None when there are none"""
    return _safely(lambda: board().text(), None)


def files() -> list:
    return _safely(lambda: board().files(), [])


def kind() -> str:
    """'text', 'files', 'picture', 'something', 'secret' from a password manager, or '' when it is empty"""
    names = _safely(lambda: board().names(), [])
    if any(n in _SECRET for n in names):
        return "secret"
    return next((k for k in ("files", "text", "picture") if k in names), "something" if names else "")


def put(words: str, for_now=False) -> bool:
    """for_now: only so that she can paste it. Programs that keep a history of the clipboard leave it out."""
    return _safely(lambda: (board().put(words, for_now), True)[1], False)


def clear() -> bool:
    return _safely(lambda: (board().clear(), True)[1], False)


def whole_line() -> bool:
    """Did a code editor copy the whole line, because nothing was selected?"""
    return "isfromemptyselection\":true" in _safely(lambda: board().extra(), "").replace(" ", "").lower()


class Loan:
    """What the user had on the clipboard, while she needs it for herself. A second loan that begins before the first
    one is over goes on with the same things: hers must never be taken for the user's."""

    def __init__(self):
        self.lock, self.kept, self.last, self.words, self.turn, self.used = threading.RLock(), None, None, None, 0, False

    def begin(self) -> int:
        with self.lock:
            self.turn += 1
            if self.kept is None or not self._mine():
                self.kept = _safely(lambda: board().keep(), None)
                self.last, self.words, self.used = count(), None, False
            return self.turn

    def _mine(self) -> bool:
        """Is there still what she put there or copied herself? The count can go up without a change: some programs copy twice."""
        return count() == self.last or self.words is not None and text() == self.words

    def note(self, words):
        """She has just copied or put this there."""
        with self.lock:
            self.last, self.words, self.used = count(), words, True

    def end(self, turn: int):
        """Everything as it was, unless the user has copied something new or a later loan goes on."""
        with self.lock:
            if turn != self.turn or self.kept is None:
                return
            kept, self.kept = self.kept, None
            if self.used and self._mine():
                _safely(lambda: board().restore(kept) if kept else board().clear(), None)
            self.last = self.words = None

    def end_soon(self, turn: int, seconds: float, sooner=lambda: False):
        """After a paste: the program takes the words when it gets to it. sooner: has it got them?"""
        def wait():
            until = time.time() + seconds
            while time.time() < until and not _safely(sooner, False):
                time.sleep(0.1)
            time.sleep(0.15)
            self.end(turn)
        threading.Thread(target=wait, daemon=True).start()


loan = Loan()
