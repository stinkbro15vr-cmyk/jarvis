"""More of what JARVIS videos show off: lock-in mode, "are we dialed?", guard mode, places near you, crypto prices,
a sassy side, your own welcome line, a protection check, and window layouts you can save and bring back.
"""
from __future__ import annotations

import ctypes
import datetime
import json
import math
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from ctypes import wintypes

import pc_control
import reminders
import screens
import skills

MAC = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"


# ---------------------------------------------------------------- lock-in mode: a focus countdown with brown noise
_lock_in: dict = {}


def _minutes_today(data: dict) -> int:
    return int((data.get("locked") or {}).get(datetime.date.today().isoformat(), 0))


def _bank(seconds: float) -> int:
    """Add this session to today's total."""
    data = skills.load()
    total = _minutes_today(data) + round(seconds / 60)
    data["locked"] = {datetime.date.today().isoformat(): total}
    skills.save(data)
    return total


def _end_lock_in() -> float | None:
    """Stop the countdown. Returns how many seconds were done, or None if there wasn't one."""
    if not _lock_in:
        return None
    _lock_in["clock"].cancel()
    done = min(time.time() - _lock_in["since"], _lock_in["seconds"])
    _lock_in.clear()
    return done


def lock_in(seconds: int) -> dict:
    _end_lock_in()

    def finished() -> None:
        if not _lock_in:
            return
        _lock_in.clear()
        total = _bank(seconds)
        words = (f"Time's up, {skills._you()}. That's {skills.spoken_time(seconds)} locked in, and {total} minutes today. "
                 "Take a break, you earned it.")
        skills.events.push({"type": "panel", "effect": "lock_off", "say": words, "workout": {"hide": True}}, keep=600)

    clock = threading.Timer(seconds, finished)
    clock.daemon = True
    _lock_in.update(clock=clock, since=time.time(), seconds=seconds)
    clock.start()
    return {"reply": f"Locking in for {skills.spoken_time(seconds)}, {{you}}. Distractions off. Say stop lock in if you need out.",
            "effect": "lock_on", "workout": {"move": "Locked in", "seconds": seconds, "next": "", "round": 0, "rounds": 0}}


def focus(said: str) -> dict | str | None:
    start = re.fullmatch(rf"(?:(?:i (?:need|want|have) to|i'?m (?:going to|gonna)|time to|let'?s|help me) )?lock(?:ed)?[ -]?in(?: mode)?"
                         rf"(?: for (?P<a>{skills.DURATION}))?|lock me in(?: for (?P<b>{skills.DURATION}))?|(?:start|activate|engage|"
                         rf"turn on|enter) (?:(?:a )?lock(?:ed)?[ -]?in|deep work)(?: mode| session)?(?: for (?P<c>{skills.DURATION}))?|"
                         r"deep work mode", said)
    if start:
        long = start.group("a") or start.group("b") or start.group("c")
        seconds = skills.seconds_in(long) if long else 25 * 60
        return lock_in(max(60, min(4 * 3600, seconds or 25 * 60)))
    if re.fullmatch(r"(?:stop|end|cancel|exit|quit|leave|finish|turn off) (?:the |my )?(?:lock(?:ed)?[ -]?in|deep work)(?: mode| session)?|"
                    r"lock(?:ed)?[ -]?in (?:mode )?off|i'?m done locking in|unlock me", said):
        done = _end_lock_in()
        if done is None:
            return "You're not locked in right now, {you}."
        total = _bank(done)
        return {"reply": f"Lock in over, {{you}}. {max(0, round(done / 60))} minutes this time, {total} today.",
                "effect": "lock_off", "workout": {"hide": True}}
    if re.fullmatch(r"how long (?:did i|have i) (?:been )?lock(?:ed)?[ -]?in(?:ed)?(?: for)?(?: today)?|(?:my )?lock[ -]?in (?:time|stats)", said):
        total = _minutes_today(skills.load())
        if _lock_in:
            left = _lock_in["seconds"] - (time.time() - _lock_in["since"])
            return f"{skills.spoken_time(max(1, round(left)))} left on this one, {{you}}, and {total} minutes banked today."
        return f"{total} minutes locked in today, {{you}}." if total else "None yet today, {you}. Say lock me in."
    return None


