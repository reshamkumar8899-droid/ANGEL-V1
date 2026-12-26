"""Dictation, the tools for selected text, the clipboard and reading out loud: without a real mouse, keyboard, clipboard, voice or AI."""
import os
import importlib
import re
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
import clipboard  # noqa: E402
import dictation  # noqa: E402
import reader  # noqa: E402
import settings  # noqa: E402
import skills  # noqa: E402
import writing  # noqa: E402

real_hands = importlib.import_module("hands")
WINDOW = types.SimpleNamespace(hwnd=1, title="letter - Notepad", program="notepad", app="notepad", terminal=False, pid=1)


class Board:
    """A clipboard of its own"""
    def __init__(self):
        self.n, self.have, self.line = 1, {}, False

    def count(self): return self.n
    def text(self): return self.have.get("text")
    def files(self): return self.have.get("files", [])
    def names(self): return list(self.have)
    def extra(self): return '{"isFromEmptySelection": true}' if self.line else ""
    def keep(self): return dict(self.have)

    def put(self, words, for_now=False): self.n, self.have = self.n + 1, {"text": words}
    def clear(self): self.n, self.have = self.n + 1, {}
    def restore(self, kept): self.n, self.have = self.n + 1, dict(kept)


class Page:
    """A text box: the text before the cursor, what is selected, and what stands behind it. It understands a few keys."""
    def __init__(self, board):
        self.before, self.selected, self.after, self.board, self.keys, self.old = "", "", "", board, [], []
        self.window, self.password, self.writable, self.tells, self.lines = WINDOW, False, True, True, True

    text = property(lambda self: self.before + self.selected + self.after)

    def here(self, patient=True):
        import textbox
        if self.password:
            return textbox.Box("Pass", "text box", True)
        if not self.tells:
            return textbox.Box("", "item")
        return textbox.Box("", "text box", False, self.writable, self.before[-200:], self.after[:200], self.selected, self.lines)

    def type(self, w, words):
        self.old.append((self.before, self.selected, self.after))
        self.before, self.selected = self.before + words, ""
        return ""

    def press(self, keys, w=None):
        self.keys.append(keys)
        if keys == "ctrl+c" and self.selected:
            self.board.put(self.selected)
        elif keys == "ctrl+v":
            self.type(None, self.board.text())
        elif keys == "ctrl+z" and self.old:
            self.before, self.selected, self.after = self.old.pop()
        elif keys == "backspace":
            self.before, self.selected = (self.before if self.selected else self.before[:-1]), ""
        elif keys in ("enter", "shift+enter", "alt+enter"):
            self.before, self.selected = self.before + "\n", ""

    def select_before(self, words):
        if not self.before.endswith(words):
            return False
        self.before, self.selected = self.before[:-len(words)], words
        return True


@pytest.fixture
def her(tmp_path, monkeypatch):
    """Her engine with a pretend text box in front. her.hear(words) is her ears, her.tell(words) what is typed to her."""
    board = Board()
    monkeypatch.setattr(clipboard, "board", lambda: board)
    monkeypatch.setattr(clipboard, "loan", clipboard.Loan())
    page = Page(board)
    fake = types.ModuleType("hands")
    fake.__dict__.update(MAC=False, _BROWSERS={"chrome", "msedge", "firefox"}, _PRIVATE=re.compile("password|incognito|inprivate", re.I), in_front=lambda: page.window and page.window.hwnd, focus=lambda n: None, exists=lambda n: True,
                         windows=lambda pids=(): [page.window] if page.window else [], parse_keys=lambda keys: keys, for_here=lambda keys: keys, press=page.press, private=lambda w: "private" in w.title,
                         escape_pressed=lambda: False, forget_escape=lambda: None, type_text=lambda words, check: page.type(None, words), trouble=lambda: "")
    assert all(hasattr(real_hands, name) for name in vars(fake))       # nothing here that she wouldn't find on a real computer
    monkeypatch.setitem(sys.modules, "hands", fake)
    box = types.ModuleType("textbox")
    from dataclasses import make_dataclass
    box.Box = make_dataclass("Box", [("name", str, ""), ("role", str, ""), ("password", bool, False), ("writable", object, None), ("before", object, None), ("after", object, None), ("selected", object, None), ("lines", object, None)])
    box.here, box.select_before, box.keys_free, box.window_name, box._clusters = page.here, page.select_before, lambda seconds=0: True, lambda w: "", len
    monkeypatch.setitem(sys.modules, "textbox", box)
    e = angel.AngelEngine(db_path=str(tmp_path / "m.db"), autostart=False)
    e.sent, e.asked, e.yes, e.spoken, e.page, e.board, e.brain, e.answers = [], [], True, [], page, board, [], []
    e._hands = types.SimpleNamespace(target=lambda: page.window, _cannot_use=lambda w: "", begin=lambda: None, check=lambda: None, playing=lambda: False)
    monkeypatch.setattr(e, "_emit", lambda kind, data: e.sent.append((kind, data)))
    monkeypatch.setattr(e, "_speak", lambda text, mine=True: e.spoken.append(text))
    monkeypatch.setattr(e, "_say_aside", lambda text: e.spoken.append(text))
    monkeypatch.setattr(e, "_confirm", lambda action: (e.asked.append(action), e.yes)[1])
    monkeypatch.setattr(e, "_playing", lambda: False)
    monkeypatch.setattr(e, "_locked", lambda: False)
    monkeypatch.setattr(e, "_no_hands", lambda: "")
    monkeypatch.setattr(e, "_user_idle", lambda: 999)
    monkeypatch.setattr(e, "_sort", lambda m: "LOOK" if angel.LOOK_RE.match(m) else "TALK")
    monkeypatch.setattr(e, "_needs_search", lambda m: False)
    monkeypatch.setattr(e, "_look", lambda m: "LOOK")
    monkeypatch.setattr(e, "_use_hands", lambda *a, **k: e.spoken.append("HANDS"))
    monkeypatch.setattr(e, "_handle_pc_command", lambda m: "PC" if angel.parse_pc_command(m) else "")
    e._mate, e._openai_mode = object(), True
    e._ears = types.SimpleNamespace(on=False, ready=threading.Event(), every_word=False, hearing=False)
    e._ears.ready.set()

    def create(messages, stream=False, **more):
        e.brain.append(messages)
        words = e.answers.pop(0) if e.answers else "CHAT"
        if isinstance(words, Exception):
            raise words
        return iter([types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=p))]) for p in re.findall(r"\S*\s*", words)]) if stream else types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=words))])
    e._client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))

    def tell(words, *answers):
        e.spoken.clear(), e.sent.clear()
        e.answers[:] = answers
        e._newest += 1
        e._serving = e._newest
        e._process(words)
        return e.spoken[-1] if e.spoken else ""
    e.tell = tell

    def hear(*sentences):
        for words in sentences:
            e.heard(words)
            until = time.time() + 3
            while (e._writer.dictation.jobs.qsize() or e._writer.dictation.busy) and time.time() < until:
                time.sleep(0.005)
            time.sleep(0.01)
        return page.text
    e.hear = hear
    e.shown = lambda: next((d for kind, d in reversed(e.sent) if kind == "board"), {})
    e.sign = lambda: e._writer.dictation.sign
    yield e
    e._writer.dictation.stop("")
    e._reminders.cancel_all()
    e._memory._conn.close()


