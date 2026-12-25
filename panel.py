"""What the settings window shows and does: voices to listen to, the microphone, her brains, what she remembers, chats, and what she did on the computer.
settings.message() brings the messages of the window here. tell(data) answers the window that asked, engine._emit() tells all of them."""

import asyncio
import datetime
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time

import keeping
import languages
import settings
import soul

HERE = os.path.dirname(os.path.abspath(__file__))
MAC, NT = soul._HERE == "mac", os.name == "nt"
OLLAMA = "http://127.0.0.1:11434"


# ── What she did on the computer ──────────────────────────
class Journal:
    """The last jobs: when, what the user asked, the steps in plain words, how it ended. Kept in her memory file, and only while the user wants that."""
    MOST = 500
    changed = staticmethod(lambda: None)        # called after every change: the settings window shows it at once

    def __init__(self, memory):
        self._memory, self._now, self._gate = memory, None, threading.Lock()
        with memory._lock:
            memory._conn.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, asked TEXT NOT NULL, steps TEXT NOT NULL, result TEXT NOT NULL, state TEXT NOT NULL)")
            memory._conn.commit()

    @staticmethod
    def _short(text: str, most: int) -> str:
        text = re.sub(r"\s+", " ", str(text)).strip()
        return text if len(text) <= most else text[:most - 1].rstrip() + "…"

    def begin(self, asked: str):
        with self._gate:
            self._now = {"at": time.time(), "asked": self._short(asked, 300), "steps": []} if settings.on("KEEP_JOBS") else None

    def step(self, what: str, words="", ok=True):
        """words: what she typed. Only the beginning of it is kept."""
        with self._gate:
            if self._now is not None and len(self._now["steps"]) < 200:
                words = self._short(words, 60)
                self._now["steps"].append([self._short(what, 160) + (f": {words}" if words else ""), bool(ok)])

    def end(self, result: str, state: str):
        """state: "done", "stopped" or "problem\""""
        with self._gate:
            job, self._now = self._now, None
        if job is None or not settings.on("KEEP_JOBS"):
            return
        try:
            with self._memory._lock:
                conn = self._memory._conn
                conn.execute("INSERT INTO jobs (at, asked, steps, result, state) VALUES (?, ?, ?, ?, ?)", (job["at"], job["asked"], json.dumps(job["steps"], ensure_ascii=False), self._short(soul.plain(result), 400), state))
                conn.execute("DELETE FROM jobs WHERE id NOT IN (SELECT id FROM jobs ORDER BY id DESC LIMIT ?)", (self.MOST,))
                conn.commit()
            self.changed()
        except sqlite3.Error as e:              # a full disk must not end a job
            print(f"[Angel] Couldn't write down the job: {e}")

    def note(self, asked: str, result: str, steps=()):
        """A job of one step: "open Spotify\""""
        self.begin(asked)
        for step in steps:
            self.step(step)
        self.end(re.sub(r"\[gesture:\w+\]\s*", "", result), "problem" if re.match(r"(?:\[gesture:sad\] ?)?(?:Couldn't|That didn't|I can't|I couldn't)", result) else "done")

    def list(self) -> list:
        with self._memory._lock:
            rows = self._memory._conn.execute("SELECT id, at, asked, steps, result, state FROM jobs ORDER BY id DESC LIMIT ?", (self.MOST,)).fetchall()
        return [{"id": i, "at": at, "asked": asked, "steps": json.loads(steps), "result": result, "state": state} for i, at, asked, steps, result, state in rows]

    def drop(self, job=None):
        """One of them, or all"""
        with self._memory._lock:
            self._memory._conn.execute("DELETE FROM jobs WHERE ? IS NULL OR id = ?", (job, job))
            self._memory._conn.commit()
        self.changed()


