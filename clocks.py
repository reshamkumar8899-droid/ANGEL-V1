"""Time that runs: how long a timer still needs, the stopwatch, and focus with breaks. Timers themselves are reminders (AngelReminders)."""

import datetime
import re
import threading
import time

import keeping
from keeping import and_, capital, home, many, tidy

CHECK = 1               # seconds between looks at the clock
FOCUS, BREAK, LONG = 25, 5, 15
_SPAN = r"(?:\d+(?:\.\d+)? ?(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b)"


class State:
    def __init__(self):
        self.watch = None               # {"since", "before"}: a running stopwatch has since, a stopped one only what it had before
        self.focus = None
        self.paused = {}                # {label: seconds left} of timers that stand still
        self.rang = None                # (label, when) of the last one, for "snooze"
        self.asked = 0.0                # when she asked "for how long?"
        self.last = -9, 0.0             # her last answer about one of these: (the number of the request, when)
        self.which = None               # (some timers, what to do with one, when): she asked which one


def _plain(message: str) -> str:
    return tidy(re.sub(r"\s*[()]\s*", " ", message))


def state(angel) -> State:
    return angel.__dict__.setdefault("_clocks", State())


def spell(seconds: float) -> str:
    """'1 hour and 5 minutes', '2 minutes and 30 seconds'"""
    n = max(0, round(seconds))
    hours, minutes, secs = n // 3600, n % 3600 // 60, n % 60
    parts = [many(hours, "hour")] * bool(hours) + [many(minutes, "minute")] * bool(minutes) + [many(secs, "second")] * bool(secs and not hours)
    return and_(parts) or "0 seconds"


def span(angel, text: str) -> float:
    """'ten minutes', '1 hour and 20 minutes' -> seconds, or 0"""
    text = angel._reminders._in_digits(re.sub(r"\b(?:more|another|extra|about|around)\b ?", "", text, flags=re.I)).strip()
    if not re.fullmatch(rf"{_SPAN}(?:(?:,| and|, and)? {_SPAN})*", text, re.I):
        return 0
    return sum(float(n) * {"h": 3600, "m": 60, "s": 1}[u.lower()] for n, u in re.findall(r"(\d+(?:\.\d+)?) ?([hms])", text, re.I))


def tell(angel):
    """The small clocks under her: what runs right now"""
    angel._emit("clock", {"clocks": running(angel)})


def running(angel) -> list:
    """[{"label", "until" or "since" or "text"}], in seconds since 1970. The window counts by itself."""
    s, out, now = state(angel), [], time.time()
    f = s.focus
    if f:
        out.append({"label": f.label(), "until": f.until, "calm": not f.resting} if not f.left else {"label": "Focus", "text": "paused"})
    if s.watch and s.watch["since"]:
        out.append({"label": "Stopwatch", "since": s.watch["since"] - s.watch["before"]})
    out += [{"label": _title(t.label), "until": t.fire_at} for t in timers(angel) if now < t.fire_at < now + 6 * 3600]
    return (out + [{"label": _title(label), "text": "paused"} for label in s.paused])[:4]


# ── Timers ────────────────────────────────────────────────
def _title(label: str) -> str:
    return "Timer" if label == home_label() else capital(label)


def home_label() -> str:
    return "time's up"


def timers(angel, name="") -> list:
    """Reminders that were set as a timer. name: "pasta" for the pasta timer"""
    all_ = [t for t in angel._reminders.pending() if not t.repeat and (t.label == home_label() or t.label.endswith("timer"))]
    name = re.sub(r"^(?:my|the|this|that|your|other|current|running)\b ?", "", name.strip().lower())
    return [t for t in all_ if set(keeping.tokens(name)) <= set(keeping.tokens(t.label))] if name else all_


def _which(angel, some: list, do) -> str:
    """do(timer) follows when the user has said which one."""
    state(angel).which = some, do, time.time()
    return "[gesture:think] Which one, Daddy? " + capital(and_([f"the {t.label if t.label != home_label() else 'timer without a name'} needs {spell(t.fire_at - time.time())}" for t in some[:4]])) + "."


def _name(m) -> str:
    return (m.groupdict().get("name") or "").strip()


