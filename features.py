"""Email, music, calls, websites, screens, names and the pop-up panels.

Safety: email is only ever read (never sent, deleted or marked read) and its text never goes to the AI.
Calls open your phone app so you press the button. Websites the AI writes are shown in a locked box.
"""
from __future__ import annotations

import base64
import email
import imaplib
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from email.header import decode_header, make_header
from email.utils import parseaddr
from pathlib import Path

import browsing
import media
import pc_control
import skills

ROOT = Path(__file__).resolve().parent
SITES = ROOT / "websites"
VENDOR = ROOT / "web" / "vendor"
read_env = lambda: {}          # noqa: E731 - jarvis.py plugs in the .env reader
write_page = lambda topic: ""  # noqa: E731 - jarvis.py plugs in the website writer

# ---------------------------------------------------------------- email (read only)

MAIL_HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "icloud.com": "imap.mail.me.com",
              "me.com": "imap.mail.me.com", "yahoo.com": "imap.mail.yahoo.com", "aol.com": "imap.aol.com"}
SECURITY = re.compile(r"security alert|suspicious|new (?:sign|log)[- ]?in|password (?:was )?(?:changed|reset)|"
                      r"reset your password|verification code|unusual activity|breach|leaked", re.I)
HOW_TO_CONNECT = ("Your email isn't connected yet, {you}. Say connect my email, and a window opens where you or an adult "
                  "type an app password.")


def mail_settings() -> tuple[str, str, str] | None:
    env = read_env()
    address, password = env.get("EMAIL_ADDRESS", ""), env.get("EMAIL_APP_PASSWORD", "")
    host = env.get("EMAIL_IMAP") or MAIL_HOSTS.get(address.rpartition("@")[2].lower(), "")
    return (address, password.replace(" ", ""), host) if address and password and host else None


def _text(value: str | None) -> str:
    try:
        return " ".join(str(make_header(decode_header(value or ""))).split())
    except (ValueError, LookupError):
        return str(value or "")


