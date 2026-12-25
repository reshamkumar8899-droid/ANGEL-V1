"""
Angel's ears. The microphone stays open and a small neural network (Silero) decides what is speech,
so quiet talking counts and loud noise does not. Whisper then writes it down on this computer:
no sound is saved, and none is sent anywhere.

Starting the transcription in the pause before a sentence ends, and holding a key to talk,
are ideas from Freefall (MIT, see CREDITS.md).
"""

import difflib
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata

import numpy as np

import languages
import settings

RATE = 16000
CHUNK = 512                 # 32 ms, the size Silero expects
PRE_ROLL = 14               # chunks kept from before the first sound, so the first word is whole
START = 3                   # speech chunks that open a sentence
PAUSE = 9                   # quiet chunks (0.3 s) before transcribing early
END = 20                    # quiet chunks (0.65 s) that end a sentence
LONGEST = int(20 * RATE / CHUNK)
TOO_LATE = 20               # seconds: a slow computer drops what was said longer ago than this
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Her name ──────────────────────────────────────────────
_CALL = (r"(?:hey+|hay|hi+|hello|hei|ok(?:ay)?|yo+|oi|oh|ay+|eh|a|wake up|listen|excuse me|please|so|and|um+|uh+|"
         r"he(?=[\s,.!]+angel\b)|k(?=[\s,.!]+angel\b)|hola|oye|salut|bonjour|coucou|hallo|ciao|ehi|ola|merhaba|selam|halo|hai|chao|czesc|ahoj|hej|aa+re+y?|arr+e+y?|are+y|suno|namaste|"
         r"(?:a+ch+a+|yaa?r|chalo)(?=[\s,.!]+(?:angel|anjel|enjel)\b)|(?:good (?:morning|afternoon|evening|night)|thanks|thank you|now|well|yes|yeah|no|haa?n|nahi)(?=[\s,.!]+angel\b[\s,.!]+\w))")
_NAME = (r"(?:angels?|angles?|angela|angelo|ange|angie|an[gj][aeiu]l|en[gj][aeiu]l|engels?|anjo|aangel|"
         r"injel|unjel|ainjel|angell|ankle|a angel|an gel|and gel|in gel)")
_SOFT = r"(?:so|and|a|oh|eh|um+|uh+|please)"       # these also start ordinary sentences: "So Angela said ..."
_SURE = r"(?:angels?|angele|angles?|anjel|enjel|engels?|angell|aangel)"
_START = re.compile(rf"^(?!(?:{_SOFT}[\s,.!]+)+(?!angel\b){_NAME}\b)(?:(?:{_CALL}[\s,.!]+)+{_NAME}|{_SURE}(?=[\s,.!?]|$))\b[\s,.!?:;-]*(?:{_SURE}\b[\s,.!?]*)?", re.I)
_FINISH = re.compile(rf"[\s,]+(?:{_CALL}[\s,]+)?{_SURE}(?:[\s,]+(?:please|now|quickly|jaldi))?[\s.!?]*$", re.I)
_MIDDLE = re.compile(r",\s*angel\s*,\s*(?=\w)", re.I)          # "Open notepad, Angel, and type hello."
_ORDER = re.compile(r"(?:open|close|click|type|press|scroll|play|stop|search|go|show|tell|what|who|how|why|when|where|can|could|will|"
                    r"please|turn|set|remind|good|thank|hello|hi|hey|come|are|do|is|help|find|write|read|make|sing|dance|wave)\b", re.I)
_NOT_ME = re.compile(r"^angels?\s+(?:(?:is|are|was|were|has)\b(?!\s+(?:you|it|this|that|there|i)\b)|(?:investors?|numbers?|cake|falls|food|dust|eyes|wings)\b)|^angles?\s+(?!\W)(?:of|is|are|between)\b", re.I)
_FIRST_WORDS = re.compile(rf"^{_CALL}[\s,.!]+([a-z']+)[\s,.!?]*", re.I)


