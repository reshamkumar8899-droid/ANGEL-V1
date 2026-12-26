"""Angel's hands on Linux: the windows, what is in them, and the mouse and keyboard.
Windows, mouse and keys go through X11. Buttons and text boxes come from AT-SPI, the same information the screen reader Orca reads out.
hands.py decides what she may do; hands_windows.py and hands_mac.py have the same functions.

Every family of programs tells about itself a little differently. GTK 3, Qt and Chrome give places on the screen, GTK 4 only places inside its window."""
import collections
import contextlib
import functools
import glob
import os
import re
import select
import sys
import threading
import time

import desk
from desk import _ask_x, _value
from screen import TERMINALS, Element, Window, program_name, secret

SYSTEM = "Your computer"
_own = set()                    # Angel's own programs. Her window lies over all others, but clicks go through it


def trouble() -> str:
    """Why she can't use the mouse yet, in words for the user, or ''."""
    if desk.WAYLAND:                    # it tells nobody where the windows are, and lets no program move the mouse or see Esc
        return ("Your computer uses Wayland, Daddy, and that lets nobody but you use the mouse and keyboard. I can still open apps and websites, play your music and set reminders. "
                "If the little gear where you sign in offers Xorg or X11, choose that and my hands work too.")
    try:
        import jeepney  # noqa: F401
        import Xlib  # noqa: F401
    except ImportError:
        return "A small part of my hands is missing on this computer, Daddy. Run my installer once more, then ask me again."
    if not _ask_x(lambda d: d.query_extension("XTEST").major_opcode, 0):
        return "I can't reach the mouse and the keyboard of this computer, Daddy. Sign out, sign in again, and then ask me once more."
    try:
        with _line():
            return ""
    except OSError:
        return "Your computer doesn't tell me what is in its windows yet, Daddy. Install the package at-spi2-core, sign out and in again, and then ask me once more."


# ── Windows ───────────────────────────────────────────────
_Win = collections.namedtuple("_Win", "number pid app title rect inner kinds states here")      # inner: without the frame around it
_FILES = {"nautilus", "dolphin", "thunar", "nemo", "caja", "pcmanfm", "pcmanfm-qt"}         # they show the files and folders
_NOT_WINDOWS = {"DOCK", "SPLASH", "NOTIFICATION", "TOOLTIP"}
_PARTS = {"krunner", "ulauncher", "rofi", "albert", "synapse", "kupfer", "xfce4-appfinder", "lxqt-runner", "plasmashell", "gnome-shell", "cinnamon", "budgie-panel",
          "xfce4-panel", "mate-panel", "lxqt-panel", "wrapper-2.0"}        # menus of the system, where programs are started
_pids, _atoms = {}, {}


def _atom(d):
    """What the names of X11 are called that come as numbers"""
    return _atoms.setdefault("name", functools.lru_cache(None)(d.get_atom_name))


def _text(d, w, name) -> str:
    return bytes(_value(d, w, name)).decode("utf-8", "replace")


def _pid(d, w) -> int:
    """The program a window belongs to. What the window says about it is wrong for a program in a box of its own (Flatpak), so the screen itself is asked."""
    said = (_value(d, w, "_NET_WM_PID") or [0])[0]
    if (w.id, said) not in _pids:
        real = 0
        with contextlib.suppress(Exception):
            ids = d.res_query_client_ids([{"client": w.id, "mask": 2}]).ids
            real = next((i.value[0] for i in ids if i.spec.mask & 2 and i.value), 0)
        if len(_pids) > 2000:
            _pids.clear()
        _pids[w.id, said] = real or said
    return _pids[w.id, said]


def _all(d) -> list:
    """Every window that has a place in the list of windows, the front one first."""
    from Xlib import error
    root, found = d.screen().root, []
    now = (_value(d, root, "_NET_CURRENT_DESKTOP") or [None])[0]
    names = lambda w, prop, start: {n[start:] for n in map(_atom(d), _value(d, w, prop))}  # noqa: E731
    for number in reversed(_value(d, root, "_NET_CLIENT_LIST_STACKING") or _value(d, root, "_NET_CLIENT_LIST")):
        try:
            w = d.create_resource_object("window", number)
            size, at = w.get_geometry(), root.translate_coords(w, 0, 0)
            left, right, top, bottom = (_value(d, w, "_NET_FRAME_EXTENTS") + [0] * 4)[:4]
            sl, sr, st, sb = (_value(d, w, "_GTK_FRAME_EXTENTS") + [0] * 4)[:4]             # the shadow that GTK draws itself
            inner = (at.x + sl, at.y + st, at.x + size.width - sr, at.y + size.height - sb)
            on = (_value(d, w, "_NET_WM_DESKTOP") or [None])[0]
            states = names(w, "_NET_WM_STATE", 14)
            found.append(_Win(number, _pid(d, w), _text(d, w, "WM_CLASS").strip("\0").split("\0")[-1], _text(d, w, "_NET_WM_NAME") or _text(d, w, "WM_NAME"),
                              (inner[0] - left, inner[1] - top, inner[2] + right, inner[3] + bottom), inner, names(w, "_NET_WM_WINDOW_TYPE", 20), states,
                              "HIDDEN" not in states and (None in (on, now) or on in (now, 0xFFFFFFFF))))
        except (error.XError, AttributeError):                                              # it closed meanwhile
            continue
    return found


def _listed() -> list:
    return _ask_x(_all, [])


@functools.lru_cache(None)
def _known() -> dict:
    """What people call the programs: {'org.gnome.nautilus': ('Files', is it a terminal)}"""
    found = {}
    for folder in desk.app_folders():
        for path in glob.glob(os.path.join(folder, "**", "*.desktop"), recursive=True):
            entry = desk._desktop_file(path)
            name = entry.get("Name", "").strip()
            if name and entry.get("Type", "Application") == "Application":
                what, file = (name, "TerminalEmulator" in entry.get("Categories", "")), os.path.basename(path)[:-8].lower()
                hidden = entry.get("NoDisplay", "").lower() == "true"
                exe = os.path.basename((entry.get("Exec", "").split() or [""])[0].strip('"')).lower()
                for key in (entry.get("StartupWMClass", "").lower(), file, file.split("_")[-1], file.split(".")[-1]):
                    if key and (not hidden or key not in found):
                        found[key] = what
                if not hidden and exe not in ("", "env", "sh", "bash", "python3", "flatpak", "snap"):
                    found.setdefault(exe, what)
    return found


def _app(name: str) -> str:
    """What the rules in hands.py call a program: 'nautilus' for org.gnome.Nautilus"""
    low = name.lower().removesuffix("-ce")                  # the free PyCharm and IntelliJ
    if _known().get(low, ("", False))[1] and program_name(low) not in TERMINALS:
        return "terminal"
    return low if program_name(low) != low or not re.match(r"(?:org|com|io|net|de|dev|app|page|me)\.", low) else low.split(".")[-1]


