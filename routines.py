"""Routines: "when I say study time, open Notepad, play lofi and start a focus of 25 minutes". They are kept as (name, one step per line)."""

import re
import threading
import time

import herself
import keeping
import languages
import settings
from keeping import and_, capital, home, tidy

MOST_STEPS = 20
LATE = 2 * 3600         # seconds a planned routine waits for the user
CHECK = 3
# What a user expects to be there without making it
BUILT_IN = {name: "what's my day like" for name in ("good morning", "morning", "morning briefing", "good morning briefing", "daily briefing", "briefing")}

_VERBS = (r"open|launch|start|begin|close|quit|click|press|type|write|scroll|play|pause|stop|resume|mute|unmute|minimi[sz]e|maximi[sz]e|switch|go|search|google|look|take|turn|set|make|create|build|add|put|remove|delete|clear|empty|"
          r"lock|unlock|restart|shut|sleep|log|increase|decrease|raise|lower|dim|show|hide|read|tell|say|give|remind|wake|wait|focus|check|find|run|use|enable|disable|connect|disconnect|count|flip|roll|pick|choose|translate|send|copy|"
          r"paste|save|print|download|move|dance|wave|sing|be|talk|speak|listen|call|note|cross|tick|change|skip|next|volume|call")
_STEP = re.compile(rf"(?:(?:please|also|then|and|you|to)[ ,]+)*(?:{_VERBS})\b|(?:what(?:'s| is| are| do)|how (?:is|much|many|long)|which|good morning briefing|briefing)\b|(?:dark|light|night) mode\b", re.I)
_SAY = re.compile(r"(?:say|tell me)(?: that)?[:,]? \"?(?!(?:my|the|about|what|when|how|if|whether|a joke|something|me|some|your|today)\b)(.+?)\"?", re.I)
_WAIT = re.compile(r"wait(?: for)? (?:(a|an|\d+|[a-z]+) )?(second|minute|moment|bit)s?", re.I)
# These answers are the point of a step. The others only confirm it, so they aren't spoken
_TO_HEAR = re.compile(r"(?:what|how|which|who|when|where|is|are|do|does|read|tell|say|give|sing|count|flip|roll|pick|choose|good morning|briefing|check|look)\b", re.I)


class State:
    def __init__(self):
        self.running = []               # names, the outer one first
        self.asked = None               # (name, when): she asked what the routine should do
        self.late = ""                  # planned for earlier: she asks first


def state(angel) -> State:
    return angel.__dict__.setdefault("_routines", State())


def running(angel) -> bool:
    return bool(state(angel).running)


def clean(name: str) -> str:
    name = re.sub(r"\s+", " ", name.casefold()).strip(" \"'.,:;!?।")
    return re.sub(r"^(?:my|the|a) (?=\S)|(?<=\S) routine$", "", name)


def kept(angel) -> dict:
    """{"study time": ["open Notepad", ...]}. The newest counts."""
    return {clean(name): [s.strip() for s in text.split("\n") if s.strip()] for _, name, text, *_ in angel._memory.kept("routine")}


def rows(angel, name: str) -> list:
    return [r[0] for r in angel._memory.kept("routine") if clean(r[1]) == name]


def named(angel, said: str, near=False) -> str:
    """The name of the routine that is meant, or \""""
    said, all_ = clean(said), kept(angel)
    if said in all_:
        return said
    same = next((n for n in all_ if keeping.tokens(n) == keeping.tokens(said)), "")
    close = keeping.near(said, all_) if near and not same else same
    return close if close in all_ else ""


# ── Making one ────────────────────────────────────────────
def is_step(angel, text: str) -> bool:
    return bool(_STEP.match(text) or settings.meant(text) or languages.foreign(text) or named(angel, text) or keeping._other_order(angel, text))


