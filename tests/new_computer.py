"""Tries an installed Angel on a test computer: opening, opening twice, restart, start with the computer, updates from a small server that plays GitHub, and removing her.
    <her python> tests/new_computer.py <her folder>
Never run it on a computer where somebody uses Angel: at the end she is removed."""
import hashlib
import http.server
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

FOLDER = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else ""
NT, MAC, HOME = os.name == "nt", sys.platform == "darwin", os.path.expanduser("~")
PORT, files, shaky = 8123, {}, [0]


def expect(what: str, good):
    print("ok   " if good else "WRONG", what, flush=True)
    if not good:
        for name in ("angel.old.log", "angel.log"):
            if os.path.exists(os.path.join(FOLDER, name)):
                print("".join(open(os.path.join(FOLDER, name), encoding="utf-8", errors="replace").readlines()[-60:]))
        sys.exit(1)


def wait(what, seconds=60.0):
    until = time.time() + seconds
    while time.time() < until:
        got = what()
        if got:
            return got
        time.sleep(0.2)


def here() -> bool:
    return starting.knock("awake?") == "here"


def processes() -> list:
    """Every program that runs from her folder"""
    if NT:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.Name) $($_.CommandLine)\" }"],
                             capture_output=True, encoding="utf-8", errors="replace").stdout
        return [line for line in out.splitlines() if re.search(r"angel\.py|start\.pyw|ANGEL\.bat|node_modules.electron", line)]
    out = subprocess.run(["ps", "ax", "-o", "pid=,command="], capture_output=True, encoding="utf-8", errors="replace").stdout
    return [line for line in out.splitlines() if re.search(r"angel\.py|ANGEL\.sh|update\.py apply|node_modules/electron|Angel\.app", line)]


def places() -> list:
    """Where the system knows her: shortcuts, menu, start with the computer, list of programs"""
    found = [starting.app()] if MAC else [os.path.join(starting.folder(k), "Angel.lnk") for k in ("Desktop", "Programs")] if NT else [starting.menu_file()]
    return [p for p in [*found, starting.start_file()] if os.path.exists(p)] + (["registry"] if NT and starting.registered() else [])


