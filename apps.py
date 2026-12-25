"""What Angel makes: small apps (one HTML file each, tested in a hidden browser) and programs in C, Python and others
(one source file each, compiled first, then opened in VS Code)."""
import html
import os
import re
import shutil
import subprocess
import sys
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
    return re.sub(r"<!DOCTYPE html[^>]*>", lambda first: first[0] + POLICY, page, count=1, flags=re.I)      # before everything that could run


def browser():
    if sys.platform == "darwin":
        places = (os.path.join(base, f"{n}.app", "Contents", "MacOS", n) for base in ("/Applications", os.path.expanduser("~/Applications")) for n in ("Google Chrome", "Microsoft Edge", "Chromium"))
        return next((p for p in places if os.path.isfile(p)), None)
    if os.name != "nt":
        return next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"))), None)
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
                                "--dump-dom", "file:///" + path.replace("\\", "/").lstrip("/")],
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
        subprocess.Popen([exe, "--app=file:///" + path.replace("\\", "/").lstrip("/").replace(" ", "%20"), "--window-size=460,720"])
    elif os.name != "nt":
        import desk
        desk.launch(path)
    else:
        os.startfile(path)


# ── Programs in a real programming language ───────────────
WRITE_CODE = """You write small, complete {language} programs for someone who is learning.
Reply with ONE whole source file in one code block and nothing else. Only the standard library, and it must build without warnings.
Make exactly what was asked, with every feature really working. It runs in a console window: say clearly what to type, survive wrong input,
and go on until the user chooses to leave. A few short comments. No files, no internet and no system commands, unless that is what was asked.
In Java the class with main is called Main, and there is no package line."""

_THING = (r"(?:program\w*|code|coding|language|lang|script|file|app\w*|project|game|software|calculator|converter|timer|clock|quiz|tracker|counter|"
          r"to-?do list|tic.?tac.?toe|snake)")
LANGUAGES = {       # name: (file ending, how people say it)
    "C++": ("cpp", r"c ?\+\+|(?:c|see|sea)[ -]plus[ -]plus|cpp"), "C#": ("cs", r"c ?#|(?:c|see|sea)[ -]sharp"),
    "C": ("c", r"(?:c|see|sea|cee)(?![ -]?(?:\+|#|:|plus\b|sharp\b|drive\b|disk\b|major\b|minor\b))"),
    "Python": ("py", r"python"), "JavaScript": ("js", r"javascript|node(?: ?js)?"), "Java": ("java", r"java"),
    # these can't be tested here, but a web page would be the wrong answer
    "TypeScript": ("ts", r"typescript"), "Rust": ("rs", r"rust"), "Go": ("go", r"golang|go(?= (?:lang|language|programming|code)\b)"), "PHP": ("php", r"php"),
    "Ruby": ("rb", r"ruby"), "Kotlin": ("kt", r"kotlin"), "Swift": ("swift", r"swift"), "Lua": ("lua", r"lua"), "Visual Basic": ("vb", r"visual basic|vb ?\.?net")}
_SPOKEN = {name: re.compile(rf"(?:\b(?:in|use|using|with|into) (?:the |turbo |ansi )?{'c' if name == 'C' else f'(?:{said})'}(?![\w+#:])(?![ -]?(?:plus|sharp|drive|disk|major|minor|edition)\b)"
                            rf"|(?<![\w+#]){'c' if name == 'C' else f'(?:{said})'} (?:me|mein)\b"            # Hindi for "in c"
                            rf"|(?<![\w+#])(?:{said}) (?:[\w-]+ )?{_THING}\b)", re.I) for name, (_, said) in LANGUAGES.items()}
IN_VS_CODE = re.compile(r"\b(?:vs|v s|visual studio) ?code\b", re.I)
WEB_PAGE = re.compile(r"\b(?:html5?|css|web ?(?:site|page|app))\b", re.I)
# Only for starting a program: these can change or send things, so then the user starts it, not Angel
_POWERFUL = re.compile(r"\b_*w?(?:system|popen|exec\w*|spawn\w*|unlink|rename|rmdir|fopen|freopen|CreateProcess\w*|ShellExecute\w*|WinExec|LoadLibrary\w*|eval|open|import__)\s*\("
                       r"|(?<!\.)\b_*w?remove\s*\("      # items.remove(x) only changes a list
                       r"|#\s*include\s*[<\"](?:windows|winsock2?|wininet|winhttp|urlmon|shellapi|shlobj|io|unistd|process|direct|fstream|filesystem|sys/socket)\b"
                       r"|\b(?:import|from)\s+(?:[\w.]+(?:\s+as\s+\w+)?\s*,\s*)*(?:os|subprocess|shutil|socket|ctypes|urllib|requests|http|pathlib|webbrowser|smtplib|ftplib|winreg|importlib|multiprocessing)\b"
                       r"|child_process|(?:require\(|import\(|\bfrom|\bimport)\s*['\"](?:node:)?(?:fs|net|https?|dgram|tls)\b"
                       r"|\bfetch\(|ProcessBuilder|Runtime\.getRuntime|java\.(?:nio|net)\b|java\.io\.File|\bnew\s+(?:File\w*|PrintWriter|RandomAccessFile)\s*\(\s*(?!System\b)|System\.(?:IO|Net|Diagnostics)\b", re.I)


