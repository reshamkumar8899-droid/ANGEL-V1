"""Opens Angel on Windows without a black window. A small picture says that she is waking up. When something is wrong, a normal message says what to do."""
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
if sys.stdout is None:
    sys.stdout = sys.stderr = open(os.devnull, "w")

NO_INTERNET = "Angel couldn't get everything she needs.\n\nCheck your internet, then open her again. If that doesn't help, run the installer once more: your settings and chats stay."


class Splash:
    """Her picture and one line, in a small window that never takes the keyboard. Without tkinter there is just nothing to see."""

    def __init__(self, text: str):
        self.text, self.closed, self.window = text, False, None

    def close(self):
        self.closed = True

    def show(self, busy):
        """Stay until busy() says no, or somebody calls close()"""
        try:
            self._make()
        except Exception as e:                  # Python without tkinter, or no screen
            starting.log(f"No picture: {type(e).__name__}")
            self.window = None
        shown = time.time()
        while busy():
            if self.window:
                try:
                    if self.closed and time.time() - shown > 0.7:
                        self.window.destroy()
                        self.window = None
                        continue
                    dots = "." * (1 + int((time.time() - shown) * 2) % 3)
                    self.label.config(text=self.text + dots)
                    self.window.update()
                except Exception:
                    self.window = None
            time.sleep(0.04)
        if self.window:
            try:
                self.window.destroy()
            except Exception:
                pass

    def _make(self):
        import ctypes
        import tkinter
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
        w = self.window = tkinter.Tk()
        w.withdraw()
        w.overrideredirect(True)
        big = w.winfo_fpixels("1i") / 96
        n = lambda px: round(px * big)  # noqa: E731
        back = "#0b1726"
        w.configure(bg=back)
        if starting.picture("png"):
            self.face = tkinter.PhotoImage(file=starting.picture("png"), master=w)
            self.face = self.face.subsample(max(1, round(self.face.width() / n(56))))
            tkinter.Label(w, image=self.face, bg=back, bd=0).place(x=n(20), rely=0.5, anchor="w")
        self.label = tkinter.Label(w, text=self.text, fg="#e8eef8", bg=back, font=("Segoe UI", 11), justify="left", anchor="w", wraplength=n(230))
        self.label.place(x=n(92 if starting.picture("png") else 24), rely=0.5, anchor="w")
        wide, high = n(340), n(92)
        w.geometry(f"{wide}x{high}+{(w.winfo_screenwidth() - wide) // 2}+{int(w.winfo_screenheight() * 0.72) - high // 2}")
        w.attributes("-topmost", True)
        w.update_idletasks()
        try:                                    # round corners on Windows 11, and it never takes the keyboard
            user32 = ctypes.windll.user32
            handle = user32.GetParent(w.winfo_id()) or w.winfo_id()
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 33, ctypes.byref(ctypes.c_int(2)), 4)
            user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x08000000 | 0x80)
        except (OSError, AttributeError):
            pass
        w.deiconify()


def open_her(args, splash) -> str:
    """Start angel.py and wait until she is there. Gives what went wrong, in words for the user, or ""."""
    starting.log("Opening")
    her = subprocess.Popen([starting.PYTHON[:-4] + "w.exe", "angel.py", *args], cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    began = time.time()
    while time.time() - began < 120:
        code = her.poll()
        if code == starting.BUSY:
            return ("Angel can't open, because another program is in her place. That can also be another Angel, for example of somebody else who uses this computer.\n\n"
                    "Close it, or restart the computer. Then open her again.")
        if code is not None and code:
            update.works()                      # writes down why
            return "Angel couldn't start.\n\nOpen her again. If that doesn't help, run the installer once more: your settings and chats stay."
        if code == 0:                           # she was here already, or she was closed again
            return ""
        now = starting.knock("awake?")
        if now == "here" or now == "awake" and time.time() - began > 30:
            return ""
        if time.time() - began > 30:
            splash.close()
        time.sleep(0.25)
    starting.log("She takes very long to start")
    return ""


def work(args, splash) -> str:
    before = os.environ.pop("ANGEL_AFTER", "")
    if before.isdigit() and not starting.wait_gone(int(before)):
        subprocess.run(["taskkill", "/f", "/pid", before], capture_output=True, **starting.QUIET)
    if "apply" in args:
        args.remove("apply")
        splash.text = "Angel is changing into her new version"
        if update.apply():
            wrong = open_her(args, splash)
            if not wrong and starting.knock("awake?") in ("awake", "here"):
                update.arrived()
                return ""
            starting.log(f"The new version didn't open: {wrong or 'no answer'}")
            starting.knock("close")
            time.sleep(1)
            update.back()
        os.environ.pop("ANGEL_UPDATING", None)
        update.clean_up()
        splash.text = "Angel is waking up"
    else:
        update.mend()
    if not starting.prepared():
        splash.text = "Angel is getting ready. This can take a few minutes"
        if not starting.set_up() and not os.path.exists(os.path.join(HERE, ".venv", "installed.txt")):
            return NO_INTERNET
        splash.text = "Angel is waking up"
    return open_her(args, splash)


def main(args) -> None:
    if not os.environ.get("ANGEL_AFTER"):
        if "auto" not in args and starting.knock("come back") in ("ok", "starting") or "auto" in args and starting.knock("auto") == "ok":
            return
        if update.going_on():                   # opened by hand in the middle of an update: she comes by herself
            return
    splash, wrong = Splash("Angel is waking up"), []

    def go():
        try:
            wrong.append(work(args, splash))
        except Exception as e:
            starting.log(f"Start: {type(e).__name__}: {e}")
            wrong.append("Angel couldn't start.\n\nOpen her again. If that doesn't help, run the installer once more: your settings and chats stay.")
    worker = threading.Thread(target=go, daemon=True)
    worker.start()
    if "auto" in args:                          # with the computer: quietly
        worker.join()
    else:
        splash.show(worker.is_alive)
    if wrong and wrong[0]:
        starting.log(wrong[0]) if "auto" in args else starting.tell(wrong[0])


if __name__ == "__main__":
    try:
        import starting
        import update
        starting.real_output()
        main(sys.argv[1:])
    except ImportError as e:                    # files are missing
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"Some of Angel's files are missing ({e.name}).\n\nRun the installer once more: your settings and chats stay.", "Angel", 0x10030)
