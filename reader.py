"""Reading a text out loud: piece by piece, so that the user can stop, wait, go on and change the speed at any moment."""
import os
import re
import threading
import time
import unicodedata

import languages
import settings

LATER = 1800            # seconds in which "go on" still means the text from before
STEP = 15               # percent faster or slower with every "faster"

_WORDS = {"pause": r"pause(?: (?:it|that|reading|the reading))?|wait|hold on|one moment|wait a (?:moment|second|minute)|take a break|रुको ज़रा|थोड़ा रुको|ज़रा रुको|ज़रा रुको|پاز|ذرا رکو|تھوڑا رکو|pausa|warte|moment|pause machen|espera|attends|espere",
          "on": r"(?:go|carry|read) on(?: reading)?|continue(?: reading)?|keep (?:going|reading)|resume(?: (?:reading|it))?|unpause|आगे पढ़ो|आगे पढ़ो|जारी रखो|पढ़ते रहो|आगे पढ़|aage padho|آگے پڑھو|جاری رکھو|پڑھتے رہو|continúa|sigue(?: leyendo)?|sigue|continue|weiter(?:lesen)?|lies weiter|mach weiter",
          "slower": r"(?:(?:a (?:bit|little)|much|even|read|read it|talk|speak|go) )*slower(?: please)?|too fast|(?:that's |you're )too fast|slow down|not so fast|धीरे(?: पढ़ो| पढ़ो)?|और धीरे|dheere|dheere padho|آہستہ(?: پڑھو)?|más despacio|más lento|moins vite|plus lentement|langsamer|mais devagar",
          "faster": r"(?:(?:a (?:bit|little)|much|even|read|read it|talk|speak|go) )*(?:faster|quicker)(?: please)?|too slow|(?:that's |you're )too slow|speed up|तेज़|तेज(?: पढ़ो| पढ़ो)?|और तेज़|jaldi padho|tez padho|تیز(?: پڑھو)?|más rápido|plus vite|schneller|mais rápido",
          "back": r"(?:say|read) (?:that|it|this) again|repeat that|(?:read )?(?:the )?last (?:sentence|part|one) again|go back(?: a (?:bit|little|sentence))?|once more|फिर से(?: पढ़ो| पढ़ो)?|دوبارہ(?: پڑھو)?|repite(?: eso)?|répète|noch ?mal|repete",
          "stop": r"stop(?: (?:it|that|reading|the reading|reading it|now))*|(?:that's )?enough|be quiet|don't read (?:it|any ?more|on)|पढ़ना बंद करो|पढ़ना बंद करो|پڑھنا بند کرو|deja de leer|arrête de lire|hör auf zu lesen|para de ler"}
_ORDERS = {name: re.compile(unicodedata.normalize("NFC", rf"(?:(?:angel|please|ok|okay)[ ,.!]+)*(?:{words})(?:[ ,.!]+(?:please|angel|now))*[ .!]*"), re.I) for name, words in _WORDS.items()}


def order(text: str) -> str:
    """'pause', 'on', 'slower', 'faster', 'back', 'stop' or ''"""
    text = unicodedata.normalize("NFC", text).strip().replace("’", "'").rstrip("।۔")
    return next((name for name, pattern in _ORDERS.items() if pattern.fullmatch(text)), "stop" if languages.is_one(text, languages.STOP) else "")


# ── What is worth saying ──────────────────────────────────
_LINK = re.compile(r"\b(?:https?://|ftp://|www\.)[^\s<>\"'）)\]]+|\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b|\b(?:[a-z0-9-]+\.)+(?:com|org|net|io|gov|edu|co\.uk|de|fr|es|in|pk|app|dev)(?:/[^\s<>\"')\]]*)?", re.I)


def spoken(text: str) -> str:
    """A text without what nobody wants to hear: web addresses, stars, brackets of code, lines of dashes. The lines stay."""
    text = text.replace("\u200b", "").replace("\u00ad", "").replace("\ufeff", "").replace("\ufffc", " ")
    text = re.sub(r"!?\[([^\]\n]*)\]\((?:https?:|/|#|mailto:)[^)\s]*\)", r"\1", text)             # [the shop](https://...)
    text = re.sub(r"</?[a-zA-Z][^<>\n]{0,200}>|<!--.*?-->", " ", text, flags=re.S)
    text = _LINK.sub(" ", text)
    text = re.sub(r"```\w*|`", "", text)
    text = re.sub(r"(?m)^[ \t]*(?:[-*+•▪●◦‣–—>]+|#{1,6})[ \t]+", "", text)                      # what a line of a list starts with
    text = re.sub(r"(\*\*|__|\*|~~)(?=\S)(.+?)(?<=\S)\1", r"\2", text)
    text = re.sub(r"[-=_*~#.·•]{4,}|[|{}\[\]\\^~<>]|(?<!\w)[*#_]+|[*#_]+(?!\w)|(?<=[a-z0-9])_(?=[a-z0-9])|=>|->|//+|/\*|\*/|[=!]==?|&&|\|\|", " ", text)
    text = re.sub(r"\(\s*\)|\"\s*\"", " ", text)
    return "\n".join(line for line in (re.sub(r"[ \t\xa0]+", " ", line).strip() for line in text.split("\n")) if re.search(r"\w", line))


