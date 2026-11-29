"""The disk map: what's filling up this computer, drawn while it's being counted.

"What's taking up my storage?" opens it. "Clear my temp files" offers to delete old temporary files, and only does
it after you say yes. Counting only reads names and sizes, they stay on this computer, and nothing else is ever
deleted.
"""
from __future__ import annotations

import heapq
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pc_control
import skills

root_override: str | None = None  # tests count a scratch folder instead of the whole drive
DEPTH = 6                         # how many folders deep the map can be zoomed
BIG = 50 * 1024 * 1024            # files this big get a block of their own
OLD = 3 * 86400                   # temp files untouched this long are fair to clear
CLOUD = 0x1000 | 0x40000 | 0x400000  # Windows marks files that are only online: they take no room here
KEEP_IN_TEMP = {"claude"}

KINDS = {
    "Videos": "mp4 mkv mov avi wmv webm m4v flv",
    "Pictures": "jpg jpeg png gif bmp heic webp tif tiff raw psd",
    "Music": "mp3 wav flac m4a aac ogg wma",
    "Programs": "exe dll msi sys app dylib so jar",
    "Documents": "pdf doc docx ppt pptx xls xlsx txt rtf md pages key numbers",
    "Zips": "zip rar 7z tar gz iso dmg cab",
}
_KIND_OF = {ext: kind for kind, exts in KINDS.items() for ext in exts.split()}
GAMES = re.compile(r"(?i)[\\/](?:steamapps|epic games|xboxgames|riot games|call of duty|roblox|\.minecraft|battle\.net|ubisoft|ea games|oculus[\\/]software)(?:[\\/]|$)")


class Node:
    __slots__ = ("name", "size", "kids", "file")

    def __init__(self, name: str, file: bool = False) -> None:
        self.name, self.size, self.file = name, 0, file
        self.kids: dict[str, Node] = {}


_lock = threading.Lock()
_scan: dict | None = None


def top() -> str:
    """Where the count starts: the main drive on Windows, your home folder on a Mac."""
    if root_override:
        return root_override
    if os.name == "nt":
        return os.path.splitdrive(str(Path.home()))[0] + os.sep
    return str(Path.home())


def start(again: bool = False) -> None:
    """Begin counting, unless a count is running or one from the last ten minutes will do."""
    global _scan
    with _lock:
        if _scan and not _scan["done"]:
            return
        if _scan and not again and time.time() - _scan["ended"] < 600 and _scan["root"] == top():
            return
        _scan = {"root": top(), "tree": Node(top()), "files": 0, "folders": 0, "bytes": 0, "types": {}, "big": [],
                 "now": "", "done": False, "started": time.time(), "ended": 0.0, "locked": 0}
        threading.Thread(target=_count, args=(_scan,), daemon=True).start()


