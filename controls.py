"""Orders for the computer itself that need no mouse: exact volume, brightness, lock, battery, files, and the weather and time.
parse() understands a sentence and does nothing. answer() does it, through machine.py, files.py, weather.py, clock.py and units.py."""

import re
import sys
import threading
import time

import clock
import files
import hindi
import languages
import machine
import settings
import units
import weather

ASKED = 180             # seconds in which "Lahore" or "the second one" is an answer to what she asked
RECENT = 600            # seconds in which "show it in the folder" still means the file from before
WARN = 120              # she warns this many seconds before the computer goes off


class State:
    """What she still remembers of the talk about the computer"""

    def __init__(self):
        self.asked = None               # (what she asked, more, when)
        self.hits, self.found_at = [], 0.0
        self.plan = None
        self.weather_at = 0.0
        self.board = False              # is the list of files on the board?


def _state(angel) -> State:
    return angel.__dict__.setdefault("_controls", State())


# ── A clean sentence ──────────────────────────────────────
_START = re.compile(r"^(?:(?:hey|hi|ok(?:ay)?|so|well|and|now|then|um+|uh+|oh|yo|hmm+|please|pls|angel|daddy|quickly|just|kindly|also|(?:can|could|would|will) you(?: please)?|i (?:want|need) you to|i'd like you to|i would like you to|"
                    r"(?:can|could) you tell me|(?:please )?tell me|do you know|let me know|i (?:want|need) to know|check(?= (?:how|if|whether|what)\b)|i wonder)(?:[\s,.!:-]+))(?=\S)", re.I)
_END = re.compile(r"[\s,]+(?:please|pls|for me|angel|daddy|thanks|thank you|quickly|right away|real quick|okay|ok|bro|yaar|na|jaldi)[\s.!?]*$", re.I)


def _clean(message: str) -> str:
    text = re.sub(r"\s+", " ", message.replace("’", "'").replace("‘", "'")).strip(" .!?,…")
    while True:
        new = _END.sub("", _START.sub("", text)).strip(" .!?,…")
        if new == text or not new:
            break
        text = new
    # "tell me what the weather is like", "if it will rain tomorrow", "how much battery I have left"
    text = re.sub(r"^(what|how loud|how bright|how big|how large|how full|how slow) (the|my) ((?:[\w'-]+ ){0,3}?[\w'-]+) is( like)?\b", lambda m: f"{'what is' if m[1].lower() == 'what' else m[1] + ' is'} {m[2]} {m[3]}{m[4] or ''}", text, flags=re.I)
    text = re.sub(r"^(?:if|whether) (it|there|my \w+|the \w+) (will|is|does)\b", r"\2 \1", text, flags=re.I)
    text = re.sub(r"^(how (?:much|many|long) .*?)\bi (have|do)\b", r"\1do i \2", text, flags=re.I) if not re.search(r"\b(?:do|can|should|will|did|have) i\b", text, re.I) else text
    return re.sub(r"^(what time) it is\b", r"\1 is it", text, flags=re.I)


# ── Sound and brightness: the same words for both ─────────
_SOUND = r"(?:(?:the|my|this) )?(?:(?:computer|pc|laptop|mac|system|master|overall|speaker|main)(?:'s)? )?(?:volume|sound|audio|music volume|sound volume|speaker|speakers|music)(?: level)?"
_LIGHT = r"(?:(?:the|my|this) )?(?:(?:screen|display|monitor|computer|pc|laptop|mac)(?:'s)? )?brightness(?: of (?:the|my) (?:screen|display|monitor|laptop|computer))?(?: level)?"
_FACE = r"(?:(?:the|my|this) )?(?:(?:computer|laptop|pc) )?(?:screen|display|monitor)"
_LEVEL = r"(?:(\d+(?:\.\d+)?)(?: ?(?:%|percent|per cent|percents))?|(?:the |its )?(half|halfway|0\.5|full|middle|max(?:imum)?|min(?:imum)?|highest|lowest|loudest|quietest|brightest|darkest|0\.25|0\.75))"
_WORTH = {"half": 50, "halfway": 50, "0.5": 50, "middle": 50, "0.25": 25, "0.75": 75, "full": 100, "max": 100, "maximum": 100, "highest": 100, "loudest": 100, "brightest": 100,
          "min": 0, "minimum": 0, "lowest": 0, "quietest": 0, "darkest": 0}
_MUCH = r"(?: (?:by )?(?:(a (?:little|tiny|bit|touch|notch|smidge)(?: bit)?(?: more)?|slightly|some)|(a lot(?: more)?|much|way|a whole lot)|more|again|further))?"
_SET = r"(?:set|put|turn|change|make|bring|get|raise|lower|increase|decrease|reduce|crank|move|adjust|dim|keep|switch)"


def _number(m, i: int) -> float:
    """"40", "0.5" (somebody said half) or "full" """
    return _WORTH[m[i] or m[i + 1]] if (m[i] or m[i + 1]) in _WORTH else float(m[i])


def _step(m, little: int, lot: int) -> int:
    return 5 if m[little] else 25 if m[lot] else 10


def _level(t: str, thing: str, it: str):
    """("to", 40), ("by", -10) or ("get",) for a sentence about the volume or the brightness. it: words such as "it" that only count in a longer order."""
    m = re.fullmatch(rf"(?:{_SET} )?{thing}(?: (?:back )?(up|down|back))?(?: (?:to|at|on|is|=|of|as)(?: about| around)?)? {_LEVEL}", t)
    if m and (m[1] in (None, "back") or re.search(r" (?:to|at) ", t)) and not re.search(rf"^{thing} of ", t):
        return "to", _number(m, 2)
    m = re.fullmatch(rf"(?:{_SET} (?:{it}) (?:up |down )?to|(?:{_SET} )?(?:{thing}|{it}) all the way to|{_SET}(?: up| down)? {thing} to) {_LEVEL}", t)
    if m:
        return "to", _number(m, 1)
    m = re.fullmatch(rf"(?:(?:{_SET}|give me) )?(?:at |to )?{_LEVEL} (?:{re.sub('^.*?[)][?]', '', thing, count=1)})", t)
    if m:
        return "to", _number(m, 1)
    m = re.fullmatch(rf"(?:{_SET} )?(?:{thing}|{it}) (?:all the way|fully|completely) (up|down)|{_SET} (up|down) (?:{thing}) (?:all the way|fully)", t)
    if m:
        return "to", 100 if (m[1] or m[2]) == "up" else 0
    m = re.fullmatch(rf"(?:{_SET} )?(?:{thing}|{it}) (up|down)(?: by)? (\d+)(?: ?(?:%|percent|points?|steps?))?|(?:(increase|raise|boost|turn up|crank up)|(?:lower|decrease|reduce|turn down|dim)) (?:{thing}|{it}) by (\d+)(?: ?(?:%|percent|points?))?|{thing} ?(\+|plus|-|minus) ?(\d+)(?: ?%)?", t)
    if m:
        return "by", float(m[2] or m[4] or m[6]) * (1 if m[1] == "up" or m[3] or m[5] in ("+", "plus") else -1)
    m = re.fullmatch(rf"(?:{_SET} )?{thing} (?:(up|higher)|down|lower){_MUCH}", t) or re.fullmatch(rf"(?:(increase|raise|boost|turn up|crank up|bring up)|lower|decrease|reduce|turn down|bring down) {thing}{_MUCH}", t)
    if m:
        return "by", _step(m, 2, 3) * (1 if m[1] else -1)
    if re.fullmatch(rf"(?:what(?:'s| is)|how high is|how much is) (?:{thing})(?: (?:at|on|set to|right now|now|at right now|at now|currently))*|what (?:{re.sub('^.*?[)][?]', '', thing, count=1)}) (?:is it|am i|are we)(?: (?:at|on))?", t):
        return ("get",)
    return None


_LOUD = re.compile(rf"(?:(?:make|turn|play) (?:it|this|that|{_SOUND}) )?(?:(a (?:little|bit|tiny|little bit|tiny bit)|slightly|some)|(much|way|a lot|even)|)? ?(louder|quieter|softer)(?: (?:(a (?:little|bit|little bit))|(a lot)|still|again))?")
_TOO_LOUD = re.compile(rf"(?:it's|it is|that's|that is|this is|(?:{_SOUND})(?: is|'s)) (?:(a (?:bit|little)|slightly)|(way|much|far)|)? ?too (loud|quiet|low|high)")
_HOW_LOUD = re.compile(rf"how loud (?:is|are) (?:it|{_SOUND}|(?:the|my) (?:computer|pc|laptop|mac))(?: (?:now|right now|set|at the moment))?|(?:is|are) (?:it|{_SOUND}|(?:the|my) (?:computer|pc|laptop)) (?:muted|on mute)|is {_SOUND} (?:on|off)")
_ALL = r"(?:it|this|that|everything|all|{0}|(?:the|my)? ?(?:computer|pc|laptop|mac))".format(_SOUND)
_MUTE = re.compile(rf"(un)?mute(?: {_ALL})?(?: again)?|(?:turn|switch) (?:{_SOUND}) (on|off)|(?:turn|switch) (on|off) (?:{_SOUND})|(?:{_SOUND}) (on|off)|put (?:it|the (?:computer|pc)) on mute|silence (?:the |my )?(?:computer|pc|laptop)")
_BRIGHTER = re.compile(rf"(?:make|turn|set) {_FACE}(?: (a (?:little|bit|little bit|tiny bit)|slightly)| (much|way|a lot))? (brighter|darker|dimmer|less bright|lighter)(?: (?:(a (?:little|bit|little bit))|(a lot)))?|(brighten|dim) (?:up )?{_FACE}(?: (?:(a (?:little|bit|little bit))|(a lot)))?"
                       rf"|{_FACE}(?: is|'s) (?:(a (?:bit|little)|slightly)|(way|much|far)|)? ?too (bright|dark|dim)")


