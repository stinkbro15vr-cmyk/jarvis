"""Listens for the wake phrases using the speech recogniser built into Windows.

It runs completely on this computer: nothing it hears is saved or sent anywhere.
It only knows the wake phrases, and anything else is thrown away.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time

import pc_control

PHRASES = ["wake up daddy's home", "wake up daddys home", "daddy's home", "daddy is home", "hey jarvis", "wake up jarvis",
           "jarvis wake up", "wake up", "wake up buddy", "wake up now", "wake up wake up", "wakey wakey",
           # just the name: heard here on the computer, it's answered at once instead of after the backup ears
           "jarvis", "ok jarvis", "okay jarvis", "yo jarvis", "hi jarvis", "hello jarvis", "jarvis you there",
           "you there jarvis", "are you there jarvis", "jarvis are you there"]
CONFIDENCE = float(os.environ.get("JARVIS_WAKE_CONFIDENCE") or 0.66)

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine([Globalization.CultureInfo]::GetCultureInfo('en-US'))
# stop Windows slowly retraining itself on background noise, which makes wake words drift
try { $engine.UpdateRecognizerSetting('AdaptationOn', 0) } catch {}
# answer as soon as the wake words end, not half a second later
try { $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(250); $engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(350) } catch {}
$choices = New-Object System.Speech.Recognition.Choices
foreach ($p in $env:JARVIS_PHRASES -split '\|') { $choices.Add([string]$p) }
$builder = New-Object System.Speech.Recognition.GrammarBuilder
$builder.Culture = $engine.RecognizerInfo.Culture
$builder.Append($choices)
$wake = New-Object System.Speech.Recognition.Grammar($builder)
$wake.Name = 'wake'
$engine.LoadGrammar($wake)
# Ordinary speech lands here instead of being mistaken for a wake phrase
$other = New-Object System.Speech.Recognition.DictationGrammar
$other.Name = 'other'
$engine.LoadGrammar($other)
if ($env:JARVIS_WAVE) { $engine.SetInputToWaveFile($env:JARVIS_WAVE) } else { $engine.SetInputToDefaultAudioDevice() }
[Console]::Out.WriteLine('READY'); [Console]::Out.Flush()
while ($true) {
    if ($env:JARVIS_PARENT -and -not (Get-Process -Id $env:JARVIS_PARENT -ErrorAction SilentlyContinue)) { break }
    $r = $engine.Recognize([TimeSpan]::FromSeconds(4))
    if ($r -and $r.Grammar.Name -eq 'wake') {
        $c = $r.Confidence.ToString([Globalization.CultureInfo]::InvariantCulture)
        [Console]::Out.WriteLine("HEARD|$($r.Text)|$c"); [Console]::Out.Flush()
    }
    if ($env:JARVIS_WAVE -and -not $r) { break }
}
"""


def command(extra_env: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    env = {**os.environ, "JARVIS_PHRASES": "|".join(PHRASES), **extra_env}
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT], env


class Listener:
    def __init__(self, on_wake) -> None:
        self.on_wake = on_wake
        self.ready = False
        self.process: subprocess.Popen | None = None
        self._last = 0.0
        self._stopped = False

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._stopped = True
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def _run(self) -> None:
        wait = 5
        while not self._stopped:
            args, env = command({"JARVIS_PARENT": str(os.getpid())})
            started = time.time()
            try:
                self.process = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                stdin=subprocess.DEVNULL, creationflags=pc_control.NO_WINDOW,
                                                text=True, encoding="utf-8", errors="replace")
                for line in self.process.stdout:
                    self._line(line.strip())
                problem = (self.process.stderr.read() or "").strip().splitlines()
                if problem and not self._stopped:
                    pc_control._log(f"Wake listener stopped: {problem[0][:200]}")
            except OSError as err:
                pc_control._log(f"Wake listener couldn't start: {err!r}")
            self.ready = False
            wait = 5 if time.time() - started > 60 else min(wait * 2, 120)  # e.g. no microphone plugged in
            time.sleep(wait)

    def _line(self, line: str) -> None:
        if line == "READY":
            self.ready = True
            pc_control._log("Wake listener ready. Say: wake up daddy's home")
        elif line.startswith("HEARD|"):
            _, phrase, confidence = line.split("|", 2)
            pc_control._log(f"Heard '{phrase}' ({float(confidence):.2f})")
            if float(confidence) >= CONFIDENCE and time.time() - self._last > 4:
                self._last = time.time()
                self.on_wake(phrase)
