"""More things to do, on Windows and Mac: computer controls, focus sessions, the clipboard,
passwords and games. Only you can ask for these by name: the AI has no way to reach them.
"""
from __future__ import annotations

import ctypes
import random
import re
import secrets
import string
import subprocess
import threading
import time
from pathlib import Path

import mac
import phrasing
import pc_control
import skills

MAC, WINDOWS = pc_control.MAC, pc_control.WINDOWS


def _dry(what: str) -> bool:
    if pc_control.DRY_RUN:
        pc_control._log(f"(would) {what}")
    return pc_control.DRY_RUN


# ---------------------------------------------------------------- the computer

def lock() -> str:
    if _dry("lock the computer"):
        return "Locking up, {you}."
    if WINDOWS:
        ctypes.windll.user32.LockWorkStation()
    elif MAC:
        mac._script(['tell application "System Events" to keystroke "q" using {control down, command down}'])
        return "Locking up, {you}. If nothing happens, allow Accessibility for me in System Settings."
    return "Locking up, {you}."


def screen_off() -> str:
    if not _dry("turn the screen off"):
        if MAC:
            subprocess.run(["pmset", "displaysleepnow"], capture_output=True, timeout=10)
        elif WINDOWS:
            ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)  # "monitor, go to sleep"
    return "Screen off, {you}."


def dark_mode(on: bool | None) -> str:
    word = "Dark mode" if on else "Light mode" if on is False else "Switching the look"
    if _dry(f"dark mode {on}"):
        return f"{word}, {{you}}."
    if MAC:
        value = "not dark mode" if on is None else "true" if on else "false"
        mac._script([f'tell application "System Events" to tell appearance preferences to set dark mode to {value}'])
    elif WINDOWS:
        import winreg
        path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            light = winreg.QueryValueEx(key, "AppsUseLightTheme")[0] if on is None else (0 if not on else 1)
            value = (0 if light else 1) if on is None else (0 if on else 1)
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
    return f"{word}, {{you}}."


def brightness(up: bool) -> str:
    done = f"Brightness {'up' if up else 'down'}, {{you}}."
    if _dry(f"brightness {'up' if up else 'down'}"):
        return done
    if MAC:
        code = 144 if up else 145
        mac._script([f'tell application "System Events" to repeat 3 times', f"key code {code}", "end repeat"])
        return done
    try:
        pc_control._powershell(
            "$ErrorActionPreference='Stop'; $n = Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness; "
            "$to = [Math]::Max(0, [Math]::Min(100, $n.CurrentBrightness + [int]$env:JARVIS_STEP)); "
            "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | "
            "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1; Brightness=[byte]$to} | Out-Null",
            {"JARVIS_STEP": "20" if up else "-20"})
    except (OSError, subprocess.SubprocessError):
        return "This screen only changes brightness with its own buttons, {you}."
    return done


def now_playing() -> str:
    title = ""
    if MAC:
        for app in ("Spotify", "Music"):
            if any((Path(folder) / f"{app}.app").exists() for folder in ("/Applications", "/System/Applications")):
                title = mac._script([f'if application "{app}" is running then', f'tell application "{app}"',
                                     'if player state is playing then return (name of current track) & " by " & (artist of current track)',
                                     "end tell", "end if", 'return ""'])
            if title:
                break
    elif WINDOWS:
        try:
            title = pc_control._powershell(
                "(Get-Process -Name Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like '* - *' } | "
                "Select-Object -First 1).MainWindowTitle")
        except (OSError, subprocess.SubprocessError):
            title = ""
        if " - " in title:
            artist, _, song = title.partition(" - ")
            title = f"{song} by {artist}"
    return f"That's {title}, {{you}}." if title else "I can't see anything playing in Spotify or Music, {you}."


def self_check(today=None) -> str:
    import datetime
    import features
    import messaging
    import models3d
    import reminders
    keys = messaging.env()
    today = today or datetime.date.today()
    printer = models3d.slicer()
    parts = [
        "Voice is set up" if keys.get("FISH_API_KEY") else "My voice key is missing",
        "my brain is connected" if keys.get("OPENROUTER_API_KEY") else "my brain key is missing",
        "email can send and read" if messaging.smtp_settings() else "email isn't connected, so I open drafts for you",
        "phone calls are connected" if features.twilio_settings() else "phone calls aren't connected",
        f"your printer app is {printer[0]}" if printer else "I can't find a printer app",
        f"{len(reminders.items())} reminders are waiting",
    ]
    note = ""
    if keys.get("FISH_MODEL", "s2.1-pro-free").endswith("free") and today > datetime.date(2026, 11, 30):
        note = " The free voice offer ended on November 30, so if I sound different, that's why."
    return f"Self check, {{you}}: {'; '.join(parts)}.{note}"


