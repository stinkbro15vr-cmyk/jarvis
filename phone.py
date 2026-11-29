"""JARVIS on your phone: a home-screen app for your iPhone that talks to JARVIS on this computer.

"Turn on phone access" starts a second, small server on your home Wi-Fi, separate from JARVIS's own screen
(which stays on this computer only). It needs the 6-digit passcode JARVIS shows you; after that the phone stays
signed in. It can only do phone things: talk to JARVIS, hear his voice, see the calendar and briefing, mark you
busy or free, and play the games he built. Anything else you ask for shows up on the computer's screen.
"Turn off phone access" stops it, and "new phone passcode" signs every phone out.
"""
from __future__ import annotations

import datetime as dt
import hmac
import json
import re
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pc_control
import skills

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web" / "phone"
PORT = 8790
FILES = {"/": ("index.html", "text/html"), "/phone.css": ("phone.css", "text/css"), "/phone.js": ("phone.js", "text/javascript"),
         "/manifest.json": ("manifest.json", "application/manifest+json")}
# panels the phone draws itself; any other panel is shown on the computer instead
ON_PHONE = {"calendar", "texts", "arcade", "callscript", "jobreport"}

respond = None     # jarvis.py plugs these in: (cfg, text) -> reply dict
speak = None       # (cfg, text) -> (mp3 bytes or None, problem)
settings = None    # () -> cfg
save_env = None    # (dict) -> None

_server: ThreadingHTTPServer | None = None
_fails: dict[str, list[float]] = {}
_lock = threading.Lock()