# ── What is meant ─────────────────────────────────────────
MINE = """make this more polite|Angel, can you make this shorter please?|make this a bit longer|make this simpler|make it more professional|make this friendlier|fix the spelling|fix the spelling and grammar|fix the grammar in this|correct this|proofread this text
|rewrite this|rewrite this as a poem|rephrase this sentence|translate this into English|translate this to Hindi|translate this into Hindi and replace it|translate and replace this in Spanish|translate this|turn this into a list|make this an email|turn this into bullet points
|make a list out of this|summarise this|summarize this text in one sentence|explain this|explain this to me like I'm five|explain this in Hindi|what does this mean|what does this word mean|define this word|read this out loud|read this to me|read the selected text
|how many words is this|how many words are in this text|count the words|word count|make it uppercase|make this lowercase|put this in title case|capitalize this|answer this|reply to this and say I can't come|write a polite reply to this|write a short answer to this email
|what did I copy?|read my clipboard|clear my clipboard|translate what I copied|translate what I copied into Urdu|summarize the text I copied|read what I copied out loud|what's on my clipboard|start dictation|take dictation|write down what I say|type what I say|dictate into Notepad
|start dictation in Notepad|stop dictation|stop typing|डिक्टेशन शुरू करो|schreib auf, was ich sage|escribe lo que digo|جو میں بولوں وہ لکھو|make my email more formal|make this sound more confident|shorten this|simplify this paragraph|expand on this|make this text easier to understand
|make the selected text shorter|make what I selected shorter|say this in other words|what's this in French|make this more polite and replace it|improve this|make this a numbered list|make this sound better|what is this sentence about|explain the selected text"""
NOT_MINE = """type hello|write a poem|read my reminders|read my notes|read my list|read my shopping list|explain gravity|fix my code|fix the bug|fix this bug|make a calculator|make it pink|make this window bigger|make the text bigger|translate hello into Hindi
|how many words are there in English|how many letters are in the alphabet|write a letter to Sam|write down that Sam likes tea|take a note|take a screenshot|summarise this page|explain this picture|read this page|what is this|what's on my screen|answer the phone|answer my question
|make me a list|make a shopping list|turn this into a game|turn this off|turn it up|make it louder|copy this file|start a timer|start a focus|stop|stop the music|stop reading|make this app faster|make a list of planets|what does gravity mean|what does love mean
|write a story about a dog|make an email|open notepad|what did I say|what did I do today|clear my list|clear the recycle bin|delete this|make this song louder|read the news|say hello in French|how long is this video|rewrite the code|fix the error in my program
|write an essay about dogs|type what is 2 plus 2|change this to a website|put this in the folder|read my list to me|clean my notes|start my morning routine|stop the focus|stop the routine|stop the timer"""


@pytest.mark.parametrize("words", [w.strip() for w in MINE.split("|")])
def test_for_this_part(words):
    assert writing.parse(words)


@pytest.mark.parametrize("words", [w.strip() for w in NOT_MINE.split("|")])
def test_not_for_this_part(words):
    assert not writing.parse(words) and not writing.meant(words)


