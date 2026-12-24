"""Luna: GPT-6 Luna through the user's own ChatGPT login, with no key.

Angel runs the official Codex program that comes with the ChatGPT desktop app and talks to it
over its app-server (one JSON message per line). Method from Freefall (MIT), see CREDITS.md.

- Angel never opens, copies or sends the login file. Codex signs in by itself.
- Codex gets nothing but the question: no shell, files, browser, apps or MCP servers, an empty
  folder, read-only, nothing approved, nothing saved. If it starts any tool, the answer is thrown away.
"""
import atexit
import base64
import glob
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

MODEL = os.getenv("LUNA_MODEL", "gpt-6-luna")
OFF = ("shell_tool", "unified_exec", "apps", "plugins", "browser_use", "browser_use_external", "computer_use",
       "in_app_browser", "image_generation", "view_image", "multi_agent", "multi_agent_v2", "memories", "hooks",
       "goals", "sleep_tool", "tool_suggest", "web_search_request", "web_search_cached", "standalone_web_search",
       "skill_mcp_dependency_install", "request_permissions_tool")
ALLOWED = {"userMessage", "agentMessage", "reasoning", "plan", "contextCompaction"}
KEEP = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME",
        "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "TEMP", "TMP", "HOME", "USER", "LOGNAME", "TMPDIR", "LANG", "SSL_CERT_FILE", "CODEX_HOME", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"}
STUCK = 15              # seconds to wait for a Codex that doesn't read what we send
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class LunaError(Exception):
    """Luna can't answer. `limit` means the free amount is used up for now."""
    def __init__(self, text, limit=False):
        super().__init__(text)
        self.limit = limit


def find():
    """The Codex program installed by the ChatGPT app, newest first."""
    if os.name != "nt":
        home = os.path.expanduser("~")
        places = ["/Applications/ChatGPT.app/Contents/Resources/codex", "/Applications/Codex.app/Contents/Resources/codex", shutil.which("codex"),
                  "/opt/homebrew/bin/codex", "/usr/local/bin/codex", os.path.join(home, ".local", "bin", "codex")]
        return next((p for p in places if p and os.path.isfile(p)), None)
    here = os.path.join(os.getenv("LOCALAPPDATA", ""), "OpenAI", "Codex", "bin", "*", "codex.exe")
    found = sorted(glob.glob(here), key=os.path.getmtime, reverse=True)
    return found[0] if found else None


def _env():
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP}      # no keys or tokens
    if os.name != "nt":                         # Codex from npm needs Node.js, which is next to it
        env["PATH"] = os.pathsep.join(dict.fromkeys([os.path.dirname(p) for p in (find(), shutil.which("node")) if p] + ["/usr/bin", "/bin"]))
        return env
    root = env.get("SystemRoot") or env.get("SYSTEMROOT") or r"C:\Windows"
    env["PATH"] = os.pathsep.join([os.path.join(root, "System32"), root])
    return env