def language(text):
    """'make a calculator in vs code in c programming' -> 'C'. Empty when no programming language is named."""
    text = IN_VS_CODE.sub("editor", text)
    name = next((name for name, said in _SPOKEN.items() if said.search(text)), "")
    return "" if name in ("JavaScript", "TypeScript") and WEB_PAGE.search(text) else name       # "a website using javascript" is a web page


_CONVERT = re.compile(r"\b((?:convert|change|translate|turn|rewrite|port|switch) (?:it|(?:the|this|that|my) (?:\w+ )?(?:program|code|app|game|calculator))) (?:in|to|into) ", re.I)
_FILLER = re.compile(r"\bnot (?:in |an? |the )*(?:web )?[\w+#]+|\b(?:no|but|please|angel|now|again|i|said|meant|want|told|you|it|do|write|make|give|me|code|use|in|using|with|the|a|same|thing|convert|turn|change|to|into|"
                     r"language|lang|program\w*|instead|editor)\b|[,.!]", re.I)


def other_language(text):
    """'no, in C++' or 'convert it to python', said about the program she just made -> the language. Empty for anything else."""
    text = IN_VS_CODE.sub("editor", text)
    if _CONVERT.search(text):
        return language(_CONVERT.sub(r"\1 in ", text))
    left = " ".join(_FILLER.sub(" ", text).split()).lower()         # only the language may be left
    hint = r"\b(?:language|lang|program\w*)\b" if left in ("see", "sea", "cee", "go") else r"\b(?:in|to|into|using|with|use|said|meant|language|lang|program\w*)\b"
    if not re.search(hint, text, re.I):
        return ""
    return next((name for name, (_, said) in LANGUAGES.items() if left == name.lower() or re.fullmatch(said, left)), "")


def language_of(path):
    return next((name for name, (end, _) in LANGUAGES.items() if path.endswith("." + end)), "")


def so_far(text):
    """The code in an answer that is still being written, without the words and marks around it."""
    page = re.search(r"<!DOCTYPE html.*", text, re.S | re.I)
    block = re.search(r"```[^\n]*\n(.*)", text, re.S)
    code = page[0] if page else block[1] if block else "" if "`" in text[:12] or not re.search(r"[;={(]", text) else text
    return re.sub(r"\n?`{1,2}$", "", code.split("```")[0])


def clean_code(text):
    """The source file in an answer."""
    blocks = re.findall(r"```[^\n]*\n(.*?)```", text or "", re.S)       # the longest: a short one may only say how to start it
    code = (max(blocks, key=len) if blocks else text or "").strip()
    if not blocks and ("```" in code or not re.search(r"[;={(]", code)):      # cut off halfway, or only words
        return ""
    return code + "\n" if len(code) > 20 else ""


def tool(name):
    """A compiler or program on this computer, also when it isn't on the PATH."""
    places = [os.path.join(r"C:\\", *p, "bin", name + ".exe") for p in (("msys64", "ucrt64"), ("msys64", "mingw64"), ("MinGW",), ("TDM-GCC-64",))]
    return shutil.which(name) or next((p for p in places if os.path.isfile(p)), None)


def finished(path):
    """Where the finished program of a C or C++ file lands: calculator.exe, or calculator on a Mac and on Linux"""
    return os.path.splitext(path)[0] + (".exe" if os.name == "nt" else "")


