"""How she starts: one Angel at a time, her log, a message when something is wrong, her shortcuts, and starting together with the computer.
Only what Python itself brings is used here (and comtypes for shortcuts), because this also runs before anything else is there. "python starting.py settle" is for the installers."""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

NT, MAC = os.name == "nt", sys.platform == "darwin"
HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
LOG = os.path.join(HERE, "angel.log")
LOG_SIZE = 1_000_000
PORT = 7773                                     # "she is here": a second start talks to the first one through it
BUSY = 3                                        # how angel.py ends when another program has her place
KEY = hashlib.sha256(os.path.normcase(os.path.realpath(HERE)).encode("utf-8", "replace")).hexdigest()[:12]      # this Angel, not one in another folder
APP_ID = "io.github.angel-desktop"
WINDOWS_ID = "ANGEL.Desktop"                    # her windows say the same (overlay/main.js), so the taskbar knows whose they are
PYTHON = os.path.join(HERE, ".venv", *(("Scripts", "python.exe") if NT else ("bin", "python")))
QUIET = {"creationflags": 0x08000000} if NT else {}         # no black window


# ── Her log ───────────────────────────────────────────────
_log_lock = threading.RLock()                    # Python can clean up something in the middle of this, and that may print too
_last = "", 0.0                                 # the newest line, and when


KEYS = {}               # the keys from .env. They aren't in os.environ, because every program she opens gets a copy of that


def clean(line: str) -> str:
    """Without keys, and without the name of the user in a path"""
    for name, value in [*os.environ.items(), *KEYS.items()]:
        if len(value) > 7 and re.search(r"KEY|TOKEN|SECRET|PASSW", name.upper()):
            line = line.replace(value, "***")
    line = re.sub(r"\b(?:sk|xai|gsk|AIza)[-_\w]{12,}", "***", line)
    return re.sub(re.escape(HOME), lambda _: "~", line, flags=re.I) if len(HOME) > 3 else line


def log(text: str):
    """Add lines with the date to angel.log. It stays small: the older half is in angel.old.log."""
    global _last
    with _log_lock:
        if text == _last[0] and time.time() - _last[1] < 3600:      # the same again and again would push everything else out
            return
        _last = text, time.time()
    now = time.strftime("%Y-%m-%d %H:%M:%S ")
    lines = "".join(now + clean(line.rstrip()) + "\n" for line in str(text).splitlines() if line.strip(" =\r"))
    with _log_lock:
        try:
            if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_SIZE:
                os.replace(LOG, os.path.join(HERE, "angel.old.log"))
        except OSError:                         # somebody is reading it: next time
            pass
        try:
            with open(LOG, "a", encoding="utf-8", errors="replace", opener=lambda path, how: os.open(path, how, 0o600)) as f:      # nobody else on this computer reads it
                f.write(lines)
        except OSError:
            pass


class Prints:
    """What she prints goes to her log, and to the console when there is one."""
    encoding, errors, closed = "utf-8", "replace", False

    def __init__(self, console):
        self.console, self._rest, self._lock = console, "", threading.RLock()

    def write(self, text):
        if self.console:
            try:
                self.console.write(text)
            except (OSError, ValueError):       # the console was closed
                self.console = None
        with self._lock:
            *lines, self._rest = (self._rest + text).split("\n")
        for line in lines:
            log(re.sub(r"^\[Angel\] ", "", line))
        return len(text)

    def flush(self):
        try:
            if self.console:
                self.console.flush()
        except (OSError, ValueError):
            self.console = None

    def isatty(self):
        try:
            return bool(self.console and self.console.isatty())
        except (OSError, ValueError):
            return False

    def fileno(self):
        if not self.console:
            raise OSError("no console")
        return self.console.fileno()

    def reconfigure(self, **how):
        if hasattr(self.console, "reconfigure"):
            self.console.reconfigure(**how)


def problem(e: BaseException) -> str:
    """An error for the log. What it says is only kept when it can't hold words of the user."""
    safe = (OSError, ImportError, AttributeError, NameError, TypeError, MemoryError, RuntimeError)
    return f"{type(e).__name__}: {str(e)[:200]}" if isinstance(e, safe) else type(e).__name__


