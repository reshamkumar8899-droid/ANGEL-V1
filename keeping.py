"""What she keeps for the user: facts, lists and notes. All of it stays in her memory file on this computer (AngelMemory.kept)."""

import datetime
import difflib
import re
import sys
import time

import languages
import settings

ASKED = 90              # seconds in which "the shopping list" is an answer to what she asked
RECENT = 600            # seconds in which "add milk" still means the list from before
MOST_FACTS = 300
READ = 8                # more things than this are shown, and only the first ones are read


class State:
    """What she still knows of the talk about lists, notes and facts"""

    def __init__(self):
        self.asked = None               # (what she asked, more, when)
        self.list, self.list_at = "", 0.0
        self.added = None               # ("item", "note" or "fact", ids, when): for "remove that" and "forget that"
        self.seen = [], 0.0             # (the notes she just read, when), for "delete that note"


def state(angel) -> State:
    return angel.__dict__.setdefault("_keeping", State())


def seen(angel) -> bool:
    """Is there a board the user can look at?"""
    return bool(angel._mate and not angel._hidden)


def home(angel):
    """The module angel.py. It must not be imported by name: started as a program it is called __main__."""
    return sys.modules[type(angel).__module__]


# ── A clean sentence, and words ───────────────────────────
_START = re.compile(r"^(?:(?:hey|hi|ok(?:ay)?|so|well|um+|uh+|oh|now|then|yes|yeah|no|please|pls|angel|just|kindly|also|and|go ahead and|(?:can|could|would|will) (?:you|we)(?: please)?|let'?s"
                    r"|i(?: would|'d)? (?:want|need|like) you to|do me a favou?r and)(?:[\s,.!:-]+))(?=\S)", re.I)
_END = re.compile(r"(?:[\s,]+(?:please|pls|angel)|,\s*(?:thanks|thank you|okay|ok)|[\s,]+(?:thanks|thank you) angel)[\s.!?]*$", re.I)


# "add tea to my list called party" is "add tea to my party list"
_CALLED = re.compile(r"^((?!.*\b(?:make|create|start|begin|open|set up|new|build|rename|call)\b).*?\b)(my|our|the|a|that) list (?:called|named|with the name) (\"[^\"]+\"|[^\s\",:]+(?: [^\s\",:]+){0,3})$", re.I)


def tidy(message: str) -> str:
    """Straight quotes, one space, no "please" and no "can you" around it. The words of the user stay as they are."""
    text = re.sub(r"\s+", " ", message.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("„", '"').replace("«", '"').replace("»", '"'))
    text = re.sub(r"\bto[ -]?do(?:'?s)?(?=[ -]lists?\b)", "to-do", text, flags=re.I)
    text = re.sub(r"\b(my|our|the) (?:to[ -]?do'?s?|todo'?s?)(?=[ .!?]*$)", r"\1 to-do list", text, flags=re.I)
    text = text.strip(" .!?,…।۔")
    text = _CALLED.sub(lambda m: f"{m[1]}{'my' if m[2].lower() == 'a' else m[2]} {m[3]} list", text)
    while True:
        new = _END.sub("", _START.sub("", text, count=1)).strip(" ,…")
        if new == text or not new:
            return text
        text = new


def tokens(text: str) -> list:
    """The words, in any alphabet, small and without accents and 's."""
    text = languages.flat(text.casefold()) if not languages.foreign(text) else text
    return [re.sub(r"'s$", "", w) for w in re.findall(r"[^\s.,!?;:।۔؟،、。\"“”()\[\]{}<>/|~*_]+", text.replace("’", "'"))]


_EMPTY = frozenset("a an the some any my our your his her their this that these those of".split())


def _one(word: str) -> str:
    """'eggs' and 'egg', 'tomatoes' and 'tomato' are the same."""
    if len(word) > 3 and word.isascii() and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-3] + "y" if word.endswith("ies") and len(word) > 4 else word[:-2] if word.endswith(("oes", "shes", "ches", "xes")) else word[:-1]
    return word


def key(text: str) -> tuple:
    return tuple(_one(w) for w in tokens(text) if w not in _EMPTY) or tuple(tokens(text))


def is_are(things: list) -> str:
    """"Milk is", but "eggs are\""""
    return "is" if len(things) == 1 and not re.search(r"[^\Wsui]s$", things[0], re.I) else "are"


def and_(some: list) -> str:
    """milk, eggs and bread"""
    some = [str(s) for s in some]
    return some[0] if len(some) == 1 else ", ".join(some[:-1]) + " and " + some[-1] if some else ""


def many(n: int, one: str) -> str:
    return f"{n} {one}{'' if n == 1 else 's'}"


def find(angel, said: str, rows: list, ask=False) -> list:
    """The rows that are meant: exactly, then by their words, then nearly the same, and at last the AI picks. rows: (id, name, text, ...)"""
    want = key(said)
    if not want or not rows:
        return []
    keys = [key(r[2]) for r in rows]
    exact = [r for r, k in zip(rows, keys) if k == want]
    if exact:
        return exact
    part = [r for r, k in zip(rows, keys) if set(want) <= set(k)] or [r for r, k in zip(rows, keys) if len(k) > 1 and set(k) <= set(want)]
    if part:
        return part
    near = [(difflib.SequenceMatcher(None, " ".join(k), " ".join(want)).ratio(), r) for r, k in zip(rows, keys)]
    best = max(near, key=lambda n: n[0])
    if best[0] >= 0.8 and len(" ".join(want)) > 3:
        return [best[1]]
    return _pick(angel, said, rows) if ask else []


def _pick(angel, said: str, rows: list, ask="") -> list:
    """The same thing in other words or another language: "milk" for "दूध"."""
    if not angel._client or len(rows) > 150:
        return []
    listed = "\n".join(f"{i}. {r[2][:120]}" for i, r in enumerate(rows, 1))
    try:
        answer = angel._ask(ask or "The user talks about one line of a list, maybe in another language or in other words. Answer only with the number of that line, or 0 when none of them is meant.",
                            f"{listed}\n\nThe user means: {said[:200]}", 6)
    except Exception as e:
        print(f"[Angel] Looking it up: {type(e).__name__}")
        return []
    n = re.search(r"\d+", answer or "")
    return [rows[int(n[0]) - 1]] if n and 0 < int(n[0]) <= len(rows) else []


def sure(angel, action: str) -> bool:
    """Her yes-or-no question. "Stop" and Esc are a no."""
    getattr(angel.hands(), "begin", lambda: None)()     # an earlier "stop" was about something else
    try:
        return angel._confirm(action)
    except Exception as e:
        if type(e).__name__ in ("Stopped", "Moved", "Changed"):
            return False
        if type(e).__name__ == "Playing":       # it was a yes, only in a game: this needs no mouse
            return True
        raise


# ── Never kept ────────────────────────────────────────────
_SECRET = re.compile(r"\b(?:pass ?(?:words?|codes?|phrases?)|pins?(?: (?:number|code)s?)?|cvv2?|cvc|security code|(?:credit |debit |bank )?card number|social security number|ssn|recovery (?:key|phrase|code)s?|seed phrase|one[- ]time code|otp)\b"
                     r"(?: (?:for|of|to|on|at) [^,.:]{1,40}?)?\s*(?:is|are|was|:|=|-)\s*\S|\b(?:pass ?word|pass ?code|pin|cvv|otp)\s+(?=\S*\d)\S{3,}"
                     r"|(?:पासवर्ड|पिन(?: ?(?:कोड|नंबर))?|پاس ?ورڈ|پن ?کوڈ|contraseña|mot de passe|passwort|kennwort|senha|пароль|şifre\w*|كلمة (?:السر|المرور)|رمز عبور|パスワード|暗証番号|密码|密碼|비밀번호)(?=.*(?:\d|है|ہے|\bhai\b|\bes\b|\best\b|\bist\b|\bé\b|:|=|—|は|是))", re.I)
NOT_KEPT = "[gesture:shake] I'd rather not keep passwords, PINs or card numbers, Daddy. My memory has no lock, so a password manager is the right place for that."


def secret(text: str) -> bool:
    """A password, a PIN or the number of a card"""
    if _SECRET.search(text):
        return True
    for m in re.finditer(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)", text):
        digits = [int(c) for c in re.sub(r"\D", "", m[0])][::-1]
        if sum(digits[::2]) + sum(sum(divmod(2 * d, 10)) for d in digits[1::2]):
            if not (sum(digits[::2]) + sum(sum(divmod(2 * d, 10)) for d in digits[1::2])) % 10:
                return True
    return False


def refuse(angel) -> str:
    angel._private = True                       # not in the chat history either
    return NOT_KEPT


# ── Facts ─────────────────────────────────────────────────
_VERB = (r"(?:is|are|was|were|am|isn't|aren't|wasn't|has|have|had|hasn't|haven't|like|likes|love|loves|hate|hates|live|lives|work|works|study|studies|drink|drinks|eat|eats|need|needs|want|wants|prefer|prefers|can|can't|cannot|"
         r"do|don't|does|doesn't|will|won't|go|goes|come|comes|start|starts|end|ends|play|plays|speak|speaks|use|uses|own|owns|take|takes|wear|wears|drive|drives|moved|got|bought|married|born|left|broke|closes|opens|costs|means|sleeps?|keep|keeps|always|never|usually)")
_SAYS = re.compile(rf"(?:i'm|i've|i'll|i'd|we're|we've|he's|she's|it's|they're|there's|there are|i|we|he|she|they|(?:my|our|his|her|their|the) (?:[^\s,]+ ){{1,6}}?|(?-i:[A-Z])[^\s,]+ (?:[^\s,]+ )?) ?(?:(?<=[' ]){_VERB}\b|(?<=[a-z]'[a-z])|(?<=[a-z]'[a-z][a-z])).*\S", re.I)
_AUX = re.compile(r"(?:^|\s)(?:can|can't|cannot|could|couldn't|do|don't|did|didn't|does|doesn't|will|won't|would|wouldn't|should|must|might|may|to|not|always|never|still|even|i|you|i'll|you'll|we|they|he|she|really|hardly|barely|who|how|what)$", re.I)
_QUESTION = re.compile(r"(?:do|does|did|can|could|would|will|is|are|was|were|have|has|what|when|where|who|why|how|which|whose)\b", re.I)


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


