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
import threading
import time

import numpy as np

RATE = 16000
CHUNK = 512                 # 32 ms, the size Silero expects
PRE_ROLL = 14               # chunks kept from before the first sound, so the first word is whole
START = 3                   # speech chunks that open a sentence
PAUSE = 9                   # quiet chunks (0.3 s) before transcribing early
END = 20                    # quiet chunks (0.65 s) that end a sentence
LONGEST = int(20 * RATE / CHUNK)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LANGUAGE = os.getenv("SPEECH_LANGUAGE", "en") or None

# ── Her name ──────────────────────────────────────────────
_CALL = r"(?:hey+|hay|hi+|hello|hei|ok(?:ay)?|yo+|oi|oh|ay+|eh|a|wake up|listen|excuse me|please|so|and|um+|uh+)"
_NAME = (r"(?:angels?|angles?|angela|angelo|ange|angie|an[gj][aeiu]l|anjali|en[gj][aeiu]l|engels?|anjo|aangel|"
         r"injel|unjel|ainjel|angell|ankle|a angel|an gel|and gel|in gel)")
_SURE = r"(?:angels?|angles?|anjel|enjel|engels?|angell|aangel)"
_START = re.compile(rf"^(?:(?:{_CALL}[\s,.!]+)+{_NAME}|{_SURE}(?=[\s,.!?]|$))\b[\s,.!?:;-]*(?:{_SURE}\b[\s,.!?]*)?", re.I)
_FINISH = re.compile(rf"[\s,]+(?:{_CALL}[\s,]+)?{_SURE}[\s.!?]*$", re.I)
_NOT_ME = re.compile(r"^angels?\s+(?:is|are|was|were|has|investors?|numbers?|cake|falls)\b|^angles?\s+(?!\W)(?:of|is|are|between)\b", re.I)
_FIRST_WORDS = re.compile(rf"^{_CALL}[\s,.!]+([a-z']+)[\s,.!?]*", re.I)


def called(text: str):
    """(was she called?, what was asked). "Hey angle, open notepad" -> (True, "open notepad")."""
    text = text.strip()
    if _NOT_ME.match(text):
        return False, text
    m = _START.match(text)
    if m:
        return True, text[m.end():].strip()
    m = _FIRST_WORDS.match(text)            # "hey enjil", "hey anchel"
    if m and m.group(0).lower().startswith(("hey", "hay", "hei", "ok")):
        if difflib.SequenceMatcher(None, m.group(1).lower(), "angel").ratio() >= 0.72:
            return True, text[m.end():].strip()
    m = _FINISH.search(text)
    if m and len(text.split()) > 2 and re.match(
            r"(?:open|close|click|type|press|scroll|play|stop|search|go|show|tell|what|who|how|why|when|where|can|could|will|"
            r"please|turn|set|remind|good|thank|hello|hi|hey|come|are|do|is|help|find|write|read|make|sing|dance|wave)\b", text, re.I):
        return True, text[:m.start()].strip(" ,")
    return False, text


# What Whisper writes when there was only noise
_NOTHING = re.compile(r"(?:thanks?(?: you)?(?: (?:so|very) much)?(?: for watching)?|bye(?:[- ]bye)?|you|so|oh|uh|um|hmm+|mm+|the|i|"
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
    """Whisper: sound in, words out."""
    HINT = "Hey Angel, open Notepad. Angel, click sign in. Scroll down, Angel."

    def __init__(self):
        wish, model = os.getenv("WHISPER_DEVICE", "auto"), os.getenv("WHISPER_MODEL")
        self.lock = threading.Lock()
        tries = []
        if wish in ("auto", "cuda") and self._graphics_files():
            tries.append((model or "small", "cuda", "int8_float16"))        # 0.2 s a sentence
        tries.append((model or "base", "cpu", "int8"))                      # 0.8 s a sentence
        for name, device, kind in tries:
            try:
                self.model = self._load(name, device, kind)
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
    def _load(name, device, kind):
        from faster_whisper import WhisperModel
        threads = max(2, min(8, (os.cpu_count() or 4) // 2))
        try:
            return WhisperModel(name, device=device, compute_type=kind, cpu_threads=threads, local_files_only=True)
        except Exception as e:
            if "cuda" in str(e).lower() or "cublas" in str(e).lower():
                raise
        print("[Angel] Downloading my ears (150 to 460 MB, only once)...")
        return WhisperModel(name, device=device, compute_type=kind, cpu_threads=threads)

    def __call__(self, sound) -> str:
        if len(sound) < RATE * 0.25:
            return ""
        peak = float(np.percentile(np.abs(sound), 99.7)) or 1.0
        sound = np.clip(sound * min(0.7 / peak, 80.0), -1, 1).astype(np.float32)
        sound = np.concatenate([sound, np.zeros(RATE // 4, np.float32)])
        with self.lock:
            parts, _ = self.model.transcribe(sound, language=LANGUAGE, beam_size=2, temperature=0.0, initial_prompt=self.HINT,
                                             condition_on_previous_text=False, without_timestamps=True)
            words = " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.85 and p.avg_logprob > -1.4)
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
        told = False
        while True:
            try:
                with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=CHUNK, callback=self._callback):
                    self.ready.set()
                    told = False
                    self._follow(Sentences())
            except Exception as e:
                print(f"[Angel] Microphone: {str(e)[:120]}")
                if not told and not self.ready.is_set():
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
