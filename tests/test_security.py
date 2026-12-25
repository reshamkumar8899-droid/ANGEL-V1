"""What must not leave this computer, and who may tell her what to do."""
import types

import pytest

import angel
import hands
from test_angel import engine, pytestmark_hands  # noqa: F401


@pytestmark_hands
@pytest.mark.parametrize("title, app, name, hidden", [
    ("News - Google Chrome", "chrome", "News - Google Chrome (Incognito)", True),           # Chrome says it only to screen readers
    ("News - Google Chrome", "chrome", "News - Google Chrome (Inkognito)", True),
    ("News — Mozilla Firefox", "firefox", "News — Mozilla Firefox Privater Modus", True),
    ("News - Google Chrome", "chrome", "News - Google Chrome", False),
    ("All items", "1password", "", True), ("Vault", "enpass", "", True), ("Letter - Notepad", "notepad", "", False)])
def test_a_private_window_is_hidden_from_every_brain_on_the_internet(engine, monkeypatch, title, app, name, hidden):  # noqa: F811
    import textbox
    window = types.SimpleNamespace(hwnd=1, title=title, pid=1, rect=(0, 0, 500, 500), program=app, app=app, shell="", terminal=False)
    monkeypatch.setattr(textbox, "window_name", lambda w: name)
    monkeypatch.setattr(engine.hands(), "look", lambda: (window, [hands.Element("my bank", "text box", (0, 0, 50, 20), False, "hunter2")]))
    monkeypatch.setattr(engine.hands(), "others", list)
    for luna, backend, online in ((object(), "local", True), (None, "openai", True), (None, "gemini", True), (None, "local", False)):
        engine._luna = luna
        monkeypatch.setattr(angel, "LLM_BACKEND", backend)
        _, listed, screen = engine._screen()
        assert ("hunter2" in listed + screen) != (hidden and online), (luna, backend)
