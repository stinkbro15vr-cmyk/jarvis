"""So JARVIS doesn't say the same line every time. Only the wording changes, never the facts."""
from __future__ import annotations

import random
import re

RULES: list[tuple[str, list[str]]] = [
    (r"Opening (.+), \{you\}\.", [
        r"Opening \1, {you}.", r"\1, coming right up.", r"On it. Bringing up \1.", r"\1 it is, {you}.",
        r"Loading \1 now.", r"Say no more. Opening \1.", r"Right away, {you}. \1 is on the way.", r"Pulling up \1 for you."]),
    (r"Closing (.+), \{you\}\.", [
        r"Closing \1, {you}.", r"Shutting \1 down.", r"Goodbye, \1.", r"\1 is closing now.", r"Done with \1. Closing it."]),
    (r"Searching (Google|YouTube) for (.+), \{you\}\.", [
        r"Searching \1 for \2, {you}.", r"Let's see what \1 has on \2.", r"Looking up \2 on \1.", r"On it. \2, on \1."]),
    (r"Timer set for (.+), \{you\}\.", [
        r"Timer set for \1, {you}.", r"\1, starting now.", r"The clock is running. \1.", r"Counting down \1 for you."]),
    (r"Turning it (up|down), \{you\}\.", [r"Turning it \1, {you}.", r"Volume going \1.", r"A little \1. There.", r"\1 we go."]),
    (r"Added to your list, \{you\}: (.+)\.", [
        r"Added to your list, {you}: \1.", r"\1 is on the list.", r"Got it. I've listed \1.", r"Written down: \1."]),
    (r"Done, \{you\}\.", ["Done, {you}.", "All sorted.", "That's done.", "Consider it handled, {you}.", "Finished."]),
    (r"Of course\.", ["Of course.", "Sure.", "Quiet mode, got it.", "As you wish."]),
    (r"Right away, \{you\}\.", ["Right away, {you}.", "On it.", "Consider it done.", "Straight away."]),
    (r"Noted, \{you\}\.", ["Noted, {you}.", "I've written that down.", "Got it.", "Saved to your notes."]),
    (r"I'll remember that, \{you\}\.", [
        "I'll remember that, {you}.", "Locked into memory.", "Got it. I won't forget.", "Filed away, {you}."]),
    (r"Full screen, \{you\}\.", ["Full screen, {you}.", "Going big.", "Filling the screen now.", "All the way up."]),
    (r"Back in a window, \{you\}\.", ["Back in a window, {you}.", "Shrinking down.", "Window mode.", "Making some room."]),
    (r"Closed, \{you\}\.", ["Closed, {you}.", "Gone.", "Put away.", "Cleared it."]),
    (r"All clear, \{you\}\.", ["All clear, {you}.", "Clean slate.", "Everything's put away.", "Cleared the decks, {you}."]),
    (r"Holo desk closed, \{you\}\.", ["Holo desk closed, {you}.", "Back to normal view.", "Hands off. Holo desk is closed."]),
    (r"Desktop, \{you\}\.", ["Desktop, {you}.", "Clearing the view.", "There's your desktop."]),
    (r"Leaving it, \{you\}\.", ["Leaving it, {you}.", "No problem, I'll leave it.", "Cancelled."]),
    (r"Which browser, \{you\}\? (.+)\?", [
        r"Which browser, {you}? \1?", r"Where would you like it? \1?", r"Sure. \1?", r"Pick one for me: \1?"]),
]
_recent: list[str] = []


def pick(choices: list[str]) -> str:
    """One of these that hasn't been used lately."""
    pool = [c for c in choices if c not in _recent] or choices
    choice = random.choice(pool)
    _recent.append(choice)
    del _recent[:-14]
    return choice


def vary(reply: str) -> str:
    for pattern, choices in RULES:
        found = re.fullmatch(pattern, reply, re.S)
        if found:
            worded = found.expand(pick(choices))
            return worded[:1].upper() + worded[1:]
    return reply
