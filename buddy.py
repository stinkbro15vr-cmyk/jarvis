"""The little guy: a tiny floating JARVIS that sits on top of your desktop, so the big screen can stay away.

"Show the little guy" / "hide the little guy". Click him to talk, double-click him to open the big screen, drag him
anywhere, right-click for the menu. He shows what JARVIS is doing and what he says. The big window keeps doing the
listening and talking, just out of the way. On Windows he's a small PowerShell window; on the Mac a see-through one.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pc_control
import skills

ROOT = Path(__file__).resolve().parent
port = 8765          # jarvis.py sets the real one
tuck_away = None     # jarvis.py: put the big window away
_process: subprocess.Popen | None = None
_now = {"mood": "idle", "words": "", "said": 0}
_starting = threading.Lock()


def update(mood: str, words: str = "") -> None:
    """The big screen says what it's doing, and he copies it."""
    if mood in ("idle", "listening", "thinking", "speaking"):
        _now["mood"] = mood
    if words:
        _now["words"] = " ".join(words.split())[:220]
        _now["said"] = int(time.time() * 1000)


def state() -> dict:
    # "fresh": said just now, so a little guy who has only just come out still shows it
    return {**_now, "on": running(), "fresh": time.time() * 1000 - _now["said"] < 9000}


def running() -> bool:
    return _process is not None and _process.poll() is None


_stopped = False  # JARVIS is closing: he doesn't come back out


def stop() -> None:
    global _stopped
    _stopped = True
    hide()


def show() -> bool:
    if _stopped:
        return False
    if pc_control.DRY_RUN:
        pc_control._log("(would show the little guy)")
        return True
    with _starting:
        return running() or _start()


def summon() -> bool:
    """You called his name: he comes out to answer."""
    return show()


# ---- coming and going by himself
AWAY_AFTER = 2.5      # seconds off the big screen before he appears, so a quick glance elsewhere doesn't count
big_in_front = None   # jarvis.py (Windows): is the big screen the window in front right now?
game_on = None        # jarvis.py: is a game in front? Then he only comes out while JARVIS is talking
_seen = {"focus": False, "at": 0.0}  # what the screen itself reports (the only way to tell on a Mac)


def seen(focused: bool) -> None:
    _seen.update(focus=focused, at=time.time())


def wanted() -> bool:
    """Unless you've put him away: "hide the little guy" keeps him away until you ask for him again."""
    return skills.load().get("buddy") is not False


def on_big_screen() -> bool:
    if big_in_front:
        return bool(big_in_front())
    return _seen["focus"] and time.time() - _seen["at"] < 12


def tick(away_since: float | None, now: float) -> float | None:
    """One look: bring him out if you've been away a moment, put him back if you're on the big screen."""
    if on_big_screen():
        if running():
            hide()
        return None
    since = away_since or now
    if game_on and game_on():
        busy = _now["mood"] != "idle" or now * 1000 - _now["said"] < 8000
        if running() and not busy:
            hide()  # straight back out of the game's way
        return since
    if not running() and now - since >= AWAY_AFTER and wanted():
        show()
    elif running() and not wanted():
        hide()
    return since


def _watch() -> None:
    away = None
    time.sleep(12)  # let the big screen open first
    while True:
        try:
            away = tick(away, time.time())
        except Exception as err:  # noqa: BLE001 - watching must never stop JARVIS
            pc_control._log(f"The little guy's watch hiccuped: {type(err).__name__}")
            time.sleep(30)
        time.sleep(1.2)


def _start() -> bool:
    global _process
    try:
        if os.name == "nt":
            _process = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                 "-File", str(ROOT / "buddy.ps1"), "-Port", str(port), "-ParentId", str(os.getpid())],
                creationflags=pc_control.NO_WINDOW, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform == "darwin":
            _process = subprocess.Popen(["osascript", "-l", "JavaScript", str(ROOT / "buddy_mac.js"), str(port), str(os.getpid())],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return False
    except OSError as err:
        pc_control._log(f"The little guy couldn't start: {err}")
        return False
    time.sleep(0.8)
    return running()


def hide() -> None:
    global _process
    if running():
        _process.terminate()
    _process = None


def _remember(on: bool) -> None:
    data = skills.load()
    data["buddy"] = on
    skills.save(data)


def boot() -> None:
    if not pc_control.DRY_RUN:
        threading.Thread(target=_watch, daemon=True).start()


def dismissed() -> None:
    """"Hide" picked from his own menu."""
    _remember(False)
    hide()


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    who = r"(?:the |your |a |my )?(?:little (?:guy|dude|man|jarvis)|buddy|pet|mini (?:me|jarvis|guy)|desktop (?:buddy|pet|jarvis|guy))"
    if re.fullmatch(rf"(?:show|bring (?:out|up|back)|open|give me|get|summon|turn on|start)(?: me)? {who}(?: out)?|(?:buddy|little guy|pet) mode(?: on)?|"
                    r"(?:go|get) (?:off|out of) (?:my |the )?(?:screen|way)", said):
        if not show():
            return "The little guy wouldn't come out, {you}."
        _remember(True)
        if tuck_away:
            threading.Timer(2.5, tuck_away).start()
        return "Here he is, {you}. Click him to talk, and double-click him for the big screen."
    if re.fullmatch(rf"(?:hide|close|remove|dismiss|get rid of|turn off|stop|put away)(?: me)? {who}|(?:buddy|little guy|pet) mode off", said):
        _remember(False)
        hide()
        return "He's put away, {you}."
    return None