def lan_address() -> str:
    """This computer's address on the home Wi-Fi (nothing is sent anywhere to find it)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def link() -> str:
    return f"http://{lan_address()}:{PORT}"


def _code() -> str:
    cfg = settings() if settings else {}
    code = str(cfg.get("PHONE_CODE") or "")
    if not re.fullmatch(r"\d{6}", code):
        code = f"{secrets.randbelow(10**6):06d}"
        if save_env:
            save_env({"PHONE_CODE": code})
    return code


def _tokens() -> list[str]:
    return skills.load().get("phone_tokens", [])


def _new_token() -> str:
    token = secrets.token_hex(24)
    data = skills.load()
    data["phone_tokens"] = (data.get("phone_tokens", []) + [token])[-6:]
    skills.save(data)
    return token


def sign_everyone_out() -> str:
    data = skills.load()
    data["phone_tokens"] = []
    skills.save(data)
    if save_env:
        save_env({"PHONE_CODE": ""})
    return _code()


# ---------------------------------------------------------------- what the phone can ask for

def _home() -> dict:
    import schedule  # noqa: PLC0415
    card = skills.morning()
    on = schedule.busy_now()
    data = skills.load()
    today = dt.date.today()
    log = [x for x in data.get("busy_log", []) if x["at"][:10] == today.isoformat()]
    return {"hello": card["hello"], "date": card["date"], "weather": card["weather"], "today": card["today"],
            "todos": card["todos"], "headline": card["headline"], "countdown": card["countdown"],
            "busy": bool(on), "busy_until": schedule._clock(dt.datetime.fromisoformat(on["end"])) if on else "",
            "replies": data.get("busy_replies", True), "answered": len(log), "mac": pc_control.MAC,
            "calls_you": (settings() or {}).get("JARVIS_CALLS_YOU", "sir") if settings else "sir"}


def _arcade() -> list[dict]:
    import builder  # noqa: PLC0415
    return [{k: g[k] for k in ("folder", "title", "kind", "when")} for g in builder.gallery(20)]


def _chat(text: str) -> dict:
    cfg = settings()
    result = respond(cfg, text) or {}
    reply = str(result.get("reply") or result.get("error") or "")
    panel = result.get("panel") if isinstance(result.get("panel"), dict) else None
    out = {"reply": reply.replace("{you}", cfg.get("JARVIS_CALLS_YOU", "sir"))}
    if panel and panel.get("type") in ON_PHONE:
        out["panel"] = panel
    elif panel and panel.get("type") == "close":  # tidying up the big screen needn't bring it to the front
        skills.events.push({"type": "panel", "panel": panel}, keep=30)
    elif panel or result.get("morning"):
        # music, websites, holograms and the rest belong on the big screen
        skills.events.push({"type": "panel", "panel": panel} if panel else {"type": "morning", "text": reply, "card": result["morning"]}, keep=120)
        skills.show_screen()
        out["elsewhere"] = True
    if result.get("morning"):
        out["morning"] = result["morning"]
    return out


# ---------------------------------------------------------------- the little server

class PhoneHandler(BaseHTTPRequestHandler):
    server_version = "JARVIS-Phone"

    def log_message(self, *_args) -> None:  # keep the log quiet
        return

    def _send(self, code: int, body: bytes, kind: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict, extra: dict | None = None) -> None:
        self._send(code, json.dumps(data).encode("utf-8"), "application/json", extra)

    def _signed_in(self) -> bool:
        cookies = dict(part.strip().split("=", 1) for part in (self.headers.get("Cookie") or "").split(";") if "=" in part)
        token = cookies.get("jarvis_phone", "")
        return bool(token) and any(hmac.compare_digest(token, t) for t in _tokens())

    def _same_site(self) -> bool:
        """Only JARVIS's own phone page may send him commands, never some other website open on the phone."""
        origin = self.headers.get("Origin")
        return origin is None or origin == f"http://{self.headers.get('Host')}"

    def do_GET(self) -> None:  # noqa: N802 - the server calls it this
        path = urllib.parse.urlparse(self.path).path
        if path in FILES:
            name, kind = FILES[path]
            self._send(200, (WEB / name).read_bytes(), f"{kind}; charset=utf-8")
        elif path == "/icon.png":
            import desktop  # noqa: PLC0415
            self._send(200, desktop._png(180), "image/png", {"Cache-Control": "max-age=86400"})
        elif not self._signed_in():
            self._json(401, {"error": "Sign in first."})
        elif path == "/api/home":
            self._json(200, _home())
        elif path == "/api/calendar":
            import schedule  # noqa: PLC0415
            self._json(200, schedule._panel(14))
        elif path == "/api/arcade":
            self._json(200, {"items": _arcade()})
        elif path.startswith("/play/"):
            folder = path[6:]
            page = ROOT / "websites" / folder / "index.html"
            if re.fullmatch(r"[a-z0-9-]+", folder) and page.is_file():
                # the game runs walled off: it can't see the sign-in or reach JARVIS
                self._send(200, page.read_bytes(), "text/html; charset=utf-8",
                           {"Content-Security-Policy": "sandbox allow-scripts allow-forms allow-pointer-lock"})
            else:
                self._json(404, {"error": "Not found."})
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if not self._same_site():
            self._json(403, {"error": "Not allowed."})
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(min(length, 20_000)) or b"{}") if 0 < length <= 20_000 else {}
        except json.JSONDecodeError:
            data = {}
        if path == "/api/login":
            self._login(str(data.get("code") or ""))
            return
        if not self._signed_in():
            self._json(401, {"error": "Sign in first."})
            return
        text = " ".join(str(data.get("text") or "").split())[:500]
        if path == "/api/chat":
            if not text:
                self._json(400, {"error": "Say something first."})
                return
            pc_control._log(f"(from phone) {text}")
            self._json(200, _chat(text))
        elif path == "/api/event":
            self._event(data)
        elif path == "/api/tts":
            audio, problem = speak(settings(), text[:400]) if text else (None, "Nothing to say.")
            if audio:
                self._send(200, audio, "audio/mpeg")
            else:
                self._json(502, {"error": problem or "No voice right now."})
        else:
            self._json(404, {"error": "Not found."})

    def _event(self, data: dict) -> None:
        """Add or remove a calendar event from the phone's own form."""
        import schedule  # noqa: PLC0415
        if data.get("delete"):
            schedule.remove(str(data["delete"])[:16])
            self._json(200, {"ok": True})
            return
        title = " ".join(str(data.get("title") or "").split())[:60]
        try:
            start = dt.datetime.fromisoformat(f"{data.get('date')}T{data.get('start')}")
            end = dt.datetime.fromisoformat(f"{data.get('date')}T{data.get('end')}")
        except ValueError:
            self._json(400, {"error": "Pick a day and times."})
            return
        if not title:
            self._json(400, {"error": "Give it a name."})
            return
        if end <= start:
            end = start + dt.timedelta(hours=1)
        schedule.add(title[:1].upper() + title[1:], start, end)
        self._json(200, {"ok": True})

    def _login(self, code: str) -> None:
        who = self.client_address[0]
        now = time.time()
        with _lock:
            recent = [t for t in _fails.get(who, []) if now - t < 300]
            everyone = sum(1 for times in _fails.values() for t in times if now - t < 900)
            if len(recent) >= 5 or everyone >= 20:  # guessing is far too slow to work
                self._json(429, {"error": "Too many tries. Wait a few minutes."})
                return
            if not re.fullmatch(r"\d{6}", code) or not hmac.compare_digest(code, _code()):
                _fails[who] = recent + [now]
                pc_control._log(f"Phone sign-in refused from {who}")
                self._json(403, {"error": "That passcode isn't right."})
                return
            _fails.pop(who, None)
        token = _new_token()
        pc_control._log(f"Phone signed in from {who}")
        self._json(200, {"ok": True}, {"Set-Cookie": f"jarvis_phone={token}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict"})


class PhoneServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def running() -> bool:
    return _server is not None


def start(quiet: bool = False) -> bool:
    global _server
    if _server or pc_control.DRY_RUN:
        return bool(_server) or pc_control.DRY_RUN
    try:
        _server = PhoneServer(("0.0.0.0", PORT), PhoneHandler)  # noqa: S104 - the home Wi-Fi, behind a passcode
    except OSError as err:
        pc_control._log(f"Phone access couldn't start: {err}")
        return False
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    _code()
    if not quiet:
        pc_control._log(f"Phone access on at {link()}")
    return True


def stop() -> None:
    global _server
    if _server:
        _server.shutdown()
        _server.server_close()
        _server = None


def boot() -> None:
    """At start-up: back on if it was on before."""
    if skills.load().get("phone_access"):
        start(quiet=True)


def _show_card() -> dict:
    return {"type": "phonelink", "link": link(), "code": _code()}


def handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    if re.fullmatch(r"(?:turn on|start|enable|set up|connect)(?: my)? (?:phone access|jarvis on my phone|the phone app|my phone app|my phone)|"
                    r"put jarvis on my phone|(?:show|what(?:'s| is))(?: me)?(?: my| the)? phone (?:passcode|code|link)", said):
        if not start():
            return f"I couldn't open phone access, {{you}}. Something else may be using port {PORT}."
        data = skills.load()
        data["phone_access"] = True
        skills.save(data)
        return {"reply": "Phone access is on, {you}. On your iPhone, connect to the same Wi-Fi, open Safari, and type the link "
                         "on the screen. Then type the passcode.", "panel": _show_card()}
    if re.fullmatch(r"(?:turn off|stop|disable)(?: my)? (?:phone access|jarvis on my phone|the phone app|my phone app)", said):
        stop()
        data = skills.load()
        data["phone_access"] = False
        skills.save(data)
        return "Phone access is off, {you}."
    if re.fullmatch(r"(?:new|change|reset)(?: my| the)? phone (?:passcode|code)|sign (?:out )?(?:all|every) phones?(?: out)?", said):
        sign_everyone_out()
        return {"reply": "New passcode, {you}. Every phone is signed out and needs the new one.", "panel": _show_card()}
    return None
