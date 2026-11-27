"""Dates JARVIS works out exactly, so the AI never has to guess: holidays, countdowns and weekdays.

Nothing here goes online.
"""
from __future__ import annotations

import datetime as dt
import re

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _nth(year: int, month: int, weekday: int, n: int) -> dt.date:
    """The nth Monday (and so on) of a month; n = -1 means the last one."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta((weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(1)
    return last - dt.timedelta((last.weekday() - weekday) % 7)


def easter(year: int) -> dt.date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return dt.date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def _thanksgiving(year: int) -> dt.date:
    return _nth(year, 11, 3, 4)


def _fixed(month: int, day: int):
    return lambda year: dt.date(year, month, day)


# spoken name: (how to find it in any year, other ways of saying it)
HOLIDAYS = {
    "New Year's Day": (_fixed(1, 1), "new years|new year|new years day"),
    "Martin Luther King Day": (lambda y: _nth(y, 1, 0, 3), "martin luther king|martin luther king jr day|mlk day|mlk"),
    "Groundhog Day": (_fixed(2, 2), "groundhog"),
    "Valentine's Day": (_fixed(2, 14), "valentines|valentine|valentines day"),
    "Presidents' Day": (lambda y: _nth(y, 2, 0, 3), "presidents day|president day"),
    "St. Patrick's Day": (_fixed(3, 17), "st patricks|st patricks day|saint patricks day|saint patricks|st paddys day"),
    "April Fools' Day": (_fixed(4, 1), "april fools|april fools day|april fool|april fool day"),
    "Easter": (easter, "easter sunday|easter day"),
    "Earth Day": (_fixed(4, 22), "earth day"),
    "Cinco de Mayo": (_fixed(5, 5), "cinco de mayo"),
    "Mother's Day": (lambda y: _nth(y, 5, 6, 2), "mothers day|mother day|moms day|mom day"),
    "Memorial Day": (lambda y: _nth(y, 5, 0, -1), "memorial day"),
    "Flag Day": (_fixed(6, 14), "flag day"),
    "Juneteenth": (_fixed(6, 19), "june teenth"),
    "Father's Day": (lambda y: _nth(y, 6, 6, 3), "fathers day|father day|dads day|dad day"),
    "Independence Day": (_fixed(7, 4), "independence day|fourth of july|4th of july|july fourth|the fourth"),
    "Labor Day": (lambda y: _nth(y, 9, 0, 1), "labor day|labour day"),
    "Columbus Day": (lambda y: _nth(y, 10, 0, 2), "columbus day|indigenous peoples day"),
    "Halloween": (_fixed(10, 31), "halloween|hallowe en|holloween|haloween|hallow een"),
    "Veterans Day": (_fixed(11, 11), "veterans day|veteran day"),
    "Thanksgiving": (_thanksgiving, "thanksgiving day|thanks giving|turkey day"),
    "Black Friday": (lambda y: _thanksgiving(y) + dt.timedelta(1), "black friday"),
    "Cyber Monday": (lambda y: _thanksgiving(y) + dt.timedelta(4), "cyber monday"),
    "Christmas Eve": (_fixed(12, 24), "christmas eve|xmas eve|x mas eve"),
    "Christmas": (_fixed(12, 25), "christmas day|xmas|x mas|christ mas"),
    "New Year's Eve": (_fixed(12, 31), "new years eve|new year eve"),
}


def _plain(text: str) -> str:
    text = text.lower().replace("’", "").replace("'", "").replace(".", "").replace("-", " ")
    return " ".join(text.split())


_NAMES = {_plain(alias): name for name, (_, others) in HOLIDAYS.items() for alias in [name, *others.split("|")]}


def long_date(date: dt.date) -> str:
    return f"{date:%A}, {date:%B} {date.day}, {date.year}"


def _next(rule, today: dt.date) -> dt.date:
    date = rule(today.year)
    return date if date >= today else rule(today.year + 1)


def upcoming(count: int = 40, today: dt.date | None = None) -> list[tuple[str, dt.date]]:
    """The next time each holiday comes round, soonest first."""
    today = today or dt.date.today()
    return sorted(((name, _next(rule, today)) for name, (rule, _) in HOLIDAYS.items()), key=lambda x: x[1])[:count]


def mentioned(text: str, today: dt.date | None = None) -> list[tuple[str, dt.date]]:
    """The holidays named in a sentence, with the next time each comes round."""
    today = today or dt.date.today()
    said = f" {_plain(text)} "
    found = []
    for alias, name in sorted(_NAMES.items(), key=lambda x: -len(x[0])):
        if f" {alias} " in said.replace("?", " ").replace(",", " "):
            said = said.replace(alias, " ")
            if name not in [n for n, _ in found]:
                found.append((name, _next(HOLIDAYS[name][0], today)))
    return found


def _written(text: str) -> tuple[int, int, int | None] | None:
    """'june 8', '8th of june 2030' as (month, day, year)."""
    text = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", text)
    text = " ".join(w for w in text.split() if w not in ("the", "of", "on"))
    month = "|".join(MONTHS)
    found = re.fullmatch(rf"({month}) (\d{{1,2}})(?: (\d{{4}}))?", text)
    if found:
        name, day, year = found.groups()
    else:
        found = re.fullmatch(rf"(\d{{1,2}}) ({month})(?: (\d{{4}}))?", text)
        if not found:
            return None
        day, name, year = found.groups()
    return MONTHS.index(name) + 1, int(day), int(year) if year else None


def find(what: str, saved: list[dict], memory: list[str], today: dt.date) -> tuple[str, dt.date] | None:
    """Turn the words after 'when is' into (its name, its date), or None if it isn't a date we know."""
    what = _plain(what)
    what = re.sub(r"^(?:it |the next |next |this |the )", "", what)
    what = re.sub(r" (?:this year|again|day of the week|fall|happen|start|on)$", "", what)
    year = None
    ending = re.search(r" (?:(?:in |of )?(\d{4})|(next year))$", what)
    if ending and not re.search(r"\d{1,2} \d{4}$|(?:" + "|".join(MONTHS) + r") \d{4}$", what):
        year = int(ending.group(1)) if ending.group(1) else today.year + 1
        what = what[:ending.start()]
        if not 1900 <= year <= 2200:
            return None

    # something the user asked us to count down to, or told us about themselves
    mine = re.sub(r"^my ", "", what)
    for item in saved:
        name = _plain(str(item.get("name", "")))
        if name and re.sub(r"^my ", "", name) == mine:
            try:
                return str(item["name"]), dt.date.fromisoformat(item["date"])
            except (KeyError, ValueError):
                continue
    if what.startswith("my "):
        for fact in reversed(memory):
            told = re.fullmatch(rf"my {re.escape(mine)} is (?:on )?(.+)", _plain(fact))
            written = _written(told.group(1)) if told else None
            if written:
                try:
                    return f"your {mine}", _next(lambda y: dt.date(y, written[0], written[1]), today)
                except ValueError:
                    pass

    name = _NAMES.get(what) or _NAMES.get(f"{what} day")
    if name:
        rule = HOLIDAYS[name][0]
        return name, rule(year) if year else _next(rule, today)
    written = _written(what)
    if written:
        month, day, given = written
        given = given or year
        try:
            date = dt.date(given, month, day) if given else _next(lambda y: dt.date(y, month, day), today)
        except ValueError:
            return None
        return f"{MONTHS[month - 1].title()} {day}", date
    if what in ("tomorrow", "yesterday"):
        return what, today + dt.timedelta(1 if what == "tomorrow" else -1)
    if what == "weekend":
        return "the weekend", today + dt.timedelta((5 - today.weekday()) % 7)
    if what in WEEKDAYS:
        return what.title(), today + dt.timedelta((WEEKDAYS.index(what) - today.weekday() - 1) % 7 + 1)
    return None