_TURN = {"i'm": "you're", "i am": "you are", "i was": "you were", "am i": "are you", "i've": "you've", "i'll": "you'll", "i'd": "you'd", "my": "your", "mine": "yours", "myself": "yourself", "me": "you", "i": "you",
         "the user's": "your", "the user is": "you are", "the user": "you"}
_TURNS = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, _TURN), key=len, reverse=True)) + r")\b(?!')", re.I)


def to_you(text: str) -> str:
    """'My locker is number 12' -> 'your locker is number 12', when she says it"""
    if not languages.foreign(text):
        text = _TURNS.sub(lambda m: _TURN[m[0].lower()], text.replace("’", "'"))
    first = text.split(" ")[0]
    return text[:1].lower() + text[1:] if first.lower() in ("your", "you", "you're", "you've", "you'll", "you'd", "the", "a", "an", "there", "there's", "we", "our", "he", "she", "it", "it's") else text


_FILL = frozenset("now actually no from on currently since anymore longer already not n't isn't aren't don't doesn't never is are was were am has have had be been".split())
_NOT = re.compile(r"\b(?:not|never|no longer|isn't|aren't|don't|doesn't|can't|won't)\b", re.I)
_SPLIT = re.compile(r"(.+?) (is|are|was|were|am|isn't|aren't|live|lives|work|works|study|studies) (.+)", re.I)
_SPLIT_I = re.compile(r"(i)'?(m) (.+)", re.I)
# What somebody has only one of. A sister can have a name and an age, and there can be two of them
_ONLY = frozenset("name nickname birthday address email mail phone number locker room desk seat class school college university job boss office age height weight size car bike bus train flight gate doctor dentist city town country "
                  "floor code wifi colour color food favourite favorite anniversary wedding appointment exam deadline password blood group".split())


def _shape(text: str) -> tuple:
    """(who or what, verb, the rest) of an English sentence"""
    m = _SPLIT.fullmatch(text) or _SPLIT_I.fullmatch(text)
    return (key(m[1]), _one(m[2].lower().replace("n't", "")), key(m[3])) if m else ()


def replaces(new: str, old: str, corrected=False) -> bool:
    """Is the old fact no longer true? "My locker is number 14" replaces "My locker is number 12", but not "My sister is called Sara"."""
    clean = lambda text: tuple(w for w in key(text) if w not in _FILL)  # noqa: E731
    a, b = clean(new), clean(old)
    if a == b:
        return True                             # the same again, or "not any more"
    digits = lambda words: tuple("#" if any(c.isdigit() for c in w) else w for w in words)  # noqa: E731
    x, y = _shape(new), _shape(old)
    if not x or not y:                          # another language: only one number is different
        return digits(a) == digits(b) and digits(a).count("#") == 1
    if x[0] != y[0] or x[1] != y[1]:
        return False
    if digits(x[2]) == digits(y[2]) or x[1] in ("live", "work", "study") and not any(w in x[2] for w in ("and", "also")):
        return True
    if x[0] in ((), ("i",), ("we",)):
        return False
    return corrected or x[0][-1] in _ONLY or bool(set(x[0]) & {"favourite", "favorite"})


def facts(angel) -> list:
    return angel._memory.kept("fact")


def learn(angel, text: str, corrected=False, only_change=False):
    """Keep a fact. only_change: nobody said "remember", so it only counts when it corrects something she knows."""
    text = re.sub(r"\s+", " ", text).strip(" ,.;:!\"")
    if secret(text):
        return refuse(angel)
    text = capital(re.sub(r"^(?:that|this|:)\s+", "", text, flags=re.I))[:400]
    if not corrected and re.search(r"\S,? (?:now|from now on|these days)$", text, re.I) and not languages.foreign(text):
        text, corrected = re.sub(r",? (?:now|from now on|these days)$", "", text, flags=re.I), True
    known = facts(angel)
    same = [f for f in known if key(f[2]) == key(text)]
    if same:
        return None if only_change else "[gesture:nod] I know, I know! I remembered that already."
    old = [f for f in known if replaces(text, f[2], corrected)]
    if known and not old and not only_change and not languages.english(text):       # "mera locker number ab 14 hai"
        old = _pick(angel, text, known, "The user tells a new fact. Which old line is about exactly the same thing and is wrong now? Answer only with the number of that line, or 0 when the new fact replaces none of them.")
    if only_change and not old:
        return None
    if len(known) - len(old) >= MOST_FACTS:
        return f"[gesture:think] My head is full, Daddy: I remember {len(known)} things about you. Tell me what I can forget, then I'll remember this one."
    kid = angel._memory.keep("fact", text)
    angel._memory.drop(*(f[0] for f in old))
    state(angel).added = ("fact", [kid], time.time())
    angel.can_undo(lambda: take_back(angel) if state(angel).added else None)
    if old:
        return f"[gesture:nod] Got it, I changed that: {to_you(text)}."
    return f"[gesture:nod] Okay, I'll remember that: {to_you(text)}."


def remember(angel, m):
    """'remember that ...', 'don't forget ...'"""
    text, that = m["what"].strip(" ,:"), m["that"]
    if re.match(r"(?:my name is|call me|i'm called|i am called)\b", text, re.I):
        said = settings.answer(angel, text)     # the name has a place of its own
        if said:
            return said
    if secret(text):
        return refuse(angel)
    if _WHOLE.match(text):
        return None
    if re.match(r"to (?=\"?\w+)", text, re.I):
        return _to_do(angel, text[3:].strip('"'))
    if that or languages.foreign(text) or text.startswith('"') or _SAYS.fullmatch(text):
        return learn(angel, text)
    if re.match(r"(?:my|our|his|her|their) ", text, re.I) and not re.match(r"dont|don't|do not", m[0], re.I):
        return f"[gesture:think] Tell me the whole thing, Daddy, like: remember that {text} is ..."
    if re.match(r"(?:the|some|a|an|my|our) ", text, re.I) and len(text.split()) < 7:
        return _to_do(angel, text)
    return None


_WHOLE = re.compile(r"(?:me|us|him|them|you|when|how|what|who|where|why|whether|if|about|the (?:time|times|day|days|name|word|words|alamo|title)|(?:this|that|the|these|those) (?:song|page|video|website|site|picture|photo|tab|window|file|movie|moment|number|"
                    r"place|setting|settings|choice|login|device|password)|(?:it|this|that|those|these|my (?:password|name|birthday)|to (?:me|breathe|smile|love|live|be|have fun))$|to (?:be|have)\b)\b", re.I)


def _to_do(angel, what: str):
    """'don't forget to buy milk': a reminder when there is a time in it, else something for the to-do list"""
    plan = angel._reminders.plan("remind me to " + what)
    if plan:
        return angel._remind(*plan)
    if secret(what):
        return refuse(angel)
    said = add(angel, what, "to-do", whole=True)
    return said and said + " Tell me a time and I'll remind you."


def remember_that(angel, m):
    """'I'm allergic to nuts, remember that'"""
    text = m["what"].strip(" ,.;:")
    if _AUX.search(text) or _QUESTION.match(text) or re.match(r"(?:you|please|to)\b", text, re.I) or len(text.split()) < 2 and not languages.foreign(text):
        return None
    return learn(angel, text) if languages.foreign(text) or m["stop"] or _SAYS.fullmatch(text) else None


def correct(angel, text: str):
    """'my locker is number 14 now', without "remember": only when it corrects something she knows"""
    m = re.fullmatch(r"(?:(?P<no>no|nope|wait|actually|sorry|correction|i mean|i meant)[ ,.:]+)*(?P<what>.+?)(?P<now>,? (?:now|from now on|these days))?", text, re.I)
    what = m["what"]
    if text.endswith("?") or _QUESTION.match(what) or len(what) > 200 or not (languages.foreign(what) or _SAYS.fullmatch(what)):
        return None
    return learn(angel, what, corrected=bool(m["no"] or m["now"]), only_change=True)


def tell_facts(angel, m=None):
    known = [f for f in facts(angel)]
    if not known:
        return "[gesture:think] Nothing yet, Daddy. Tell me something, like: remember that I'm allergic to nuts."
    show(angel, "What I know about you", [{"text": capital(to_you(f[2])), "done": False} for f in known[::-1]])
    if len(known) == 1:
        return f"You told me one thing: {to_you(known[0][2])}."
    if len(known) <= 6:
        return f"You told me {len(known)} things: " + "; ".join(to_you(f[2]) for f in known) + "."
    return f"You told me {len(known)} things, Daddy. The newest ones: " + "; ".join(to_you(f[2]) for f in known[:-5:-1]) + "." + _where(angel)


def _where(angel) -> str:
    return " All of them are on the board." if seen(angel) else ""


def forget_that(angel, m):
    """'forget that', right after she learned something"""
    last = state(angel).added
    if last and last[0] != "item" and time.time() - last[2] < 300:
        return take_back(angel)
    if re.search(r"\bwhat i\b", m[0], re.I) and facts(angel):
        return "[gesture:think] Which one, Daddy? Say it like: forget what I said about my sister."
    return None


def forget_all(angel, m=None):
    known = facts(angel)
    if not known and not angel._history:
        return "[gesture:nod] I don't know anything about you, Daddy. Clean slate!"
    if not sure(angel, (f"forget {'the one thing' if len(known) == 1 else f'all {len(known)} things'} I know about you, and all our chats too" if known else "forget all our chats")):
        return "[gesture:heart] Okay, I keep it all."
    angel._memory.drop(*(f[0] for f in known))
    angel.clear_memory()
    if getattr(angel, "_journal", None):
        angel._journal.drop()
    angel._private = True                       # or the next chat history starts with "forget everything"
    return "[gesture:nod] Done. I forgot everything I knew about you. Your lists and routines are still here."


