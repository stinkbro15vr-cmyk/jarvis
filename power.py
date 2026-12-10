"""The computer itself: "restart my computer", "shut down the PC", "put my computer to sleep", "sign me out".

Restarting, shutting down and signing out lose anything that isn't saved, so he asks first and waits for a yes.
After the yes there's a 15 second countdown, and "cancel" (or "stop", "abort", "wait") calls it off.
Sleep needs no question: nothing is lost and a key press wakes it.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time

import pc_control
import skills

COUNTDOWN = 15
ASK_FOR = 40  # seconds he waits for the yes
_asked: dict | None = None
_going: dict | None = None  # a restart or shutdown that's counting down

THE_PC = r"(?:(?:my|the|this|your) )?(?:computer|pc|laptop|desktop|mac|machine|system)"
JOBS = {
    "restart": (rf"(?:restart|reboot|re-?start) {THE_PC}(?: now)?|reboot(?: now)?",
                "Restart the computer? Anything that isn't saved will be lost. Say yes to go ahead.", "Restarting"),
    "shutdown": (rf"(?:shut ?down|turn off|power (?:off|down)|switch off) {THE_PC}(?: now)?|(?:turn|switch|power|shut) {THE_PC} (?:off|down)(?: now)?",
                 "Shut the computer down? Anything that isn't saved will be lost. Say yes to go ahead.", "Shutting down"),
    "signout": (r"(?:sign|log) (?:me )?(?:out|off)(?: of (?:windows|the computer|my computer|my account))?",
                "Sign you out? Anything that isn't saved will be lost. Say yes to go ahead.", "Signing you out"),
}
SLEEP = re.compile(rf"(?:put|send) {THE_PC} to sleep|(?:sleep|hibernate) {THE_PC}|{THE_PC} (?:go )?to sleep|"
                   r"(?:make|let) (?:the |my )?(?:computer|pc|laptop) (?:go to )?sleep")
CANCEL = re.compile(r"(?:cancel|stop|abort|wait|hold on|don'?t|no)(?: (?:it|that|the (?:restart|reboot|shut ?down|sign ?out)|"
                    r"restarting|shutting down))?(?: please)?|never ?mind|nope|no way")
YES = re.compile(r"(?:yes|yeah|yep|yup|sure|do it|go ahead|confirm|ok(?:ay)?|affirmative|please do)(?: (?:do it|go ahead|please|now|sir))*")


def _run(job: str) -> None:
    """The real thing, unless this is only a test."""
    if pc_control.DRY_RUN:
        pc_control._log(f"(would {job} the computer)")
        return
    if os.name == "nt":
        command = {"restart": ["shutdown", "/r", "/t", str(COUNTDOWN)], "shutdown": ["shutdown", "/s", "/t", str(COUNTDOWN)],
                   "signout": ["shutdown", "/l"], "cancel": ["shutdown", "/a"]}.get(job)
        if command:
            subprocess.run(command, capture_output=True, creationflags=pc_control.NO_WINDOW, timeout=15)
        elif job == "sleep":
            pc_control._powershell("Add-Type -AssemblyName System.Windows.Forms; "
                                   "[void][System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)")
    elif sys.platform == "darwin":
        script = {"restart": 'tell application "System Events" to restart', "shutdown": 'tell application "System Events" to shut down',
                  "signout": 'tell application "System Events" to log out'}.get(job)
        if job == "sleep":
            subprocess.run(["pmset", "sleepnow"], capture_output=True, timeout=15)
        elif script:
            subprocess.Popen(["/bin/sh", "-c", f"sleep {COUNTDOWN} && osascript -e '{script}'"])
            _going["mac"] = True


def follow_up(text: str) -> dict | None:
    global _asked, _going
    said = skills.clean(text)
    if _going and time.time() < _going["at"] + COUNTDOWN and CANCEL.fullmatch(said):
        job = _going["job"]
        if _going.get("mac") and not pc_control.DRY_RUN:
            subprocess.run(["pkill", "-f", f"sleep {COUNTDOWN}"], capture_output=True)
        else:
            _run("cancel")
        _going = None
        return {"reply": f"Called off. No {'restart' if job == 'restart' else 'shutdown' if job == 'shutdown' else 'sign out'}, {{you}}.",
                "effect": "power_off_cancel"}
    if not _asked or time.time() - _asked["at"] > ASK_FOR:
        _asked = None
        return None
    if YES.fullmatch(said):
        job = _asked["job"]
        _asked = None
        _going = {"job": job, "at": time.time()}
        _run(job)
        words = JOBS[job][2]
        if job == "signout":
            return {"reply": f"{words}. See you soon, {{you}}."}
        return {"reply": f"{words} in {COUNTDOWN} seconds, {{you}}. Say cancel to stop it.", "effect": f"power_{job}"}
    if CANCEL.fullmatch(said):
        _asked = None
        return {"reply": "Leaving it on, {you}."}
    _asked = None  # they moved on to something else
    return None


def handle(text: str) -> dict | str | None:
    global _asked
    said = skills.clean(text)
    if SLEEP.fullmatch(said):
        threading.Timer(4, _run, ["sleep"]).start()  # time to say goodnight first
        return {"reply": "Putting the computer to sleep. Goodnight, {you}.", "effect": "sleep"}
    if re.fullmatch(r"cancel (?:the )?(?:restart|reboot|shut ?down|sign ?out)|don'?t (?:restart|shut ?down)(?: (?:the|my) (?:computer|pc))?", said):
        return follow_up("cancel") or "Nothing's counting down, {you}."
    for job, (pattern, question, _) in JOBS.items():
        if re.fullmatch(pattern, said):
            _asked = {"job": job, "at": time.time()}
            return {"reply": question, "effect": "ask"}
    return None
