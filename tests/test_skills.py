"""Facts, lists, notes, routines, timers, the look at the day and the little helpers."""
import os
import re
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
import keeping  # noqa: E402
import skills  # noqa: E402


@pytest.fixture
def her(tmp_path, monkeypatch):
    """Her engine without voice, windows and AI. her.tell(words) gives what she answers, "" for nothing, and "CHAT" when it goes to the AI."""
    e = angel.AngelEngine(db_path=str(tmp_path / "m.db"), autostart=False)
    e.sent, e.asked, e.yes, e.went, e.spoken = [], [], True, [], []
    monkeypatch.setattr(e, "_emit", lambda kind, data: e.sent.append((kind, data)))
    monkeypatch.setattr(e, "_speak", e.spoken.append)
    monkeypatch.setattr(e, "_confirm", lambda action: (e.asked.append(action), e.yes)[1])
    monkeypatch.setattr(e, "_use_hands", lambda *a, **k: e.went.append("hands"))
    monkeypatch.setattr(e, "_make", lambda *a, **k: e.went.append("make"))
    monkeypatch.setattr(e, "_make_code", lambda *a, **k: e.went.append("make"))
    monkeypatch.setattr(e, "_handle_pc_command", lambda m: "PC" if angel.parse_pc_command(m) else "")
    monkeypatch.setattr(e, "_sort", lambda m: "TALK")
    monkeypatch.setattr(e, "_launch", lambda target: None)
    monkeypatch.setattr(e, "_needs_search", lambda m: False)
    e._client, e._mate = None, object()

    def tell(words):
        e.sent.clear(), e.asked.clear(), e.went.clear(), e.spoken.clear()
        e._process(words)
        if e.went:
            return e.went[0]
        said = " ".join(d["content"] for kind, d in e.sent if kind == "message")
        return "CHAT" if said == angel.NO_AI_REPLY else said
    e.tell = tell
    e.board = lambda: next((d for kind, d in reversed(e.sent) if kind == "board"), None)
    e.on = lambda name: [r[2] for r in keeping.lists(e).get(name, []) if not r[3]]
    e.facts = lambda: [f[2] for f in keeping.facts(e)]
    yield e
    e._reminders.cancel_all()
    e._memory._conn.close()


# ── Facts ─────────────────────────────────────────────────
@pytest.mark.parametrize("said, kept", [
    ("remember that my sister's birthday is on 4 May", "My sister's birthday is on 4 May"), ("I'm allergic to nuts, remember that", "I'm allergic to nuts"),
    ("don't forget my locker is number 12", "My locker is number 12"), ("Angel, please remember I like green tea.", "I like green tea"),
    ("Keep in mind that Sam works at night", "Sam works at night"), ("my bus leaves at 7:15, don't forget that", "My bus leaves at 7:15"),
    ('remember that "मेरी बहन का जन्मदिन 4 मई को है"', "मेरी बहन का जन्मदिन 4 मई को है"), ("fyi, I am a vegetarian", "I am a vegetarian")])
def test_keeps_a_fact(her, said, kept):
    assert "remember that" in her.tell(said) and her.facts() == [kept]
    assert kept in her._prompt()


@pytest.mark.parametrize("said", [
    "do you remember my birthday?", "remember when we met?", "remember me", "don't forget about me", "I can't remember that", "I'll never forget that", "do you remember that song?", "remember the time we danced", "I remember my school",
    "I forgot my keys", "my locker is number 12", "I like pasta", "I don't remember", "what is a fact", "will you remember that?", "please don't forget me", "that's what I want to remember", "remember this page", "how do I remember names better?"])
def test_keeps_no_fact(her, said):
    assert her.tell(said) == "CHAT" and not her.facts()


def test_a_correction_replaces_the_old_fact(her):
    her.tell("remember that my locker is number 12")
    for said, now in (("my locker is number 14 now", "14"), ("no, my locker is number 15", "15"), ("remember that my locker is number 16", "16"), ("actually my locker is number 17", "17")):
        assert "changed that" in her.tell(said) and her.facts() == [f"My locker is number {now}"], said
    assert "remembered that already" in her.tell("remember my locker is number 17") and len(her.facts()) == 1


def test_two_things_about_one_person_stay(her):
    for said in ("remember that my sister is called Sara", "remember that my sister is a doctor", "remember that I like tea", "remember that I like coffee", "remember I am allergic to nuts", "remember I am 30 years old"):
        her.tell(said)
    assert len(her.facts()) == 6


def test_tells_what_she_knows(her):
    assert "Nothing yet" in her.tell("what do you know about me?")
    her.tell("remember that my sister's birthday is on 4 May")
    her.tell("remember that I'm allergic to nuts")
    said = her.tell("What do you know about me?")
    assert "your sister's birthday is on 4 May" in said and "you're allergic to nuts" in said
    assert [i["text"] for i in her.board()["items"]] == ["You're allergic to nuts", "Your sister's birthday is on 4 May"]


def test_forgets(her):
    for said in ("remember that my sister's birthday is on 4 May", "remember that my sister likes tulips", "remember that my locker is number 12"):
        her.tell(said)
    assert "forgot it" in her.tell("forget that") and len(her.facts()) == 2         # the last one
    her.yes = False
    her.tell("forget what I said about my sister")
    assert "2 things" in her.asked[0] and len(her.facts()) == 2
    her.yes = True
    her.tell("forget what I said about my sister")
    assert not her.facts() and "sister" not in str(her._memory.load_recent(50))      # not in the old chats either
    assert "nothing to forget" in her.tell("forget what I said about my brother")


