"""The call helper: "help me call the pizza place". JARVIS writes down what to say, puts it on the screen, and starts
the call once you give him the number. You do the talking; he never speaks to the other person.
"""
from __future__ import annotations

import re
import time

import messaging
import skills

write = None  # jarvis.py supplies the AI writer: (instructions, request) -> text
WAIT = 900  # how long the script stays "live", so you can still say the number or change it
ASKING = 120  # how long he waits for an answer to his own question
_job: dict | None = None

EMERGENCY = re.compile(r"\b(?:911|9 1 1|nine one one|999|112|police|ambulance|fire (?:department|brigade)|emergency)\b")
CALL = r"(?:call(?:ing)?|phon(?:e|ing)|ring(?:ing)?)"
START = (
    rf"(?:can you |could you |please )?help me (?:to )?{CALL}(?: up)?(?: (?P<rest>.+))?",
    rf"(?:can you |could you |please )?help me (?:make|with) (?:a |my )?(?:phone )?call(?: (?:to|with) (?P<rest>.+))?",
    r"(?:open |start )?(?:the )?call help(?:er)?(?: (?:for|to call) (?P<rest>.+))?",
    rf"i (?:need|have|got|want) to {CALL} (?P<rest>.+?)(?: and| but)? (?:what (?:do|should) i say|i don'?t know what to say)",
    rf"what (?:do|should) i say (?:when|if) i(?:'m)? {CALL} (?P<late>.+)",
    r"(?:write|make|give) me (?:a )?(?:phone )?call script(?: (?:for|to call|for calling) (?P<rest>.+))?",
)
NUMBER = re.compile(r"(?:(?:ok(?:ay)? |now )?(?:call|dial)(?: up)? |it'?s |(?:(?:the|their|his|her) )?(?:phone )?number is )?"
                    r"(?P<n>[\d ()+.-]{7,25}|(?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|\d) ?){7,15})(?: please| now)?")


def _split(rest: str) -> tuple[str, str]:
    """'the dentist to move my appointment' as who, and what it's about (still starting with to, about...)."""
    found = re.fullmatch(r"(?P<who>.+?) (?P<about>(?:to|about|because|and|so i can|asking) .+)", rest.strip())
    who, about = (found.group("who"), found.group("about")) if found else (rest.strip(), "")
    return who.strip(), re.sub(r"^and ", "to ", about)


def _plain_script(who: str, about: str) -> list[str]:
    """Used when no AI brain can be reached."""
    about = about.strip(" .!?")
    if re.match(r"(?:to|about|because) ", about):
        why = f"I'm calling {about}."
    elif about.startswith("so i can "):
        why = f"I'm calling to {about[9:]}."
    elif about.startswith("asking "):
        why = f"I'm calling, {about}."
    else:
        why = f"Here's why I'm calling: {about}."
    return ["Hi, my name is [name].", re.sub(r"\bi\b", "I", why), "Sorry, could you say that again?",
            "Okay, thank you. Bye!"]


