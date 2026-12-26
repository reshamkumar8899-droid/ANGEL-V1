"""Starting, the log, shortcuts, starting with the computer, and updates. A small server on this computer plays GitHub; no internet, no real shortcuts."""
import hashlib
import http.server
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import types
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
import desk  # noqa: E402
import settings  # noqa: E402
import starting  # noqa: E402
import update  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setenv("ANGEL_QUIET", "1")
    monkeypatch.setattr(starting, "LOG", str(tmp_path / "angel.log"))


@pytest.fixture
def home(monkeypatch, tmp_path):
    """An installed Angel in a folder of its own"""
    folder = tmp_path / "Sam's Angel"
    for name, text in {"angel.py": "old", "VERSION": "3.0.0\n", "soul.py": "old soul", "gone.py": "only in the old one", "sub/late.js": "x", "web/angel.vrm": "her avatar", "requirements.txt": "a\n",
                       ".env": "CALL_ME=Sam", "angel_memory.db": "chats", "avatars/mine.vrm": "my avatar", "notes of mine.txt": "keep me", ".venv/installed.txt": "a\n"}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    hers = ("angel.py", "VERSION", "soul.py", "gone.py", "sub/late.js", "web/angel.vrm", "requirements.txt")
    (folder / "FILES.txt").write_text("".join(f"{hashlib.sha256((folder / n).read_bytes()).hexdigest()}  {n}\n" for n in hers), newline="\n")
    for module in (starting, update):
        monkeypatch.setattr(module, "HERE", str(folder))
    monkeypatch.setattr(update, "WORK", str(folder / ".update"))
    monkeypatch.setattr(starting, "starts_with_computer", lambda: False)
    monkeypatch.setattr(update, "_now", {"newer": "", "notes": "", "state": "", "busy": False})
    monkeypatch.setattr(update, "_found", None)
    monkeypatch.setattr(update, "_auto", [0.0, False])
    monkeypatch.delenv("ANGEL_UPDATING", raising=False)
    return folder


def release(version="3.1.0", top="Angel", **files) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in {"angel.py": "new", "VERSION": version, "soul.py": "new soul", "brand/new.py": "hello", "web/angel.vrm": "her avatar", "requirements.txt": "a\n", ".env": "STOLEN=1",
                           "avatars/mine.vrm": "not yours", **files}.items():
            z.writestr(f"{top}/{name}", text)
    return data.getvalue()


@pytest.fixture
def github(monkeypatch):
    """Plays GitHub. .files: {path: bytes, a number (that error) or a function}, .asked: [(path, headers)]"""
    class Server(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hub.asked.append((self.path, dict(self.headers)))
            data = hub.files.get(self.path, 404)
            if callable(data):
                return data(self)
            if isinstance(data, int):
                return self.send_error(data)
            start = int(re.match(r"bytes=(\d+)-", self.headers.get("Range", "bytes=0-"))[1])
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:])

        def log_message(self, *a): pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    hub = types.SimpleNamespace(files={}, asked=[], at=f"http://127.0.0.1:{server.server_address[1]}")

    def publish(data=None, version="3.1.0", tag=None, body="## New\n* **Faster**\n", **more):
        data = release(version) if data is None else data
        hub.files["/angel.zip"] = data
        hub.files["/SHA256SUMS.txt"] = f"{hashlib.sha256(data).hexdigest()}  angel.zip\n".encode()
        hub.files["/latest"] = json.dumps({"tag_name": tag or "v" + version, "body": body, "draft": False, "prerelease": False, "assets": [
            {"name": n, "size": len(hub.files["/" + n]), "browser_download_url": f"{hub.at}/{n}"} for n in ("angel.zip", "SHA256SUMS.txt")], **more}).encode()
        return data
    hub.publish = publish
    monkeypatch.setenv("ANGEL_RELEASES", hub.at + "/latest")
    monkeypatch.setattr(update, "NEWEST", hub.at + "/latest")
    monkeypatch.setattr(update.fetch, "__defaults__", (lambda have, all_: None, 4, 0.0))
    yield hub
    server.shutdown()
    server.server_close()


@pytest.fixture
def girl(monkeypatch):
    """As much of the engine as the updater needs"""
    e = types.SimpleNamespace(sent=[], said=[], _clients={1}, _working=False, _steering=False, _busy=threading.Lock(), _speaking=threading.Event(), _answer=None, _hidden=False, _last_seen=0, _last_spoke=1,
                              _user_idle=lambda: 5, _locked=lambda: False, _full_screen=lambda: False, _in_game=lambda: False, _speaking_over=lambda s: None)
    e._emit = lambda kind, data: e.sent.append((kind, data))
    e._reply_aside = e.said.append
    return e


def states(girl):
    return [d["state"] for k, d in girl.sent if k == "about"]


# ── Her log ───────────────────────────────────────────────
def test_the_log_has_dates_and_no_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "very-secret-123")
    monkeypatch.setattr(starting, "HOME", "/home/sam")
    starting.log("key very-secret-123 and sk-abcdefghijklmnop in /home/sam/.angel\nsecond line\n\n")
    lines = (tmp_path / "angel.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", line) for line in lines)
    assert lines[0].endswith("key *** and *** in ~/.angel")


