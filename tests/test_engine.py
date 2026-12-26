"""How she understands orders and how her parts fit together: the real engine, with a pretend brain and pretend hands."""
import datetime
import os
import subprocess
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
import controls  # noqa: E402
import routines  # noqa: E402
import settings  # noqa: E402


@pytest.fixture
def her(tmp_path, monkeypatch):
    """her(sentence, ...) is what she answers to the last one. her.did is what she did, her.talk what only went to the chat."""
    engine = angel.AngelEngine(str(tmp_path / "memory.db"), autostart=False)
    said, did, talk = [], [], []
    monkeypatch.setattr(engine, "_emit", lambda kind, data: said.append(data["content"]) if kind == "message" and data["role"] == "assistant" else None)
    monkeypatch.setattr(engine, "_speak", lambda *a, **k: None)
    monkeypatch.setattr(engine, "_client", object())
    monkeypatch.setitem(angel.APP_MAP, "notepad", "notepad")           # a bare Linux has no text editor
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


FRIDAY = datetime.datetime(2026, 12, 25, 17, 55)


@pytest.mark.parametrize("sentence, day, label", [
    ("remind me in 3 days at 9 am to water the plants", (2026, 12, 28, 9), "water the plants"),
    ("remind me in two weeks at 9 to renew my passport", (2027, 1, 8, 9), "renew my passport"),
    ("remind me on 5 March at 9 am to call Sara", (2027, 3, 5, 9), "call Sara"),
    ("remind me on the 5th of march at 5 pm to call Sara", (2027, 3, 5, 17), "call Sara"),
    ("remind me at 9 am on March 5 to call Sara", (2027, 3, 5, 9), "call Sara"),
    ("remind me to call Sara on 29 December at 9 am", (2026, 12, 29, 9), "call Sara"),
    ("remind me at 9.30 pm to go", (2026, 12, 25, 21, 30), "go"),
    ("remind me at 9 pm to book a table for 5 March", (2026, 12, 25, 21), "book a table for 5 March"),
    ("remind me at 9 pm to tell Sam that the party is on 5 March", (2026, 12, 25, 21), "tell Sam that the party is on 5 March"),
])
def test_a_reminder_comes_on_the_day_that_was_said(monkeypatch, sentence, day, label):
    class Friday(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(*FRIDAY.timetuple()[:5])
    monkeypatch.setattr(angel.datetime, "datetime", Friday)
    seconds, what, repeat = angel.AngelReminders().plan(sentence)
    assert FRIDAY + datetime.timedelta(seconds=seconds) == datetime.datetime(*day) and (what, repeat) == (label, "")


@pytest.mark.parametrize("sentence", ["remind me next month at 9 to pay rent", "remind me on the 1st at 5 pm to pay rent", "remind me this weekend at 9 to clean", "remind me every other day at 9 to train",
                                      "remind me on 5/3 at 9 to call Sara", "remind me every monday and thursday at 9 to train", "remind me on 31 February at 9 to laugh"])
def test_she_asks_when_she_cannot_tell_the_day(her, sentence):
    assert "Got it" not in her(sentence) and not her.reminders() and not her.talk


@pytest.mark.parametrize("answer", ["at 5 pm", "5 pm", "in 10 minutes", "10 minutes", "tomorrow at 9", "at 9 tomorrow", "every day at 8 am", "at noon", "Tomorrow at 5 pm please."])
def test_the_time_she_asked_for(her, answer):
    assert "At what time" in her("remind me to call Sam")
    assert "Got it" in her(answer) and her.reminders() == ["call Sam"] and not her.talk


def test_the_time_in_two_steps_and_no_time_at_all(her):
    assert "at what time" in her("remind me to call Sam", "tomorrow")
    assert "tomorrow at 9 am" in her("at 9") and her.reminders() == ["call Sam"]
    assert her("remind me to buy bread", "never mind") == "Okay!"
    her("at 5 pm")
    assert her.reminders() == ["call Sam"]
    day = datetime.date.today() + datetime.timedelta(days=20)
    assert f"on {day.day} {day:%B} at 9 am" in her(f"remind me on {day.day} {day:%B} to call Sara", "at 9")
    assert f"{day:%B} at 9 am: pay rent" in her("remind me next month to pay rent", f"on {day.day} {day:%B} at 9 am")


@pytest.mark.parametrize("other", ["open youtube", "what's on my shopping list", "I love rainy days", "remind me at 5 pm to call mom"])
def test_something_else_than_the_time(her, other):
    her("remind me to buy bread", other)
    assert "buy bread" not in her.reminders()


def two_timers(her):
    her("set a pasta timer for 8 minutes", "set an egg timer for 5 minutes")


@pytest.mark.parametrize("answer, left", [("the pasta one", ["egg timer"]), ("the second one", ["egg timer"]), ("the first one", ["pasta timer"]), ("the egg timer", ["pasta timer"]), ("both", []), ("never mind", ["egg timer", "pasta timer"]),
                                          ("what's the weather like on Mars", ["egg timer", "pasta timer"])])
def test_which_timer(her, answer, left):
    two_timers(her)
    assert "Which one" in her("stop the timer")
    her(answer)
    assert her.reminders() == left


def test_which_timer_gets_more_time_or_a_pause(her):
    two_timers(her)
    assert "10 minutes" in her("add 5 minutes to the timer", "the egg one")
    assert "Paused" in her("pause the timer", "the second one") and her.reminders() == ["pasta timer"]


@pytest.mark.parametrize("answer, left", [("the first one", ["call mom"]), ("the water one", ["call mom"]), ("drink water", ["call mom"]), ("all of them", []), ("both", []), ("no", ["drink water", "call mom"]), ("I drink a lot of water every day", ["drink water", "call mom"])])
def test_which_reminder(her, answer, left):
    her("remind me in 1 hour to drink water", "remind me in 2 hours to call mom")
    assert "Which one" in her("cancel my reminder")
    her(answer)
    assert her.reminders() == left


@pytest.mark.parametrize("words", ["cancel that", "undo", "never mind", "no, cancel it", "Cancel."])
def test_what_she_just_did_can_be_taken_back(her, words):
    assert "cancelled" in her("remind me in 1 hour to drink water", words) and not her.reminders()
    assert "forgot" in her("remember that my locker is number 12", words) and not her.engine._memory.kept("fact")
    assert "off your shopping list" in her("add bread to my shopping list", words) and her.list() == []
    assert not her.did


def test_a_planned_shutdown_can_be_taken_back_at_once(her, monkeypatch):
    monkeypatch.setattr(her.engine, "_confirm", lambda *a, **k: True)
    assert "I'll shut the computer down" in her("shut down the computer in 30 minutes")
    assert "cancelled" in her("cancel that") and her.engine._controls.plan is None


def test_undo_later_is_the_undo_of_the_program_in_front(her):
    her("remind me in 1 hour to drink water", "how are you?", "undo")
    assert her.reminders() == ["drink water"] and her.did == [("hands", [{"do": "press", "keys": "cmd+z" if sys.platform == "darwin" else "ctrl+z"}])]


def test_cancel_that_counts_while_she_still_says_what_she_did(her, monkeypatch):
    her("remind me in 1 hour to drink water")
    sent = []
    monkeypatch.setattr(her.engine, "_send_thread", lambda text, *a, **k: sent.append(text))
    her.engine._speaking.set()
    her.engine.send_message("cancel that")
    until = time.time() + 5
    while not sent and time.time() < until:
        time.sleep(0.01)
    her.engine._speaking.clear()
    assert sent == ["cancel that"]


@pytest.mark.parametrize("yes", ["yes", "yes please", "Yes, please!", "ok", "sure", "add it", "haan", "हाँ"])
def test_yes_please_puts_it_on_the_list(her, yes):
    her("add milk to my shopping list")
    assert "Should I add it" in her("is bread on my shopping list")
    her(yes)
    assert her.list() == ["milk", "bread"]


@pytest.mark.parametrize("typed, meant", [
    ("whats the time", "what's the time"), ("pls open youtube", "please open youtube"), ("Angel, can u open youtube plz", "Angel, can you open youtube please"), ("dont shut down", "don't shut down"),
    ("im allergic to nuts, remember that", "I'm allergic to nuts, remember that"), ("who are u", "who are you"), ("type whats up", "type whats up"), ("take a note: dont call u", "take a note: dont call u"),
    ("U2 is a band", "U2 is a band"), ("im Haus ist es kalt", "im Haus ist es kalt"), ("what's up", "what's up"), ("  ", "  "), ("", "")])
def test_words_without_an_apostrophe(typed, meant):
    assert angel.languages.spelled(typed) == meant


def test_an_order_typed_in_a_hurry_is_the_same_order(her):
    her("add milk to my shopping list")
    assert "milk" in her("whats on my shopping list") and not her.talk
    her("pls open youtube", "can u open youtube")
    assert her.did == [("open", "youtube")] * 2


def test_misspelled_minutes_are_minutes(her):
    her("remind me to drink water in ten minuets", "set a timer for 5 minuts")
    assert her.reminders() == [angel.NO_LABEL, "drink water"]


@pytest.mark.parametrize("sentence", ["computer band ho gaya", "कंप्यूटर बंद हो गया", "کمپیوٹر بند ہو گیا", "computer band hai", "awaaz kam hai", "आवाज़ कम है", "आवाज़ बहुत ज़्यादा है", "رشنی کم ہے", "brightness kam hai", "screen band ho gayi", "pc restart ho raha hai"])
def test_how_it_is_in_hindi_is_no_order(sentence):
    assert angel.hindi.order(sentence) == ("", "")


@pytest.mark.parametrize("sentence, order", [("computer band karna hai", "shut down the computer"), ("awaaz kam karo", "volume down"), ("आवाज़ कम कर दो", "volume down"), ("computer slow kyun hai", "why is my computer so slow"),
                                             ("awaaz kam", "volume down"), ("battery kitni hai", "how much battery is left"), ("کمپیوٹر بند کر دو", "shut down the computer")])
def test_orders_in_hindi_stay_orders(sentence, order):
    assert angel.hindi.order(sentence)[0] == order


@pytest.mark.parametrize("words, meant", [("y", True), ("of course", True), ("Sure thing!", True), ("n", False), ("please don't", False), ("of course not", False), ("y tu?", None), ("absolutely not", False), ("I'm not sure", None)])
def test_more_ways_to_say_yes_and_no(words, meant):
    assert angel.yes_or_no(words) is meant


def test_shut_up_stops_her():
    assert angel.is_stop("shut up") and angel.is_stop("Angel, shut up!") and not angel.is_stop("shut up and take my money")


@pytest.mark.parametrize("order", ["shut down the computer", "lock the computer", "turn the volume down"])
def test_an_order_is_not_put_on_the_new_list(her, monkeypatch, order):
    monkeypatch.setattr(angel.controls, "_do", lambda *a: "Done.")
    assert her("start a packing list", order) == "Done." and her.list("packing") == []
    her("start a party list", "a light and a battery")
    assert her.list("party") == ["light", "battery"]


def test_a_bare_number_answers_for_how_long(her):
    assert "10 minutes" in her("set a timer", "10") and "ten" not in her.talk
    her("cancel that", "set a timer", "ten")
    assert her.reminders() == [angel.NO_LABEL]


def test_stop_while_a_focus_or_a_timer_runs(her):
    assert "stop the focus" in her("focus for 25 minutes", "stop")
    assert "we stop here" in her("stop the timer") and her.engine._clocks.focus is None         # the clock she shows is the timer for the user
    assert "stop the timer" in her("set a timer for 5 minutes", "how are you?", "stop") and her.reminders() == [angel.NO_LABEL]


@pytest.mark.parametrize("sentence", ["don't add milk to my shopping list", "never add milk to my shopping list", "do not put milk to my shopping list"])
def test_what_should_not_be_on_the_list(her, sentence):
    her(sentence)
    assert her.list() == []


def soon_off(her):
    """A shutdown that she has warned of, while she writes down what the user says"""
    her.engine._controls = controls.State()
    her.engine._controls.plan = controls.Plan(her.engine, "off", time.time() + 100)
    her.engine._writer.dictation.on = True


@pytest.mark.parametrize("way", ["voice", "typed"])
def test_stop_after_the_warning_keeps_the_computer_on_also_while_dictating(her, monkeypatch, way):
    soon_off(her)
    monkeypatch.setattr(her.engine, "_locked", lambda: False)
    (her.engine.heard if way == "voice" else her.engine.send_message)("Angel, stop" if way == "voice" else "stop")
    assert her.engine._controls.plan is None and not her.engine._writer.dictation.on


def test_a_planned_routine_does_not_start_in_the_middle_of_a_dictation(her, monkeypatch):
    monkeypatch.setattr(routines, "CHECK", 0.01)
    monkeypatch.setattr(routines, "away", lambda angel: False)
    sent = []
    monkeypatch.setattr(her.engine, "_send_thread", lambda text, *a, **k: sent.append(text))
    her.engine._memory.keep("routine", "open YouTube", "study time")
    her.engine._writer.dictation.on = True
    routines.due(her.engine, "study time")
    time.sleep(0.2)
    assert not sent
    her.engine._writer.dictation.on = False
    until = time.time() + 5
    while not sent and time.time() < until:
        time.sleep(0.01)
    assert sent == ["run the routine study time"]


@pytest.mark.parametrize("before, why", [("focus for 25 minutes", "focus"), ("shut down the computer in 40 minutes", "shut the computer down")])
def test_she_asks_before_something_that_runs_gets_lost(her, monkeypatch, before, why):
    asked = []
    monkeypatch.setattr(her.engine, "_confirm", lambda text: asked.append(text) or text.startswith("shut"))
    monkeypatch.setattr(angel.herself, "_later", lambda *a: her.did.append("gone"))
    her(before, "restart yourself", "close yourself")
    assert len([a for a in asked if why in a and "even though" in a]) == 2 and not her.did
    her.engine._controls.plan and her.engine._controls.plan.over.set()


def test_nothing_runs_so_she_just_restarts(her, monkeypatch):
    monkeypatch.setattr(angel.herself, "_later", lambda *a: her.did.append("gone"))
    her("set a timer for 10 minutes", "restart yourself")           # the timer goes on afterwards
    assert her.did == ["gone"]


@pytest.mark.parametrize("label, said", [("drink water", "Daddy, you missed this while I was off: drink water."), ("pasta timer", "Daddy, your pasta timer was over while I was off."), (angel.NO_LABEL, "Daddy, an alarm was due while I was off.")])
def test_what_she_says_about_a_reminder_from_when_she_was_off(her, monkeypatch, label, said):
    r, memory, heard = angel.AngelReminders(), her.engine._memory, []
    memory.add_reminder(time.time() - 3600, label)
    monkeypatch.setattr(r, "schedule", lambda seconds, *a, **k: r._schedule(0, *a, **k))
    r.restore(memory, lambda kind, data: heard.append(data["content"]), lambda text: None)
    until = time.time() + 5
    while not heard and time.time() < until:
        time.sleep(0.01)
    assert heard == [said]


def test_a_reminder_from_while_the_computer_was_asleep(monkeypatch):
    r, heard, now = angel.AngelReminders(), [], [1_800_000_000.0]
    monkeypatch.setattr(angel.time, "time", lambda: now[0])
    monkeypatch.setattr(r, "CHECK", 0.01)
    r.schedule(60, "drink water", lambda kind, data: heard.append(data["content"]), lambda text: None)
    now[0] += 3 * 3600
    for _ in range(500):
        if heard:
            break
        time.sleep(0.01)
    assert heard == ["Daddy, you missed this while the computer was asleep: drink water."]


def test_nine_in_the_morning_is_nine_also_when_the_clocks_change():
    """In a program of its own: the time zone counts from the start"""
    code = """if 1:
        import datetime, sys
        sys.path.insert(0, sys.argv[1])
        import angel
        r, day = angel.AngelReminders(), datetime.datetime
        for now in (day(2027, 3, 13, 20), day(2027, 11, 6, 20)):
            for wait in (r.plan("remind me tomorrow at 9 am to go", now)[0], r._until(9, 0, "a", now), r.plan("remind me in 3 days at 9 am to go", now)[0], r.plan("remind me every day at 9 am to go", now)[0]):
                print(day.fromtimestamp(now.timestamp() + wait).hour, end=" ")"""
    out = subprocess.run([sys.executable, "-c", code, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))], env={**os.environ, "TZ": "EST5EDT"}, capture_output=True, text=True, timeout=60)
    assert out.stdout.split()[-8:] == ["9"] * 8, out.stderr[-500:]


