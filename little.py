"""Little helpers: a coin, dice, choosing, random numbers, passwords, counting, and dates."""

import datetime
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import time

import keeping
from keeping import and_, capital, many, tidy

_NUMBERS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUMBERS.update({"a": 1, "an": 1, "couple": 2, "a couple of": 2, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "hundred": 100, "a hundred": 100, "one hundred": 100, "thousand": 1000, "a thousand": 1000, "one thousand": 1000})
_N = r"(?:\d{1,3}(?:,\d{3})+|\d+|a couple of|(?:a|one) (?:hundred|thousand)|" + "|".join(sorted((w for w in _NUMBERS if " " not in w), key=len, reverse=True)) + ")"


def number(text: str, usual=0) -> int:
    text = (text or "").strip().lower().replace(",", "")
    return int(text) if text.isdigit() else _NUMBERS.get(text, usual)


# ── Chance ────────────────────────────────────────────────
def coin(angel, m):
    n = min(number(m.groupdict().get("n"), 1) or 1, 100)
    sides = [secrets.choice(("Heads", "Tails")) for _ in range(n)]
    if n == 1:
        return f"[gesture:excited] {sides[0]}!"
    heads = sides.count("Heads")
    return "[gesture:excited] " + (and_([s.lower() for s in sides]).capitalize() + ": " if n < 7 else "") + f"{heads} times heads and {n - heads} times tails."


def dice(angel, m):
    g = m.groupdict()
    n, sides = number(g.get("n") or g.get("n2"), 1) or 1, number(g.get("sides") or g.get("sides2") or g.get("sides3"), 6)
    if g.get("pair"):
        n = 2
    if not (1 <= n <= 50 and 2 <= sides <= 1000):
        return "[gesture:think] That's too much for my hands, Daddy. At most 50 dice."
    got = [secrets.randbelow(sides) + 1 for _ in range(n)]
    return f"[gesture:excited] {'You got ' if n == 1 else and_(got) + ', that makes ' if n < 9 else 'Together '}{sum(got)}!"


def choose(angel, m):
    """'choose between pizza and pasta'"""
    things = re.sub(r"\?$", "", m["things"]).strip()
    if re.search(r"\b(?:list|notes|buttons?|options?|tabs?|menu|files?|settings?|icons?)$", things, re.I):
        return None
    parts = [re.sub(r"^(?:either|the options?)\s+", "", p.strip(" ,.:\""), flags=re.I) for p in re.split(r"\s*,\s*(?:or |and )?|\s+or\s+", things) if p.strip(" ,.:\"")]
    if len(parts) < 2 and m["between"]:
        parts = [p.strip(" ,\"") for p in re.split(r"\s+(?:and|&)\s+", things)]
    elif m["between"] and " and " in parts[-1]:
        parts[-1:] = re.split(r"\s+and\s+", parts[-1])
    if len(parts) < 2 or len(parts) > 40:
        return None
    if len(parts) == 2 and all(re.fullmatch(r"-?\d+", p) for p in parts) and m["between"]:
        return between(int(parts[0]), int(parts[1]))
    return f"[gesture:think] Hmm... {secrets.choice(parts)}!"


def from_list(angel, m):
    """'pick something from my movies list'"""
    got = keeping._look_up(angel, m)
    if not isinstance(got, tuple):
        return got
    left = [r[2] for r in got[1] if not r[3]]
    return f"[gesture:think] Hmm... {secrets.choice(left)}!" if left else f"Your {keeping.called(got[0])} is empty, Daddy."


def between(low: int, high: int) -> str:
    low, high = sorted((low, high))
    return f"[gesture:excited] {secrets.randbelow(high - low + 1) + low}!"


def any_number(angel, m):
    if m["a"] is None and m["top"] is None:
        return between(1, 100)
    low, high = (number(m["a"]), number(m["b"])) if m["a"] is not None else (1, number(m["top"]))
    return between(low, high) if high != low else None


# ── A password ────────────────────────────────────────────
_LIKE_ANOTHER = set("Il1O0o|`'\";:.,")           # hard to tell apart, or lost when copied by hand