def steps(angel, text: str) -> list:
    """'open Notepad and type hello, play lofi and then lock the computer' -> 3 steps. "and" only separates when an order follows."""
    quoted = []
    text = re.sub(r'"[^"]*"', lambda m: quoted.append(m[0]) or f"\x00{len(quoted) - 1}\x00", text)
    back = lambda s: re.sub(r"\x00(\d+)\x00", lambda m: quoted[int(m[1])], s)  # noqa: E731
    parts = re.split(r"(\s*(?:[;\n]|,? and then\b|,? then\b|,? after that,?|,(?!\d)(?: and\b)?|\.(?=\s)|،|।|\s(?:and|और|फिर|اور|پھر|y|luego)\b)\s*)", text, flags=re.I)
    out, hard = [], True
    for i in range(0, len(parts), 2):
        part, gap = parts[i].strip(" ,.;:"), parts[i - 1] if i else ""
        if not part:
            continue
        begins = is_step(angel, back(part))
        goes_on = out and re.match(r"(?:type|write|paste|press|search|scroll|click)\b", part, re.I) and re.match(r"(?:open|launch|start|go to|search|type|click)\b", out[-1], re.I) and gap.strip().lower() in ("and", "and then", "then", ", and", "", ",")
        videos = out and re.fullmatch(r"(?:open|launch|start) (?:youtube|spotify)", out[-1], re.I) and re.match(r"(?:play|search)\b", part, re.I)
        if out and (not begins or goes_on or videos):
            out[-1] += (" and " if goes_on or videos else back(gap) if gap.strip() == "," or not gap.strip() else gap) + (" " if gap.strip() == "," and not (goes_on or videos) else "") + part
        else:
            out.append(part)
    return [re.sub(r"\s+", " ", re.sub(r"^(?:please|also|then|and|you should|you|to)[ ,]+(?=\S)", "", back(s), flags=re.I)).strip(" ,.")[:300] for s in out][:MOST_STEPS + 1]


def taken(angel, name: str) -> str:
    """Why this can't be the name of a routine, or \""""
    here = home(angel)
    if len(name) > 40 or len(name.split()) > 6:
        return "[gesture:think] That's a long name, Daddy. Take one with two or three words, so I hear it well."
    if len(name) < 2 or here.yes_or_no(name) is not None or here.is_stop(name) or name in ("angel", "hello", "hi", "hey", "help"):
        return f"[gesture:think] I hear \"{name}\" all the time, Daddy. Please choose another name for it."
    order = here.parse_pc_command(name)
    if order and order[0] == "open" and order[1] in ("start", "run", "launch"):       # "start working" is a good name, "start Discord" isn't
        order = here.app_place(here.find_installed(order[2], again=False)) if here.find_installed(order[2], again=False) else None
    controls = getattr(here.controls, "mine", None)
    if (order and order[0] != "reaction" or here.steps_in(name) or angel._reminders.plan(name) or angel._reminders.order(name, act=False) or here.soul.sum_up(name) or herself.meant(name)
            or here.skills.known_order(name) or here.languages.wanted(name) is not None or controls and controls(name)):
        return f"[gesture:shake] \"{capital(name)}\" already means something to me, Daddy. Please choose another name for it, like \"{'my ' + name.split()[-1]} time\"."
    return ""


def make(angel, name: str, text: str):
    name = clean(name)
    if re.fullmatch(r"(?:some|any|every)?thing(?: .*)?|it|this|that|so|you|i|me|what|no", name):
        return None
    problem = taken(angel, name)
    if problem:
        return problem
    if not text.strip():
        state(angel).asked = (name, time.time())
        return f"[gesture:nod] Okay! What should I do when you say \"{name}\"? Tell me all the steps in one go."
    if keeping.secret(text):
        return keeping.refuse(angel)
    todo = steps(angel, text)
    if not todo:
        return None
    if len(todo) > MOST_STEPS:
        return f"[gesture:think] That's more than {MOST_STEPS} steps, Daddy. Make two routines, one can start the other."
    if any(_calls(angel, s, name) for s in todo):
        return f"[gesture:shake] \"{capital(name)}\" can't start itself, Daddy, we would never stop!"
    old = rows(angel, name)
    if old and not keeping.sure(angel, f"replace what your routine {name} does"):
        return "[gesture:nod] Okay, it stays as it is."
    angel._memory.keep("routine", "\n".join(todo), name)
    angel._memory.drop(*old)
    return f"[gesture:excited] Done! When you say \"{name}\", I {_first_person(todo)}."