def _sound(t: str):
    m = _MUTE.fullmatch(t)
    if m:
        way = m[2] or m[3] or m[4]
        return "volume", "mute", not (m[1] or way == "on")
    if _HOW_LOUD.fullmatch(t):
        return "volume", "get"
    m = _LOUD.fullmatch(t)
    if m:
        return "volume", "by", (5 if m[1] or m[4] else 25 if m[2] and m[2] != "even" or m[5] else 10) * (1 if m[3] == "louder" else -1)
    m = _TOO_LOUD.fullmatch(t)
    if m and not (t.startswith(("it", "that", "this")) and m[3] in ("quiet", "low", "high")):
        return "volume", "by", (5 if m[1] else 25 if m[2] else 15) * (-1 if m[3] in ("loud", "high") else 1)
    if re.fullmatch(r"(?:make it |turn it )?as (loud|quiet) as (?:possible|it gets|you can)", t):
        return "volume", "to", 100 if "loud" in t else 0
    found = _level(t, _SOUND, "it|this")
    if found and found[0] == "to" and re.search(r"\b(?:music|speakers?|sound|audio) (?:is |of |at |on |=)?(?:\d|half|full|max|min)", t) and not re.search(r"volume|level|\bto\b|%|percent", t):
        return None                             # "music 2000", "sound of 90"
    return ("volume", *found) if found else None


def _screen(t: str):
    m = _BRIGHTER.fullmatch(t)
    if m:
        g = m.groups()
        up = g[2] in ("brighter", "lighter") or g[5] == "brighten" or g[10] in ("dark", "dim")
        return "brightness", "by", (10 if g[0] or g[3] or g[6] or g[8] else 40 if g[1] or g[4] or g[7] or g[9] else 20) * (1 if up else -1)
    if re.fullmatch(rf"how bright is {_FACE}(?: (?:now|right now|set))?", t):
        return "brightness", "get"
    if re.fullmatch(rf"(?:make {_FACE} )?as (?:bright|dark) as (?:possible|it gets)", t):
        return "brightness", "to", 100 if "bright" in t else 0
    found = _level(t, _LIGHT, "(?!)")
    return ("brightness", *found) if found else None


# ── Dark mode, night light, screen off ────────────────────
_PC = r"(?:(?:the|my|this|our) )?(?:whole )?(?:computer|pc|p\.c\.?|laptop|macbook|mac|machine|system|notebook)"
_WHERE_ALL = rf"(?: (?:on|for|in|of) (?:{_PC}|windows|(?:the )?desktop|everything))?"
_DARK = re.compile(rf"(?:(?:turn|switch) (on|off) |(enable|activate|use|start|put on)|(disable|deactivate|stop|leave)|(?:switch|change|go|(?:set|put|switch|change) (?:it|the theme|{_PC}|windows|everything))(?: back)? (?:in|to|into) )? ?(?:the |windows |system )*(dark|light|black|bright|white) (?:mode|theme)(?: (on|off))?{_WHERE_ALL}")
_DARK2 = re.compile(rf"(?:turn|switch|put|set) (?:the )?(dark|light) (?:mode|theme)(?: back)? (on|off){_WHERE_ALL}|(?:make|turn) (?:windows|everything|{_PC}|the (?:desktop|theme)) (dark|light)|(is) (?:the )?(dark|light) mode (?:on|off|active)")
_NIGHT = re.compile(rf"(?:(?:turn|switch) (on|off) |(enable|activate|use|start|put on) |(disable|deactivate|stop) )?(?:the )?(?:night ?light|night ?shift|night mode|blue ?light filter|eye (?:comfort|saver|protection)(?: mode)?|warm (?:colou?rs|light))(?: (on|off))?{_WHERE_ALL}"
                    r"|(?:turn|switch) (?:the )?(?:night ?light|night ?shift|night mode|blue ?light filter) (on|off)")
_BLANK = re.compile(r"(?:(?:turn|switch|shut) off|blank|black out) (?:(?:the|my) )?(?:(?:computer|laptop|pc) )?(?:screen|monitor|monitors|display|screens|displays)|(?:turn|switch|shut) (?:(?:the|my) )?(?:(?:computer|laptop|pc) )?(?:screen|monitor|monitors|display|screens|displays) off|(?:screen|monitor|display) off")


def _colours(t: str):
    m = _DARK.fullmatch(t)
    if m:
        off = m[1] == "off" or bool(m[3]) or m[5] == "off"
        return "dark", (m[4] in ("dark", "black")) != off
    m = _DARK2.fullmatch(t)
    if m:
        if m[4]:
            return "dark", None
        return "dark", (m[1] or m[3]) == "dark" if m[3] or m[2] == "on" else m[1] != "dark"
    m = _NIGHT.fullmatch(t)
    if m:
        return "night", not (m[1] == "off" or m[3] or m[4] == "off" or m[5] == "off")
    return ("screen off",) if _BLANK.fullmatch(t) else None


# ── Lock, sleep, off ──────────────────────────────────────
_POWER = (
    ("lock", re.compile(rf"lock (?:up )?(?:{_PC}|windows|(?:(?:the|my) )?(?:(?:computer|pc|laptop) )?screen|(?:the |my )?desktop)|lock {_PC} up")),
    ("off", re.compile(rf"(?:shut ?down|power (?:off|down)|shut off|switch off|turn off|shut) (?:{_PC})(?: (?:completely|down|off))?|(?:turn|switch|shut|power) (?:{_PC}) (?:off|down)|(?:shut ?down|power off|power down)(?: windows| everything)?|shut windows down")),
    ("restart", re.compile(rf"(?:restart|re-start|reboot|re-boot|reset)(?: {_PC}| windows)|reboot|(?:turn|switch) (?:{_PC}) off and on(?: again)?")),
    ("sleep", re.compile(rf"go to sleep|(?:go (?:in)?to |switch to |turn on |enable )?sleep mode|(?:put|send|set) (?:{_PC}) (?:to sleep|in(?:to)? (?:sleep|standby)(?: mode)?|on standby)|(?:{_PC}) sleep|sleep (?:the |my )(?:computer|pc|laptop|mac)|standby|suspend (?:{_PC})")),
    ("hibernate", re.compile(rf"hibernate(?: {_PC})?|(?:put|send) (?:{_PC}) (?:in(?:to)? |to )?(?:hibernation|hibernate)")),
    ("log out", re.compile(rf"(?:log|sign) me (?:out|off)(?: of (?:{_PC}|windows|my account on (?:{_PC})))?|log ?off(?: (?:from |of )?(?:{_PC}|windows))?|(?:log|sign) out (?:of|from) (?:{_PC}|windows)")),
)
_OFFS = r"(?:(?:the|that|my|a) )?(?:(?:planned|scheduled|automatic) )?(?:shut(?:ting)? ?down|restart(?:ing)?|re ?boot(?:ing)?|power(?:ing)? ?off|turning off|sleep(?:ing)?(?: timer)?|log(?:ging)? ?(?:out|off)(?: me)?)"
_CALL_OFF = re.compile(rf"(?:cancel|stop|abort|call off|forget(?: about)?|undo|don't do) {_OFFS}(?: (?:timer|plan|{_PC}))?|(?:don't|do not|never ?mind,? don't|no,? don't) (?:shut ?down|restart|re ?boot|turn off|switch off|power off|shut off|go to sleep(?= )|turn|shut|switch|log me out|log out)(?: (?:{_PC}))?(?: (?:off|down))?(?: (?:any ?more|now|yet|today|tonight))*|(?:keep|leave) (?:{_PC}) (?:on|running)")
_WHEN_OFF = re.compile(rf"(?:how (?:long|much time|many minutes)(?: (?:is )?(?:left|it is|is it|do i have))?(?: left)? ?(?:un|')?(?:til|till|before|to)|when(?: is| will| do| does| are you|'s)?|what time(?: is| will| do| does| are you)?|is) (?:(?:{_PC}) |you |it |there |the )?(?:going to |will |be )?{_OFFS}(?: (?:{_PC}))?(?: (?:planned|scheduled|happening|happen|set|time))?|(?:is|are) (?:there )?(?:{_OFFS}) (?:planned|scheduled|set)")
_POINT = re.compile(r"\b(?:in|after|at|by|tonight|tomorrow|within|when|around)\b")


