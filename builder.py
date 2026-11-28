"""Make me anything: "make me a Flappy Bird game", "build a coffee shop website", "make an app that ...".

JARVIS writes it with the AI while you watch the code arrive, then opens it so you can play or use it. "Make the
bird bigger" changes the last thing he made. Everything is one HTML file in the websites folder, shown in a locked
box that can't reach JARVIS or your files.
"""
from __future__ import annotations

import html as html_lib
import re
import threading
import time
from pathlib import Path

import pc_control
import skills

FOLDER = Path(__file__).resolve().parent / "websites"
stream = None  # jarvis.py plugs in the AI: (instructions, request, on_text) -> the whole reply, streamed piece by piece
_last: dict = {}  # what was made last: {"what", "kind", "folder", "html", "at"}
_busy = threading.Lock()

RULES = ("You are an expert creative developer. Make ONE complete, polished, working single-file HTML page. All CSS and "
         "JavaScript inline in that one file: no external files, images, fonts or libraries (draw with canvas, CSS and "
         "emoji, make sounds with the Web Audio API: short, soft and pleasant, never harsh, buzzing, screeching or loud, with each sound's gain at 0.2 or less and a game-over sound that is a gentle low bloop, not a crash). It must work on first load with no errors, fill the window, and "
         "work with mouse, keyboard and touch. Wrap every use of localStorage in try/catch (it may be blocked). Keep it "
         "suitable for all ages. No weapons, gore or anything unkind. Reply with only the HTML, starting with <!doctype html> "
         "and ending with </html>. No explanations.")
KINDS = {
    "game": "It's a GAME: a title screen with a big Start button, clear instructions, smooth 60fps play, a score and a saved "
            "high score, sound effects, a game over screen with Play again, and difficulty that slowly ramps up. Make it "
            "look great: bright colours, nice shapes, little particles and animation.",
    "website": "It's a WEBSITE: a beautiful modern multi-section landing page with a hero, sections, cards, a gallery made "
               "with CSS shapes or emoji, a contact form that just shows a thank-you, smooth scrolling and gentle "
               "animations. Make the words fit the subject; invent sensible names and details.",
    "app": "It's an APP: a clean, modern interface that really works (saves its data in localStorage), with nice spacing, "
           "buttons, small animations, and an empty state that shows how to use it.",
}
GAME_WORDS = r"game|clone|platformer|shooter|runner|racer|racing|puzzle|quiz game|tetris|snake|pong|flappy|breakout|pac-?man|minecraft|mario|2048|tic tac toe|chess|checkers|memory game|clicker|dino"
SITE_WORDS = r"website|web ?site|web ?page|landing page|home ?page|site|portfolio|blog"
APP_WORDS = r"app|tool|calculator|timer app|tracker|planner|to ?do list|todo|converter|drawing pad|paint|piano|soundboard|stopwatch|dashboard"
BAD = re.compile(r"\b(?:gun|guns|shoot people|kill|blood|gore|bomb|knife|porn|nude|sex|drugs?|hack(?:ing)? into|steal|virus|malware|keylogger|phish\w*)\b")


def kind_of(what: str) -> str:
    if re.search(rf"\b(?:{GAME_WORDS})\b", what):
        return "game"
    if re.search(rf"\b(?:{SITE_WORDS})\b", what):
        return "website"
    return "app"


def _page(text: str) -> str:
    found = re.search(r"(?is)<!doctype html.*?</html>", text or "") or re.search(r"(?is)<html.*?</html>", text or "")
    return found.group(0) if found else ""


def _title(what: str) -> str:
    what = re.sub(r"\b(?:a|an|the|me|my|for me|please|that|which)\b", " ", what)
    return " ".join(w.capitalize() if not w.isupper() else w for w in what.split())[:40] or "Build"


def _push(panel: dict, say: str = "") -> None:
    event = {"type": "panel", "panel": panel}
    if say:
        event["say"] = say.replace("{you}", skills._you())
    skills.events.push(event, keep=120)


def _save(slug: str, html: str) -> str:
    folder = FOLDER / f"{slug}-{time.strftime('%H%M%S')}"
    if not pc_control.DRY_RUN:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(html, encoding="utf-8")
    return folder.name


