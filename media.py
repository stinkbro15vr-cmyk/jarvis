"""Whole songs and videos, not previews: JARVIS finds the video on YouTube and plays it."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

import browsing
import pc_control
import skills

AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
_found: dict[str, str] = {}


def _walk(node, out: list[str]) -> None:
    """Every video in YouTube's list of results, in order."""
    if len(out) >= 5:
        return
    if isinstance(node, dict):
        video = node.get("videoRenderer")
        if isinstance(video, dict) and video.get("videoId"):
            out.append(video["videoId"])
            return
        card = node.get("lockupViewModel")
        if isinstance(card, dict) and str(card.get("contentType", "")).endswith("VIDEO") and card.get("contentId"):
            out.append(card["contentId"])
            return
        for value in node.values():
            _walk(value, out)
    elif isinstance(node, list):
        for value in node:
            _walk(value, out)


def results(page: str) -> list[str]:
    found = re.search(r"ytInitialData\s*=\s*(\{.*?\});\s*</script>", page, re.S)
    out: list[str] = []
    if found:
        try:
            _walk(json.loads(found.group(1)), out)
        except json.JSONDecodeError:
            pass
    return [v for v in out if re.fullmatch(r"[\w-]{11}", v)]


def find(words: str) -> str | None:
    """The first video for these words, or None."""
    words = " ".join(words.split())[:120]
    if words in _found:
        return _found[words]
    if pc_control.DRY_RUN:
        return "dQw4w9WgXcQ"
    request = urllib.request.Request("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": words}),
                                     headers={"User-Agent": AGENT, "Accept-Language": "en-US", "Cookie": "SOCS=CAI"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310 - fixed https address
            videos = results(response.read(3_000_000).decode("utf-8", "replace"))
    except (OSError, ValueError):
        return None
    if videos:
        _found[words] = videos[0]
    return videos[0] if videos else None


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    found = match(r"(pause|stop|resume|continue|unpause)(?: playing)?(?: (?:the |this |that )?(?:music|song|video))")
    if found:
        what = "play" if found.group(1) in ("resume", "continue", "unpause") else "stop" if found.group(1) == "stop" else "pause"
        return {"reply": "Done, {you}.", "effect": f"music_{what}"}
    # Instagram: reels, or someone's page
    verbs = r"(?:play|watch|open|show(?: me)?|pull up|go to|check(?: out)?)"
    if match(rf"{verbs} (?:me )?(?:some |the )?(?:(?:instagram|insta) )?reels(?: on (?:instagram|insta))?"):
        browsing.launch(skills.load().get("browser"), "https://www.instagram.com/reels/")
        return "Reels coming up, {you}."
    found = (match(rf"{verbs} (?:me )?(.+?)(?:'s)? (?:reels|videos|posts) on (?:instagram|insta)")
             or match(rf"{verbs} (?:me )?(.+?)'s (?:instagram|insta)(?: page| account| reels)?")
             or match(rf"{verbs} (?:me )?(.+?) on (?:instagram|insta)"))
    # "open chrome and go to ... on instagram" names a browser: the website part of JARVIS handles that
    if found and not re.search(rf"\b(?:{browsing.B}|and|go to)\b", found.group(1)):
        who = found.group(1).strip()
        handle_ =re.sub(r"[^a-z0-9._]", "", who.replace(" underscore ", "_").replace(" dot ", "."))
        url = (f"https://www.instagram.com/{handle_}/" if handle_ and " " not in who
               else "https://www.instagram.com/explore/search/keyword/?q=" + urllib.parse.quote_plus(who))
        browsing.launch(skills.load().get("browser"), url)
        return f"Opening {who} on Instagram, {{you}}."

    found = (match(r"(?:play|put on|watch|open|show me) (.+?) (?:on|in|from) (?:youtube|you tube|yt)") or match(r"(?:youtube|yt) play (.+)")
             or match(r"(?:play|watch|show) (?:me )?(?:a |the )?(?:youtube )?video (?:of|about|on) (.+)")
             or match(r"(?:play|watch|show me|put on) (?:me )?(?:a |an |some )?(?!(?:the )?(?:last|latest|newest)\b)(.+?) (?:youtube )?videos?"))
    if found:
        wanted = found.group(1)
        video = find(wanted)
        url = f"https://www.youtube.com/watch?v={video}" if video else \
            "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(wanted)
        browsing.launch(skills.load().get("browser"), url)
        return f"Playing {wanted} on YouTube, {{you}}." if video else f"Here's what YouTube has for {wanted}, {{you}}."
    return None


NOT_SONGS = re.compile(r"\b(?:game|games|trivia|quiz|chess|riddle|lo ?fi|video|videos|movie|show|episode|next|previous|"
                       r"it|that|this|them|clip|clips|recording|highlight|highlights)\b")


def song_request(text: str) -> str | None:
    """What to play for a bare 'play something' that isn't an app or a game."""
    found = re.fullmatch(r"(?:play|put on)(?: me)?(?: the song| some| a bit of)? (.{2,80})", skills.clean(text))
    if not found or NOT_SONGS.search(found.group(1)):
        return None
    return re.sub(r" (?:song|music)$", "", found.group(1))
