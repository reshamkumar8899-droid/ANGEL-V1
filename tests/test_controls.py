"""Orders for the computer itself: which sentences are for controls.py, and what happens then. Nothing here touches the real computer (see conftest.py)."""
import datetime
import os
import time
import types

import pytest

import angel
import clock
import controls
import files
import hindi
import machine
import settings
import units
import weather
from test_angel import engine  # noqa: F401

NOON = datetime.datetime(2026, 12, 23, 15, 0)           # a Wednesday


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


# ── Which sentences? ──────────────────────────────────────
def at(day, hour, minute=0):
    return datetime.datetime(2026, 12, day, hour, minute)


MINE = {
    "volume 40": ("volume", "to", 40), "set the volume to 40 percent": ("volume", "to", 40), "a bit louder": ("volume", "by", 5), "half volume": ("volume", "to", 50), "full volume": ("volume", "to", 100),
    "how loud is it?": ("volume", "get"), "unmute": ("volume", "mute", False), "volume at 30%": ("volume", "to", 30), "turn the volume up to 80": ("volume", "to", 80), "make it a bit louder": ("volume", "by", 5),
    "much louder": ("volume", "by", 25), "Quieter, please.": ("volume", "by", -10), "turn it down to 20": ("volume", "to", 20), "turn it down by 10": ("volume", "by", -10), "what's the volume": ("volume", "get"),
    "volume to zero": ("volume", "to", 0), "it's too loud": ("volume", "by", -15), "mute the computer": ("volume", "mute", True), "turn off the sound": ("volume", "mute", True), "sound on": ("volume", "mute", False),
    "Hey Angel, volume fifty please": ("volume", "to", 50), "raise the volume to seventy": ("volume", "to", 70), "can you turn the volume up a lot": ("volume", "by", 25), "turn it all the way up": ("volume", "to", 100),
    "set volume to half": ("volume", "to", 50), "turn the music down to 30": ("volume", "to", 30), "lower the volume by 15": ("volume", "by", -15), "volume up": ("volume", "by", 10),
    "brightness 70": ("brightness", "to", 70), "make the screen darker": ("brightness", "by", -20), "make the screen a bit brighter": ("brightness", "by", 10), "the screen is too bright": ("brightness", "by", -20),
    "dim the screen": ("brightness", "by", -20), "full brightness": ("brightness", "to", 100), "how bright is my screen": ("brightness", "get"), "lower the brightness by 20": ("brightness", "by", -20),
    "turn on dark mode": ("dark", True), "switch to light mode": ("dark", False), "dark mode off": ("dark", False), "is dark mode on": ("dark", None), "put my computer in dark mode": ("dark", True),
    "night light on": ("night", True), "turn off night light": ("night", False), "turn off the screen": ("screen off",), "turn the monitor off": ("screen off",),
    "lock my computer": ("power", "lock", None), "lock the screen": ("power", "lock", None), "go to sleep": ("power", "sleep", None), "sleep mode": ("power", "sleep", None), "put the computer to sleep": ("power", "sleep", None),
    "shut down": ("power", "off", None), "turn off the computer": ("power", "off", None), "restart the computer": ("power", "restart", None), "log me out": ("power", "log out", None), "hibernate": ("power", "hibernate", None),
    "shut down in 30 minutes": ("power", "off", at(23, 15, 30)), "shut down at 11 pm": ("power", "off", at(23, 23)), "in 20 minutes shut down the computer": ("power", "off", at(23, 15, 20)),
    "turn off my laptop at midnight": ("power", "off", at(24, 0)), "shut down my computer tomorrow at 7 am": ("power", "off", at(24, 7)), "turn the computer off in half an hour": ("power", "off", at(23, 15, 30)),
    "cancel the shutdown": ("call off",), "don't shut down": ("call off",), "keep the computer on": ("call off",), "how long until shutdown?": ("when off",), "when will you shut down the computer": ("when off",),
    "how much battery do I have left": ("health", "battery", ""), "is my laptop charging": ("health", "battery", ""), "tell me how much battery I have left": ("health", "battery", ""), "check my battery": ("health", "battery", ""),
    "how much free space do I have": ("health", "disk", ""), "how much space is left on drive c": ("health", "disk", "c"), "how much memory is in use": ("health", "memory", ""),
    "why is my computer so slow?": ("health", "busy", ""), "which program uses the most cpu": ("health", "busy", "cpu"), "close the program that uses the most memory": ("health", "close biggest", ""),
    "how long has my computer been on": ("health", "uptime", ""), "what's my IP address": ("health", "address", ""), "what is my public ip": ("health", "public address", ""), "what's my wifi name": ("health", "wifi", ""),
    "is the internet working?": ("health", "internet", ""), "am I online": ("health", "internet", ""), "what version of windows do I have": ("health", "system", ""), "how is my computer": ("health", "all", ""),
    "how big is my downloads folder?": ("size", "downloads"), "empty the recycle bin": ("bin", "empty"), "empty the trash": ("bin", "empty"), "is the recycle bin full": ("bin", "size"), "open my downloads folder": ("folder", "downloads"),
    "what's the weather": ("weather", "weather", "", "now"), "will it rain tomorrow?": ("weather", "rain", "", (1, "")), "do I need a jacket tonight?": ("weather", "wear", "", "tonight"),
    "weather in Lahore on Friday": ("weather", "weather", "Lahore", (2, "")), "how warm is it?": ("weather", "warm", "", "now"), "tell me what the weather is like": ("weather", "weather", "", "now"),
    "can you tell me if it will rain tomorrow": ("weather", "rain", "", (1, "")), "my city is Lahore": ("city", "Lahore"), "tomorrow's weather": ("weather", "weather", "", (1, "")),
    "what time is it": ("clock", "now", ""), "do you know what time it is": ("clock", "now", ""), "what's the date": ("clock", "date"), "what day is 14 February": ("clock", "day", datetime.date(2027, 2, 14), False),
    "what time is it in Tokyo": ("clock", "now", "tokyo"), "when is sunset?": ("clock", "sun", "set", "today", ""), "how long until 6 pm?": ("clock", "until", at(23, 18), "6 pm"),
    "show the temperature in celsius": ("degrees", "C"), "switch to fahrenheit": ("degrees", "F"),
    "how many days until christmas": ("clock", "days", datetime.date(2026, 12, 25), "christmas"),
    "how much is 20 miles in km": ("count", "unit", 20, "miles", "km"), "350 F in celsius": ("count", "unit", 350, "f", "celsius"), "2 cups in ml": ("count", "unit", 2, "cups", "ml"),
    "20 dollars in rupees": ("count", "money", 20, "dollars", "rupees"), "how many rupees are 100 euros": ("count", "money", 100, "euros", "rupees"), "15% tip on 84": ("count", "tip", 15, 84),
    "set the volume to 30 and the brightness to 50": ("both", [("volume", "to", 30), ("brightness", "to", 50)]), "volume 20 and lock my computer": ("both", [("volume", "to", 20), ("power", "lock", None)]),
}