@pytest.mark.parametrize("message", [".", "?!?!", "…", "😀😀", "!!!", "\u202e\u202c", "[gesture:wave]", '"' * 3000, "(" * 3000, "a, b, " * 700, "1" * 3500])
def test_odd_messages_are_talk_and_no_error(her, message):
    assert her(message) == "Mhm."


@pytest.mark.parametrize("answer", ["", None, "  \n ", "[gesture:nod]", "[gesture:nod] "])
def test_an_answer_without_words(her, monkeypatch, answer):
    monkeypatch.setattr(her.engine, "_think", lambda *a, **k: answer)
    assert "Try rephrasing" in her("how are you?")


def test_an_error_is_told_in_her_words(her, monkeypatch):
    said = []
    monkeypatch.setattr(her.engine, "_emit", lambda kind, data: said.append(data["content"]) if kind == "message" else None)

    def broken(message):
        raise KeyError("C:/secret/place.py")
    monkeypatch.setattr(her.engine, "_process", broken)
    her.engine._send_thread("hello there")
    assert said == ["Oh no, something went wrong, Daddy. Can you ask me again?"]


@pytest.mark.parametrize("words", ["undo", "undo that", "no, undo it", "never mind"])
def test_undo_answers_her_question(her, monkeypatch, words):
    started, stopped = [], []
    monkeypatch.setattr(her.engine, "_send_thread", lambda text, *a, **k: started.append(text))
    monkeypatch.setattr(her.engine, "stop_hands", lambda: stopped.append(1) or her.engine.answer(False))
    her.engine._answer = "waiting"
    her.engine._busy.acquire()
    try:
        her.engine.send_message(words)
    finally:
        her.engine._busy.release()
    time.sleep(0.05)
    assert her.engine._answer == "no" and not started


