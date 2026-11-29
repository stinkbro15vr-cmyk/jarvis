"""Voice typing: say "start typing", click where you want the words, and talk. They're typed into that window.

While it's on you don't need his name. "New line", "delete that", "press enter", "click Save", "close Notepad" and
"stop typing" do what they say; everything else is typed. It switches itself off after a few quiet minutes. What you
dictate isn't logged or remembered, and he won't type into a terminal.
"""
from __future__ import annotations

import ctypes
import re
import sys
import threading
import time

import pc_control
import skills

QUIET = 180  # seconds without a word before it switches itself off
MAC = sys.platform == "darwin"
_lock = threading.Lock()
_on = False
_last = 0.0
_typed: list[int] = []  # how long each piece was, newest last, for "delete that"
_fresh = True           # nothing typed yet on this line: no space in front

START = (r"(?:start|begin|turn on|enable) (?:voice )?(?:typing|dictation|dictating)(?: mode)?(?: for me)?|(?:voice )?(?:typing|dictation) (?:mode )?(?:on)?|"
         r"voice type|take (?:a )?dictation|dictation mode|type (?:what|everything) i say|type for me|(?:let me|i want to) (?:talk to type|voice type|dictate)")
STOP = (r"(?:stop|end|finish|quit|exit|cancel|turn off|disable) (?:the )?(?:voice )?(?:typing|dictation|dictating)(?: mode)?(?: now)?|"
        r"(?:voice )?(?:typing|dictation) (?:mode )?off|(?:i'?m )?done typing|stop writing|that'?s all i'?m typing")


def active() -> bool:
    global _on
    if _on and time.time() - _last > QUIET:
        _on = False
    return _on


def begin() -> dict:
    global _on, _last, _fresh
    with _lock:
        _on, _last, _fresh = True, time.time(), True
        _typed.clear()
    return {"reply": "Click where you want the words, then talk. Say stop typing when you're done.", "effect": "dictate_on"}


def end() -> dict:
    global _on
    was, _on = _on, False
    return {"reply": "Voice typing is off, {you}." if was else "Voice typing wasn't on, {you}.", "effect": "dictate_off"}


def handle(text: str) -> dict | None:
    said = skills.clean(text)
    if re.fullmatch(START, said):
        return begin()
    if re.fullmatch(STOP, said):
        return end()
    return None


def punctuate(words: str) -> str:
    """The marks you say out loud. "Period" only counts at the very end, so "a long period of time" survives."""
    words = " ".join(words.split())
    for spoken, mark in (("question mark", "?"), (r"exclamation (?:point|mark)", "!"), ("full stop", "."), ("comma", ",")):
        words = re.sub(rf"(?i)[,.]? ?\b{spoken}\b[,.]?", mark, words)
    return re.sub(r"(?i)[,.]? ?\bperiod\b\.?$", ".", words).strip()


def _tap(code: int, shift: bool = False, times: int = 1) -> None:
    keys = ctypes.windll.user32
    for _ in range(times):
        if shift:
            keys.keybd_event(0x10, 0, 0, 0)
        keys.keybd_event(code, 0, 0, 0)
        keys.keybd_event(code, 0, 2, 0)
        if shift:
            keys.keybd_event(0x10, 0, 2, 0)
        time.sleep(0.004)


def _ready() -> bool:
    """The window in front is one he may type into (JARVIS steps aside first)."""
    if pc_control.DRY_RUN:
        return True
    if MAC:
        import mac
        front = mac._script(['tell application "System Events"', "set p to first application process whose frontmost is true",
                             'try', 'if name of front window of p is "J.A.R.V.I.S." then', "set visible of p to false", "delay 0.6",
                             "end if", "end try", "return name of first application process whose frontmost is true", "end tell"]).lower()
        return bool(front) and not any(name in front for name in mac.NO_KEYS)
    return pc_control._ready_for_keys()


def _key(name: str, times: int = 1) -> None:
    """enter, newline (Shift+Enter, so chats don't send early) or backspace."""
    if pc_control.DRY_RUN:
        pc_control._log(f"(would press) {name} x{times}")
    elif MAC:
        import mac
        code = {"enter": "key code 36", "newline": "key code 36 using shift down", "backspace": "key code 51", "tab": "key code 48"}[name]
        mac._script([f"repeat {times} times", f'tell application "System Events" to {code}', "end repeat"])
    else:
        _tap({"enter": 0x0D, "newline": 0x0D, "backspace": 0x08, "tab": 0x09}[name], name == "newline", times)


def _put(words: str) -> None:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would type {len(words)} characters)")  # never the words themselves
    elif MAC:
        import mac
        mac._script(["on run argv", 'tell application "System Events" to keystroke (item 1 of argv)', "end run"], words)
    else:
        pc_control._type(words)


def take(text: str) -> dict:
    """One thing you said while voice typing is on. Returns whether it's still on, and a line for the badge."""
    global _last, _fresh
    if not active():
        return {"on": False}
    said = skills.clean(text)
    if not said:
        return {"on": True}
    _last = time.time()
    if re.fullmatch(STOP + r"|stop(?: it)?|i'?m done", said):
        return {"on": False, "reply": end()["reply"]}

    # things to do, rather than words to type: only when that's the whole sentence
    clicking = re.fullmatch(r"(?:double[ -])?click(?: on)? (?:the )?(?P<what>.{2,50})", said)
    if clicking:
        import screenuse
        done = screenuse.start(clicking.group("what"), twice=said.startswith("double"))
        return {"on": True, "note": done.get("reply", "")}
    app = re.fullmatch(r"(open|close) (?:the )?([a-z0-9]+(?: [a-z0-9]+)?)", said)
    if app and pc_control._exact_app(app.group(2)):  # a real app's name, so "close the door" is still just words
        verb, name = app.groups()
        if verb == "close":
            done = pc_control.close_app(name)
        else:
            label = pc_control.open_things(name)
            done = f"Opening {label}" if label else None
        if done:
            _fresh = True
            return {"on": True, "note": done}

    with _lock:
        if not _ready():
            return {"on": True, "note": "I can't type into that window. Click the one you want."}
        if re.fullmatch(r"(?:new|next) line", said):
            _key("newline")
            _typed.append(1)
            _fresh = True
            return {"on": True, "note": "New line"}
        if said == "new paragraph":
            _key("newline", 2)
            _typed.append(2)
            _fresh = True
            return {"on": True, "note": "New paragraph"}
        if re.fullmatch(r"(?:press |hit )?enter|send (?:it|that|the message|message)", said):
            _key("enter")
            _typed.clear()
            _fresh = True
            return {"on": True, "note": "Enter"}
        if re.fullmatch(r"(?:press |hit )?tab", said):
            _key("tab")
            _fresh = True
            return {"on": True, "note": "Tab"}
        if re.fullmatch(r"(?:delete|scratch|erase|undo|remove) that", said):
            if not _typed:
                return {"on": True, "note": "Nothing to delete"}
            _key("backspace", _typed.pop())
            _fresh = not _typed
            return {"on": True, "note": "Deleted"}
        words = punctuate(re.sub(r"(?i)^(?:hey |ok )?jarvis[,.]? ", "", text.strip()))
        words = "".join(c for c in words if ord(c) >= 32)[:600]
        if not words:
            return {"on": True}
        if not _fresh and words[0] not in ".,?!:;":
            words = " " + words
        _put(words)
        _typed.append(len(words))
        del _typed[:-30]
        _fresh = False
    return {"on": True, "note": words.strip()}