def test_forgets_everything_only_after_a_yes(her):
    her.tell("remember that I like tea")
    her.tell("add milk to my shopping list")
    her.yes = False
    her.tell("forget everything about me")
    assert her.asked and her.facts()
    her.yes = True
    her.tell("forget everything you know about me")
    assert not her.facts() and not her._memory.load_recent(50) and her.on("shopping") == ["milk"]


@pytest.mark.parametrize("said", [
    "remember that my password is hunter2", "remember my pin is 4821", "my card number is 4111 1111 1111 1111, remember that", "take a note: the wifi password is sunshine9", "remember 4111-1111-1111-1111 is my card",
    "add password: abc123 to my shopping list", 'remember that "मेरा पासवर्ड गुलाब है"', "don't forget my bank PIN is 9921"])
def test_never_keeps_secrets(her, said):
    assert "password" in her.tell(said) and "manager" in her.tell(said)
    assert not her.facts() and not keeping.lists(her) and not her._memory.load_recent(50)


@pytest.mark.parametrize("said", ["my phone number is 0300 1234567", "my flight is at 4:15 from gate 22", "my order number is 1234 5678 9012", "I need a new password manager", "I changed all my passwords", "the pin board is in the kitchen", "my passport is in the drawer"])
def test_these_are_no_secrets(said):
    assert not keeping.secret(said)


def test_things_to_do_are_no_facts(her):
    assert "Tell me a time" in her.tell("don't forget to buy milk") and her.on("to-do") == ["buy milk"] and not her.facts()
    assert "I'll tell you" in her.tell("don't forget to call mom at 5 pm") and her._reminders.pending()[0].label == "call mom" and her.on("to-do") == ["buy milk"]


def test_many_facts_only_the_fitting_ones_in_her_mind(her):
    her._memory.keep("fact", "My sister's birthday is on 4 May")
    for i in range(280):
        her._memory.keep("fact", f"Thing {i} is colour {i}")
    her._said = "when is my sister's birthday?"
    prompt = her._prompt()
    assert "sister's birthday is on 4 May" in prompt and "Thing 279" in prompt and "Thing 100 " not in prompt
    for i in range(19):
        her._memory.keep("fact", f"Other {i}")
    assert "full" in her.tell("remember that I like tea") and len(her.facts()) == 300


def test_her_name_for_the_user_is_asked_once(her):
    her.yes = False
    her.tell("remember my name is Sam")
    assert her.facts() == ["The user's name is Sam."] and "your name is Sam" in her.tell("what do you know about me?")


# ── Lists ─────────────────────────────────────────────────
@pytest.mark.parametrize("said, name, things", [
    ("add milk and eggs to my shopping list", "shopping", ["milk", "eggs"]), ("put call the bank on my to-do list", "to-do", ["call the bank"]),
    ("Angel, add milk, two eggs, and some bread to the shopping list please", "shopping", ["milk", "two eggs", "bread"]), ("add milk to my groceries", "shopping", ["milk"]),
    ("at milk to my shopping list", "shopping", ["milk"]), ("had milk to my shopping list.", "shopping", ["milk"]), ("milk to my shopping list", "shopping", ["milk"]),
    ("add mac and cheese to my shopping list", "shopping", ["mac and cheese"]), ('add "peas and carrots" and salt to my shopping list', "shopping", ["peas and carrots", "salt"]),
    ("add call mom and dad to my to do list", "to-do", ["call mom and dad"]), ("add buy milk and eggs, pay the rent and wash the car to my todo list", "to-do", ["buy milk and eggs", "pay the rent", "wash the car"]),
    ("add tent to my camping list", "camping", ["tent"]), ("put Heat on my movies to watch list", "movies to watch", ["Heat"]), ("add to my shopping list: milk, 1,5 kg rice", "shopping", ["milk", "1,5 kg rice"]),
    ('add "दूध" and "अंडे" to my shopping list', "shopping", ["दूध", "अंडे"]), ('add "2 kilo aata" to my shopping list', "shopping", ["2 kilo aata"]), ("shopping list: tea and sugar", "shopping", ["tea", "sugar"]),
    ("add reply to Sara's email to my to-do list", "to-do", ["reply to Sara's email"]), ("write a card for Sam on my to-do list", "to-do", ["a card for Sam"]), ("can you add milk to my shopping list?", "shopping", ["milk"])])
def test_adds(her, said, name, things):
    assert name in her.tell(said) and her.on(name) == things


@pytest.mark.parametrize("said", [
    "add this song to my playlist", "add him to my friends list", "add me to the group", "add it to the cart", "add a row to the table", "I forgot my list at home", "what's on my mind?", "what's on tv", "the shopping list app is nice",
    "write a shopping list in Notepad", "make me a to-do list app", "I made a list", "this list is long", "what's the longest list in python?", "make a list of countries", "show me the list of planets", "delete the file list", "add dark mode",
    "sort the list by name", "open the price list", "click the list", "put on some music", "check my email", "tick tock", "remove the background", "delete it", "delete the file", "take a break", "clear my browsing history", "I bought a car",
    "I called my mom", "I finished the game", "note taking apps", "write a note in Notepad", "open my notes app", "take notes in Word", "notes on photosynthesis", "leave a comment", "what is a note?", "make notes on c language", "add milk to it",
    "read this page", "how much is on my card?", "what is on the news?", "is there milk in tea?", "my favourite list is short", "add an alarm", "clean my room", "who is on the guest list?"])
def test_not_hers(her, said):
    before = dict(her._memory._conn.execute("SELECT id, text FROM kept"))
    said = her.tell(said)
    assert dict(her._memory._conn.execute("SELECT id, text FROM kept")) == before == {} and "list" not in said and "note" not in said.lower()


