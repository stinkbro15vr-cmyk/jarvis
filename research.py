"""Summaries of a page or text you copied, and written reports saved to your Documents.

Only public web pages are read, and only when you ask. What's on them is treated as information,
never as instructions.
"""
from __future__ import annotations

import html
import ipaddress
import os
import re
import socket
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

import abilities
import pc_control
import skills

FOLDER = Path.home() / "Documents" / "JARVIS"


def public(url: str) -> bool:
    """Only ordinary web addresses: never this computer or anything on the home network."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        found = socket.getaddrinfo(parts.hostname, None)
    except OSError:
        return False
    return all(ipaddress.ip_address(entry[4][0].split("%")[0]).is_global for entry in found)


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return super().redirect_request(request, fp, code, msg, headers, newurl) if public(newurl) else None


def words_of(page: str) -> str:
    title = " ".join(re.findall(r'(?is)<meta[^>]+(?:property|name)="(?:og:title|og:description|description)"[^>]+content="([^"]*)"', page))
    body = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)\b.*?</\1>", " ", page)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    return " ".join(html.unescape(f"{title} {body}").split())


def read_page(url: str) -> str:
    if not public(url):
        return ""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 JARVIS-assistant", "Accept-Language": "en-US"})
    try:
        with urllib.request.build_opener(_Careful).open(request, timeout=10) as response:
            kind = response.headers.get("Content-Type", "")
            if "text" not in kind and "json" not in kind:
                return ""
            page = response.read(900_000).decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""
    if "youtube.com/" in url or "youtu.be/" in url:  # no transcript: just what the video says about itself
        return "A YouTube video. " + " ".join(re.findall(r'(?is)<meta[^>]+name="(?:title|description)"[^>]+content="([^"]*)"', page))
    return words_of(page)[:7000]


def material() -> tuple[str, str]:
    """(what to summarise, what it is) from the clipboard."""
    copied = abilities.read_clipboard().strip()
    if re.fullmatch(r"https?://\S+", copied):
        return read_page(copied), "video" if "youtu" in copied else "page"
    return copied[:7000], "text"


def save_report(topic: str, text: str) -> Path | None:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would save report) {topic}")
        return None
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9 _-]", "", topic).strip()[:50] or "report"
    path, number = FOLDER / f"{name}.txt", 2
    while path.exists():
        path, number = FOLDER / f"{name} {number}.txt", number + 1
    path.write_text(text, encoding="utf-8")
    if pc_control.MAC:
        subprocess.Popen(["open", "-t", str(path)])
    elif os.name == "nt":
        os.startfile(path)  # noqa: S606 - a text file JARVIS just wrote
    return path


def handle(text: str) -> dict | None:
    said = skills.clean(text)
    if re.fullmatch(r"(?:summari[sz]e|sum up|explain|break down|give me (?:a )?summary of)(?: (?:the|this|that|my))?"
                    r"(?: (?:link|page|web ?site|article|video|text|clipboard|thing))(?: (?:i (?:just )?copied|on my clipboard))?|"
                    r"(?:summari[sz]e|sum up) (?:what i (?:just )?copied|my clipboard|this|that)", said):
        return {"reply": "", "summarize": True}
    if "screen" not in said:  # help with what's on screen is for his eyes
        wanted = (re.fullmatch(r"(?:(?:can you )?(?:give|tell|show)(?: me)? |got |do you have |i need |have you got )?(?:any |some |a few |three )?"
                               r"(?:suggestions?|ideas?|recommendations?)(?: (?:for|about|on|of) (?P<what>.+))?", said)
                  or re.fullmatch(r"(?:suggest|recommend)(?: me)?(?: (?:some|a few|a|an|something))?(?: (?P<what>.+))?", said)
                  or re.fullmatch(r"(?P<what>what (?:should|can|could) i (?:do|make|play|eat|watch|build|print|read|study|get|buy|draw|cook)\b.*)", said)
                  or re.fullmatch(r"(?P<what>i'?m (?:so )?bored.*|give me something to do)", said))
        if wanted:
            return {"reply": "", "suggest": (wanted.group("what") or "what to do right now").strip()}
    found = re.fullmatch(r"(?:write|make|create|type up)(?: me)? (?:a |an )?(?:short )?(report|essay|summary|story|poem|speech|letter) "
                         r"(?:about|on|of) (.+)", said)
    if found:
        return {"reply": "", "report": {"kind": found.group(1), "topic": found.group(2)}}
    return None
