"""More things JARVIS can do: conversions, the time anywhere, tomorrow's weather, directions,
choosing for you, and routines you teach him ("when I say game time, open Discord and Roblox").

Only a city name is sent anywhere (to the free Open-Meteo service). Maps open in your browser.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import urllib.parse

import browsing
import skills

# unit: (what it measures, size in the base unit, how people say it)
UNITS = {
    "inch": ("length", 0.0254, "inch|inches"), "foot": ("length", 0.3048, "foot|feet|ft"),
    "yard": ("length", 0.9144, "yard|yards"), "mile": ("length", 1609.344, "mile|miles"),
    "millimeter": ("length", 0.001, "millimeter|millimeters|mm"), "centimeter": ("length", 0.01, "centimeter|centimeters|cm"),
    "meter": ("length", 1.0, "meter|meters|metre|metres"), "kilometer": ("length", 1000.0, "kilometer|kilometers|kilometre|kilometres|km|kms|k"),
    "ounce": ("weight", 0.028349523125, "ounce|ounces|oz"), "pound": ("weight", 0.45359237, "pound|pounds|lb|lbs"),
    "gram": ("weight", 0.001, "gram|grams"), "kilogram": ("weight", 1.0, "kilogram|kilograms|kilo|kilos|kg|kgs"),
    "ton": ("weight", 907.18474, "ton|tons"),
    "teaspoon": ("volume", 0.00492892159375, "teaspoon|teaspoons|tsp"), "tablespoon": ("volume", 0.01478676478125, "tablespoon|tablespoons|tbsp"),
    "cup": ("volume", 0.2365882365, "cup|cups"), "pint": ("volume", 0.473176473, "pint|pints"),
    "quart": ("volume", 0.946352946, "quart|quarts"), "gallon": ("volume", 3.785411784, "gallon|gallons"),
    "liter": ("volume", 1.0, "liter|liters|litre|litres"), "milliliter": ("volume", 0.001, "milliliter|milliliters|ml"),
    "second": ("time", 1.0, "second|seconds"), "minute": ("time", 60.0, "minute|minutes"), "hour": ("time", 3600.0, "hour|hours"),
    "day": ("time", 86400.0, "day|days"), "week": ("time", 604800.0, "week|weeks"), "year": ("time", 31557600.0, "year|years"),
    "mile per hour": ("speed", 0.44704, "mph|miles per hour|miles an hour"),
    "kilometer per hour": ("speed", 1 / 3.6, "kph|kmh|kilometers per hour|kilometers an hour"),
    "celsius": ("heat", 0, "celsius|centigrade|degrees celsius|degrees c|c"),
    "fahrenheit": ("heat", 0, "fahrenheit|degrees fahrenheit|degrees f|f"),
    "kelvin": ("heat", 0, "kelvin|kelvins|degrees kelvin"),
    "nautical mile": ("length", 1852.0, "nautical mile|nautical miles"),
    "light year": ("length", 9.4607304725808e15, "light year|light years|lightyear|lightyears"),
    "milligram": ("weight", 1e-6, "milligram|milligrams|mg"), "stone": ("weight", 6.35029318, "stone|stones"),
    "metric ton": ("weight", 1000.0, "metric ton|metric tons|tonne|tonnes"),
    "fluid ounce": ("volume", 0.0295735295625, "fluid ounce|fluid ounces|fl oz"),
    "millisecond": ("time", 0.001, "millisecond|milliseconds|ms"), "month": ("time", 2629800.0, "month|months"),
    "decade": ("time", 315576000.0, "decade|decades"), "century": ("time", 3155760000.0, "century|centuries"),
    "knot": ("speed", 0.514444, "knot|knots"), "meter per second": ("speed", 1.0, "meters per second|meter per second|m/s"),
    "square inch": ("area", 0.00064516, "square inch|square inches|sq in"),
    "square foot": ("area", 0.09290304, "square foot|square feet|sq ft|sqft"),
    "square yard": ("area", 0.83612736, "square yard|square yards"),
    "square meter": ("area", 1.0, "square meter|square meters|square metre|square metres|sq m"),
    "acre": ("area", 4046.8564224, "acre|acres"), "hectare": ("area", 10000.0, "hectare|hectares"),
    "square kilometer": ("area", 1e6, "square kilometer|square kilometers|square km|sq km"),
    "square mile": ("area", 2589988.110336, "square mile|square miles|sq mi"),
    "bit": ("data", 0.125, "bit|bits"), "byte": ("data", 1.0, "byte|bytes"),
    "kilobyte": ("data", 1e3, "kilobyte|kilobytes|kb"), "megabyte": ("data", 1e6, "megabyte|megabytes|mb|megs"),
    "gigabyte": ("data", 1e9, "gigabyte|gigabytes|gb|gigs|gig"), "terabyte": ("data", 1e12, "terabyte|terabytes|tb"),
}
_SPOKEN = {alias: name for name, (_, _, others) in UNITS.items() for alias in others.split("|")}
_UNIT = "|".join(sorted(map(re.escape, _SPOKEN), key=len, reverse=True))
_AMOUNT = r"-?\d[\d,]*(?:\.\d+)?|half an?|an?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|fifty|hundred"
PLURAL = {"inch": "inches", "foot": "feet", "mile per hour": "miles per hour", "kilometer per hour": "kilometers per hour",
          "celsius": "degrees Celsius", "fahrenheit": "degrees Fahrenheit", "kelvin": "kelvin", "square foot": "square feet",
          "square inch": "square inches", "century": "centuries", "stone": "stone", "meter per second": "meters per second"}


def _amount(words: str) -> float:
    if words.startswith("half"):
        return 0.5
    if words == "hundred":
        return 100.0
    return float(skills.NUMBERS.get(words, str(words).replace(",", "")))


def _number(value: float) -> str:
    for size, word in ((1e15, "quadrillion"), (1e12, "trillion"), (1e9, "billion")):
        if abs(value) >= size:
            return f"{value / size:.3g} {word}"  # 11.8 trillion, not 14 digits
    if value and abs(value) < 0.01:
        return f"{value:.4g}"
    return f"{round(value, 2):,.2f}".rstrip("0").rstrip(".")


def _called(unit: str, value: float) -> str:
    if unit in ("celsius", "fahrenheit", "kelvin"):
        return PLURAL[unit]
    return unit if value == 1 else PLURAL.get(unit, unit + "s")


def convert(said: str) -> str | None:
    found = re.fullmatch(rf"(?:(?:convert|change|what(?:'s| is| are)|how much is) )?({_AMOUNT}) ?({_UNIT}) (?:to|into|in|as) ({_UNIT})", said)
    if found:
        amount, source, target = found.groups()
    else:
        found = (re.fullmatch(rf"how many ({_UNIT}) (?:are |is )?(?:there )?(?:in|make(?: up)?) (?:({_AMOUNT}) )?({_UNIT})", said))
        if not found:
            return None
        target, amount, source = found.groups()
    source, target = _SPOKEN[source], _SPOKEN[target]
    value = _amount(amount or "one")
    if UNITS[source][0] != UNITS[target][0]:
        return f"Those measure different things, {{you}}: {UNITS[source][0]} and {UNITS[target][0]}."
    if UNITS[source][0] == "heat":
        warm = value if source == "celsius" else (value - 32) * 5 / 9 if source == "fahrenheit" else value - 273.15
        result = warm if target == "celsius" else warm * 9 / 5 + 32 if target == "fahrenheit" else warm + 273.15
    else:
        result = value * UNITS[source][1] / UNITS[target][1]
    return f"{_number(value)} {_called(source, value)} is {_number(result)} {_called(target, result)}, {{you}}."


# ---------------------------------------------------------------- places

STATES = {"fl": "florida", "ca": "california", "ny": "new york", "tx": "texas", "ga": "georgia"}


def _place(name: str) -> dict | None:
    def search(words: str) -> list:
        query = urllib.parse.urlencode({"name": words, "count": 10})
        return json.loads(skills._get(f"https://geocoding-api.open-meteo.com/v1/search?{query}")).get("results") or []

    def fetch():
        town, _, region = name.partition(" in ")
        found, words = search(town.strip()), town.split()
        cut = len(words) - 1
        while not found and cut >= 1 and not region:
            # "salt lake city utah": try fewer words, the rest being where it is
            found = search(" ".join(words[:cut]))
            if found:
                region = STATES.get(words[-1], " ".join(words[cut:]))
            cut -= 1
        if not found:
            return None
        return next((p for p in found if region and region in str(p.get("admin1", "")).lower()), found[0])
    return skills._cached(f"place:{name}", 86400, fetch)


def _forecast(place: dict, key: str) -> dict | None:
    def fetch():
        query = urllib.parse.urlencode({
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 2,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "temperature_unit": "fahrenheit"})
        return json.loads(skills._get(f"https://api.open-meteo.com/v1/forecast?{query}"))
    return skills._cached(f"weather:forecast:{key}", 600, fetch)


def time_in(city: str) -> str | None:
    place = _place(city)
    data = _forecast(place, city) if place else None
    if not data:
        return None
    there = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=data.get("utc_offset_seconds", 0))
    return f"It's {there.strftime('%I:%M %p').lstrip('0')} on {there.strftime('%A')} in {place['name']}, {{you}}."


def tomorrow(city: str, rain_only: bool) -> str:
    if not city:
        return "Tell me your city first, {you}. Say: set my city to, and then its name."
    place = _place(city.split(" in ")[0])
    data = _forecast(place, city) if place else None
    if not data:
        return f"I couldn't get the forecast for {city}, {{you}}."
    day = data["daily"]
    rain = day["precipitation_probability_max"][1] or 0
    if rain_only:
        verdict = "Take an umbrella" if rain >= 50 else "Maybe pack a jacket" if rain >= 25 else "You should stay dry"
        return f"{verdict}, {{you}}. There's a {rain} percent chance of rain tomorrow in {place['name']}."
    return (f"Tomorrow in {place['name']} looks {skills.SKY.get(day['weather_code'][1], 'mixed')}, with a high of "
            f"{round(day['temperature_2m_max'][1])}, a low of {round(day['temperature_2m_min'][1])} and a {rain} percent "
            "chance of rain, {you}.")


# ---------------------------------------------------------------- routines

ROUTINE_VERBS = r"(?:open|go to|visit|close|play|set|turn|pull up|show|start|launch|take|remind|add|check|search|google|mute|volume|full screen)"


def teach(said: str) -> str | None:
    """Make, list and forget routines."""
    wake = re.fullmatch(rf"(?:when(?:ever)?|every time|each time) i (?:wake you(?: up)?|get home|come home|say (?:wake up )?dadd?y'?s? (?:is )?home)"
                        rf" (?:then )?(?:i want you to |you )?({ROUTINE_VERBS}\b.*)", said)
    if wake:
        data = skills.load()
        data["on_wake"] = wake.group(1)
        skills.save(data)
        return f"Done. When you say daddy's home, I'll {wake.group(1)}, {{you}}."
    if re.fullmatch(r"(?:forget|delete|clear|stop)(?: my| the)? (?:wake(?: up)?|welcome(?: home)?|home) (?:routine|jobs?)", said):
        data = skills.load()
        data.pop("on_wake", None)
        skills.save(data)
        return "Just the greeting from now on, {you}."
    made = (re.fullmatch(rf"(?:when(?:ever)?|if) i say (.+?) (?:then )?(?:i want you to |you )?({ROUTINE_VERBS}\b.*)", said)
            or re.fullmatch(rf"(?:make|create|add) (?:a )?routine (?:called|named) (.+?) (?:that|to) ({ROUTINE_VERBS}\b.*)", said))
    if made:
        phrase, commands = made.group(1).strip(" \"'"), made.group(2).strip()
        if len(phrase) < 3 or re.fullmatch(rf"(?:hey )?jarvis|stop|do it|{ROUTINE_VERBS}", phrase):
            return "Pick a different phrase for that one, {you}."
        data = skills.load()
        data["routines"] = {**data.get("routines", {}), phrase: commands}
        skills.save(data)
        return f"Learned it, {{you}}. Say {phrase}, and I'll {commands}."
    routines = skills.load().get("routines", {})
    if re.fullmatch(r"(?:what|list|show|read|tell me)(?: me)?(?: are)?(?: my| the)? routines(?: do i have)?", said):
        if not routines:
            return "No routines yet, {you}. Say: when I say game time, open Discord and Roblox."
        return " ".join(f"{phrase}: {commands}." for phrase, commands in list(routines.items())[:6])
    forget = re.fullmatch(r"(?:forget|delete|remove) (?:the |my )?(?:routine (?:called |named )?(.+)|(.+?) routine)", said)
    if forget:
        phrase = forget.group(1) or forget.group(2)
        data = skills.load()
        if data.get("routines", {}).pop(phrase, None) is None:
            return f"I don't have a routine called {phrase}, {{you}}."
        skills.save(data)
        return f"Forgotten, {{you}}. {phrase} does nothing now."
    return None


def routine_for(said: str) -> str | None:
    """The commands to run if what was said is one of the user's routine phrases."""
    routines = skills.load().get("routines", {})
    return routines.get(said) or routines.get(re.sub(r"^(?:run|do|start) (?:the |my )?| routine$", "", said))


