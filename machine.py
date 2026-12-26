"""The computer itself, for controls.py: sound, brightness, power, battery, disks, network and folders, on Windows, Mac and Linux.
Every function here is small, so the tests can put a pretend one in its place. What can't be done raises Cannot, with the reason in words for the user."""

import contextlib
import ctypes
import functools
import glob
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import desk

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
NAME = "Mac" if MAC else "computer"
if WINDOWS:
    from ctypes import wintypes

# What changes something. The tests take these away, so that no test can ever touch the computer it runs on.
CHANGES = ("set_volume", "set_muted", "set_brightness", "set_dark", "night_light", "screen_off", "lock", "sleep", "power", "stop_power", "empty_bin", "close_window",
           "show_in_folder", "fetch")


class Cannot(Exception):
    """This computer can't do that. The text says why, for the user."""


class NoSound(Cannot):
    """There are no speakers"""


def _run(*args, timeout=8) -> tuple:
    """(did it work, what it said) for a small system program, without a window."""
    if not shutil.which(args[0]):
        return False, ""
    english = None if WINDOWS or MAC else {**os.environ, "LC_ALL": "C.UTF-8"}       # "Mute: yes" is "Mute: ja" on a German computer
    try:
        r = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, creationflags=0x08000000 if WINDOWS else 0, env=english)
        return r.returncode == 0, r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return False, ""


def _any(*ways) -> bool:
    """The first of these programs that is there and works"""
    return any(_run(*way)[0] for way in ways)


def _apple(script: str, timeout=30) -> str:
    """Ask a Mac program for something. The Mac asks the user once whether she may."""
    ok, said = _run("osascript", "-e", script, timeout=timeout)
    if not ok:
        raise Cannot("Your Mac didn't let me do that. Look in System Settings, Privacy & Security, Automation, and allow it for Angel")
    return said


def fetch(url: str, timeout=6):
    """One small answer from the internet, as JSON. The only place where weather, money and places come from."""
    ask = urllib.request.Request(url, headers={"User-Agent": "Angel desktop companion", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(ask, timeout=timeout) as r:
            return json.loads(r.read(2_000_000).decode("utf-8"))
    except urllib.error.HTTPError as e:                 # it answered, but not with what was asked for
        raise ValueError(f"HTTP {e.code}") from e
    except (OSError, ValueError) as e:
        raise OSError(type(e).__name__) from e


# ── Windows: small helpers ────────────────────────────────
@contextlib.contextmanager
def _com():
    """Windows parts need this once in every thread."""
    import comtypes
    comtypes.CoInitialize()
    try:
        yield comtypes
    finally:
        comtypes.CoUninitialize()


@functools.lru_cache(maxsize=None)
def _audio_parts():
    from comtypes import COMMETHOD, GUID, IUnknown
    from ctypes import HRESULT, POINTER, c_float, c_uint, c_void_p
    skip = lambda *names: [COMMETHOD([], HRESULT, n) for n in names]        # noqa: E731    not used, only counted

    class IAudioEndpointVolume(IUnknown):
        _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
        _methods_ = [*skip("RegisterControlChangeNotify", "UnregisterControlChangeNotify", "GetChannelCount", "SetMasterVolumeLevel"),
                     COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "level"), (["in"], c_void_p, "who")),
                     *skip("GetMasterVolumeLevel"),
                     COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "level")),
                     *skip("SetChannelVolumeLevel", "SetChannelVolumeLevelScalar", "GetChannelVolumeLevel", "GetChannelVolumeLevelScalar"),
                     COMMETHOD([], HRESULT, "SetMute", (["in"], wintypes.BOOL, "mute"), (["in"], c_void_p, "who")),
                     COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(wintypes.BOOL), "mute"))]

    class IMMDevice(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], wintypes.DWORD, "context"), (["in"], c_void_p, "more"),
                               (["out"], POINTER(POINTER(IAudioEndpointVolume)), "made"))]

    class IMMDeviceEnumerator(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [*skip("EnumAudioEndpoints"),
                     COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_uint, "flow"), (["in"], c_uint, "role"), (["out"], POINTER(POINTER(IMMDevice)), "device"))]
    return IMMDeviceEnumerator, IAudioEndpointVolume


@contextlib.contextmanager
def _windows_speakers():
    with _com() as comtypes:
        find, volume_of = _audio_parts()
        speakers = device = None
        try:
            try:
                device = comtypes.CoCreateInstance(comtypes.GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), find, comtypes.CLSCTX_ALL).GetDefaultAudioEndpoint(0, 1)
            except (comtypes.COMError, OSError) as e:
                raise NoSound("I can't find any speakers or headphones on this computer") from e
            speakers = device.Activate(ctypes.byref(volume_of._iid_), comtypes.CLSCTX_ALL, None)
            yield speakers
        except comtypes.COMError as e:
            raise Cannot("Windows didn't let me near the volume just now. Try it once more") from e
        finally:
            del speakers, device                # before Windows forgets this thread


# ── Sound ─────────────────────────────────────────────────
def _linux_volume():
    ok, said = _run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    m = re.search(r"Volume: ([\d.]+)( \[MUTED\])?", said)
    if ok and m:
        return round(float(m[1]) * 100), bool(m[2])
    ok, said = _run("pactl", "get-sink-volume", "@DEFAULT_SINK@")
    m = re.search(r"(\d+)%", said)
    if ok and m:
        if _run("pactl", "get-default-sink")[1] == "auto_null":
            raise NoSound("I can't find any speakers or headphones on this computer")
        return int(m[1]), "yes" in _run("pactl", "get-sink-mute", "@DEFAULT_SINK@")[1].lower()
    ok, said = _run("amixer", "get", "Master")
    m = re.search(r"\[(\d+)%\].*?(?:\[(on|off)\]|$)", said, re.M)
    if ok and m:
        return int(m[1]), m[2] == "off"
    raise NoSound("I can't find any speakers or headphones on this computer")


