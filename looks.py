"""How Angel looks and moves: orders like "dance" or "sit down", her mouth while she talks, sleeping while the user is away, and avatars of the user's own."""

import base64
import binascii
import json
import os
import re
import secrets
import struct
import threading
import time
import unicodedata

import settings
import soul


# ── Orders ────────────────────────────────────────────────
def _whole(*patterns):
    return re.compile("|".join(patterns), re.I)


_MINE = r"(?: (?:for|with|to|at) (?:me|us))?"
_MORE = r"(?: (?:a )?(?:bit|little)(?: (?:bit|more))?| some more| (?:one|once) more(?: time)?)?"
STOP = _whole(r"stop (?:dancing|moving|walking|sleeping|jumping|spinning)(?: around)?", r"(?:stand|sit|stay|hold) still", r"stop (?:the|that|your) dance")
ACTS = (                                            # what the page does, what the user says, what she answers
    ("dance", _whole(r"(?:do )?(?:(?:a|your|some|another|that) )?(?:(?:little|happy|cute|funny|silly|victory) )*danc(?:e|ing)" + _MINE + _MORE, r"(?:let's|let us|start|keep(?: on)?|i want (?:to see )?you) (?:to )?danc(?:e|ing)" + _MINE,
                     r"show (?:me|us) (?:your (?:dance )?moves|(?:a|your) (?:little )?dance|how you dance)", r"(?:bust|do) (?:a|some|your) moves?", r"can you dance"), "dance"),
    ("sleep", _whole(r"(?:go to |time to |get some |go )?sleep(?: now| well| tight)?", r"go to bed|bed ?time|nap(?: ?time)?|(?:take|have) a (?:little |short )?nap", r"you (?:can|may|should) (?:go to )?(?:sleep|nap|rest)(?: now)?"), "sleep"),
    ("wake", _whole(r"wake up|wakey(?:[ -]wakey)?|(?:stop|no) sleeping|are you (?:asleep|sleeping|awake)", r"(?:good morning )?sleepy ?head"), "wake"),
    ("window", _whole(r"(?:go |come )?(?:and )?(?:sit|hop|jump|climb|get)(?: down| up)? (?:on(?: top of)?|onto) (?:the|this|that|my|a) (?:[\w-]+ )?(?:window|tab|app|browser|program)" + _MINE), "sit"),
    ("sit", _whole(r"sit(?: down)?(?: (?:here|there))?" + _MINE, r"(?:take|have) a seat"), "sit"),
    ("stand", _whole(r"stand(?: up)?" + _MINE, r"get up|(?:get )?(?:up )?on your feet|stop sitting"), "stand"),
    ("spin", _whole(r"(?:turn|spin|twirl) (?:yourself )?around(?: once)?" + _MINE, r"(?:spin|twirl)" + _MINE, r"(?:do|make|give me) a (?:little )?(?:spin|twirl|turn)"), "spin"),
    ("hop", _whole(r"(?:jump|hop)(?: up(?: and down)?| around)?" + _MINE, r"(?:do|make) a (?:little |big )?(?:jump|hop)"), "hop"),
    ("smile", _whole(r"smile" + _MINE + r"(?: for the (?:camera|photo|picture))?", r"(?:give|show) me (?:a|your)(?: (?:big|little|nice|cute|pretty|best))? smile"), "smile"),
    ("bow", _whole(r"(?:take a |make a |do a )?bow" + _MINE), "act"),
    ("peace", _whole(r"(?:(?:do|make|give me|show me) )?(?:a |the )?(?:peace|victory) sign" + _MINE), "act"),
    ("stretch", _whole(r"stretch(?: yourself| a bit)?|(?:do|have) a (?:little |good )?stretch"), "act"),
    ("yawn", _whole(r"yawn" + _MINE), "act"),
    ("giggle", _whole(r"giggle" + _MINE, r"(?:do|give me) a giggle"), "act"),
    ("shrug", _whole(r"shrug" + _MINE), "act"),
)
_GO = r"(?:go|move|walk|run|step|hop|scoot)(?: over| back| a (?:bit|little))?(?: to)?"
_SCREEN = r"(?: of (?:the|my) (?:screen|desktop|display|monitor))?"
SIDE = _whole(_GO + r"(?: (?:the|your|my))? (?P<side>left|right)(?: (?:side|corner|edge|end))?(?: a (?:bit|little))?" + _SCREEN, r"(?:sit|stand)(?: down)? (?:on|at|in) the (?P<side2>left|right)(?: (?:side|corner|edge))?" + _SCREEN)
CORNER = _whole(r"(?:go|move|walk|run|get|stand|sit|stay|wait)(?: over)?(?: (?:to|in|into))? (?:the|a|that|your|some) corner" + _SCREEN, r"(?:move|get|go|step|stay) (?:out of (?:the|my) way|aside|to the side)", r"you(?:'re| are) in (?:the|my) way")
HERE = _whole(r"come(?: over| closer)?(?: here| to me| over here)?", r"(?:come|go|walk|move) to (?:the|my) (?:mouse|cursor|pointer)", r"(?:come|get|move) closer", r"follow (?:me|(?:the|my) (?:mouse|cursor))")
_BE = r"(?:(?:make|get) yourself|(?:be|become|get|grow))"
_NAMES = {"Tiny": "tiny|very small|super small|extra small|really small|mini", "Small": "small|little", "Medium": "medium|normal|regular|average|usual", "Large": "large|big|tall", "Extra large": "extra large|extra big|very big|very large|very tall|really big|huge|giant|enormous|gigantic|xl"}
BIGGER = _whole(_BE + r"(?: (?:a (?:bit|little)(?: bit)?|much|even))? (?:bigger|larger|taller)(?: again)?", r"grow(?: up| a (?:bit|little))?")
SMALLER = _whole(_BE + r"(?: (?:a (?:bit|little)(?: bit)?|much|even))? (?:smaller|shorter|tinier|littler)(?: again)?", r"shrink(?: yourself| a (?:bit|little))?")
SIZE = _whole(_BE + r"(?: (?:the|an?))? (?P<size>" + "|".join(sorted("|".join(_NAMES.values()).split("|"), key=len, reverse=True)) + r")(?:[ -]?sized?)?(?: again)?",
              r"(?:change|set|put|make) your size (?:to )?(?P<size2>" + "|".join(sorted("|".join(_NAMES.values()).split("|"), key=len, reverse=True)) + ")")