def _script(who: str, about: str, changes: list[str]) -> list[str]:
    asked = f"Who I'm calling: {who}\nWhy: {about}" + "".join(f"\nAlso: {c}" for c in changes)
    text = write(
        "Write what a young person should say on a phone call they are making for themself. Reply with 4 to 7 short "
        "lines and nothing else: how to start (use [name] where their name goes, and mention no school or company), what "
        "they need, what to answer if the other side is likely to ask something (write those as: If they ask for your "
        "name: [name]), and how to say goodbye. Only the words to say, plus those 'If they ask' lines. Never invent facts such as times, prices, addresses or numbers: write [time], [address] and so "
        "on. No headings, no markdown, no quotation marks. Suitable for all ages.", asked) if write else ""
    lines = [re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", line.replace("**", "").strip()).strip('"“” ') for line in text.splitlines()]
    lines = [line[:220] for line in lines if line and not line.endswith(":")]
    if len(lines) < 2:
        lines = _plain_script(who, about)
        lines[2:2] = [f"{c[:1].upper()}{c[1:].rstrip(' .!?')}." for c in changes]
    name = skills.load().get("first_name") or "[your name]"
    return [line.replace("[name]", name).replace("[Name]", name) for line in lines[:8]]


def _panel(job: dict) -> dict:
    return {"type": "callscript", "who": job["who"], "lines": job["lines"],
            "number": messaging.number_of(job["who"]) or ""}


def _show(job: dict, lead: str) -> dict:
    job.update(need="ready", at=time.time())
    saved = messaging.number_of(job["who"])
    tail = "Say start the call when you're ready." if saved else "Say the phone number when you're ready."
    return {"reply": f"{lead} {tail}", "panel": _panel(job), "effect": "ask"}


def _next(job: dict) -> dict:
    global _job
    job["at"] = time.time()
    _job = job
    if not job["who"]:
        job["need"] = "who"
        return {"reply": "Who are you calling, {you}?", "effect": "ask"}
    if EMERGENCY.search(job["who"]):
        _job = None
        return {"reply": "If this is an emergency, call 911 yourself on a phone right now, {you}, or shout for an adult. "
                         "Don't wait for me."}
    if not job["about"]:
        job["need"] = "about"
        return {"reply": f"What do you need to say or ask when you call {job['who']}?", "effect": "ask"}
    job["lines"] = _script(job["who"], job["about"], job["changes"])
    return _show(job, "Here's what to say, {you}. It's on your screen.")


def _dial(job: dict) -> dict:
    job["at"] = time.time()
    done = messaging.call(messaging._name(job["who"]))
    return {**done, "panel": _panel(job)}  # the words stay up while you talk


def _close(words: str) -> dict:
    global _job
    _job = None
    return {"reply": words, "panel": {"type": "close", "kind": "callscript"}}


def follow_up(text: str) -> dict | None:
    global _job
    job = _job
    if not job or time.time() - job["at"] > (WAIT if job["need"] == "ready" else ASKING):
        _job = None
        return None
    said = skills.clean(text)
    if re.fullmatch(r"cancel(?: it| that| the call)?|never ?mind|forget it|close (?:the )?call help(?:er)?|"
                    r"(?:stop|close) (?:the )?(?:call )?script|"
                    r"(?:i'?m )?(?:done|finished)(?: with (?:the |my )?call)?", said):
        return _close("Okay, {you}. I've put the call helper away.")
    if job["need"] in ("who", "about"):
        if said == "stop":
            return _close("Okay, {you}. I've put the call helper away.")
        if any(re.fullmatch(pattern, said) for pattern in START):
            return None  # asking again from the top
        if job["need"] == "who":
            who, about = _split(re.sub(r"^(?:i'?m |i am )?(?:calling )?", "", said))
            job.update(who=who, about=job["about"] or about)
        else:
            job["about"] = re.sub(r"^(?:add(?: that)?|also) ", "", said)
        return _next(job)
    found = NUMBER.fullmatch(said)
    if found:
        number = messaging.number_of(found.group("n").strip(" ."))
        if number:
            name = messaging._name(job["who"])
            if re.fullmatch(r"[a-z' ]{2,30}", name):
                messaging._keep("contacts", name, number)
                return _dial(job)
            job["at"] = time.time()
            return {**messaging.call(number), "panel": _panel(job)}
    if re.fullmatch(r"(?:ok(?:ay)? )?(?:start|make|place) (?:the |my )?call|call (?:them|him|her|it)(?: now)?|call now|i'?m ready", said):
        if messaging.number_of(job["who"]):
            return _dial(job)
        job["at"] = time.time()
        return {"reply": f"What's the number for {job['who']}, {{you}}?", "effect": "ask"}
    found = re.fullmatch(r"(?:also )?(?:add (?:that )?|i (?:also )?(?:need|want) to (?:also )?(?=say|ask|tell)|"
                         r"change (?:the script|what i say) (?:to|so) )(?P<more>.+)", said)
    if found and not re.search(r"\b(?:list|calendar|contact|number|reminder|timer|alarm)\b", said):
        job["changes"].append(found.group("more"))
        job["lines"] = _script(job["who"], job["about"], job["changes"])
        return _show(job, "I've changed it, {you}.")
    if re.fullmatch(r"(?:read|say) (?:me )?(?:the script|what (?:do |should )?i say|it)(?: (?:again|to me|back))*", said):
        job["at"] = time.time()
        return {"reply": " ".join(job["lines"]), "panel": _panel(job)}
    return None  # something else: do that, and leave the script where it is


def handle(text: str) -> dict | None:
    said = skills.clean(text)
    for pattern in START:
        found = re.fullmatch(pattern, said)
        if not found:
            continue
        parts = found.groupdict()
        rest = parts.get("rest") or parts.get("late") or ""
        if re.fullmatch(r"(?:someone|somebody|a ?number|them|him|her)", rest):
            rest = ""
        who, about = _split(rest) if rest else ("", "")
        return _next({"who": who, "about": about, "changes": [], "lines": []})
    return None