def volume() -> tuple:
    """(0 to 100, is it muted?)"""
    if WINDOWS:
        with _windows_speakers() as s:
            return round(s.GetMasterVolumeLevelScalar() * 100), bool(s.GetMute())
    if MAC:
        said = _apple("get volume settings")
        level = re.search(r"output volume:(\d+)", said)
        if not level:
            raise Cannot("The sound of your Mac goes to something with its own volume, such as a monitor. Use the buttons there")
        return int(level[1]), "output muted:true" in said
    return _linux_volume()


def set_volume(level: int):
    level = max(0, min(100, int(level)))
    if WINDOWS:
        with _windows_speakers() as s:
            s.SetMasterVolumeLevelScalar(level / 100, None)
    elif MAC:
        _apple(f"set volume output volume {level}")
    elif not _any(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{level}%"], ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"], ["amixer", "-q", "set", "Master", f"{level}%"]):
        raise Cannot("I can't reach the volume of this computer")


def set_muted(muted: bool):
    if WINDOWS:
        with _windows_speakers() as s:
            s.SetMute(muted, None)
    elif MAC:
        _apple(f"set volume output muted {str(muted).lower()}")
    elif not _any(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", str(int(muted))], ["pactl", "set-sink-mute", "@DEFAULT_SINK@", str(int(muted))],
                  ["amixer", "-q", "set", "Master", "mute" if muted else "unmute"]):
        raise Cannot("I can't reach the volume of this computer")


# ── Brightness ────────────────────────────────────────────
_NO_LIGHT = "I can't change the brightness of this screen. Its own buttons can"


def _wmi_screens(comtypes, kind: str) -> list:
    """The built-in screens of a laptop"""
    from comtypes.client import CoGetObject
    try:
        return list(CoGetObject(r"winmgmts:\\.\root\wmi", dynamic=True).ExecQuery(f"SELECT * FROM {kind}"))
    except (comtypes.COMError, OSError, AttributeError, TypeError, NameError):
        return []


@contextlib.contextmanager
def _monitors():
    """Monitors on a cable that let the computer change them (DDC/CI): [(handle, lowest, now, highest)]"""
    dxva, user32 = ctypes.WinDLL("dxva2"), ctypes.WinDLL("user32")

    class Monitor(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]
    dxva.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    dxva.GetPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(Monitor)]
    dxva.GetMonitorBrightness.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.DWORD)] * 3
    dxva.SetMonitorBrightness.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    dxva.DestroyPhysicalMonitor.argtypes = [wintypes.HANDLE]
    screens, found = [], []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def each(screen, *_):
        screens.append(screen)
        return True
    user32.EnumDisplayMonitors(None, None, each, 0)
    handles = []
    try:
        for screen in screens:
            n = wintypes.DWORD()
            if not dxva.GetNumberOfPhysicalMonitorsFromHMONITOR(screen, ctypes.byref(n)) or not n.value:
                continue
            some = (Monitor * n.value)()
            if not dxva.GetPhysicalMonitorsFromHMONITOR(screen, n.value, some):
                continue
            for m in some:
                handles.append(m.handle)
                low, now, high = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                if dxva.GetMonitorBrightness(m.handle, ctypes.byref(low), ctypes.byref(now), ctypes.byref(high)) and high.value > low.value:
                    found.append((m.handle, low.value, now.value, high.value))
        yield dxva, found
    finally:
        for handle in handles:
            dxva.DestroyPhysicalMonitor(handle)


def _mac_light():
    """The part of macOS that dims the built-in screen, and the number of that screen"""
    try:
        import Quartz
        part = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
        part.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
        part.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
        screens = Quartz.CGGetActiveDisplayList(8, None, None)[1] or ()
        level = ctypes.c_float()
        for screen in sorted(screens, key=lambda s: not Quartz.CGDisplayIsBuiltin(s)):
            if part.DisplayServicesGetBrightness(screen, ctypes.byref(level)) == 0:
                return part, screen, level.value
    except (ImportError, OSError, AttributeError):
        pass
    raise Cannot(_NO_LIGHT)


def _backlight() -> tuple:
    """(name, now, highest) of a laptop screen on Linux"""
    for kind in ("firmware", "platform", "raw"):
        for folder in sorted(glob.glob("/sys/class/backlight/*")):
            try:
                read = lambda name: open(os.path.join(folder, name), encoding="utf-8").read().strip()       # noqa: E731, B023, SIM115
                if read("type") == kind and int(read("max_brightness")) > 0:
                    return os.path.basename(folder), int(read("brightness")), int(read("max_brightness"))
            except (OSError, ValueError):
                continue
    return ()


def _ddcutil() -> tuple:
    m = re.search(r"VCP 10 C (\d+) (\d+)", _run("ddcutil", "--brief", "getvcp", "10", timeout=10)[1])
    return (int(m[1]), int(m[2])) if m and int(m[2]) else ()


