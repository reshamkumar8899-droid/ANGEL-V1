"""Her version, new versions, restarting, and starting together with the computer."""

import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

import starting

HERE = starting.HERE
MESSAGES = ("about", "check_updates", "update", "autostart", "restart")         # what her windows can ask for
PROJECT = "https://github.com/reshamkumar8899-droid/ANGEL-V1"
NEWEST = os.getenv("ANGEL_RELEASES") or "https://api.github.com/repos/reshamkumar8899-droid/ANGEL-V1/releases/latest"       # the tests use a small server of their own
WORK = os.path.join(HERE, ".update")            # downloads, the new files, and the old ones until the new ones have proved themselves
FILES = "FILES.txt"                             # which files are hers, so the ones the user added are never touched
DAY = 24 * 3600
# Never part of an update, whatever a download contains
OWN = re.compile(r"(?:\.env(?:\.new)?|angel_memory\.db.*|my_languages\.json|angel_voice\.wav|.*\.log|FILES\.txt|(?:avatars|\.venv|\.uv|\.git|\.update|overlay/node_modules)(?:/.*)?)", re.I)

_now = {"newer": "", "notes": "", "state": "", "busy": False}
_found = None                                   # the newest release: {"version", "notes", "zip", "size", "sums"}
_lock = threading.Lock()
_one = threading.Lock()                         # one update at a time


def version() -> str:
    return starting.version()


def developer() -> bool:
    return os.path.exists(os.path.join(HERE, ".git"))


def number(text: str) -> tuple:
    """'v3.10.1' -> (3, 10, 1), and () for anything that isn't a version"""
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?", str(text).strip())
    return tuple(int(n or 0) for n in m.groups()) if m else ()


_auto = [0.0, False]


def _autostart() -> bool:
    if time.time() - _auto[0] > 3:              # asking the system takes a moment, and a download tells its progress a hundred times
        _auto[:] = time.time(), starting.starts_with_computer()
    return _auto[1]


def about() -> dict:
    """newer: the version she can be updated to, "" when there is none. state: what is going on, in words for the user. busy: and it isn't finished yet."""
    return {"version": version(), **_now, "autostart": _autostart(), "developer": developer(), "folder": HERE}


# ── What she remembers about updates ──────────────────────
def kept() -> dict:
    try:
        with open(os.path.join(WORK, "state.json"), encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(**more):
    now = {k: v for k, v in {**kept(), **more}.items() if v is not None}
    try:
        os.makedirs(WORK, exist_ok=True)
        path = os.path.join(WORK, "state.json")
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(now, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".new", path)
    except OSError as e:
        starting.log(f"Update notes: {starting.problem(e)}")


# ── Looking for a new version ─────────────────────────────
class Trouble(Exception):
    """What went wrong, in words for the user"""


OFFLINE = "I can't reach the internet right now. Try again later."


def _plain(notes: str) -> str:
    """The notes of a release as short plain text"""
    text = re.sub(r"<[^>]*>|`{3}.*?`{3}", "", str(notes or ""), flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*+]\s+", "• ", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[*_`]{1,3}(\S(?:.*?\S)?)[*_`]{1,3}", r"\1", text).replace("\r", "")).strip()
    return text if len(text) <= 1500 else text[:1500].rsplit(" ", 1)[0] + "..."