@pytest.mark.parametrize("said, want", MINE.items())
def test_mine(said, want):
    assert controls.parse(said) == want and controls.mine(said)


@pytest.mark.parametrize("said, want", {
    "find my resume": dict(words=["resume"], open=False, sure=False), "find the pdf about taxes": dict(words=["taxes"], one="PDF", sure=True), "open the latest download": dict(newest=True, folder="downloads", open=True),
    "open the photo from yesterday": dict(one="picture", open=True, since=at(22, 0).timestamp(), until=at(23, 0).timestamp()), "where did I save budget.xlsx?": dict(exact="budget.xlsx", open=False),
    "open budget dot xlsx": dict(exact="budget.xlsx", open=True), "open my last screenshot": dict(one="screenshot", newest=True), "find the file called Meeting Notes": dict(words=["Meeting", "Notes"], one="file"),
    "open my homework folder": dict(words=["homework"], one="folder", open=True), "find a pdf about birds on my computer": dict(words=["birds"], one="PDF"), "find the presentation called whales and open it": dict(words=["whales"], open=True),
    "open the installer I downloaded": dict(one="installer", newest=True, folder="downloads"), "find all my pdfs from 2024": dict(one="PDF", since=datetime.datetime(2024, 1, 1).timestamp()),
    "find the documents from last week": dict(one="document", since=at(14, 0).timestamp(), until=at(21, 0).timestamp()), "find Rechnung.pdf": dict(exact="Rechnung.pdf"),
}.items())
def test_files_wanted(said, want):
    kind, found = controls.parse(said)
    assert kind == "find" and {k: getattr(found, k) for k in want} == want


NOT_MINE = """volume of a sphere|the weather in my heart|sleep well|restart the song|lock the phone screen in the video|find out who won|open the second tab|it's 5 feet away|what's the weather like on Mars|talk louder|speak up
your voice is too quiet|speak quieter|restart|log out|sign out of google|log out of youtube|restart yourself|restart the video|restart the game|close the tab|make it darker|make it brighter|make it red|make the button brighter|a bright idea
the future is bright|brightness of the sun|how bright is the sun|how loud is a jet engine|mute the tab|mute the mic|mute my microphone|mute Sam|make a dark mode button|add dark mode to it|write a story about dark mode|what is dark mode
lock the door|how do I lock my computer|how do I shut down my computer|should I shut down my computer|I shut down my computer|my computer shut down yesterday|did my computer restart|don't sleep|I want to sleep|I can't sleep
I go to sleep now|good night|how did you sleep|wake up|turn off the light|turn off the tv|turn off notifications|turn it off|shut up|shut the door|what is a battery|how do batteries work|how much battery does my phone have
I have no memory of that|how much memory does a human have|memory game|why are you so slow|why is the sky blue|why is my car so slow|what's a good laptop|what's my name|what is an ip address|who made the internet|how is your computer
how are you|how's your day|open my notes app|find my phone|open the door|find a good restaurant|find me a picture of a cat|find youtube videos about cats|open the picture in paint|find the word hello on this page|open file explorer
open the photo|open my email|find my keys|where are you|where is Paris|show me how to draw|open a new document|empty the list|empty my shopping list|how big is the sun|how big is an elephant|time flies|what time is the game
what time does the shop close|what's the time complexity of quicksort|when is your birthday|I have a date tonight|two cups of tea|I ran 5 miles|he is 6 feet tall|I owe you 20 dollars|tip of the day|give me a tip|how much is an iphone
how much do you love me|how many people live in India|set a timer for 10 minutes|remind me at 6 pm to call mom|play music|play the weather song|turn up|turn around|volume 2 of the book|open volume 3|read volume 2|sound of music|music 2000
open settings|screen time|take a screenshot|what's on my screen|read the screen|clean my screen|write a letter about the shutdown|government shutdown|when does the government shutdown end|cancel my subscription|cancel the timer
cancel the meeting at 5|stop the music|stop|I'm cold|are you cold|is it hot in the oven|is it|check this out|check my spelling|the screen went dark|a dark and stormy night|how full is the glass|the battery of the car is dead
charge my phone|my city is beautiful|I moved to a new house|I love this weather|write a poem about the weather|how hot is the sun|is it cold in here|under the weather|it's raining men|weather balloon|is it clear
what is the forecast for bitcoin|what about you|open it|the second one|number two|yes|no|Lahore|open the whatsapp that is installed on my pc|find the pdf in my email and send it to Sam""".replace("\n", "|").split("|")