def _again(angel, t, seconds: float):
    """The same timer with another time"""
    angel._reminders.schedule(seconds, t.label, angel._emit, angel._speak_surely, angel._memory)
    angel._reminders.cancel([t], angel._memory)


def left(angel, m):
    """'how long is left on my timer?'"""
    s, name, timer = state(angel), _name(m), bool(re.search(r"\b(?:timers?|alarm)\b", m[0], re.I))
    if s.focus and not timer:
        return s.focus.tell()
    some = timers(angel, name)
    if not some and name and timer:
        return f"[gesture:think] There's no {name} timer, Daddy." if timers(angel) else None
    if not some:
        if s.paused and timer:
            return "Your timer is paused, Daddy: " + and_([f"{spell(n)} left" for n in s.paused.values()]) + "."
        return "[gesture:think] No timer is running, Daddy." if timer and not _made_one(angel) else None
    if len(some) == 1:
        t = some[0]
        return f"{capital(spell(t.fire_at - time.time()))} left" + ("." if t.label == home_label() else f" on the {t.label}.")
    return f"You have {len(some)} timers: " + and_([f"{'one' if t.label == home_label() else 'the ' + t.label} with {spell(t.fire_at - time.time())} left" for t in some[:5]]) + "."


def _made_one(angel) -> bool:
    """She just made an app: "the timer" can be a part of it"""
    return bool(angel._last_app and time.time() - angel._last_app[1] < 1800)


def change(angel, m):
    """'add five minutes to the timer', 'take a minute off the timer'"""
    s, more = state(angel), span(angel, m["span"])
    if not more:
        return None
    less = bool(re.match(r"(?:take|remove|subtract|shorten|make .* shorter)", m[0], re.I)) or "shorter" in m[0].lower()
    some = timers(angel, _name(m))
    if s.focus and not some and not re.search(r"\btimer\b", m[0], re.I) or s.focus and re.search(r"\b(?:focus|pomodoro|break|session)\b", m[0], re.I):
        return s.focus.longer(-more if less else more)
    if not some:
        if s.rang and time.time() - s.rang[1] < 900 and not less:
            return _set(angel, more, s.rang[0])
        return "[gesture:think] No timer is running, Daddy." if re.search(r"\btimer\b", m[0], re.I) and not _made_one(angel) else None
    if len(some) > 1:
        return _which(angel, some, lambda t: _longer(angel, t, -more if less else more))
    return _longer(angel, some[0], -more if less else more)


def _longer(angel, t, more: float):
    rest = t.fire_at - time.time() + more
    if rest < 1:
        return f"[gesture:think] There are only {spell(t.fire_at - time.time())} left, Daddy."
    if rest > 366 * 86400:
        return None
    _again(angel, t, rest)
    return f"[gesture:nod] Okay, {spell(rest)} left now."


def _set(angel, seconds: float, label: str) -> str:
    if not 1 <= seconds <= 366 * 86400:
        return "[gesture:think] That's too long for a timer, Daddy."
    angel._reminders.schedule(round(seconds), label, angel._emit, angel._speak_surely, angel._memory)
    angel.can_undo(angel._reminders.last_one(angel._memory))
    return f"[gesture:nod] Okay, {spell(seconds)}" + (" from now." if label == home_label() else f": {label}.")


def snooze(angel, m):
    s = state(angel)
    if not s.rang or time.time() - s.rang[1] > 1800:
        return None
    seconds = span(angel, m["span"] or "") or 300
    label, s.rang = s.rang[0], None
    return _set(angel, seconds, label)


def ask(angel, m):
    """'set a timer': for how long?"""
    name = _name(m)
    state(angel).asked, state(angel).name = time.time(), f"{name.lower()} timer" if name else home_label()
    return "[gesture:nod] Okay! For how long?"