def test_the_log_stays_small(monkeypatch, tmp_path):
    monkeypatch.setattr(starting, "HERE", str(tmp_path))
    monkeypatch.setattr(starting, "LOG_SIZE", 500)
    for n in range(60):
        starting.log(f"line {n}")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["angel.log", "angel.old.log"]
    assert all(p.stat().st_size < 700 for p in tmp_path.iterdir()) and "line 59" in (tmp_path / "angel.log").read_text()


def test_printing_in_the_middle_of_printing(monkeypatch):
    """Python may clean up something old at any moment, and that can print a warning in the same thread."""
    out, clean, deep = starting.Prints(None), starting.clean, []

    def print_again(text):
        if len(deep) < 2:
            deep.append(1)
            print("Unclosed client session", file=out)
        return clean(text)
    monkeypatch.setattr(starting, "clean", print_again)

    def go():
        with starting._log_lock:                # a warning while a line is being written
            print("one", file=out)
        with out._lock:
            print("two", file=out)
    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(5)
    assert not t.is_alive()


def test_the_same_line_only_once(tmp_path):
    for _ in range(50):
        starting.log("Microphone: Error")
    starting.log("something else")
    starting.log("Microphone: Error")
    assert len((tmp_path / "angel.log").read_text().splitlines()) == 3


def window_of_her(monkeypatch, code, seconds):
    """Her desktop window ends with this code after some seconds: what does she do?"""
    clock, done = [1000.0], []

    class Window:
        pid = 1

        def __init__(self, *a, **k): done.append("window")

        def wait(self):
            clock[0] += seconds
            return code

    def bye(code):
        done.append("end")
        raise SystemExit
    monkeypatch.setattr(angel, "in_browser", lambda: False)
    monkeypatch.setattr(angel, "desk", types.SimpleNamespace(overlay=lambda: (["electron"], None)), raising=False)
    monkeypatch.setattr(angel, "open_page", lambda: done.append("page"))
    monkeypatch.setattr(angel, "engine", types.SimpleNamespace(_own_pids=set(), _leaving=False, _window=None))
    monkeypatch.setattr(angel, "subprocess", types.SimpleNamespace(Popen=Window))
    monkeypatch.setattr(angel, "time", types.SimpleNamespace(time=lambda: clock[0], sleep=lambda s: None))
    monkeypatch.setattr(angel.os, "_exit", bye)
    monkeypatch.setattr(starting, "console", lambda: True)
    try:
        angel.open_browser()
    except SystemExit:
        pass
    return done


def test_a_window_that_cannot_start_becomes_a_page(monkeypatch):
    assert window_of_her(monkeypatch, 127, 0.5) == ["window"] * 4 + ["page"]
    assert window_of_her(monkeypatch, 3, 3) == ["window"] * 2 + ["page"]    # no graphics here: one more try is enough
    assert window_of_her(monkeypatch, 0, 0.5) == ["window", "end"]          # closed by the user
    assert window_of_her(monkeypatch, 5, 100) == ["window"] * 4 + ["end"]   # it worked for a while


def test_a_folder_with_a_space_on_linux(monkeypatch):
    monkeypatch.setattr(desk, "MAC", False)
    monkeypatch.setattr(desk.os, "stat", lambda p: types.SimpleNamespace(st_uid=0, st_mode=0o104755))
    monkeypatch.setattr(desk.os.path, "realpath", lambda p: p)
    monkeypatch.setattr(desk.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=1))
    monkeypatch.setattr(desk, "electron", lambda: "/home/sam/angel/dist/electron")
    assert desk.boxed()
    monkeypatch.setattr(desk, "electron", lambda: "/home/sam/my angel/dist/electron")
    assert not desk.boxed()


def test_her_name_on_the_mac(tmp_path):
    import plistlib
    info = tmp_path / "Info.plist"
    info.write_bytes(plistlib.dumps({"CFBundleName": "Electron", "CFBundleExecutable": "Electron"}))
    desk._name_her(str(info))
    assert plistlib.loads(info.read_bytes()) == {"CFBundleName": "Angel", "CFBundleDisplayName": "Angel", "CFBundleExecutable": "Electron"}
    desk._name_her(str(tmp_path / "nothing"))


def test_prints_without_any_console(monkeypatch, tmp_path):
    out = starting.Prints(None)                 # pythonw.exe has none
    print("[Angel] पानी", end="", file=out)
    print(" ready\n[Angel] half", end="", file=out)
    out.flush()
    assert not out.isatty() and (tmp_path / "angel.log").read_text(encoding="utf-8").splitlines()[0].endswith(" पानी ready")
    assert "half" not in (tmp_path / "angel.log").read_text(encoding="utf-8")


def test_a_closed_console_does_not_stop_her():
    class Closed:
        def write(self, text): raise OSError("closed")
    out = starting.Prints(Closed())
    print("still here", file=out)
    assert out.console is None


def test_a_window_that_closes_while_loading_is_no_error(capsys):
    for error, said in ((BrokenPipeError(32, "Broken pipe"), False), (ConnectionResetError(), False), (ValueError("odd"), True)):
        try:
            raise error
        except Exception:
            angel.WebServer.handle_error(object.__new__(angel.WebServer), None, ("127.0.0.1", 1))
        out = capsys.readouterr()
        assert ("Traceback" in out.out + out.err) == said


