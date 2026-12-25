"""The look at the day: "what's my day like?", "good morning briefing"."""

import datetime
import random
import re

import keeping
import routines
from keeping import and_, capital, home, many

_NICE = {"morning": ("Let's make it a good one!", "You've got this!", "One thing after another, and smile in between!"),
         "afternoon": ("Half of the day is still yours!", "Keep going, you're doing great!", "Don't forget to drink something!"),
         "evening": ("Then it's time to relax!", "Be nice to yourself tonight!", "Almost done for today!"),
         "night": ("But first: sleep well!", "That can wait until you've slept!")}
_DAY = r"(?P<day>today|tomorrow)"
ORDERS = [re.compile(p, re.I) for p in (
    rf"(?:what(?:'s| is| does| will)|how(?:'s| is| does| will)) (?:my|the) (?:day|schedule|agenda|plan)(?: (?:look|be|going to look))?(?: like)?(?: (?:for )?{_DAY})?",
    r"(?:(?:give|tell|read|show)(?: me)? )?(?:(?:my|the|a) )?(?:(?:good )?morning |daily |day'?s? )?briefing(?: (?:please|for today))?", r"(?:run |start |do )?(?:my |the )?(?:good morning|morning) briefing", r"brief me(?: on (?:my|the) day)?",
    rf"what (?:do i have|have i got|is there)(?: (?:planned|on|coming up|to do|going on))?(?: for)? {_DAY}", rf"what(?:'s| is) (?:planned|coming up|on my (?:plate|agenda|schedule))(?: for)?(?: {_DAY})?", rf"what (?:do i have to|should i|must i) do {_DAY}",
    rf"(?:tell me about|summari[sz]e|go through|plan|show me) my day(?: (?:for )?{_DAY})?", rf"(?:my|the) (?:day|plan|schedule|agenda)(?: for)? {_DAY}", rf"do i have (?:anything|something)(?: (?:planned|to do|on))? {_DAY}")]


def _short(text: str, most=45) -> str:
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + "..."


def tell(angel, tomorrow=False) -> str:
    """Greeting, weather, today's reminders, open things to do and a friendly word. Short: it is spoken in less than 20 seconds."""
    now = datetime.datetime.now()
    day = now.date() + datetime.timedelta(days=int(tomorrow))
    part = home(angel).soul.part_of_day()
    due = [t for t in angel._reminders.pending() if datetime.date.fromtimestamp(t.fire_at + 0.5) == day and not routines.LABEL.fullmatch(t.label) and not t.repeat.startswith("every ") and t.label != "time's up" and not t.label.endswith(" timer")]
    to_do = [r for r in keeping.lists(angel).get("to-do", []) if not r[3]]
    said = ["[gesture:wave] " + ("Tomorrow, let me see." if tomorrow else {"morning": "Good morning, Daddy!", "afternoon": "Hi, Daddy! Your day:", "evening": "Good evening, Daddy!"}.get(part, "It's late, Daddy!"))]
    weather = getattr(home(angel).controls, "weather_line", None)
    if weather and not tomorrow:
        try:
            said.append(_short(home(angel).soul.plain(weather(angel) or ""), 160))
        except Exception as e:                  # the day has more to tell than the weather
            print(f"[Angel] Weather for the day: {type(e).__name__}")
    clock = lambda t: angel._reminders.when(t.fire_at).split("at ")[-1]  # noqa: E731
    if due:
        said.append(f"{capital(many(len(due), 'reminder'))}: " + and_([f"{_short(t.label)} at {clock(t)}" for t in due[:3]] + ([f"{len(due) - 3} more"] if len(due) > 3 else [])) + ".")
    if to_do:
        said.append(f"On your to-do list: {and_([_short(r[2]) for r in to_do[:3]] + ([f'{len(to_do) - 3} more'] if len(to_do) > 3 else []))}.")
    if not due and not to_do:
        said.append(f"Nothing is planned, {'tomorrow' if tomorrow else 'the day'} is all yours!")
    else:
        keeping.show(angel, "Tomorrow" if tomorrow else "Today", [{"text": t.label, "small": clock(t)} for t in due] + [{"id": r[0], "text": r[2], "done": False} for r in to_do])
        said.append(random.choice(_NICE["morning" if tomorrow else part]))
    return " ".join(filter(None, said))


def first(angel, message: str):
    text = keeping.tidy(message)
    m = next(filter(None, (p.fullmatch(text) for p in ORDERS)), None)
    return tell(angel, (m.groupdict().get("day") or "").lower() == "tomorrow") if m else None


def knows(message: str) -> bool:
    text = keeping.tidy(message)
    return any(p.fullmatch(text) for p in ORDERS)
