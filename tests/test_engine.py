"""How she understands orders and how her parts fit together: the real engine, with a pretend brain and pretend hands."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
import settings  # noqa: E402


@pytest.fixture
def her(tmp_path, monkeypatch):
    """her(sentence, ...) is what she answers to the last one. her.did is what she did, her.talk what only went to the chat."""
    engine = angel.AngelEngine(str(tmp_path / "memory.db"), autostart=False)
    said, did, talk = [], [], []
    monkeypatch.setattr(engine, "_emit", lambda kind, data: said.append(data["content"]) if kind == "message" and data["role"] == "assistant" else None)
    monkeypatch.setattr(engine, "_speak", lambda *a, **k: None)
    monkeypatch.setattr(engine, "_client", object())
    monkeypatch.setattr(engine, "_ask", lambda *a, **k: "NONE")
    monkeypatch.setattr(engine, "_think", lambda system, messages, *a, **k: talk.append(messages[-1]["content"]) or "Mhm.")
    monkeypatch.setattr(engine, "_openai_mode", True, raising=False)
    monkeypatch.setattr(engine, "_needs_search", lambda text: False)
    monkeypatch.setattr(engine, "_sort", lambda text: "TALK")
    monkeypatch.setattr(engine, "_confirm", lambda text, *a, **k: did.append(("asked", text)) or False)
    monkeypatch.setattr(engine, "_use_hands", lambda text, steps=None, **k: did.append(("hands", steps)))
    monkeypatch.setattr(engine, "_open_app", lambda verb, name, *a, **k: did.append(("open", name)) or f"Opening {name}.")

    def say(*sentences):
        for sentence in sentences:
            said.clear()
            engine._process(sentence)
        return " ".join(said)
    say.engine, say.did, say.talk = engine, did, talk
    say.reminders = lambda: [t.label for t in engine._reminders.pending()]
    say.list = lambda name="shopping": [r[2] for r in engine._memory.kept("item", name)]
    yield say
    engine._reminders.cancel_all()


def test_the_settings_of_the_user_stay_as_they_are_while_the_tests_run():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.dirname(os.path.abspath(settings.ENV_PATH)) != here
    assert os.path.dirname(os.path.abspath(angel.LINES_FILE)) != here


@pytest.mark.parametrize("sentence, opened, timer", [
    ("open youtube and set a timer for 10 minutes", ["youtube"], [angel.NO_LABEL]),
    ("set a timer for 10 minutes and open youtube", ["youtube"], [angel.NO_LABEL]),
    ("open youtube and then set a pasta timer for 10 minutes", ["youtube"], ["pasta timer"]),
    ("open Notepad and remind me in 10 minutes to call Sam and close the window", ["notepad"], ["call Sam and close the window"]),
    ("remind me in 10 minutes to call Sam and open the window", [], ["call Sam and open the window"]),
    ("remind me in 10 minutes to lock the door and turn off the computer", [], ["lock the door and turn off the computer"]),
    ("set a timer for 10 minutes and 30 seconds", [], [angel.NO_LABEL]),
])
def test_two_orders_in_one_sentence_are_two_orders(her, sentence, opened, timer):
    her(sentence)
    assert [name for do, name in her.did if do == "open"] == opened and her.reminders() == timer and not her.talk


def test_a_list_and_a_reminder_in_one_sentence(her):
    her("add milk to my shopping list and remind me in 2 hours to go shopping")
    assert her.list() == ["milk"] and her.reminders() == ["go shopping"]


@pytest.mark.parametrize("sentence", ["take a note: open the window and set a timer for 5 minutes", "remember that I close the window and lock the door",
                                      "when I say movie time, open Netflix and turn on dark mode", "type open youtube and mute"])
def test_an_and_in_a_text_begins_no_second_order(her, sentence):
    her(sentence)
    assert not [d for d in her.did if d[0] in ("open", "asked")] and not her.reminders()


def test_two_timers_in_one_sentence(her):
    her("set a timer for 5 minutes and another one for 10 minutes")
    assert her.reminders() == [angel.NO_LABEL] * 2
    her("set a timer for 5 minutes and a timer for 10 minutes")
    assert her.reminders() == [angel.NO_LABEL] * 4


@pytest.mark.parametrize("sentence", ["add 5 minutes to the timer and pause it", "open youtube, spotify and notepad", "take a screenshot and send it to Sam", "open the door and close the window"])
def test_what_belongs_together_is_not_torn_apart(her, sentence):
    assert her.engine._one_by_one(sentence) == []


def test_a_reminder_that_names_a_list_is_a_reminder(her):
    her("remind me tomorrow at 5 pm to add milk to my shopping list")
    assert her.reminders() == ["add milk to my shopping list"] and her.list() == []
    her("remind me to add eggs to my shopping list")
    assert her.list() == []
