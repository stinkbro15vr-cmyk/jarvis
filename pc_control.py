"""Things JARVIS can do on this computer.

Only what is in this file: open apps, folders and websites, close apps politely, search,
change the volume, control music and take screenshots. No deleting, no typing, no commands.
"""
from __future__ import annotations

import ctypes
import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

import mac

DRY_RUN = os.environ.get("JARVIS_NO_BROWSER") == "1"  # for testing: say what would happen, do nothing
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHOTS = Path(__file__).resolve().parent / "screenshots"

SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "google calendar": "https://calendar.google.com",
    "calendar": "https://calendar.google.com",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "roblox": "https://www.roblox.com",
    "tiktok": "https://www.tiktok.com",
    "github": "https://github.com",
    "lunari": "https://lunari-ai.pages.dev",
    "lunari ai": "https://lunari-ai.pages.dev",
    "fish audio": "https://fish.audio",
    "open router": "https://openrouter.ai",
    "openrouter": "https://openrouter.ai",
}

# What people say -> the name in the Start menu
ALIASES = {
    "chrome": "google chrome",
    "edge": "microsoft edge",
    "minecraft": "minecraft launcher",
    "counter strike": "counter strike 2",
    "cs2": "counter strike 2",
    "cod": "call of duty",
    "obs": "obs studio",
    "microsoft store": "microsoft store",
    "files": "file explorer",
    "my files": "file explorer",
}

# Admin and system tools stay out of reach
BLOCKED_APPS = re.compile(
    r"^run$|\b(uninstall|powershell|command prompt|terminal|git bash|git cmd|git gui|registry|services|security|"
    r"firewall|task scheduler|computer management|component services|disk|defragment|recovery|"
    r"system configuration|windows tools|iscsi|odbc|print management|quick assist|remote desktop)\b"
)

# Never closed, whatever is said
KEEP_OPEN = "explorer,claude,cmd,conhost,windowsterminal,powershell,pwsh,python,applicationframehost,systemsettings"

ABOUT = ("Plenty, {you}. I open and close your apps and games, control your sound and music, search, find files, "
         "set timers, alarms and reminders, keep your list, notes and countdowns, give you weather, news and a "
         "daily briefing, check your computer, look at your screen, and answer questions.")


def _log(message: str) -> None:
    print(f"  {time.strftime('%H:%M:%S')}  {message}", flush=True)


def _norm(text: str) -> str:
    text = text.lower().replace("&", " and ").replace("'", "").replace("’", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _squash(text: str) -> str:
    return _norm(text).replace(" ", "")


def _powershell(script: str, extra_env: dict[str, str] | None = None) -> str:
    # Anything that came from speech goes in through environment variables, never into the script text.
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + script],
        capture_output=True, timeout=30, creationflags=NO_WINDOW, env={**os.environ, **(extra_env or {})},
        check=True, stdin=subprocess.DEVNULL,
    )
    return done.stdout.decode("utf-8-sig", "replace").strip()


# ---------------------------------------------------------------- finding apps

_apps: dict[str, tuple[str, str]] = {}  # normalised name -> (real name, app id)
_apps_read = 0.0
_apps_lock = threading.Lock()


def installed_apps() -> dict[str, tuple[str, str]]:
    global _apps, _apps_read
    if MAC:
        return {_norm(name): (name, path) for name, path in mac.apps()
                if _norm(name) not in ("terminal", "keychain access", "disk utility", "script editor")}
    if not WINDOWS:
        return {}
    with _apps_lock:
        if _apps and time.time() - _apps_read < 300:
            return _apps
        try:
            data = json.loads(_powershell("Get-StartApps | ConvertTo-Json -Compress") or "[]")
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as err:
            _log(f"Couldn't read the app list: {err!r}")
            return _apps
        found = {}
        for item in data if isinstance(data, list) else [data]:
            name, app_id = str(item.get("Name") or ""), str(item.get("AppID") or "")
            key = _norm(name)
            if key and app_id and not BLOCKED_APPS.search(key):
                found[key] = (name, app_id)
        _apps, _apps_read = found, time.time()
        return _apps