# ── Her voice ─────────────────────────────────────────────
SAMPLES = {
    "en": "Hi! I'm Angel, and this is how I sound.", "hi": "नमस्ते! मैं एंजल हूँ, और मेरी आवाज़ ऐसी है।", "ur": "السلام علیکم! میں اینجل ہوں، اور میری آواز ایسی ہے۔",
    "es": "¡Hola! Soy Angel, y así sueno.", "fr": "Salut ! Je suis Angel, et voici ma voix.", "de": "Hallo! Ich bin Angel, und so klinge ich.", "it": "Ciao! Sono Angel, e questa è la mia voce.",
    "pt": "Oi! Aqui é Angel, e esta é a minha voz.", "ru": "Привет! Я Angel, и вот так я звучу.", "uk": "Привіт! Я Angel, і ось так я звучу.", "tr": "Merhaba! Ben Angel, sesim böyle.",
    "ar": "مرحبا! أنا أنجل، وهذا صوتي.", "bn": "নমস্কার! আমি অ্যাঞ্জেল, আর আমার গলা এরকম।", "ta": "வணக்கம்! நான் ஏஞ்சல், என் குரல் இப்படித்தான் இருக்கும்.", "te": "నమస్తే! నేను ఏంజెల్, నా గొంతు ఇలా ఉంటుంది.",
    "mr": "नमस्कार! मी एंजल आहे, आणि माझा आवाज असा आहे.", "gu": "નમસ્તે! હું એન્જલ છું, અને મારો અવાજ આવો છે.",
    "ja": "こんにちは！エンジェルです。こんな声ですよ。", "ko": "안녕하세요! 저는 엔젤이에요. 제 목소리는 이래요.", "zh": "你好！我是Angel，我的声音是这样的。", "id": "Halo! Aku Angel, dan beginilah suaraku.",
    "pl": "Cześć! Jestem Angel i tak brzmię.", "nl": "Hoi! Ik ben Angel, en zo klink ik.", "vi": "Xin chào! Mình là Angel, giọng mình nghe như thế này.",
}


def user_language(engine) -> str:
    """The code of the language the user speaks with her, as far as she knows it"""
    if engine._tongue:
        return languages.CODES.get(engine._tongue.lower(), "en")
    chosen = [c for c in settings.value("SPEECH_LANGUAGE").split(",") if c not in ("auto", "en")]
    if chosen:
        return chosen[0]
    try:
        import ears
        return ears.system_language() or "en"
    except Exception:                           # no ears on this computer
        return "en"


def sample(engine, voice: str) -> list:
    """[(words, voice)]: her line in the language of the user. Where another voice helps out, that one is heard too."""
    code = user_language(engine)
    if code not in SAMPLES:
        code = "en"
    name = next(n.title() for n, c in languages.CODES.items() if c == code)
    native = (languages.MEN if settings.man(voice) else languages.VOICES).get(name)
    return [(SAMPLES["en"], voice), (SAMPLES[code], native)] if native else [(SAMPLES[code], voice)]


def listen_to(engine, msg, tell):
    """The user wants to hear a voice before choosing it."""
    voice, eleven = str(msg.get("voice") or settings.value("ANGEL_VOICE")), msg.get("of") == "ELEVENLABS_VOICE"
    said = lambda state, text="": tell({"type": "sample", "voice": voice, "state": state, "text": text})  # noqa: E731
    if not re.fullmatch(r"[A-Za-z0-9]{10,40}" if eleven else r"[a-z]{2,3}-[A-Za-z-]+-\w+Neural", voice):
        return
    import angel
    if not angel.has_speaker():
        return said("error", "This computer has no speakers or headphones right now. Plug some in and try again.")
    engine._sample = mine = object()            # the newest click counts
    said("loading")
    paths = []
    try:
        for words, speaker in [(SAMPLES.get(user_language(engine), SAMPLES["en"]), voice)] if eleven else sample(engine, voice):
            fd, path = tempfile.mkstemp(suffix=".mp3")
            os.close(fd)
            paths.append(path)
            if eleven:
                eleven_to_file(words, path, voice)
            else:
                try:
                    fetch_edge(words, path, speaker, engine.VOICE_STYLE)
                except Exception:               # the service sometimes goes quiet
                    fetch_edge(words, path, speaker, engine.VOICE_STYLE)
        if engine._sample is not mine:
            return said("done")
        engine.hush()
        with engine._speak_lock:
            engine._speaking.set()
            engine._saying = " ".join(SAMPLES.values())      # she must not answer herself
            said("playing")
            try:
                for path in paths:
                    if engine._sample is mine and not engine._interrupt.is_set():
                        engine._play(path)
            finally:
                engine._last_spoke = time.time()
                engine._speaking.clear()
                engine._emit("status", {"state": "LISTENING"})
        said("done")
    except Exception as e:
        print(f"[Angel] Voice sample: {type(e).__name__}: {str(e)[:120]}")
        said("error", str(e) if isinstance(e, ValueError) else "This voice doesn't answer right now. Try another one, and check that the internet is on.")
    finally:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass


