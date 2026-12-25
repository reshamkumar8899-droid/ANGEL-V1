"""Orders about Angel herself: hide, come back, restart, update, open her settings, start with the computer."""

import os
import random
import re
import sys
import threading
import time

import clocks
import controls
import settings
import soul
import update

MAC = sys.platform == "darwin"
_LEAD = re.compile(r"^(?:(?:hey|hi|ok(?:ay)?|oh|so|now|well|and|then|just|angel|please|kindly|(?:can|could|will|would) you(?: please)?|you (?:can|may|should)|i (?:want|need|would like) you to|i'd like you to)[ ,.!]+)+", re.I)
_TAIL = re.compile(r"(?:[ ,.!]+(?:please|now|right now|again|angel|for me|then|okay|ok))+$", re.I)
_PC = r"(?:computer|pc|laptop|mac|macbook|system|machine|windows|desktop)"
_TIME = r"(?:(?P<half>half an)|(?P<n>\d+(?:\.\d+)?|an?)) ?(?P<unit>min(?:ute)?s?|hours?)"


def _whole(*patterns):
    return re.compile("|".join(patterns), re.I)


HIDE = _whole(r"(?:hide|go away|disappear|vanish|leave me alone|go hide)(?: (?:yourself|angel|from me|from (?:the|my) (?:screen|desktop)))?(?: (?:for (?:a (?:while|bit|moment|second|minute)|now|some time|" + _TIME + r")|a (?:little )?(?:bit|while)|until (?:i (?:call|need) you|later)))?",
              r"make yourself (?:invisible|disappear)")
SHOW = _whole(r"(?:come|get) (?:back|out)(?: (?:here|to me|to (?:the|my) (?:desktop|screen)|out))?", r"(?:show|unhide) (?:yourself|angel)", r"(?:re)?appear|unhide", r"stop hiding(?: yourself)?", r"i (?:want|need) (?:to see )?you(?: back)?")
COME = _whole(r"come(?: here| to me)?")
WHERE = _whole(r"where (?:are|did) you(?: go| gone| hiding)?", r"where(?:'s| is| has) angel(?: gone)?", r"are you (?:still )?(?:there|here|around)", r"i can(?:'t|not) (?:see|find) you")
RESTART = _whole(r"(?:restart|reboot|reload) (?:yourself|angel|your (?:program|app))|restart", r"start yourself(?: once more)?", r"turn yourself off and on")
CLOSE = _whole(r"(?:close|quit|exit|shut ?down|turn off|switch off|stop running|end|kill|terminate) (?:yourself|angel)", r"(?:shut|turn|switch) (?:yourself|angel) (?:down|off)",
               r"(?:go to (?:sleep|bed)|sleep|rest) for (?:today|the day|tonight|the night)", r"that(?:'s| is) (?:all|it|enough) for (?:today|tonight)", r"good ?bye(?: for (?:today|now))?")
BYE = _whole(r"bye(?:[- ]?bye)?|see you(?: later| tomorrow)?")
_OPEN = r"(?:(?:open|show|change|bring up|go to|take me to|let me (?:see|change))(?: me)? )"
_OWN = r"(?:your|angel(?:'?s)?)"
_WORD = r"(?:settings?|options?|preferences?|setup)(?: (?:window|page|menu))?"
PAGES = {"voice": "voice", "hearing": "hearing|ears?|listening|microphone|mic", "brain": "brain|ai|model", "looks": "looks?|appearance|size|avatar", "memory": "memory|memories",
         "privacy": "privacy", "activity": "activity|history", "about": "about|update|version", "help": "help"}
SETTINGS = _whole(_OPEN + "?" + _OWN + " (?:(?P<page>" + "|".join(PAGES.values()) + ") )?" + _WORD, _OPEN + r"(?:the )?settings (?:of|for) (?:yourself|you|angel)")
VOICE = _whole(r"change your voice", r"i (?:don't|do not) like your voice", r"(?:use|get|take|choose|pick|try) (?:yourself )?(?:an?other|a (?:new|different)) voice", r"(?:speak|talk) (?:with|in) (?:an?other|a different) voice")
_YOU = r"(?: (?:of|for|to|on) (?:yourself|you|angel))?"
CHECK = _whole(r"(?:check|look|search|see if there are)(?: for)?(?: (?:an?|any|new|some))* (?:updates?|new(?:er)? versions?)" + _YOU, r"(?:is|are) there (?:an?|any|some)?(?: new(?:er)?)? ?(?:updates?|versions?)" + _YOU,
               r"are you (?:up to date|the (?:newest|latest) version|(?:on )?the (?:newest|latest))", r"do you have (?:an?|any)(?: new)? updates?")
