"""The Mac versions of JARVIS's computer controls. Same fixed list: nothing is deleted or typed."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

AGENT = Path.home() / "Library" / "LaunchAgents" / "com.jarvis.assistant.plist"


def _script(lines: list[str], *args: str) -> str:
    """Run AppleScript. Spoken words are passed as arguments, never pasted into the script."""
    command = ["osascript"]
    for line in lines:
        command += ["-e", line]
    done = subprocess.run(command + list(args), capture_output=True, text=True, timeout=20)
    return done.stdout.strip()


def apps() -> list[tuple[str, str]]:
    """(name, path) for every installed app."""
    found = []
    for folder in ("/Applications", "/Applications/Utilities", "/System/Applications",
                   "/System/Applications/Utilities", str(Path.home() / "Applications")):
        found += [(p.stem, str(p)) for p in Path(folder).glob("*.app")]
    return found


def launch(path: str) -> None:
    subprocess.Popen(["open", path])


def quit_app(name: str) -> None:
    _script(["on run argv", "tell application (item 1 of argv) to quit", "end run"], name)


def volume(direction: str) -> None:
    if direction == "mute":
        _script(["set volume output muted (not (output muted of (get volume settings)))"])
    else:
        step = "+ 12" if direction == "up" else "- 12"
        _script([f"set volume output volume ((output volume of (get volume settings)) {step})"])


def make_app(root: Path, draw_png, desktop: Path | None = None) -> Path:
    """Put a JARVIS icon on the desktop that starts him quietly, with no Terminal window."""
    import shlex
    import struct
    app = (desktop or Path.home() / "Desktop") / "JARVIS.app"
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(exist_ok=True)
    pictures = b""
    for kind, size in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512)):
        png = draw_png(size)
        pictures += kind + struct.pack(">I", len(png) + 8) + png
    (contents / "Resources" / "jarvis.icns").write_bytes(b"icns" + struct.pack(">I", len(pictures) + 8) + pictures)
    (contents / "Info.plist").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>JARVIS</string>
  <key>CFBundleIdentifier</key><string>com.jarvis.assistant.app</string>
  <key>CFBundleExecutable</key><string>JARVIS</string>
  <key>CFBundleIconFile</key><string>jarvis</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
  <key>NSAppleEventsUsageDescription</key><string>JARVIS controls apps when you ask.</string>
</dict></plist>
""", encoding="utf-8", newline="\n")
    launcher = contents / "MacOS" / "JARVIS"
    launcher.write_text(f"""#!/bin/bash
cd {shlex.quote(str(root))} || exit 1
[ -f /etc/ssl/cert.pem ] && export SSL_CERT_FILE=/etc/ssl/cert.pem
nohup {shlex.quote(sys.executable)} jarvis.py --background >/dev/null 2>&1 &
""", encoding="utf-8", newline="\n")
    launcher.chmod(0o755)
    return app


def show_window(show: bool) -> bool:
    """Hide the JARVIS window so he runs in the background, or bring it back."""
    action = "set frontmost of p to true" if show else "set visible of p to false"
    return _script(['tell application "System Events"', 'repeat with p in (every process whose name is "Google Chrome")',
                    'if exists (window "J.A.R.V.I.S." of p) then', action, 'return "yes"', "end if", "end repeat",
                    'end tell', 'return "no"']) == "yes"


def full_screen(on: bool) -> bool:
    """Put the JARVIS window in or out of full screen."""
    value = "true" if on else "false"
    return _script(['tell application "System Events"', 'repeat with p in (every process whose name is "Google Chrome")',
                    'if exists (window "J.A.R.V.I.S." of p) then', "set visible of p to true", "set frontmost of p to true",
                    f'set value of attribute "AXFullScreen" of window "J.A.R.V.I.S." of p to {value}', 'return "yes"',
                    "end if", "end repeat", "end tell", 'return "no"']) == "yes"


def set_volume(amount: int) -> None:
    _script(["on run argv", "set volume output volume (item 1 of argv as integer)", "end run"], str(amount))


# spoken command (by the answer it gives) -> AppleScript key press
KEYS = {
    "New tab": 'keystroke "t" using command down', "Tab closed": 'keystroke "w" using command down',
    "Bringing it back": 'keystroke "t" using {command down, shift down}', "Next tab": "key code 48 using control down",
    "Going back": 'keystroke "[" using command down', "Going forward": 'keystroke "]" using command down',
    "Refreshing": 'keystroke "r" using command down', "Scrolling down": "key code 121", "Scrolling up": "key code 116",
    "Zooming in": 'keystroke "=" using command down', "Zooming out": 'keystroke "-" using command down',
    "Copied": 'keystroke "c" using command down', "Pasted": 'keystroke "v" using command down',
    "Undone": 'keystroke "z" using command down', "Selected": 'keystroke "a" using command down',
    "Saving": 'keystroke "s" using command down', "Maximized": "key code 3 using {command down, control down}",
    "Minimized": 'keystroke "m" using command down', "Done": None,
}
NO_KEYS = ("terminal", "iterm", "claude", "script editor")