def fetch_edge(words: str, path: str, voice: str, style: dict):
    import edge_tts

    async def fetch():
        await asyncio.wait_for(edge_tts.Communicate(words, voice, **style).save(path), 15)
    asyncio.run(fetch())
    if not os.path.getsize(path):
        raise OSError("nothing came")


# ── ElevenLabs, with the user's own key ───────────────────
ELEVEN = "https://api.elevenlabs.io/v1"
_eleven = {"key": "", "voices": []}


def _eleven_problem(code: int, text: str) -> str:
    if code in (401, 403) and "quota" not in text:
        return "ElevenLabs doesn't know this key, or it isn't allowed to do this. Make a new one at elevenlabs.io, under API keys."
    if code == 402 or "quota" in text:
        return "Your ElevenLabs credits are used up for now."
    return f"ElevenLabs couldn't do that (answer {code}). Try again in a minute."


def eleven_voices(key: str) -> list:
    """[(id, name, a word about it)]. Raises ValueError when the key is wrong; without internet the list is empty."""
    import httpx
    if key == _eleven["key"] and _eleven["voices"]:
        return _eleven["voices"]
    try:
        r = httpx.get(ELEVEN + "/voices", headers={"xi-api-key": key}, timeout=8)
    except httpx.HTTPError:
        return []
    if r.status_code != 200:
        if "missing_permissions" in r.text:     # a key that may only speak: fine
            return []
        raise ValueError(_eleven_problem(r.status_code, r.text))
    try:
        found = [(v["voice_id"], str(v.get("name", "?"))[:60], ", ".join(str(x) for x in ((v.get("labels") or {}).get(k) for k in ("gender", "accent", "description")) if x)[:80]) for v in r.json().get("voices", [])]
    except (ValueError, KeyError, TypeError, AttributeError):
        found = []
    _eleven.update(key=key, voices=found)
    return found


def eleven_choices() -> list:
    try:
        found = eleven_voices(settings.value("ELEVENLABS_API_KEY")) if settings.value("ELEVENLABS_API_KEY") else []
    except ValueError:
        found = []
    now = settings.value("ELEVENLABS_VOICE")
    return found if now in [v[0] for v in found] else [(now, "Rachel" if now == settings.row("ELEVENLABS_VOICE").default else now, ""), *found]