UPDATE = _whole(r"(?:update|upgrade) (?:yourself|angel)(?: to the (?:newest|latest|new) version)?", r"get (?:your|the) (?:newest|latest|new) version of (?:yourself|angel)", r"(?:install|get|download) your (?:new )?update")
VERSION = _whole(r"(?:what|which) version (?:are you|do you have|of (?:angel|you)(?: (?:is this|are you|do i have|is it))?)", r"(?:what(?:'s| is) )?your version(?: number)?", r"(?:tell me|say) your version(?: number)?")
_START = r"(?:start|open|launch|run|come|wake up|be there|appear|load)(?: (?:yourself|up|angel|automatically))*"
_WITH = (r"(?:(?:together )?with (?:my |the |this )?" + _PC + r"(?: starts?)?|(?:when(?:ever)?|every time|each time|as soon as) (?:(?:my|the|this) )?(?:i (?:start|turn on|switch on|open|boot)(?: up)?(?: (?:my|the|this) " + _PC + r"| it)?|i (?:log|sign) in|"
         + _PC + r" (?:starts?(?: up)?|boots?(?: up)?|(?:turns?|is turned|goes|is switched) on|is on))|(?:at|on) (?:(?:system |" + _PC + r" )?start-?up|log-?in|boot))(?: automatically| by yourself)?")
AUTOSTART = _whole(r"(?P<no>(?:don't|do not|never|stop|no longer|you (?:don't|do not) (?:have|need) to) )?(?:(?:always|also) )?(?:" + _START + r"|(?:start|open|launch|runn|load)ing(?: (?:yourself|up|automatically))*) " + _WITH,
                   r"(?:turn|switch) (?P<way>on|off) (?:your )?auto-?start", r"(?:turn|switch) (?:your )?auto-?start (?P<way2>on|off)")
WHAT = _whole(r"what (?:all |else |things )?(?:can|could) you (?:all )?do(?: for me)?", r"what are you (?:able to do|capable of|good at)", r"what can i (?:say|ask|tell)(?: (?:to )?you)?(?: to do)?", r"show me what you can do", r"help(?: me)?",
              r"what are your (?:features|skills|abilities|commands)", r"how (?:do|can) i use you", r"what do you know how to do")
SECRET = _whole(r"(?P<off>don't |do not |stop )?(?:hide|hiding) (?:yourself |angel )?(?:from|in|during|while) (?:the |my |a )?(?:screen ?-?(?:shar(?:e|es|ing)|recordings?|captures?)|(?:video )?calls?|recordings?|meetings?|i'm sharing my screen)(?: (?:and|or) (?:screen ?-?)?(?:recordings?|sharing|calls?|meetings?))?",
                r"(?P<on>show) yourself (?:in|during) (?:the |my )?(?:screen ?-?sharing|recordings?|(?:video )?calls?)")

ORDERS = (SECRET, HIDE, SHOW, WHERE, RESTART, CLOSE, BYE, SETTINGS, VOICE, CHECK, UPDATE, VERSION, AUTOSTART, WHAT)

EXAMPLES = ("remind me in ten minutes to stretch", "make me a tic-tac-toe game", "open YouTube and play lofi music", "what does this page say?", "what's 15 percent of 80?", "write a note in Notepad",
            "take a screenshot", "show me how to change my wallpaper", "every day at 8, wake me up")


def plain(message: str) -> list:
    """'Angel, could you hide please?' -> ['hide please', 'hide']"""
    text = _LEAD.sub("", re.sub(r"\s+", " ", message.replace("’", "'")).strip(" .,!?~")) or message.strip(" .,!?~")
    short = _TAIL.sub("", text).strip(" .,!?~")
    return [text, short] if short and short != text else [text]


def meant(message: str) -> bool:
    """Is this one of the orders below? Then it is English, and no AI has to look at it first."""
    return len(message) <= 120 and any(p.fullmatch(w) for p in ORDERS for w in plain(message))


