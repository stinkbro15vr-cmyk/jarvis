"""JARVIS's own ears on this PC: the microphone, a voice detector (Silero) and OpenAI's Whisper on the graphics card.

Nothing heard leaves the computer and nothing is saved. Each stretch of talking becomes words that go straight to
the JARVIS screen, which decides whether they were meant for him (his name, the answer to his question, voice
typing) in exactly the way it does with a browser's speech service. They're never written to the log.

Used when Whisper, a graphics card and the two files in JARVIS-Memory/ears are there (dad's PC). Anywhere else
(the Mac, a shared copy) the screen's own ears carry on as before.
"""
from __future__ import annotations

import collections
import ctypes
import os
import re
import sys
import threading
import time
import wave
from ctypes import wintypes
from pathlib import Path

import pc_control

FOLDER = Path.home() / "JARVIS-Memory" / "ears"
MODEL_FILE = FOLDER / "small.en.pt"
VAD_FILE = FOLDER / "silero_vad.jit"
RATE = 16000
FRAME = 512                 # 32 ms: what the voice detector looks at in one go
STEP = FRAME / RATE
PRE_ROLL = 12               # frames from just before you started (~0.4 s), so the first word isn't clipped
START_PROB, KEEP_PROB = 0.6, 0.35
START_FRAMES = 3            # ~0.1 s of voice before it counts as talking: a cough or a knock is shorter
END_QUIET = 0.45            # seconds of quiet that end what you were saying
LONGEST = 14.0              # a stretch longer than this is written down anyway
PREVIEW_EVERY = 0.7         # seconds between the live words shown while you talk
PROMPT = None              # no hint: "Jarvis," as a hint made Whisper sometimes skip the name when you said it
# what Whisper makes up when it hears breathing, a fan or a click
JUNK = {"", "you", "and", "so", "the", "uh", "um", "hmm", "mm", "mhm", "oh", "ah", "i", "a", "it", "bye", "thank you",
        "thanks", "thank you very much", "thanks for watching", "thank you for watching", "please subscribe",
        "subtitles by the amara.org community", "okay", "yeah"}

status = "off"              # off | loading | on | failed
detail = ""
enabled = True              # the screen's "listening off" switches this off: nothing is written down then
push = lambda event, keep=8: None  # noqa: E731 - jarvis.py: hands an event to the JARVIS screen
playing = lambda: False     # noqa: E731 - jarvis.py: True while a game is on (less work for the graphics card then)
on_ready = lambda: None     # noqa: E731 - jarvis.py: the old wake listener steps aside
on_words = lambda text: None  # noqa: E731 - jarvis.py: words heard while no JARVIS screen is open
heard_at = 0.0              # when words last arrived, for the self check


def available() -> bool:
    """Everything my own ears need is on this computer."""
    if sys.platform != "win32" or os.environ.get("JARVIS_EARS") == "off":
        return False
    if not (MODEL_FILE.is_file() and VAD_FILE.is_file()):
        return False
    import importlib.util
    return all(importlib.util.find_spec(name) for name in ("torch", "whisper", "numpy"))


class Writer:
    """Turns a stretch of sound into words with Whisper. Kept on the graphics card, half size: about 0.5 GB."""

    def __init__(self) -> None:
        import torch
        import whisper
        self.torch, self.whisper = torch, whisper
        if not torch.cuda.is_available() and os.environ.get("JARVIS_EARS_DEVICE") != "cpu":
            raise RuntimeError("no graphics card that Whisper can use")
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        torch.set_num_threads(2)
        model = whisper.load_model(str(MODEL_FILE), device=self.device)
        if self.device == "cuda":  # half-size numbers are twice as quick; the layer norms stay full size
            for part in model.modules():
                if not isinstance(part, whisper.model.LayerNorm):
                    for p in part.parameters(recurse=False):
                        p.data = p.data.half()
        self.model = model
        self.fp16 = self.device == "cuda"
        self.lock = threading.Lock()
        import numpy
        self.words(numpy.zeros(RATE, numpy.float32))  # the first one is slow: get it out of the way

    def words(self, audio) -> tuple[str, float, float]:
        """(text, how sure, how likely it was no speech at all) for 16 kHz sound as float32 numbers."""
        torch, whisper = self.torch, self.whisper
        with self.lock, torch.inference_mode():
            sound = torch.from_numpy(whisper.pad_or_trim(audio)).to(self.device)
            mel = whisper.log_mel_spectrogram(sound, self.model.dims.n_mels)
            if self.fp16:
                mel = mel.half()
            options = whisper.DecodingOptions(language="en", fp16=self.fp16, without_timestamps=True, prompt=PROMPT,
                                              temperature=0.0)
            result = whisper.decode(self.model, mel, options)
        text = " ".join(result.text.split())
        if result.compression_ratio > 2.4:  # "the the the the": made up
            return "", -9.0, 1.0
        return text, result.avg_logprob, result.no_speech_prob