def eleven_to_file(text: str, path: str, voice="", stop=lambda: False):
    import httpx
    body = {"text": text, "model_id": "eleven_multilingual_v2", "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "speed": min(1.2, max(0.7, 1 + settings.number("VOICE_SPEED") / 100))}}
    try:
        with httpx.stream("POST", f"{ELEVEN}/text-to-speech/{voice or settings.value('ELEVENLABS_VOICE')}", params={"output_format": "mp3_44100_128"},
                          headers={"xi-api-key": settings.value("ELEVENLABS_API_KEY")}, json=body, timeout=12) as r:
            if r.status_code != 200:
                raise ValueError(_eleven_problem(r.status_code, r.read().decode("utf-8", "replace")))
            with open(path, "wb") as f:
                for piece in r.iter_bytes():
                    if stop():
                        return
                    f.write(piece)
    except httpx.HTTPError as e:
        raise ValueError("I can't reach ElevenLabs right now. Is the internet on?") from e


# ── Her ears ──────────────────────────────────────────────
def ears_state(engine) -> str:
    """"loading", "ready", "no sound" (no microphone, or not allowed) or "none" (they don't work here)"""
    ears = engine._ears
    if ears is None:
        return "none" if getattr(engine, "_ears_tried", False) else "loading"
    return "loading" if not hasattr(ears, "write") else "ready" if ears.ready.is_set() else "no sound"


def level(engine, msg, tell):
    """How loud the microphone is, while the window asks for it: it has to ask again every few seconds."""
    ears, until = engine._ears, time.time() + 9
    if not msg.get("on"):
        if ears:
            ears.meter = None
        return

    def meter(loud):
        if time.time() > until:
            ears.meter = None
            return
        tell({"type": "level", "level": round(max(0.0, min(1.0, 1 + math.log10(max(loud, 1e-5)) / 2.6)), 2)})
    if ears:
        ears.meter = meter
    tell({"type": "ears", "state": ears_state(engine), "microphone": ears.microphone if ears else ""})


def look_for_microphones(engine, msg, tell):
    if engine._ears:
        engine._ears.use(settings.value("MICROPHONE"))
        time.sleep(1.2)                         # until the sound system has looked again
    tell(settings.view(engine))


# ── Her brains ────────────────────────────────────────────
def _ollama(path: str, timeout=1.5):
    import urllib.request
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(OLLAMA + path, timeout=timeout) as r:
        return json.loads(r.read())


def _tags() -> list:
    return [{"name": str(m["name"]), "size": m.get("size") or 0} for m in _ollama("/api/tags").get("models", []) if "embed" not in str(m["name"])]


def models() -> list:
    try:
        return [m["name"].removesuffix(":latest") for m in _tags()]
    except Exception:                           # Ollama isn't running
        return []


def ollama_program() -> str:
    places = [shutil.which("ollama"), *([os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")] if NT else ["/Applications/Ollama.app/Contents/Resources/ollama", "/usr/local/bin/ollama", "/opt/homebrew/bin/ollama"])]
    return next((p for p in places if p and os.path.exists(p)), "")


_getting = {}                                   # the model that is being downloaded: {"name", "percent", "text"}


def free_brain() -> dict:
    now = settings.value("LOCAL_MODEL")
    try:
        have = _tags()
    except Exception:
        return {"state": "closed" if ollama_program() else "missing", "models": [], "using": now}
    names = [m["name"].removesuffix(":latest") for m in have]
    return {"state": "ready" if now.removesuffix(":latest") in names else "empty", "models": have, "using": now}


def luna_state(engine) -> dict:
    """state: "off", "ready", "resting", "missing" (no ChatGPT app), "signed out" or "problem"."""
    import luna
    there = bool(luna.find())
    if not settings.on("LUNA"):
        return {"state": "off", "there": there}
    if not there:
        return {"state": "missing", "there": False}
    if engine._luna and engine._luna_ready():
        try:
            engine._luna.start()
            return {"state": "ready", "there": True, "plan": engine._luna.plan or ""}
        except Exception as e:
            engine._luna_failed(e)
    why = str(engine._luna_problem or "")
    return {"there": True, "state": "signed out" if "signed in" in why else "limit" if getattr(engine._luna_problem, "limit", False) else "problem", "why": why[:200]}


def brain(engine, msg, tell):
    if msg.get("again") and engine._luna:       # the user signed in just now
        engine._luna_rest = 0
        engine._luna.close()
    if msg.get("start"):
        engine._wake_local_ai()
    tell({"type": "brain", "luna": {"state": "checking"}, "free": free_brain(), "getting": dict(_getting), "room": shutil.disk_usage(HERE).free})
    tell({"type": "brain", "luna": luna_state(engine), "free": free_brain(), "getting": dict(_getting), "room": shutil.disk_usage(HERE).free})


def get_model(engine, msg, tell):
    """Download a free model with Ollama, and show how far it is."""
    import urllib.request
    name = str(msg.get("name") or settings.MODEL)
    if msg.get("stop"):
        _getting["stop"] = True
        return
    if _getting.get("name") or not re.fullmatch(r"[\w./:-]{1,120}", name):
        return
    _getting.update(name=name, percent=0, text="", stop=False)
    engine._emit("getting", {**_getting, "state": "busy"})
    state, text, shown = "error", "The download stopped. Is the internet on? Press Download again, and it goes on where it stopped.", 0.0
    try:
        ask = urllib.request.Request(OLLAMA + "/api/pull", json.dumps({"model": name, "stream": True}).encode(), {"Content-Type": "application/json"})
        parts = {}
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=120) as r:
            for line in r:
                said = json.loads(line)
                if _getting["stop"]:
                    state, text = "stopped", ""
                    break
                if said.get("error"):
                    wrong = str(said["error"])
                    text = ("Your disk is too full for it." if "space" in wrong else "Ollama doesn't know a model with this name." if "does not exist" in wrong or "not found" in wrong
                            else "Ollama is too old for this model. Update Ollama and try again." if "newer version" in wrong else text)
                    break
                if said.get("total"):
                    parts[said.get("digest")] = (said.get("completed") or 0, said["total"])
                    _getting["percent"] = max(_getting["percent"], int(100 * sum(a for a, _ in parts.values()) / max(sum(b for _, b in parts.values()), 5e8)))
                    if time.time() - shown > 0.3:
                        shown = time.time()
                        engine._emit("getting", {**_getting, "state": "busy"})
                if said.get("status") == "success":
                    state, text = "done", ""
    except Exception as e:
        print(f"[Angel] Getting a model: {type(e).__name__}")
        if not ollama_program():
            text = "Install Ollama first."
    finally:
        _getting.clear()
    if state == "done":
        settings.change(engine, "LOCAL_MODEL", name)
    engine._emit("getting", {"name": name, "state": state, "text": text, "percent": 100 if state == "done" else 0})


def try_service(engine, msg, tell):
    """Ask the user's own AI service one tiny question."""
    import openai
    address, began = settings.value("OPENAI_BASE_URL"), time.time()
    names, ok = [], False
    if not address:
        return tell({"type": "service", "ok": False, "text": "Fill in the address first.", "models": []})
    client = openai.OpenAI(base_url=address, api_key=settings.value("OPENAI_API_KEY") or "no-key", timeout=20, max_retries=0)
    try:
        names = sorted(m.id for m in client.models.list())[:300]
    except Exception:                           # not every service has a list
        pass
    model = settings.value("OPENAI_MODEL")
    try:
        r = client.chat.completions.create(model=model, messages=[{"role": "user", "content": "Say hi."}], max_tokens=20)
        ok = bool(r.choices)
        text = f"It works. {model} answered in {max(0.1, time.time() - began):.1f} seconds." if ok else "It answered, but without words. Try another model."
    except openai.AuthenticationError:
        text = "The service doesn't accept this key. Copy it once more."
    except openai.PermissionDeniedError:
        text = "This key isn't allowed to use this model."
    except openai.NotFoundError:
        text = f"The service doesn't know the model {model}." + (" Choose one from the list below the box." if names else " Check its name, and whether the address ends with /v1.")
    except openai.RateLimitError:
        text = "The service says you used up your allowance for now."
    except openai.APITimeoutError:
        text = "The service didn't answer within 20 seconds. Maybe it is still loading the model: try again."
    except openai.APIConnectionError:
        text = "Nobody answers at this address. Is the service running, and is the address right?"
    except Exception as e:
        text = f"The service answered with something I don't understand ({type(e).__name__}). Check the address."
    tell({"type": "service", "ok": ok, "text": text, "models": names})


# ── What a Mac has to allow first ─────────────────────────
_PANES = {"hands": "Privacy_Accessibility", "eyes": "Privacy_ScreenCapture", "microphone": "Privacy_Microphone"}


def _microphone_allowed():
    """True, False, or None when nobody was asked yet"""
    try:
        import objc
        objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework")
        return {3: True, 0: None}.get(objc.lookUpClass("AVCaptureDevice").authorizationStatusForMediaType_("soun"), False)
    except Exception:
        return None


def permissions(engine, msg, tell):
    if not MAC:
        return tell({"type": "permissions", "list": []})
    import ApplicationServices
    import Quartz
    tell({"type": "permissions", "list": [
        {"what": "microphone", "ok": _microphone_allowed() is True}, {"what": "hands", "ok": bool(ApplicationServices.AXIsProcessTrusted())}, {"what": "eyes", "ok": bool(Quartz.CGPreflightScreenCaptureAccess())}]})


def ask_permission(engine, msg, tell):
    """Puts her on the list of the Mac, and opens the page where the user can switch her on."""
    what = msg.get("what")
    if not MAC or what not in _PANES:
        return
    if what == "hands":
        import ApplicationServices as ax
        ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True})
    elif what == "eyes":
        import Quartz
        Quartz.CGRequestScreenCaptureAccess()
    subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?" + _PANES[what]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ── What she remembers ────────────────────────────────────
def _tell_changes(engine):
    """From now on the windows hear about every change."""
    engine._memory.changed = lambda: engine._emit("memory_changed", {})
    engine._journal.changed = lambda: engine._emit("jobs_changed", {})


def memory(engine, msg, tell):
    m, lists = engine._memory, {}
    _tell_changes(engine)
    for i, name, text, done, at in m.kept("item"):
        lists.setdefault(name, []).append({"id": i, "text": text, "done": bool(done), "at": at})
    tell({"type": "memory", "facts": [{"id": i, "text": text, "at": at} for i, _, text, _, at in m.kept("fact")][::-1],
          "lists": [{"name": name, "items": items} for name, items in lists.items()],
          "routines": [{"id": i, "name": name, "text": text} for i, name, text, *_ in m.kept("routine")],
          "reminders": [{"id": t.rid, "label": "" if t.label == "time's up" else t.label, "at": t.fire_at, "repeat": t.repeat, "when": engine._reminders.when(t.fire_at, t.repeat)} for t in engine._reminders.pending() if t.rid is not None]})


def _whole(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else -1


def remember(engine, msg, tell):
    """Add something, or change it when there is an id."""
    kind, m = msg.get("kind"), engine._memory
    text = re.sub(r"[ \t]+", " ", str(msg.get("text") or "")).strip()[:2000 if kind == "routine" else 500]
    name = settings._name(str(msg.get("name") or "")).lower()[:40] or None
    if kind == "reminder":
        return _remind(engine, msg, text)
    if kind == "item" and name:                 # "groceries" is her shopping list
        name = keeping.canon(name) or name
    if kind not in ("fact", "item", "routine") or not text or kind != "fact" and not name and "id" not in msg:
        return
    if "id" in msg:
        m.reword(_whole(msg["id"]), text, name if kind == "routine" else None)
    elif kind != "fact" or text not in [f[2] for f in m.kept("fact")]:
        m.keep(kind, text if kind == "routine" else re.sub(r"\s+", " ", text), name or "")


def _remind(engine, msg, label):
    at, repeat = msg.get("at"), msg.get("repeat") or ""
    old = next((t for t in engine._reminders.pending() if t.rid == msg.get("id")), None)
    if not isinstance(at, (int, float)) or not re.fullmatch(r"|daily|weekdays|weekly|every \d{2,6}", str(repeat)):
        return
    wait = at - time.time()
    if wait <= 0 and repeat:
        wait = engine._reminders.after(at, repeat, time.time()) - time.time()
    if not 0 < wait < 370 * 86400:
        raise ValueError("That time is already over. Choose a later one." if wait <= 0 else "That is more than a year away. Choose an earlier time.")
    engine._reminders.schedule(wait, label or "time's up", engine._emit, engine._speak_surely, engine._memory, repeat=repeat)
    if old:                                     # only now: a mistake above keeps the old one
        engine._reminders.cancel([old], engine._memory)


def tick(engine, msg, tell):
    engine._memory.tick(_whole(msg.get("id")), msg.get("done") is True)


def forget(engine, msg, tell):
    """One thing, or everything of a kind: {"kind": "fact", "all": true}, {"kind": "item", "all": true, "name": "shopping"}"""
    kind, m = msg.get("kind"), engine._memory
    if kind == "reminder":
        engine._reminders.cancel([t for t in engine._reminders.pending() if msg.get("all") is True or t.rid == msg.get("id")], m)
    elif msg.get("all") is True and kind in ("fact", "item", "routine"):
        name = msg["name"] if kind == "item" and isinstance(msg.get("name"), str) else None
        m.drop(*(row[0] for row in m.kept(kind, name)), *(row[0] for row in m.kept("list", name) if kind == "item"))
    elif "id" in msg:
        m.drop(_whole(msg["id"]))


# ── Chats ─────────────────────────────────────────────────
def _rows(engine, search="", before=None, most=None) -> list:
    m = engine._memory
    with m._lock:
        m._conn.create_function("folded", 1, lambda s: str(s).casefold(), deterministic=True)
        rows = m._conn.execute("SELECT id, role, content, timestamp FROM messages WHERE (? IS NULL OR id < ?) AND (? = '' OR instr(folded(content), ?)) ORDER BY id DESC LIMIT ?",
                               (before, before, search, search, -1 if most is None else most)).fetchall()
    return [{"id": i, "me": role == "user", "text": text if role == "user" else soul.plain(soul.named(engine._parse_gestures(text)[0])), "at": at} for i, role, text, at in rows]


def chats(engine, msg, tell):
    search, before = str(msg.get("search") or "").strip().casefold()[:200], msg.get("before")
    found = _rows(engine, search, before if isinstance(before, int) else None, 61)
    tell({"type": "chats", "search": msg.get("search") or "", "before": before, "list": found[:60], "more": len(found) > 60})


def forget_chats(engine, msg, tell):
    day = msg.get("day")
    if msg.get("all") is True:
        engine.clear_memory()
    elif isinstance(day, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", day):
        with engine._memory._lock:
            engine._memory._conn.execute("DELETE FROM messages WHERE substr(timestamp, 1, 10) = ?", (day,))
            engine._memory._conn.commit()
        if getattr(engine, "_openai_mode", False):          # what she has in mind right now, too
            with engine._history_lock:
                engine._history = [{"role": "user" if x["role"] == "user" else "assistant", "content": x["content"]} for x in engine._memory.load_recent(40)]
            engine._trim_history()
        else:
            with engine._history_lock:
                engine._history = []
    else:
        return
    engine._emit("chats_changed", {})


def documents() -> str:
    """The documents of the user. Windows may have moved them, for example into OneDrive."""
    if NT:
        import ctypes
        path = ctypes.create_unicode_buffer(520)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, path) == 0 and os.path.isdir(path.value):
            return path.value
    home = os.path.expanduser("~")
    return next((p for p in (os.path.join(home, "Documents"),) if os.path.isdir(p)), home)


def save_chats(engine, msg, tell):
    """All chats as a text file in the documents of the user"""
    folder = documents()
    who, day, lines = soul.name() or "You", "", ["Chats with Angel", ""]
    for r in reversed(_rows(engine)):
        try:
            at = datetime.datetime.fromisoformat(r["at"])
        except ValueError:
            continue
        if r["at"][:10] != day:
            day = r["at"][:10]
            lines += ["", f"{at:%A}, {at.day} {at:%B %Y}", ""]
        lines.append(f"{at:%H:%M}  {who if r['me'] else 'Angel'}: {r['text']}")
    for folder in dict.fromkeys((folder, os.path.expanduser("~"))):         # a Mac may not let her into the documents
        path, n = os.path.join(folder, f"Angel chats {time.strftime('%Y-%m-%d')}.txt"), 2
        while os.path.exists(path):
            path, n = os.path.join(folder, f"Angel chats {time.strftime('%Y-%m-%d')} ({n}).txt"), n + 1
        try:
            with open(path, "w", encoding="utf-8-sig" if NT else "utf-8", newline="\r\n" if NT else "\n") as f:
                settings.only_me(path)
                f.write("\n".join(lines) + "\n")
            break
        except OSError:
            continue
    else:
        raise ValueError("I couldn't write the file. Is the disk full?")
    _saved["path"] = path
    tell({"type": "saved", "name": os.path.basename(path), "folder": os.path.basename(folder)})


_saved = {"path": ""}


# ── Activity, files and licences ──────────────────────────
def jobs(engine, msg, tell):
    _tell_changes(engine)
    tell({"type": "jobs", "list": engine._journal.list()})


def forget_jobs(engine, msg, tell):
    if msg.get("all") is True or isinstance(msg.get("id"), int):
        engine._journal.drop(None if msg.get("all") is True else msg["id"])


def show_file(engine, msg, tell):
    """Opens her folder, her log, or the file she just saved. Never a path that comes from the window."""
    place = {"folder": HERE, "log": os.path.join(HERE, "angel.log"), "saved": _saved["path"]}.get(msg.get("what"), "")
    if not place or not os.path.exists(place):
        raise ValueError("There is no log yet: nothing went wrong so far." if msg.get("what") == "log" else "I can't find that file any more.")
    try:
        engine._launch(place)
    except OSError:
        raise ValueError(f"I can't open it. You find it here: {place}") from None


def licences(engine, msg, tell):
    texts = []
    for title, name in (("Angel", "LICENSE"), ("What she is made of", "CREDITS.md")):
        try:
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                texts.append({"title": title, "text": f.read()})
        except OSError:
            pass
    tell({"type": "licences", "texts": texts})