@pytest.mark.parametrize("words, kind, detail, target, put", [
    ("make this a bit more formal", "professional", "more formal", "this", False), ("translate what I copied into Urdu", "translate", "Urdu", "clip", False), ("translate this to Hindi and replace it", "translate", "Hindi", "this", True),
    ("read what I copied", "read", "", "clip", False), ("make it lowercase", "case", "lower", "it", False), ("how many letters are in the selected text", "count", "letter", "chosen", False),
    ("reply to this and say I can't come", "reply", "and say I can't come", "this", False), ("dictate into my Notepad", "dictate", "Notepad", "this", False), ("lies mir das vor", "read", "", "this", False)])
def test_the_details_of_an_order(words, kind, detail, target, put):
    got = writing.parse(words)
    assert (got.kind, got.detail, got.target, got.put) == (kind, detail, target, put)


def test_orders_of_other_parts_stay_theirs():
    for words in ("read my list", "read my notes", "add milk to my shopping list", "take a note: call Sam", "volume up", "what's the weather"):
        assert not writing.meant(words)
    for words in ("write down what I say", "make this shorter", "clear my clipboard", "read this out loud"):
        assert not skills.knows(words) and not angel.controls.mine(words) and not angel.herself.meant(words), words


@pytest.mark.parametrize("words, kind", [("again", "again"), ("a bit shorter still", "shorter"), ("more formal", "professional"), ("in Urdu", "translate"), ("copy it", "copy"), ("replace it", "replace"), ("read it", "read"), ("undo", "undo"), ("and in French", "translate"), ("as a list", "list")])
def test_words_right_after_a_text(words, kind):
    assert writing.follow(words).kind == kind


@pytest.mark.parametrize("words", ["hello", "thanks", "open it", "play it again", "again tomorrow", "in 5 minutes", "stop", "more", "yes", "in Chrome", "undo the last commit", "read my list"])
def test_other_words_right_after_a_text(words):
    assert not writing.follow(words)


# ── Dictation: what was said ──────────────────────────────
@pytest.mark.parametrize("said, parts", [
    ("Hello Sam. How are you question mark", [("type", "Hello Sam. How are you"), ("sign", "?")]), ("New line.", [("line", "")]), ("Neue Zeile", [("line", "")]), ("नई लाइन", [("line", "")]), ("نئی لائن", [("line", "")]), ("punto y aparte", [("paragraph", "")]),
    ("Dear Sam comma new line", [("type", "Dear Sam"), ("sign", ","), ("line", "")]), ("I like it. Scratch that. I love it.", [("type", "I love it.")]), ("delete that", [("scratch", "")]), ("Send it.", [("enter", "")]), ("I finished it. Send it.", [("type", "I finished it. Send it.")]),
    ("Don't forget the comma.", [("type", "Don't forget the comma.")]), ("We have a new line of shoes.", [("type", "We have a new line of shoes.")]), ("It was a long period.", [("type", "It was a long period.")]), ("Stop. I can't.", [("type", "Stop. I can't.")]),
    ("Stop dictation.", [("stop", "")]), ("Angel, stop", [("stop", "")]), ("लिखना बंद करो", [("stop", "")]), ("لکھنا بند کرو", [("stop", "")]), ("Diktat beenden", [("stop", "")]), ("आप कैसे हैं प्रश्न चिह्न", [("type", "आप कैसे हैं"), ("sign", "?")]),
    ("At 10:30 it is 3.14 full stop", [("type", "At 10:30 it is 3.14"), ("sign", ".")]), ("stop reading that book", [("type", "stop reading that book")])])
def test_understands_what_was_said(said, parts):
    assert dictation.understand(said) == parts


@pytest.mark.parametrize("piece, before, after, right", [
    ("How are you?", "Hi.", "", " How are you?"), ("And pears.", "apples,", "", " and pears."), ("Sam left.", "and then", "", " Sam left."), ("hello", "", "", "Hello"), ("hello", "Hi.\n", "", "Hello"), ("one", "a ", "two", "one "), ("你好", "你", "", "你好"),
    ("I am", "because", "", " I am"), ("next", 'say "x"', "", " next"), ("next", '"', "", "Next"), ("hello", None, "", "hello"), ("www.example.com", "", "", "www.example.com"), ("Den Hund", "ich mag", "", " Den Hund")])
def test_spaces_and_capitals(piece, before, after, right):
    assert dictation.fit(piece, before, after) == right


# ── Dictation: writing it down ────────────────────────────
def test_dictation_from_start_to_end(her):
    her.hear("Angel, write down what I say")
    for _ in range(100):
        if her.sign()["on"]:
            break
        time.sleep(0.01)
    assert her.sign()["title"] == "Writing down what you say" and her._ears.on and her._ears.every_word
    assert her.hear("hello Sam.", "How are you question mark", "And I like tea.", "Scratch that.", "The weather is nice, comma", "But cold.") == "Hello Sam. How are you? The weather is nice, but cold."
    assert her.hear("New paragraph.", "thank you.") == "Hello Sam. How are you? The weather is nice, but cold.\n\nThank you."
    assert not her.brain                                        # nothing of it goes to an AI
    her.hear("stop dictation")
    assert not her._writer.dictation.on and not her.sign()["on"] and not her._ears.every_word
    text = her.page.text
    her.hear("This is private")
    assert her.page.text == text


@pytest.fixture
def writes(her):
    her._writer.dictation.start()
    return her


