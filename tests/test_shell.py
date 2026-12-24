"""The program around her: window, tray, menu, icon, notices, files that work without internet, and orders about herself."""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LUNA"] = os.environ["LUNA_EYES"] = "off"
import angel  # noqa: E402

HOME = angel.BASE_DIR
read = lambda *path: open(os.path.join(HOME, *path), encoding="utf-8", newline="").read().replace("\r\n", "\n")  # noqa: E731


# ── Without internet ──────────────────────────────────────
def test_her_page_needs_nothing_from_outside():
    page = read("web", "index.html")
    rules = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
    assert not re.search(r"https?:", rules) and re.findall(r"wss?://[^\s;]+", rules) == ["ws://127.0.0.1:7772"]
    assert not re.search(r'(?:src|href)="(?:https?:)?//', page)
    assert not re.search(r"@import|url\((?!fonts/)", read("web", "vendor", "fonts.css"))
    for name in re.findall(r"url\(([^)]+)\)", read("web", "vendor", "fonts.css")):
        assert os.path.getsize(os.path.join(HOME, "web", "vendor", name)) > 1000


def test_only_her_own_scripts_run():
    page = read("web", "index.html")
    allowed = re.search(r"script-src ([^;]+);", page)[1]
    assert "unsafe" not in allowed
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S)
    assert len(inline) == 1 and not re.search(r"<[^>]+\son\w+=", page)              # onclick="..." would not work
    assert base64.b64encode(hashlib.sha256(inline[0].encode()).digest()).decode() in allowed
    for path in json.loads(inline[0])["imports"].values():
        assert os.path.exists(os.path.join(HOME, "web", path))


def test_every_import_is_there():
    known = json.loads(re.search(r'<script type="importmap">(.*?)</script>', read("web", "index.html"), re.S)[1])["imports"]
    seen, todo = set(), ["web/mate.js", "web/avatar.js"]
    while todo:
        file = todo.pop()
        if file in seen:
            continue
        seen.add(file)
        for name in re.findall(r"""(?:^|[;}])\s*import\b[^'"();]*?["']([^'"]+)["']""", read(file), re.M):
            place = os.path.join(os.path.dirname(file), name.split("?")[0])
            for short, path in known.items():
                if name == short or short.endswith("/") and name.startswith(short):
                    place = os.path.join("web", path + name[len(short):])
            place = os.path.normpath(place).replace("\\", "/")
            assert os.path.exists(os.path.join(HOME, place)), f"{file} asks for {name}"
            todo.append(place)
    assert len(seen) == 7


def test_the_files_of_others_are_small_and_have_their_licences():
    size, licences = 0, []
    for folder, _, files in os.walk(os.path.join(HOME, "web", "vendor")):
        size += sum(os.path.getsize(os.path.join(folder, f)) for f in files)
        licences += [f for f in files if f.startswith("LICENSE")]
    assert size < 2.5e6 and len(licences) == 5


def test_the_page_gets_the_right_kinds_of_files():
    kinds = angel.SilentHandler.extensions_map
    assert kinds[".js"] == "text/javascript" and kinds[".css"] == "text/css" and kinds[".svg"] == "image/svg+xml"


# ── Her icon ──────────────────────────────────────────────
def test_icon():
    with open(os.path.join(HOME, "art", "angel.ico"), "rb") as f:
        ico = f.read()
    n = struct.unpack("<HHH", ico[:6])[2]
    sizes = [struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i]) for i in range(n)]
    assert [s[0] or 256 for s in sizes] == [16, 20, 24, 32, 40, 48, 64, 128, 256]
    assert all(ico[s[7]:s[7] + 8] == b"\x89PNG\r\n\x1a\n" and s[7] + s[6] <= len(ico) for s in sizes)

    def png(name):
        with open(os.path.join(HOME, "art", name), "rb") as f:
            return struct.unpack(">II", f.read(24)[16:])
    assert png("angel.png") == (512, 512)
    assert png("tray.png") == (16, 16) and png("tray@2x.png") == (32, 32)
    assert png("trayTemplate.png") == (18, 18) and png("trayTemplate@2x.png") == (36, 36)