def _power(t: str):
    def what(text):
        return next((name for name, pattern in _POWER if pattern.fullmatch(text.strip(" ,"))), "")
    if _CALL_OFF.fullmatch(t):
        return ("call off",)
    if _WHEN_OFF.fullmatch(t):
        return ("when off",)
    t = re.sub(r"^(?:schedule|plan|set)(?: up)? (?:an? |the )?(shut ?down|restart|reboot)(?: of (?:my|the) (?:computer|pc|laptop|mac))? (?=in|at|for|after|tonight|tomorrow)(?:for (?=\d))?", lambda m: f"{m[1]} the computer ", t)
    t = re.sub(rf"^(?:schedule|set) ({_PC}) to (shut ?down|restart|reboot|sleep|lock|turn off|go to sleep)\b", lambda m: f"put {m[1]} to sleep" if "sleep" in m[2] else f"{m[2]} {m[1]}", t)
    t = re.sub(r"(?<=\w) (?:right now|now|immediately|at once)$", "", t) if t != "sleep now" else t
    now = what(t)
    if now:
        return "power", now, None
    for m in _POINT.finditer(t):                # "shut down in 30 minutes"
        name = what(t[:m.start()]) if m.start() else ""
        at = name and clock.when(t[m.start():])
        if at:
            return "power", name, at
    if _POINT.match(t):                         # "in 30 minutes shut down the computer"
        for i in [i for i, c in enumerate(t) if c == " "][::-1]:
            at = what(t[i:]) and clock.when(t[:i])
            if at:
                return "power", what(t[i:]), at
    return None


# ── How is the computer? ──────────────────────────────────
_MINE = rf"(?:{_PC}|(?:the|my) (?:hard ?(?:drive|disk)|ssd|disk|drive|disks|drives)|here|(?:drive )?([a-z])(?: drive|:)?|(?:the |my )?([a-z]) drive)"
_HEALTH = tuple((name, re.compile(pattern)) for name, pattern in (
    ("battery", rf"(?:(?:what(?:'s| is)|how(?:'s| is)|show me|how (?:full|much|low|high) is) )?(?:the |my )?(?:(?:computer|laptop|pc|mac)(?:'s)? )?battery(?: (?:level|status|percentage|percent|life|charge|left|health|at|doing|like|now|right now))*|how much (?:battery|charge|power|juice)(?: life)?(?: (?:do (?:i|we) have|is|does (?:{_PC}) have|have i got|i have))?(?: (?:left|there|remaining))?|"
                rf"what percent(?:age)? is (?:my|the) battery(?: at)?|how long (?:will|does|can) (?:my |the )?(?:laptop |computer )?battery (?:last|hold|be good for)|(?:is|am) (?:{_PC}|i|it|(?:my|the) battery) (?:charging|plugged in|charged|full|low|on battery)(?: (?:now|right now|yet))?|how much longer (?:will|does) (?:my |the )battery last|how much time (?:is left|do i have)(?: left)? on (?:my |the )?battery|(?:what(?:'s| is) )?the battery (?:level|percentage|status|charge) (?:of|on) {_PC}"),
    ("disk", rf"(?:how much|how many (?:gb|gigabytes)(?: of)?)(?: (?:free|empty|disk|storage|hard drive|drive|available))*(?: (?:space|storage|room))(?: (?:do (?:i|we) have|is|have i got|does (?:{_PC}) have|are))?(?: (?:left|free|available|there|remaining|empty|still))*(?: on {_MINE})?|do i have (?:enough|any|much) (?:free |disk )?(?:space|storage)(?: left)?|(?:the |my )?available (?:disk )?(?:space|storage)|(?:is|are) (?:my |the )(?:disks?|drives?|hard drives?|hard disks?|storage|ssd|c drive) (?:almost |nearly |getting )?full|"
             rf"how full (?:is|are) (?:my |the )(?:disks?|drives?|hard drives?|storage|ssd|c drive|{_PC})|(?:my |the )?(?:free|disk|storage) (?:disk )?(?:space|usage)(?: (?:left|on {_MINE}))?|(?:what(?:'s| is) )?(?:my |the )storage(?: (?:left|like|space|status))?"),
    ("memory", rf"how much (?:free )?(?:ram|memory)(?: (?:do (?:i|we) have|is(?: being)?|does (?:{_PC}) have|have i got|am i using|is (?:{_PC}) using))?(?: (?:left|free|available|used|in use|there))*(?: (?:on|in) (?:{_PC}))?|(?:what(?:'s| is) )?(?:my |the )?(?:ram|memory) (?:usage|use)|(?:is|how full is) (?:my |the )?(?:ram|memory)(?: full)?"),
    ("busy", rf"(?:why is|why's) (?:{_PC}|everything|windows|it all) (?:(?:being|running|getting|going) )?(?:so |this |very |really |such |that )?(?:slow(?:ly)?|laggy|lagging|sluggish|hot|loud|noisy)(?: (?:today|now|right now|lately|again))?|(?:{_PC}) (?:is|'s|runs|feels|has been|has become) (?:being |running |so |very |really |super |too |getting |a bit |extremely )*(?:slow|laggy|lagging|sluggish)(?: (?:today|now|right now|lately|again))?|"
             rf"what(?:'s| is) (?:slowing (?:down )?(?:{_PC})(?: down)?|making (?:{_PC}) (?:so )?(?:slow|laggy)|(?:using|taking|eating) (?:up )?(?:so much |all |all of |the most |most of )?(?:my |the )?(?:cpu|ram|memory|processor))|(?:which|what) (?:program|app|apps|programs|application|process)(?:s|es)? (?:is |are )?(?:uses?|using|takes?|taking|eats?|eating)(?: up)? (?:the most|most of|all|so much|the least)(?: of)?(?: my| the)? ?(?:cpu|ram|memory|processor|power|battery)?|(?:what(?:'s| is) )?(?:my |the )?(?:cpu|processor) (?:usage|load|use)|how busy is (?:my |the )?(?:cpu|processor|{_PC})"),
    ("close biggest", r"(?:close|quit|end|kill|stop) (?:the |that )?(?:program|app|application|one|thing|process)(?: that(?:'s| is)?| which(?: is)?)? ?(?:using|uses|taking|takes|eating|eats|with|slowing)(?: up)? ?(?:the most|most|all|so much|the)(?: of)?(?: my| the)? ?(?:ram|memory|cpu|processor)|close the (?:biggest|heaviest|hungriest) (?:program|app)"),
    ("uptime", rf"(?:what(?:'s| is) (?:my |the )?)?(?:system |computer )?uptime|how long (?:has|have|is) (?:{_PC}) (?:been )?(?:on|running|up|awake|turned on)(?: for)?|when (?:did i (?:last )?(?:start|restart|turn on|switch on|boot|reboot)|was) (?:{_PC})(?: (?:last )?(?:started|restarted|turned on|on|up))?(?: last)?"),
    ("address", r"(?:what(?:'s| is) )?(?:my |the |this computer's )?(?:local |private |internal )?ip(?: address)?(?: (?:of|on) (?:my|this|the) (?:computer|pc|laptop|mac))?|what ip (?:address )?do i have"),
    ("public address", r"(?:what(?:'s| is) )?(?:my |the )?(?:public|external|outside|internet) ip(?: address)?"),
    ("wifi", r"(?:the |my )?wi-?fi(?: network)?(?:'s)? name|(?:the )?name of (?:my|the|this) (?:wi-?fi|network|wireless network)|(?:what(?:'s| is) )(?:the |my )?(?:name of (?:my|the|this) )?(?:wi-?fi|wireless|network|wlan)(?: network)?(?:'s)?(?: (?:name|called|ssid))?|(?:which|what) (?:wi-?fi|network|wireless network)(?: network)? (?:am i|are we|is this|is my (?:computer|pc|laptop)|is it)(?: (?:on|using|connected to|in))?|am i (?:on|connected to|using) (?:the )?wi-?fi|(?:is|what is) (?:my |the )?wi-?fi (?:connected|on)(?: to)?"),
    ("internet", rf"(?:is|are) (?:the |my |our )?(?:internet|wi-?fi|connection|internet connection|network|web) (?:connection )?(?:working|on|up|down|okay|ok|back|alive|dead|there|back up|slow|connected)(?: (?:again|now|right now|or not))?|is {_PC} (?:online|connected to the internet)|(?:my |the )internet connection|am i (?:online|offline|connected(?: to the internet)?)|(?:do i|do we) have (?:an? )?(?:internet|connection|internet connection)|(?:test |is there )?(?:my |the |any )?(?:internet|connection|internet connection)(?: (?:check|status|test))|"
                 r"is there (?:any )?(?:internet|connection)|test (?:my |the )?(?:internet|connection|internet connection)"),
    ("system", rf"(?:what|which) (?:version of )?(?:windows|mac ?os|linux|ubuntu|operating system|os|system)(?: version)?(?: (?:do i have|is this|am i (?:on|using|running)|is (?:{_PC}) (?:running|on|using)|is (?:it|installed)|does (?:{_PC}) (?:have|run|use)))|(?:what(?:'s| is) )?(?:my |the )(?:windows|mac ?os|os|system|operating system) version|(?:am i on|is this|do i have) windows (?:10|11|ten|eleven)(?: or (?:windows )?(?:10|11|ten|eleven))?|what(?:'s| is) my (?:os|operating system)|(?:windows|mac ?os) version"),
    ("all", rf"how(?:'s| is) (?:{_PC})(?: (?:doing|feeling|today|right now|running))*|(?:{_PC}|system) (?:status|health|check|check ?up)|(?:run a |do a )?(?:health check|check ?up)(?: (?:on|of|for) (?:{_PC}))?|is (?:{_PC}) (?:okay|ok|healthy|fine|doing (?:okay|fine|well))"),
))