def test_errors_in_the_log_say_nothing_the_user_said(monkeypatch, capsys):
    try:
        raise ValueError("my secret question")
    except ValueError as e:
        starting._trace(ValueError, e, e.__traceback__, " in a thread")
    out = capsys.readouterr().out
    assert "ValueError" in out and "test_install.py" in out and "secret" not in out
    assert starting.problem(OSError(13, "no way")).startswith("PermissionError") and starting.problem(KeyError("secret")) == "KeyError"


def test_searches_are_not_printed(monkeypatch, capsys, tmp_path):
    class Search:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def text(self, query, max_results=3): return [{"title": "t", "body": "b"}]
    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=Search))
    e = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False)
    monkeypatch.setattr(e, "_launch", lambda target: None)
    e._web_search("symptoms of flu")
    e._handle_spotify("play sad songs on spotify")
    out = capsys.readouterr().out
    assert "flu" not in out and "sad" not in out and "1 results" in out


# ── One Angel at a time ───────────────────────────────────
@pytest.fixture
def door():
    here, calls = starting.take_place(0), []
    starting.answer_knocks(here, {"come back": lambda: calls.append("come back"), "awake?": lambda: "here"})
    yield here.getsockname()[1], calls
    here.close()


def test_a_second_start_talks_to_the_first(door):
    port, calls = door
    assert starting.knock("come back", port) == "ok" and calls == ["come back"]
    assert starting.knock("awake?", port) == "here"
    with pytest.raises(OSError):
        starting.take_place(port)


def test_only_the_same_angel_and_no_web_page(door, monkeypatch):
    port, calls = door
    with socket.create_connection(("127.0.0.1", port)) as s:
        s.sendall(f"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\ncome back {starting.KEY}\n".encode())
        s.settimeout(2)
        assert s.recv(10) == b""
    with socket.create_connection(("127.0.0.1", port)) as s:
        s.sendall(b"come back 123456789012\n")
        assert s.recv(10) == b"other"
    assert not calls


def test_somebody_else_who_is_signed_in_cannot_close_her():
    here, calls, asked = starting.take_place(0), [], []
    port = here.getsockname()[1]
    starting.answer_knocks(here, {"close": lambda: calls.append("close"), "awake?": lambda: "here"}, lambda who, to: asked.append((who, to)))
    assert starting.knock("close", port) == "other" and starting.knock("awake?", port) == "here"
    here.close()
    assert not calls and len(asked) == 1 and asked[0][1] == port != asked[0][0]


@pytest.mark.skipif(os.name == "nt", reason="the folder of the user sees to it on Windows")
def test_only_the_user_reads_the_log(monkeypatch, tmp_path):
    monkeypatch.setattr(starting, "LOG", str(tmp_path / "angel.log"))
    starting.log("hello")
    assert os.stat(tmp_path / "angel.log").st_mode & 0o777 == 0o600


def test_nobody_answers():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        assert starting.knock("come back", s.getsockname()[1]) == ""


def test_opened_twice_ends_quietly_and_she_comes_forward(monkeypatch, door, capsys):
    port, calls = door
    monkeypatch.setattr(angel, "HERE_PORT", port)
    monkeypatch.setattr(sys, "argv", ["angel.py"])
    monkeypatch.setattr(angel, "AngelEngine", lambda: pytest.fail("a second Angel started"))
    assert angel.main() is None and calls == ["come back"]


def test_opened_once_more_she_shows_herself(monkeypatch):
    sent, pages = [], []
    monkeypatch.setattr(angel, "open_page", lambda: pages.append(1))
    e = types.SimpleNamespace(_loop=1, _reachable=True, _clients={1}, _window=1, _emit=lambda kind, data: sent.append(kind))
    monkeypatch.setattr(angel, "engine", e)
    assert angel.awake() == "here" and angel.KNOCKS["come back"]() is None and sent == ["come_back"]
    monkeypatch.setattr(angel, "in_browser", lambda: True)
    e._clients = set()                          # her page was closed: it opens again
    angel.KNOCKS["come back"]()
    time.sleep(0.1)
    assert pages == [1] and angel.awake() == "awake"


def test_waiting_for_the_one_before():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.4)"])
    assert starting.alive(p.pid) and not starting.wait_gone(p.pid, 0.05)
    p.wait()
    assert starting.wait_gone(p.pid, 5) and starting.alive(os.getpid())


def test_reminders_are_there_before_anything_slow(monkeypatch, tmp_path):
    e = angel.AngelEngine(db_path=str(tmp_path / "t.db"), autostart=False)
    e._memory.add_reminder(time.time() + 3600, "call mom")
    seen = []

    def slow():
        seen.append([t.label for t in e._reminders.pending()])
        raise SystemExit
    monkeypatch.setattr(e, "_init_gemini", slow)
    monkeypatch.setattr(e, "_wake_local_ai", lambda: None)
    with pytest.raises(SystemExit):
        e._init_all()
    e._reminders.cancel_all()
    assert seen == [["call mom"]]