def build(what: str, change: str = "", bugs: str = "") -> None:
    """Write it in the background, showing the code as it comes, then open it. bugs: errors the screen found when it tested it."""
    kind = _last["kind"] if change or bugs else kind_of(what)
    title = _last["title"] if change or bugs else _title(what)
    job = _last["job"] if bugs else f"b{time.time_ns()}"
    fixes = _last.get("fixes", 0) + 1 if bugs else 0
    _push({"type": "build", "job": job, "title": title, "kind": kind, "stage": "Debugging" if bugs else "Planning", "restart": True})

    def run() -> None:
        with _busy:
            last, written, steps = time.time(), [], {"html": "Laying out the page", "<style": "Styling it", "<script": "Writing the logic",
                                                    "function": "Building the parts", "requestAnimationFrame": "Adding animation",
                                                    "AudioContext": "Adding sound", "localStorage": "Saving progress"}
            shown = {"stage": "Writing", "length": 0}

            def on_text(piece: str) -> None:
                nonlocal last
                if piece == "\x00RESET":  # a different brain took over: the screen starts again with its writing
                    written.clear()
                    shown["length"] = 0
                    _push({"type": "build", "job": job, "title": title, "kind": kind, "stage": "Writing", "restart": True})
                    last = 0
                    return
                written.append(piece)
                if time.time() - last < 0.35:
                    return
                last = time.time()
                so_far = "".join(written)
                stage = next((name for mark, name in reversed(list(steps.items())) if mark in so_far), "Writing")
                _push({"type": "build", "job": job, "title": title, "kind": kind, "stage": stage, "more": so_far[shown["length"]:]})
                shown["length"] = len(so_far)

            if bugs:
                request = (f"Here is a {kind}:\n\n{_last['html'][:60000]}\n\nWhen it was tested (the page loaded, then its first button was "
                           f"clicked and Space pressed) these errors happened:\n{bugs}\n\nFind the cause and fix every one so it runs with "
                           "no errors. Keep everything else the same. Reply with the whole fixed file.")
            elif change:
                request = (f"Here is the current {kind}:\n\n{_last['html'][:60000]}\n\nChange it like this: {change}. Keep everything else "
                           "working. Reply with the whole new file.")
            else:
                request = f"Make this {kind}: {what}"
            try:
                text = stream(f"{RULES} {KINDS[kind]}", request, on_text) if stream else ""
            except Exception as err:  # noqa: BLE001 - said out loud instead of dying quietly
                pc_control._log(f"Build failed: {err!r}")
                text = "" if "per-day" not in str(err) else "OUT"
            html = _page(text)
            if not html:
                words = ("I've used up today's free questions, {you}, so I can't build right now." if text == "OUT"
                         else f"I couldn't finish the {kind}, {{you}}. Try asking again.")
                _push({"type": "build", "job": job, "title": title, "kind": kind, "stage": "Failed", "failed": True}, words)
                return
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or kind
            folder = _save(slug, html)
            _last.update(what=_last.get("what", what) if change or bugs else what, kind=kind, title=title, folder=folder, html=html,
                         at=time.time(), job=job, fixes=fixes, change=change or _last.get("change", "") if bugs else change)
            _push({"type": "build", "job": job, "title": title, "kind": kind, "stage": "Testing", "done": True, "html": html, "folder": folder,
                   "fixes": fixes})
            skills.show_screen()

    threading.Thread(target=run, daemon=True).start()


def tested(job: str, errors: str) -> None:
    """The screen ran it: say it's ready, or fix what broke (twice at most, then show it anyway)."""
    if not _last or job != _last.get("job"):
        return
    kind = _last["kind"]
    if errors and _last.get("fixes", 0) < 2 and not _busy.locked():
        pc_control._log(f"Build test found: {errors[:300]}")
        _push({"type": "build", "job": job, "title": _last["title"], "kind": kind, "stage": "Debugging"},
              "Found a bug while testing it, {you}. Fixing it now." if not _last.get("fixes") else "One more bug. On it.")
        build(_last["what"], bugs=errors[:1500])
        return
    verb = {"game": "Ready to play", "website": "Your website is ready", "app": "Your app is ready"}[kind]
    first = "Updated" if _last.get("change") else verb
    note = " I found and fixed a bug while testing it." if _last.get("fixes") and not errors else ""
    _push({"type": "build", "job": job, "title": _last["title"], "kind": kind, "stage": "Done", "done": True, "show": True,
           "html": _last["html"], "folder": _last["folder"]},
          f"{first}, {{you}}.{note} {'Have a go.' if kind == 'game' else 'Take a look.'} Say change it, and what to change.")


def _kind_of_page(html: str, name: str) -> str:
    if re.search(rf"\b(?:{GAME_WORDS})\b", name.replace("-", " ")) or re.search(r"(?i)game ?over|high ?score", html):
        return "game"
    return "website" if re.search(r"(?i)<(?:nav|footer)\b", html) else "app"


def gallery(limit: int = 12) -> list[dict]:
    """Everything built so far (newest first), for the Arcade."""
    found = []
    folders = sorted((p for p in FOLDER.glob("*/index.html")), key=lambda p: p.stat().st_mtime, reverse=True) if FOLDER.is_dir() else []
    seen = set()
    for page in folders:
        try:
            html = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        named = re.search(r"(?is)<title>(.*?)</title>", html)
        title = " ".join(html_lib.unescape(named.group(1) if named else page.parent.name.rsplit("-", 1)[0].replace("-", " ")).split())[:40] or "Build"
        if title.lower() in seen:  # older copies of something that was changed later
            continue
        seen.add(title.lower())
        found.append({"folder": page.parent.name, "title": title, "kind": _kind_of_page(html, page.parent.name),
                      "when": time.strftime("%b %d", time.localtime(page.stat().st_mtime)), "html": html})
        if len(found) >= limit:
            break
    return found