def unread(limit: int = 12) -> tuple[int, list[dict]]:
    """(how many unread, the newest few). Opens the mailbox read-only."""
    address, password, host = mail_settings()
    box = imaplib.IMAP4_SSL(host, timeout=20)
    try:
        box.login(address, password)
        box.select("INBOX", readonly=True)
        ids = box.search(None, "UNSEEN")[1][0].split()
        found = []
        for number in reversed(ids[-limit:]):
            data = box.fetch(number, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")[1]
            head = email.message_from_bytes(data[0][1])
            name, sender = parseaddr(_text(head.get("From")))
            subject = _text(head.get("Subject")) or "(no subject)"
            found.append({"id": head.get("Message-ID") or f"{sender}{subject}", "from": name or sender,
                          "address": sender, "subject": subject[:140], "when": _text(head.get("Date"))[:22],
                          "alert": bool(SECURITY.search(subject))})
        return len(ids), found
    finally:
        try:
            box.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def inbox() -> dict:
    if not mail_settings():
        return {"reply": HOW_TO_CONNECT}
    try:
        total, messages = unread()
    except (OSError, imaplib.IMAP4.error) as err:
        pc_control._log(f"Email problem: {type(err).__name__}")
        return {"reply": "I couldn't get into your email, {you}. Check the address and app password."}
    if not total:
        return {"reply": "Inbox clear, {you}. Nothing unread.", "panel": {"type": "mail", "messages": []}}
    first = messages[0]
    alerts = sum(m["alert"] for m in messages)
    warning = f" {alerts} look like security warnings, so check those yourself." if alerts else ""
    return {"reply": f"You have {total} unread, {{you}}. The newest is from {first['from']}: {first['subject']}.{warning}",
            "panel": {"type": "mail", "messages": messages, "total": total}}


def watch_mail() -> None:
    """Every few minutes, ring the user if a new security warning has arrived."""
    def run() -> None:
        seen: set[str] | None = None
        while True:
            if mail_settings():
                try:
                    _, messages = unread(20)
                    fresh = [m for m in messages if m["alert"] and seen is not None and m["id"] not in seen]
                    seen = (seen or set()) | {m["id"] for m in messages}
                    for m in fresh[:2]:
                        skills.events.push({"type": "call", "title": "Security alert", "text":
                                            f"{skills._you().title()}, a security email just arrived from {m['from']}: "
                                            f"{m['subject']}. Don't click links in it. Open the real website yourself.",
                                            "panel": {"type": "mail", "messages": messages}}, keep=900)
                        skills.show_screen()
                        phone_call(f"Security warning. An email from {m['from']} says {m['subject']}. Check it yourself.")
                except (OSError, imaplib.IMAP4.error):
                    pass
            time.sleep(300)
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- music

COVERS = re.compile(r"(?i)karaoke|tribute|cover|in the style of|made famous|originally performed|instrumental|lullab|"
                    r"\bkids?\b|children|blippi|cocomelon|orchestra|piano version|8[- ]?bit|workout|fitness|"
                    r"cast\b|chipmunk|sing-?along|backing track|\bbpm\b")


# other takes on a song: fine when asked for, but the original comes first
VARIANT = re.compile(r"(?i)\b(?:remix|rmx|live|acoustic|sped up|slowed|reverb|version|edit|mix|demo|extended|nightcore|"
                     r"radio|unplugged|session|club|instrumental)\b")


def _plain(text: str) -> str:
    """Letters and digits only, with "feat." parts and brackets taken out."""
    text = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", text.lower())
    return re.sub(r"[^a-z0-9]", "", text.replace("&", "and"))


def _featuring(song: dict) -> str:
    """Everyone on the track: the artist plus anyone "featured" in the title."""
    found = re.search(r"\((?:feat\.?|featuring|with) ([^)]+)\)", song.get("trackName", ""), re.I)
    return f"{song.get('artistName', '')} {found.group(1) if found else ''}".lower()


def _score(song: dict, title: str, artist: str, rank: int) -> float:
    name = song.get("trackName", "")
    sure = difflib.SequenceMatcher(None, _plain(name), _plain(title)).ratio()
    score = sure * 4 + max(0, 8 - rank) * 0.25
    if artist:
        wanted = [w for w in re.findall(r"[a-z0-9]+", artist.lower()) if w not in ("the", "and", "feat")]
        everyone = _featuring(song)
        score += 6 if wanted and all(w in everyone for w in wanted) else -6
    asked_for = f"{title} {artist}"
    if COVERS.search(f"{name} {song.get('artistName', '')} {song.get('collectionName', '')}") and not COVERS.search(asked_for):
        score -= 4
    if VARIANT.search(f"{name} {song.get('collectionName', '')}") and not VARIANT.search(asked_for):
        score -= 1.5
    if song.get("trackExplicitness") != "explicit":
        score += 0.5  # the clean version, when there is one
    return score


def find_song(query: str) -> dict | None:
    """The song they mean, from Apple's free public catalogue: its proper name, artist, cover and a preview.
    "X by Y" only accepts songs by Y (or featuring Y); covers, karaoke and kids' versions come last."""
    words = re.sub(r"^(?:the song|a song called|the track)\s+", "", query.strip(" .?!").lower())
    title, _, artist = words.partition(" by ")
    if not artist:
        title, _, artist = words.partition(" from ")
    candidates: list[tuple[float, dict]] = []
    for term in dict.fromkeys(filter(None, [f"{title} {artist}".strip(), title if artist else ""])):
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": term, "entity": "song", "limit": 15})
        try:
            results = json.loads(skills._get(url)).get("results") or []
        except (OSError, ValueError):
            results = []
        candidates += [(_score(song, title, artist, rank), song) for rank, song in enumerate(results)]
    # whoever has the most versions of this song (originals, remixes, live takes) is almost always who made it
    same = [song for _, song in candidates
            if difflib.SequenceMatcher(None, _plain(song.get("trackName", "")), _plain(title)).ratio() >= 0.85]
    makers: dict[str, int] = {}
    for song in same:
        who = re.split(r",| & | and | feat", song.get("artistName", "").lower())[0].strip()
        makers[who] = makers.get(who, 0) + 1
    candidates = [(score + min(2.5, 0.8 * (makers.get(re.split(r",| & | and | feat", song.get("artistName", "").lower())[0].strip(), 1) - 1)), song)
                  for score, song in candidates]
    best = max(candidates, key=lambda c: c[0], default=None)
    if not best or best[0] < (3 if artist else 2):
        if not artist:
            return None
        # nothing by that artist in the catalogue: go with exactly what they said
        return {"title": title.title(), "artist": artist.title(), "album": "", "preview": "", "art": "", "query": query,
                "search": f"{title} {artist}"}
    song = best[1]
    name = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", song.get("trackName", title)).strip() or song.get("trackName", title)
    featured = re.search(r"\((?:feat\.?|featuring|with) ([^)]+)\)", song.get("trackName", ""), re.I)
    who = song.get("artistName", "")
    if VARIANT.search(song.get("trackName", "")) and not VARIANT.search(words):
        who = re.split(r"\s*(?:,|&| and | x )\s*", who)[0].strip() or who  # the original artist, not the remixer
    shown = f"{who} with {featured.group(1)}" if featured else who
    return {"title": name, "artist": shown, "album": song.get("collectionName", ""), "preview": song.get("previewUrl", ""),
            "art": song.get("artworkUrl100", "").replace("100x100", "600x600"), "query": query,
            "genre": song.get("primaryGenreName", ""), "year": str(song.get("releaseDate", ""))[:4],
            "length": round((song.get("trackTimeMillis") or 0) / 1000), "explicit": song.get("trackExplicitness") == "explicit",
            # what to type into Spotify: the song and the artist they asked for, so the real one comes up first
            "search": f"{name} {artist or who}"}


def _json(url: str) -> object:
    return json.loads(skills._get(url))


def song_extra(title: str, artist: str, album: str = "", length: int = 0) -> dict:
    """For the Now Playing pop-up: the lyrics (timed to the song when possible) and a few lines about it.
    Lyrics come from LRCLIB (free, open), the words about it from Wikipedia. Fetched after the pop-up shows."""
    who = re.split(r" with | feat\.? | featuring |, | & ", artist or "", flags=re.I)[0].strip()
    found: dict = {"lyrics": "", "synced": "", "about": "", "link": ""}

    def lyrics() -> None:
        tries = []
        if who:
            ask = {"track_name": title, "artist_name": who}
            if length:
                ask["duration"] = length
            tries.append("https://lrclib.net/api/get?" + urllib.parse.urlencode(ask))
        tries.append("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": f"{title} {who}".strip()}))
        for url in tries:
            try:
                got = _json(url)
            except (OSError, ValueError):
                continue
            items = got if isinstance(got, list) else [got]
            for item in items:
                if not isinstance(item, dict) or item.get("instrumental"):
                    continue
                if _plain(item.get("trackName", "")) != _plain(title) and difflib.SequenceMatcher(
                        None, _plain(item.get("trackName", "")), _plain(title)).ratio() < 0.8:
                    continue
                if item.get("plainLyrics") or item.get("syncedLyrics"):
                    found["lyrics"] = (item.get("plainLyrics") or "")[:8000]
                    found["synced"] = (item.get("syncedLyrics") or "")[:12000]
                    return

    def about() -> None:
        try:
            hits = _json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
                {"action": "query", "list": "search", "srsearch": f"{title} {who} song", "format": "json", "srlimit": 4}))
        except (OSError, ValueError):
            return
        names = [h.get("title", "") for h in (hits.get("query") or {}).get("search", [])]
        for name in names:
            if _plain(title) not in _plain(name):
                continue
            try:
                page = _json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(name.replace(" ", "_")))
            except (OSError, ValueError):
                continue
            text = page.get("extract") or ""
            # only a page about this song (or its album), never a namesake film or place
            if re.search(r"\b(?:song|single|track|album|recorded|released)\b", text, re.I) and (not who or who.lower().split()[-1] in text.lower()):
                found["about"] = " ".join(re.split(r"(?<=[.!?])\s+", text)[:3])[:700]
                found["link"] = (page.get("content_urls") or {}).get("desktop", {}).get("page", "")
                return

    jobs = [threading.Thread(target=job, daemon=True) for job in (lyrics, about)]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join(12)
    return found