def forget(angel, m):
    """'forget what I said about my sister', 'forget that my locker is number 12'"""
    known, about = facts(angel), m["what"].strip(" ,:\"")
    loose = m.groupdict().get("maybe")
    if re.fullmatch(r"(?:it|that|him|her|them|this|you|us|me|everyone|work|life|love|the past|school|my ex.*)", about, re.I) and loose:
        return None
    if re.fullmatch(r"me|myself|(?:absolutely )?everything(?: about me)?|all(?: of it)?|you know about me", about, re.I):
        return forget_all(angel)
    found = _facts_about(about, known)
    asked = False
    if not found and not loose:
        about = about.strip('"')
        found, asked = _pick(angel, about, known), True
    if not found:
        return None if loose else f"[gesture:think] I don't know anything about {to_you(about)}, Daddy." if known else "[gesture:think] There's nothing to forget yet, Daddy."
    if len(found) > 1 or asked:
        if not sure(angel, "forget " + (f"these {len(found)} things: " if len(found) > 1 else "this: ") + "; ".join(to_you(f[2]) for f in found[:5]) + (f" and {len(found) - 5} more" if len(found) > 5 else "")):
            return "[gesture:nod] Okay, I keep it in mind."
    _drop_facts(angel, found, about)
    return "[gesture:nod] Okay, I forgot it: " + to_you(found[0][2]) + "." if len(found) == 1 else f"[gesture:nod] Okay, I forgot all {len(found)} of them."


def _facts_about(about: str, known: list) -> list:
    want = set(key(about)) - _FILL - {"i", "me", "birthday"} or set(key(about))
    if "birthday" in key(about):
        want |= {"birthday"}
    return [f for f in known if want <= set(key(f[2]))]


def _drop_facts(angel, some: list, topic=""):
    """Forget them really: also the old messages with them in it, or she would still answer from those."""
    angel._memory.drop(*(f[0] for f in some))
    gone = [{w for w in key(f[2]) if w not in _FILL and w not in ("i", "i'm", "m")} for f in some]
    topic = set(key(topic)) - _FILL - {"i", "me"}
    about = lambda text: bool(topic) and topic <= set(key(text)) or any(len(g) > 1 and len(g & set(key(text))) >= max(2, 0.75 * len(g)) for g in gone)  # noqa: E731
    try:
        with angel._memory._lock:
            rows = angel._memory._conn.execute("SELECT id, content FROM messages").fetchall()
            angel._memory._conn.executemany("DELETE FROM messages WHERE id = ?", [(i,) for i, text in rows if about(text)])
            angel._memory._conn.commit()
    except Exception as e:                      # they are only old chats: the facts are gone
        print(f"[Angel] Old chats: {type(e).__name__}")
    with angel._history_lock:
        angel._history = [h for h in angel._history if not (isinstance(h, dict) and about(h["content"]))]
    angel._trim_history()
    angel._private = True


def for_prompt(angel, most=40) -> list:
    """The facts that go into her mind. With many: the ones that fit what is being talked about, and the newest."""
    known = [f[2] for f in facts(angel)]
    if len(known) > most:
        with angel._history_lock:
            before = [h["content"] for h in angel._history[-4:] if isinstance(h, dict) and h["role"] == "user"]
        talk = set(key(" ".join([angel._said, *before]))) - _FILL
        fits = sorted(range(len(known)), key=lambda i: (-len(talk & set(key(known[i]))), -i))
        fits = [i for i in fits if talk & set(key(known[i]))][:most - 15]
        known = [known[i] for i in sorted({*fits, *range(len(known) - 15, len(known))})]
    more = lists(angel) if re.search(r"\b(?:list|groceries|to-?do|tasks)\b", angel._said or "", re.I) else {}
    for name, rows in more.items():             # "what can I cook with my shopping list?"
        left = [r[2] for r in rows if not r[3]]
        if name != "notes" and left and set(tokens(name)) & set(tokens(angel._said)):
            known.append(f"On the {called(name)}: {', '.join(left[:40])}")
    return known


# ── Lists ─────────────────────────────────────────────────
_SAME_LIST = {"grocery": "shopping", "groceries": "shopping", "food shopping": "shopping", "grocery shopping": "shopping", "buy": "shopping", "buying": "shopping", "shop": "shopping", "shoping": "shopping",
              "todo": "to-do", "to do": "to-do", "to-dos": "to-do", "todos": "to-do", "do": "to-do", "task": "to-do", "tasks": "to-do", "things to do": "to-do", "tasks to do": "to-do", "note": "notes"}
_BARE = r"(?:shopping|groceries|grocery|to-?dos?|todos?|tasks)"
# Lists that belong to other programs, unless the user has one with this name here
_ELSEWHERE = re.compile(r"(?:.* )?(?:friends?|contacts?|channel|server|members?|block(?:ed)?|mailing|price|play|reminders?|timers?|alarms?|clip ?board|drop[- ]?down|bullet(?:ed)?|number(?:ed)?|file|tab|window|songs?|episode|track|results?|customer|user|wine|waiting|linked|array|python)", re.I)


def canon(name: str) -> str:
    """'My Grocery List' -> 'shopping'"""
    name = re.sub(r"\s+", " ", name.casefold()).strip(" \"'.,:!?")
    name = re.sub(r"^(?:my|the|our|your|a|an|new)\s+", "", name)
    name = re.sub(r"[ -]*\blists?$", "", name).strip(" \"'")
    return _SAME_LIST.get(name, name)


def called(name: str) -> str:
    return "notes" if name == "notes" else f"{name} list"


def lists(angel) -> dict:
    """{"shopping": [(id, name, text, done, at), ...]}, also the empty ones (kept as "list")"""
    found = {}
    for _, name, *_ in angel._memory.kept("list"):
        found.setdefault(canon(name), [])
    for row in angel._memory.kept("item"):
        found.setdefault(canon(row[1]), []).append(row)
    return found


def near(name: str, names):
    """The list that is meant, also when it was heard a little wrong"""
    if name in names:
        return name
    close = difflib.get_close_matches(name, [n for n in names if n != "notes"], 1, 0.8)
    return close[0] if close and len(name) > 3 else name


def aim(text: str, words: str, names=()):
    """'go to the bank to my to-do list' -> ('go to the bank', 'to-do', 'my'). words: what stands before the list, "to|on". None without a list."""
    got = _aim(text, words, names, r"\b(?:to|on|onto|in|into|from|of|that|this|the|my)\b")
    return got if got and (got[2] or got[1] in names or got[1] in ("shopping", "to-do")) else _aim(text, words, names, r"\b(?:that|this|the|my)\b") or got        # "my movies to watch list"


def _aim(text: str, words: str, names, never: str):
    best = None
    for m in re.finditer(rf"\s(?:{words})(?=\s)", text, re.I):
        rest = text[m.end():].strip()
        whose = re.match(r"(my|the|our|your|that|this)\s+", rest, re.I)
        tail = rest[whose.end():] if whose else rest
        k = re.fullmatch(r"(?:(.*?)[ -]?\b)?lists?", tail, re.I) or re.fullmatch(r"\"([^\"]+)\" lists?", tail, re.I)
        bare = not k and (re.fullmatch(_BARE, tail, re.I) or canon(tail) in names)
        if not k and not bare:
            continue
        name = canon(tail if bare else k[1] or "")
        known = name in names or name in ("shopping", "to-do")
        if name and not known and (len(name.split()) > 4 or re.search(never, name) or never.count("|") < 5 and (whose or [""])[0].strip().lower() not in ("my", "our")):
            continue
        rank = 3 if known else 2 if whose and whose[1].lower() in ("my", "our") else 1
        if best is None or rank >= best[0]:
            best = rank, text[:m.start()].strip(" ,"), name, whose[1].lower() if whose else ""
    return best and best[1:]


# Two words that are one thing
_PAIRS = re.compile(r"\b(?:mac(?:aroni)? (?:and|&|n) cheese|salt (?:and|&) vinegar|fish (?:and|&) chips|half (?:and|&) half|sweet (?:and|&) sour|cookies (?:and|&) cream|black (?:and|&) white|head (?:and|&) shoulders|research and development|"
                    r"arts and crafts|lost and found|pros and cons|terms and conditions|bed and breakfast|bits and pieces|rock (?:and|&|n) roll|hide and seek|show and tell|M&M'?s?|H&M|B&B|R&B|Q&A)(?!\w)", re.I)
_DO = frozenset("""add answer apply arrange ask assemble back bake bring book build buy call cancel change charge check choose clean clear close collect cook cut decide do drink drop email exchange exercise
feed figure file fill find finish fix fold get give go hang help install invite iron learn leave look mail make meet message mop move mow order organise organize pack paint pay phone pick plan plant play post practice
practise prepare print push put read register remove renew repair replace reply research return review ring save schedule sell send set share shop sign sort speak start stop study submit sweep take talk teach tell test text
throw tidy train translate try turn unpack update upload vacuum visit wake walk wash water work wrap write""".split())