# ---------------------------------------------------------------- "are we dialed?"
def dialed() -> str:
    data = skills.load()
    now = datetime.datetime.now()
    parts = [f"Dialed in, {{you}}. It's {now.strftime('%I:%M %p').lstrip('0')} on {now.strftime('%A')}."]
    weather = skills.weather(data.get("city", ""))
    if weather:
        parts.append(f"{weather['temp']} degrees and {weather['sky']} outside.")
    today = [r for r in reminders.items() if str(r.get("due", "")).startswith(now.date().isoformat())]
    if today:
        parts.append(f"Next up: {today[0]['text']}." if len(today) == 1 else
                     f"{len(today)} reminders left today, starting with {today[0]['text']}.")
    elif data.get("todos"):
        parts.append(f"On your list: {data['todos'][0]}.")
    else:
        parts.append("Nothing on the schedule.")
    stats = skills.system_stats()
    if stats.get("battery") is not None:
        parts.append(f"Battery at {stats['battery']} percent.")
    parts.append("All systems green." if stats.get("cpu", 0) < 85 and stats.get("ram", 0) < 90
                 else "The computer's working hard, so maybe close a few things.")
    return " ".join(parts)


# ---------------------------------------------------------------- places near you (from the saved city's middle)
# what you might ask for: a map label ("amenity:fuel") finds every one nearby; plain words are searched by name
PLACES = {"pizza": "pizza", "pizza place": "pizza", "food": "amenity:restaurant", "something to eat": "amenity:restaurant",
          "restaurant": "amenity:restaurant", "fast food": "amenity:fast_food", "coffee": "amenity:cafe", "coffee shop": "amenity:cafe",
          "cafe": "amenity:cafe", "ice cream": "amenity:ice_cream", "burger": "burger", "taco": "tacos", "sushi": "sushi",
          "chinese food": "chinese", "bakery": "shop:bakery", "donut": "donut", "smoothie": "smoothie", "mcdonald's": "McDonald's",
          "starbucks": "Starbucks", "chick-fil-a": "Chick-fil-A", "gas": "amenity:fuel", "gas station": "amenity:fuel",
          "grocery store": "shop:supermarket", "supermarket": "shop:supermarket", "convenience store": "shop:convenience",
          "pharmacy": "amenity:pharmacy", "hospital": "amenity:hospital", "urgent care": "amenity:clinic", "park": "leisure:park",
          "playground": "leisure:playground", "skate park": "skate park", "gym": "leisure:fitness_centre", "library": "amenity:library",
          "movie theater": "amenity:cinema", "cinema": "amenity:cinema", "mall": "shop:mall", "bowling alley": "leisure:bowling_alley",
          "arcade": "leisure:amusement_arcade", "pet store": "shop:pet", "bank": "amenity:bank", "book store": "shop:books",
          "bookstore": "shop:books", "school": "amenity:school", "barber": "shop:hairdresser", "hotel": "tourism:hotel"}