AVATAR = _whole(r"(?:change|switch|choose|pick|swap)(?: your| the| an?other| a new)? (?:avatar|character|(?:3d )?model|body|skin|outfit|clothes|dress|appearance|looks?)", r"(?:put on|wear|use|get|try) (?:something else|an?other (?:avatar|outfit|dress|body)|(?:a )?(?:new|different) (?:avatar|outfit|dress|body|clothes))",
                r"(?:can|could|may) (?:i|we) (?:change|choose|use) (?:your|my own|another|an) (?:avatar|character|body|model)", r"be(?:come)? some(?:one|body) else")
ORDERS = (STOP, *(p for _, p, _ in ACTS), SIDE, CORNER, HERE, BIGGER, SMALLER, SIZE, AVATAR)
SAYS = {
    "dance": ("Okay, watch me!", "Music on! Well, in my head.", "Hehe, this one is my favorite!"),
    "sleep": ("Mmm, just a little nap. Wake me when you need me.", "Okay... good night. Zzz.", "I'll rest my eyes a bit. Only a bit."),
    "wake": ("I'm awake, I'm awake!", "Mm? I wasn't sleeping! Okay, maybe a little.", "Good morning! What did I miss?"),
    "sit": ("Okay, sitting!", "Ahh, that's nice."), "stand": ("Up I go!", "Okay, standing!"),
    "spin": ("Whee!", "Round and round!"), "hop": ("Hop!", "Boing!"), "smile": ("Like this?", "Cheese!"), "act": ("Here you go!", "Like this?"),
    "stop": ("Okay, I'm standing still.", "Phew. Okay, I stopped."), "go": ("On my way!", "Okay, I'm going!"), "here": ("Coming!", "I'm coming, I'm coming!"),
}
_said = {}


def _line(kind: str) -> str:
    """Never the same words twice in a row, and without giggles for who likes her calm"""
    options = [s for s in SAYS[kind] if s != _said.get(kind)]
    if soul.manner() == "professional":
        return "Of course."
    _said[kind] = secrets.choice(options)
    return _said[kind]


