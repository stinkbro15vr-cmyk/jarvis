"""Emails, texts, WhatsApp, calls and calendar events.

Nothing is ever sent unless you hear it read back and say "send it". The AI has no way to reach
this: only your own words do.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import smtplib
import ssl
import subprocess
import time
import urllib.parse
import webbrowser
from email.message import EmailMessage

import abilities
import browsing
import mac
import pc_control
import reminders
import skills

env = dict  # jarvis.py supplies the .env reader
compose = None  # jarvis.py supplies the AI writer: (to, what to say) -> (subject, body)
rewrite = None  # and the AI editor for texts: (message, how to change it) -> message
FAMILY = ("mom", "mum", "mommy", "dad", "daddy", "grandma", "grandpa", "nana", "papa")
DIGITS = dict(zip("zero one two three four five six seven eight nine".split(), "0123456789"), oh="0", o="0")
SMTP = {"gmail.com": "smtp.gmail.com", "googlemail.com": "smtp.gmail.com", "icloud.com": "smtp.mail.me.com",
        "me.com": "smtp.mail.me.com", "yahoo.com": "smtp.mail.yahoo.com", "aol.com": "smtp.aol.com"}
WAIT = 120  # how long he waits for "send it"
_pending: dict | None = None


# ---------------------------------------------------------------- who

def spoken_address(words: str) -> str | None:
    """'sam dot smith at gmail dot com' as sam.smith@gmail.com"""
    text = words.lower().strip(" .!?")
    for said, mark in ((" at sign ", "@"), (" at ", "@"), (" dot ", "."), (" underscore ", "_"), (" dash ", "-"), (" hyphen ", "-")):
        text = text.replace(said, mark)
    text = text.replace(" ", "")
    return text if re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", text) else None


# the different words people use for the same person
SAME = {"daddy": "dad", "dada": "dad", "father": "dad", "mommy": "mom", "mummy": "mom", "mum": "mom", "momma": "mom",
        "mother": "mom", "grandmother": "grandma", "grandfather": "grandpa"}


def _name(words: str) -> str:
    name = re.sub(r"^(?:my|the) ", "", words.strip().lower())
    name = re.sub(r"(?:'s)? (?:cell ?phone|cell|mobile|phone|number)$", "", name).removesuffix("'s")
    return SAME.get(name, name)


def _look_up(book: str, name: str) -> str | None:
    saved = skills.load().get(book, {})
    wanted = _name(name)
    return saved.get(wanted) or next((value for key, value in saved.items() if _name(key) == wanted), None)


def number_of(name: str) -> str | None:
    words = name.split()
    if len(words) >= 7 and all(w in DIGITS or w.isdigit() for w in words):  # "four oh seven ..."
        name = "".join(DIGITS.get(w, w) for w in words)
    spoken = re.sub(r"[^\d+]", "", name)
    if len(spoken.lstrip("+")) >= 7 and re.fullmatch(r"[\d ()+.-]+", name):
        return spoken
    return _look_up("contacts", name)


def address_of(name: str) -> str | None:
    return spoken_address(name) or _look_up("emails", name)


def _keep(book: str, name: str, value: str) -> None:
    data = skills.load()
    data[book] = {**data.get(book, {}), name: value}
    skills.save(data)


def _open(url: str, what: str) -> None:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would open {what}) {url[:200]}")
    elif url.startswith("https://"):
        browsing.launch(skills.load().get("browser"), url)
    elif os.name == "nt":
        os.startfile(url)  # noqa: S606 - sms:, tel: and mailto: only open the app, filled in
    elif pc_control.MAC:
        subprocess.Popen(["open", url])
    else:
        webbrowser.open(url)


def call(name: str, video: bool = False) -> dict:
    """Open the calling app on that number. The computer asks you to press Call, so nothing rings by surprise."""
    number = number_of(name)
    spelled = all(w in DIGITS or w.isdigit() for w in name.split())
    shown = number if spelled or not re.search(r"[a-z]", name) else name.title()
    url = f"{'facetime' if video else 'facetime-audio'}://{number}" if pc_control.MAC else f"tel:{number}"
    try:
        _open(url, "a call")
    except OSError:
        return {"reply": f"This computer has no calling app, {{you}}. {shown}'s number is {number}."}
    data = skills.load()
    data["last_call"] = name
    skills.save(data)
    return {"reply": f"{'Video calling' if video else 'Calling'} {shown}, {{you}}. Press Call on the screen to start it."}


# ---------------------------------------------------------------- sending

def smtp_settings() -> tuple[str, str, str] | None:
    values = env()
    address, password = values.get("EMAIL_ADDRESS", ""), values.get("EMAIL_APP_PASSWORD", "")
    host = values.get("EMAIL_SMTP") or SMTP.get(address.rpartition("@")[2].lower(), "")
    return (address, password.replace(" ", ""), host) if address and password and host else None


def deliver_email(to: str, subject: str, body: str) -> str:
    settings = smtp_settings()
    if settings and to:
        sender, password, host = settings
        letter = EmailMessage()
        letter["From"], letter["To"], letter["Subject"] = sender, to, subject
        letter.set_content(body)
        if pc_control.DRY_RUN:
            pc_control._log(f"(would send email) to {to}: {subject}")
            return f"Sent, {{you}}. Your email to {to} is on its way."
        try:
            with smtplib.SMTP_SSL(host, 465, timeout=20, context=ssl.create_default_context()) as server:
                server.login(sender, password)
                server.send_message(letter)
            return f"Sent, {{you}}. Your email to {to} is on its way."
        except (OSError, smtplib.SMTPException) as err:
            pc_control._log(f"Email couldn't be sent: {type(err).__name__}")
    query = urllib.parse.urlencode({"view": "cm", "fs": 1, "to": to, "su": subject, "body": body}, quote_via=urllib.parse.quote)
    _open(f"https://mail.google.com/mail/?{query}", "an email")
    return "I've opened it in Gmail, filled in. Check it and press send, {you}."


def deliver_text(number: str, body: str, app: str) -> str:
    if app == "whatsapp":
        digits = re.sub(r"\D", "", number)
        digits = f"1{digits}" if len(digits) == 10 else digits
        _open(f"https://wa.me/{digits}?{urllib.parse.urlencode({'text': body}, quote_via=urllib.parse.quote)}", "WhatsApp")
        return "WhatsApp is open with your message. Press send, {you}."
    if pc_control.MAC and not pc_control.DRY_RUN:
        # a real text first (it reaches any phone, once the iPhone forwards texts to this Mac), then iMessage
        for service in ("SMS", "iMessage"):
            sent = mac._script(["on run argv", 'tell application "Messages"', "try",
                                f"set theService to 1st account whose service type = {service}",
                                "send (item 2 of argv) to participant (item 1 of argv) of theService", 'return "yes"',
                                "on error", 'return "no"', "end try", "end tell", "end run"], number, body)
            if sent == "yes":
                return "Message sent, {you}."
    if not pc_control.MAC and not texting_app():
        # opening an sms: link here only brings up the Microsoft Store, so go through Phone Link instead
        copied = abilities.copy(body)
        try:
            _open("ms-phone:", "Phone Link")
        except OSError:
            return 'This computer has no texting app, {you}. Say "WhatsApp", then the name and your message.'
        how = "paste with Control V" if copied else "type it in"
        return f"Your message is ready. In Phone Link, open their chat, {how}, and press send, {{you}}."
    _open(f"sms:{number}{'&' if pc_control.MAC else '?'}body={urllib.parse.quote(body)}", "a text")
    return "Your message is ready in the texting app. Press send, {you}."


def texting_app() -> bool:
    """On Windows: is any app set to open text-message links?"""
    if os.name != "nt":
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\sms\UserChoice"):
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- the conversation

def _next(job: dict) -> dict:
    """Ask for whatever is still missing, then read it back."""
    global _pending
    job["at"] = time.time()
    _pending = job
    who = job["who"]
    if job["kind"] == "email" and not job.get("to"):
        job["need"] = "to"
        return {"reply": f"What's {who}'s email address, {{you}}? Say it like: name at gmail dot com.", "effect": "ask"}
    if job["kind"] == "text" and not job.get("to"):
        job["need"] = "to"
        return {"reply": f"What's {who}'s phone number, {{you}}?", "effect": "ask"}
    if not job.get("body"):
        if not job.get("about"):
            job["need"] = "about"
            return {"reply": f"What should it say to {who}?", "effect": "ask"}
        if job["kind"] == "email":
            job["subject"], job["body"] = compose(who, job["about"]) if compose else (job["about"][:60], job["about"])
        else:
            job["body"] = job["about"][:1].upper() + job["about"][1:]
    job["need"] = "ok"
    who = job["who"]
    lead = f"Email to {who}. Subject: {job['subject']}. " if job["kind"] == "email" else f"{'WhatsApp' if job['app'] == 'whatsapp' else 'Text'} to {who}: "
    stop = "" if job["body"].endswith((".", "!", "?")) else "."
    return {"reply": f"{lead}{job['body']}{stop} Say send it, change it, or cancel.", "effect": "ask",
            "panel": {"type": "message", "title": lead.strip(" :."), "body": job["body"],
                      "to": ", ".join(job["to"]) if isinstance(job["to"], list) else job["to"]}}


def _send(job: dict) -> str:
    if job["kind"] == "email":
        reply = deliver_email(job["to"], job["subject"], job["body"])
    else:
        numbers = job["to"] if isinstance(job["to"], list) else [job["to"]]
        if job["app"] != "whatsapp" and not pc_control.MAC and not texting_app():
            numbers = numbers[:1]  # Phone Link only needs opening once
        replies = [deliver_text(number, job["body"], job["app"]) for number in numbers]
        reply = (f"Sent to {job['who']}, {{you}}." if len(replies) > 1 and all(r.startswith("Message sent") for r in replies)
                 else replies[-1])
    data = skills.load()
    done = {"at": int(time.time()), "kind": job["kind"], "app": job.get("app", ""), "who": job["who"], "body": job["body"],
            "subject": job.get("subject", ""), "sent": reply.startswith(("Sent", "Message sent"))}
    data["outbox"] = [*data.get("outbox", []), done][-30:]
    skills.save(data)
    return reply


def _text(who: str, about: str, app: str = "text", body: str = "") -> dict:
    """Start a message to one person or several ("mom and dad")."""
    people = [_name(p) for p in re.split(r",? and |, ", who) if p.strip()]
    if len(people) > 1:
        missing = [p for p in people if not number_of(p)]
        if missing:
            return {"reply": f"I don't have a number for {' or '.join(missing)}, {{you}}. Say: {missing[0]}'s number is, then the number."}
        return _next({"kind": "text", "app": app, "who": " and ".join(people), "to": [number_of(p) for p in people],
                      "about": about, "body": body})
    who = _name(who)
    return _next({"kind": "text", "app": app, "who": who, "to": number_of(who), "about": about, "body": body})


SAYING_NUMBER = re.compile(r"^(?:it'?s |(?:(?:his|her|their|the|(?:my )?[a-z]+'?s) )?(?:(?:phone|cell|mobile) )?number is )")


def follow_up(text: str) -> dict | None:
    global _pending
    job = _pending
    if not job or time.time() - job["at"] > WAIT:
        _pending = None
        return None
    said = skills.clean(text)
    if re.fullmatch(r"cancel(?: it| that| the (?:email|text|message))?|never ?mind|don'?t(?: send(?: it| that)?)?|no(?: thanks)?|stop|forget it|delete it", said):
        _pending = None
        return {"reply": "Cancelled. Nothing was sent, {you}.", "panel": {"type": "close", "kind": "message"}}
    need = job.get("need")
    if need == "call":
        number = number_of(SAYING_NUMBER.sub("", said))
        if not number:
            if not re.search(r"\d", said) and len(said.split()) > 1:
                _pending = None
                return None
            return _again(job, "I didn't catch a phone number. Say the digits, or say cancel.")
        _pending = None
        _keep("contacts", job["who"], number)
        return call(job["who"], job["video"])
    if need == "to":
        value = address_of(said) if job["kind"] == "email" else number_of(SAYING_NUMBER.sub("", said))
        if not value:
            attempt = re.search(r"@| at | dot " if job["kind"] == "email" else r"\d", f" {said} ")
            if not attempt and len(said.split()) > 1:  # they've moved on to something else: nothing is sent
                _pending = None
                return None
            return _again(job, "I didn't catch a proper address. Say it again, or say cancel." if job["kind"] == "email"
                          else "I didn't catch a phone number. Say the digits, or say cancel.")
        job["to"] = value
        name = _name(job["who"])
        if re.fullmatch(r"[a-z' ]{2,30}", name):
            _keep("emails" if job["kind"] == "email" else "contacts", name, value)
        return _next(job)
    if need == "about":
        job["about"] = said
        return _next(job)
    if re.fullmatch(r"(?:yes[ ,]*)?(?:send(?: it| that| the (?:email|text|message))?|do it|go ahead|confirm|looks good|perfect)(?: now)?|yes|yep|yeah", said):
        _pending = None
        return {"reply": _send(job), "panel": {"type": "close", "kind": "message"}}
    if re.fullmatch(r"(?:read|say) (?:it|that)(?: back)?(?: again)?(?: to me)?|read it(?: back)?", said):
        return _next(job)
    found = re.fullmatch(r"(?:also )?add (?:that |on )?(.+)", said)
    if found and not re.search(r"\b(?:list|calendar|contact|number|reminder)\b", said):
        more = found.group(1)
        job["body"] = f"{job['body'].rstrip(' .!?')}. {more[:1].upper()}{more[1:]}"
        return _next(job)
    found = re.fullmatch(r"(?:change (?:it|the message) to|make it say|say|instead say|no say) (.+)", said)
    if found:
        job.update(about=found.group(1), body="")
        return _next(job)
    found = re.fullmatch(r"(?:change it|make it (?:more |a (?:bit|little) )?(.+))", said)
    if found:
        if not found.group(1):
            job.update(about="", body="")
        elif job["kind"] == "text":  # edit the message itself, never tack the instruction onto it
            better = rewrite(job["body"], said.removeprefix("make it ")) if rewrite else ""
            if not better:
                return {"reply": "I couldn't reword it just now. Say send it, say the new words, or cancel.", "effect": "ask"}
            job["body"] = better
        else:
            job.update(about=f"{job['about']} (write it {found.group(1)})", body="")
        return _next(job)
    _pending = None  # they've moved on: nothing is sent
    return None


def _again(job: dict, words: str) -> dict:
    job["tries"] = job.get("tries", 0) + 1
    job["at"] = time.time()
    if job["tries"] > 2:
        globals()["_pending"] = None
        return {"reply": "Let's leave that one, {you}. Nothing was sent."}
    return {"reply": words, "effect": "ask"}


# ---------------------------------------------------------------- spoken commands

SAYS = r"(?: (?:saying|that says|to say|and say|and tell (?:them|him|her)|telling (?:them|him|her)(?: that)?|that|about|asking(?: if)?)| ?:)"
WHO = r"(?P<who>[a-z0-9@._' -]+?)"


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    if match(r"(?:please )?(?:call|ring|dial) (?:911|9 1 1|nine one one|999|112|the police|an ambulance|the fire (?:department|brigade)|emergency(?: services)?)"):
        return ("If this is an emergency, call 911 yourself on a phone right now, {you}, or shout for an adult. "
                "I can't place that call for you.")

    found = match(r"(?:save|add|remember|set) (.+?)(?:'s|s)? e ?mail(?: address)? (?:is|as|to) (.+)") or match(r"(.+?)'s e ?mail(?: address)? is (.+)")
    if found:
        address = spoken_address(found.group(2))
        if not address:
            return "That doesn't sound like an email address, {you}. Say it like: sam at gmail dot com."
        _keep("emails", _name(found.group(1)), address)
        return f"Saved {_name(found.group(1))}'s email, {{you}}."
    found = match(r"what(?:'s| is) (.+?)(?:'s) (e ?mail(?: address)?|(?:phone )?number)")
    if found:
        mail = "mail" in found.group(2)
        value = (address_of if mail else number_of)(_name(found.group(1)))
        return f"{_name(found.group(1)).title()}'s {'email' if mail else 'number'} is {value}, {{you}}." if value else None
    if match(r"(?:show|list|read|who(?:'s| is)(?: in)?)(?: me)?(?: my)? contacts|my contacts"):
        data = skills.load()
        names = sorted(set(data.get("contacts", {})) | set(data.get("emails", {})))
        return f"Your contacts: {', '.join(names)}." if names else "No contacts yet, {you}. Say: Mom's number is, then the number."

    if match(r"redial|call (?:them|him|her) (?:back|again)|call (?:back|again)|call (?:the )?last (?:person|number)(?: again)?"):
        last = skills.load().get("last_call")
        return call(last) if last and number_of(last) else "I haven't called anyone yet, {you}."
    found = (match(r"(?P<how>facetime audio|facetime|video call|call|ring|phone|dial) (?:up )?(?:my )?(?P<who>[a-z' ]{2,30}|[\d ()+.-]{7,25}|(?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine) ?){7,15})(?: (?:now|on (?:the )?phone))?")
             or match(r"(?P<how>give) (?:my )?(?P<who>[a-z' ]{2,30}?) a (?:call|ring)"))
    if found:
        who, video = found.group("who").strip(), found.group("how") in ("facetime", "video call")
        if not re.search(r"\d", who) and not all(word in DIGITS for word in who.split()):
            who = _name(who)  # "my father" is dad
        first = who.split()[0]
        if first not in ("me", "myself", "my", "phone", "cell", "it", "that", "this", "the", "a", "an", "of", "off", "back"):
            if number_of(who):
                return call(who, video)
            if len(who.split()) == 1 or who in FAMILY:
                global _pending
                _pending = {"kind": "call", "need": "call", "who": who, "video": video, "at": time.time()}
                return {"reply": f"What's {who}'s number, {{you}}? I'll save it and call.", "effect": "ask"}

    # "remember that my dad's number is ...", "save 555 ... as dad"
    found = (match(r"(?:(?:remember|save|add|note|store|keep)(?: that| this)?(?: down)? )?(?:(?:a )?contact )?(?:my |the )?"
                   r"(?P<who>[a-z][a-z' ]{1,30}?)(?:'s)? (?:(?:phone|cell|mobile)(?: ?phone)? )?number (?:is|as|to) (?P<number>.{7,70})")
             or match(r"(?:save|add|remember|store) (?P<number>[\d ()+.-]{7,25}) (?:as|for) (?:my )?(?P<who>[a-z][a-z' ]{1,30}?)(?:'s (?:phone )?number)?"))
    if found:
        who = _name(found.group("who"))
        if who not in ("my", "your", "his", "her", "their", "this", "that", "what", "phone", "cell", "mobile", "home", "phone number"):
            number = number_of(found.group("number").removesuffix(" now"))
            if not number:
                return f"That doesn't sound like a phone number, {{you}}. Say: {who}'s number is, then every digit."
            _keep("contacts", who, number)
            return f"Saved, {{you}}. I'll remember {who}'s number, so just say text {who} or call {who}."

    found = match(r"(?:delete|remove|forget) (?:my )?([a-z' ]{2,30}?)(?:'s)? (?:contact|phone number|number|e ?mail(?: address)?)")
    if found:
        name, data = _name(found.group(1)), skills.load()
        gone = [book for book in ("contacts", "emails") if data.get(book, {}).pop(name, None)]
        skills.save(data)
        return f"I've removed {name}, {{you}}." if gone else f"I don't have {name} saved, {{you}}."

    outbox = skills.load().get("outbox", [])
    if match(r"what (?:did i|have i) (?:send|sent|text|texted|email|emailed)(?: today| lately| recently)?|"
             r"(?:show|read)(?: me)?(?: my)? (?:sent )?(?:messages|texts)(?: i sent)?|what was (?:my |the )?last (?:message|text|email)(?: i sent)?"):
        if not outbox:
            return "You haven't sent anything through me yet, {you}."
        return " ".join(f"{'Sent' if m['sent'] else 'Opened'} to {m['who']}: {m['body'].rstrip(' .!?')}." for m in outbox[-3:])
    found = match(r"(?:send|text) (?:that|the same(?: thing| message| text)?|it)(?: again)?(?: to (?:my )?(.{2,40}?))?(?: again)?")
    if found and outbox:
        last = outbox[-1]
        who = found.group(1) or last["who"]
        if last["kind"] == "email":
            return _next({"kind": "email", "who": _name(who), "to": address_of(_name(who)), "about": last["body"],
                          "subject": last["subject"], "body": last["body"]})
        return _text(who, last["body"], last["app"] or "text", last["body"])
    found = match(r"(?:reply|text back|message back)(?: to (?:my )?(?P<who>[a-z' ]{2,30}?))? (?:saying|with|that|to say) (?P<about>.+)")
    if found:
        who = found.group("who") or (outbox[-1]["who"] if outbox else "")
        if not who:
            return "Reply to who, {you}? Say: reply to Mom saying, then your message."
        return _text(who, found.group("about"))

    # emails
    found = (match(rf"(?:send|shoot|write and send)(?: out)? (?:a |an )?(?:quick )?e ?mail to {WHO}(?:{SAYS} (?P<about>.+))?")
             or match(rf"send {WHO} (?:a |an )(?:quick )?e ?mail(?:{SAYS} (?P<about>.+))?")
             or match(rf"e ?mail {WHO}{SAYS} (?P<about>.+)") or match(rf"send (?:a |an )?e ?mail(?P<who>)(?P<about>)")
             or match(r"e ?mail (?P<who>[a-z']{2,20})(?P<about>)"))
    if found:
        who = _name(found.group("who") or "")
        if not who:
            return {"reply": "Who should I email, {you}? Say: send an email to Sam saying, then your message."}
        if who in ("me", "myself"):
            who, mine = "you", env().get("EMAIL_ADDRESS", "")
            return _next({"kind": "email", "who": who, "to": mine, "about": found.group("about") or ""})
        return _next({"kind": "email", "who": who, "to": address_of(who), "about": found.group("about") or ""})

    # texts and WhatsApp
    found = (match(rf"(?:send|shoot) (?:a )?(?P<app>text(?: message)?|message|whats ?app(?: message)?|sms) to {WHO}(?:{SAYS} (?P<about>.+))?")
             or match(rf"send {WHO} a (?P<app>text(?: message)?|message|whats ?app(?: message)?)(?:{SAYS} (?P<about>.+))?")
             or match(rf"(?P<app>text|message|whats ?app) {WHO}{SAYS} (?P<about>.+)"))
    app = who = about = None
    if found:
        app, who, about = found.group("app"), found.group("who"), found.group("about")
    else:
        found = match(r"(?P<app>text|message|whats ?app) (?P<rest>.+)")
        if found:  # "text mom i'm on my way": the name is whoever we know
            words = found.group("rest").split()
            for size in (3, 2, 1):
                name = " ".join(words[:size])
                if number_of(name) or (size == 1 and name in ("mom", "dad", "grandma", "grandpa")):
                    app, who, about = found.group("app"), name, " ".join(words[size:])
                    break
        else:
            person = r"(?P<who>[a-z']+(?: and (?:my )?[a-z']+)?)"
            found = (match(rf"tell (?:my )?{person} (?:that )?(?P<about>(?:i(?:'[a-z]+|m)?|we(?:'[a-z]+)?|the|dinner|to) .+)")
                     or match(rf"let (?:my )?{person} know (?:that )?(?P<about>.+)"))
            if found and all(number_of(_name(p)) or _name(p) in FAMILY for p in found.group("who").split(" and ")):
                app, who, about = "text", found.group("who"), found.group("about")
    if who:
        return _text(who, about or "", "whatsapp" if "what" in app else "text")

    # calendar
    found = (match(r"(?:add|put|schedule|create|make)(?: me)?(?: an?)?(?: (?:calendar )?(?:event|appointment))?(?: (?:called|for))? (?P<what>.+?) (?:to|on|in|into) (?:my |the )?(?:google )?calendar(?P<rest>.*)")
             or match(r"(?:add|put|create|make|schedule) (?:a )?(?:calendar )?(?:event|appointment)(?: (?:called|for))? (?P<what>.+)(?P<rest>)")
             or match(r"schedule (?P<what>.+)(?P<rest>)"))
    if found:
        due, _, left = reminders.when(f"{found.group('what')} {found.group('rest')}")
        title = reminders._tidy(left) or "Event"
        if not due:
            return {"reply": f"When is {title}, {{you}}? Say it all together, like: add {title} to my calendar Friday at 3."}
        stamp = "%Y%m%dT%H%M%S"
        query = urllib.parse.urlencode({"action": "TEMPLATE", "text": title[:1].upper() + title[1:],
                                        "dates": f"{due.strftime(stamp)}/{(due + dt.timedelta(hours=1)).strftime(stamp)}"})
        _open(f"https://calendar.google.com/calendar/render?{query}", "the calendar")
        reminders.add(title, due)
        return f"{title[:1].upper()}{title[1:]}, {reminders.spoken(due)}. I've opened it in Google Calendar for you to save, and I'll remind you too."
    return None