def new_password(length=16, signs=True) -> str:
    """Made by the computer's own source of secrets, with letters of both sizes, digits and signs"""
    kinds = ["".join(c for c in kind if c not in _LIKE_ANOTHER) for kind in (string.ascii_lowercase, string.ascii_uppercase, string.digits, *(["!#$%&*+-=?@_"] if signs else []))]
    all_ = "".join(kinds)
    while True:
        word = "".join(secrets.choice(all_) for _ in range(length))
        if all(set(word) & set(kind) for kind in kinds) and word[0].isalnum() and word[-1].isalnum():
            return word


def password(angel, m):
    n = number(m["n"] or m["n2"], 16)
    if not 8 <= n <= 64:
        return "[gesture:think] Between 8 and 64 characters, Daddy. Shorter ones aren't safe."
    word = new_password(n, not re.search(r"\b(?:without|no) (?:any )?(?:special|symbols?|signs?|punctuation)", m[0], re.I))
    copied, shown = copy(word), keeping.seen(angel)
    if shown:
        keeping.show(angel, "Your new password", [{"text": word}], "Only for a moment", secret=True)
    if not copied and not shown:
        return "[gesture:sad] I can't get to your clipboard, Daddy, so I threw that password away."
    said = f"[gesture:nod] Here's a safe one with {n} characters. "
    return said + ("It's copied, so paste it where you need it. I don't keep it, your password manager should." if copied else "I couldn't copy it, so write it down from the board now. I don't keep it.")


def copy(text: str) -> bool:
    """Something secret on the clipboard, and as far as the system can: not in its history and not in the cloud"""
    try:
        if os.name == "nt":
            return _copy_windows(text)
        if sys.platform == "darwin":
            return _copy_mac(text)
        for command in (["wl-copy", "--type", "text/plain"], ["xclip", "-selection", "clipboard"], ["xsel", "-b", "-i"]):
            if shutil.which(command[0]) and (command[0] != "wl-copy" or os.environ.get("WAYLAND_DISPLAY")):
                if subprocess.run(command, input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0:
                    return True
    except Exception as e:
        print(f"[Angel] Clipboard: {type(e).__name__}")
    return False


def _copy_mac(text: str) -> bool:
    try:
        from AppKit import NSPasteboard
        board, kind = NSPasteboard.generalPasteboard(), "public.utf8-plain-text"
        board.declareTypes_owner_([kind, "org.nspasteboard.ConcealedType"], None)       # clipboard managers leave these out
        return bool(board.setString_forType_(text, kind)) and bool(board.setString_forType_("", "org.nspasteboard.ConcealedType") or True)
    except ImportError:
        return subprocess.run(["pbcopy"], input=text.encode(), timeout=5).returncode == 0


def _copy_windows(text: str) -> bool:
    import ctypes
    from ctypes import wintypes
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = wintypes.HGLOBAL
    kernel.GlobalAlloc.argtypes, kernel.GlobalLock.argtypes, kernel.GlobalUnlock.argtypes = (wintypes.UINT, ctypes.c_size_t), (wintypes.HGLOBAL,), (wintypes.HGLOBAL,)
    kernel.GlobalFree.argtypes = (wintypes.HGLOBAL,)
    user.SetClipboardData.argtypes, user.SetClipboardData.restype = (wintypes.UINT, wintypes.HANDLE), wintypes.HANDLE
    user.OpenClipboard.argtypes, user.RegisterClipboardFormatW.argtypes = (wintypes.HWND,), (wintypes.LPCWSTR,)

    def put(kind: int, data: bytes) -> bool:
        place = kernel.GlobalAlloc(0x0002, len(data))
        ctypes.memmove(kernel.GlobalLock(place), data, len(data))
        kernel.GlobalUnlock(place)
        if user.SetClipboardData(kind, place):
            return True
        kernel.GlobalFree(place)
        return False
    for _ in range(20):                         # another program may hold it for a moment
        if user.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        user.EmptyClipboard()
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
            put(user.RegisterClipboardFormatW(name), bytes(4))
        return put(13, text.encode("utf-16-le") + b"\0\0")
    finally:
        user.CloseClipboard()


# ── Counting and dates ────────────────────────────────────
def count(angel, m):
    """'count down from five', 'count to ten'"""
    n = number(m["n"], 10)
    if n > 30:
        return "[gesture:shy] That takes me too long, Daddy. Let's say 30 at most."
    if n < 2:
        return None
    down = bool(re.search(r"\bdown|countdown", m[0], re.I))
    row = range(n, 0, -1) if down else range(1, n + 1)
    return ", ".join(str(i) for i in row) + ("... go!" if down else "!")


MONTHS = "january february march april may june july august september october november december".split()
_MONTH = "|".join(f"{m}|{m[:3]}" for m in MONTHS) + "|sept"
_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_DATE = rf"(?:(?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<mo>{_MONTH})|(?P<mo2>{_MONTH}) (?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?)(?:,? (?P<y>\d{{4}}))?"
_FEASTS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "xmas": (12, 25), "new year": (1, 1), "new year's": (1, 1), "new years": (1, 1), "new year's day": (1, 1), "new year's eve": (12, 31), "halloween": (10, 31),
           "valentine's day": (2, 14), "valentines day": (2, 14)}