# ── Is everything there, shortcuts, start with the computer ──
def test_setup_only_when_something_is_missing(home):
    lock = home / "overlay" / "package-lock.json"
    dist = home / "overlay" / "node_modules" / "electron" / "dist"
    dist.mkdir(parents=True)
    lock.write_text(json.dumps({"packages": {"node_modules/electron": {"version": "45.1.0"}}}))
    assert not starting.prepared()
    (dist / "version").write_text("v45.1.0")
    assert starting.prepared()
    lock.write_text(json.dumps({"packages": {"node_modules/electron": {"version": "46.0.0"}}}))
    assert not starting.prepared()              # an update brought a newer window
    (dist / "version").write_text("46.0.0")
    (home / "requirements.txt").write_text("a\nb\n")
    assert not starting.prepared()


@pytest.fixture
def linux(monkeypatch, tmp_path):
    monkeypatch.setattr(starting, "NT", False)
    monkeypatch.setattr(starting, "MAC", False)
    monkeypatch.setattr(starting, "HERE", "/home/sam/it's 100% \"her\" $HOME")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config" / "autostart" / "angel.desktop"


def test_linux_menu_entry(linux):
    text = starting.desktop_entry()
    exe = re.search(r"^Exec=(.*)$", text, re.M)[1]
    assert exe.startswith('sh "/home/sam/it\'s 100%% \\\\"her\\\\" \\\\$HOME') and exe.endswith('ANGEL.sh"')
    assert "Terminal=false" in text and "StartupWMClass=angel-overlay" in text and text.count("[Desktop Action ") == 3


def test_linux_starts_with_the_computer(linux):
    assert not starting.starts_with_computer()
    assert starting.start_with_computer(True) and " auto\n" in linux.read_text()
    linux.write_text(linux.read_text().replace("enabled=true", "enabled=false"))      # switched off in the settings of the desktop
    assert not starting.starts_with_computer()
    assert starting.start_with_computer(True) and not starting.start_with_computer(False) and not linux.exists()


def test_mac_starts_with_the_computer(monkeypatch, tmp_path):
    import plistlib
    said = []
    monkeypatch.setattr(starting, "NT", False)
    monkeypatch.setattr(starting, "MAC", True)
    monkeypatch.setattr(starting, "HOME", str(tmp_path))
    monkeypatch.setattr(starting.os, "getuid", lambda: 501, raising=False)
    off = f'"{starting.APP_ID}" => disabled'
    monkeypatch.setattr(starting.subprocess, "run", lambda a, **k: said.append(a) or types.SimpleNamespace(stdout=off if off in said else "", returncode=0))
    os.makedirs(os.path.join(starting.app(), "Contents", "Resources"))
    open(os.path.join(starting.app(), "Contents", "Resources", "made.txt"), "w").close()
    assert starting.start_with_computer(True)
    with open(starting.start_file(), "rb") as f:
        assert plistlib.load(f)["ProgramArguments"] == ["/usr/bin/open", "-g", starting.app()]
    said.append(off)
    assert not starting.starts_with_computer()
    assert not starting.start_with_computer(False) and not os.path.exists(starting.start_file())


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_windows_shortcut(monkeypatch, tmp_path):
    folder = tmp_path / "Sam O'Neil हिन्दी"
    (folder / ".venv" / "Scripts").mkdir(parents=True)
    exe = folder / ".venv" / "Scripts" / "pythonw.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(starting, "HERE", str(folder))
    monkeypatch.setattr(starting, "PYTHON", str(exe)[:-5] + ".exe")
    link = str(tmp_path / "Angel.lnk")
    starting.make_link(link)
    data = open(link, "rb").read()
    assert starting.link_is_hers(link) and starting.WINDOWS_ID.encode("utf-16-le") in data and "start.pyw".encode("utf-16-le") in data
    monkeypatch.setattr(starting, "HERE", str(tmp_path / "another"))
    assert not starting.link_is_hers(link)


# ── Looking for a new version ─────────────────────────────
@pytest.mark.parametrize("text, want", [("v3.10.1", (3, 10, 1)), ("3.1", (3, 1, 0)), ("3.0.0\n", (3, 0, 0)), ("latest", ()), ("v3.1.0-beta", ()), (None, ()), ("3.1.0; rm", ())])
def test_version_numbers(text, want):
    assert update.number(text) == want


def test_finds_a_newer_version(home, github):
    github.publish(body="## New\r\n* **Faster** and [nicer](https://example.com)\n<img src=x>")
    assert update.look() and update._now["newer"] == "3.1.0" and update._now["notes"] == "New\n• Faster and nicer"
    path, headers = github.asked[0]
    assert path == "/latest" and headers["User-Agent"] == "Angel" and "Cookie" not in headers and "3.0.0" not in str(headers)


def test_answers_that_are_no_update(home, github):
    for version in ("3.0.0", "2.9.9"):
        github.publish(version=version)
        assert not update.look() and update._now["newer"] == ""
    for more in ({"tag": "nightly"}, {"prerelease": True}, {"draft": True}, {"assets": []}, {"assets": None}):
        github.publish(**more)
        assert not update.look()
    github.files["/latest"] = 404
    assert not update.look()
    for odd in (b"<html>login</html>", b"[]", b'{"tag_name": "v9.0.0", "assets": [7]}', 500):
        github.files["/latest"] = odd
        with pytest.raises(OSError):
            update.look()