def brightness() -> int:
    """0 to 100"""
    if WINDOWS:
        with _com() as comtypes:
            for screen in _wmi_screens(comtypes, "WmiMonitorBrightness"):
                return int(next(p.Value for p in screen.Properties_ if p.Name == "CurrentBrightness"))
        with _monitors() as (_, found):
            for _, low, now, high in found:
                return round((now - low) * 100 / (high - low))
    elif MAC:
        return round(_mac_light()[2] * 100)
    else:
        here = _backlight()
        if here:
            return round(here[1] * 100 / here[2])
        there = _ddcutil()
        if there:
            return round(there[0] * 100 / there[1])
    raise Cannot(_NO_LIGHT)


def set_brightness(level: int):
    level = max(0, min(100, int(level)))
    if WINDOWS:
        done = False
        with _com() as comtypes:
            for screen in _wmi_screens(comtypes, "WmiMonitorBrightnessMethods"):
                try:
                    ask = screen.Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
                    for p in ask.Properties_:
                        p.Value = {"Timeout": 1, "Brightness": level}[p.Name]
                    screen.ExecMethod_("WmiSetBrightness", ask)
                    done = True
                except (comtypes.COMError, OSError, AttributeError, TypeError, NameError, KeyError):
                    done = _run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | "
                                f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]{level}}}", timeout=15)[0]
        with _monitors() as (dxva, found):
            for handle, low, _, high in found:
                done = bool(dxva.SetMonitorBrightness(handle, low + round((high - low) * level / 100))) or done
    elif MAC:
        part, screen, _ = _mac_light()
        done = part.DisplayServicesSetBrightness(screen, level / 100) == 0
    else:
        here, value = _backlight(), 0
        if here:
            value = max(1, round(here[2] * level / 100))        # 0 can switch the light off completely
        done = bool(here) and _any(
            ["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight", here[0], str(value)],
            ["gdbus", "call", "--system", "--dest", "org.freedesktop.login1", "--object-path", "/org/freedesktop/login1/session/auto",
             "--method", "org.freedesktop.login1.Session.SetBrightness", "backlight", here[0], str(value)],
            ["brightnessctl", "-q", "set", str(value)])
        if not here:
            there = _ddcutil()
            done = bool(there) and _run("ddcutil", "setvcp", "10", str(round(there[1] * level / 100)), timeout=10)[0]
    if not done:
        raise Cannot(_NO_LIGHT)


# ── Dark and light, night light, screen off ───────────────
_LOOKS = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _desktop() -> str:
    return os.getenv("XDG_CURRENT_DESKTOP", "").lower()


def dark() -> bool:
    """Is dark mode on?"""
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LOOKS) as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            return False
    if MAC:
        return _run("defaults", "read", "-g", "AppleInterfaceStyle")[1] == "Dark"
    if "xfce" in _desktop():
        return "dark" in _run("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName")[1].lower()
    if "kde" in _desktop():
        return "dark" in _run("kreadconfig6" if shutil.which("kreadconfig6") else "kreadconfig5", "--group", "General", "--key", "ColorScheme")[1].lower()
    return "dark" in _run("gsettings", "get", "org.gnome.desktop.interface", "color-scheme")[1]


def _xfce_theme(on: bool) -> bool:
    """XFCE has no switch, only themes: the dark or the light one with the same name"""
    now = _run("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName")[1]
    plain = re.sub(r"[-_ ]?dark(er)?$", "", now, flags=re.I)
    for name in ([plain + "-dark", plain + "-Dark", "Adwaita-dark", "Greybird-dark"] if on else [plain, "Adwaita", "Greybird"]):
        if name and any(os.path.isdir(os.path.join(d, name)) for d in ("/usr/share/themes", os.path.join(desk.HOME, ".themes"), os.path.join(desk.HOME, ".local/share/themes"))):
            return _run("xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-s", name)[0]
    return False