def build(name, path):
    """Compile or check a source file. Returns (mistake, was it tested?). The finished program of C and C++ lands next to the file."""
    folder, plain = os.path.split(path)
    exe = tool({"C": "gcc", "C++": "g++", "JavaScript": "node", "Java": "javac"}.get(name, "-"))
    if name == "Python":
        try:
            compile(open(path, encoding="utf-8").read(), plain, "exec")
            return "", True
        except (SyntaxError, ValueError) as e:
            return f"line {getattr(e, 'lineno', '?')}: {e}", True
    if not exe:
        return "", False
    if name == "Java":
        for old in os.listdir(folder):
            if old.endswith(".class"):
                os.remove(os.path.join(folder, old))
    how = {"C": [exe, plain, "-o", finished(plain), "-Wall", "-lm"], "C++": [exe, plain, "-o", finished(plain), "-Wall", *(["-static"] if os.name == "nt" else [])],
           "JavaScript": [exe, "--check", plain], "Java": [exe, "-encoding", "UTF-8", plain]}[name]      # -static: it runs without the DLLs of the compiler
    done = finished(path)
    if name in ("C", "C++") and os.path.exists(done):       # still running: it can't be replaced, but it can be moved
        for spare in (f"{done}.old{i}" for i in range(20)):
            try:
                os.replace(done, spare)
                break
            except OSError:
                continue
    for old in os.listdir(folder):
        if ".exe.old" in old:
            try:
                os.remove(os.path.join(folder, old))
            except OSError:
                pass
    env = {**os.environ, "PATH": os.path.dirname(exe) + os.pathsep + os.environ.get("PATH", "")}
    try:
        r = subprocess.run(how, cwd=folder, env=env, capture_output=True, timeout=60, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return f"it could not be built ({type(e).__name__})", True
    if name == "Java" and r.returncode == 0 and (not os.path.isfile(os.path.join(folder, "Main.class")) or re.search(r"^\s*package\s", open(path, encoding="utf-8").read(), re.M)):
        return "the class with main must be called Main, without a package line", True
    return ("" if r.returncode == 0 else (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:1500] or "it could not be built"), True


def new_place(name, title):
    """A new folder for a program: Angel apps/Calculator in C/calculator.c"""
    title = re.sub(r"[^\w -]+", "", title).strip()[:40] or "Program"
    label = {"C++": "Cpp", "C#": "CSharp"}.get(name, name)
    folder, n = os.path.join(FOLDER, f"{title} in {label}"), 2
    while os.path.exists(folder):
        folder, n = os.path.join(FOLDER, f"{title} in {label} {n}"), n + 1
    os.makedirs(folder)
    file = "Main" if name == "Java" else re.sub(r"\W+", "_", title.lower()).strip("_") or "program"
    return os.path.join(folder, f"{file}.{LANGUAGES[name][0]}")


def title_of(request):
    """'make me a calculator in c' -> 'Calculator'"""
    m = re.search(r"\b(calculator|converter|timer|stopwatch|clock|quiz|tracker|counter|to-?do list|tic.?tac.?toe|snake|guessing game|game|table|pattern)\b", request, re.I)
    return m[1].capitalize() if m else "Program"


def vs_code():
    if os.name != "nt":
        places = [shutil.which("code"), "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"]
        return next((p for p in places if p and os.path.isfile(p)), None)
    found = shutil.which("code")
    places = [os.path.join(os.path.dirname(os.path.dirname(found)), "Code.exe")] if found else []
    places += [os.path.join(os.getenv(base, ""), *rest, "Microsoft VS Code", "Code.exe") for base, rest in (("LOCALAPPDATA", ["Programs"]), ("ProgramFiles", []))]
    return next((p for p in places if os.path.isfile(p)), None)


def edit(path):
    """Show a file in VS Code, or in Notepad when that isn't installed. Returns the name of the editor."""
    code = vs_code()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ELECTRON_", "VSCODE_"))}
    if not code and os.name != "nt":
        subprocess.Popen(["open", "-t", path] if sys.platform == "darwin" else ["xdg-open", path], env=env)
        return "your text editor"
    subprocess.Popen([code, "--new-window", path] if code else ["notepad.exe", path], env=env)
    return "VS Code" if code else "Notepad"


def powerful(path):
    return bool(_POWERFUL.search(open(path, encoding="utf-8", errors="replace").read()))


def changed(path):
    """Was the source edited after the program was built?"""
    done = os.path.join(os.path.dirname(path), "Main.class") if path.endswith(".java") else finished(path)
    return language_of(path) in ("C", "C++", "Java") and (not os.path.isfile(done) or os.path.getmtime(path) > os.path.getmtime(done) + 1)


def _run_here(name, exe, path):
    """The same on a Mac and on Linux."""
    import shlex

    import desk
    with_ = "" if name in ("C", "C++") else sys.executable if name == "Python" else tool({"JavaScript": "node", "Java": "java"}.get(name, "-"))
    if with_ is None or not with_ and not os.path.isfile(exe):
        return False
    what = [exe] if not with_ else [with_, "Main" if name == "Java" else path]
    start = os.path.join(os.path.dirname(path), "start.command")
    with open(start, "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\ncd {shlex.quote(os.path.dirname(path))}\n{shlex.join(what)}\necho\nprintf "Press Enter to close. "\nread -r _\n')
    os.chmod(start, 0o755)
    command = ["open", start] if desk.MAC else desk.terminal([start])
    if command:
        subprocess.Popen(command, start_new_session=True)
    return bool(command)


def run(path):
    """Start a program in its own console window, which stays open. Returns False when this computer can't."""
    name, exe = language_of(path), finished(path)
    if os.name != "nt":
        return _run_here(name, exe, path)
    if name in ("C", "C++"):
        if not os.path.isfile(exe):
            return False
        what = f'"{exe}"'
    else:
        # Her own Python: the first "python" on the PATH may only be a link to the Store
        own = os.path.join(os.path.dirname(sys.executable), "python.exe")
        with_ = own if name == "Python" and os.path.isfile(own) else tool({"Python": "python", "JavaScript": "node", "Java": "java"}.get(name, "-"))
        if not with_:
            return False
        what = f'"{with_}" ' + ("Main" if name == "Java" else f'"{path}"')
    # 65001 is UTF-8: otherwise the window shows garbage for signs such as √ and ÷
    subprocess.Popen(f'cmd.exe /k "chcp 65001>nul & {what}"', cwd=os.path.dirname(path), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    return True
