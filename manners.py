"""Knowing when to be quiet: "shut up", "not you", "nobody was talking", "nobody loves you, go to sleep".

These are answered at once, here on the computer, without asking the AI: he stops talking and stops listening, and
when you also tell him to sleep or go away he goes back to sleep. He doesn't argue or say anything back.
A plain "go to sleep" still gets his usual goodnight.
"""
from __future__ import annotations

import re

_LEAD = r"(?:(?:no|nah|bro|dude|man|ok(?:ay)?|jarvis|oh my god|omg|ugh|god|dang|yo)[\s,.!]+)*"
# said first, these mean "not now"
DISMISS = re.compile(
    _LEAD + r"(?:shut up|shut it|shush|hush|be quiet|keep quiet|quiet down|zip it|stop talking|go away|"
    r"leave me alone|not (?:you|now)|wrong (?:person|guy|one)|nobody (?:asked(?: you)?|(?:was|is) talking(?: to you)?|'?s talking(?: to you)?|"
    r"talked to you|called you|said your name)|no ?one (?:asked(?: you)?|(?:was|is) talking(?: to you)?|called you)|"
    r"i (?:wasn'?t|was not|'?m not|am not) talking to you|(?:i )?(?:didn'?t|did not) (?:say|call) (?:jarvis|you|your name)|"
    r"(?:i'?m |i was )?not talking to you|go back to sleep)\b", re.I)
# after a pause or "and" in a short sentence: "nobody loves you, go to sleep"
SLEEPY = re.compile(r"(?:^|[,.!?;]\s*|\band\s+|\bjust\s+)(?:go (?:back )?to (?:sleep|bed)|go away|leave me alone|shut up|be quiet)\b", re.I)
GO_TO_SLEEP = re.compile(r"\b(?:go (?:back )?to (?:sleep|bed)|go away|leave me alone|good ?night)\b", re.I)
PLAIN_GOODNIGHT = re.compile(r"(?:(?:ok(?:ay)?|jarvis|alright)[\s,]+)*(?:go (?:back )?to (?:sleep|bed))(?:[\s,]+(?:now|jarvis|please))*[.!]?", re.I)


def dismissal(text: str) -> dict | None:
    words = " ".join(text.replace("’", "'").split()).strip()
    if not words or PLAIN_GOODNIGHT.fullmatch(words):
        return None
    if not DISMISS.match(words) and not (len(words.split()) <= 12 and SLEEPY.search(words)):
        return None
    if GO_TO_SLEEP.search(words):
        return {"reply": "Going quiet.", "effect": "hush"}
    return {"reply": "Going quiet.", "effect": "quiet"}