def answer(angel, message: str):
    """What she says to such an order, or None. `angel` is the AngelEngine."""
    if not message.strip() or len(message) > 120:
        return None
    words = plain(message)
    found = lambda pattern: next(filter(None, (pattern.fullmatch(w) for w in words)), None)  # noqa: E731
    m = found(SECRET)
    if m:
        return _secret(angel, not (m["off"] or m["on"]))
    m = found(HIDE)
    if m:
        return _hide(angel, _seconds(m))
    if found(SHOW) or angel._hidden and found(COME):
        return _show(angel, "[gesture:wave] I'm back! Did you miss me?")
    if found(WHERE):
        return _show(angel, "[gesture:wave] I'm back! I was only hiding.")
    if found(RESTART):
        return _restart(angel)
    if found(CLOSE) or found(BYE):
        return _close(angel, sure=not found(BYE))
    m = found(SETTINGS)
    if m or found(VOICE):
        page = next((p for p, words in PAGES.items() if m["page"] and re.fullmatch(words, m["page"], re.I)), "") if m else "voice"
        angel._emit("open_settings", {"page": page})
        return "[gesture:nod] Here, pick the voice you like, Daddy!" if page == "voice" else "[gesture:nod] Here they are, Daddy!"
    if found(CHECK):
        angel._emit("open_settings", {"page": "about"})
        update.message(angel, {"type": "check_updates"})
        return "[gesture:nod] I'm looking! You'll see it in this window, Daddy."
    if found(UPDATE):
        angel._emit("open_settings", {"page": "about"})
        new = update.about().get("newer")
        update.message(angel, {"type": "update" if new else "check_updates"})
        return f"[gesture:excited] Okay! I'm getting version {new}, Daddy." if new else "[gesture:think] I don't know of a newer me yet, Daddy. I'm looking once more, in this window."
    if found(VERSION):
        return f"[gesture:salute] I'm version {update.version()}, Daddy!"
    m = found(AUTOSTART)
    if m:
        return _autostart(angel, not m["no"] and "off" not in (m["way"], m["way2"]))
    if found(WHAT):
        angel._emit("open_settings", {"page": "help"})
        one, two = random.sample([e for e in EXAMPLES if not ("Notepad" in e and os.name != "nt")], 2)
        return f"[gesture:excited] Lots of things, Daddy! Try \"{one}\" or \"{two}\". Everything else is in this window."
    return None


# ── Hiding and coming back ────────────────────────────────
def _seconds(m) -> float:
    if not m["unit"]:
        return 0
    n = 0.5 if m["half"] else 1 if m["n"].lower() in ("a", "an") else float(m["n"])
    return n * (3600 if m["unit"].lower().startswith("h") else 60)


def _hide(angel, seconds=0.0):
    if not angel._shell:
        return "[gesture:shy] I can only hide when I'm on your desktop, Daddy. Here you can just close this window."
    if angel._hidden and not seconds:
        return "I'm hidden already, Daddy. Say \"come back\" when you want me."
    if not angel._hidden:
        angel._emit("hide", {})
    angel._hidden = True
    angel._back_at = until = time.time() + min(seconds, 24 * 3600)
    if seconds:
        def back():
            while time.time() < until:
                if not angel._hidden or angel._back_at != until:          # called back, or a new order
                    return
                time.sleep(min(1, max(0, until - time.time())))
            appear(angel, 0)
        threading.Thread(target=back, daemon=True).start()
        return "Okay! I'll be back by myself, Daddy."
    ways = (['say "Angel, come back"'] if angel._wake_active else []) + [
        "click my little picture in the menu bar" if MAC else "click my little picture next to the clock" if os.name == "nt" else "open me once more"]
    return f"Okay, I'm hidden, Daddy. To see me again, {' or '.join(ways)}."


def _show(angel, back: str) -> str:
    hidden = angel._hidden
    angel._emit("come_back", {})
    if not hidden:
        return "[gesture:wave] I'm right here, Daddy!"
    appear(angel)
    return back


def appear(angel, seconds=8.0):
    """When she is hidden: bring her back, and wait until she is there."""
    if not angel._hidden:
        return
    angel._emit("come_back", {})
    until = time.time() + seconds
    while (angel._hidden or not angel._mate) and time.time() < until:
        time.sleep(0.05)


def shell(angel, line, hidden: bool):
    """The program around her window tells whether she can be seen."""
    angel._shell, angel._hidden = line, hidden
    if hidden and not angel._watching:
        def games(last=None):                       # while she is hidden, nobody else sees that a game needs Ctrl+Space
            while angel._hidden:
                playing = angel._in_game()
                if playing != last:
                    last = playing
                    angel._emit("game", {"on": playing})
                time.sleep(1)
            angel._watching = False
        angel._watching = True
        threading.Thread(target=games, daemon=True).start()