def _first_person(todo: list) -> str:
    return and_([re.sub(r"\bmy\b", "your", s, flags=re.I) for s in todo]) if len(todo) < 6 else f"do {len(todo)} things"


def _calls(angel, step: str, name: str, seen=()) -> bool:
    """Would this step start the routine `name` again, maybe through another one?"""
    called = _to_run(angel, step) or (name if _RUN.fullmatch(tidy(step)) and clean(_RUN.fullmatch(tidy(step))["name"]) == name or clean(step) == name else "")
    return called == name or bool(called) and called not in seen and any(_calls(angel, s, name, (*seen, called)) for s in kept(angel).get(called, []))


def when_i_say(angel, m):
    """'when I say study time, open Notepad ...'. Speech often has no comma: then the first words that are an order begin the steps."""
    rest = m["rest"].strip()
    if re.search(r"\b(?:what|how) (?:do|does|would|will|should|can) (?:you|it|that)\b", rest, re.I):
        return None                             # "if I say hello, what do you say?"
    q = re.fullmatch(r'"([^"]+)"[ ,:]*(.*)', rest)
    if q:
        return make(angel, q[1], _wish(q[2]))
    for cut in re.finditer(r"\s*[,:;]\s*|\s+(?:then|please|you (?:should|have to|need to|can)|i want you to)\s+", rest):
        name, todo = rest[:cut.start()], _wish(rest[cut.end():])
        if todo and is_step(angel, todo):
            return make(angel, name, todo)
        break
    words = rest.split(" ")
    for i in range(1, min(6, len(words))):
        if re.match(rf"(?:{_VERBS})$", words[i], re.I) and words[i].lower() not in ("time", "mode", "sleep", "focus", "play", "talk", "run", "take") or i > 1 and words[i].lower() in ("focus", "play", "run", "take", "talk"):
            return make(angel, " ".join(words[:i]), " ".join(words[i:]))
    return None


def _wish(text: str) -> str:
    return re.sub(r"^(?:(?:then|please|you (?:should|have to|need to|can|will)|i want you to|it should|that you should|do|do the following|do this)\b[ ,:]*)+(?=\S)", "", text.strip(" ,:"), flags=re.I) if not re.match(r"do not\b", text, re.I) else text


def new(angel, m):
    """'create a routine called good night: pause the music and lock the computer'"""
    name, text = (m["name"] or "").strip(" \""), (m["steps"] or "").strip()
    if not text and not name.startswith('"'):
        cut = re.search(r"\s*[:,]\s*|\s+(?:that|which|to|with|and)\s+(?:should |will |would )?", name)
        if cut and is_step(angel, name[cut.end():]):
            name, text = name[:cut.start()], name[cut.end():]
    if not name:
        return "[gesture:nod] Good idea! Say it like: when I say study time, open YouTube and start a focus of 25 minutes."
    return make(angel, name, _wish(text))


def which(angel, m=None):
    all_ = kept(angel)
    if not all_:
        return "You have no routines yet, Daddy. Say it like: when I say study time, open YouTube and start a focus of 25 minutes."
    keeping.show(angel, "Your routines", [{"text": capital(n), "small": keeping.many(len(s), "step")} for n, s in all_.items()])
    return f"You have {keeping.many(len(all_), 'routine')}: {and_(list(all_)[:12])}."


def does(angel, m):
    name = named(angel, m["name"], near="routine" in m[0].lower())
    if not name:
        return f"[gesture:think] You don't have a routine called {clean(m['name'])}, Daddy." if re.search(r"\broutine\b", m[0], re.I) else None
    todo = kept(angel)[name]
    keeping.show(angel, capital(name), [{"text": f"{i}. {s}"} for i, s in enumerate(todo, 1)])
    return f"When you say \"{name}\", I {_first_person(todo)}."