def _open(url: str, seconds=20, **headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Angel", **headers}), timeout=seconds)


def newest():
    """The newest release that can be installed, or None. Only the address is asked for: nothing about the user or this computer goes along."""
    try:
        with _open(NEWEST, Accept="application/vnd.github+json") as r:
            told = json.loads(r.read(2_000_000))
        if told.get("draft") or told.get("prerelease") or not number(told.get("tag_name")):
            return None
        files = {a["name"]: a for a in told.get("assets") or ()}
        links = [files[n]["browser_download_url"] for n in ("angel.zip", "SHA256SUMS.txt")]
        size = int(files["angel.zip"]["size"])
    except urllib.error.HTTPError as e:
        if e.code == 404:                       # nothing was released yet
            return None
        raise
    except KeyError:                            # an older release, without the files for updates
        return None
    except (ValueError, TypeError, AttributeError) as e:
        raise OSError("an odd answer") from e
    if not all(link.startswith(PROJECT + "/releases/download/") for link in links) and not os.getenv("ANGEL_RELEASES"):
        return None
    return {"version": ".".join(map(str, number(told["tag_name"]))), "notes": _plain(told.get("body")), "zip": links[0], "size": size, "sums": links[1]}


def look() -> bool:
    """Is there a newer Angel? Raises OSError without internet."""
    global _found
    found = newest()
    keep(checked=time.time())
    _found = found if found and number(found["version"]) > number(version()) else None
    _now.update(newer=_found["version"] if _found else "", notes=_found["notes"] if _found else "")
    return bool(_found)


def _good_moment(engine) -> bool:
    """Not in a game, a film, a job or a talk"""
    busy = engine._working or engine._steering or engine._busy.locked() or engine._speaking.is_set() or engine._answer == "waiting" or getattr(engine, "_hidden", False)
    return bool(engine._clients and not busy and time.time() - engine._last_seen > 20 and engine._user_idle() < 120
                and not engine._locked() and not engine._full_screen() and not engine._in_game())


def watch(engine, first=90.0, every=60.0):
    """Once a day, and never in the first minute. A new version is told only once."""
    import settings
    _arrived(engine)
    time.sleep(first)
    while True:
        try:
            if not developer() and settings.on("UPDATES") and not _one.locked():
                last = kept().get("checked", 0)
                if not isinstance(last, (int, float)) or not 0 <= time.time() - last < DAY or not _found and kept().get("newer"):
                    before = _now["newer"]
                    try:
                        look()
                    except OSError:             # no internet: tomorrow is another day
                        keep(checked=time.time() - DAY + 3600)
                    keep(newer=_now["newer"] or None)
                    if _now["newer"] != before:
                        engine._emit("about", about())
                if _now["newer"] and kept().get("told") != _now["newer"] and _good_moment(engine):
                    keep(told=_now["newer"])
                    engine._reply_aside(f"[gesture:excited] There is a new version of me, Daddy: {_now['newer']}! Say \"update yourself\" when you want it.")
        except Exception as e:                  # never a reason to stop
            print(f"[Angel] Updates: {starting.problem(e)}")
        time.sleep(every)


def _arrived(engine):
    """After an update she says how it went."""
    result = kept().get("result")
    if not result:
        return
    until = time.time() + 60
    while time.time() < until and not (engine._clients and engine._last_spoke and not engine._speaking.is_set()):
        time.sleep(0.5)
    time.sleep(1.5)
    keep(result=None)
    engine._reply_aside(f"[gesture:excited] The update is done, Daddy. I'm version {version()} now!" if result == "new" else
                        "[gesture:sad] The update didn't work, Daddy, so I'm still the old me. Nothing is lost.")


# ── Downloading ───────────────────────────────────────────
def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def fetch(url: str, path: str, sha: str, told=lambda have, all_: None, tries=6, rest=2.0):
    """Download a file. It goes on where a broken download stopped, and only the whole, undamaged file gets its name."""
    part, last = f"{path}.{sha[:8]}.part", None
    if os.path.exists(path) and digest(path) == sha:
        return
    for turn in range(tries):
        if turn:
            time.sleep(rest * turn)
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            with _open(url, 30, **({"Range": f"bytes={have}-"} if have else {})) as r:
                if have and r.status != 206:    # it starts from the beginning again
                    have = 0
                whole = have + int(r.headers.get("Content-Length") or 0)
                with open(part, "ab" if have else "wb") as f:
                    while block := r.read(1 << 16):
                        f.write(block)
                        have += len(block)
                        told(have, whole)
            if have < whole:
                raise OSError("the download stopped halfway")
            if digest(part) != sha:
                os.remove(part)
                raise OSError("the download is damaged")
            os.replace(part, path)
            return
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 416 and os.path.exists(part):      # nothing left to get: whole, or from another file
                if digest(part) == sha:
                    os.replace(part, path)
                    return
                os.remove(part)
            elif e.code in (401, 403, 404, 410):
                raise
        except (OSError, http.client.HTTPException) as e:
            last = e
            if getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) == 112:        # the disk is full
                raise
    raise last if isinstance(last, OSError) else OSError(type(last).__name__)