def split(text: str, to_do=False, wholes=()) -> list:
    """'milk, two eggs and "mac and cheese"' -> ['milk', 'two eggs', 'mac and cheese']. 'call mom and dad' stays one thing."""
    kept = []

    def hold(m):
        kept.append(m[1] if m.lastindex else m[0])
        return f"\x00{len(kept) - 1}\x00"
    text = re.sub(r'"([^"]+)"', hold, text)
    for whole in sorted(wholes, key=len, reverse=True):
        if re.search(r"\band\b|&|,", whole):
            text = re.sub(rf"(?<!\S){re.escape(whole)}(?![^\s,.])", hold, text, flags=re.I)
    text = _PAIRS.sub(hold, text)
    # "and" in the languages people speak around here: the translation leaves their words as they are
    parts = [p for p in re.split(r"\s*(?:[;\n]|,(?!\d)(?: (?:and|also|plus)\b)?|،|、|\s(?:and|&|\+|plus|और|اور|تے|y|und|et|e)\s(?:also |then )?)\s*", text) if p and p.strip()]
    does = [bool(re.match(r"(?:to )?([a-z]+)\b", p, re.I)) and re.match(r"(?:to )?([a-z]+)\b", p, re.I)[1].lower() in _DO and len(p.split()) > 1 for p in parts]
    if any(does) and not all(does):             # "call mom and dad", "buy milk and eggs" on the to-do list
        if to_do:
            joined, at = [], 0
            for part, verb in zip(parts, does):
                start = text.index(part, at)
                between = text[joined[-1][1]:start] if joined else ""
                if joined and not verb and ("," not in between and ";" not in between or re.match(r"(?:to )?(?:buy|get|bring|pack|order|invite)\b", text[joined[-1][0]:], re.I)):
                    joined[-1] = (joined[-1][0], start + len(part))
                else:
                    joined.append((start, start + len(part)))
                at = start + len(part)
            parts = [text[a:b] for a, b in joined]
    out = []
    for p in parts:
        p = p.strip(" ,.;:")
        whole = re.fullmatch(r"\x00(\d+)\x00", p)
        p = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], p).strip()
        if not whole:
            p = re.sub(r"^(?:to (?=\w+ )|(?:and|also) )", "", p, flags=re.I)
            p = re.sub(r"^(?:(?:buy|get)(?: me)? )?(?:(?:some|a|an|the|any)(?: more)? |more )?(?=\S)", "", p, flags=re.I) if not to_do else re.sub(r"^(?:the|some) (?=\S+$)", "", p, flags=re.I)
        if p and p.casefold() not in [o.casefold() for o in out]:
            out.append(p[:200])
    return out


_NO_THING = re.compile(r"(?:it|this|that|these|those|him|her|them|me|us|you|yourself|this one|that one|(?:this|that|these|those|the) (?:song|video|page|picture|photo|image|file|person|contact|tab|website|email|movie|track|text|number|numbers|name|link|user|friend)s?)", re.I)
_UNNAMED = re.compile(r"(?:(?:something|things|stuff|a (?:new )?(?:thing|item|task|entry)|an (?:item|entry)|some(?:thing| things| items| stuff)|items|one more(?: thing)?)(?: else| new| more)?)", re.I)


def _touch(angel, name: str):
    s = state(angel)
    s.list, s.list_at = name, time.time()


def _recent(angel, within=RECENT) -> str:
    """The list they are talking about"""
    s = state(angel)
    return s.list if s.list and time.time() - s.list_at < within else ""


def add(angel, what: str, name: str, whole=False):
    if secret(what):
        return refuse(angel)
    all_ = lists(angel)
    rows, wholes = all_.get(name, []), {r[2] for rs in all_.values() for r in rs} | {r[2] for r in angel._memory.kept("whole")}
    things = [what.strip(" ,.;:\"")[:200]] if whole else split(what, name == "to-do", wholes)
    if not things:
        return None
    if len(rows) + len(things) > 500:
        return f"[gesture:shake] Your {called(name)} has {len(rows)} things on it, Daddy, that's all I can hold. Let's clear it first."
    m, there, new, again = angel._memory, {}, [], []
    for r in rows:
        there.setdefault(key(r[2]), r)
    for quoted in re.findall(r'"([^"]+ and [^"]+)"', what):
        if quoted not in wholes:
            m.keep("whole", quoted)             # said like this before: from now on it stays one thing, also without quotes
    ids = []
    for thing in things:
        old = there.get(key(thing))
        if old and not old[3]:
            again.append(old[2])
            continue
        if old:
            m.drop(old[0])                      # it was ticked: they need it once more
        ids.append(m.keep("item", thing, name))
        new.append(thing)
    _touch(angel, name)
    if ids:
        state(angel).added = ("item", ids, time.time())
        angel.can_undo(lambda: take_back(angel) if state(angel).added else None)
        refresh(angel, name)
    have = f"{and_(again)} {is_are(again)} on it already"
    if not new:
        return f"[gesture:nod] {capital(have)}, Daddy."
    return "[gesture:nod] " + _on(new, name, "on") + (f" {capital(have)}." if again else "")


def _on(things: list, name: str, where: str) -> str:
    """'Milk and eggs are on your shopping list.' 'On your to-do list: call the bank.'"""
    some = and_(things) if len(things) <= 5 else f"{len(things)} things"
    if name == "to-do" and len(things) <= 5:
        return f"{capital(where)} your {called(name)}: {some}."
    return f"{capital(some)} {is_are(things)} {where} your {called(name)}."


def add_to(angel, m):
    """'add milk and eggs to my shopping list'"""
    names = lists(angel)
    got = aim(m["rest"], "to|on|onto|in|into|for", names)
    if not got:
        return None
    what, name, whose = got
    if m["loose"] and (whose not in ("my", "our") or not name) or name == "notes":
        return None if m["loose"] else take_note(angel, what)
    if _NO_THING.fullmatch(what) or re.match(r"(?:a|an|the|this|new|another) (?:new )?(?:bullet|number(?:ed)?|column|row|heading|link|picture|image|reminder|alarm|timer|event)\b", what, re.I):
        return None
    name = near(name, names)
    if name and name not in names and (_ELSEWHERE.fullmatch(name) or not whose and name not in ("shopping", "to-do")):
        return None
    if not name:
        name = _which(angel, names, whose)
        if name is None:
            return None
        if not name:
            state(angel).asked = ("which list", what, time.time())
            return f"[gesture:think] On which list, Daddy{': ' + ' or '.join(n for n in names if n != 'notes') if len(names) > 1 else ': shopping or to-do'}?"
    if _UNNAMED.fullmatch(what):
        state(angel).asked = ("item", name, time.time())
        return f"[gesture:think] What should I put on your {called(name)}?"
    return add(angel, what, name)


def _which(angel, names, whose):
    """"my list" without a name: the one from before, or the only one. "" when she has to ask, None when it is no list of hers."""
    some = [n for n in names if n != "notes"]
    if _recent(angel) in some and _recent(angel):
        return _recent(angel)
    if len(some) == 1:
        return some[0]
    return "" if some or whose in ("my", "our") else None


def add_first(angel, m):
    """'add to my shopping list: milk and eggs'"""
    return add(angel, m["what"], near(canon(m["name"] or "") or _which(angel, lists(angel), "my") or "shopping", lists(angel)))


def make_list(angel, m):
    name = canon(m["name"] or m["called"] or "")
    if not name and not m["what"] and re.match(r"(?:make|create|start|begin|set up|new)\b", m[0], re.I):
        state(angel).asked = ("name", None, time.time())
        return "[gesture:nod] Okay, a new list! What is it called?"
    if not name or _ELSEWHERE.fullmatch(name) or len(name.split()) > 4 or re.match(r"(?:short|long|quick|full|complete|numbered|random|good|nice|best|top)\b", name):
        return None
    what = m.groupdict().get("what")
    if what and not (m["called"] or name in ("shopping", "packing")):
        return None
    if re.search(r"\bto-?do$", name) and (name != "to-do" or re.match(r"(?:make|build|create)", m[0], re.I)):
        return None                             # "make me a to-do list" is a small program
    return start_list(angel, name, what)


def start_list(angel, name: str, what=""):
    names = lists(angel)
    if name not in names:
        angel._memory.keep("list", name, name)
    if what:
        return add(angel, what, name)
    _touch(angel, name)
    state(angel).asked = ("item", name, time.time())
    return f"[gesture:think] You have a {called(name)} already, Daddy. What should I add?" if name in names else f"[gesture:nod] Your {called(name)} is ready. What goes on it?"


def _look_up(angel, m, need="my"):
    """(name, rows) of the list a question is about, or a sentence, or None when it is no list of hers"""
    names = lists(angel)
    whose, name = (m["whose"] or "").lower(), near(canon(m["name"] or ""), names)
    if not name:
        name = _which(angel, names, whose)
        if not name:
            return None if name is None and whose not in ("my", "our") else "You don't have any lists yet, Daddy. Say it like: add milk to my shopping list." if not names else _tell_lists(names)
    if name not in names:
        if _ELSEWHERE.fullmatch(name) or whose not in ("my", "our") and name not in ("shopping", "to-do") or len(name.split()) > 4:
            return None
        if name in ("shopping", "to-do"):
            return f"Your {called(name)} is empty, Daddy."
        return f"[gesture:think] You don't have a {called(name)}, Daddy. " + _tell_lists(names)
    return name, names[name]


def _tell_lists(names) -> str:
    some = [n for n in names if n != "notes"]
    if not some:
        return "You don't have any lists yet. Say it like: add milk to my shopping list."
    left = lambda n: sum(not r[3] for r in names[n])  # noqa: E731
    return f"You have {many(len(some), 'list')}: " + and_([f"{n} with {many(left(n), 'thing')}" if left(n) else f"{n}, with nothing open" for n in some[:12]]) + "."


def which_lists(angel, m=None):
    return _tell_lists(lists(angel))


def read(angel, m):
    """'what's on my shopping list?'"""
    got = _look_up(angel, m)
    if not isinstance(got, tuple):
        return got
    name, rows = got
    if name == "notes":
        return read_notes(angel)
    _touch(angel, name)
    left = [r[2] for r in rows if not r[3]]
    show_list(angel, name)
    if not left:
        return f"[gesture:excited] Nothing left! Everything on your {called(name)} is ticked." if rows else f"Your {called(name)} is empty, Daddy."
    if len(left) > READ:
        shown = left[:5 if seen(angel) else 25]
        return f"You have {len(left)} things on your {called(name)}. " + (f"The first ones are {and_(shown)}." if len(shown) < len(left) else and_(shown) + ".") + (" The rest is on the board." if seen(angel) else "")
    return f"{'There is one thing' if len(left) == 1 else f'You have {len(left)} things'} on your {called(name)}: {and_(left)}."


def count(angel, m):
    got = _look_up(angel, m)
    if not isinstance(got, tuple):
        return got
    left = sum(not r[3] for r in got[1])
    return f"{capital(many(left, 'thing'))} left on your {called(got[0])}, Daddy."


