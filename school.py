"""School: what's due, from the user's own school calendar.

Canvas, Google Classroom and Schoology can all give a private calendar link (an "iCal feed"). Paste it into JARVIS's
type box once and he reads it, read-only: "what homework do I have", "what's due tomorrow", "anything due this
week?". The brain can check it too, and the morning briefing says what's due today.

The link works like a password for reading the calendar, so it's kept in .env on this computer only, never shown,
logged, zipped or published. "Disconnect my school" forgets it.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import urllib.request

import pc_control

KEY = "SCHOOL_CALENDAR_URL"
read_link = lambda: ""            # noqa: E731 - jarvis.py: the saved link, from .env
save_link = lambda link: None     # noqa: E731 - jarvis.py: saves it to .env
_cache: tuple[float, str, list[dict]] = (0.0, "", [])

# where each school site keeps the link
HOW = ("To connect your school: in Canvas open Calendar and click Calendar Feed at the bottom right; in Google "
       "Classroom open Calendar, then the class calendar's Settings and copy the Secret address in iCal format; in "
       "Schoology open Calendar and use Export. Copy the link and paste it into my type box.")
FEED = re.compile(r"(?i)\b((?:https?|webcal)://\S+?(?:\.ics|/ical/\S*|/feeds/calendars/\S+|calendar/feed/\S+|icalendar\S*)(?:\?\S*)?)(?=\s|$)")


def connected() -> bool:
    return bool(read_link())


def _fetch(link: str) -> str:
    link = re.sub(r"(?i)^webcal://", "https://", link.strip())
    request = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0 JARVIS", "Accept": "text/calendar,*/*"})
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - the user's own school calendar link
        return response.read(4_000_000).decode("utf-8", "replace")


def _when(value: str, params: str) -> tuple[dt.datetime, bool] | None:
    """An iCal date: (local time, whether it's a whole day)."""
    value = value.strip()
    try:
        if "VALUE=DATE" in params.upper() or re.fullmatch(r"\d{8}", value):
            return dt.datetime.strptime(value[:8], "%Y%m%d").replace(hour=23, minute=59), True
        if value.endswith("Z"):
            moment = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
            return moment.astimezone().replace(tzinfo=None), False
        return dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S"), False  # already the school's local time
    except ValueError:
        return None


def parse(calendar: str) -> list[dict]:
    """Every event in the feed: title, course and when it's due."""
    text = re.sub(r"\r?\n[ \t]", "", calendar)  # long lines are folded
    found = []
    for block in re.findall(r"(?s)BEGIN:VEVENT(.*?)END:VEVENT", text):
        fields: dict[str, tuple[str, str]] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            fields.setdefault(name.upper(), (params, value))
        title = fields.get("SUMMARY", ("", ""))[1].replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
        stamp = fields.get("DTEND") or fields.get("DTSTART")
        start = fields.get("DTSTART")
        when = _when(start[1], start[0]) if start else None
        if stamp and fields.get("DTSTART") and fields["DTSTART"][1] == stamp[1]:
            when = _when(stamp[1], stamp[0])
        if not title or not when:
            continue
        course = ""
        bracket = re.search(r"\[([^\]]{2,60})\]\s*$", title)  # Canvas: "Essay draft [ENG 101]"
        if bracket:
            course, title = bracket.group(1), title[:bracket.start()].strip()
        title = re.sub(r"(?i)^(?:assignment|due|homework)\s*[:\-]\s*", "", title)
        found.append({"title": title[:120], "course": course, "due": when[0], "all_day": when[1]})
    return sorted(found, key=lambda e: e["due"])


def items(days: int = 7) -> list[dict] | None:
    """What's due from now until `days` ahead (0 = today only). None if no school is connected."""
    global _cache
    link = read_link()
    if not link:
        return None
    if _cache[1] != link or time.time() - _cache[0] > 1800:
        if pc_control.DRY_RUN and not link.startswith("file:"):
            events = []
        else:
            events = parse(_fetch(link) if not link.startswith("file:") else open(link[5:], encoding="utf-8").read())
        _cache = (time.time(), link, events)
    now = dt.datetime.now()
    until = dt.datetime.combine(now.date() + dt.timedelta(days=max(0, days)), dt.time(23, 59))
    return [e for e in _cache[2] if now - dt.timedelta(hours=1) <= e["due"] <= until]


def _day(when: dt.datetime, all_day: bool) -> str:
    today = dt.date.today()
    gap = (when.date() - today).days
    day = "today" if gap == 0 else "tomorrow" if gap == 1 else when.strftime("%A") if gap < 7 else when.strftime("%B %d")
    if all_day:
        return day
    hour = when.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    return f"{day} at {hour}"


def words(days: int = 7) -> str | None:
    """What's due, in a sentence or two. None if no school is connected."""
    try:
        found = items(days)
    except (OSError, ValueError) as err:
        pc_control._log(f"School calendar couldn't be read ({type(err).__name__})")
        return "I couldn't reach your school calendar just now."
    if found is None:
        return None
    if not found:
        span = "today" if days == 0 else "tomorrow" if days == 1 else f"in the next {days} days"
        return f"Nothing due {span}."
    def line(e: dict) -> str:
        course = f" for {e['course']}" if e["course"] else ""
        return f"{e['title']}{course}, due {_day(e['due'], e['all_day'])}"
    parts = [line(e) for e in found[:8]]
    more = f" And {len(found) - 8} more." if len(found) > 8 else ""
    return f"{len(found)} thing{'s' if len(found) != 1 else ''} due: " + "; ".join(parts) + "." + more


def panel(days: int = 7) -> dict | None:
    found = items(days) or []
    return {"type": "homework", "days": days,
            "items": [{"title": e["title"], "course": e["course"], "when": _day(e["due"], e["all_day"])} for e in found[:20]]}


ASK = re.compile(r"(?i)^(?:what(?:'s| is)? (?:my )?homework|what homework (?:do i have|have i got)|do i have (?:any )?homework|"
                 r"(?:what(?:'s| is)?|is (?:there )?anything|anything) due|what do i have due|what assignments|"
                 r"(?:show|check|read) (?:me )?my (?:homework|assignments|school(?:work)?|canvas|classroom|schoology))(.*)$")


def handle(text: str) -> dict | None:
    said = " ".join(text.strip().split())
    plain = said.lower().strip(" .?!")
    link = FEED.search(said)
    if link:  # the private calendar link, pasted in
        try:
            found = parse(_fetch(link.group(1)))
        except (OSError, ValueError):
            return {"reply": "That link didn't open, {you}. Copy the calendar feed link again and paste it here."}
        save_link(link.group(1))
        soon = len([e for e in found if dt.datetime.now() <= e["due"] <= dt.datetime.now() + dt.timedelta(days=7)])
        pc_control._log("School calendar connected")
        return {"reply": f"School connected, {{you}}. I can see {len(found)} things on your calendar, {soon} due this week. "
                         "Ask me what homework you have any time."}
    if re.fullmatch(r"(?:connect|link|add|set up) (?:my )?(?:school|canvas|classroom|google classroom|schoology|homework)(?: calendar)?", plain):
        return {"reply": "Paste your school's calendar link into my type box, {you}, and I'll take it from there. "
                         "The steps are on screen.", "panel": {"type": "say", "title": "Connect your school", "text": HOW}}
    if re.fullmatch(r"(?:disconnect|forget|remove|unlink) (?:my )?(?:school|canvas|classroom|schoology|homework)(?: calendar)?", plain):
        save_link("")
        return {"reply": "Done, {you}. I've forgotten your school calendar."}
    found = ASK.match(plain)
    if not found:
        return None
    rest = found.group(1)
    days = 0 if "today" in rest else 1 if "tomorrow" in rest else 14 if "two weeks" in rest or "next week" in rest else 7
    said_back = words(days)
    if said_back is None:
        return {"reply": "Your school isn't connected yet, {you}. " + HOW, "panel": {"type": "say", "title": "Connect your school", "text": HOW}}
    return {"reply": said_back, "panel": panel(days)}
