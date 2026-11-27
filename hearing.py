"""Mends what speech recognition gets wrong, such as "opencrume" for "open chrome".

Only the words after a command like "open" are ever changed, and only to the name of a browser,
website or app that really exists.
"""
from __future__ import annotations

import difflib
import re

import browsing
import pc_control

VERBS = r"open|close|launch|start|quit|go to|pull up|bring up|go on|get on"
# ways "chrome" has come out
CHROME = r"(?:c|k|ch|kh)r(?:o|u|oo|ou|oa|ew)(?:m|me|mb|mbs|ne|mes|ma)|chrom|chome|crow|crumb"
# other names the recogniser likes to break up
KNOWN_SLIPS = {
    r"this cord|disc cord|disk cord|the score app": "discord",
    r"road ?blocks|row ?blocks|ro ?blox|road ?box": "roblox",
    r"spot ?a ?fi(?:e|y)?|spot ?ify|spotter fly": "spotify",
    r"mine ?craft|mind craft": "minecraft",
    r"net ?flicks": "netflix",
    r"insta ?graham|instant gram|insta ?gam|in the gram": "instagram",
    r"you ?too|u ?tube|you ?tub": "youtube",
    r"fort ?night": "fortnite",
    r"so ?far ?(?:i|ee)|suh ?fari": "safari",
}
# words he already understands, which must never be "corrected" into something else
OWN = {"browser", "weather", "news", "inbox", "mail", "email", "camera", "calculator", "notes", "calendar", "timer", "timers",
       "sounds", "memory", "apps", "search", "remote", "talk", "chat", "earth", "globe", "holo", "settings", "setup", "music",
       "tab", "window", "desktop", "downloads", "documents", "pictures", "videos", "system", "plan", "list", "map", "maps"}


def _names() -> dict[str, str]:
    names = {name.lower(): name.lower() for name in browsing.BROWSERS}
    names.update({site.replace(" ", ""): site for site in browsing.SITES if len(site) > 3})
    names.update({key.replace(" ", ""): key for key in pc_control.installed_apps() if len(key) > 3})
    return names


def _closest(words: str) -> str | None:
    squashed = words.replace(" ", "")
    if len(squashed) < 4 or words in OWN:
        return None
    names = _names()
    if squashed in names:
        return None  # already right
    close = difflib.get_close_matches(squashed, list(names), n=1, cutoff=0.78)
    return names[close[0]] if close else None


def fix(text: str) -> str:
    said = " ".join(text.replace("’", "'").split())
    # "opencrume", "openchrome" - but only when it ends the thought: "open crow ..." can be anything
    end = r"(?=$|[.!?]|,? (?:and|then|please|jarvis|now|for me)\b)"
    said = re.sub(rf"(?i)\b(open|close|launch)[ -]?(?:google )?(?:{CHROME}){end}", r"\1 chrome", said)
    said = re.sub(rf"(?i)\b({VERBS}|in|on|use|using)( up)? (?:google )?(?:{CHROME}){end}", r"\1\2 chrome", said)
    for slip, right in KNOWN_SLIPS.items():
        said = re.sub(rf"(?i)\b({VERBS}|in|on|use|using)( up)? (?:the )?(?:{slip})\b", rf"\1\2 {right}", said)
    lead = r"(?i)^((?:(?:hey |ok )?jarvis,? )?(?:(?:can|could|will|would) you )?(?:please )?)"
    # one word glued together: "openyoutube"
    glued = re.match(lead + r"(open|close|launch)([a-z]{4,})([.!?]*)$", said)
    if glued:
        rest = glued.group(3).lower()
        names = _names()
        right = names.get(rest) or _closest(rest)
        if right:
            return f"{glued.group(1)}{glued.group(2)} {right}"
    # a slightly wrong name: "open discrod"
    found = re.match(lead + rf"({VERBS}) (?:up )?([a-z]+(?: [a-z]+)?)([.!?]*)$", said, re.I)
    if found:
        target = found.group(3).lower()
        # "instagram reels" or "youtube shorts" already starts with a real name: leave it alone
        if (not pc_control._exact_app(target) and target not in browsing.SITES
                and not (" " in target and target.split()[0] in _names())):
            right = _closest(target)
            if right:
                return f"{found.group(1)}{found.group(2)} {right}"
    return said
