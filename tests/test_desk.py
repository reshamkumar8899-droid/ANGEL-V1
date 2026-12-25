"""desk.py: what Angel does on a Mac and on Linux. These run everywhere, without opening anything."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import desk  # noqa: E402

linux = pytest.mark.skipif(desk.MAC, reason="about Linux")


@pytest.fixture
def started(monkeypatch):
    got = []
    monkeypatch.setattr(desk, "_start", lambda args, **_: got.append(args))
    monkeypatch.setattr(desk.shutil, "which", lambda name: "/usr/bin/" + os.path.basename(name))
    return got


def program(folder, file, **lines):
    path = folder / file
    path.write_text("[Desktop Entry]\nType=Application\n" + "".join(f"{k}={v}\n" for k, v in lines.items()), encoding="utf-8")
    return str(path)


@linux
def test_finds_installed_programs(tmp_path):
    text = program(tmp_path, "org.gnome.gedit.desktop", Name="Text Editor", Exec="gedit %U")
    program(tmp_path, "hidden.desktop", Name="Hidden", Exec="x", NoDisplay="true")
    program(tmp_path, "empty.desktop", Name="Nothing")
    (tmp_path / "broken.desktop").write_text("not a program", encoding="utf-8")
    assert desk.installed([str(tmp_path)]) == {"text editor": text, "gedit": text}


@linux
def test_starts_a_program_without_a_shell(tmp_path, started):
    desk.launch(program(tmp_path, "a.desktop", Name="A", Exec='env X=1 "/opt/my app/run" --name "a;rm -rf b" %U'))
    desk.launch("https://example.com")
    assert started == [["env", "X=1", "/opt/my app/run", "--name", "a;rm -rf b"], ["xdg-open", "https://example.com"]]


@pytest.mark.parametrize("target", ["calc.exe", "rm -rf /", "file:///etc/passwd", "ms-settings:", "", "../x"])
def test_never_opens_anything_else(target, started):
    with pytest.raises(OSError):
        desk.launch(target)
    assert started == []


def test_websites_stay_and_windows_programs_go():
    apps = desk.app_map({"youtube": "https://www.youtube.com", "calc": "calc.exe", "settings": "ms-settings:"})
    assert apps["youtube"].startswith("https") and "calc" not in apps and "settings" not in apps and "downloads" in apps


def test_sound_ends_when_she_is_interrupted():
    import time
    start = time.time()
    assert desk._until([sys.executable, "-c", "import time; time.sleep(30)"], lambda: time.time() > start + 0.3)
    assert time.time() - start < 10
    assert not desk._until([sys.executable, "-c", "raise SystemExit(1)"], lambda: False)


@linux
def test_country_and_language(monkeypatch):
    monkeypatch.delenv("LC_ALL", raising=False)
    for said, want in (("ur_PK.UTF-8", ("PK", "ur")), ("C.UTF-8", ("", "")), ("", ("", ""))):
        monkeypatch.setenv("LANG", said)
        assert desk.home() == want


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac only")
def test_the_mac_lists_her_under_the_name_she_says(monkeypatch):
    import hands_mac
    monkeypatch.setattr(hands_mac.ax, "AXIsProcessTrusted", lambda: False)
    monkeypatch.setattr(hands_mac.ax, "AXIsProcessTrustedWithOptions", lambda options: False)
    monkeypatch.setenv("__CFBundleIdentifier", "com.apple.Terminal")
    assert "switch on Terminal." in hands_mac.trouble()
    monkeypatch.setenv("__CFBundleIdentifier", "io.github.angel-desktop.nowhere")       # her own app, or one the Mac doesn't know
    assert "switch on Angel." in hands_mac.trouble()


def from_the_mac(names, *functions):
    """Some functions of hands_mac.py with a pretend Mac in names, so that they can be tried everywhere"""
    import ast
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hands_mac.py")
    with open(path, encoding="utf-8") as f:
        only = [n for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef) and n.name in functions]
    exec(compile(ast.Module(only, []), path, "exec"), names)


def test_the_mouse_of_a_mac_is_there_when_she_goes_on():
    """A Mac moves it a moment after it was told to. She took that for the user's own hand, and stopped nearly every click."""
    import time
    import types
    mouse = {"at": (0, 0), "to": (0, 0), "looks": 0}

    def where(event):
        mouse["looks"] += 1
        if mouse["looks"] % 3 == 0:                         # it arrives late, and nobody touches it
            mouse["at"] = mouse["to"]
        return types.SimpleNamespace(x=mouse["at"][0], y=mouse["at"][1])
    pretend = types.SimpleNamespace(kCGEventLeftMouseDragged=1, kCGEventRightMouseDragged=2, kCGEventMouseMoved=3, kCGMouseButtonLeft=0, kCGSessionEventTap=0, CGEventCreate=lambda s: None,
                                    CGEventGetLocation=where, CGEventCreateMouseEvent=lambda s, kind, to, b: to, CGEventPost=lambda tap, to: mouse.update(to=to))
    here = {"Quartz": pretend, "_pushed": set(), "_source": None, "time": time}
    from_the_mac(here, "cursor", "move_mouse")
    for to in ((30, 40), (90, 80), (400, 300)):
        here["move_mouse"](*to)
        assert here["cursor"]() == to


def test_the_first_look_at_a_page_in_safari_waits(monkeypatch):
    """Safari, too, only starts to tell what is in a page when somebody asks: the first "click ..." always failed."""
    import types
    app = types.SimpleNamespace(bundleURL=lambda: types.SimpleNamespace(path=lambda: "/nowhere/Safari.app"), localizedName=lambda: "Safari")
    kind = types.SimpleNamespace(runningApplicationWithProcessIdentifier_=lambda pid: app)
    monkeypatch.setitem(sys.modules, "AppKit", types.SimpleNamespace(NSRunningApplication=kind))
    here = {"os": os, "program_name": lambda name: name.lower()}
    from_the_mac(here, "_shows_pages")
    assert here["_shows_pages"](1)
    app.localizedName = lambda: "Notes"
    assert not here["_shows_pages"](1)