def on_it(angel, m):
    """'is milk on my shopping list?'"""
    got = _look_up(angel, m)
    if not isinstance(got, tuple):
        return got
    found = find(angel, m["what"], got[1], ask=True)
    if not found:
        state(angel).asked = ("add it", (m["what"], got[0]), time.time())
        return f"[gesture:shake] No, {m['what']} isn't on your {called(got[0])}. Should I add it?"
    return f"[gesture:nod] Yes, {and_([r[2] for r in found[:5]])}{', but ticked already' if all(r[3] for r in found) else ''}."


def _all_open(angel, name="") -> list:
    return [r for n, rows in lists(angel).items() if n != "notes" and name in ("", n) for r in rows]


def _named(what: str) -> list:
    """The things in "milk and eggs", for ticking and removing"""
    return split(what) or [what]


def _several(angel, what: str, rows: list, ask: bool):
    """(the rows that are meant, "" or a question which one). First as one thing, "mac and cheese", then each of them."""
    found = []
    whole = find(angel, what, rows)
    for part in [what] if whole and not (len(whole) > 1 and " and " in what) else _named(what):
        hits = find(angel, part, rows, ask)
        exact = {key(h[2]) for h in hits}
        if len(hits) > 1 and len(exact) > 1:
            return [], (part, hits)
        found += [h for h in hits if h not in found]
    return found, None


def _ask_which(angel, do: str, part: str, hits: list) -> str:
    state(angel).asked = ("which", (do, [h[0] for h in hits]), time.time())
    return f"[gesture:think] Which one, Daddy: {' or '.join(h[2] for h in hits[:4])}?"


def tick(angel, what: str, name="", ask=False, sure_=True, done=True, rows=None):
    """Bought or done. sure_: the user said "cross off", so she answers in any case."""
    rows = [r for r in _all_open(angel, name) if bool(r[3]) != done] if rows is None else rows
    found, open_ = _several(angel, what, rows, ask)
    if open_:
        return _ask_which(angel, "tick" if done else "untick", *open_)
    if not found:
        if not sure_:
            return None
        if _several(angel, what, [r for r in _all_open(angel, name) if bool(r[3]) == done], False)[0]:
            return "[gesture:nod] That one is ticked already, Daddy." if done else "[gesture:nod] That one isn't ticked, Daddy."
        return f"[gesture:think] I don't see {what} on your {called(name) if name else 'lists'}, Daddy."
    return _ticked(angel, found, done)


def _ticked(angel, found: list, done=True) -> str:
    for r in found:
        angel._memory.tick(r[0], done)
    names = {canon(r[1]) for r in found}
    for n in names:
        _touch(angel, n)
        refresh(angel, n)
    if not done:
        return f"[gesture:nod] Okay, {and_([r[2] for r in found[:5]])} {is_are([r[2] for r in found])} open again."
    left = sum(not r[3] for r in lists(angel).get(next(iter(names)), []))
    what = and_([r[2] for r in found]) if len(found) < 5 else f"{len(found)} things"
    if len(names) == 1 and not left:
        return f"[gesture:clap] {capital(what)}, ticked! That was the last one on your {called(next(iter(names)))}."
    return f"[gesture:nod] {capital(what)}, ticked." + (f" {many(left, 'thing')} left." if len(names) == 1 else "")


def tick_off(angel, m):
    """'cross off milk', 'tick the milk off my shopping list'"""
    what, name = _from(angel, re.sub(r" as (?:done|bought|finished|completed?)(?= (?:on|off|from|in) )", "", m["rest"], flags=re.I), "off|on|from|off of|in")
    if what is None:
        return None
    if re.fullmatch(r"(?:everything|all(?: of (?:it|them))?|them all)", what, re.I):
        name = name or _recent(angel)
        rows = [r for r in _all_open(angel, name) if not r[3]] if name else []
        return _ticked(angel, rows) if rows else None
    clear_one = bool(name) or bool(_several(angel, what, _all_open(angel), False)[0])
    if not clear_one and not (m["off"] and _all_open(angel)):
        return None
    return tick(angel, what, name, ask=True, done=not re.match(r"un", m[0], re.I))


def _from(angel, rest: str, words: str):
    """(what, list) of "milk off my shopping list". (None, "") when it is about something that isn't hers."""
    names = lists(angel)
    got = aim(rest, words, names)
    if not got:
        return (None, "") if re.search(r"\blist$", rest, re.I) else (rest.strip(" ,\""), "")
    what, name, whose = got
    what = re.sub(r"\s+(?:off|out)$", "", what, flags=re.I)
    name = near(name, names) if name else _which(angel, names, whose) or ""
    if name and name not in names and (whose != "my" or _ELSEWHERE.fullmatch(name)) or not name and not names:
        return None, ""
    return what, name


def bought(angel, m):
    """'I bought the milk', 'I called the bank': only when that is on a list"""
    verb, what = (m["verb"] or "").lower(), re.sub(r"\s+(?:already|today|now|just now|finally|yesterday|this morning|too|as well)$", "", m["what"], flags=re.I)
    bases = {_NOW_DO.get(verb, verb), verb[:-1], verb[:-2], verb[:-3] if verb[-4:-3] == verb[-3:-2] else verb, verb[:-3] + "y" if verb.endswith("ied") else verb}      # called, moved, mopped, tried
    rows = [r for r in _all_open(angel) if not r[3]]
    if verb not in ("bought", "got", "have", "did", "done", "finished", "completed", "picked up", "ordered", "grabbed", "purchased", ""):
        want = {_one(w) for w in tokens(what)} - _EMPTY
        rows = [r for r in rows if (k := key(r[2])) and k[0] in bases and want <= set(k[1:]) and want]
        return _ticked(angel, rows) if len(rows) == 1 else None
    heads = {k[-1] for part in _named(what) if (k := key(part))}        # "I bought a car" isn't about the car wax, and not about "wash the car"
    rows = [r for r in rows if (k := key(r[2])) and (languages.foreign(r[2] + what) or k[-1] in heads and (k[0] not in _DO or k[0] in ("buy", "get", "order", "bring", "pick", "make", "do", "finish", "write")))]
    return tick(angel, what, sure_=False, rows=rows) if rows else None


_NOW_DO = {"paid": "pay", "sent": "send", "wrote": "write", "read": "read", "took": "take", "made": "make", "did": "do", "went": "go", "met": "meet", "told": "tell", "spoke": "speak", "sold": "sell", "fed": "feed", "rang": "ring",
           "brought": "bring", "found": "find", "gave": "give", "swept": "sweep", "hung": "hang", "cut": "cut", "put": "put", "built": "build", "taught": "teach", "learnt": "learn", "threw": "throw"}


def remove(angel, m):
    """'remove milk from my shopping list', 'take the milk off again'. Without a list: only what is on one."""
    if re.fullmatch(r"(?:that|it|this|that one|this one|the last (?:one|thing|item)|them|those)(?: again)?(?: (?:from|off) (?:it|(?:the|my) list))?", m["rest"], re.I):
        last = state(angel).added
        return take_back(angel) if last and last[0] == "item" and time.time() - last[2] < 300 else None
    what, name = _from(angel, m["rest"], "from|off|off of|on|out of|in")
    if what is None:
        return None
    what = what if what.count('"') != 2 else what.strip('"')
    if re.fullmatch(r"(?:everything|all|all (?:of )?(?:it|the things|(?:the )?items|things)|every ?thing)", what, re.I) and name:
        return clear(angel, name)
    if name and _TICKED.fullmatch(what):
        return clear_ticked(angel, name)
    found, open_ = _several(angel, what, _all_open(angel, name), bool(name))
    if open_:
        return _ask_which(angel, "remove", *open_)
    if not found:
        return f"[gesture:think] {capital(what)} isn't on your {called(name)}, Daddy." if name else None
    return _removed(angel, found)


def _removed(angel, found: list) -> str:
    angel._memory.drop(*(r[0] for r in found))
    for n in {canon(r[1]) for r in found}:
        if not lists(angel).get(n):
            angel._memory.keep("list", n, n) if n not in lists(angel) else None
        _touch(angel, n)
        refresh(angel, n)
    return "[gesture:nod] Okay! " + _on([r[2] for r in found], canon(found[0][1]), "off")


_TICKED = re.compile(r"(?:(?:all|everything)(?: that(?:'s| is))? |all (?:of )?|the )?(?:the )?(?:ticked|checked|crossed|done|finished|completed|bought)(?: off)?(?: (?:ones?|things|items|tasks|stuff))?|what(?:'s| is) (?:done|ticked|finished)", re.I)


def clear_ticked(angel, name: str):
    rows = [r for r in _all_open(angel, name) if r[3]]
    if not rows:
        return f"[gesture:nod] Nothing is ticked on your {called(name)}, Daddy."
    _removed(angel, rows)
    return f"[gesture:nod] Tidied up: {many(len(rows), 'ticked thing')} gone from your {called(name)}."


def clean_up(angel, m):
    name = near(canon(m["name"] or ""), lists(angel)) or _which(angel, lists(angel), "")
    return clear_ticked(angel, name) if name in lists(angel) else None


def clear_list(angel, m):
    """'clear my shopping list' and 'delete the packing list'"""
    got = _look_up(angel, m)
    if not isinstance(got, tuple):
        return got
    return clear(angel, got[0], gone=bool(re.match(r"(?:delete|remove|get rid of|throw away|erase) (?!everything|all\b)", m[0], re.I)))


def clear(angel, name: str, gone=False):
    rows = lists(angel).get(name, [])
    question = (f"delete {'your only note' if len(rows) == 1 else f'all {len(rows)} of your notes'}" if name == "notes"
                else f"{'delete' if gone else 'clear'} your {called(name)} with {many(len(rows), 'thing')} on it")
    if rows and not sure(angel, question):
        return f"[gesture:nod] Okay, your {called(name)} stay{'' if name == 'notes' else 's'} as {'they are' if name == 'notes' else 'it is'}."
    m = angel._memory
    m.drop(*(r[0] for r in lists(angel).get(name, [])), *(r[0] for r in m.kept("list") if canon(r[1]) == name and gone))
    if not gone and name != "notes" and name not in lists(angel):
        m.keep("list", name, name)
    if gone and state(angel).list == name:
        state(angel).list = ""
    refresh(angel, name)
    return f"[gesture:nod] Your {called(name)} {'are' if name == 'notes' else 'is'} {'gone' if gone else 'empty'} now, Daddy."


