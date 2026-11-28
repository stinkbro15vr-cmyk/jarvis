"""JARVIS's own calendar, and covering for you while you're busy.

"Add practice to my calendar Saturday from 3 to 5", "I have a game tomorrow at 6", "I'm busy until 5",
"I'm free now", "what's on my calendar", "delete practice from my calendar".

While an event is on (or you've said you're busy), JARVIS answers texts for you on the Mac: one polite, fixed
message per person per event, never in group chats, never to short codes. The AI never writes these, and he never
replies twice. When you're free again he tells you who texted. "Turn off busy replies" stops it.
"""
from __future__ import annotations

import datetime as dt
import re
import sqlite3
import threading
import time
import uuid

import pc_control
import reminders
import skills

CHECK_EVERY = 15  # seconds between looks at new texts while you're busy
MAX_REPLIES = 25  # per busy stretch, so nothing can ever run away
_lock = threading.Lock()


# ---------------------------------------------------------------- the calendar

def events() -> list[dict]:
    return sorted(skills.load().get("events", []), key=lambda e: e["start"])


def _save_events(items: list[dict]) -> None:
    data = skills.load()
    cutoff = (dt.datetime.now() - dt.timedelta(days=30)).isoformat()
    data["events"] = [e for e in items if e["end"] > cutoff][-300:]
    skills.save(data)


def add(title: str, start: dt.datetime, end: dt.datetime, busy: bool = True) -> dict:
    item = {"id": uuid.uuid4().hex[:8], "title": title[:60], "start": start.isoformat(timespec="minutes"),
            "end": end.isoformat(timespec="minutes"), "busy": busy}
    with _lock:
        _save_events([*events(), item])
    return item


def remove(item_id: str) -> None:
    with _lock:
        _save_events([e for e in events() if e["id"] != item_id])


def on_day(day: dt.date) -> list[dict]:
    return [e for e in events() if dt.datetime.fromisoformat(e["start"]).date() <= day <= dt.datetime.fromisoformat(e["end"]).date()]


def _clock(moment: dt.datetime) -> str:
    return moment.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def today_list() -> list[tuple[str, str]]:
    """For the morning briefing: today's events as (time, title)."""
    return [(_clock(dt.datetime.fromisoformat(e["start"])), e["title"]) for e in on_day(dt.date.today())]


def agenda(limit: int = 4) -> list[dict]:
    """The next things on the calendar, for the main screen."""
    now = dt.datetime.now()
    out = []
    for e in events():
        start, end = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
        if end <= now:
            continue
        day = start.date()
        if start <= now:
            when = f"now, until {_clock(end)}"
        else:
            when = f"{_day_words(day) if (day - now.date()).days < 7 else start.strftime('%b %d')} at {_clock(start)}"
        out.append({"title": e["title"], "when": when})
        if len(out) >= limit:
            break
    return out


def busy_now(now: dt.datetime | None = None) -> dict | None:
    """The event (or "busy until") covering right now, if any."""
    now = now or dt.datetime.now()
    data = skills.load()
    until = data.get("busy_until")
    if until and dt.datetime.fromisoformat(until) > now:
        return {"id": f"busy-{until}", "title": data.get("busy_what") or "busy", "end": until}
    for e in events():
        if e.get("busy", True) and dt.datetime.fromisoformat(e["start"]) <= now < dt.datetime.fromisoformat(e["end"]):
            return e
    return None


# ---------------------------------------------------------------- understanding times

_TIME = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"


def _end_from(start: dt.datetime, hour: int, minute: int, half: str) -> dt.datetime:
    if half:
        hour = hour % 12 + (12 if half.startswith("p") else 0)
        end = start.replace(hour=hour, minute=minute, second=0, microsecond=0)
    else:
        end = start.replace(hour=hour % 12, minute=minute, second=0, microsecond=0)
        while end <= start:  # "3 to 5": 5 is after 3, whichever half of the day
            end += dt.timedelta(hours=12)
    return end if end > start else end + dt.timedelta(days=1)