def _is_link(entry) -> bool:
    """Shortcuts to somewhere else, which would be counted twice (or go round in circles)."""
    junction = getattr(entry, "is_junction", None)
    if entry.is_symlink() or (junction and junction()):
        return True
    if os.name == "nt" and junction is None:  # an older Python
        return bool(entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return False


def _count(scan: dict) -> None:
    waiting = [(scan["root"], [scan["tree"]], bool(GAMES.search(scan["root"])))]
    seen = 0
    try:
        while waiting:
            folder, chain, game = waiting.pop()
            files, folders = [], []
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        try:
                            if _is_link(entry):
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                folders.append((entry.name, entry.path))
                            else:
                                about = entry.stat(follow_symlinks=False)
                                if not getattr(about, "st_file_attributes", 0) & CLOUD:
                                    files.append((entry.name, entry.path, about.st_size))
                        except OSError:
                            continue
            except OSError:
                scan["locked"] += 1  # Windows keeps some folders to itself
                continue
            with _lock:
                here = chain[-1]
                total = 0
                for name, path, size in files:
                    total += size
                    kind = "Games" if game else _KIND_OF.get(name.rpartition(".")[2].lower(), "Other")
                    scan["types"][kind] = scan["types"].get(kind, 0) + size
                    if size >= BIG:
                        if len(chain) <= DEPTH:
                            leaf = here.kids[name] = Node(name, file=True)
                            leaf.size = size
                        heapq.heappush(scan["big"], (size, path))
                        if len(scan["big"]) > 12:
                            heapq.heappop(scan["big"])
                for node in chain:
                    node.size += total
                scan["files"] += len(files)
                scan["folders"] += len(folders)
                scan["bytes"] += total
                scan["now"] = folder
                for name, path in reversed(folders):
                    below = chain
                    if len(chain) <= DEPTH:
                        child = here.kids[name] = Node(name)
                        below = [*chain, child]
                    waiting.append((path, below, game or bool(GAMES.search(path + os.sep))))
            seen += 1
            if seen % 400 == 0:
                time.sleep(0.005)  # leave room for him to keep talking
    finally:
        scan["ended"] = time.time()
        scan["done"] = True


# ---------------------------------------------------------------- what the screen draws

def words(size: float) -> str:
    for unit, step in (("TB", 1024 ** 4), ("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= step:
            amount = size / step
            return f"{amount:.0f} {unit}" if amount >= 100 else f"{amount:.1f} {unit}"
    return f"{int(size)} B"


def _find(parts: list[str]) -> tuple[Node | None, str]:
    node, path = _scan["tree"], _scan["root"]
    for part in parts:
        node = node.kids.get(part)
        if node is None:
            return None, ""
        path = os.path.join(path, part)
    return node, path


def _blocks(node: Node, most: int, deeper: int) -> list[dict]:
    """The biggest things inside one folder, with the rest added together."""
    kids = sorted((k for k in node.kids.values() if k.size), key=lambda k: k.size, reverse=True)
    shown = [{"name": k.name, "size": k.size, "file": k.file, "open": bool(k.kids),
              "kids": _blocks(k, 14, deeper - 1) if deeper and k.kids else []} for k in kids[:most]]
    rest = node.size - sum(k.size for k in kids[:most])
    if rest > max(node.size // 200, 1):
        shown.append({"name": "smaller things", "size": rest, "file": True, "open": False, "rest": True, "kids": []})
    return shown


def view(at: str = "") -> dict:
    """Everything the map needs for the folder you're looking into ("Users/Me")."""
    if _scan is None:
        start()
    parts = [p for p in at.split("/") if p not in ("", ".", "..")]
    drive = shutil.disk_usage(_scan["root"])
    with _lock:
        node, path = _find(parts)
        if node is None:
            parts, node, path = [], _scan["tree"], _scan["root"]
        blocks = _blocks(node, 40, 1)
        whole = _scan["tree"]
        done = _scan["done"]
        out = {
            "root": _scan["root"], "at": "/".join(parts), "path": path, "size": node.size, "blocks": blocks,
            "done": done, "files": _scan["files"], "folders": _scan["folders"], "counted": _scan["bytes"],
            "used": drive.used, "total": drive.total, "free": drive.free, "now": _scan["now"],
            "seconds": round((_scan["ended"] or time.time()) - _scan["started"]),
            "types": sorted(([k, v] for k, v in _scan["types"].items() if v), key=lambda kv: -kv[1]),
            "largest": [{"name": b["name"], "size": b["size"], "file": b["file"]} for b in blocks if not b.get("rest")][:8],
            "big": [{"name": os.path.basename(p), "size": s, "where": os.path.dirname(p)} for s, p in sorted(_scan["big"], reverse=True)[:6]],
            "temp": dict(_temp),
        }
        biggest = sorted(whole.kids.values(), key=lambda k: k.size, reverse=True)[:2]
        if done and biggest:
            share = " and ".join(f"{k.name} at {words(k.size).replace('GB', 'gigabytes').replace('MB', 'megabytes')}" for k in biggest)
            out["summary"] = f"Your drive is counted. {round(drive.free / 1024 ** 3)} gigabytes are free. The biggest are {share}."
    if done and time.time() - _temp.get("looked", 0) > 120:
        look_at_temp()
    return out


def show_in_folder(at: str) -> bool:
    """Open the folder in Explorer or Finder. A file is only pointed out, never opened."""
    if _scan is None:
        return False
    with _lock:
        node, path = _find([p for p in at.split("/") if p not in ("", ".", "..")])
    if node is None or not os.path.exists(path):
        return False
    if pc_control.DRY_RUN:
        pc_control._log(f"(would show in folder) {path}")
    elif os.name == "nt":
        subprocess.Popen(["explorer", "/select,", path] if node.file else ["explorer", path])
    else:
        subprocess.Popen(["open", "-R", path] if node.file else ["open", path])
    return True


# ---------------------------------------------------------------- old temporary files

_temp: dict = {}  # what clearing would free, once looked at


def temp_folder() -> Path | None:
    """The computer's folder for temporary files, and nothing that could be anything else."""
    folder = Path(tempfile.gettempdir()).resolve()
    home = Path.home().resolve()
    if folder == home or folder in home.parents or not any(p.lower() in ("temp", "tmp", "t") for p in folder.parts):
        return None
    return folder


def _old_files(folder: Path):
    """(path, size) of every temp file nobody has touched for a few days."""
    limit = time.time() - OLD
    waiting = [str(folder)]
    while waiting:
        here = waiting.pop()
        try:
            with os.scandir(here) as entries:
                for entry in entries:
                    try:
                        if _is_link(entry):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if not (here == str(folder) and entry.name.lower() in KEEP_IN_TEMP):
                                waiting.append(entry.path)
                            continue
                        about = entry.stat(follow_symlinks=False)
                        if max(about.st_mtime, about.st_ctime) < limit:
                            yield entry.path, about.st_size
                    except OSError:
                        continue
        except OSError:
            continue


def look_at_temp() -> dict:
    folder = temp_folder()
    count = size = 0
    if folder:
        for _, bytes_ in _old_files(folder):
            count, size = count + 1, size + bytes_
    _temp.update(count=count, size=size, looked=time.time())
    return dict(_temp)


def clear_temp() -> tuple[int, int]:
    """Delete the old temp files. Anything in use refuses, and is left. Returns (files, bytes) cleared."""
    folder = temp_folder()
    if not folder:
        return 0, 0
    if pc_control.DRY_RUN:
        found = look_at_temp()
        pc_control._log(f"(would delete) {found['count']} old temp files")
        return found["count"], found["size"]
    count = size = 0
    emptied = set()
    for path, bytes_ in _old_files(folder):
        try:
            os.remove(path)
        except OSError:
            continue
        count, size = count + 1, size + bytes_
        emptied.add(os.path.dirname(path))
    for here in sorted(emptied, key=len, reverse=True):
        emptier = Path(here)
        while emptier != folder and folder in emptier.parents:
            try:
                os.rmdir(emptier)  # only goes if it's empty
            except OSError:
                break
            emptier = emptier.parent
    look_at_temp()
    return count, size


# ---------------------------------------------------------------- what you say

_asked = 0.0  # when he asked "shall I clear them?"


def offer() -> dict:
    global _asked
    found = look_at_temp()
    if not found["count"]:
        return {"reply": "There are no old temporary files worth clearing, {you}."}
    _asked = time.time()
    return {"reply": f"I can free {words(found['size'])} by deleting {found['count']:,} temporary files untouched for three days. "
                     "They don't go to the recycle bin. Shall I?", "effect": "ask"}


def confirmed() -> str:
    global _asked
    _asked = 0.0
    count, size = clear_temp()
    return f"Done, {{you}}. I cleared {count:,} old temporary files and freed {words(size)}." if count else \
        "Nothing could be cleared, {you}. Those files are in use."


def follow_up(text: str) -> dict | None:
    global _asked
    if not _asked or time.time() - _asked > 45:
        return None
    said = skills.clean(text)
    if re.fullmatch(r"(?:yes|yeah|yep|yup|do it|go ahead|sure|clear them|delete them|yes clear them|yes please)", said):
        return {"reply": confirmed()}
    _asked = 0.0  # anything else means the question is over
    if re.fullmatch(r"(?:no|nope|don'?t|stop|cancel|never ?mind|not now|no thanks)", said):
        return {"reply": "Leaving them, {you}."}
    return None


MAP = (r"(?:(?:open|show(?: me)?|pull up|bring up|make|run|start|do) )?(?:a |the |my )?(?:disk|disc|storage|drive|space) ?(?:map|scan|analy[sz]er|breakdown)|"
       r"(?:what(?:'s| is)?|whats) (?:taking(?: up)?|using(?: up)?|eating(?: up)?|filling(?: up)?|hogging)(?: up)?(?: all)?(?: of)?(?: my| the)? "
       r"(?:storage|space|disk|drive|computer|pc|mac|memory space|hard drive)(?: space| up)?|"
       r"why is my (?:storage|computer|pc|mac|drive|disk|hard drive)(?: so| almost| nearly)? full|"
       r"(?:scan|analy[sz]e|map|check what'?s on) (?:my |the )?(?:storage|disk|drive|hard drive|c drive)|"
       r"(?:help me )?(?:free up|clear up)(?: some| more)? (?:storage|space|room)(?: on my (?:computer|pc|mac|drive))?|"
       r"(?:help me )?(?:make|get)(?: me)?(?: some)? more (?:storage|space)(?: on my (?:computer|pc|mac|drive))?|"
       r"show(?: me)?(?: what'?s)?(?: taking| using)?(?: up)?(?: my)? storage")


def handle(text: str) -> dict | None:
    said = skills.clean(text)
    if re.fullmatch(r"(?:clear|clean|delete|remove|empty|wipe|get rid of)(?: out| up)?(?: all)?(?: of)?(?: my| the| old)* ?(?:temp|temporary|junk) ?(?:files?|folder|stuff)?(?: up| out)?", said):
        return offer()
    if re.fullmatch(MAP, said):
        start(again=bool(re.search(r"\bscan\b", said)))
        return {"reply": "Counting your drive now, {you}. Click any block to look inside it.", "panel": {"type": "disk"}}
    return None