def _exact_app(query: str) -> tuple[str, str] | None:
    apps = installed_apps()
    wanted = ALIASES.get(query, query)
    if wanted in apps:
        return apps[wanted]
    squashed = wanted.replace(" ", "")
    return next((app for key, app in apps.items() if key.replace(" ", "") == squashed), None)


def _loose_app(query: str) -> tuple[str, str] | None:
    apps = installed_apps()
    wanted = ALIASES.get(query, query)
    if len(wanted) < 4:
        return None
    hits = [k for k in apps if k.startswith(wanted + " ")] or [k for k in apps if f" {wanted} " in f" {k} "]
    if hits:
        return apps[min(hits, key=len)]
    squashed = {k.replace(" ", ""): k for k in apps}
    close = difflib.get_close_matches(wanted.replace(" ", ""), list(squashed), n=1, cutoff=0.85)
    return apps[squashed[close[0]]] if close else None


def _clean_target(target: str) -> str:
    target = re.sub(r"^(?:up )?(?:(?:the|my|a) )?", "", target.strip())
    return re.sub(r" (?:app|game|application|website|site)$", "", target).strip()


# ---------------------------------------------------------------- actions

def _open_url(url: str) -> None:
    if DRY_RUN:
        _log(f"(would open) {url}")
    else:
        webbrowser.open(url)


def _resolve(target: str):
    """Work out what a spoken name means. Returns (label, function that opens it) or None."""
    target = _clean_target(target)
    name = _norm(target)
    if not name:
        return None

    folder = name.removesuffix(" folder")
    if folder in ("downloads", "documents", "pictures", "videos", "music", "desktop"):
        path = Path.home() / folder.title()
        if not path.is_dir():
            path = Path.home() / "OneDrive" / folder.title()
        if path.is_dir():
            def open_folder(p=path):
                if DRY_RUN:
                    _log(f"(would open) {p}")
                elif MAC:
                    mac.launch(str(p))
                else:
                    os.startfile(p)  # noqa: S606
            return f"your {folder} folder", open_folder

    def app_result(app):
        label, app_id = app

        def launch():
            if DRY_RUN:
                _log(f"(would launch) {label}")
            else:
                mac.launch(app_id) if MAC else subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        return label, launch

    app = _exact_app(name)
    if app:
        return app_result(app)
    if name in SITES:
        return name.title(), lambda: _open_url(SITES[name])
    web = target.lower().replace(" dot ", ".")
    if re.fullmatch(r"(?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|dev|app|io|ai|gg|tv|co|edu|gov|uk|ca)(?:/\S*)?", web):
        url = web if web.startswith("http") else f"https://{web}"
        return web, lambda: _open_url(url)
    app = _loose_app(name)
    return app_result(app) if app else None


def open_things(target: str) -> str | None:
    """Open one thing, or several joined with 'and'. None if any of them is unknown."""
    whole = _resolve(target)
    found = [whole] if whole else [_resolve(part) for part in re.split(r"\s+and\s+(?:open\s+)?", target)]
    if not all(found):
        return None
    for _, launch in found:
        launch()
    return " and ".join(label for label, _ in found)


