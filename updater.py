"""Auto update from a GitHub repository.

Set UPDATE_REPO=owner/name in .env. JARVIS compares the VERSION file there with this one, and when
the repository's number is higher he downloads it and replaces his program files. Your keys, lists,
sounds and settings are never touched. Leave UPDATE_REPO empty to switch updates off.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEEP = ("/.env", "/data.json", "/history.json", "/protocols.json", "/backup/", "/dist/", "/jarvis.log", "/app-profile/", "/screenshots/", "/websites/", "/web/sounds/",
        "/web/vendor/", "/.git/")
PROGRAM = (".py", ".js", ".css", ".html", ".json", ".md", ".bat", ".sh", ".command", ".ps1", ".example", "VERSION", "LICENSE")


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4])


def _get(url: str, timeout: float = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "JARVIS"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https host
        return response.read(60_000_000)


def update(repo: str, log=print) -> bool:
    """Install a newer version if there is one. True means JARVIS should restart."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        return False
    try:
        mine = _version((ROOT / "VERSION").read_text(encoding="utf-8"))
        theirs = _version(_get(f"https://raw.githubusercontent.com/{repo}/main/VERSION", 6).decode("utf-8", "replace"))  # quick: it runs at start-up
        if theirs <= mine:
            return False
        archive = zipfile.ZipFile(io.BytesIO(_get(f"https://codeload.github.com/{repo}/zip/refs/heads/main")))
        files = {}
        for item in archive.infolist():
            name = item.filename.partition("/")[2]
            if not name or item.is_dir() or ".." in name.split("/") or not name.endswith(PROGRAM):
                continue
            if any(f"/{name}".startswith(k) for k in KEEP):
                continue
            data = archive.read(item)
            if name.endswith(".py"):
                compile(data, name, "exec")  # never install a file that can't even load
            files[name] = data
        if "jarvis.py" not in files or "VERSION" not in files:
            log("Update skipped: the download looked incomplete")
            return False
        # try the new version in a spare folder first, and only keep going if it starts
        with tempfile.TemporaryDirectory() as spare:
            for name, data in files.items():
                (Path(spare) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(spare) / name).write_bytes(data)
            check = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import jarvis", spare],
                                   capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "JARVIS_NO_BROWSER": "1"})
        if check.returncode:
            log("Update skipped: the new version wouldn't start, so the current one stays")
            return False
        backup = ROOT / "backup"
        shutil.rmtree(backup, ignore_errors=True)
        for name in files:
            if (ROOT / name).is_file():
                (backup / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, backup / name)
        try:
            for name in sorted(files, key=lambda n: n == "VERSION"):  # the version number goes last
                target = ROOT / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(files[name])
                if name.endswith((".command", ".sh")):
                    target.chmod(0o755)
        except OSError:
            for saved in backup.rglob("*"):
                if saved.is_file():
                    shutil.copy2(saved, ROOT / saved.relative_to(backup))
            raise
        log(f"Updated JARVIS to version {'.'.join(map(str, theirs))}")
        return True
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError, zipfile.BadZipFile) as err:
        missing = getattr(err, "code", None) == 404  # nothing has been published to update from yet
        log("No updates published yet" if missing else f"Update check failed: {type(err).__name__}")
        return False