def answered(angel, message: str):
    """'ten minutes', after she asked"""
    s = state(angel)
    if s.which:
        (some, do, at), s.which = s.which, None
        some = [t for t in some if t in timers(angel)] if time.time() - at < 90 else []
        if some and keeping.called_off(angel, message):
            return "[gesture:nod] Okay!"
        said = [do(some[i]) for i in keeping.chosen(message, [t.label for t in some])]
        if said:
            return said[0] if len(said) == 1 else "[gesture:nod] Okay, done."
    if not s.asked:
        return None
    at, s.asked = s.asked, 0.0
    text = re.sub(r"^(?:for|in|make it|set it (?:to|for)) ", "", _plain(message), flags=re.I)
    seconds = (span(angel, text) or span(angel, f"{text} minutes")) if time.time() - at < 90 else 0
    if seconds:
        return _set(angel, seconds, s.name)
    return "[gesture:nod] Okay!" if time.time() - at < 90 and keeping._NEVER_MIND.fullmatch(text) else None


def stop_timer(angel, m):
    """'stop the timer': with reminders next to it she needn't ask which one"""
    s, some = state(angel), timers(angel, _name(m))
    if not some and not s.paused and s.focus and not _name(m):
        return focus_stop(angel, m)
    if not some and not s.paused:
        return None if _name(m) or angel._reminders.pending() == [] and _made_one(angel) else "[gesture:think] No timer is running, Daddy." if not timers(angel) else None
    if len(some) > 1 and not re.search(r"\b(?:all|both|timers)\b", m[0], re.I):
        return _which(angel, some, lambda t: angel._reminders.cancel([t], angel._memory) or f"[gesture:nod] Okay, the {t.label if t.label != home_label() else 'timer'} is off.")
    angel._reminders.cancel(some, angel._memory)
    s.paused.clear()
    tell(angel)
    return f"[gesture:nod] Okay, {'the timer is' if len(some) < 2 else 'all timers are'} off."


def pause(angel, m):
    s, some = state(angel), timers(angel, _name(m))
    if s.focus and (not some or not re.search(r"\btimer\b", m[0], re.I)):
        return s.focus.pause()
    if len(some) != 1:
        return _which(angel, some, lambda t: _pause(angel, t)) if some else None
    return _pause(angel, some[0])


def _pause(angel, t) -> str:
    s = state(angel)
    s.paused[t.label] = t.fire_at - time.time()
    angel._reminders.cancel([t], angel._memory)
    tell(angel)
    return f"[gesture:nod] Paused, with {spell(s.paused[t.label])} left. Say \"continue the timer\"."


def go_on(angel, m):
    s = state(angel)
    if s.focus and s.focus.left and not re.search(r"\btimer\b", m[0], re.I):
        return s.focus.go_on()
    if not s.paused:
        return None
    all_, s.paused = s.paused, {}
    for label, seconds in all_.items():
        angel._reminders.schedule(seconds, label, angel._emit, angel._speak_surely, angel._memory)
    return "[gesture:nod] It's running again: " + and_([f"{spell(n)} left" for n in all_.values()]) + "."


# ── Stopwatch ─────────────────────────────────────────────
def watch_start(angel, m):
    s = state(angel)
    if s.watch and s.watch["since"] and not re.search(r"\b(?:restart|reset|new|again|over)\b", m[0], re.I):
        return f"It's running already, Daddy: {spell(_watched(s))}."
    going_on = s.watch and re.match(r"(?:continue|resume)", m[0], re.I)
    s.watch = {"since": time.time(), "before": s.watch["before"] if going_on else 0}
    tell(angel)
    return "[gesture:nod] It's running again." if going_on else "[gesture:excited] Go! Say \"stop\" when you're done."


def _watched(s) -> float:
    return s.watch["before"] + (max(0, time.time() - s.watch["since"]) if s.watch["since"] else 0)        # never less than nothing: the clock can be set back


def watch_look(angel, m=None):
    s = state(angel)
    if not s.watch:
        return "[gesture:think] No stopwatch is running, Daddy. Say \"start a stopwatch\"." if m and "stopwatch" in m[0].lower() and not _made_one(angel) else None
    return f"{capital(spell(_watched(s)))}" + (" so far." if s.watch["since"] else ", and it's stopped.")


def watch_stop(angel, m=None):
    s = state(angel)
    if not s.watch or not s.watch["since"]:
        return watch_look(angel, m)
    took = _watched(s)
    s.watch = {"since": 0, "before": took}
    tell(angel)
    return f"[gesture:clap] Stop! {capital(spell(took) if took >= 10 else f'{took:.1f} seconds')}."


