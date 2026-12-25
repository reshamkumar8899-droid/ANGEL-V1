"""Facts she remembers, lists, notes, routines, timers, the look at the day and the little helpers. The parts are in files of their own; angel.py only knows this one."""

import keeping

for_prompt = keeping.for_prompt
MESSAGES = {"tick_item": keeping.ticked}        # what her window sends for this part


def before(angel, message: str):
    """Before anything is translated: the answer to a question she asked. None when it is something else."""
    return keeping.follow_up(angel, message)


def first(angel, message: str):
    """Clear orders whose words can be anything, so they come before the reminders and the sums."""
    return keeping.first(angel, message)


def answer(angel, message: str):
    """What only counts because of what is on a list, after all other parts had a look."""
    return keeping.loose(angel, message)


def knows(message: str) -> bool:
    """Is this surely an order for this part, in English? Then it needs no translation, and it waits for its turn while she works."""
    return keeping.knows(message)
