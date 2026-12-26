"""How she looks and moves: orders, her mouth, sleeping while the user is away, avatars of the user's own, and the page's modules in Node."""
import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import looks          # noqa: E402
import settings       # noqa: E402
import soul           # noqa: E402


class Her:
    """Just enough of the engine"""
    def __init__(self):
        self.sent, self.asides = [], []
        self._mate, self._hidden, self._working, self._chatty = object(), False, False, True
        self.idle, self.locked = 1.0, False
        self._speaking = type("E", (), {"is_set": lambda s: False})()

    def _emit(self, kind, data):
        self.sent.append((kind, data))

    def _reply_aside(self, text):
        self.asides.append(text)

    def _user_idle(self):
        return self.idle

    def _locked(self):
        return self.locked


@pytest.fixture
def her(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    for name in ("SIZE", "AVATAR", "MANNER", "CALL_ME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(looks, "FOLDER", str(tmp_path / "avatars"))
    looks._known.clear()
    looks._coming.clear()
    return Her()


# ── Orders ────────────────────────────────────────────────
@pytest.mark.parametrize("said, does", [
    ("dance", "dance"), ("Dance for me!", "dance"), ("Angel, can you dance please?", "dance"), ("do a little dance", "dance"), ("sleep", "sleep"), ("go to sleep", "sleep"), ("take a nap", "sleep"),
    ("wake up", "wake"), ("Sit down", "sit"), ("sit on the window", "window"), ("go and sit on my browser window please", "window"), ("Angel, sit on this tab", "window"), ("hop onto the app", "window"), ("stand up please", "stand"), ("turn around", "spin"), ("jump", "hop"), ("smile", "smile"), ("take a bow", "bow"), ("go left", "left"), ("go to the right side", "right"),
    ("move to the left side of the screen", "left"), ("go to the corner", "corner"), ("you're in my way", "corner"), ("come here", "here"), ("come to my mouse", "here"), ("stop dancing", "stop")])
def test_orders(her, said, does):
    assert looks.meant(said) and looks.answer(her, said)
    assert ("act", {"what": does}) in her.sent


@pytest.mark.parametrize("said", ["make the window bigger", "sit this one out", "play a dance song", "turn around the picture", "put the computer to sleep", "wake me up at 7", "jump to the next song", "stand by me",
    "dance music", "go to youtube", "move the mouse left", "go to sleep for today", "come on", "sleep mode", "how do I dance", "be a good girl", "bow and arrow", "run", "stop", "turn left at the lights", "make it bigger", "", "smile " * 40])
def test_not_an_order(her, said):
    assert looks.answer(her, said) is None and not looks.meant(said) and not her.sent


def test_sizes(her):
    assert "SIZE" in {r.name for r in settings.ROWS} and [c[0] for c in settings.row("SIZE").choices] == list(looks.SIZES)
    looks.answer(her, "make yourself bigger")
    assert settings.value("SIZE") == "Large"
    looks.answer(her, "grow")
    assert settings.value("SIZE") == "Extra large" and "as big as" in looks.answer(her, "get even bigger")
    looks.answer(her, "make yourself tiny")
    assert settings.value("SIZE") == "Tiny" and "lose me" in looks.answer(her, "shrink")
    looks.answer(her, "be a normal size")
    assert settings.value("SIZE") == "Medium"


def test_other_orders(her):
    looks.answer(her, "change your avatar")
    assert her.sent == [("open_settings", {"page": "looks"})]
    her._mate, her._hidden, her.sent = None, True, []
    assert "come back" in looks.answer(her, "dance") and not her.sent          # nobody would see it


# ── Her mouth ─────────────────────────────────────────────
def read(plan):
    parts = re.findall(r"(\d+)([aiueonm.])", plan)
    assert "".join(n + s for n, s in parts) == plan
    return [(int(n), s) for n, s in parts]


def test_the_mouth_follows_the_words():
    parts = read(looks.lips([(0.1, 0.4, "mama"), (0.6, 0.3, "see")]))
    assert parts[0] == (10, ".") and [s for _, s in parts] == list(".mama.ni") and sum(n for n, _ in parts) == 90        # exactly as long as the sound
    assert [s for _, s in read(looks.lips([(0, 1, "boot")]))] == list("mun") and looks.lips([]) == "" and looks.lips([(0, 1, "...")]) == ""


@pytest.mark.parametrize("word, sounds", [("か", "a"), ("मुझे", "u"), ("привет", "i"), ("안녕", "a"), ("سلام", "a"), ("Größe", "o"), ("你好", "aeio")])
def test_every_writing_opens_the_mouth(word, sounds):
    assert {s for _, s in read(looks.lips([(0, 1, word)]))} & set(sounds)


def test_guessed_times_fill_the_sound():
    words = looks.spread("Hello there, how are you?", 2)
    assert len(words) == 5 and words[0][0] < 0.2 and 1.2 < words[-1][0] + words[-1][1] < 2 and all(a[0] + a[1] <= b[0] + 1e-6 for a, b in zip(words, words[1:]))


# ── Away and back ─────────────────────────────────────────
def test_she_sleeps_while_nobody_is_there(her, monkeypatch):
    now = [1e6]
    monkeypatch.setattr(looks.time, "time", lambda: now[0])
    company = looks.Company(her)

    def look(idle, later=3, playing=False, locked=False):
        now[0] += later
        her.idle, her.locked, her.sent = idle, locked, []
        company.look(playing)
        return [(k, d["on"]) for k, d in her.sent]
    assert look(300) == [] and look(700, playing=True) == [] and look(700) == [("away", True)] and look(703) == []
    assert look(1) == [("away", False)] and not her.asides                      # only ten minutes: no big hello
    assert look(1, locked=True) == [("unseen", True), ("away", True)]
    assert look(1, 4 * 3600) == [("unseen", False), ("away", False)]
    time.sleep(0.1)
    assert her.asides and her.asides[0] in soul.lines("welcome_back")
    look(700), look(1, 3600)
    time.sleep(0.1)
    assert len(her.asides) == 1                                                 # once in a few hours is enough


# ── Avatars ───────────────────────────────────────────────
def avatar(new=False, change=None, bones=None):
    """The head of a tiny VRM file"""
    bones = sorted(looks._NEEDS if bones is None else bones)
    vrm = ({"VRMC_vrm": {"humanoid": {"humanBones": {b: {"node": 0} for b in bones}}, "meta": {"name": "Nova", "authors": ["Sam"], "licenseUrl": "https://vrm.dev/licenses/1.0/"}}} if new else
           {"VRM": {"humanoid": {"humanBones": [{"bone": b, "node": 0} for b in bones]}, "meta": {"title": "Mimi", "author": "Sara", "licenseName": "CC_BY"}}})
    data = {"asset": {"version": "2.0"}, "extensions": vrm, "nodes": [{}], **(change or {})}
    text = json.dumps(data).encode().ljust(1200)
    return struct.pack("<4sIII4s", b"glTF", 2, 20 + len(text), len(text), b"JSON") + text


def bring(her, data, name="My girl.vrm", size=None, step=500, tag="a"):
    answers, at = [], 0
    while at < len(data):
        looks.piece(her, {"id": tag, "name": name, "size": size or len(data), "at": at, "data": base64.b64encode(data[at:at + step]).decode()}, answers.append)
        at += step
    return answers


def test_an_avatar_arrives_in_pieces(her):
    answers = bring(her, avatar())
    assert [a["type"] for a in answers] == ["avatar_next"] * 2 + ["avatar_added"] and answers[0]["at"] == 500
    assert settings.value("AVATAR") == "My girl.vrm" and os.listdir(looks.FOLDER) == ["My girl.vrm"]
    assert looks.avatars() == [("Angel", "Angel", "her own looks"), ("My girl.vrm", "Mimi", "by Sara, licence: CC BY")]
    assert looks.served("My girl.vrm") == os.path.join(looks.FOLDER, "My girl.vrm")
    bring(her, avatar(), "again.vrm")                                           # the same one is kept once
    bring(her, avatar(True))                                                    # another one with the same name doesn't replace it
    assert sorted(os.listdir(looks.FOLDER)) == ["My girl 2.vrm", "My girl.vrm"] and looks.avatars()[1][2] == "by Sam, licence: VRM licence"


@pytest.mark.parametrize("data, says", [
    (b"MZ" + bytes(2000), "isn't a .vrm"), (avatar() + b"more", "damaged"), (avatar()[:900] + b"\xff" + avatar()[901:], "damaged"), (avatar(bones=["hips", "head"]), "arms or legs"),
    (avatar(change={"extensions": {}}), "not an avatar"), (avatar(change={"images": [{"uri": "https://example.com/x.png"}]}), "other files"), (avatar(change={"meshes": [{}]}), "damaged"),
    (avatar(change={"accessors": [{"count": 9_000_000}], "meshes": [{"primitives": [{"indices": 0}]}]}), "too detailed")])
def test_only_real_avatars(her, data, says):
    with pytest.raises(ValueError, match=re.escape(says)):
        bring(her, data)
    assert os.listdir(looks.FOLDER) == [] and settings.value("AVATAR") == "Angel"           # nothing is left behind


def test_pieces_that_make_no_sense(her):
    start = {"id": "a", "name": "x.vrm", "size": 2000, "at": 0, "data": base64.b64encode(bytes(500)).decode()}
    for wrong in ({"name": "x.exe"}, {"size": looks.LARGEST + 1}, {"at": -1}, {"at": "0"}, {"size": True}, {"data": "%%%"}, {"data": base64.b64encode(bytes(3000)).decode()}):
        with pytest.raises(ValueError):
            looks.piece(her, {**start, **wrong}, lambda a: None)
    looks.piece(her, start, lambda a: None)
    for wrong in ({"at": 700}, {"id": "b", "at": 500}, {"at": 500, "size": 9000}, {"id": "b"}):
        with pytest.raises(ValueError):
            looks.piece(her, {**start, **wrong}, lambda a: None)
    assert len(os.listdir(looks.FOLDER)) == 1


@pytest.mark.parametrize("name, kept", [("../../.env.vrm", "env"), ("C:\\x\\con.vrm", "my con"), ("a/b<c>|d.VRM", "b c d"), ("日本の子.vrm", "日本の子"), ("...vrm", "avatar"), ("Angel.vrm", "my Angel"), ("x" * 300 + ".vrm", "x" * 60)])
def test_names_are_safe(name, kept):
    assert looks._good_name(name) == kept


def test_only_the_list_is_served(her, tmp_path):
    bring(her, avatar())
    (tmp_path / "secret.vrm").write_bytes(avatar())
    open(os.path.join(looks.FOLDER, "bad.vrm"), "wb").write(b"no")
    for name in ("../secret.vrm", "..\\secret.vrm", "bad.vrm", ".env", "", str(tmp_path / "secret.vrm")):
        assert looks.served(name) == ""


def test_an_avatar_that_does_not_work(her):
    bring(her, avatar())
    her.sent.clear()
    looks.failed(her, {"name": "other.vrm", "why": "x"})
    assert not her.asides
    looks.failed(her, {"name": "My girl.vrm", "why": "<b>its body has parts missing", "now": "My girl.vrm"})
    assert settings.value("AVATAR") == "Angel" and "its body has parts missing" not in her.asides[0] or "<" not in her.asides[0]


# ── The page ──────────────────────────────────────────────
NODE = shutil.which("node")


def node(tmp_path, code):
    """Runs a module next to copies of moves.js, face.js and give.js"""
    for name in ("moves.js", "face.js", "give.js"):
        text = open(os.path.join(ROOT, "web", name), encoding="utf-8").read()
        (tmp_path / name.replace(".js", ".mjs")).write_text(re.sub(r"\./(\w+)\.js(\?v=\d+)?", r"./\1.mjs", text), encoding="utf-8")
    (tmp_path / "try.mjs").write_text(code, encoding="utf-8")
    out = subprocess.run([NODE, "try.mjs"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_no_movement_jumps_or_breaks(tmp_path):
    """Every gesture and dance has numbers at every moment, stays within reach, and changes without a jump."""
    bad = node(tmp_path, """
import { GESTURES, DANCES, HOLDS, TALK, Soft, sitting, kneeling, standing, typing } from './moves.mjs';
const bad = [], fine = (name, p) => { for (const n of [...p.at, ...p.elbow, ...p.palm, ...p.fingers, p.curl]) if (!Number.isFinite(n)) return bad.push(name + ' is no number'); if (Math.hypot(...p.at) > 1.7) bad.push(name + ' is out of reach'); };
const numbers = (name, list) => { if (!list.flat().every(Number.isFinite)) bad.push(name); };
for (const [n, g] of Object.entries(GESTURES)) { if (!(g.time > 0.5 && g.time < 6)) bad.push(n + ' time'); for (let t = 0; t <= g.time; t += 0.05) { for (const s of ['left', 'right', 'both']) if (g[s]) fine(n, g[s](t)); for (const s of ['head', 'spine', 'hips']) if (g[s]) numbers(n + s, g[s](t)); } }
for (const [n, d] of Object.entries(DANCES)) for (let t = 0; t <= d.time; t += 0.05) { const m = d.move(t); fine(n, m.arms.left); fine(n, m.arms.right); numbers(n, [m.hips, m.spine, m.head, m.legs.left, m.legs.right, m.yaw || 0]); if (Math.abs(m.hips[3]) > 0.3) bad.push(n + ' bends too far'); }
for (const t of [0, 1.3, 9]) { for (const h of Object.values(HOLDS)) { const p = h(t); fine('hold', p.left || p); } for (const f of TALK) for (const p of Object.values(f(t))) fine('talk', p); numbers('legs', [sitting(t, 1, 1).left, kneeling().left, standing(t, 1).legs.left]); fine('typing', typing(t).left); }
const soft = new Soft(5); let last = soft.step([0], 1 / 60)[0], most = 0;
for (let i = 0; i < 120; i++) { const now = soft.step([1], 1 / 60)[0]; most = Math.max(most, Math.abs(now - last)); last = now; }
if (most > 0.12 || Math.abs(last - 1) > 0.01) bad.push('Soft jumps: ' + most + ' ' + last);
console.log(JSON.stringify([...new Set(bad)]));""")
    assert bad == []


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_her_face(tmp_path):
    got = node(tmp_path, """
import { feeling, FEELINGS, Lips, Blink } from './face.mjs';
const lips = new Lips(); lips.start('10.20a10m20i', 5);
const at = t => { const s = lips.shapes(5 + t); return Object.entries(s).sort((a, b) => b[1] - a[1])[0]; };
const blink = new Blink(); const gaps = []; let shut = false, since = 0;
for (let i = 0; i < 60 * 300; i++) { const s = blink.step(1 / 60); since += 1 / 60; if (s > 0.4 && !shut) { gaps.push(since); since = 0; } shut = s > 0.4; }
const mean = gaps.reduce((a, b) => a + b) / gaps.length;
const planned = [at(0.15)[0], at(0.32)[1] < 0.3, at(0.45)[0], at(2)[1]]; lips.stop();
console.log(JSON.stringify({ planned, none: lips.shapes(5), feelings: ['Oh no, I am so sorry to hear that', 'Yay! That is amazing!', 'The door is blue.'].map(feeling), known: [...Object.keys(FEELINGS)].length > 3, mean, uneven: Math.max(...gaps) / Math.min(...gaps) }));""")
    assert got["planned"] == ["aa", True, "ih", 0] and got["none"] is None
    assert got["feelings"][0] and got["feelings"][1] and got["feelings"][0] != got["feelings"][1] and got["feelings"][2] == ""
    assert got["known"] and 2 < got["mean"] < 7 and got["uneven"] > 3


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_the_page_and_the_engine_agree_about_the_pieces(tmp_path, her):
    (tmp_path / "x.vrm").write_bytes(avatar() + b"")
    got = node(tmp_path, """
import { give, isAvatar } from './give.mjs'; import { openAsBlob } from 'node:fs';
const big = new Uint8Array(100000).map((_, i) => i * 7); const file = new File([big], 'A b.vrm'); const sent = []; let end = null;
const hear = give(file, m => { sent.push(m); setTimeout(() => hear(m.at + 45000 < m.size ? { type: 'avatar_next', id: m.id, at: m.at + 45000 } : { type: 'avatar_added', id: m.id })); }, () => {}, why => {
  const all = Buffer.concat(sent.map(m => Buffer.from(m.data, 'base64')));
  console.log(JSON.stringify({ why, n: sent.length, same: all.equals(Buffer.from(big)), longest: Math.max(...sent.map(m => JSON.stringify(m).length)), is: [isAvatar(file), isAvatar({ name: 'x.png' })] })); });""")
    assert got == {"why": "", "n": 3, "same": True, "longest": got["longest"], "is": [True, False]} and got["longest"] < 64 * 1024


def test_her_window_knows_all_settings():
    assert {"SIZE", "AVATAR", "THEME", "TEXT_SIZE"} <= set(settings.chosen())
    page = open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()
    for size in looks.SIZES:
        assert re.search(rf"(?:'{size}'|\b{size}): \d+", page)
    acts = {a for a, *_ in looks.ACTS} | {"left", "right", "corner", "here", "stop"}
    moves = open(os.path.join(ROOT, "web", "moves.js"), encoding="utf-8").read()
    for a in acts:
        assert f"'{a}'" in page or f"{a}:" in page or re.search(rf"^  {a}: {{", moves, re.M), a


def _contrast(one, two):
    def light(c):
        return sum(k * (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4) for k, v in zip((0.2126, 0.7152, 0.0722), (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))))
    a, b = sorted((light(one), light(two)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_words_can_be_read_in_both_themes():
    css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
    themes = [dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6})", line)) for line in css.splitlines() if "--card:" in line]
    assert len(themes) == 2
    for t in themes:
        for name in ("ink", "soft", "c-busy", "c-good", "c-bad", "c-word", "c-number"):
            assert _contrast(t[name], t["card"]) >= 4.5 and _contrast(t[name], t["raised"]) >= 4.5, (name, t[name])
        assert _contrast(t["heard"], t["on-heard"]) >= 4.5
        assert _contrast(t["on-accent"], t.get("accent") or re.search(r"--accent:\s*(#[0-9a-f]{6})", css)[1]) >= 4.5


def test_no_colour_is_overwritten():
    """Two variables with one name once turned the chat history black."""
    css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
    first, *more = [set(re.findall(r"--([\w-]+):", block)) for block in re.findall(r"^:root\s*\{(.*?)\}", css, re.M | re.S)]
    assert more and not any(first & names for names in more) and "'--big'" in open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_settings_wait_until_her_body_is_there(tmp_path):
    """The engine answers before her body is loaded. Then her size, theme and avatar were lost."""
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    assert "mateEvent?.(" not in app
    waits = re.search(r"let early = .*?\n}\n", app, re.S).group(0)
    ready = re.search(r"\.then\(\(\) => \{ (for .*?toHer\(msg\);)", app).group(1)
    (tmp_path / "early.js").write_text(f"""const window = {{}}, isOverlayMode = true, got = [];\n{waits}
for (const type of ['config', 'windows', 'config', 'lips']) toHer({{ type }});
window.mateEvent = m => got.push(m.type); {ready}\ntoHer({{ type: 'act' }}); console.log(got.join());""", encoding="utf-8")
    assert subprocess.run([NODE, str(tmp_path / "early.js")], capture_output=True, text=True, timeout=30).stdout.strip() == "config,lips,act"


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_the_board_leaves_her_settings_and_her_free(tmp_path):
    code = open(os.path.join(ROOT, "web", "board.js"), encoding="utf-8").read()
    beside = re.search(r"let spot = null;\nfunction beside.*?\n}\n", code, re.S).group(0)
    (tmp_path / "beside.js").write_text("const innerWidth = 1024, innerHeight = 768, kind = 'list';\n" + beside + """
const her = { x0: 880, x1: 1020, y0: 420, y1: 768 }, settings = { x0: 150, y0: 60, x1: 874, y1: 700 };
const [l, t] = beside(settings, her, 700, 400, 340, 200), again = beside(settings, her, 100, 100, 340, 200);
console.log(JSON.stringify([l + 340 <= her.x0, l === 8 && t === 560, again[0] === l]));""", encoding="utf-8")
    assert json.loads(subprocess.run([NODE, str(tmp_path / "beside.js")], capture_output=True, text=True, timeout=30).stdout) == [True, True, True]


def test_high_up_she_only_sits():
    """On a window near the top of the screen there is room for her sitting, not standing."""
    code = open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()
    share = float(re.search(r"const tight = \(\) => .*? H \* ([\d.]+);", code).group(1))
    lowest = float(re.search(r"if \(w\.y < H \* ([\d.]+)", code).group(1))
    assert share >= 1.03 and 0.6 < lowest < share and code.count("tight()") >= 3


def test_a_website_cannot_send_an_avatar(her, monkeypatch):
    """Only her own page may talk to her: a page from the internet, or a program without a page, is turned away before its message is read."""
    import asyncio
    import socket
    import angel
    import websockets
    from websockets.asyncio.client import connect
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    heard = []

    async def handler(ws):
        async for message in ws:
            heard.append(message)
            await ws.send("ok")

    async def go():
        server, results = asyncio.create_task(angel.run_ws()), []
        for origin in ("https://example.com", None, "null", f"http://127.0.0.1:{angel.HTTP_PORT}.example.com", angel.ALLOWED_ORIGINS[0]):
            for _ in range(50):
                try:
                    async with connect(f"ws://127.0.0.1:{port}", origin=origin) as ws:
                        await ws.send(json.dumps({"type": "avatar_piece"}))
                        results.append(await ws.recv())
                    break
                except websockets.exceptions.InvalidStatus as e:
                    results.append(e.response.status_code)
                    break
                except OSError:                     # the server is still opening
                    await asyncio.sleep(0.05)
        server.cancel()
        return results
    monkeypatch.setattr(angel, "WS_PORT", port)
    monkeypatch.setattr(angel, "ws_handler", handler)
    assert asyncio.run(go()) == [403, 403, 403, 403, "ok"] and len(heard) == 1


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_another_movement_begins_softly(tmp_path):
    """A small jump of the pose is made round: the speed never changes at once, and she still arrives."""
    speed, end = node(tmp_path, """
      import { Soft } from './moves.mjs';
      const s = new Soft(5.5), dt = 1 / 60; let last = 0, v = 0, most = 0;
      for (let i = 0; i < 90; i++) { const now = s.step([i < 5 ? 0 : 0.09], dt, 8)[0], speed = now - last; if (i) most = Math.max(most, Math.abs(speed - v)); v = speed; last = now; }
      console.log(JSON.stringify([most, last]));""")
    assert speed < 0.003 and abs(end - 0.09) < 0.001


def test_the_sign_and_the_text_follow_her_looks():
    """Dictation and changed texts came from another part: no fixed colours, and she keeps the sign free"""
    css = open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8").read()
    for line in css.splitlines():
        if re.match(r"\.(mate-sign|board-text|board-buttons)\b", line):
            assert not re.search(r"(?<!-)color:#|font-size:[\d.]+px", line), line
    assert "$('mateSign')" in open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()


def test_lines_under_her_do_not_cover_the_message_box():
    code = open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()
    for one in ("said", "doing", "time"):                       # what she heard, "Waiting for your answer" and the clock of a timer
        assert f"{one}.style.top = line({one}, " in code


@pytest.mark.skipif(not NODE, reason="needs Node.js")
def test_the_second_click_on_yes_stays_with_her(tmp_path):
    """The bubble is gone after the first one: the second one pressed what was behind it. On a Mac that was the wallpaper, and all windows moved away."""
    code = open(os.path.join(ROOT, "web", "mate.js"), encoding="utf-8").read()
    piece = re.search(r"let ignores = null, cursor = '';\n.*?\n}\n", code, re.S).group(0)
    (tmp_path / "hover.js").write_text("""
let now = 1000, open = true, on = {}, sent = [], mouse = { x: 50, y: 60 }, part = false, grab = null;
const performance = { now: () => now }, hypot = Math.hypot, ui = '.mate-bubble.open', board = {}, canvas = { style: {} }, document = { body: { style: {} } };
const addEventListener = (what, f) => { on[what] = f; }, onHer = () => false, overUi = () => open, api = { setIgnoreMouse: v => sent.push(v), setWorking() {} };
""" + piece + """
hover();
on.click?.({ target: { closest: () => true }, clientX: 50, clientY: 60 }); open = false;
hover(); now += 300; hover(); const second = [...sent];
now += 300; hover(); const later = [...sent];
open = true; hover(); on.click?.({ target: { closest: () => true }, clientX: 50, clientY: 60 }); open = false; mouse = { x: 90, y: 60 }; hover();
console.log(JSON.stringify([second, later, sent]));""", encoding="utf-8")
    second, later, elsewhere = json.loads(subprocess.run([NODE, str(tmp_path / "hover.js")], capture_output=True, text=True, timeout=30).stdout)
    assert second == [False]                        # still hers
    assert later == [False, True]                   # half a second later the mouse belongs to the program behind again
    assert elsewhere == [False, True, False, True]  # and at once when it goes somewhere else
