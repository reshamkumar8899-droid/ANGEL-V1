"""Where her hands can't work at all (a part for them is missing), the tests that need them are skipped, and Angel herself must be fine without them."""
import os
import sys
import types

import pytest

for name, usual in (("CALL_ME", "Daddy"), ("CHATTY", "on"), ("SPEAK", "on"), ("LISTEN", "on"), ("SIZE", "Medium"), ("PLACE", ""), ("DEGREES", "Auto")):      # not what somebody chose on this computer
    os.environ[name] = usual
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
def no_game_in_front(monkeypatch):
    """Somebody may be playing on this computer while the tests run. A test about games says so itself."""
    if "angel" in sys.modules:
        monkeypatch.setattr(sys.modules["angel"].AngelEngine, "_in_game", lambda self: False)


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