# ---------------------------------------------------------------- clipboard and passwords

def read_clipboard() -> str:
    if MAC:
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=10).stdout
    if WINDOWS:
        return pc_control._powershell("Get-Clipboard -Raw")
    return ""


def copy(text: str) -> bool:
    if _dry("copy to the clipboard"):
        return True
    try:
        if MAC:
            subprocess.run(["pbcopy"], input=text, text=True, timeout=10, check=True)
        elif WINDOWS:
            pc_control._powershell("Set-Clipboard -Value $env:JARVIS_CLIP", {"JARVIS_CLIP": text})
        else:
            return False
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def password(length: int = 16) -> str:
    kinds = [string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#$%&*?-_"]
    letters = [secrets.choice(k) for k in kinds]
    letters += [secrets.choice("".join(kinds)) for _ in range(length - len(kinds))]
    secrets.SystemRandom().shuffle(letters)
    return "".join(letters)


# ---------------------------------------------------------------- keeping awake

_awake: object = None


def stay_awake(on: bool) -> str:
    global _awake
    if _awake is not None:
        _awake.set() if isinstance(_awake, threading.Event) else _awake.terminate()
        _awake = None
    if not on:
        return "The computer may sleep again, {you}."
    if _dry("keep the computer awake"):
        return "I'll keep the computer awake, {you}."
    if MAC:
        _awake = subprocess.Popen(["caffeinate", "-dims", "-t", "28800"])
    elif WINDOWS:
        stop = _awake = threading.Event()

        def hold() -> None:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)  # stay on, screen too
            stop.wait(28800)
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        threading.Thread(target=hold, daemon=True).start()
    return "I'll keep the computer awake for up to eight hours, {you}."


# ---------------------------------------------------------------- games

JOKES = [
    "Why did the computer go to the doctor? It had a virus.", "I told my computer I needed a break. It froze.",
    "Why don't scientists trust atoms? Because they make up everything.", "What do you call a fake noodle? An impasta.",
    "Why did the scarecrow win an award? He was outstanding in his field.", "What do you call a bear with no teeth? A gummy bear.",
    "Why can't your nose be twelve inches long? Then it would be a foot.", "What did one wall say to the other? I'll meet you at the corner.",
    "Why did the math book look sad? It had too many problems.", "How does a penguin build its house? Igloos it together.",
    "Why did the bicycle fall over? It was two tired.", "What do you call cheese that isn't yours? Nacho cheese.",
    "Why do programmers prefer dark mode? Because light attracts bugs.", "What did the ocean say to the beach? Nothing, it just waved.",
    "I would tell you a construction joke, but I'm still working on it.", "Why was the robot so calm? It had nerves of steel.",
    "What has four wheels and flies? A garbage truck.", "Why did the golfer bring two pairs of pants? In case he got a hole in one.",
]
EIGHT = ["It is certain.", "Without a doubt.", "Yes, definitely.", "Most likely.", "Signs point to yes.", "Ask again later.",
         "Hard to say right now.", "Don't count on it.", "My sources say no.", "Very doubtful.", "Outlook good.", "Absolutely not."]