@pytest.mark.parametrize("said", NOT_MINE)
def test_not_mine(said):
    assert controls.parse(said) is None


def test_a_lot_of_sentences():
    assert len(MINE) >= 80 and len(NOT_MINE) >= 80


@pytest.mark.parametrize("said, order, tongue", [
    ("volume 40 kar do", "set the volume to 40", ""), ("आवाज़ कम करो", "volume down", "Hindi"), ("آواز بڑھا دو", "volume up", "Urdu"), ("وولیوم 30 کر دو", "set the volume to 30", "Urdu"),
    ("volume pachas kar do", "set the volume to 50", ""), ("कंप्यूटर बंद कर दो", "shut down the computer", "Hindi"), ("30 minute baad computer band kar do", "shut down in 30 minutes", ""), ("computer band mat karo", "don't shut down", ""),
    ("کتنے بجے ہیں", "what time is it", "Urdu"), ("aaj kya tareekh hai", "what's the date", ""), ("आज मौसम कैसा है", "what's the weather", "Hindi"), ("kal barish hogi", "will it rain tomorrow", ""),
    ("Lahore ka mausam kaisa hai", "weather in Lahore", ""), ("कराची का मौसम कैसा है", "weather in कराची", "Hindi"), ("بیٹری کتنی باقی ہے", "how much battery is left", "Urdu"), ("computer slow kyun hai", "why is my computer so slow", ""),
    ("لیپ ٹاپ لاک کر دو", "lock my computer", "Urdu"), ("recycle bin khali karo", "empty the recycle bin", ""), ("screen ki brightness kam karo", "brightness down", "")])
def test_hindi_and_urdu_need_no_brain(said, order, tongue):
    assert hindi.order(said) == (order, tongue) and controls.parse(order)


@pytest.mark.parametrize("said", ["kaam karo", "band karo", "gaana band karo", "youtube band karo", "tum kaisi ho", "mere dil ka mausam kaisa hai", "light band karo", "kam karo", "main theek hoon", "volume of a sphere", "computer kya hai",
                                  "कल मिलते हैं", "volume up", "the weather", "कंप्यूटर क्या है", "volume kam mat karo"])
def test_other_hindi_goes_to_the_brain(said):
    assert hindi.order(said) == ("", "")


# ── Doing it ──────────────────────────────────────────────
@pytest.fixture
def me(engine, monkeypatch):  # noqa: F811
    """me("volume 40") -> what she says. me.did: what was done to the computer. me.yes: her questions are answered with this."""
    did, asked = [], []
    now = {"volume": 60, "muted": False, "brightness": 50, "dark": False, "place": ""}
    monkeypatch.setattr(machine, "volume", lambda: (now["volume"], now["muted"]))
    monkeypatch.setattr(machine, "brightness", lambda: now["brightness"])
    monkeypatch.setattr(machine, "dark", lambda: now["dark"])
    for name, key in (("set_volume", "volume"), ("set_muted", "muted"), ("set_brightness", "brightness"), ("set_dark", "dark")):
        monkeypatch.setattr(machine, name, lambda value, name=name, key=key: did.append((name, value)) or now.__setitem__(key, value))
    for name in ("lock", "sleep", "power", "screen_off", "empty_bin", "close_window", "show_in_folder", "stop_power"):
        monkeypatch.setattr(machine, name, lambda *a, name=name: did.append((name, *a)) or False)
    monkeypatch.setattr(machine, "asks_programs", lambda: True)
    monkeypatch.setattr(controls, "_afterwards", lambda engine, act: act())
    monkeypatch.setattr(controls.time, "sleep", lambda s: None)
    monkeypatch.setattr(settings, "value", lambda name: now["place"] if name == "PLACE" else "Auto" if name == "DEGREES" else settings.row(name).default)
    monkeypatch.setattr(settings, "change", lambda e, name, value: now.__setitem__("place", value))
    monkeypatch.setattr(engine, "_reply_aside", lambda text: asked.append(text))
    monkeypatch.setattr(engine, "_speak_surely", lambda text: None)

    def me(said):
        answer = controls.follow_up(engine, said)
        return controls.answer(engine, said) if answer is None else answer
    me.did, me.asked, me.now, me.yes, me.engine = did, asked, now, True, engine
    monkeypatch.setattr(engine, "_confirm", lambda action: asked.append(action) or me.yes)
    return me