def called(text: str):
    """(was she called?, what was asked). "Hey angle, open notepad" -> (True, "open notepad")."""
    text = unicodedata.normalize("NFC", text.strip())
    if languages.foreign(text):
        return languages.called(text)
    said, text = text, languages.flat(text)     # Ángel, Angèle: same length, so the accents of the rest can stay
    if len(said) != len(text):
        said = text
    if _NOT_ME.match(text):
        return False, said
    m = _START.match(text)
    if m:
        return True, said[m.end():].strip()
    m = _FIRST_WORDS.match(text)            # "hey enjil", "hey anchel"
    if m and m.group(0).lower().startswith(("hey", "hay", "hei", "ok")):
        if m.group(1)[0].lower() in "aeiou" and m.group(1).lower() not in ("anger", "angelina", "angelica") and difflib.SequenceMatcher(None, m.group(1).lower(), "angel").ratio() >= 0.72:
            return True, said[m.end():].strip()
    m = _FINISH.search(text)
    if m and re.match(r"\s*,", m.group(0)) and "angel" in m.group(0).lower() and "angels" not in m.group(0).lower():
        return True, said[:m.start()].strip(" ,")          # "Pause the music, Angel."
    if m and re.search(r"(?:^|\s)(?:an?|the|my|your|this|that|right|best|good|about|in|of|charlie's)$", text[:m.start()], re.I):
        return False, said                                  # "What is a right angle?"
    if m and len(text.split()) > 2 and not languages.english(text[:m.start()]):
        return True, said[:m.start()].strip(" ,")
    if m and len(text.split()) > 2 and _ORDER.match(text):
        return True, said[:m.start()].strip(" ,")
    m = _MIDDLE.search(text)
    if m and _ORDER.match(text):
        return True, said[:m.start()] + " " + said[m.end():]
    return False, said


# What Whisper writes when there was only noise
_NOTHING = re.compile(r"(?:thanks?(?: you)?(?: (?:so|very) much)?(?: for watching)?|bye(?:[- ]bye)?|you|so|oh|uh|um|hmm+|mm+|the|i|"
                      r"(?:ご視聴)?ありがとうございました|またね|vielen dank(?: für.*)?|продолжение следует|подписывайтесь.*|شكرا للمشاهدة|.*amara\.org.*|untertitel.*|sous-titr.*|字幕.*|感谢观看|"
                      r"موسیقی|संगीत|музыка|音楽|음악|please subscribe|subtitles? by .*|\W*|\[.*\]|\(.*\))[\s.!?]*", re.I)


# The languages people speak where this computer is. In very short sentences Whisper guesses wrongly:
# "Hello?" sounds German to it, "Okay" Indonesian. These languages and English are believed first.
_AT_HOME = {"PK": "ur hi", "IN": "hi", "BD": "bn", "NP": "ne hi", "LK": "si ta", "DE": "de", "AT": "de", "CH": "de fr it", "FR": "fr", "BE": "nl fr",
            "NL": "nl", "ES": "es", "MX": "es", "AR": "es", "CO": "es", "CL": "es", "PE": "es", "BR": "pt", "PT": "pt", "IT": "it", "RU": "ru",
            "UA": "uk ru", "PL": "pl", "TR": "tr", "ID": "id", "MY": "ms", "JP": "ja", "KR": "ko", "CN": "zh", "TW": "zh", "HK": "zh", "SA": "ar",
            "AE": "ar", "EG": "ar", "IQ": "ar", "MA": "ar fr", "IR": "fa", "VN": "vi", "TH": "th", "GR": "el", "SE": "sv", "IL": "he"}
_SOUTH_ASIA = {"hi", "ur", "bn", "ta", "te", "mr", "gu", "pa", "ml", "kn", "ne", "si", "sd"}     # easily mixed up with each other


def _computer() -> tuple:
    """(country, language) this computer is set to"""
    if os.name != "nt":
        import desk
        return desk.home()
    import ctypes
    place, words = ctypes.create_unicode_buffer(16), ctypes.create_unicode_buffer(85)
    try:
        ctypes.windll.kernel32.GetUserDefaultGeoName(place, 16)
        ctypes.windll.kernel32.GetUserDefaultLocaleName(words, 85)
    except (AttributeError, OSError):
        pass
    return place.value.upper(), words.value.split("-")[0].lower()


def system_language() -> str:
    return _computer()[1]


def home_languages() -> list:
    """English, the languages of this country and the one the computer is set to."""
    country, tongue = _computer()
    return list(dict.fromkeys(["en", *_AT_HOME.get(country, "").split(), *([tongue] if len(tongue) == 2 else [])]))