def set_dark(on: bool):
    if WINDOWS:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _LOOKS) as key:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(not on))
        # Tell the open windows. Some never answer, so not here
        threading.Thread(target=lambda: ctypes.WinDLL("user32").SendMessageTimeoutW(0xFFFF, 0x1A, None, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 300, None), daemon=True).start()
        return
    if MAC:
        _apple(f'tell application "System Events" to tell appearance preferences to set dark mode to {str(on).lower()}')
        return
    if "kde" in _desktop():
        done = _any(["plasma-apply-colorscheme", "BreezeDark" if on else "BreezeLight"], ["lookandfeeltool", "-a", "org.kde.breezedark.desktop" if on else "org.kde.breeze.desktop"])
    elif "xfce" in _desktop():
        done = _xfce_theme(on)
    else:
        done = _run("gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if on else "default")[0]
        theme = _run("gsettings", "get", "org.gnome.desktop.interface", "gtk-theme")[1].strip("'")
        if done and theme in ("Adwaita", "Adwaita-dark", "Yaru", "Yaru-dark"):              # older programs look at this one
            _run("gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", theme.removesuffix("-dark") + ("-dark" if on else ""))
    if not done:
        raise Cannot("This desktop has no switch for dark mode that I can reach")


def night_light(on: bool) -> bool:
    """Warm colours for the evening. False when only the user can switch it (Windows)."""
    if MAC:
        try:
            import objc
            objc.loadBundle("CoreBrightness", {}, "/System/Library/PrivateFrameworks/CoreBrightness.framework")
            return bool(objc.lookUpClass("CBBlueLightClient").alloc().init().setEnabled_(on))
        except Exception:                       # a private part of macOS: it may look different one day
            return False
    if not WINDOWS and ("gnome" in _desktop() or "unity" in _desktop()):
        there = "org.gnome.settings-daemon.plugins.color"
        if on:                                  # now, and not only from sunset on
            _run("gsettings", "set", there, "night-light-schedule-automatic", "false")
            _run("gsettings", "set", there, "night-light-schedule-from", "0.0")
            _run("gsettings", "set", there, "night-light-schedule-to", "23.99")
        return _run("gsettings", "set", there, "night-light-enabled", str(on).lower())[0]
    return False


def screen_off():
    """Only the screen: the computer goes on working, and moving the mouse brings the picture back."""
    if WINDOWS:
        ctypes.WinDLL("user32").PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
    elif MAC:
        if not _run("pmset", "displaysleepnow")[0]:
            raise Cannot("Your Mac didn't let me turn off the screen")
    elif not (not desk.WAYLAND and _any(["xset", "dpms", "force", "off"]) or _any(
            ["kscreen-doctor", "--dpms", "off"], ["gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver", "--object-path", "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.SetActive", "true"])):
        raise Cannot("I can't turn off the screen of this computer")


# ── Lock, sleep, shut down ────────────────────────────────
def lock():
    if WINDOWS:
        done = bool(ctypes.WinDLL("user32").LockWorkStation())
    elif MAC:
        try:
            done = ctypes.CDLL("/System/Library/PrivateFrameworks/login.framework/Versions/Current/login").SACLockScreenImmediate() == 0
        except (OSError, AttributeError):
            done = _run("pmset", "displaysleepnow")[0]
    else:
        # loginctl only passes the word on: it says "done" also where nobody listens
        import psutil
        listens = any(x in _desktop() for x in ("gnome", "kde", "unity", "budgie", "pantheon", "cosmic", "deepin")) or any(
            p.info["name"] in ("xss-lock", "light-locker", "swayidle", "hypridle", "xfce4-screensaver") for p in psutil.process_iter(["name"]))
        done = listens and _any(["loginctl", "lock-session"]) or _any(["cinnamon-screensaver-command", "-l"], ["mate-screensaver-command", "-l"], ["xflock4"], ["light-locker-command", "-l"],
                                                                      ["xscreensaver-command", "-lock"], ["dm-tool", "lock"])
    if not done:
        raise Cannot(f"This {NAME} didn't let me lock it")


def _may_shut_down():
    """Windows gives a program the right to switch off only when it asks for it."""
    advapi, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32")

    class Right(ctypes.Structure):
        _fields_ = [("count", wintypes.DWORD), ("low", wintypes.DWORD), ("high", wintypes.LONG), ("on", wintypes.DWORD)]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(Right), wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    token, right = wintypes.HANDLE(), Right(1, 0, 0, 2)
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x28, ctypes.byref(token)):
        return
    advapi.LookupPrivilegeValueW(None, "SeShutdownPrivilege", ctypes.byref(right, Right.low.offset))
    advapi.AdjustTokenPrivileges(token, False, ctypes.byref(right), 0, None, None)
    kernel.CloseHandle(token)


def sleep(deep=False):
    """Sleep, or hibernate (deep)."""
    if WINDOWS:
        _may_shut_down()
        if not ctypes.WinDLL("powrprof").SetSuspendState(deep, False, False):
            if deep:
                raise Cannot("Hibernating is switched off on this computer")
            screen_off()                        # newer laptops have no other sleep: they doze off with the screen
        return
    if not (_run("pmset", "sleepnow")[0] if MAC else _any(["systemctl", "hibernate" if deep else "suspend"])):
        raise Cannot(f"This {NAME} didn't let me put it to sleep")


_SESSION = {"off": ("Shutdown", "logoutAndShutdown", "--halt", "--power-off", "poweroff"), "restart": ("Reboot", "logoutAndReboot", "--reboot", "--reboot", "reboot"),
            "log out": ("Logout", "logout", "--logout", "--logout", "")}


def asks_programs() -> bool:
    """Do open programs get the chance to ask "save this?" when the computer goes off? Everywhere, except on a Linux desktop without a session program."""
    return WINDOWS or MAC or any(shutil.which(x) for x in ("gnome-session-quit", "cinnamon-session-quit", "xfce4-session-logout", "mate-session-save")) or "kde" in _desktop()


def power(what: str):
    """"off", "restart" or "log out". Never by force: a program with unsaved work may stop it."""
    if WINDOWS:
        _may_shut_down()
        flags = {"off": 0x8 | 0x1, "restart": 0x2, "log out": 0}[what]
        if not ctypes.WinDLL("user32", use_last_error=True).ExitWindowsEx(flags, 0x80000000):       # the reason: planned, by a program
            raise Cannot("Windows didn't let me do that")
        return
    if MAC:
        _apple(f'tell application "System Events" to {dict(off="shut down").get(what, what)}')
        return
    gnome, kde, xfce, other, plain = _SESSION[what]
    here, done = _desktop(), False
    if "kde" in here:
        done = _any(*(["gdbus", "call", "--session", "--dest", "org.kde.Shutdown", "--object-path", "/Shutdown", "--method", "org.kde.Shutdown." + kde],))
    elif "xfce" in here:
        done = _any(["xfce4-session-logout", xfce])
    elif "cinnamon" in here:
        done = _any(["cinnamon-session-quit", other, "--no-prompt"])
    elif "mate" in here:
        done = _any(["mate-session-save", "--logout-dialog" if what == "log out" else "--shutdown-dialog"])
    elif shutil.which("gnome-session-quit"):    # GNOME shows its own countdown, and names the programs with unsaved work
        done = _any(["gdbus", "call", "--session", "--dest", "org.gnome.SessionManager", "--object-path", "/org/gnome/SessionManager", "--method", "org.gnome.SessionManager." + gnome,
                     *(["0"] if what == "log out" else [])])
    if not done and not (_any(["systemctl", plain]) if plain else _any(["loginctl", "terminate-session", os.getenv("XDG_SESSION_ID", "")])):
        raise Cannot("This computer didn't let me do that")


