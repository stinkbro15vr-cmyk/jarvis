"""Connect real phone calls through Twilio. An adult makes the Twilio account; details stay in .env here
and are only ever sent to Twilio.
"""
import base64
import getpass
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

import jarvis

API = "https://api.twilio.com/2010-04-01/Accounts/"


def hidden(prompt: str) -> str:
    """Type or paste a secret: each character shows as a star, so you can see it arrived."""
    if os.name != "nt":
        return getpass.getpass(prompt)
    import msvcrt
    print(prompt, end="", flush=True)
    typed: list[str] = []
    while True:
        key = msvcrt.getwch()
        if key in "\r\n":
            if not typed and msvcrt.kbhit():
                continue
            break
        if key == "\x03":
            raise KeyboardInterrupt
        if key == "\b":
            if typed:
                typed.pop()
                print("\b \b", end="", flush=True)
        elif key in "\x00\xe0":
            msvcrt.getwch()  # arrows and the like
        elif key >= " ":
            typed.append(key)
            print("*", end="", flush=True)
    print()
    return "".join(typed)


def ask(label: str, tidy, good, help_: str, saved: str = "", secret: bool = False) -> str:
    """Keep asking until it looks right. Enter on its own keeps what's already saved."""
    for _ in range(6):
        keep = f" [press Enter to keep {'the saved one' if secret else saved}]" if saved else ""
        entry = (hidden if secret else input)(f"\n  {label}{keep}: ")
        value = tidy(entry) or saved
        if good(value):
            return value
        print(f"  {help_}" + (f" (I received {len(tidy(entry))} characters.)" if secret else ""))
    return ""


def twilio(sid: str, token: str, path: str) -> dict:
    login = base64.b64encode(f"{sid}:{token}".encode()).decode()
    request = urllib.request.Request(API + sid + path, headers={"Authorization": f"Basic {login}"})
    with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https address
        return json.loads(response.read())


def check(sid: str, token: str, number: str, mine: str) -> None:
    """Ask Twilio whether this will work, and say what to fix if not."""
    print("\n  Checking with Twilio...")
    try:
        twilio(sid, token, ".json")
        owned = twilio(sid, token, "/IncomingPhoneNumbers.json?" + urllib.parse.urlencode({"PhoneNumber": number}))
        verified = twilio(sid, token, "/OutgoingCallerIds.json?" + urllib.parse.urlencode({"PhoneNumber": mine})) if mine else None
    except urllib.error.HTTPError as err:
        print("  Twilio says the SID or token is wrong. Run this again and copy them fresh."
              if err.code == 401 else f"  Twilio couldn't check it (error {err.code}). Try a test call anyway.")
        return
    except (OSError, ValueError):
        print("  I couldn't reach Twilio to check. Try a test call anyway.")
        return
    print("  The SID and token work.")
    if not owned.get("incoming_phone_numbers"):
        print(f"  Heads up: {number} isn't listed as a number on this account. If calls fail, that's why.")
    if verified is not None and not verified.get("outgoing_caller_ids"):
        print(f"  Heads up: on a free trial, add {mine} under Verified Caller IDs in Twilio, or it can't be called.")


def main() -> None:
    saved = jarvis.read_env_file()
    print("""
  Real phone calls for JARVIS (uses Twilio, a paid calling company with a free trial)
  A parent or other adult owns the Twilio account.
  To paste: copy in Twilio, then RIGHT-CLICK once in this window, then press Enter.""")
    sid = ask("1) Account SID (starts with AC)", lambda t: re.sub(r"[^0-9a-zA-Z]", "", t), lambda v: re.fullmatch(r"AC[0-9a-fA-F]{32}", v),
              "That isn't an Account SID. It starts with AC and has 34 characters.", saved.get("TWILIO_SID", ""))
    if not sid:
        return print("\n  Nothing more saved.")
    jarvis.save_to_env({"TWILIO_SID": sid})
    token = ask("2) Auth token (shows as stars)", lambda t: re.sub(r"[^0-9a-zA-Z]", "", t), lambda v: re.fullmatch(r"[0-9a-fA-F]{32}", v),
                "That isn't the Auth Token: it has 32 characters. Press its copy button, right-click here once, then Enter.",
                saved.get("TWILIO_TOKEN", ""), secret=True)
    if not token:
        return print("\n  The token wasn't saved. Open this again to retry.")
    jarvis.save_to_env({"TWILIO_TOKEN": token})
    number = ask("3) Your Twilio number", lambda t: re.sub(r"[^\d+]", "", t), lambda v: re.fullmatch(r"\+\d{8,15}", v),
                 "Write it with the plus sign, like +15551234567.", saved.get("TWILIO_FROM", ""))
    if not number:
        return print("\n  The number wasn't saved. Open this again to retry.")
    jarvis.save_to_env({"TWILIO_FROM": number})
    settings = jarvis.features.twilio_settings()
    check(sid, token, number, settings[3] if settings else "")
    print('\n  Saved. No restart needed. Say: "Jarvis, call my phone"')


if __name__ == "__main__":
    try:
        main()
    finally:
        input("\n  Press Enter to close.")