# ---------------------------------------------------------------- everything else

def handle(text: str) -> str | dict | None:
    said = skills.clean(text)
    done = teach(said) or convert(said)
    if done:
        return done

    found = re.fullmatch(r"(?:what(?:'s| is)? ?(?:the )?time(?: is it)?|what time is it) in (.+?)(?: right now)?", said)
    if found:
        return time_in(found.group(1))

    found = re.fullmatch(r"(?:(?:what(?:'s| is| will)|how(?:'s| is| will)|check|tell me)(?: the)? )?(?:the )?(?:weather|forecast)"
                         r"(?: be)?(?: like)?(?: for)? tomorrow(?: (?:in|for) (.+))?(?: be(?: like)?)?|"
                         r"(?:what(?:'s| is) )?tomorrow'?s (?:weather|forecast)(?: (?:in|for) (.+))?", said)
    if found:
        return tomorrow(found.group(1) or found.group(2) or skills.load()["city"], False)
    found = re.fullmatch(r"(?:will it|is it going to|is it gonna) rain tomorrow(?: in (.+))?|do i need an umbrella tomorrow", said)
    if found:
        return tomorrow(found.group(1) or skills.load()["city"], True)

    found = re.fullmatch(r"(?:(?:get|give|show)(?: me)? )?directions (?:to|for) (.+)", said)
    if found:
        url = "https://www.google.com/maps/dir/?api=1&destination=" + urllib.parse.quote_plus(found.group(1))
        return browsing._ask_or_open([(f"directions to {found.group(1)}", url)])

    found = re.fullmatch(r"(?:pick|choose|give me)(?: me)? (?:a )?(?:random )?number (?:between|from) (\d{1,9}) (?:and|to) (\d{1,9})", said)
    if found:
        low, high = sorted(map(int, found.groups()))
        return f"{random.randint(low, high):,}, {{you}}."
    found = re.fullmatch(r"(?:pick|choose|decide)(?: one)?(?: for me)?(?: between)? (.+?) or (.+)", said)
    if found:
        choice = random.choice(found.groups())
        return f"I'd go with {choice}, {{you}}."
    return None