def rename_list(angel, m):
    names = lists(angel)
    old, new = near(canon(m["name"]), names), canon(m["new"])
    if old not in names or not new or old == "notes" or len(new) > 40:
        return None
    if new in names:
        return f"[gesture:shake] You have a {called(new)} already, Daddy."
    memory = angel._memory
    memory.drop(*(r[0] for r in memory.kept("list") if canon(r[1]) == old))
    memory.keep("list", new, new)
    for r in names[old]:
        kid = memory.keep("item", r[2], new)
        memory.drop(r[0])
        if r[3]:
            memory.tick(kid)
    _touch(angel, new)
    return f"[gesture:nod] Okay, it's your {called(new)} now."


def take_back(angel):
    """'remove that': what she added last"""
    s = state(angel)
    kind, ids, _ = s.added
    rows = [r for r in angel._memory.kept("fact" if kind == "fact" else "item") if r[0] in ids]
    s.added = None
    if not rows:
        return None
    if kind == "fact":
        _drop_facts(angel, rows)
        return "[gesture:nod] Okay, I forgot it."
    if kind == "note":
        angel._memory.drop(*ids)
        refresh(angel, "notes")
        return "[gesture:nod] Okay, I threw that note away."
    return _removed(angel, rows)


# ── Notes ─────────────────────────────────────────────────
def day_of(at: float, now=None) -> str:
    """'today', 'yesterday', 'on 24 December'"""
    then, now = datetime.datetime.fromtimestamp(at), now or datetime.datetime.now()
    days = (now.date() - then.date()).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"on {then:%A}" if days < 7 else f"on {then.day} {then:%B}" + (f" {then.year}" if then.year != now.year else "")


def take_note(angel, m):
    text = (m if isinstance(m, str) else m["what"] or "").strip(" ,:;-\"")
    if not text:
        state(angel).asked = ("note", None, time.time())
        return "[gesture:nod] I'm listening. What should I write down?"
    if re.match(r"(?:in|into|on|using|with) (?:my |the |a |an )?(?:notepad|word|onenote|one note|evernote|notion|google|docs|excel|vs ?code|text ?edit|sticky|notes? app|file|computer|paper|page|screen|document)\b|(?:in|with) [a-z]+$", text, re.I) \
            or _NO_THING.fullmatch(text) or re.match(r"of (?:this|that|it|these)\b", text, re.I):
        return None
    if secret(text):
        return refuse(angel)
    kid = angel._memory.keep("item", capital(re.sub(r"^(?:that|of) (?=\S)", "", text, flags=re.I))[:1000], "notes")
    state(angel).added = ("note", [kid], time.time())
    angel.can_undo(lambda: take_back(angel) if state(angel).added else None)
    refresh(angel, "notes")
    return "[gesture:nod] Noted!"


def notes(angel) -> list:
    return lists(angel).get("notes", [])


def _say_note(r) -> str:
    return f"{r[2]} (from {day_of(r[4]).removeprefix('on ')})"


def read_notes(angel, m=None):
    all_ = notes(angel)
    if not all_:
        return "You have no notes yet, Daddy. Say it like: take a note, the code for the gate is green."
    show_list(angel, "notes")
    state(angel).added = ("note", [all_[-1][0]], 0.0) if len(all_) == 1 else state(angel).added
    if len(all_) == 1:
        state(angel).seen = ([all_[0][0]], time.time())
        return f"You have one note: {_say_note(all_[0])}."
    some = all_[::-1][:3 if len(all_) > 4 else 4]
    return f"You have {len(all_)} notes. " + ("The newest: " if len(some) < len(all_) else "") + ". ".join(f"{day_of(r[4]).removeprefix('on ').capitalize()}: {r[2][:160].rstrip('.')}" for r in some) + "."


def last_note(angel, m):
    all_ = notes(angel)
    if not all_:
        return read_notes(angel)
    state(angel).seen = ([all_[-1][0]], time.time())
    return f"Your last note, {day_of(all_[-1][4])}: {all_[-1][2]}."


def find_note(angel, m):
    all_ = notes(angel)
    if not all_:
        return read_notes(angel)
    about = m["what"].strip(" \"")
    found = _notes_about(angel, about, all_)
    if not found:
        return f"[gesture:think] I found no note about {to_you(about)}, Daddy."
    state(angel).seen = ([r[0] for r in found], time.time())
    if len(found) == 1:
        return f"Here it is, {day_of(found[0][4])}: {found[0][2]}."
    show_list(angel, "notes", found)
    return f"I found {len(found)}: " + ". ".join(f"{day_of(r[4]).removeprefix('on ').capitalize()}: {r[2][:160].rstrip('.')}" for r in found[::-1][:3]) + "."


def _notes_about(angel, about: str, all_: list, ask=True) -> list:
    want = set(key(about)) - _FILL
    return [r for r in all_ if want and want <= set(key(r[2]))] or find(angel, about, all_, ask)


def delete_note(angel, m):
    all_, s, about = notes(angel), state(angel), (m["what"] or "").strip(" \"")
    if about:
        found = _notes_about(angel, about, all_)
        if not found:
            return f"[gesture:think] I found no note about {to_you(about)}, Daddy." if all_ else read_notes(angel)
    elif s.added and s.added[0] == "note" and time.time() - s.added[2] < 120 and s.added[2] > s.seen[1]:
        return take_back(angel)
    elif re.search(r"\blast\b", m[0], re.I) or len(all_) == 1:
        found = all_[-1:]
    else:
        found = [r for r in all_ if r[0] in s.seen[0]] if time.time() - s.seen[1] < RECENT else []
        if len(found) != 1:
            return f"[gesture:think] Which note, Daddy? Say it like: delete my note about {'the gate' if not all_ else ' '.join(all_[-1][2].split()[:4]).lower()}." if all_ else read_notes(angel)
    if not found:
        return read_notes(angel)
    if not sure(angel, f"delete the note \"{found[0][2][:120]}\"" if len(found) == 1 else f"delete these {len(found)} notes: " + "; ".join(r[2][:50] for r in found[:4])):
        return "[gesture:nod] Okay, I keep it."
    angel._memory.drop(*(r[0] for r in found))
    refresh(angel, "notes")
    return "[gesture:nod] Gone!"


def clear_notes(angel, m):
    return clear(angel, "notes", gone=True) if notes(angel) else read_notes(angel)


# ── On the board next to her ──────────────────────────────
def hide_board(angel, m):
    angel._board("Done", kind="none")
    return "[gesture:nod] Okay, it's away."


def show(angel, title: str, items: list, said="", **more):
    """A list on the board. items: {"text", "done"}, with an "id" they can be ticked with a click."""
    angel._board(said, kind="list", title=title, items=items[:200], **more)


def _view(name: str, rows: list) -> dict:
    if name == "notes":
        return {"title": "Notes", "items": [{"text": r[2], "small": capital(day_of(r[4]).removeprefix("on "))} for r in rows[::-1]], "said": ""}
    left = [r for r in rows if not r[3]]
    return {"title": capital(called(name)), "items": [{"id": r[0], "text": r[2], "done": bool(r[3])} for r in left + [r for r in rows if r[3]]], "said": f"{len(left)} left" if left else "All done" if rows else "Empty"}


def show_list(angel, name: str, rows=None):
    rows = lists(angel).get(name, []) if rows is None else rows
    if rows:
        show(angel, **_view(name, rows), list=name)


def refresh(angel, name: str):
    """Only when this list is on the board"""
    show(angel, **_view(name, lists(angel).get(name, [])), list=name, quiet=True)


def ticked(engine, msg: dict):
    """A click on a line of the board"""
    kid, done = msg.get("id"), msg.get("done") is True
    rows = {r[0]: r for r in engine._memory.kept("item")}
    if type(kid) is not int or kid not in rows or bool(rows[kid][3]) == done:       # gone or changed in her settings meanwhile
        shown = msg.get("list")
        return refresh(engine, shown) if isinstance(shown, str) and shown and shown != "notes" else None
    engine._memory.tick(kid, done)
    name = canon(rows[kid][1])
    _touch(engine, name)
    refresh(engine, name)
    if done and all(r[3] for r in lists(engine)[name]):
        engine._emit("gestures", {"actions": ["clap"]})


