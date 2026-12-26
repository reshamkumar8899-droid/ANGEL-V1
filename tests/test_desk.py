"""desk.py: what Angel does on a Mac and on Linux. These run everywhere, without opening anything."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import angel  # noqa: E402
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


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="only Linux has these files")
@pytest.mark.parametrize("said, file, name", [("text editor", "org.xfce.mousepad", "Mousepad"), ("text editor", "org.kde.kate", "Kate"), ("notepad", "org.kde.kwrite", "KWrite"),
                                              ("text editor", "org.gnome.TextEditor", "Text Editor"), ("file manager", "org.kde.dolphin", "Dolphin"), ("file manager", "thunar", "Thunar File Manager")])
def test_every_desktop_has_its_own_text_editor(tmp_path, monkeypatch, said, file, name):
    path = program(tmp_path, file + ".desktop", Name=name, Exec="x")
    monkeypatch.setattr(angel, "installed_apps", lambda fresh=False: desk.installed([str(tmp_path)]))
    assert angel.find_installed(said) == path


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


@linux
def test_folders_have_their_name_in_the_language_of_the_user(tmp_path, monkeypatch):
    monkeypatch.setattr(desk, "HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert desk.folder("Desktop") == os.path.join(str(tmp_path), "Desktop")
    for name in ("Schreibtisch", "Téléchargements"):
        (tmp_path / name).mkdir()
    (tmp_path / "user-dirs.dirs").write_text('# a line\nXDG_DESKTOP_DIR="$HOME/Schreibtisch"\nXDG_DOWNLOAD_DIR="$HOME/Téléchargements"\nXDG_PICTURES_DIR="$HOME/gone"\n', encoding="utf-8")
    assert [os.path.basename(desk.folder(n)) for n in ("Desktop", "Downloads", "Pictures")] == ["Schreibtisch", "Téléchargements", "Pictures"]


@linux
def test_says_when_spotify_is_not_here(started, monkeypatch):
    monkeypatch.setattr(desk, "_run", lambda *a, **_: "")
    with pytest.raises(OSError):                                # then her answer is the website; xdg-open alone did nothing, and she said "Searching Spotify"
        desk.launch("spotify:search:coldplay")
    monkeypatch.setattr(desk, "_run", lambda *a, **_: "spotify.desktop")
    desk.launch("spotify:search:coldplay")
    assert started == [["xdg-open", "spotify:search:coldplay"]]
    assert desk.app_map({"spotify": "spotify:"})["spotify"].startswith("https")        # an installed app still goes first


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