def pieces(text: str, cut) -> list:
    """What she says in one breath. cut: her own way to cut a text into sentences. A line that ends in the middle of a sentence goes on in the next one."""
    out, whole = [], ""
    for line in spoken(text).split("\n"):
        if whole and re.search(r"[\w,;]$", whole) and re.match(r"[a-zà-ÿ]", line) and len(whole) > 40:
            whole += " " + line
        else:
            out.append(whole)
            whole = line
    out.append(whole)
    short = []
    for part in filter(None, out):
        if re.search(r"\w$", part):
            part += "।" if languages.alphabet(part) == "DEVANAGARI" else "."
        for one in cut(part):
            while len(one) > 320:                               # no end for a long time: at a comma, or between two words
                at = max(one.rfind(", ", 80, 300), one.rfind("; ", 80, 300), one.rfind("، ", 80, 300)) + 1 or one.rfind(" ", 80, 300) + 1 or 300
                short.append(one[:at].strip())
                one = one[at:].strip()
            short.append(one)
    return [one for one in short if re.search(r"\w", one)]


_LETTERS = {"BENGALI": "Bengali", "TAMIL": "Tamil", "TELUGU": "Telugu", "GUJARATI": "Gujarati", "KANNADA": "Kannada", "MALAYALAM": "Malayalam", "SINHALA": "Sinhala", "MYANMAR": "Burmese",
            "KHMER": "Khmer", "ETHIOPIC": "Amharic", "GEORGIAN": "Georgian"}
_LATIN = {"Turkish": "ve bir bu için ile çok da de ne gibi değil olan olarak daha var kadar sonra ama", "Italian": "il la di che è e un una per non sono con del della le gli come più questo anche ma nel",
          "Indonesian": "yang dan di ini itu dengan untuk tidak dari dalam akan pada juga saya adalah ke karena kami bisa", "Swahili": "ya wa na kwa ni katika za la hii hiyo kuwa kama lakini watu yake sana",
          "": "the and of to is in that it for you with are was de la el que en los las es un por con para le les des et est une du dans pour qui der die das und ist nicht ein ich mit den von zu o os as um uma não do da em"}


def tongue(text: str) -> str:
    """The language of a text, as far as she needs it to choose a voice: see languages.VOICES. "" when her own voice does it well."""
    script = languages.alphabet(text) if languages.foreign(text) else "LATIN"
    if script == "ARABIC":
        return "Urdu" if re.search("[ٹڈڑںےۓھہ]", text) else "Persian" if re.search("[پچژگ]", text) and re.search("[یک]", text) else ""
    if script == "DEVANAGARI":
        return "Marathi" if re.search(r"ळ|(?<!\S)(?:आहे|आहेत|आणि|नाही|मध्ये)(?!\S)", text) else "Nepali" if re.search(r"(?<!\S)(?:छ|छन्|हो|भएको|गर्न|पनि)[।\s]", text) and not re.search(r"(?<!\S)(?:है|हैं|था|थी)(?!\S)", text) else ""
    if script == "CYRILLIC":
        return "Ukrainian" if re.search("[іїєґ]", text) and not re.search("[ыэъ]", text) else ""
    if script != "LATIN":
        return _LETTERS.get(script, "")
    words = re.findall(r"[^\W\d_]+", text.lower())[:400]
    count = {name: sum(w in some.split() for w in words) for name, some in _LATIN.items()}
    best = max(count, key=lambda name: (count[name], name == ""))
    return best if best and count[best] >= max(2, len(words) * 0.08) and count[best] > count[""] * 1.3 else ""