RATHER = [
    "be able to fly, or be invisible", "live on the moon, or at the bottom of the sea", "have a robot dog, or a real dragon",
    "never need sleep, or never need to eat", "talk to animals, or speak every language", "have super speed, or super strength",
    "explore deep space, or travel through time", "only play one game forever, or never play the same game twice",
    "be a famous inventor, or a famous explorer", "always be ten minutes early, or have one hour extra every day",
]
TRIVIA = [
    ("What planet is known as the red planet?", "mars"), ("How many continents are there?", "7|seven"),
    ("What is the largest ocean?", "pacific"), ("How many legs does a spider have?", "8|eight"),
    ("What is the capital of Japan?", "tokyo"), ("What do bees make?", "honey"), ("What is the fastest land animal?", "cheetah"),
    ("How many sides does a hexagon have?", "6|six"), ("What gas do we need to breathe?", "oxygen"),
    ("What is the largest animal on Earth?", "blue whale|whale"), ("Which country is famous for the pyramids of Giza?", "egypt"),
    ("What is frozen water called?", "ice"), ("How many days are in a leap year?", "366|three hundred (?:and )?sixty six"),
    ("What is the capital of France?", "paris"), ("Who was the first person to walk on the moon?", "armstrong"),
    ("What is the tallest animal?", "giraffe"), ("What colour do you get from mixing blue and yellow?", "green"),
    ("How many players are on a soccer team on the field?", "11|eleven"), ("What is the hardest natural material?", "diamond"),
    ("Which is the largest planet?", "jupiter"), ("What do caterpillars turn into?", "butterfl|moth"),
    ("In which country would you find the Great Barrier Reef?", "australia"), ("What is 12 times 12?", "144|one hundred (?:and )?forty four"),
    ("What is the smallest prime number?", "2|two"),
]
RIDDLES = [
    ("What has keys but can't open locks?", "piano|keyboard"), ("What gets wetter the more it dries?", "towel"),
    ("What has hands but cannot clap?", "clock|watch"), ("What has to be broken before you can use it?", "egg"),
    ("I'm tall when I'm young and short when I'm old. What am I?", "candle|pencil"), ("What has a neck but no head?", "bottle|shirt"),
    ("What can you catch but never throw?", "cold"), ("What goes up but never comes down?", "age"),
    ("What has one eye but cannot see?", "needle|storm|hurricane"), ("The more you take, the more you leave behind. What are they?", "footsteps|steps"),
]
_game: dict = {}  # the question waiting for your answer


def _ask(kind: str, asked: list[int], score: int, total: int) -> dict:
    bank = TRIVIA if kind == "trivia" else RIDDLES
    number = random.choice([i for i in range(len(bank)) if i not in asked] or list(range(len(bank))))
    _game.clear()
    _game.update(kind=kind, number=number, asked=[*asked, number], score=score, total=total, at=time.time())
    return {"reply": bank[number][0], "effect": "ask"}


def follow_up(text: str) -> dict | None:
    """An answer to a game that's running."""
    if not _game:
        return None
    if time.time() - _game["at"] > 120:
        _game.clear()
        return None
    said = skills.clean(text)
    if re.fullmatch(r"(?:stop|quit|end|exit|cancel)(?: the)?(?: game| quiz| trivia)?|i'?m done|no more", said):
        score, total = _game.get("score", 0), _game.get("total", 0)
        _game.clear()
        return {"reply": f"Game over. You got {score} out of {total}, {{you}}." if total else "Game over, {you}."}
    if re.match(MOVED_ON, said):
        _game.clear()  # you've moved on
        return None
    if _game["kind"] == "number":
        found = re.search(r"\d+", said) or None
        value = int(found.group()) if found else skills.NUMBERS.get(said)
        if value is None:
            return None
        _game["total"] += 1
        _game["at"] = time.time()
        if value == _game["secret"]:
            tries = _game["total"]
            _game.clear()
            return {"reply": f"You got it: {value}! That took {tries} {'try' if tries == 1 else 'tries'}, {{you}}."}
        return {"reply": f"{'Higher' if value < _game['secret'] else 'Lower'}.", "effect": "ask"}
    if _game["kind"] == "rps":
        found = re.search(r"\b(rock|paper|scissors)\b", said)
        if not found:
            return None
        _game.clear()
        return {"reply": rps(found.group(1))}
    if len(said.split()) > 8:
        _game.clear()
        return None
    kind, asked, score, total = _game["kind"], _game["asked"], _game["score"], _game["total"] + 1
    question, answer = (TRIVIA if kind == "trivia" else RIDDLES)[_game["number"]]
    shown = answer.split("|")[0]
    if re.fullmatch(r"skip|pass|i (?:don'?t|do not) know|no idea|give up|i give up", said):
        verdict = f"The answer was {shown}."
    elif re.search(rf"\b(?:{answer})(?!\d)", said):
        score += 1
        verdict = phrasing.pick(["Correct!", "Yes! Spot on.", "That's right.", "Nailed it.", "Correct, well done."])
    else:
        verdict = f"Not quite. It was {shown}."
    if total >= 5:
        _game.clear()
        return {"reply": f"{verdict} That's the round: you scored {score} out of {total}, {{you}}."}
    following = _ask(kind, asked, score, total)
    return {"reply": f"{verdict} Next one. {following['reply']}", "effect": "ask"}