def stop_power() -> bool:
    """Call off a shutdown that another program has planned. False when there is none."""
    if WINDOWS:
        _may_shut_down()
        return bool(ctypes.WinDLL("advapi32").AbortSystemShutdownW(None))
    return False


# ── How is it doing? ──────────────────────────────────────
def battery():
    """(percent, plugged in?, seconds left or None), or None without a battery"""
    import psutil
    got = getattr(psutil, "sensors_battery", lambda: None)()
    if got is None:
        return None
    left = got.secsleft if isinstance(got.secsleft, int) and 0 < got.secsleft < 48 * 3600 else None
    return round(got.percent), bool(got.power_plugged), left


def disks() -> list:
    """[(name, free, all)] in bytes, the disk with the system first"""
    import psutil
    found, seen = [], set()
    for part in psutil.disk_partitions(all=False):
        where = part.mountpoint
        if (WINDOWS and ("cdrom" in part.opts or not part.fstype) or MAC and where.startswith("/System/") or not WINDOWS and not MAC and (
                part.fstype in ("squashfs", "iso9660", "vfat") and where.startswith(("/boot", "/snap", "/efi")) or where.startswith(("/snap", "/boot", "/var/lib", "/run/user")))):
            continue
        try:
            use = psutil.disk_usage(where)
        except OSError:                         # an empty card reader
            continue
        if use.total < 1 << 28 or (use.total, use.free) in seen:
            continue
        seen.add((use.total, use.free))
        system = where.upper().startswith(os.getenv("SystemDrive", "C:").upper()) if WINDOWS else where == "/"
        found.append((where.rstrip("\\") if WINDOWS else "This Mac" if MAC and system else "The main disk" if system else os.path.basename(where) or where, use.free, use.total, system))
    return [d[:3] for d in sorted(found, key=lambda d: not d[3])]


def memory() -> tuple:
    """(used, all) in bytes"""
    import psutil
    m = psutil.virtual_memory()
    return m.total - m.available, m.total


@functools.lru_cache(maxsize=500)
def _title(path: str) -> str:
    """What a Windows program calls itself: 'C:\\...\\msedge.exe' -> 'Microsoft Edge'"""
    version = ctypes.WinDLL("version")
    size = version.GetFileVersionInfoSizeW(path, None)
    data = ctypes.create_string_buffer(size or 1)
    if not size or not version.GetFileVersionInfoW(path, 0, size, data):
        return ""
    at, n = ctypes.c_void_p(), wintypes.UINT()
    if not version.VerQueryValueW(data, r"\VarFileInfo\Translation", ctypes.byref(at), ctypes.byref(n)) or n.value < 4:
        return ""
    tongue, page = ctypes.cast(at, ctypes.POINTER(wintypes.WORD))[:2]
    if not version.VerQueryValueW(data, rf"\StringFileInfo\{tongue:04x}{page:04x}\FileDescription", ctypes.byref(at), ctypes.byref(n)) or not n.value:
        return ""
    return ctypes.wstring_at(at).strip()


_OF_WINDOWS = {"system", "registry", "svchost.exe", "dwm.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe", "memory compression", "memcompression", "smss.exe", "winlogon.exe",
               "fontdrvhost.exe", "sihost.exe", "ctfmon.exe", "taskhostw.exe", "runtimebroker.exe", "searchindexer.exe", "wmiprvse.exe", "audiodg.exe", "conhost.exe", "secure system",
               "startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchhost.exe", "textinputhost.exe", "dllhost.exe", "spoolsv.exe", "tiworker.exe", "trustedinstaller.exe"}
_OF_MAC = {"kernel_task", "launchd", "windowserver", "mds", "mds_stores", "mdworker", "mdworker_shared", "loginwindow", "dock", "finder", "systemuiserver", "coreaudiod", "cfprefsd"}
_OF_LINUX = {"systemd", "xorg", "xwayland", "gnome-shell", "kwin_x11", "kwin_wayland", "plasmashell", "dbus-daemon", "pipewire", "wireplumber", "xfwm4", "mutter", "kthreadd"}
_SPECIAL = {"msmpeng.exe": "the Windows virus scanner", "explorer.exe": "Windows Explorer", "mds_stores": "Spotlight, which is making its list of your files"}


def _name(name: str, path: str) -> tuple:
    """(what the user calls it, is it a part of the system?)"""
    low = name.lower()
    if low in _SPECIAL:
        return _SPECIAL[low], True
    if low in (_OF_WINDOWS if WINDOWS else _OF_MAC if MAC else _OF_LINUX):
        return ("Windows itself" if WINDOWS else "macOS itself" if MAC else "the system itself"), True
    if MAC:
        app = re.search(r"/([^/]+)\.app/", path)                # its helpers belong to it
        return (app[1] if app else name), path.startswith(("/System/", "/usr/")) and not app
    if WINDOWS:
        with contextlib.suppress(OSError):
            name = re.sub(r"\s*\((?:R|TM)\)|\.exe$", "", _title(path) if path else "", flags=re.I)[:40] or name
        return re.sub(r"\.exe$", "", name, flags=re.I), False
    return name.replace("-", " ").strip().capitalize(), False