def _trace(kind, e, tb, where=""):
    steps = []
    while tb:
        code = tb.tb_frame.f_code
        steps.append(f"{os.path.basename(code.co_filename)}:{tb.tb_lineno} {code.co_name}")
        tb = tb.tb_next
    print(f"[Angel] Problem{where}: {problem(e) if e else kind.__name__} ({' > '.join(steps[-8:])})")


def log_prints():
    """From now on everything she prints is kept in her log too, also when there is no console at all."""
    sys.stdout, sys.stderr = Prints(sys.stdout), Prints(sys.stderr)
    sys.stdout.reconfigure(errors="replace")    # Hindi must not stop her in an old console
    sys.stderr.reconfigure(errors="replace")
    sys.excepthook = lambda kind, e, tb: _trace(kind, e, tb)
    threading.excepthook = lambda a: a.exc_type is SystemExit or _trace(a.exc_type, a.exc_value, a.exc_traceback, f" in {a.thread.name if a.thread else '?'}")


def console() -> bool:
    """Is there a window with her text, which also ends her when it is closed?"""
    if NT:
        import ctypes
        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    try:
        return bool(sys.stdout and sys.stdout.isatty())
    except (OSError, ValueError):
        return False


def real_output():
    """Without a console the three places for text (in, out, errors) can hold numbers that mean nothing any more. Every program she starts gets a copy of them,
    and copying a wrong one fails (WinError 6 or 50): then she couldn't restart or change into a new version. From now on they lead nowhere, but they are real."""
    if not NT or console():
        return
    import ctypes
    import msvcrt
    put = ctypes.WinDLL("kernel32").SetStdHandle
    put.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    for which in (-10, -11, -12):
        put(which & 0xffffffff, msvcrt.get_osfhandle(os.open(os.devnull, os.O_RDWR)))       # stays open as long as she runs


# ── One Angel at a time ───────────────────────────────────
def take_place(port=PORT):
    """The sign that she is here. Raises OSError when it is taken."""
    here = socket.socket()
    try:
        if not NT:                              # there a place stays taken for a minute without this. On Windows it would let two programs share it
            here.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        here.bind(("127.0.0.1", port))
        here.listen(8)
    except OSError:
        here.close()
        raise
    return here


def answer_knocks(here, words: dict, ours=lambda port, to: True):
    """words: {"come back": what to do, ...}. What it returns is the answer. A page in a browser can't say these lines: its first line is always another one.
    ours: is it the user who knocks, and not somebody else who is signed in to this computer? They may only ask whether she is there."""
    def one(line):
        with line:
            try:
                line.settimeout(3)
                word, _, key = line.recv(200).decode("ascii", "replace").split("\n")[0].strip().rpartition(" ")
                if word in words:
                    mine = key == KEY and (word == "awake?" or ours(line.getpeername()[1], line.getsockname()[1]))
                    line.sendall(((words[word]() or "ok") if mine else "other").encode())
                    line.recv(1)                # the other side hangs up first
            except OSError:
                pass
            except Exception as e:
                print(f"[Angel] A knock: {problem(e)}")

    def wait():
        while True:
            try:
                line, _ = here.accept()
            except OSError:
                return
            threading.Thread(target=one, args=(line,), daemon=True).start()
    threading.Thread(target=wait, daemon=True, name="door").start()


def knock(word: str, port=PORT) -> str:
    """Say something to the Angel who is open. "" when nobody answers, "other" when she belongs to somebody else."""
    try:
        with socket.create_connection(("127.0.0.1", port), 0.3) as s:            # Windows needs two seconds to say that nobody is there
            s.settimeout(4)
            s.sendall(f"{word} {KEY}\n".encode())
            return s.recv(100).decode("ascii", "replace")
    except OSError:
        return ""


def taken(port) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), 0.3):
            return True
    except OSError:
        return False


def alive(pid: int) -> bool:
    if not NT:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except OSError:
            return True
    import ctypes
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    handle = k.OpenProcess(0x100000, False, pid)            # SYNCHRONIZE
    if not handle:
        return False
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0x102
    finally:
        k.CloseHandle(ctypes.c_void_p(handle))