def parse(text: str, now: dt.datetime | None = None) -> tuple[str, dt.datetime | None, dt.datetime | None]:
    """'practice saturday from 3 to 5' -> ('practice', start, end). A missing end means an hour."""
    now = now or dt.datetime.now()
    text = reminders._digits(text.lower()).strip(" .!?")
    end_at = length = None
    found = re.search(rf"\b(?:until|till|til|to|-)\s*{_TIME}\s*$", text) or re.search(rf"\b(?:until|till|til|to|-)\s*{_TIME}\b", text)
    if found:
        end_at = found
        text = (text[:found.start()] + " " + text[found.end():]).strip()
    took = re.search(r"\bfor (?:(\d+(?:\.\d+)?)|an?|half an?)\s*(hours?|hrs?|minutes?|mins?)\b", text)
    if took:
        amount = float(took.group(1)) if took.group(1) else (0.5 if "half" in took.group(0) else 1)
        length = dt.timedelta(hours=amount) if took.group(2).startswith("h") else dt.timedelta(minutes=amount)
        text = (text[:took.start()] + " " + text[took.end():]).strip()
    text = re.sub(rf"\bfrom\s+(?={_TIME})", "at ", text)
    start, _, left = reminders.when(text, now) if re.search(r"\d|today|tonight|tomorrow|day\b|morning|afternoon|evening|noon|night|next|this", text) else (None, None, text)
    if start and not re.search(r"\d", text) and re.search(r"day\b|tomorrow", text) and not re.search(r"morning|afternoon|evening|night|noon", text):
        start = start.replace(hour=9, minute=0)  # just a day: assume the morning
    title = reminders._tidy(left or "") if start else reminders._tidy(text)
    if not start and (end_at or length):
        start = now.replace(second=0, microsecond=0)  # "busy until 5", "busy for an hour": from now
    if not start:
        return title, None, None
    if end_at:
        end = _end_from(start, int(end_at.group(1)), int(end_at.group(2) or 0), (end_at.group(3) or "")[:1])
    else:
        end = start + (length or dt.timedelta(hours=1))
    return title, start, end


# ---------------------------------------------------------------- answering texts while you're busy (Mac)

CHAT_DB = None  # texts.CHAT_DB, set below so this file loads anywhere


def _message(until: str) -> str:
    data = skills.load()
    name = data.get("first_name") or "my boss"
    custom = data.get("busy_message")
    end = dt.datetime.fromisoformat(until) if until else None
    later = f" until about {_clock(end)}" if end and end - dt.datetime.now() < dt.timedelta(hours=12) else " right now"
    if custom:
        return custom.replace("{name}", name).replace("{until}", later.strip())
    return (f"Hi, this is J.A.R.V.I.S., {name}'s assistant. {name} is busy{later} and can't text back yet. "
            f"I'll let him know you messaged.")


def _send(handle: str, body: str, service: str) -> bool:
    if pc_control.DRY_RUN or not pc_control.MAC:
        pc_control._log(f"(would reply to {handle}) {body}")
        return True
    import mac  # noqa: PLC0415
    order = ("iMessage", "SMS") if service == "iMessage" else ("SMS", "iMessage")
    for kind in order:
        sent = mac._script(["on run argv", 'tell application "Messages"', "try",
                            f"set theService to 1st account whose service type = {kind}",
                            "send (item 2 of argv) to participant (item 1 of argv) of theService", 'return "yes"',
                            "on error", 'return "no"', "end try", "end tell", "end run"], handle, body)
        if sent == "yes":
            return True
    return False


def _new_texts(after: int) -> tuple[int, list[dict]]:
    """Texts that came in after message number `after`, one-to-one chats only."""
    import texts  # noqa: PLC0415
    db = sqlite3.connect(f"file:{texts.CHAT_DB}?mode=ro", uri=True, timeout=3)
    try:
        top = db.execute("SELECT IFNULL(MAX(ROWID), 0) FROM message").fetchone()[0]
        if after <= 0:
            return top, []
        rows = db.execute(
            "SELECT m.ROWID, h.id, m.service, m.text, m.attributedBody, c.style FROM message m "
            "JOIN handle h ON m.handle_id = h.ROWID "
            "LEFT JOIN chat_message_join j ON j.message_id = m.ROWID LEFT JOIN chat c ON c.ROWID = j.chat_id "
            "WHERE m.ROWID > ? AND m.is_from_me = 0 ORDER BY m.ROWID", (after,)).fetchall()
    finally:
        db.close()
    found = []
    for rowid, handle, service, text, blob, style in rows:
        if style not in (None, 45):  # 43 is a group chat: never answer those
            continue
        found.append({"id": rowid, "handle": handle, "service": service or "iMessage", "text": texts._body(text, blob)})
    return top, found


def _real_person(handle: str) -> bool:
    if "@" in handle:
        return True
    digits = re.sub(r"\D", "", handle)
    return len(digits) >= 10  # short codes (banks, sign-in codes, shops) never get a reply


