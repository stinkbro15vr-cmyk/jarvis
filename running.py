"""What's open on this computer: "is Call of Duty open?", "what's open on my computer?".

It only looks (the names of running programs and window titles), on this computer, and only when asked.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys

import pc_control
import skills

# names people say, and what the program calls itself
ALIASES = {
    "callofduty": ["callofduty", "cod", "codhq", "modernwarfare", "blackops"], "cod": ["callofduty", "cod", "codhq", "modernwarfare", "blackops"],
    "warzone": ["callofduty", "cod", "codhq", "modernwarfare"], "blackops": ["blackops"], "fortnite": ["fortnite", "fortniteclient"],
    "minecraft": ["minecraft", "minecraftwindows", "javaw"], "roblox": ["roblox", "robloxplayerbeta"], "chrome": ["chrome", "googlechrome"],
    "googlechrome": ["chrome", "googlechrome"], "edge": ["msedge", "microsoftedge"], "microsoftedge": ["msedge", "microsoftedge"],
    "firefox": ["firefox"], "safari": ["safari"], "discord": ["discord"], "spotify": ["spotify"], "steam": ["steam"],
    "epicgames": ["epicgameslauncher"], "unity": ["unity", "unityhub"], "obs": ["obs64", "obs", "obsstudio"], "word": ["winword", "microsoftword"],
    "excel": ["excel", "microsoftexcel"], "powerpoint": ["powerpnt", "microsoftpowerpoint"], "notepad": ["notepad"],
    "calculator": ["calculator", "calculatorapp"], "fileexplorer": ["explorer", "fileexplorer"], "taskmanager": ["taskmgr", "taskmanager"],
    "battlenet": ["battlenet"], "valorant": ["valorant"], "gta": ["gta5", "gtav", "grandtheftauto"], "rocketleague": ["rocketleague"],
    "steamvr": ["steamvr", "vrserver", "vrmonitor"], "metaquestlink": ["oculusclient"], "messages": ["messages"], "facetime": ["facetime"],
}
BROWSERS = {"chrome", "msedge", "firefox", "safari", "brave", "opera", "googlechrome", "microsoftedge"}
FRIENDLY = {"msedge": "Edge", "chrome": "Chrome", "firefox": "Firefox", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint",
            "explorer": "File Explorer", "code": "VS Code", "cod": "Call of Duty", "obs64": "OBS", "javaw": "Java", "robloxplayerbeta": "Roblox",
            "fortniteclientwin64shipping": "Fortnite", "applicationframehost": "", "textinputhost": "", "searchhost": "", "shellexperiencehost": "",
            "startmenuexperiencehost": "", "systemsettings": "Settings", "windowsterminal": "Terminal",
            "steamwebhelper": "Steam", "snippingtool": "Snipping Tool"}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().removesuffix(".exe"))


def _windows_now() -> list[tuple[str, str, bool]]:
    """(program, window title, in front) for every window you can see. Windows only."""
    from ctypes import wintypes  # noqa: PLC0415
    user, kernel, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetForegroundWindow.restype = wintypes.HWND
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    front = user.GetForegroundWindow()
    found: list[tuple[str, str, bool]] = []

    def look(handle, _):
        title = ctypes.create_unicode_buffer(300)
        user.GetWindowTextW(handle, title, 300)
        if not title.value or title.value == "Program Manager" or not user.IsWindowVisible(handle):
            return True
        hidden = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(hidden), ctypes.sizeof(hidden))  # "cloaked": not really on screen
        if hidden.value:
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        program = ""
        process = kernel.OpenProcess(0x1000, False, pid.value)
        if process:
            path, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
            if kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                program = path.value.rsplit("\\", 1)[-1]
            kernel.CloseHandle(process)
        found.append((program, title.value, handle == front))
        return True

    user.EnumWindows(callback(look), 0)
    return found


def snapshot() -> tuple[list[tuple[str, str, bool]], set[str]]:
    """The windows you can see, and every program running (normalised names)."""
    windows: list[tuple[str, str, bool]] = []
    programs: set[str] = set()
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, timeout=10).stdout
            for path in out.splitlines():
                app = re.search(r"/([^/]+)\.app/Contents/MacOS/[^/]+$", path)
                programs.add(_norm(app.group(1) if app else path.rsplit("/", 1)[-1]))
                # your own apps count as "open"; the system's helpers don't
                if app and path.startswith(("/Applications/", "/System/Applications/", "/Users/")) and path.count(".app/") == 1:
                    windows.append((app.group(1), app.group(1), False))
        elif os.name == "nt":
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=15,
                                 creationflags=pc_control.NO_WINDOW, stdin=subprocess.DEVNULL).stdout
            programs = {_norm(m.group(1)) for m in re.finditer(r'^"([^"]+)"', out, re.M)}
            windows = _windows_now()
    except (OSError, subprocess.SubprocessError, ValueError) as err:
        pc_control._log(f"Couldn't look at what's running: {type(err).__name__}")
    return windows, programs


def look_for(name: str, windows: list, programs: set) -> tuple[str, str]:
    """("front" | "open" | "background" | "tab" | "no", the browser holding a tab about it)."""
    wanted = ALIASES.get(_norm(name), [_norm(name)])

    def program_is(program: str) -> bool:
        return any(program == a or (len(a) >= 5 and program.startswith(a)) for a in wanted)

    tab = ""
    state = ""
    for program, title, front in windows:
        short, words = _norm(program), _norm(title)
        in_title = any(len(a) >= 5 and a in words for a in wanted)
        if program_is(short) or (in_title and short not in BROWSERS):
            if short == "javaw" and "minecraft" not in words:
                continue
            state = "front" if front or state == "front" else "open"
        elif in_title:
            tab = FRIENDLY.get(short, program.removesuffix(".exe"))
    if state:
        return state, ""
    if any(program_is(p) and p != "javaw" for p in programs):
        return "background", ""
    return ("tab", tab) if tab else ("no", "")


def open_apps(windows: list) -> list[str]:
    names = []
    for program, title, front in sorted(windows, key=lambda w: not w[2]):
        short = _norm(program)
        name = FRIENDLY.get(short, program.removesuffix(".exe").removesuffix(".EXE"))
        if short == "applicationframehost":  # Windows' own apps: the window says which
            name = title.split(" - ")[-1]
        if "j.a.r.v.i.s" in title.lower() or not name or name.lower() in ("python", "pythonw", "finder", "pwahelper"):
            continue
        name = name[:1].upper() + name[1:]
        if name not in names:
            names.append(name)
    return names


def _known(name: str) -> bool:
    return _norm(name) in ALIASES or _norm(name) in pc_control.installed_apps()


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    here = r"(?: (?:on|in) (?:my |the |this )?(?:computer|pc|laptop|mac|macbook|desktop))"
    if re.fullmatch(rf"(?:what(?:'s| is| do i have)|which (?:apps|programs|games)(?: are| do i have)?|what (?:apps|programs|games)(?: are| do i have)?)"
                    rf" (?:open|running)(?: right now| now)?{here}?(?: right now| now)?|(?:list|show)(?: me)?(?: my| the)? (?:open|running) (?:apps|programs)|"
                    rf"what(?:'s| is) running{here}?", said):
        windows, _programs = snapshot()
        names = open_apps(windows)
        if not names:
            return "I can't see any apps open, {you}."
        top = names[:8]
        listed = top[0] if len(top) == 1 else f"{', '.join(top[:-1])} and {top[-1]}"
        more = f", plus {len(names) - 8} more" if len(names) > 8 else ""
        return f"You've got {listed} open{more}, {{you}}."
    found = (re.fullmatch(rf"(?:can you )?(?:is|check (?:if|whether)|see (?:if|whether)|tell me (?:if|whether))(?: if)? (?:the )?(?P<app>.+?)(?: game| app)?(?: is)? (?:open|running|on)(?: right now| now)?(?P<here>{here})?(?: right now| now)?", said)
             or re.fullmatch(rf"(?:do i have|have i got|did i leave) (?P<app>.+?) (?:open|running|on)(?: right now| now)?(?P<here>{here})?", said))
    if found:
        name = found.group("app").strip()
        asked_here = bool(found.group("here")) or " running" in said
        if not asked_here and not _known(name):
            return None  # "is the library open" is about opening hours, not this computer
        windows, programs = snapshot()
        state, browser = look_for(name, windows, programs)
        shown = pc_control.installed_apps().get(_norm(name), (re.sub(r"\b(Of|The|And)\b", lambda m: m.group(1).lower(), name.title()),))[0]
        if state == "front":
            return f"Yes, {{you}}. {shown} is open, and it's in front right now."
        if state == "open":
            return f"Yes, {{you}}. {shown} is open."
        if state == "background":
            return f"{shown} is running in the background, {{you}}, but it has no window open."
        if state == "tab":
            return f"{shown} itself isn't open, {{you}}, but there's something about it in {browser}."
        return f"No, {{you}}. {shown} isn't open. Say open {shown} if you want it."
    return None
