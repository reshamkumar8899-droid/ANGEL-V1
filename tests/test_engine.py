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