@pytest.mark.parametrize("way", ["_steer", "_send_thread"])
def test_a_timer_starts_at_once_while_she_works(her, monkeypatch, way):
    her.engine._working = her.engine._steering = True
    her.engine._busy.acquire()
    try:
        getattr(her.engine, way)("Angel, set a timer for 5 minutes")
        assert her.reminders() == [angel.NO_LABEL]
    finally:
        her.engine._working = her.engine._steering = False
        her.engine._busy.release()


@pytest.mark.parametrize("said, want", [('what\'s on the list "party"', "balloons"), ("show the list party", "balloons"), ("read my list called party", "balloons")])
def test_the_name_of_a_list_after_the_word(her, said, want):
    her("add balloons to my party list")
    assert want in her(said)


@pytest.mark.parametrize("said", ['delete the list "Party"', "delete the list party", "clear the list party"])
def test_deleting_a_list_by_its_name_is_no_work_for_the_mouse(her, said):
    her("add balloons to my party list")
    her(said)
    assert [d[0] for d in her.did] == ["asked"] and her.list("party") == ["balloons"]            # she asks, and the answer here is no


@pytest.mark.parametrize("said", ["mark milk as bought on my shopping list", 'mark "milk" as done on my shopping list', "check off milk as bought from my shopping list"])
def test_marked_as_bought(her, said):
    her("add milk and eggs to my shopping list")
    assert "ticked" in her(said)


