"""The looking-around tools for problem-solving mode. They read and report, nothing is changed here."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pc_control

HOME = Path.home()
FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Movies")
TEXT = {".txt", ".md", ".csv", ".log", ".json", ".html", ".css", ".js", ".py"}


def safe(text: str) -> Path:
    """A path inside one of the user's own folders, or an error."""
    parts = [p for p in str(text or "").replace("\\", "/").strip().lstrip("~/").split("/") if p]
    if not parts or parts[0].title() not in FOLDERS or any(p.startswith(".") for p in parts):
        raise ValueError("that location is outside the folders I may use")
    base = HOME / parts[0].title()
    if not base.is_dir() and (HOME / "OneDrive" / parts[0].title()).is_dir():
        base = HOME / "OneDrive" / parts[0].title()
    path = base.joinpath(*parts[1:])
    if not path.resolve().is_relative_to(base.resolve()):
        raise ValueError("that location is outside the folders I may use")
    return path


def size(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n > 1e9 else f"{n / 1e6:.1f} MB" if n > 1e6 else f"{max(1, n / 1e3):.0f} KB"


def walk(root: Path, limit: int = 20000):
    count = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not d.endswith(".app") and d != "node_modules"]
        if len(Path(folder).relative_to(root).parts) >= 3:
            dirs.clear()
        for name in files:
            if not name.startswith("."):
                yield Path(folder) / name
                count += 1
                if count >= limit:
                    return


def running_apps() -> str:
    totals: dict[str, int] = {}
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["ps", "-axm", "-o", "rss=,comm="], capture_output=True, text=True, timeout=10).stdout
            for row in (line.split(None, 1) for line in out.splitlines()):
                if len(row) == 2:
                    totals[Path(row[1]).name] = totals.get(Path(row[1]).name, 0) + int(row[0]) * 1000
        else:
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=15,
                                 creationflags=pc_control.NO_WINDOW, stdin=subprocess.DEVNULL).stdout
            for row in (re.findall(r'"([^"]*)"', line) for line in out.splitlines()):
                if len(row) >= 5:
                    totals[row[0]] = totals.get(row[0], 0) + int(re.sub(r"\D", "", row[4]) or 0) * 1000
    except (OSError, subprocess.SubprocessError, ValueError):
        return "unavailable"
    return "; ".join(f"{n} {size(a)}" for n, a in sorted(totals.items(), key=lambda i: -i[1])[:10])


def list_folder(folder: str) -> str:
    items = sorted(safe(folder).iterdir(), key=lambda p: p.name.lower())
    shown = [f"{p.name}/" if p.is_dir() else f"{p.name} ({size(p.stat().st_size)})" for p in items if not p.name.startswith(".")]
    return f"{len(shown)} items: " + "; ".join(shown[:60])


def find_files(name: str) -> str:
    words = name.lower().split()
    hits = [str(p.relative_to(HOME)) for f in FOLDERS if (HOME / f).is_dir() for p in walk(HOME / f)
            if words and all(w in p.name.lower() for w in words)]
    return f"{len(hits)} found: " + "; ".join(hits[:25])


def big_files(folder: str) -> str:
    root = safe(folder or "Downloads")
    files = sorted(((p.stat().st_size, p) for p in walk(root) if p.is_file()), reverse=True)[:10]
    return "; ".join(f"{p.relative_to(root)} {size(s)}" for s, p in files) or "no files"


def read_text(name: str) -> str:
    path = safe(name)
    if path.suffix.lower() not in TEXT:
        return "I can only read plain text files"
    return path.read_text(encoding="utf-8", errors="replace")[:4000]