def open_her():
    """The way a user does, with the small server in the place of GitHub"""
    env = {**{k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "ANGEL_QUIET")}, "ANGEL_RELEASES": f"http://127.0.0.1:{PORT}/latest"}
    command = [os.path.join(FOLDER, ".venv", "Scripts", "pythonw.exe"), "start.pyw"] if NT else ["sh", "ANGEL.sh"]
    more = {"creationflags": 0x8} if NT else {"start_new_session": True}
    subprocess.Popen(command, cwd=FOLDER, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
    return wait(here)


def settled():
    """Until her window stays. A test Mac without a graphics chip can't draw her: there it closes, and she opens in the browser."""
    def closed():
        with open(os.path.join(FOLDER, "angel.log"), encoding="utf-8", errors="replace") as f:
            return f.read().count("window closed")
    for _ in range(6):
        before = closed()
        time.sleep(6)
        if closed() == before:
            return


def openings() -> int:
    """How often she has started, from her log"""
    return sum(open(os.path.join(FOLDER, n), encoding="utf-8", errors="replace").read().count("Starting up...") for n in ("angel.old.log", "angel.log") if os.path.exists(os.path.join(FOLDER, n)))


def close_her():
    starting.knock("close")
    return wait(lambda: not starting.taken(starting.PORT) and not processes(), 25)


def talk(kind: str, want, seconds=20.0, **more):
    """Send one message, and wait for the first answer that fits"""
    from websockets.exceptions import ConnectionClosed
    from websockets.sync.client import connect
    until, first = time.time() + seconds, kind
    try:
        with connect("ws://127.0.0.1:7772", origin="http://127.0.0.1:7771", max_size=None) as w:
            while time.time() < until:
                if first:
                    w.send(json.dumps({"type": first, **more}))
                    first = ""
                try:
                    m = json.loads(w.recv(timeout=max(0.05, until - time.time())))
                except TimeoutError:
                    break
                if want(m):
                    return m
    except ConnectionClosed:                    # she closes: that is what an update and a restart do
        pass


def about(kind="about", want=lambda m: True, **more) -> dict:
    return talk(kind, lambda m: m.get("type") == "about" and want(m), **more) or {}


def says(text: str, want: str):
    return talk("message", lambda m: m.get("type") == "message" and m.get("role") != "user" and want in m.get("content", ""), content=text)


def version() -> str:
    return open(os.path.join(FOLDER, "VERSION"), encoding="utf-8").read().strip()


def publish(new: str, **change):
    """A new version for the small server: her own files with some changes"""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted({*update.hers(), *change}):
            with open(os.path.join(FOLDER, name), "rb") if name not in change else io.BytesIO(change[name].encode()) as f:
                z.writestr("Angel/" + name, new + "\n" if name == "VERSION" else f.read())
    files["/angel.zip"] = data.getvalue()
    files["/SHA256SUMS.txt"] = f"{hashlib.sha256(files['/angel.zip']).hexdigest()}  angel.zip\n".encode()
    files["/latest"] = json.dumps({"tag_name": "v" + new, "body": "* Faster", "assets": [
        {"name": n, "size": len(files["/" + n]), "browser_download_url": f"http://127.0.0.1:{PORT}/{n}"} for n in ("angel.zip", "SHA256SUMS.txt")]}).encode()


class GitHub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = files.get(self.path)
        if data is None:
            return self.send_error(404)
        start = int(re.match(r"bytes=(\d+)-", self.headers.get("Range", "bytes=0-"))[1])
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        if self.path == "/angel.zip" and shaky[0]:          # the internet goes away in the middle
            shaky[0] -= 1
            self.wfile.write(data[start:start + 5_000_000])
            self.close_connection = True
        else:
            self.wfile.write(data[start:])

    def log_message(self, *a): pass


def main():
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PORT), GitHub).serve_forever, daemon=True).start()
    close_her()
    print("places", places(), flush=True)
    expect("the system knows her", places())

    if NT:
        os.startfile(os.path.join(starting.folder("Desktop"), "Angel.lnk"))
    elif MAC:
        subprocess.run(["open", starting.app()], check=True)
    else:
        entry = re.search(r"^Exec=(.*)$", open(starting.menu_file(), encoding="utf-8").read(), re.M)[1]
        subprocess.Popen(entry.replace("%%", "%"), shell=True, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    expect("she opens from her icon", wait(here))
    if NT:
        black = [p for p in processes() if re.match(r"\d+ (cmd|python|conhost)\.exe", p)]
        expect(f"no black window {black or ''}", not black)
    close_her()

    publish("99.0.1", **{"brand_new.py": "x = 1\n"})
    expect("she opens", open_her())
    settled()
    seen = []
    threading.Thread(target=lambda: seen.append(talk("about", lambda m: m.get("type") == "come_back", 15)), daemon=True).start()
    time.sleep(1.5)
    count = len([p for p in processes() if "angel.py" in p])
    open_her()
    expect("a second start brings the first one to the front", wait(lambda: seen and seen[0] and len([p for p in processes() if "angel.py" in p]) == count, 20))      # the second one needs a moment to end

    if not NT and not subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:       # another user of this computer
        code = "import socket, sys; s = socket.create_connection(('127.0.0.1', 7773)); s.settimeout(20); s.sendall(sys.argv[1].encode()); print(s.recv(99).decode())"
        said = subprocess.run(["sudo", "-n", "-u", "nobody", "/usr/bin/python3", "-c", code, f"close {starting.KEY}\n"], capture_output=True, text=True, cwd="/")
        expect(f"another user cannot close her: {said.stdout.strip()} {said.stderr.strip()[-200:]}", said.stdout.strip() == "other" and here())
        private = [n for n in (".env", "angel.log", "angel_memory.db") if os.stat(os.path.join(FOLDER, n)).st_mode & 0o77]
        expect(f"nobody else can read her settings, log and chats {private or ''}", not private)

    expect("a reminder", says("remind me tomorrow at 5 pm to call mom", "tomorrow at 5 pm"))
    began = openings()
    talk("restart", lambda m: False, 3)
    expect("she restarts", wait(lambda: openings() > began and here()))
    expect("the reminder is still there", says("what reminders do i have", "call mom"))

    for on in (True, False, True):
        told = about("autostart", lambda m: m["autostart"] is on, on=on)
        expect(f"start with the computer: {'on' if on else 'off'}", told and os.path.exists(starting.start_file()) is on)

    with open(os.path.join(FOLDER, "mine.txt"), "w") as f:
        f.write("mine")
    shaky[0] = 2
    expect("she finds a new version", about("check_updates", lambda m: m["newer"] == "99.0.1"))
    talk("update", lambda m: False, 90)
    expect("the update works", wait(lambda: version() == "99.0.1" and here(), 90) and os.path.exists(os.path.join(FOLDER, "brand_new.py")))
    expect("the update left nothing behind", wait(lambda: os.listdir(os.path.join(FOLDER, ".update")) == ["state.json"], 20))
    expect("reminders, files and start with the computer are still there", says("what reminders do i have", "call mom") and os.path.exists(os.path.join(FOLDER, "mine.txt")) and about()["autostart"])

    before = {n: update.digest(os.path.join(FOLDER, n)) for n in update.hers()}
    publish("99.0.2", **{"soul.py": "raise RuntimeError('broken')\n"})
    talk("update", lambda m: False, 90)
    expect("a broken version goes back", wait(here, 90) and version() == "99.0.1")
    expect("with exactly the old files", before == {n: update.digest(os.path.join(FOLDER, n)) for n in update.hers()})

    remove = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(FOLDER, "uninstall.ps1"), "-Quiet"] if NT else ["sh", os.path.join(FOLDER, "uninstall.sh"), "--quiet"]
    out = subprocess.run(remove, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", cwd=HOME)
    print(out.stdout, out.stderr, flush=True)
    expect("she is closed and gone from the system", wait(lambda: not places() and not processes(), 20))
    left = {os.path.relpath(os.path.join(at, f), FOLDER).replace(os.sep, "/") for at, _, names in os.walk(FOLDER) for f in names}
    expect(f"only what belongs to the user stays: {sorted(left)}", {".env", "angel_memory.db", "mine.txt"} <= left and not left & set(before) and not any(n.startswith((".venv", ".uv", ".update", "overlay")) for n in left))


if __name__ == "__main__":
    if not FOLDER or not os.path.exists(os.path.join(FOLDER, "FILES.txt")):
        sys.exit(__doc__)
    if NT and os.path.normcase(sys.executable).startswith(os.path.normcase(FOLDER)):
        sys.exit("Run it with another Python: this one goes when she is removed.")
    # Her own starting.py, from a copy, so nothing keeps her folder busy
    copy = tempfile.mkdtemp()
    for name in ("starting.py", "update.py"):
        with open(os.path.join(FOLDER, name), "rb") as f, open(os.path.join(copy, name), "wb") as g:
            g.write(f.read())
    sys.path.insert(0, copy)
    import starting
    import update
    starting.HERE = update.HERE = FOLDER
    starting.KEY = hashlib.sha256(os.path.normcase(FOLDER).encode()).hexdigest()[:12]
    main()
    print("Everything works.")