def _windows_processes() -> list:
    """Everything Windows knows about all programs, in one question: [(pid, parent, name, seconds of work, bytes of its own)]"""
    ask, size, need = ctypes.WinDLL("ntdll").NtQuerySystemInformation, 1 << 20, ctypes.c_ulong()
    while True:
        data = ctypes.create_string_buffer(size)
        status = ask(5, data, size, ctypes.byref(need)) & 0xFFFFFFFF
        if status != 0xC0000004:                # too small: there are more than fit in
            break
        size = need.value + (1 << 16)
    found, at, raw, start = [], 0, memoryview(data), ctypes.addressof(data)
    number = lambda place, n: int.from_bytes(raw[place:place + n], "little")        # noqa: E731
    while not status:
        letters, place = number(at + 56, 2), number(at + 64, 8)
        name = ctypes.string_at(place, letters).decode("utf-16-le", "replace") if start <= place < start + size else ""
        found.append((number(at + 80, 8), number(at + 88, 8), name, (number(at + 40, 8) + number(at + 48, 8)) / 1e7, number(at + 8, 8)))
        step = number(at, 4)
        if not step:
            break
        at += step
    return found


def _processes() -> list:
    if WINDOWS and ctypes.sizeof(ctypes.c_void_p) == 8:
        return _windows_processes()
    import psutil
    found = []
    for p in psutil.process_iter(["pid", "ppid", "name", "cpu_times", "memory_info"]):
        i = p.info
        found.append((i["pid"], i["ppid"], i["name"] or "", sum(i["cpu_times"][:2]) if i["cpu_times"] else 0.0, i["memory_info"].rss - getattr(i["memory_info"], "shared", 0) if i["memory_info"] else 0))
    return found


def programs(mine=(), seconds=0.8, also=()) -> list:
    """The programs with the most to do and the most memory: [{"name", "cpu" (percent of the whole computer), "memory" (bytes), "pids", "system"}].
    mine: the process ids of Angel herself. also: programs with one of these process ids are in the list even when they are small."""
    import psutil
    began, before = time.perf_counter(), {(pid, name): work for pid, _, name, work, _ in _processes()}
    time.sleep(seconds)
    now, passed = _processes(), time.perf_counter() - began
    mine, cores, found = set(mine), psutil.cpu_count() or 1, {}
    for _ in range(4):                          # her helpers, and their helpers
        mine |= {pid for pid, parent, *_ in now if parent in mine}

    def path(pid):
        try:
            return psutil.Process(pid).exe()
        except (psutil.Error, OSError):
            return ""
    for pid, _, name, work, size in now:
        if not pid or not name:                 # doing nothing is a program too, on Windows
            continue
        app = re.search(r"/([^/]+)\.app/", path(pid)) if MAC and pid not in mine else None
        one = found.setdefault("Angel" if pid in mine else app[1] if app else name, {"program": name, "cpu": 0.0, "memory": 0, "pids": []})
        one["cpu"] += max(0.0, work - before.get((pid, name), work)) * 100 / passed / cores
        one["memory"] += size
        one["pids"].append(pid)
    some, listed = found.items(), {}
    for key, one in [*sorted(some, key=lambda x: -x[1]["memory"])[:8], *sorted(some, key=lambda x: -x[1]["cpu"])[:8], *(x for x in some if not set(also).isdisjoint(x[1]["pids"]))]:
        one["name"], one["system"] = ("Angel", True) if key == "Angel" else _name(one["program"], path(one["pids"][0]))
        listed[key] = one
    system, rest = [o for o in listed.values() if o["system"] and "itself" in o["name"]], [o for o in listed.values() if not (o["system"] and "itself" in o["name"])]
    if system:                                  # all its parts together
        rest.append({**system[0], "cpu": sum(o["cpu"] for o in system), "memory": sum(o["memory"] for o in system), "pids": [p for o in system for p in o["pids"]]})
    return rest


def with_windows() -> set:
    """The process ids of the programs that have a window"""
    if WINDOWS:
        from hands import minimized, windows
        return {w.pid for w in [*windows(), *minimized()]}
    return {pid for _, pid, *_ in desk._all_windows()}