@pytest.mark.parametrize("said, changed, did", [("call me Sam and talk slower", ["CALL_ME", "VOICE_SPEED"], []), ("be quiet and open youtube", ["SPEAK"], ["youtube"]), ("open youtube and talk slower", ["VOICE_SPEED"], ["youtube"])])
def test_two_orders_and_one_is_about_her_voice(her, monkeypatch, said, changed, did):
    new = []
    monkeypatch.setattr(settings, "change", lambda angel, name, value: new.append(name) or True)
    her(said)
    assert new == changed and [name for do, name in her.did if do == "open"] == did and not her.talk


@pytest.mark.parametrize("said", ["call me later and tell me about it", "be quiet and gentle with him", "talk to me and my sister"])
def test_talk_about_talking_is_no_order(her, monkeypatch, said):
    monkeypatch.setattr(settings, "change", lambda angel, name, value: pytest.fail(name))
    her(said)


def test_the_largest_file_is_not_called_largest(her):
    assert "in the name" not in her("show the largest files in Downloads") and "in the name" not in her("find the biggest file")


@pytest.mark.parametrize("word", ["no", "nope", "No!", "nahi"])
def test_no_in_the_middle_of_a_routine_stops_it(her, word):
    engine = her.engine
    her("when I say study time, open youtube, wait 5 seconds, then open notepad")
    her.did.clear()
    engine.send_message("study time")
    end = time.time() + 5
    while ("open", "youtube") not in her.did and time.time() < end:
        time.sleep(0.01)
    time.sleep(0.2)
    engine.send_message(word)
    while engine._busy.locked() and time.time() < end + 5:
        time.sleep(0.01)
    assert ("open", "youtube") in her.did and ("open", "notepad") not in her.did