def junk(text: str, sure: float, nothing: float, voiced: float) -> bool:
    """Words Whisper made up out of a noise, rather than words somebody said."""
    plain = re.sub(r"[^a-z' ]+", "", text.lower()).strip()
    if sure < -1.0 or (nothing > 0.6 and sure < -0.4):
        return True
    if plain in JUNK and (voiced < 0.7 or nothing > 0.3 or sure < -0.5):
        return True
    return bool(re.fullmatch(r"[\W_]*|\[[^\]]*\]|\([^)]*\)|[♪\s]+", text))


class Ears:
    def __init__(self, wave_file: str | None = None) -> None:
        self.wave_file = wave_file   # tests: hear a recording instead of the microphone
        self.writer: Writer | None = None
        self.vad = None
        self._stopped = False
        self._cond = threading.Condition()
        self._finals: collections.deque = collections.deque()
        self._preview: tuple | None = None
        self._failures = 0
        # the stretch being heard right now
        self._pre: collections.deque = collections.deque(maxlen=PRE_ROLL)
        self._talk: list | None = None
        self._hits = self._voiced = self._quiet = 0
        self._id = 0
        self._t0 = self._onset = 0.0
        self._shown = 0.0

    # ---------------------------------------------------------------- starting
    def start(self) -> None:
        threading.Thread(target=self._boot, daemon=True, name="ears").start()

    def stop(self) -> None:
        self._stopped = True
        with self._cond:
            self._cond.notify_all()

    def _boot(self) -> None:
        global status, detail
        status = "loading"
        try:
            import numpy
            import torch
            self._np = numpy
            self.writer = Writer()
            self.vad = torch.jit.load(str(VAD_FILE), map_location="cpu").eval()
        except Exception as err:  # noqa: BLE001 - whatever it is, the screen's own ears take over
            status, detail = "failed", f"{type(err).__name__}: {err}"[:200]
            pc_control._log(f"Ears: my own ears couldn't start ({detail}), so the screen listens instead")
            return
        status = "on"
        pc_control._log(f"Ears: my own ears are on ({self.writer.device}). Nothing I hear leaves this computer.")
        threading.Thread(target=self._write_forever, daemon=True, name="ears-writer").start()
        on_ready()
        if self.wave_file == "-":
            return  # tests: recordings are played in with feed()
        if self.wave_file:
            self._hear_file(self.wave_file)
        else:
            self._hear_forever()

    # ---------------------------------------------------------------- hearing
    def _frame(self, samples, now: float) -> None:
        """One 32 ms piece of sound: numbers from -1 to 1."""
        torch = self.writer.torch
        if not enabled:
            self._talk = None
            self._pre.clear()
            return
        with torch.inference_mode():
            chance = float(self.vad(torch.from_numpy(samples), RATE))
        if self._talk is None:
            self._pre.append(samples)
            self._hits = self._hits + 1 if chance >= START_PROB else 0
            if self._hits >= START_FRAMES:
                self._talk = list(self._pre)
                self._pre.clear()
                self._voiced, self._quiet, self._shown = self._hits, 0, 0.0
                self._id += 1
                self._t0 = now - len(self._talk) * STEP
                self._onset = now - self._hits * STEP  # when the voice itself began
                push({"type": "ears", "what": "start", "id": self._id, "t0": int(self._t0 * 1000),
                      "onset": int(self._onset * 1000)}, 3)
            return
        self._talk.append(samples)
        if chance >= KEEP_PROB:
            self._voiced += 1
            self._quiet = 0
        else:
            self._quiet += 1
        seconds = len(self._talk) * STEP
        if self._quiet * STEP >= END_QUIET or seconds >= LONGEST:
            keep = len(self._talk) - max(0, self._quiet - 6)  # most of the quiet at the end goes
            sound = self._np.concatenate(self._talk[:keep])
            voiced = self._voiced * STEP
            self._talk = None
            self._hits = 0
            with self._cond:
                self._finals.append((self._id, sound, voiced, self._onset, now - self._quiet * STEP))
                self._preview = None
                self._cond.notify_all()
        elif seconds - self._shown >= PREVIEW_EVERY and seconds >= 0.6 and not playing():
            self._shown = seconds
            with self._cond:
                self._preview = (self._id, self._np.concatenate(self._talk[-int(8 / STEP):]))
                self._cond.notify_all()

    def _write_forever(self) -> None:
        global heard_at
        while not self._stopped:
            with self._cond:
                while not self._finals and not self._preview and not self._stopped:
                    self._cond.wait(1)
                if self._stopped:
                    return
                final = self._finals.popleft() if self._finals else None
                preview = None if final else self._preview
                self._preview = None
            try:
                if final:
                    number, sound, voiced, t0, t1 = final
                    text, sure, nothing = self.writer.words(sound)
                    if junk(text, sure, nothing, voiced):
                        text = ""
                    if text:
                        heard_at = time.time()
                    push({"type": "ears", "what": "final", "id": number, "text": text,
                          "onset": int(t0 * 1000), "t1": int(t1 * 1000)}, 8)
                    if text:
                        on_words(text)
                elif preview and preview[0] == self._id and self._talk is not None:
                    text, sure, nothing = self.writer.words(preview[1])
                    if text and not junk(text, sure, nothing, 1.0):
                        push({"type": "ears", "what": "partial", "id": preview[0], "text": text}, 2)
                self._failures = 0
            except Exception as err:  # noqa: BLE001 - one bad moment mustn't end his hearing
                self._failures += 1
                pc_control._log(f"Ears: couldn't write that down ({type(err).__name__}: {str(err)[:120]})")
                if self._failures >= 5:
                    self._give_up("the graphics card kept failing")
                    return
                time.sleep(1)

    def _give_up(self, why: str) -> None:
        global status, detail
        status, detail = "failed", why
        self._stopped = True
        pc_control._log(f"Ears: my own ears stopped ({why}), so the screen listens instead")

    def _hear_file(self, path: str) -> None:
        """Tests: a 16 kHz mono recording played into the ears as if it were the microphone, with quiet after it."""
        np = self._np
        with wave.open(path) as w:
            raw = w.readframes(w.getnframes())
        samples = np.concatenate([np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768,
                                  np.zeros(int(RATE * 1.2), np.float32)])
        start = time.time()
        for i in range(0, len(samples) - FRAME + 1, FRAME):
            due = start + (i + FRAME) / RATE
            time.sleep(max(0.0, due - time.time()))  # as fast as it would really arrive
            self._frame(samples[i:i + FRAME], due)

    def _hear_forever(self) -> None:
        complained = False
        while not self._stopped:
            try:
                self._record()
                complained = False
            except OSError as err:
                if not complained:
                    pc_control._log(f"Ears: I can't use the microphone ({err})")
                    complained = True
                time.sleep(5)

    def _record(self) -> None:
        """The microphone, through Windows' own sound system (no add-ons), 32 ms at a time."""
        from clap import _Format, _Header
        winmm = ctypes.WinDLL("winmm")
        handle = ctypes.c_void_p()
        shape = _Format(1, 1, RATE, RATE * 2, 2, 16, 0)

        def call(name: str, *args) -> None:
            code = getattr(winmm, name)(*args)
            if code:
                raise OSError(f"{name} failed ({code})")

        call("waveInOpen", ctypes.byref(handle), ctypes.c_uint(0xFFFFFFFF), ctypes.byref(shape),
             ctypes.c_size_t(0), ctypes.c_size_t(0), wintypes.DWORD(0))
        size = FRAME * 2
        buffers = [ctypes.create_string_buffer(size) for _ in range(16)]
        headers = [_Header(ctypes.cast(b, ctypes.c_void_p), size) for b in buffers]
        length = ctypes.sizeof(_Header)
        try:
            for header in headers:
                call("waveInPrepareHeader", handle, ctypes.byref(header), length)
                call("waveInAddBuffer", handle, ctypes.byref(header), length)
            call("waveInStart", handle)
            turn, last_sound = 0, time.time()
            while not self._stopped:
                header = headers[turn]
                if header.flags & 1:  # this piece is full
                    raw = buffers[turn].raw[:header.recorded // 2 * 2]
                    call("waveInAddBuffer", handle, ctypes.byref(header), length)
                    turn = (turn + 1) % len(headers)
                    last_sound = time.time()
                    if len(raw) == FRAME * 2:
                        np = self._np
                        self._frame(np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768, last_sound)
                else:
                    time.sleep(0.008)
                    if time.time() - last_sound > 3:
                        raise OSError("the microphone stopped sending sound")
        finally:
            winmm.waveInReset(handle)
            for header in headers:
                winmm.waveInUnprepareHeader(handle, ctypes.byref(header), length)
            winmm.waveInClose(handle)


_ears: Ears | None = None


def start(wave_file: str | None = None) -> bool:
    global _ears, status
    if not available() and not wave_file:
        status = "off"
        return False
    _ears = Ears(wave_file)
    status = "loading"  # said at once, so the screen waits for these ears instead of using an online service
    _ears.start()
    return True


def stop() -> None:
    if _ears:
        _ears.stop()


_playing = threading.Lock()


def feed(path: str) -> bool:
    """Tests: play a 16 kHz mono recording into the ears as if someone said it (one after another, like one mic)."""
    if not _ears or status != "on" or not Path(path).is_file():
        return False

    def play() -> None:
        with _playing:
            _ears._hear_file(path)
    threading.Thread(target=play, daemon=True).start()
    return True