def close_window(name: str, pids):
    """Ask a program to close, the way its own ✕ does. It can still ask whether to save."""
    pids = set(pids)
    if WINDOWS:
        from hands import minimized, windows
        user32 = ctypes.WinDLL("user32")
        for w in [*windows(), *minimized()]:
            if w.pid in pids:
                user32.PostMessageW(wintypes.HWND(w.hwnd), 0x10, 0, 0)
    elif MAC:
        _apple('tell application "' + re.sub(r'["\\]', "", name) + '" to quit', timeout=8)
    else:
        def ask(d):
            from Xlib import X
            from Xlib.protocol import event
            root = d.screen().root
            for w, pid, *_ in desk._x_windows(d):
                if pid in pids:
                    root.send_event(event.ClientMessage(window=d.create_resource_object("window", w.hwnd), client_type=d.intern_atom("_NET_CLOSE_WINDOW"), data=(32, [0, 2, 0, 0, 0])),
                                    event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            d.flush()
            return True
        if not desk._ask_x(ask, False):
            raise Cannot("I can't reach the windows of this computer")


def alive(pids) -> bool:
    import psutil
    return any(psutil.pid_exists(p) for p in pids)


def started() -> float:
    """When the computer was switched on"""
    import psutil
    return psutil.boot_time()


def system_name() -> str:
    """'Windows 11, version 24H2', 'macOS 15.2', 'Ubuntu 24.04.1 LTS'"""
    if WINDOWS:
        import winreg
        read = {}
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            for name in ("CurrentBuild", "DisplayVersion", "EditionID", "ProductName"):
                with contextlib.suppress(OSError):
                    read[name] = str(winreg.QueryValueEx(key, name)[0])
        build = int(read.get("CurrentBuild") or 0)
        product = read.get("ProductName", "Windows")
        if build >= 22000 and "Server" not in product:          # Windows 11 still calls itself 10 there
            product = "Windows 11"
        product = re.sub(r"^(Windows \d+).*", r"\1", product)
        edition = {"Core": "Home", "CoreSingleLanguage": "Home", "Professional": "Pro", "Education": "Education", "Enterprise": "Enterprise"}.get(read.get("EditionID", ""), "")
        return product + (f" {edition}" if edition else "") + (f", version {read['DisplayVersion']}" if read.get("DisplayVersion") else "")
    if MAC:
        return "macOS " + platform.mac_ver()[0]
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            return re.search(r'^PRETTY_NAME="?([^"\n]+)', f.read(), re.M)[1]
    except (OSError, TypeError):
        return "Linux"


# ── Network ───────────────────────────────────────────────
def address() -> str:
    """The address of this computer in the home network, or ''. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            mine = s.getsockname()[0]
            return "" if mine.startswith(("127.", "0.")) else mine
        except OSError:
            return ""


def _windows_wifi() -> tuple:
    """(is Wi-Fi in use?, its name or '')"""
    try:
        wlan = ctypes.WinDLL("wlanapi")
    except OSError:                             # Windows Server
        return False, ""

    class One(ctypes.Structure):
        _fields_ = [("id", ctypes.c_byte * 16), ("title", wintypes.WCHAR * 256), ("state", wintypes.DWORD)]

    class Some(ctypes.Structure):
        _fields_ = [("count", wintypes.DWORD), ("index", wintypes.DWORD), ("list", One * 8)]
    handle, version, some = wintypes.HANDLE(), wintypes.DWORD(), ctypes.POINTER(Some)()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
        return False, ""
    try:
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(some)):
            return False, ""
        for one in some.contents.list[:min(some.contents.count, 8)]:
            if one.state != 1:                  # connected
                continue
            size, data = wintypes.DWORD(), ctypes.c_void_p()
            if wlan.WlanQueryInterface(handle, ctypes.byref(one, One.id.offset), 7, None, ctypes.byref(size), ctypes.byref(data), None) == 0:
                try:                            # state, mode, name of the profile (256 letters), then the length of the name and the name
                    raw = ctypes.string_at(data, size.value)
                    n = int.from_bytes(raw[520:524], "little")
                    return True, raw[524:524 + min(n, 32)].decode("utf-8", "replace")
                finally:
                    wlan.WlanFreeMemory(data)
            return True, _network_name()        # newer Windows tells the name only to programs that may see where you are
        return False, ""
    finally:
        if some:
            wlan.WlanFreeMemory(some)
        wlan.WlanCloseHandle(handle, None)


def _network_name() -> str:
    """What Windows calls the network it is on. For Wi-Fi that is its name."""
    with _com() as comtypes:
        from comtypes.client import CreateObject
        try:
            for network in CreateObject("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}", dynamic=True).GetNetworks(1):
                return str(network.GetName())
        except (comtypes.COMError, OSError, AttributeError, TypeError):
            pass
    return ""


def wifi() -> tuple:
    """(is Wi-Fi in use?, its name, or '' when the system keeps it to itself)"""
    if WINDOWS:
        return _windows_wifi()
    if MAC:
        m = re.search(r"Hardware Port: Wi-Fi\nDevice: (\w+)", _run("networksetup", "-listallhardwareports")[1])
        if not m:
            return False, ""
        about = _run("ipconfig", "getsummary", m[1])[1]
        name = re.search(r"^\s*SSID : (.+)$", about, re.M)
        if name and "redacted" not in name[1]:
            return True, name[1].strip()
        said = re.search(r"Current Wi-Fi Network: (.+)", _run("networksetup", "-getairportnetwork", m[1])[1])
        return (True, said[1].strip()) if said else (bool(name) or bool(_run("ipconfig", "getifaddr", m[1])[1]), "")
    for line in _run("nmcli", "-t", "-f", "active,ssid", "dev", "wifi", "list", "--rescan", "no")[1].splitlines():
        if line.startswith("yes:"):
            return True, line[4:].replace("\\:", ":")
    name = _run("iwgetid", "-r")[1]
    return bool(name), name


def online() -> tuple:
    """("yes", milliseconds), ("sign in", 0) when a hotel or café shows its own page first, or ("no", 0). A real check, with an empty page of Google or Microsoft."""
    for url, want in (("http://www.gstatic.com/generate_204", b""), ("http://www.msftconnecttest.com/connecttest.txt", b"Microsoft Connect Test")):
        began = time.perf_counter()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Angel desktop companion"}), timeout=4) as r:
                right = r.read(200).strip() == want
                return ("yes", max(1, round((time.perf_counter() - began) * 1000))) if right else ("sign in", 0)
        except (OSError, ValueError):
            continue
    return "no", 0


def country() -> str:
    """The region the user chose for this computer: 'PK', 'US', or ''"""
    if WINDOWS:
        try:
            name = ctypes.create_unicode_buffer(9)
            if ctypes.WinDLL("kernel32").GetUserDefaultGeoName(name, 9) and re.fullmatch(r"[A-Z]{2}", name.value):
                return name.value
        except (OSError, AttributeError):       # an older Windows
            pass
        name = ctypes.create_unicode_buffer(85)
        ctypes.WinDLL("kernel32").GetUserDefaultLocaleName(name, 85)
        m = re.search(r"-([A-Z]{2})$", name.value)
        return m[1] if m else ""
    if MAC:
        return desk.home()[0]
    m = re.match(r"\w+_([A-Z]{2})", os.getenv("LC_MEASUREMENT") or os.getenv("LC_ALL") or os.getenv("LANG") or "")
    return m[1] if m else ""


def fahrenheit() -> bool:
    """Does this computer count warmth in Fahrenheit?"""
    if MAC:
        chosen = _run("defaults", "read", "-g", "AppleTemperatureUnit")[1]
        if chosen:
            return chosen == "Fahrenheit"
    return country() in ("US", "BS", "BZ", "KY", "PW", "LR", "FM", "MH")


# ── Folders ───────────────────────────────────────────────
_KNOWN = {"desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
          "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}", "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}", "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}"}


def _known_folder(guid: str) -> str:
    class Guid(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
    ole, shell, one, path = ctypes.WinDLL("ole32"), ctypes.WinDLL("shell32"), Guid(), ctypes.c_wchar_p()
    ole.CLSIDFromString(guid, ctypes.byref(one))
    try:
        return path.value or "" if shell.SHGetKnownFolderPath(ctypes.byref(one), 0, None, ctypes.byref(path)) == 0 else ""
    finally:
        ole.CoTaskMemFree(path)


def folders() -> dict:
    """{"desktop": path, "documents": ..., "downloads": ..., "pictures": ..., "videos": ..., "music": ...}, wherever OneDrive, iCloud or the language of the system put them"""
    home = desk.HOME
    if WINDOWS:
        found = {name: _known_folder(guid) for name, guid in _KNOWN.items()}
    elif MAC:
        found = {name: os.path.join(home, "Movies" if name == "videos" else name.title()) for name in _KNOWN}
    else:
        found = {name: os.path.join(home, name.title()) for name in _KNOWN}
        with contextlib.suppress(OSError):
            with open(os.path.join(os.getenv("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs"), encoding="utf-8") as f:
                for name, path in re.findall(r'^XDG_(\w+)_DIR="([^"]*)"', f.read(), re.M):
                    name = {"download": "downloads"}.get(name.lower(), name.lower())
                    if name in found:
                        found[name] = path.replace("$HOME", home).rstrip("/")
    return {name: path for name, path in found.items() if path and os.path.isdir(path) and os.path.normcase(path) != os.path.normcase(home)}


def clouds() -> list:
    """OneDrive and iCloud: files there may be outside the usual folders"""
    if WINDOWS:
        return list(dict.fromkeys(p for p in (os.getenv(v) for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")) if p and os.path.isdir(p)))
    icloud = os.path.join(desk.HOME, "Library/Mobile Documents/com~apple~CloudDocs")
    return [icloud] if MAC and os.path.isdir(icloud) else []


def show_in_folder(path: str):
    """Open the folder of a file, with the file marked"""
    if WINDOWS:
        shell = ctypes.WinDLL("shell32")
        shell.ILCreateFromPathW.restype, shell.ILCreateFromPathW.argtypes = ctypes.c_void_p, [wintypes.LPCWSTR]
        shell.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD]
        shell.ILFree.argtypes = [ctypes.c_void_p]
        with _com():
            item = shell.ILCreateFromPathW(os.path.normpath(path))
            if not item:
                raise Cannot("That file isn't there any more")
            try:
                if shell.SHOpenFolderAndSelectItems(item, 0, None, 0):
                    os.startfile(os.path.dirname(path))
            finally:
                shell.ILFree(item)
    elif MAC:
        if not _run("open", "-R", path)[0]:
            raise Cannot("I couldn't open the folder")
    else:
        from pathlib import Path
        uri = Path(path).as_uri()
        if not _run("gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path", "/org/freedesktop/FileManager1",
                    "--method", "org.freedesktop.FileManager1.ShowItems", json.dumps([uri]), "")[0]:
            desk.launch(os.path.dirname(path))


class _Bin(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("bytes", ctypes.c_int64), ("count", ctypes.c_int64)]


_TRASH = os.path.join(os.getenv("XDG_DATA_HOME") or os.path.join(desk.HOME, ".local/share"), "Trash")


def bin_size() -> tuple:
    """(how many things are in the recycle bin, bytes or None)"""
    if WINDOWS:
        info = _Bin(ctypes.sizeof(_Bin))
        if ctypes.WinDLL("shell32").SHQueryRecycleBinW(None, ctypes.byref(info)):
            return 0, 0
        return info.count, info.bytes
    if MAC:
        return int(re.sub(r"\D", "", _apple('tell application "Finder" to count items of trash')) or 0), None
    try:
        return len(os.listdir(os.path.join(_TRASH, "files"))), None
    except OSError:
        return 0, 0


def empty_bin():
    if WINDOWS:
        if ctypes.WinDLL("shell32").SHEmptyRecycleBinW(None, None, 1 | 2 | 4) not in (0, 1):
            raise Cannot("Windows didn't let me empty it. A file in there may still be open")
    elif MAC:
        _apple('tell application "Finder" to empty trash', timeout=120)
    elif not _run("gio", "trash", "--empty", timeout=120)[0]:
        for part in ("files", "info"):
            for item in glob.glob(os.path.join(glob.escape(os.path.join(_TRASH, part)), "*")) + glob.glob(os.path.join(glob.escape(os.path.join(_TRASH, part)), ".[!.]*")):
                shutil.rmtree(item, ignore_errors=True) if os.path.isdir(item) and not os.path.islink(item) else os.remove(item)