def _plain(message: str) -> list:
    import herself
    return herself.plain(message)


def meant(message: str) -> bool:
    """Is this one of the orders above? Then it is English, and no AI has to look at it first."""
    return len(message) <= 120 and any(p.fullmatch(w) for p in ORDERS for w in _plain(message))


def answer(angel, message: str):
    """What she says to an order about how she looks and moves, or None. `angel` is the AngelEngine."""
    if not message.strip() or len(message) > 120:
        return None
    words = _plain(message)
    found = lambda pattern: next(filter(None, (pattern.fullmatch(w) for w in words)), None)  # noqa: E731
    if found(AVATAR):
        angel._emit("open_settings", {"page": "looks"})
        return "[gesture:nod] Here you can choose who I am, Daddy. You can also drop a .vrm file on me."
    bigger, m = found(BIGGER), found(SIZE)
    if bigger or found(SMALLER):
        now, last = SIZES.index(settings.value("SIZE")) if settings.value("SIZE") in SIZES else 2, len(SIZES) - 1
        new = now + (1 if bigger else -1)
        if not 0 <= new <= last:
            return "[gesture:shy] That's as big as I get, Daddy!" if bigger else "[gesture:shy] If I get any smaller, you'll lose me, Daddy!"
        return _size(angel, SIZES[new], "Look, I grew!" if bigger else "Shrinking!")
    if m:
        said = (m["size"] or m["size2"]).lower()
        name = next(n for n in ("Extra large", "Tiny", "Medium", "Large", "Small") if re.fullmatch(_NAMES[n], said))
        return "[gesture:nod] That's the size I have, Daddy!" if settings.value("SIZE") == name else _size(angel, name, "Like this?")
    side = found(SIDE)
    act = "stop" if found(STOP) else next((a for a, pattern, _ in ACTS if found(pattern)), "")
    act = act or (side["side"] or side["side2"]).lower() if side or act else "corner" if found(CORNER) else "here" if found(HERE) else ""
    if not act:
        return None
    if not angel._mate:
        return "I'm hidden right now, Daddy. Say \"come back\", and I'll do it." if angel._hidden else "I can only do that when I'm on your desktop, Daddy."
    angel._emit("act", {"what": act})
    kind = next((says for a, _, says in ACTS if a == act), act if act in ("stop", "here") else "go")
    return _line(kind)


SIZES = ("Tiny", "Small", "Medium", "Large", "Extra large")


def _size(angel, name: str, said: str) -> str:
    settings.change(angel, "SIZE", name)
    return f"[gesture:excited] {said}"


# ── Her mouth ─────────────────────────────────────────────
_VOWELS = ((r"ee|ea(?!u)|ie|ii", "i"), (r"oo|ou|uu|ew|ue|eu", "u"), (r"oa|ow|au|aw|oe|oh", "o"), (r"ai|ay|ei|ey|ae", "ei"), (r"oi|oy", "oi"), ("a", "a"), ("e", "e"), ("[iy]", "i"), ("o", "o"), ("[uw]", "u"))
_SOUND = re.compile("|".join(f"(?P<v{n}>{p})" for n, (p, _) in enumerate(_VOWELS)) + r"|(?P<shut>[mbp]+|[fv]+)|(?P<other>[^\W\d_])|(?P<number>\d)")


def _latin(word: str) -> str:
    """Letters of any writing as sounds: her mouth only needs to know roughly which vowel comes. 'か' is called HIRAGANA LETTER KA."""
    out = []
    for c in unicodedata.normalize("NFKC", word.lower()):
        if c < "\u0250":
            out.append(unicodedata.normalize("NFD", c)[0])
        elif c.isalnum() or unicodedata.category(c) in ("Mc", "Mn"):
            name = unicodedata.name(c, "").split()
            sound = name[-1].lower() if name else ""
            sound = {"yeh": "i", "waw": "u", "alef": "a", "ae": "e"}.get(sound, sound)
            if c.isalnum() and sound.isalpha() and len(sound) < 6 or not c.isalnum():
                if "SIGN" in name and out and out[-1].endswith("a"):       # in Hindi the vowel sign takes the place of the "a" that is spoken without one
                    out[-1] = out[-1][:-1]
                out.append(sound if "VOWEL" in name or c.isalnum() else "")
            else:
                out.append("ao" if ord(c) % 2 else "e")
    return "".join(out)