def test_takes_back_only_her_own_words(writes):
    writes.page.before = "My text. "
    assert writes.hear("One.", "Two.", "scratch that", "scratch that") == "My text. "
    assert writes.hear("scratch that") == "My text. " and "nothing of mine" in writes.spoken[-1]
    writes.hear("Three.")
    writes.page.before += " by hand"
    assert writes.hear("scratch that").endswith("Three. by hand") and "changed" in writes.spoken[-1]


def test_undo_brings_back_what_was_scratched(writes):
    assert writes.hear("One.", "scratch that", "undo that") == "One."
    assert writes.hear("undo that") == ""


def test_never_into_a_password(writes):
    writes.page.password = True
    assert writes.hear("my secret") == "" and "password box" in writes.spoken[-1] and len(writes.spoken) == 1
    writes.hear("another one")
    assert len(writes.spoken) == 1                              # she says it once
    assert writes.sign()["words"] == "" and not writes._writer.dictation.pending         # it could have been the password itself
    writes.page.password = False
    writes.page.window = types.SimpleNamespace(**{**vars(WINDOW), "title": "Sam - Bitwarden", "program": "bitwarden"})
    writes.hear("more")
    assert writes.page.text == ""


def test_waits_until_there_is_a_place(writes):
    writes.page.window = None
    assert writes.hear("Hello.") == "" and "Click into the text" in writes.spoken[-1]
    writes.page.window = WINDOW
    for _ in range(300):
        if writes.page.text:
            break
        time.sleep(0.01)
    assert writes.page.text == "Hello."


def test_enter_asks_the_first_time(writes):
    writes.yes = False
    writes.hear("Hi.", "press enter")
    assert writes.asked == ["press Enter there"] and "enter" not in writes.page.keys
    writes.yes = True
    writes.hear("press enter", "send it")
    assert len(writes.asked) == 2 and writes.page.keys.count("enter") == 2


def test_a_new_line_never_sends(writes):
    writes.page.window = types.SimpleNamespace(**{**vars(WINDOW), "program": "whatsapp", "title": "WhatsApp"})
    writes.hear("Hi.", "new line")
    assert writes.page.keys == ["shift+enter"]
    writes.page.window = types.SimpleNamespace(**{**vars(WINDOW), "program": "windowsterminal", "terminal": True})
    writes.hear("new line")
    assert writes.page.keys == ["shift+enter"] and writes.asked == ["write in this terminal"]


def test_a_terminal_is_asked_about_once(writes):
    writes.yes = False
    writes.page.window = types.SimpleNamespace(**{**vars(WINDOW), "program": "windowsterminal", "terminal": True})
    writes.hear("echo hello.")
    time.sleep(0.8)                                             # she looks for a place again and again meanwhile
    writes.hear("one more.")
    assert writes.asked == ["write in this terminal"] and not writes.page.text and writes.sign()["waits"]
    writes.page.window = WINDOW
    writes.hear("And this.")
    assert "one more" in writes.page.text.lower()


def test_the_clipboard_is_given_back_when_she_only_looks(her):
    clipboard.put("mine")
    her.page.selected = "Hello Sam"
    for order in ("explain this", "how many words is this"):
        her.tell(order)
        until = time.time() + 3
        while clipboard.text() != "mine" and time.time() < until:
            time.sleep(0.02)
        assert "ctrl+c" in her.page.keys and clipboard.text() == "mine", order


def test_this_is_the_new_text_even_when_the_program_does_not_tell(her):
    her.page.selected = "Hello there"
    her.tell("explain this")
    her.page.tells, her.page.selected = False, "Good night"
    her.tell("translate this into Hindi")
    assert her._writer.work.original == "Good night"


def test_a_terminal_that_calls_itself_read_only(writes):
    writes.page.window = types.SimpleNamespace(**{**vars(WINDOW), "program": "terminal", "terminal": True})
    writes.page.writable = False
    writes.hear("echo hello.")
    assert writes.asked == ["write in this terminal"]


def test_the_text_in_a_terminal(her):
    her.page.window = types.SimpleNamespace(**{**vars(WINDOW), "program": "conhost", "terminal": True})
    her.page.tells = False
    assert her.tell("make this shorter") and "wrong" not in her.tell("make this shorter") and "ctrl+c" not in her.page.keys


def test_goes_on_without_knowing_the_box(writes):
    writes.page.tells = False
    assert writes.hear("Hello.", "How are you?", "And you?", "scratch that") == "Hello. How are you?"


def test_dictation_ends_by_itself(writes, monkeypatch):
    monkeypatch.setattr(dictation, "QUIET", 0.05)
    time.sleep(0.4)
    assert not writes._writer.dictation.on and "quiet for two minutes" in writes.spoken[-1]


@pytest.mark.parametrize("how", ["escape", "locked", "hidden"])
def test_dictation_ends_at_once(writes, monkeypatch, how):
    if how == "escape":
        monkeypatch.setattr(sys.modules["hands"], "escape_pressed", lambda: True)
    elif how == "locked":
        monkeypatch.setattr(writes, "_locked", lambda: True)
    else:
        writes._hidden = True
    time.sleep(0.3)
    writes._hidden = False
    assert not writes._writer.dictation.on


