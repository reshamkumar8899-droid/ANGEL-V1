"""Small apps Angel makes: one HTML file each, tested in a hidden browser before anyone sees it."""
import html
import os
import re
import subprocess
import tempfile

FOLDER = os.path.join(os.path.expanduser("~"), "Angel apps")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

WRITE = """You write small, complete web apps for someone who is not technical.
Reply with ONE full HTML file and nothing else: start with <!DOCTYPE html>, end with </html>.
All CSS and JavaScript goes inside the file. No outside files, links, fonts or libraries: it runs without internet.
Every button and feature must really work, with mouse and keyboard, also in a small window.
Never use alert, prompt, confirm or eval. Give it a short <title>. Make it pretty, clear and easy to use."""

# The app may only use what is in its own file: nothing can be sent or loaded.
POLICY = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
          "script-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; form-action 'none'\">")
# For the test only: write mistakes where the test can read them
CATCH = ("<script>window.__bad=[];addEventListener('error',e=>__bad.push(e.message||'error'),true);"
         "addEventListener('load',()=>setTimeout(()=>{document.documentElement.setAttribute('data-test',"
         "__bad.length?'bad: '+__bad.slice(0,3).join(' | '):'good')},600))</script>")


def clean(text):
    """The HTML file in an answer, with the no-internet rule put in. Empty when it isn't whole."""
    m = re.search(r"<!DOCTYPE html.*</html>", text or "", re.S | re.I)
    if not m or not re.search(r"<head[^>]*>", m[0], re.I):
        return ""
    page = m[0].replace(POLICY, "")
    return re.sub(r"<head[^>]*>", lambda h: h[0] + POLICY, page, count=1, flags=re.I)


def browser():
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        for exe in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
            path = os.path.join(os.getenv(base, ""), exe)
            if os.path.isfile(path):
                return path
    return None


def test(page):
    """Open it in a hidden browser. Returns the mistake, or "" when it opens without one."""
    exe = browser()
    if not exe:
        return ""
    with tempfile.TemporaryDirectory(prefix="angel-app-", ignore_cleanup_errors=True) as folder:
        path = os.path.join(folder, "app.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(page.replace(POLICY, POLICY + CATCH, 1))
        try:
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                                f"--user-data-dir={os.path.join(folder, 'profile')}", "--virtual-time-budget=4000",
                                "--dump-dom", "file:///" + path.replace("\\", "/")],
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return "it never finished opening"
    m = re.search(r'data-test="([^"]*)"', r.stdout.decode("utf-8", "replace"))
    if not m:
        return "it never finished opening"
    return "" if m[1] == "good" else html.unescape(m[1])[5:300]


def save(page, path=None):
    """Keep it in the "Angel apps" folder. A new app never replaces another one."""
    os.makedirs(FOLDER, exist_ok=True)
    if not path:
        m = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
        name = re.sub(r"[^\w -]+", "", html.unescape(m[1]) if m else "").strip()[:40] or "App"
        path, n = os.path.join(FOLDER, name + ".html"), 2
        while os.path.exists(path):
            path, n = os.path.join(FOLDER, f"{name} {n}.html"), n + 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def show(path):
    """Open it in its own window."""
    exe = browser()
    if exe:
        subprocess.Popen([exe, "--app=file:///" + path.replace("\\", "/").replace(" ", "%20"), "--window-size=460,720"])
    else:
        os.startfile(path)