def _friendly(name: str) -> str:
    """'Files' for org.gnome.Nautilus"""
    low = {"soffice": "libreoffice"}.get(name.lower(), name.lower())
    return _known().get(low, ("",))[0] or _known().get(low.split(".")[-1], ("",))[0] or re.sub(r"[-_.]+", " ", name).strip().title()


def _title(title: str, program: str, app="") -> str:
    """'Downloads - Files': with the name of the program at the end, like on Windows"""
    title = re.sub(r"\s+", " ", re.sub("[\u200b-\u200f\u202a-\u202e]", "", title)).strip()
    if not title or not program:
        return title or program
    parts = [p.lower() for p in re.split(r"\s[-–—|]\s", title)]
    last = parts[-1]
    if last == program.lower() or program.lower() in last or len(parts) > 1 and (last in program.lower() or last in (app, app.split("-")[0])):
        return title
    return f"{title} - {program}"


def _normal(w) -> bool:
    return not w.kinds & {*_NOT_WINDOWS, "DESKTOP"} and w.app.lower() not in _PARTS


def windows(skip_pids=(), small=False) -> list:
    """Visible windows, front to back, without the desktop, the panels and Angel herself. With small: only the minimized ones and those on another workspace."""
    _own.update(skip_pids)
    found = []
    for w in _listed():
        if w.pid in skip_pids or not _normal(w) or w.here == small or w.rect[2] - w.rect[0] < 60 or w.rect[3] - w.rect[1] < 40:
            continue
        app = _app(w.app)
        found.append(Window(w.number, _title(w.title, _friendly(w.app), app), w.pid, (0, 0, 0, 0) if small else w.rect, app=app))
    return found


def _desktop() -> Window:
    """The desktop: a window of its own on some systems, on others only the empty space behind the windows"""
    for w in _listed():
        if "DESKTOP" in w.kinds:
            return Window(w.number, "Desktop", w.pid, w.rect, "desktop", _app(w.app) or "desktop")
    number, size = _ask_x(lambda d: (d.screen().root.id, (0, 0, d.screen().width_in_pixels, d.screen().height_in_pixels)), (0, (0, 0, 0, 0)))
    return Window(number, "Desktop", 0, size, "desktop", "desktop")


def in_front():
    """The number of the window that has the keyboard, or 0."""
    def ask(d):
        n = (_value(d, d.screen().root, "_NET_ACTIVE_WINDOW") or [0])[0]
        return n, n and _pid(d, d.create_resource_object("window", n))
    number, pid = _ask_x(ask, (0, 0))
    if number and pid not in _own:
        return number
    return number if any(w.here and _normal(w) and w.pid not in _own for w in _listed()) else _desktop().hwnd


def shell_window(hwnd):
    """The desktop, or the menu that starts programs; None when this is an ordinary window."""
    if not hwnd:
        return None
    desktop = _desktop()
    if hwnd == desktop.hwnd:
        return desktop
    w = next((w for w in _listed() if w.number == hwnd and w.app.lower() in _PARTS), None)
    return Window(hwnd, _title(w.title, _friendly(w.app)), w.pid, w.rect, "menu", _app(w.app)) if w else None


