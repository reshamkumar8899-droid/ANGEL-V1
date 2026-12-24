"""What Angel can see: windows, and the things in them. The same on Windows, on a Mac and on Linux."""
import re
from dataclasses import dataclass


@dataclass
class Window:
    hwnd: int
    title: str
    pid: int
    rect: tuple        # left, top, right, bottom
    shell: str = ""         # "desktop" or "menu": a part of the system itself, never closed
    app: str = ""           # what a Mac or Linux calls the program

    @property
    def program(self) -> str:
        """'chrome' for chrome.exe, and for Google Chrome on a Mac"""
        if self.app:
            return program_name(self.app)
        import psutil
        try:
            return psutil.Process(self.pid).name().lower().removesuffix(".exe")
        except Exception:
            return ""

    @property
    def label(self) -> str:
        return self.title if not self.terminal or TERMINAL.search(self.title) else f"Terminal: {self.title}"

    @property
    def terminal(self) -> bool:
        return self.program in TERMINALS or bool(TERMINAL.search(self.title))


TERMINALS = {"windowsterminal", "openconsole", "conhost", "cmd", "powershell", "pwsh", "wezterm-gui", "alacritty", "mintty", "putty",
             "terminal", "iterm2", "warp", "ghostty", "kitty", "gnome-terminal", "console", "ptyxis", "konsole", "xfce4-terminal", "xterm", "tilix", "terminator", "x-terminal-emulator",
             "wezterm", "foot", "st-256color", "urxvt", "tilda", "yakuake", "guake", "qterminal", "lxterminal", "mate-terminal", "deepin-terminal", "cool-retro-term", "tabby", "hyper"}
TERMINAL = re.compile(r"powershell|command prompt|terminal|cmd\.exe|registry editor|^run$|administrator:", re.I)
# What Macs and Linux call programs -> what Windows calls them, so that the rules about them are the same everywhere
_SAME = {"google chrome": "chrome", "google-chrome": "chrome", "microsoft edge": "msedge", "microsoft-edge": "msedge", "brave browser": "brave", "brave-browser": "brave",
         "chromium-browser": "chromium", "org.chromium.chromium": "chromium", "firefox_firefox": "firefox", "org.mozilla.firefox": "firefox", "firefox-esr": "firefox", "navigator": "firefox",
         "vivaldi-stable": "vivaldi", "zen browser": "zen", "visual studio code": "code", "code-oss": "code", "vscodium": "code", "code - insiders": "code",
         "microsoft word": "winword", "microsoft excel": "excel", "microsoft powerpoint": "powerpnt", "microsoft outlook": "outlook", "microsoft teams": "teams",
         "pycharm": "pycharm64", "jetbrains-pycharm": "pycharm64", "intellij idea": "idea64", "jetbrains-idea": "idea64", "android studio": "studio64", "jetbrains-studio": "studio64",
         "org.gnome.terminal": "gnome-terminal", "gnome-terminal-server": "gnome-terminal", "org.gnome.console": "console", "kgx": "console", "org.gnome.ptyxis": "ptyxis", "org.kde.konsole": "konsole"}


def program_name(app: str) -> str:
    low = app.lower().strip()
    return _SAME.get(low.removesuffix("-stable"), low)


@dataclass
class Element:
    name: str
    role: str
    rect: tuple
    password: bool = False
    state: str = ""         # what is typed in it, or "on" / "off" / "selected"

    @property
    def center(self):
        left, top, right, bottom = self.rect
        return (left + right) // 2, (top + bottom) // 2


# A password that is being shown looks like any other box to the system, so its name counts too
_SECRET = re.compile(r"\b(?:password|passcode|passphrase|passwort|contraseña|mot de passe)\b|पासवर्ड|پاس ?ورڈ", re.I)


def secret(name, role) -> bool:
    return role == "text box" and bool(_SECRET.search(name or ""))