def music(query: str, app: str | None = None) -> dict:
    """The whole song in JARVIS's own pop-up (from YouTube), or Spotify when asked ("on Spotify", "use Spotify for music")."""
    try:
        song = find_song(query)
    except (OSError, ValueError):
        song = None
    chosen = app or skills.load().get("music_app", "popup")
    if song:
        _remember_song(song, chosen)
    if chosen == "spotify":
        open_spotify((song or {}).get("search") or (f"{song['title']} {song['artist']}".strip() if song else query))
        title = f"{song['title']} by {song['artist']}" if song and song["artist"] else (song or {}).get("title") or query
        title = title[:1].upper() + title[1:]
        if skills.load().get("spotify_play", True) and press_play_later(song["title"] if song else query):
            return {"reply": f"{title}, coming up in Spotify, {{you}}. I'll press play in a moment."}
        return {"reply": f"{title} is up in Spotify, {{you}}. Press play on the top song."}
    song = song or {"title": query.title(), "artist": "", "album": "", "preview": "", "art": "", "query": query}
    video = media.find(f"{song['title']} {song['artist']} official audio" if song["artist"] else f"{query} song")
    if video:
        song["video"] = video
    elif not song["preview"]:
        return {"reply": "I couldn't find that one, {you}, but Spotify is one tap away.", "panel": {"type": "music", **song}}
    by = f" by {song['artist']}" if song["artist"] else ""
    return {"reply": f"{'Playing' if video else 'A preview of'} {song['title']}{by}, {{you}}.", "panel": {"type": "music", **song}}


_last: dict = {}  # the song playing now, so "next song" and "what's this song" make sense
_played: list[str] = []


def _remember_song(song: dict, app: str) -> None:
    _last.update(title=song["title"], artist=song["artist"], app=app, at=time.time(),
                 who=re.split(r" with ", song["artist"] or "")[0].strip())
    _played.append(_plain(song["title"]))
    del _played[:-25]


def another_song() -> dict:
    """A different well-known song by the same artist."""
    who = _last["who"]
    try:
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": who, "entity": "song", "limit": 40})
        results = json.loads(skills._get(url)).get("results") or []
    except (OSError, ValueError):
        results = []
    for song in results:
        name = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", song.get("trackName", "")).strip()
        if (who.lower() in song.get("artistName", "").lower() and name and _plain(name) not in _played
                and not COVERS.search(song.get("trackName", "")) and not VARIANT.search(song.get("trackName", ""))):
            return music(f"{name} by {who}", _last.get("app"))
    return {"reply": f"That's every {who} song I can find right now, {{you}}."}


def stop_music_later(seconds: int) -> None:
    clock = threading.Timer(seconds, lambda: skills.events.push({"type": "panel", "effect": "music_stop"}, keep=120))
    clock.daemon = True
    clock.start()


def press_play_later(title: str) -> bool:
    """Once Spotify has opened, find the top song and press its play button (one look at the screen)."""
    if pc_control.DRY_RUN:
        pc_control._log(f"(would press play in Spotify) {title}")
        return True
    import screenuse

    def go() -> None:
        time.sleep(5)  # give Spotify time to open and show the results
        try:
            screenuse.start(f"the green play button for the top song result in Spotify (the song {title})")
        except Exception as err:  # noqa: BLE001 - pressing play is a bonus; they can always press it
            pc_control._log(f"Couldn't press play in Spotify: {type(err).__name__}")
    threading.Thread(target=go, daemon=True).start()
    return True


def open_spotify(query: str) -> None:
    encoded = urllib.parse.quote(query[:100])
    has_app = "spotify" in pc_control.installed_apps()
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open Spotify) {query}")
    elif has_app and os.name == "nt":
        os.startfile(f"spotify:search:{encoded}")  # noqa: S606 - fixed spotify: address
    elif has_app and sys.platform == "darwin":
        subprocess.Popen(["open", f"spotify:search:{encoded}"])
    else:
        webbrowser.open(f"https://open.spotify.com/search/{encoded}")


# ---------------------------------------------------------------- calls

def _number(text: str) -> str:
    digits = re.sub(r"[^\d+]", "", text)
    return digits if len(re.sub(r"\D", "", digits)) >= 3 else ""


