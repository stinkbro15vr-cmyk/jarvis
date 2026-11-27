"""Reminders that understand ordinary speech ("remind me tomorrow to do my homework") and survive a
restart. They're kept in data.json on this computer.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time

import dates
import phrasing
import skills

_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30,
            "forty five": 45, "forty": 40, "fifty": 50, "ninety": 90, "a couple of": 2, "a few": 3}
_WORD = "|".join(sorted(_NUMBERS, key=len, reverse=True))
_UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400, "week": 604800}
_UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)"
_DAYS = "|".join(dates.WEEKDAYS)
_MONTHS = "|".join(dates.MONTHS)
# what a vague time of day means, on the 24 hour clock
PARTS = {"morning": 8, "afternoon": 15, "evening": 18, "night": 20, "tonight": 19, "lunchtime": 12, "lunch": 12,
         "after school": 15.5, "bedtime": 21, "dinner": 18, "dinnertime": 18}


def _digits(text: str) -> str:
    """Spoken numbers become digits where they're part of a time."""
    text = re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", text)
    text = re.sub(r"\bo'? ?clock\b", "", text)
    text = re.sub(rf"\b(at|in|every|by|around) ({_WORD})\b", lambda m: f"{m.group(1)} {_NUMBERS[m.group(2)]}", text)
    text = re.sub(rf"\b({_WORD})(?=[ -]{_UNIT}\b|\s?[ap]m\b)", lambda m: str(_NUMBERS[m.group(1)]), text)
    text = re.sub(r"\b(at|by|around) (\d{1,2}) (thirty|fifteen|forty five|twenty|ten)\b",
                  lambda m: f"{m.group(1)} {m.group(2)}:{_NUMBERS[m.group(3)]:02d}", text)
    text = re.sub(r"\bhalf past (\d{1,2})\b", r"\1:30", text)
    return " ".join(text.split())