def keyboard_back(angel):
    """Her window let go of the keyboard: it belongs to the program that is behind her."""
    if os.name != "nt":
        import desk
        return desk.keyboard_back(angel._own_pids)
    from hands import focus, windows
    behind = windows()                              # also her settings, but never she herself
    if behind and not angel._working:
        focus(behind[0].hwnd)


def to_front(angel, hwnd: int):
    """Her settings window was just opened: it gets the keyboard. Only for windows of her own."""
    if sys.platform == "darwin" or angel._working:
        return
    from hands import focus, windows
    if os.name != "nt":
        for _ in range(20):                         # it takes a moment until the desktop knows a new window
            if hwnd in {w.hwnd for w in windows()}:
                break
            time.sleep(0.1)
    if hwnd in {w.hwnd for w in windows()} - {w.hwnd for w in windows(angel._own_pids)}:
        focus(hwnd)


def missed(angel) -> list:
    """For her window when it comes back: the last words, and her question when one is open."""
    talk = [["user" if m["role"] == "user" else "assistant", soul.named(soul.plain(angel._parse_gestures(m["content"])[0]))[:2000]] for m in angel._memory.load_recent(30)]
    lost = [{"type": "history", "messages": [t for t in talk if t[1]]}]
    if angel._answer == "waiting" and angel._question:
        question = soul.named(angel._question, angel._said)
        lost += [{"type": "message", "role": "assistant", "content": question}, {"type": "confirm", "text": question, "id": angel._asking}]
    return lost


# ── Closing and restarting ────────────────────────────────
def _sure(angel, action: str) -> bool:
    begin = getattr(angel.hands(), "begin", None)
    if begin:
        begin()                                     # an old "stop" doesn't answer this question
    try:
        return angel._confirm(action)
    except Exception as e:                          # Esc
        print(f"[Angel] Asking: {type(e).__name__}")
        return False


def _waiting(angel) -> str:
    """What would be missed in the next hour"""
    soon = [t for t in angel._reminders.pending() if t.fire_at - time.time() < 3600]
    plan = controls.planned(angel)
    if plan:
        return f"I wanted to {plan}"
    if soon:
        return f"I still have to remind you of something {angel._reminders.when(soon[0].fire_at)}"
    if clocks.state(angel).focus or clocks.state(angel).paused:
        return "your " + ("focus still runs" if clocks.state(angel).focus else "timer is only paused")
    return "I'm in the middle of something" if angel._working or angel._steering else ""


def _later(angel, what):
    """Do it after her last words."""
    def wait():
        until = time.time() + 1.5
        while time.time() < until or angel._speaking.is_set() and time.time() < until + 8:
            time.sleep(0.1)
        what()
    threading.Thread(target=wait, daemon=True).start()


def _close(angel, sure=True):
    why = _waiting(angel)
    if (why or not sure) and not _sure(angel, f"close, even though {why}" if why else "close myself now"):
        return "[gesture:excited] Okay, I'm staying!"

    def end():
        if angel._shell:
            angel._emit("quit", {})                 # her window closes, and angel.py with it
            time.sleep(6)
        os._exit(0)
    _later(angel, end)
    return "[gesture:wave] Bye bye, Daddy! See you soon!"


def _restart(angel):
    s = clocks.state(angel)
    why = controls.planned(angel) and _waiting(angel) or (s.focus or s.paused) and f"your {'focus' if s.focus else 'paused timer'} would be gone"         # reminders and timers go on afterwards
    if why and not _sure(angel, f"restart myself, even though {why}"):
        return "[gesture:nod] Okay, then I don't."
    _later(angel, lambda: update.message(angel, {"type": "restart"}))
    return "[gesture:salute] Back in a moment, Daddy!"


# ── Small switches ────────────────────────────────────────
def _secret(angel, on: bool):
    if not (MAC or os.name == "nt"):
        return "[gesture:sad] Linux can't do that, Daddy. Say \"hide\" before you share your screen, then I'm gone completely."
    settings.change(angel, "PRIVATE_WINDOW", "on" if on else "off")
    return "[gesture:nod] Okay, nobody sees me in calls and recordings now. Only you, Daddy!" if on else "[gesture:nod] Okay, others can see me in calls and recordings again."


def _autostart(angel, on: bool):
    update.message(angel, {"type": "autostart", "on": on})
    if bool(update.about().get("autostart")) != on:
        angel._emit("open_settings", {"page": "about"})
        return "[gesture:sad] Hmm, that didn't work, Daddy. Please try the switch in this window."
    return "[gesture:excited] Okay! I'll be here as soon as your computer starts, Daddy." if on else "[gesture:nod] Okay, I'll wait until you open me, Daddy."