def open_folder(folder: str) -> dict | None:
    """Bring back something built before, so it can be played and changed again."""
    page = FOLDER / folder / "index.html"
    if not re.fullmatch(r"[a-z0-9-]+", folder or "") or not page.is_file():
        return None
    item = next((g for g in gallery(60) if g["folder"] == folder), None)
    html = page.read_text(encoding="utf-8", errors="replace")
    title = item["title"] if item else folder
    kind = item["kind"] if item else _kind_of_page(html, folder)
    job = f"b{time.time_ns()}"
    _last.update(what=title, kind=kind, title=title, folder=folder, html=html, at=time.time(), job=job, fixes=0, change="")
    return {"type": "build", "job": job, "title": title, "kind": kind, "stage": "Done", "done": True, "show": True, "html": html, "folder": folder}


def recent() -> bool:
    return bool(_last) and time.time() - _last.get("at", 0) < 3600


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    found = (re.fullmatch(rf"(?:can you |please )?(?:make|build|code|create|program|design|write|generate|develop)(?: me| us)?(?: a| an| the| my)? "
                          rf"(?P<what>(?:.+? )?(?:{GAME_WORDS}|{SITE_WORDS}|{APP_WORDS})(?: .+)?)", said)
             or re.fullmatch(r"(?:can you |please )?(?:make|build|code|create|program)(?: me)? (?:a |an )?(?P<what>(?:copy|version|clone) of .+)", said))
    if found:
        what = found.group("what").strip()
        if re.fullmatch(r"(?:3d )?(?:model|hologram|holographic).*|.*\b(?:3d model|stl|3d print)\b.*", what):
            return None  # the workshop and the hologram table do those
        if re.search(r"\b(?:list|reminder|timer|alarm|routine|playlist|flashcards?|password|note|report|essay|story|poem)\b", what) and not re.search(GAME_WORDS, what):
            return None  # other skills do those
        if BAD.search(what):
            return "I won't build that one, {you}. Pick something else and I'm on it."
        if _busy.locked():
            return "I'm still building the last one, {you}. Give me a moment."
        build(what)
        kind = kind_of(what)
        return {"reply": f"On it, {{you}}. Building your {_title(what).lower() if kind == 'game' else kind} now. Watch it come together.",
                "effect": "scan"}
    if re.fullmatch(r"(?:show|open|pull up|bring up)(?: me)? (?:my |the )?(?:arcade|games|builds|creations|projects|websites|apps|things you(?:'ve| have) (?:built|made))"
                    r"|what (?:have you|did you) (?:built|made|build|make)(?: for me)?|(?:open |show )?(?:the )?arcade", said):
        items = gallery()
        if not items:
            return "Nothing built yet, {you}. Say make me a game, and what kind."
        return {"reply": f"Your arcade, {{you}}. {len(items)} {'build' if len(items) == 1 else 'builds'}. Say open, and its name.",
                "panel": {"type": "arcade", "items": items}}
    found = re.fullmatch(r"(?:open|play|load|launch|pull up|bring back)(?: me)? (?:my |the |that )?(?P<name>.+?)(?: game| website| site| app| again)*", said)
    if found and not re.fullmatch(r"(?:last|new|latest)?(?: ?(?:game|website|site|app|build))?", found.group("name")):
        name = found.group("name").replace(" ", "")
        match = next((g for g in gallery(60) if len(name) >= 3 and (name in g["title"].lower().replace(" ", "") or name in g["folder"].replace("-", ""))), None)
        if match:
            panel = open_folder(match["folder"])
            if panel:
                return {"reply": f"{match['title']}, back up, {{you}}.", "panel": panel}
    if not recent():
        return None
    change = (re.fullmatch(r"(?:change|update|edit|improve|fix|tweak) (?:the |my |this |that )?(?:game|website|site|app|page|it)(?:,| so| to| and| by)? (?P<c>.+)", said)
              or re.fullmatch(r"(?:make|add|put|give) (?P<c>.+?) (?:to|in|on|into) (?:the |my |this )?(?:game|website|site|app|page)", said)
              or re.fullmatch(r"make the (?:game|website|site|app|page) (?P<c>.+)", said)
              or re.fullmatch(r"(?:in the (?:game|website|app),? )(?P<c>.+)", said))
    if change:
        if _busy.locked():
            return "I'm still on the last change, {you}."
        build(_last["what"], change.group("c"))
        return {"reply": f"Changing it now, {{you}}: {change.group('c')}.", "effect": "scan"}
    if re.fullmatch(r"(?:open|show|play|launch|pull up)(?: me)? (?:the |my |that )?(?:last |new )?(?:game|website|site|app|build)(?: again)?(?: in (?:the )?browser)?", said):
        if "browser" in said:
            import features  # noqa: PLC0415
            features.open_site(_last["folder"])
            return "Opened in your browser, {you}."
        return {"reply": "Here it is, {you}.", "panel": {"type": "build", "job": f"b{time.time_ns()}", "title": _last["title"], "kind": _last["kind"],
                                                         "stage": "Done", "done": True, "show": True, "html": _last["html"], "folder": _last["folder"]}}
    return None