def sum_of(text: str, name: str) -> str:
    """The checksum of a file in SHA256SUMS.txt"""
    m = re.search(rf"^([0-9a-f]{{64}}) [ *]{re.escape(name)}\s*$", text, re.M | re.I)
    return m[1].lower() if m else ""


def unpack(file: str, to: str, want="") -> str:
    """Unpack a release and look whether it is really one. Gives the folder with the new files."""
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)
    try:
        with zipfile.ZipFile(file) as z:
            names = z.namelist()
            top = names[0].split("/")[0] if names else ""
            if not top or any(n.split("/")[0] != top or ".." in n.split("/") or "\\" in n or ":" in n for n in names) or f"{top}/angel.py" not in names or f"{top}/VERSION" not in names:
                raise Trouble("The download isn't a real Angel. I didn't use it.")
            if sum(i.file_size for i in z.infolist()) > 1_000_000_000:
                raise Trouble("The download isn't a real Angel. I didn't use it.")
            z.extractall(to)                    # links in a zip become plain files here
    except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError) as e:
        raise Trouble("The download is damaged. Try again.") from e
    new = os.path.join(to, top)
    with open(os.path.join(new, "VERSION"), encoding="utf-8") as f:
        if want and number(f.read()) != number(want):
            raise Trouble("The download isn't the version I wanted. I didn't use it.")
    return new


# ── Changing her files ────────────────────────────────────
def names_in(folder: str) -> list:
    """All files of a new version, with / between folders"""
    found = [os.path.relpath(os.path.join(at, f), folder).replace(os.sep, "/") for at, _, files in os.walk(folder) for f in files]
    return sorted(n for n in found if not OWN.fullmatch(n) and "__pycache__/" not in n)


def _inside(name: str) -> bool:
    """Is it a name of something in her folder, and never of something outside?"""
    return ":" not in name and all(part.strip(" .") for part in re.split(r"[/\\]", name))


def _linked(folder: str, name: str) -> bool:
    """Is a folder on the way to this file only a link to another place? What is there isn't hers."""
    real = lambda path: os.path.normcase(os.path.normpath(path))  # noqa: E731
    return real(os.path.realpath(os.path.join(folder, os.path.dirname(name)))) != real(os.path.join(os.path.realpath(folder), os.path.dirname(name)))


def _save_yours(folder: str, name: str, old: dict, known: bool, new: str):
    """The user has a file of their own with the name of one of hers, or changed one of hers: it stays, as "name.yours"."""
    path, fresh = os.path.join(folder, name), os.path.join(new, name)
    if not known or not os.path.isfile(path):
        return
    now = digest(path)
    if now == old.get(name) or os.path.exists(fresh) and now == digest(fresh):
        return
    for n in range(1, 100):
        to = f"{path}.yours{n if n > 1 else ''}"
        if not os.path.lexists(to):
            return _copy(path, to)
        if os.path.isfile(to) and digest(to) == now:
            return


def hers(folder="") -> dict:
    """{file: checksum} of what the last installer or update put there"""
    folder = folder or HERE
    try:
        with open(os.path.join(folder, FILES), encoding="utf-8") as f:
            pairs = [line.rstrip("\n").split("  ", 1) for line in f]
        return {p[1]: p[0] for p in pairs if len(p) == 2 and _inside(p[1]) and not OWN.fullmatch(p[1])}
    except (OSError, UnicodeDecodeError):       # installed before FILES.txt existed
        return dict.fromkeys(ONCE, "")