def _cover_loop() -> None:
    last, window, answered, sent, missed = 0, None, set(), 0, []
    while True:
        time.sleep(CHECK_EVERY)
        try:
            data = skills.load()
            on = busy_now()
            if not on:
                if window and missed:  # just became free: tell them who texted
                    import texts  # noqa: PLC0415
                    people = list(dict.fromkeys(texts._who(h) for h in missed))
                    words = (f"Welcome back, {skills._you()}. While you were busy, {len(people)} "
                             f"{'person' if len(people) == 1 else 'people'} texted: {', '.join(people[:5])}. "
                             + ("I told them you'd get back to them." if answered else "") + " Say check my texts to hear them.")
                    skills.events.push({"type": "panel", "say": words}, keep=3600)
                window, answered, sent, missed = None, set(), 0, []
                last, _ = _new_texts(0)
                continue
            if on["id"] != window:
                window, answered, sent, missed = on["id"], set(), 0, []
                if last <= 0:
                    last, _ = _new_texts(0)
            last_seen, found = _new_texts(last)
            last = max(last, last_seen)
            for text in found:
                handle = text["handle"]
                if handle not in missed and _real_person(handle):
                    missed.append(handle)
                if (not data.get("busy_replies", True) or handle in answered or sent >= MAX_REPLIES
                        or not _real_person(handle)):
                    continue
                if _send(handle, _message(on.get("end", "")), text["service"]):
                    answered.add(handle)
                    sent += 1
                    log = data.get("busy_log", [])[-50:]
                    log.append({"to": handle, "at": dt.datetime.now().isoformat(timespec="minutes"), "event": on["id"]})
                    data = skills.load()
                    data["busy_log"] = log
                    skills.save(data)
                    pc_control._log(f"Busy reply sent to {handle}")
        except sqlite3.Error:
            time.sleep(120)  # Messages isn't readable (Full Disk Access is off): look again later
        except Exception as err:  # noqa: BLE001 - covering for you must never stop JARVIS
            pc_control._log(f"Busy replies hiccup: {type(err).__name__}")


def start() -> None:
    if pc_control.MAC and not pc_control.DRY_RUN:
        threading.Thread(target=_cover_loop, daemon=True).start()


# ---------------------------------------------------------------- what you say

def _day_words(day: dt.date) -> str:
    today = dt.date.today()
    return "today" if day == today else "tomorrow" if day == today + dt.timedelta(days=1) else day.strftime("%A")