def test_reads_a_list_and_shows_it(her):
    assert "empty" in her.tell("what's on my shopping list?")
    her.tell("add milk and eggs to my shopping list")
    for said in ("what's on my shopping list?", "read my shopping list", "show me the shopping list", "Read me my grocery list.", "what do I have on my shopping list", "what is still on my shopping list?", "what do I need to buy?"):
        assert "2 things on your shopping list: milk and eggs." in her.tell(said), said
    assert her.board()["kind"] == "list" and [(i["text"], i["done"]) for i in her.board()["items"]] == [("milk", False), ("eggs", False)]


def test_a_long_list_is_shown_and_only_its_start_is_read(her):
    things = [f"thing {i}" for i in range(12)]
    her.tell(f"add {', '.join(things)} to my packing list")
    said = her.tell("read my packing list")
    assert "12 things" in said and "thing 4" in said and "thing 5" not in said and "board" in said and len(her.board()["items"]) == 12
    her._mate = None
    said = her.tell("read my packing list")
    assert "thing 11" in said and "board" not in said


def test_ticks(her):
    her.tell("add milk, eggs and bread to my shopping list")
    her.tell("add call the bank and mop the floor to my to-do list")
    for said, left in (("I bought the milk", ["eggs", "bread"]), ("cross off eggs", ["bread"])):
        assert "ticked" in her.tell(said) and her.on("shopping") == left
    assert "last one" in her.tell("tick the bread off my shopping list") and her.on("shopping") == []
    her.tell("I called the bank")
    assert her.on("to-do") == ["mop the floor"]
    her.tell("I mopped the floor")
    assert her.on("to-do") == []
    assert "open again" in her.tell("uncheck milk") and her.on("shopping") == ["milk"]
    assert "Everything" in her.tell("cross off milk") or not her.on("shopping")


def test_removes_and_clears(her):
    her.tell("add milk, eggs, bread and butter to my shopping list")
    her.tell("remove milk")
    her.tell("take the eggs off my shopping list")
    assert her.on("shopping") == ["bread", "butter"] and not her.asked
    assert "isn't on" in her.tell("remove honey from my shopping list")
    her.yes = False
    her.tell("clear my shopping list")
    assert "clear your shopping list with 2 things" in her.asked[0] and her.on("shopping")
    her.yes = True
    her.tell("clear my shopping list")
    assert not her.on("shopping") and "shopping, with nothing open" in her.tell("which lists do I have?")
    her.tell("delete the shopping list")
    assert "don't have any lists" in her.tell("which lists do I have?")


def test_asks_which_one(her):
    her.tell("add red socks and blue socks to my packing list")
    assert "Which one" in her.tell("remove socks from my packing list") and len(her.on("packing")) == 2
    assert "Blue socks" in her.tell("the blue one") and her.on("packing") == ["red socks"]


def test_makes_a_list_and_asks_what_goes_on_it(her):
    assert "What goes on it" in her.tell("create a packing list")
    her.tell("socks, a towel and sunscreen")
    assert her.on("packing") == ["socks", "towel", "sunscreen"]
    her.tell("create a list called Sam's gifts")
    assert her.tell("what is the capital of France?") == "CHAT" and not her.on("sam's gifts")
    her.tell("make a new list")
    assert "books list" in her.tell("books")
    assert her.tell("never mind") == "Okay!"


def test_offers_to_add_what_is_missing(her):
    her.tell("add milk to my shopping list")
    assert "Yes" in her.tell("is milk on my shopping list?")
    assert "Should I add it" in her.tell("is honey on my shopping list?")
    her.tell("yes")
    assert her.on("shopping") == ["milk", "honey"]
    her.tell("is jam on my shopping list?")
    assert her.tell("no") == "Okay!" and len(her.on("shopping")) == 2


def test_goes_on_with_the_same_list(her):
    her.tell("add tent to my camping list")
    for said in ("and a torch", "add matches", "also add rope"):
        her.tell(said)
    assert her.on("camping") == ["tent", "torch", "matches", "rope"]
    assert her.tell("and what is the capital of France") == "CHAT" and her.tell("and then I went home") == "CHAT" and len(her.on("camping")) == 4


def test_twice_is_once(her):
    her.tell("add milk to my shopping list")
    assert "already" in her.tell("add Milk to my shopping list") and her.on("shopping") == ["milk"]
    her.tell("cross off milk")
    her.tell("add milk to my shopping list")
    assert her.on("shopping") == ["milk"] and len(her._memory.kept("item")) == 1


def test_undoes_the_last_thing(her):
    her.tell("add milk and eggs to my shopping list")
    her.tell("remove that")
    assert not her.on("shopping")


def test_the_brain_finds_a_thing_in_another_language(her, monkeypatch):
    her.tell('add "दूध" and "अंडे" to my shopping list')
    her._client = object()
    monkeypatch.setattr(her, "_ask", lambda system, text, tokens=0, quick=False: "1" if "दूध" in text else "0")
    assert "ticked" in her.tell("cross off milk") and her.on("shopping") == ["अंडे"]


def test_an_answer_in_another_language(her, monkeypatch):
    her.tell("create a packing list")
    her._client = object()
    monkeypatch.setattr(her, "_ask", lambda *a, **k: "ANSWER")
    her.tell("जूते और टोपी")
    assert her.on("packing") == ["जूते", "टोपी"]


def test_a_click_on_the_board(her):
    her.tell("add milk and eggs to my shopping list")
    kid = her._memory.kept("item")[0][0]
    her.sent.clear()
    skills.MESSAGES["tick_item"](her, {"id": kid, "done": True})
    assert her.on("shopping") == ["eggs"] and her.board()["quiet"] and her.board()["items"][1]["done"]
    for bad in ({}, {"id": "1"}, {"id": True, "done": True}, {"id": 999, "done": True}, {"id": [1]}, {"id": 999, "list": "shopping"}):
        skills.MESSAGES["tick_item"](her, bad)
    assert her.on("shopping") == ["eggs"]