def _shapes(word: str) -> list:
    """[(shape, how long compared with the others), ...]"""
    word = _latin(word)
    if re.search(r"[^aeiou\W][e]$", word) and len(word) > 3:                                   # the e of "make" is silent
        word = word[:-1]
    out = []
    for m in _SOUND.finditer(word):
        if m["shut"]:
            out.append(("m", 0.7))
        elif m["other"]:
            out.append(("n", 0.6))
        elif m["number"]:
            out += [("n", 0.6), ("ea"[int(m[0]) % 2] if m[0].isdecimal() else "e", 1.3)]
        else:
            vowels = _VOWELS[int(m.lastgroup[1:])][1]
            out += [(v, 1.6 / len(vowels)) for v in vowels]
    joined = []
    for shape, long in out:                         # "str" is one movement
        if joined and joined[-1][0] == shape:
            joined[-1] = (shape, joined[-1][1] + long * 0.4)
        else:
            joined.append((shape, long))
    return joined


def lips(words: list) -> str:
    """The plan for her mouth: "12.8a5m9e" is 0.12 s of silence, 0.08 s "a" and so on. words: [(start, length, word), ...] in seconds."""
    plan, at = [], 0                                # hundredths of a second
    for start, long, word in words[:400]:
        shapes, begin, end = _shapes(word), max(at, round(start * 100)), round((start + long) * 100)
        if not shapes or end <= begin:
            continue
        if begin - at >= 4:
            plan.append(f"{begin - at}.")
            at = begin
        total, done = sum(n for _, n in shapes), 0
        for shape, n in shapes:
            done += n
            until = begin + round((end - begin) * done / total)
            if until > at:
                plan.append(f"{until - at}{shape}")
                at = until
    return "".join(plan)


def spread(text: str, seconds: float) -> list:
    """Words with guessed times, for a voice that tells only how long the sound is"""
    words = re.findall(r"\w+[.,!?;:]*", text)
    each = [len(_shapes(w)) + (3 if w[-1] in ".,!?;:" else 0.5) for w in words]
    out, at, one = [], 0.1, max(0, seconds - 0.4) / (sum(each) or 1)
    for w, n in zip(words, each):
        out.append((at, (n - (3 if w[-1] in ".,!?;:" else 0.5)) * one, w))
        at += n * one
    return out


# ── Away and back ─────────────────────────────────────────
class Company:
    """Sees that the user went away: she nods off, and is glad when they are back. watch_windows calls look() all the time."""
    AWAY, LONG, SELDOM = 10 * 60, 45 * 60, 3 * 3600

    def __init__(self, angel):
        self.angel, self.next, self.locked, self.since, self.greeted = angel, 0.0, False, 0.0, time.time()

    def look(self, playing=False):
        now, angel = time.time(), self.angel
        if now < self.next:
            return
        self.next = now + 2
        locked = bool(angel._locked())
        if locked != self.locked:
            self.locked = locked
            angel._emit("unseen", {"on": locked})   # nobody can see her: nothing is drawn
        idle = angel._user_idle()
        if not self.since:
            if (idle > self.AWAY or locked) and not playing and not angel._working:
                self.since = now - idle
                angel._emit("away", {"on": True})
        elif idle < 5 and not locked:
            gone, self.since = now - self.since, 0.0
            angel._emit("away", {"on": False})
            if gone > self.LONG and now - self.greeted > self.SELDOM and angel._chatty and soul.manner() != "professional" and not playing and not angel._speaking.is_set():
                self.greeted = now
                threading.Thread(target=angel._reply_aside, args=(soul.line("welcome_back"),), daemon=True).start()