def dial(name: str) -> None:
    """Open the phone app with the number filled in. The user presses call there."""
    number = skills.load().get("contacts", {}).get(name.lower())
    if not number:
        return
    if pc_control.DRY_RUN:
        pc_control._log(f"(would dial) {name}")
    elif os.name == "nt":
        os.startfile(f"tel:{number}")  # noqa: S606 - digits only
    elif sys.platform == "darwin":
        subprocess.Popen(["open", f"facetime-audio://{number}"])


# ---------------------------------------------------------------- ringing your phone

PHONE_HELP = ("Phone calls aren't switched on yet, {you}. For normal calls, an adult sets up a Twilio account, "
              "then you run Connect Phone in my folder.")


def phone_target() -> str:
    return read_env().get("CALL_TELEGRAM", "").strip()


def twilio_settings() -> tuple[str, str, str, str] | None:
    """(account, token, from number, your number) when real calls are connected."""
    env = read_env()
    mine = env.get("MY_PHONE") or skills.load().get("contacts", {}).get("me", "")
    if len(mine) == 10 and mine.isdigit():
        mine = "+1" + mine
    found = (env.get("TWILIO_SID", ""), env.get("TWILIO_TOKEN", ""), env.get("TWILIO_FROM", ""), mine)
    ok = re.fullmatch(r"AC\w{32}", found[0]) and found[1] and all(re.fullmatch(r"\+\d{8,15}", n) for n in found[2:])
    return found if ok else None


def open_setup(which: str) -> None:
    """Show the Connect Email or Connect Phone window."""
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open) Connect {which}")
    elif os.name == "nt":
        os.startfile(skills.ROOT / f"Connect {which}.bat")  # noqa: S606 - JARVIS's own setup script
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(skills.ROOT / f"Connect {which}.command")])


def can_ring() -> bool:
    return bool(twilio_settings() or phone_target())


def real_call(message: str) -> None:
    """An ordinary phone call to your own number. Only that number is ever dialled."""
    sid, token, caller, mine = twilio_settings()
    words = message[:600].replace("&", "and").replace("<", "").replace(">", "")
    speech = f'<Response><Pause length="1"/><Say voice="man" language="en-GB">{words}</Say><Pause length="1"/>' \
             f'<Say voice="man" language="en-GB">{words}</Say></Response>'
    try:
        _twilio_call(sid, token, {"To": mine, "From": caller, "Twiml": speech})
        pc_control._log("Phone call placed")
        return
    except urllib.error.HTTPError as err:
        why = err.read()[:600].decode("utf-8", "replace")
        code = err.code
    except OSError as err:
        why, code = type(err).__name__, 0
    if code == 400 and "trial" in why.lower():  # a free trial only rings with one of Twilio's own messages
        try:
            _twilio_call(sid, token, {"To": mine, "Url": TRIAL_CALL})
            pc_control._log("Phone call placed (free trial, so it plays Twilio's own message)")
            return
        except urllib.error.HTTPError as err:
            why, code = err.read()[:600].decode("utf-8", "replace"), err.code
        except OSError as err:
            why, code = type(err).__name__, 0
    pc_control._log(f"Phone call failed: {code} {re.sub(r'AC[0-9a-fA-F]{32}', 'AC(hidden)', ' '.join(why.split()))[:220]}")
    hint = ("Verify your phone number in Twilio first." if "verif" in why.lower()
            else "Check the Twilio account and its details.")
    skills.events.push({"type": "alert", "text": f"The phone call didn't go through. {hint}"}, keep=600)


# one of the ready-made messages a Twilio trial is allowed to play
TRIAL_CALL = "https://webhooks.twilio.com/v1/Voice/Template/voice_text_to_speech"


def _twilio_call(sid: str, token: str, form: dict) -> None:
    login = base64.b64encode(f"{sid}:{token}".encode()).decode()
    request = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", method="POST",
        data=urllib.parse.urlencode(form).encode(),
        headers={"Authorization": f"Basic {login}", "Content-Type": "application/x-www-form-urlencoded"})
    urllib.request.urlopen(request, timeout=30).close()  # noqa: S310 - fixed https host


def phone_call(message: str) -> bool:
    """Ring your own phone: a normal call through Twilio if connected, otherwise a free Telegram call."""
    if twilio_settings():
        if pc_control.DRY_RUN:
            pc_control._log("(would ring your phone)")
        else:
            threading.Thread(target=real_call, args=(message,), daemon=True).start()
        return True
    target = phone_target()
    if not re.fullmatch(r"@\w{4,32}|\+\d{8,15}", target):
        return False
    if pc_control.DRY_RUN:
        pc_control._log("(would ring your phone)")
        return True
    url = (f"https://api.callmebot.com/start.php?user={urllib.parse.quote(target, safe='+@')}&"
           + urllib.parse.urlencode({"text": message[:250], "lang": "en-GB-Standard-B", "rpt": 2}))

    def run() -> None:
        try:
            answer = skills._get(url).decode("utf-8", "replace")
            problem = re.search(r"(?i)(not authorized|error[^<]{0,120}|missed|declined)", answer)
            pc_control._log(f"Phone call: {problem.group(1) if problem else 'requested'}")
            if problem and "authoriz" in problem.group(1).lower():
                skills.events.push({"type": "alert", "text": "Your phone hasn't allowed my calls yet. Send start to "
                                    "CallMeBot underscore txtbot in Telegram."}, keep=600)
        except OSError as err:
            pc_control._log(f"Phone call failed: {type(err).__name__}")
    threading.Thread(target=run, daemon=True).start()
    return True