def _tell(d, number, what: str, *data):
    """Ask the window manager to do something with a window."""
    from Xlib import X
    from Xlib.protocol import event
    root = d.screen().root
    w = d.create_resource_object("window", number)
    root.send_event(event.ClientMessage(window=w, client_type=d.intern_atom(what), data=(32, (list(data) + [0] * 5)[:5])),
                    event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    d.sync()


def show_desktop() -> bool:
    """Minimize all windows but Angel: the desktop switch of the system would hide her too."""
    for _ in range(2):
        for w in windows(_own):
            arrange(w.hwnd, "min")
        for _ in range(15):
            if shell_window(in_front()):
                return True
            time.sleep(0.05)
    return False


def _popups(d) -> list:
    """Menus and lists that are open, the front one first: [(number, pid, rect)]. The window manager doesn't know them."""
    from Xlib import X, error
    found = []
    for w in reversed(d.screen().root.query_tree().children):
        try:
            is_ = w.get_attributes()
            if not is_.override_redirect or is_.map_state != X.IsViewable or is_.win_class != X.InputOutput:
                continue
            g = w.get_geometry()
            if g.width > 20 and g.height > 20 and not {"TOOLTIP", "NOTIFICATION", "DND"} & {_atom(d)(a)[20:] for a in _value(d, w, "_NET_WM_WINDOW_TYPE")}:
                found.append((w.id, _pid(d, w), (g.x, g.y, g.x + g.width, g.y + g.height)))
        except error.XError:
            continue
    return found


def open_menus(pid) -> list:
    """Menus that are open in a program. They are windows of their own."""
    return [n for n, p, _ in _ask_x(_popups, []) if p == pid] if pid and pid not in _own else []


def _monitors(d) -> list:
    try:
        return [(m.x, m.y, m.x + m.width_in_pixels, m.y + m.height_in_pixels) for m in d.screen().root.xrandr_get_monitors().monitors]
    except Exception:
        return [(0, 0, d.screen().width_in_pixels, d.screen().height_in_pixels)]


def fills_screen(hwnd) -> bool:
    """Does this window cover its whole monitor, panels too?"""
    w = next((w for w in _listed() if w.number == hwnd), None)
    return bool(w) and ("FULLSCREEN" in w.states or any(w.rect[0] <= m[0] and w.rect[1] <= m[1] and w.rect[2] >= m[2] and w.rect[3] >= m[3] for m in _ask_x(_monitors, [])))


def _outermost(d, w):
    """The window itself, or the frame that the window manager put around it"""
    root = d.screen().root
    while True:
        up = w.query_tree().parent
        if not up or up.id == root.id:
            return w
        w = up


def _at(d, x, y, own=()):
    """What a click at this point would hit: (number of the outermost window, pid, is it a menu), or (0, 0, False). Angel doesn't count."""
    from Xlib import X, error
    root = d.screen().root
    top = root.translate_coords(root, x, y).child           # windows that let clicks through are left out here
    if not top:
        return 0, 0, False
    order = [w.id for w in root.query_tree().children][::-1]
    top = getattr(top, "id", top)
    for n in order[order.index(top):] if top in order else [top]:
        try:
            w = d.create_resource_object("window", n)
            is_, g = w.get_attributes(), w.get_geometry()
            if n != top and (is_.map_state != X.IsViewable or not (g.x <= x < g.x + g.width and g.y <= y < g.y + g.height)):
                continue
            inside = [w, *w.query_tree().children] if not is_.override_redirect or not _value(d, w, "_NET_WM_PID") else [w]
            pid = next((_pid(d, i) for i in inside if _value(d, i, "_NET_WM_PID")), 0) or _pid(d, w)
            if pid not in own and pid not in _own:
                return n, pid, bool(is_.override_redirect)
        except error.XError:
            continue
    return 0, 0, False


def covered(hwnd, x, y, own=()) -> bool:
    """Would a click there land in another window, or next to the screen? Menus of the same program are fine, and so is Angel."""
    def ask(d):
        n, pid, menu = _at(d, int(x), int(y), own)
        if hwnd == d.screen().root.id:
            return bool(n)
        w = d.create_resource_object("window", hwnd)
        mine = _outermost(d, w).id
        return not n or n != mine and not (menu and pid == _pid(d, w))
    return _ask_x(ask, True)


def exists(hwnd) -> bool:
    return bool(hwnd) and _ask_x(lambda d: bool(d.create_resource_object("window", hwnd).get_attributes()), False)


def on_top(hwnd) -> bool:
    """Is it one of those windows that stay in front of all others?"""
    return any(w.number == hwnd and "ABOVE" in w.states for w in _listed())


def ask_to_close(hwnd):
    """The same as its X button: the program may still ask to save something."""
    _ask_x(lambda d: _tell(d, hwnd, "_NET_CLOSE_WINDOW", 0, 2), None)


def arrange(hwnd, how: str):
    """min, max, or res: back to its normal size"""
    w = next((w for w in _listed() if w.number == hwnd), None)

    def ask(d):
        if how == "min":
            _tell(d, hwnd, "WM_CHANGE_STATE", 3)
        elif how == "res" and not w.here:
            _tell(d, hwnd, "_NET_ACTIVE_WINDOW", 2)
        else:
            both = [d.intern_atom("_NET_WM_STATE_MAXIMIZED_" + way) for way in ("VERT", "HORZ")]
            _tell(d, hwnd, "_NET_WM_STATE", int(how == "max"), *both, 2)
    if w:
        _ask_x(ask, None)


def is_folder(w) -> bool:
    if w.shell == "desktop":
        return True
    return any(o.number == w.hwnd and _app(o.app) in _FILES and ("DIALOG" not in o.kinds or _naming(o)) for o in _listed())


def _naming(w) -> bool:
    """Is this the question for the name of a file or folder?"""
    return _app(w.app) in _FILES and "DIALOG" in w.kinds and bool(re.search(r"\b(?:new folder|rename)\b", w.title, re.I))


_late = {}


def frozen(hwnd) -> bool:
    """Does its program not answer?"""
    w = _window(hwnd)
    if not w:
        return False
    late = lambda: time.time() - _late.get(w.pid, 0) < 1.5  # noqa: E731
    apps = [] if late() else [app[:2] for app in _programs() if app[2] == w.pid]
    if late():
        return True
    began = time.time()
    if not apps or _many([(*apps[0], _A, "GetRole")], 2)[0] is not None or time.time() - began < 1.9:
        return False
    _late[w.pid] = time.time()
    return True


def as_admin(pid) -> bool:
    try:
        return pid > 1 and os.stat(f"/proc/{pid}").st_uid == 0 != os.getuid()
    except OSError:
        return False


def focus(hwnd) -> bool:
    """Bring it to the front. False when the keys would go somewhere else."""
    if in_front() == hwnd:
        return not _grabbed()
    _ask_x(lambda d: _tell(d, hwnd, "_NET_ACTIVE_WINDOW", 2), None)
    for _ in range(30):
        if in_front() == hwnd:
            time.sleep(0.05)                                # the keys follow a moment later
            return not _grabbed()
        time.sleep(0.03)
    return False


# ── Asking programs ───────────────────────────────────────
_A, _C, _T, _DO = ("org.a11y.atspi." + name for name in ("Accessible", "Component", "Text", "Action"))
_REGISTRY = ("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root")
_free, _failed = [], [0.0]


def _open():
    """A new connection to the place where all programs tell what is in their windows. Many only start to tell when somebody says that it is wanted."""
    from jeepney import DBusAddress, MessageType, new_method_call
    from jeepney.io.blocking import open_dbus_connection
    if time.time() - _failed[0] < 3:
        raise OSError("nobody tells what is in the windows")
    try:
        os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")
        with open_dbus_connection("SESSION") as session:
            at = DBusAddress("/org/a11y/bus", "org.a11y.Bus")
            on = new_method_call(at.with_interface("org.freedesktop.DBus.Properties"), "Set", "ssv", ("org.a11y.Status", "IsEnabled", ("b", True)))
            session.send_and_get_reply(on, timeout=5)
            got = session.send_and_get_reply(new_method_call(at.with_interface("org.a11y.Bus"), "GetAddress"), timeout=5)
        if got.header.message_type == MessageType.error:
            raise OSError(got.body)
        return open_dbus_connection(got.body[0])
    except Exception as e:
        _failed[0] = time.time()
        raise OSError("nobody tells what is in the windows") from e


@contextlib.contextmanager
def _line():
    """A connection nobody else is using now: a press may have to wait for its answer, and then the others go on."""
    conn = _free.pop() if _free else _open()
    try:
        yield conn
    except BaseException:
        conn.close()
        raise
    _free.append(conn)


def _many(calls, wait=1.5) -> list:
    """Many questions at once, that is much faster: [(program, path, interface, method, signature, arguments)]. None where there was no answer."""
    from jeepney import DBusAddress, HeaderFields, MessageType, new_method_call
    out, until = [None] * len(calls), time.time() + wait
    try:
        for start in range(0, len(calls), 400):
            with _line() as conn:
                waiting = {}
                for i, (bus, path, about, method, *more) in enumerate(calls[start:start + 400], start):
                    n = next(conn.outgoing_serial)
                    conn.send(new_method_call(DBusAddress(path, bus, about), method, *more), serial=n)
                    waiting[n] = i
                while waiting and time.time() < until:
                    try:
                        m = conn.receive(timeout=max(0.001, until - time.time()))
                    except TimeoutError:
                        break
                    i = waiting.pop(m.header.fields.get(HeaderFields.reply_serial), None)
                    if i is not None and m.header.message_type == MessageType.method_return:
                        out[i] = m.body[0] if m.body else ()
    except (OSError, EOFError, ValueError):
        _free.clear()
    return out


def _get(node, about, name) -> tuple:
    return (*node, "org.freedesktop.DBus.Properties", "Get", "ss", (about, name))


def _plain(got):
    """The value out of an answer to _get, or None"""
    return got[1] if isinstance(got, tuple) and len(got) == 2 else None


_running = {}               # the address of a program -> (pid, what it is made with: "gtk4", "gtk", "qt", "chromium" ...)


def _programs() -> list:
    """Who tells about its windows: [(address, path, pid, what it is made with)]"""
    apps = [tuple(a) for a in _many([(*_REGISTRY, _A, "GetChildren")])[0] or ()]
    new = [a for a in apps if a[0] not in _running]
    if new:
        about = "org.a11y.atspi.Application"
        got = _many([q for a in new for q in (("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", (a[0],)),
                                              _get(a, about, "ToolkitName"), _get(a, about, "Version"))], 1)
        for i, a in enumerate(new):
            pid, kit, version = got[3 * i], _plain(got[3 * i + 1]), _plain(got[3 * i + 2])
            if pid and kit is None:                         # it is there, but doesn't say a word
                _late[pid] = time.time()
            elif pid:
                _running[a[0]] = pid, "gtk4" if str(kit).lower() == "gtk" and not str(version).startswith(("2.", "3.")) else str(kit).lower()
    if len(_running) > 500:
        _running.clear()
    return [(*a, *_running[a[0]]) for a in apps if a[0] in _running]


# ── What's on screen ──────────────────────────────────────
_ROLES = {43: "button", 62: "button", 129: "button", 7: "checkbox", 130: "checkbox", 11: "dropdown", 61: "text box", 79: "text box", 40: "text box", 52: "text box", 60: "text box",
          88: "link", 35: "menu item", 8: "menu item", 45: "menu item", 33: "menu item", 44: "option", 51: "slider", 37: "tab", 13: "item", 26: "item", 32: "item", 56: "item",
          90: "item", 91: "item", 82: "document", 95: "document", 10: "header", 57: "header", 58: "header", 47: "header"}
_ACTIVE, _CHECKED, _EDITABLE, _ENABLED, _FOCUSABLE, _FOCUSED, _PRESSED, _SELECTABLE, _SELECTED, _SENSITIVE, _SHOWING = 1, 4, 7, 8, 11, 12, 20, 22, 23, 24, 25
_MENU, _MENU_BAR, _POPUP, _SCROLLER, _PAGE, _PASSWORD, _TERMINAL, _SCROLL_BAR, _ROOT_PANE = 33, 34, 41, (49, 68), 95, 40, 60, 48, 46
_LABELS = (29, 73, 83, 116)
_HIDDEN_TEXT = re.compile(r"[•●∙·*]+")


class _Thing:
    """One thing in a window. menu: the number of the menu it is in, or 0"""

    def __init__(self, node, kind, name, bits, rect, menu, above, kit):
        self.node, self.kind, self.name, self.bits, self.rect, self.menu, self.above, self.kit = node, kind, name, bits, rect, menu, above, kit
        self.role, self.state, self.inside = "", "", []

    def is_(self, bit) -> bool:
        return bool(self.bits >> bit & 1)

    @property
    def password(self) -> bool:
        return self.kind == _PASSWORD or secret(self.name, self.role)

    def twin(self) -> bool:
        """Is it the inside of something with the same name? GTK 4 has some buttons and files twice, LibreOffice its menus"""
        up = self.above
        while up and not up.role:
            up = up.above
        return bool(up and self.name == up.name and self.name and self.role in ("button", "item", "menu item") and up.role in (self.role, "dropdown"))


def _words(value) -> str:
    value = re.sub(r"<[^<>]{1,200}>", " ", value) if isinstance(value, str) else ""         # Qt explains things with HTML
    return re.sub(r"[\s\ufffc\u200b-\u200f]+", " ", value).strip()


def _bits(state) -> int:
    return state[0] | state[1] << 32 if state and len(state) > 1 else 0


def _box(e):
    """(left, top, right, bottom), or None for something without a place"""
    return (e[0], e[1], e[0] + e[2], e[1] + e[3]) if e and len(e) == 4 and e[2] > 0 and e[3] > 0 and e[0] > -99999 and e[1] > -99999 else None


def _role(kind, bits, above, web) -> str:
    """What she calls it, or '' when it is nothing to press or to type in"""
    role = _ROLES.get(kind, "")
    if kind == _MENU and not (above and above.kind in (_MENU, _MENU_BAR, _POPUP)):          # an open menu itself; only its name in the bar can be pressed
        return ""
    if role == "item" and above and above.role == "text box":                                 # a little picture in it
        return ""
    if (web or kind == 26) and role == "item" and not bits & (1 << _FOCUSABLE | 1 << _SELECTABLE):          # a line of a list on a page, a picture
        return ""
    if not role and bits >> _EDITABLE & 1 and not (above and above.is_(_EDITABLE)):         # a page to write in
        return "text box"
    return role


def _window(hwnd):
    """The window with this number, a menu too"""
    w = next((w for w in _listed() if w.number == hwnd), None)
    if not w:
        w = next((_Win(n, pid, "", "", rect, rect, {"MENU"}, set(), True) for n, pid, rect in _ask_x(_popups, []) if n == hwnd), None)
    return w


def _tops(w) -> tuple:
    """(what a window is in the words of its program, other windows of that program, what it is made with)"""
    known = _programs()
    apps = [a for a in known if a[2] == w.pid] or ([a for a in known if a[2] not in {o.pid for o in _listed()}] if w.title else [])
    found = []
    for app, children in zip(apps, _many([(*a[:2], _A, "GetChildren") for a in apps])):
        for top in [tuple(c) for c in children or () if not c[1].endswith("/null")][:60]:
            found.append((top, app))
    got = _many([q for top, _ in found for q in (_get(top, _A, "Name"), (*top, _A, "GetState"), (*top, _C, "GetExtents", "u", (0,)))])
    best, score = None, 0
    for i, (top, app) in enumerate(found):
        name, bits, box = _plain(got[3 * i]), _bits(got[3 * i + 1]), _box(got[3 * i + 2])
        same = bool(name) and name == w.title
        if app[2] != w.pid and not same:                    # a program in a box of its own: only the title tells
            continue
        points = 8 * same + 2 * (bits >> _ACTIVE & 1) + (bits >> _SHOWING & 1)
        points += 4 * bool(box and app[3] != "gtk4" and min(max(abs(a - b) for a, b in zip(box, r)) for r in (w.rect, w.inner)) < 12)
        if points > score:
            best, score = i, points
    if best is None:
        return None, [], ""
    top, app = found[best]
    return top, [t for t, a in found if t != top and a[0] == app[0]], app[3]


def _see(hwnd, limit=6000) -> tuple:
    """(everything in a window and in the menus that are open in it, does it have a page with nothing in it yet). Asks for one floor of the tree after the other."""
    w = _window(hwnd)
    if not w or not w.pid:
        return [], False
    menus = [(n, rect) for n, pid, rect in _ask_x(_popups, []) if pid == w.pid]
    if "MENU" in w.kinds and any(n == hwnd for n, _ in menus):                              # a menu: its program tells about it as a part of a window
        front = in_front()
        w = next((o for o in sorted(_listed(), key=lambda o: o.number != front) if o.pid == w.pid and o.here), w)
    top, others, kit = _tops(w)
    gtk4, chrome = kit == "gtk4", kit == "chromium"
    if not top:
        return [], False
    if chrome:
        _many([(*top, _A, "GetAttributes")])                # Chrome only looks into its pages when somebody asks for something like this
    until, found, asked, empty = time.time() + 2.5, [], 0, False
    size = _box((_many([(*top, _C, "GetExtents", "u", (int(gtk4),))]) or [None])[0])
    scale = (w.inner[2] - w.inner[0]) / (size[2] - size[0]) if size else 1
    scale = scale if scale > 1.2 or scale < 0.8 else 1      # a sharp screen: some programs count in bigger points
    base = (w.inner[0], w.inner[1]) if gtk4 else (0, 0)
    floor, seen = [(top, None, w.rect, base, 0)] + [(t, None, None, base, 0) for t in others if menus and not gtk4], {top}
    while floor and asked < limit and time.time() < until:
        got = _many([q for node, *_ in floor for q in ((*node, _A, "GetRole"), (*node, _A, "GetState"), _get(node, _A, "Name"), (*node, _C, "GetExtents", "u", (int(gtk4),)),
                                                      _get(node, _A, "ChildCount"))], until - time.time())
        asked += len(floor)
        go_on = []
        for i, (node, above, area, base, menu) in enumerate(floor):
            kind, state, name, place, count = got[5 * i:5 * i + 5]
            bits, box, count = _bits(state), _box(place), _plain(count) or 0
            hidden = above and not bits >> _SHOWING & 1
            if kind is None or hidden and not (chrome and box and above.kind == _MENU and above.rect and above.is_(_SHOWING)):
                continue
            if hidden:                                      # VS Code: its open menu can be seen, but the lines in it say no
                area = above.rect
            if box and not menu:
                wide, high = (round((box[2] - box[0]) * scale), round((box[3] - box[1]) * scale))
                n, r = next((m for m in menus if abs(m[1][2] - m[1][0] - wide) < 3 and abs(m[1][3] - m[1][1] - high) < 3 and
                             (gtk4 or abs(m[1][0] - box[0] * scale) < 3 and abs(m[1][1] - box[1] * scale) < 3)), (0, None))
                if n and node != top:
                    menu, area = n, r
                    if gtk4:                                # it thinks its menus are somewhere in the window
                        base = r[0] - round(box[0] * scale), r[1] - round(box[1] * scale)
            if box and not menu and not gtk4 and above and above.kind in (_MENU, _MENU_BAR, _POPUP):         # some only tell about the lines of a menu
                x, y = (box[0] + box[2]) * scale / 2, (box[1] + box[3]) * scale / 2
                menu, area = next(((n, r) for n, r in menus if r[0] <= x < r[2] and r[1] <= y < r[3]), (0, area))
            if area is None:                                # another window of this program
                continue
            rect = box and tuple(round(v * scale) + base[j % 2] for j, v in enumerate(box))
            if kind == _ROOT_PANE and rect and above and above.rect:        # LibreOffice forgets how high its menu bar is
                base = tuple(b + a - c for b, a, c in zip(base, above.rect, rect))
                rect = tuple(round(v * scale) + base[j % 2] for j, v in enumerate(box))
            thing = _Thing(node, kind, _words(_plain(name)), bits, rect, menu, above, kit)
            thing.role = _role(kind, bits, above, chrome)
            if kind in _LABELS and thing.name:
                owner = above
                while owner and not owner.role:
                    owner = owner.above
                if owner:
                    owner.inside.append(thing.name)
            if rect and kind in _SCROLLER:
                area = _overlap(area, rect) or area
            thing.rect = rect and _overlap(rect, area)
            empty = empty or kind == _PAGE and not count
            if thing.role or thing.is_(_FOCUSED):
                found.append(thing)
            if count and kind != _SCROLL_BAR and (rect or kind != _MENU_BAR):
                go_on.append((thing, area, base, menu, count))
        floor = []
        answers = _many([(*t.node, _A, "GetChildren") if count <= 1500 else (*t.node, _A, "GetRole") for t, *_, count in go_on], max(0.05, until - time.time()))
        for (thing, area, base, menu, count), children in zip(go_on, answers):
            if count > 1500:
                children = _on_screen(thing, gtk4, until)
            for child in children or ():
                child = tuple(child)
                if child not in seen and not child[1].endswith("/null"):
                    seen.add(child)
                    floor.append((child, thing, area, base, menu))
    _details(found, gtk4)
    return found, empty


def _overlap(a, b):
    r = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return r if r[2] > r[0] and r[3] > r[1] else None


def _on_screen(thing, gtk4, until) -> list:
    """The parts of a huge table that can be seen: ask what is at many points of it. A sheet has millions of cells."""
    if not thing.rect or gtk4:
        return []
    left, top, right, bottom = thing.rect
    points = [(x, y) for y in range(top + 6, bottom, 16) for x in range(left + 8, right, 60)][:900]
    got = _many([(*thing.node, _C, "GetAccessibleAtPoint", "iiu", (x, y, 0)) for x, y in points], max(0.05, until - time.time()))
    return list(dict.fromkeys(tuple(g) for g in got if g))


def _details(found, gtk4):
    """Names for the things that have none themselves, and what is on or typed in."""
    for t in found:
        if t.role == "item" and gtk4 and t.inside:          # what can be read there, not what it does
            t.name = ""
        t.name = t.name or " ".join(t.inside[:3])
    for t in [t for t in found if t.twin()]:
        t.role = ""
    bare = [t for t in found if t.role and not t.name and t.rect]
    got = _many([q for t in bare for q in ((*t.node, _A, "GetRelationSet"), _get(t.node, _A, "Description"), (*t.node, _A, "GetAttributes"))])
    labels = {}
    for i, t in enumerate(bare):
        about = got[3 * i + 2] or {}
        t.name = _words(_plain(got[3 * i + 1])) or _words(about.get("placeholder-text") or about.get("placeholder")) or ("Terminal" if t.kind == _TERMINAL else "")
        labels.update({i: tuple(to[0]) for what, to in got[3 * i] or () if what == 2 and to})      # 2: "that text there is my name"
    got = _many([q for node in labels.values() for q in (_get(node, _A, "Name"), (*node, _T, "GetText", "ii", (0, 90)))])
    for n, i in enumerate(labels):
        bare[i].name = _words(_plain(got[2 * n])) or _words(got[2 * n + 1]) or bare[i].name
    for t in found:
        t.name = re.sub(r" [-–—] Memory usage [-–—] .*$", "", t.name)[:90]                  # Chrome adds that to its tabs
        if t.role in ("checkbox", "menu item") and (t.kind not in (35, _MENU) or t.is_(_CHECKED)) or t.role == "button" and t.kind == 62:       # 62: a switch, or a button like Bold
            t.state = "on" if t.is_(_CHECKED) or t.is_(_PRESSED) else "off"
        elif t.role in ("tab", "option", "item") and (t.is_(_SELECTED) or t.role == "option" and t.is_(_CHECKED)):
            t.state = "selected"
    boxes = [t for t in found if (t.role in ("text box", "dropdown") and not t.password and t.kind != _TERMINAL or t.role == "item" and re.fullmatch(r"[A-Z]{1,3}\d{1,7}", t.name)) and t.rect]
    long = [_plain(n) or 0 for n in _many([_get(t.node, _T, "CharacterCount") for t in boxes])]
    for t, said in zip(boxes, _many([(*t.node, _T, "GetText", "ii", (0, min(n, 60))) for t, n in zip(boxes, long)])):
        said = _words(said)
        if _HIDDEN_TEXT.fullmatch(said):                    # only dots: a password box that doesn't say so
            t.kind, said = _PASSWORD, ""
        t.state = said[:60] or t.state or (_chosen(t) if t.role == "dropdown" else "")
        t.name = t.name or (t.state if t.role == "dropdown" else "")


def _chosen(t) -> str:
    """What a list to choose from says, when only the line in it knows that"""
    lines = _many([(*t.node, _A, "GetChildren")])[0] or ()
    if len(lines) == 1:                                     # the list is in a menu
        lines = _many([(*tuple(lines[0]), _A, "GetChildren")])[0] or lines
    got = _many([q for line in lines[:60] for q in ((*tuple(line), _A, "GetState"), _get(tuple(line), _A, "Name"))])
    on = [(_bits(state), _words(_plain(name))) for state, name in zip(got[::2], got[1::2])]
    return next((name for bit in (_SELECTED, _SHOWING) for bits, name in on if bits >> bit & 1 and name), "")[:60]


def _useful(t) -> bool:
    return bool(t.role and t.rect and (t.is_(_SENSITIVE) or t.is_(_ENABLED)) and t.rect[2] - t.rect[0] >= 4 and t.rect[3] - t.rect[1] >= 4 and (t.name or t.role == "text box"))


_silent = set()


def _patiently(hwnd) -> list:
    """The same as _see, but a program or a page that has just started to tell what is in it gets a moment."""
    found, empty = _see(hwnd)
    until = time.time() + 1.5
    while (empty or not found and hwnd not in _silent) and time.time() < until:
        time.sleep(0.15)
        found, empty = _see(hwnd)
    if not found:                                           # xterm and many games never tell: wait only once
        _silent.add(hwnd)
    return found


def things(hwnd, limit=400):
    """Things that can be clicked or typed into in a window, top to bottom."""
    found = _patiently(hwnd)
    menu = 0 if any(w.number == hwnd for w in _listed()) else hwnd
    out = {(t.name, t.role, t.rect): Element(t.name, t.role, t.rect, t.password, t.state) for t in found if _useful(t) and t.menu == menu}
    return sorted(list(out.values())[:limit], key=lambda e: (e.rect[1] // 12, e.rect[0]))


# What pressing is called. "activate" in a text box is the Enter key, so it is not here
_PRESSES = ("click", "press", "toggle", "jump", "showmenu", "check", "uncheck", "select", "open", "dodefault")


def _press_way(t) -> tuple:
    """(node, number of the action) that is the same as a click, or None. In GTK 4 the real button can be inside the other one."""
    nodes = [t.node] + [tuple(c) for c in _many([(*t.node, _A, "GetChildren")])[0] or ()][:4]
    counts = [min(_plain(n) or 0, 12) for n in _many([_get(n, _DO, "NActions") for n in nodes])]
    asked = [(node, i) for node, n in zip(nodes, counts) for i in range(n)]
    for (node, i), name in zip(asked, _many([(*node, _DO, "GetName", "i", (i,)) for node, i in asked])):
        if re.sub(r"[^a-z]", "", str(name or "").lower()) in _PRESSES:
            return node, i
    return None


def quiet_way(hwnd, element) -> tuple:
    """How something can be pressed without the mouse: (name of the way, what to call), or ('', None)."""
    if element.role not in ("button", "link", "menu item", "checkbox", "tab", "option", "dropdown", "text box"):
        return "", None
    t = next((t for t in _see(hwnd)[0] if (t.name, t.role, t.rect) == (element.name, element.role, tuple(element.rect))), None)
    if not t:
        return "", None
    if element.role == "text box":                          # text in it: a click decides where the typing goes
        if element.state or t.kind == _TERMINAL or t.kit == "gtk4":        # GTK 4 can't do it
            return "", None
        call, way = (*t.node, _C, "GrabFocus"), "GrabFocus"
    else:
        found = _press_way(t) if t.kit != "qt" or not t.menu else None      # Qt does it, but leaves its menu open
        if not found:
            return "", None
        call, way = (*found[0], _DO, "DoAction", "i", (found[1],)), "DoAction"

    def act():
        began = time.time()
        done = _many([call], 3)[0]
        if done is False or done is None and time.time() - began < 2.9:     # no answer at all: it opened a question first
            raise OSError("it can't be pressed like this")
    return way, act


# They show other computers, and take every key for them
_REMOTE = re.compile(r"virt|vmware|remmina|vnc|rdp|vinagre|boxes|qemu|anydesk|teamviewer|citrix|nomachine|moonlight|parsec", re.I)


def _grabbed() -> bool:
    """Does something take every key for itself? The window that asks for the password of the keyring does, without being the one in front:
    what is typed for the program in front would end up in there. A menu does that too, and there it is fine."""
    def ask(d):
        from Xlib import X
        root = d.screen().root
        probe = root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)         # never shown, so asking can't really take the keyboard
        try:
            if probe.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime) != X.AlreadyGrabbed:
                return False
        finally:
            probe.destroy()
        n = (_value(d, root, "_NET_ACTIVE_WINDOW") or [0])[0]
        w = next((w for w in _all(d) if w.number == n), None)
        return not w or not _REMOTE.search(w.app) and not any(pid in (w.pid, 0) for _, pid, _ in _popups(d))
    return _ask_x(ask, False)


def _focused():
    """What has the keyboard. A box to type in counts more than what is around it."""
    if _grabbed():
        t = _Thing(None, _PASSWORD, "", 0, (0, 0, 1, 1), 0, None, "")
        t.role = "text box"
        return t
    found = [t for t in _see(in_front())[0] if t.is_(_FOCUSED) and t.rect]
    return next((t for t in found[::-1] if t.role == "text box"), None) or next((t for t in found[::-1] if t.kind != _PAGE), None)


def focused():
    """(is a password box, rectangle) of what the keyboard is typing into, or None."""
    t = _focused()
    return (t.password, t.rect) if t else None


def writing_in():
    """(name, role) of what has the keyboard, or ('', '')."""
    t = _focused()
    if t and not t.name and t.role == "text box":           # Thunar doesn't say that this box is for a name
        t.name = next((w.title for w in _listed() if w.number == in_front() and _naming(w)), "")
    return (t.name, t.role or "item") if t else ("", "")


def name_at(x, y):
    """(name, role, is a password box) of what is at a point on the screen, or None."""
    def ask(d):
        top, pid, menu = _at(d, int(x), int(y))
        if not top or menu:
            return top, top
        return next((w.number for w in _all(d) if w.pid == pid and w.here and _outermost(d, d.create_resource_object("window", w.number)).id == top), 0), 0
    number, menu = _ask_x(ask, (0, 0))
    here = [t for t in _see(number)[0] if t.menu == menu and t.role and t.rect and t.rect[0] <= x < t.rect[2] and t.rect[1] <= y < t.rect[3]] if number else []
    t = min(here, key=lambda t: (t.role == "document", (t.rect[2] - t.rect[0]) * (t.rect[3] - t.rect[1])), default=None)
    return (t.name, t.role, t.password) if t else None


# ── A picture of one window ───────────────────────────────
def snapshot(window):
    """(picture of only this window, where its corner is on the screen, points of the picture per point of the screen), or None"""
    from PIL import Image, ImageGrab

    def draw(d):
        from Xlib import X
        d.composite_query_version()
        w = _outermost(d, d.create_resource_object("window", window.hwnd))
        g = w.get_geometry()
        if g.depth not in (24, 32):
            return None
        kept = w.composite_name_window_pixmap()             # what the window looks like without the ones in front of it
        try:
            got = kept.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xFFFFFFFF)
        finally:
            kept.free()
        return Image.frombytes("RGB", (g.width, g.height), got.data, "raw", "BGRX"), (g.x, g.y), 1
    taken = _ask_x(draw, None) if window.pid else None      # the empty desktop has no picture of its own
    if taken or not _alone(window):
        return taken
    try:
        return ImageGrab.grab(tuple(window.rect), xdisplay=os.getenv("DISPLAY")).convert("RGB"), tuple(window.rect[:2]), 1
    except Exception:
        return None


