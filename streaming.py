"""A streaming co-host: OBS by voice, clips, windows side by side, lofi, your latest videos and
email drafts.

OBS is reached only on this computer (Tools, WebSocket Server Settings). Going live always asks
first, and emails are only ever drafted: you press send.
"""
from __future__ import annotations

import base64
import ctypes
import difflib
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

import browsing
import mac
import pc_control
import skills

MAC, WINDOWS = pc_control.MAC, pc_control.WINDOWS
password = lambda: ""  # noqa: E731 - jarvis.py supplies OBS_PASSWORD from the .env file
PORT = 4455
HOW = ("I can't reach OBS, {you}. Open OBS, click Tools, WebSocket Server Settings, turn the server on, "
       "and either untick authentication or put the password in my .env file as OBS_PASSWORD.")


# ---------------------------------------------------------------- talking to OBS

class OBSError(Exception):
    pass


class OBS:
    """The few parts of the obs-websocket protocol JARVIS needs."""

    def __enter__(self) -> "OBS":
        try:
            self.sock = socket.create_connection(("127.0.0.1", PORT), timeout=3)
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall((f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            self.buffer = b""
            while b"\r\n\r\n" not in self.buffer:
                self._more()
            head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
            if b" 101 " not in head.split(b"\r\n")[0]:
                raise OBSError("not OBS")
            hello = self._read()["d"]
            identify = {"rpcVersion": 1, "eventSubscriptions": 0}
            if "authentication" in hello:
                challenge = hello["authentication"]
                secret = base64.b64encode(hashlib.sha256((password() + challenge["salt"]).encode()).digest())
                identify["authentication"] = base64.b64encode(
                    hashlib.sha256(secret + challenge["challenge"].encode()).digest()).decode()
            self._write({"op": 1, "d": identify})
            if self._read().get("op") != 2:
                raise OBSError("OBS refused the password")
        except (OSError, ValueError, KeyError, struct.error) as err:
            raise OBSError(str(err)) from err
        return self

    def __exit__(self, *_) -> None:
        self.sock.close()

    def _more(self) -> None:
        got = self.sock.recv(65536)
        if not got:
            raise OBSError("OBS closed the connection")
        self.buffer += got

    def _take(self, count: int) -> bytes:
        while len(self.buffer) < count:
            self._more()
        part, self.buffer = self.buffer[:count], self.buffer[count:]
        return part

    def _read(self) -> dict:
        message = b""
        while True:
            first, second = self._take(2)
            length = second & 127
            if length == 126:
                length = struct.unpack(">H", self._take(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._take(8))[0]
            if length > 4_000_000:
                raise OBSError("reply too large")
            payload = self._take(length)
            kind = first & 15
            if kind == 8:
                raise OBSError("OBS closed the connection (is the password right?)")
            if kind in (0, 1):
                message += payload
                if first & 128:
                    return json.loads(message)

    def _write(self, data: dict) -> None:
        payload = json.dumps(data).encode()
        mask = os.urandom(4)
        size = len(payload)
        header = bytes([0x81]) + (bytes([128 | size]) if size < 126 else bytes([128 | 126]) + struct.pack(">H", size))
        self.sock.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def ask(self, kind: str, **data) -> dict:
        try:
            self._write({"op": 6, "d": {"requestType": kind, "requestId": kind, "requestData": data}})
            while True:
                reply = self._read()
                if reply.get("op") == 7 and reply["d"].get("requestId") == kind:
                    status = reply["d"]["requestStatus"]
                    if not status.get("result"):
                        raise OBSRefused(status.get("comment") or f"code {status.get('code')}")
                    return reply["d"].get("responseData") or {}
        except (OSError, ValueError, KeyError, struct.error) as err:
            raise OBSError(str(err)) from err


class OBSRefused(Exception):
    """OBS answered, but couldn't do it (for example the replay buffer is off)."""


def obs(job) -> str:
    try:
        with OBS() as link:
            return job(link)
    except OBSRefused as why:
        return f"OBS said no, {{you}}: {why}."
    except OBSError as err:
        pc_control._log(f"OBS: {err}")
        return HOW


def _closest(wanted: str, names: list[str]) -> str | None:
    lower = {n.lower(): n for n in names}
    if wanted in lower:
        return lower[wanted]
    inside = [n for key, n in lower.items() if wanted in key or key in wanted]
    if inside:
        return inside[0]
    close = difflib.get_close_matches(wanted, list(lower), n=1, cutoff=0.7)
    return lower[close[0]] if close else None


def _keys(*codes: int) -> None:
    if pc_control.DRY_RUN or not WINDOWS:
        pc_control._log(f"(would press) {codes}")
        return
    for code in codes:
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)


def record(start: bool) -> str:
    try:
        with OBS() as link:
            link.ask("StartRecord" if start else "StopRecord")
        return "Recording, {you}." if start else "Recording saved, {you}."
    except OBSRefused as why:
        return f"OBS said no, {{you}}: {why}."
    except OBSError:
        if WINDOWS:
            _keys(0x5B, 0x12, 0x52)  # the Windows game bar: Win + Alt + R
            return "I used the Windows game recorder, {you}. Say stop recording when you're done."
        if MAC:
            if not pc_control.DRY_RUN:
                subprocess.Popen(["open", "-a", "Screenshot"])
            return "Here's the Mac recording toolbar, {you}. Pick what to record."
        return HOW


def clip() -> str:
    try:
        with OBS() as link:
            link.ask("SaveReplayBuffer")
        return "Clipped it, {you}."
    except OBSRefused:
        return "Start the replay buffer in OBS first, {you}, then I can clip."
    except OBSError:
        if WINDOWS:
            _keys(0x5B, 0x12, 0x47)  # Win + Alt + G saves the last moments of a game
            return "Asked Windows to clip that, {you}. It needs background recording turned on in the Xbox settings."
        return HOW


def _uptime(link: OBS) -> str:
    status = link.ask("GetStreamStatus")
    if not status.get("outputActive"):
        return "You're not live right now, {you}."
    return f"You've been live for {skills.spoken_time(status.get('outputDuration', 0) // 60000 * 60 or 1)}, {{you}}."


# ---------------------------------------------------------------- windows, videos, music

def _snap_windows(name: str, left: bool) -> bool:
    user = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(window, _):
        title = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(ctypes.c_void_p(window), title, 256)
        if user.IsWindowVisible(ctypes.c_void_p(window)) and name in title.value.lower() and "j.a.r.v.i.s" not in title.value.lower():
            found.append(window)
        return True
    user.EnumWindows(look, 0)
    if not found:
        return False
    area = (ctypes.c_long * 4)()
    user.SystemParametersInfoW(48, 0, area, 0)  # the screen minus the taskbar
    half = (area[2] - area[0]) // 2
    window = ctypes.c_void_p(found[0])
    user.ShowWindow(window, 9)
    user.SetWindowPos(window, None, area[0] + (0 if left else half), area[1], half, area[3] - area[1], 0x0040)
    return True


def _snap_mac(name: str, left: bool) -> bool:
    side = "0" if left else "half"
    return mac._script([
        "on run argv", 'tell application "Finder" to set screenSize to bounds of window of desktop',
        "set half to (item 3 of screenSize) / 2", 'tell application "System Events"',
        "repeat with p in (every process whose background only is false)", "repeat with w in windows of p",
        "if (name of w contains (item 1 of argv)) or (name of p contains (item 1 of argv)) then",
        f"set position of w to {{{side}, 25}}", "set size of w to {half, (item 4 of screenSize) - 25}",
        "set frontmost of p to true", 'return "yes"', "end if", "end repeat", "end repeat", "end tell", 'return "no"', "end run"],
        name) == "yes"


def side_by_side(first: str, second: str) -> str:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would place side by side) {first} | {second}")
        return f"{first.title()} on the left, {second} on the right, {{you}}."

    def arrange() -> None:
        snap = _snap_mac if MAC else _snap_windows
        for number, name in enumerate((first, second)):
            if snap(name, number == 0):
                continue
            if not pc_control.open_things(name):  # not open yet: open it, then wait for its window
                browsing.handle(f"open {name}", next(iter(browsing.installed()), None))
            for _ in range(20):
                time.sleep(0.6)
                if snap(name, number == 0):
                    break
    threading.Thread(target=arrange, daemon=True).start()
    return f"Setting {first} and {second} side by side, {{you}}."


VIDEO = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")


def latest_video(about: str) -> str:
    home = Path.home()
    folders = [home / "Videos", home / "Movies", home / "OneDrive" / "Videos", home / "Desktop"]
    found: list[Path] = []
    for root in folders:
        for folder, inner, files in os.walk(root):
            if len(Path(folder).relative_to(root).parts) >= 3:
                inner.clear()
            found += [Path(folder) / f for f in files if f.lower().endswith(VIDEO)]
    wanted = [p for p in found if about and about in str(p).lower()]
    if not (wanted or found):
        return "I couldn't find any videos in your video folders, {you}."
    newest = max(wanted or found, key=lambda p: p.stat().st_mtime if p.exists() else 0)
    if pc_control.DRY_RUN:
        pc_control._log(f"(would play) {newest}")
    elif MAC:
        subprocess.Popen(["open", str(newest)])
    elif WINDOWS:
        os.startfile(newest)  # noqa: S606 - only video files get this far
    extra = "" if not about or wanted else f" Nothing is named {about}, so this is your newest."
    return f"Playing {newest.name}, {{you}}.{extra}"


def open_draft(to: str, subject: str, body: str) -> None:
    link = "mailto:" + urllib.parse.quote(to, safe="@.") + "?" + urllib.parse.urlencode(
        {"subject": subject[:150], "body": body[:1500]}, quote_via=urllib.parse.quote)
    if pc_control.DRY_RUN:
        pc_control._log(f"(would draft) {link[:120]}")
    elif WINDOWS:
        os.startfile(link)  # noqa: S606 - a mailto link only opens a new, unsent email
    else:
        subprocess.Popen(["open", link])


# ---------------------------------------------------------------- spoken commands

_going_live = 0.0


def follow_up(text: str) -> dict | None:
    """The yes or no after 'go live now?'"""
    global _going_live
    if not _going_live:
        return None
    asked, _going_live = _going_live, 0.0
    said = skills.clean(text)
    if time.time() - asked < 30 and re.fullmatch(r"(?:yes|yeah|yep|yup|sure|do it|go|go live|confirm|go ahead)(?: (?:go|please|do it|go live))?", said):
        def start(link: OBS) -> str:
            link.ask("StartStream")
            return "You're live, {you}. Have fun."
        return {"reply": obs(start)}
    if re.fullmatch(r"no|nope|cancel|not yet|don'?t|never ?mind|stop|wait", said):
        return {"reply": "Staying offline, {you}."}
    return None


def handle(text: str) -> dict | str | None:
    global _going_live
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    if match(r"(?:go live|start (?:the |my )?stream(?:ing)?|start broadcasting)"):
        _going_live = time.time()
        return {"reply": "Just checking, {you}: go live now?", "effect": "ask"}
    if match(r"(?:stop|end|finish) (?:the |my )?(?:stream(?:ing)?|broadcast(?:ing)?)|go offline"):
        def stop(link: OBS) -> str:
            link.ask("StopStream")
            return "Stream ended. Nice one, {you}."
        return obs(stop)
    if match(r"how long (?:have i|have we|ive) been (?:live|streaming)|(?:what(?:'s| is) )?(?:my )?stream (?:time|uptime)"):
        return obs(_uptime)
    if match(r"(?:start|begin) (?:the |a )?(?:screen )?record(?:ing)?(?: (?:my|the) screen)?|record (?:my |the )?screen"):
        return record(True)
    if match(r"(?:stop|end|finish) (?:the )?(?:screen )?record(?:ing)?"):
        return record(False)
    if match(r"clip (?:that|this|it)|(?:save|make) (?:a )?(?:clip|replay)(?: of that)?"):
        return clip()
    found = match(r"(un)?mute (?:my |the )?(?:mic|microphone)(?: (?:on|in) (?:the )?(?:stream|obs))?")
    if found:
        mute = not found.group(1)

        def set_mic(link: OBS) -> str:
            inputs = link.ask("GetInputList").get("inputs", [])
            mics = [i["inputName"] for i in inputs if re.search(r"input_capture|coreaudio_input", str(i.get("inputKind")))]
            if not mics:
                return "OBS has no microphone set up, {you}."
            for name in mics:
                link.ask("SetInputMute", inputName=name, inputMuted=mute)
            return f"Your stream mic is {'muted' if mute else 'live'}, {{you}}."
        return obs(set_mic)
    found = match(r"(?:switch|change|go|cut)(?: (?:the )?scene)? to (?:the |my )?(.+?) scene|switch (?:the )?scene to (.+)|switch to (just chatting|starting soon|be right back|gameplay|ending)")
    if found:
        wanted = next(g for g in found.groups() if g)

        def switch(link: OBS) -> str:
            names = [s["sceneName"] for s in link.ask("GetSceneList").get("scenes", [])]
            name = _closest(wanted, names)
            if not name:
                return f"No scene called {wanted}, {{you}}. You have {', '.join(names[:8])}."
            link.ask("SetCurrentProgramScene", sceneName=name)
            return f"Switched to {name}, {{you}}."
        return obs(switch)
    found = match(r"(?:turn )?studio mode (on|off)|turn (on|off) studio mode")
    if found:
        on = (found.group(1) or found.group(2)) == "on"

        def studio(link: OBS) -> str:
            link.ask("SetStudioModeEnabled", studioModeEnabled=on)
            return f"Studio mode {'on' if on else 'off'}, {{you}}."
        return obs(studio)

    found = (match(r"(?:open|put|show|place)(?: up)? (.+?) and (.+?) side by side")
             or match(r"(?:split (?:the )?screen (?:with|between)|side by side(?: with)?) (.+?) and (.+)"))
    if found:
        return side_by_side(*(re.sub(r"^(?:my|the) ", "", g) for g in found.groups()))
    if match(r"(?:play|put on|start)(?: me)?(?: some| a)? lo ?fi(?: (?:music|beats|radio|girl|hip hop))*"):
        browsing.launch(skills.load().get("browser"), "https://www.youtube.com/@LofiGirl/live")
        return "Lofi's playing, {you}."
    found = match(r"(?:pull up|play|show(?: me)?|open) (?:my )?(?:last|latest|newest|most recent)(?: (.+?))? "
                  r"(?:highlights?|clips?|recordings?|videos?)(?: (?:in )?full ?screen)?")
    if found:
        return latest_video((found.group(1) or "").strip())
    found = (match(r"(?:draft|write|compose|start)(?: me)? (?:a |an )?e ?mail to (.+?)(?: (?:about|saying|asking|to say|inviting them to|that) (.+))?")
             or match(r"e ?mail ([a-z]+) (?:about |saying |asking |to say |and |to )(.+)")
             or match(r"e ?mail ([a-z]+) (invite .+)"))
    if found:
        return {"reply": "", "draft": {"to": found.group(1), "about": found.group(2) or "saying hello"}}
    found = match(r"(?:design|make|create|build)(?: me)? (?:a |an )?(.*?)(?: ?stream(?:ing)?)? overlay(?: (?:for|with|about) (.+))?")
    if found:
        idea = " ".join(g for g in found.groups() if g) or "neon blue"
        return {"reply": "", "overlay": idea}
    return None