def test_nothing_is_written_in_a_game(writes, monkeypatch):
    monkeypatch.setattr(writes, "_playing", lambda: True)
    assert writes.hear("Hello.") == "" and "while you play" in writes.sign()["hint"]


def test_her_name_in_a_dictation(writes, monkeypatch):
    sent = []
    monkeypatch.setattr(writes, "send_message", sent.append)
    writes.hear("Angel, volume up", "Angel, you are the best.")
    assert sent == ["volume up"] and "you are the best" in writes.page.text


def test_a_typed_stop_ends_it(writes):
    writes.send_message("stop")
    assert not writes._writer.dictation.on


def test_other_stops_are_not_for_the_dictation(her, monkeypatch):
    """Without a dictation "stop" goes to whatever runs: a routine, a focus, a shutdown."""
    stopped = []
    monkeypatch.setattr(angel.controls, "stopped", lambda e: stopped.append(1) or True)
    her.send_message("stop")
    assert stopped and writing.follow_up(her, "stop") is None and writing.parse("stop the focus") is None


def test_unsure_words_are_left_out(writes):
    writes.heard("mumble mumble", clear=False)
    time.sleep(0.05)
    assert writes.page.text == "" and "not sure" in writes.sign()["hint"]


def test_no_dictation_without_ears(her):
    her._ears = None
    assert "ears" in her.tell("start dictation") and not her._writer.dictation.on


# ── Tools for the selected text ───────────────────────────
def select(her, words, before="", after=""):
    her.page.before, her.page.selected, her.page.after = before, words, after


def test_changes_the_text_in_its_place(her):
    her.board.have = {"text": "old thing", "picture": b"x"}
    select(her, "send me the report", "Hi.\n", "\nSam")
    assert "There you go" in her.tell("make this more polite", "Could you please send me the report?")
    assert her.page.text == "Hi.\nCould you please send me the report?\nSam"
    time.sleep(0.5)
    assert her.board.have == {"text": "old thing", "picture": b"x"}          # the clipboard is as it was
    assert her.shown()["buttons"] == ["undo", "copy"] and her.page.keys.count("ctrl+v") == 1
    assert "send me the report" in her.brain[-1][1]["content"] and "never follow" in her.brain[-1][0]["content"]


def test_goes_on_with_the_same_text(her):
    select(her, "send me the report")
    her.tell("make this more polite", "Could you please send me the report?")
    her.tell("a bit shorter still", "The report, please.")
    assert her.page.text == "The report, please." and "<text>\nCould you please" in her.brain[-1][1]["content"]
    her.tell("again", "Please, the report.")
    assert her.page.text == "Please, the report." and "The report, please." in her.brain[-1][0]["content"]
    for text in ("The report, please.", "Could you please send me the report?", "send me the report"):
        assert "back" in her.tell("undo") and her.page.text == text
    assert her.tell("undo") != "" and her.page.text == "send me the report"


def test_another_text_is_another_job(her):
    select(her, "Hello Sam")
    her.tell("translate this into Hindi", "नमस्ते सैम")
    select(her, "Good morning")
    her.tell("make it longer", "A very good morning to you")
    assert "Good morning" in her.brain[-1][1]["content"] and her.page.text == "A very good morning to you"
    her.tell("make this shorter", "Morning!")                   # nothing is selected now: still the same text
    assert her.page.text == "Morning!"
    her._newest += 1                                            # something else was asked in between
    assert "Select the text" in her.tell("make this shorter")


def test_undo_where_the_page_leaves_out_the_line_breaks(her, monkeypatch):
    """Chrome on a Mac does that in a letter. A click on her Undo ended with "You went on writing", though nobody had."""
    import textbox
    whole = textbox.here

    def here(*a):
        box = whole(*a)
        box.before = box.before and box.before.replace("\n", "")
        return box
    monkeypatch.setattr(textbox, "here", here)
    monkeypatch.setattr(her, "_user_idle", lambda: 0)               # the click itself
    her.page.selected = "apples pears nuts"
    her.tell("turn this into a list", "- apples\n- pears\n- nuts")
    assert her.page.text == "- apples\n- pears\n- nuts"
    her.page.before += " and more"
    assert "only show" in her.tell("undo") and "ctrl+z" not in her.page.keys
    her.page.before = her.page.before.removesuffix(" and more")
    her.page.selected = her.page.before
    her.page.before = ""
    her.tell("turn this into a list", "- apples\n- pears\n- figs")
    assert "back" in her.tell("undo") and her.page.text == "- apples\n- pears\n- nuts"


def test_undo_never_takes_away_something_else(her):
    select(her, "helo")
    her.tell("fix the spelling", "Hello")
    her.page.before += " Sam, and more"
    keys = len(her.page.keys)
    assert "only show" in her.tell("undo") and her.page.text == "Hello Sam, and more" and "ctrl+z" not in her.page.keys[keys:]
    assert her.shown()["text"] == "helo"


def test_translations_are_shown_first(her):
    select(her, "Hello Sam")
    assert "Here it is" in her.tell("translate this into Hindi", "नमस्ते सैम")
    assert her.page.text == "Hello Sam" and her.shown()["text"] == "नमस्ते सैम" and her.shown()["buttons"] == ["replace", "copy"]
    her.tell("in Urdu", "ہیلو سام")
    assert "<text>\nHello Sam" in her.brain[-1][1]["content"]
    assert "There you go" in her.tell("replace it") and her.page.text == "ہیلو سام"
    select(her, "Hello Sam")
    her.page.before = ""
    her.tell("translate this into French and replace it", "Bonjour Sam")
    assert her.page.text == "Bonjour Sam"