def how_long(angel, m):
    """'how long now?': whatever runs"""
    s = state(angel)
    return watch_look(angel) if s.watch and s.watch["since"] else left(angel, m) if s.focus or timers(angel) else None


# ── Focus ─────────────────────────────────────────────────
class Focus:
    """Some time to work, with breaks in between when there are more rounds. By the clock, so a sleeping computer doesn't stretch it."""

    def __init__(self, angel, minutes: float, rounds=1, pause=BREAK):
        self.angel, self.minutes, self.rounds, self.rest = angel, minutes, rounds, pause
        self.round, self.resting, self.left, self.over = 1, False, 0.0, False
        self.until, self.counted = time.time() + minutes * 60, time.time()
        self._lock = threading.RLock()
        threading.Thread(target=self._run, daemon=True).start()

    def label(self) -> str:
        return "Break" if self.resting else f"Focus {self.round}/{self.rounds}" if self.rounds > 1 else "Focus"

    def _run(self):
        while not self.over:
            time.sleep(min(CHECK, max(0.01, self.until - time.time())))
            with self._lock:
                if not self.over and not self.left and time.time() >= self.until:
                    self._next()

    def _next(self):
        """A part is over: the break, the next round or the end."""
        angel = self.angel
        slept = time.time() - self.until > 600          # the computer was asleep: nobody was working
        if not self.resting:
            self._count(self.until)
        if slept:
            return self.end()
        if self.resting:
            self.resting, self.round = False, self.round + 1
            self._begin(self.minutes)
            return self._say(f"[gesture:excited] The break is over, Daddy! Round {self.round} of {self.rounds}: {spell(self.minutes * 60)}.")
        if self.round == self.rounds:
            self.end()
            return self._say(f"[gesture:clap] {spell(self.minutes * 60 * self.rounds)} of focus done! {_today(angel)}I'm proud of you, Daddy.".replace("] 1 h", "] One h"))
        self.resting = True
        self._begin(self.rest)
        self._say(f"[gesture:clap] Round {self.round} is done! Take a break for {spell(self.rest * 60)}: stretch, and drink some water.")

    def _begin(self, minutes: float):
        self.until, self.counted = time.time() + minutes * 60, time.time()
        tell(self.angel)

    def _say(self, text: str):
        def loud():
            said = self.angel._emit_with_gestures(self.angel._local(text))
            self.angel._speak_surely(said)
        threading.Thread(target=loud, daemon=True).start()

    def _count(self, now: float):
        """Its minutes belong to today."""
        minutes, day = max(0, now - self.counted) / 60, f"{datetime.date.today()}"
        self.counted = now
        if minutes < 0.05:
            return
        m = self.angel._memory
        try:
            before = m.kept("focus")
            m.keep("focus", f"{minutes + sum(float(r[2]) for r in before if r[1] == day):.2f}", day)
            m.drop(*(r[0] for r in before))
        except Exception as e:                      # only the sum of today is missing
            print(f"[Angel] Minutes of focus: {type(e).__name__}")

    def end(self):
        with self._lock:
            if not self.over and not self.resting and not self.left:
                self._count(min(time.time(), self.until))
            self.over = True
            if state(self.angel).focus is self:
                state(self.angel).focus = None
        tell(self.angel)

    def tell(self) -> str:
        if self.left:
            return f"You paused, Daddy, with {spell(self.left)} left."
        rest = spell(max(1, self.until - time.time()))
        return f"The break goes on for {rest}." if self.resting else f"{capital(rest)} left" + (f" in round {self.round} of {self.rounds}." if self.rounds > 1 else ". You're doing great!")

    def longer(self, seconds: float):
        with self._lock:
            rest = (self.left or self.until - time.time()) + seconds
            if rest < 1:
                return f"[gesture:think] There are only {spell(rest - seconds)} left, Daddy."
            if self.left:
                self.left = rest
            else:
                self.until += seconds
        tell(self.angel)
        return f"[gesture:nod] Okay, {spell(rest)} left now."

    def pause(self):
        with self._lock:
            if self.left:
                return self.tell()
            if not self.resting:
                self._count(time.time())
            self.left = max(1.0, self.until - time.time())
        tell(self.angel)
        return f"[gesture:nod] Paused, with {spell(self.left)} left. Say \"continue\" when you're back."

    def go_on(self):
        with self._lock:
            self.until, self.counted, self.left = time.time() + self.left, time.time(), 0.0
        tell(self.angel)
        return "[gesture:nod] Okay, back to it! " + self.tell()


