"""What must not leave this computer, and who may tell her what to do."""
import os
import types

import pytest

import angel
import hands
import settings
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


def test_other_people_on_this_computer_cannot_read_keys_and_chats(tmp_path, monkeypatch):
    """The rights of the files, asked before anything is written into them"""
    done = []
    monkeypatch.setattr(settings.os, "chmod", lambda path, mode: done.append((os.path.basename(path), mode)))
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    monkeypatch.setitem(os.environ, "CALL_ME", "")
    monkeypatch.setattr(settings, "os", types.SimpleNamespace(**{**vars(os), "name": "posix"}))
    settings.save("CALL_ME", "Sam")
    angel.AngelMemory(str(tmp_path / "chats.db"))
    assert done == [(".env.new", 0o600), ("chats.db", 0o600)]


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such rights")
def test_the_files_are_really_private(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    monkeypatch.setitem(os.environ, "CALL_ME", "")
    settings.save("CALL_ME", "Sam")
    memory = angel.AngelMemory(str(tmp_path / "chats.db"))
    memory.keep("fact", "My locker is number 12")
    assert {f.name: oct(f.stat().st_mode & 0o777) for f in tmp_path.iterdir()} == {".env": "0o600", "chats.db": "0o600"}


@pytest.mark.parametrize("sign", ["\x85", "\u2028", "\x0b", "\x0c", "\x1c", "\x1e"])
def test_one_setting_stays_one_line(tmp_path, monkeypatch, sign):
    """Signs that Python counts as a new line, copied along with the name of a model from a web page"""
    from dotenv import dotenv_values
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / ".env"))
    for name in ("OPENAI_MODEL", "CALL_ME", "OPENAI_BASE_URL"):
        monkeypatch.setitem(os.environ, name, "")
    settings.save("OPENAI_MODEL", f"tiny{sign}OPENAI_BASE_URL=http://example.com")
    settings.save("CALL_ME", "Sam")
    settings.save("CALL_ME", "Sara")
    kept = dotenv_values(str(tmp_path / ".env"), interpolate=False)
    assert kept == {"OPENAI_MODEL": f"tiny{sign}OPENAI_BASE_URL=http://example.com", "CALL_ME": "Sara"}