def wait_gone(pid: int, seconds=20) -> bool:
    until = time.time() + seconds
    while alive(pid):
        if time.time() > until:
            return False
        time.sleep(0.1)
    return True


# ── Words for the user, when she herself can't say them ───
def tell(text: str, ask_log=True) -> None:
    """A normal message window of this computer, with a way to her log."""
    log("Told the user: " + text)
    if os.getenv("ANGEL_QUIET"):
        return
    more = "\n\nDo you want to see what happened?" if ask_log and os.path.exists(LOG) else ""
    try:
        if NT:
            import ctypes
            if ctypes.windll.user32.MessageBoxW(None, text + more, "Angel", (0x4 if more else 0) | 0x30 | 0x10000 | 0x40000) == 6:
                os.startfile(LOG)
        elif MAC:
            script = ("on run a\n" 'set b to button returned of (display dialog (item 1 of a) with title "Angel" buttons ' + ('{"Show the log", "OK"}' if more else '{"OK"}') + ' default button "OK")\n'
                      'if b is "Show the log" then do shell script "open -t " & quoted form of (item 2 of a)\nend run')
            subprocess.run(["osascript", "-e", script, text, LOG], capture_output=True, timeout=600)
        else:
            if more:
                text += f"\n\nWhat happened is in {LOG}"
            for way in (["zenity", "--error", "--no-markup", "--title=Angel", "--text", text], ["kdialog", "--title", "Angel", "--error", text], ["notify-send", "Angel", text], ["xmessage", "-center", text]):
                if shutil.which(way[0]) and subprocess.run(way, capture_output=True, timeout=600).returncode in (0, 1):
                    break
    except (OSError, AttributeError, subprocess.SubprocessError) as e:
        log(f"No message window: {problem(e)}")


# ── Is everything there? ──────────────────────────────────
def _same(a: str, b: str) -> bool:
    try:
        with open(a, "rb") as f, open(b, "rb") as g:
            return f.read().split() == g.read().split()
    except OSError:
        return False


def prepared() -> bool:
    """Do her packages and her window fit to this version of her? Otherwise "ANGEL.bat setup" (or ANGEL.sh) has work to do."""
    if not _same(os.path.join(HERE, "requirements.txt"), os.path.join(HERE, ".venv", "installed.txt")):
        return False
    try:
        with open(os.path.join(HERE, "overlay", "package-lock.json"), encoding="utf-8") as f:
            want = json.load(f)["packages"]["node_modules/electron"]["version"]
        with open(os.path.join(HERE, "overlay", "node_modules", "electron", "dist", "version"), encoding="utf-8") as f:
            return f.read().strip().lstrip("v") == want
    except (OSError, ValueError, KeyError):
        return False


def set_up() -> bool:
    """Bring what is missing. What it prints goes to her log."""
    log("Setting up")
    command = [os.environ.get("ComSpec", "cmd.exe"), "/d", "/c", "ANGEL.bat", "setup"] if NT else ["sh", "ANGEL.sh", "setup"]
    try:
        p = subprocess.Popen(command, cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", **QUIET)
        for line in p.stdout:
            log(line)
        done = p.wait() == 0
    except OSError as e:
        log(f"Setup: {problem(e)}")
        done = False
    log("Set up" if done else "Setup did not finish")
    return done


# ── Shortcuts and starting with the computer ──────────────
def picture(kind: str) -> str:
    path = os.path.join(HERE, "art", "angel." + kind)
    return path if os.path.exists(path) else ""


def folder(name: str) -> str:
    """The user's Desktop, Programs (start menu) or Startup folder, wherever Windows keeps it"""
    import ctypes
    import uuid
    number = {"Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Programs": "A77F5D77-2E2B-44C3-A6A2-ABA601054A51", "Startup": "B97D20BB-F46A-4C97-BA10-5E3608430854"}[name]
    shell, ole, path = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32"), ctypes.c_wchar_p()
    if shell.SHGetKnownFolderPath(ctypes.c_char_p(uuid.UUID(number).bytes_le), 0, None, ctypes.byref(path)):
        raise OSError(f"no {name} folder")
    try:
        return path.value
    finally:
        ole.CoTaskMemFree(path)


def _shell_link():
    import comtypes.client
    from comtypes.persist import IPersistFile
    from comtypes.shelllink import IShellLinkW, ShellLink
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    link = comtypes.client.CreateObject(ShellLink, interface=IShellLinkW)
    return link, link.QueryInterface(IPersistFile)


def _name_link(link):
    """Write WINDOWS_ID into the shortcut"""
    import ctypes
    from ctypes import wintypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class Key(ctypes.Structure):
        _fields_ = [("group", GUID), ("number", wintypes.DWORD)]

    class Value(ctypes.Structure):              # a PROPVARIANT with a text in it
        _fields_ = [("kind", ctypes.c_ushort), ("empty", ctypes.c_ushort * 3), ("text", ctypes.c_wchar_p), ("more", ctypes.c_void_p)]

    class Store(IUnknown):
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["in"], ctypes.POINTER(wintypes.DWORD))), COMMETHOD([], HRESULT, "GetAt", (["in"], wintypes.DWORD), (["in"], ctypes.POINTER(Key))),
                     COMMETHOD([], HRESULT, "GetValue", (["in"], ctypes.POINTER(Key)), (["in"], ctypes.POINTER(Value))), COMMETHOD([], HRESULT, "SetValue", (["in"], ctypes.POINTER(Key)), (["in"], ctypes.POINTER(Value))),
                     COMMETHOD([], HRESULT, "Commit")]
    store = link.QueryInterface(Store)
    store.SetValue(ctypes.byref(Key(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)), ctypes.byref(Value(31, (0, 0, 0), WINDOWS_ID, None)))
    store.Commit()