@pytest.mark.parametrize("said, hers", [("what reminders do I have", True), ("cancel my reminders", True), ("be quiet", True), ("talk slower", True), ("I love you", False), ("thank you for everything", False), ("could you call me back", False)])
def test_with_her_name_in_the_middle_of_a_dictation(her, said, hers):
    her("remind me in 20 minutes to eat")
    assert her.engine._writer.dictation._is_order(said) is hers and len(her.reminders()) == 1


def test_a_stopwatch_and_a_clock_that_was_set_back(her, monkeypatch):
    her("start a stopwatch")
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() - 3600)
    assert "Stop! 0.0 seconds" in her("stop the stopwatch")


@pytest.mark.parametrize("name", ["Sam", ""])
def test_no_daddy_in_other_letters(her, monkeypatch, name):
    engine, asked = her.engine, []

    def ask(system, text, **k):
        asked.append(text)
        return text.replace("Daddy", "ڈیڈی")
    monkeypatch.setenv("CALL_ME", name)
    monkeypatch.setattr(engine, "_luna", types.SimpleNamespace(ask=ask))
    monkeypatch.setattr(engine, "_luna_ready", lambda: True)
    monkeypatch.setattr(engine, "_known_lines", {"Urdu": {"Leave it to me, Daddy!": "ڈیڈی"}})
    monkeypatch.setattr(engine, "_tongue", "Urdu")
    engine._learn_lines("Urdu")
    assert engine._local("Nothing is set right now, Daddy.") == ("Nothing is set right now, Sam." if name else "Nothing is set right now.")
    assert engine._local("Leave it to me, Daddy!", wait=False) == ("Leave it to me, Sam!" if name else "Leave it to me!")
    assert len(asked) == 2 and "Daddy" not in "".join(asked)