def close_app(target: str) -> str | None:
    """Ask an app to close, the same as clicking its X. None if the name isn't an app."""
    name = _norm(_clean_target(target))
    app = _exact_app(name) or _loose_app(name)
    if not app or not (WINDOWS or MAC):
        return None
    label = app[0]
    if _squash(label) in KEEP_OPEN.split(","):
        return f"I'll leave {label} open, {{you}}."
    if DRY_RUN:
        _log(f"(would close) {label}")
        return f"Closing {label}, {{you}}."
    if MAC:
        if label.lower() in ("finder", "claude"):
            return f"I'll leave {label} open, {{you}}."
        mac.quit_app(label)
        return f"Closing {label}, {{you}}."
    script = (
        "$names = $env:JARVIS_NAMES -split ','; $keep = $env:JARVIS_KEEP -split ','; $n = 0; "
        "Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $keep -notcontains $_.ProcessName.ToLower() } | "
        "ForEach-Object { $p = ($_.ProcessName.ToLower() -replace '[^a-z0-9]',''); "
        "$d = (([string]$_.Description).ToLower() -replace '[^a-z0-9]',''); "
        "$t = [string]$_.MainWindowTitle; "
        "$hit = $t -eq $env:JARVIS_LABEL -or $t.EndsWith(' - ' + $env:JARVIS_LABEL); "
        "foreach ($x in $names) { if ($p -eq $x -or $d -eq $x -or ($x.Length -ge 5 -and $p.StartsWith($x))) "
        "{ $hit = $true } }; "
        "if ($hit -and $_.CloseMainWindow()) { $n++ } }; $n"
    )
    names = ",".join(sorted({_squash(label), name.replace(" ", "")}))
    count = _powershell(script, {"JARVIS_NAMES": names, "JARVIS_KEEP": KEEP_OPEN, "JARVIS_LABEL": label})
    if count.isdigit() and int(count) > 0:
        return f"Closing {label}, {{you}}."
    return f"I couldn't find a {label} window to close, {{you}}."


def search(query: str, where: str = "google") -> str:
    encoded = urllib.parse.quote_plus(query)
    if where == "youtube":
        _open_url(f"https://www.youtube.com/results?search_query={encoded}")
        return f"Searching YouTube for {query}, {{you}}."
    _open_url(f"https://www.google.com/search?q={encoded}")
    return f"Searching Google for {query}, {{you}}."


def _press(key: int, times: int = 1) -> None:
    if DRY_RUN or not WINDOWS:
        _log(f"(would press) key {key:#x} x{times}")
        return
    for _ in range(times):
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)


def _combo(modifier: int, key: int) -> None:
    """Press two keys together, such as Windows+D."""
    if DRY_RUN or not WINDOWS:
        _log(f"(would press) {modifier:#x}+{key:#x}")
        return
    for code, flags in ((modifier, 0), (key, 0), (key, 2), (modifier, 2)):
        ctypes.windll.user32.keybd_event(code, 0, flags, 0)


def volume(direction: str) -> str | None:
    keys = {"up": (0xAF, 5, "Turning it up"), "down": (0xAE, 5, "Turning it down"),
            "mute": (0xAD, 1, "Toggling mute")}
    if direction not in keys:
        return None
    key, times, words = keys[direction]
    if MAC and not DRY_RUN:
        mac.volume(direction)
    else:
        _press(key, times)
    return f"{words}, {{you}}."


def media(action: str) -> str | None:
    keys = {"play": (0xB3, "Done"), "pause": (0xB3, "Done"), "next": (0xB0, "Skipping ahead"),
            "previous": (0xB1, "Going back")}
    if action not in keys:
        return None
    key, words = keys[action]
    if MAC and not DRY_RUN:
        mac.media(action)
    else:
        _press(key)
    return f"{words}, {{you}}."


def screenshot() -> str:
    path = SHOTS / f"screenshot-{time.strftime('%Y%m%d-%H%M%S')}.png"
    if DRY_RUN or not (WINDOWS or MAC):
        _log(f"(would save) {path}")
        return "Screenshot taken, {you}."
    SHOTS.mkdir(exist_ok=True)
    capture(path)
    return "Screenshot saved in the JARVIS screenshots folder, {you}."


def capture(path: Path, max_width: int = 0) -> None:
    """Save the screen to a file. A max_width shrinks it and saves a JPEG."""
    if MAC:
        mac.capture(path, max_width)
        return
    _powershell(
        "Add-Type -AssemblyName System.Windows.Forms, System.Drawing; "
        "Add-Type 'using System.Runtime.InteropServices; public class Dpi "
        "{ [DllImport(\"user32.dll\")] public static extern bool SetProcessDPIAware(); }'; "
        "[Dpi]::SetProcessDPIAware() | Out-Null; "
        "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
        "$i = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
        "$g = [System.Drawing.Graphics]::FromImage($i); "
        "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
        "$w = [int]$env:JARVIS_WIDTH; "
        "if ($w -gt 0) { if ($b.Width -gt $w) { $i = New-Object System.Drawing.Bitmap $i, $w, "
        "([int]($b.Height * $w / $b.Width)) }; $i.Save($env:JARVIS_SHOT, [System.Drawing.Imaging.ImageFormat]::Jpeg) } "
        "else { $i.Save($env:JARVIS_SHOT, [System.Drawing.Imaging.ImageFormat]::Png) }",
        {"JARVIS_SHOT": str(path), "JARVIS_WIDTH": str(max_width)},
    )


