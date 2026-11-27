"""Looks facts up on Wikipedia before the AI answers, so he gets them right.

Only general questions are looked up ("how tall is Mount Everest"). Anything about you
("my", "I", "me") stays out of it.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

API = "https://en.wikipedia.org/w/api.php"
ASKING = re.compile(r"^(?:who(?:'s| is| was| are| were| made| invented| created| wrote| won| painted| discovered| founded| owns)|"
                    r"what(?:'s| is| was| are| were) |what year|when (?:was|did|were)|where(?:'s| is| was| are| were| did)|"
                    r"how (?:tall|old|big|far|long|many|much|fast|heavy|high|deep)|tell me (?:about|who|what)|"
                    r"do you know (?:who|what|about)|have you heard of|which )")
PERSONAL = re.compile(r"\b(?:my|mine|i|i'm|me|we|us|our|you|your|today|tonight|tomorrow|yesterday|now|weather|timer|time is|"
                      r"screen|list|remind|he|she|him|her|his|they|them|their|it|its|that|this)\b")
FILLER = re.compile(r"^(?:who(?:'s| is| was| are| were)|what(?:'s| is| was| are| were| year)|when (?:was|did|were|is)|"
                    r"where(?:'s| is| was| are| were| did)|tell me about|tell me|do you know about|do you know|have you heard of|"
                    r"which|how many|how much)\s+|^(?:the|a|an) ")
_cache: dict[str, str] = {}


def look_up(said: str) -> str:
    """A few lines from Wikipedia that may help answer this, or nothing."""
    said = said.lower().strip(" ?.!")
    if not ASKING.match(said) or PERSONAL.search(said) or not 8 <= len(said) <= 200:
        return ""
    query = FILLER.sub("", FILLER.sub("", said)).strip() or said
    if query in _cache:
        return _cache[query]
    address = API + "?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrlimit": 3,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 3, "exchars": 700})
    request = urllib.request.Request(address, headers={"User-Agent": "JARVIS-assistant/4.5 (personal voice assistant)"})
    began = time.time()
    try:
        with urllib.request.urlopen(request, timeout=4) as response:  # noqa: S310 - fixed https address
            pages = json.loads(response.read(400_000)).get("query", {}).get("pages", {})
    except Exception:  # noqa: BLE001 - a lookup that fails just means answering without it
        return ""
    best = sorted(pages.values(), key=lambda p: p.get("index", 9))
    notes = " | ".join(f"{p.get('title')}: {' '.join(str(p.get('extract', '')).split())}" for p in best if p.get("extract"))
    if notes and time.time() - began < 6:
        _cache[query] = notes[:2200]
        while len(_cache) > 60:
            _cache.pop(next(iter(_cache)))
    return notes[:2200]