def add(angel, m):
    """'add close Chrome to study time'"""
    name = named(angel, m["name"], near="routine" in m[0].lower())
    if not name:
        return None
    todo, more = kept(angel)[name], steps(angel, m["step"])
    if keeping.secret(m["step"]):
        return keeping.refuse(angel)
    if len(todo) + len(more) > MOST_STEPS:
        return f"[gesture:think] \"{capital(name)}\" would have more than {MOST_STEPS} steps, Daddy. Make a second one, a routine can start another."
    if any(_calls(angel, s, name) for s in more):
        return f"[gesture:shake] \"{capital(name)}\" can't start itself, Daddy, we would never stop!"
    first = bool(re.search(r"\b(?:at the (?:start|beginning)|first)$", m[0], re.I))
    _store(angel, name, more + todo if first else todo + more)
    return f"[gesture:nod] Okay, {name} also does this now: {and_(more)}."


def _store(angel, name: str, todo: list):
    old = rows(angel, name)
    angel._memory.keep("routine", "\n".join(todo), name)
    angel._memory.drop(*old)


def remove(angel, m):
    """'remove play lofi from study time'"""
    name = named(angel, m["name"], near="routine" in m[0].lower())
    if not name:
        return None
    todo = kept(angel)[name]
    found = keeping.find(angel, m["step"], [(i, name, s) for i, s in enumerate(todo)], ask=True)
    if len(found) != 1:
        return f"[gesture:think] {capital(name)} has these steps, Daddy: {and_(todo[:8])}. Which one should go?"
    if len(todo) == 1:
        return f"[gesture:think] That's the only step of {name}, Daddy. Say \"delete the routine {name}\" if you don't need it any more."
    _store(angel, name, [s for i, s in enumerate(todo) if i != found[0][0]])
    return f"[gesture:nod] Okay, {name} no longer does this: {found[0][2]}."


def _planned(angel, name: str) -> list:
    return [t for t in angel._reminders.pending() if (m := LABEL.fullmatch(t.label)) and clean(m[1]) == name]


def delete(angel, m):
    if re.search(r"\ball\b", m[0], re.I):
        all_ = kept(angel)
        if not all_:
            return which(angel)
        if not keeping.sure(angel, f"delete all {len(all_)} of your routines" if len(all_) > 1 else f"delete your routine {next(iter(all_))}"):
            return "[gesture:nod] Okay, I keep them."
        names = list(all_)
    else:
        name = named(angel, m["name"] or m["name2"] or "", near=True)
        if not name:
            return f"[gesture:think] You don't have a routine called {clean(m['name'] or m['name2'] or '')}, Daddy. " + which(angel)
        if not keeping.sure(angel, f"delete your routine {name}"):
            return "[gesture:nod] Okay, I keep it."
        names = [name]
    for name in names:
        angel._memory.drop(*rows(angel, name))
        angel._reminders.cancel(_planned(angel, name), angel._memory)
    return "[gesture:nod] Okay, " + (f"{names[0]} is" if len(names) == 1 else "they are") + " gone."


def rename(angel, m):
    name, now = named(angel, m["name"], near=True), clean(m["new"])
    if not name:
        return None
    problem = taken(angel, now) or f"[gesture:shake] You have a routine called {now} already, Daddy." if now != name and (now in kept(angel) or taken(angel, now)) else ""
    if problem:
        return problem
    todo = kept(angel)[name]
    angel._memory.drop(*rows(angel, name))
    angel._memory.keep("routine", "\n".join(todo), now)
    for t in _planned(angel, name):
        angel._reminders.schedule(t.fire_at - time.time(), f"run the routine {now}", angel._emit, angel._speak_surely, angel._memory, repeat=t.repeat)
        angel._reminders.cancel([t], angel._memory)
    return f"[gesture:nod] Okay, it's called {now} from now on."