# ── Notes ─────────────────────────────────────────────────
def test_notes(her):
    assert "no notes yet" in her.tell("read my notes")
    assert "Noted" in her.tell("take a note: the code for the gate is green")
    her.tell("note down Sara likes tulips")
    assert "write down" in her.tell("take a note")
    her.tell("the bus stop moved, it is now in front of the bakery")
    assert [n[2] for n in keeping.notes(her)] == ["The code for the gate is green", "Sara likes tulips", "The bus stop moved, it is now in front of the bakery"]
    assert "3 notes" in her.tell("read my notes") and her.board()["title"] == "Notes"
    assert "gate is green" in her.tell("find my note about the gate")
    her.tell("delete that note")
    assert "gate" in her.asked[0] and len(keeping.notes(her)) == 2
    assert "no note about" in her.tell("find my note about the dentist")
    her.yes = False
    her.tell("delete all my notes")
    assert len(keeping.notes(her)) == 2
    her.yes = True
    her.tell("delete all my notes")
    assert not keeping.notes(her)


def test_days_in_words():
    import datetime
    now = datetime.datetime(2026, 5, 20, 12)
    assert [keeping.day_of((now - datetime.timedelta(days=d)).timestamp(), now) for d in (0, 1, 3, 30, 400)] == ["today", "yesterday", "on Sunday", "on 20 April", "on 15 April 2025"]


# ── With a broken memory, and on the way through the engine ──
def test_a_broken_memory_says_so_and_the_rest_goes_on(her):
    her._memory._conn.close()
    assert "memory file" in her.tell("add milk to my shopping list") and her.tell("tell me a joke") == "CHAT"
    her._memory._conn = __import__("sqlite3").connect(":memory:")