def when(text: str, now: dt.datetime | None = None) -> tuple[dt.datetime | None, int | None, str]:
    """Find the time in a sentence. Returns (when, repeat in seconds, the sentence without the time)."""
    now = now or dt.datetime.now()
    text = _digits(text)

    def cut(found: re.Match) -> None:
        nonlocal text
        text = " ".join((text[:found.start()] + " " + text[found.end():]).split())

    repeat = None
    found = re.search(rf"\bevery (?:(\d+) {_UNIT}|(day|morning|afternoon|evening|night|week|hour|minute|{_DAYS})s?)\b", text)
    if found:
        number, unit, single = found.groups()
        weekday = single if single in dates.WEEKDAYS else None
        part = single if single in PARTS else None
        if number:
            repeat = int(number) * _UNITS[unit.rstrip("s")]
        elif weekday or single == "week":
            repeat = 604800
        elif single in ("hour", "minute"):
            repeat = _UNITS[single]
        else:
            repeat = 86400
        cut(found)
        if weekday:
            text = f"{text} on {weekday}"
        if part:
            text = f"{text} in the {part}"

    # "in 20 minutes", "in an hour and a half", "5 minutes from now"
    found = re.search(rf"\b(?:in )?(?:(half an?) {_UNIT}|(\d+(?:\.\d+)?|an?) {_UNIT}(?:(?: and)? (a half|\d+ {_UNIT}))?)(?: from now| time)?\b", text)
    if found and (found.group(0).startswith("in ") or "from now" in found.group(0)):
        half, half_unit, number, unit, more = found.group(1, 2, 3, 4, 5)
        if half:
            seconds = _UNITS[half_unit.rstrip("s")] / 2
        else:
            size = _UNITS[unit.rstrip("s")]
            seconds = (1 if number in ("a", "an") else float(number)) * size
            if more == "a half":
                seconds += size / 2
            elif more:
                extra = re.match(rf"(\d+) {_UNIT}", more)
                seconds += int(extra.group(1)) * _UNITS[extra.group(2).rstrip("s")]
        cut(found)
        return now + dt.timedelta(seconds=seconds), repeat, text
    if repeat and repeat < 86400:
        return now + dt.timedelta(seconds=repeat), repeat, text

    day, hour, minute, half = None, None, 0, ""
    # the day
    found = re.search(r"\b(?:on )?(?:the )?day after tomorrow\b", text)
    if found:
        day = now.date() + dt.timedelta(2)
        cut(found)
    found = None if day else re.search(r"\b(tomorrow|today|tonight)\b", text)
    if found:
        word = found.group(1)
        day = now.date() + dt.timedelta(1 if word == "tomorrow" else 0)
        if word == "tonight":
            hour, half = PARTS["tonight"], "set"
        cut(found)
    found = None if day else re.search(rf"\b(?:on |next |this |by )?({_DAYS})\b", text)
    if found:
        day = now.date() + dt.timedelta((dates.WEEKDAYS.index(found.group(1)) - now.weekday() - 1) % 7 + 1)
        cut(found)
    found = None if day else re.search(rf"\b(?:on )?(?:(?:the )?(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({_MONTHS})|({_MONTHS}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?)\b", text)
    if found:
        number = int(found.group(1) or found.group(4))
        month = dates.MONTHS.index(found.group(2) or found.group(3)) + 1
        try:
            day = dt.date(now.year, month, number)
            day = day.replace(year=day.year + 1) if day < now.date() else day
            cut(found)
        except ValueError:
            day = None
    found = None if day else re.search(r"\bnext week\b", text)
    if found:
        day = now.date() + dt.timedelta(7)
        cut(found)
    found = None if day else re.search(r"\b(?:this |on the |at the |at )?weekend\b", text)
    if found:
        day = now.date() + dt.timedelta((5 - now.weekday()) % 7)
        cut(found)
    # the clock
    found = (re.search(r"\b(?:at|by|around|for) (\d{1,2})(?:[:. ](\d{2}))? ?(am|pm)?\b(?! (?:percent|dollars|people))", text)
             or re.search(r"\b(\d{1,2})(?::(\d{2}))? ?(am|pm)\b", text) or re.search(r"\b(\d{1,2}):(\d{2})\b()", text))
    if found and int(found.group(1)) < 24 and int(found.group(2) or 0) < 60:
        hour, minute, half = int(found.group(1)), int(found.group(2) or 0), found.group(3) or ""
        cut(found)
    found = re.search(r"\b(?:at )?(noon|midday|midnight)\b", text)
    if found:
        hour, minute, half = (0, 0, "set") if found.group(1) == "midnight" else (12, 0, "set")
        cut(found)
    found = (re.search(r"\b(?:(?:in|this|at|during|by) (?:the )?)?(morning|afternoon|evening|night|lunchtime|bedtime|dinnertime|after school)\b", text)
             or re.search(r"\b(?:at|after) (lunch|dinner)\b", text))
    if found:
        part = found.group(1)
        if hour is None or half == "set" and part in ("night",):
            value = PARTS[part]
            hour, minute, half = int(value), int(round((value % 1) * 60)), "set"
        elif not half and part in ("afternoon", "evening", "night") and hour < 12:
            half = "pm"
        elif not half and part == "morning":
            half = "am"
        if found.group(0).startswith("this") and day is None:
            day = now.date()
        cut(found)

    if day is None and hour is None:
        return (now + dt.timedelta(seconds=repeat) if repeat else None), repeat, text
    if hour is None:
        hour, half = 9, "set"  # a day with no time
    if half in ("am", "pm"):
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif half != "set" and 1 <= hour <= 11:
        # "at 5" with no am or pm: the next sensible time it could mean
        options = [h for h in (hour, hour + 12) if 7 <= h <= 21]
        if day is None or day == now.date():
            later = [h for h in options if now.replace(hour=h, minute=minute, second=0) > now]
            hour = later[0] if later else options[0]
        else:
            hour = options[0] if hour >= 7 else options[-1]
    due = dt.datetime.combine(day or now.date(), dt.time(hour % 24, minute))
    if due <= now:
        if day is None:
            due += dt.timedelta(1)
        elif repeat:
            due += dt.timedelta(seconds=repeat)
        elif day == now.date():
            due = now + dt.timedelta(hours=1)  # "today" after the usual time has passed
        else:
            due += dt.timedelta(7)
    return due, repeat, text