def keys(text: str | None, label: str | None) -> str | None:
    """Type text or press a shortcut in the window in front. Returns a problem to say, or None."""
    front = ['tell application "System Events"', "set p to first application process whose frontmost is true",
             "try", "if name of front window of p is \"J.A.R.V.I.S.\" then", "set visible of p to false", "delay 0.6",
             "end if", "end try", "return name of first application process whose frontmost is true", "end tell"]
    app = _script(front).lower()
    if not app:
        return "To use the keyboard, allow it in System Settings, Privacy and Security, Accessibility, {you}."
    if any(name in app for name in NO_KEYS):
        return "I won't type into that window, {you}."
    if text is not None:
        clean = "".join(c for c in text if ord(c) >= 32)  # never Enter or Tab
        _script(["on run argv", 'tell application "System Events" to keystroke (item 1 of argv)', "end run"], clean)
        return None
    press = KEYS.get(label or "")
    if not press:
        return "That shortcut isn't set up on the Mac yet, {you}."
    _script([f'tell application "System Events" to {press}'])
    return None


def media(action: str) -> None:
    verb = {"play": "playpause", "pause": "playpause", "next": "next track", "previous": "previous track"}[action]
    for player in ("Spotify", "Music"):
        if not any((Path(folder) / f"{player}.app").exists() for folder in ("/Applications", "/System/Applications")):
            continue
        _script([f'if application "{player}" is running then tell application "{player}" to {verb}'])


def capture(path: Path, max_width: int = 0) -> None:
    subprocess.run(["screencapture", "-x", "-t", "jpg" if max_width else "png", str(path)], check=True, timeout=20)
    if max_width:
        subprocess.run(["sips", "-Z", str(max_width), str(path)], capture_output=True, check=True, timeout=20)


def _run(*command: str) -> str:
    """A read-only system tool's output, or nothing if it isn't available."""
    try:
        return subprocess.run(list(command), capture_output=True, text=True, timeout=6, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


_stats: tuple[float, dict] = (0.0, {})


def stats() -> dict:
    """Processor, memory, graphics, battery and uptime. Anything that can't be read is left out."""
    global _stats
    if _stats[1] and time.time() - _stats[0] < 6:
        return dict(_stats[1])
    found: dict = {}
    each = [float(x) for x in re.findall(r"[\d.]+", _run("/bin/ps", "-A", "-o", "%cpu").replace(",", "."))]
    if each:
        found["cpu"] = min(100, round(sum(each) / (os.cpu_count() or 1)))
    total = re.sub(r"\D", "", _run("/usr/sbin/sysctl", "-n", "hw.memsize"))
    memory = _run("/usr/bin/vm_stat")
    if total and memory:
        size = re.search(r"page size of (\d+)", memory)
        pages = dict(re.findall(r"^(.+?):\s+(\d+)", memory, re.M))
        used = sum(int(pages.get(k, 0)) for k in ("Pages active", "Pages wired down", "Pages occupied by compressor"))
        found["ram"] = min(100, round(100 * used * int(size.group(1) if size else 4096) / int(total)))
        found["ram_gb"] = round(int(total) / 2**30)
    graphics = re.search(r'"Device Utilization %"\s*=\s*(\d+)', _run("/usr/sbin/ioreg", "-r", "-d", "1", "-c", "IOAccelerator"))
    if graphics:
        found["gpu"] = int(graphics.group(1))
    battery = re.search(r"(\d+)%;\s*([a-zA-Z ]+?);", _run("/usr/bin/pmset", "-g", "batt"))
    if battery:
        found["battery"], found["power"] = int(battery.group(1)), battery.group(2).strip()
    booted = re.search(r"sec\s*=\s*(\d+)", _run("/usr/sbin/sysctl", "-n", "kern.boottime"))
    if booted:
        found["uptime"] = max(0, int(time.time()) - int(booted.group(1)))
    _stats = (time.time(), found)
    return dict(found)


def browser() -> str | None:
    for place in (Path("/Applications"), Path.home() / "Applications"):
        for app, binary in (("Google Chrome", "Google Chrome"), ("Microsoft Edge", "Microsoft Edge")):
            exe = place / f"{app}.app" / "Contents" / "MacOS" / binary
            if exe.is_file():
                return str(exe)
    return None


def start_with_mac(root: Path, remove: bool = False) -> None:
    """Add or remove the 'start when I log in' setting."""
    if remove:
        AGENT.unlink(missing_ok=True)
        print("JARVIS will no longer start with your Mac.")
        return
    from xml.sax.saxutils import escape
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.jarvis.assistant</string>
  <key>ProgramArguments</key><array>
    <string>{escape(sys.executable)}</string><string>{escape(str(root / 'jarvis.py'))}</string><string>--background</string>
  </array>
  <key>WorkingDirectory</key><string>{escape(str(root))}</string>
  <key>RunAtLoad</key><true/>
</dict></plist>
""", encoding="utf-8")
    print("JARVIS will now start when you log in to your Mac.")