def test_clear_orders_need_no_translation(her, monkeypatch):
    her._client = object()
    monkeypatch.setattr(her, "_think", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(her, "_ask", lambda *a, **k: 1 / 0)
    for said in ("add chutney and biryani masala to my shopping list", "remember that Zoya loves karaoke", "take a note: Bhaji Karahi Nihari"):
        assert "list" in her.tell(said) or "remember" in her.tell(said) or "Noted" in her.tell(said)


def test_the_settings_page_shows_what_she_keeps(her):
    import settings
    got = []
    ask = lambda **msg: settings.message(her, msg, got.append)  # noqa: E731
    her.tell("remember that I'm allergic to nuts")
    her.tell("add milk to my groceries")
    ask(type="remember", kind="item", name="Groceries", text="bread")
    ask(type="memory")
    assert got[-1]["facts"][0]["text"] == "I'm allergic to nuts" and [(li["name"], [i["text"] for i in li["items"]]) for li in got[-1]["lists"]] == [("shopping", ["milk", "bread"])]
    ask(type="forget", kind="fact", id=got[-1]["facts"][0]["id"])
    ask(type="forget", kind="item", all=True, name="shopping")
    assert "nuts" not in her._prompt() and "Nothing yet" in her.tell("what do you know about me?") and "empty" in her.tell("what's on my shopping list?")


# ── Routines ──────────────────────────────────────────────
@pytest.fixture
def busy_bee(her, monkeypatch):
    """her.did: the orders that a routine gave, in this order"""
    her.did = []
    real = her._carry_out
    monkeypatch.setattr(her, "_carry_out", lambda m: (her.did.append(m), real(m))[1])
    monkeypatch.setattr(her, "_reply_aside", lambda text: None)
    monkeypatch.setattr(angel, "find_installed", lambda name, again=True: "")
    return her


@pytest.mark.parametrize("said, name, steps", [
    ("when I say study time, open Notepad, play lofi and start a focus of 25 minutes", "study time", ["open Notepad", "play lofi", "start a focus of 25 minutes"]),
    ("Whenever I say movie night, turn off the lights and then open Netflix.", "movie night", ["turn off the lights", "open Netflix"]),
    ("when I say movie night turn off the lights and open Netflix", "movie night", ["turn off the lights", "open Netflix"]),
    ("create a routine called good night: pause the music, turn on dark mode and lock the computer", "good night", ["pause the music", "turn on dark mode", "lock the computer"]),
    ('make a routine named "deep work": open {0}, type hello, mom and dad'.format("Notepad"), "deep work", ["open Notepad and type hello, mom and dad"]),
    ('when I say "पढ़ाई का समय", open notepad and play lofi', "पढ़ाई का समय", ["open notepad", "play lofi"]),
    ("when I say letter, open Notepad and type hello and press enter", "letter", ["open Notepad and type hello and press enter"])])
def test_makes_a_routine(busy_bee, said, name, steps):
    assert "Done!" in busy_bee.tell(said)
    assert [(r[1], r[2].split("\n")) for r in busy_bee._memory.kept("routine")] == [(name, steps)]


@pytest.mark.parametrize("said", [
    "when I say hello you never answer", "if I say hello, what do you say?", "when I say I love you I mean it", "my morning routine is long", "what's a good morning routine?", "make me a workout routine", "create a skincare routine for me",
    "routine work is boring", "when I say something, listen", "I have a routine", "how do I build a routine?", "run the program", "study time", "good night story"])
def test_makes_no_routine(busy_bee, said):
    busy_bee.tell(said)
    assert not busy_bee._memory.kept("routine") and not any(kind == "board" for kind, _ in busy_bee.sent)


@pytest.mark.parametrize("name", ["open youtube", "stop", "volume up", "yes", "what's 2 plus 2", "read my notes", "take a screenshot", "hide", "remind me at 5 to eat"])
def test_a_name_that_means_something_else(busy_bee, name):
    said = busy_bee.tell(f'when I say "{name}", play lofi')
    assert "another name" in said and not busy_bee._memory.kept("routine")


def test_runs_all_steps_one_after_another(busy_bee):
    busy_bee.tell("when I say study time, open Notepad, play lofi, say good luck and add tea to my shopping list")
    assert "all done" in busy_bee.tell("Study time!")
    assert busy_bee.did[-3:] == ["open Notepad", "play lofi on youtube", "add tea to my shopping list"] and busy_bee.on("shopping") == ["tea"]
    assert busy_bee.spoken == ["good luck", "Study time: all done!"]                 # no "Opening Notepad" in between
    board = busy_bee.board()
    assert board["state"] == "Done" and [i["mark"] for i in board["items"]] == ["ok"] * 4 and board["corner"]
    for said in ("run study time", "start my study time routine", "run the routine study time", "study time please", "it's study time"):
        busy_bee.did.clear()
        busy_bee.tell(said)
        assert "open Notepad" in busy_bee.did, said


def test_a_broken_step_is_told(busy_bee, monkeypatch):
    monkeypatch.setattr(busy_bee, "_handle_pc_command", lambda m: "[gesture:sad] I can't find Slack." if "slack" in m.lower() else "Okay")
    busy_bee.tell("when I say work mode, open Slack and open Notepad")
    said = busy_bee.tell("work mode")
    assert "didn't work: open Slack" in said and [i["mark"] for i in busy_bee.board()["items"]] == ["not", "ok"]


def test_stop_ends_the_whole_routine(busy_bee, monkeypatch):
    def pc(m):
        if "slack" in m:
            busy_bee._busy.acquire(blocking=False)
            busy_bee.send_message("stop")
        return "Okay"
    monkeypatch.setattr(busy_bee, "_handle_pc_command", pc)
    busy_bee.tell("when I say work mode, open notepad, open slack, wait 5 minutes, open chrome")
    busy_bee.tell("work mode")
    assert busy_bee.did[-1] == "open slack" and busy_bee.board()["state"] == "Stopped" and not skills.busy(busy_bee)
    busy_bee._cancelled = False


def test_routines_in_routines_but_not_in_circles(busy_bee):
    busy_bee.tell("when I say one time, open notepad and open chrome")
    busy_bee.tell("when I say two time, say hi and run one time")
    assert "all done" in busy_bee.tell("two time") and busy_bee.did[-2:] == ["open notepad", "open chrome"]
    assert "can't start itself" in busy_bee.tell("add two time to one time")
    busy_bee._memory.keep("routine", "run two time", "one time")                       # written in the settings window
    assert "circles" in busy_bee.tell("two time") and not skills.busy(busy_bee)


def test_changes_a_routine(busy_bee):
    busy_bee.tell("when I say study time, open Notepad and play lofi")
    assert "1 routine: study time" in busy_bee.tell("which routines do I have?")
    assert "open Notepad and play lofi" in busy_bee.tell("what does study time do?")
    busy_bee.tell("add close Chrome to study time")
    busy_bee.tell("remove play lofi from study time")
    assert busy_bee._memory.kept("routine")[0][2] == "open Notepad\nclose Chrome"
    busy_bee.yes = False
    busy_bee.tell("when I say study time, open Slack")
    busy_bee.tell("delete the routine study time")
    assert len(busy_bee.asked) == 1 and len(busy_bee._memory.kept("routine")) == 1
    busy_bee.yes = True
    busy_bee.tell("delete my study time routine")
    assert not busy_bee._memory.kept("routine")


def test_asks_for_the_steps(busy_bee):
    assert "What should I do" in busy_bee.tell("create a routine called deep work")
    busy_bee.tell("open Notepad and then mute")
    assert busy_bee._memory.kept("routine")[0][2] == "open Notepad\nmute"
    busy_bee.tell("create a routine called tea time")
    assert busy_bee.tell("what is the capital of France?") == "CHAT" and len(busy_bee._memory.kept("routine")) == 1


def test_a_routine_at_a_time(busy_bee, monkeypatch):
    assert "every weekday at 8 am" in busy_bee.tell("every weekday at 8 run my good morning routine")
    busy_bee.tell("when I say study time, open Notepad")
    assert "every day at 5 pm" in busy_bee.tell("run study time every day at 5 pm")
    assert sorted((t.label, t.repeat) for t in busy_bee._reminders.pending()) == [("run the routine good morning", "weekdays"), ("run the routine study time", "daily")]
    busy_bee.tell("delete the routine study time")
    assert [t.label for t in busy_bee._reminders.pending()] == ["run the routine good morning"]


@pytest.mark.parametrize("there", [True, False])
def test_a_planned_routine_waits_for_the_user_and_asks(busy_bee, monkeypatch, there):
    import routines
    busy_bee.tell("when I say study time, open Notepad")
    monkeypatch.setattr(routines, "CHECK", 0.01)
    monkeypatch.setattr(routines, "away", lambda e, seen=[]: not there and (seen.append(1) or len(seen) < 3))
    done = __import__("threading").Event()
    monkeypatch.setattr(busy_bee, "_send_thread", lambda m: (busy_bee._process(m), done.set()))
    busy_bee.sent.clear(), busy_bee.asked.clear()
    assert busy_bee._reminders.special("run the routine study time") is True and done.wait(5)
    assert busy_bee.asked == ([] if there else ["start your routine study time now"]) and busy_bee.did[-1] == "open Notepad"
    assert busy_bee._reminders.special("drink water") is False


# ── Timers, stopwatch, focus ──────────────────────────────
@pytest.fixture
def clock(monkeypatch):
    """clock[0] is the time for clocks.py; only the test moves it"""
    import clocks
    now = [time.time()]
    monkeypatch.setattr(clocks, "time", __import__("types").SimpleNamespace(time=lambda: now[0], sleep=lambda s: time.sleep(0.002)))
    return now


@pytest.mark.parametrize("said, seconds, label", [
    ("set a timer for twenty five minutes", 1500, "time's up"), ("set a timer for 2 minutes and 30 seconds", 150, "time's up"), ("set a timer for a minute and a half", 90, "time's up"), ("set a timer for two and a half minutes", 150, "time's up"),
    ("set a pasta timer for 10 minutes", 600, "pasta timer"), ("start an egg timer for 6 minutes", 360, "egg timer"), ("set a timer called tea for 3 minutes", 180, "tea timer"), ("remind me in an hour and a half to stretch", 5400, "stretch"),
    ("set a timer for quarter of an hour", 900, "time's up"), ("set a timer for thirty-five seconds", 35, "time's up"), ("remind me in ten minutes to check the timer", 600, "check the timer")])
def test_length_and_name_of_a_timer(said, seconds, label):
    assert angel.AngelReminders().plan(said) == (seconds, label, "")


def left(minutes: int, said: str) -> bool:
    """A slow computer needs some seconds between two questions"""
    return bool(re.search(rf"\b(?:{minutes} minutes(?! and)|{minutes - 1} minutes and \d+ seconds?)", said))


def test_a_timer(her):
    assert "No timer" in her.tell("how long is left on my timer?")
    assert "how long" in her.tell("set a timer")
    assert "10 minutes" in her.tell("ten minutes")
    for said in ("how long is left on my timer?", "how much time is left?", "How long left?", "check the timer"):
        assert left(10, her.tell(said)), said
    her.tell("remind me tomorrow at 5 pm to call mom")                               # a reminder is no timer
    assert left(15, her.tell("add five minutes to the timer")) and left(14, her.tell("take a minute off the timer"))
    assert "Paused" in her.tell("pause the timer") and len(her._reminders.pending()) == 1
    assert left(14, her.tell("continue the timer")) and len(her._reminders.pending()) == 2
    her.tell("stop the timer")
    assert [t.label for t in her._reminders.pending()] == ["call mom"]


def test_two_timers(her):
    her.tell("set a pasta timer for 10 minutes")
    her.tell("set a timer for 20 minutes")
    assert "2 timers" in her.tell("how long left?") and left(10, her.tell("how long is left on the pasta timer?"))
    assert "Which one" in her.tell("stop the timer") and len(her._reminders.pending()) == 2
    her.tell("cancel the pasta timer")
    assert len(her._reminders.pending()) == 1
    assert [c["label"] for kind, d in her.sent if kind == "clock" for c in d["clocks"]][-1:] == ["Timer"]


def test_snooze(her):
    assert her.tell("snooze") == "CHAT"
    her._reminders.special("drink water")
    assert "10 minutes: drink water" in her.tell("snooze for 10 minutes") and her._reminders.pending()[0].label == "drink water"


@pytest.mark.parametrize("said", ["how long is the movie?", "how long have you been awake?", "time", "now", "continue", "again", "add 5 minutes", "10 more minutes", "stop", "focus on your work", "what is a stopwatch?", "I can't focus today", "stop it",
                                  "how much time do cats sleep?", "how long is a pomodoro?", "is the break over in the movie?", "I'm back", "make me a stopwatch app"])
def test_not_about_time(her, said):
    said = her.tell(said)
    assert said in ("CHAT", "PC", "make") and not her._reminders.pending() and not skills.clocks_now(her)


def test_the_stopwatch(her, clock):
    assert "Go" in her.tell("start a stopwatch")
    clock[0] += 83
    assert her.tell("how long now?") == "1 minute and 23 seconds so far."
    clock[0] += 60
    assert "2 minutes and 23 seconds" in her.tell("stop") and not skills.clocks_now(her)
    clock[0] += 500
    assert "2 minutes and 23 seconds" in her.tell("what does the stopwatch say?")
    her.tell("start the stopwatch")
    assert "since" in skills.clocks_now(her)[0]


def until(what):
    end = time.time() + 5
    while not what() and time.time() < end:
        time.sleep(0.005)
    assert what()


def test_focus(her, clock):
    said = []
    her._speak_surely = said.append
    assert "25 minutes of focus" in her.tell("focus for 25 minutes") and skills.quiet(her)
    clock[0] += 600
    assert "15 minutes left" in her.tell("how long left?")
    clock[0] += 900.5
    until(lambda: said)
    assert "25 minutes of focus done" in said[0] and "25 minutes today" in said[0] and not skills.quiet(her) and not skills.clocks_now(her)
    assert "25 minutes" in her.tell("how long did I focus today?")


def test_pomodoro_with_breaks(her, clock):
    said = []
    her._speak_surely = said.append
    assert "4 rounds" in her.tell("start a pomodoro (4 rounds)")
    her.tell("start a pomodoro with 2 rounds")
    assert len(her._memory.kept("focus")) <= 1
    clock[0] += 1501
    until(lambda: len(said) == 1)
    assert "break for 5 minutes" in said[0] and not skills.quiet(her) and "break goes on" in her.tell("how long left?")
    clock[0] += 301
    until(lambda: len(said) == 2)
    assert "Round 2 of 2" in said[1] and skills.quiet(her)
    clock[0] += 1501
    until(lambda: len(said) == 3)
    assert "50 minutes" in said[2]


def test_focus_pauses_grows_and_stops(her, clock):
    her.tell("start a focus of 50 minutes")
    clock[0] += 600
    her.tell("pause the focus")
    clock[0] += 5000
    assert "40 minutes left" in her.tell("continue")
    assert "45 minutes" in her.tell("add 5 minutes")
    clock[0] += 300
    assert "15 minutes today" in her.tell("stop the focus") and not skills.clocks_now(her)


def test_no_remarks_of_her_own_while_the_user_works(her, monkeypatch):
    remarks = []
    her._chatty, her._last_seen, her._last_spoke = True, 0, 0
    monkeypatch.setattr(her, "_user_idle", lambda: 1)
    monkeypatch.setattr(her, "_locked", lambda: False)
    monkeypatch.setattr(her, "_full_screen", lambda: False)
    monkeypatch.setattr(her, "_reply_aside", remarks.append)
    rounds = []

    def sleep(seconds):
        rounds.append(1)
        if len(rounds) == 3:
            assert not remarks
            her.tell("stop the focus")
        if len(rounds) == 5:
            raise StopIteration
    her.tell("focus for 25 minutes")
    monkeypatch.setattr(angel, "time", __import__("types").SimpleNamespace(time=time.time, sleep=sleep))
    her._last_seen = 0
    with pytest.raises(StopIteration):
        her._last_seen = her._last_spoke = -1e9
        her._keep_company()
    assert remarks


# ── The day, and the little helpers ───────────────────────
def test_the_day(her, monkeypatch):
    monkeypatch.setattr(angel.controls, "weather_line", lambda e: "")
    assert "all yours" in her.tell("what's my day like?")
    her.tell("add call the bank, wash the car, pay the rent, water the plants and mop the floor to my to-do list")
    for i, what in enumerate(("call mom", "stretch", "eat", "lock the door")):
        her._reminders.schedule(60 + i, what, her._emit, her._speak_surely, her._memory)
    late = __import__("datetime").datetime.now().hour == 23 and __import__("datetime").datetime.now().minute > 55
    monkeypatch.setattr(angel.controls, "weather_line", lambda e: "It's 21 degrees and sunny in Paris.", raising=False)
    for said in ("what's my day like?", "good morning briefing", "Give me my morning briefing", "what do I have to do today?", "brief me"):
        text = her.tell(said)
        assert "sunny in Paris" in text and "call the bank, wash the car, pay the rent and 2 more" in text and (late or "4 reminders: call mom at" in text), said
        assert len(text.split()) < 60                                                # less than 20 seconds
    assert any("id" in i for i in her.board()["items"])
    monkeypatch.setattr(angel.controls, "weather_line", lambda e: 1 / 0)
    assert "to-do list" in her.tell("what's my day like?") and "Paris" not in her.tell("what do I have tomorrow?")


@pytest.mark.parametrize("hour", range(24))
def test_the_day_at_every_hour(her, monkeypatch, hour):
    import day, soul
    part = "night" if hour < 5 or hour >= 22 else "morning" if hour < 12 else "day" if hour < 17 else "evening"
    assert soul.part_of_day(hour) == part and part in day._NICE and soul.line("hello_" + part)
    monkeypatch.setattr(soul, "part_of_day", lambda *a: part)
    her.tell("add call the bank to my to-do list")
    text = her.tell("what's my day like?")
    assert "call the bank" in text and any(nice in text for nice in day._NICE[part])


def test_chance(her):
    import re
    assert her.tell("flip a coin") in ("Heads!", "Tails!") and her.tell("heads or tails?") in ("Heads!", "Tails!")
    for _ in range(20):
        a, b, both = map(int, re.findall(r"\d+", her.tell("roll 2d6")))
        assert a + b == both and 1 <= a <= 6 and 1 <= b <= 6
        assert 5 <= int(re.findall(r"\d+", her.tell("give me a random number between 5 and 10"))[0]) <= 10
    assert her.tell("choose between pizza and pasta").removeprefix("Hmm... ") in ("pizza!", "pasta!")
    assert her.tell("pick one: tea, coffee or fish and chips").removeprefix("Hmm... ") in ("tea!", "coffee!", "fish and chips!")
    her.tell("add Heat to my movies list")
    assert "Heat" in her.tell("pick something from my movies list")


def test_a_password_is_never_spoken_or_kept(her, monkeypatch):
    import little
    copied = []
    monkeypatch.setattr(little, "copy", lambda text: copied.append(text) or True)
    her.tell("make me a safe password with 20 characters")
    word = copied[0]
    assert len(word) == 20 and her.board()["items"][0]["text"] == word and her.board()["secret"]
    assert word not in str(her.spoken) and word not in str(her._memory.load_recent(50)) and word not in str([d for k, d in her.sent if k == "message"])
    monkeypatch.setattr(little, "copy", lambda text: False)
    assert "from the board" in her.tell("generate a password")
    her._mate = None
    assert "threw" in her.tell("generate a password") and not her.board()
    many = [little.new_password() for _ in range(300)]
    assert len(set(many)) == 300 and all(any(c.isdigit() for c in w) and any(c.isupper() for c in w) and any(c.islower() for c in w) and any(not c.isalnum() for c in w) for w in many)


def test_dates(her):
    import datetime
    import little
    day = datetime.date(2026, 12, 25)
    until = lambda text: little.days_until(text, day)  # noqa: E731
    assert until("how many days until 14 February?") == "51 days until 14 February. It's a Sunday."
    assert until("How many days till Christmas") == "[gesture:excited] That's today!" and "7 weeks and 2 days" in until("how many weeks until February 14th")
    assert "tomorrow" in until("days until 26 december") and "431 days" in until("how many days until 29 february") and "calendar" in until("how many days until 31 february") and "3 days until Monday" in until("how long until monday")
    assert until("how many days until my birthday") is None and until("how long until the movie") is None
    tell = lambda text: next(little.date_in(None, p.fullmatch(text), day) for p, do in little.ORDERS if do is little.date_in)  # noqa: E731
    assert tell("tell me the date in 3 weeks") == "3 weeks from now is Friday, 15 January 2027." and "25 October" in tell("what was the date 2 months ago") and "28 February 2027" not in tell("what day is it in 100 days")
    assert tell("what's the date in 2 months") == "2 months from now is Thursday, 25 February 2027."
    assert her.tell("count down from five") == "5, 4, 3, 2, 1... go!"


@pytest.mark.parametrize("said", ["number", "pick up the phone", "choose a color", "pick the lock", "decide what to wear", "what's a strong password?", "make me a password app", "change my password", "roll the window down", "what's the date?", "I flipped a coin",
                                  "what day is it?", "count the words on this page", "my day was long", "how was your day?", "what's on today at the cinema?", "is it a good day to run?", "what number am I thinking of?", "random facts about cats", "tell me about today's news",
                                  "I have two dogs", "good night", "the coin fell down"])
def test_no_little_helper(her, said):
    text = her.tell(said)
    assert (text in ("CHAT", "PC", "hands", "make") or said in ("what's the date?", "what day is it?") and text.startswith("It's ")) and not her.board()


def test_every_example_in_the_help_is_understood(her, monkeypatch):
    import json
    import little
    monkeypatch.setattr(little, "copy", lambda text: True)
    monkeypatch.setattr(angel, "find_installed", lambda name, again=True: "")
    with open(os.path.join(os.path.dirname(keeping.__file__), "web", "help.json"), encoding="utf-8") as f:
        groups = {g["title"]: g["things"] for g in json.load(f)["groups"]}
    for title in ("Remembering things for you", "Routines", "Your day and your time", "Little helpers"):
        for thing in groups[title]:
            for said in thing["say"]:
                assert her.tell(said) not in ("CHAT", "PC", "hands", "make", ""), said


def test_a_correction_in_another_language(her, monkeypatch):
    her.tell("remember that my sister is a doctor")
    her.tell("remember that my locker number is 12")
    her._client = object()
    monkeypatch.setattr(her, "_ask", lambda system, text, *a, **k: "2" if text.endswith("ab 14 hai") else "0")
    assert "changed that" in her.tell('remember that "mera locker number ab 14 hai"') and her.facts() == ["My sister is a doctor", "Mera locker number ab 14 hai"]
    her.tell('remember that "meri billi ka naam Mia hai"')
    assert len(her.facts()) == 3
    her.tell("forget what I said about everything")
    assert "3 things" in her.asked[0] and not her.facts()


def test_a_routine_asked_for_in_another_language(busy_bee, monkeypatch):
    busy_bee.tell('when I say "पढ़ाई का समय", open notepad and open chrome')
    busy_bee.did.clear()
    assert "all done" in busy_bee.tell("पढ़ाई का समय") and busy_bee.did == ["open notepad", "open chrome"]
    monkeypatch.setattr(busy_bee, "_in_english", lambda m: 'run "पढ़ाई का समय"' if "शुरू" in m else m)
    assert "all done" in busy_bee.tell("पढ़ाई का समय शुरू करो")


def test_the_waiting_line_goes_away_after_a_question(her, monkeypatch):
    sent = []
    monkeypatch.setattr(her, "_emit", lambda kind, data=None: sent.append(kind))
    monkeypatch.setattr(her, "_say_aside", lambda text: None)
    threading.Timer(0.15, lambda: (setattr(her, "_answer", "yes"), her._answered.set())).start()
    assert type(her)._confirm(her, "Really?") and sent[-2:] == ["hand_free", "confirm_done"]


def test_a_list_called_something(her):
    assert "One and two are on your numbers list" in her.tell("add one and two to my list called numbers")
    assert "party things list" in her.tell("add soap to a list called party things")
    assert "2 things" in her.tell("what's on my list called numbers?")
    assert keeping.tidy("add a song called list to my playlist") == "add a song called list to my playlist"


def test_the_same_plan_only_once(busy_bee):
    assert "I'll start good morning" in busy_bee.tell("every weekday at 8 run my good morning routine")
    assert "planned already" in busy_bee.tell("run my good morning routine every weekday at 8")
    assert len(busy_bee._reminders.pending()) == 1
    assert "I'll start good morning" in busy_bee.tell("every weekday at 9 run my good morning routine")


def test_a_planned_routine_waits_for_the_user(busy_bee, monkeypatch):
    import routines
    sent, gone = [], [True, True, False]
    monkeypatch.setattr(routines, "CHECK", 0.01)
    monkeypatch.setattr(routines, "away", lambda a: gone.pop(0) if gone else False)
    monkeypatch.setattr(busy_bee, "_send_thread", sent.append)

    def plan(name):
        routines.due(busy_bee, name)
        for t in threading.enumerate():
            if t is not threading.current_thread() and t.name.endswith("(wait)"):
                t.join(5)
    plan("good morning")
    assert sent == ["run the routine good morning"] and routines.state(busy_bee).late == "good morning"         # she asks first
    plan("good morning")
    assert len(sent) == 2 and not routines.state(busy_bee).late
    plan("deleted long ago")
    assert len(sent) == 2


@pytest.mark.parametrize("said", ["hide the list", "close the list", "hide my shopping list", "put the list away", "close the board", "hide my notes"])
def test_puts_the_board_away(her, said):
    her.tell("add milk and eggs to my shopping list")
    her.tell("what's on my shopping list?")
    assert "away" in her.tell(said) and her.board()["kind"] == "none"
    assert her.on("shopping") == ["milk", "eggs"]                       # nothing is deleted