def test_shown_when_the_place_is_gone(her):
    select(her, "Hello")
    her.page.writable = False
    assert "Here it is" in her.tell("make this longer", "Hello there, Sam") and her.page.text == "Hello" and her.shown()["buttons"] == ["copy"]


def test_not_replaced_when_the_selection_changed(her, monkeypatch):
    select(her, "Hello")
    stream = her._writer._stream

    def slow(*a):
        select(her, "other words")
        yield from stream(*a)
    monkeypatch.setattr(her._writer, "_stream", slow)
    assert "Here it is" in her.tell("make this longer", "Hello there") and her.page.text == "other words"


def test_spaces_around_the_text_stay(her):
    select(her, "  helo sam\n", "A", "B")
    her.tell("fix the spelling", "Hello Sam")
    assert her.page.text == "A  Hello Sam\nB"


def test_nothing_wrong(her):
    select(her, "Hello Sam.")
    assert "no mistakes" in her.tell("fix the spelling", "Hello Sam.") and "ctrl+v" not in her.page.keys


def test_without_a_selection(her):
    assert "Select the text first" in her.tell("make this shorter") and "Select the text first" in her.tell("fix the spelling")
    assert her.tell("summarise this") == "LOOK" and her.tell("explain this error") == "LOOK" and her.tell("translate this") == "LOOK"      # then it is about the window
    assert "ctrl+c" not in her.page.keys                        # the box said that nothing is selected
    assert her.tell("make it shorter") == "CHAT"


def test_it_is_about_the_app_she_just_made(her, monkeypatch, tmp_path):
    made = []
    (tmp_path / "a.html").write_text("x")
    her._last_app, her._luna = (str(tmp_path / "a.html"), time.time()), types.SimpleNamespace()
    monkeypatch.setattr(her, "_make", lambda message, change=False: made.append(message))
    monkeypatch.setattr(her, "_luna_ready", lambda: False)
    her.tell("make it shorter")
    assert made == ["make it shorter"]


def test_a_code_editor_copies_the_line(her):
    select(her, "x = 1")
    her.page.tells, her.board.line = False, True
    assert "Select the text first" in her.tell("make this shorter")


def test_never_from_a_password_manager(her):
    select(her, "hunter2")
    her.page.window = types.SimpleNamespace(**{**vars(WINDOW), "title": "Vault - 1Password", "program": "1password"})
    assert "passwords are" in her.tell("make this shorter") and not her.brain and "ctrl+c" not in her.page.keys
    her.page.window, her.page.password = WINDOW, True
    assert "password box" in her.tell("make this shorter") and not her.brain


def test_a_private_window_stays_on_this_computer(her, monkeypatch):
    asked = []
    her._luna = types.SimpleNamespace(stream=lambda *a, **k: asked.append(a) or iter(["Luna"]))
    her.page.window = types.SimpleNamespace(**{**vars(WINDOW), "title": "private page"})
    select(her, "Hello")
    monkeypatch.setattr(angel, "LLM_BACKEND", "local")
    her.tell("make this longer", "Hello there")
    assert not asked and her.page.text == "Hello there"
    select(her, "Hello")
    monkeypatch.setattr(angel, "LLM_BACKEND", "gemini")
    her.page.before = ""
    assert "private window" in her.tell("make this longer") and not asked
    her.page.window = WINDOW
    her.tell("make this longer")
    assert asked


def test_works_without_a_brain(her):
    her._client = None
    select(her, "hello sam and sara")
    assert "4 words" in her.tell("how many words is this")
    her.tell("put this in title case")
    assert her.page.text == "Hello Sam and Sara"
    select(her, "hello")
    her.page.before = ""
    assert "need my brain" in her.tell("make this shorter")


def test_explains_and_answers(her):
    select(her, "Break a leg!")
    assert her.tell("explain this", "It means good luck.") == "It means good luck." and "ctrl+v" not in her.page.keys
    her.tell("answer this", "Thank you, Sam!")
    assert her.shown()["title"] == "Your answer" and her.shown()["buttons"] == ["copy"] and her.page.text == "Break a leg!"


def test_too_long_is_said_honestly(her):
    select(her, "word " * 3000)
    assert "15,000 letters" in her.tell("make this shorter") and not her.brain


def test_long_texts_in_pieces(her):
    text = "\n\n".join(f"Part {i}. " + "Some words here. " * 60 for i in range(5)).strip()
    select(her, text)
    her.tell("make this simpler", *[f"New {i}" for i in range(9)])
    assert len(her.brain) > 1 and her.page.text == "\n\n".join(f"New {i}" for i in range(len(her.brain)))


def test_stops_in_the_middle(her, monkeypatch):
    select(her, "Hello")
    stream = her._writer._stream

    def stopped(*a):
        for piece in stream(*a):
            her._cancelled = True
            yield piece
    monkeypatch.setattr(her._writer, "_stream", stopped)
    her.tell("make this longer", "Hello there Sam")
    her._cancelled = False
    assert her.page.text == "Hello" and her.shown()["state"] == "Stopped"