def _alone(window) -> bool:
    """Is no part of another window in front of it?"""
    for w in _listed():
        if w.number == window.hwnd:
            return True
        if w.here and w.pid not in _own and _overlap(w.rect, window.rect):
            return False
    return not window.pid


# ── Mouse and keyboard ────────────────────────────────────
# hands.py names keys by their Windows numbers. Here they are the numbers X11 has for what is on a key
_KEYS = {13: 0xFF0D, 27: 0xFF1B, 9: 0xFF09, 32: 0x20, 8: 0xFF08, 46: 0xFFFF, 45: 0xFF63, 36: 0xFF50, 35: 0xFF57, 33: 0xFF55, 34: 0xFF56, 37: 0xFF51, 38: 0xFF52, 39: 0xFF53, 40: 0xFF54,
         17: 0xFFE3, 162: 0xFFE3, 16: 0xFFE1, 18: 0xFFE9, 91: 0xFFEB, **{111 + i: 0xFFBD + i for i in range(1, 13)}}
_SIGNS = {187: "+=", 189: "-", 188: ",", 190: ".", 191: "/", 186: ";", 222: "'", 219: "[", 221: "]", 220: "\\", 192: "`"}
_ON_A_US_KEYBOARD = {ch: start + i for start, row in ((10, "1234567890-="), (24, "qwertyuiop[]"), (38, "asdfghjkl;'`"), (51, "\\zxcvbnm,./")) for i, ch in enumerate(row)}
_SHIFT, _ALTGR, _CAPS = 0xFFE1, 0xFE03, 2