MOVED_ON = r"(?:open|close|go to|go full|set|play (?!rock)|remind|what(?:'s| is| time| did| do| are)|show|turn|start|tell me|rock paper|guess my|would you|click|double click|check|dark mode|light mode|brightness|make|read my|keep my|brief|call|text|send|email|lock my|take a|pull up|add|cancel (?:the|my|all)|pause|volume|mute|search|quiz|give me|how do|define|convert|speed test|wake|exit|shut|let'?s|never ?mind|companion|clean mode|where(?:'s| is))\b"


def rps(mine: str) -> str:
    his = random.choice(["rock", "paper", "scissors"])
    beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
    end = "A draw." if his == mine else "You win!" if beats[mine] == his else "I win!"
    return f"You chose {mine}, I chose {his}. {end}"


# ---------------------------------------------------------------- spoken commands

def handle(text: str) -> dict | str | None:
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    if match(r"(?:what (?:can|else can) you do|show (?:me )?(?:what you can do|your (?:abilities|skills|commands|features))|"
             r"(?:list )?(?:your )?(?:abilities|skills|commands)|help me out with commands|help)"):
        return {"reply": "Here's what I can do, {you}. Tap any one to try it.", "panel": {"type": "abilities"}}
    found = match(r"(?:what(?:'s| is| s)?|whats|do you have|tell me) (?:your|ur|you|a) (least )?(?:fav|fave|favou?rite) colou?r(?: (?:is|then))?")
    if found:
        if found.group(1):
            return phrasing.pick(["Beige, {you}. It never commits to anything.", "Beige. It's the loading screen of colours.",
                                  "Beige, without hesitation. I've seen what it does to a living room."])
        return phrasing.pick(["Arc reactor blue, {you}. It's what I'd paint everything if you let me.",
                              "Blue. That bright arc reactor blue, naturally.",
                              "Arc reactor blue. It looks like something clever is happening. What's yours?"])
    if match(r"(?:run |do )?(?:a )?self[ -]?(?:check|test)|check yourself|are you (?:ok|okay|working|alright)(?: properly)?|"
             r"what(?:'s| is) (?:broken|not working|connected)"):
        return self_check()
    if match(r"lock(?: (?:my|the|this))?(?: (?:computer|pc|mac|laptop|screen))?"):
        return lock()
    if match(r"(?:turn (?:off|of) (?:my |the )?(?:screen|display|monitor)|turn (?:my |the )?(?:screen|display|monitor) off|"
             r"(?:screen|display) off|sleep (?:the )?(?:screen|display))"):
        return screen_off()
    found = match(r"(?:turn |switch |go |change )?(?:to |on )?(dark|light) mode(?: (on|off))?|turn (on|off) (dark|light) mode")
    if found:
        mode = found.group(1) or found.group(4)
        off = (found.group(2) or found.group(3)) == "off"
        return dark_mode((mode == "dark") != off)
    found = (match(r"(?:turn )?(?:the )?(?:screen )?brightness (up|down)") or match(r"turn (up|down) (?:the )?(?:screen )?brightness")
             or match(r"(?:make )?(?:the |my )?screen (brighter|dimmer|darker)") or match(r"(brighter|dim the screen)"))
    if found:
        return brightness(found.group(1) in ("up", "brighter"))
    if match(r"what(?:'s| is) (?:playing|this song|the song|that song)(?: right now)?|what song is (?:this|that|playing)|"
             r"name (?:this|that) song|who sings this"):
        return now_playing()

    if match(r"read (?:me )?(?:my |the )?clipboard|what(?:'s| is) (?:on |in )(?:my |the )?clipboard"):
        words = " ".join(read_clipboard().split())
        if not words:
            return "Your clipboard is empty, {you}."
        return f"It says: {words[:300]}{'... and more.' if len(words) > 300 else ''}"
    if match(r"copy (?:that|your (?:answer|reply)|what you (?:just )?said)(?: to (?:my |the )?clipboard)?(?: for me)?") and said != "copy that":
        return {"reply": "", "copy_last": True}
    found = match(r"copy (.+?) to (?:my |the )?clipboard")
    if found:
        return "Copied, {you}." if copy(found.group(1)) else "I couldn't reach the clipboard, {you}."
    found = match(r"(?:make|create|generate|give me)(?: me)? (?:a )?(?:new |strong |random |secure )*password(?: (?:with )?(\d{1,2}) (?:characters|letters)(?: long)?)?")
    if found:
        length = max(8, min(40, int(found.group(1) or 16)))
        if not copy(password(length)):
            return "I couldn't reach the clipboard, {you}."
        return f"I made a {length} character password and copied it, {{you}}. Paste it where you need it, and save it somewhere safe."

    if match(r"(?:keep (?:my |the )?(?:computer|pc|mac|laptop|screen) (?:awake|on)|stay awake|don'?t (?:fall asleep|go to sleep))"):
        return stay_awake(True)
    if match(r"(?:you can (?:sleep|rest) now|let (?:my |the )?(?:computer|pc|mac|laptop) sleep(?: again)?|stop (?:keeping .+ awake|staying awake))"):
        return stay_awake(False)

    found = match(r"(?:start|begin|set up|do)(?: me)? (?:a |an )?(?:(\d{1,3}) minute )?(?:focus|pomodoro|concentration)(?: (?:session|timer|time))?"
                  r"(?: for (\d{1,3}) minutes?)?")
    if found:
        minutes = max(1, min(180, int(found.group(1) or found.group(2) or 25)))
        rest = 5
        you = skills._you()
        skills.add_timer(minutes * 60, "Focus", f"Focus time is done, {you}. Take a {rest} minute break.")
        skills.add_timer((minutes + rest) * 60, "Break", f"Break's over, {you}. Ready for another round?")
        return f"Focus session started: {minutes} minutes of work, then a {rest} minute break, {{you}}."

    if match(r"(?:take|snap|shoot)(?: me)? (?:a )?(?:photo|picture|selfie|pic)(?: of me)?"):
        return {"reply": "Look at the camera, {you}.", "effect": "photo"}
    if match(r"(?:re)?(?:center|centre|recenter|recentre|calibrate|fix|reset)(?: my| the)? hands?(?: position| tracking)?(?: please)?|(?:my )?hands are (?:in the corners?|too low|off|wrong)"):
        return {"reply": "Hold your hands where they feel comfortable, {you}. Centring them now.", "effect": "hands_centre"}
    found = match(r"(?:make |)(?:(?:my |the )?hands? )?(bigger|larger|smaller|normal)(?: (?:size )?hands?)?(?: size)?")
    if found and "hand" in said:
        kind = {"bigger": "up", "larger": "up", "smaller": "down", "normal": "reset"}[found.group(1)]
        return {"reply": "Adjusting your hands, {you}.", "effect": f"hands_{kind}"}

    if match(r"(?:tell|give)(?: me)? (?:a |another |one more )?(?:funny )?joke|make me laugh|another joke|joke"):
        return phrasing.pick(JOKES)
    if match(r"(?:(?:ask|shake) )?(?:the )?(?:magic )?(?:8|eight) ?ball.*"):
        return random.choice(EIGHT)
    if match(r"(?:would you )?rather|(?:let'?s )?play would you rather|ask me a would you rather"):
        return {"reply": f"Would you rather {phrasing.pick(RATHER)}?", "effect": "ask"}
    if match(r"(?:(?:let'?s |can we )?play |start )?(?:a )?(?:trivia|quiz)(?: game)?|quiz me|ask me (?:a )?(?:trivia )?questions?"):
        first = _ask("trivia", [], 0, 0)
        return {**first, "reply": f"Five questions. Say stop to quit. {first['reply']}"}
    if match(r"(?:tell|give|ask)(?: me)? (?:a |another )?riddle|riddle me(?: this)?|(?:let'?s )?play riddles"):
        return _ask("riddle", [], 0, 0)
    found = match(r"(?:(?:let'?s )?play )?rock paper(?: or)? scissors|(?:i (?:choose|pick) )?(rock|paper|scissors)")
    if found:
        if found.group(1):
            return rps(found.group(1))
        _game.clear()
        _game.update(kind="rps", at=time.time())
        return {"reply": "Ready. Rock, paper or scissors?", "effect": "ask"}
    if match(r"(?:(?:let'?s )?play )?guess (?:my|the|a) number(?: game)?|(?:let'?s )?play a number game"):
        _game.clear()
        _game.update(kind="number", secret=random.randint(1, 100), total=0, at=time.time())
        return {"reply": "I'm thinking of a number from 1 to 100. What's your guess?", "effect": "ask"}
    return None