# ---------------------------------------------------------------- spoken commands (instant, no AI needed)

def handle(text: str) -> str | None:
    """Carry out a clear command. Returns what to say, or None to let the AI brain answer."""
    said = " ".join(text.lower().replace(",", " ").split()).strip(" .!?")
    said = re.sub(r"^(?:(?:hey|hi|ok|okay|yo) )?(?:jarvis )?(?:(?:can|could|would|will) you )?(?:please )?", "", said)
    said = re.sub(r"(?: (?:please|for me|jarvis|now))+$", "", said).strip()

    more = advanced(said, text)
    if more:
        return more
    if re.fullmatch(r"what (?:can|all can) you do|what are you able to do|help", said):
        return ABOUT
    if re.fullmatch(r"what(?:'s| is)? ?(?:the )?time(?: is it)?", said):
        return f"It's {time.strftime('%I:%M %p').lstrip('0')}, {{you}}."

    found = (re.fullmatch(r"(?:search|look up) (?:on )?youtube (?:for )?(.+)", said)
             or re.fullmatch(r"(?:search for|search|look up|find|play|show me) (.+) on youtube", said)
             or re.fullmatch(r"youtube search (?:for )?(.+)", said))
    if found:
        return search(found.group(1), "youtube")
    found = re.fullmatch(r"(?:google|search google for|search the web for|search up|search for|look up) (.+)", said)
    if found:
        return search(found.group(1).removesuffix(" on google"))

    found = (re.fullmatch(r"(?:turn )?(?:the )?volume (up|down)", said)
             or re.fullmatch(r"turn (up|down) (?:the )?(?:volume|sound|music)", said)
             or re.fullmatch(r"turn (?:it|the (?:sound|music)) (up|down)", said))
    if found:
        return volume(found.group(1))
    if said in ("louder", "quieter"):
        return volume("up" if said == "louder" else "down")
    if re.fullmatch(r"(?:un)?mute(?: (?:the )?(?:volume|sound|computer|pc))?", said):
        return volume("mute")

    if re.fullmatch(r"(?:pause|play|resume|stop)(?: (?:the )?(?:music|video|song))?", said):
        done = media("play")
        if done and done.startswith("Done"):
            return "Paused, {you}." if said.startswith(("pause", "stop")) else "Playing, {you}."
        return done
    if re.fullmatch(r"skip(?: (?:this )?(?:song|track|video))?|next (?:song|track|video)", said):
        return media("next")
    if re.fullmatch(r"(?:previous|last) (?:song|track|video)|go back a (?:song|track)", said):
        return media("previous")

    if re.fullmatch(r"(?:take |grab )?(?:a )?(?:screenshot|screen shot)", said):
        return screenshot()

    found = re.fullmatch(r"(?:open|launch|start|run|play|pull up) (.+)", said)
    if found:
        label = open_things(found.group(1))
        return f"Opening {label}, {{you}}." if label else None
    found = re.fullmatch(r"(?:close|quit|exit) (.+)", said)
    if found:
        return close_app(found.group(1))
    return None


# ---------------------------------------------------------------- keyboard and window control