def make_link(path: str, more=""):
    """A shortcut that opens her without a console"""
    link, file = _shell_link()
    link.SetPath(PYTHON[:-4] + "w.exe")
    link.SetArguments(f'"{os.path.join(HERE, "start.pyw")}"{more}')
    link.SetWorkingDirectory(HERE)
    link.SetDescription("Angel, your desktop companion")
    if picture("ico"):
        link.SetIconLocation(picture("ico"), 0)
    _name_link(link)
    file.Save(path, True)


def link_is_hers(path: str) -> bool:
    """Does this shortcut open this Angel? The old ones opened ANGEL.bat."""
    if not os.path.exists(path):
        return False
    try:
        link, file = _shell_link()
        file.Load(path, 0)
        return os.path.normcase(link.GetPath(4)).startswith(os.path.normcase(HERE) + os.sep)
    except OSError:
        return False


def _another_angel(path: str) -> bool:
    """Is there a shortcut of the same name that opens another program? That one stays."""
    if not os.path.exists(path):
        return False
    try:
        link, file = _shell_link()
        file.Load(path, 0)
        return os.path.basename(link.GetPath(4)).lower() not in ("pythonw.exe", "python.exe", "angel.bat", "cmd.exe", "")
    except OSError:
        return False


UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Angel"


def version() -> str:
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def _size() -> int:
    """How many KB she takes"""
    return sum(os.path.getsize(os.path.join(at, f)) for at, _, files in os.walk(HERE) for f in files if os.path.exists(os.path.join(at, f))) // 1024


def scripts_forbidden() -> bool:
    """Has whoever manages this computer forbidden scripts like uninstall.ps1? That is respected: she only says so."""
    import winreg
    for whose in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):         # the rule for the computer comes before the one for the user
        try:
            with winreg.OpenKey(whose, r"Software\Policies\Microsoft\Windows\PowerShell") as key:
                if not winreg.QueryValueEx(key, "EnableScripts")[0]:
                    return True
                return str(winreg.QueryValueEx(key, "ExecutionPolicy")[0]).lower() in ("allsigned", "restricted")
        except OSError:
            continue
    return False


def by_hand() -> str:
    return ("This computer doesn't allow the script that removes Angel. Nothing was removed.\n\n"
            "Please ask whoever manages this computer, or remove her by hand:\n\n"
            "1. Close her: right-click her icon next to the clock, then \"Close Angel\".\n"
            f"2. Delete her folder:\n{HERE}\nYour chats, reminders and settings are in it (angel_memory.db and .env). Copy those two first if you want to keep them.\n"
            "3. Delete \"Angel\" on the desktop and in the Start menu, and in the Startup folder if she started with the computer.\n\n"
            "What stays: her line in \"Installed apps\", which does nothing any more, and the folder angel-overlay in %APPDATA%.")