def _health(t: str):
    if re.search(r"\bphone\b|\biphone\b", t):
        return None
    for name, pattern in _HEALTH:
        m = pattern.fullmatch(t)
        if m:
            if name == "disk":
                drive = next((g for g in m.groups() if g), "")
                return "health", name, drive
            if name == "wifi" and t in ("what's the network", "what is the network", "what's network", "what's wifi", "what is wifi", "what's wi-fi", "what is wi-fi", "what's wireless", "what is wireless"):
                return None
            return "health", name, "" if name != "busy" or not re.search(r"\bcpu|processor|hot|loud|noisy", t) else "cpu"
    m = re.fullmatch(r"check (?:my |the )?(battery|storage|disk space|internet|internet connection|connection|memory|ram)", t)        # "check" alone is taken away before
    return ("health", {"battery": "battery", "storage": "disk", "disk space": "disk", "memory": "memory", "ram": "memory"}.get(m[1], "internet"), "") if m else None


# ── Folders and the recycle bin ───────────────────────────
_KNOWN = r"(downloads?|documents?|desktop|pictures?|photos?|videos?|movies|music)"
_BIN = r"(?:(?:the|my) )?(?:recycl(?:e|ing) ?bin|trash(?: ?can| bin)?|bin|waste ?(?:basket|bin)|rubbish(?: bin)?|garbage)"


def _folder(t: str):
    m = re.fullmatch(rf"(?:open|show me|show|go to|open up) (?:(?:the|my) )?{_KNOWN} folder|open (?:the )?folder (?:called |named )?{_KNOWN}|open (?:my |the )?(documents|downloads)", t)
    if m:
        name = m[1] or m[2] or m[3]
        return "folder", files._PLACES.get(name, name)
    m = re.fullmatch(rf"(?:how (?:big|large|full) is|how much (?:space|storage|room) (?:does|is)|what(?:'s| is) the size of|size of) (?:(?:the|my) )?(?:folder (?:called |named )?)?(.+?)(?: folder)?(?: (?:take(?: up)?|use|using|taking(?: up)?|need|have|has))?", t)
    if m:
        name = m[1]
        if re.fullmatch(_BIN, name):
            return ("bin", "size")
        if re.fullmatch(_KNOWN, name) and (t.endswith("folder") or "folder" in t or name in ("downloads", "documents", "desktop")):
            return "size", files._PLACES.get(name, name)
        if "folder" in t or files._FILE.fullmatch(name):
            return "size", name
    if re.fullmatch(rf"(?:empty|clear(?: out)?|clean(?: out| up)?) {_BIN}(?: (?:on|of) {_PC})?", t):
        return ("bin", "empty")
    if re.fullmatch(rf"(?:how (?:much|many (?:files|things)) (?:is|are) in|what(?:'s| is) in|is there (?:anything|something) in|is) {_BIN}(?: (?:full|empty))?", t) and re.search("recycl|trash", t):
        return ("bin", "size")
    return None


# ── The whole sentence ────────────────────────────────────
_CITY = re.compile(r"(?:my (?:home ?)?(?:city|town) is|(?:set|change) my (?:city|town|place|location) to|use|(?:i|we) (?:just )?moved to) ([^\W\d_][^\d?!]{1,50}?)(?: (?:for|as) (?:the |my )?(?:weather|city|home city))?", re.I)
_AND_SO = re.compile(r"(?:and |but |so )?(?:what about|how about|and) (.+)")


def parse(message: str):
    """What is asked of the computer: ("volume", "to", 40.0), ("power", "off", None), ("weather", ...) ..., or None when the sentence isn't about it."""
    raw = _clean(message)
    low = raw.lower()
    if not 2 < len(low) <= 160 or '"' in low:
        return None
    t = units.digits(low)
    found = _sound(t) or _screen(t) or _colours(low) or _power(low) or _health(low) or _folder(low)
    if found:
        return found
    asked = clock.parse(low)
    if asked:
        return "clock", *asked
    if re.fullmatch(r"(?:what(?:'s| is|'re| are) )?(?:the )?(?:current )?(?:time and (?:the )?date|date and (?:the )?time)(?: today| now| right now)?", low):
        return "both", [("clock", "now", ""), ("clock", "date")]
    m = _CITY.fullmatch(raw)
    if m and (not low.startswith("use ") or low.endswith("weather")) and not re.match(r"(?:an?|the|my|so|very|really|not|too|another|called|near|far|full|on|in|at|his|her|their|our|that|this|this|where|what) |(?:beautiful|big|small|great|nice|cold|hot|old|new|amazing|awesome|boring|safe|"
                                                                                    r"dangerous|dirty|clean|huge|tiny|ugly|pretty|cool|lovely|crowded|busy|noisy|quiet|rich|poor|famous|bad|good|here|there|burning|sleeping|flooded|growing|dead|ok|okay|fine)\b", m[1], re.I):
        return "city", m[1].strip()
    m = re.fullmatch(r"(?:use|switch to|change to|(?:show|tell|give) (?:me )?(?:the )?(?:temperatures?|weather) in|(?:set|change|switch) (?:the )?(?:temperatures?|weather|degrees|units?) to|i prefer) (?:degrees )?(celsius|centigrade|fahrenheit)(?: (?:for the weather|from now on|instead))?", low)
    if m:
        return "degrees", "F" if m[1] == "fahrenheit" else "C"
    asked = weather.parse(low)
    if asked:
        name = re.search(re.escape(asked[1]) + "(?!.*" + re.escape(asked[1]) + ")", raw, re.I) if asked[1] else None
        return "weather", asked[0], name[0] if name else asked[1], asked[2]
    asked = units.parse(low)
    if asked:
        return "count", *asked
    want = files.parse(raw)
    if want:
        return "find", want
    asked = re.sub(r"^(?:show(?: me)?|give me|get(?: me)?|display|check|look up|find out)(?: if| whether)? ", "", raw, flags=re.I)
    if asked != raw:                            # "show me the battery level", "check the time in Tokyo"
        found = parse(asked)
        return found if found and found[0] in ("health", "clock", "weather") and found[1] != "close biggest" else None
    return _both(raw)


def _both(raw: str):
    """"Set the volume to 30 and lock my computer": two or three of her own orders in one sentence"""
    parts = re.split(r"\s*(?:,|;|\.) (?:and |then )*|\s+and then\s+|\s+and\s+|\s+then\s+", raw)
    if not 1 < len(parts) < 5:
        return None
    found = [parse(p) for p in parts]
    first = next((w for w in ("volume", "brightness") if found[0] and found[0][0] == w), "")
    return ("both", found) if all(f and f[0] in ("volume", "brightness", "dark", "night", "screen off", "power", "health", "clock", "weather", "folder") for f in found) and (first or len(found) < 4) else None


def mine(message: str) -> bool:
    """Is this surely an order for the computer, so that nothing has to be translated or sorted first? For the engine, and for the names of routines."""
    found = parse(message)
    return bool(found) and not (found[0] == "find" and not found[1].sure)


# ── Doing it ──────────────────────────────────────────────
def answer(angel, message: str):
    """What she says to such an order, or None. `angel` is the AngelEngine."""
    state = _state(angel)
    more = _about_files(angel, state, message)
    if more is not None:
        return more
    asked = parse(message)
    if not asked and time.time() - state.weather_at < ASKED:        # "and tomorrow?"
        m = _AND_SO.fullmatch(_clean(message).lower().replace("and what", "what")) or re.fullmatch(r"(?:and )?(in .+|tomorrow.*|tonight|on .+|this weekend)", _clean(message).lower())
        got = m and weather.parse("weather " + m[1])
        asked = ("weather", *got) if got and (got[1] == "" or m[1].startswith(("in ", "for "))) and got[2:] else None
    return _do(angel, state, asked) if asked else None


def _do(angel, state, asked):
    kind, *a = asked
    if kind == "both":
        said = [_do(angel, state, one) for one in a[0]]
        return None if said[0] is None else " ".join(re.sub(r"^\[gesture:\w+\] ?", "", s) if i else s for i, s in enumerate(filter(None, said)))
    try:
        return _DO[kind](angel, state, *a)
    except machine.Cannot as e:
        return f"[gesture:sad] {e}, Daddy."


def _volume(angel, state, how, much=None):
    try:
        now, muted = machine.volume()
        if how == "get":
            return "It's muted right now, Daddy." if muted else f"The volume is at {now}%, Daddy."
        if how == "mute":
            if muted == much:
                return "It's muted already, Daddy." if much else f"The sound is on already, at {now}%."
            machine.set_muted(much)
            return "[gesture:nod] Okay, muted." if much else f"[gesture:nod] The sound is on again, at {now}%."
        want = max(0, min(100, round(much if how == "to" else now + much)))
        if want == now and not (muted and want):
            return f"It's at {now}% already, Daddy." + (" Louder doesn't go!" if now == 100 and much > 0 and how == "by" else "")
        machine.set_volume(want)
        if muted and want:
            machine.set_muted(False)
        now = machine.volume()[0]
    except OSError:                             # the volume keys may still work
        return None if how in ("by", "mute") else "[gesture:sad] I can't reach the volume of this computer, Daddy."
    return ("[gesture:nod] More than 100% isn't possible, so it's at 100% now." if how == "to" and much > 100 else f"[gesture:nod] Okay, the volume is {'all the way down' if not now else f'at {now}%'} now.")