def _char(sym: int) -> str:
    return "\t" if sym == 0xFF09 else chr(sym) if 0x20 <= sym <= 0x7E or 0xA0 <= sym <= 0xFF else chr(sym - 0x1000000) if 0x1000100 <= sym <= 0x110FFFF else ""


def _sym(ch: str) -> int:
    return 0xFF09 if ch == "\t" else ord(ch) if ord(ch) <= 0xFF else 0x1000000 + ord(ch)


def _where(rows: dict, group: int) -> dict:
    """{letter: (key, 0 to 3: +1 with Shift, +2 with AltGr)} for one layout. rows: {key: what is on it}, as X11 tells it."""
    found = {}
    for level, at in enumerate((2 * group, 2 * group + 1, 4 + 2 * group, 5 + 2 * group)):
        for code, syms in rows.items():
            ch = _char(syms[at]) if at < len(syms) else ""
            if ch:
                found.setdefault(ch, (code, level))
    return found


def _key_of(rows: dict, sym: int) -> int:
    return next((code for code, syms in rows.items() if sym in syms), 0)


def _shortcut_key(rows: dict, code: int, group=0) -> int:
    """The key for one of the Windows numbers. For ctrl+c it is the key with a C on it, also when it writes Hindi or Russian letters now."""
    if code in _KEYS:
        return _key_of(rows, _KEYS[code])
    chars = _SIGNS.get(code) or chr(code).lower()
    for wanted in (lambda at: at[1] == 0, lambda at: True):
        for g in dict.fromkeys((group, 0, 1)):
            letters = _where(rows, g)
            for ch in chars:
                if ch in letters and wanted(letters[ch]):
                    return letters[ch][0]
    return _ON_A_US_KEYBOARD.get(chars[-1], 0)