def _panel(days: int = 7) -> dict:
    today = dt.date.today()
    out = []
    for n in range(days):
        day = today + dt.timedelta(days=n)
        out.append({"iso": day.isoformat(), "day": day.strftime("%A"), "date": day.strftime("%b %d").replace(" 0", " "), "today": n == 0,
                    "events": [{"title": e["title"], "id": e["id"], "busy": e.get("busy", True),
                                "start": _clock(dt.datetime.fromisoformat(e["start"])), "end": _clock(dt.datetime.fromisoformat(e["end"]))}
                               for e in on_day(day)]})
    on = busy_now()
    data = skills.load()
    return {"type": "calendar", "days": out, "busy": bool(on), "busy_until": _clock(dt.datetime.fromisoformat(on["end"])) if on else "",
            "replies": data.get("busy_replies", True), "mac": pc_control.MAC}


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    match = lambda pattern: re.fullmatch(pattern, said)  # noqa: E731

    # adding events
    found = (match(r"(?:add|put|schedule|create|make)(?: me)?(?: an?)?(?: (?:calendar )?(?:event|appointment))?(?: (?:called|for))? (?P<what>.+?) (?:to|on|in|into) (?:my |the )?(?:calendar|schedule)(?P<rest>.*)")
             or match(r"(?:add|create|make|schedule) (?:an? )?(?:calendar )?(?:event|appointment)(?: (?:called|for))? (?P<what>.+)(?P<rest>)")
             or match(r"i (?:have|got|'ve got|ve got) (?:a |an |my )?(?P<what>[a-z' ]{3,40}?) (?P<rest>(?:today|tonight|tomorrow|on |at |from |this |next |monday|tuesday|wednesday|thursday|friday|saturday|sunday).+)"))
    if found:
        title, start, end = parse(f"{found.group('what')} {found.group('rest')}")
        title = title or "Event"
        if not start:
            return {"reply": f"When is {title}, {{you}}? Say it all together, like: add {title} to my calendar Friday from 3 to 5."}
        add(title[:1].upper() + title[1:], start, end)
        day = _day_words(start.date())
        cover = " I'll answer your texts while it's on." if pc_control.MAC and skills.load().get("busy_replies", True) else ""
        return {"reply": f"{title[:1].upper() + title[1:]}, {day} from {_clock(start)} to {_clock(end)}. It's on your calendar, {{you}}.{cover}",
                "panel": _panel()}

    # busy right now
    found = (match(r"i'?m (?P<what>busy|in class|in a meeting|in practice|at (?:practice|school|church|work|dinner|the gym|a game)|driving|playing|gaming|sleeping|working)(?P<rest>(?: (?:until|till|til|for) .+)?)")
             or match(r"(?:cover for me|do not disturb|don'?t disturb me|hold my texts|answer my texts)(?P<what>)(?P<rest>(?: (?:until|till|til|for) .+)?)"))
    if found:
        _, _, end = parse(f"busy {found.group('rest')}") if found.group("rest") else (None, None, None)
        end = end or dt.datetime.now() + dt.timedelta(hours=1)
        data = skills.load()
        data["busy_until"] = end.isoformat(timespec="minutes")
        data["busy_what"] = (found.group("what") or "busy").strip()
        skills.save(data)
        how = (" I'll tell anyone who texts that you're busy." if pc_control.MAC and data.get("busy_replies", True)
               else " Answering texts for you works on your Mac.")
        return {"reply": f"Got it, {{you}}. You're busy until {_clock(end)}.{how} Say I'm free when you're done.", "panel": _panel()}
    if match(r"i'?m (?:free|back|done|not busy)(?: now)?|(?:stop|quit) (?:covering|answering)(?: for me| my texts)?|cancel (?:busy|do not disturb)"):
        data = skills.load()
        was = data.pop("busy_until", None)
        skills.save(data)
        return "Welcome back, {you}." if was else "You weren't marked busy, {you}."

    found = match(r"my first name is (?P<name>[a-z' -]{2,30})")
    if found:
        data = skills.load()
        data["first_name"] = found.group("name").strip().title()
        skills.save(data)
        return f"Got it. When you're busy I'll say I'm {data['first_name']}'s assistant."

    # busy replies on and off, and their words
    found = match(r"turn (on|off) (?:my )?(?:busy|auto|automatic) ?(?:replies|reply|texts?|responses?)|(?:stop|start) answering my texts when i'?m busy")
    if found:
        on = (found.group(1) or ("on" if said.startswith("start") else "off")) == "on"
        data = skills.load()
        data["busy_replies"] = on
        skills.save(data)
        return f"Busy replies are {'on' if on else 'off'}, {{you}}."
    found = match(r"(?:set|change) my busy (?:message|reply|text) to (?P<words>.+)")
    if found:
        data = skills.load()
        data["busy_message"] = found.group("words")[:300]
        skills.save(data)
        return f"Done. People will get: {found.group('words')}"
    if match(r"(?:what|who) (?:did you|have you) (?:say|send|reply|text)(?: to anyone)?(?: while i was busy)?|who texted (?:me )?while i was busy"):
        log = [x for x in skills.load().get("busy_log", []) if x["at"][:10] == dt.date.today().isoformat()]
        if not log:
            return "I haven't answered anyone today, {you}."
        import texts  # noqa: PLC0415
        people = list(dict.fromkeys(texts._who(x["to"]) for x in log))
        return f"Today I told {', '.join(people[:6])} that you were busy, {{you}}."

    if match(r"am i (?:busy|free)(?: right now| now)?|are you covering(?: for me)?"):
        on = busy_now()
        if not on:
            return "You're free right now, {you}."
        return f"You're busy until {_clock(dt.datetime.fromisoformat(on['end']))}, {{you}}." + (" I'm answering your texts." if pc_control.MAC and skills.load().get("busy_replies", True) else "")

    # seeing the calendar
    found = match(r"(?:what(?:'s| is) on my (?:calendar|schedule)|(?:show|open|pull up)(?: me)? my (?:calendar|schedule)|what do i have|what(?:'s| is) my schedule)(?P<when> today| tomorrow| this week)?")
    if found:
        when = (found.group("when") or " today").strip()
        day = dt.date.today() + dt.timedelta(days=1 if when == "tomorrow" else 0)
        items = on_day(day) if when != "this week" else [e for n in range(7) for e in on_day(dt.date.today() + dt.timedelta(days=n))]
        if not items:
            words = f"Nothing on your calendar {when}, {{you}}."
        else:
            listed = "; ".join(f"{e['title']} at {_clock(dt.datetime.fromisoformat(e['start']))}" for e in items[:5])
            words = f"{when.capitalize()}: {listed}."
        return {"reply": words, "panel": _panel()}

    # taking things off
    found = match(r"(?:delete|remove|cancel|clear) (?:the |my )?(?P<what>.+?)(?: event)?(?: from (?:my |the )?(?:calendar|schedule))?")
    if found and found.group("what") not in ("timer", "timers", "alarm", "alarms", "reminder", "reminders", "it", "that", "everything"):
        wanted = found.group("what")
        for e in events():
            if dt.datetime.fromisoformat(e["end"]) > dt.datetime.now() and (wanted == e["title"].lower() or wanted in e["title"].lower().split() or e["title"].lower() in wanted):
                remove(e["id"])
                return {"reply": f"{e['title']} is off your calendar, {{you}}.", "panel": _panel()}
        if "calendar" in said or "event" in said:
            return f"I couldn't find {wanted} on your calendar, {{you}}."
    return None