def _brightness(angel, state, how, much=None):
    now = machine.brightness()
    if how == "get":
        return f"Your screen is at {now}% brightness, Daddy."
    want = max(5 if how == "by" or much == 0 else 1, min(100, round(much if how == "to" else now + much)))       # never a black screen
    if want == now:
        return f"The brightness is at {now}% already, Daddy."
    machine.set_brightness(want)
    return f"[gesture:nod] Okay, the brightness is at {machine.brightness()}% now."


def _dark(angel, state, on):
    now = machine.dark()
    if on is None:
        return f"{'Dark' if now else 'Light'} mode is on, Daddy."
    if now == on:
        return f"It's in {'dark' if on else 'light'} mode already, Daddy."
    machine.set_dark(on)
    return "[gesture:excited] Dark mode is on. Ooh, cozy!" if on else "[gesture:nod] Light mode is on. Good morning, screen!"


def _night(angel, state, on):
    if machine.night_light(on):
        return "[gesture:nod] Night light is on. That's kinder to your eyes." if on else "[gesture:nod] Night light is off."
    angel._launch("ms-settings:nightlight" if machine.WINDOWS else "settings:display")
    return f"[gesture:think] Only you can flip that one, Daddy. I opened the page for you, just press {'Turn on now' if on else 'Turn off now'}." if machine.WINDOWS else "[gesture:think] I can't switch that myself, Daddy, but I opened the display settings for you."


def _sure(angel, action: str) -> bool:
    """Her yes-or-no question. "Stop" and Esc are a no."""
    hands = angel.hands()
    getattr(hands, "begin", lambda: None)()     # an earlier "stop" was about something else
    try:
        return angel._confirm(action)
    except Exception as e:
        if type(e).__name__ in ("Stopped", "Moved", "Changed"):
            return False
        if type(e).__name__ == "Playing":       # yes, but in a game: this needs no mouse
            return True
        raise


def _afterwards(angel, act):
    """Do it when she has finished her sentence."""
    def wait():
        time.sleep(1.2)
        angel._speaking_over(12)
        time.sleep(0.3)
        try:
            act()
        except machine.Cannot as e:
            angel._reply_aside(f"[gesture:sad] {e}, Daddy.")
    threading.Thread(target=wait, daemon=True).start()


def _blank(angel, state):
    _afterwards(angel, machine.screen_off)
    return "[gesture:wave] Okay, screen off. Move the mouse when you want it back."


_ACTION = {"off": "shut the computer down", "restart": "restart the computer", "sleep": "put the computer to sleep", "hibernate": "hibernate the computer", "log out": "log you out of the computer", "lock": "lock the computer"}
_BYE = {"off": "[gesture:wave] Okay, shutting down. Bye bye, see you soon!", "restart": "[gesture:wave] Okay, restarting. I'll be right back!", "sleep": "[gesture:wave] Sweet dreams, little computer!",
        "hibernate": "[gesture:wave] Okay, a deep sleep. See you!", "log out": "[gesture:wave] Okay, logging you out. See you!", "lock": "[gesture:salute] Locking it. Nobody gets past me!"}


def _now(angel, what):
    if what == "lock":
        machine.lock()
    elif what in ("sleep", "hibernate"):
        machine.sleep(what == "hibernate")
    else:
        machine.power(what)
        time.sleep(60)                          # still here? A program holds it up, and she never forces it
        angel._reply_aside("[gesture:think] The computer is still on, Daddy. One of your programs probably asks whether to save something.")


ASLEEP = 30             # seconds late: then the computer slept


class Plan:
    """The computer goes off, or to sleep, at a certain time. Angel waits for it herself: Windows would close programs by force."""
    CHECK = 1.0

    def __init__(self, angel, what: str, at: float):
        self.angel, self.what, self.at = angel, what, at
        self.warned, self.over = at - time.time() < WARN + 30, threading.Event()
        threading.Thread(target=self._wait, daemon=True).start()

    def _wait(self):
        while (left := self.at - time.time()) > 0 or not self.warned and left > -ASLEEP:
            if not self.warned and left <= WARN:
                self.warned = True
                if left < WARN - ASLEEP:        # the computer just woke up: two minutes from now
                    self.at = time.time() + WARN
                self._tell(f"Daddy, I'll {_ACTION[self.what]} in two minutes. Save your work, or say \"Angel, stop\" if you still need it.")
            if self.over.wait(max(0.01, min(self.CHECK, left))):
                return
        if self.over.is_set():
            return
        self.over.set()
        _state(self.angel).plan = None
        if left < -ASLEEP:                      # it was asleep at that time: don't surprise anybody now
            return self._tell(f"Daddy, I wanted to {_ACTION[self.what]} at {clock.short(clock.datetime.datetime.fromtimestamp(self.at))}, but it was asleep. So I left it on.")
        self.angel._reply_aside(_BYE[self.what])
        _afterwards(self.angel, lambda: _now(self.angel, self.what))

    def _tell(self, text):
        self.angel._emit("reminder", {"content": text})
        threading.Thread(target=self.angel._speak_surely, args=(text,), daemon=True).start()


def _power_do(angel, state, what, at):
    action = _ACTION[what]
    if at is None:
        if what != "lock":
            careful = "? Please save your work first, because your programs can't ask you about it. Do it" if what in ("off", "restart", "log out") and not machine.asks_programs() else ""
            if not _sure(angel, action + careful):
                return "[gesture:nod] Okay, I leave it on."
        if state.plan:
            state.plan.over.set()
            state.plan = None
        _afterwards(angel, lambda: _now(angel, what))
        return _BYE[what]
    then = f"{'tomorrow ' if at.date() > clock.now().date() else ''}at {clock.short(at)}"
    if what != "lock" and not _sure(angel, f"{action} {then}"):
        return "[gesture:nod] Okay, then I don't."
    left = clock.until(at, clock.now())         # answering took a moment
    if state.plan:
        state.plan.over.set()
    state.plan = Plan(angel, what, time.time() + max(1.0, left))
    angel.can_undo(lambda: _call_off(angel, state) if state.plan else None)
    warn = " I'll warn you two minutes before." if left > WARN + 30 and what != "lock" else ""
    return f"[gesture:salute] Okay, I'll {action} {then}.{warn}"


def _call_off(angel, state):
    if state.plan:
        plan, state.plan = state.plan, None
        plan.over.set()
        return "[gesture:nod] Okay, cancelled. The computer stays on."
    if machine.stop_power():
        return "[gesture:nod] Another program had planned a shutdown. I stopped it."
    return "Nothing is planned, Daddy. The computer stays on."


def _when_off(angel, state):
    if not state.plan:
        return "Nothing is planned, Daddy. The computer stays on."
    left = state.plan.at - time.time()
    return f"I'll {_ACTION[state.plan.what]} in {clock.lasting(left)}, at {clock.short(clock.datetime.datetime.fromtimestamp(state.plan.at + 0.5))}."


def planned(angel) -> str:
    """'shut the computer down at 11 PM': only while she runs"""
    plan = _state(angel).plan
    return f"{_ACTION[plan.what]} at {clock.short(clock.datetime.datetime.fromtimestamp(plan.at + 0.5))}" if plan else ""


def stopped(angel) -> bool:
    """The user said "stop". Shortly before a planned shutdown that is about the shutdown, too."""
    state = _state(angel)
    if not state.plan or not state.plan.warned or state.plan.at - time.time() > WARN + 5:
        return False
    text = _call_off(angel, state)

    def say():
        angel.hush()                            # she may still be saying the warning
        angel._reply_aside(text)
    threading.Thread(target=say, daemon=True).start()
    return True


# ── Health ────────────────────────────────────────────────
def _battery():
    got = machine.battery()
    if not got:
        return "This computer has no battery, Daddy. It runs as long as the cable is in."
    percent, plugged, left = got
    if plugged:
        return f"[gesture:nod] The battery is full, and it's plugged in." if percent >= 99 else f"[gesture:nod] The battery is at {percent}%, and it's plugged in."
    time_left = f", good for about {clock.lasting(left)}" if left and left > 300 else ""
    return f"{'[gesture:shake] ' if percent <= 20 else ''}The battery is at {percent}%{time_left}." + (" Plug me in soon, please!" if percent <= 20 else "")


def _disk(letter=""):
    found = machine.disks()
    if letter:
        found = [d for d in found if d[0].lower().startswith(letter)] or found
    if not found:
        return "[gesture:sad] I can't look at the disks of this computer, Daddy."
    said = [f"{name.rstrip(':')} has {files.amount(free)} free of {files.amount(whole)}" for name, free, whole in found[:4]]
    if machine.WINDOWS:
        said = ["Drive " + s for s in said]
    tight = any(free < whole * 0.08 for _, free, whole in found[:4])
    return f"{'[gesture:shake] ' if tight else '[gesture:nod] '}{', '.join(said)}." + (" That's getting tight! Emptying the recycle bin helps a little." if tight else "")


