"""Wakes JARVIS on two claps. Listens on this computer only; the sound is checked and thrown away."""
from __future__ import annotations

import array
import ctypes
import threading
import time
from ctypes import wintypes

import pc_control

RATE = 16000
BLOCK = 160  # a hundredth of a second


class Detector:
    """A clap is a sudden, crisp sound that dies almost at once. We want exactly two, close together."""

    def __init__(self, sensitivity: float = 1.0) -> None:
        self.threshold = 0.14 / max(0.2, sensitivity)
        self.floor = 0.01      # how loud the room is
        self.block = 0
        self.previous = 0.0
        self.candidate: list | None = None  # [start block, loudest, crispness]
        self.claps: list[int] = []
        self.deaf_until = 0
        self.peaks: tuple[float, float] = (0, 0)
        self._left = array.array("h")

    def feed(self, samples: array.array) -> bool:
        self._left.extend(samples)
        heard = False
        while len(self._left) >= BLOCK:
            heard = self._block(self._left[:BLOCK]) or heard
            del self._left[:BLOCK]
        return heard

    def _block(self, chunk: array.array) -> bool:
        self.block += 1
        peak = max(max(chunk), -min(chunk)) / 32768
        level = max(self.threshold, self.floor * 8)
        if self.candidate:
            start, loudest, crisp = self.candidate
            age = self.block - start
            if age <= 1:
                self.candidate[1] = max(loudest, peak)
                self.candidate[2] = max(crisp, self._crispness(chunk))
            elif age >= 3 and peak < loudest * 0.3:
                self.candidate = None
                if crisp > 0.55:
                    self._clap(start, loudest)
                else:
                    self.claps = []  # a thump or a bump
            elif age > 12:
                self.candidate = None
                self.claps = []      # it kept going: talking, music, a game
                self.deaf_until = self.block + 30
        elif peak > level and self.previous < level * 0.5:
            if self.block > self.deaf_until:
                self.candidate = [self.block, peak, self._crispness(chunk)]
            else:
                self.deaf_until = max(self.deaf_until, self.block + 60)  # still rattling
        else:
            self.floor = self.floor * 0.99 + min(peak, 0.2) * 0.01
        self.previous = peak

        if self.claps and not self.candidate:
            quiet = self.block - self.claps[-1]
            if len(self.claps) == 2 and quiet > 40:   # two claps and then nothing more
                self.claps = []
                return True
            if len(self.claps) == 1 and quiet > 80:
                self.claps = []
        return False

    def _clap(self, start: int, loudest: float) -> None:
        gap = start - self.claps[-1] if self.claps else None
        if gap is None or gap > 80:
            self.claps = [start]
        elif gap < 12 or len(self.claps) >= 2:
            self.claps = []          # a rattle of clicks, like typing
            self.deaf_until = self.block + 60
        else:
            self.claps.append(start)
        self.peaks = (self.peaks[1], loudest)

    @staticmethod
    def _crispness(chunk: array.array) -> float:
        """Claps are full of fast wiggles; voices and thumps are smooth."""
        total = sum(map(abs, chunk)) or 1
        return sum(abs(chunk[i] - chunk[i - 1]) for i in range(1, len(chunk))) / total


# ---------------------------------------------------------------- the microphone (Windows)

class _Format(ctypes.Structure):
    _fields_ = [("tag", wintypes.WORD), ("channels", wintypes.WORD), ("rate", wintypes.DWORD),
                ("bytes_per_second", wintypes.DWORD), ("align", wintypes.WORD), ("bits", wintypes.WORD),
                ("extra", wintypes.WORD)]


class _Header(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("length", wintypes.DWORD), ("recorded", wintypes.DWORD),
                ("user", ctypes.c_size_t), ("flags", wintypes.DWORD), ("loops", wintypes.DWORD),
                ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


class Listener:
    def __init__(self, on_clap, enabled, sensitivity: float = 1.0) -> None:
        self.on_clap = on_clap
        self.enabled = enabled  # asked once a second, so it can be switched on and off while running
        self.sensitivity = sensitivity
        self.ready = False
        self._stopped = False
        self._deaf_until = 0.0

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._stopped = True

    def mute(self, seconds: float) -> None:
        """Ignore claps for a moment, so JARVIS's own sounds can't wake him."""
        self._deaf_until = max(self._deaf_until, time.time() + seconds)

    def _run(self) -> None:
        complained = False
        while not self._stopped:
            if not self.enabled():
                self.ready = False
                time.sleep(1)
                continue
            try:
                self._record()
                complained = False
            except OSError as err:
                if not complained:
                    pc_control._log(f"Clap wake can't use the microphone: {err}")
                    complained = True
                time.sleep(15)
            self.ready = False

    def _record(self) -> None:
        winmm = ctypes.WinDLL("winmm")
        handle = ctypes.c_void_p()
        shape = _Format(1, 1, RATE, RATE * 2, 2, 16, 0)

        def call(name: str, *args) -> None:
            code = getattr(winmm, name)(*args)
            if code:
                raise OSError(f"{name} failed ({code})")

        call("waveInOpen", ctypes.byref(handle), ctypes.c_uint(0xFFFFFFFF), ctypes.byref(shape),
             ctypes.c_size_t(0), ctypes.c_size_t(0), wintypes.DWORD(0))
        size = RATE // 20 * 2  # a twentieth of a second
        buffers = [ctypes.create_string_buffer(size) for _ in range(10)]
        headers = [_Header(ctypes.cast(b, ctypes.c_void_p), size) for b in buffers]
        length = ctypes.sizeof(_Header)
        try:
            for header in headers:
                call("waveInPrepareHeader", handle, ctypes.byref(header), length)
                call("waveInAddBuffer", handle, ctypes.byref(header), length)
            call("waveInStart", handle)
            self.ready = True
            pc_control._log("Clap wake ready. Clap twice.")
            self.mute(8)  # a microphone switching on can pop, which sounds like a clap
            detector = Detector(self.sensitivity)
            turn, last_audio, last_check = 0, time.time(), time.time()
            while not self._stopped:
                header = headers[turn]
                if header.flags & 1:  # this slice is full
                    samples = array.array("h", buffers[turn].raw[:header.recorded // 2 * 2])
                    call("waveInAddBuffer", handle, ctypes.byref(header), length)
                    turn = (turn + 1) % len(headers)
                    last_audio = time.time()
                    if detector.feed(samples) and time.time() > self._deaf_until:
                        pc_control._log(f"Heard two claps ({detector.peaks[0]:.2f}, {detector.peaks[1]:.2f})")
                        self.mute(4)
                        self.on_clap()
                else:
                    time.sleep(0.01)
                    if time.time() - last_audio > 3:
                        raise OSError("the microphone stopped sending sound")
                if time.time() - last_check > 1:
                    last_check = time.time()
                    if not self.enabled():
                        break
        finally:
            winmm.waveInReset(handle)
            for header in headers:
                winmm.waveInUnprepareHeader(handle, ctypes.byref(header), length)
            winmm.waveInClose(handle)