# ── Running one ───────────────────────────────────────────
_RUN = re.compile(r"(?:(?:run|start|do|begin|play|launch|activate|execute|go through|it's|it is|time for)(?: my| the)?(?: routine)?(?: called)? \"?(?P<name>.{2,40}?)\"?(?: routine)?|\"?(?P<own>.{2,40}?)\"? routine)(?: now| please)?", re.I)


def _to_run(angel, message: str) -> str:
    """The routine this message starts, or \""""
    text = tidy(message)
    if not text or len(text) > 60 or message.strip().endswith("?"):
        return ""
    name = named(angel, text) or named(angel, re.sub(r"\s+", " ", message))
    if name:
        return name
    m = _RUN.fullmatch(text)
    return named(angel, m["name"] or m["own"], near="routine" in text.lower()) if m else ""


def started(angel, message: str):
    """A name that was said, in any language. None when it is no routine."""
    s = state(angel)
    if s.asked:
        (name, at), s.asked = s.asked, None
        text = tidy(message)
        if time.time() - at < 180 and text:
            if keeping._NEVER_MIND.fullmatch(text) or home(angel).yes_or_no(text) is False:
                return "[gesture:nod] Okay!"
            if not message.strip().endswith("?") and is_step(angel, text) and not _to_run(angel, message):
                return make(angel, name, _wish(text))
    name = _to_run(angel, message)
    return run(angel, name) if name else None


def run_unknown(angel, m):
    """'run the good morning routine' without one called like that"""
    name = clean(m["name"] or m["own"] or "")
    if not re.search(r"\broutine\b", m[0], re.I) or not name or re.match(r"(?:what|which|how|a|an|my|make|create|add|delete|new|every|daily|this|that|skin|skincare|workout|exercise)\b", name):
        return None
    if name in BUILT_IN:
        return run(angel, name)
    return f"[gesture:think] You don't have a routine called {name}, Daddy. Say \"when I say {name}\" and what I should do."


def play(text: str) -> str:
    """'play lofi' says no place: in a routine it is YouTube, so nobody has to be asked"""
    m = re.fullmatch(r"(?:play|put on) (?!(?:the |some |my |this |that )?(?:music|songs?|video|track|next|previous|last|game)\b)(.+?)(?<! youtube)(?<! spotify)", text, re.I)
    return f"play {m[1]} on youtube" if m and not re.search(r"\bon \w+$|\bin \w+$|\bfrom \w+$", m[1], re.I) else text


def _board(angel, name: str, todo: list, at: int, marks: list, end=""):
    keeping.show(angel, capital(name), [{"text": s, "mark": marks[i] if i < len(marks) else "now" if i == at and not end else ""} for i, s in enumerate(todo)], end or f"Step {at + 1} of {len(todo)}", corner=True, last=bool(end))


def run(angel, name: str):
    s = state(angel)
    todo = kept(angel).get(name) or [BUILT_IN[name]]
    if name in s.running:
        return f"[gesture:shake] That would go round in circles, Daddy, so I left out {name}."
    if len(s.running) > 3:
        return "[gesture:shake] Too many routines in one another, Daddy."
    if s.late == name:
        s.late = ""
        if not keeping.sure(angel, f"start your routine {name} now"):
            return "[gesture:nod] Okay, not now."
    said, tongue, marks, failed = angel._said, angel._tongue, [], []
    s.running.append(name)
    try:
        if len(s.running) == 1 and len(todo) > 1:
            angel._reply_aside(f"[gesture:nod] {capital(name)}, here we go!")
        for i, step in enumerate(todo):
            if angel._cancelled:
                break
            if len(s.running) == 1:
                _board(angel, name, todo, i, marks)
            s.trouble, angel._ended = False, ""
            _do(angel, step, tongue)
            if angel._ended == "stopped":
                angel._cancelled = True
            bad = s.trouble or angel._ended == "problem"
            marks.append("not" if bad or angel._cancelled else "ok")
            failed += [step] if bad else []
    finally:
        s.running.remove(name)
        angel._said, angel._tongue, angel._private = said, tongue, False
    stopped = angel._cancelled
    if not s.running:
        _board(angel, name, todo, len(todo) - 1, marks, "Stopped" if stopped else "Done")
    if stopped:
        return home(angel).soul.line("stopped") if not s.running else ""
    if failed:
        s.trouble = True
        return f"[gesture:sad] I did {name}, Daddy, but this didn't work: {and_(failed[:3])}."
    return f"[gesture:clap] {capital(name)}: all done!" if len(todo) > 1 and not s.running else ""


