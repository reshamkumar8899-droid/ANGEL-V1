"""Where her hands can't work at all (a part for them is missing), the tests that need them are skipped, and Angel herself must be fine without them."""
import os
import sys
import types

import pytest

for name, usual in (("CALL_ME", "Daddy"), ("CHATTY", "on"), ("SPEAK", "on"), ("LISTEN", "on"), ("SIZE", "Medium"), ("PLACE", ""), ("DEGREES", "Auto")):      # not what somebody chose on this computer
    os.environ[name] = usual
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# The last net, below everything else: whatever a test forgets, nobody who works on this computer gets a key, a click, a message box or another clipboard from it.
FORBIDDEN = {"keybd_event", "mouse_event", "SendInput", "SetCursorPos", "SetForegroundWindow", "PostMessageW", "SendMessageW", "SendMessageTimeoutW", "OpenClipboard", "EmptyClipboard", "SetClipboardData",
             "LockWorkStation", "ExitWindowsEx", "SetSuspendState", "AbortSystemShutdownW", "SHEmptyRecycleBinW", "ShellExecuteW", "MessageBoxW"}


class Refused:
    def __init__(self, name):
        self.name = name                        # argtypes and restype can be set, as on the real one

    def __call__(self, *args):
        raise AssertionError(f"a test asked Windows for {self.name}")


def last_net():
    import ctypes
    import webbrowser
    find = ctypes.CDLL.__getitem__
    ctypes.CDLL.__getitem__ = lambda library, name: Refused(name) if name in FORBIDDEN else find(library, name)
    webbrowser.open = Refused("a web page")


last_net()
import machine  # noqa: E402
import settings  # noqa: E402


@pytest.fixture(autouse=True)
def pretend_machine(monkeypatch):
    """No test changes the computer it runs on, looks into its files or asks the internet. A test that needs one of these puts its own in place."""
    def never(name):
        def refuse(*args, **more):
            raise AssertionError(f"a test called machine.{name}{args}")
        return refuse

    def nothing(*args, **more):
        raise OSError("not in a test")
    for name in machine.CHANGES:
        monkeypatch.setattr(machine, name, never(name))
    for name in ("fetch", "volume", "brightness", "online"):
        monkeypatch.setattr(machine, name, nothing)
    monkeypatch.setattr(machine, "folders", dict)
    monkeypatch.setattr(machine, "clouds", list)
    monkeypatch.setattr(machine, "programs", lambda *a, **k: [])
    monkeypatch.setattr(machine, "country", lambda: "")
    monkeypatch.setattr(machine, "fahrenheit", lambda: False)


@pytest.fixture(scope="session")
def pretend_settings(tmp_path_factory):
    return str(tmp_path_factory.mktemp("settings") / "settings.env")


@pytest.fixture(autouse=True)
def no_real_settings(monkeypatch, pretend_settings):
    """"Lower your voice" is saved. Not in the settings of the Angel these tests lie next to."""
    monkeypatch.setattr(settings, "ENV_PATH", pretend_settings)


@pytest.fixture(autouse=True)
def own_settings(monkeypatch, tmp_path):
    """No test writes into the .env of somebody who runs the tests in the folder they use, and what one test chose doesn't stay for the next."""
    import settings
    before = dict(os.environ)
    monkeypatch.setattr(settings, "ENV_PATH", str(tmp_path / "settings.env"))
    monkeypatch.setattr(settings.starting, "KEYS", {})
    if "angel" in sys.modules:
        monkeypatch.setattr(sys.modules["angel"], "LINES_FILE", str(tmp_path / "lines_of_the_test.json"))
    yield
    os.environ.clear()
    os.environ.update(before)


@pytest.fixture(autouse=True)
def no_game_in_front(monkeypatch):
    """Somebody may be playing on this computer while the tests run. A test about games says so itself."""
    if "angel" in sys.modules:
        monkeypatch.setattr(sys.modules["angel"].AngelEngine, "_in_game", lambda self: False)


@pytest.fixture(autouse=True)
def no_real_keys_and_programs(monkeypatch):
    """A test that forgets to replace these doesn't press a key or open something for somebody who works on this computer."""
    def refuse(*args, **more):
        raise AssertionError(f"a test wanted to press or open something: {args[1:] or args}")
    if os.name == "nt":
        monkeypatch.setattr(os, "startfile", refuse)
        if "angel" in sys.modules:
            monkeypatch.setattr(sys.modules["angel"].AngelEngine, "_press", refuse)
        for name in ("hands_windows", "hands"):
            for do in ("_send", "focus", "show_desktop", "ask_to_close", "arrange", "move_mouse", "mouse_button", "wheel"):
                if hasattr(getattr(sys.modules.get(name), do, None), "__code__"):
                    monkeypatch.setattr(sys.modules[name], do, refuse)
        if "clipboard" in sys.modules:
            monkeypatch.setattr(sys.modules["clipboard"], "board", refuse)
    real = sys.modules.get("hands")
    if "writing" in sys.modules and hasattr(real, "__file__"):          # what is selected in the window in front is nobody's business. The tests of that have a pretend window
        target = sys.modules["writing"].Writer._target
        monkeypatch.setattr(sys.modules["writing"].Writer, "_target", lambda self: None if sys.modules.get("hands") is real else target(self))


@pytest.fixture(autouse=True)
def nobody_presses_escape(monkeypatch):
    """Somebody uses the computer while the tests run, and Esc stops her hands."""
    here = sys.modules.get("hands")
    if here and hasattr(here, "__file__"):
        monkeypatch.setattr(here, "escape_pressed", lambda: False)


try:
    import hands  # noqa: F401
except ImportError:
    class OnlyWindows(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            if os.path.basename(sys._getframe(1).f_code.co_filename).startswith("test_"):
                pytest.skip("no hands here")
            raise ImportError(f"hands.{name} was asked for on a computer without hands")

    sys.modules["hands"] = OnlyWindows("hands")