def _memory():
    used, whole = machine.memory()
    return f"[gesture:nod] {files.amount(used)} of {_ram(whole)} of memory are in use, that's {round(used * 100 / whole)}%."


def _ram(whole: float) -> str:
    """Computers are sold with 16 GB, and report 15.8"""
    gb = whole / 1024 ** 3
    return f"{min((4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128, 192, 256), key=lambda n: abs(n - gb))} GB" if gb > 3.5 else files.amount(whole)


def _busy(angel, about=""):
    found = machine.programs(angel._own_pids)
    used, whole = machine.memory()
    full, work = used / whole, min(100, sum(p["cpu"] for p in found))
    by_work, by_memory = sorted(found, key=lambda p: -p["cpu"]), sorted((p for p in found if "itself" not in p["name"]), key=lambda p: -p["memory"])
    me = lambda p: "me, sorry," if p["name"] == "Angel" else p["name"]         # noqa: E731
    said = []
    if by_work and by_work[0]["cpu"] >= 15:
        said.append(f"The hardest worker is {me(by_work[0])} with {round(by_work[0]['cpu'])}% of the processor.")
    elif about == "cpu" or not full > 0.8:
        said.append(f"The processor is relaxed, only {round(work)}% busy.")
    if by_memory:
        a = by_memory[0]
        second = f", then {me(by_memory[1])} with {files.amount(by_memory[1]['memory'])}" if len(by_memory) > 1 else ""
        said.append(f"{'The memory is nearly full. ' if full > 0.85 else ''}Most memory goes to {me(a)} with {files.amount(a['memory'])}{second}.")
    disks, days = machine.disks(), (time.time() - machine.started()) / 86400
    if disks and disks[0][1] < disks[0][2] * 0.07:
        said.append(f"And only {files.amount(disks[0][1])} are free on the disk, that makes everything slow.")
    elif days > 7:
        said.append(f"It has been on for {round(days)} days. A restart often helps.")
    return "[gesture:think] " + " ".join(said[:3])


def _close_biggest(angel):
    shown = machine.with_windows()
    found = [p for p in machine.programs(angel._own_pids, 0.1, shown) if not p["system"]]
    best = max((p for p in found if shown & set(p["pids"])), key=lambda p: p["memory"], default=None)
    if not best:
        return "[gesture:think] None of your open programs is big, Daddy."
    name, big = best["name"], files.amount(best["memory"])
    if not _sure(angel, f"close {name}? It uses {big} of memory. Close it"):
        return "[gesture:nod] Okay, it stays open."
    pids = shown & set(best["pids"])
    machine.close_window(name, pids)
    until = time.time() + 6
    while time.time() < until:
        time.sleep(0.3)
        if not machine.with_windows() & pids:
            return f"[gesture:nod] {name} is closed. That's up to {big} back."
    return f"[gesture:think] {name} is still open, Daddy. It probably asks whether to save something."


def _wifi():
    on, name = machine.wifi()
    if on:
        return f'You\'re on "{name}", Daddy.' if name else "You're on Wi-Fi, Daddy, but this computer keeps its name to itself. You see it when you click the network icon."
    return "This computer isn't on Wi-Fi, Daddy." + (" It's connected with a cable." if machine.address() else "")


def _internet():
    state, ms = machine.online()
    if state == "yes":
        return f"[gesture:nod] Yes, the internet works! It answered in {ms} milliseconds." + (" That's a bit slow, though." if ms > 900 else "")
    if state == "sign in":
        return "[gesture:think] Nearly: this network wants you to sign in first. Open your browser and its page should come up."
    return "[gesture:sad] No, the internet isn't answering. " + ("You are connected to your network, so the router may need a restart." if machine.address() else "This computer isn't connected to any network. Look at the Wi-Fi or the cable.")


def _public_address():
    try:
        return f"To the outside you are {machine.fetch('https://api.ipify.org?format=json')['ip']}, Daddy. I asked api.ipify.org."
    except (OSError, ValueError, KeyError, TypeError):
        return "[gesture:sad] I can't find that out right now, Daddy. Is the internet on?"


def _all():
    said, got = [], machine.battery()
    disks, (used, whole) = machine.disks(), machine.memory()
    worry = []
    if got:
        said.append(f"the battery is at {got[0]}%" + (" and plugged in" if got[1] else ""))
        if not got[1] and got[0] <= 20:
            worry.append("It needs its charger soon.")
    if disks:
        said.append(f"{files.amount(disks[0][1])} are free on the disk")
        if disks[0][1] < disks[0][2] * 0.08:
            worry.append("The disk is getting full.")
    said.append(f"{round(used * 100 / whole)}% of the memory is in use")
    if used > whole * 0.9:
        worry.append("The memory is nearly full, so close a program or two.")
    days = (time.time() - machine.started()) / 86400
    if days > 10:
        worry.append(f"It has been on for {round(days)} days, a restart would do it good.")
    text = ", ".join(said[:-1]) + (" and " if said[:-1] else "") + said[-1]
    return f"{'[gesture:think] ' if worry else '[gesture:nod] '}{text[0].upper() + text[1:]}. {' '.join(worry[:2]) or 'All good!'}"


def _health_do(angel, state, what, more):
    if what == "busy":
        return _busy(angel, more)
    if what == "close biggest":
        return _close_biggest(angel)
    if what == "disk":
        return _disk(more)
    if what == "uptime":
        began = clock.datetime.datetime.fromtimestamp(machine.started())
        day = {0: "today", 1: "yesterday"}.get((clock.now().date() - began.date()).days, f"on {clock.written(began)}")
        return f"It has been on for {clock.lasting(time.time() - machine.started())}, Daddy, since {day} at {clock.short(began)}."
    if what == "address":
        here = machine.address()
        return f"In your home network this computer is {here}, Daddy." if here else "This computer isn't connected to a network, Daddy."
    if what == "system":
        return f"This is {machine.system_name()}, Daddy."
    return {"battery": _battery, "memory": _memory, "wifi": _wifi, "internet": _internet, "public address": _public_address, "all": _all}[what]()


# ── Time, units, weather ──────────────────────────────────
_OFFLINE = "[gesture:sad] I can't reach the weather right now, Daddy. Is the internet on?"


def _clock(angel, state, kind, *a):
    if kind == "sun":
        return _weather(angel, state, "sun " + a[0], a[2], a[1])
    if kind == "now" and a[0] or kind == "apart":
        found = [_zone(name) for name in a if name]
        if not all(found):
            return f"[gesture:think] I don't know a place called {next(n for n, f in zip([x for x in a if x], found) if not f).title()}, Daddy. Say the name of a big city near it?"
        return clock.time_in(found[0]) if kind == "now" else clock.apart(found[0][0], found[1][0] if len(found) > 1 else None)
    return clock.answer((kind, *a))


def _zone(name: str) -> list:
    """[(title, seconds from Greenwich)]: known here, or else from the weather service"""
    found = clock.places(name)
    if found:
        return found
    try:
        how, place = weather.find(name, machine.country())
        if how == "ask" and place:
            place = place[0] if weather._plain(place[0]["name"]) == weather._plain(name) else None
        if not place:
            return []
        off = clock.offset(place.get("timezone") or "?")
        return [(weather.label(place), weather.forecast(place)["utc_offset_seconds"] if off is None else off)]
    except (OSError, ValueError, KeyError):
        return []


def _count(angel, state, *asked):
    return units.answer(asked) or None


def _degrees() -> bool:
    return {"C": False, "F": True}.get(settings.value("DEGREES")) if settings.value("DEGREES") in ("C", "F") else machine.fahrenheit()


def _set_degrees(angel, state, which):
    settings.change(angel, "DEGREES", which)
    return f"[gesture:nod] Okay, the weather comes in {'Fahrenheit' if which == 'F' else 'Celsius'} from now on."


def _choose(places: list) -> str:
    a = [weather.label(p, True).replace(", ", " in ", 1) for p in places]
    if len(set(a)) < len(a):
        a = [weather.full(p) for p in places]
    return f"[gesture:think] Did you mean {' or '.join(a)}, Daddy?"


def _weather(angel, state, kind, place, when, named=None):
    """named: a place that is found already"""
    home = settings.value("PLACE")
    try:
        if not named:
            if not place and not home:
                state.asked = ("city", (kind, when), time.time())
                return "[gesture:think] Which city are you in, Daddy? I'll remember it. Only its name goes to the weather service."
            how, found = weather.find(place or home, machine.country())
            if how == "none":
                if place and kind != "weather" and not kind.startswith("sun "):
                    return None                 # "is it cold in the office"
                state.asked = ("place" if place else "city", (kind, when), time.time())
                return f"[gesture:think] I can't find a city called {(place or home).title()}, Daddy. Which one do you mean?"
            if how == "ask":
                state.asked = ("which place", (kind, when, found, not place), time.time())
                return _choose(found)
            named = found
        data = weather.forecast(named)
        state.weather_at = time.time()
        if kind.startswith("sun "):
            return weather.sun(kind[4:], when, named, data)
        return weather.say(kind, when, named, data, _degrees(), not place or named.get("country_code") == machine.country())
    except OSError:
        return _OFFLINE
    except (ValueError, KeyError, TypeError, IndexError, StopIteration) as e:
        print(f"[Angel] Weather: {type(e).__name__}: {str(e)[:80]}")
        return "[gesture:sad] The weather service gave me a strange answer, Daddy. Ask me again in a minute?"