def _today(angel) -> str:
    total = sum(float(r[2]) for r in angel._memory.kept("focus", f"{datetime.date.today()}"))
    return f"That makes {spell(round(total) * 60)} today. " if round(total) else ""


def focus(angel, m):
    """'focus for 25 minutes', 'start a pomodoro with 3 rounds'"""
    s, g = state(angel), m.groupdict()
    digits = lambda t: angel._reminders._in_digits(f"{t} minutes").split(" ")[0] if t and not t.isdigit() else t  # noqa: E731
    text = angel._reminders._in_digits(m[0])
    pomodoro = bool(re.search(r"\bpomodoro", text, re.I))
    seconds = span(angel, g.get("span") or "")
    if g.get("span") and not seconds:
        return None
    n = digits(g.get("rounds") or g.get("rounds2") or "")
    rounds = int(n) if n and n.isdigit() else 4 if (pomodoro or g.get("rest")) and not re.search(r"\b(?:one|a single) round\b", text, re.I) else 1
    if s.focus and not (seconds or n):
        return "[gesture:nod] We're on it already! " + s.focus.tell()
    if not 1 <= rounds <= 12 or seconds and not 5 <= seconds <= 6 * 3600:
        return "[gesture:think] Between one minute and six hours, Daddy, and at most 12 rounds."
    if s.focus:
        s.focus.end()
    minutes, rest = seconds / 60 or FOCUS, span(angel, g.get("rest") or "") / 60 or BREAK
    s.focus = Focus(angel, minutes, rounds, rest)
    tell(angel)
    return f"[gesture:nod] {capital(spell(minutes * 60))} of focus" + (f", {rounds} rounds with {spell(rest * 60)} of break in between" if rounds > 1 else "") + ". I'll be quiet and watch the clock. You can do it!"


def focus_stop(angel, m):
    s = state(angel)
    if not s.focus:
        return None
    s.focus.end()
    return f"[gesture:nod] Okay, we stop here. {_today(angel)}Well done!"


def skip(angel, m):
    s = state(angel)
    if not s.focus or not s.focus.resting:
        return None
    f = s.focus
    with f._lock:
        f.resting, f.round = False, f.round + 1
        f._begin(f.minutes)
    return f"[gesture:excited] Okay, round {f.round} of {f.rounds}!"


def focused(angel, m):
    f = state(angel).focus
    if f and not f.resting and not f.left:
        f._count(time.time())
    said = _today(angel)
    return f"[gesture:clap] {said.replace('That makes ', '').strip().rstrip('.').replace(' today', '').capitalize()} of focus today." if said else "None yet today, Daddy. Shall we start? Say \"focus for 25 minutes\"."


def quiet(angel) -> bool:
    """While the user works: no remarks of her own"""
    f = state(angel).focus
    return bool(f and not f.resting and not f.left)


