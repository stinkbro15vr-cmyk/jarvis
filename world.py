"""Live answers from free public services, without using any AI questions: sports scores, translations, recipes,
Pokemon, sunrise and sunset, air quality, the moon, fun facts, news about anything, tips and the newest download.

Only what the question needs (a team, a word, a dish, a city) is sent, to the service that answers it.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import random
import re
import urllib.parse

import extras
import more
import skills

# ---------------------------------------------------------------- helpers


def _json(url: str, age: float = 60):
    return skills._cached(f"world:{url}", age, lambda: json.loads(skills._get(url)))


def _clean(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def _city() -> dict | None:
    city = skills.load().get("city")
    return extras._place(city.split(" in ")[0]) if city else None


# ---------------------------------------------------------------- sports (ESPN's public scoreboards)

LEAGUES = {"nfl": "football/nfl", "nba": "basketball/nba", "nhl": "hockey/nhl", "college football": "football/college-football",
           "mlb": "baseball/mlb", "wnba": "basketball/wnba", "college basketball": "basketball/mens-college-basketball",
           "mls": "soccer/usa.1", "premier league": "soccer/eng.1"}
SAID_LEAGUE = {"football": "nfl", "basketball": "nba", "hockey": "nhl", "baseball": "mlb", "soccer": "premier league",
               "ncaa football": "college football", "cfb": "college football", "march madness": "college basketball",
               "epl": "premier league"}


def _games(league: str) -> list[dict]:
    data = _json(f"https://site.api.espn.com/apis/site/v2/sports/{LEAGUES[league]}/scoreboard", 60) or {}
    return data.get("events", [])


def _sides(event: dict) -> tuple[dict, dict]:
    teams = event["competitions"][0]["competitors"]
    home = next(t for t in teams if t.get("homeAway") == "home")
    away = next(t for t in teams if t is not home)
    return away, home


def game_line(event: dict) -> str:
    away, home = _sides(event)
    name = lambda t: t["team"].get("shortDisplayName") or t["team"].get("displayName", "?")  # noqa: E731
    status = event.get("status", {}).get("type", {})
    state, detail = status.get("state"), status.get("shortDetail", "")
    if state == "pre":
        when = re.sub(r"\s+[A-Z]{2,4}$", "", detail.split(" - ")[-1])
        return f"{name(away)} at {name(home)}, {when}."
    first, second = sorted((away, home), key=lambda t: -int(t.get("score") or 0))
    score = f"{name(first)} {first.get('score', 0)}, {name(second)} {second.get('score', 0)}"
    if state == "post":
        return f"Final: {score}."
    return f"{score}, {detail}."


def _team_game(words: str) -> tuple[str, dict] | None:
    wanted = words.lower().strip()
    for league in LEAGUES:
        try:
            games = _games(league)
        except (OSError, ValueError):
            continue
        for event in games:
            for side in _sides(event):
                team = side["team"]
                names = {str(team.get(k, "")).lower() for k in ("displayName", "shortDisplayName", "name", "abbreviation", "location")}
                if wanted in names or any(wanted == n.split()[-1] for n in names if n):
                    return league, event
    return None


def sports(said: str) -> str | None:
    found = re.fullmatch(r"(?:what(?:'s| are| is) (?:the )?|show me (?:the )?|give me (?:the )?|any )?"
                         r"(nfl|nba|nhl|mlb|wnba|mls|premier league|epl|college football|college basketball|ncaa football|"
                         r"football|basketball|hockey|baseball|soccer|cfb) (?:scores?|games?|results?)(?: (?:today|tonight|right now))?"
                         r"|who(?:'s| is) playing (?:today|tonight)(?: in the (nfl|nba|nhl|mlb))?", said)
    if found:
        league = found.group(1) or found.group(2) or "nfl"
        league = SAID_LEAGUE.get(league, league)
        try:
            games = _games(league)
        except (OSError, ValueError):
            return "I couldn't reach the scores just now, {you}."
        if not games:
            return f"There are no {league.upper() if len(league) <= 4 else league} games on today's scoreboard, {{you}}."
        lines = [game_line(e) for e in games[:5]]
        more_games = f" And {len(games) - 5} more." if len(games) > 5 else ""
        return {"reply": " ".join(lines) + more_games, "panel": {"type": "info", "title": f"{league.upper()} scores",
                                                                 "lines": [game_line(e) for e in games[:16]]}}
    found = (re.fullmatch(r"(?:what(?:'s| is) the score (?:of|in) (?:the )?|score of (?:the )?|how (?:are|is|did) (?:the )?|"
                          r"did (?:the )?|who won (?:the )?|when (?:do|does|is) (?:the )?|are (?:the )?|is (?:the )?)"
                          r"([a-z0-9 .'&-]{2,40}?)(?: game| match)?(?: (?:doing|winning|losing|win|lose|play(?:ing)?|on|game))?"
                          r"(?: (?:today|tonight|last night|yesterday|right now|this week))?", said))
    if not found or not re.search(r"score|game|match|won|win|lose|losing|doing|play", said):
        return None
    words = re.sub(r"^(?:the )|(?:'s)$", "", found.group(1))
    if re.search(r"\b(?:you|your|i|me|my|we|us|our|it|things|everything|everyone|he|she|they|them|his|her|their)\b", words):
        return None  # "how are you doing" is a chat, not a team
    try:
        match = _team_game(words)
    except (OSError, ValueError, KeyError, StopIteration):
        return None
    if not match:
        return None
    return f"{game_line(match[1])[:-1]}, {{you}}."


# ---------------------------------------------------------------- translating (MyMemory)

LANGUAGES = {"spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt", "japanese": "ja",
             "chinese": "zh-CN", "mandarin": "zh-CN", "korean": "ko", "russian": "ru", "arabic": "ar", "hindi": "hi",
             "dutch": "nl", "greek": "el", "turkish": "tr", "polish": "pl", "swedish": "sv", "latin": "la", "hebrew": "he",
             "vietnamese": "vi", "tagalog": "tl", "filipino": "tl", "irish": "ga", "hawaiian": "haw", "ukrainian": "uk"}


def translate(said: str) -> str | None:
    langs = "|".join(LANGUAGES)
    found = (re.fullmatch(rf"(?:translate|say) (.{{1,200}}?) (?:in|into|to) ({langs})", said)
             or re.fullmatch(rf"how (?:do|would|can) (?:you|i|we) say (.{{1,200}}?) in ({langs})", said)
             or re.fullmatch(rf"what(?:'s| is) (.{{1,120}}?) in ({langs})", said)
             or re.fullmatch(rf"what does (.{{1,120}}?) mean in ({langs})", said))
    if not found:
        return None
    words, language = found.group(1).strip(" \"'"), found.group(2)
    query = urllib.parse.urlencode({"q": words, "langpair": f"en|{LANGUAGES[language]}"})
    try:
        data = _json(f"https://api.mymemory.translated.net/get?{query}", 86400)
        out = _clean(data["responseData"]["translatedText"])
    except (OSError, ValueError, KeyError, TypeError):
        return "I couldn't reach the translator just now, {you}."
    if not out or "MYMEMORY WARNING" in out.upper():
        return "The free translator is resting for today, {you}. Ask me again tomorrow."
    return f'In {language.capitalize()}, "{words}" is: {out}.'


# ---------------------------------------------------------------- recipes (TheMealDB)

def recipe(said: str) -> dict | None:
    found = re.fullmatch(r"(?:how (?:do|can|would|should) (?:i|you|we) (?:make|cook|bake)|(?:give me |show me |find me |get me )?"
                         r"(?:a |the )?recipe (?:for|of)|show me how to (?:make|cook|bake)|teach me (?:to|how to) (?:make|cook|bake)) "
                         r"(?:a |an |some |the )?(.{2,50})", said)
    if not found:
        return None
    dish = found.group(1)
    try:
        meals = _json("https://www.themealdb.com/api/json/v1/1/search.php?" + urllib.parse.urlencode({"s": dish}), 86400).get("meals") or []
    except (OSError, ValueError, AttributeError):
        return None
    if not meals:
        return None  # the AI can explain it instead
    meal = meals[0]
    parts = [f"{(meal.get(f'strMeasure{n}') or '').strip()} {meal.get(f'strIngredient{n}') or ''}".strip()
             for n in range(1, 21) if (meal.get(f"strIngredient{n}") or "").strip()]
    steps = [s.strip() for s in re.split(r"\r?\n+|(?<=\.)\s+(?=[A-Z])", meal.get("strInstructions") or "") if len(s.strip()) > 3]
    names = ", ".join(p.split(" ", 1)[-1] for p in parts[:3])
    reply = (f"{meal['strMeal']}: you need {len(parts)} ingredients, starting with {names}. The first step: "
             f"{steps[0] if steps else 'see the screen'} The whole recipe is on screen, {{you}}.")
    return {"reply": reply, "panel": {"type": "info", "title": meal["strMeal"], "image": meal.get("strMealThumb", ""),
                                      "lines": ["Ingredients: " + "; ".join(parts), *[f"{n}. {s}" for n, s in enumerate(steps[:14], 1)]],
                                      "link": meal.get("strSource") or meal.get("strYoutube") or ""}}


# ---------------------------------------------------------------- Pokemon (PokeAPI)

def pokemon(said: str) -> dict | None:
    found = (re.fullmatch(r"(?:tell me about|what(?:'s| is)|look up|show me|who(?:'s| is)) (?:the )?pok[eé]mon (?:called |named )?([a-z.' -]{2,30})", said)
             or re.fullmatch(r"pok[eé]dex(?: entry)?(?: for)? ([a-z.' -]{2,30})", said)
             or re.fullmatch(r"pok[eé]mon ([a-z.' -]{2,30})", said)
             or re.fullmatch(r"(?:what type (?:of pok[eé]mon )?is|what(?:'s| is) ([a-z.' -]{2,30})'?s type)(?: ([a-z.' -]{2,30}))?", said))
    if not found:
        return None
    name = next(g for g in found.groups() if g).strip().replace(" ", "-").replace(".", "").replace("'", "")
    try:
        data = _json(f"https://pokeapi.co/api/v2/pokemon/{urllib.parse.quote(name)}", 604800)
        species = _json(data["species"]["url"], 604800)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(data, dict) or "types" not in data:
        return None
    types = " and ".join(t["type"]["name"].capitalize() for t in data["types"])
    entry = next((_clean(f["flavor_text"]) for f in species.get("flavor_text_entries", []) if f["language"]["name"] == "en"), "")
    title = data["name"].replace("-", " ").title()
    reply = f"{title} is a{'n' if types[0] in 'AEIOU' else ''} {types} type Pokémon. {entry}"
    art = data.get("sprites", {}).get("other", {}).get("official-artwork", {}).get("front_default") or ""
    stats = ", ".join(f"{s['stat']['name'].replace('-', ' ')} {s['base_stat']}" for s in data.get("stats", []))
    return {"reply": reply, "panel": {"type": "info", "title": title, "image": art,
                                      "lines": [f"Type: {types}", f"Height {data['height'] / 10} m, weight {data['weight'] / 10} kg",
                                                f"Abilities: {', '.join(a['ability']['name'].replace('-', ' ') for a in data['abilities'])}",
                                                f"Stats: {stats}", entry]}}


# ---------------------------------------------------------------- sky and air

def sun(said: str) -> str | None:
    found = re.fullmatch(r"(?:when(?:'s| is| does| will)|what time(?:'s| is| does| will)?)(?: the)? (sunrise|sunset|sun (?:rise|set|come up|go down))"
                         r"(?: (today|tomorrow|tonight))?", said)
    if not found:
        return None
    place = _city()
    if not place:
        return "Tell me your city first, {you}. Say: set my city to, and then its name."
    day = 1 if found.group(2) == "tomorrow" else 0
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={place['latitude']}&longitude={place['longitude']}"
           "&daily=sunrise,sunset&timezone=auto&forecast_days=2")
    try:
        daily = _json(url, 3600)["daily"]
    except (OSError, ValueError, KeyError, TypeError):
        return "I couldn't get that just now, {you}."
    rising = "rise" in found.group(1) or "come up" in found.group(1)
    moment = dt.datetime.fromisoformat(daily["sunrise" if rising else "sunset"][day])
    return (f"{'Sunrise' if rising else 'Sunset'} {'tomorrow' if day else 'today'} in {place['name']} is at "
            f"{moment.strftime('%I:%M %p').lstrip('0')}, {{you}}.")


def air(said: str) -> str | None:
    found = re.fullmatch(r"(?:how(?:'s| is) |what(?:'s| is) )?(?:the )?air quality(?: like)?(?: (?:today|right now|outside))?(?: in (.+))?", said)
    if not found:
        return None
    place = extras._place(found.group(1)) if found.group(1) else _city()
    if not place:
        return "Tell me your city first, {you}. Say: set my city to, and then its name."
    url = (f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={place['latitude']}&longitude={place['longitude']}"
           "&current=us_aqi")
    try:
        aqi = int(_json(url, 1800)["current"]["us_aqi"])
    except (OSError, ValueError, KeyError, TypeError):
        return "I couldn't get the air quality just now, {you}."
    verdict = ("good" if aqi <= 50 else "okay" if aqi <= 100 else "unhealthy for sensitive people" if aqi <= 150
               else "unhealthy" if aqi <= 200 else "very unhealthy")
    return f"The air quality in {place['name']} is {aqi}, which is {verdict}, {{you}}."


def moon_phase(when: dt.datetime | None = None) -> tuple[str, int]:
    """The phase name and how lit the moon is, worked out here with no internet."""
    when = when or dt.datetime.now(dt.timezone.utc)
    age = ((when - dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)).total_seconds() / 86400) % 29.530588853
    lit = round((1 - math.cos(2 * math.pi * age / 29.530588853)) / 2 * 100)
    names = [(1.0, "a new moon"), (6.4, "a waxing crescent"), (8.4, "a first quarter moon"), (13.8, "a waxing gibbous"),
             (15.8, "a full moon"), (21.1, "a waning gibbous"), (23.1, "a last quarter moon"), (28.5, "a waning crescent"),
             (29.6, "a new moon")]
    return next(name for limit, name in names if age < limit), lit


def moon(said: str) -> str | None:
    if not re.fullmatch(r"(?:what(?:'s| is) the )?moon(?: phase)?(?: like)?(?: (?:today|tonight))?|what(?:'s| is) the moon (?:phase|doing|like)"
                        r"(?: (?:today|tonight))?|is (?:it|there|tonight) a full moon(?: tonight)?|what phase is the moon(?: in)?(?: (?:today|tonight))?", said):
        return None
    name, lit = moon_phase()
    return f"Tonight it's {name}, about {lit} percent lit, {{you}}."


# ---------------------------------------------------------------- facts, news, money and files

FACTS = ["Honey never spoils: jars thousands of years old have been found still good to eat.",
         "Octopuses have three hearts and blue blood.", "A day on Venus is longer than its year.",
         "Bananas are berries, but strawberries aren't.", "There are more trees on Earth than stars in the Milky Way.",
         "Sharks were around before trees existed.", "Wombat poop is shaped like cubes."]


def fact(said: str) -> str | None:
    if not re.fullmatch(r"(?:tell me |give me |say )?(?:a |another |one more )?(?:random |fun |cool |interesting |weird )?fact"
                        r"|tell me something (?:cool|interesting|random|weird|i don'?t know)", said):
        return None
    try:
        text = _clean(_json("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", 0)["text"])
    except (OSError, ValueError, KeyError, TypeError):
        text = ""
    return text if 10 < len(text) < 300 else random.choice(FACTS)


def news_about(said: str) -> dict | None:
    found = (re.fullmatch(r"(?:what(?:'s| is) the )?(?:latest |any |recent )?news (?:about|on|for) (.{2,80})", said)
             or re.fullmatch(r"what(?:'s| is) (?:the latest|new|happening|going on) (?:with|on|about|in) (.{2,80})", said)
             or re.fullmatch(r"(?:any|is there any) news (?:about|on) (.{2,80})", said))
    if not found:
        return None
    topic = found.group(1)
    query = urllib.parse.urlencode({"q": topic, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    try:
        feed = skills._cached(f"world:news:{topic}", 600, lambda: skills._get(f"https://news.google.com/rss/search?{query}").decode("utf-8", "replace"))
    except (OSError, AttributeError):
        feed = None
    items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", feed or "", re.S)
    if not items:
        return {"reply": f"I couldn't find any news about {topic} just now, {{you}}."}
    titles = [_clean(t).rsplit(" - ", 1)[0] for t, _ in items[:8]]
    return {"reply": f"The latest on {topic}: " + " ".join(f"{t}." for t in titles[:3]),
            "panel": {"type": "info", "title": f"News: {topic}", "lines": titles, "link": items[0][1]}}


def tips(said: str) -> str | None:
    found = re.fullmatch(r"(?:what(?:'s| is) |how much is |work out )?(?:a |the )?(\d{1,2}) ?(?:%|percent) tip (?:on|for) \$?(\d+(?:\.\d{1,2})?)(?: dollars)?", said)
    if found:
        rate, bill = int(found.group(1)), float(found.group(2))
        tip = bill * rate / 100
        return f"A {rate} percent tip on {bill:,.2f} dollars is {tip:,.2f}, so {bill + tip:,.2f} in total, {{you}}."
    found = (re.fullmatch(r"split \$?(\d+(?:\.\d{1,2})?)(?: dollars)? (?:between|among|by|with) (\d{1,2})(?: people| ways| of us)?", said)
             or re.fullmatch(r"split \$?(\d+(?:\.\d{1,2})?)(?: dollars)? (\d{1,2}) ways", said))
    if found and int(found.group(2)) > 0:
        each = float(found.group(1)) / int(found.group(2))
        return f"That's {each:,.2f} each, {{you}}."
    return None


def newest_download(said: str) -> str | None:
    if not re.fullmatch(r"open (?:my |the )?(?:latest|last|newest|most recent) download(?:ed file)?|open (?:the file |what )?i (?:just )?downloaded", said):
        return None
    folder = more.Path.home() / "Downloads"
    try:
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in more.SAFE]
    except OSError:
        files = []
    if not files:
        return "I couldn't find a recent document, picture or video in your Downloads, {you}."
    newest = max(files, key=lambda p: p.stat().st_mtime)
    more.open_file(newest)
    return f"Opening {newest.stem}, {{you}}."


def web_question(said: str) -> dict | None:
    found = (re.fullmatch(r"(?:search (?:the )?(?:web|internet)(?: for| about)?|search online (?:for|about)|look online for|"
                          r"find out(?: for me)?(?: about)?|what does the internet say about|check online(?: for| about)?) (.{3,200})", said)
             or re.fullmatch(r"look up (.{3,200}?) (?:online|on the internet|on the web|and tell me)", said))
    return {"web": found.group(1), "reply": ""} if found else None


def wear(said: str) -> str | None:
    if not re.fullmatch(r"what should i wear(?: today| outside| to school| right now)?|what do i (?:wear|put on)(?: today)?|"
                        r"do i need (?:a |an |my )?(?:coat|jacket|umbrella|hoodie|sweater|raincoat|hat|gloves)(?: today| outside)?|"
                        r"is it (?:cold|hot|warm|chilly) (?:outside|today|out)|(?:will|is) it (?:going to |gonna )?snow(?: today)?", said):
        return None
    city = skills.load().get("city")
    sky = skills.weather(city) if city else None
    if not sky:
        return "Tell me your city first, {you}. Say: set my city to, and then its name." if not city else "I couldn't get the weather just now, {you}."
    temp, high, low, rain, wind = sky["temp"], sky["high"], sky["low"], sky["rain"], sky["wind"]
    cold = min(temp, low)
    if cold < 35:
        outfit = "a heavy coat, a hat and gloves"
    elif cold < 50:
        outfit = "a warm jacket"
    elif cold < 62:
        outfit = "a hoodie or a light jacket"
    elif high < 80:
        outfit = "a t-shirt, maybe with a hoodie for later"
    else:
        outfit = "shorts and a t-shirt, and drink plenty of water"
    extra = []
    if "snow" in sky["sky"]:
        extra.append("it's snowing, so wear boots")
    elif rain >= 50:
        extra.append(f"take an umbrella or a raincoat, there's a {rain} percent chance of rain")
    elif rain >= 25:
        extra.append(f"there's a {rain} percent chance of rain, so a jacket with a hood is smart")
    if wind >= 20:
        extra.append(f"it's windy, about {wind} miles an hour")
    more_ = f" Also, {' and '.join(extra)}." if extra else ""
    return f"It's {temp} degrees in {sky['city']}, with a high of {high} and a low of {low}. I'd go with {outfit}, {{you}}.{more_}"


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    for skill in (web_question, wear, translate, recipe, pokemon, sun, air, moon, fact, news_about, tips, newest_download, sports):
        try:
            done = skill(said)
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration):
            done = None
        if done is not None:
            return done
    return None
