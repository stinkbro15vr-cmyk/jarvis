"""Connect your email so JARVIS can read it, and send what you've approved. Your app password is saved
only in the .env file here.
"""
import getpass
import imaplib
import smtplib
import ssl

import jarvis
import messaging
import sys


def check_and_save(address: str, password: str) -> tuple[bool, str]:
    """Try the address and app password for real (reading and sending), and save them only if both work."""
    password = password.replace(" ", "").strip()
    address = address.strip()
    if not (address and password):
        return False, "Type your email address and the app password."
    domain = address.rpartition("@")[2].lower()
    host = jarvis.features.MAIL_HOSTS.get(domain)
    sender = messaging.SMTP.get(domain)
    if not (host and sender):
        return False, "I only know Gmail, iCloud, Yahoo and AOL addresses."
    try:
        reader = imaplib.IMAP4_SSL(host, timeout=20)
        reader.login(address, password)
        reader.logout()
        with smtplib.SMTP_SSL(sender, 465, timeout=20, context=ssl.create_default_context()) as server:
            server.login(address, password)
    except (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError):
        return False, ("The email service said no to that password. It has to be an APP password (16 letters), "
                       "not your normal one. Make a new one and try again.")
    except OSError as err:
        return False, f"I couldn't reach the email service ({type(err).__name__}). Check the internet."
    jarvis.save_to_env({"EMAIL_ADDRESS": address, "EMAIL_APP_PASSWORD": password})
    return True, 'Connected! Say "Jarvis, check my email".'


if "--stdin" in sys.argv:  # the Windows window sends the two lines here, so the password is never on a command line
    lines = sys.stdin.read().splitlines() + ["", ""]
    ok, words = check_and_save(lines[0], lines[1])
    print(("OK " if ok else "NO ") + words)
    raise SystemExit(0)

current = jarvis.read_env_file().get("EMAIL_ADDRESS", "")
print("""
  Connect your email to JARVIS (Gmail steps)
  1. Sign in at myaccount.google.com and turn on 2-Step Verification (under Security).
  2. Go to myaccount.google.com/apppasswords, type JARVIS as the name, and press Create.
  3. Type the 16 letters it shows into this window. Never your normal password.

  A child account usually can't make app passwords. If the page says it isn't available,
  that's why: JARVIS will still open your emails in Gmail, filled in, for you to press send.
  Nothing shows while you type the password.
""")
address = input(f"  Email address{f' [press Enter to keep {current}]' if current else ''}: ").strip() or current
password = getpass.getpass("  App password: ").replace(" ", "").strip()
if not (address and password):
    print("\n  Nothing saved.")
else:
    host = jarvis.features.MAIL_HOSTS.get(address.rpartition("@")[2].lower())
    sender = messaging.SMTP.get(address.rpartition("@")[2].lower())
    if not (host and sender):
        print("\n  I only know Gmail, iCloud, Yahoo and AOL addresses. Nothing saved.")
    else:
        print("\n  Checking...")
        try:
            reader = imaplib.IMAP4_SSL(host, timeout=20)
            reader.login(address, password)
            reader.logout()
            with smtplib.SMTP_SSL(sender, 465, timeout=20, context=ssl.create_default_context()) as server:
                server.login(address, password)
        except (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError):
            print("  The email service said no to that password. Make a new app password and try again. Nothing saved.")
        except OSError as err:
            print(f"  I couldn't reach the email service ({type(err).__name__}). Check the internet. Nothing saved.")
        else:
            jarvis.save_to_env({"EMAIL_ADDRESS": address, "EMAIL_APP_PASSWORD": password})
            print("""
  Connected! No restart needed. Say:
    "Jarvis, check my email"
    "Jarvis, send an email to Sam saying ..."   (he reads it back; say "send it")""")
input("\n  Press Enter to close.")