ONCE = (".gitattributes", ".gitignore", ".github/workflows/codeql.yml", ".github/workflows/install.yml", ".github/workflows/install-mac-linux.yml", "Install-Angel.bat",
        *(f"docs/{n}.png" for n in ("desktop", "gestures", "hello", "mac", "make-app", "message")), *(f"tests/{n}.py" for n in ("conftest", "look_at_her", "pick_her_up", "talk_to_her", "test_angel", "test_desk")))
FIRST_AVATAR = "0b50573d2d054d98c0a6fc5a5ce872e1b2c8bff8718476ff72a9a68c48674fd8"       # the one she came with before FILES.txt existed


def _hands_off(folder: str, name: str, old: dict) -> bool:
    """The user put another avatar in the place of hers: it stays."""
    path = os.path.join(folder, name)
    return name == "web/angel.vrm" and os.path.exists(path) and digest(path) != old.get(name, FIRST_AVATAR)


def _again(do, *args, seconds=12):
    """A virus scanner or an editor can hold a file for a moment on Windows."""
    until = time.time() + seconds
    while True:
        try:
            return do(*args)
        except PermissionError:
            if time.time() > until:
                raise
            time.sleep(0.25)


def _copy(a: str, b: str):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    shutil.copyfile(a, b + ".new~")
    shutil.copymode(a, b + ".new~")
    os.replace(b + ".new~", b)


def _drop(folder: str, name: str):
    """Take a file away, and its folder when nothing else is in it"""
    path = os.path.join(folder, name)
    if _linked(folder, name):
        return
    if os.path.lexists(path):
        os.remove(path)
    at = os.path.dirname(path)
    while os.path.realpath(at) != os.path.realpath(folder) and os.path.isdir(at):
        shutil.rmtree(os.path.join(at, "__pycache__"), ignore_errors=True)
        if os.listdir(at):
            break
        os.rmdir(at)
        at = os.path.dirname(at)