# ── Avatars of the user's own ─────────────────────────────
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatars")
LARGEST = 80 * 1024 * 1024
_NEEDS = {"hips", "spine", "head", *(s + p for s in ("left", "right") for p in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot"))}
_known = {}                                         # path -> (time and size of the file, what is_avatar found)


def is_avatar(path: str) -> dict:
    """Name, author and licence of a VRM file. Raises ValueError, in words for the user, when it can't be her body."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b"glTF":
            raise ValueError("That isn't a .vrm avatar.")
        _, version, length, long, kind = struct.unpack("<4sIII4s", head)
        if version != 2 or kind != b"JSON" or length != size or not 2 <= long <= size - 20:
            raise ValueError("That file is damaged. Download it once more.")
        try:
            data = json.loads(f.read(long).decode("utf-8"))
        except (ValueError, RecursionError):
            raise ValueError("That file is damaged. Download it once more.") from None
    try:
        found = data.get("extensions") or {}
        new, old = found.get("VRMC_vrm"), found.get("VRM")
        if not new and not old:
            raise ValueError("That is a 3D model, but not an avatar. It has to be a VRM file.")
        # Everything has to be in the file itself: a page that opens it must not load anything from the internet
        if any(str(x.get("uri") or "data:")[:5] != "data:" for part in ("buffers", "images") for x in data.get(part) or []):
            raise ValueError("Parts of that avatar are missing: they are in other files.")
        bones = (new.get("humanoid") or {}).get("humanBones") or {} if new else {b.get("bone"): b for b in (old.get("humanoid") or {}).get("humanBones") or []}
        if not _NEEDS <= set(bones):
            raise ValueError("That avatar has no arms or legs that I could move.")
        if sum(int(data["accessors"][p["indices"]]["count"]) for m in data.get("meshes") or [] for p in m["primitives"] if "indices" in p) > 3_000_000:
            raise ValueError("That avatar is too detailed for a desktop. Look for a lighter one.")
        meta = (new or old).get("meta") or {}
        words = lambda *keys: next((re.sub(r"\s+", " ", str(meta[k])).strip()[:60] for k in keys if meta.get(k)), "")  # noqa: E731
        author = ", ".join(str(a) for a in meta.get("authors") or [])[:60] if new else words("author")
        licence = words("licenseName") if old and not new else {"https://vrm.dev/licenses/1.0/": "VRM licence"}.get(words("licenseUrl"), words("licenseUrl"))
        return {"name": words("name", "title"), "author": author, "licence": licence.replace("_", " ")}
    except (AttributeError, KeyError, TypeError, IndexError):
        raise ValueError("That file is damaged. Download it once more.") from None


def _about(name: str):
    """What is_avatar says about a file in the folder, or None. Asked again only when the file changed."""
    path = os.path.join(FOLDER, name)
    try:
        stamp = (os.path.getmtime(path), os.path.getsize(path))
        if _known.get(path, ("",))[0] != stamp:
            try:
                _known[path] = (stamp, is_avatar(path) if stamp[1] <= LARGEST else None)
            except ValueError:
                _known[path] = (stamp, None)
        return _known[path][1]
    except OSError:
        return None


def files() -> list:
    try:
        return sorted((n for n in os.listdir(FOLDER) if n.lower().endswith(".vrm") and not n.startswith(".")), key=str.lower)[:60]
    except OSError:
        return []


def avatars() -> list:
    """For the settings window: herself first, then every avatar in the folder with who made it and what is allowed"""
    out = [("Angel", "Angel", "her own looks")]
    for name in files():
        about = _about(name)
        if about is not None:
            by = [f"by {about['author']}" if about["author"] else "", f"licence: {about['licence']}" if about["licence"] else ""]
            out.append((name, about["name"] or name[:-4], ", ".join(filter(None, by)) or "your own"))
    return out


def served(name: str) -> str:
    """The path of an avatar for her page, or "". Only a file that is really in the list, so no name leads anywhere else."""
    return os.path.join(FOLDER, name) if name in files() and _about(name) is not None else ""


def _good_name(name: str) -> str:
    """A file name that is safe on every system"""
    stem = re.sub(r"\.vrm$", "", os.path.basename(str(name).replace("\\", "/")), flags=re.I)
    stem = re.sub(r"\s+", " ", re.sub(r"[^\w \-]+", " ", unicodedata.normalize("NFC", stem))).strip(" .-_")[:60].strip() or "avatar"
    return "my " + stem if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d|angel", stem) else stem


_coming, _lock = {}, threading.Lock()               # the file that is on its way, in pieces


def _forget():
    if _coming:
        try:
            os.remove(_coming["path"])
        except OSError:
            pass
        _coming.clear()


def piece(engine, msg: dict, tell):
    """One piece of an avatar that was dropped on her or on the settings window. The next one is only sent after the answer to this one."""
    with _lock:
        at, size = msg.get("at"), msg.get("size")
        if type(at) is not int or type(size) is not int or at < 0:
            raise ValueError("That didn't work. Try it once more.")
        if at == 0:
            if _coming and _coming["id"] != msg.get("id") and time.time() - _coming["last"] < 20:
                raise ValueError("One moment, another avatar is still on its way.")
            _forget()
            if not str(msg.get("name", "")).lower().endswith(".vrm"):
                raise ValueError("That isn't a .vrm file. Avatars for me end in .vrm.")
            if not 1000 < size <= LARGEST:
                raise ValueError("That avatar is bigger than 80 MB. Look for a lighter one." if size > LARGEST else "That isn't a .vrm avatar.")
            try:
                os.makedirs(FOLDER, exist_ok=True)
                for old in os.listdir(FOLDER):      # left behind when she was closed in the middle
                    if old.startswith(".new-"):
                        os.remove(os.path.join(FOLDER, old))
            except OSError:
                raise ValueError("I can't write into my folder. Is the disk full, or is the folder write-protected?") from None
            _coming.update(id=msg.get("id"), size=size, name=str(msg["name"])[:200], path=os.path.join(FOLDER, f".new-{secrets.token_hex(6)}"), at=0)
        if not _coming or _coming["id"] != msg.get("id") or _coming["at"] != at or _coming["size"] != size:
            raise ValueError("That didn't work. Try it once more.")
        try:
            data = base64.b64decode(str(msg.get("data", "")), validate=True)
            if not data or at + len(data) > size:
                raise ValueError
        except (binascii.Error, ValueError):
            _forget()
            raise ValueError("That didn't work. Try it once more.") from None
        try:
            with open(_coming["path"], "ab") as f:
                f.write(data)
        except OSError:
            _forget()
            raise ValueError("I couldn't save that avatar. Is the disk full?") from None
        _coming.update(at=at + len(data), last=time.time())
        if at + len(data) < size:
            return tell({"type": "avatar_next", "id": msg.get("id"), "at": at + len(data)})
        try:
            is_avatar(_coming["path"])
            name = _keep(_coming["path"], _good_name(_coming["name"]))
        finally:
            _forget()
    tell({"type": "avatar_added", "id": msg.get("id"), "file": name})
    settings.change(engine, "AVATAR", name)


def _same(one: str, two: str) -> bool:
    if os.path.getsize(one) != os.path.getsize(two):
        return False
    with open(one, "rb") as a, open(two, "rb") as b:
        while True:
            x, y = a.read(1 << 20), b.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def _keep(path: str, stem: str) -> str:
    """Give the new file its name. The same avatar dropped twice is kept once, another one never takes its place."""
    for name in files():
        if _same(path, os.path.join(FOLDER, name)):
            return name
    taken = {n.lower() for n in files()}
    name = next(n for n in (f"{stem}{'' if i == 1 else f' {i}'}.vrm" for i in range(1, 1000)) if n.lower() not in taken)
    os.replace(path, os.path.join(FOLDER, name))
    return name


def failed(engine, msg: dict, _tell=None):
    """Her page could not use an avatar. She stays as she is, and says why."""
    name, why, now = str(msg.get("name", ""))[:200], re.sub(r"[^\w ,.'()-]+", " ", str(msg.get("why", "")))[:120].strip(), str(msg.get("now") or "Angel")
    if settings.value("AVATAR") != name or name == "Angel":
        return
    print(f"[Angel] Avatar {name}: {why}")
    settings.change(engine, "AVATAR", now if now != name and now in [c[0] for c in avatars()] else "Angel")
    known = why if why.startswith(("there is no", "its body")) else "I couldn't open it"
    engine._reply_aside(f"[gesture:sad] I can't use that avatar, Daddy: {known}. I'll stay like this.")