def test_only_files_of_her_own_project(home, github, monkeypatch):
    github.publish()
    monkeypatch.delenv("ANGEL_RELEASES")
    assert not update.look()


def test_check_says_how_it_went(home, github, girl):
    github.publish()
    update.message(girl, {"type": "check_updates"})
    assert girl.sent[-1][1]["newer"] == "3.1.0" and not girl.sent[-1][1]["busy"]
    github.publish(version="3.0.0")
    update.message(girl, {"type": "check_updates"})
    assert states(girl)[-1] == "You have the newest version."
    github.files["/latest"] = 503
    update.message(girl, {"type": "check_updates"})
    assert states(girl)[-1] == update.OFFLINE


class Enough(BaseException):
    pass


def watched(girl, monkeypatch, rounds=3):
    """Let the daily look go round a few times"""
    naps = []

    def nap(seconds):
        naps.append(seconds)
        if len(naps) > rounds:
            raise Enough
    monkeypatch.setattr(update.time, "sleep", nap)
    with pytest.raises(Enough):
        update.watch(girl)
    return naps


def test_she_tells_it_once_and_at_a_good_moment(home, github, girl, monkeypatch):
    github.publish()
    girl._in_game = lambda: True
    assert watched(girl, monkeypatch)[0] >= 60 and not girl.said
    girl._in_game = lambda: False
    watched(girl, monkeypatch)
    assert len(girl.said) == 1 and "3.1.0" in girl.said[0]
    watched(girl, monkeypatch)
    assert len(girl.said) == 1


def test_once_a_day_and_not_when_switched_off(home, github, girl, monkeypatch):
    github.publish(version="3.0.0")
    watched(girl, monkeypatch, 5)
    assert len(github.asked) == 1
    update.keep(checked=time.time() - update.DAY - 5)
    monkeypatch.setenv("UPDATES", "off")
    watched(girl, monkeypatch)
    assert len(github.asked) == 1
    monkeypatch.setenv("UPDATES", "on")
    watched(girl, monkeypatch)
    assert len(github.asked) == 2 and not girl.said


def test_no_internet_is_no_problem(home, github, girl, monkeypatch):
    github.files["/latest"] = 500
    watched(girl, monkeypatch, 5)
    assert len(github.asked) == 1 and not girl.said and not girl.sent
    assert settings.row("UPDATES").page == "computer"


# ── Downloading ───────────────────────────────────────────
def test_a_broken_download_goes_on(home, github, tmp_path):
    data, turns = os.urandom(300_000), []

    def shaky(r):
        start = int(re.match(r"bytes=(\d+)-", r.headers.get("Range", "bytes=0-"))[1])
        turns.append(start)
        r.send_response(206 if start else 200)
        r.send_header("Content-Length", str(len(data) - start))
        r.end_headers()
        r.wfile.write(data[start:] if len(turns) == 3 else data[start:start + 100_000])
        r.close_connection = True
    github.files["/x"] = shaky
    update.fetch(github.at + "/x", str(tmp_path / "x"), hashlib.sha256(data).hexdigest())
    assert (tmp_path / "x").read_bytes() == data and turns == [0, 100_000, 200_000]


def test_a_damaged_download_is_never_used(home, github, tmp_path):
    github.files["/x"] = b"something else"
    with pytest.raises(OSError):
        update.fetch(github.at + "/x", str(tmp_path / "x"), "0" * 64)
    assert list(tmp_path.glob("x*")) == []


@pytest.mark.parametrize("data", [b"no zip", release(top=".."), release(**{"../../evil.py": "x"}), release(**{"C:/evil.py": "x"}), release("3.2.0")])
def test_strange_zips(home, tmp_path, data):
    (tmp_path / "z.zip").write_bytes(data)
    with pytest.raises(update.Trouble):
        update.unpack(str(tmp_path / "z.zip"), str(tmp_path / "new"), "3.1.0")
    assert not list(tmp_path.rglob("evil.py"))


# ── Changing into it ──────────────────────────────────────
@pytest.fixture
def ready(home, github, girl, monkeypatch):
    """Everything is downloaded. .run() is the part when she is closed."""
    github.publish()
    monkeypatch.setattr(update, "again", lambda e, *what: girl.sent.append(("again", {"what": what, "state": ""})))
    monkeypatch.setattr(update.time, "sleep", lambda s: None)
    monkeypatch.setattr(starting, "prepared", lambda: True)
    monkeypatch.setattr(update, "works", lambda: True)
    monkeypatch.setattr(starting, "settle", lambda again=False: None)
    update.message(girl, {"type": "update"})
    return home


def test_a_whole_update(ready, girl):
    assert ("again", {"what": ("apply",), "state": ""}) in girl.sent and "Downloading version 3.1.0: 100%" in states(girl) and not girl._busy.locked()
    assert update.apply()
    text = lambda n: (ready / n).read_text()  # noqa: E731
    assert (text("angel.py"), text("VERSION"), text("brand/new.py")) == ("new", "3.1.0", "hello")
    assert not (ready / "gone.py").exists() and not (ready / "sub").exists()
    assert (text(".env"), text("angel_memory.db"), text("avatars/mine.vrm"), text("notes of mine.txt")) == ("CALL_ME=Sam", "chats", "my avatar", "keep me")
    update.arrived()
    assert not (ready / ".update" / "backup").exists() and update.kept()["result"] == "new" and "gone.py" not in update.hers() and "brand/new.py" in update.hers()
    update._arrived(girl)
    update._arrived(girl)
    assert len(girl.said) == 1 and "version 3.1.0" in girl.said[0]