def _sources() -> list:
    """[(its name for the sound server, its name for people)] on Linux. The bare devices there can't change the speed of the sound."""
    if not sys.platform.startswith("linux") or not shutil.which("pactl"):
        return []
    try:
        said = subprocess.run(["pactl", "list", "sources"], capture_output=True, text=True, timeout=4, env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = [(m[1], " ".join(m[2].split())) for m in re.finditer(r"^\s*Name: (.+)\n\s*Description: (.+)$", said, re.M)]
    return [(name, title) for name, title in found if not name.endswith(".monitor")]


def _inputs() -> list:
    """[(number, name)] of the microphones. Windows lists each one several times; DirectSound knows their whole names and fits every one of them."""
    try:
        import sounddevice as sd
        sources = _sources()
        if sources:
            return sources
        systems, devices = sd.query_hostapis(), sd.query_devices()
        direct = [i for i, h in enumerate(systems) if "DirectSound" in h["name"]]
        usual = systems[direct[0]]["default_input_device"] if direct else -1        # its first one only stands for "the default"
        found, seen = [], set()
        for number, d in enumerate(devices):
            name = " ".join(str(d["name"]).split())
            if d["max_input_channels"] < 1 or direct and d["hostapi"] != direct[0] or number == usual or name in seen or _NO_MICROPHONE.search(name):
                continue
            seen.add(name)
            found.append((number, name))
        return found
    except Exception as e:                  # no sound system at all
        print(f"[Angel] Microphones: {type(e).__name__}")
        return []


# What the system calls "the default one" in many ways, loops back what is playing, or is only a way through
_NO_MICROPHONE = re.compile(r"^(?:default|sysdefault|pulse|pipewire|jack|lavrate|samplerate|speexrate|speex|upmix|vdownmix|dmix|dsnoop|null|oss)(?::.*)?$|\bMonitor of\b|\.monitor$|\bStereo Mix\b", re.I)


def microphones() -> list:
    """The names of the microphones that are plugged in"""
    return [name for _, name in _inputs()]


class Voice:
    """Silero: how likely is it that this 32 ms is speech?"""

    def __init__(self):
        import onnxruntime
        opts = onnxruntime.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.net = onnxruntime.InferenceSession(os.path.join(BASE_DIR, "models", "silero_vad.onnx"), opts,
                                                providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self):
        self.state = np.zeros((2, 1, 128), np.float32)
        self.last = np.zeros(64, np.float32)        # Silero wants the end of the previous piece too
        self.peak = 0.02

    def __call__(self, chunk) -> float:
        # Turn quiet speech up before judging it. The level falls slowly after something loud.
        self.peak = max(float(np.abs(chunk).max()), self.peak * 0.995, 0.004)
        x = (np.concatenate([self.last, chunk]) * min(0.5 / self.peak, 60.0)).astype(np.float32)[None]
        self.last = chunk[-64:]
        out, self.state = self.net.run(None, {"input": x, "state": self.state, "sr": np.array(RATE, np.int64)})
        return float(out[0][0])


class Sentences:
    """Cuts the endless sound of a microphone into sentences."""

    def __init__(self):
        self.voice = Voice()
        self.before, self.now = [], []
        self.speech = self.quiet = 0
        self.open = False

    def feed(self, chunk):
        """'start', 'pause' (maybe finished), 'more' (was not finished), 'end' or None."""
        p = self.voice(chunk)
        if not self.open:
            self.before = (self.before + [chunk])[-PRE_ROLL:]
            self.speech = self.speech + 1 if p > 0.45 else max(0, self.speech - 1)
            if self.speech >= START:
                self.open, self.now, self.quiet = True, self.before, 0
                self.before = []
                return "start"
            return None
        self.now.append(chunk)
        was = self.quiet
        self.quiet = 0 if p > 0.35 else self.quiet + 1
        if self.quiet >= END or len(self.now) >= LONGEST:
            self.open, self.speech = False, 0
            return "end"
        if self.quiet == PAUSE:
            return "pause"
        return "more" if was >= PAUSE and not self.quiet else None

    def sound(self):
        return np.concatenate(self.now) if self.now else np.zeros(0, np.float32)


class Writer:
    """Whisper: sound in, words out, in any language."""
    every_word = False                      # see Ears
    _listened, _short, _window = None, False, 30
    look_for_name = False                   # listen twice when her name seems to be missing
    TURBO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"

    def __init__(self):
        self.home = home_languages()
        self.clear, self.score = True, 0.0  # was the last sentence easy to understand?
        self.listen_in(settings.value("SPEECH_LANGUAGE"))
        wish, model = os.getenv("WHISPER_DEVICE", "auto"), settings.value("WHISPER_MODEL")
        self.lock = threading.Lock()
        tries = []
        if wish in ("auto", "cuda") and self._graphics_files():
            if model or self.languages != ["en"] and self._graphics_memory() > 5500:
                tries.append((model or self.TURBO, "cuda", "int8_float16"))     # 0.5 s a sentence, and much better outside English
            if not model:
                tries.append(("small", "cuda", "int8_float16"))                 # 0.2 s
        tries.append((model or "base", "cpu", "int8"))                      # 0.8 s a sentence
        if model and model != "base":
            tries.append(("base", "cpu", "int8"))                           # the chosen one can't be had: better small ears than none
        self.name = ""
        for name, device, kind in tries:
            try:
                self.model = None           # give back the memory of the last try
                self.model = self._listen_once(self._load(name, device, kind))
                self.device, self.name = device, name
                self(np.random.default_rng(0).normal(0, 0.01, RATE).astype(np.float32))     # the first run is slow
                print(f"[Angel] Ears ready ({name}, {'graphics card' if device == 'cuda' else 'processor'}).")
                return
            except Exception as e:
                print(f"[Angel] Ears on {device}: {str(e)[:100]}")
        raise RuntimeError("speech recognition could not start")

    @staticmethod
    def _graphics_files() -> bool:
        """Whisper needs NVIDIA's cuBLAS on the graphics card. Ollama brings it along."""
        if os.name != "nt":
            return False
        folders = [os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs", "Ollama", "lib", "ollama", "cuda_v12")]
        folders += os.getenv("PATH", "").split(os.pathsep)
        for folder in folders:
            if folder and os.path.exists(os.path.join(folder, "cublas64_12.dll")):
                os.environ["PATH"] = folder + os.pathsep + os.environ["PATH"]
                return True
        return False

    @staticmethod
    def _graphics_memory() -> int:
        try:
            return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                      timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.split()[0])
        except Exception:
            return 0

    def listen_in(self, wish: str):
        """'auto', 'en', or the languages to choose from: 'ta,en'."""
        self.languages = [w for w in re.split(r"[\s,]+", wish.lower()) if w and w != "auto"]

    def _listen_once(self, model):
        """Listening is the slow part, writing is quick. Trying other languages for the same sentence doesn't listen again."""
        listen = model.encode

        def encode(features):
            if self._listened is None or not self._short:
                self._listened = listen(features)
            return self._listened
        model.encode = encode
        return model

    @staticmethod
    def _load(name, device, kind):
        from faster_whisper import WhisperModel
        threads = max(2, min(8, (os.cpu_count() or 4) // 2))
        try:
            return WhisperModel(name, device=device, compute_type=kind, cpu_threads=threads, local_files_only=True)
        except Exception as e:
            if "cuda" in str(e).lower() or "cublas" in str(e).lower():
                raise
        print("[Angel] Downloading my ears (up to 1.6 GB, only once)...")
        return WhisperModel(name, device=device, compute_type=kind, cpu_threads=threads)

    def _words(self, sound, language):
        try:
            if self.model:                      # None: moving to the processor didn't work the last time
                return self._words_once(sound, language)
        except RuntimeError as e:
            if not re.search(r"cuda|cublas|out of memory", str(e), re.I):
                raise
            print("[Angel] The graphics card is full. Listening with the processor for now.")
        self.model = None
        self._listened = None
        self.model, self.device = self._listen_once(self._load("small", "cpu", "int8")), "cpu"
        return self._words_once(sound, language)

    def _words_once(self, sound, language):
        parts, info = self.model.transcribe(sound, language=language, chunk_length=self._window, beam_size=2, temperature=0.0,
                                            condition_on_previous_text=False, without_timestamps=True)
        parts = [p for p in parts if p.no_speech_prob < 0.85 and p.avg_logprob > -1.2]
        self.score = min((p.avg_logprob for p in parts), default=-9.0)      # 0 is perfect
        return " ".join(p.text.strip() for p in parts), info

    def _believable(self, info) -> bool:
        """Is Whisper's guess of the language good enough? Measured: wrong guesses for short words stay at 0.80 or less."""
        code, sure = info.language, info.language_probability
        if code in self.home:
            return sure >= 0.6
        if code in _SOUTH_ASIA and _SOUTH_ASIA & set(self.home):
            return True
        return sure >= (0.97 if code in ("ar", "fa") and "ur" in self.home else 0.87)       # Urdu is often taken for Arabic

    @staticmethod
    def _anyone(sound) -> bool:
        """Is somebody speaking at all? Whisper would write "music" for the wind."""
        voice = Voice()
        return sum(voice(sound[i:i + CHUNK]) > 0.45 for i in range(0, len(sound) - CHUNK, CHUNK)) >= START

    def _best_at_home(self, sound, words, info):
        """Write it down in every language of this home and keep the one that fits best."""
        if not self._anyone(sound):
            self.score = -9.0
            return "", info
        self._listened, self._window = None, 30         # one short word: listen again, with the full window
        best = None
        for code in self.home[:2 if getattr(self, "device", "") == "cpu" else 4]:
            words, info = self._words(sound, code)
            fits = self.score + (0 if code == "en" else 0.05)
            if best is None or fits > best[0]:
                best = (fits, self.score, words, info)
        self.score = best[1]
        return best[2:]

    def __call__(self, sound) -> str:
        if len(sound) < RATE * 0.25:
            return ""
        peak = float(np.percentile(np.abs(sound), 99.7)) or 1.0
        sound = np.clip(sound * min(0.7 / peak, 80.0), -1, 1).astype(np.float32)
        sound = np.concatenate([sound, np.zeros(RATE // 4, np.float32)])
        with self.lock:
            # Whisper always listens to a whole window, filled up with silence: 30 seconds. With half of that she is
            # more than twice as fast and hears sentences just as well (10 seconds is too little for short ones).
            self._listened, self._short = None, len(sound) < RATE * 28
            self._window = 15 if len(sound) < RATE * 14 else 30
            only = self.languages[0] if len(self.languages) == 1 else None
            words, info = self._words(sound, only)
            if len(self.languages) > 1 and info.language_probability < (0.9 if info.language in self.languages else 0.95):
                # Not sure: take the best of the languages the user chose. English is always one of them, so it has to be clear.
                chances = dict(info.all_language_probs or [])
                best = max((code for code in self.languages if code != "en"), key=lambda code: chances.get(code, 0))
                if best != info.language:
                    words, info = self._words(sound, best)
            elif not self.languages and not self._believable(info):
                words, info = self._best_at_home(sound, words, info)
            self.clear = self.score > -0.75
            if self.look_for_name and words and self._window == 15 and len(sound) < RATE * 4 and not called(words)[0]:
                score, clear = self.score, self.clear       # the short window sometimes loses the first word
                self._listened, self._window = None, 30
                again = self._words(sound, info.language)[0]
                if called(again)[0]:
                    words, self.clear = again, self.score > -0.75
                else:
                    self.score, self.clear = score, clear
        words = re.sub(r"\s+", " ", words).strip()
        return "" if _NOTHING.fullmatch(words) and not (self.every_word and self.clear and re.search("thank|bye", words, re.I)) else words


class Ears:
    """Runs for as long as Angel does. heard(text, held, began) gets every finished sentence:
    held is True for the talk key, began is when it started, clear is False for mumbling and noise. sign(on) says when she hears a voice."""

    def __init__(self, heard, sign=lambda on: None, trouble=lambda text: None):
        self.heard, self._sign, self.trouble = heard, sign, trouble
        self.hearing = False                # someone is talking right now
        self.on = True
        self.awake = lambda: False          # is she in a talk, so that her name isn't needed?
        self.hint = lambda text, began, clear: None      # what was said so far, in a pause: maybe more is coming
        self.spoke = lambda: 0.0            # when she herself last stopped talking
        self.every_word = False             # dictation: nothing is too late, and "thank you" can be the end of a letter
        self.holding = False                # the talk key is down: take everything until it is released
        self.ready = threading.Event()
        self.meter = None                   # meter(level): how loud it is right now, 0 to 1, about ten times a second
        self.microphone = settings.value("MICROPHONE")
        self._other = threading.Event()     # another microphone was chosen
        self._sound = queue.Queue(maxsize=400)
        self._jobs = queue.Queue()

    def start(self):
        self.write = Writer()
        threading.Thread(target=self._writing, daemon=True).start()
        threading.Thread(target=self._listening, daemon=True).start()

    def use(self, microphone: str):
        """Listen with another microphone, "" for the one the system uses. Also finds what was plugged in just now."""
        self.microphone = microphone
        self._other.set()

    def _open(self, sd, usual: bool):
        """The microphone the user chose, or the usual one when it isn't there"""
        found = next((number for number, name in _inputs() if name == self.microphone), None) if self.microphone and not usual else None
        by_name = {"PULSE_SOURCE": found, "PIPEWIRE_NODE": found} if isinstance(found, str) else {}
        os.environ.update(by_name)          # the sound server of Linux wants its name; only for this one stream
        try:
            return sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=CHUNK, callback=self._callback, device=None if by_name else found)
        finally:
            for name in by_name:
                os.environ.pop(name, None)

    def another_writer(self):
        """The user chose bigger or smaller ears: get them, and go on with the old ones until they are here."""
        new = Writer()
        self.write = new
        return new.name

    def sign(self, on: bool):
        self.hearing = on
        self._sign(on)

    # ── microphone → sentences ──
    def _callback(self, data, frames, when, status):
        try:
            self._sound.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def _listening(self):
        try:
            import sounddevice as sd
        except (ImportError, OSError) as e:         # Linux without PortAudio: she can still talk, and read what is typed
            print(f"[Angel] Microphone: {str(e)[:120]}")
            self.trouble("I can't hear you yet, Daddy: a small part for the microphone is missing. Run my installer once more, or just type to me.")
            return
        told, failed, usual, last = False, 0, False, ""
        while True:
            try:
                self._other.clear()
                with self._open(sd, usual):
                    self._follow(Sentences())
                if self.hearing:
                    self.sign(False)
                usual = False
            except Exception as e:
                if str(e) != last:              # once, not every two seconds
                    last = str(e)
                    print(f"[Angel] Microphone: {last[:120]}")
                if self.hearing:
                    self.sign(False)
                usual = bool(self.microphone) and not usual and not self.ready.is_set()     # the chosen one can't be opened
                failed = 1 if self.ready.is_set() else failed + 1       # it worked until now
                if self.ready.is_set():
                    told = False
                self.ready.clear()
                if failed >= 3 and not told:                            # a short sleep or a new headset is no problem
                    told = True
                    self.trouble(f"I can't find a microphone, Daddy. Is one plugged in and allowed in {'Windows' if os.name == 'nt' else 'your'} settings?")
            self._other.wait(2)
            try:                            # notice a headset that was plugged in or out
                sd._terminate()
                sd._initialize()
            except Exception:
                pass

    def _follow(self, sentences):
        held, silent, early, began = None, 0, None, 0.0
        loud, pieces = 0.0, 0
        while not self._other.is_set():
            try:
                chunk = self._sound.get(timeout=3)
            except queue.Empty:
                raise RuntimeError("no sound is arriving")
            self.ready.set()                            # sound really arrives
            if self.meter:
                loud, pieces = max(loud, float(np.abs(chunk).max())), pieces + 1
                if pieces >= 3:
                    self.meter(loud)
                    loud, pieces = 0.0, 0
            silent = silent + 1 if not chunk.any() else 0
            if silent == int(20 * RATE / CHUNK):
                print("[Angel] The microphone sends only silence. Is it muted?")
            if self.holding:
                if held is None:
                    held = sentences.now if sentences.open else sentences.before
                    began = time.time()
                    fresh = max(4, int((began - self.spoke()) * RATE / CHUNK) + 4)      # not her own voice, which the key cut off
                    held = held[-fresh:]
                    self.sign(True)
                held.append(chunk)
            elif held is not None:                      # the talk key was released
                self.sign(False)
                self._jobs.put((np.concatenate(held), None, True, True, began))
                held, sentences = None, Sentences()
            elif self.on:
                event = sentences.feed(chunk)
                if event == "start":
                    self.sign(True)
                    early, began = None, time.time()
                elif event == "pause":
                    early = []                          # filled in by _writing while we wait for the end
                    self._jobs.put((sentences.sound(), early, False, False, began))
                elif event == "more":
                    early.append(None)                  # not worth writing down any more
                    early = None
                elif event == "end":
                    self.sign(False)
                    self._jobs.put((sentences.sound(), early, True, False, began))
            elif sentences.open:
                sentences = Sentences()
                self.sign(False)

    # ── sentences → words ──
    def _writing(self):
        while True:
            sound, early, finished, held, began = self._jobs.get()
            if not finished and early:                  # it went on in the meantime
                continue
            late = time.time() - began - len(sound) / RATE
            if not held and late > TOO_LATE and not self.every_word:            # an order that comes true a minute later only surprises
                print(f"[Angel] Too slow: dropped a sentence from {late:.0f} seconds ago.")
                continue
            try:
                self.write.look_for_name, self.write.every_word = not held and not self.awake(), self.every_word
                text, clear = early[0] if finished and early else (self.write(sound), self.write.clear)
                if not finished:
                    early.append((text, clear))
                    if text:
                        self.hint(text, began, clear)
                elif text or held:
                    self.heard(text, held, began, clear)
            except Exception as e:
                print(f"[Angel] Hearing: {type(e).__name__}: {str(e)[:120]}")