class Luna:
    def __init__(self, program=None, model=MODEL):
        self.program, self.model = program or find(), model
        self.plan = None
        self._proc, self._folder = None, None
        self._ids, self._waiting, self._threads = 0, {}, {}
        self._write, self._starting = threading.Lock(), threading.Lock()

    # ── Starting Codex, locked down ──────────────────────────
    def _run(self, *args):
        r = subprocess.run([self.program, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=25, stdin=subprocess.DEVNULL, env=_env(), cwd=self._folder, creationflags=NO_WINDOW)
        if r.returncode:
            raise LunaError("Codex didn't answer")
        return r.stdout

    def _command(self):
        known = {line.split()[0] for line in self._run("features", "list").splitlines() if line.strip()}
        if "shell_tool" not in known:
            raise LunaError("this Codex can't be locked down")
        flags = [x for f in OFF if f in known for x in ("--disable", f)]
        command = [self.program, "app-server", *flags, "-c", 'web_search="disabled"']
        self._off = set()
        for server in json.loads(self._run(*flags, "mcp", "list", "--json")):
            name = server["name"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                raise LunaError("a Codex add-on can't be turned off")
            self._off.add(name)
            command += ["-c", f"mcp_servers.{name}.enabled=false"]
        return command

    def start(self):
        with self._starting:
            if self._proc and self._proc.poll() is None:
                return
            self.program = self.program or find()       # the app may be installed by now
            if not self.program:
                raise LunaError("the ChatGPT app isn't installed")
            self._folder = self._folder or tempfile.mkdtemp(prefix="angel-luna-")
            try:
                command = self._command()
                self._proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.DEVNULL, env=_env(), cwd=self._folder,
                                              creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as e:
                raise LunaError(f"couldn't start Codex ({type(e).__name__})") from e
            threading.Thread(target=self._read, args=(self._proc,), daemon=True).start()
            try:
                self.request("initialize", {"clientInfo": {"name": "angel", "title": "Angel", "version": "1.0"},
                                            "capabilities": {"experimentalApi": True}}, 30)
                self._send({"method": "initialized"})
                account = (self.request("account/read", {}, 30) or {}).get("account")
                if not account:
                    raise LunaError("you aren't signed in to the ChatGPT app")
                self.plan = account.get("planType")
                cursor = None
                while True:                     # every add-on must really be off
                    page = self.request("mcpServerStatus/list", {"detail": "toolsAndAuthOnly",
                                                                 **({"cursor": cursor} if cursor else {})}, 30)
                    if any(s.get("name") not in self._off or s.get("tools") for s in page["data"]):
                        raise LunaError("a Codex add-on is still on")
                    cursor = page.get("nextCursor")
                    if not cursor:
                        break
            except (LunaError, KeyError, TypeError) as e:
                self.close()
                raise e if isinstance(e, LunaError) else LunaError("Codex gave an unexpected answer") from e

    def close(self):
        proc, self._proc = self._proc, None
        if proc and proc.poll() is None:
            proc.kill()

    # ── Messages ─────────────────────────────────────────────
    def _send(self, message):
        proc = self._proc
        try:
            with self._write:
                stuck = threading.Timer(STUCK, proc.kill)      # a Codex that stopped reading would block us forever
                stuck.daemon = True
                stuck.start()
                try:
                    proc.stdin.write((json.dumps(message) + "\n").encode())
                    proc.stdin.flush()
                finally:
                    stuck.cancel()
        except (AttributeError, OSError, ValueError) as e:
            raise LunaError("Codex stopped") from e

    def _read(self, proc):
        for line in proc.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if "method" in m:
                box = self._threads.get((m.get("params") or {}).get("threadId"))
                if "id" in m:                   # Codex asks for something: always no
                    try:
                        self._send({"id": m["id"], "error": {"code": -32601, "message": "not allowed"}})
                    except LunaError:
                        pass
                if box:
                    box.put(m)
            elif m.get("id") in self._waiting:
                self._waiting.pop(m["id"]).put(m)
        for box in [*self._waiting.values(), *self._threads.values()]:
            box.put(None)

    def request(self, method, params, timeout=30):
        with self._write:
            self._ids += 1
            number = self._ids
        proc, box = self._proc, queue.Queue()
        self._waiting[number] = box
        self._send({"method": method, "id": number, "params": params})
        try:
            m = box.get(timeout=timeout)
        except queue.Empty:
            self._waiting.pop(number, None)
            if proc is self._proc:              # it hangs: start a fresh one next time
                self.close()
            raise LunaError("no answer in time") from None
        if m is None:
            raise LunaError("Codex stopped")
        if "error" in m:
            raise self._problem(m["error"])
        return m.get("result")

    @staticmethod
    def _problem(error):
        text = json.dumps(error)
        limit = bool(re.search(r"usage.?limit|rate.?limit|quota|too many requests|\b429\b", text, re.I))
        return LunaError(str((error or {}).get("message") or "unknown problem")[:200], limit)

    # ── One question ─────────────────────────────────────────
    def stream(self, system, prompt, image=None, timeout=45, effort="low", tick=None):
        """Yield the answer piece by piece. Raises LunaError when Luna can't finish.
        tick() is called all the time while waiting: what it raises ends the question."""
        self.start()
        thread = self.request("thread/start", {
            "baseInstructions": system, "model": self.model, "sandbox": "read-only", "approvalPolicy": "never",
            "ephemeral": True, "cwd": self._folder, "config": {"web_search": "disabled"}, "serviceName": "angel"})
        name = thread["thread"]["id"]
        box = self._threads[name] = queue.Queue()
        turn, done, end = None, False, time.time() + timeout
        try:
            items = [{"type": "text", "text": prompt, "text_elements": []}]
            if image:
                items.insert(0, {"type": "image", "url": "data:image/jpeg;base64," + base64.b64encode(image).decode()})
            turn = self.request("turn/start", {"threadId": name, "input": items, "effort": effort})["turn"]["id"]
            while True:
                if tick:
                    tick()
                left = max(0.1, end - time.time())
                try:
                    m = box.get(timeout=min(left, 0.1) if tick else left)
                except queue.Empty:
                    if tick and time.time() < end:
                        continue
                    raise LunaError("no answer in time") from None
                if m is None:
                    raise LunaError("Codex stopped")
                method, p = m["method"], m.get("params") or {}
                if "id" in m or method == "item/started" and (p.get("item") or {}).get("type") not in ALLOWED:
                    raise LunaError("Codex tried to use a tool")
                if method == "item/agentMessage/delta":
                    yield p.get("delta") or ""
                elif method == "error" and not p.get("willRetry"):
                    raise self._problem(p.get("error"))
                elif method == "turn/completed":
                    done = True
                    if p["turn"].get("status") != "completed":
                        raise self._problem(p["turn"].get("error"))
                    return
        finally:
            self._threads.pop(name, None)
            if turn and not done:
                try:
                    self._send({"method": "turn/interrupt", "id": 0, "params": {"threadId": name, "turnId": turn}})
                except LunaError:
                    pass

    def ask(self, system, prompt, **more):
        return "".join(self.stream(system, prompt, **more)).strip()


_all = []
atexit.register(lambda: [x.close() for x in _all])


def make():
    luna = Luna()
    _all.append(luna)
    return luna