@pytest.mark.parametrize("what", ["works", "set_up", "put"])
def test_when_it_fails_the_old_one_is_back(ready, girl, monkeypatch, what):
    before = {p.relative_to(ready).as_posix(): p.read_bytes() for p in ready.rglob("*") if p.is_file() and ".update" not in p.parts}
    if what == "works":
        monkeypatch.setattr(update, "works", lambda: False)
    elif what == "set_up":
        monkeypatch.setattr(starting, "prepared", lambda: False)
        monkeypatch.setattr(starting, "set_up", lambda: (ready / ".venv" / "installed.txt").write_text("half") and False)
    else:
        copy = update._copy

        def full(a, b):
            if a.endswith("soul.py") and "backup" not in a and "backup" not in b:
                raise OSError(28, "No space left on device")
            copy(a, b)
        monkeypatch.setattr(update, "_copy", full)
    assert not update.apply()
    after = {p.relative_to(ready).as_posix(): p.read_bytes() for p in ready.rglob("*") if p.is_file() and ".update" not in p.parts}
    assert after == before
    update._arrived(girl)
    assert "didn't work" in girl.said[0]


def test_switched_off_in_the_middle(ready, monkeypatch):
    put = update.put

    def dark(*a, **k):
        put(*a, **k)
        raise KeyboardInterrupt
    monkeypatch.setattr(update, "put", dark)
    with pytest.raises(KeyboardInterrupt):
        update.apply()
    monkeypatch.delenv("ANGEL_UPDATING")        # the next start is another process
    assert update.going_on() and not update.unfinished()                 # as long as the first one lives
    monkeypatch.setattr(starting, "alive", lambda pid: False)
    assert update.unfinished()
    update.mend()
    assert (ready / "angel.py").read_text() == "old" and (ready / "gone.py").exists() and not (ready / "brand").exists() and not update.unfinished()
    assert [p.name for p in (ready / ".update").iterdir()] == ["state.json"]


def test_an_avatar_in_the_place_of_hers_stays(home, tmp_path):
    new = tmp_path / "new"
    for n, t in {"angel.py": "new", "web/angel.vrm": "a newer avatar"}.items():
        (new / n).parent.mkdir(parents=True, exist_ok=True)
        (new / n).write_text(t)
    (home / "web" / "angel.vrm").write_text("made by Sam")
    update.put(str(new), str(home))
    update.put(str(new), str(home))
    assert (home / "web" / "angel.vrm").read_text() == "made by Sam" and (home / "angel.py").read_text() == "new"


def fresh(tmp_path, **files):
    new = tmp_path / "new"
    for n, t in {"angel.py": "new", **files}.items():
        (new / n).parent.mkdir(parents=True, exist_ok=True)
        (new / n).write_text(t)
    return str(new)


def link(at, to):
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(to), str(at))        # needs no rights, unlike a symbolic link
    else:
        os.symlink(to, at)


def test_files_of_the_user_with_the_name_of_hers(home, tmp_path):
    """Changed ones, and own ones that a new version happens to bring too, are kept beside hers."""
    new = fresh(tmp_path, **{"soul.py": "new soul", "recipes.txt": "hers"})
    (home / "soul.py").write_text("changed by Sam")
    (home / "recipes.txt").write_text("soup")
    for _ in range(2):
        update.put(new, str(home))
    assert (home / "soul.py").read_text() == "new soul" and (home / "soul.py.yours").read_text() == "changed by Sam"
    assert (home / "recipes.txt.yours").read_text() == "soup" and len(list(home.glob("*.yours*"))) == 2
    (home / "recipes.txt").write_text("cake")
    update.put(new, str(home))
    assert (home / "recipes.txt.yours").read_text() == "soup" and (home / "recipes.txt.yours2").read_text() == "cake"


def test_a_folder_with_a_project_of_the_user(tmp_path):
    place = tmp_path / "Sam's [project] देव & 100%"
    place.mkdir()
    (place / "README.md").write_text("my project")
    update.put(fresh(tmp_path, **{"README.md": "Angel"}), str(place))
    assert (place / "README.md.yours").read_text() == "my project" and (place / "README.md").read_text() == "Angel"


def test_links_to_other_places_are_never_followed(home, tmp_path):
    """Nothing outside of her folder is written or deleted, whatever her list or a link says."""
    away = tmp_path / "away"
    (away / "__pycache__").mkdir(parents=True)
    for n in ("page.js", "x.py", "__pycache__/x.pyc"):
        (away / n).write_text("Sam's")
    link(home / "linked", away)
    with open(home / "FILES.txt", "a", encoding="utf-8") as f:
        f.writelines(f"{'0' * 64}  {n}\n" for n in ("linked/x.py", "../away/x.py", "..\\away\\x.py", "sub/../../away/x.py", str(away / "x.py"), ".. /away/x.py"))
    update.put(fresh(tmp_path), str(home))
    with pytest.raises(PermissionError):
        update.put(fresh(tmp_path, **{"linked/page.js": "hers"}), str(home))
    assert sorted(p.relative_to(away).as_posix() for p in away.rglob("*") if p.is_file() and p.read_text() == "Sam's") == ["__pycache__/x.pyc", "page.js", "x.py"]