def put(new: str, folder="", backup=""):
    """Put the files of a new version into her folder. First every old one is copied to `backup`, then nothing can get lost.
    Everything else in the folder is the user's and is never touched."""
    folder = folder or HERE
    if os.path.exists(os.path.join(folder, ".git")):
        raise PermissionError("a developer copy is never changed")
    # Without her list: a new place, where every file is the user's, or a version from before the list, which can't tell
    known = os.path.exists(os.path.join(folder, FILES)) or not os.path.exists(os.path.join(folder, "angel.py"))
    old, names = hers(folder), names_in(new)
    if any(_linked(folder, n) for n in names):
        raise PermissionError("a folder of hers is a link to another place")
    names = [n for n in names if not _hands_off(folder, n, old)]
    gone = [n for n in old if n not in names and not os.path.exists(os.path.join(new, n)) and not _linked(folder, n)]
    if backup:
        shutil.rmtree(backup, ignore_errors=True)
        os.makedirs(backup)
        for n in [*names, *gone, FILES, ".venv/installed.txt"]:
            if os.path.exists(os.path.join(folder, n)):
                _copy(os.path.join(folder, n), os.path.join(backup, "files", n))
        with open(os.path.join(backup, "added.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(n for n in names if not os.path.exists(os.path.join(folder, n))))
        keep(step="changing")
    for n in [*names, *gone]:
        _save_yours(folder, n, old if known else {}, known, new)
    for n in names:
        _again(_copy, os.path.join(new, n), os.path.join(folder, n))
        if n.endswith(".sh"):
            os.chmod(os.path.join(folder, n), 0o755)
    for n in gone:
        _again(_drop, folder, n)
    sums = {n: digest(os.path.join(new, n)) for n in names}
    if "web/angel.vrm" not in sums and os.path.exists(os.path.join(new, "web/angel.vrm")):      # hers, but the user has another one
        sums["web/angel.vrm"] = digest(os.path.join(new, "web/angel.vrm"))
    with open(os.path.join(folder, FILES + "~"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{sums[n]}  {n}\n" for n in sorted(sums))
    os.replace(os.path.join(folder, FILES + "~"), os.path.join(folder, FILES))


def undo() -> bool:
    """Bring the old version back"""
    backup = os.path.join(WORK, "backup")
    files = os.path.join(backup, "files")
    if not os.path.isfile(os.path.join(files, "angel.py")) or not os.path.exists(os.path.join(backup, "added.txt")):
        keep(step=None)
        return False
    with open(os.path.join(backup, "added.txt"), encoding="utf-8") as f:
        added = [n for n in f.read().split("\n") if n and not OWN.fullmatch(n)]
    for at, _, names in os.walk(files):
        for n in names:
            path = os.path.join(at, n)
            _again(_copy, path, os.path.join(HERE, os.path.relpath(path, files)))
    for n in added:
        _again(_drop, HERE, n)
    keep(step=None, result="old")
    starting.log("The old version is back")
    return True


def clean_up():
    keep(by=None, since=None)
    if kept().get("step"):                      # the old version isn't back yet: it is still needed
        return
    for n in ("backup", "new"):
        shutil.rmtree(os.path.join(WORK, n), ignore_errors=True)
    for n in os.listdir(WORK) if os.path.isdir(WORK) else ():
        if n == "angel.zip" or n.startswith("angel.zip."):
            try:
                os.remove(os.path.join(WORK, n))
            except OSError:
                pass


def going_on() -> bool:
    """Is another process changing her files right now?"""
    now = kept()
    by = str(now.get("by") or "")
    return bool(by.isdigit() and by != os.environ.get("ANGEL_UPDATING") and time.time() - float(now.get("since") or 0) < 1800 and starting.alive(int(by)))


def unfinished() -> bool:
    """Was the computer switched off in the middle of an update? Then the old version has to come back first."""
    now = kept()
    return now.get("step") in ("changing", "trying") and now.get("by") != os.environ.get("ANGEL_UPDATING", "-") and not going_on()


def mend():
    """Before every start: finish what a power failure cut off"""
    if unfinished():
        back()
    if "ANGEL_UPDATING" not in os.environ and os.path.isdir(os.path.join(WORK, "backup")) and not going_on():
        clean_up()


# ── The update itself ─────────────────────────────────────
def _tell(engine, state: str, busy=True):
    _now.update(state=state, busy=busy)
    engine._emit("about", about())


def _end(engine, state: str, seconds=12.0):
    """The last word about it. It stays for a moment, then the page is as before."""
    _tell(engine, state, False)

    def forget():
        if _now["state"] == state:
            _tell(engine, "", False)
    t = threading.Timer(seconds, forget)
    t.daemon = True
    t.start()


def check(engine):
    if developer():
        return _end(engine, "This is a developer copy. Git brings the new versions.")
    if not _one.acquire(blocking=False):
        return
    try:
        _tell(engine, "Looking for a new version...")
        try:
            newer = look()
        except OSError as e:
            print(f"[Angel] Updates: {starting.problem(e)}")
            return _end(engine, OFFLINE)
        keep(newer=_now["newer"] or None, told=_now["newer"] or kept().get("told"))
        if newer:
            _tell(engine, "", False)
        else:
            _end(engine, "You have the newest version.")
    finally:
        _one.release()


def get(engine) -> None:
    """Download the newest version, check it and unpack it to .update/new"""
    if not _found and not look():
        raise Trouble("You have the newest version.")
    want = _found
    if shutil.disk_usage(HERE).free < max(want["size"] * 5, 500_000_000):
        raise Trouble("There isn't enough room on the disk. Make 500 MB free and try again.")
    os.makedirs(WORK, exist_ok=True)
    with _open(want["sums"]) as r:
        sha = sum_of(r.read(100_000).decode("utf-8", "replace"), "angel.zip")
    if not sha:
        raise Trouble("I couldn't check the download, so I didn't use it. Try again later.")
    said = [-1]

    def told(have, _):
        percent = min(100, have * 100 // max(1, want["size"]))
        if percent != said[0]:
            said[0] = percent
            _tell(engine, f"Downloading version {want['version']}: {percent}%")
    told(0, 0)
    file = os.path.join(WORK, "angel.zip")
    fetch(want["zip"], file, sha, told)
    if os.path.getsize(file) != want["size"]:
        os.remove(file)
        raise Trouble("The download is damaged. Try again.")
    _tell(engine, "Checking the download...")
    unpack(file, os.path.join(WORK, "new"), want["version"])


def _free(engine, seconds=900) -> bool:
    """Wait until she has finished what she is doing. From then on nothing new begins."""
    until, said = time.time() + seconds, False
    while time.time() < until:
        if not engine._working and not engine._steering and engine._answer != "waiting" and engine._busy.acquire(timeout=0.3):
            return True
        if not said:
            said = True
            _tell(engine, "Ready. I change into it as soon as I'm done here...")
        time.sleep(0.3)
    return False


def update(engine):
    """Bring the newest version and change into it. Whatever goes wrong, she stays as she is."""
    if developer():
        return _end(engine, "This is a developer copy. Git brings the new versions.")
    if not _one.acquire(timeout=5):             # it is going on already
        return
    try:
        _tell(engine, "Looking for a new version...")
        try:
            get(engine)
        except Trouble as e:
            print(f"[Angel] Update: {e}")
            return _end(engine, str(e))
        except OSError as e:
            print(f"[Angel] Update: {starting.problem(e)}")
            full = getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) == 112
            return _end(engine, "The disk is full. Make 500 MB free and try again." if full else "The download didn't work. Check your internet and try again.")
        if not _free(engine):
            return _end(engine, "I was busy for too long. Try again when I'm done.")
        engine._speaking_over(10)
        _tell(engine, "Changing into the new version. I'm back in a minute!")
        time.sleep(1.2)
        again(engine, "apply")
        engine._busy.release()                  # only here when it didn't work
        _end(engine, "That didn't work. I stayed as I am.")
    finally:
        _one.release()


# ── Closing, restarting, and the part of an update when she is closed ──
def again(engine, *what):
    """End, and start again. `what`: "apply" changes into the downloaded version in between."""
    window = [a for a in sys.argv[1:] if a == "window"]
    mine = {"ANGEL_AFTER": str(os.getpid())}
    if starting.NT:
        env = {**{k: v for k, v in os.environ.items() if k not in ("ANGEL_CONSOLE", "ANGEL_UPDATING")}, **mine}
        if os.getenv("ANGEL_CONSOLE") and not what:             # from ANGEL.bat: with a console again
            command, flags = [os.environ.get("ComSpec", "cmd.exe"), "/d", "/c", "ANGEL.bat", *window], 0x10
        else:
            command, flags = [starting.PYTHON[:-4] + "w.exe", "start.pyw", *what, *window], 0x8
        nowhere = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL) if flags == 0x8 else {}      # all three: starting.real_output says why
        for more in (0x01000000, 0):            # out of the job of the program that started her, when that is allowed
            try:
                subprocess.Popen(command, cwd=HERE, env=env, creationflags=flags | 0x200 | more, close_fds=True, **nowhere)
                break
            except OSError as e:
                if not more:
                    print(f"[Angel] Restart: {starting.problem(e)}")
                    return
        engine.leave()
        os._exit(0)
    engine.leave()
    os.chdir(HERE)
    if what:                                    # the same process goes on: the terminal, Angel.app or the desktop that started her doesn't notice
        os.execv(starting.PYTHON, [starting.PYTHON, "update.py", *what, *window])
    os.execv("/bin/sh", ["sh", "ANGEL.sh", *window])


def works() -> bool:
    """Can the new version run here? Asked before it opens."""
    try:
        done = subprocess.run([starting.PYTHON, "angel.py", "check"], cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=240,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **starting.QUIET)
    except (OSError, subprocess.SubprocessError) as e:
        starting.log(f"Trying the new version: {starting.problem(e)}")
        return False
    if done.returncode:
        starting.log("She can't start:\n" + done.stdout[-3000:])
    return done.returncode == 0


def apply() -> bool:
    """She is closed: change into the version in .update/new. False: something went wrong and the old one is back."""
    os.environ["ANGEL_UPDATING"] = str(os.getpid())
    keep(by=str(os.getpid()), since=time.time(), result=None)
    try:
        folder = os.path.join(WORK, "new")
        new = next(os.path.join(folder, n) for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n, "angel.py")))
        starting.log(f"Changing from version {version()}")
        put(new, backup=os.path.join(WORK, "backup"))
        keep(step="trying")
        if not starting.prepared() and not starting.set_up() or not works():
            raise OSError("the new version doesn't work here")
        return True
    except (OSError, StopIteration) as e:
        starting.log(f"Update: {starting.problem(e)}")
        back()
        return False


def back():
    """She couldn't change: the old version again"""
    try:
        if kept().get("step"):
            undo()
    except OSError as e:                        # the next start tries it again
        starting.log(f"Going back: {starting.problem(e)}")
    keep(result="old")


def arrived():
    """The new version is open and answers: the old one isn't needed any more."""
    starting.log(f"Version {version()} is here")
    keep(result="new", newer=None, told=None, step=None)
    clean_up()
    try:
        starting.settle(again=True)
    except Exception as e:                      # a shortcut is not a reason to go back
        starting.log(f"Shortcuts: {starting.problem(e)}")


def _open_and_wait(args) -> subprocess.Popen:
    """Mac and Linux: open her as a child, and wait until she answers. None: she didn't come."""
    child = subprocess.Popen(["sh", "ANGEL.sh", *args], cwd=HERE)
    until = time.time() + 120
    while time.time() < until and child.poll() is None:
        if starting.knock("awake?") in ("awake", "here"):
            return child
        time.sleep(0.4)
    if child.poll() is None:
        child.kill()
    child.wait()
    return None


def message(engine, msg: dict):
    """One of MESSAGES from a window. The answer goes to every window as "about"."""
    kind = msg.get("type")
    if kind == "check_updates":
        check(engine)
    elif kind == "update":
        update(engine)
    elif kind == "restart":
        _tell(engine, "Restarting...")
        again(engine)
        _end(engine, "That didn't work. Close me and open me again.")
    else:
        if kind == "autostart":
            try:
                _auto[0] = 0.0
                starting.start_with_computer(msg.get("on") is True)
            except (OSError, ImportError, subprocess.SubprocessError) as e:
                print(f"[Angel] Starting with the computer: {starting.problem(e)}")
                _now.update(state="That didn't work. Your computer didn't allow it.", busy=False)
                engine._emit("about", about())
                _now.update(state="")
                return
        engine._emit("about", about())


if __name__ == "__main__":
    if sys.argv[1:2] == ["put"]:                # for the installers: python update.py put <new files> <her folder>
        put(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["mend"]:             # ANGEL.bat and ANGEL.sh, before they start her
        mend()
    elif sys.argv[1:2] == ["apply"]:            # Mac and Linux, in the place of the Angel who was there
        rest = sys.argv[2:]
        good = apply()
        if good:
            her = _open_and_wait(rest)
            if her:
                arrived()
                sys.exit(her.wait())
            back()
        os.environ.pop("ANGEL_UPDATING", None)
        clean_up()
        os.execv("/bin/sh", ["sh", "ANGEL.sh", *rest])
