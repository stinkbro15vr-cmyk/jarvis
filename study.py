"""School and everyday helpers: flashcards, spelling, "where did I put it", streaks, a scoreboard and a calm-down breather.

Everything is kept in the same file on this computer as your to-do list.
"""
from __future__ import annotations

import datetime as dt
import difflib
import random
import re
import time

import abilities
import phrasing
import skills

_quiz: dict = {}
PLACES = "in|inside|on|under|underneath|behind|next to|beside|by|at|above|near"
COUNTS = {"a": 1, "an": 1, "another": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}


# ---------------------------------------------------------------- flashcards

def _plain(words: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", words.lower().replace("'", ""))
    return " ".join(str(skills.NUMBERS.get(w, w)) for w in words.split() if w not in ("a", "an", "the"))


def right(said: str, answer: str) -> bool:
    """Close enough: the answer is in what was said, allowing a small slip."""
    mine, wanted = _plain(said), _plain(answer)
    if not mine or not wanted:
        return False
    if re.search(rf"\b{re.escape(wanted)}\b", mine) or set(wanted.split()) <= set(mine.split()):
        return True
    return not wanted.replace(" ", "").isdigit() and difflib.SequenceMatcher(None, mine, wanted).ratio() >= 0.82


def sums(asked: str, count: int = 8) -> list[list[str]]:
    """Questions for the kind of maths asked for: times tables unless something else was said."""
    cards = []
    for n in range(count):
        a, b = random.randint(2, 12), random.randint(2, 12)
        kind = next((k for k in ("addition", "subtraction", "division") if k in asked),
                    random.choice(("addition", "subtraction", "times", "division")) if re.search(r"maths?\b", asked) else "times")
        if kind == "addition":
            a, b = random.randint(10, 99), random.randint(10, 99)
            cards.append([f"What is {a} plus {b}?", str(a + b)])
        elif kind == "subtraction":
            a, b = sorted((random.randint(10, 99), random.randint(10, 99)), reverse=True)
            cards.append([f"What is {a} minus {b}?", str(a - b)])
        elif kind == "division":
            cards.append([f"What is {a * b} divided by {a}?", str(b)])
        else:
            cards.append([f"What is {a} times {b}?", str(a * b)])
    return cards


def add_deck(topic: str, text: str) -> str:
    """Save cards written as 'question | answer' lines."""
    cards = []
    for line in text.splitlines():
        question, _, answer = line.strip(" -*").partition("|")
        question = re.sub(r"^\d+[.)]\s*", "", question).strip()
        if question and answer.strip() and question.lower() != "question":
            cards.append([question[:200], answer.strip(" .|")[:80]])
    if not cards:
        return "I couldn't make those cards just now, {you}. Try again in a moment."
    data = skills.load()
    data["decks"] = {**data.get("decks", {}), topic: cards[:12]}
    skills.save(data)
    return f"I made {len(cards[:12])} flashcards about {topic}, {{you}}. Say: quiz me on {topic}."


def _show(number: int) -> dict:
    _quiz.update(number=number, at=time.time())
    return {"reply": _quiz["cards"][number][0], "effect": "ask"}


def _start(topic: str) -> dict | str | None:
    decks = skills.load().get("decks", {})
    if topic in ("my flashcards", "my cards", "flashcards"):
        topic = next(reversed(decks), "") if decks else ""
        if not topic:
            return "You have no flashcards yet, {you}. Say: make flashcards about planets."
    if topic not in decks:  # "my maths cards" means the maths deck
        topic = re.sub(r"^my | (?:flash ?cards|cards)$", "", topic)
    if topic not in decks:
        return None  # not one of yours: the other quiz, or the AI, can take it
    _quiz.clear()
    _quiz.update(cards=decks[topic], score=0)
    first = _show(0)
    return {**first, "reply": f"{topic.capitalize()}, {len(decks[topic])} {'card' if len(decks[topic]) == 1 else 'cards'}. Say stop to quit. {first['reply']}"}


def follow_up(text: str) -> dict | None:
    """An answer to the flashcard being asked."""
    if not _quiz:
        return None
    if time.time() - _quiz["at"] > 180:
        _quiz.clear()
        return None
    said = skills.clean(text)
    number, total = _quiz["number"], len(_quiz["cards"])
    if re.fullmatch(r"(?:stop|quit|end|exit|cancel)(?: the)?(?: quiz| flash ?cards| cards)?|i'?m done|no more", said):
        score = _quiz["score"]
        _quiz.clear()
        return {"reply": f"Stopping there. You got {score} out of {number}, {{you}}."}
    if re.match(abilities.MOVED_ON, said) or len(said.split()) > 14:
        _quiz.clear()  # you've moved on
        return None
    answer = _quiz["cards"][number][1]
    if re.fullmatch(r"skip|pass|show (?:me )?(?:the )?answer|i (?:don'?t|do not) know|no idea|give up|i give up", said):
        verdict = f"The answer was {answer}."
    elif right(said, answer):
        _quiz["score"] += 1
        verdict = phrasing.pick(["Correct!", "Yes, spot on.", "That's right.", "Nailed it."])
    else:
        verdict = f"Not quite. It's {answer}."
    if number + 1 >= total:
        score = _quiz["score"]
        _quiz.clear()
        return {"reply": f"{verdict} All done: {score} out of {total}, {{you}}."}
    following = _show(number + 1)
    return {**following, "reply": f"{verdict} Next. {following['reply']}"}


# ---------------------------------------------------------------- spoken commands

def _are(thing: str) -> str:
    return "are" if thing.endswith("s") and not thing.endswith(("ss", "us")) else "is"


def _yours(place: str) -> str:
    return re.sub(r"\bmy\b", "your", place)


def handle(text: str, today: dt.date | None = None) -> dict | str | None:
    said = skills.clean(text)
    today = today or dt.date.today()

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    # maths practice: fresh questions every time
    found = match(r"(?:(?:start|give me|do|let's do|lets do) )?(?:some )?(?:(?:maths?|times ?tables?|multiplication|addition|subtraction|division) "
                  r"(?:practi[cs]e|quiz|game|questions)|(?:practi[cs]e|quiz me on|test me on) (?:my )?(?:maths?|times ?tables?|multiplication|addition|"
                  r"subtraction|division))")
    if found and re.sub(r"^.* on (?:my )?", "", said) not in skills.load().get("decks", {}):  # your own cards come first
        _quiz.clear()
        _quiz.update(cards=sums(said), score=0)
        first = _show(0)
        return {**first, "reply": f"{len(_quiz['cards'])} questions. Say stop to quit. {first['reply']}"}

    # flashcards
    found = match(r"(?:make|create|write|give)(?: me)?(?: some| a set of)? (?:flash ?cards|study cards) (?:about|on|for) (.{2,80})")
    if found:
        return {"cards": found.group(1), "reply": ""}
    found = match(r"add (?:a )?flash ?card(?: to (.+?))? (?:question )?(.{3,150}?) (?:the )?answer(?: is)? (.{1,60})")
    if found:
        topic, question, answer = found.group(1) or "my own", found.group(2), found.group(3)
        data = skills.load()
        deck = data.get("decks", {}).get(topic, [])
        data["decks"] = {**data.get("decks", {}), topic: [*deck, [question.rstrip(" ?:") + "?", answer]][-30:]}
        skills.save(data)
        return f"Card added to {topic}, {{you}}."
    found = match(r"(?:quiz|test) me on (.+)|(?:study|practi[cs]e) (my (?:flash ?cards|cards)|.+ (?:flash ?cards|cards))")
    if found:
        return _start(found.group(1) or found.group(2))
    if match(r"(?:what|list|show)(?: me)?(?: are)?(?: my)? (?:flash ?cards|decks)(?: do i have)?"):
        decks = skills.load().get("decks", {})
        return (f"You have cards for {', '.join(decks)}, {{you}}." if decks
                else "No flashcards yet, {you}. Say: make flashcards about planets.")
    found = match(r"(?:delete|forget|remove) (?:my |the )?(.+?) (?:flash ?cards|cards|deck)")
    if found:
        data = skills.load()
        if data.get("decks", {}).pop(found.group(1), None) is None:
            return None
        skills.save(data)
        return f"Those cards are gone, {{you}}."

    # spelling
    found = match(r"(?:how (?:do|would) (?:you|i) spell|spell(?: out)?) (?:the word )?(?!it$|that$|this$)([a-z][a-z'-]{1,30})")
    if found:
        word = found.group(1)
        return f"{word.capitalize()}: {', '.join(c.upper() for c in word if c.isalpha())}."

    # where things are
    found = match(rf"i (?:just )?(?:put|left|hid|stored|kept) (?:my|the) (.{{2,40}}?) ((?:{PLACES}) .{{2,60}})")
    if found:
        thing, place = found.groups()
        data = skills.load()
        data["stuff"] = {**data.get("stuff", {}), thing: place}
        skills.save(data)
        return f"Noted, {{you}}. Your {thing} {_are(thing)} {_yours(place)}."
    found = match(r"(?:where(?:'s| is| are|s)|where did i (?:put|leave)) (?:my|the) (.{2,40})")
    if found:
        thing = found.group(1)
        place = skills.load().get("stuff", {}).get(thing)
        if place:
            return f"You told me your {thing} {_are(thing)} {_yours(place)}, {{you}}."
        if said.startswith("where did i"):
            return f"You haven't told me where your {thing} went, {{you}}."
        return None

    # streaks
    streaks = skills.load().get("streaks", {})
    found = match(r"(?:start|make|create|track) (?:a |my )?(?:streak|habit) (?:for |called |of )?(.{2,40})")
    if found:
        data = skills.load()
        data["streaks"] = {**streaks, found.group(1): streaks.get(found.group(1), {"count": 0, "last": ""})}
        skills.save(data)
        return f"Streak started for {found.group(1)}, {{you}}. Tell me: check off {found.group(1)}."
    found = match(r"(?:check off|i (?:did|finished|completed|practi[cs]ed|done)) (?:my |the )?(.{2,40}?)(?: today| for today)?")
    if found and found.group(1) in streaks:
        name = found.group(1)
        streak = streaks[name]
        if streak["last"] == today.isoformat():
            return f"Already counted today, {{you}}. {name.capitalize()} is at {streak['count']}."
        count = streak["count"] + 1 if streak["last"] == (today - dt.timedelta(days=1)).isoformat() else 1
        data = skills.load()
        data["streaks"][name] = {"count": count, "last": today.isoformat()}
        skills.save(data)
        return f"Checked off. {count} {'day' if count == 1 else 'days in a row'} of {name}, {{you}}."
    if match(r"(?:(?:what|how|show|list|tell me)(?: me)?(?: are|'s| is)?(?: my)? )?(?:my )?streaks?(?: doing| going)?"):
        if not streaks:
            return "No streaks yet, {you}. Say: start a streak for reading."
        alive = {today.isoformat(), (today - dt.timedelta(days=1)).isoformat()}
        return " ".join(f"{name.capitalize()}: {s['count'] if s['last'] in alive else 0}." for name, s in list(streaks.items())[:8])
    found = match(r"(?:delete|forget|remove|stop) (?:my |the )?(.+?) streak")
    if found and found.group(1) in streaks:
        data = skills.load()
        data["streaks"].pop(found.group(1))
        skills.save(data)
        return "Streak removed, {you}."

    # scoreboard
    amount = rf"(\d{{1,4}}|{'|'.join(COUNTS)})"
    gave = match(rf"(?:give|add) (?!me a (?:point of|few))([a-z]+(?: [a-z]+)?) {amount} points?|(?:add )?{amount} points? (?:to|for) ([a-z]+(?: [a-z]+)?)")
    took = match(rf"(?:take|remove) {amount} points? (?:from|off|away from) ([a-z]+(?: [a-z]+)?)")
    if gave or took:
        if took:
            how_many, who, sign = took.group(1), took.group(2), -1
        else:
            who, how_many, sign = gave.group(1) or gave.group(4), gave.group(2) or gave.group(3), 1
        who = "you" if who == "me" else who
        data = skills.load()
        scores = data.get("scores", {})
        scores[who] = scores.get(who, 0) + sign * COUNTS.get(how_many, int(how_many) if how_many.isdigit() else 1)
        data["scores"] = scores
        skills.save(data)
        return f"{who.capitalize()} {'have' if who == 'you' else 'has'} {scores[who]}, {{you}}."
    if match(r"(?:what(?:'s| is|s) the score|(?:show|read)(?: me)? the (?:score|scores|scoreboard)|who(?:'s| is) winning)"):
        scores = skills.load().get("scores", {})
        if not scores:
            return "No points yet, {you}. Say: give me a point."
        return " ".join(f"{who.capitalize()}: {n}." for who, n in sorted(scores.items(), key=lambda s: -s[1])[:8])
    if match(r"(?:reset|clear|wipe) (?:the )?(?:score|scores|scoreboard)"):
        data = skills.load()
        data.pop("scores", None)
        skills.save(data)
        return "Scoreboard cleared, {you}."

    # a breather
    if match(r"(?:(?:do|start|give me) (?:a )?)?breathing (?:exercise|break)|help me (?:calm down|relax|breathe)"):
        return ("Sure, {you}. Breathe in... two... three... four. Hold it... two... three... four. "
                "Now slowly out... two... three... four... five... six. Do that twice more, I'll wait.")
    return None
