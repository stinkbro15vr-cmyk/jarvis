"""When something is asked in a way the built-in commands don't recognise ("shoot dad a message that I'm late"),
a quick brain rewrites it as a command JARVIS knows.

Only the user's own words are ever rewritten, only into the harmless commands listed here, and a rewrite that
brings in a name or number the user didn't say is thrown away. Texts and emails are still read back first.
"""
from __future__ import annotations

import re

import messaging

# worth a second look: it sounds like a request for something to be done
SOUNDS_LIKE_A_JOB = re.compile(
    r"(?i)^(?:(?:hey |ok |okay )?(?:jarvis[ ,]+)?)?(?:please )?(?:text|message|msg|send|shoot|drop|ping|tell|let|call|ring|phone|"
    r"buzz|remind|remember|wake me|set|put|throw|pull|bring|open|launch|play|show|find|search|look|add|schedule|turn|crank|"
    r"make|quiz|test me|study|convert|email|e-mail|mail|hit|give|gimme|start|get|watch|translate|use|click|go)\b|"
    r"\b(?:can you|could you|would you|will you|i need(?: you)? to|i want(?: you)? to|i wanna|i gotta|make sure|"
    r"don'?t let me forget|do me a favou?r)\b")

COMMANDS = """text <name> saying <message>
call <name>
facetime <name>
send an email to <name> saying <message>
remind me <when> to <task>
set a timer for <number> minutes
set an alarm for <time>
add <thing> to my list
add <event> to my calendar <day and time>
open <app or website>
play <song or artist>
search for <words>
what's the weather
will it rain tomorrow
volume up
volume down
mute
pause
open my <name> essay (or file, document, presentation, pdf, photo)
make flashcards about <topic>
quiz me on <topic>
directions to <place>
<name>'s number is <digits>
use my screen to <task to do on the screen>
click the <thing on screen>
what's the score of the <team> game
translate <words> to <language>
news about <topic>
recipe for <dish>
search the web for <question>
what am i holding
rate my outfit
play <rain, ocean, fire, wind or storm> sounds
start a <number> minute workout
combat mode
change your color to <color>
what planes are above me
how many people are in space
change my wallpaper
lock in for <number> minutes
guard mode
are we dialed
<place> near me
bitcoin price
hologram of <thing>
everything about <topic>
security check
save my layout
restore my layout
sass mode"""

ALLOWED = [re.compile(p) for p in (
    r"(?:text) (?P<who>[a-z' ]{2,40}?) saying .{1,300}", r"(?:call|facetime) (?P<who>[a-z' ]{2,30})",
    r"send an email to (?P<who>[\w .'@-]{2,60}?) saying .{1,300}", r"remind me .{3,200}", r"set a timer for .{3,60}",
    r"set an alarm for .{3,40}", r"add .{2,120} to my list", r"add .{2,120} to my calendar .{2,60}",
    r"open [\w .'&-]{2,60}", r"play .{2,100}", r"search for .{2,120}", r"what's the weather(?: .{0,60})?",
    r"will it rain tomorrow", r"volume (?:up|down)|mute|pause",
    r"open my .{2,60} (?:file|essay|document|presentation|pdf|photo)", r"make flashcards about .{2,80}",
    r"quiz me on .{2,60}", r"directions to .{2,80}", r"(?P<who>[a-z' ]{2,30}?)'s number is [\d ()+.-]{7,25}",
    r"use my screen to .{4,200}", r"click the .{2,60}", r"what's the score of the [a-z0-9 .'&-]{2,40} game",
    r"translate .{1,200} to [a-z]{3,20}", r"news about .{2,80}", r"recipe for .{2,60}", r"search the web for .{3,200}",
    r"what am i holding", r"rate my outfit", r"play (?:rain|ocean|fire|wind|storm|space) sounds|play (?:white|brown|pink) noise",
    r"start a (?:\d{1,2} minute )?workout", r"combat mode", r"change your color to [a-z]{3,10}", r"what planes are above me",
    r"how many people are in space", r"change my wallpaper",
    r"lock in(?: for \d{1,3} minutes)?", r"guard mode", r"are we dialed", r"[a-z' -]{3,30} near me", r"(?:bitcoin|ethereum|dogecoin) price",
    r"security check", r"hologram of [a-z0-9' -]{3,40}", r"everything about [a-z0-9' -]{3,40}", r"save my layout", r"restore my layout", r"sass mode")]


def worth_asking(text: str) -> bool:
    return len(text.split()) <= 40 and bool(SOUNDS_LIKE_A_JOB.search(text.strip()))


def check(answer: str, said: str) -> str | None:
    """The rewritten command, only if it is one of ours and made from what was really said."""
    line = (answer or "").strip().strip("\"'`").split("\n")[0].strip().rstrip(".!").lower().replace("’", "'")
    found = next((m for m in (p.fullmatch(line) for p in ALLOWED) if m), None)
    if not found:
        return None
    heard = said.lower().replace("’", "'")
    people = {messaging._name(w) for w in re.findall(r"[a-z']+", heard)} | set(re.findall(r"[a-z']+", heard))
    who = found.groupdict().get("who")
    if who and not all(w in ("and", "my") or w in people or messaging._name(w) in people for w in who.split()):
        return None
    digits = re.sub(r"\D", "", heard)
    if "number is" in line and re.sub(r"\D", "", line) not in digits:
        return None
    return line


def rewrite(said: str, ask) -> list[str]:
    """One to three commands for what they said, or none. ask(messages) sends them to a quick brain."""
    prompt = ("You turn what a person said to their voice assistant into commands it understands. Reply with only the "
              "commands, one to three of them, one per line, each in exactly one of these forms:\n" + COMMANDS + "\n\n"
              "Rules: use more than one line only when they asked for more than one thing. Keep their own words for "
              "messages, tasks and titles (write messages from their point of view). Never invent a name, number or time "
              "they did not say. If they are asking a question, chatting, asking for advice, or none of the forms fits, "
              "reply with exactly NONE.")
    answer = ask([{"role": "system", "content": prompt}, {"role": "user", "content": said}]) or ""
    lines = [line for line in answer.strip().splitlines() if line.strip()][:3]
    return [found for found in (check(line, said) for line in lines) if found]