@pytest.fixture
def slow(her, monkeypatch):
    """slow(message, ...): all of them while her brain thinks about "how are you?\""""
    engine, go_on, asked = her.engine, threading.Event(), []
    monkeypatch.setattr(engine, "_think", lambda system, messages, *a, **k: asked.append(messages[-1]["content"]) or go_on.wait(20) and "answer")

    def send(*messages):
        before = set(threading.enumerate())
        engine.send_message("how are you?")
        while not asked:
            time.sleep(0.01)
        for n, message in enumerate(messages, 2):
            engine.send_message(message)
            while engine._newest < n:
                time.sleep(0.001)
        time.sleep(0.4)
        go_on.set()
        for t in set(threading.enumerate()) - before:
            t.join(20)
    send.asked = asked
    return send


def test_orders_are_not_lost_while_her_brain_is_slow(her, slow):
    slow("add milk to my shopping list", "open youtube", *(f"add thing{i} to my shopping list" for i in range(12)), "tell me a story")
    assert sorted(her.list("shopping")) == sorted(["milk", *(f"thing{i}" for i in range(12))]) and ("open", "youtube") in her.did
    assert len(slow.asked) == 2


def test_of_two_questions_only_the_last_one_counts(slow):
    slow("tell me a story", "tell me a poem")
    assert len(slow.asked) == 2 and "poem" in slow.asked[1]


def test_stop_is_also_for_the_orders_that_wait(her):
    her.engine._busy.acquire()
    try:
        her.engine.send_message("add milk to my shopping list")
        while not her.engine._line:
            time.sleep(0.001)
        her.engine.send_message("stop")
    finally:
        her.engine._busy.release()
    end = time.time() + 5
    while her.engine._line and time.time() < end:
        time.sleep(0.01)
    assert her.list("shopping") == []


@pytest.mark.parametrize("thing, said", [("eggs", "Eggs are"), ("milk", "Milk is"), ("hummus", "Hummus is"), ("bananas", "Bananas are"), ("swiss", "Swiss is"), ("دودھ", "دودھ is")])
def test_eggs_are_on_the_list(her, thing, said):
    assert her(f"add {thing} to my shopping list").startswith(said)


def test_the_weather_and_an_alarm(her):
    her("weather tomorrow and set an alarm for 6")
    assert her.reminders() == [angel.NO_LABEL]


@pytest.mark.parametrize("said", ["when do you shut down the computer", "what time do you shut down my pc", "when will the computer shut down"])
def test_when_the_shutdown_is(her, said):
    assert "Nothing is planned" in her(said)


@pytest.mark.parametrize("start, words, want", [("start a stopwatch", "pause", "Stop!"), ("start a stopwatch", "pause it", "Stop!"), ("focus for 25 minutes", "pause", "25 minutes left"), ("set a timer for 9 minutes", "pause it", "9 minutes left")])
def test_pause_right_after_a_clock_is_about_the_clock(her, start, words, want):
    assert want in her(start, words) and not her.did