def _do(angel, step: str, tongue: str):
    """One step, like an order of its own"""
    text = tidy(step)
    angel._said, angel._private = step, False
    said = _SAY.fullmatch(text)
    pause = _WAIT.fullmatch(text)
    if said:
        return angel._reply_local("say", said[1])
    if pause:
        n = {"a": 1, "an": 1, None: 3}.get(pause[1], 0) or int(home(angel).AngelReminders()._in_digits(f"{pause[1]} seconds").split()[0] if not pause[1].isdigit() else pause[1])
        until = time.time() + min(600, n * (60 if pause[2].lower() == "minute" else 1))
        while time.time() < until and not angel._cancelled:
            time.sleep(0.1)
        return None
    name = _to_run(angel, step)
    if name:
        angel._reply_local(step, run(angel, name))
        return None
    english = step if languages.english(step) and not languages.HINGLISH.search(step) else angel._in_english(step)
    if english:
        angel._tongue = tongue
        angel._carry_out(play(english))
    return None


def aloud(angel, message: str, reply: str) -> bool:
    """In a routine only what is worth hearing is spoken: the weather, a list, or that something went wrong."""
    s = state(angel)
    if not s.running:
        return True
    if re.match(r"\[gesture:(?:sad|shake|think)\]", reply):
        s.trouble = True
        return True
    return bool(_TO_HEAR.match(message) or message == "say")