# ── What is said to her ───────────────────────────────────
_WORDS = r"(?:\d+(?:\.\d+)?|an?|half(?: an?)?|[a-z]+(?:[- ][a-z]+)?)"
_TIME = rf"(?:{_WORDS} (?:more |and a half )?(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)(?: and a half)?(?:(?:,| and|, and)? {_WORDS} (?:minutes?|mins?|seconds?|secs?))?)"
_MY = r"(?:(?:my|the|this|that|your) )?"
_NAMED = rf"{_MY}(?:(?P<name>(?!stop|egg-)[a-z][\w' -]{{1,25}}?) )?timers?"
_FOCUS = r"(?:focus(?:ing)?(?: (?:session|time|mode|timer|round|block))?|pomodoros?(?: (?:session|timer|round))?|deep work(?: session)?|concentration)"
ORDERS = [(re.compile(pattern, re.I), do) for pattern, do in (
    (rf"(?:how (?:much (?:more )?time|long|many (?:more )?minutes|much longer|much)|what)(?:'s| is| are| does| do i have| until| till)*(?: (?:still|the|left|remaining|to go|time))*(?: (?:is|does|has|do i have))?(?: (?:on|for|in|of|until|with|by))?(?: {_NAMED})(?: (?:is|has|have|take|need|say|at|still|left|remaining|to go|ends?|done|over|finished|rings?|goes off|now|got))*", left),
    (rf"(?:check|show(?: me)?|tell me|read)(?: how long)? {_NAMED}(?: (?:still )?has(?: left)?)?", left),
    (rf"is {_NAMED} (?:still )?(?:running|on|done|over)", left),
    (r"(?:how (?:much (?:more )?time|long|many (?:more )?minutes|much longer|much)|time)(?: (?:is|do i have|have i got|is there|until (?:the|my) break|till (?:the|my) break))*(?: still)?(?: (?:left|remaining|to go))(?: (?:in|of|on|until|for) (?:the |my |this )?(?:focus|break|pomodoro|round|session)(?: session)?)?|when is (?:the|my) (?:next )?break|how much longer", left),
    (rf"(?:add|put|give me|give) (?P<span>{_TIME})(?: more)?(?: (?:to|on|onto) (?:{_NAMED}|{_MY}(?:focus|pomodoro|session|break)(?: session)?)| more)?", change),
    (rf"(?:extend|lengthen|shorten|prolong) (?:{_NAMED}|{_MY}(?:focus|pomodoro|session|break)(?: session)?) (?:by|with|for) (?P<span>{_TIME})", change),
    (rf"(?:take|remove|subtract) (?P<span>{_TIME}) (?:off|from|off of) (?:{_NAMED}|{_MY}(?:focus|pomodoro|session|break)(?: session)?)", change),
    (rf"make (?:it|{_NAMED}|{_MY}(?:focus|break)) (?P<span>{_TIME}) (?:longer|shorter)", change),
    (rf"(?P<span>{_TIME}) more", change),
    (rf"(?:snooze|remind me again|again|once more)(?: it| that)?(?: (?:for|in) (?P<span>{_TIME}))?", snooze),
    (r"(?:set|start|begin|put on|i need|give me)(?: me)? (?:an?|the|another|one)(?: new)? (?:(?P<name>(?!new|quick|simple|egg-|stop)[a-z][\w'-]{1,20}(?: [\w'-]{2,20})?) )?timer(?: for me)?", ask),
    (rf"(?:stop|cancel|turn off|switch off|clear|end|delete|kill|remove) (?:all (?:of )?)?(?:both )?{_NAMED}", stop_timer),
    (rf"(?:pause|hold|freeze) (?:{_NAMED}|{_MY}{_FOCUS})", pause),
    (rf"(?:continue|resume|unpause|go on with|restart|start)(?: {_MY}(?:{_FOCUS}|timer))?(?: again)?", go_on),
    (r"(?:start|begin|run|launch|open|restart|reset|continue|resume|use|i need)(?: up)?(?: an?| the| my| another)?(?: new)? stop ?watch(?: again| now| over)?|(?:start timing(?: me| this)?|time (?:me|this))(?: now)?|stop ?watch", watch_start),
    (r"(?:how (?:long|much time)|what(?:'s| is| does)?|show(?: me)?|check|read|where is)(?: (?:is|has|time|it|been|on|say|we at))*(?: the| my)? stop ?watch(?: (?:say|at|now|been running|running|so far|show))*|how (?:long|much time)(?: (?:has it been|is it|was that|did (?:it|that|i) take|has passed|did i need))(?: now| so far| already)?", watch_look),
    (r"(?:stop|end|halt|pause|turn off)(?: the| my)? stop ?watch|stop timing(?: me| this)?", watch_stop),
    (r"how long(?: now| so far| already| still| yet)|(?:and )?now", how_long),
    (rf"(?:(?:let'?s |help me |i want to |i need to |start )?(?:focus|concentrate|focusing)|(?:start|begin|do|set|make|run|i want|i need|give me|let'?s (?:start|do))(?: me)?(?: an?| the| my| another| one)?(?: new)? (?:(?P<span2>{_TIME}|\d+[- ]minute) )?{_FOCUS}|focus (?:session|mode|time)|pomodoro)"
     rf"(?:,? (?:for|of|with|lasting) (?P<span>{_TIME}))?(?:,? (?:(?:with|of|for|and) )?(?P<rounds>\d+|[a-z]+) (?:rounds?|pomodoros|times|sessions|cycles)(?: of (?:{_TIME}))?)?(?:,? (?:and|with) (?:a )?(?P<rest>{_TIME}) (?:of )?breaks?)?(?: now)?", None),
    (rf"(?:stop|end|cancel|quit|finish|abort|leave|exit|turn off)(?: with)? {_MY}(?:{_FOCUS}|session|break and focus)|(?:i'm|i am) (?:done|finished) (?:with )?(?:focusing|{_MY}focus|working)|stop focusing", focus_stop),
    (r"(?:skip|end|stop|no) (?:the |this |my |more )?break|i'm back(?: from (?:the|my) break)?|break is over", skip),
    (r"how (?:long|much(?: time)?|many minutes)(?: (?:did|have) i)(?: been)? (?:focus(?:ed|ing)?|work(?:ed|ing)?|concentrated?)(?: today| so far)*|(?:my|show my) focus (?:time )?today", focused),
)]