# ---------------------------------------------------------------- websites

def build_site(topic: str) -> None:
    def run() -> None:
        try:
            page = write_page(topic)
        except Exception as err:  # noqa: BLE001 - tell the user instead of dying quietly
            pc_control._log(f"Website failed: {err!r}")
            page = ""
        if not page:
            skills.events.push({"type": "alert", "text": f"I couldn't finish the website about {topic}. Try again."}, keep=600)
            return
        slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:40] or "site"
        folder = SITES / f"{slug}-{time.strftime('%H%M%S')}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(page, encoding="utf-8")
        skills.events.push({"type": "panel", "say": f"Your website about {topic} is ready.",
                            "panel": {"type": "web", "topic": topic, "folder": folder.name, "html": page}}, keep=600)
        skills.show_screen()
    threading.Thread(target=run, daemon=True).start()


def open_site(folder: str) -> None:
    page = SITES / folder / "index.html"
    if re.fullmatch(r"[a-z0-9-]+", folder) and page.is_file():
        pc_control._log(f"(would open) {page}") if pc_control.DRY_RUN else webbrowser.open(page.as_uri())


# ---------------------------------------------------------------- hand tracking files

HAND_FILES = {
    "vision_bundle.mjs": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs",
    "wasm/vision_wasm_internal.js":
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.js",
    "wasm/vision_wasm_internal.wasm":
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm/vision_wasm_internal.wasm",
    "hand_landmarker.task": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/"
                            "float16/1/hand_landmarker.task",
}


def hands_ready() -> bool:
    return all((VENDOR / name).is_file() for name in HAND_FILES)


def get_hands() -> bool:
    """Download Google's MediaPipe hand tracker. Only runs when the user presses the button."""
    try:
        for name, url in HAND_FILES.items():
            target = VENDOR / name
            target.parent.mkdir(parents=True, exist_ok=True)
            request = skills.urllib.request.Request(url, headers={"User-Agent": "JARVIS"})
            with skills.urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - fixed https
                part = target.with_name(target.name + ".part")
                part.write_bytes(response.read(40_000_000))
                part.replace(target)
        return True
    except OSError as err:
        pc_control._log(f"Hand tracking download failed: {err!r}")
        return False


# ---------------------------------------------------------------- spoken commands

PANELS = {"talk": "talk", "chat": "talk", "talking": "talk", "weather": "weather", "news": "news", "timers": "lists",
          "list": "lists", "mission list": "lists", "system": "system", "stats": "system", "camera": "camera",
          "mirror": "camera", "music": "talk", "sounds": "sounds", "sound": "sounds", "memory": "memory", "apps": "apps", "search": "search", "timer": "timer",
          "calculator": "calc", "notes": "notes", "to do": "todo", "todo": "todo", "remote": "remote", "calendar": "calendar"}