def test_going_back_leaves_other_zips_alone(home):
    (home / ".update").mkdir(exist_ok=True)
    for n in ("angel.zip", "angel.zip.1234.part", "holiday.zip"):
        (home / ".update" / n).write_text("x")
    update.clean_up()
    assert [p.name for p in (home / ".update").glob("*zip*")] == ["holiday.zip"]


@pytest.mark.parametrize("wrong, want", [("sums", "couldn't check"), ("size", "damaged"), ("zip", "download didn't work"), ("room", "room on the disk"), ("offline", "download didn't work")])
def test_a_failed_update_says_what_to_do(home, github, girl, monkeypatch, wrong, want):
    github.publish()
    monkeypatch.setattr(update, "again", lambda *a: pytest.fail("she closed"))
    if wrong == "sums":
        github.files["/SHA256SUMS.txt"] = b"nothing"
    elif wrong == "size":
        told = json.loads(github.files["/latest"])
        told["assets"][0]["size"] += 1
        github.files["/latest"] = json.dumps(told).encode()
    elif wrong == "zip":
        github.files["/angel.zip"] = b"x" * len(github.files["/angel.zip"])
    elif wrong == "room":
        monkeypatch.setattr(update.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=1000))
    else:
        github.files["/latest"] = 500
    update.message(girl, {"type": "update"})
    assert want in states(girl)[-1] and not girl.sent[-1][1]["busy"] and (home / "angel.py").read_text() == "old" and not girl._busy.locked()


def test_a_developer_copy_is_never_touched(home, github, girl, monkeypatch):
    (home / ".git").mkdir()
    github.publish()
    for kind in ("update", "check_updates"):
        update.message(girl, {"type": kind})
        assert "developer copy" in states(girl)[-1]
    watched(girl, monkeypatch)
    assert not github.asked and update.about()["developer"]


def test_over_a_very_old_version(home, tmp_path):
    (home / "FILES.txt").unlink()
    for n in ("docs/hello.png", "docs/of mine.txt", "tests/conftest.py"):
        (home / n).parent.mkdir(exist_ok=True)
        (home / n).write_text("x")
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "angel.py").write_text("new")
    update.put(str(tmp_path / "new"))
    assert not (home / "docs/hello.png").exists() and not (home / "tests").exists()
    assert (home / "docs/of mine.txt").exists() and (home / "soul.py").exists() and (home / ".env").exists()
    assert list(update.hers()) == ["angel.py"]


def test_nothing_is_ever_put_into_a_developer_copy(home, tmp_path):
    (home / ".git").mkdir()
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "angel.py").write_text("new")
    with pytest.raises(PermissionError):
        update.put(str(tmp_path / "new"))
    assert (home / "angel.py").read_text() == "old"


def test_autostart_tells_the_real_state(home, girl, monkeypatch):
    now = []
    monkeypatch.setattr(starting, "starts_with_computer", lambda: bool(now))
    monkeypatch.setattr(starting, "start_with_computer", lambda on: now.append(1))
    update.message(girl, {"type": "autostart", "on": True})
    assert girl.sent[-1][1]["autostart"] is True

    def no(on): raise OSError("not allowed")
    monkeypatch.setattr(starting, "start_with_computer", no)
    now.clear()
    update.message(girl, {"type": "autostart", "on": True})
    assert girl.sent[-1][1]["autostart"] is False and "didn't work" in girl.sent[-1][1]["state"]


def test_every_library_she_uses_is_installed():
    """A library that only came along with another one is missing on a new computer the day the other one drops it."""
    import ast
    import glob
    with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as f:
        named = {re.split(r"[^\w-]", line, maxsplit=1)[0].lower() for line in f if line.strip() and not line.startswith("#")}
    package = {"PIL": "pillow", "Xlib": "python-xlib", "dotenv": "python-dotenv", "google": "google-genai", "edge_tts": "edge-tts", "faster_whisper": "faster-whisper", "Quartz": "pyobjc-framework-quartz",
               "AppKit": "pyobjc-framework-quartz", "Foundation": "pyobjc-framework-quartz", "objc": "pyobjc-framework-quartz", "ApplicationServices": "pyobjc-framework-applicationservices"}
    extra = {"TTS", "torch", "pygame"}          # she works without them
    files = glob.glob(os.path.join(ROOT, "*.py")) + [os.path.join(ROOT, "start.pyw")]
    own = {os.path.splitext(os.path.basename(f))[0] for f in files}
    for file in files:
        with open(file, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            for m in [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else []:
                m = m.split(".")[0]
                assert m in sys.stdlib_module_names or m in own | extra or package.get(m, m) in named, f"{m} in {file}"


# ── The files of a release ────────────────────────────────
@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, ".git")), reason="only in a git folder")
def test_a_release_has_everything_and_nothing_private(tmp_path):
    import pack
    sums = pack.pack(str(tmp_path))
    names = zipfile.ZipFile(tmp_path / "angel.zip").namelist()
    assert all(n.startswith("Angel/") for n in names) and not [n for n in names if re.search(r"/(?:tests|\.github|\.lab|docs|\.env)(?:/|$)|\.db|\.wav|\.log", n)]
    for need in ("angel.py", "VERSION", "start.pyw", "starting.py", "update.py", "ANGEL.bat", "ANGEL.sh", "uninstall.ps1", "uninstall.sh", "requirements.txt", ".env.example", "web/angel.vrm", "overlay/main.js"):
        assert "Angel/" + need in names, need
    assert update.sum_of((tmp_path / "SHA256SUMS.txt").read_text(), "angel.zip") == sums["angel.zip"]