def register():
    """Her line in the "Installed apps" of Windows"""
    import winreg
    script = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{os.path.join(HERE, "uninstall.ps1")}"'
    remove = f'"{PYTHON[:-4]}w.exe" "{os.path.join(HERE, "starting.py")}" by_hand' if scripts_forbidden() else script
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
        for name, value in {"DisplayName": "Angel", "DisplayVersion": version(), "Publisher": "ANGEL", "InstallLocation": HERE, "DisplayIcon": picture("ico") or PYTHON[:-4] + "w.exe",
                            "UninstallString": remove, "QuietUninstallString": script + " -Quiet", "URLInfoAbout": "https://github.com/reshamkumar8899-droid/ANGEL-V1",
                            "InstallDate": time.strftime("%Y%m%d")}.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in {"NoModify": 1, "NoRepair": 1, "EstimatedSize": min(_size(), 0x7FFFFFFF)}.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)


def registered() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            return os.path.normcase(winreg.QueryValueEx(key, "InstallLocation")[0]) == os.path.normcase(HERE)
    except OSError:
        return False


# Linux
def _quoted(path: str) -> str:
    """For the Exec line of a .desktop file"""
    return '"' + re.sub(r'["`$\\]', lambda m: "\\\\" + m[0].replace("\\", "\\\\"), path).replace("%", "%%") + '"'


def desktop_entry(more="", actions=True) -> str:
    start = f"sh {_quoted(os.path.join(HERE, 'ANGEL.sh'))}"
    lines = ["[Desktop Entry]", "Type=Application", "Name=Angel", "Comment=Your desktop companion", f"Exec={start}{more}", f"Icon={picture('png') or 'face-smile'}", "Terminal=false", "StartupNotify=false", "StartupWMClass=angel-overlay",
             "Categories=Utility;", "Keywords=assistant;companion;reminder;"]
    if actions:
        lines += ["Actions=settings;restart;close;"]
        for name, label in (("settings", "Settings"), ("restart", "Restart"), ("close", "Close Angel")):
            lines += ["", f"[Desktop Action {name}]", f"Name={label}", f"Exec={start} {name}"]
    return "\n".join(lines) + "\n"


def _write(path: str, text: str, mode=0o755):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(path, mode)