def spoken(due: dt.datetime, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    left = (due - now).total_seconds()
    if left < 7200:
        return f"in {skills.spoken_time(round(left / 60) * 60 if left >= 90 else max(1, round(left)))}"
    clock = due.strftime("%I:%M %p").lstrip("0")
    days = (due.date() - now.date()).days
    day = "today" if days == 0 else "tomorrow" if days == 1 else due.strftime("on %A") if days < 7 \
        else f"on {due:%A}, {due:%B} {due.day}"
    return f"{day} at {clock}"


# ---------------------------------------------------------------- the list

def short_time(due: dt.datetime, now: dt.datetime | None = None) -> str:
    """"6 AM tomorrow", for beside the reminder on screen."""
    now = now or dt.datetime.now()
    clock = due.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")
    days = (due.date() - now.date()).days
    day = ("overdue" if days < 0 else "today" if days == 0 else "tomorrow" if days == 1
           else f"{due:%A}" if days < 7 else f"{due:%b} {due.day}")
    return f"{clock} {day}"


def listed(now: dt.datetime | None = None) -> list[dict]:
    """Every reminder for the mission list, soonest first."""
    now = now or dt.datetime.now()
    found = []
    for item in items():
        if item.get("kind") == "heads":
            continue
        due = dt.datetime.fromisoformat(item["due"])
        again = {86400: ", daily", 604800: ", weekly", 3600: ", hourly"}.get(item.get("repeat"), "")
        found.append({"text": item["text"], "when": short_time(due, now) + again,
                      "soon": (due - now).total_seconds() < 129600})
    return found[:10]

def _every(repeat: int | None) -> str:
    if not repeat:
        return ""
    return {86400: "every day", 604800: "every week", 3600: "every hour"}.get(repeat, f"every {skills.spoken_time(repeat)}")


def items() -> list[dict]:
    return sorted(skills.load().get("reminders", []), key=lambda r: r["due"])


def _store(change) -> None:
    with skills._data_lock:
        data = skills.load()
        data["reminders"] = change(data.get("reminders", []))[-60:]
        skills.save(data)


def add(task: str, due: dt.datetime, repeat: int | None = None) -> dict:
    item = {"id": 0, "text": task, "due": due.isoformat(timespec="seconds"), "repeat": repeat}

    def put(old: list[dict]) -> list[dict]:
        # the clock can read the same twice in a row on Windows, and two reminders must never share a number
        item["id"] = max([time.time_ns(), *(r["id"] + 1 for r in old)])
        return [*old, item]
    _store(put)
    return item


def add_deadline(task: str, due: dt.datetime, now: dt.datetime | None = None) -> dict:
    """A due date: a heads up the day before and an hour before, then a call when it's due."""
    now = now or dt.datetime.now()
    stamp = due.isoformat(timespec="seconds")
    item = {"id": time.time_ns(), "text": task, "due": stamp, "deadline": stamp, "kind": "deadline", "repeat": None}
    warnings = [{"id": time.time_ns() + n, "text": task, "due": (due - ahead).isoformat(timespec="seconds"), "deadline": stamp,
                 "kind": "heads", "repeat": None}
                for n, ahead in enumerate((dt.timedelta(days=1), dt.timedelta(hours=1)), 1) if due - ahead > now]
    def put(old: list[dict]) -> list[dict]:
        first = max([time.time_ns(), *(r["id"] + 1 for r in old)])
        for n, entry in enumerate((item, *warnings)):
            entry["id"] = first + n
        return [*old, item, *warnings]
    _store(put)
    return item


def on_screen() -> list[dict]:
    """Reminders due within a day, for the countdown panel."""
    now = dt.datetime.now()
    found = []
    for item in items():
        if item.get("kind") == "heads":
            continue
        left = (dt.datetime.fromisoformat(item["due"]) - now).total_seconds()
        if 0 < left < 86400:
            found.append({"label": item["text"], "left": int(left), "total": max(int(left), item.get("repeat") or 3600)})
    return found


# how long until he calls again, and how many times
AGAIN = {"reminder": dt.timedelta(minutes=5), "deadline": dt.timedelta(minutes=30)}
TRIES = 3
_rung: tuple[float, int] | None = None  # the last one he called about, so "done" and "snooze" know which


def _clock(moment: dt.datetime) -> str:
    return moment.strftime("%I:%M %p").lstrip("0")


def _words(item: dict, now: dt.datetime) -> str:
    you, task, tries = skills._you(), item["text"], item.get("tries", 0)
    late = (now - dt.datetime.fromisoformat(item["due"])).total_seconds() > 300 and not tries
    if item.get("kind") == "heads":
        return f"Heads up, {you}: {task} is due {spoken(dt.datetime.fromisoformat(item['deadline']), now)}."
    if item.get("kind") == "deadline":
        due = dt.datetime.fromisoformat(item.get("deadline") or item["due"])
        if tries or late:
            return f"You're late, {you}. {task[:1].upper()}{task[1:]} was due at {_clock(due)}. Say done when it's finished, or snooze."
        return f"{you[:1].upper()}{you[1:]}, {task} is due now. Say done when it's finished."
    if tries:
        return f"You missed my call, {you}. Don't forget: {task}."
    if late:
        return f"While I was away you had a reminder, {you}: {task}."
    return f"Reminder, {you}: {task}."


def _after(item: dict, now: dt.datetime) -> list[dict]:
    """What's left of an item once he has rung about it."""
    if item.get("kind") == "heads":
        return []
    if item.get("repeat"):
        next_due = dt.datetime.fromisoformat(item["due"])
        while next_due <= now:
            next_due += dt.timedelta(seconds=item["repeat"])
        return [{**item, "due": next_due.isoformat(timespec="seconds"), "tries": 0}]
    tries = item.get("tries", 0) + 1
    if tries > TRIES:
        data = skills.load()
        data["missed"] = (data.get("missed", []) + [item["text"]])[-10:]
        skills.save(data)
        return []
    wait = AGAIN["deadline" if item.get("kind") == "deadline" else "reminder"]
    return [{**item, "due": (now + wait).isoformat(timespec="seconds"), "tries": tries}]


def check(now: dt.datetime | None = None) -> list[str]:
    """Ring anything that's due. Returns what was said."""
    global _rung
    now = now or dt.datetime.now()
    due = [r for r in items() if dt.datetime.fromisoformat(r["due"]) <= now]
    if not due:
        return []
    said, left = [], {}
    for item in due:
        words = _words(item, now)
        left[item["id"]] = _after(item, now)
        calling = skills.load().get("call_me", True)
        title = "Deadline" if item.get("kind") in ("deadline", "heads") else "Reminder"
        skills.events.push({"type": "call" if calling else "alert", "title": title, "text": words, "id": str(item["id"])}, keep=3600)
        skills.show_screen()
        skills.ring_phone(words)
        _rung = (time.time(), item["id"])
        said.append(words)
    _store(lambda every: [kept for r in every for kept in left.get(r["id"], [r])])
    return said


def call_result(number: int, result: str) -> None:
    """The screen says whether the call was answered. An answered reminder is finished with."""
    if result != "answered":
        return  # not answered: he'll call again
    item = next((r for r in items() if r["id"] == number), None)
    if not item or item.get("repeat") or item.get("kind") == "heads":
        return
    if item.get("kind") != "deadline":
        _store(lambda every: [r for r in every if r["id"] != number])


def missed_words() -> str:
    """Calls you never picked up, told once."""
    data = skills.load()
    missed = data.pop("missed", [])
    if not missed:
        return ""
    skills.save(data)
    return f" While you were away you missed: {'; '.join(missed[-4:])}."


def forgotten(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    late, soon = [], []
    for item in items():
        if item.get("kind") == "heads" or item.get("repeat"):
            continue
        due = dt.datetime.fromisoformat(item.get("deadline") or item["due"])
        if due <= now or item.get("tries"):
            late.append(item["text"])
        elif (due - now).total_seconds() < 86400 * 2:
            soon.append(f"{item['text']} {spoken(due, now)}")
    data = skills.load()
    late += data.get("missed", [])
    parts = []
    if late:
        parts.append(f"You're behind on: {'; '.join(dict.fromkeys(late))}.")
    if soon:
        parts.append(f"Coming up: {'; '.join(soon[:5])}.")
    if data.get("todos"):
        parts.append(f"Still on your list: {'; '.join(data['todos'][:5])}.")
    return " ".join(parts) or "Nothing's overdue and nothing's forgotten, {you}."


def start() -> None:
    def watch() -> None:
        time.sleep(8)  # let the screen open first, so a missed one is heard
        while True:
            try:
                check()
            except Exception as err:  # noqa: BLE001 - never let one bad entry stop the rest
                print(f"  reminders: {err!r}", flush=True)
            time.sleep(5)
    threading.Thread(target=watch, daemon=True).start()


# ---------------------------------------------------------------- spoken commands

_asking: tuple[float, str, int | None] | None = None  # waiting to hear when
_last: tuple[float, int] | None = None  # the reminder just made, so its time can be changed
ASK = (r"(?:(?:set|make|create|add|put|give)(?: me)?(?: up)? (?:a |an )?(?:new )?remind(?:er|ers)?(?: for me)?|remind me|"
       r"(?:don'?t|do not) let me forget|i (?:need|have|want) (?:a )?reminder|reminder)")


def _tidy(task: str) -> str:
    task = task.strip(" ,.:-")
    for _ in range(3):
        task = re.sub(r"^(?:to|that|about|for|of|and|i (?:need|have|want|got) to|i gotta|i should|saying|me to|please)\b ?", "", task).strip(" ,.:-")
        task = re.sub(r"(?: |^)(?:to|that|on|at|for|in|by|and|please|me)$", "", task).strip(" ,.:-")
    task = re.sub(r"\bmy\b", "your", task)
    return re.sub(r"\bi'?m\b", "you're", re.sub(r"\bi\b", "you", task))


def _make(task: str, due: dt.datetime, repeat: int | None) -> dict:
    global _last
    item = add(task, due, repeat)
    _last = (time.time(), item["id"])
    again = f", then {_every(repeat)}" if repeat else ""
    return {"reply": phrasing.pick([f"I'll remind you to {task} {spoken(due)}{again}, {{you}}.",
                                    f"You've got it. I'll remind you to {task} {spoken(due)}{again}.",
                                    f"Reminder set, {{you}}: {task}, {spoken(due)}{again}."])}


def follow_up(text: str) -> dict | None:
    """The answer to 'when?', or a new time for the reminder just made."""
    global _asking
    said = skills.clean(text)
    if _asking and time.time() - _asking[0] < 60:
        task, repeat = _asking[1], _asking[2]
        _asking = None
        if re.fullmatch(r"cancel|never ?mind|stop|no|forget it|don'?t", said):
            return {"reply": "No reminder then, {you}."}
        if re.match(r"(?:in|at|on|tomorrow|tonight|today|next|this|every|after)\b", said):
            phrase = said
        elif re.search(rf"\b{_UNIT}\b", said):
            phrase = f"in {said}"
        else:
            phrase = f"at {said}" if re.match(rf"(?:\d|(?:{_WORD})\b|noon|midnight)", said) else said
        due, again, left = when(phrase)
        if due and len(_tidy(left)) < 8:
            return _make(task, due, again or repeat)
        return None
    recent = _rung and time.time() - _rung[0] < 3600
    snooze = re.fullmatch(rf"(?:snooze(?: it| that)?|(?:call|remind|ring) me (?:back|again))(?:(?: (?:for|in))? (\d+|{_WORD}) ?(minutes?|mins?|hours?))?", said)
    if snooze and recent:
        number = float(_NUMBERS.get(snooze.group(1), snooze.group(1) or 10))
        wait = dt.timedelta(seconds=number * _UNITS[(snooze.group(2) or "minute").rstrip("s")])
        item = next((r for r in items() if r["id"] == _rung[1]), None)
        words = item["text"] if item else None
        if not words:
            return None
        due = dt.datetime.now() + wait
        _store(lambda every: [{**r, "due": due.isoformat(timespec="seconds"), "tries": 0} if r["id"] == _rung[1] else r for r in every])
        return {"reply": f"Snoozed. I'll call about {words} {spoken(due)}, {{you}}.", "effect": "quiet_after"}
    done = re.fullmatch(r"(?:(?:ok(?:ay)? )?(?:it'?s |that'?s |i'?m )?(?:done|finished)(?: it| that)?|i (?:just )?(?:did|finished|completed)(?: it| that| (?:my |the )?(.+))?|"
                        r"mark (?:it|that|(.+?)) (?:as )?done)", said)
    if done:
        wanted = done.group(1) or done.group(2)
        every = [r for r in items() if r.get("kind") != "heads"]
        if wanted:
            match = next((r for r in every if wanted in r["text"] or r["text"] in wanted), None)
        else:
            match = next((r for r in every if recent and r["id"] == _rung[1]), None)
        if match:
            _store(lambda old: [r for r in old if r["text"] != match["text"] or (r.get("repeat") and r["id"] != match["id"])
                                or r.get("repeat")])
            return {"reply": phrasing.pick([f"Nice work, {{you}}. {match['text'][:1].upper()}{match['text'][1:]} is done.",
                                            f"Marked done: {match['text']}. I'll stop calling about it.",
                                            f"Great, that's {match['text']} off your plate."])}

    found = re.fullmatch(r"(?:(?:actually )?(?:make|change|move)(?: it| that| the reminder)?(?: to| for)?|actually|no) (.+)", said)
    if found and _last and time.time() - _last[0] < 90:
        phrase = found.group(1)
        phrase = phrase if re.match(r"(?:in|at|on|tomorrow|tonight|today|next|this)\b", phrase) else f"at {phrase}"
        item = next((r for r in items() if r["id"] == _last[1]), None)
        due, _, left = when(phrase)
        if item and due and len(_tidy(left)) < 4:
            old = dt.datetime.fromisoformat(item["due"])
            if phrase.startswith("at ") and old.date() > dt.date.today():  # same day, new time
                due = dt.datetime.combine(old.date(), due.time())
            _store(lambda every: [{**r, "due": due.isoformat(timespec="seconds")} if r["id"] == item["id"] else r for r in every])
            return {"reply": f"Moved: {item['text']}, {spoken(due)}, {{you}}."}
    return None


def handle(text: str) -> dict | str | None:
    global _asking
    said = skills.clean(text)

    if re.fullmatch(r"(?:(?:what(?:'s| are| is)?|show(?: me)?|read|list|check|tell me)(?: all)?(?: of)?(?: my| the)? reminders|"
                    r"(?:do i have|have i got) (?:any )?reminders|what (?:do i have|are you going) to remind me(?: about)?)", said):
        found = [r for r in items() if r.get("kind") != "heads"]
        if not found:
            return "You have no reminders, {you}."
        words = " ".join(f"{r['text']}, {_every(r['repeat']) + ', next ' if r.get('repeat') else ''}{spoken(dt.datetime.fromisoformat(r['due']))}."
                         for r in found[:6])
        return f"You have {len(found)} reminder{'s' if len(found) != 1 else ''}. {words}"
    if re.fullmatch(r"(?:cancel|delete|clear|remove|forget|stop)(?: all)?(?: of)?(?: my| the)? reminders", said):
        count = len([r for r in items() if r.get("kind") != "heads"])
        _store(lambda old: [])
        return f"Cleared {count} reminder{'s' if count != 1 else ''}, {{you}}." if count else "There were no reminders, {you}."
    found = re.fullmatch(r"(?:cancel|delete|remove|forget)(?: my| the| that)? (?:reminder (?:about |to |for )?(.+)|(.+?) reminder|(last reminder|that reminder|reminder))", said)
    if found:
        wanted = found.group(1) or found.group(2) or ""
        every = items()
        if found.group(3) or wanted in ("last", "that"):
            match = next((r for r in every if _last and r["id"] == _last[1]), None) or (max(every, key=lambda r: r["id"]) if every else None)
        else:
            words = [w for w in re.findall(r"\w+", wanted) if w not in ("my", "the", "a", "your")]
            match = next((r for r in every if words and all(w in r["text"] for w in words)), None)
        if not match:
            return "I couldn't find that reminder, {you}."
        _store(lambda old: [r for r in old if r["id"] != match["id"] and not (match.get("deadline") and r["text"] == match["text"])])
        return f"Cancelled the reminder to {match['text']}, {{you}}."

    if re.fullmatch(r"(?:what (?:did|have) i (?:forget|forgotten|miss|missed)|did i (?:forget|miss) (?:anything|something)|"
                    r"am i (?:late|behind)(?: (?:on|for) (?:anything|something))?|what(?:'s| is) (?:overdue|late|due)(?: soon)?|"
                    r"(?:what are|show|list)(?: me)?(?: my)? deadlines)", said):
        return forgotten()
    if re.fullmatch(r"(?:stop|don'?t) call(?:ing)? me(?: (?:about|for) (?:reminders|deadlines))?|turn off (?:reminder )?calls", said):
        data = skills.load()
        data["call_me"] = False
        skills.save(data)
        return "I'll just show a notice from now on, {you}. Say call me for reminders to switch calls back."
    if re.fullmatch(r"call me (?:for|about)(?: my)? (?:reminders|deadlines)|turn on (?:reminder )?calls", said):
        data = skills.load()
        data["call_me"] = True
        skills.save(data)
        return "I'll call you for reminders and deadlines, {you}."

    # deadlines: "my homework is due friday at 5", "i have a project due tomorrow", "add a deadline ..."
    deadline = (re.fullmatch(r"(?:(?:add|set|make|create)(?: me)? (?:a )?deadline(?: for| to| that)?|(?:the |my )?deadline (?:for|to)) (?P<what>.+?)(?: is)?(?P<when> (?:on|at|by|in|next|this|tomorrow|tonight|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday).*)", said)
                or re.fullmatch(r"(?:i have (?:got )?|i'?ve got |)(?:a |an |my |the )?(?P<what>.+?) (?:is |that'?s )?due (?P<when>.+)", said))
    if deadline and not re.match(r"(?:what|when|is|are|do|does|did|how|why|who)\b", said):
        due, _, left = when(deadline.group("when"))
        if due and len(_tidy(left)) < 12:
            task = _tidy(deadline.group("what")).removeprefix("your ").removeprefix("a ")
            add_deadline(task, due)
            return {"reply": f"Deadline saved: {task}, due {spoken(due)}. I'll warn you beforehand and call you if it's late, {{you}}."}

    # making one: "remind me ...", "tomorrow remind me to ...", "i need to remember to ..."
    found = (re.fullmatch(rf"(?P<lead>){ASK}\b(?P<rest>.*)", said) or re.fullmatch(rf"(?P<lead>.*?) {ASK}\b(?P<rest>.*)", said)
             or re.fullmatch(r"(?P<lead>)i (?:need|have) to remember to (?P<rest>.+)", said))
    if not found:
        return None
    lead = found.group("lead") or ""
    if lead and not re.fullmatch(r"(?:tomorrow|tonight|today|in .+|at .+|on .+|every .+|next .+|this .+|(?:can|could|will|would) you|i (?:want|need) you to)", lead):
        return None  # talking about reminders, not asking for one
    if lead.endswith("you") or lead.startswith("i "):
        lead = ""
    due, repeat, task = when(f"{lead} {found.group('rest')}".strip())
    task = _tidy(task)
    if not task:
        if not due:
            return {"reply": "What should I remind you about, {you}? Say: remind me to, then the thing and when."}
        task = "check in with me"
    if not due:
        _asking = (time.time(), task, repeat)
        return {"reply": f"When should I remind you to {task}, {{you}}?", "effect": "ask"}
    return _make(task, due, repeat)