class Reader:
    """angel is the AngelEngine. It reads in the thread of the request, so whatever the user says next interrupts it like every other answer."""

    def __init__(self, angel):
        self.angel, self.on = angel, False          # is she reading right now?
        self.pieces, self.at, self.when, self.serving = [], 0, 0.0, 0
        self.speed, self.tongue = 0, None           # percent faster than she talks, and the language while she reads
        self.wish, self.hushed, self.private = "", False, False
        self.sign, self._ahead, self._lock = {"on": False, "kind": "reading"}, {}, threading.Lock()

    def begin(self, text: str, private=False) -> str:
        """Reads all of it. Gives what she says when that isn't possible."""
        import angel as home
        if not settings.on("SPEAK"):
            return "[gesture:shy] My voice is off, Daddy. Say \"you can talk again\", then I read it to you."
        if not home.has_speaker():
            return "[gesture:sad] I can't find a speaker on this computer, Daddy, so nobody would hear me."
        some = pieces(self.angel._UNSPOKEN_RE.sub(lambda m: m[0] if m[0].isascii() else " ", text), self.angel._sentences)
        if not some:
            return "[gesture:think] There is nothing in it that I could read out loud, Daddy."
        if private and not (self.angel._tts_ok or self.angel._xtts):
            return "[gesture:shake] That's a private window, Daddy, and my voice comes from the internet, so I don't read it out loud."
        self.pieces, self.at, self.speed, self.private = some, 0, 0, private
        self._read()
        return ""

    def can_go_on(self) -> bool:
        return not self.on and self.at < len(self.pieces) and time.time() - self.when < LATER

    def go_on(self) -> str:
        self._read()
        return ""

    def _read(self):
        a, by_voice = self.angel, self.angel._by_voice
        self.on, self.wish, self.serving, whole = True, "", a._serving, " ".join(self.pieces)
        self.tongue = tongue(whole)
        a._by_voice = False                         # she listens for an answer after the last sentence, not after every one
        try:
            while self.at < len(self.pieces) and not a._interrupt.is_set() and not a._cancelled:
                piece, self.hushed = self.pieces[self.at], False
                self._show(piece)
                if self.at + 1 < len(self.pieces):
                    threading.Thread(target=self._fetch, args=(self.pieces[self.at + 1], self.speed), daemon=True).start()
                a._speak(piece, mine=False)
                if self.wish == "back":
                    until = time.time() + 3
                    while a._interrupt.is_set() and a._serving == a._newest and time.time() < until:
                        time.sleep(0.02)
                    self.wish, self.at = "", max(0, self.at - 1)
                elif a._interrupt.is_set() or a._cancelled or self.hushed:      # hushed: the user calls her or holds the talk key
                    self.wish = self.wish or ("pause" if self.hushed and not a._cancelled else "")
                    break
                else:
                    self.at += 1
                self.when = time.time()
        finally:
            self.on, self.tongue, self.when = False, None, time.time()
            self._forget()
            if by_voice:
                a._awake_until = time.time() + 8
            self._show("", paused=self.at < len(self.pieces) and self.wish == "pause")
            a._emit("status", {"state": "LISTENING"})

    def _show(self, piece: str, paused=False):
        self.sign = ({"on": True, "kind": "reading", "title": "Reading to you", "hint": "Say pause, slower, faster or stop", "words": piece} if piece else
                     {"on": True, "kind": "reading", "title": "Reading paused", "hint": "Say “go on” when you're ready", "waits": True, "words": ""} if paused else {"on": False, "kind": "reading"})
        self.angel._emit("sign", self.sign)

    def hears(self, text: str) -> bool:
        """"pause", "faster" and the like while she reads, also without her name. True: it was for this."""
        import angel as home
        what = order(text) if self.on else ""
        if what == "stop" and home.is_stop(text):       # this one is for everything she does
            return False
        if what:
            self.control(what)
        return bool(what)

    def wants(self, text: str) -> bool:
        """She was told to pause, or stopped a moment ago: "go on" is for her."""
        return self.can_go_on() and (self.wish == "pause" or time.time() - self.when < 120 and self.angel._serving - self.serving <= 1) and order(text) == "on"

    def control(self, what: str):
        a = self.angel
        if what in ("slower", "faster"):
            self.speed = max(-45, min(90, self.speed + (STEP if what == "faster" else -STEP)))
            self._forget()
        elif what == "back":
            self.wish = "back"
            threading.Thread(target=a.hush, daemon=True).start()
        elif what in ("pause", "stop"):
            self.wish = "pause" if what == "pause" else ""
            a._cancelled, a._stopped = True, a._newest
            threading.Thread(target=a.hush, daemon=True).start()

    # ── the sound of the next piece ──
    def _fetch(self, piece: str, speed: int):
        """Get it while she still says the one before, so that there is no hole in between."""
        a = self.angel
        if not a._edge_tts_ok or a._eleven_ok or a._xtts or self.private:
            return
        try:
            path = a._fetch_voice(piece)
        except Exception:
            return
        with self._lock:
            if self.on and speed == self.speed:
                self._ahead[piece] = path
                return
        _remove(path)

    def ready(self, piece: str) -> str:
        """The sound that was fetched in advance, or ''"""
        with self._lock:
            return self._ahead.pop(piece, "")

    def _forget(self):
        with self._lock:
            some, self._ahead = list(self._ahead.values()), {}
        for path in some:
            _remove(path)


def _remove(path: str):
    try:
        os.remove(path)
    except OSError:
        pass
