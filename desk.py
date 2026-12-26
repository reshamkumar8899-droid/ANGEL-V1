"""Angel on a Mac and on Linux: opening apps, sound, volume keys, and where the windows are.
On Windows angel.py and hands.py do this themselves, and nothing here is used."""
import collections
import configparser
import glob
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

MAC = sys.platform == "darwin"
NAME = "Mac" if MAC else "Linux computer"
HOME = os.path.expanduser("~")
WAYLAND = not MAC and (os.getenv("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(os.getenv("WAYLAND_DISPLAY")))
OVERLAY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay")
Window = collections.namedtuple("Window", "hwnd rect program")

# What people call it -> what it is called here
ALSO = {
    "notepad": ("textedit",), "calc": ("calculator",), "file explorer": ("finder",), "explorer": ("finder",), "files": ("finder",),
    "my files": ("finder",), "task manager": ("activity monitor",), "cmd": ("terminal",), "command prompt": ("terminal",),
    "settings": ("system settings", "system preferences"), "word": ("microsoft word",), "ms word": ("microsoft word",), "excel": ("microsoft excel",),
} if MAC else {
    "notepad": ("text editor", "gnome-text-editor", "gedit", "kate", "kwrite", "mousepad", "xed", "pluma", "featherpad"),
    "text editor": ("gnome-text-editor", "gedit", "kate", "kwrite", "mousepad", "xed", "pluma", "featherpad"),
    "file manager": ("files", "nautilus", "dolphin", "thunar", "nemo", "caja", "pcmanfm", "pcmanfm qt"), "calculator": ("gnome calculator", "gnome-calculator", "kcalc", "galculator"),
    "calc": ("calculator", "gnome calculator", "gnome-calculator", "kcalc", "galculator"), "file explorer": ("files", "nautilus", "dolphin", "thunar", "nemo"),
    "explorer": ("files", "nautilus", "dolphin", "thunar", "nemo"), "my files": ("files", "nautilus", "dolphin", "thunar", "nemo"),
    "files": ("nautilus", "dolphin", "thunar", "thunar file manager", "nemo"), "task manager": ("system monitor", "ksysguard", "plasma system monitor"),
    "terminal": ("gnome terminal", "console", "ptyxis", "konsole", "xfce terminal", "xterm"), "cmd": ("terminal", "console", "ptyxis", "konsole", "xterm"),
    "command prompt": ("terminal", "console", "ptyxis", "konsole", "xterm"), "settings": ("system settings", "settings manager"),
    "word": ("libreoffice writer",), "excel": ("libreoffice calc",), "paint": ("drawing", "kolourpaint", "pinta"),
    "chrome": ("google chrome", "chromium", "chromium web browser"),
}


def folder(name: str) -> str:
    """"Desktop", "Downloads"...: where it is. On Linux it has a name in the language of the user ("Schreibtisch"), and this file says which."""
    try:
        with open(os.path.join(os.getenv("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "user-dirs.dirs"), encoding="utf-8") as f:
            said = re.search(rf'^XDG_{name.removesuffix("s").upper()}S?_DIR="([^"]+)"', f.read(), re.M)
        if said and os.path.isdir(path := said[1].replace("$HOME", HOME)):
            return path.rstrip("/")
    except (OSError, UnicodeDecodeError):
        pass
    return os.path.join(HOME, name)


PLACES = {"downloads": folder("Downloads"), "documents": folder("Documents"), "pictures": folder("Pictures"),
          "recycle bin": os.path.join(HOME, ".Trash") if MAC else "trash:///", "trash": os.path.join(HOME, ".Trash") if MAC else "trash:///"}


def _run(*args, timeout=5, **more) -> str:
    """What a small system program says, or '' when it isn't there or doesn't work."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout, **more)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _start(args, **more):
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, **more)


# ── Apps ──────────────────────────────────────────────────
def app_map(windows: dict) -> dict:
    """Websites are the same everywhere. Programs are looked up among the installed ones."""
    return {**{n: t for n, t in windows.items() if t.startswith("http")}, **PLACES, "spotify": "https://open.spotify.com", "discord": "https://discord.com/app"}


def _desktop_file(path: str) -> dict:
    entry = configparser.RawConfigParser(strict=False, delimiters=("=",))
    entry.optionxform = str
    try:
        entry.read(path, encoding="utf-8")
        return dict(entry["Desktop Entry"])
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return {}


def app_folders() -> list:
    """Where Linux keeps what it knows about the installed programs"""
    data = os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [os.path.join(d, "applications") for d in (*data.split(":"), "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop",
                                                     os.path.join(HOME, ".local/share/flatpak/exports/share"), os.path.join(HOME, ".local/share")) if d]


def installed(folders=None) -> dict:
    """{'text editor': what to start}"""
    found = {}
    if MAC:
        for folder in folders or ("/System/Applications", "/System/Applications/Utilities", "/System/Library/CoreServices/Finder.app", "/Applications",
                                  "/Applications/Utilities", os.path.join(HOME, "Applications")):
            for path in [folder] if folder.endswith(".app") else sorted(glob.glob(os.path.join(folder, "*.app")) + glob.glob(os.path.join(folder, "*", "*.app"))):
                found[os.path.basename(path)[:-4].lower()] = path
        return found
    for folder in app_folders() if folders is None else folders:
        for path in sorted(glob.glob(os.path.join(folder, "**", "*.desktop"), recursive=True)):
            entry = _desktop_file(path)
            if entry.get("Type", "Application") != "Application" or not entry.get("Exec") or "true" in (entry.get("NoDisplay", "").lower(), entry.get("Hidden", "").lower()):
                continue
            found[entry.get("Name", "").strip().lower()] = path
            other = re.sub(r"[-_]", " ", os.path.basename(path)[:-8].split(".")[-1]).lower()        # org.gnome.gedit.desktop -> gedit
            found.setdefault(other, path)
    found.pop("", None)
    return found


def terminal(command: list) -> list:
    """How to start a program in a new terminal window on Linux, or []."""
    for name, flag in (("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("ptyxis", "--"), ("kgx", "--"), ("konsole", "-e"), ("xfce4-terminal", "-x"), ("kitty", ""), ("alacritty", "-e"), ("xterm", "-e")):
        exe = shutil.which(name)
        if exe:
            return [exe, *([flag] if flag else []), *command]
    return []


# Pages of the settings: open "settings:bluetooth"
_PAGES = ({"bluetooth": "BluetoothSettings", "wifi": "wifi-settings-extension", "network": "Network-Settings.extension", "display": "Displays-Settings.extension",
           "appearance": "Appearance-Settings.extension", "wallpaper": "Wallpaper-Settings.extension", "battery": "Battery-Settings.extension", "sound": "Sound-Settings.extension",
           "notifications": "Notifications-Settings.extension", "keyboard": "Keyboard-Settings.extension", "mouse": "Mouse-Settings.extension", "trackpad": "Trackpad-Settings.extension",
           "focus": "Focus-Settings.extension", "privacy": "settings.PrivacySecurity.extension", "language": "Localization-Settings.extension", "updates": "Software-Update-Settings.extension",
           "storage": "settings.Storage", "about": "SystemProfiler.AboutExtension", "printers": "Print-Scan-Settings.extension", "date": "Date-Time-Settings.extension"} if MAC else
          # GNOME, KDE, Cinnamon, XFCE
          {"bluetooth": ("bluetooth", "kcm_bluetooth", "blueberry", "blueman-manager"), "wifi": ("wifi", "kcm_networkmanagement", "network", "nm-connection-editor"),
           "network": ("network", "kcm_networkmanagement", "network", "nm-connection-editor"), "display": ("display", "kcm_kscreen", "display", "xfce4-display-settings"),
           "appearance": ("background", "kcm_lookandfeel", "themes", "xfce4-appearance-settings"), "wallpaper": ("background", "kcm_wallpaper", "backgrounds", "xfdesktop-settings"),
           "battery": ("power", "kcm_powerdevilprofilesconfig", "power", "xfce4-power-manager-settings"), "sound": ("sound", "kcm_pulseaudio", "sound", "pavucontrol"),
           "notifications": ("notifications", "kcm_notifications", "notifications", "xfce4-notifyd-config"), "keyboard": ("keyboard", "kcm_keyboard", "keyboard", "xfce4-keyboard-settings"),
           "mouse": ("mouse", "kcm_mouse", "mouse", "xfce4-mouse-settings"), "printers": ("printers", "kcm_printer_manager", "", "system-config-printer"),
           "date": ("system", "kcm_clock", "calendar", "time-admin"), "language": ("system", "kcm_regionandlang", "", ""), "about": ("system", "kcm_about-distro", "info", "xfce4-about"),
           "privacy": ("privacy", "", "privacy", ""), "updates": ("system", "", "", "")})


def _settings(page: str) -> list:
    """How to open a page of the settings, or the settings themselves when there is no such page"""
    if MAC:
        return ["open", "x-apple.systempreferences:" + ("com.apple." + _PAGES[page] if page in _PAGES else "")]
    gnome, kde, cinnamon, other = _PAGES.get(page, ("", "", "", ""))
    for exe, name in (("gnome-control-center", gnome), ("systemsettings", kde), ("systemsettings5", kde), ("cinnamon-settings", cinnamon)):
        if shutil.which(exe):
            return [exe, *([name] if name else [])]
    return [next((exe for exe in (other, "xfce4-settings-manager", "mate-control-center", "lxqt-config") if exe and shutil.which(exe)), "")]


def launch(target: str):
    """Open an app, folder or web address, WITHOUT a shell: text can never be run as a command."""
    if re.fullmatch(r"settings:[a-z-]*", target):
        opener = _settings(target[9:])
    elif re.match(r"(?:https?|spotify|discord|trash):", target):
        opener = ["open", target] if MAC else ["xdg-open", target]
        kind = target.split(":")[0]
        if not MAC and kind in ("spotify", "discord") and not _run("xdg-mime", "query", "default", "x-scheme-handler/" + kind):       # xdg-open would say nothing
            raise OSError("it isn't on this computer")
    elif target.endswith(".desktop"):
        entry = _desktop_file(target)
        opener = [re.sub("%%", "%", a) for a in shlex.split(entry.get("Exec", "")) if not re.fullmatch(r"%[a-zA-Z]", a)]
        if entry.get("Terminal", "").lower() == "true":
            opener = terminal(opener)
    elif os.path.isabs(target) and os.path.exists(target):
        opener = ["open", target] if MAC else ["xdg-open", target]
    else:
        raise OSError("it isn't on this computer")
    if not opener or not opener[0] or not shutil.which(opener[0]):
        raise OSError("this computer has nothing to open it with")
    if MAC:                                     # "open" says at once whether it worked
        p = subprocess.Popen(opener, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if p.wait(3):
                raise OSError("it didn't open")
        except subprocess.TimeoutExpired:       # a slow start: it is on its way
            pass
    else:
        _start(opener)


# ── Volume, music, pictures of the screen ─────────────────
def _tell_players(what: str) -> bool:
    if MAC:
        verb = {"playpause": "playpause", "nexttrack": "next track", "prevtrack": "previous track", "stop": "pause"}[what]
        for app in ("Spotify", "Music"):
            if _run("pgrep", "-x", app):
                _run("osascript", "-e", f'tell application "{app}" to {verb}', timeout=20)     # the Mac asks once if she may
                return True
        return False
    verb = {"playpause": "PlayPause", "nexttrack": "Next", "prevtrack": "Previous", "stop": "Stop"}[what]
    names = re.findall(r"org\.mpris\.MediaPlayer2\.[\w.-]+", _run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
                                                             "--method", "org.freedesktop.DBus.ListNames"))
    for name in names[:1]:
        _run("gdbus", "call", "--session", "--dest", name, "--object-path", "/org/mpris/MediaPlayer2", "--method", "org.mpris.MediaPlayer2.Player." + verb)
    return bool(names)


def press(key: str, times=1):
    """The volume and music keys of a keyboard."""
    if not key.startswith("volume"):
        if not _tell_players(key):
            raise OSError("no music player is open")
        return
    if MAC:
        how = ("set volume output muted (not (output muted of (get volume settings)))" if key == "volumemute" else
               f"set volume output volume ((output volume of (get volume settings)) {'+' if key == 'volumeup' else '-'} {2 * times})")
        done = subprocess.run(["osascript", "-e", how], capture_output=True, timeout=10).returncode == 0
    else:
        by, sign = f"{2 * times}%", "+" if key == "volumeup" else "-"
        ways = ((["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], ["amixer", "-q", "set", "Master", "toggle"])
                if key == "volumemute" else
                (["wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", by + sign], ["pactl", "set-sink-volume", "@DEFAULT_SINK@", sign + by], ["amixer", "-q", "set", "Master", by + sign]))
        done = any(shutil.which(w[0]) and subprocess.run(w, capture_output=True, timeout=10).returncode == 0 for w in ways)
    if not done:
        raise OSError("I can't reach the volume of this computer")


def screenshot(path: str):
    ways = [["screencapture", "-x", path]] if MAC else [["gnome-screenshot", "-f", path], ["spectacle", "-b", "-n", "-o", path], ["grim", path], ["scrot", path], ["import", "-window", "root", path]]
    for way in ways:
        if shutil.which(way[0]):
            _run(*way, timeout=20)
            if os.path.isfile(path):
                return
    if not MAC and not WAYLAND:
        from PIL import ImageGrab
        ImageGrab.grab(xdisplay=os.getenv("DISPLAY")).save(path)
        return
    raise OSError("this computer didn't let me take one")


# ── Her voice ─────────────────────────────────────────────
def has_speaker() -> bool:
    if MAC or os.getenv("PULSE_SERVER"):
        return True
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            return "no soundcards" not in f.read()
    except OSError:
        return False


def _until(args, stop, text=None) -> bool:
    """Run a program that makes sound, and end it as soon as stop() says so."""
    p = subprocess.Popen(args, stdin=subprocess.PIPE if text is not None else subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if text is not None:
        try:
            p.stdin.write(text.encode())
            p.stdin.close()
        except OSError:
            pass
    until = time.time() + 180
    while p.poll() is None:
        if stop() or time.time() > until:
            p.kill()
            p.wait()
            return True
        time.sleep(0.03)
    return p.returncode == 0


def _voice(speed=1.0, loud=1.0) -> list:
    if MAC:
        return ["say", "-r", str(round(180 * speed)), "-f", "-"]
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    return [exe, "-v", "en+f3", "-s", str(round(165 * speed)), "-a", str(round(100 * loud)), "--stdin"] if exe else []


def has_voice() -> bool:
    return bool(_voice())


def say(text: str, stop, speed=1.0, loud=1.0) -> bool:
    """The voice of the computer itself: works without internet."""
    return _until(_voice(speed, loud), stop, (f"[[volm {loud:.2f}]] " if MAC and loud < 1 else "") + text)


def play(path: str, stop, loud=1.0):
    percent = str(round(100 * loud))
    for way in (["afplay", "-v", f"{loud:.2f}"], ["mpg123", "-q", "-f", str(round(32768 * loud))], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", percent],
                ["mpv", "--no-video", "--really-quiet", f"--volume={percent}"], ["gst-play-1.0", "-q", f"--volume={loud:.2f}"]):
        if shutil.which(way[0]):
            if _until([*way, path], stop):
                return
    raise OSError("nothing here can play sound")


# ── The user and the windows ──────────────────────────────
_x_lock, _x = threading.RLock(), {"display": None, "failed": 0.0}


def _display():
    """The connection to the Linux screen (X11, which is also there under Wayland for older programs)."""
    if _x["display"] is None:
        if time.time() - _x["failed"] < 30:
            raise OSError("no screen")
        try:
            from Xlib import display
            _x["display"] = display.Display()
            _x["display"].set_error_handler(lambda *_: None)        # a window that has just closed is no news
        except Exception as e:
            _x["failed"] = time.time()
            raise OSError("no screen") from e
    return _x["display"]


def _ask_x(ask, otherwise):
    with _x_lock:
        try:
            return ask(_display())
        except Exception:
            return otherwise


def _value(d, window, name):
    from Xlib import X
    got = window.get_full_property(d.intern_atom(name), X.AnyPropertyType)
    return list(got.value) if got else []


def _x_windows(d) -> list:
    from Xlib import error
    root, found = d.screen().root, []
    now = (_value(d, root, "_NET_CURRENT_DESKTOP") or [None])[0]
    order = _value(d, root, "_NET_CLIENT_LIST_STACKING") or _value(d, root, "_NET_CLIENT_LIST")
    skip = {d.intern_atom("_NET_WM_WINDOW_TYPE_" + t) for t in ("DOCK", "DESKTOP", "SPLASH", "NOTIFICATION", "TOOLTIP")}
    hidden, full = d.intern_atom("_NET_WM_STATE_HIDDEN"), d.intern_atom("_NET_WM_STATE_FULLSCREEN")
    front = (_value(d, root, "_NET_ACTIVE_WINDOW") or [0])[0]
    for number in reversed(order):              # the front one first
        try:
            w = d.create_resource_object("window", number)
            state, on = _value(d, w, "_NET_WM_STATE"), (_value(d, w, "_NET_WM_DESKTOP") or [None])[0]
            if hidden in state or skip & set(_value(d, w, "_NET_WM_WINDOW_TYPE")) or None not in (on, now) and on not in (now, 0xFFFFFFFF):
                continue
            size, at = w.get_geometry(), root.translate_coords(w, 0, 0)
            x, y = at.x, at.y
            left, right, top, bottom = (_value(d, w, "_NET_FRAME_EXTENTS") + [0] * 4)[:4]
            sl, sr, st, sb = (_value(d, w, "_GTK_FRAME_EXTENTS") + [0] * 4)[:4]        # the shadow that GTK draws itself
            rect = (x - left + sl, y - top + st, x + size.width + right - sr, y + size.height + bottom - sb)
            found.append((Window(number, rect, ""), (_value(d, w, "_NET_WM_PID") or [0])[0], full in state, number == front))
        except (error.XError, AttributeError):
            continue
    return found


def _mac_windows() -> list:
    import Quartz
    listed = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID) or []
    found = []
    screens = [Quartz.CGDisplayBounds(i) for i in (Quartz.CGGetActiveDisplayList(8, None, None)[1] or ())]
    for w in listed:
        if w.get("kCGWindowLayer", 1) != 0 or w.get("kCGWindowAlpha", 1) == 0:
            continue
        b = w["kCGWindowBounds"]
        x, y, wide, high = (int(b[k]) for k in ("X", "Y", "Width", "Height"))
        full = any(x <= s.origin.x and y <= s.origin.y and wide >= s.size.width and high >= s.size.height for s in screens)
        found.append((Window(int(w["kCGWindowNumber"]), (x, y, x + wide, y + high), str(w.get("kCGWindowOwnerName", "")).lower()), int(w.get("kCGWindowOwnerPID", 0)), full, not found))
    return found


def _all_windows() -> list:
    if not MAC:
        return _ask_x(_x_windows, [])
    try:
        return _mac_windows()
    except Exception:
        return []


def windows(skip=()) -> list:
    """The windows that can be seen, the front one first."""
    return [w for w, pid, *_ in _all_windows() if pid not in skip and w.rect[2] - w.rect[0] > 120 and w.rect[3] - w.rect[1] > 80]


def no_taskbar(number: int, own=()):
    """Linux: her window is as big as the screen, and has no place in the taskbar, in Alt+Tab or among the windows of an overview."""
    def ask(d):
        from Xlib import X
        from Xlib.protocol import event
        w, root = d.create_resource_object("window", number), d.screen().root
        if not set(_value(d, w, "_NET_WM_PID")) & set(own):
            return True
        state = {d.get_atom_name(a) for a in _value(d, w, "_NET_WM_STATE")}
        for add, one, two in ((1, "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"), (1, "_KDE_NET_WM_STATE_SKIP_SWITCHER", ""), (0, "_NET_WM_STATE_DEMANDS_ATTENTION", "")):
            wish = event.ClientMessage(window=w, client_type=d.intern_atom("_NET_WM_STATE"), data=(32, [add, d.intern_atom(one), d.intern_atom(two) if two else 0, 2, 0]))
            root.send_event(wish, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.flush()
        return "_NET_WM_STATE_SKIP_TASKBAR" in state and "_NET_WM_STATE_DEMANDS_ATTENTION" not in state
    for _ in range(8):                          # the window manager may not know the window yet
        if _ask_x(ask, True):
            return
        time.sleep(0.4)


def keyboard_back(skip=()):
    """Mac and Linux: a window that lets go of the keyboard gives it to nobody. So it goes to the front one of the others."""
    def give(d):
        from Xlib import X
        from Xlib.protocol import event
        def is_she(w, pid):                         # her settings are a normal window
            return pid in skip and bytes(_value(d, d.create_resource_object("window", w.hwnd), "_NET_WM_NAME")) == b"Angel"
        window = next((w.hwnd for w, pid, *_ in _x_windows(d) if not is_she(w, pid)), None)
        if window:
            root = d.screen().root
            wish = event.ClientMessage(window=d.create_resource_object("window", window), client_type=d.intern_atom("_NET_ACTIVE_WINDOW"), data=(32, [2, X.CurrentTime, 0, 0, 0]))
            root.send_event(wish, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            d.flush()
    if not MAC:
        return _ask_x(give, None)
    try:
        from AppKit import NSRunningApplication
        front = next((pid for _, pid, *_ in _all_windows()), 0)
        if front in skip:                           # her settings
            return
        program = NSRunningApplication.runningApplicationWithProcessIdentifier_(front) if front else next(iter(NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.finder")), None)
        if program:
            program.activateWithOptions_(2)
    except Exception as e:
        print(f"[Angel] Keyboard: {type(e).__name__}")


def in_game(skip=()) -> bool:
    """Is a game or something in full screen in front?"""
    for w, pid, full, front in _all_windows():
        if pid in skip or not front:
            continue
        name = w.program
        if not name and pid:
            try:
                import psutil
                name = psutil.Process(pid).name().lower()
            except Exception:
                name = ""
        return full or bool(re.match(r"java\b|minecraft|roblox", name))
    return False


def idle() -> float:
    """Seconds since the user touched the mouse or keyboard. 0 when this computer doesn't tell."""
    if MAC:
        try:
            import Quartz
            return float(Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateCombinedSessionState, 0xFFFFFFFF))
        except Exception:
            return 0.0
    if WAYLAND:
        m = re.search(r"(\d+),?\)", _run("gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                                     "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"))
        return int(m[1]) / 1000 if m else 0.0

    def ask(d):
        from Xlib.ext import screensaver  # noqa: F401
        return d.screen().root.screensaver_query_info().idle / 1000
    return _ask_x(ask, 0.0)


def locked() -> bool:
    if MAC:
        try:
            import Quartz
            return bool((Quartz.CGSessionCopyCurrentDictionary() or {}).get("CGSSessionScreenIsLocked"))
        except Exception:
            return False
    return bool(os.getenv("XDG_SESSION_ID")) and _run("loginctl", "show-session", os.environ["XDG_SESSION_ID"], "-p", "LockedHint", "--value") == "yes"


TALK_KEY = "Control+Option" if MAC else "" if WAYLAND else "Ctrl+Space"


def talk_held() -> bool:
    """Is the talk key down? (Ctrl+Space changes the language on a Mac, so there it is Control+Option.)"""
    if MAC:
        import Quartz
        keys = Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateCombinedSessionState)
        both = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate
        return keys & (both | Quartz.kCGEventFlagMaskCommand | Quartz.kCGEventFlagMaskShift) == both

    def ask(d):
        from Xlib import XK
        keys = d.query_keymap()
        down = lambda name: (lambda code: bool(keys[code // 8] & 1 << code % 8))(d.keysym_to_keycode(XK.string_to_keysym(name)))  # noqa: E731
        return down("space") and (down("Control_L") or down("Control_R"))
    return _ask_x(ask, False)


def home() -> tuple:
    """(country, language) of this computer: ('PK', 'en')"""
    m = re.match(r"([a-z]{2})[_-](?:\w{4}[_-])?([A-Z]{2})", _run("defaults", "read", "-g", "AppleLocale") if MAC else os.getenv("LC_ALL") or os.getenv("LANG") or "")
    return (m[2], m[1]) if m else ("", "")


class NoHands:
    """When a part of her hands is missing on this computer. This keeps "stop" and the questions working."""
    stopping = changed = moved = False
    early = None
    note = ""

    def check(self): pass

    def playing(self): return False


# ── Her desktop window ────────────────────────────────────
def electron() -> str:
    return os.path.join(OVERLAY, "node_modules", "electron", "dist", *(("Electron.app", "Contents", "MacOS", "Electron") if MAC else ("electron.exe",) if os.name == "nt" else ("electron",)))


def _name_her(info: str):
    """The Mac lists her window under this name, instead of "Electron"."""
    import plistlib
    try:
        with open(info, "rb") as f:
            told = plistlib.load(f)
        with open(info, "wb") as f:
            plistlib.dump({**told, "CFBundleName": "Angel", "CFBundleDisplayName": "Angel"}, f)
    except (OSError, ValueError):               # not a Mac
        pass


def get_electron(say=print):
    """Download the program that shows her on the desktop, checked against the list its makers publish. The same on every system."""
    import json
    from update import fetch
    with open(os.path.join(OVERLAY, "package-lock.json"), encoding="utf-8") as f:
        version = json.load(f)["packages"]["node_modules/electron"]["version"]
    dist = os.path.join(OVERLAY, "node_modules", "electron", "dist")
    try:
        with open(os.path.join(dist, "version"), encoding="utf-8") as f:
            if f.read().strip().lstrip("v") == version and os.path.exists(electron()):
                return
    except OSError:
        pass
    chip = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    name, place = f"electron-v{version}-{'darwin' if MAC else 'win32' if os.name == 'nt' else 'linux'}-{chip}.zip", f"https://github.com/electron/electron/releases/download/v{version}/"
    say("Step 2 of 2: her place on your desktop (about 130 MB)...")
    with urllib.request.urlopen(place + "SHASUMS256.txt", timeout=60) as r:
        want = next(line.split()[0] for line in r.read().decode().splitlines() if line.endswith("*" + name))
    new, file = dist + ".new", dist + ".zip"
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    try:
        fetch(place + name, file, want)         # goes on where a broken download stopped, also the next time
        with zipfile.ZipFile(file) as z:        # links and "may be run" marks too, which extractall forgets
            for item in z.infolist():
                path, mode = z.extract(item, new), item.external_attr >> 16
                if stat.S_ISLNK(mode):
                    with open(path, encoding="utf-8") as f:
                        to = f.read()
                    os.remove(path)
                    os.symlink(to, path)
                elif mode and not item.is_dir():
                    os.chmod(path, mode & 0o755)
        _name_her(os.path.join(new, "Electron.app", "Contents", "Info.plist"))
        box = os.path.join(dist, "chrome-sandbox")
        if os.name != "nt" and os.path.exists(box) and os.stat(box).st_uid == 0 and os.stat(box).st_mode & stat.S_ISUID:
            os.replace(box, os.path.join(new, "chrome-sandbox"))        # Linux allowed this one already: no password for an update
        shutil.rmtree(dist, ignore_errors=True)
        os.replace(new, dist)
    finally:
        shutil.rmtree(new, ignore_errors=True)
        if os.path.exists(file):
            os.remove(file)


def boxed() -> bool:
    """Can her window run locked in, the way browsers do? Some Linux versions need a permission for that first."""
    if MAC:
        return True
    try:
        box = os.path.join(os.path.dirname(os.path.realpath(electron())), "chrome-sandbox")
        s = os.stat(box)
        if s.st_uid == 0 and s.st_mode & stat.S_ISUID and not re.search(r"\s", box):       # Chromium cuts this path at a space
            return True
    except OSError:
        pass
    try:
        return subprocess.run(["unshare", "--user", "--map-root-user", "--net", "true"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def overlay() -> tuple:
    """(command, environment) for her window, or (None, None)."""
    if not os.path.exists(electron()):
        return None, None
    if not boxed():
        print("[Angel] Your Linux doesn't let my desktop window start yet. Run the installer again and allow it (it can't work in a folder with a space in its name). For now I open in your browser.")
        return None, None
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ELECTRON_", "VSCODE_"))}
    if WAYLAND:
        env["ANGEL_SHAPE"] = "1"
    return [electron(), *([] if MAC else ["--ozone-platform=x11", "--enable-transparent-visuals"]), OVERLAY], env


def _owner(port: int, to: int):
    """True when the program at this end of a connection on this computer belongs to the user, False when it is somebody else's, None when nobody can tell"""
    if sys.platform.startswith("linux"):
        with open("/proc/net/tcp", encoding="ascii") as f:
            for line in f:
                part = line.split()
                if part[1:3] == [f"0100007F:{port:04X}", f"0100007F:{to:04X}"]:
                    return int(part[7]) == os.getuid()
        return None
    if MAC:                                     # lsof only shows the user's own programs
        out = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-u", str(os.getuid()), f"-iTCP@127.0.0.1:{port}", "-Fpn"], capture_output=True, text=True, timeout=8)
        return True if f":{port}->" in out.stdout else None if out.stderr.strip() else False
    import ctypes
    import psutil
    mine, its = ctypes.c_ulong(), ctypes.c_ulong()
    pid = next((c.pid for c in psutil.net_connections("tcp4") if c.laddr and c.raddr and (c.laddr.port, c.raddr.port) == (port, to) and c.pid), 0)
    session = ctypes.windll.kernel32.ProcessIdToSessionId
    if not pid or not session(os.getpid(), ctypes.byref(mine)) or not session(pid, ctypes.byref(its)):
        return None
    return mine.value == its.value              # everybody who is signed in has a session of their own


def ours(port: int, to: int) -> bool:
    """Is it the user who connects to her? On a computer that several people use at once, everybody can reach 127.0.0.1."""
    for _ in range(2):
        try:
            answer = _owner(port, to)
        except Exception as e:                  # no way to tell here: better she works
            print(f"[Angel] Who is connecting: {type(e).__name__}")
            return True
        if answer:
            return True
        time.sleep(0.15)                        # the list can be a moment behind
    return answer is None


if __name__ == "__main__":
    if sys.argv[1:] == ["electron"]:
        try:
            get_electron()
        except Exception as e:
            print(f"Download: {type(e).__name__}: {str(e)[:200]}")
            sys.exit(not os.path.exists(electron()))        # an older one still works
    elif sys.argv[1:] == ["boxed"]:
        sys.exit(not boxed())