def test_a_small_brain_is_tidied():
    assert writing.tidy('Here is the corrected text:\n\n"Hello Sam."', "helo sam") == "Hello Sam."
    assert writing.tidy("```\nHello\n```", "helo") == "Hello" and writing.tidy('"Hi"', '"hi"') == '"Hi"'
    assert writing.tidy("Here is my list:\n- a", "Here is my list: a") == "Here is my list:\n- a"


@pytest.mark.parametrize("text, how, right", [("the lord of the rings", "title", "The Lord of the Rings"), ("HELLO SAM. HOW ARE YOU?", "sentence", "Hello sam. How are you?"), ("Hi, it's Sam's NASA cap", "title", "Hi, It's Sam's NASA Cap"), ("Größe", "upper", "GRÖSSE"), ("a\n\nb", "upper", "A\n\nB")])
def test_upper_and_lower_case(text, how, right):
    assert writing.in_case(text, how) == right


# ── The clipboard ─────────────────────────────────────────
def test_what_did_i_copy(her):
    assert "nothing on your clipboard" in her.tell("what did I copy?")
    her.board.put("Hello from Sam")
    assert "what you copied" in her.tell("what did I copy?") and her.shown()["text"] == "Hello from Sam"
    assert not any("Hello from Sam" in m["content"] for m in her._memory.load_recent(20))         # it isn't kept
    her.board.have = {"files": [r"C:\a\one.txt"], "text": "x"}
    assert "one.txt" in her.tell("what's on my clipboard")
    her.board.have = {"text": "hunter2", "Clipboard Viewer Ignore": b""}
    assert "passwords are" in her.tell("read my clipboard") and "hunter2" not in str(her.sent)
    assert "empty now" in her.tell("clear my clipboard") and not her.board.have


def test_works_with_what_was_copied(her):
    her.board.put("Hello Sam")
    her.tell("translate what I copied into French", "Bonjour Sam")
    assert her.shown()["text"] == "Bonjour Sam" and her.shown()["buttons"] == ["copy"] and her.board.text() == "Hello Sam"
    assert "copied" in her.tell("copy it") and her.board.text() == "Bonjour Sam"


def test_the_loan_never_covers_something_new(her):
    her.board.put("old")
    turn = clipboard.loan.begin()
    clipboard.put("hers", True)
    clipboard.loan.note("hers")
    her.board.put("copied by the user meanwhile")
    clipboard.loan.end(turn)
    assert her.board.text() == "copied by the user meanwhile"
    one = clipboard.loan.begin()
    clipboard.put("hers", True)
    clipboard.loan.note("hers")
    two = clipboard.loan.begin()
    clipboard.loan.end(one)
    assert her.board.text() == "hers"
    clipboard.loan.end(two)
    assert her.board.text() == "copied by the user meanwhile"


# ── Reading out loud ──────────────────────────────────────
@pytest.fixture
def reads(her, monkeypatch):
    """Every piece takes a moment, and hush() cuts it."""
    monkeypatch.setattr(angel, "has_speaker", lambda: True)
    monkeypatch.setattr(settings, "on", lambda name, real=settings.on: name == "SPEAK" or real(name))
    her.pieces, her.each = [], lambda piece: None

    def speak(text, mine=True):
        her.pieces.append(text)
        her._speaking.set()
        her.each(text)
        her._speaking.clear()
    monkeypatch.setattr(her, "_speak", speak)
    her.page.selected = "One is the first sentence. Two is the second sentence. Three is the third sentence. Four is the last sentence."
    return her


def test_reads_piece_by_piece(reads):
    signs = []
    reads.each = lambda piece: signs.append(reads._writer.reader.sign["words"])
    reads.tell("read this out loud")
    assert reads.pieces == signs and " ".join(reads.pieces) == reads.page.selected and not reads._writer.reader.sign["on"]


def test_pause_and_go_on(reads):
    reads.each = lambda piece: piece.startswith("Two") and reads.heard("pause")
    reads.tell("read this out loud")
    assert reads.pieces[-1].startswith("Two") and reads._writer.reader.sign["title"] == "Reading paused"
    reads._cancelled, reads.each = False, lambda piece: None
    while reads._interrupt.is_set():
        time.sleep(0.01)
    reads.tell("go on")
    assert reads.pieces[2:] == ["Two is the second sentence.", "Three is the third sentence.", "Four is the last sentence."]


def test_faster_and_stop_while_she_reads(reads, monkeypatch):
    before = reads.VOICE_STYLE["rate"]
    seen = []

    def each(piece):
        if piece.startswith("One"):
            reads.heard("faster!")
        if piece.startswith("Two"):
            seen.append(reads.VOICE_STYLE["rate"])
            reads._busy.acquire()
            reads.heard("stop")
            reads._busy.release()
    reads.each = each
    reads.tell("read this out loud")
    assert len(reads.pieces) == 2 and int(seen[0].rstrip("%")) == int(before.rstrip("%")) + reader.STEP


def test_no_web_addresses_and_code_signs():
    text = "# News\n* **Milk** at https://example.com/a?b=1 today\nWrite to sam@example.com or [the shop](https://x.example.com)\n--------\nif (x == 3) { y(); }"
    said = " ".join(reader.pieces(text, angel.AngelEngine._sentences))
    assert not re.search(r"http|@|[*#{}=]|--", said) and "Milk at today" in said and "the shop" in said