def _city(angel, state, name, then=None):
    """The user said where they live: look it up, keep it, and answer what was asked before."""
    try:
        how, found = weather.find(name, machine.country())
    except (OSError, ValueError):
        if then:
            state.asked = None
        return _OFFLINE
    if how == "none":
        state.asked = ("city", then, time.time())
        return f"[gesture:think] I can't find a city called {name}, Daddy. Can you say it again, or a bigger city near you?"
    if how == "ask":
        state.asked = ("which place", (*(then or ("", "now")), found, True), time.time())
        return _choose(found)
    return _keep_city(angel, state, found, then)


def _keep_city(angel, state, place, then):
    state.asked = None
    settings.change(angel, "PLACE", weather.full(place))
    if not then or not then[0]:
        return f"[gesture:nod] Got it, {weather.label(place)}! I'll remember that for the weather."
    return f"[gesture:nod] Got it, {weather.label(place)}! " + re.sub(r"^\[gesture:\w+\] ?", "", _weather(angel, state, then[0], "", then[1], place) or "")


def weather_line(engine) -> str:
    """One sentence about the weather of today for the look at the day, or "" (no city yet, no internet). Never asks anything."""
    home = settings.value("PLACE")
    if not home:
        return ""
    try:
        how, place = weather.find(home, machine.country())
        return weather.line(place, weather.forecast(place), _degrees()) if how == "one" else ""
    except Exception as e:                      # the day has more to tell than the weather
        print(f"[Angel] Weather for the day: {type(e).__name__}")
        return ""


# ── Files ─────────────────────────────────────────────────
def _home_of(angel):
    """The module of the engine, which is called __main__ in the real program"""
    return sys.modules[type(angel).__module__]


def _is_app(angel, want) -> bool:
    """"Open my minecraft" is about a program, and so is "open the file manager"."""
    here, name = _home_of(angel), " ".join(want.words).lower()
    return any(n in here.APP_MAP or here.find_installed(n, again=False) for n in (name, "file " + name))


def _named(want) -> str:
    return f" with \"{want.named()}\" in the name" if want.named() and not want.exact else f" called {want.exact}" if want.exact else ""


def _put_away(angel, state):
    if state.board:
        state.board = False
        angel._board("Done")


def _find(angel, state, want):
    if want.open and want.one == "file" and want.words and _is_app(angel, want):
        return None
    hits, cut = files.search(want)
    closed = [p for p in files.walk.closed if p in machine.folders().values()]
    if not hits:
        if not want.sure and not closed:
            return None                         # "find my inner peace"
        if closed:
            return f"[gesture:sad] I may not look into your {' and '.join(files.os.path.basename(p) for p in closed[:3])} folder yet, Daddy." + (
                " Allow it in System Settings, Privacy & Security, Files and Folders." if machine.MAC else "")
        when = " from that time" if want.since is not None else ""
        end = " I ran out of time before I saw everything, so tell me the folder if you know it." if cut else " If you meant something on the internet, say \"search the web for it\"." if want.public else " Maybe it has another name?"
        what = f"a {want.one}" if want.one[0].lower() not in "aeiou" else f"an {want.one}"
        return f"[gesture:sad] I couldn't find {'a file' if want.exact else what}{_named(want)}{when} in your folders, Daddy.{end}"
    state.hits, state.found_at = hits[:files.MOST], time.time()
    best = hits[0]
    if files.clear_choice(want, hits):
        state.hits = [best]
        if want.open:
            return _open(angel, state, best)
        state.asked = ("open?", None, time.time())
        return f'[gesture:nod] Found it! "{best.name}" is in {files.place(best.path)}, {files.age(best.changed)}. Should I open it?'
    state.asked = ("which file", want.open, time.time())
    shown = state.hits
    state.board = True
    angel._board("Which one?", kind="found", title=f"{len(hits)} {want.many}{_named(want)}", items=[{"name": h.name, "place": f"{files.place(h.path)}, {files.age(h.changed)}"} for h in shown])
    many = f"I found {len(hits)} {want.many}{_named(want)}" + (f". These {len(shown)} fit best" if len(hits) > len(shown) else "")
    names = "" if angel._mate else " " + ", ".join(f'{i}: "{h.name}" in {files.place(h.path)}' for i, h in enumerate(shown, 1)) + "."
    return f"[gesture:think] {many}.{names} Which one should I open?" + (" I didn't get through all your folders in time, so there may be more." if cut else "")


def _open(angel, state, hit):
    state.asked, state.hits, state.found_at = None, [hit], time.time()
    _put_away(angel, state)
    if not files.os.path.exists(hit.path):
        return f"[gesture:sad] {hit.name} isn't there any more, Daddy."
    if hit.risky and not _sure(angel, f"open {hit.name}? It's a program from {files.place(hit.path)}. Start it"):
        return "[gesture:nod] Okay, I don't touch it."
    try:
        angel._launch(hit.path)
    except OSError:
        return f"[gesture:sad] This computer has no program that opens {hit.name}, Daddy."
    return f"[gesture:nod] Opening {hit.name}, Daddy~"


def _show(angel, state, hit):
    state.asked = None
    _put_away(angel, state)
    if not files.os.path.exists(hit.path):
        return f"[gesture:sad] {hit.name} isn't there any more, Daddy."
    try:
        machine.show_in_folder(hit.path)
    except OSError:
        return "[gesture:sad] I couldn't open that folder, Daddy."
    return f"[gesture:nod] Here it is, in {files.place(hit.path)}."


_ORDER = {w: i for i, w in enumerate("first second third fourth fifth sixth".split())}
_ORDER.update({w: i for i, w in enumerate("one two three four five six".split())})
_ORDER.update({str(i + 1): i for i in range(6)})
_ORDER.update({w: i for i, w in enumerate("1st 2nd 3rd 4th 5th 6th".split())})
_PICK = re.compile(r"(?:(?:yes|yeah|okay|ok|please|just|um+|i (?:want|mean|meant|think)|it's|it is|open(?: up)?|show(?: me)?|choose|pick|take|select|try) ?,? ?)*(?:the |that |number |no\.? |file |option |#|nummer )*(first|second|third|fourth|fifth|sixth|last|top|bottom|1st|2nd|3rd|4th|5th|6th|one|two|three|four|five|six|[1-6])"
                   r"(?: (?:one|file|option|pdf|photo|picture|document|folder|video|result))?(?: (in (?:the|its) folder))?(?: ?,? please)?", re.I)
_IN_ITS_FOLDER = re.compile(r"(?:show|open|find)(?: me)? (?:it|that|this|the file|them|that file|that one) (?:in|inside) (?:the|its|a|my) (?:folder|file explorer|explorer|finder|files)|(?:open|show)(?: me)? (?:the|its|that) (?:containing )?folder(?: (?:it's|it is|that it's) in| of (?:it|that file))?|(?:show|tell)(?: me)? where (?:it|that|the file) is(?: saved)?|where is (?:it|that)(?: saved)?|where's (?:it|that) saved|which folder is it in|show it in (?:explorer|finder)", re.I)
_OPEN_IT = re.compile(r"(?:(?:yes|yeah|okay|ok|please|and|then|now|go ahead),? )*(?:open|show(?: me)?|launch) (?:it|that|this|that one|this one|the file|that file)(?: (?:up|please|now|again|for me))*", re.I)


def _pick(text: str, hits: list):
    """(the chosen hit or None, only show it in its folder?)"""
    m = _PICK.fullmatch(text)
    if m:
        i = {"last": len(hits) - 1, "bottom": len(hits) - 1, "top": 0}.get(m[1].lower(), _ORDER.get(m[1].lower(), 99))
        return (hits[i] if i < len(hits) else None), bool(m[2])
    m = re.fullmatch(r"(?:open |show me |i mean |it's )*(?:the )?(newest|latest|most recent|oldest)(?: one| file)?", text, re.I)
    if m:
        return (min if m[1].lower() == "oldest" else max)(hits, key=lambda h: h.changed), False
    m = re.fullmatch(r"(?:open |show me |i mean |it's |i want )*(?:the )?(?:one )?(?:(?:in|from|on) (?:the |my )?)?(.+?)(?: (?:one|folder|file))?", text, re.I)
    words = files.plain(m[1]).split() if m else []
    fits = [h for h in hits if words and all(any(p.startswith(w) for p in files.plain(h.name + " " + files.place(h.path)).split()) for w in words)] if len(words) < 6 else []
    return (fits[0] if len(fits) == 1 and (len(words) > 1 or len(words[0]) > 2) else None), False