def test_pause_is_for_the_music_when_no_clock_was_meant(her, monkeypatch):
    keys = []
    monkeypatch.setattr(her.engine, "_press", keys.append)
    her("start a stopwatch", "pause")
    assert "running again" in her("resume")
    her.engine._serving += 5
    assert "Stop!" not in her("pause") and keys == ["playpause"]


def test_new_words_cut_off_what_she_says_about_the_order_before(her, monkeypatch):
    engine, spoken = her.engine, []

    def voice(text):                    # a slow one: it only ends when it is cut off
        spoken.append(text)
        return engine._interrupt.wait(10)
    for name in ("_speak_xtts", "_speak_eleven", "_speak_edge", "_speak_pyttsx3", "_play"):
        monkeypatch.setattr(engine, name, voice)
    monkeypatch.setattr(engine, "_tts_ok", True)
    monkeypatch.setattr(angel, "has_speaker", lambda: True)
    monkeypatch.setattr(engine, "_speak", angel.AngelEngine._speak.__get__(engine))
    began = time.time()
    engine.send_message("add milk to my shopping list and add tea to my shopping list")
    while not spoken:
        time.sleep(0.01)
    for thing in ("eggs", "salt", "rice"):
        engine.send_message(f"add {thing} to my shopping list")
        time.sleep(0.05)
    while "rice" not in her.list("shopping") and time.time() - began < 9:
        time.sleep(0.01)
    engine._interrupt.set()
    assert time.time() - began < 8 and sorted(her.list("shopping")) == ["eggs", "milk", "rice", "salt", "tea"]


@pytest.fixture
def asks(her, monkeypatch):
    """asks(action) asks for real, in a thread. asks.answers = {action: her answer}, asks.sent = the questions that a window got"""
    engine, answers, sent = her.engine, {}, []
    monkeypatch.setattr(engine, "_confirm", angel.AngelEngine._confirm.__get__(engine))
    monkeypatch.setattr(engine, "_emit", lambda kind, data: sent.append(data) if kind == "confirm" else None)
    monkeypatch.setattr(engine, "hands", lambda: types.SimpleNamespace(check=lambda: None, playing=lambda: False))

    def ask(action):
        def run():
            answers[action] = engine._confirm(action)
        threading.Thread(target=run, daemon=True).start()

    def until(true):
        end = time.time() + 5
        while not true() and time.time() < end:
            time.sleep(0.005)
        assert true()
    ask.answers, ask.sent, ask.until = answers, sent, until
    return ask


def test_a_yes_is_only_for_one_question(her, asks):
    asks("clear your list")
    asks.until(lambda: len(asks.sent) == 1)
    asks("shut the computer down")
    time.sleep(0.2)
    her.engine.answer(True)
    asks.until(lambda: asks.answers.get("clear your list"))
    asks.until(lambda: len(asks.sent) == 2)
    assert "shut the computer down" not in asks.answers
    her.engine.answer(False)
    asks.until(lambda: asks.answers.get("shut the computer down") is False)


def test_a_late_click_doesnt_count_for_the_next_question(her, asks):
    asks("clear your list")
    asks.until(lambda: len(asks.sent) == 1)
    her.engine.answer(False)
    asks.until(lambda: "clear your list" in asks.answers)
    asks("shut the computer down")
    asks.until(lambda: len(asks.sent) == 2)
    her.engine.answer(True, asks.sent[0]["id"])
    time.sleep(0.2)
    assert "shut the computer down" not in asks.answers
    her.engine.answer(True, asks.sent[1]["id"])
    asks.until(lambda: asks.answers.get("shut the computer down"))


@pytest.mark.parametrize("model", [None, "", 5, ["a"], {"a": 1}, True, " ", "a\nb", "x" * 5000])
def test_only_the_name_of_a_model_is_a_model(her, model):
    before = her.engine._current_model
    assert not her.engine.switch_model(model) and her.engine._current_model == before
    assert her.engine.switch_model("gemma3:4b") and her.engine._current_model == "gemma3:4b"


def test_the_programs_she_opens_dont_get_her_keys(tmp_path):
    """Everything she starts gets a copy of os.environ"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    (tmp_path / "try.py").write_text(f"""
