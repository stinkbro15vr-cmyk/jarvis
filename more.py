"""Finding your files, money exchange, the space station, internet speed, word meanings and updates.

The online ones only send what the question needs (a currency, a word) to free public services.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pc_control
import skills

PLACES = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Movies", "Music",
          "OneDrive/Desktop", "OneDrive/Documents", "OneDrive/Pictures")
# only things that are opened to look at or listen to: never programs or scripts
SAFE = {".pdf", ".doc", ".docx", ".txt", ".rtf", ".md", ".pages", ".odt", ".ppt", ".pptx", ".key", ".xls", ".xlsx",
        ".numbers", ".csv", ".png", ".jpg", ".jpeg", ".gif", ".heic", ".webp", ".mp3", ".wav", ".m4a", ".mp4", ".mov",
        ".mkv", ".stl", ".3mf"}
KINDS = {"essay": None, "document": None, "file": None, "report": None, "homework": None, "project": None,
         "presentation": {".ppt", ".pptx", ".key"}, "slideshow": {".ppt", ".pptx", ".key"},
         "spreadsheet": {".xls", ".xlsx", ".numbers", ".csv"}, "pdf": {".pdf"},
         "photo": {".png", ".jpg", ".jpeg", ".heic", ".webp"}, "picture": {".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif"}}
MONEY = {"dollar": "USD", "us dollar": "USD", "american dollar": "USD", "euro": "EUR", "pound": "GBP", "british pound": "GBP",
         "yen": "JPY", "peso": "MXN", "mexican peso": "MXN", "rupee": "INR", "canadian dollar": "CAD",
         "australian dollar": "AUD", "yuan": "CNY", "franc": "CHF", "swiss franc": "CHF", "won": "KRW", "real": "BRL"}


# ---------------------------------------------------------------- your files

def find_files(wanted: str, kinds: set[str] | None = None, home: Path | None = None) -> list[Path]:
    """Your newest files whose names have every word asked for."""
    home = home or Path.home()
    words = re.findall(r"[a-z0-9]+", wanted.lower())
    found: list[Path] = []
    seen, stop = set(), time.time() + 4
    for place in PLACES:
        for folder, folders, names in os.walk(home / place):
            folders[:] = [f for f in folders if not f.startswith(".") and f not in ("node_modules", "Library", "__pycache__")]
            if time.time() > stop:
                folders[:] = []
            for name in names:
                path = Path(folder) / name
                flat = re.sub(r"[^a-z0-9]", "", path.stem.lower())
                if (path.suffix.lower() in (kinds or SAFE) and words and all(w in flat for w in words)
                        and path not in seen and not name.startswith(("~", "."))):
                    seen.add(path)
                    found.append(path)

    def newest(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0
    return sorted(found, key=newest, reverse=True)


def open_file(path: Path) -> None:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open file) {path.name}")
    elif os.name == "nt":
        os.startfile(path)  # noqa: S606 - a document from the user's own folders, checked against SAFE
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def open_named(name: str, kind: str, home: Path | None = None) -> str:
    kinds = KINDS.get(kind)
    # "my history essay" may be saved as History.docx, so try with and without the kind of thing it is
    found = find_files(f"{name} {kind}", kinds, home) or find_files(name, kinds, home)
    if not found:
        return f"I couldn't find your {name} {kind}, {{you}}."
    open_file(found[0])
    more = f" There {'is' if len(found) == 2 else 'are'} {len(found) - 1} more like it." if len(found) > 1 else ""
    return f"Opening {found[0].stem}, {{you}}.{more}"


# ---------------------------------------------------------------- from the internet

def _read(url: str) -> dict | list | None:
    try:
        return json.loads(skills._get(url))
    except (OSError, ValueError):
        return None


def exchange(amount: float, source: str, target: str) -> str:
    data = skills._cached(f"money:{source}", 3600, lambda: _read(f"https://open.er-api.com/v6/latest/{source}"))
    rate = (data or {}).get("rates", {}).get(target)
    if not rate:
        return "I couldn't get the exchange rate just now, {you}."
    return f"{amount:,.2f}".removesuffix(".00") + f" {source} is about {amount * rate:,.2f} {target}, {{you}}."


def space_station() -> str:
    data = _read("https://api.wheretheiss.at/v1/satellites/25544")
    if not data or "latitude" not in data:
        return "I couldn't reach the space station tracker, {you}."
    north = "north" if data["latitude"] >= 0 else "south"
    east = "east" if data["longitude"] >= 0 else "west"
    return (f"The space station is {round(data['altitude'] * 0.621371)} miles up, doing "
            f"{round(data['velocity'] * 0.621371, -2):,.0f} miles an hour, over {abs(round(data['latitude']))} degrees {north}, "
            f"{abs(round(data['longitude']))} degrees {east}, {{you}}.")


def internet_speed() -> str:
    size = 8_000_000
    request = urllib.request.Request(f"https://speed.cloudflare.com/__down?bytes={size}", headers={"User-Agent": "Mozilla/5.0"})
    try:
        start = time.time()
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https address
            got = 0
            while piece := response.read(65536):
                got += len(piece)
                if time.time() - start > 8:
                    break
        speed = got * 8 / 1e6 / max(time.time() - start, 0.05)
    except OSError:
        return "I couldn't test it, {you}. That may mean the internet is having trouble."
    verdict = "quick" if speed >= 100 else "fine for videos and games" if speed >= 25 else "on the slow side"
    return f"You're downloading at about {speed:.0f} megabits a second, {{you}}. That's {verdict}."


def meaning(word: str) -> str | None:
    data = _read(f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}")
    try:
        part = data[0]["meanings"][0]
        return f"{word.capitalize()}, {part['partOfSpeech']}: {part['definitions'][0]['definition']}"
    except (KeyError, IndexError, TypeError):
        return None  # the AI can have a go


# ---------------------------------------------------------------- spoken commands

def wants_update(said: str) -> bool:
    """Any way of asking JARVIS to update himself: "update", "can you auto update", "no, like you update"."""
    if not re.search(r"\b(?:updat(?:e|es|ed|ing)|upgrade|up to date|(?:new|newest|latest) version)\b", said):
        return False
    # updating something else is another skill's job
    if re.search(r"\b(?:game|website|web page|site|app|calendar|list|event|reminder|alarm|note|windows|computer|pc|mac|phone|iphone|drivers?|"
                 r"discord|steam|minecraft|fortnite|roblox|call of duty|spotify|chrome|unity|news|me)\b", said):
        return False
    if re.fullmatch(r"(?:auto(?:matic(?:ally)?)? ?)?(?:updates?|upgrade)(?: now)?", said):
        return True
    about_him = r"\b(?:you|your ?self|jarvis|your)\b"
    asking = r"\b(?:check|any|is there|are there|get|install|download)\b"
    return len(said.split()) <= 14 and bool(re.search(about_him, said) or re.search(asking, said))


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    if match(r"what version are you(?: on)?"):
        return {"version": True, "reply": ""}
    if wants_update(said):
        return {"update": True, "reply": ""}

    kinds = "|".join(KINDS)
    found = (match(rf"(?:open|find|show me|pull up)(?: up)? (?:my |the )(.{{2,50}}?) ({kinds})")
             or match(rf"(?:open|find|show me|pull up)(?: up)? (?:my |the |a )?({kinds}) (?:called|named|about) (.{{2,50}})"))
    if found:
        name, kind = found.groups()
        if name in KINDS and kind not in KINDS:
            name, kind = kind, name
        return open_named(name, kind)

    cur = "|".join(sorted(MONEY, key=len, reverse=True))
    found = (match(rf"(?:(?:convert|change|what(?:'s| is| are)|how much (?:is|are)) )?\$?(\d[\d,]*(?:\.\d+)?) ?({cur})(?:s|es)? (?:to|into|in) ({cur})(?:s|es)?")
             or match(rf"how (?:much|many) ({cur})(?:s|es)? (?:is|are|in) \$?(\d[\d,]*(?:\.\d+)?) ?({cur})(?:s|es)?"))
    if found:
        first, second, third = found.groups()
        if first[0].isdigit():
            amount, source, target = first, second, third
        else:
            target, amount, source = first, second, third
        # "pounds to kilograms" is a weight, so at least one side has to be money for sure
        if not {source, target} <= {"pound", "won", "real"}:
            return exchange(float(amount.replace(",", "")), MONEY[source], MONEY[target])

    if match(r"where(?:'s| is) the (?:international )?(?:space station|iss)(?: (?:right )?now)?|track the (?:space station|iss)"):
        return space_station()
    if match(r"(?:(?:test|check) (?:my |the )?(?:internet|wi-?fi|connection)(?: speed)?|(?:run |do )?(?:a )?speed ?test|"
             r"how fast is (?:my |the )?(?:internet|wi-?fi))"):
        return internet_speed()
    found = match(r"(?:define(?: the word)?|what(?:'s| is) the (?:definition|meaning) of(?: the word)?|what does the word) ([a-z-]{2,30})(?: mean)?")
    if found:
        return meaning(found.group(1))
    return None
