"""Websites in the browser you pick: "open Chrome and go to Instagram", or just "open Instagram"
and JARVIS asks which browser.

He only ever opens web addresses (https) in a browser that is installed. A site he doesn't know
by name is found through DuckDuckGo, which jumps to the first result.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

import pc_control
import skills

# name: (how people say it, Mac app, where Windows keeps it)
BROWSERS = {
    "Chrome": (r"(?:google )?chrome", "Google Chrome", ["Google/Chrome/Application/chrome.exe"]),
    "Safari": (r"safari", "Safari", []),
    "Edge": (r"(?:microsoft )?edge", "Microsoft Edge", ["Microsoft/Edge/Application/msedge.exe"]),
    "Firefox": (r"(?:mozilla )?fire ?fox", "Firefox", ["Mozilla Firefox/firefox.exe"]),
    "Brave": (r"brave", "Brave Browser", ["BraveSoftware/Brave-Browser/Application/brave.exe"]),
    "Opera": (r"opera(?: g ?x)?", "Opera", ["Programs/Opera/opera.exe", "Programs/Opera GX/opera.exe", "Opera/opera.exe"]),
}
CHROMIUM = ("Chrome", "Edge", "Brave")

SITES = {
    **pc_control.SITES,
    "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com", "snapchat": "https://web.snapchat.com",
    "discord": "https://discord.com/app", "reddit": "https://www.reddit.com", "twitter": "https://x.com", "x": "https://x.com",
    "pinterest": "https://www.pinterest.com", "amazon": "https://www.amazon.com", "ebay": "https://www.ebay.com",
    "walmart": "https://www.walmart.com", "target": "https://www.target.com", "wikipedia": "https://www.wikipedia.org",
    "google maps": "https://maps.google.com", "maps": "https://maps.google.com", "google drive": "https://drive.google.com",
    "google docs": "https://docs.google.com", "google slides": "https://slides.google.com",
    "google classroom": "https://classroom.google.com", "google translate": "https://translate.google.com",
    "outlook": "https://outlook.live.com", "yahoo": "https://www.yahoo.com", "bing": "https://www.bing.com",
    "whatsapp": "https://web.whatsapp.com", "telegram": "https://web.telegram.org", "chat gpt": "https://chatgpt.com",
    "claude": "https://claude.ai", "disney plus": "https://www.disneyplus.com", "hulu": "https://www.hulu.com",
    "prime video": "https://www.primevideo.com", "youtube music": "https://music.youtube.com",
    "youtube studio": "https://studio.youtube.com", "apple music": "https://music.apple.com", "apple": "https://www.apple.com",
    "microsoft": "https://www.microsoft.com", "soundcloud": "https://soundcloud.com", "kick": "https://kick.com",
    "steam": "https://store.steampowered.com", "epic games": "https://store.epicgames.com",
    "fortnite": "https://www.fortnite.com", "minecraft": "https://www.minecraft.net", "nike": "https://www.nike.com",
    "adidas": "https://www.adidas.com", "canva": "https://www.canva.com", "zoom": "https://zoom.us",
    "quizlet": "https://quizlet.com", "kahoot": "https://kahoot.it", "khan academy": "https://www.khanacademy.org",
    "duolingo": "https://www.duolingo.com", "espn": "https://www.espn.com", "nfl": "https://www.nfl.com",
    "nba": "https://www.nba.com", "scratch": "https://scratch.mit.edu", "coolmath games": "https://www.coolmathgames.com",
    "poki": "https://poki.com", "meta quest": "https://www.meta.com/quest", "unity": "https://unity.com",
}
SAID_AS = {"insta": "instagram", "insta gram": "instagram", "ig": "instagram", "you tube": "youtube", "yt": "youtube",
           "tik tok": "tiktok", "face book": "facebook", "snap chat": "snapchat", "snap": "snapchat", "g mail": "gmail",
           "chatgpt": "chat gpt", "net flix": "netflix", "git hub": "github", "wiki": "wikipedia"}
SEARCH = {
    "google": "https://www.google.com/search?q={}", "youtube": "https://www.youtube.com/results?search_query={}",
    "amazon": "https://www.amazon.com/s?k={}", "ebay": "https://www.ebay.com/sch/i.html?_nkw={}",
    "walmart": "https://www.walmart.com/search?q={}", "wikipedia": "https://en.wikipedia.org/w/index.php?search={}",
    "reddit": "https://www.reddit.com/search/?q={}", "tiktok": "https://www.tiktok.com/search?q={}",
    "instagram": "https://www.instagram.com/explore/search/keyword/?q={}", "spotify": "https://open.spotify.com/search/{}",
    "roblox": "https://www.roblox.com/discover/?Keyword={}", "twitch": "https://www.twitch.tv/search?term={}",
    "github": "https://github.com/search?q={}", "pinterest": "https://www.pinterest.com/search/pins/?q={}",
}
PROFILES = {"instagram": "https://www.instagram.com/{}/", "tiktok": "https://www.tiktok.com/@{}",
            "twitch": "https://www.twitch.tv/{}"}

ANY = "|".join(pattern for pattern, _, _ in BROWSERS.values())
B = rf"(?:the |my )?(?P<browser>{ANY})(?: browser)?"
VISIT = r"(?:go (?:to|on|onto)|goto|visit|take me to|head (?:over )?to|navigate to|get on|hop on)"
SHOW = r"(?:open(?: up)?|pull up|bring up|load(?: up)?|launch)"
GO = rf"(?:{VISIT}|{SHOW})"
LOOKUP = r"(?:search(?: up| for)?|look up|google|find)"
THEN = r"(?:and then |and |then )?"
# "open ..." and "go to ..." things that are never websites
NOT_SITES = re.compile(r"^(?:my|your|the next|next|previous|last|a|an|this|that|it|them|up)\b|\b(?:tab|window|sleep|bed|screen|mode|"
                       r"holo|jarvis|settings|desktop|folder|file|app|game|door|school|work|home|page up|page down|bottom|top|then|and|is|are|was|were)\b")

_pending: tuple[float, list[tuple[str, str]]] | None = None


# ---------------------------------------------------------------- browsers

def _places() -> list[Path]:
    names = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
    return [Path(os.environ[n]) for n in names if os.environ.get(n)]


def _program(name: str) -> str | None:
    """Where this browser's program is, or None if it isn't installed."""
    _, mac_app, windows = BROWSERS[name]
    if pc_control.MAC:
        for folder in (Path("/Applications"), Path.home() / "Applications", Path("/System/Applications")):
            app = folder / f"{mac_app}.app"
            if app.exists():
                return str(app)
        return None
    for place in _places():
        for tail in windows:
            if (place / tail).is_file():
                return str(place / tail)
    return None


def installed() -> list[str]:
    return [name for name in BROWSERS if _program(name)]


def named(words: str) -> str | None:
    return next((name for name, (pattern, _, _) in BROWSERS.items() if re.fullmatch(pattern, words)), None)


def launch(browser: str | None, url: str | None) -> bool:
    """Open a web address (or just a new window) in this browser; None means the computer's usual one."""
    if url is not None and not url.startswith("https://") and not url.startswith("http://"):
        return False
    program = _program(browser) if browser else None
    if browser and not program:
        return False
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open) {url or 'a new window'} in {browser or 'the usual browser'}")
        return True
    extra = [url] if url else []
    if not program:
        webbrowser.open(url or "https://www.google.com")
    elif pc_control.MAC:
        binary = Path(program) / "Contents" / "MacOS" / BROWSERS[browser][1]
        # Chrome-family browsers are started directly, so the page can't land in JARVIS's own window
        command = [str(binary), *extra] if browser in CHROMIUM and binary.is_file() else ["open", "-a", program, *extra]
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    else:
        subprocess.Popen([program, *extra], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    return True


# ---------------------------------------------------------------- working out which page

def is_website(words: str) -> bool:
    """A known site, an address, or something called a website. Places are left to the globe."""
    return bool(re.search(r"\b(?:web ?site|site|web page|webpage)\b|\b(?:in|on|with|using) (?:chrome|safari|edge|firefox|brave|opera)\b",
                          words) or _known(words.split(" and ")[0]))

def _tidy(name: str) -> str:
    name = re.sub(r"^(?:up )?(?:(?:the|a) )?", "", name.strip())
    name = re.sub(r"(?: (?:web ?site|site|web page|webpage|home ?page|dot com website))+$", "", name).strip()
    return SAID_AS.get(name, name)


def _known(name: str) -> tuple[str, str] | None:
    """A site we know by name, or a spoken address such as 'bbc dot co dot uk'."""
    name = _tidy(name)
    squashed = name.replace(" ", "")
    for key, url in SITES.items():
        if name == key or (len(squashed) > 2 and squashed == key.replace(" ", "")):
            return key.title(), url
    address = re.sub(r"\s*(?:\bdot\b|\.)\s*", ".", name)
    address = re.sub(r"\s*\bslash\b\s*", "/", address)
    found = re.fullmatch(r"(?:https?://)?((?:[a-z0-9-]+\.)+(?:com|net|org|dev|app|io|ai|gg|tv|co|edu|gov|uk|ca|us|me|xyz|fm))"
                         r"(/[\w./?=&%#-]*)?", address)
    if found:
        return found.group(1), f"https://{found.group(1)}{found.group(2) or ''}"
    return None


def _find_anything(name: str) -> tuple[str, str] | None:
    """Any other website: DuckDuckGo's leading backslash jumps straight to the first result."""
    name = _tidy(name)
    if not name or len(name.split()) > 5 or NOT_SITES.search(name) or pc_control.BLOCKED_APPS.search(name):
        return None
    return name.title(), "https://duckduckgo.com/?q=" + urllib.parse.quote("\\" + name)


def _pages(rest: str, sure: bool) -> list[tuple[str, str]] | None:
    """Turn 'youtube and search for lego' into pages. sure=True means a website was clearly asked for."""
    rest = rest.strip()
    asked = re.search(r" (?:web ?site|site|web page|webpage)$", rest) is not None

    def quote(words: str) -> str:
        return urllib.parse.quote_plus(words.strip())

    # "search for cats", "search youtube for cats", "look up cats on reddit"
    found = re.fullmatch(rf"{LOOKUP} (?:on )?({'|'.join(SEARCH)}) for (.+)", rest)
    if found:
        return [(f"{found.group(2)} on {found.group(1).title()}", SEARCH[found.group(1)].format(quote(found.group(2))))]
    found = re.fullmatch(rf"{LOOKUP} (.+?)(?: on (.+))?", rest)
    if found:
        where = SAID_AS.get(found.group(2) or "google", found.group(2) or "google")
        words = found.group(1) if where in SEARCH else f"{found.group(1)} on {where}"
        where = where if where in SEARCH else "google"
        return [(f"{words} on {where.title()}", SEARCH[where].format(quote(words)))]
    # "youtube and search for lego", "youtube and play lego videos"
    found = re.fullmatch(rf"(.+?) (?:and then |and |then )(?:{LOOKUP}|play|watch|type(?: in)?) (.+)", rest)
    if found:
        site = _tidy(found.group(1))
        if site in SEARCH:
            return [(f"{found.group(2)} on {site.title()}", SEARCH[site].format(quote(found.group(2))))]
        page = _known(site)
        if page:
            words = f"{found.group(2)} {site}"
            return [(f"{found.group(2)} on {page[0]}", SEARCH["google"].format(quote(words)))]
        return None
    # "mr beast on youtube", "fatih makes on instagram", "mr beast's tiktok"
    found = (re.fullmatch(r"(.+?)(?:'s)?(?: (?:profile|page|account|channel))? on (instagram|insta|tiktok|tik tok|youtube|you tube|twitch)", rest)
             or re.fullmatch(r"(.+?)'s (instagram|insta|tiktok|tik tok|youtube|twitch)(?: (?:profile|page|account|channel))?", rest))
    if found:
        who, where = found.group(1).strip(), SAID_AS.get(found.group(2), found.group(2))
        if where in PROFILES:
            handle = re.sub(r"[^a-z0-9._]", "", who.replace(" underscore ", "_").replace(" dot ", "."))
            return [(f"{who} on {where.title()}", PROFILES[where].format(handle))] if handle else None
        return [(f"{who} on YouTube", SEARCH["youtube"].format(quote(who)))]
    whole = _known(rest)
    if whole:
        return [whole]
    # "youtube and instagram"
    parts = re.split(r"\s+and\s+(?:(?:open|go to) )?", rest)
    if len(parts) > 1:
        pages = [_known(p) for p in parts]
        return pages if all(pages) else None
    if sure or asked:
        page = _find_anything(rest)
        return [page] if page else None
    return None


def _open(browser: str | None, pages: list[tuple[str, str]]) -> dict:
    for _, url in pages[:4]:
        if not launch(browser, url):
            return {"reply": f"I can't find {browser} on this computer, {{you}}."}
    what = " and ".join(label for label, _ in pages[:4])
    where = f" in {browser}" if browser else ""
    return {"reply": f"Opening {what}{where}, {{you}}."}


def _ask_or_open(pages: list[tuple[str, str]]) -> dict:
    global _pending
    have = installed()
    usual = skills.load().get("browser")
    if usual in have:
        return _open(usual, pages)
    if len(have) < 2:
        return _open(have[0] if have else None, pages)
    _pending = (time.time(), pages)
    choices = f"{', '.join(have[:-1])} or {have[-1]}"
    return {"reply": f"Which browser, {{you}}? {choices}?", "effect": "ask"}


def _said(text: str) -> str:
    said = skills.clean(text)
    said = re.sub(r"^(?:i (?:want|need) (?:you )?to |let'?s |go ahead and )", "", said)
    return re.sub(r"(?: (?:right )?now| real quick)$", "", said).strip()


def follow_up(text: str) -> dict | None:
    """The answer to 'Which browser?', and choosing a usual one."""
    global _pending
    said = _said(text)
    found = (re.fullmatch(rf"(?:always use|from now on use) {B}(?: from now on| every time)?", said)
             or re.fullmatch(rf"(?:use {B}(?: from now on| every time| always)|(?:make|set) (?:the |my )?(?P<two>{ANY}) (?:as )?(?:my )?(?:default|usual) browser)", said))
    if found:
        groups = found.groupdict()
        browser = named(groups.get("browser") or groups.get("two") or "")
        if browser in installed():
            data = skills.load()
            data["browser"] = browser
            skills.save(data)
            waiting, _pending = _pending, None
            if waiting and time.time() - waiting[0] < 90:
                return _open(browser, waiting[1])
            return {"reply": f"{browser} it is from now on, {{you}}. Say, ask me which browser, to change that."}
        return {"reply": "I can't find that browser on this computer, {you}."}
    if re.fullmatch(r"(?:always )?ask(?: me)? (?:which|what) browser(?: to use)?(?: every time| from now on)?|forget (?:my )?browser", said):
        data = skills.load()
        data.pop("browser", None)
        skills.save(data)
        return {"reply": "I'll ask every time, {you}."}
    if not _pending or time.time() - _pending[0] > 90:
        _pending = None
        return None
    pages = _pending[1]
    answer = re.sub(r"^(?:(?:um|uh|just|use|in|on|with|open (?:it )?(?:in|with)|let'?s (?:use|do|go with)|do|go with|i want|the|my) )+", "", said)
    answer = re.sub(r"(?: (?:browser|one|please|thanks|then))+$", "", answer)
    browser = named(answer)
    if browser:
        _pending = None
        return _open(browser, pages)
    if re.fullmatch(r"default|any|any of them|whatever|you (?:pick|choose|decide)|(?:it )?does(?:n'?t| not) matter|either(?: one)?|surprise me", answer):
        _pending = None
        have = installed()
        return _open("Chrome" if "Chrome" in have else (have[0] if have else None), pages)
    _pending = None
    if re.fullmatch(r"cancel|never ?mind|stop|no|nope|none|forget it|don'?t", said):
        return {"reply": "Leaving it, {you}."}
    return None  # they've moved on to something else


def wants_browser(text: str) -> bool:
    """True when the sentence names a browser, so it must be taken as one whole request."""
    return re.search(rf"\b(?:{ANY})\b", _said(text)) is not None


def handle(text: str, carried: str | None = None) -> dict | None:
    """carried is the browser already chosen earlier in the same sentence or routine."""
    said = _said(text)

    # a browser was named: "open chrome and go to instagram", "go to youtube on safari"
    found = (re.fullmatch(rf"(?:(?:open|launch|start|use|get on|go (?:to|on))(?: up)? )?{B} {THEN}{GO} (?P<rest>.+)", said)
             or re.fullmatch(rf"(?:(?:open|launch|start|use)(?: up)? )?{B} {THEN}(?P<rest>{LOOKUP} .+)", said)
             or re.fullmatch(rf"(?:in|on|using|with) {B} {GO} (?P<rest>.+)", said)
             or re.fullmatch(rf"{GO} (?P<rest>.+?) (?:in|on|with|using) {B}", said)
             or re.fullmatch(rf"(?P<rest>{LOOKUP} .+?) (?:in|on|with|using) {B}", said))
    if found:
        browser = named(found.group("browser"))
        pages = _pages(found.group("rest"), sure=True)
        return _open(browser, pages) if pages else None
    found = re.fullmatch(rf"(?:{SHOW}|start) {B}", said)
    if found:
        browser = named(found.group("browser"))
        if launch(browser, None):
            return {"reply": f"Opening {browser}, {{you}}."}
        return {"reply": f"I can't find {browser} on this computer, {{you}}."}

    # no browser named: "open instagram", "go to nike"
    visit = re.fullmatch(rf"{VISIT} (?P<rest>.+)", said)
    show = re.fullmatch(rf"{SHOW} (?P<rest>.+)", said)
    if not (visit or show):
        return None
    rest = (visit or show).group("rest")
    name = pc_control._norm(_tidy(rest))
    if show and any(pc_control._exact_app(pc_control._norm(p)) for p in re.split(r"\s+and\s+(?:open\s+)?", rest)[1:]):
        return None  # a list with an app in it: apps open as apps
    if pc_control._exact_app(name) or (show and re.fullmatch(r"(?:downloads|documents|pictures|videos|music|desktop)(?: folder)?", name)):
        return None if show else {"reply": f"Opening {pc_control.open_things(name)}, {{you}}."}
    pages = _pages(rest, sure=bool(visit))
    if not pages and show and " and " not in rest and len(name.split()) <= 3 and not pc_control._resolve(rest):
        page = _find_anything(rest)  # not an app here, so it's probably a website
        pages = [page] if page else None
    if not pages:
        return None
    return _open(carried, pages) if carried in installed() else _ask_or_open(pages)