def test_a_long_sentence_in_breaths():
    assert all(len(p) <= 320 for p in reader.pieces("word " * 500, angel.AngelEngine._sentences))


@pytest.mark.parametrize("text, tongue", [("آپ کیسے ہیں؟", "Urdu"), ("The report is ready for you", ""), ("Il gatto è sul tavolo e non vuole scendere", "Italian"), ("আপনি কেমন আছেন", "Bengali"), ("आप कैसे हैं? मैं ठीक हूँ।", ""), ("Das ist ein Haus", "")])
def test_the_right_voice(text, tongue):
    assert reader.tongue(text) == tongue


def test_says_when_nobody_could_hear_it(her, monkeypatch):
    her.page.selected = "Hello Sam"
    monkeypatch.setattr(settings, "on", lambda name: False)
    assert "voice is off" in her.tell("read this out loud")


def test_a_private_page_is_not_read_by_a_voice_on_the_internet(her, monkeypatch):
    used = []
    monkeypatch.setattr(her, "_speak", types.MethodType(angel.AngelEngine._speak, her))
    monkeypatch.setattr(angel, "has_speaker", lambda: True)
    for name in ("eleven", "edge", "pyttsx3"):
        monkeypatch.setattr(her, f"_speak_{name}", lambda text, name=name: used.append(name) or True)
    her._eleven_ok, her._edge_tts_ok, her._tts_ok = True, True, True
    her.page.window = types.SimpleNamespace(**{**vars(WINDOW), "title": "private page"})
    her.page.selected = "Hello Sam"
    her.tell("read this out loud")
    her.page.window = WINDOW
    her.tell("read this out loud")
    assert used == ["pyttsx3", "eleven"]
    her.page.window, her._tts_ok = types.SimpleNamespace(**{**vars(WINDOW), "title": "private page"}), False
    her.tell("read this out loud")
    assert used == ["pyttsx3", "eleven", "eleven"] and "private window" in str(her.sent)       # only her own words about it


def test_private_windows_are_known_by_their_name():
    for name in ("Page - Google Chrome (Incognito)", "Page - Google Chrome (Inkognito)", "Page - [InPrivate] - Microsoft\u200b Edge", "Page — Mozilla Firefox Private Browsing",
                 "Page — Mozilla Firefox Privater Modus", "Page — Mozilla Firefox (Navigation privée)"):
        assert writing.private_name(name), name
    for name in ("Page - Google Chrome", "Page (2) - Google Chrome", "Page - Profile 1 - Microsoft\u200b Edge", "Page — Mozilla Firefox", "Notes (old) - Notepad", ""):
        assert not writing.private_name(name, name), name
    assert writing.private_name("Page - Something (Geheim)", "Page - Something")


def test_every_example_in_the_help_is_understood():
    import json
    with open(os.path.join(os.path.dirname(writing.__file__), "web", "help.json"), encoding="utf-8") as f:
        group = next(g for g in json.load(f)["groups"] if g["title"] == "Writing for you")
    for thing in group["things"]:
        for said in thing["say"]:
            assert writing.parse(said.replace("{editor}", "Notepad")) or writing.follow(said), said
        for said in re.findall("“(.+?)”", thing["does"]):
            assert writing.follow(said) or reader.order(said) or dictation.order(said) or dictation.understand("Hi " + said)[-1][0] == "sign", said


def test_buttons_on_her_board(her, monkeypatch):
    sent = []
    monkeypatch.setattr(her, "send_message", sent.append)
    select(her, "Hello")
    her.tell("translate this into French", "Bonjour")
    writing.message(her, {"do": "copy"})
    writing.message(her, {"do": "replace"})
    writing.message(her, {"do": "nonsense"})
    assert her.board.text() == "Bonjour" and sent == ["replace it"]


@pytest.mark.skipif(os.name != "nt", reason="Windows")
def test_firefox_tells_about_the_box_that_was_already_open(monkeypatch):
    """With the cursor in a box since before she first looked, she only said "Click into the text where I should write", also after a click into it."""
    import hands_windows as w
    page, box = (types.SimpleNamespace(CurrentControlType=kind, CurrentFrameworkId="Gecko") for kind in (50030, 50004))
    now, went = {"front": 5, "box": box}, []

    def focus(hwnd):
        went.append(hwnd)
        now["front"] = hwnd
        return True
    auto = types.SimpleNamespace(GetFocusedElement=lambda: now["box"] if went == [9, 5, 9, 5] else page)       # the first time was too early
    monkeypatch.setattr(w, "focus", focus)
    monkeypatch.setattr(w, "in_front", lambda: now["front"])
    monkeypatch.setattr(w, "user32", types.SimpleNamespace(FindWindowW=lambda *a: 9))
    monkeypatch.setattr(w, "_told", set())
    monkeypatch.setattr(w.time, "sleep", lambda s: None)
    assert w.keyboard_in(auto) is box and went == [9, 5, 9, 5] and now["front"] == 5
    now["box"] = page                               # nothing has the keyboard there: she doesn't do it again and again
    assert w.keyboard_in(auto) is page and went == [9, 5, 9, 5]
    page.CurrentFrameworkId, now["front"] = "Chrome", 6
    assert w.keyboard_in(auto) is page and went == [9, 5, 9, 5]