def handle(text: str) -> dict | None:
    said = skills.clean(text)
    # speech recognition hears "holo" in all sorts of ways
    said = re.sub(r"\b(?:hollow|hallow|hallo|halo|polo|hullo|holla|hello(?= ?desk))(?= ?(?:desk|desktop|mode|gram)\b)", "holo", said)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    if match(r"(?:go |turn on |open |switch to )?(?:mini|companion|buddy|face|small face) ?mode(?: on)?|"
             r"show(?: me)? your (?:face|core)|(?:be|become) my (?:companion|buddy)|(?:go|get) (?:mini|tiny|small)"):
        return {"reply": "Right here in the corner, {you}.", "effect": "mini"}
    if match(r"(?:exit|close|leave|stop|turn off) (?:mini|companion|buddy|face) ?mode|(?:mini|companion|buddy|face) ?mode off|"
             r"(?:go|get) (?:big|full size|normal)(?: again)?|hide your face|(?:big|full) mode"):
        return {"reply": "Back to full size, {you}.", "effect": "maxi"}

    if match(r"(?:show|open|pull up|bring up|bring back|switch to|go to)(?: me)?(?: the| my)? (?:dash ?board|panels|full screen view|command (?:center|centre))|"
             r"(?:dash ?board|command (?:center|centre))(?: mode)?"):
        return {"reply": "Command center up, {you}.", "effect": "dashboard"}
    if match(r"(?:clean|simple|minimal|focus screen) (?:mode|screen|view)|(?:hide|close)(?: the| my)? (?:dash ?board|panels)|"
             r"(?:clean up|declutter)(?: the| my| your)? (?:screen|view)|(?:make it )?less clutter(?:ed)?"):
        return {"reply": "Clearing the screen, {you}.", "effect": "clean"}

    # JARVIS himself: his window, pop-ups and the Holo Desk
    window = r"(?: jarvis| yourself| it| the (?:jarvis )?(?:window|screen|app)| (?:the |your |my )?(?:window|screen))?"
    if match(rf"(?:(?:put|make|set|turn|switch)(?: on)?{window}(?: (?:in|into|to|on))? ?(?:a )?|go |enter |open )?full ?screen(?: mode)?{window}"):
        return {"reply": "Full screen, {you}.", "window": "one"}
    if match(rf"(?:exit|leave|stop|close|quit|get out of|turn off)(?: the)? full ?screen(?: mode)?|"
             rf"(?:make|put){window}(?: (?:in|into))?(?: a)?(?: small)? window(?:ed)?(?: mode)?|small(?:er)? window"):
        return {"reply": "Back in a window, {you}.", "window": "window"}
    if match(r"(?:exit|close|leave|stop|quit|get out of|turn off|go back from)(?: of)?(?: the| my| this)? "
             r"(?:holo(?:gram|graphic)?(?: ?desk(?:top)?)?(?: mode)?|hand tracking|camera mode)|(?:go )?back to (?:the )?(?:main|normal|home) screen"):
        return {"reply": "Holo desk closed, {you}.", "effect": "holo_off"}
    if match(r"(?:close|clear|dismiss|hide|get rid of) (?:everything|all(?: of)?(?: (?:it|them|that))?)"):
        return {"reply": "All clear, {you}.", "effect": "holo_off", "panel": {"type": "none"}}
    found = match(r"(?:close|dismiss|hide|get rid of)(?: the| my| that| this) (weather|news|inbox|e ?mail|mail|camera|calculator|notes|"
                  r"calendar|browser|map|timers?|talk|chat|earth|globe|music|song|system|apps|search|to ?do|list|memory|sounds?|plan|remote)"
                  r"(?: (?:window|panel|pop ?up|app))?") or match(
        r"(?:close|dismiss|hide) (weather|news|inbox|camera|calculator|notes|calendar|browser|map|timers?|talk|earth|globe|plan|remote) "
        r"(?:window|panel|pop ?up)")
    if found:
        kind = {"inbox": "mail", "email": "mail", "e mail": "mail", "calculator": "calc", "map": "browser", "timers": "timer", "chat": "talk",
                "globe": "earth", "song": "music", "to do": "todo", "todo": "todo", "list": "lists", "sound": "sounds"}.get(found.group(1), found.group(1))
        return {"reply": "Closed, {you}.", "panel": {"type": "close", "kind": kind}}
    if match(r"(?:reload|refresh|restart)(?: yourself| jarvis| the (?:jarvis )?(?:window|screen))"):
        return {"reply": "Refreshing, {you}.", "effect": "reload"}

    # screens
    if match(r"(?:expand|spread|extend|go|use|show|take over)(?: out)?(?: (?:on|to|across|onto))?(?: on| to)? "
             r"(?:all|both|every)(?: of)?(?: my| the)? (?:monitors?|screens?)|all (?:monitors|screens)(?: mode)?"):
        return {"reply": "Spreading across every screen, {you}.", "window": "all"}
    if match(r"(?:(?:use |go back to |just )?(?:one|a single|my main|the main) (?:monitor|screen)(?: only| mode)?|"
             r"collapse(?: screens?)?|full ?screen|go borderless|borderless(?: mode)?)"):
        return {"reply": "Main screen only, {you}.", "window": "one"}
    if match(r"window(?:ed)? mode|exit full ?screen|leave full ?screen"):
        return {"reply": "Back in a window, {you}.", "window": "window"}
    if match(r"(?:show yourself|come back|where are you|show your (?:window|face))"):
        return {"reply": "Right here, {you}.", "window": "show"}
    if match(r"(?:run |go |work )?in the background"):
        return {"reply": "Working in the background, {you}.", "window": "minimize"}
    if match(r"minimi[sz]e(?: (?:yourself|the window|jarvis|this))?|hide(?: yourself| jarvis| the window)"):
        return {"reply": "Out of your way, {you}.", "window": "minimize", "effect": "quiet"}

    found = match(r"(?:turn )?(?:performance|lite|light|fast) mode (on|off)") or match(r"turn (on|off) (?:performance|lite|light|fast) mode")
    if found:
        on = found.group(1) == "on"
        return {"reply": f"Performance mode {found.group(1)}, {{you}}.", "effect": "lite_on" if on else "lite_off"}

    found = (match(r"(?:turn )?(?:hands ?free|always listening|name listening|listening)(?: mode)? (on|off)")
             or match(r"turn (on|off) (?:hands ?free|always listening|listening)(?: mode)?") or match(r"(stop) listening"))
    if found:
        on = found.group(1) == "on"
        return {"reply": "Say my name any time, {you}." if on else "I'll stop listening for my name, {you}.",
                "effect": "listen_on" if on else "listen_off"}

    # earth view and conversation
    found = match(r"(?:fly|take me|zoom) to (.+?)(?: on (?:the )?(?:earth|globe))?")
    if found and not (browsing.is_website(found.group(1)) and not re.search(r"on (?:the )?(?:earth|globe)$|^(?:fly|zoom)", said)):
        return {"reply": f"Flying to {found.group(1)}, {{you}}.", "panel": {"type": "earthfly", "query": found.group(1)}}
    if match(r"(?:show(?: me)?|open|pull up)(?: the)? (?:earth(?: view)?|globe|world)"):
        return {"reply": "Earth view, {you}.", "panel": {"type": "earth"}}
    if match(r"(?:let'?s|can we|i want to) (?:talk|chat|have a conversation)|conversation mode(?: on)?|talk to me"):
        return {"reply": "I'm all ears, {you}. What's on your mind?", "effect": "converse"}

    # the holo browser and maps
    found = match(r"show(?: me)? (.+?) on (?:the |a )?map") or match(r"(?:pull up|open|show(?: me)?) (?:a |the )?map of (.+)")
    if found:
        return {"reply": f"Here's {found.group(1)}, {{you}}.", "panel": {"type": "browse", "query": found.group(1), "mode": "map"}}
    found = match(r"(?:browse(?: to)?|look up) (.+?) (?:in|on) (?:the )?(?:holo )?browser") or match(r"browse(?: to)? (.+)")
    if found:
        return {"reply": "On screen, {you}.", "panel": {"type": "browse", "query": found.group(1), "mode": "web"}}
    if match(r"(?:open|pull up|show(?: me)?)(?: the| a| my)? (?:holo )?browser"):
        return {"reply": "Browser ready, {you}.", "panel": {"type": "browser"}}

    # holo desktop
    if match(r"(?:open |start |activate |enter |go to )?holo(?:gram|graphic)?(?: ?desk(?:top)?)?(?: mode)?|"
             r"(?:turn on |start )?(?:hand tracking|camera mode)"):
        return {"reply": "Holo desk is open, {you}.", "effect": "holo"}
    if match(r"(?:close|exit|stop|leave|turn off) (?:the )?(?:holo(?:gram)?(?: ?desk(?:top)?)?(?: mode)?|hand tracking|camera(?: mode)?)"):
        return {"reply": "Holo desktop closed, {you}.", "effect": "holo_off"}

    # pop-ups
    found = match(r"(?:pull up|bring up|show(?: me)?|pop up|open) (?:the |my |a )?(talk|chat|talking|weather|news|timers|timer|sounds|sound|memory|apps|search|calculator|notes|to ?do|remote|calendar|"
                  r"list|mission list|system|stats|camera|mirror)(?: (?:panel|window|pop ?up|feature))?")
    if found:
        kind = PANELS.get(found.group(1), "todo")
        extra = {"facts": skills.load()["memory"]} if kind == "memory" else {}
        reply = skills.weather_words(skills.load()["city"]) if kind == "weather" else "Here you are, {you}."
        return {"reply": reply, "panel": {"type": kind, **extra}}
    if match(r"(?:close|clear|dismiss|hide) (?:all )?(?:the )?(?:pop ?ups?|panels?|windows)"):
        return {"reply": "Cleared, {you}.", "panel": {"type": "none"}}

    if match(r"(?:change|pick|choose|set)(?: the| my| your)? (?:start(?: ?up)? )?sounds?(?: effects?)?"):
        return {"reply": "Pick your favorites, {you}.", "panel": {"type": "sounds"}}

    if match(r"(?:run|open|start|show)(?: the| my)? set ?up|set ?up(?: jarvis| my (?:keys|settings))?|(?:open )?settings"):
        return {"reply": "Opening setup, {you}.", "effect": "setup"}

    # email
    if match(r"(?:check|read|show(?: me)?|open|pull up|look (?:in|at))(?: my| the)? (?:e ?mails?|inbox|mail)|"
             r"(?:do i have )?(?:any )?(?:new )?(?:e ?mails?|mail)|inbox(?: sweep)?"):
        return inbox()

    # music
    found = match(r"(?:turn )?(?:spotify )?(?:auto ?play|pressing play)(?: for me)? (on|off)|turn (on|off) (?:spotify )?auto ?play|"
                  r"(stop|start) pressing play(?: for me)?")
    if found:
        on = (found.group(1) or found.group(2) or found.group(3)) in ("on", "start")
        data = skills.load()
        data["spotify_play"] = on
        skills.save(data)
        return {"reply": "I'll press play in Spotify for you, {you}." if on else "I'll leave pressing play to you, {you}."}
    found = (match(r"(?:use|switch to) (spotify|youtube|the pop ?up|your pop ?up|the player)(?: for (?:my )?(?:music|songs))?")
             or match(r"play (?:my )?(?:music|songs) (?:on|from|through|with|in) (spotify|youtube|the pop ?up|your pop ?up)"))
    if found:
        spotify = found.group(1) == "spotify"
        data = skills.load()
        data["music_app"] = "spotify" if spotify else "popup"
        skills.save(data)
        return {"reply": "Songs will open in Spotify, {you}." if spotify else "Songs will play right here in my pop-up, {you}."}
    recent = bool(_last) and time.time() - _last.get("at", 0) < 3600
    if recent and match(r"(?:play )?(?:another|a different|one more) (?:song|one|track|tune)(?: (?:by|from) (?:them|him|her|this artist|"
                        r"that artist|the same artist|the same singer|that band|this band))?|play more (?:by|from) (?:them|him|her|this artist|"
                        r"that artist|this band|that band)|more (?:by|from) (?:them|this artist)"):
        return another_song()
    if recent and _last.get("app") != "spotify" and match(r"next(?: song| track| one)?|skip(?: this| it)?(?: song| one| track)?|"
                                                          r"play (?:the )?next (?:song|one|track)"):
        return another_song()
    if recent and match(r"what(?:'s| is) (?:this|that|the) song(?: called)?|what song is (?:this|that|playing)|who sings (?:this|that)(?: song)?|"
                        r"what(?:'s| is) playing(?: right now)?|what am i listening to|who(?:'s| is) this(?: by)?|what(?:'s| is) this song by"):
        return {"reply": f"This is {_last['title']} by {_last['artist']}, {{you}}."}
    found = (match(rf"(?:stop|turn off|pause|end) (?:the )?(?:music|song|songs)(?: in| after) ({skills.DURATION})")
             or match(rf"(?:set (?:a )?)?(?:music|sleep) timer(?: for)? ({skills.DURATION})")
             or match(rf"(?:play|keep) (?:the )?(?:music|it) (?:on )?for (?:another )?({skills.DURATION})"))
    if found:
        seconds = skills.seconds_in(found.group(1))
        if 0 < seconds <= 6 * 3600:
            stop_music_later(seconds)
            return {"reply": f"The music will stop in {skills.spoken_time(seconds)}, {{you}}."}
    found = match(r"(?:play|put on|queue)(?: the song)? (.+?) (?:on|in|from|with) spotify") or match(r"(?:spotify|on spotify) play (.+)")
    if found:
        return music(found.group(1), "spotify")
    found = match(r"(?:play|put on) the song (.+)") or match(r"(?:play|put on) (.+ by .+?)(?! on youtube)")
    if found and "youtube" not in said:
        return music(found.group(1))
    if match(r"(?:open|play) (?:it|that|this)(?: song)? (?:in|on) spotify"):
        return {"reply": "Opening Spotify, {you}.", "panel": {"type": "spotify_last"}}

    found = (match(r"(?:turn )?(?:the )?phone reminders (on|off)") or match(r"turn (on|off) (?:the )?phone reminders"))
    if found:
        data = skills.load()
        data["phone_reminders"] = found.group(1) == "on"
        skills.save(data)
        if data["phone_reminders"] and not can_ring():
            return {"reply": PHONE_HELP}
        return {"reply": f"Phone reminders {found.group(1)}, {{you}}."}

    # ringing the real phone
    found = (match(rf"(?:call|ring) my (?:phone|cell(?: ?phone)?) in ({skills.DURATION})(?: (?:to|about) (.+))?")
             or match(r"(?:call|ring|test) (?:my |the )?(?:phone|cell(?: ?phone)?)(?: call)?(?: now)?()()"))
    if found:
        length, about = found.group(1), found.group(2) or ""
        message = f"{skills._you()}, this is Jarvis. " + (f"Reminder: {about}." if about else "You asked me to call.")
        if not can_ring():
            return {"reply": PHONE_HELP}
        if not length:
            return ({"reply": "Ringing your phone now, {you}."} if phone_call(message) else {"reply": PHONE_HELP})
        seconds = skills.seconds_in(length)
        if 0 < seconds <= 86400:
            clock = threading.Timer(seconds, phone_call, [message])
            clock.daemon = True
            clock.start()
            return {"reply": f"I'll ring your phone in {skills.spoken_time(seconds)}, {{you}}. Keep this computer on."}

    # JARVIS calls you
    found = match(rf"(?:call|ring) me in ({skills.DURATION})(?: (?:to|about) (.+))?")
    if found:
        seconds, about = skills.seconds_in(found.group(1)), found.group(2) or ""
        if 0 < seconds <= 86400:
            say = f"{skills._you().title()}, you asked me to call{' about ' + about if about else ''}."
            skills.add_timer(seconds, f"Call: {about or 'you'}", say, kind="call")
            return {"reply": f"I'll call you in {skills.spoken_time(seconds)}, {{you}}."}
    if match(r"(?:call|ring) (?:my (?:cell ?)?phone|my cell)(?: now)?|test (?:my |the )?phone(?: call)?") and not can_ring():
        return {"reply": PHONE_HELP}
    if match(r"(?:call|ring) (?:me|my (?:cell ?)?phone|my cell)(?: now)?|test (?:the |my )?(?:phone )?call|test my phone"):
        skills.add_timer(3, "Call", f"{skills._you().title()}, this is your call. All systems are running.", kind="call")
        return {"reply": "Calling you now."}

    # what to call you
    found = match(r"my last name is ([a-z' -]{2,30})")
    if found:
        name = found.group(1).title()
        return {"reply": f"Noted. Say call me Mister {name}, or call me Miss {name}."}
    found = match(r"(?:from now on )?call me (boss|sir|ma'?am|captain|chief|commander|(?:mister|mr|miss|ms|mrs|doctor|dr)\.? [a-z' -]{2,30})")
    if found:
        name = found.group(1)
        title = name.replace("mister", "Mister").title() if " " in name else name[:1].upper() + name[1:]
        return {"reply": f"Of course. {title} it is.", "title": title}

    # connecting email and phone: opens the little setup window, where the details are typed by hand
    found = match(r"(?:connect|set ?up|link|fix)(?: up)?(?: my| the)? (e ?mail|phone|phone calls)(?: thing| account)?")
    if found:
        which = "Email" if "mail" in found.group(1) else "Phone"
        open_setup(which)
        return {"reply": f"I've opened Connect {which}, {{you}}. Type the details in that window."}

    # phone contacts
    found = (match(r"(?:save |add )?(?:contact )?([a-z' ]{2,30}?)(?:'s)? (?:phone )?number (?:is |as )([\d ()+.-]{3,25})")
             or match(r"add (?:a )?contact ([a-z' ]{2,30}?) ([\d ()+.-]{7,25})"))
    if found and _number(found.group(2)):
        data = skills.load()
        name = found.group(1).removeprefix("my ").strip()
        data["contacts"] = {**data.get("contacts", {}), name: _number(found.group(2))}
        skills.save(data)
        return {"reply": f"Saved {name}, {{you}}. Say call {name} any time."}
    found = match(r"(?:call|phone|ring|facetime) (?:my )?([a-z' ]{2,30})")
    if found and len(found.group(1).split()) <= 3:
        name = found.group(1).strip()
        if name in skills.load().get("contacts", {}):
            return {"reply": f"{name.title()} is ready, {{you}}. Press call when you want.",
                    "panel": {"type": "phone", "name": name}}
        if len(name.split()) == 1:  # "call of duty" isn't a person
            return {"reply": f"I don't have {name}'s number, {{you}}. Say: {name}'s number is, then the number."}

    # websites
    found = match(r"(?:build|make|create|design|code) (?:me )?(?:a |an )?(?:web ?site|web ?page) (?:about |for |on |called )?(.+)")
    if found:
        build_site(found.group(1)[:200])
        return {"reply": "Building it now, {you}. I'll pop it up when it's ready.", "effect": "scan"}
    return None