def _focus(angel, m):
    text = re.sub(r"\b(\d+)-minute\b", r"\1 minute", m[0])
    if m["span2"]:
        text = f"focus for {m['span2'].replace('-', ' ')}" + ("s" if m["span2"].endswith("minute") else "") + text[m.end("span2") - m.start():].replace(" focus", "", 1).replace(" session", "", 1)
        m = next(p for p, do in ORDERS if do is None).fullmatch(re.sub(r"(minutes?) pomodoro\w*", r"\1", text)) or m
    return focus(angel, m)


def first(angel, message: str):
    text, s = _plain(message), state(angel)
    said = _first(angel, message, text, s)
    if said is not None:
        s.last = angel._serving, time.time()
    return said


def _first(angel, message: str, text: str, s):
    if s.watch and s.watch["since"] and home(angel).is_stop(message):
        return watch_stop(angel)
    near = angel._serving - s.last[0] <= 1 and time.time() - s.last[1] < 120
    timer = " " in text and any(time.time() - t.made < 120 for t in timers(angel))
    if (near or timer) and re.fullmatch(r"(?:pause|hold)(?: (?:it|that))?", text, re.I):         # right after "start a stopwatch" that is not the music
        if s.watch and s.watch["since"]:
            return watch_stop(angel)
        if s.focus or timer:
            return pause(angel, next(p for p, do in ORDERS if do is pause).fullmatch("pause the focus" if s.focus else "pause the timer"))
    if near and s.watch and not s.watch["since"] and not (s.focus or s.paused) and re.fullmatch(r"(?:continue|resume|go on)(?: (?:it|that))?", text, re.I):
        return watch_start(angel, re.match(r".*", "resume"))
    if (s.focus or timers(angel)) and home(angel).is_stop(message) and re.search(r"\b(?:stop|cancel|abort)\b", text, re.I):       # what still runs, and how to stop it
        what, rest = ("focus", s.focus.left or s.focus.until - time.time()) if s.focus else ("timer", timers(angel)[0].fire_at - time.time())
        return f"[gesture:nod] Okay! Your {what} still runs, Daddy, {spell(rest)} left. Say \"stop the {what}\" if you don't need it."
    for pattern, do in ORDERS:
        m = pattern.fullmatch(text)
        if m:
            said = (do or _focus)(angel, m)
            if said is not None:
                return said
    return None


# What says without anything running that it is hers: the others need a timer, a stopwatch or a focus
_SURE = re.compile(r"\b(?:timers?|stop ?watch|focus\w*|pomodoros?)\b", re.I)


def knows(message: str) -> bool:
    text = _plain(message)
    return bool(_SURE.search(text)) and any(p.fullmatch(text) for p, _ in ORDERS)
