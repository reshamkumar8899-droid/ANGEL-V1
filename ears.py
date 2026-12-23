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
import subprocess
import threading
import time
import unicodedata

import numpy as np

import languages

RATE = 16000
CHUNK = 512                 # 32 ms, the size Silero expects
PRE_ROLL = 14               # chunks kept from before the first sound, so the first word is whole
START = 3                   # speech chunks that open a sentence
PAUSE = 9                   # quiet chunks (0.3 s) before transcribing early
END = 20                    # quiet chunks (0.65 s) that end a sentence
LONGEST = int(20 * RATE / CHUNK)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Her name ──────────────────────────────────────────────
_CALL = (r"(?:hey+|hay|hi+|hello|hei|ok(?:ay)?|yo+|oi|oh|ay+|eh|a|wake up|listen|excuse me|please|so|and|um+|uh+|"
         r"hola|oye|salut|bonjour|coucou|hallo|ciao|ehi|ola|merhaba|selam|halo|hai|chao|czesc|ahoj|hej|arre|suno|namaste)")
_NAME = (r"(?:angels?|angles?|angela|angelo|ange|angie|an[gj][aeiu]l|en[gj][aeiu]l|engels?|anjo|aangel|"
         r"injel|unjel|ainjel|angell|ankle|a angel|an gel|and gel|in gel)")
_SOFT = r"(?:so|and|a|oh|eh|um+|uh+|please)"       # these also start ordinary sentences: "So Angela said ..."
_SURE = r"(?:angels?|angele|angles?|anjel|enjel|engels?|angell|aangel)"
_START = re.compile(rf"^(?!(?:{_SOFT}[\s,.!]+)+(?!angel\b){_NAME}\b)(?:(?:{_CALL}[\s,.!]+)+{_NAME}|{_SURE}(?=[\s,.!?]|$))\b[\s,.!?:;-]*(?:{_SURE}\b[\s,.!?]*)?", re.I)
_FINISH = re.compile(rf"[\s,]+(?:{_CALL}[\s,]+)?{_SURE}[\s.!?]*$", re.I)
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
        if m.group(1)[0].lower() in "aeiou" and difflib.SequenceMatcher(None, m.group(1).lower(), "angel").ratio() >= 0.72:
            return True, said[m.end():].strip()
    m = _FINISH.search(text)
    if m and re.match(r"\s*,", m.group(0)) and "angel" in m.group(0).lower() and "angels" not in m.group(0).lower():
        return True, said[:m.start()].strip(" ,")          # "Pause the music, Angel."
    if m and re.search(r"(?:^|\s)(?:an?|the|my|your|this|that|right|best|good|about|in|of|charlie's)$", text[:m.start()], re.I):
        return False, said                                  # "What is a right angle?"
    if m and len(text.split()) > 2 and not languages.english(text[:m.start()]):
        return True, said[:m.start()].strip(" ,")
    if m and len(text.split()) > 2 and re.match(
            r"(?:open|close|click|type|press|scroll|play|stop|search|go|show|tell|what|who|how|why|when|where|can|could|will|"
            r"please|turn|set|remind|good|thank|hello|hi|hey|come|are|do|is|help|find|write|read|make|sing|dance|wave)\b", text, re.I):
        return True, said[:m.start()].strip(" ,")
    return False, said


