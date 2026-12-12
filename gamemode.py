"""Game mode: while you're playing, JARVIS keeps out of the way.

He notices a game by himself: anything filling the screen, or a program from a games folder (Steam, Epic, Riot,
Battle.net, Xbox...). Then claps don't wake him (gunshots sound just like claps), he doesn't keep listening after he
answers, the little guy only comes out while he's talking, and job reports wait until you're done. His name still
works: "Jarvis, what time is it?"

"game mode on" keeps him quiet like that even when he can't tell you're playing (for three hours),
"game mode off" stops him noticing games at all, and "game mode auto" goes back to noticing by himself.
"""
from __future__ import annotations

import ctypes
import os
import re
import threading
import time

import pc_control
import skills

FORCED_FOR = 3 * 3600
# the folders games install into, and a few well-known games that live elsewhere
FOLDERS = re.compile(r"\\(?:steamapps\\common|epic games|riot games|ea games|ubisoft\\ubisoft game launcher\\games|xboxgames|"
                     r"gog galaxy\\games|battle\.net|blizzard|call of duty|activision|rockstar games|minecraft launcher)\\", re.I)
GAMES = {"cod.exe", "robloxplayerbeta.exe", "minecraft.windows.exe", "javaw.exe", "fortniteclient-win64-shipping.exe",
         "valorant-win64-shipping.exe", "rocketleague.exe", "gta5.exe", "cs2.exe", "overwatch.exe", "r5apex.exe",
         "marvel-win64-shipping.exe", "palworld-win64-shipping.exe", "rustclient.exe", "readyornot-win64-shipping.exe"}
# windows in front that are never a game, even when they fill the screen (a browser playing a full-screen video
# does count: claps in a video, and listening to it, are just as unwanted)
NEVER = {"explorer.exe", "code.exe", "claude.exe", "githubdesktop.exe", "windowsterminal.exe", "powershell.exe", "notepad.exe",
         "applicationframehost.exe", "searchhost.exe", "lockapp.exe", "logonui.exe", "shellexperiencehost.exe",
         "startmenuexperiencehost.exe", "textinputhost.exe", "pythonw.exe", "python.exe",
         # in the games folders but not games: wallpapers, stores and launchers
         "wallpaper32.exe", "wallpaper64.exe", "wallpaperui.exe", "wallpaperservice32.exe", "steam.exe",
         "steamwebhelper.exe", "epicgameslauncher.exe", "epicwebhelper.exe", "riotclientservices.exe", "riotclientux.exe",
         "battle.net.exe", "eadesktop.exe", "upc.exe", "ubisoftconnect.exe", "galaxyclient.exe", "minecraftlauncher.exe",
         "rainmeter.exe", "soundpad.exe", "obs64.exe", "blender.exe"}
full_screen = lambda: False  # noqa: E731 - jarvis.py supplies the "is something filling the screen" check
ours = lambda: False  # noqa: E731 - jarvis.py: is JARVIS's own window the one in front? (it's an Edge window too)
_seen = {"at": 0.0, "on": False, "what": ""}
_lock = threading.Lock()


def front_program() -> str:
    """The full path of the program whose window is in front (Windows), or ""."""
    if os.name != "nt":
        return ""
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    pid = ctypes.c_ulong()
    user.GetWindowThreadProcessId(ctypes.c_void_p(user.GetForegroundWindow()), ctypes.byref(pid))
    kernel.OpenProcess.restype = ctypes.c_void_p
    process = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid.value))
    if not process.value:
        return ""
    path, size = ctypes.create_unicode_buffer(520), ctypes.c_ulong(520)
    kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    kernel.CloseHandle(process)
    return path.value


def looks_like_game(path: str, filling: bool) -> bool:
    name = path.rsplit("\\", 1)[-1].lower()
    if not name or name in NEVER:
        return False
    return filling or name in GAMES or bool(FOLDERS.search(path))


def setting() -> str:
    """auto, on (until a time) or off."""
    data = skills.load()
    chosen = data.get("game_mode") or "auto"
    if chosen == "on" and time.time() > float(data.get("game_mode_until") or 0):
        return "auto"
    return chosen


def playing() -> bool:
    """Is a game in front right now? Checked at most once a second."""
    with _lock:
        if time.time() - _seen["at"] < 1:
            return _seen["on"]
        chosen = setting()
        on, what = False, ""
        if chosen == "on":
            on, what = True, "game mode"
        elif chosen == "auto" and os.name == "nt" and not pc_control.DRY_RUN:
            try:
                path = front_program()
                on = looks_like_game(path, bool(full_screen())) and not ours()
                what = path.rsplit("\\", 1)[-1] if on else ""
            except (OSError, AttributeError, ValueError):
                on = False
        if on != _seen["on"]:
            pc_control._log(f"Game mode {'on' if on else 'off'}{f' ({what})' if what else ''}")
        _seen.update(at=time.time(), on=on, what=what)
        return on


def wait_until_done(most: float = 3 * 3600) -> None:
    """Hold on (in a background job) until you've stopped playing."""
    end = time.time() + most
    while playing() and time.time() < end:
        time.sleep(20)


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    found = re.fullmatch(r"(?:turn |switch |put )?(?:on |off )?(?:the )?(?:game|gaming|gamer) mode(?: to)? (on|off|auto(?:matic)?)|"
                         r"(?:turn|switch) (on|off) (?:the )?(?:game|gaming|gamer) mode|i'?m (?:gaming|playing (?:a )?(?:game|games))(?: now)?", said)
    if not found:
        return None
    choice = found.group(1) or found.group(2) or "on"
    data = skills.load()
    if choice.startswith("auto"):
        data["game_mode"] = "auto"
        words = "I'll notice games by myself again, {you}."
    elif choice == "on":
        data["game_mode"], data["game_mode_until"] = "on", time.time() + FORCED_FOR
        words = "Game mode on, {you}. No claps, no butting in. Say my name if you need me."
    else:
        data["game_mode"] = "off"
        words = "Game mode off, {you}. I won't hold back while you play. Say game mode auto to undo that."
    skills.save(data)
    _seen["at"] = 0.0
    return {"reply": words}
