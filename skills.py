"""Facts she remembers, lists, notes, routines, timers, the look at the day and the little helpers. The parts are in files of their own; angel.py only knows this one."""

import re
import sqlite3
import time

import clocks
import day
import keeping
import little
import routines

for_prompt = keeping.for_prompt
chosen = keeping.chosen
called_off = keeping.called_off
MESSAGES = {"tick_item": keeping.ticked}        # what her window sends for this part


def _safely(do):
    """With a broken memory file she says so, and still does everything else."""
    def part(angel, message: str):
        try:
            return do(angel, message)
        except sqlite3.Error as e:
            print(f"[Angel] Her memory: {type(e).__name__}: {str(e)[:120]}")
            return "[gesture:sad] I can't get to my memory file right now, Daddy, so I kept nothing. Restart me, and if that doesn't help, look if your disk is full." if knows(message) else None
    part.__doc__ = do.__doc__
    return part


@_safely
def before(angel, message: str):
    """Before anything is translated: the answer to a question she asked, or the name of a routine. None when it is something else."""
    said = keeping.follow_up(angel, message)
    said = clocks.answered(angel, message) if said is None else said
    return routines.started(angel, message) if said is None else said


@_safely
def first(angel, message: str):
    """Clear orders whose words can be anything, so they come before the reminders and the sums."""
    for part in (clocks, routines, day, little, keeping):
        said = part.first(angel, message)
        if said is not None:
            return said
    return None


@_safely
def answer(angel, message: str):
    """What only counts because of what is on a list, after all other parts had a look."""
    if not keeping.tidy(message):
        return None                             # only "?!" or "."
    said = little.days_until(message)
    return keeping.loose(angel, message) if said is None else said


def knows(message: str) -> bool:
    """Is this surely an order for this part, in English? Then it needs no translation, and it waits for its turn while she works."""
    return known_order(message) or routines.knows(message)


def known_order(message: str) -> bool:
    """The same without the routines: such an order can't be the name of one."""
    return any(part.knows(message) for part in (keeping, clocks, day, little))


busy = routines.running
steps = routines.steps
is_step = routines._STEP.match
aloud = routines.aloud
quiet = clocks.quiet
show_clocks = clocks.tell
clocks_now = clocks.running
spell = clocks.spell


def reminded(angel, label: str) -> bool:
    """A reminder is due. True when it was a planned routine, so there is nothing to say."""
    m = routines.LABEL.fullmatch(label)
    if m:
        routines.due(angel, m[1])
    else:
        clocks.state(angel).rang = re.sub(r"^\(missed while Angel was off\) ", "", label), time.time()
    return bool(m)
