"""Makes JARVIS behave like an app: its own window, icon, shortcuts and start-with-Windows.

Run  python desktop.py install   to add the shortcuts (including start with Windows)
     python desktop.py remove    to take them away again
"""
from __future__ import annotations

import math
import os
import struct
import subprocess
import sys
import time
import webbrowser
import zlib
from pathlib import Path

import mac
import pc_control
import screens

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "jarvis.ico"
PROFILE = ROOT / "app-profile"  # the window's own browser settings, apart from your normal browser
TITLE = "J.A.R.V.I.S."
_opened = 0.0


def browser() -> str | None:
    if sys.platform == "darwin":
        return mac.browser()
    places = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    # Edge first: it writes down speech while you're still talking. Chrome's speech service fails on some PCs
    # ("network"), which leaves only the slower backup ears.
    for relative in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for place in places:
            if place and (Path(place) / relative).is_file():
                return str(Path(place) / relative)
    return None


def raise_window() -> bool:
    """Bring the JARVIS window to the front, if it's open."""
    return screens.raise_window()


def installed_app(profile: Path) -> str | None:
    """The id Edge gave JARVIS when he was installed as an app, or None if he isn't."""
    for icon in (profile / "Default" / "Web Applications").glob("_crx__*/JARVIS.ico"):
        return icon.parent.name.removeprefix("_crx__")
    return None


def launch(url: str) -> None:
    exe = browser()
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open window) {url}")
    elif not exe:
        webbrowser.open(url)
    else:
        extra = ["--start-maximized", "--disable-renderer-backgrounding"]  # keeps listening while you use other apps
        profile = PROFILE / "edge" if exe.lower().endswith("msedge.exe") else PROFILE  # each browser keeps its own settings
        # the main window opens as the installed app, with its own icon; extra screens are ordinary app windows
        app = installed_app(profile) if sys.platform == "win32" and url == "http://127.0.0.1:8765/?app=1" else None
        target = ["--profile-directory=Default", f"--app-id={app}"] if app else [f"--app={url}"]
        subprocess.Popen([exe, *target, f"--user-data-dir={profile}", *extra, "--no-first-run",
                          "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required",
                          "--disable-background-timer-throttling"])


def open_window(url: str) -> None:
    global _opened
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open window) {url}")
        return
    if raise_window() or time.time() - _opened < 8:
        return
    _opened = time.time()
    launch(url)


# ---------------------------------------------------------------- icon

def _png(size: int) -> bytes:
    """Draw the glowing ring icon."""
    rows = bytearray()
    middle = (size - 1) / 2
    for y in range(size):
        rows.append(0)
        for x in range(size):
            dx, dy = (x - middle) / middle, (y - middle) / middle
            r, angle = math.hypot(dx, dy), math.atan2(dy, dx)
            glow = max(0.0, 1 - r / 0.34) ** 0.6
            ring = max(0.0, 1 - abs(r - 0.58) / 0.07)
            outer = max(0.0, 1 - abs(r - 0.86) / 0.07) * (0.25 if math.sin(angle * 6) < -0.4 else 1)
            light = min(1.0, glow + ring + outer)
            white = max(0.0, 1 - r / 0.2)
            alpha = 255 if r <= 0.96 else 0
            back = (2, 14, 26)
            cyan = (63, 216, 255)
            pixel = [min(255, int(back[i] * (1 - light) + cyan[i] * light + 200 * white)) for i in range(3)]
            rows += bytes(pixel + [alpha])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


def make_icon() -> None:
    images = [(size, _png(size)) for size in (16, 32, 48, 64, 128, 256)]
    offset = 6 + 16 * len(images)
    entries, body = b"", b""
    for size, data in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    ICON.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + entries + body)


# ---------------------------------------------------------------- shortcuts

SHORTCUTS = ("Startup", "Programs", "Desktop")  # start with Windows, Start menu, desktop


def shortcuts(remove: bool = False) -> None:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        raise SystemExit(f"Couldn't find {pythonw}")
    if not remove:
        make_icon()
    script = (
        "$shell = New-Object -ComObject WScript.Shell; "
        "foreach ($where in $env:J_PLACES -split ',') { "
        "$file = Join-Path ([Environment]::GetFolderPath($where)) 'JARVIS.lnk'; "
        "if ($env:J_REMOVE -eq '1') { if (Test-Path $file) { Remove-Item $file; \"removed $file\" } } else { "
        "$s = $shell.CreateShortcut($file); $s.TargetPath = $env:J_PYTHON; $s.Arguments = 'jarvis.py --background'; "
        "$s.WorkingDirectory = $env:J_ROOT; $s.IconLocation = $env:J_ICON; $s.Description = 'JARVIS'; $s.Save(); "
        "\"added $file\" } }"
    )
    print(pc_control._powershell(script, {
        "J_PLACES": ",".join(SHORTCUTS), "J_REMOVE": "1" if remove else "0", "J_PYTHON": str(pythonw),
        "J_ROOT": str(ROOT), "J_ICON": str(ICON)}))


if __name__ == "__main__":
    if sys.argv[1:] in (["install"], ["remove"]):
        removing = sys.argv[1] == "remove"
        if sys.platform == "darwin":
            mac.start_with_mac(ROOT, remove=removing)
            if not removing:
                print(f"Added {mac.make_app(ROOT, _png)}")
        else:
            shortcuts(remove=removing)
    else:
        print(__doc__)