def test_volume(me):
    assert "at 40%" in me("volume 40") and me.now["volume"] == 40
    assert "45%" in me("a bit louder")
    assert "100%" in me("volume 250") and me.now["volume"] == 100
    assert "already" in me("louder") and me.did[-1] == ("set_volume", 100)
    assert "muted" in me("mute") and me.now["muted"] and "muted" in me("how loud is it")
    assert "20%" in me("volume 20") and not me.now["muted"]            # a new volume should be heard
    me("mute")
    assert "20%" in me("unmute") and "20%" in me("what's the volume")


def test_without_a_speaker(me, monkeypatch):
    def none():
        raise machine.NoSound("I can't find a speaker on this computer")
    monkeypatch.setattr(machine, "volume", none)
    assert "can't find a speaker" in me("volume 40") and "can't find a speaker" in me("louder")

    def broken():
        raise OSError("?")
    monkeypatch.setattr(machine, "volume", broken)
    assert me("volume up") is None and "can't reach" in me("volume 40")             # "up" still works with the volume key


def test_screen(me, monkeypatch):
    assert "70%" in me("brightness 70") and "50%" in me("make the screen darker")
    me("brightness 0")
    assert me.now["brightness"] >= 1                                    # never a black screen
    assert "Dark mode is on" in me("turn on dark mode") and "already" in me("turn on dark mode") and me.now["dark"]
    monkeypatch.setattr(machine, "night_light", lambda on: False)
    monkeypatch.setattr(machine, "WINDOWS", True)
    assert "Only you" in me("night light on") and me.engine.opened == ["ms-settings:nightlight"]
    me("turn off the screen")
    assert me.did[-1] == ("screen_off",)

    def cannot():
        raise machine.Cannot("This monitor only listens to its own buttons")
    monkeypatch.setattr(machine, "brightness", cannot)
    assert "own buttons" in me("brightness 20")


@pytest.mark.parametrize("said, done", [("shut down", ("power", "off")), ("restart the computer", ("power", "restart")), ("log me out", ("power", "log out")), ("go to sleep", ("sleep", False)), ("hibernate", ("sleep", True)),
                                        ("empty the recycle bin", ("empty_bin",))])
def test_asks_before_the_computer_goes_off(me, monkeypatch, said, done):
    monkeypatch.setattr(machine, "bin_size", lambda: (3, 2048))
    me.yes = False
    assert me(said) and me.did == [] and len(me.asked) == 1
    me.yes = True
    assert me(said) and me.did == [done]


def test_locks_without_asking(me):
    assert "Locking" in me("lock my computer") and me.did == [("lock",)] and me.asked == []


def test_stop_is_a_no(me, monkeypatch):
    class Stopped(Exception):
        pass

    def stopped(action):
        raise Stopped()
    monkeypatch.setattr(me.engine, "_confirm", stopped)
    assert "leave it on" in me("shut down") and me.did == []


@pytest.fixture
def clockwork(monkeypatch, me):
    """The time only moves when the test says so: a planned shutdown waits for it."""
    moment = [NOON.timestamp()]
    monkeypatch.setattr(controls.time, "time", lambda: moment[0])
    monkeypatch.setattr(clock, "now", lambda: datetime.datetime.fromtimestamp(moment[0]))
    monkeypatch.setattr(controls.Plan, "CHECK", 0.005)

    def go(seconds, until):
        moment[0] += seconds
        end = time.perf_counter() + 5
        while not until() and time.perf_counter() < end:
            time_sleep(0.005)
        return until()
    time_sleep = __import__("threading").Event().wait
    go.pause = lambda: time_sleep(0.05)
    return go


def reminders(me):
    return [data["content"] for kind, data in me.engine.sent if kind == "reminder"]


def test_a_planned_shutdown_warns_and_happens(me, clockwork):
    assert "3:30 PM" in me("shut down in 30 minutes") and "3:30 PM" in me.asked[0]
    assert "30 minutes" in me("how long until shutdown?")
    clockwork(27 * 60, lambda: False if clockwork.pause() else True)
    assert reminders(me) == [] and me.did == []
    assert clockwork(65, lambda: reminders(me)) and "two minutes" in reminders(me)[0] and me.did == []
    assert clockwork(120, lambda: me.did) and me.did == [("power", "off")]
    assert len(reminders(me)) == 1


@pytest.mark.parametrize("word", ["stop", "cancel the shutdown", "no", "don't shut down"])
def test_a_planned_shutdown_can_be_stopped(me, clockwork, word):
    me("shut down in 30 minutes")
    clockwork(28 * 60 + 5, lambda: reminders(me))
    if word == "stop":
        me.engine.send_message("stop")
    else:
        assert "cancelled" in me(word)
    clockwork(300, lambda: False if clockwork.pause() else True)
    assert me.did == [] and "Nothing is planned" in me("how long until shutdown?")


def test_stop_and_thanks_long_before_change_nothing(me, clockwork):
    me("shut down in 30 minutes")
    assert not controls.stopped(me.engine) and controls.follow_up(me.engine, "no") is None
    clockwork(28 * 60 + 5, lambda: reminders(me))
    assert controls.follow_up(me.engine, "thanks") is None and "in 2 minutes" in me("how long until shutdown?")


def test_no_shutdown_after_a_long_sleep(me, clockwork):
    me("shut down in 30 minutes")
    assert clockwork(5 * 3600, lambda: any("asleep" in r for r in reminders(me))) and me.did == []