def _rows(d) -> dict:
    first, last = d.display.info.min_keycode, d.display.info.max_keycode
    return {first + i: list(syms) for i, syms in enumerate(d.get_keyboard_mapping(first, last - first + 1))}


def _state(d) -> tuple:
    """(which layout is used now, is Caps Lock on)"""
    mask = d.screen().root.query_pointer().mask
    return mask >> 13 & 3, bool(mask & _CAPS)


def _lock(d, group: int, caps: bool):
    """Choose a layout and switch Caps Lock. python-xlib doesn't know this part of X11, so the two requests are written out here."""
    from Xlib.protocol import rq
    major = d.query_extension("XKEYBOARD").major_opcode

    class Use(rq.ReplyRequest):
        _request = rq.Struct(rq.Card8("opcode"), rq.Opcode(0), rq.RequestLength(), rq.Card16("major"), rq.Card16("minor"))
        _reply = rq.Struct(rq.ReplyCode(), rq.Card8("supported"), rq.Card16("sequence_number"), rq.ReplyLength(), rq.Card16("server_major"), rq.Card16("server_minor"), rq.Pad(20))

    class Lock(rq.Request):
        _request = rq.Struct(rq.Card8("opcode"), rq.Opcode(5), rq.RequestLength(), rq.Card16("device"), rq.Card8("affect"), rq.Card8("mods"), rq.Card8("lock_group"), rq.Card8("group"),
                             rq.Card8("affect_latches"), rq.Card8("latches"), rq.Pad(1), rq.Card8("latch_group"), rq.Int16("group_latch"))
    Use(display=d.display, opcode=major, major=1, minor=0)
    Lock(display=d.display, opcode=major, device=0x100, affect=_CAPS, mods=_CAPS * caps, lock_group=1, group=group, affect_latches=0, latches=0, latch_group=0, group_latch=0)
    d.sync()