def _away(days: int) -> str:
    if days == 0:
        return "That's today"
    if days == 1:
        return "That's tomorrow"
    if days == -1:
        return "That was yesterday"
    return f"That's {days:,} days away" if days > 0 else f"That was {-days:,} days ago"


def answer(said: str, saved: list[dict], memory: list[str], today: dt.date | None = None) -> str | None:
    """Answer a question about a date, or None so something else can."""
    today = today or dt.date.today()
    said = _plain(said.replace("?", ""))
    said = re.sub(r"^(?:(?:do you know|tell me|can you tell me) )", "", said)
    said = re.sub(r"^when (?!is |was |will |does )(.+) is$", r"when is \1", said)  # "do you know when halloween is"
    said = re.sub(r"^how (?:far away|soon|far off) is ", "how long until ", said)

    # "what's the date in 100 days", "what day will it be in 3 weeks"
    ahead = re.fullmatch(r"what(?:s| is| will be)? (?:the )?(?:date|day)(?: is it| will it be)?(?: be)? (?:in )?(\d{1,5}) "
                         r"(days?|weeks?)(?: from (?:now|today))?", said)
    if ahead:
        date = today + dt.timedelta(int(ahead.group(1)) * (7 if ahead.group(2).startswith("week") else 1))
        return f"{long_date(date)}, {{you}}."
    near = re.fullmatch(r"what(?:s| is)? (?:the )?(?:date|day) (?:is |was |will it be )?(tomorrow|yesterday)|"
                        r"what(?:s| is)? (tomorrow|yesterday)s date|what (?:day|date) (?:is|was) (tomorrow|yesterday)", said)
    if near:
        word = next(g for g in near.groups() if g)
        date = today + dt.timedelta(1 if word == "tomorrow" else -1)
        return f"{word.title()} {'is' if word == 'tomorrow' else 'was'} {long_date(date)}, {{you}}."

    month = "|".join(MONTHS)
    stamp = rf"((?:{month}) \d{{1,2}}(?:st|nd|rd|th)?(?: \d{{4}})|\d{{1,2}}(?:st|nd|rd|th)? (?:of )?(?:{month}) \d{{4}})"
    # "what day of the week was I born if my birthday is march 3 2014", "how old am I if I was born on ..."
    full = re.search(stamp, said)
    if full and re.search(r"^(?:what day(?: of the week)?\b|how old\b)|\bhow old am i\b", said):
        written = _written(full.group(1))
        try:
            date = dt.date(written[2], written[0], written[1]) if written and written[2] else None
        except ValueError:
            date = None
        if date and "how old" in said:
            years = today.year - date.year - ((today.month, today.day) < (date.month, date.day))
            return f"Born {long_date(date)}, that makes you {years}, {{you}}." if years >= 0 else None
        if date:
            return f"{long_date(date).split(',', 1)[1].strip()} {'was' if date < today else 'is'} a {date:%A}, {{you}}."
    between = re.fullmatch(r"how (?:many|much) (days|weeks)(?: is it| are there| are)?(?: there)? (?:from|between) (.+?) (?:to|and|until|till) (.+)", said)
    if between:
        first = find(between.group(2), saved, memory, today)
        second = find(between.group(3), saved, memory, first[1]) if first else None
        if first and second:
            days = abs((second[1] - first[1]).days)
            if between.group(1) == "weeks":
                return f"{days // 7} weeks and {days % 7} days from {first[0]} to {second[0]}, {{you}}."
            return f"{days:,} days from {first[0]} to {second[0]}, {{you}}."

    counting = re.fullmatch(r"(?:how (?:many|much) (?P<unit>days|weeks|sleeps|time)(?: are| is)?(?: there)?(?: left)?|how long(?: is it| do (?:i|we) have)?|"
                            r"(?:the )?(?:number of )?days|count ?down) (?:until|till|til|to|before|for) (?P<what>.+)", said)
    since = re.fullmatch(r"(?:how (?:many days|long)(?: has it been| is it)?) since (?P<what>.+)", said)
    asking = re.fullmatch(r"(?:when(?:s| is| was| will| does)?(?: be)?|what (?:day|date)(?: of the week)?(?: is| was| will| does)?|"
                          r"whats the date (?:of|for)|what is the date (?:of|for)) (?P<what>.+?)(?: be)?(?: on)?", said)
    found_by = counting or since or asking
    if not found_by:
        return None
    found = find(found_by.group("what"), saved, memory, today)
    if not found:
        return None
    name, date = found
    past = since or (asking and re.match(r"(?:when|what (?:day|date)(?: of the week)?) was ", said))
    if past and date > today:
        # asking about the last time it came round
        earlier = find(f"{found_by.group('what')} {date.year - 1}", saved, memory, today)
        if earlier and earlier[1] <= today:
            name, date = earlier
        else:
            try:
                date = date.replace(year=date.year - 1)
            except ValueError:
                return None
    days = (date - today).days
    name = name[0].upper() + name[1:]
    if counting:
        if days == 0:
            return f"{name} is today, {{you}}."
        if days < 0:
            return f"{name} was {-days:,} days ago, {{you}}."
        if counting.group("unit") == "weeks":
            weeks, spare = divmod(days, 7)
            extra = f" and {spare} day{'s' if spare != 1 else ''}" if spare else ""
            return f"{weeks} week{'s' if weeks != 1 else ''}{extra} until {name}, {{you}}."
        return f"{days:,} day{'s' if days != 1 else ''} until {name}, {{you}}. It's on {long_date(date)}."
    if since:
        return f"{-days:,} days since {name}, {{you}}."
    if name in ("Tomorrow", "Yesterday"):
        return f"{name} {'is' if days > 0 else 'was'} {long_date(date)}, {{you}}."
    return f"{name} {'was' if days < 0 else 'is'} on {long_date(date)}, {{you}}. {_away(days)}."