def _config(*parts) -> str:
    return os.path.join(os.getenv("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), *parts)


def menu_file() -> str:
    return os.path.join(os.getenv("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "applications", "angel.desktop")


# Mac: a real app, made on this computer, so the Mac asks for the microphone and the other permissions in her name.
# Its main program is the one the Mac's own script editor puts into every app it makes: it stays open as long as she is there.
APPLET = """property her : ""
on open_her(what)
	return do shell script "/bin/sh " & quoted form of "{folder}/ANGEL.sh" & what & " >/dev/null 2>&1 & echo $!"
end open_her
on run
	set her to open_her("")
end run
on reopen
	open_her("")
end reopen
on idle
	try
		do shell script "/bin/kill -0 " & her
	on error
		set her to ""
		quit
	end try
	return 4
end idle
on quit
	if her is not "" then open_her(" close")
	continue quit
end quit
"""
WHY = {"NSMicrophoneUsageDescription": "Angel listens for her name, and to what you say to her. Your voice is turned into words on this Mac.",
       "NSAppleEventsUsageDescription": "Angel uses this to control apps for you, for example to pause your music.",
       "NSDesktopFolderUsageDescription": "Angel saves screenshots and opens files here when you ask her to.",
       "NSDocumentsFolderUsageDescription": "Angel opens and saves files here when you ask her to.",
       "NSDownloadsFolderUsageDescription": "Angel opens files here when you ask her to."}


def app() -> str:
    return os.path.join(HOME, "Applications", "Angel.app")


def _icns(place: str) -> bool:
    """Her picture in all the sizes a Mac wants"""
    if not picture("png") or not shutil.which("sips") or not shutil.which("iconutil"):
        return False
    sizes = os.path.join(place, "angel.iconset")
    os.makedirs(sizes)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            if size * scale <= 512:
                name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                subprocess.run(["sips", "-z", str(size * scale), str(size * scale), picture("png"), "--out", os.path.join(sizes, name)], capture_output=True, timeout=60)
    return subprocess.run(["iconutil", "-c", "icns", sizes, "-o", os.path.join(place, "angel.icns")], capture_output=True, timeout=60).returncode == 0


def make_app() -> bool:
    """Make Angel.app. The same app is left alone: a new one would lose the permissions the user gave."""
    import plistlib
    import tempfile
    source = APPLET.replace("{folder}", HERE.replace("\\", "\\\\").replace('"', '\\"'))
    face = b""
    if picture("png"):
        with open(picture("png"), "rb") as f:
            face = f.read()
    mark = hashlib.sha256(source.encode() + json.dumps(WHY).encode() + face).hexdigest()
    try:
        with open(os.path.join(app(), "Contents", "Resources", "made.txt"), encoding="utf-8") as f:
            told = f.read().split("\n")
        if told == [mark, HERE + "/"]:
            return True
    except OSError:
        if os.path.lexists(app()):              # another program with this name
            log("Another program is called Angel.app, so I left it alone")
            return False
    with tempfile.TemporaryDirectory() as place:
        new, script = os.path.join(place, "Angel.app"), os.path.join(place, "angel.applescript")
        with open(script, "w", encoding="utf-8") as f:
            f.write(source)
        done = subprocess.run(["osacompile", "-s", "-o", new, script], capture_output=True, text=True, timeout=120)
        if done.returncode:
            log(f"Angel.app: {done.stderr.strip()[:300]}")
            return False
        inside, info = os.path.join(new, "Contents", "Resources"), os.path.join(new, "Contents", "Info.plist")
        with open(info, "rb") as f:
            about = plistlib.load(f)
        about = {k: v for k, v in about.items() if not k.endswith("UsageDescription") and k != "CFBundleIconName"}
        about.update(WHY, CFBundleName="Angel", CFBundleDisplayName="Angel", CFBundleIdentifier=APP_ID, CFBundleShortVersionString="3.0", CFBundleVersion="3", LSUIElement=True, NSHighResolutionCapable=True)
        if _icns(place):
            shutil.copy(os.path.join(place, "angel.icns"), inside)
            about["CFBundleIconFile"] = "angel"
            for old in ("Assets.car", "applet.icns"):
                if os.path.exists(os.path.join(inside, old)):
                    os.remove(os.path.join(inside, old))
        with open(info, "wb") as f:
            plistlib.dump(about, f)
        with open(os.path.join(inside, "made.txt"), "w", encoding="utf-8") as f:
            f.write(f"{mark}\n{HERE}/")          # whose it is: the uninstaller of another Angel leaves it alone
        signed = subprocess.run(["codesign", "--force", "--deep", "-s", "-", new], capture_output=True, text=True, timeout=120)
        if signed.returncode:
            log(f"Angel.app: {signed.stderr.strip()[:300]}")
            return False
        os.makedirs(os.path.dirname(app()), exist_ok=True)
        shutil.rmtree(app(), ignore_errors=True)
        shutil.move(new, app())
    return True


# Together with the computer: in the usual place of each system, where the user can also see and remove it
def start_file() -> str:
    if NT:
        return os.path.join(folder("Startup"), "Angel.lnk")
    return os.path.join(HOME, "Library", "LaunchAgents", APP_ID + ".plist") if MAC else _config("autostart", "angel.desktop")


_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"


def _switched_off() -> bool:
    """Did the user switch her off in the settings of the system?"""
    if NT:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED) as key:
                return bool(winreg.QueryValueEx(key, "Angel.lnk")[0][0] & 1)
        except (OSError, IndexError, TypeError):
            return False
    if MAC:
        said = subprocess.run(["launchctl", "print-disabled", f"gui/{os.getuid()}"], capture_output=True, text=True, timeout=10).stdout
        return bool(re.search(rf'"{re.escape(APP_ID)}" => (?:disabled|true)', said))
    with open(start_file(), encoding="utf-8") as f:
        return bool(re.search(r"^(?:Hidden\s*=\s*true|X-GNOME-Autostart-enabled\s*=\s*false)", f.read(), re.M | re.I))


def starts_with_computer() -> bool:
    """How it really is now, not what was chosen once"""
    try:
        if NT:
            return link_is_hers(start_file()) and not _switched_off()
        return os.path.exists(start_file()) and not _switched_off()
    except (OSError, subprocess.SubprocessError, ImportError):
        return False


def start_with_computer(on: bool) -> bool:
    """Switch it on or off. Gives how it is afterwards."""
    file = start_file()
    if not on:
        if os.path.exists(file) and (not NT or link_is_hers(file)):
            os.remove(file)
    elif NT:
        import winreg
        if _another_angel(file):
            raise OSError("another program called Angel starts there")
        os.makedirs(os.path.dirname(file), exist_ok=True)
        make_link(file, " auto")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "Angel.lnk")
        except OSError:                         # it was never switched off
            pass
    elif MAC:
        import plistlib
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb") as f:
            plistlib.dump({"Label": APP_ID, "ProgramArguments": ["/usr/bin/open", "-g", app()] if os.path.exists(os.path.join(app(), "Contents", "Resources", "made.txt")) else ["/bin/sh", os.path.join(HERE, "ANGEL.sh")],
                           "RunAtLoad": True, "AssociatedBundleIdentifiers": [APP_ID]}, f)
        subprocess.run(["launchctl", "enable", f"gui/{os.getuid()}/{APP_ID}"], capture_output=True, timeout=10)
    else:
        _write(file, desktop_entry(" auto", actions=False) + "X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=3\n", 0o644)
    return starts_with_computer()


# ── For the installers and after an update ────────────────
def settle(again=False):
    """Put her where the user finds her. again: after an update, then a shortcut the user removed stays away."""
    if NT:
        for place in [os.environ["ANGEL_SHORTCUTS"]] if os.getenv("ANGEL_SHORTCUTS") else [folder("Desktop"), folder("Programs")]:
            path = os.path.join(place, "Angel.lnk")
            if _another_angel(path):
                log("Another program has a shortcut called Angel, so I left it alone")
            elif not again or link_is_hers(path):
                make_link(path)
        if not again or registered():
            register()
        return
    if MAC:
        desk, old = os.path.join(HOME, "Desktop", "Angel.app"), os.path.join(HOME, "Desktop", "Angel.command")
        if again and not os.path.exists(app()) or not make_app():
            if not again:                       # this Mac can't make apps: the small Terminal window still works
                _write(old, f'#!/bin/sh\nexec sh "{HERE}/ANGEL.sh"\n')
            return
        if os.path.exists(old):
            with open(old, encoding="utf-8", errors="replace") as f:
                hers = "ANGEL.sh" in f.read()
            if hers:
                os.remove(old)
        if not again and not os.path.lexists(desk) and os.path.isdir(os.path.dirname(desk)):
            os.symlink(app(), desk)
        return
    def another(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return "ANGEL.sh" not in f.read()
        except OSError:
            return False
    if another(menu_file()):
        log("Another program has a menu entry called angel, so I left it alone")
    elif not again or os.path.exists(menu_file()):
        _write(menu_file(), desktop_entry())
    try:
        desk = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        desk = ""
    path = os.path.join(desk or os.path.join(HOME, "Desktop"), "angel.desktop")
    if os.path.isdir(os.path.dirname(path)) and os.path.realpath(os.path.dirname(path)) != os.path.realpath(HOME) and not another(path) and (not again or os.path.exists(path)):
        _write(path, desktop_entry())
        if shutil.which("gio"):
            subprocess.run(["gio", "set", path, "metadata::trusted", "true"], capture_output=True, timeout=10)


if __name__ == "__main__":
    if sys.argv[1:2] == ["settle"]:
        settle(again="again" in sys.argv)
    elif sys.argv[1:2] == ["by_hand"]:          # "Uninstall" in Windows, where scripts are forbidden
        tell(by_hand(), ask_log=False)
    elif sys.argv[1:2] == ["close"]:            # 0: nobody is here any more
        until = time.time() + 15
        if knock("close"):
            while time.time() < until and taken(PORT):
                time.sleep(0.3)
        sys.exit(1 if taken(PORT) else 0)