# ── What is said to her ───────────────────────────────────
_LIST = r"(?:(?P<whose>my|the|our|your|that|this) )?(?:(?P<name>\"[^\"]+\"|[^\"]{1,40}?)[ -])?list"
_READ = r"(?:read(?: out| me| to me| aloud| off)*|show(?: me)?|tell me|give me|say|check|list|see|view|what(?:'s| is| do i have| have i got)(?: (?:still|left|currently|now|written))*(?: on| in)?|what(?:'s| is)|(?:what|which) (?:things|items|tasks|stuff) (?:are|is|do i have)(?: still| left)*(?: on| in)|what are the (?:things|items|tasks) on|go through|remind me what(?:'s| is) on|let me see|look at)"
_NOTE = r"notes?"
ORDERS = [(re.compile(pattern, re.I), do) for pattern, do in (
    # facts
    (r"(?:(?:always|never) )?(?:remember|don'?t (?:you )?(?:ever )?forget|do not forget|never forget|keep in mind|bear in mind|memori[sz]e|you should know|for your information|fyi|just so you know)(?P<that> that\b|:| this:|,)? ?(?P<what>.+)", remember),
    (r"(?P<what>.+?)(?P<stop>[,.;!] ?(?:and )?|\band | )(?:please |angel,? |so )*(?:remember (?:that|this|it)|(?:don'?t|do not|never) forget (?:that|this|it)|keep (?:that|this|it) in mind|memori[sz]e (?:that|this|it))", remember_that),
    (r"(?:what (?:all |else )?(?:do|did) you (?:already )?(?:know|remember|recall|learn|have)(?: so far| saved| stored)?(?: about me)|(?:do|did) you (?:know|remember) (?:anything|something) about me|what have you (?:learned|saved|remembered|stored) about me|"
     r"what (?:have|did) i (?:told|tell|asked|ask|say|said) (?:to )?you (?:to remember|about me|about myself)|(?:tell|show) me (?:everything |all |what )?(?:that )?you (?:know|remember)(?: about me)?|what do you remember|"
     r"(?:what|which) (?:facts|things) (?:do|did) you (?:know|remember|have)(?: about me)?|(?:show|read|list)(?: me)? (?:my facts|the facts(?: about me)?|(?:all )?(?:the )?things you (?:know|remember)(?: about me)?)|who am i to you)", tell_facts),
    (r"(?:forget|delete|erase|remove|clear|wipe) (?:(?:everything|all(?: of it| that)?|anything|all the (?:facts|things)|whatever|what)(?: (?:that )?(?:you(?:'ve| have)?|i(?:'ve| have)?)(?: ever)? ?(?:know|knew|remember|saved|stored|learned|told you|said))?(?: (?:about|on|of) (?:me|myself))|everything|all (?:of )?(?:your )?(?:memories|the facts)|your (?:whole |entire )?memory|(?:everything|all) (?:that )?you (?:know|remember))", forget_all),
    (r"forget (?:that|this|it|what i(?:'ve| have)? (?:just )?(?:said|told you|say))(?: again)?", forget_that),
    (r"(?:forget|delete|erase|remove) (?:(?:everything|anything|all|what|whatever|the (?:fact|thing|part)s?|the memory)(?: (?:that )?(?:i|you|we)(?:'ve| have)? ?(?:ever )?(?:said|say|told you|know|remember|have|mentioned|saved|talked))?(?: to you)?|what) (?:about|on|regarding) (?P<what>.+)", forget),
    (r"forget that (?P<what>.+)", forget),
    (r"forget (?:about )?(?P<what>(?P<maybe>my|the|our|where|when|\") ?.+)", forget),
    # notes
    (r"(?:take|make|add|write|save|create|leave|start|jot down|put down|new) ?(?:me )?(?:a |an |another |this |the following |new |quick )*note\b(?: down| for me| to self| to myself)?(?: that\b| of\b| saying\b| about\b(?=.*:)| for myself\b|[:,.]| -)? ?(?P<what>[^:,].*)?", take_note),
    (r"(?:note (?:to (?:self|myself)|this|that|it)(?: down)?[:,]?|note[:,]|note (?:that|down(?: that)?)|(?:jot|write|put) (?:this |that |it )?down(?: that|[:,]| this[:,])|jot down)[:,]? (?P<what>.+)", take_note),
    (rf"(?:{_READ}) (?:all )?(?:(?:of )?(?:my|the) )?{_NOTE}(?: (?:out loud|aloud|to me))?|(?:what|which|do i have(?: any)?|have i(?: got)?(?: any)?) ?{_NOTE}(?: (?:do i have|have i got|did i (?:take|make|write)|are there))?|what (?:did|have) i (?:note|noted|write|written)(?: down)?", read_notes),
    (rf"(?:{_READ}) (?:my|the) (?:last|latest|newest|most recent) note|what(?:'s| is| was) my (?:last|latest|newest) note", last_note),
    (r"(?:find|search|look for|look up|show(?: me)?|read(?: me)?|get|open|what(?:'s| is| was| does| did| do)?|where(?:'s| is)?|do i have|is there|have i got|did i (?:take|make|write))(?: in| through)? (?:(?:my|the|a|any|that|all) )*notes?(?: (?:that )?i (?:took|made|wrote))?(?: (?:about|on|with|for|of|from|say(?:ing)? about|regarding|mentioning))+ (?P<what>.+?)(?: say| says)?", find_note),
    (r"what (?:did|have) i (?:note|noted|write|written|wrote)(?: down)? about (?P<what>.+)", find_note),
    (r"(?:delete|remove|throw away|get rid of|erase|discard|trash) (?:(?:that|this|the|my|the last|my last|the newest|the latest) note|(?:my|the|that|all my|all the) notes? (?:about|on|with|that says|saying|regarding) (?P<what>.+))(?: again)?", delete_note),
    (r"(?:delete|clear|remove|erase|empty|wipe|throw away|get rid of) (?:all (?:of )?|my |the )+notes", clear_notes),
    # lists
    (r"(?:(?:hide|close|dismiss) (?:the |my |this |that )?(?:[\w-]+ )?(?:list|board|notes)|(?:put|take) (?:the |my |this |that )?(?:[\w-]+ )?(?:list|board|notes) away|put away (?:the |my |this |that )?(?:[\w-]+ )?(?:list|board|notes))(?: again)?", hide_board),
    (r"(?P<loose>)(?:add|put|write|place|stick|throw|include|enter|get|set|save|insert|slap|pop|append) (?P<rest>.+)", add_to),
    (r"(?P<loose>at|ad|had|and|edit|odd|a|as|app|i'd|also) (?P<rest>.+? (?:to|on|onto) (?:my|our) .*?\blist)", add_to),
    (r"(?P<loose>(?!(?:is|are|was|do|does|did|what|which|who|how|why|when|where|there|there's|i|i'm|i've|we|you|he|she|they|it|it's|can|could|should|would|will|if|say|send|read|show|take|remove|delete|cross|tick|check|move|open|go|come|back|scroll|use|"
     r"switch|turn|change|clear|rename|copy|paste|type|tell|give|find|search|mark|strike|see|look|thanks|welcome|according|happy|from|share|print|export|remind|wake|alert|notify|don't|dont|do not|never)\b))(?P<rest>[^,]+? to (?:my|our) .*?\blist)", add_to),
    (r"(?:(?:add|put|write)(?: this| these| the following)? )?(?:to|on|onto|in) (?:my|the|our) (?:(?P<name>[^:,]{1,40}?)[ -])?list(?: (?:add|put|write))?[:,]? (?:(?:add|put|write) )?(?P<what>.+)", add_first),
    (r"(?P<name>[^:,]{1,40}? )list: ?(?:add )?(?P<what>.+)", add_first),
    (r"(?:make|create|start|begin|open|set up|new|build)(?: me)?(?: an?| another| my)?(?: new)?(?: empty)? (?:(?P<name>\"[^\"]+\"|[^\s\",:]+(?: [^\s\",:]+){0,3}?)[ -])?list(?: (?:called|named|for|with the name) \"?(?P<called>[^\":]{1,40}?)\"?)?(?:(?: with|:)(?: the)?(?: items?| things)? (?P<what>.+))?", make_list),
    (r"(?:what|which|how many|show(?: me)?|list|read(?: me)?|tell me)(?: all)?(?: of)?(?: my| the)? lists(?: (?:do|have) (?:i|you) (?:have|got|keep)(?: for me)?| are there| i have)?|what lists", which_lists),
    (rf"(?:{_READ}) {_LIST}(?: (?:out loud|aloud|to me|again|now|today|right now|look like|say))?", read),
    (r"(?:open|my) (?P<whose>)(?P<name>shopping|grocery|to-do)[ -]list", read),
    (rf"how (?:many|much)(?: (?:things|items|tasks|stuff))? (?:is|are|do i have)(?: there)?(?: still| left)* (?:on|in) {_LIST}", count),
    (rf"(?:is|are|do i have|have i got|did i (?:put|add|write)|is there|are there) (?:the |any |some )?(?P<what>[^,]+?)(?: already| still)? (?:on|to|in) {_LIST}", on_it),
    (r"(?:un)?(?:cross|check|tick|strike|mark|scratch)(?: (?P<off>off|out|through))? (?P<rest>.+?)(?: (?:as )?(?:done|bought|finished|complete|completed|off))?", tick_off),
    (rf"(?:clear|empty|erase|wipe|reset|delete|remove|get rid of|throw away) (?:(?:everything|all(?: the)?(?: things| items)?) (?:on|in|from|off) )?{_LIST}", clear_list),
    (r"(?:clear|remove|delete|clean up|tidy up|get rid of) (?:(?:all|the|all the) )?(?:ticked|checked|crossed|done|finished|completed|bought)(?: off)? (?:ones|things|items|tasks|stuff)(?: (?:from|on|off|in) (?:my|the) (?:(?P<name>.{1,40}?)[ -])?list)?", clean_up),
    (r"(?:remove|delete|take|erase|drop|scratch) (?P<rest>.+ (?:from|off|out of) (?:my|the|our) .*list|(?:that|it|this|that one|the last (?:one|thing|item))(?: off| out)?(?: again)?(?: from (?:it|the list|my list))?)", remove),
    (r"rename (?:my |the )?(?P<name>.{1,40}?)[ -]list (?:to|into|as) (?P<new>.{1,40})", rename_list),
)]
# Only when there is something it can mean. These come after the other parts
_FOOD = frozenset("""milk egg bread butter cheese yogurt yoghurt cream curd rice flour sugar salt pepper oil pasta noodle cereal oat honey jam tea coffee juice water soda cola beer wine chocolate cookie biscuit chip candy apple banana orange lemon lime
grape strawberry mango pear peach melon pineapple avocado tomato potato onion garlic ginger carrot cucumber lettuce spinach cabbage broccoli cauliflower pea bean corn mushroom chicken beef pork fish meat ham sausage bacon tofu paneer lentil dal atta ghee
masala soap shampoo toothpaste toothbrush detergent tissue napkin diaper toilet paper sponge battery foil ketchup mayonnaise mustard vinegar pizza burger bun cake icecream nut almond peanut raisin date coriander mint chili chilli spice""".split())


_NOT_LISTED = re.compile(r"^(?:this|that|these|those|it|him|her|them|me|then|i|i'm|you|we|he|she|they|if|when|because|so|but|don't|not|now|there|maybe)\b|\b(?:to|on|onto|into|in|at|from|for) (?:my|the|it|this|that|your|a|every|each)\b"
                         r"|\b(?:button|chart|graph|mode|menu|score|level|sounds?|effect|animation|feature|background|colou?rs?|theme|borders?|shadows?|title|header|footer|border|image|picture|link|text|code|function|loop|comments?|slide|column|row|cell|formula|filter|emoji)$", re.I)