def _in_words(day: datetime.date, now: datetime.date) -> str:
    return f"{day:%A}, {day.day} {day:%B}" + (f" {day.year}" if day.year != now.year else "")


def date_in(angel, m, today=None):
    """'tell me the date in 3 weeks', 'what day was it 10 days ago'"""
    today, n, unit = today or datetime.date.today(), number(m["n"]), m["unit"].lower().rstrip("s")
    ago = bool(re.search(r"\bago\b", m[0], re.I))
    if unit in ("month", "year"):
        months = today.month - 1 + (-n if ago else n) * (12 if unit == "year" else 1)
        year, month = today.year + months // 12, months % 12 + 1
        if not 1 < year < 9000:
            return None
        last = (datetime.date(year + month // 12, month % 12 + 1, 1) - datetime.timedelta(days=1)).day
        day = datetime.date(year, month, min(today.day, last))
    else:
        if n > 400000:
            return None
        day = today + datetime.timedelta(days=(-n if ago else n) * (7 if unit == "week" else 1))
    return f"{capital(m['n'])} {unit}{'' if n == 1 else 's'} {'ago it was' if ago else 'from now is'} {_in_words(day, today)}."


def days_until(message: str, today=None):
    """'how many days until 14 February?', 'how many weeks till Christmas'"""
    text, today = tidy(message), today or datetime.date.today()
    m = re.fullmatch(rf"(?:how (?:many (?P<unit>days|weeks)|long)(?: (?:is it|are there|are|is there|left|do i have))*|(?P<unit2>days|weeks)) (?:until|till|to|before)(?: it'?s)? (?:(?P<date>{_DATE})|(?P<feast>{'|'.join(map(re.escape, sorted(_FEASTS, key=len, reverse=True)))})"
                     rf"|(?:next )?(?P<day>{'|'.join(_DAYS)})|(?P<week>the weekend))(?: (?:left|from now))?", text, re.I)
    if not m:
        return None
    if m["day"] or m["week"]:
        away = ((_DAYS.index(m["day"].lower()) if m["day"] else 5) - today.weekday()) % 7
        if m["week"] and today.weekday() > 4:
            return "[gesture:excited] It's the weekend already!"
        then, name = today + datetime.timedelta(days=away or 7), capital((m["day"] or m["week"]).lower())
    else:
        month, day = _FEASTS[m["feast"].lower()] if m["feast"] else ([x[:3] for x in MONTHS].index((m["mo"] or m["mo2"])[:3].lower()) + 1, int(m["d"] or m["d2"]))
        try:
            then = datetime.date(int(m["y"]) if m["y"] else today.year, month, day)
            while then < today and not m["y"]:
                then = datetime.date(then.year + 1, month, day)
        except ValueError:
            if (month, day) == (2, 29):
                year = next(y for y in range(today.year, today.year + 9) if y % 4 == 0 and (y % 100 or y % 400 == 0) and datetime.date(y, 2, 29) >= today)
                then = datetime.date(year, 2, 29)
            else:
                return "[gesture:think] That day isn't in my calendar, Daddy."
        name = capital(m["feast"].lower()) if m["feast"] else f"{then.day} {then:%B}" + (f" {then.year}" if m["y"] or then.year - today.year > 1 else "")
    n = (then - today).days
    if n == 0:
        return "[gesture:excited] That's today!"
    if n < 0:
        return f"That was {many(-n, 'day')} ago, Daddy."
    if (m["unit"] or m["unit2"] or "").lower() == "weeks" and n > 6:
        return f"{capital(many(n // 7, 'week'))}{f' and ' + many(n % 7, 'day') if n % 7 else ''} until {name}."
    return f"{capital(many(n, 'day'))} until {name}" + (", that's tomorrow!" if n == 1 else f". It's a {then:%A}." if not (m["day"] or m["week"]) else ".")


# ── What is said to her ───────────────────────────────────
_GIVE = r"(?:(?:give|tell|get|make|generate|create|show|pick|choose|say|think of|suggest)(?: me)?|i (?:need|want))"
ORDERS = [(re.compile(pattern, re.I), do) for pattern, do in (
    (rf"(?:flip|toss|throw)(?: me)? (?:(?P<n>{_N}) )?(?:the |a |my )?(?:coins?)(?: (?:for me|again|{_N} times))?|heads or tails|coin (?:flip|toss)", coin),
    (rf"(?:roll|throw|toss)(?: me)? (?:(?:a|the|my|some) )?(?:(?P<pair>pair of )|(?P<n>{_N}) )?(?:(?P<sides>\d+)[- ]sided )?(?:dice|die)(?: (?:for me|again|please))?|(?:roll|throw) (?:an? |the )?(?P<n2>\d{{1,3}})? ?d(?P<sides2>\d{{1,4}})|dice(?: roll)?|roll the dice", dice),
    (rf"(?:pick|choose|draw|take|suggest)(?: me)? (?:something|one(?: thing)?|anything|a random (?:thing|item|one)|an? [\w-]+)(?: at random)? (?:from|off|out of|on) (?:(?P<whose>my|the|our) )(?:(?P<name>[^\"]{{1,40}}?)[ -])?list", from_list),
    (rf"(?:{_GIVE} )?(?:a |any |some )?(?:random )?number(?: (?:(?:between|from) (?P<a>{_N}) (?:and|to|through) (?P<b>{_N})|(?:up to|under|below) (?P<top>{_N})))?(?: for me)?(?<!^number)(?<!^a number)", any_number),
    (r"(?:choose|pick|decide|select|help me (?:choose|decide|pick))(?: (?:one|for me|something|randomly))*(?: of these)?[:,]? (?P<between>(?:between|from|out of) )?(?P<things>.+)", choose),
    (rf"(?:{_GIVE} )(?:an? |some )?(?:new |good |strong |safe |secure |random |long )*(?:(?P<n>{_N})[- ](?:character|letter|digit|sign)s? )?(?:new |good |strong |safe |secure |random |long )*pass ?word(?: (?:for (?!a page|an app)[\w .-]{{1,30}}?|(?:with|of|that has) (?P<n2>{_N}) (?:characters?|letters?|signs?|digits?)"
     r"|(?:without|with no) (?:any )?(?:special (?:characters?|signs?)|symbols?|signs?|punctuation)))*", password),
    (rf"(?:count ?down(?: for me)?(?: (?:from|at) (?P<n>{_N}))?(?: to (?:zero|one|0|1))?|do a countdown)", count),
    (rf"count (?:from (?:one|1) )?(?:up )?to (?P<n>{_N})", count),
    (rf"(?:(?:tell me|what(?:'s| is| was| will be| will)?|which) (?:the )?(?:date|day|weekday)(?: of the week)?(?: (?:is|was|will|be|it|would))* )(?:(?:in|after) )?(?P<n>{_N}) (?P<unit>days?|weeks?|months?|years?)(?: (?:from (?:now|today)|ago|later))?", date_in),
)]


def first(angel, message: str):
    text = tidy(message)
    for pattern, do in ORDERS:
        m = pattern.fullmatch(text)
        if m:
            said = do(angel, m)
            if said is not None:
                return said
    return None


def knows(message: str) -> bool:
    text = tidy(message)
    return any(p.fullmatch(text) for p, do in ORDERS if do is not choose)