def test_a_new_plan_replaces_the_old_one(me, clockwork):
    me("shut down in 10 minutes")
    me("restart my pc in 2 hours")
    clockwork(11 * 60, lambda: False if clockwork.pause() else True)
    assert me.did == [] and "restart" in me("when will you restart the computer")


def test_her_questions_end_with_stop(engine, monkeypatch):  # noqa: F811
    engine._busy.acquire()
    engine._answer = "waiting"
    engine._answered.clear()
    engine._hands = types.SimpleNamespace(stopping=False)
    engine.send_message("stop")
    assert engine._answer == "no" and engine._answered.is_set()
    engine._busy.release()


# ── How is the computer? ──────────────────────────────────
GB = 1024 ** 3


@pytest.fixture
def body(monkeypatch):
    monkeypatch.setattr(machine, "WINDOWS", True)
    monkeypatch.setattr(files.os, "name", os.name)
    monkeypatch.setattr(machine, "battery", lambda: (64, False, 9000))
    monkeypatch.setattr(machine, "disks", lambda: [("C:", 100 * GB, 500 * GB)])
    monkeypatch.setattr(machine, "memory", lambda: (8 * GB, 15.8 * GB))
    monkeypatch.setattr(machine, "started", lambda: time.time() - 3 * 3600)
    monkeypatch.setattr(machine, "programs", lambda *a, **k: [{"name": "Chrome", "cpu": 41, "memory": 3 * GB, "pids": [5, 6], "system": False, "program": "chrome"},
                                                             {"name": "Notepad", "cpu": 0, "memory": GB, "pids": [7], "system": False, "program": "notepad"}])


def test_health(me, body, monkeypatch):
    assert "64%" in me("battery") and "2 hours and 30 minutes" in me("how long will my battery last")
    assert "GB free" in me("how much space is left") and "51%" in me("how much memory is in use") and "16 GB" in me("how much memory is in use")
    slow = me("why is my computer so slow?")
    assert "Chrome" in slow and "41%" in slow and slow.count(".") < 6
    assert "All good" in me("how is my computer")
    assert "3 hours" in me("how long has my computer been on")
    monkeypatch.setattr(machine, "battery", lambda: None)
    assert "no battery" in me("battery") and "battery" not in me("how is my computer")
    monkeypatch.setattr(machine, "battery", lambda: (9, False, None))
    assert "soon" in me("battery") and "charger" in me("how is my computer")


def test_internet(me, monkeypatch):
    monkeypatch.setattr(machine, "address", lambda: "192.168.1.5")
    monkeypatch.setattr(machine, "wifi", lambda: (True, "Sam's place"))
    monkeypatch.setattr(machine, "online", lambda: ("yes", 40))
    assert "works" in me("is the internet working?") and "Sam's place" in me("what's my wifi name") and "192.168.1.5" in me("what's my ip")
    monkeypatch.setattr(machine, "online", lambda: ("no", 0))
    assert "router" in me("is the internet working?")
    monkeypatch.setattr(machine, "online", lambda: ("sign in", 0))
    assert "sign in" in me("is the internet working?")
    monkeypatch.setattr(machine, "wifi", lambda: (False, ""))
    assert "isn't on Wi-Fi" in me("what's my wifi name")


def test_closes_the_biggest_program_only_when_asked(me, body, monkeypatch):
    open_now = {5, 7}
    monkeypatch.setattr(machine, "with_windows", lambda: set(open_now))
    monkeypatch.setattr(machine, "close_window", lambda name, pids: me.did.append((name, pids)) or open_now.difference_update(pids))
    me.yes = False
    assert "stays open" in me("close the program that uses the most memory") and me.did == [] and "Chrome" in me.asked[0]
    me.yes = True
    assert "Chrome is closed" in me("close the program that uses the most memory") and me.did == [("Chrome", {5})]