# What Whisper writes when there was only noise
_NOTHING = re.compile(r"(?:thanks?(?: you)?(?: (?:so|very) much)?(?: for watching)?|bye(?:[- ]bye)?|you|so|oh|uh|um|hmm+|mm+|the|i|"
                      r"ご視聴ありがとうございました|продолжение следует|подписывайтесь.*|شكرا للمشاهدة|.*amara\.org.*|untertitel.*|sous-titr.*|字幕.*|感谢观看|"
                      r"please subscribe|subtitles? by .*|\W*|\[.*\]|\(.*\))[\s.!?]*", re.I)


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
    TURBO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"

    def __init__(self):
        self.listen_in(os.getenv("SPEECH_LANGUAGE", "auto"))
        wish, model = os.getenv("WHISPER_DEVICE", "auto"), os.getenv("WHISPER_MODEL")
        self.lock = threading.Lock()
        tries = []
        if wish in ("auto", "cuda") and self._graphics_files():
            if model or self.languages != ["en"] and self._graphics_memory() > 5500:
                tries.append((model or self.TURBO, "cuda", "int8_float16"))     # 0.5 s a sentence, and much better outside English
            if not model:
                tries.append(("small", "cuda", "int8_float16"))                 # 0.2 s
        tries.append((model or "base", "cpu", "int8"))                      # 0.8 s a sentence
        for name, device, kind in tries:
            try:
                self.model = None           # give back the memory of the last try
                self.model = self._load(name, device, kind)
                self.device = device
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
            return self._words_once(sound, language)
        except RuntimeError as e:
            if not re.search(r"cuda|cublas|out of memory", str(e), re.I):
                raise
            print("[Angel] The graphics card is full. Listening with the processor for now.")
            self.model = None
            self.model, self.device = self._load("small", "cpu", "int8"), "cpu"
            return self._words_once(sound, language)

    def _words_once(self, sound, language):
        parts, info = self.model.transcribe(sound, language=language, beam_size=2, temperature=0.0,
                                            condition_on_previous_text=False, without_timestamps=True)
        return " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.85 and p.avg_logprob > -1.4), info

    def __call__(self, sound) -> str:
        if len(sound) < RATE * 0.25:
            return ""
        peak = float(np.percentile(np.abs(sound), 99.7)) or 1.0
        sound = np.clip(sound * min(0.7 / peak, 80.0), -1, 1).astype(np.float32)
        sound = np.concatenate([sound, np.zeros(RATE // 4, np.float32)])
        with self.lock:
            only = self.languages[0] if len(self.languages) == 1 else None
            words, info = self._words(sound, only)
            if len(self.languages) > 1 and info.language_probability < (0.9 if info.language in self.languages else 0.95):
                # Not sure: take the best of the languages the user chose. English is always one of them, so it has to be clear.
                chances = dict(info.all_language_probs or [])
                best = max((code for code in self.languages if code != "en"), key=lambda code: chances.get(code, 0))
                if best != info.language:
                    words, info = self._words(sound, best)
        words = re.sub(r"\s+", " ", words).strip()
        return "" if _NOTHING.fullmatch(words) else words


class Ears:
    """Runs for as long as Angel does. heard(text, held, began) gets every finished sentence:
    held is True for the talk key, began is when it started. sign(on) says when she hears a voice."""

    def __init__(self, heard, sign=lambda on: None, trouble=lambda text: None):
        self.heard, self._sign, self.trouble = heard, sign, trouble
        self.hearing = False                # someone is talking right now
        self.on = True
        self.holding = False                # the talk key is down: take everything until it is released
        self.ready = threading.Event()
        self._sound = queue.Queue(maxsize=400)
        self._jobs = queue.Queue()

    def start(self):
        self.write = Writer()
        threading.Thread(target=self._writing, daemon=True).start()
        threading.Thread(target=self._listening, daemon=True).start()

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
        import sounddevice as sd
        told, failed = False, 0
        while True:
            try:
                with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=CHUNK, callback=self._callback):
                    self._follow(Sentences())
            except Exception as e:
                print(f"[Angel] Microphone: {str(e)[:120]}")
                if self.hearing:
                    self.sign(False)
                failed = 1 if self.ready.is_set() else failed + 1       # it worked until now
                if self.ready.is_set():
                    told = False
                self.ready.clear()
                if failed >= 3 and not told:                            # a short sleep or a new headset is no problem
                    told = True
                    self.trouble("I can't find a microphone, Daddy. Is one plugged in and allowed in Windows settings?")
            time.sleep(2)
            try:                            # notice a headset that was plugged in or out
                sd._terminate()
                sd._initialize()
            except Exception:
                pass

    def _follow(self, sentences):
        held, silent, early, began = None, 0, None, 0.0
        while True:
            try:
                chunk = self._sound.get(timeout=3)
            except queue.Empty:
                raise RuntimeError("no sound is arriving")
            self.ready.set()                            # sound really arrives
            silent = silent + 1 if not chunk.any() else 0
            if silent == int(20 * RATE / CHUNK):
                print("[Angel] The microphone sends only silence. Is it muted?")
            if self.holding:
                if held is None:
                    held = sentences.now if sentences.open else sentences.before
                    began = time.time()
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
            try:
                text = early[0] if finished and early else self.write(sound)
                if not finished:
                    early.append(text)
                elif text or held:
                    self.heard(text, held, began)
            except Exception as e:
                print(f"[Angel] Hearing: {type(e).__name__}: {str(e)[:120]}")