def test_the_version_file():
    assert update.number(open(os.path.join(ROOT, "VERSION")).read())


@pytest.mark.skipif(os.name != "nt", reason="Windows")
@pytest.mark.parametrize("computer, user, forbidden", [
    (None, None, False), ({"EnableScripts": 0}, None, True), (None, {"EnableScripts": 0}, True),
    ({"EnableScripts": 1, "ExecutionPolicy": "RemoteSigned"}, {"EnableScripts": 0}, False), ({"EnableScripts": 1, "ExecutionPolicy": "AllSigned"}, None, True)])
def test_where_scripts_are_forbidden_uninstall_says_so_and_how_to_do_it_by_hand(monkeypatch, computer, user, forbidden):
    """There "Uninstall" in the Windows settings only showed a window for a moment, and she stayed. The rule is respected, but the user is told."""
    import contextlib
    import winreg
    rules, entry = {winreg.HKEY_LOCAL_MACHINE: computer, winreg.HKEY_CURRENT_USER: user}, {}

    def value(key, name):
        if name not in key:
            raise FileNotFoundError(name)
        return key[name], 1

    def rule(whose, path):
        assert "Policies" in path
        if rules[whose] is None:
            raise FileNotFoundError(path)
        return contextlib.nullcontext(rules[whose])
    monkeypatch.setattr(winreg, "OpenKey", rule)
    monkeypatch.setattr(winreg, "QueryValueEx", value)
    monkeypatch.setattr(winreg, "CreateKey", lambda *a: contextlib.nullcontext(entry))
    monkeypatch.setattr(winreg, "SetValueEx", lambda key, name, a, b, value: key.update({name: value}))
    starting.register()
    script = os.path.join(starting.HERE, "uninstall.ps1")
    plain = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{script}"'
    assert entry["QuietUninstallString"] == plain + " -Quiet"
    assert (entry["UninstallString"] == plain) is not forbidden
    if forbidden:
        assert entry["UninstallString"].endswith('starting.py" by_hand') and "powershell" not in entry["UninstallString"]
    told = starting.by_hand()
    assert starting.HERE in told and "angel_memory.db" in told and "Installed apps" in told


def test_a_browser_nobody_used_yet_shows_her_and_not_its_own_welcome(monkeypatch, tmp_path):
    import angel
    import apps
    browser, started = tmp_path / "chrome", []
    browser.write_text("")
    monkeypatch.setattr(apps, "browser", lambda: str(browser))
    monkeypatch.setattr(angel.subprocess, "Popen", lambda args, **_: started.append(args))
    angel.open_page()
    assert len(started) == 1 and started[0][1].startswith("--app=http://127.0.0.1:")
    assert "--no-first-run" in started[0]


@pytest.mark.skipif(os.name != "nt", reason="only Windows hands over such numbers")
def test_restarts_when_windows_left_wrong_numbers_as_her_output():
    """A real program without a console, like hers: before, starting another one failed with WinError 6 or 50"""
    code = """if True:
        import ctypes, os, subprocess, sys
        sys.path.insert(0, sys.argv[1])
        import starting, update
        put = ctypes.WinDLL('kernel32').SetStdHandle
        put.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        def spoil():
            for which in (-10, -11, -12): put(which & 0xffffffff, 0x7ffc)
        def starts():
            try: return subprocess.run([sys.executable, '-c', ''], capture_output=True, creationflags=0x08000000).returncode == 0
            except OSError: return False
        spoil()
        said = [starts()]
        starting.real_output()
        said.append(starts())
        spoil()                                     # and also when something spoils them later
        real, tried = subprocess.Popen, []
        def popen(command, **how):
            tried.append(real([sys.executable, '-c', ''], **{k: v for k, v in how.items() if k != 'cwd'}).wait())
        subprocess.Popen = popen
        os._exit = lambda code: said.append(tried == [0])
        class Her:
            def leave(self): os.write(1, repr((said, tried)).encode())
        update.again(Her(), 'apply')
        os.write(1, repr(said).encode())
    """
    done = subprocess.run([sys.executable, "-c", code, os.path.dirname(os.path.abspath(update.__file__))], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, creationflags=0x08000000,
                          env={k: v for k, v in os.environ.items() if k != "ANGEL_CONSOLE"})
    assert done.stdout.startswith("([False, True], [0])"), done.stdout + done.stderr[-1500:]