def _miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a = (math.sin(math.radians(lat2 - lat1) / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 7918 * math.asin(math.sqrt(a))


def nearby(kind: str) -> dict | str:
    city = skills.load().get("city")
    if not city:
        return "Tell me your city first, {you}. Say: set my city to, and then its name."
    import extras  # noqa: PLC0415 - only needed here
    place = extras._place(city.partition(" in ")[0].strip())
    if not place:
        return f"I couldn't find {city} on the map, {{you}}."
    lat, lon = place["latitude"], place["longitude"]
    wanted = PLACES[kind]
    if ":" in wanted:
        url = "https://photon.komoot.io/reverse?" + urllib.parse.urlencode(
            {"lat": lat, "lon": lon, "osm_tag": wanted, "radius": 15, "limit": 15})
    else:
        url = "https://photon.komoot.io/api/?" + urllib.parse.urlencode(
            {"q": wanted, "lat": lat, "lon": lon, "limit": 15, "bbox": f"{lon - .16},{lat - .13},{lon + .16},{lat + .13}"})
    data = skills._cached(f"near:{kind}:{lat:.2f},{lon:.2f}", 900, lambda: json.loads(skills._get(url)))
    if data is None:
        return "The map isn't answering right now, {you}. Try again in a minute."
    found, seen = [], set()
    for item in data.get("features") or []:
        about = item.get("properties") or {}
        name, spot = about.get("name"), (item.get("geometry") or {}).get("coordinates")
        key = (str(name).lower(), about.get("street"))
        if not name or not spot or key in seen or about.get("osm_key") not in ("amenity", "shop", "leisure", "tourism"):
            continue
        seen.add(key)
        found.append((_miles(lat, lon, spot[1], spot[0]), name, about.get("street") or ""))
    found.sort()
    if not found:
        return f"I couldn't find any {kind} near the middle of {place['name']}, {{you}}."
    top = found[:6]
    first = top[0]
    more = _others(top)
    others = f" There's also {' and '.join(more)}." if more else ""
    lines = [f"{name} · {street + ' · ' if street else ''}{miles:.1f} mi" for miles, name, street in top]
    link = "https://www.google.com/maps/search/" + urllib.parse.quote(f"{kind} near {city}")
    return {"reply": f"The closest to the middle of {place['name']} is {first[1]}{' on ' + first[2] if first[2] else ''}, {{you}}.{others}",
            "panel": {"type": "info", "title": f"{kind.capitalize()} near {place['name']}", "lines": lines, "link": link}}


def _others(top: list) -> list[str]:
    """Up to two more names, each one different."""
    return list(dict.fromkeys(name for _, name, _ in top[1:] if name != top[0][1]))[:2]


def places(said: str) -> dict | str | None:
    found = (re.fullmatch(r"(?:(?:find|show|search for|look for|get|i want|i need)(?: me)? )?(?:a |an |some |the (?:nearest |closest )?)?"
                          r"(?P<what>.+?) (?:near me|nearby|near by|around me|close to me|around here|near here|close by)", said)
             or re.fullmatch(r"(?:where(?:'s| is| are)|find me|what(?:'s| is)) (?:the )?(?:nearest|closest) (?P<what>.+?)(?: (?:near me|to me))?", said)
             or re.fullmatch(r"(?:what|which|any) (?P<what>.+?) (?:are |is )?(?:near me|nearby|around here|around me)", said))
    if not found:
        return None
    what = found.group("what").strip()
    for guess in (what, what.removesuffix("s"), what.removesuffix("es"), re.sub(r"ies$", "y", what),
                  re.sub(r" (?:places?|spots?|shops?)$", "", what)):
        if guess in PLACES:
            return nearby(guess)
    return None  # something else "near me": the other skills or the brain can take it


# ---------------------------------------------------------------- crypto prices: just the numbers, never advice
COINS = {"bitcoin": "bitcoin", "btc": "bitcoin", "ethereum": "ethereum", "eth": "ethereum", "ether": "ethereum",
         "dogecoin": "dogecoin", "doge": "dogecoin", "doge coin": "dogecoin", "solana": "solana", "litecoin": "litecoin",
         "xrp": "ripple", "ripple": "ripple", "cardano": "cardano", "shiba inu": "shiba-inu", "bit coin": "bitcoin"}
COIN = "|".join(sorted(COINS, key=len, reverse=True))


def _money(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f} dollars"
    if value >= 1:
        return f"{value:,.2f} dollars"
    return f"{value * 100:.3g} cents"


def prices(coins: list[str]) -> str:
    url = "https://api.coingecko.com/api/v3/simple/price?" + urllib.parse.urlencode(
        {"ids": ",".join(coins), "vs_currencies": "usd", "include_24hr_change": "true"})
    data = skills._cached(f"coins:{','.join(coins)}", 60, lambda: json.loads(skills._get(url))) or {}
    said = []
    for coin in coins:
        about = data.get(coin) or {}
        if "usd" not in about:
            continue
        change = about.get("usd_24h_change")
        move = f", {'up' if change >= 0 else 'down'} {abs(change):.1f} percent today" if change is not None else ""
        said.append(f"{coin.replace('-', ' ').title()} is at {_money(about['usd'])}{move}")
    return f"{'. '.join(said)}, {{you}}." if said else "I couldn't get crypto prices just now, {you}."


def crypto(said: str) -> str | None:
    found = re.fullmatch(rf"(?:what(?:'s| is)|check|tell me|show me|how(?:'s| is))?(?: the)? ?(?:(?:current )?(?:price|value) of (?P<a>{COIN})|"
                         rf"(?P<b>{COIN}) (?:price|value|worth|at|doing)(?: at)?)(?: (?:right )?now| today)?|"
                         rf"how much is (?:a |one )?(?P<c>{COIN})(?: worth| going for)?(?: (?:right )?now| today)?|"
                         rf"how much does (?:a |one )?(?P<d>{COIN}) cost", said)
    if found:
        return prices([COINS[next(g for g in found.groups() if g)]])
    if re.fullmatch(r"(?:what(?:'s| is| are)|check|show me|tell me)?(?: the)? ?crypto(?:currency)?(?: prices?| market)?(?: (?:right )?now| today)?|"
                    r"how(?:'s| is) (?:the )?crypto(?: doing| market)?(?: today)?", said):
        return prices(["bitcoin", "ethereum", "dogecoin"])
    return None


# ---------------------------------------------------------------- personality and your own welcome line
SASS = ("Be openly sassy and a bit dramatic, like J.A.R.V.I.S. teasing Tony Stark: one playful jab in most replies, then do "
        "the helpful thing properly. Never be cruel, never mock looks, family or anything personal, and drop it at once if "
        "they seem upset. Keep it suitable for all ages.")


def persona() -> str:
    return SASS if skills.load().get("sass") else ""


def style(said: str, original: str) -> str | None:
    if re.fullmatch(r"(?:(?:be|get|start being|turn on|activate|enable)(?: more| really)? )?(?:sassy|snarky|snippy|savage|sass(?:y)?)(?: mode)?(?: on)?|"
                    r"sass mode(?: on)?", said):
        data = skills.load()
        data["sass"] = True
        skills.save(data)
        return random.choice(["Sass mode on. I've been holding this in for weeks, {you}.",
                              "Oh, finally. Permission to be honest. This will be fun, {you}."])
    if re.fullmatch(r"(?:be (?:nice|normal|polite|kind)(?: again| now)?|stop being (?:sassy|snarky|snippy|savage|mean|rude)|"
                    r"(?:turn off |stop |disable )?sass(?:y)?(?: mode)?(?: off)?|(?:turn off|stop|disable) (?:the )?(?:sass|sassy mode|savage mode))", said):
        if not re.search(r"be (?:nice|normal|polite|kind)|off|stop|disable", said):
            return None
        data = skills.load()
        data.pop("sass", None)
        skills.save(data)
        return "Back to my charming self, {you}."
    set_it = re.search(r"(?i)\b(?:(?:when(?:ever)? i (?:wake you(?: up)?|get home|come home),? say)|(?:(?:change|set|make) (?:your|my|the) "
                       r"(?:greeting|welcome(?: home)?(?: line| message)?) (?:to|say))|your (?:new )?(?:greeting|welcome) is)[:,]? +(.{2,60})$",
                       original.strip().rstrip(".!?"))
    if set_it:
        words = re.sub(r"[<>{}]", "", set_it.group(1)).strip(" \"'")
        if not words:
            return None
        words = words[:1].upper() + words[1:]
        data = skills.load()
        data["greeting"] = words
        skills.save(data)
        return f"Done, {{you}}. Next time you come home I'll say: {words}."
    if re.fullmatch(r"(?:reset|forget|delete|remove|clear) (?:your|my|the) (?:custom )?(?:greeting|welcome(?: home)?(?: line| message)?)|"
                    r"(?:use )?(?:your )?(?:normal|default) greetings?(?: again)?", said):
        data = skills.load()
        data.pop("greeting", None)
        skills.save(data)
        return "Back to my usual welcome, {you}."
    return None


# ---------------------------------------------------------------- is this computer protected? (looks, changes nothing)
WINDOWS_CHECK = ("$s = Get-MpComputerStatus; $off = @(Get-NetFirewallProfile | Where-Object { \"$($_.Enabled)\" -ne 'True' } | "
                 "ForEach-Object Name); @{av=$s.AntivirusEnabled; live=$s.RealTimeProtectionEnabled; age=$s.AntivirusSignatureAge; "
                 "scan=$s.QuickScanAge; off=$off} | ConvertTo-Json -Compress")


def _output(command: list[str]) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=30, check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def protection() -> tuple[list[str], list[str]]:
    """(good news, things to look at)."""
    good, bad = [], []
    if MAC:
        for name, command, on in (("Firewall", ["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"], "enabled"),
                                  ("Disk encryption", ["/usr/bin/fdesetup", "status"], "is on"),
                                  ("App checking", ["/usr/sbin/spctl", "--status"], "enabled")):
            out = _output(command).lower()
            if out:
                (good if on in out else bad).append(f"{name} is {'on' if on in out else 'off'}")
        return good, bad
    try:
        found = json.loads(_output(["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_CHECK]))
    except ValueError:
        return [], []
    (good if found.get("av") else bad).append("Windows antivirus is on" if found.get("av") else
                                              "Windows antivirus is off (another antivirus may be doing the job)")
    (good if found.get("live") else bad).append(f"Live protection is {'on' if found.get('live') else 'off'}")
    off = found.get("off") or []
    off = [off] if isinstance(off, str) else off
    (bad if off else good).append(f"Firewall is off for: {', '.join(off)}" if off else "Firewall is on")
    age = found.get("age")
    if isinstance(age, int):
        (good if age <= 7 else bad).append("Virus definitions are up to date" if age <= 7 else f"Virus definitions are {age} days old")
    scan = found.get("scan")
    if isinstance(scan, int) and 0 <= scan < 100000:
        words = f"Last quick scan was {'today' if scan == 0 else 'yesterday' if scan == 1 else f'{scan} days ago'}"
        (good if scan <= 14 else bad).append(words)
    return good, bad


def security() -> dict | str:
    good, bad = ([], []) if pc_control.DRY_RUN else protection()
    if pc_control.DRY_RUN:
        good = ["Antivirus is on", "Firewall is on"]
    if not good and not bad:
        return "I couldn't read the protection settings on this computer, {you}."
    reply = ("All shields are up, {you}. " + ", and ".join(g[:1].lower() + g[1:] for g in good[:3]).capitalize() + "."
             if not bad else f"{len(bad)} thing{'s' if len(bad) > 1 else ''} to look at, {{you}}: {'. '.join(bad)}. "
                             "Ask a grown-up to check it in the security settings.")
    return {"reply": reply, "effect": "scan",
            "panel": {"type": "info", "title": "Security check", "lines": [*(f"✓ {g}" for g in good), *(f"⚠ {b}" for b in bad),
                                                                           "This reads your protection settings. It isn't a virus scan."]}}


# ---------------------------------------------------------------- guard mode (the screen watches; nothing is sent anywhere)
def guard(said: str) -> dict | None:
    if re.fullmatch(r"(?:(?:activate|start|turn on|enter|enable|engage) )?(?:guard|sentry|intruder|watchdog) mode(?: on)?|"
                    r"guard (?:my |the )?(?:room|desk|stuff|computer|setup|things)(?: for me)?|(?:watch|protect) (?:my |the )(?:room|desk|stuff|setup|things)"
                    r"(?: for me)?(?: while i'?m (?:gone|away))?|keep watch(?: for me)?", said):
        return {"reply": "Guard mode arming, {you}. You have ten seconds to step away. Say stand down guard when you're back.",
                "effect": "guard_on"}
    if re.fullmatch(r"(?:stop|end|turn off|deactivate|cancel|disable|disarm|exit) (?:(?:the )?(?:guard|sentry|intruder|watchdog)(?: mode)?|guarding)|"
                    r"(?:guard|sentry|intruder|watchdog) mode off|(?:stand down|disarm) (?:the )?(?:guard|sentry)(?: mode)?|disarm|"
                    r"stop (?:guarding|watching(?: my (?:room|desk|stuff))?)|what did you see while i was (?:gone|away)", said):
        return {"reply": "Guard mode off, {you}.", "effect": "guard_off"}
    return None


# ---------------------------------------------------------------- window layouts (Windows)
class _Placement(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT), ("low", wintypes.POINT),
                ("high", wintypes.POINT), ("normal", wintypes.RECT)]


def open_windows() -> list[dict]:
    """The ordinary windows on screen right now, except JARVIS himself."""
    user, kernel, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    user.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(_Placement)]
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.IsZoomed.argtypes = [wintypes.HWND]
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    found: list[dict] = []

    def look(handle, _):
        title = ctypes.create_unicode_buffer(256)
        screens.user.GetWindowTextW(handle, title, 256)
        name = title.value
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(cloaked), 4)
        if (not screens.user.IsWindowVisible(handle) or not name or name == "Program Manager" or screens.is_jarvis(name)
                or cloaked.value or user.GetWindowLongW(handle, -20) & 0x80 or user.GetWindow(handle, 4)):
            return True
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        process = kernel.OpenProcess(0x1000, False, owner.value)
        app = ""
        if process:
            path, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
            if kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                app = path.value.rsplit("\\", 1)[-1].lower()
            kernel.CloseHandle(process)
        place = _Placement(length=ctypes.sizeof(_Placement))
        user.GetWindowPlacement(handle, ctypes.byref(place))
        box = wintypes.RECT()
        screens.user.GetWindowRect(handle, ctypes.byref(box))
        state = "min" if screens.user.IsIconic(handle) else "max" if user.IsZoomed(handle) else "normal"
        r = box if state == "normal" else place.normal
        found.append({"handle": handle, "app": app, "title": name, "state": state, "box": [r.left, r.top, r.right, r.bottom]})
        return True

    screens.user.EnumWindows(screens.WindowProc(look), 0)
    return found


def move_window(handle: int, saved: dict) -> None:
    user = ctypes.WinDLL("user32")
    user.SetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(_Placement)]
    left, top, right, bottom = saved["box"]
    screens.user.ShowWindow(handle, 9)  # out of minimised or maximised first
    if saved["state"] == "normal":
        screens.user.SetWindowPos(handle, None, left, top, right - left, bottom - top, 0x0014)  # keep the order, don't grab focus
        return
    place = _Placement(length=ctypes.sizeof(_Placement), show=3 if saved["state"] == "max" else 7,
                       normal=wintypes.RECT(left, top, right, bottom))
    user.SetWindowPlacement(handle, ctypes.byref(place))


def match_windows(saved: list[dict], now: list[dict]) -> list[tuple[dict, dict]]:
    """Pair each saved spot with an open window of the same app, the same title first."""
    pairs, free = [], list(now)
    for exact in (True, False):
        for spot in saved:
            if any(spot is done for done, _ in pairs):
                continue
            window = next((w for w in free if w["app"] == spot["app"] and (not exact or w["title"] == spot["title"])), None)
            if window:
                free.remove(window)
                pairs.append((spot, window))
    return pairs


def layouts(said: str) -> str | None:
    save = re.fullmatch(r"(?:save|remember|store) (?:my |this |the |these )?(?:(?P<a>[a-z0-9' ]{1,24}?) )?(?:window |screen )?(?:layout|setup|windows)"
                        r"(?: (?:as|called|named) (?P<b>[a-z0-9' ]{1,24}))?", said)
    load = re.fullmatch(r"(?:restore|load|use|apply|set ?up|switch to|bring back) (?:my |the )?(?:(?P<a>[a-z0-9' ]{1,24}?) )?(?:window |screen )?"
                        r"(?:layout|windows)|(?:put|move) my windows back(?: where they were)?", said)
    listing = re.fullmatch(r"(?:what|list|show)(?: me)?(?: my| the)? (?:window |screen )?layouts(?: do i have)?", said)
    forget = re.fullmatch(r"(?:forget|delete|remove) (?:my |the )?(?:(?P<a>[a-z0-9' ]{1,24}?) )?(?:window |screen )?layout", said)
    if not (save or load or listing or forget):
        return None
    if not WINDOWS:
        return "Saving window layouts only works on Windows for now, {you}."
    data = skills.load()
    kept = data.get("layouts", {})
    if listing:
        return f"Your layouts: {', '.join(kept)}, {{you}}." if kept else "No layouts yet, {you}. Arrange your windows and say save my layout."
    found = save or load or forget
    groups = found.groupdict()
    name = (groups.get("b") or groups.get("a") or "usual").strip()
    name = "usual" if name in ("window", "screen", "current", "this", "my") else name
    if save:
        windows = [] if pc_control.DRY_RUN else open_windows()
        if pc_control.DRY_RUN:
            windows = [{"app": "test.exe", "title": "Test", "state": "normal", "box": [0, 0, 800, 600]}]
        if not windows:
            return "There are no other windows open to save, {you}."
        kept[name] = [{k: w[k] for k in ("app", "title", "state", "box")} for w in windows[:20]]
        data["layouts"] = kept
        skills.save(data)
        call = "my layout" if name == "usual" else f"my {name} layout"
        return f"Saved where {len(kept[name])} window{'s are' if len(kept[name]) != 1 else ' is'}, {{you}}. Say restore {call} to bring it back."
    if name not in kept and name == "usual" and len(kept) == 1:
        name = next(iter(kept))
    if forget:
        if kept.pop(name, None) is None:
            return f"I don't have a layout called {name}, {{you}}."
        skills.save(data)
        return "Forgotten, {you}."
    if name not in kept:
        return "I don't have that layout yet, {you}. Arrange your windows and say save my layout."
    if pc_control.DRY_RUN:
        pc_control._log(f"(would restore layout) {name}")
        return "Your layout is back, {you}."
    pairs = match_windows(kept[name], open_windows())
    for spot, window in pairs:
        move_window(window["handle"], spot)
    missing = list(dict.fromkeys(s["app"].removesuffix(".exe") for s in kept[name] if not any(s is done for done, _ in pairs)))
    if not pairs:
        return f"None of those apps are open, {{you}}. Open {', '.join(missing[:3])} first."
    extra = f" Open {', '.join(missing[:3])} and ask again to place the rest." if missing else ""
    return f"Your layout is back, {{you}}: {len(pairs)} window{'s' if len(pairs) != 1 else ''} in place.{extra}"


# ---------------------------------------------------------------- everything above, by what was said
def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    done = style(said, text)
    if done:
        return done
    for skill in (focus, guard, layouts, crypto, places):
        done = skill(said)
        if done:
            return done
    if re.fullmatch(r"are we (?:dialed(?: in)?|locked in|good to go|all set|cooked|ready to go|online and ready)|(?:run )?(?:a )?pre[- ]?flight check|"
                    r"status check|sit(?:uation)? ?rep(?:ort)?|are you dialed(?: in)?", said):
        return dialed()
    if re.fullmatch(r"(?:(?:run|do|start)(?: me)? )?(?:a )?security (?:check|scan|sweep|report)(?: on (?:my|this) (?:computer|pc|laptop|mac))?|"
                    r"am i (?:safe|protected|secure|hacked|being hacked)|is (?:my|this) (?:computer|pc|laptop|mac) (?:safe|secure|protected|hacked)|"
                    r"have i been hacked|check (?:my (?:computer|pc|laptop|mac) )?for (?:viruses|hackers|a virus)|"
                    r"scan (?:my |the )?(?:computer|pc|laptop|mac)(?: for (?:viruses|hackers))?|check my (?:security|protection|firewall|antivirus)", said):
        return security()
    return None