def _about_files(angel, state, message):
    """An answer about the files she found: "the second one", "open it", "show it in the folder". None when it is something else."""
    text, now = _clean(message), time.time()
    text = hindi.number(text) or text
    if not state.hits or now - state.found_at > RECENT:
        return None
    waiting = state.asked if state.asked and now - state.asked[2] < ASKED and state.asked[0] in ("which file", "open?") else None
    made = getattr(angel, "_last_app", None)
    if made and made[1] > state.found_at and not waiting:
        return None                             # "open it" is about the app she made since
    if waiting and waiting[0] == "which file" or re.match(r"(?:open|show me) (?:the )?(?:\w+) one\b", text, re.I) and len(state.hits) > 1:
        if waiting and (_no(text) or re.fullmatch(r"(?:none|neither|no one|not one)(?: of (?:them|these|those))?", text, re.I)):
            state.asked = None
            _put_away(angel, state)
            return "[gesture:nod] Okay! Tell me more about it, and I look again."
        hit, folder = _pick(text, state.hits) if not parse(text) else (None, False)
        if hit:
            return _show(angel, state, hit) if folder else _open(angel, state, hit)
        if _PICK.fullmatch(text) and waiting:
            return f"[gesture:think] There are only {len(state.hits)}, Daddy. Which one?"
    if waiting and waiting[0] == "open?":
        if _yes(text):
            return _open(angel, state, state.hits[0])
        if _no(text):
            state.asked = None
            return "[gesture:nod] Okay!"
    if len(state.hits) == 1:
        if _IN_ITS_FOLDER.fullmatch(text):
            return _show(angel, state, state.hits[0])
        if _OPEN_IT.fullmatch(text):
            return _open(angel, state, state.hits[0])
    return None


def _open_folder(angel, state, name):
    path = machine.folders().get(name)
    if not path:
        return None
    angel._launch(path)
    return f"[gesture:nod] Opening your {name if name == 'desktop' else name.title()} folder, Daddy~"


def _size(angel, state, name):
    path = machine.folders().get(name)
    if not path:
        want = files.Want(exact=name, ends=frozenset([files.os.path.splitext(name)[1]])) if files._FILE.fullmatch(name) else files.Want(words=name.split(), one="folder", many="folders")
        hits, _ = files.search(want)
        if not hits:
            return f"[gesture:sad] I couldn't find {name}, Daddy."
        path = hits[0].path
        if not files.os.path.isdir(path):
            return f"[gesture:nod] {hits[0].name} is {files.amount(files.os.path.getsize(path))}, Daddy."
    total, count, cut = files.size(path)
    title = files.os.path.basename(path)
    if not count:
        return f"Your {title} folder is empty, Daddy."
    return f"[gesture:nod] Your {title} folder has {'more than ' if cut else ''}{files.amount(total)} in {'over ' if cut else ''}{count:,} file{'' if count == 1 else 's'}."


def _bin(angel, state, what):
    name = "recycle bin" if machine.WINDOWS else "trash"
    count, big = machine.bin_size()
    if not count:
        return f"The {name} is empty already, Daddy." if what == "empty" else f"The {name} is empty, Daddy."
    things = f"{count:,} thing{'' if count == 1 else 's'}" + (f", {files.amount(big)}" if big else "")
    if what == "size":
        return f"There {'is' if count == 1 else 'are'} {things} in the {name}, Daddy."
    if not _sure(angel, f"empty the {name}? {'It holds'} {things}, and that can't be undone. Empty it"):
        return "[gesture:nod] Okay, I keep it all."
    machine.empty_bin()
    return f"[gesture:excited] The {name} is empty! That's {files.amount(big)} back." if big else f"[gesture:excited] The {name} is empty!"


_DO = {"volume": _volume, "brightness": _brightness, "dark": _dark, "night": _night, "screen off": _blank, "power": _power_do, "call off": _call_off, "when off": _when_off, "health": _health_do,
       "folder": _open_folder, "size": _size, "bin": _bin, "clock": _clock, "city": _city, "degrees": _set_degrees, "weather": _weather, "count": _count, "find": _find}


# ── What she asked before ─────────────────────────────────
def _yes(text: str) -> bool:
    text = text.strip(" .!")
    return bool(re.fullmatch(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|please|do it|do|go ahead|of course|right|correct|exactly|that one|that's it|open it)[ ,.!]*)+", text, re.I)) or languages.is_one(text, languages.YES)


def _no(text: str) -> bool:
    text = text.strip(" .!")
    return bool(re.fullmatch(r"(?:(?:no|nope|nah|not now|never ?mind|forget it|leave it|cancel|stop|don't|no thanks|thanks|thank you|skip it)[ ,.!]*)+", text, re.I)) or languages.is_one(text, languages.NO | languages.STOP)


_LIVE = re.compile(r"(?:(?:i'm|i am|we're|we are|i live|we live|i stay|it's|it is|my city is|the city is|its|in|near|at|from|for|living|the city of|i think|that's)\s+)+", re.I)


def follow_up(angel, message: str):
    """The answer to something she asked, in any language: a city, "the second one", yes or no. Before anything is translated. None when it is something else."""
    state, text = _state(angel), _clean(message)
    if state.plan and state.plan.warned and re.fullmatch(r"(?:(?:no|nope|stop|cancel|don't|do not|wait|not now|not yet|never ?mind)[ ,.!]*)+", text, re.I):
        return _call_off(angel, state)
    if not state.asked or time.time() - state.asked[2] > ASKED or not text:
        return None
    what, more, _ = state.asked
    if what in ("which file", "open?"):
        return _about_files(angel, state, message)
    if _no(text):
        state.asked = None
        return "[gesture:nod] Okay, another time."
    if message.strip().endswith(("?", "؟", "？")) and len(text.split()) > 2 or _something_else(angel, text):
        return None
    if what in ("city", "place") and re.match(r"(?:angel[, ]+)?(?:(?:can|could|will) you )?(?:please )?(?:tell|give|show|sing|say|read|play|let)\b", message.strip(), re.I):
        return None                             # "tell me a joke"
    if what == "which place":
        kind, when, places, home = more
        chosen = _place_of(text, places)
        if chosen:
            state.asked = None
            return _keep_city(angel, state, chosen, (kind, when)) if home else _weather(angel, state, kind, chosen["name"], when, chosen)
        more, what = (kind, when), "city" if home else "place"
    name = _LIVE.sub("", text, count=1) if _LIVE.match(text) else text
    name = hindi.place(name) or name
    if len(name.split()) > (2 if angel._client else 4) or len(name) > 50 or re.search(r"\d", name):       # a whole sentence is nobody's business but hers
        name = _city_in(angel, text)
        if not name:
            return None
    if what == "place":
        state.asked = None
        return _weather(angel, state, more[0], name, more[1])
    if languages.foreign(name):         # "لاہور": the weather service knows it, or the AI writes it in English
        try:
            if weather.find(name)[0] == "none":
                name = _city_in(angel, text) or name
        except (OSError, ValueError):
            pass
    if len(name.split()) == 2 and angel._client:        # "new dehli", or no city at all
        try:
            if weather.find(name, machine.country())[0] == "none":
                name = _city_in(angel, text)
                if not name:
                    return None
        except (OSError, ValueError):
            pass
    return _city(angel, state, name, more)


_CHAT = re.compile(r"(?:(?:hi|hello|hey|hiya|bye|thanks?|thank you|thx|ok|okay|sorry|please|wow|haha|lol|cool|great|nice|good|good (?:morning|night|evening|afternoon)|i love you|angel|what|why|how|who|help)[ ,.!?]*)+", re.I)


def _something_else(angel, text: str) -> bool:
    """Not an answer but a new order, or only talk: "open youtube", "check for updates", "thank you" """
    here = _home_of(angel)
    import skills
    import writing
    return bool(_CHAT.fullmatch(text) or angel._knows(text) or skills.knows(text) or writing.meant(text) or settings.meant(text) or here.MAKE_RE.match(text) or parse(text) or here.parse_pc_command(text) or here.steps_in(text) or angel._reminders.plan(text) or soul_sum(text))


def soul_sum(text: str) -> str:
    import soul
    return soul.sum_up(text)


def _place_of(text: str, places: list):
    if _yes(text):
        return places[0] if len(places) == 1 else None
    m = _PICK.fullmatch(text)
    if m:
        i = {"last": len(places) - 1}.get(m[1].lower(), _ORDER.get(m[1].lower(), 99))
        return places[i] if i < len(places) else None
    words = [w for w in weather._plain(text).split() if w not in ("the", "one", "in", "of", "i", "mean", "meant", "it", "is", "s")]
    fits = [p for p in places if words and all(w in weather._plain(weather.full(p) + " " + weather.label(p)).split() for w in words)]
    return fits[0] if len(fits) == 1 else None


def _city_in(angel, text: str) -> str:
    """The city in a longer sentence, or in other letters, with the help of the AI"""
    if not angel._client:
        return ""
    try:
        name = angel._ask("The user was asked which city they live in. Write only the name of that city in English, nothing else. Write NONE when the message names no city.", text[:200], 12, quick=True).strip(" .\"'\n*")
    except Exception as e:
        print(f"[Angel] Which city: {type(e).__name__}")
        return ""
    return "" if not name or "none" in name.lower() or len(name) > 40 or "\n" in name else name