# Letters that aren't on this keyboard (Hindi, an emoji, é) are put on keys that nothing is on, two on each, for as long as she types.
_typing = {"text": "", "at": 0, "letters": {}, "shift": 0, "altgr": 0, "before": None, "borrowed": set(), "until": 0.0}


def _places(rows: dict, borrowed, odd: list) -> tuple:
    """(the letters to put somewhere now, the keys for them, must a slow program first finish reading?). odd: letters that aren't on this keyboard."""
    empty = [code for code, syms in rows.items() if not any(syms)]
    lent = {code: [ch for ch in map(_char, rows[code]) if ch] for code in borrowed if any(rows.get(code, ()))}
    missing = [ch for ch in odd if not any(ch in on for on in lent.values())]
    if len(missing) <= 2 * len(empty):
        return missing, empty, False
    odd = odd[:2 * (len(empty) + len(lent))]                # not enough room: letters that aren't needed soon have to go
    keep = {code: on for code, on in lent.items() if set(on) <= set(odd)}
    return [ch for ch in odd if not any(ch in on for on in keep.values())], empty + [code for code in lent if code not in keep], bool(lent)


def _prepare(d, text: str):
    while d.pending_events():                               # news about the keyboard, for nobody
        d.next_event()
    rows, (group, caps), borrowed = _rows(d), _state(d), _typing["borrowed"]
    _typing["before"] = _typing["before"] or (group, caps)
    _typing.update(text=text, at=0, shift=_key_of(rows, _SHIFT), altgr=_key_of(rows, _ALTGR))
    wanted = [ch for ch in dict.fromkeys(text) if ch.isprintable() or ch in "\t\u200c\u200d\ufe0f"]
    own = {code: syms for code, syms in rows.items() if code not in borrowed}
    layouts = {g: {ch: at for ch, at in _where(own, g).items() if at[1] < 2 or _typing["altgr"]} for g in dict.fromkeys((min(group, 1), 0, 1))}
    best = max(layouts, key=lambda g: sum(ch in layouts[g] for ch in wanted))
    if (best, False) != (group, caps):
        _lock(d, best, False)
    missing, free, wait = _places(rows, borrowed, [ch for ch in wanted if ch not in layouts[best]])
    if wait:
        time.sleep(0.4)
    for n, code in enumerate(free[:(len(missing) + 1) // 2]):
        two = ([_sym(ch) for ch in missing[2 * n:2 * n + 2]] + [0])[:2]
        rows[code] = two * 2                                # the same in both layouts
        d.change_keyboard_mapping(code, [rows[code]])
        borrowed.add(code)
    if missing:
        d.sync()
        time.sleep(0.15)
    _typing["letters"] = {**_where({code: rows[code] for code in borrowed}, best), **layouts[best]}


def ready_to_type(text):
    """Before typing: Caps Lock off, the right layout, and a place for every letter that isn't on the keyboard."""
    _typing["until"] = 0.0
    _ask_x(lambda d: _prepare(d, text), None)


def letter(ch):
    """Type one character, whatever the keyboard looks like."""
    def push(d):
        from Xlib import X
        if ch not in _typing["letters"]:                    # there were too many for the empty keys: now the next ones
            rest = _typing["text"][_typing["at"]:]
            _prepare(d, rest[rest.index(ch):] if ch in rest else ch)
        _typing["at"] += 1
        if ch not in _typing["letters"]:
            return
        code, level = _typing["letters"][ch]
        keys = [*([_typing["shift"]] if level & 1 else []), *([_typing["altgr"]] if level & 2 else []), code]
        for k in keys:
            d.xtest_fake_input(X.KeyPress, k)
        for k in reversed(keys):
            d.xtest_fake_input(X.KeyRelease, k)
        d.sync()
    _ask_x(push, None)


def done_typing():
    """The keyboard as it was. The borrowed keys are emptied a little later: a slow program may still be reading what was on them."""
    before, _typing["before"] = _typing["before"], None

    def back(d):
        if before and before != _state(d):
            _lock(d, *before)
    _ask_x(back, None)
    if _typing["borrowed"]:
        _typing["until"] = until = time.time() + 3
        t = threading.Timer(3, _give_back, (until,))
        t.daemon = True
        t.start()


def _give_back(until):
    def ask(d):
        if _typing["until"] == until:                       # not when she is typing again
            for code in _typing["borrowed"]:
                d.change_keyboard_mapping(code, [[0, 0]])
            d.sync()
            _typing["borrowed"].clear()
    _ask_x(ask, None)


def key(code, up=False):
    def push(d):
        from Xlib import X
        real = _shortcut_key(_rows(d), code, _state(d)[0])
        if real:
            if code == 27:
                _esc["own"] = time.time() if up else time.time() + 60
            d.xtest_fake_input(X.KeyRelease if up else X.KeyPress, real)
            d.sync()
    _ask_x(push, None)


def cursor():
    def ask(d):
        p = d.screen().root.query_pointer()
        return p.root_x, p.root_y
    return _ask_x(ask, (0, 0))


def _fake(kind, detail=0, **where):
    def ask(d):
        from Xlib import X
        d.xtest_fake_input(getattr(X, kind), detail, **where)
        d.sync()
    _ask_x(ask, None)


def move_mouse(x, y):
    _fake("MotionNotify", x=int(x), y=int(y))


def mouse_button(down: bool, button="left", count=1):
    which = {"left": 1, "right": 3}[button]
    order = _ask_x(lambda d: list(d.get_pointer_mapping()), [])
    _fake("ButtonPress" if down else "ButtonRelease", order.index(which) + 1 if which in order else which)      # left-handed people swap them


def wheel(direction: str):
    which = {"up": 4, "down": 5, "left": 6, "right": 7}[direction]
    _fake("ButtonPress", which)
    _fake("ButtonRelease", which)


# X11 only tells which keys are down right now, so somebody has to look all the time while she works. Her own Esc doesn't count.
_esc = {"asked": 0.0, "pressed": False, "watching": False, "own": 0.0}


def _watch_escape():
    """On a line of its own, and told about every key, so that even a quick tap counts while she is busy."""
    codes = _ask_x(lambda d: [code for code, syms in _rows(d).items() if 0xFF1B in syms], [])
    d = None
    try:
        from Xlib import display
        from Xlib.ext import ge, xinput
        d = display.Display()
        with contextlib.suppress(Exception):            # without this, looking at the keys now and then must do
            d.xinput_query_version()
            d.screen().root.xinput_select_events([(xinput.AllMasterDevices, xinput.RawKeyPressMask)])
        while time.time() - _esc["asked"] < 5:
            down = d.query_keymap()
            hit = any(down[c // 8] >> c % 8 & 1 for c in codes)
            while d.pending_events():
                e = d.next_event()
                if e.type == ge.GenericEventCode and e.evtype == xinput.RawKeyPress:
                    hit |= int.from_bytes(e.data[6:10], sys.byteorder) in codes
            if hit and time.time() > _esc["own"] + 0.1:
                _esc["pressed"] = True
            select.select([d], [], [], 0.02)            # wakes up as soon as a key goes down
    except Exception as problem:
        print(f"[Angel] Esc: {type(problem).__name__}")
    finally:
        _esc["watching"] = False
        if d:
            with contextlib.suppress(Exception):
                d.close()


def escape_pressed() -> bool:
    """Has the user pressed Esc since the last time somebody asked?"""
    _esc["asked"] = time.time()
    if not _esc["watching"]:
        _esc["watching"] = True
        threading.Thread(target=_watch_escape, daemon=True).start()
    was, _esc["pressed"] = _esc["pressed"], False
    return was


forget_escape = escape_pressed