def loose(angel, message: str):
    """What only counts because of what is on a list, or what they were just talking about: "add milk", "I bought the milk", "and eggs"."""
    s, text, raw = state(angel), tidy(message), re.sub(r"\s+", " ", message).strip(" .!,")
    last_app = angel._last_app
    newer = not last_app or s.list_at > last_app[1]             # "add a button" to the program she just made
    m = re.fullmatch(r"(?:add|at|ad|and|also|plus|put)\s+(?P<what>[^.?!]{2,80}?)(?:,? (?:too|as well|also|to it|to that|on it|on there|there))*", _START.sub("", raw, count=1) if re.match(r"(?:ok(?:ay)?|oh|yes|angel)\b", raw, re.I) else raw, re.I)
    if m and newer and not _NO_THING.fullmatch(m["what"]) and not _UNNAMED.fullmatch(m["what"]) and not re.match(r"(?:an? |the |my )?(?:new )?(?:reminder|alarm|timer|event|contact|friend|appointment|meeting|bookmark|tab|page|slide|row|column|comment|folder|note)\b", m["what"], re.I):
        explicit = re.match(r"(?:add|put|at|ad)\b", text, re.I)
        food = [t for t in split(m["what"]) if key(t) and key(t)[-1] in _FOOD]
        recent = _recent(angel, RECENT if explicit else 60)
        if recent and recent != "notes" and len(m["what"].split()) < 13 and not _NOT_LISTED.search(m["what"]) and (_recent(angel, 120) or food) and (explicit or not _other_order(angel, m["what"])) and not _QUESTION.match(m["what"]):
            return add(angel, m["what"], recent)
        if food and len(food) == len(split(m["what"])) and explicit and not last_app and m.end("what") == m.end():
            return add(angel, m["what"], "shopping")
    if not _all_open(angel):
        return correct(angel, text)
    m = re.fullmatch(r"(?:i(?:'ve| have)?|we(?:'ve| have)?)(?: just| already| finally)* (?P<verb>picked up|bought|got|did|done|finished|completed|ordered|grabbed|purchased|[a-z]+ed|" + "|".join(_NOW_DO) + r") (?P<what>.{2,80})", text, re.I) \
        or re.fullmatch(r"(?P<verb>)(?:i'm |i am |we're )?(?:done|finished) with (?P<what>.{2,80})", text, re.I) or re.fullmatch(r"(?P<what>.{2,80}?) (?P<verb>)(?:is|are) (?:done|bought|finished|ticked off|taken care of)(?: now| already)?", text, re.I) \
        or re.fullmatch(r"(?P<what>[^ ].{1,60}?),? (?P<verb>done|bought|got it)", text, re.I)
    if m:
        said = bought(angel, m)
        if said:
            return said
    m = re.fullmatch(r"(?:remove|delete|take off|take|drop|scratch|erase) (?P<rest>[^.?!]{2,80}?)(?: off| out)?(?: again)?", text, re.I)
    if m and not re.search(r"\b(?:file|folder|app|page|tab|row|column|line|text|message|email|photo|picture)s?\b", m["rest"], re.I):
        said = remove(angel, m)
        if said:
            return said
    m = re.fullmatch(r"what (?:do|should) (?:i|we) (?:still )?(?:need|have) to (?P<do>buy|get|do)(?: (?:today|now|still|from the (?:shop|store|supermarket)|at the (?:shop|store|supermarket)))?", text, re.I)
    if m:
        name = "to-do" if m["do"].lower() == "do" else "shopping"
        if lists(angel).get(name):
            return read(angel, {"whose": "my", "name": name})
    return correct(angel, text)


# ── The answer to her question ────────────────────────────
_NEVER_MIND = re.compile(r"(?:(?:no|nope|nah|nothing|never ?mind|forget it|cancel|stop|leave it|none|not now|no thanks|no thank you|don't|neither|that's (?:it|all)|i'm done|done|nothing else)[ ,.!]*)+", re.I)


def _other_order(angel, text: str) -> bool:
    here, cmd = home(angel), home(angel).parse_pc_command(text)
    return bool(cmd and cmd[0] != "reaction" or here.steps_in(text) or angel._reminders.plan(text) or here.soul.sum_up(text) or angel._reminders.order(text, act=False)
                or here.skills.is_step(text) and (here.controls.mine(text) or here.herself.meant(text)))


def _answers(angel, what: str, text: str) -> bool:
    """In another language only the AI can tell whether this answers her question, or whether it is a new order."""
    if not angel._client or languages.english(text) and not languages.HINGLISH.search(text) or len(text.split()) < 2:
        return True
    asked = {"item": "What should I put on your list?", "name": "What is the new list called?", "which list": "On which list?", "which": "Which one do you mean?"}[what]
    try:
        said = angel._ask(f"An assistant asked its user: \"{asked}\" Does the user's next message answer that question, or is it a question or an order about something else? Answer only with ANSWER or OTHER.", text[:300], 5)
        return "OTHER" not in (said or "").upper()
    except Exception as e:
        print(f"[Angel] An answer: {type(e).__name__}")
        return True


def chosen(message: str, names: list) -> list:
    """'the second one', 'both', 'the pasta one' -> which of these names, by number. [] when it chooses none of them."""
    text = re.sub(r"^(?:(?:i mean|take|cancel|stop|the|that|number|no) )+|(?<=\S) (?:one|ones|timer|reminder|alarm)$", "", tidy(message).lower()) or "?"
    if re.fullmatch(r"both|all|everything|(?:both|all)(?: of them| of those| two| three)?|them all", text):
        return list(range(len(names)))
    at = {"first": 0, "1": 0, "one": 0, "1st": 0, "second": 1, "2": 1, "two": 1, "2nd": 1, "third": 2, "3": 2, "three": 2, "3rd": 2, "fourth": 3, "4": 3, "last": len(names) - 1}.get(text)
    if at is not None:
        return [at] if at < len(names) else []
    words = set(tokens(text)) - _EMPTY - {"about", "with", "for", "reminder", "timer", "alarm", "one"}
    fits = [i for i, n in enumerate(names) if words and words <= set(tokens(n))]
    return fits if len(fits) == 1 else []


def called_off(angel, message: str) -> bool:
    """'never mind', after a question"""
    return bool(_NEVER_MIND.fullmatch(tidy(message)) or home(angel).is_stop(message) or home(angel).yes_or_no(message) is False)


def follow_up(angel, message: str):
    """The answer to something she asked, in any language, before anything is translated. None when it is something else."""
    s = state(angel)
    if not s.asked:
        return None
    (what, more, at), text = s.asked, tidy(message)
    if time.time() - at > ASKED or not text:
        s.asked = None
        return None
    here = home(angel)
    if _NEVER_MIND.fullmatch(text) or here.is_stop(text) or here.yes_or_no(text) is False:
        s.asked = None
        return "[gesture:nod] Okay!"
    if what == "add it":
        s.asked = None
        return add(angel, *more) if here.yes_or_no(text) or here.yes_or_no(message) or re.fullmatch(r"(?:add|put) (?:it|that|them)(?: (?:to|on) .+| there)?", text, re.I) else None
    if message.strip().endswith(("?", "؟", "？")) or here.yes_or_no(text) or knows(message) and what != "note":
        s.asked = None
        return None
    if what == "note":
        s.asked = None
        return take_note(angel, text)
    s.asked = None
    if _other_order(angel, text) or _QUESTION.match(text) or not _answers(angel, what, text):
        return None
    if what == "name":
        name = canon(re.sub(r"^(?:call it|name it|it's|it is|the|my) ", "", text, flags=re.I))
        return start_list(angel, name) if name and len(name) < 41 and len(name.split()) < 5 else None
    if what == "item":
        if len(text) > 300:
            return None
        said = add(angel, re.sub(r"^(?:add|put|i need|we need|i want|it's|just)\s+", "", text, flags=re.I), more)
        return said
    if what == "which list":
        name = near(canon(re.sub(r"^(?:on|to|onto|in) ", "", text, flags=re.I)), lists(angel))
        return add(angel, more, name) if name and len(name.split()) < 4 else None
    if what == "which":
        do, ids = more
        rows = [r for r in _all_open(angel) if r[0] in ids]
        number = {"first": 0, "1": 0, "one": 0, "second": 1, "2": 1, "two": 1, "third": 2, "3": 2, "last": -1}.get(re.sub(r"^the |\s*(?:one|item)$", "", text.lower()) or "one")
        found = rows if re.fullmatch(r"(?:both|all)(?: of them)?", text, re.I) else rows[number:][:1] if number is not None and rows else find(angel, re.sub(r"^the | ones?$", "", text, flags=re.I), rows, ask=True)
        if len(found) == 1 or found is rows:
            return _removed(angel, found) if do == "remove" else _ticked(angel, found, do == "tick")
    return None


# ── For the engine ────────────────────────────────────────
def first(angel, message: str):
    text = tidy(message)
    m = re.fullmatch(r"(.+?) (?:(my|the) )?list (?:called |named )?(\"[^\"]+\"|[^\" ]+(?: [^\" ]+)?)", text, re.I)
    if m and canon(m[3].strip('"')) in lists(angel):              # "delete the list Party"
        text = f"{m[1]} {m[2] or 'the'} {m[3]} list"
    for pattern, do in ORDERS:
        m = pattern.fullmatch(text)
        if m:
            said = do(angel, m)
            if said is not None:
                return said
    return None


def knows(message: str) -> bool:
    """Is this surely one of these orders, in English? Then nothing has to be translated."""
    text = tidy(message)
    return any(p.fullmatch(text) and (do not in _GUARDED or re.search(r"\blist\b", text, re.I)) for p, do in ORDERS)


_GUARDED = {add_to, tick_off, make_list, remember_that, add_first}
