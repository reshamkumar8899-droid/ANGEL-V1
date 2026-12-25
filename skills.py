"""Facts she remembers, lists, notes, routines, timers, the look at the day and the little helpers. The parts are in files of their own; angel.py only knows this one."""

import sqlite3

import keeping

for_prompt = keeping.for_prompt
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
    """Before anything is translated: the answer to a question she asked. None when it is something else."""
    return keeping.follow_up(angel, message)


@_safely
def first(angel, message: str):
    """Clear orders whose words can be anything, so they come before the reminders and the sums."""
    return keeping.first(angel, message)


@_safely
def answer(angel, message: str):
    """What only counts because of what is on a list, after all other parts had a look."""
    return keeping.loose(angel, message)


def knows(message: str) -> bool:
    """Is this surely an order for this part, in English? Then it needs no translation, and it waits for its turn while she works."""
    return keeping.knows(message)