# ── Files ─────────────────────────────────────────────────
@pytest.fixture
def home(tmp_path, monkeypatch):
    """home("Documents/budget.xlsx", days=3) makes a file that is so old."""
    root = tmp_path / "home"
    known = {n.lower(): str(root / n) for n in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")}
    for path in known.values():
        os.makedirs(path)
    monkeypatch.setattr(machine, "folders", lambda: known)

    def make(name, days=0.0, text="x"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        then = NOON.timestamp() - days * 86400
        os.utime(path, (then, then))
        return str(path)
    return make


def test_finds_and_opens(me, home):
    resume = home("Documents/Old/Resume_Sam.pdf", 30)
    home("Documents/notes.txt")
    assert "Resume_Sam.pdf" in me("find my resume") and me.engine.opened == []
    assert "Opening" in me("yes") and me.engine.opened == [resume]
    assert "Here it is" in me("show it in the folder") and me.did == [("show_in_folder", resume)]
    assert me("yes") is None                                            # nothing is asked any more


def test_opens_one_clear_match(me, home):
    old, new, photo = home("Downloads/old.zip", 5), home("Downloads/new.zip", 0), home("Pictures/IMG_7.jpg", 0.9)
    me("open the latest download")
    me("open the photo from yesterday")
    assert me.engine.opened == [new, photo] and old
    exact = home("Documents/budget.xlsx", 9)
    home("Documents/budget old.xlsx", 1)
    me("open budget.xlsx")
    assert me.engine.opened[-1] == exact


def test_asks_which_one(me, home):
    paths = [home(f"Documents/Taxes {year}/taxes {year}.pdf", 2030 - year) for year in range(2015, 2025)]
    answer = me("open the pdf about taxes")
    assert "10 PDFs" in answer and me.engine.opened == []
    board = next(data for kind, data in me.engine.sent if kind == "board" and data.get("kind") == "found")
    assert len(board["items"]) == 6 and board["items"][0]["name"] == "taxes 2024.pdf" and "Taxes 2024" in board["items"][0]["place"]
    me("the second one")
    assert me.engine.opened == [paths[-2]]
    assert ("board", {"state": "Done"}) in me.engine.sent


@pytest.mark.parametrize("said, number", [("2", 1), ("number two", 1), ("open number 3", 2), ("the first one please", 0), ("the last one", 2), ("open the second one", 1), ("the one in Work", 2), ("the oldest", 2), ("show me the third one", 2), ("doosri wali kholo", 1), ("तीसरा", 2), ("پہلی والی کھولو", 0)])
def test_ways_to_choose(me, home, said, number):
    paths = [home("Documents/letter a.pdf", 1), home("Desktop/letter b.pdf", 2), home("Documents/Work/letter c.pdf", 3)]
    me("find the pdf called letter")
    me(said)
    assert me.engine.opened == [paths[number]]


def test_a_choice_that_is_none(me, home):
    home("Documents/letter a.pdf"), home("Documents/letter b.pdf")
    me("find the pdf called letter")
    assert "only 2" in me("number five") and me("tell me a joke") is None and me("what's the volume") == "The volume is at 60%, Daddy."
    assert "Tell me more" in me("none of them") and me("2") is None


@pytest.mark.parametrize("name", ["setup.exe", "run.bat", "tool.ps1", "game.jar", "install.sh", "thing.command", "page.hta", "App.dmg", "x.py"])
def test_programs_ask_first(me, home, name):
    path = home("Downloads/" + name)
    me.yes = False
    assert "don't touch" in me("open the latest download") and me.engine.opened == [] and name in me.asked[0]
    me.yes = True
    me("open the latest download")
    assert me.engine.opened == [path]


def test_what_is_never_found(me, home):
    home("Documents/node_modules/taxes.pdf"), home("Documents/.hidden/taxes.pdf"), home("Documents/.taxes.pdf"), home("Documents/~$taxes.pdf")
    assert "couldn't find" in me("find the pdf about taxes")
    assert me("find my taxes") is None and me("find my inner peace") is None         # maybe not about a file at all: the chat has something to say


def test_apps_stay_apps(me, home, monkeypatch):
    home("Documents/blender notes.txt")
    monkeypatch.setattr(angel, "find_installed", lambda name, again=True: "Blender" if name == "blender" else "Dolphin" if name == "file manager" else "")
    assert me("open my blender") is None and me("open the file manager") is None


def test_misspelled_names_and_folders(me, home):
    home("Documents/resume.pdf")
    assert "resume.pdf" in me("find my resumee") and "resume.pdf" in me("find my resumay") and "resume.pdf" in me("find my cv")
    home("Documents/Homework/biology.txt")
    me("open my homework folder")
    assert me.engine.opened[-1].endswith("Homework")


def test_a_search_ends_in_time(home, monkeypatch):
    for i in range(30):
        for k in range(20):
            home(f"Documents/d{i}/f{k}.txt")
    ticks = iter(range(10 ** 6))
    monkeypatch.setattr(files.time, "monotonic", lambda: next(ticks))
    hits, cut = files.search(files.Want(words=["f1"]), limit=1)
    assert cut


def test_says_when_it_was_cut(me, home, monkeypatch):
    monkeypatch.setattr(files, "search", lambda want: ([], True))
    assert "ran out of time" in me("find the pdf about taxes")


def test_folders_and_sizes(me, home):
    home("Downloads/a.bin", text="x" * 5000), home("Downloads/b/c.bin", text="x" * 5000)
    answer = me("how big is my downloads folder?")
    assert "2 files" in answer and "10 KB" in answer
    assert "empty" in me("how big is my music folder")
    me("open my downloads folder")
    assert me.engine.opened[-1].endswith("Downloads")


def test_a_closed_folder_on_a_mac(me, home, monkeypatch):
    def closed(want):
        files.walk.closed = [machine.folders()["documents"]]
        return [], False
    monkeypatch.setattr(files, "search", closed)
    monkeypatch.setattr(machine, "MAC", True)
    assert "Files and Folders" in me("find my resume")


# ── Weather ───────────────────────────────────────────────
def forecast(rain=0, high=20, code=0):
    """What open-meteo.com answers"""
    days = [datetime.date(2026, 12, 23) + datetime.timedelta(days=i) for i in range(8)]
    hours = [datetime.datetime.combine(d, datetime.time(h)) for d in days for h in range(24)]
    return {"utc_offset_seconds": 18000, "timezone": "Asia/Karachi",
            "current": {"time": "2026-12-23T15:00", "temperature_2m": high, "apparent_temperature": high, "weather_code": code, "wind_speed_10m": 9, "is_day": 1, "precipitation": 0},
            "hourly": {"time": [h.isoformat(timespec="minutes") for h in hours], "temperature_2m": [high] * len(hours), "apparent_temperature": [high] * len(hours),
                       "precipitation_probability": [rain] * len(hours), "precipitation": [0] * len(hours), "weather_code": [code] * len(hours), "wind_speed_10m": [9] * len(hours), "is_day": [1] * len(hours)},
            "daily": {"time": [d.isoformat() for d in days], "temperature_2m_max": [high] * 8, "temperature_2m_min": [high - 10] * 8, "apparent_temperature_max": [high] * 8, "apparent_temperature_min": [high - 10] * 8,
                      "weather_code": [code] * 8, "precipitation_probability_max": [rain] * 8, "precipitation_sum": [0] * 8, "wind_speed_10m_max": [9] * 8, "wind_gusts_10m_max": [12] * 8,
                      "sunrise": [f"{d}T07:00" for d in days], "sunset": [f"{d}T17:04" for d in days]}}


PLACES = {"lahore": [("Lahore", "Punjab", "Pakistan", "PK", 11000000)], "karachi": [("Karachi", "Sindh", "Pakistan", "PK", 14000000)],
          "hyderabad": [("Hyderabad", "Telangana", "India", "IN", 6800000), ("Hyderabad", "Sindh", "Pakistan", "PK", 1700000)]}


@pytest.fixture
def sky(monkeypatch):
    sky = types.SimpleNamespace(data=forecast(), asked=[], online=True)

    def fetch(url, timeout=6):
        sky.asked.append(url)
        if not sky.online:
            raise OSError("no internet")
        if "geocoding" in url:
            name = machine_name(url)
            return {"results": [dict(zip(("name", "admin1", "country", "country_code", "population"), p), latitude=31.5, longitude=74.3, timezone="Asia/Karachi") for p in PLACES.get(name, [])]}
        return sky.data
    monkeypatch.setattr(machine, "fetch", fetch)
    monkeypatch.setattr(clock, "there", lambda seconds: NOON + datetime.timedelta(seconds=seconds - 18000))        # the forecast above is for these days
    weather._kept.clear()
    return sky


def machine_name(url):
    from urllib.parse import parse_qs, urlsplit
    return parse_qs(urlsplit(url).query)["name"][0].lower()


def test_asks_for_the_city_once(me, sky):
    assert "Which city" in me("what's the weather") and sky.asked == []
    answer = me("I live in Lahore")
    assert "Lahore" in answer and "20°" in answer and me.now["place"] == "Lahore, Punjab, Pakistan"
    assert "Lahore" in me("will it rain tomorrow?") and "Which" not in me("weather")


def test_city_in_other_words(me, sky, monkeypatch):
    me("what's the weather")
    assert "volume" in me("what's the volume")                              # not an answer: something else
    monkeypatch.setattr(me.engine, "_ask", lambda *a, **k: "Karachi")
    me.engine._client = object()
    assert "Karachi" in me("well you know I moved to the big city by the sea, karachi")


def test_two_places_with_one_name(me, sky):
    me("what's the weather")
    question = me("hyderabad")
    assert "India" in question and "Pakistan" in question and me.now["place"] == ""
    assert "Hyderabad" in me("the one in Pakistan") and me.now["place"] == "Hyderabad, Sindh, Pakistan"


def test_another_place_is_not_remembered(me, sky):
    me.now["place"] = "Karachi, Sindh, Pakistan"
    assert "Lahore" in me("weather in Lahore on Friday") and me.now["place"].startswith("Karachi")
    assert "can't find" in me("what's the weather in Blubberstadt")


def test_rain_and_cold(me, sky):
    me.now["place"] = "Lahore, Punjab, Pakistan"
    sky.data = forecast(rain=90, high=6, code=63)
    weather._kept.clear()
    assert "90%" in me("will it rain tomorrow?") and "mbrella" in me("do I need an umbrella?")
    assert me("do I need a jacket tonight?").lower().count("yes") == 1


def test_no_internet_is_said_kindly(me, sky):
    me.now["place"] = "Lahore, Punjab, Pakistan"
    sky.online = False
    weather._kept.clear()
    assert "internet" in me("what's the weather in Karachi")


def test_weather_line(me, sky):
    assert controls.weather_line(me.engine) == ""                       # no city yet, and it doesn't ask
    me.now["place"] = "Lahore, Punjab, Pakistan"
    assert "Lahore" in controls.weather_line(me.engine) or "°" in controls.weather_line(me.engine)
    sky.online = False
    weather._kept.clear()
    me.now["place"] = "Karachi, Sindh, Pakistan"
    assert controls.weather_line(me.engine) == ""


def test_and_tomorrow(me, sky):
    me.now["place"] = "Lahore, Punjab, Pakistan"
    me("what's the weather")
    assert "omorrow" in me("and tomorrow?") and "Karachi" in me("what about in Karachi")


# ── Time, units, money ────────────────────────────────────
def test_time(me, sky):
    assert "3:00 PM" in me("what time is it") and "23 December" in me("what's the date") and "Sunday" in me("what day is 14 February")
    assert "Tokyo" in me("what time is it in Tokyo") and "3 hours" in me("how long until 6 pm?") and "One more sleep" not in me("how many days until christmas")
    me.now["place"] = "Lahore, Punjab, Pakistan"
    assert "5:04 PM" in me("when is sunset?")
    assert "don't know a place" in me("what time is it in Blubberstadt")


@pytest.mark.parametrize("said, want", [("how much is 20 miles in km", "32.19"), ("5 feet 7 in cm", "170.18"), ("350 F in celsius", "176.7"), ("2 cups in ml", "473"), ("15% tip on 84", "12.60"), ("convert 10 kg to pounds", "22.05"),
                                        ("what's 20% off 50", "40"), ("two hundred and fifty grams in ounces", "8.82")])
def test_units(me, said, want):
    assert want in me(said)


def test_money(me, monkeypatch):
    monkeypatch.setattr(units, "_kept", {"at": 0.0, "rates": {}, "day": ""})
    monkeypatch.setattr(machine, "country", lambda: "PK")
    monkeypatch.setattr(machine, "fetch", lambda url, timeout=6: {"result": "success", "base_code": "USD", "time_last_update_unix": NOON.timestamp(), "rates": {"USD": 1, "PKR": 280.0, "INR": 85.0, "EUR": 0.9}})
    answer = me("how much is 20 euros in dollars")
    assert "22.22" in answer and "23 December" in answer and "5,600" in me("20 dollars in pakistani rupees")
    monkeypatch.setattr(units, "_kept", {"at": 0.0, "rates": {}, "day": ""})
    monkeypatch.setattr(machine, "fetch", lambda url, timeout=6: (_ for _ in ()).throw(OSError()))
    assert "internet" in me("20 dollars in euros")


# ── In the engine ─────────────────────────────────────────
def test_the_engine_asks_controls_first(me):
    me.engine._speak = lambda text: None
    me.engine._process("volume 35")
    me.engine._process("आवाज़ 45 कर दो")
    assert [d for d in me.did if d[0] == "set_volume"] == [("set_volume", 35), ("set_volume", 45)]


def test_settings_have_the_city():
    assert settings.row("PLACE").page == "you" and settings.row("DEGREES").default == "Auto"


# ── More ways to say it (also how the brain writes orders from other languages) ──
@pytest.mark.parametrize("said, kind", [
    ("show the battery level", "health"), ("check the internet connection", "health"), ("show my IP address", "health"), ("what's my laptop's battery level", "health"), ("check how much disk space is left", "health"),
    ("why is my computer running so slowly?", "health"), ("is my computer connected to the internet", "health"), ("schedule a shutdown in 30 minutes", "power"), ("shut down my computer now", "power"),
    ("check how large the Downloads folder is", "size"), ("what's the sunset time in Karachi", "clock"), ("tell me the current time", "clock"), ("what's the time and date", "both"), ("show the weather forecast for tomorrow", "weather"),
    ("set system volume to 40%", "volume"), ("lower the volume a little", "volume"), ("set the screen brightness to 80%", "brightness"), ("put the computer in sleep mode", "power"), ("open yesterday's photo", "find"),
    ("show me today's screenshots", "find"), ("open the most recently downloaded file", "find"), ("find a file named budget", "find"), ("search my computer for budget", "find"), ("show me the pdfs in my downloads", "find")])
def test_other_words_for_it(said, kind):
    assert controls.parse(said)[0] == kind


@pytest.mark.parametrize("said", ["get the milk", "check the oven", "show me the way", "find a video called sunrise", "find the file", "schedule a meeting in 30 minutes", "sleep now, my dear", "get me the news", "show me the door",
                                  "check the program that uses the most memory in the review"])
def test_other_words_that_are_not(said):
    assert controls.parse(said) is None


def test_another_order_ends_her_question(engine, monkeypatch):  # noqa: F811
    monkeypatch.setattr(engine, "_say_aside", lambda text: None)
    engine._hands = types.SimpleNamespace(check=lambda: setattr(engine, "_newest", 2), playing=lambda: False)
    engine._newest = 1
    began = time.time()
    assert engine._confirm("shut the computer down") is False and time.time() - began < 5


def test_small_programs_with_a_window_count_too(monkeypatch):
    monkeypatch.undo()                          # the real function, with pretend programs
    some = [(i, 0, f"big{i}", 0.0, 1000 + i) for i in range(1, 20)] + [(50, 0, "small", 0.0, 1)]
    monkeypatch.setattr(machine, "_processes", lambda: some)
    monkeypatch.setattr(machine, "_name", lambda name, path: (name, False))
    assert "small" not in [p["name"] for p in machine.programs((), 0)] and "small" in [p["name"] for p in machine.programs((), 0, {50})]


@pytest.mark.parametrize("warned", [True, False])
def test_no_shutdown_when_the_lid_opens_a_minute_later(me, clockwork, warned):
    me("shut down in 30 minutes")
    if warned:
        assert clockwork(28 * 60 + 5, lambda: reminders(me))
    clockwork(31 * 60 if not warned else 3 * 60, lambda: any("asleep" in r for r in reminders(me)))
    assert "asleep" in reminders(me)[-1] and me.did == []


def test_awake_again_shortly_before_the_shutdown(me, clockwork):
    me("shut down in 30 minutes")
    assert clockwork(30 * 60 - 5, lambda: reminders(me)) and "two minutes" in reminders(me)[0]
    clockwork(60, lambda: False if clockwork.pause() else True)
    assert me.did == [] and "1 minute" in me("how long until shutdown?")
    assert clockwork(61, lambda: me.did) and me.did == [("power", "off")]
