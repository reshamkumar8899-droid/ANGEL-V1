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