CTRL, SHIFT, ALT, WIN = 0x11, 0x10, 0x12, 0x5B
SHORTCUTS = {  # what you say: (keys, what he answers)
    r"(?:open )?(?:a )?new tab": ((CTRL, 0x54), "New tab"),
    r"close (?:this |the )?tab": ((CTRL, 0x57), "Tab closed"),
    r"(?:reopen|restore)(?: the| that| closed)? tab": ((CTRL, SHIFT, 0x54), "Bringing it back"),
    r"next tab": ((CTRL, 0x09), "Next tab"),
    r"go back(?: a page)?": ((ALT, 0x25), "Going back"),
    r"go forward": ((ALT, 0x27), "Going forward"),
    r"(?:refresh|reload)(?: the| this)?(?: page)?": ((0x74,), "Refreshing"),
    r"(?:scroll|page) down": ((0x22,), "Scrolling down"),
    r"(?:scroll|page) up": ((0x21,), "Scrolling up"),
    r"zoom in": ((CTRL, 0xBB), "Zooming in"),
    r"zoom out": ((CTRL, 0xBD), "Zooming out"),
    r"copy(?: that| this| it)?": ((CTRL, 0x43), "Copied"),
    r"paste(?: that| this| it)?": ((CTRL, 0x56), "Pasted"),
    r"undo(?: that| it)?": ((CTRL, 0x5A), "Undone"),
    r"select (?:all|everything)": ((CTRL, 0x41), "Selected"),
    r"save (?:this|the file|my work|it)": ((CTRL, 0x53), "Saving"),
    r"maximi[sz]e(?: (?:the |this )?window)?": ((WIN, 0x26), "Maximized"),
    r"minimi[sz]e (?:the |this )?window": ((WIN, 0x28), "Minimized"),
    r"(?:snap|move)(?: (?:the |this )?window)? (?:to the )?left": ((WIN, 0x25), "Moved left"),
    r"(?:snap|move)(?: (?:the |this )?window)? (?:to the )?right": ((WIN, 0x27), "Moved right"),
    r"move (?:the |this )?window to (?:the )?(?:other|next) (?:monitor|screen)": ((WIN, SHIFT, 0x25), "Moved across"),
    r"press enter": ((0x0D,), "Done"),
    r"(?:press )?escape": ((0x1B,), "Done"),
}
# typing into these could run commands, so he never does
NO_KEYS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "openconsole.exe", "claude.exe",
           "regedit.exe", "mmc.exe", "wsl.exe", "bash.exe", "mintty.exe"}


def _front() -> tuple[str, str]:
    """(program name, window title) of whatever window is in front."""
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    window = ctypes.c_void_p(user.GetForegroundWindow())
    title = ctypes.create_unicode_buffer(256)
    user.GetWindowTextW(window, title, 256)
    pid = ctypes.c_ulong()
    user.GetWindowThreadProcessId(window, ctypes.byref(pid))
    kernel.OpenProcess.restype = ctypes.c_void_p
    process = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid.value))
    path, size = ctypes.create_unicode_buffer(520), ctypes.c_ulong(520)
    kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    kernel.CloseHandle(process)
    return path.value.rsplit("\\", 1)[-1].lower(), title.value


def _ready_for_keys() -> bool:
    """Step out of the way, then make sure the window in front is safe to type into."""
    import screens
    if screens.is_jarvis(_front()[1]):
        screens.minimize()
        time.sleep(0.6)
    program = _front()[0]
    return bool(program) and program not in NO_KEYS  # unknown (admin) windows are refused too


def _type(words: str) -> None:
    class Key(ctypes.Structure):
        _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t)]

    class Union(ctypes.Union):
        _fields_ = [("key", Key), ("pad", ctypes.c_ubyte * 32)]

    class Input(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("union", Union)]

    for letter in words:
        if ord(letter) < 32:
            continue  # never Enter or Tab
        for flags in (4, 4 | 2):
            event = Input(1, Union(key=Key(0, ord(letter), flags, 0, 0)))
            ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input))
        time.sleep(0.008)