# ── At a time ─────────────────────────────────────────────
LABEL = re.compile(r"(?:\(missed while Angel was off\) )?run the routine (.+)", re.I)
_WHEN = re.compile(r"\b(?:every|each|daily|at|in|on|tomorrow|tonight|after|this|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)


def plan(angel, text: str):
    """'every weekday at 8 run my good morning routine'"""
    m = re.fullmatch(r"(?P<a>.*?)\b(?:run|start|do|begin|play|launch)(?: my| the)?(?: routine)?(?: called)? (?P<rest>.+)", text, re.I)
    if not m or not _WHEN.search(m["a"] + " " + m["rest"]) or m["a"] and not _WHEN.match(m["a"]):
        return None
    for name in sorted({*kept(angel), *(BUILT_IN if re.search(r"\broutine|briefing\b", m["rest"], re.I) else ())}, key=len, reverse=True):
        n = re.match(rf'"?{re.escape(name)}"?(?: routine)?(?=[ ,]|$)', m["rest"], re.I)
        if not n:
            continue
        when = (m["a"] + " " + m["rest"][n.end():]).strip(" ,")
        if not when or not _WHEN.match(when):
            return None
        got = angel._reminders.plan(f"remind me {when} to go")
        if not got or got[1] != "go":
            return f"[gesture:think] When, Daddy? Say it like: every weekday at 8 am, run {name}."
        if any(abs(t.fire_at - time.time() - got[0]) < 60 and t.repeat == got[2] for t in _planned(angel, name)):
            return f"[gesture:nod] That's planned already, Daddy: {name}, {angel._reminders.when(time.time() + got[0], got[2])}."
        angel._reminders.schedule(got[0], f"run the routine {name}", angel._emit, angel._speak_surely, angel._memory, repeat=got[2])
        return f"[gesture:nod] Okay! I'll start {name} {angel._reminders.when(time.time() + got[0], got[2])}. When you're away or in a game, I ask you afterwards."
    return None


def away(angel) -> bool:
    try:
        return bool(angel._locked() or angel._user_idle() > 300 or angel._in_game() or angel._full_screen())
    except Exception as e:
        print(f"[Angel] Is somebody there: {type(e).__name__}")
        return False


def due(angel, name: str):
    """It is time for a planned routine. In a game or away: she waits, and asks."""
    name = clean(name)

    def wait():
        until, late = time.time() + LATE, False
        while (gone := away(angel)) or angel._busy.locked() or angel._speaking.is_set() or angel._writer.dictation.on:       # while she writes, an app that opens would get the words
            late = late or gone
            if time.time() > until:
                return
            time.sleep(CHECK)
        if name in kept(angel) or name in BUILT_IN:         # it may be deleted meanwhile
            state(angel).late = name if late else ""
            angel._send_thread(f"run the routine {name}")
    threading.Thread(target=wait, daemon=True).start()


# ── What is said to her ───────────────────────────────────
ORDERS = [(re.compile(pattern, re.I), do) for pattern, do in (
    (r"(?:when(?:ever)?|if|every time|each time|as soon as) i (?:say|tell you|call out)(?: to you)?:? (?P<rest>.+)", when_i_say),
    (r"(?:create|make|add|set up|build|start|new|save|define|i want|i need)(?: me)?(?: an?| my| the)?(?: new)? routine(?:(?: (?:called|named|for|with the name))?:? (?P<name>\"[^\"]+\"|[^:]+?)(?:(?:: ?|(?<=\")[ ,:]*)(?P<steps>.+))?)?", new),
    (r"(?:what|which|how many|show(?: me)?|list|read|tell me)(?: are)?(?: all)?(?: of)?(?: my| the)? routines(?: (?:do|have) (?:i|you) (?:have|got|know)| are there| i have)?", which),
    (r"(?:what (?:does|is in|'s in|happens (?:in|with|when i say|when you run))|what's in|show(?: me)?|read|tell me what|explain|what are the steps (?:of|in)) (?:my |the )?(?:routine )?\"?(?P<name>.{2,40}?)\"?(?: routine)?(?: (?:do|does|contain))?", does),
    (r"(?:add|put|include) (?P<step>.+) (?:to|in|into) (?:my |the )?(?:routine )?\"?(?P<name>.{2,40}?)\"?(?: routine)?(?: (?:at the (?:end|start|beginning)|first|too|as well))?", add),
    (r"(?:remove|delete|take|leave) (?:out )?(?:the step )?(?P<step>.+) (?:from|out of) (?:my |the )?(?:routine )?\"?(?P<name>.{2,40}?)\"?(?: routine)?", remove),
    (r"(?:delete|remove|forget|get rid of|throw away|erase) (?:all (?:of )?(?:my |the )?routines|(?:my |the )?routine (?:called )?\"?(?P<name>.{2,40}?)\"?|(?:my |the )?\"?(?P<name2>.{2,40}?)\"? routine)", delete),
    (r"rename (?:my |the )?(?:routine )?\"?(?P<name>.{2,40}?)\"?(?: routine)? (?:to|into) \"?(?P<new>.{2,40}?)\"?", rename),
    (_RUN.pattern, run_unknown),
)]


def first(angel, message: str):
    text = tidy(message)
    said = plan(angel, text)
    if said is not None:
        return said
    name = _to_run(angel, message)              # after a translation: run "पढ़ाई का समय"
    if name:
        return run(angel, name)
    for pattern, do in ORDERS:
        m = pattern.fullmatch(text)
        if m:
            said = do(angel, m)
            if said is not None:
                return said
    return None


def knows(message: str) -> bool:
    text = tidy(message)
    return bool(ORDERS[0][0].fullmatch(text) or re.search(r"\broutines?\b", text, re.I) and any(p.fullmatch(text) for p, _ in ORDERS))