import os, sys
sys.path.insert(0, {here!r})
import dotenv
def pretend(path, *a, **k):
    for name, value in (("ELEVENLABS_API_KEY", "made-up-voice-key"), ("OPENAI_API_KEY", "made-up-brain-key"), ("GEMINI_API_KEY", "not the one of the user")):
        os.environ.setdefault(name, value)
dotenv.load_dotenv = pretend
import angel, settings, starting
assert angel.env_key("ELEVENLABS_API_KEY") == settings.value("ELEVENLABS_API_KEY") == "made-up-voice-key" and settings.value("OPENAI_API_KEY") == "made-up-brain-key"
assert not any("made-up" in v for v in os.environ.values()) and os.environ["GEMINI_API_KEY"] == angel.env_key("GEMINI_API_KEY") == "from-windows"
assert starting.clean("made-up-voice-key") == "***"
settings.ENV_PATH = {str(tmp_path / "new.env")!r}
settings.save("ELEVENLABS_API_KEY", "made-up-new-key")
assert settings.value("ELEVENLABS_API_KEY") == "made-up-new-key" and "ELEVENLABS_API_KEY" not in os.environ
print("fine")
""", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")} | {"GEMINI_API_KEY": "from-windows", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, str(tmp_path / "try.py")], capture_output=True, text=True, encoding="utf-8", env=env, cwd=tmp_path, timeout=60)
    assert "fine" in done.stdout, done.stderr[-1500:]


@pytest.mark.parametrize("other", ["check for updates", "thank you", "good morning", "tell me a joke", "make me a calculator", "what's on my shopping list", "I feel sad today", "dance"])
def test_something_else_than_the_city(her, monkeypatch, other):
    """Everything said after "Which city are you in?" was looked up as a city, at the weather service"""
    looked = []
    monkeypatch.setattr(controls.weather, "find", lambda name, home="": looked.append(name) or ("none", []))
    assert "Which city" in her("what's the weather?")
    assert "city called" not in her(other) and looked == []


def test_a_city_with_a_mistake_in_it(her, monkeypatch):
    monkeypatch.setattr(controls.weather, "find", lambda name, home="": ("none", []) if name != "New Delhi" else ("one", {"name": "New Delhi"}))
    monkeypatch.setattr(her.engine, "_ask", lambda *a, **k: "New Delhi")
    monkeypatch.setattr(controls, "_keep_city", lambda angel, state, place, then: f"You live in {place['name']}.")
    assert her("what's the weather?", "new dehli") == "You live in New Delhi."


@pytest.mark.parametrize("sentence", ["make me a calculator", "make a calculator in C"])
def test_without_luna_she_says_what_a_program_needs(her, monkeypatch, sentence):
    monkeypatch.setattr(angel, "LLM_BACKEND", "local")
    monkeypatch.setattr(her.engine, "_luna", None)
    assert "Brain" in her(sentence) and not her.talk


def test_the_same_reminder_twice_is_one(her):
    her("remind me tomorrow at 5 pm to call Sam")
    assert "already" in her("remind me tomorrow at 5 pm to call Sam") and her.reminders() == ["call Sam"]
    assert "Got it" in her("remind me tomorrow at 6 pm to call Sam") and "Got it" in her("remind me every day at 5 pm to call Sam")
    her("set a timer for 5 minutes", "set a timer for 5 minutes")
    assert len(her.reminders()) == 5


@pytest.mark.parametrize("sentence, first", [
    ("what's the weather in Lahore and then open notepad", "what's the weather in Lahore"), ("tell me the weather in Lahore, then open Notepad", "tell me the weather in Lahore"),
    ("what time is it in Tokyo and open notepad", "what time is it in Tokyo"), ("how much battery is left and then open notepad", "how much battery is left")])
def test_a_question_and_then_an_order(her, sentence, first):
    """The weather was told, and what came after it was forgotten without a word"""
    assert [o.lower() for o in her.engine._one_by_one(sentence)] == [first.lower(), "open notepad"]


@pytest.mark.parametrize("sentence", ["what's the weather in Trinidad and Tobago", "what time is it in London and Paris", "find my file called salt and pepper", "how big are my downloads and my documents",
                                      "turn on wifi and bluetooth", "what is the weather in Lahore today and tomorrow", "find the pdf about rent and open it", "how much is 5 feet and 3 inches in cm"])
def test_one_question_with_and_in_it(her, sentence):
    assert her.engine._one_by_one(sentence) == []
