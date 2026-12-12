"""JARVIS's everyday skills: timers, lists, memory, countdowns, weather, news, PC health and more.

Everything is stored in data.json in this folder. The only things sent online are the city (to the
free Open-Meteo weather service) and nothing else; news is read from the BBC's public feed.
"""
from __future__ import annotations

import ast
import ctypes
import datetime as dt
import json
import operator
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import dates
import mac
import pc_control
import phrasing

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
NEWS_URL = "https://feeds.npr.org/1001/rss.xml"
WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- saved things

_data_lock = threading.RLock()


def load() -> dict:
    with _data_lock:
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        for key, empty in (("todos", []), ("notes", []), ("memory", []), ("countdowns", []), ("city", ""), ("clap", True)):
            data.setdefault(key, empty)
        return data


def save(data: dict) -> None:
    with _data_lock:
        temp = DATA_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp.replace(DATA_FILE)


# ---------------------------------------------------------------- messages to the screen

class Events:
    """Things the screen should do (wake up, announce a timer). One open screen gets each one."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.queue: list[tuple[float, dict]] = []
        self.clients: dict[str, dict] = {}

    def push(self, event: dict, keep: float = 60) -> None:
        with self.cond:
            self.queue.append((time.time() + keep, event))
            self.cond.notify_all()

    def _live(self) -> dict[str, dict]:
        now = time.time()
        self.clients = {k: v for k, v in self.clients.items() if now - v["seen"] < 3}
        return self.clients

    def app_connected(self) -> bool:
        with self.cond:
            return any(client["app"] for client in self._live().values())

    def wait(self, client: str, is_app: bool, alive, timeout: float = 12) -> list[dict]:
        end = time.time() + timeout
        with self.cond:
            joined = self.clients.get(client, {}).get("joined", time.time())
            while time.time() < end and alive():
                self.clients[client] = {"seen": time.time(), "app": is_app, "joined": joined}
                live = self._live()
                # the app window wins over a browser tab, then the newest screen
                chosen = max(live, key=lambda k: (live[k]["app"], live[k]["joined"]))
                self.queue = [(until, e) for until, e in self.queue if until > time.time()]
                if chosen == client and self.queue:
                    events = [e for _, e in self.queue]
                    self.queue.clear()
                    return events
                self.cond.wait(0.5)
            if not alive():
                self.clients.pop(client, None)
        return []


events = Events()
ring_phone = lambda words: None  # noqa: E731 - jarvis.py swaps this for the phone call
show_screen = lambda: None  # noqa: E731 - jarvis.py swaps this for "open or raise the app window"
_you = lambda: "sir"  # noqa: E731 - jarvis.py swaps this for what the user likes to be called


# ---------------------------------------------------------------- timers, reminders, alarms

_timers: dict[int, dict] = {}
_timer_ids = iter(range(1, 10**9))
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
           "forty five": 45, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90}
_NUM = r"(?:\d+(?:\.\d+)?|forty five|" + "|".join(k for k in NUMBERS if " " not in k) + r")"
_UNIT = r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)"
DURATION = rf"(?:half an? (?:hour|minute)|{_NUM}[ -]{_UNIT}(?:(?: and)? {_NUM} {_UNIT})*(?: and a half)?)"


def seconds_in(text: str) -> int:
    half = re.fullmatch(r"half an? (hour|minute)", text)
    if half:
        return 1800 if half.group(1) == "hour" else 30
    total, last = 0.0, 0
    for number, unit in re.findall(rf"({_NUM})[ -]({_UNIT})", text):
        last = 3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1
        total += float(NUMBERS.get(number, number)) * last
    if text.endswith("and a half"):
        total += last / 2
    return int(total)


def spoken_time(seconds: float) -> str:
    seconds = int(round(seconds))
    parts = [(seconds // 3600, "hour"), (seconds % 3600 // 60, "minute"), (seconds % 60, "second")]
    return " and ".join(f"{n} {u}{'s' if n != 1 else ''}" for n, u in parts if n) or "no time"


def add_timer(seconds: int, label: str, say: str, kind: str = "alert", wake: dict | None = None) -> None:
    """wake: a wake-up alarm, {"at": [hour, minute], "repeat": "" | "daily" | "weekdays"}. Its briefing is worked out when it rings."""
    timer_id = next(_timer_ids)

    def ring() -> None:
        _timers.pop(timer_id, None)
        _keep_timers()
        if wake:
            if wake.get("repeat"):  # set the next one before anything else, so a hiccup can't lose it
                due = next_wake(*wake["at"], wake["repeat"])
                add_timer(int((due - dt.datetime.now()).total_seconds()), label, "", "morning", wake)
            card = morning()
            _woke[0] = time.time()
            events.push({"type": "morning", "text": card["say"], "card": card}, keep=900)
            show_screen()
            ring_phone(card["say"])
            return
        _keep_timers()
        words = say() if callable(say) else say
        events.push({"type": kind, "text": words}, keep=600)
        show_screen()
        ring_phone(words)

    clock = threading.Timer(seconds, ring)
    clock.daemon = True
    _timers[timer_id] = {"label": label, "due": time.time() + seconds, "total": seconds, "clock": clock,
                         "say": None if callable(say) else say, "kind": kind, "wake": wake}
    clock.start()
    _keep_timers()


def _keep_timers() -> None:
    """Write the running timers down, so they carry on after a restart."""
    data = load()
    data["timers"] = [{k: v for k, v in t.items() if k != "clock"} for t in list(_timers.values())]
    save(data)


def restore_timers() -> None:
    for item in load().get("timers", []):
        left = item.get("due", 0) - time.time()
        if left < -86400:
            continue  # too old to matter
        wait = max(5, int(left))  # one that ran out while he was off rings straight away
        if item.get("every"):
            add_repeating(item["every"], item["task"], wait)
        else:
            add_timer(wait, item["label"], item.get("say") or f"Your {item['label']} is done.", item.get("kind", "alert"), item.get("wake"))


def timers() -> list[dict]:
    return sorted(({"label": t["label"], "left": max(0, int(t["due"] - time.time())), "total": t["total"]}
                   for t in list(_timers.values())), key=lambda t: t["left"])


def cancel_timers() -> int:
    count = len(_timers)
    for timer in list(_timers.values()):
        timer["clock"].cancel()
    _timers.clear()
    _keep_timers()
    return count


# ---------------------------------------------------------------- weather and news

_cache: dict[str, tuple[float, object]] = {}
SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "drizzling",
       53: "drizzling", 55: "drizzling", 61: "rainy", 63: "rainy", 65: "pouring", 66: "icy rain", 67: "icy rain",
       71: "snowing", 73: "snowing", 75: "snowing hard", 77: "snowing", 80: "showery", 81: "showery",
       82: "stormy", 85: "snow showers", 86: "snow showers", 95: "thundery", 96: "thundery", 99: "thundery"}


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "JARVIS"})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - fixed https URLs
        return response.read(2_000_000)


_misses: dict[str, int] = {}  # failures in a row, so a struggling service is asked less and less often


def _cached(key: str, age: float, fetch):
    found = _cache.get(key)
    if found and time.time() - found[0] < age:
        return found[1]
    try:
        value = fetch()
    except Exception as err:  # noqa: BLE001 - weather and news are extras, never crash for them
        misses = _misses.get(key, 0) + 1
        _misses[key] = misses
        if misses <= 2 or misses % 10 == 0:
            pc_control._log(f"Couldn't update {key.split(':')[0]}: {err!r}")
        wait = min(1800, 60 * 2 ** (misses - 1))  # a minute, then two, four... never more than half an hour
        _cache[key] = (time.time() - age + wait, found[1] if found else None)
        return found[1] if found else None
    _misses.pop(key, None)
    _cache[key] = (time.time(), value)
    return value


def weather(city: str) -> dict | None:
    def fetch():
        name, _, region = city.partition(" in ")
        query = urllib.parse.urlencode({"name": name.strip(), "count": 10})
        places = json.loads(_get(f"https://geocoding-api.open-meteo.com/v1/search?{query}")).get("results") or []
        words = name.split()
        cut = len(words) - 1
        while not places and cut >= 1 and not region:
            # "springfield illinois", "salt lake city utah": try fewer words, the rest being where it is
            query = urllib.parse.urlencode({"name": " ".join(words[:cut]), "count": 10})
            places = json.loads(_get(f"https://geocoding-api.open-meteo.com/v1/search?{query}")).get("results") or []
            if places:
                rest = words[cut:]
                region = {"fl": "florida", "ca": "california", "ny": "new york", "tx": "texas", "ga": "georgia"}.get(rest[-1], rest[-1])
            cut -= 1
        if not places:
            return None
        place = next((p for p in places if region and region in str(p.get("admin1", "")).lower()), places[0])
        query = urllib.parse.urlencode({
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 1,
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "temperature_unit": "fahrenheit", "wind_speed_unit": "mph"})
        data = json.loads(_get(f"https://api.open-meteo.com/v1/forecast?{query}"))
        now, day = data["current"], data["daily"]
        return {"city": place["name"], "temp": round(now["temperature_2m"]), "sky": SKY.get(now["weather_code"], "mixed"),
                "wind": round(now["wind_speed_10m"]), "high": round(day["temperature_2m_max"][0]),
                "low": round(day["temperature_2m_min"][0]), "rain": day["precipitation_probability_max"][0] or 0}
    return _cached(f"weather:{city}", 600, fetch) if city else None


def weather_words(city: str) -> str:
    if not city:
        return "Tell me your city first, {you}. Say: set my city to, and then its name."
    w = weather(city)
    if not w:
        return f"I couldn't get the weather for {city}, {{you}}."
    return (f"It's {w['temp']} degrees and {w['sky']} in {w['city']}, {{you}}, with a high of {w['high']}, "
            f"a low of {w['low']} and a {w['rain']} percent chance of rain.")


def news() -> list[str]:
    def fetch():
        items = ET.fromstring(_get(NEWS_URL)).findall("./channel/item/title")
        return [i.text.strip() for i in items[:8] if i.text]
    return _cached("news", 900, fetch) or []


# ---------------------------------------------------------------- how the PC is doing

_cpu_last: tuple[int, int] | None = None
_cpu_percent = 0
_gpu: tuple[float, dict | None] = (0, None)


class _Memory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in
        ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended")]


def system_stats() -> dict:
    global _cpu_last, _cpu_percent, _gpu
    stats = {"cpu": 0, "ram": 0, "ram_gb": 0, "disk": 0, "disk_free": 0, "gpu": None, "gpu_temp": None, "uptime": 0}
    disk = shutil.disk_usage(Path.home().anchor or "/")
    stats["disk"], stats["disk_free"] = round(100 * disk.used / disk.total), round(disk.free / 1e9)
    if sys.platform == "darwin":
        stats.update(mac.stats())
        return stats
    if not WINDOWS:
        return stats
    kernel = ctypes.windll.kernel32
    idle, system, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
    kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(system), ctypes.byref(user))
    now = (idle.value, system.value + user.value)
    if _cpu_last and now[1] - _cpu_last[1] > 5_000_000:
        _cpu_percent = max(0, min(100, round(100 * (1 - (now[0] - _cpu_last[0]) / (now[1] - _cpu_last[1])))))
        _cpu_last = now
    elif not _cpu_last:
        _cpu_last = now
    memory = _Memory(size=ctypes.sizeof(_Memory))
    kernel.GlobalMemoryStatusEx(ctypes.byref(memory))
    kernel.GetTickCount64.restype = ctypes.c_ulonglong
    stats.update(cpu=_cpu_percent, ram=memory.load, ram_gb=round(memory.total / 2**30),
                 uptime=int(kernel.GetTickCount64() / 1000))
    if time.time() - _gpu[0] > 4:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW, check=True,
                stdin=subprocess.DEVNULL).stdout
            use, temp = (int(x) for x in out.splitlines()[0].split(","))
            _gpu = (time.time(), {"gpu": use, "gpu_temp": temp})
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            _gpu = (time.time() + 60, None)
    stats.update(_gpu[1] or {})
    return stats


def system_words() -> str:
    system_stats()
    time.sleep(0.6)
    s = system_stats()
    gpu = ""
    if s["gpu"] is not None:
        warm = f" at {s['gpu_temp']} degrees Celsius" if s.get("gpu_temp") is not None else ""
        gpu = f" Graphics {s['gpu']} percent{warm}."
    battery = f" Battery {s['battery']} percent, {s.get('power', '')}." if s.get("battery") is not None else ""
    up = f" Switched on for {spoken_time(s['uptime'] // 60 * 60)}." if s.get("uptime", 0) >= 60 else ""
    return (f"Processor at {s['cpu']} percent and memory at {s['ram']} percent, {{you}}.{gpu} "
            f"{s['disk_free']} gigabytes free on the main drive.{battery}{up}")


# ---------------------------------------------------------------- countdowns, briefing, files

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]


def parse_date(text: str) -> dt.date | None:
    text = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", text).replace(" the ", " ").replace(" of ", " ")
    month = r"(" + "|".join(MONTHS) + r")"
    found = re.fullmatch(rf"{month} (\d{{1,2}})(?: (\d{{4}}))?", text)
    if found:
        name, day, year = found.groups()
    else:
        found = re.fullmatch(rf"(?:the )?(\d{{1,2}}) {month}(?: (\d{{4}}))?", text)
        if not found:
            return None
        day, name, year = found.groups()
    today = dt.date.today()
    try:
        date = dt.date(int(year or today.year), MONTHS.index(name) + 1, int(day))
        return date.replace(year=date.year + 1) if not year and date < today else date
    except ValueError:
        return None


def countdowns() -> list[dict]:
    today = dt.date.today()
    found = [{"name": c["name"], "days": (dt.date.fromisoformat(c["date"]) - today).days} for c in load()["countdowns"]]
    christmas = dt.date(today.year, 12, 25)
    if christmas < today:
        christmas = christmas.replace(year=today.year + 1)
    if not any(c["name"] == "christmas" for c in found):
        found.append({"name": "christmas", "days": (christmas - today).days})
    return sorted((c for c in found if c["days"] >= 0), key=lambda c: c["days"])


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


_woke = [0.0]  # when the last wake-up went off, so "snooze" knows there's one to snooze
today_reminders = lambda: []  # noqa: E731 - jarvis.py fills this in: today's reminders, [(time, task)]


def next_wake(hour: int, minute: int, repeat: str = "", now: dt.datetime | None = None) -> dt.datetime:
    now = now or dt.datetime.now()
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    while due <= now or (repeat == "weekdays" and due.weekday() >= 5):
        due += dt.timedelta(days=1)
    return due


homework_soon = lambda: None  # noqa: E731 - jarvis.py: what's due for school today and tomorrow, if it's connected


def _school_words() -> str:
    try:
        found = homework_soon()
    except Exception:  # noqa: BLE001 - the briefing goes ahead without it
        return ""
    return f"For school, {found[0].lower()}{found[1:]}" if found and found[0].isdigit() else ""


def morning() -> dict:
    """The wake-up briefing: the words he says, and what the wake-up screen shows."""
    you, now, data = _you(), dt.datetime.now(), load()
    hello = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
    card = {"hello": f"{hello}, {you}", "time": now.strftime("%I:%M").lstrip("0"), "half": now.strftime("%p"),
            "date": now.strftime("%A, %B ") + str(now.day), "weather": None, "today": [], "todos": data["todos"][:4],
            "headline": "", "countdown": ""}
    words = [f"{hello}, {you}. It's {now.strftime('%I:%M %p').lstrip('0')} on {card['date']}. Time to get up."]
    try:
        w = weather(data["city"])
    except Exception:  # noqa: BLE001 - the briefing still goes ahead without it
        w = None
    if w:
        card["weather"] = w
        coat = (" Take a coat." if w["low"] < 45 else "") + (" Grab an umbrella too." if w["rain"] >= 50 else "")
        words.append(f"Outside it's {w['temp']} degrees and {w['sky']}, heading for {w['high']}.{coat}")
    try:
        card["today"] = [{"when": when, "text": task} for when, task in today_reminders()][:5]
    except Exception:  # noqa: BLE001
        pass
    if card["today"]:
        first = card["today"][0]
        more = f", and {_count(len(card['today']) - 1, 'more thing')} after that" if len(card["today"]) > 1 else ""
        words.append(f"Today you've got {first['text']} at {first['when']}{more}.")
    else:
        words.append("Nothing on the schedule today, so it's yours to fill.")
    school = _school_words()
    if school:
        words.append(school)
    if card["todos"]:
        words.append(f"On your list: {card['todos'][0]}" + (f", and {_count(len(data['todos']) - 1, 'other')}." if len(data["todos"]) > 1 else "."))
    upcoming = countdowns()
    if upcoming and upcoming[0]["days"] <= 45:
        first = upcoming[0]
        card["countdown"] = f"{first['name'].title()} · {'today' if first['days'] == 0 else _count(first['days'], 'day')}"
        words.append(f"{first['name'].title()} is today." if first["days"] == 0 else f"{_count(first['days'], 'day')} until {first['name'].title()}.")
    try:
        top = news()[:1]
    except Exception:  # noqa: BLE001
        top = []
    if top:
        card["headline"] = re.sub(r" - [^-]+$", "", top[0])
        words.append(f"In the news: {card['headline']}.")
    words.append(phrasing.pick(["Up you get. I'll have everything ready.", "Let's make it a good one.", "Stretch first, phone second.",
                                "Breakfast is calling. I'd answer.", "Today looks like a good day to build something."]))
    card["say"] = " ".join(words)
    return card


def briefing(opening: str) -> str:
    now = time.localtime()
    data = load()
    parts = [opening, f"It's {time.strftime('%I:%M %p', now).lstrip('0')} on {time.strftime('%A, %B', now)} {now.tm_mday}."]
    w = weather(data["city"])
    if w:
        parts.append(f"It's {w['temp']} degrees and {w['sky']} in {w['city']}.")
    school = _school_words()
    if school:
        parts.append(school)
    if data["todos"]:
        parts.append(f"You have {_count(len(data['todos']), 'thing')} on your list. First up: {data['todos'][0]}.")
    upcoming = countdowns()
    if upcoming:
        first = upcoming[0]
        name, days = first["name"].title(), _count(first["days"], "day")
        if first["days"] == 0:
            parts.append(f"{name} is today.")
        elif first["days"] <= 45:
            parts.append(phrasing.pick([f"{days} until {name}.", f"{name} is {days} away.", f"Only {days} left before {name}.",
                                        f"The countdown to {name} stands at {days}."]))
    parts.append(phrasing.pick(["All systems are online.", "Everything is running smoothly.", "I'm ready when you are.",
                                "What shall we do first?", "All lights are green.", "Your move.", "Let's make it a good one."]))
    return " ".join(parts)


def find_file(name: str) -> str:
    words = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w]
    matches, seen = [], 0
    roots = [Path.home() / f for f in ("Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")]
    roots += [Path.home() / "OneDrive" / f for f in ("Desktop", "Documents", "Pictures")]
    for root in roots:
        for folder, folders, files in os.walk(root):
            if len(Path(folder).relative_to(root).parts) >= 3:
                folders.clear()
            folders[:] = [f for f in folders if not f.startswith(".") and f != "node_modules"]
            seen += len(files)
            matches += [Path(folder) / f for f in files if words and all(w in f.lower() for w in words)]
            if seen > 40000:
                break
    if not matches:
        return f"I couldn't find a file called {name}, {{you}}."
    newest = max(matches, key=lambda p: p.stat().st_mtime if p.exists() else 0)
    if pc_control.DRY_RUN:
        pc_control._log(f"(would show) {newest}")
    else:
        # shows it, never runs it
        subprocess.Popen(["explorer.exe", "/select,", str(newest)] if WINDOWS else ["open", "-R", str(newest)])
    extra = f" I found {len(matches)}, this is the newest." if len(matches) > 1 else ""
    return f"Here is {newest.name}, {{you}}.{extra}"


# ---------------------------------------------------------------- everyday helpers

_stopwatch: float | None = None
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
             ast.USub: operator.neg}


def calculate(words: str) -> float | None:
    """Work out spoken sums such as '15 percent of 80' or '12 times 8 plus 4'. Anything else gives None."""
    sum_ = f" {words} "
    for spoken, symbol in (("multiplied by", "*"), ("divided by", "/"), ("percent of", "/100*"), ("% of", "/100*"),
                           ("times", "*"), ("plus", "+"), ("minus", "-"), (" over ", "/"), (" x ", "*"),
                           ("×", "*"), ("÷", "/"), ("squared", "*_")):
        sum_ = sum_.replace(spoken, f" {symbol} ")
    sum_ = re.sub(r"(\d+(?:\.\d+)?)\s*\*\s*_", r"(\1*\1)", sum_).strip()
    if not re.fullmatch(r"[\d\s.+\-*/()]{3,80}", sum_) or not re.search(r"\d\s*\)?\s*[+\-*/]", sum_):
        return None

    def value(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](value(node.operand))
        raise ValueError("not a sum")
    try:
        return value(ast.parse(sum_, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
        return None


def add_repeating(seconds: int, task: str, first: int | None = None) -> None:
    timer_id = next(_timer_ids)

    def ring() -> None:
        _timers.pop(timer_id, None)
        events.push({"type": "alert", "text": f"Reminder, {_you()}: {task}."}, keep=600)
        show_screen()
        ring_phone(f"Reminder: {task}.")
        add_repeating(seconds, task)

    wait = first or seconds
    clock = threading.Timer(wait, ring)
    clock.daemon = True
    _timers[timer_id] = {"label": f"{task} (repeats)", "due": time.time() + wait, "total": seconds, "clock": clock,
                         "every": seconds, "task": task}
    clock.start()
    _keep_timers()


# ---------------------------------------------------------------- spoken commands

HOMECOMINGS = ["Welcome home, {you}.", "Welcome back, {you}.", "Good to have you home, {you}."]
GREETINGS = ["Yes, {you}?", "At your service, {you}.", "Ready when you are, {you}.", "Listening, {you}.",
             "Go ahead, {you}.", "I'm here, {you}.", "What do you need, {you}?"]
_recent: list[str] = []


def fresh(choices: list[str]) -> str:
    """A greeting that hasn't been used lately, sometimes one that fits the time of day."""
    pool = [c for c in choices if c not in _recent] or choices
    pick = random.choice(pool)
    _recent.append(pick)
    del _recent[:-8]
    return pick