def advanced(said: str, original: str) -> str | None:
    """Keyboard, window and exact-volume commands. The AI brain has no way to reach these."""
    level = re.fullmatch(r"(?:set |turn )?(?:the )?volume (?:to |at )?(\d{1,3})(?: percent|%)?", said)
    typed = re.fullmatch(r"(?is)(?:(?:hey )?jarvis,? )?(?:please )?(?:type|dictate|write down) (.{1,400}?)", original.strip())
    keys = next((v for pattern, v in SHORTCUTS.items() if re.fullmatch(pattern, said)), None)
    if not (level or typed or keys):
        return None
    if MAC:
        if level:
            amount = max(0, min(100, int(level.group(1))))
            if not DRY_RUN:
                mac.set_volume(amount)
            return f"Volume at {amount} percent, {{you}}."
        if DRY_RUN:
            return "Done, {you}."
        outcome = mac.keys(typed.group(1) if typed else None, None if typed else keys[1])
        if outcome:
            return outcome
        return "Typed, {you}." if typed else f"{keys[1]}, {{you}}."
    if not WINDOWS:
        return "Keyboard control doesn't work on this computer, {you}."
    if level:
        target = max(0, min(100, int(level.group(1))))
        _press(0xAE, 50)
        _press(0xAF, round(target / 2))
        return f"Volume at {target} percent, {{you}}."
    if DRY_RUN:
        _log(f"(would send keys) {typed.group(1) if typed else keys[1]}")
    elif not _ready_for_keys():
        return "I won't type into that window, {you}. Click the one you want first."
    elif typed:
        _type(typed.group(1))
    else:
        codes = keys[0]
        for code in codes:
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        for code in reversed(codes):
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)
    return "Typed, {you}." if typed else f"{keys[1]}, {{you}}."


# ---------------------------------------------------------------- actions asked for by the AI brain

TAG = re.compile(r"<\s*do\s*:\s*([a-z_]+)\s*([^<>]*)>", re.IGNORECASE)

TAG_HELP = (
    "You can control this computer. When the user wants one of these done, add the matching tag at the end of your "
    "reply: <do:open NAME> for an app, game or folder, or a web address such as <do:open nasa.gov>; <do:search_google WORDS>; "
    "<do:search_youtube WORDS>; <do:volume up>, <do:volume down> or <do:volume mute>; "
    "<do:media play>, <do:media next> or <do:media previous>; <do:screenshot>. "
    "For timers, reminders, alarms and the to-do list use <do:command ...> with a plain command, for example "
    "<do:command set a timer for 5 minutes>, <do:command remind me to stretch in 20 minutes> or "
    "<do:command add milk to my list>. "
    "The same tag also does these: <do:command play the song NAME on spotify>, <do:command check my email>, "
    "<do:command call me in 10 minutes>, <do:command build a website about TOPIC>, "
    "<do:command pull up weather>, <do:command open holo desktop>, <do:command exit holo desktop>, "
    "<do:command full screen>, <do:command exit full screen>, <do:command close the weather window>. "
    "Tags are removed before your words are spoken. Use them only when the user asks for something to be done. "
    "The tag is the only thing that makes anything happen, so never say you are opening or playing something "
    "without adding its tag. For example, if asked for some music, answer: Right away. <do:open spotify> "
    "If asked to watch something, answer: Here you go. <do:search_youtube funny cat videos> "
    "You cannot delete or edit files, click, install things or run commands, and you cannot use the keyboard yourself; the user can say commands such as type, new tab, scroll down or snap left directly."
)


extra_command = lambda text: False  # noqa: E731 - jarvis.py plugs the everyday skills in here


def run_tags(reply: str) -> str:
    """Do what the brain's tags ask, and return only the words to speak."""
    problems = []
    for verb, arg in TAG.findall(reply)[:3]:
        verb, arg = verb.lower(), arg.strip()
        _log(f"Action: {verb} {arg}")
        if verb == "open":
            if not open_things(arg.lower()):
                problems.append(f"I couldn't find {arg} on this computer, {{you}}.")
        elif verb in ("search_google", "search_youtube") and arg:
            search(arg, verb.removeprefix("search_"))
        elif verb == "volume":
            volume(arg.lower())
        elif verb == "media":
            media(arg.lower())
        elif verb == "screenshot":
            screenshot()
        elif verb == "command" and extra_command(arg.lower()):
            pass
        else:
            problems.append("That one is beyond me, {you}.")
    spoken = " ".join(TAG.sub("", reply).split())
    return " ".join(problems) or spoken or "Done, {you}."