def homecomings() -> list[str]:
    """What he says when you come home: your own line if you gave him one."""
    mine = load().get("greeting")
    return [mine] if mine else HOMECOMINGS


def clean(text: str) -> str:
    said = text.lower().replace("’", "'").replace(",", " ")
    said = " ".join(said.split()).strip(" .!?")
    said = re.sub(r"^(?:(?:hey|hi|ok|okay|yo) )?(?:jarvis )?(?:(?:can|could|would|will) you )?(?:please )?", "", said)
    # "um, okay, so ..." isn't part of the request
    said = re.sub(r"^(?:(?:um+|uh+|erm?|okay|ok|so|well|alright|all right|hey|yeah|now|and|jarvis)\b[ .]*)+(?=[a-z0-9])", "", said)
    said = re.sub(r"^(?:(?:can|could|would|will) you )?(?:please )?", "", said)
    return re.sub(r"(?: (?:please|for me|jarvis|um|uh))+$", "", said).strip(" .!?")


def handle(text: str) -> str | dict | None:
    """Do an everyday skill. Returns words to say (or words plus a screen effect), or None."""
    said = clean(text)
    full = " ".join(text.lower().replace("’", "'").replace(",", " ").split()).strip(" .!?")

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    # waking, sleeping, stopping
    if re.fullmatch(r"(?:(?:hey |ok )?jarvis )?(?:wake up )?dadd?y(?:'?s| is) (?:home|back)(?: jarvis)?", full):
        return {"reply": fresh(homecomings()), "effect": "boot"}  # short and clean: "brief me" gives the day
    if (re.match(r"(?:(?:hey|ok|okay|yo|jarvis) )*(?:wake ?up|wakey)\b", full) and re.search(r"\b(?:dad|dads|dad's|daddy|daddy's|daddys|daddies|home)\b", full)
            and len(full.split()) <= 8):
        return {"reply": fresh(homecomings()), "effect": "boot"}
    if re.fullmatch(r"(?:(?:hey|ok|okay|yo|jarvis) )*(?:wake ?up|wakey|rise and shine|time to wake up)"
                    r"(?: (?:wake ?up|wakey|up|buddy|please|now|jarvis|sir|sleepy ?head))*", full):
        return {"reply": fresh(homecomings()), "effect": "boot"}  # every wake-up works like "daddy's home"
    if re.fullmatch(r"(?:hey |ok |okay )?jarvis", full):
        return {"reply": fresh(GREETINGS), "effect": "boot"}
    # "sleep", "thank you, good sleep", "now go to sleep" (heard as "no good to sleep"): all missed in real use
    if match(r"(?:(?:thank you|thanks|okay|ok|now|no|alright|all right|great|cool|good|jarvis) )*(?:time to |please )?"
             r"(?:(?:you can )?go(?:od)? (?:back )?to sleep|go sleep|(?:go )?sleep(?: now| mode)?|take a nap|nap time|good ?night|night night|"
             r"nighty night|good sleep|sleep well|goodbye|good bye|bye(?: bye)?|see (?:you|ya) later|that'?s all(?: for now)?|"
             r"that is all|dismissed|stand down)(?: jarvis)?(?: now)?"):
        return {"reply": "Standing by, {you}.", "effect": "sleep"}
    if match(r"stop|stop talking|be quiet|quiet|shut up|never ?mind|cancel"):
        return {"reply": "Of course.", "effect": "quiet"}
    # (on the whole sentence too, because tidying it up drops a "jarvis" at the end)
    if match(r"(?:shut (?:yourself )?down|turn yourself off|power (?:yourself )?down|(?:close|quit) yourself|close the app)"
             r"(?: completely| fully| all the way)?") or re.fullmatch(
            r"(?:(?:hey|ok|okay) )?(?:jarvis )?(?:(?:can|could|will) you )?(?:please )?(?:close|quit|exit|kill|turn off|shut down|"
            r"shut off|power down) (?:the )?jarvis(?: app)?(?: completely| fully| all the way)?(?: now)?(?: please)?", full):
        return {"reply": "Closing now. Open the JARVIS icon when you want me. Goodbye, {you}.", "effect": "off"}

    if match(r"good (?:morning|afternoon|evening)|brief me|(?:give me )?(?:my |the )?(?:daily )?briefing|what'?s my day(?: like)?"):
        hour = time.localtime().tm_hour
        part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        return briefing(f"Good {part}, {{you}}.")

    found = (match(r"(?:turn )?(?:the )?clap(?:ping)?(?: wake)? (on|off)") or match(r"turn (on|off) (?:the )?clap(?:ping)?(?: wake)?"))
    if found:
        data = load()
        data["clap"] = found.group(1) == "on"
        save(data)
        return "Clap twice and I'll wake, {you}." if data["clap"] else "I'll ignore clapping, {you}."

    # timers, reminders, alarms
    found = match(rf"remind me (?:to )?(.+?) every ({DURATION})")
    if found:
        seconds = seconds_in(found.group(2))
        if 30 <= seconds <= 86400:
            add_repeating(seconds, found.group(1))
            return f"Every {spoken_time(seconds)} I'll remind you to {found.group(1)}, {{you}}."
    found = (match(rf"(?:set |start )?(?:a |an )?timer (?:for )?({DURATION})")
             or match(rf"(?:set |start )?(?:a |an )?({DURATION}) timer"))
    if found:
        seconds = seconds_in(found.group(1))
        if 0 < seconds <= 86400:
            add_timer(seconds, "Timer", f"Your {spoken_time(seconds)} timer is done, {_you()}.")
            return f"Timer set for {spoken_time(seconds)}, {{you}}."
    found = match(rf"remind me (?:to )?(.+?) in ({DURATION})")
    swapped = match(rf"remind me in ({DURATION}) (?:to )?(.+)")
    if found or swapped:
        task, length = found.groups() if found else (swapped.group(2), swapped.group(1))
        seconds = seconds_in(length)
        if 0 < seconds <= 86400:
            add_timer(seconds, task, f"Reminder, {_you()}: {task}.")
            return f"I'll remind you to {task} in {spoken_time(seconds)}, {{you}}."
    found = match(r"(?:(?:please |can you )?wake me(?: up)?|set (?:a |my )?wake ?up(?: alarm)?(?: for)?|set (?:an |a |my )?(?:morning )?alarm(?: for)?)(?: at)? "
                  r"(\d{1,2})(?:[: ](\d{2}))? ?(a\.?m\.?|p\.?m\.?|in the morning|o'?clock)?(?: (?:tomorrow|tomorrow morning))?"
                  r"(?: ?(every ?day|every morning|daily|each morning|on weekdays|every weekday|on school days|weekdays|school days))?(?: and brief me| with (?:a |my )?briefing)?")
    if found and (said.startswith(("wake", "please wake", "can you wake", "set a wake", "set my wake", "set wake")) or found.group(4) or "morning" in said):
        hour, minute = int(found.group(1)), int(found.group(2) or 0)
        half = (found.group(3) or "")[:1]
        if hour < 24 and minute < 60:
            if half in ("a", "p"):
                hour = hour % 12 + (12 if half == "p" else 0)
            repeat = "" if not found.group(4) else "weekdays" if re.search(r"week|school", found.group(4)) else "daily"
            due = next_wake(hour, minute, repeat)
            label = due.strftime("%I:%M %p").lstrip("0")
            add_timer(int((due - dt.datetime.now()).total_seconds()), f"Wake up {label}", "", "morning", {"at": [hour, minute], "repeat": repeat})
            often = {"daily": " every morning", "weekdays": " every weekday"}.get(repeat, " " + ("tomorrow" if due.date() != dt.date.today() else "today"))
            return {"reply": f"Wake-up set for {label}{often}, {{you}}. I'll talk you through your day when I wake you. Keep the computer on so I can.",
                    "effect": "scan"}
    if match(r"(?:test|try|show me|run|preview)(?: my| the)? (?:wake ?up|morning)(?: alarm| briefing| routine| screen)?|wake me up now"):
        card = morning()
        _woke[0] = time.time()
        return {"reply": card["say"], "morning": card, "effect": "wake"}
    snooze = match(r"(?:snooze|hit snooze|(?:just )?(?P<n>\d{1,2}|five|ten|two|three) more minutes?|let me sleep(?: a bit)?(?: longer| more)?|not yet|i'?m (?:so )?tired)(?: please)?")
    if snooze and time.time() - _woke[0] < 1800:
        words = {"two": 2, "three": 3, "five": 5, "ten": 10}
        n = snooze.group("n")
        minutes = min(30, max(1, int(n) if n and n.isdigit() else words.get(n or "", 9)))
        add_timer(minutes * 60, f"Snooze {minutes} min", "", "morning", {"at": [dt.datetime.now().hour, dt.datetime.now().minute], "repeat": ""})
        _woke[0] = 0.0
        return {"reply": phrasing.pick([f"Fine. {minutes} more minutes, {{you}}. I'll be back.", f"Snoozing for {minutes} minutes, {{you}}. I won't forget.",
                                        f"{minutes} minutes. Not a second more, {{you}}."]), "effect": "sleep"}
    found = (match(r"(?:set (?:an )?alarm (?:for )?|wake me (?:up )?at )(\d{1,2})(?:[: ](\d{2}))? ?(a\.?m\.?|p\.?m\.?)?"))
    if found:
        hour, minute, half = int(found.group(1)), int(found.group(2) or 0), (found.group(3) or "")[:1]
        if hour < 24 and minute < 60:
            if half:
                hour = hour % 12 + (12 if half == "p" else 0)
            now = dt.datetime.now()
            due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            step = dt.timedelta(hours=12 if not half and hour <= 12 else 24)
            while due <= now:
                due += step
            label = due.strftime("%I:%M %p").lstrip("0")
            words = f"It's {label}, {_you()}. This is your alarm."
            if said.startswith("wake me"):  # a proper good morning, worked out when it rings
                you = _you()

                def words() -> str:
                    return briefing(f"Good morning, {you}. Time to get up.").replace("{you}", you) + " " + phrasing.pick(
                        ["Here's a thought to start on: small steps still count.", "Stretch first, phone second.",
                         "Today looks like a good day to build something.", "Breakfast is calling. I'd answer."])
            add_timer(int((due - now).total_seconds()), f"Alarm {label}", words)
            extra = " I'll brief you on the day when I wake you." if callable(words) else ""
            return f"Alarm set for {label}, {{you}}.{extra} Keep the computer awake so I can ring it."
    if match(r"(?:cancel|stop|clear|delete) (?:all )?(?:my |the )?(?:timers?|alarms?|reminders?)"):
        count = cancel_timers()
        return f"Cancelled {_count(count, 'timer')}, {{you}}." if count else "There's nothing running, {you}."
    if match(r"(?:how long (?:is )?left(?: on (?:my |the )?timer)?|check (?:my |the )?timers?|what timers (?:are running|do i have))"):
        running = timers()
        if not running:
            return "There's nothing running, {you}."
        return " ".join(f"{t['label']}: {spoken_time(t['left'])} left." for t in running[:3])

    # to-do list
    found = (match(r"add (.+?) to (?:my |the )?(?:to ?do |mission )?list") or match(r"(?:new )?(?:to ?do|task|goal)[: ] ?(.+)")
             or match(r"(?:set a goal|my goal is) (?:to )?(.+)"))
    if found:
        data = load()
        data["todos"] = (data["todos"] + [found.group(1)])[-30:]
        save(data)
        return f"Added to your list, {{you}}: {found.group(1)}."
    if match(r"(?:what'?s on|read|show) (?:me )?(?:my |the )?(?:to ?do |mission )?list|what do i (?:have|need) to do"):
        items = load()["todos"]
        return f"You have: {'; '.join(items)}." if items else "Your list is empty, {you}."
    if match(r"clear (?:my |the )?(?:to ?do |mission )?list"):
        data = load()
        data["todos"] = []
        save(data)
        return "List cleared, {you}."
    removing = match(r"(?:remove|delete|cross off|check off|tick off) (.+?) (?:from|off) (?:my |the )?(?:to ?do |mission )?list")
    finished = match(r"i (?:finished|completed|did) (.+)") or match(r"mark (.+?) (?:as )?done")
    if removing or finished:
        data = load()
        wanted = re.sub(r"^(?:my|the|that|this) ", "", (removing or finished).group(1))
        hit = None
        if len(wanted) >= 3 and wanted not in ("that", "this", "all", "not"):  # "i did it" mustn't delete anything
            hit = next((t for t in data["todos"] if re.search(rf"\b{re.escape(wanted)}\b", t)), None)
        if hit:
            data["todos"].remove(hit)
            save(data)
            return f"Done and dusted, {{you}}: {hit}."
        if removing:
            return f"I couldn't find {wanted} on your list, {{you}}."

    # notes and memory
    found = match(r"(?:take|make|write|save) (?:a )?note(?: that| saying)?[: ] ?(.+)") or match(r"note that (.+)")
    if found:
        data = load()
        data["notes"] = (data["notes"] + [{"when": time.strftime("%b %d"), "text": found.group(1)}])[-50:]
        save(data)
        return "Noted, {you}."
    if match(r"(?:read|show)(?: me)? (?:my )?notes"):
        notes = load()["notes"]
        return " ".join(f"{n['when']}: {n['text']}." for n in notes[-5:]) if notes else "You have no notes yet, {you}."
    found = match(r"remember to (.+)")
    if found:
        return handle(f"add {found.group(1)} to my list")
    found = match(r"remember (?:that )?(.+)")
    if found:
        data = load()
        data["memory"] = (data["memory"] + [found.group(1)])[-40:]
        save(data)
        return "I'll remember that, {you}."
    if match(r"what do you (?:remember|know)(?: about me)?"):
        facts = load()["memory"]
        return f"You told me: {'; '.join(facts)}." if facts else "You haven't asked me to remember anything yet, {you}."
    if match(r"forget everything(?: (?:about me|you know))?|clear your memory"):
        data = load()
        data["memory"] = []
        save(data)
        return "Memory wiped, {you}."

    # countdowns
    found = (match(r"(?:add|set|start|make) (?:a )?count ?down (?:to|for) (.+?) on (.+)")
             or match(r"count ?down to (.+?) on (.+)"))
    if found:
        date = parse_date(found.group(2))
        if not date:
            return "Give me the date like June 8, {you}."
        data = load()
        data["countdowns"] = [c for c in data["countdowns"] if c["name"] != found.group(1)][-9:]
        data["countdowns"].append({"name": found.group(1), "date": date.isoformat()})
        save(data)
        return f"Counting down. {_count((date - dt.date.today()).days, 'day')} until {found.group(1)}, {{you}}."
    data = load()
    told = dates.answer(said, data["countdowns"], data["memory"])
    if told:
        return told

    # weather and news
    found = match(r"(?:set my (?:city|town|location) to|my (?:city|town) is) (.+)")
    if found:
        data = load()
        data["city"] = found.group(1)
        save(data)
        return f"City saved. {weather_words(found.group(1))}"
    found = match(r"(?:what'?s|how'?s|check|tell me)?(?: ?the)? ?weather(?: like)?(?: today| right now| outside)?(?: (?:in|for) (.+))?")
    if found:
        return weather_words(found.group(1) or load()["city"])
    if match(r"(?:(?:what'?s|read|tell me) (?:me )?(?:the )?)?(?:latest )?(?:news|headlines)(?: today)?"):
        headlines = news()
        return f"Top headlines, {{you}}. {'. '.join(headlines[:3])}." if headlines else "I can't reach the news, {you}."

    if match(r"(?:are )?you (?:there|awake|up|listening)|are you there(?: jarvis)?|can you hear me|(?:you )?still there"):
        return "Right here, {you}."
    if match(r"(?:thanks?|thank you)(?: (?:so much|very much|a lot|jarvis|buddy|man|bro))*"):
        return "Always a pleasure, {you}."

    # the PC itself
    general = re.search(r"\b(?:an?|best|buy|price|cost|new|difference|explain|mean)\b", said)
    if match(r"(?:system|pc|computer|mac) (?:status|report|check|stats)|how(?:'s| is) (?:my|the) (?:pc|computer|system|mac|laptop)(?: doing)?|run (?:a )?diagnostics?") or not general and match(
            r"(?:(?:what(?:'s| is| are)|how(?:'s| is| much| hot| full| long)|check|show(?: me)?|read|tell me|see|get)\b.*)?"
            r"\b(?:cpu|processor|ram|memory usage|gpu|graphics card|disk space|storage|battery|up ?time|"
            r"system (?:metrics|stats|info|usage)|metrics)\b.*"):
        if "battery" in said and system_stats().get("battery") is None:
            return "This computer has no battery, {you}. It runs straight off the wall."
        return {"reply": system_words(), "effect": "scan"}
    if match(r"show (?:me )?(?:my |the )?desktop|minimi[sz]e (?:everything|all(?: windows)?)|hide everything"):
        pc_control._combo(0x5B, 0x44)
        return "Desktop, {you}."
    if match(r"switch (?:windows?|tabs? over)|alt tab"):
        pc_control._combo(0x12, 0x09)
        return "Switching, {you}."
    found = match(r"(?:find|locate|where(?:'s| is)) (?:my |the )?(?:file (?:called |named )?(.+)|(.+?) file)")
    if found:
        return find_file(found.group(1) or found.group(2))

    # school and everyday help
    found = match(r"(?:what(?:'s| is)|calculate|work out|how much is) (.+)")
    if found:
        result = calculate(found.group(1))
        if result is not None:
            return f"That's {round(result, 4):,g}, {{you}}." if abs(result) < 1e6 else f"That's {round(result, 2):,}, {{you}}."
    found = match(r"(?:how do (?:you|i) spell|spell) (.+)")
    if found:
        word = found.group(1)
        return f"{word.title()}: {', '.join(word.upper().replace(' ', ''))}."
    global _stopwatch
    if match(r"(?:start|begin) (?:a |the )?stop ?watch"):
        _stopwatch = time.time()
        return "Stopwatch running, {you}."
    if match(r"(?:stop|end|check) (?:the )?stop ?watch|how long (?:is )?(?:on )?the stop ?watch"):
        if _stopwatch is None:
            return "The stopwatch isn't running, {you}."
        elapsed = spoken_time(time.time() - _stopwatch)
        if elapsed == "no time":
            elapsed = "Less than a second"
        if not said.startswith(("how", "check")):
            _stopwatch = None
        return f"{elapsed}, {{you}}."

    # small fun
    if match(r"(?:flip|toss) (?:a )?coin"):
        return f"{random.choice(['Heads', 'Tails'])}, {{you}}."
    found = match(r"roll (?:a )?(?:die|dice|d(\d{1,3}))")
    if found:
        return f"You rolled a {random.randint(1, max(2, int(found.group(1) or 6)))}, {{you}}."
    if match(r"what(?:'s| is)? (?:the |today'?s )?date(?: today| is it)?|what day is it"):
        return time.strftime("It's %A, %B %d, {you}.").replace(" 0", " ")
    return None


reminder_list = lambda: []  # noqa: E731 - jarvis.py supplies the reminders for the mission list
full_screen = lambda: False  # noqa: E731 - jarvis.py supplies: is a game or video filling the screen?


def dashboard() -> dict:
    """Everything the screen's panels show."""
    data = load()
    counting = timers()[:6]  # only real timers count down; reminders sit in the mission list
    return {"system": system_stats(), "timers": counting, "todos": data["todos"][:8], "reminders": reminder_list(), "countdowns": countdowns()[:4],
            "weather": weather(data["city"]), "city": data["city"], "news": news(), "gaming": full_screen()}
