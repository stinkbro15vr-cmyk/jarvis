"""Holograms like the ones in the video: "show me a hologram of a dragon", or "pull up everything about Spider-Man".

Models stand on glowing rings in a row you swipe through, with facts and pictures beside them. Turn them, zoom, take
them apart and send one to your 3D printer. Spider-Man's set and a few others are sculpted by hand; anything else is
designed by the AI out of the same smooth forms. Facts and pictures come from Wikipedia.
"""
from __future__ import annotations

import array
import base64
import concurrent.futures
import hashlib
import json
import math
import random
import re
import threading
import time
import struct
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import glb
import memory
import models3d
import pc_control
import sculpt
import sculptures
import sculptures_spider
import skills

MODELS = {**sculptures.MODELS, **sculptures_spider.SET}
DETAIL = {"arc reactor": 104, "planet": 104, **sculptures_spider.DETAIL}  # wide flat things need fewer grid lines
TITLES = {"homemade suit": "Homemade suit", "spider man": "Amazing suit", "symbiote suit": "Symbiote suit", "iron spider": "Iron Spider", "web shooter": "Web shooter",
          "mask lenses": "Mask lenses", "dna": "DNA", "arc reactor": "Arc reactor"}
OTHER_NAMES = {"spiders": "spider", "tarantula": "spider", "spiderman": "spider man", "spider-man": "spider man", "spidey": "spider man",
               "peter parker": "spider man", "venom suit": "symbiote suit", "black suit": "symbiote suit", "iron spider suit": "iron spider",
               "web shooters": "web shooter", "spider man mask lenses": "mask lenses", "spider man eyes": "mask lenses",
               "eye lenses": "mask lenses", "person": "human", "human body": "human", "body": "human", "man": "human",
               "person's body": "human", "reactor": "arc reactor", "arc": "arc reactor", "iron man reactor": "arc reactor",
               "space ship": "rocket", "spaceship": "rocket", "rocket ship": "rocket", "saturn": "planet", "globe": "planet",
               "dna strand": "dna", "double helix": "dna", "dna helix": "dna", "quadcopter": "drone", "bot": "robot", "droid": "robot"}
# whole sets, ready made: (what it's called, which model, or what the AI should sculpt)
SETS = {"spider man": ("Spider-Man", [("Homemade suit", "homemade suit", "Suits"), ("Amazing suit", "spider man", "Suits"), ("Symbiote suit", "symbiote suit", "Suits"), ("Iron Spider", "iron spider", "Suits"),
                                      ("Web shooter", "web shooter", "Accessories"), ("Mask lenses", "mask lenses", "Accessories"),
                                      ("The spider", "spider", "Accessories")])}
_made: dict[str, list] = {}  # built already, since JARVIS started

# ---------------------------------------------------------------- real models from Sketchfab
# Search works for anyone; downloading needs a free Sketchfab account's API token in .env as SKETCHFAB_TOKEN.
# Models are kept on this computer only (many are free for personal use but not for sharing).
token = lambda: ""  # noqa: E731 - jarvis.py plugs in the setting
ONLINE = {"homemade suit": "spider-man homemade suit", "spider man": "amazing spider-man suit", "symbiote suit": "symbiote spider-man",
          "iron spider": "iron spider suit", "web shooter": "spider-man web shooter"}
SKETCHFAB = "https://api.sketchfab.com/v3"


def _sketchfab(url: str, key: str = "") -> dict:
    headers = {"User-Agent": "JARVIS-assistant/1.0", "Accept": "application/json", **({"Authorization": f"Token {key}"} if key else {})}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as response:  # noqa: S310 - fixed https host
        return json.loads(response.read(4_000_000))


PEOPLE = re.compile(r"\b(?:suit|man|woman|spider|hero|person|people|guy|girl|boy|character|knight|soldier|robot|astronaut|"
                    r"wizard|ninja|warrior|player|iron|venom|batman|superman|hulk|thor|captain|figure)\b")


_read: dict = {}  # downloaded models already read, since JARVIS started
_packs: dict = {}  # and already packed for the screen
_skins: dict = {}  # id(triangles) -> their painted detail: {uv, tex, images}


def _is_person(what: str) -> bool:
    what = what.lower()
    return bool(PEOPLE.search(what)) and not re.search(r"shooter|lens|mask|helmet|gauntlet|glove|shield|logo", what)


def _fit(tris: list, height: float = 110.0) -> list:
    every = [v for t in tris for v in t]
    low = [min(v[i] for v in every) for i in range(3)]
    high = [max(v[i] for v in every) for i in range(3)]
    grow = height / max(1e-9, high[2] - low[2])
    mid = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]
    return [tuple(tuple((v[i] - mid[i]) * grow for i in range(3)) for v in t) for t in tris]


def _upright(tris: list) -> list:
    """The longest direction becomes the height, with the head at the top (a head has more detail than feet do)."""
    every = [v for t in tris for v in t]
    span = [max(v[i] for v in every) - min(v[i] for v in every) for i in range(3)]
    up = 2 if span[2] >= max(span) * 0.75 else span.index(max(span))  # only lying-down ones are stood up
    if up == 0:
        tris = [tuple((v[2], v[1], v[0]) for v in t) for t in tris]
    elif up == 1:
        tris = [tuple((v[0], v[2], v[1]) for v in t) for t in tris]
    every = [v for t in tris for v in t]
    low, high = min(v[2] for v in every), max(v[2] for v in every)
    if sum(v[2] for v in every) / len(every) < (low + high) / 2:
        tris = [tuple((-v[0], v[1], -v[2]) for v in t) for t in tris]
    return _fit(tris)  # models are made facing forward: no turning


def _arms_down(tris: list, drop: float = 55.0) -> list:
    """Arms held straight out (a T-pose) are lowered from the shoulders, like the suits in the video."""
    every = [v for t in tris for v in t]
    height = max(v[2] for v in every)
    reach = max(abs(v[0]) for v in every)
    if reach < height * 0.33:
        return tris  # arms are already down
    arm = [v for v in every if abs(v[0]) > reach * 0.7]
    high = sorted(v[2] for v in arm)[len(arm) // 2]
    joint = max(reach * 0.22, height * 0.1)
    angle = math.radians(drop)

    def lower(v):
        x, y, z = v
        out = abs(x) - joint
        if out <= 0 or abs(z - high) > height * 0.12:
            return v
        bend = angle * min(1.0, out / (height * 0.06))
        side = 1 if x > 0 else -1
        c, s = math.cos(bend), math.sin(bend)
        return side * (joint + out * c + (z - high) * s), y, high - out * s + (z - high) * c

    return _fit([tuple(lower(v) for v in t) for t in tris])


def _posed(tris: list, what: str) -> list:
    return _upright(tris) if _is_person(what) else tris  # exactly as the artist posed it


def _looks_right(tris: list, person: bool) -> bool:
    every = [v for t in tris for v in t]
    span = sorted(max(v[i] for v in every) - min(v[i] for v in every) for i in range(3))
    if len(tris) < 200 or span[1] < span[2] * 0.08:  # a sliver, a pole or a flat card
        return False
    if not person:
        return True
    depth = max(v[1] for v in every) - min(v[1] for v in every)
    height = max(v[2] for v in every) - min(v[2] for v in every)
    return span[1] >= span[2] * 0.22 and len(tris) >= 3000 and depth < height * 0.6  # standing, not lying or flying


def online(what: str) -> tuple[list, str]:
    """The best downloadable match for what, as [(name, triangles)], or ([], why)."""
    key = token()
    if not key or pc_control.DRY_RUN:
        return [], ""
    folder = (memory.DIARY.parent if memory.DIARY else Path.home() / "JARVIS-Memory") / "models"
    kept = skills.load().get("online_models", {}).get(what.lower(), {})
    banned = set(skills.load().get("bad_models", []))
    if kept.get("uid") in banned:
        kept = {}
    if kept.get("uid") and (kept["uid"], what) in _read:
        return _read[(kept["uid"], what)], ""
    if kept.get("uid") and (folder / f"{kept['uid']}.glb").is_file():  # downloaded before: no need to ask Sketchfab again
        try:
            skin: dict = {}
            tris = _posed(glb.standing(glb.triangles(folder / f"{kept['uid']}.glb", extra=skin)), what)
            _skins[id(tris)] = skin
            if _looks_right(tris, _is_person(what)):
                done = [(what.title() + (f" by {kept['by']}" if kept.get("by") else ""), tris)]
                _read[(kept["uid"], what)] = done
                return done, ""
        except (OSError, ValueError, KeyError, IndexError, struct.error):
            pass
    person = _is_person(what)
    known = skills.load().get("online_models", {}).get(what.lower(), {})
    try:
        found = _sketchfab(f"{SKETCHFAB}/search?" + urllib.parse.urlencode(
            {"type": "models", "q": what, "downloadable": "true", "max_face_count": 300000, "count": 12}))
        picks = [(m["uid"], (m.get("user") or {}).get("displayName", "")) for m in found.get("results", [])
                 if not GROWN_UP.search(f"{m.get('name', '')} {' '.join(x.get('name', '') for x in m.get('tags', []))}".lower())
                 and int((m.get("archives") or {}).get("glb", {}).get("size") or 0) < 60_000_000]
        if known.get("uid"):
            picks.insert(0, (known["uid"], known.get("by", "")))
        picks = [p for p in picks if p[0] not in banned]
        if not picks:
            return [], f"I couldn't find a model of {what} online, {{you}}."
        for uid, author in list(dict.fromkeys(picks))[:4]:
            path = folder / f"{uid}.glb"
            try:
                if not path.is_file():
                    where = _sketchfab(f"{SKETCHFAB}/models/{uid}/download", key).get("glb", {})
                    if not str(where.get("url", "")).startswith("https://"):
                        continue
                    folder.mkdir(parents=True, exist_ok=True)
                    with urllib.request.urlopen(where["url"], timeout=90) as response:  # noqa: S310 - Sketchfab's own download address
                        path.write_bytes(response.read(80_000_000))
                skin = {}
                tris = _posed(glb.standing(glb.triangles(path, extra=skin)), what)
                _skins[id(tris)] = skin
            except (OSError, ValueError, KeyError, IndexError, struct.error) as err:
                pc_control._log(f"Sketchfab model {uid} for {what} wouldn't load: {err!r}")
                continue
            if person and not skin.get("images"):  # no markings painted on (no emblem, no eyes): try a better one
                pc_control._log(f"Sketchfab model {uid} for {what} has no markings, trying the next one")
                continue
            if not _looks_right(tris, person):
                pc_control._log(f"Sketchfab model {uid} for {what} looked wrong, trying the next one")
                continue
            data = skills.load()
            data["online_models"] = {**data.get("online_models", {}), what.lower(): {"uid": uid, "by": author}}
            skills.save(data)
            pc_control._log(f"Hologram of {what}: Sketchfab model {uid} by {author}")
            done = [(what.title() + (f" by {author}" if author else ""), tris)]
            _read[(uid, what)] = done
            return done, ""
    except urllib.error.HTTPError as err:
        pc_control._log(f"Sketchfab said {err.code} for {what}")
        return [], ("Your Sketchfab token isn't working, {you}. Check SKETCHFAB_TOKEN in the .env file." if err.code in (401, 403)
                    else "Sketchfab isn't answering right now, {you}.")
    except (OSError, ValueError) as err:
        pc_control._log(f"Sketchfab search for {what} failed: {err!r}")
    return [], f"I couldn't get a good model of {what}, {{you}}."


def _either(what: str, then) -> tuple[list, str]:
    """A real model if there's a token and one is found, otherwise the usual way."""
    if WEAPONS.search(what.lower()) or GROWN_UP.search(what.lower()):
        return [], "I won't pull that one up, {you}."
    parts, why = online(what)
    if parts:
        return parts, ""
    later, other = then()
    return later, other or why


# ---------------------------------------------------------------- building the ready-made ones, once
def _file(key: str) -> Path | None:
    if memory.DIARY is None or pc_control.DRY_RUN:
        return None
    here = Path(__file__).parent
    stamp = hashlib.sha1(b"".join((here / n).read_bytes() for n in ("sculpt.py", "sculptures.py", "sculptures_spider.py", "fbx.py"))).hexdigest()[:10]
    return memory.DIARY.parent / "holograms" / f"{key.replace(' ', '-')}-{stamp}.bin"


def ready(key: str) -> list:
    """A sculpture that's been built before, or []."""
    if key in _made:
        return _made[key]
    path = _file(key)
    if not path or not path.is_file():
        return []
    try:
        head, _, raw = path.read_bytes().partition(b"\n")
        numbers = array.array("f")
        numbers.frombytes(raw)
        parts, at = [], 0
        for name, count in json.loads(head):
            chunk = numbers[at:at + count * 9]
            at += count * 9
            parts.append((name, [((chunk[i], chunk[i + 1], chunk[i + 2]), (chunk[i + 3], chunk[i + 4], chunk[i + 5]),
                                  (chunk[i + 6], chunk[i + 7], chunk[i + 8])) for i in range(0, len(chunk), 9)]))
    except (OSError, ValueError, TypeError):
        return []
    _made[key] = parts
    return parts


def sculpted(key: str) -> list:
    parts = ready(key)
    if parts:
        return parts
    made = sculptures_spider.paint(key, MODELS[key]())
    forms = [p for p in made if isinstance(p, sculpt.Part)]
    parts = _made[key] = (sculpt.skin(forms, DETAIL.get(key, 128)) if forms else []) + [p for p in made if isinstance(p, tuple)]
    path = _file(key)
    if path:
        try:
            path.parent.mkdir(exist_ok=True)
            numbers = array.array("f", (c for _, mesh in parts for t in mesh for v in t for c in v))
            path.write_bytes(json.dumps([[n, len(m)] for n, m in parts]).encode() + b"\n" + numbers.tobytes())
        except OSError:
            pass
    return parts


# ---------------------------------------------------------------- anything else: the AI designs it
PROMPT = ('You are a master 3D sculptor. Design the thing asked for as a smooth model. Reply with only compact JSON, no other '
          'text: {"parts":[{"name":"Body","color":"#d83a2a","blend":2,"mirror":false,"shapes":[[...],[...]],"cuts":[[...]]}]}. Give '
          'every part the real colour of that piece (bright, as a hologram). Millimetres: x is left '
          'to right, y is front (negative) to back, z is up, the model stands on z 0, its middle is x 0 y 0, and it fits in 100 '
          'by 100 by 100. Shapes: ["ball",x,y,z,rx,ry,rz] a ball or stretched ball centred there; ["rod",x1,y1,z1,x2,y2,z2,r1,r2] '
          'a rounded bar from one point to another that can taper (a small r2 makes a point: horns, tails, claws, noses); '
          '["box",x,y,z,w,d,h,round] centred on x y with its bottom at z; ["ring",x,y,z,R,r,"z"] a doughnut around the x, y or '
          'z axis; ["slab",z0,z1,x1,y1,x2,y2,x3,y3] a flat lying outline pushed up from z0 to z1; ["fin",angle,thickness,'
          'out1,up1,out2,up2,out3,up3] a thin upright shape (wing, fin, sail, ear) pointing at angle degrees (0 is +x, 90 is back), '
          'its outline given as distance from the middle and height. Shapes in a part melt smoothly into each other ("blend" is how '
          'much, 0.5 crisp to 4 soft). "cuts" are shapes carved out (eyes, mouths, windows, grooves). "mirror":true also makes the '
          'matching other side (give legs, arms, wings, wheels, eyes with x above 0 only). Use 8 to 16 named parts and 40 to 90 '
          'shapes. Make it beautiful and instantly recognisable: true proportions, a lively pose, curved bodies and tails made from '
          'chains of tapering rods that meet end to end, and the little details people know it by. Every part must touch another. '
          'Keep it suitable for all ages. If it is a weapon, reply {"parts":[]}.')
LIST_PROMPT = ("Name exactly 3 different physical things strongly connected with the topic that would make good 3D models, most "
               "iconic first (for a character: their gear, vehicle, friends or foes; for a place or subject: its famous objects). "
               "Do not repeat the topic itself. One per line and nothing else: short name | what it looks like in under 25 words. "
               "Suitable for all ages, no weapons.")
WEAPONS = re.compile(r"\b(?:gun|guns|pistol|rifle|shotgun|firearm|revolver|knife|knives|dagger|bomb|grenade|explosive|silencer|"
                     r"suppressor|ammo|ammunition|bullet|bullets|ak ?-?47|glock|ar ?-?15|brass knuckles|switchblade)\b")
GROWN_UP = re.compile(r"\b(?:porn\w*|sex\w*|nude\w*|naked|nsfw|erotic\w*|hentai|gore|suicid\w*|self.?harm|cocaine|heroin|meth)\b")
SURPRISES = ["dragon", "castle", "sports car", "dinosaur", "octopus", "helicopter", "pirate ship", "elephant", "lighthouse", "race car"]
ask = None  # jarvis.py plugs in the brains: (instructions, what) -> one reply after another, best brain first
push = None  # and the way to put something on screen later
background = True
PHOTOS = False  # photo scans aren't in the video


def _numbers(values: list, low: float = -90.0, high: float = 150.0) -> list[float]:
    return [max(low, min(high, float(v))) for v in values]


def form(item: list, flip: bool = False):
    """One shape from the designer's list as a smooth form, or None if it doesn't make sense. flip: the mirrored side."""
    kind, rest, side = item[0], item[1:], -1.0 if flip else 1.0
    if kind == "ball":
        x, y, z, *r = _numbers(rest[:6])
        r = (r + r[-1:] * 3)[:3] if r else [4, 4, 4]
        return sculpt.ball((x * side, y, z), tuple(max(0.7, min(60.0, v)) for v in r))
    if kind == "rod":
        x1, y1, z1, x2, y2, z2, *r = _numbers(rest[:8])
        r1 = max(0.6, min(40.0, r[0] if r else 2.0))
        return sculpt.cone((x1 * side, y1, z1), (x2 * side, y2, z2), r1, max(0.45, min(40.0, r[1] if len(r) > 1 else r1)))
    if kind == "box":
        x, y, z, w, d, h, *extra = _numbers(rest[:7])
        size = (max(1.0, abs(w)), max(1.0, abs(d)), max(1.0, abs(h)))
        return sculpt.box((x * side, y, z + size[2] / 2), size, abs(extra[0]) if extra else min(size) * 0.2)
    if kind == "ring":
        x, y, z, big, small = _numbers(rest[:5])
        axis = str(rest[5]).lower() if len(rest) > 5 else "z"
        return sculpt.ring((x * side, y, z), max(1.0, min(60.0, abs(big))), max(0.6, min(15.0, abs(small))), axis if axis in "xyz" else "z")
    if kind == "slab":
        z0, z1 = sorted(_numbers(rest[:2]))
        flat = _numbers(rest[2:34])
        outline = [(flat[i] * side, flat[i + 1]) for i in range(0, len(flat) - 1, 2)]
        return sculpt.plate(outline, z0, max(z1, z0 + 1.2)) if len(outline) >= 3 else None
    if kind == "fin":
        angle = math.radians(float(rest[0]))
        flat = _numbers(rest[2:34])
        outline = list(zip(flat[::2], flat[1::2]))
        if len(outline) < 3:
            return None
        return sculpt.plate(outline, 0, 0, 0.5, upright=math.pi - angle if flip else angle, thick=max(1.2, min(12.0, float(rest[1]))))
    return None


def build(answer: str) -> list:
    """The designer's reply as [(part name, mesh)], sculpted and sized to sit nicely on the table. [] if it isn't usable."""
    found = re.search(r"\{.*\}", answer or "", re.S)
    if not found:
        return []
    try:
        listed = json.loads(found.group(0))["parts"]
    except (ValueError, KeyError, TypeError):  # cut off part way: keep the parts that arrived whole
        listed = []
        for piece in re.findall(r'\{\s*"name"(?:[^{}])*\}', found.group(0)):
            try:
                listed.append(json.loads(piece))
            except ValueError:
                continue
    if not isinstance(listed, list):
        return []
    parts, count = [], 0
    for part in listed[:20]:
        if not isinstance(part, dict) or not isinstance(part.get("shapes"), list):
            continue
        mirror = part.get("mirror") is True
        made: dict[str, list] = {"shapes": [], "cuts": []}
        for kind in made:
            for item in (part.get(kind) or [])[:40]:
                if count >= 130 or not isinstance(item, list) or len(item) < 5:
                    continue
                try:
                    both = [form(item), *([form(item, True)] if mirror else [])]
                except (TypeError, ValueError, IndexError, OverflowError):
                    continue
                made[kind] += [f for f in both if f]
                count += bool(both[0])
        if made["shapes"]:
            try:
                blend = max(0.3, min(5.0, float(part.get("blend", 1.8))))
            except (TypeError, ValueError):
                blend = 1.8
            name = re.sub(r"[^A-Za-z0-9 '-]", "", str(part.get("name") or "Part")).strip()[:24] or "Part"
            colour = str(part.get("color") or "")
            if re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
                name = f"{name}|{colour.lower()}"
            parts.append(sculpt.Part(f"{name}\t{len(parts)}", made["shapes"], blend, made["cuts"]))
    if count < 3:
        return []
    skinned = [(name.split("\t")[0], mesh) for name, mesh in sculpt.skin(parts, 112, 0.9)]
    every = [v for _, mesh in skinned for t in mesh for v in t]
    if not every:
        return []
    low, high = [min(v[i] for v in every) for i in range(3)], [max(v[i] for v in every) for i in range(3)]
    grow = 105 / max(1.0, *(high[i] - low[i] for i in range(3)))
    middle = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]
    return [(name, [tuple(tuple((p[i] - middle[i]) * grow for i in range(3)) for p in t) for t in mesh]) for name, mesh in skinned]


def lettered(words: str) -> list:
    """Words standing up in rounded 3D letters on a plinth."""
    words = re.sub(r"[^A-Z0-9 ]", "", words.upper())[:12].strip()
    if not words:
        return []
    parts, at = [], 0.0
    for number, letter in enumerate(words):
        rows = models3d.FONT.get(letter, "").split()
        if not rows:
            at += 10
            continue
        forms = []
        for row, bits in enumerate(rows):  # runs of lit squares, across and down, become rounded bars
            for found in re.finditer("1+", bits):
                forms.append(sculpt.box((at + (found.start() + found.end()) / 2 * 3, 0, 25 - row * 3), (len(found.group()) * 3 + .5, 7, 3.5), 1.3))
        for column in range(5):
            line = "".join(bits[column] for bits in rows)
            for found in re.finditer("11+", line):
                forms.append(sculpt.box((at + (column + .5) * 3, 0, 25 - (found.start() + found.end() - 1) / 2 * 3), (3.5, 7, len(found.group()) * 3 + .5), 1.3))
        parts.append(sculpt.Part(f"Letter {letter}\t{number}", forms, 0.8))
        at += 5 * 3 + 4
    wide = at - 4
    parts.append(sculpt.Part("Plinth", [sculpt.box((wide / 2, 0, 2.6), (wide + 12, 18, 5.4), 2.2)], 0.5))
    skinned = sculpt.skin(parts, min(190, 60 + 14 * len(words)), 0.6)
    return [(name.split("\t")[0], [tuple((x - wide / 2, y, z) for x, y, z in t) for t in mesh]) for name, mesh in skinned]


def _keep(what: str, answer: str) -> None:
    data = skills.load()
    kept = {k: v for k, v in data.get("holograms", {}).items() if k != what}
    kept[what] = answer[:14000]
    data["holograms"] = dict(list(kept.items())[-24:])
    skills.save(data)


def design(what: str, key: str | None = None) -> tuple[list, str]:
    """Ask one brain after another until a design comes out right. ([], why) if none does. key: what to remember it as."""
    key = (key or what).lower()
    kept = skills.load().get("holograms", {}).get(key)
    if kept:
        parts = build(kept)
        if parts:
            return parts, ""
    if WEAPONS.search(what.lower()):
        return [], "I don't design weapons, {you}."
    try:
        for answer in ask(PROMPT, f"Design this: {what}") if ask else ():
            parts = build(answer)
            if parts:
                _keep(key, re.search(r"\{.*\}", answer, re.S).group(0))
                return parts, ""
    except Exception as err:  # noqa: BLE001 - said out loud instead of crashing the background job
        if "per-day" in str(getattr(err, "detail", err)):
            return [], "I've used up today's free questions, {you}, so I can't design new things until they reset."
    return [], "I couldn't design that one just now, {you}. Try asking again, or say it a bit differently."


def ideas(topic: str) -> list[tuple[str, str]]:
    """A few other things worth projecting beside the topic: (name, what to sculpt)."""
    found = []
    try:
        for answer in ask(LIST_PROMPT, topic) if ask else ():
            for line in answer.splitlines():
                name, bar, looks = line.strip(" -*0123456789.)").partition("|")
                name = re.sub(r"[^A-Za-z0-9 '-]", "", name).strip()[:28]
                if bar and name and looks.strip() and name.lower() != topic.lower() and not WEAPONS.search(f"{name} {looks}".lower()):
                    found.append((name, f"{name} ({topic}): {looks.strip()[:160]}"))
            if found:
                break
    except Exception:  # noqa: BLE001 - the topic itself still shows
        pass
    return found[:3]


# ---------------------------------------------------------------- facts and pictures, from Wikipedia
def _fetch(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "JARVIS-assistant/1.0 (personal hobby project)", "Accept": "application/json"})
    for wait in (1.5, 4.0, 0.0):
        try:
            with urllib.request.urlopen(request, timeout=12) as response:  # noqa: S310 - fixed https addresses
                return json.loads(response.read(3_000_000))
        except urllib.error.HTTPError as err:
            if err.code != 429 or not wait:
                raise
            time.sleep(wait)  # asked to slow down
    return None


def _wiki(url: str):
    return skills._cached(f"holo:{url}", 3600, lambda: _fetch(url))


def _picture(url: str) -> str:
    url = f"https:{url}" if url.startswith("//") else url
    return url if re.match(r"https://(?:upload|thumb)\.wikimedia\.org/", url) else ""


def intel(topic: str) -> dict:
    """Title, a line about it, a few facts, pictures and related things. {} if Wikipedia has nothing."""
    ask_for = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "generator": "search", "gsrsearch": topic, "gsrlimit": 1,
         "prop": "extracts|pageimages|description", "exintro": 1, "explaintext": 1, "piprop": "thumbnail|name", "pithumbsize": 800,
         "pilicense": "any"})
    pages = ((_wiki(ask_for) or {}).get("query") or {}).get("pages") or {}
    page = next(iter(pages.values()), None)
    if not page or GROWN_UP.search(f"{page.get('title', '')} {page.get('description', '')}".lower()):
        return {}
    text = re.sub(r"\s*\([^()]*(?:\([^()]*\))?[^()]*\)", "", str(page.get("extract", "")))
    facts = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(text.split())) if 25 < len(s.strip()) < 260][:6]
    drawing = r"(?i)\.svg|logo|icon|symbol|flag|map|question|edit|signature|diagram|chart|wordmark|ambox|stub"
    main = _picture((page.get("thumbnail") or {}).get("source", ""))
    if re.search(drawing, str(page.get("pageimage", ""))):
        main = ""
    shots = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "titles": page["title"], "generator": "images", "gimlimit": 50, "prop": "imageinfo",
         "iiprop": "url|mime|size", "iiurlwidth": 700})
    words = [w for w in re.findall(r"[a-z]{3,}", page["title"].lower())]
    found = []
    for item in (((_wiki(shots) or {}).get("query") or {}).get("pages") or {}).values():
        info = (item.get("imageinfo") or [{}])[0]
        name = str(item.get("title", ""))[5:]
        if info.get("mime") in ("image/jpeg", "image/png") and int(info.get("width") or 0) >= 320 and not re.search(drawing, name):
            found.append((-sum(w.rstrip("s") in name.lower() for w in words), name, _picture(info.get("thumburl") or info.get("url", ""))))
    pictures = [p for p in [main, *(url for _, _, url in sorted(found))] if p]
    near = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"morelike:{page['title']}", "gsrlimit": 8,
         "prop": "description"})
    others = sorted((((_wiki(near) or {}).get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))
    related = [p["title"] for p in others if not GROWN_UP.search(f"{p.get('title', '')} {p.get('description', '')}".lower())]
    pictures = list(dict.fromkeys(pictures))
    return {"title": page["title"], "about": str(page.get("description", ""))[:90], "facts": facts, "photo": pictures[0] if pictures else "",
            "pictures": pictures[:6], "related": [r for r in related if not r.startswith("List of")][:7]}


# ---------------------------------------------------------------- the row of holograms
_lock = threading.RLock()
_shelf: dict = {}  # id, title, items, at, info
_count = [0]


def _packed(meshes: list, names: list) -> dict:
    """Every corner once, as compact binary, plus which part each belongs to."""
    points, index, owner = array.array("f"), array.array("I"), bytearray()
    coords, which, images = array.array("f"), bytearray(), []
    for number, mesh in enumerate(meshes[:48]):
        seen: dict = {}
        skin = _skins.get(id(mesh))
        base = len(images)
        if skin:
            images += [f"data:{mime};base64,{base64.b64encode(raw).decode()}" for mime, raw in skin["images"] if raw]
        for n, triangle in enumerate(mesh):
            for k, corner in enumerate(triangle):
                uv, slot = (skin["uv"][n][k], skin["tex"][n]) if skin else ((0, 0), -1)
                slot = base + slot if slot >= 0 and base + slot < 4 else 255
                key = (corner, uv, slot)
                at = seen.get(key)
                if at is None:
                    at = seen[key] = len(owner)
                    points.extend(corner)
                    owner.append(number)
                    coords.extend(uv)
                    which.append(slot)
                index.append(at)
    text = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
    colours, plain = [], []
    for name in names[:48]:
        bits = str(name).split("|")
        plain.append(bits[0])
        if len(bits) > 1 and re.fullmatch(r"#[0-9a-f]{6}", bits[1]):
            colours.append([int(bits[1][i:i + 2], 16) for i in (1, 3, 5)] + [{"w": 1, "h": 2}.get(bits[2] if len(bits) > 2 else "", 0)])
        else:
            colours.append([0, 0, 0, -1])  # the usual hologram blue
    painted = {"uv": text(coords.tobytes()), "tid": text(bytes(which)), "images": images[:4]} if images else {}
    return {**painted, "pos": text(points.tobytes()), "idx": text(index.tobytes()), "pid": text(bytes(owner)), "names": plain, "colors": colours,
            "size": models3d.sizes([t for m in meshes for t in m])}


def panel(confirm: bool = False) -> dict:
    with _lock:
        items = [{"label": i["label"], "loading": not i["parts"] and not i.get("photo"), "rev": i["rev"], "photo": i.get("photo", ""),
                  "group": i.get("group", ""), "names": i["packed"].get("names", []), "size": i["packed"].get("size", [0, 0, 0]),
                  "shape": f"/api/holo/{_shelf['id']}/{n}/{i['rev']}" if i["parts"] else ""} for n, i in enumerate(_shelf["items"])]
        return {"type": "holo", "id": _shelf["id"], "title": _shelf["title"], "at": _shelf["at"], "items": items,
                "info": _shelf["info"], "chip": _shelf.get("chip") or _shelf["title"], "machines": _shelf.get("machines") or [], "confirm": confirm}


def shape(shelf: int, number: int) -> dict | None:
    """One model's shape for the screen."""
    with _lock:
        if _shelf.get("id") != shelf or not 0 <= number < len(_shelf["items"]):
            return None
        return _shelf["items"][number]["packed"] or None


def _fill(item: dict, parts: list) -> None:
    item["parts"] = parts
    item["rev"] += 1
    if id(parts) not in _packs:  # packed once per model, then reused
        _packs[id(parts)] = (parts, _packed([m for _, m in parts], [n for n, _ in parts]))
    item["packed"] = _packs[id(parts)][1]


def _scan(label: str) -> dict:
    """A stand waiting for a photo to be scanned onto it."""
    return {"label": label, "parts": [], "packed": {}, "rev": 0, "photo": "", "scan": True}


def _photo(mine: int, item: dict, url: str) -> None:
    """Put the photo on its stand, or take the stand away if there isn't one."""
    with _lock:
        if _shelf.get("id") != mine or item not in _shelf["items"]:
            return
        if url:
            item["photo"], item["rev"] = url, item["rev"] + 1
            return
        current = _shelf["items"][_shelf["at"]]
        if len(_shelf["items"]) > 1:
            _shelf["items"].remove(item)
            _shelf["at"] = _shelf["items"].index(current) if current in _shelf["items"] else 0
            _on_desk()


def _on_desk() -> None:
    """The one in the middle is the one that "print it" and "make it bigger" mean."""
    item = _shelf["items"][_shelf["at"]]
    if not item["parts"]:
        models3d._model = None
        return
    models3d._model = {"name": item["label"], "holo": True, "shelf": _shelf["id"], "item": item, "sel": 0,
                       "parts": [{"mesh": mesh, "label": name, "at": [0.0, 0.0, 0.0], "s": [1.0, 1.0, 1.0]} for name, mesh in item["parts"]]}
    models3d.touch()


def _pack_model(model: dict, meshes: list, confirm: bool) -> dict:
    """The workshop asks for the screen's picture after a change (bigger, a new part) or before printing."""
    with _lock:
        item = model.get("item")
        if _shelf and item in _shelf.get("items", []):
            fresh = _packed(meshes, [p.get("label") or f"Part {n + 1}" for n, p in enumerate(model["parts"])])
            if fresh["pos"] != item["packed"].get("pos"):
                item["packed"], item["rev"] = fresh, item["rev"] + 1
            return panel(confirm)
    return {"type": "close", "kind": "holo"}


models3d.packer = _pack_model


def step(by: int) -> dict:
    """Next or previous, staying in the same tab."""
    group = _shelf["items"][_shelf["at"]].get("group", "")
    row = [n for n, i in enumerate(_shelf["items"]) if i.get("group", "") == group]
    return select(row[(row.index(_shelf["at"]) + by) % len(row)])


def select(number: int) -> dict:
    with _lock:
        _shelf["at"] = number % len(_shelf["items"])
        _shelf.pop("machines", None)
        _on_desk()
        return _shelf["items"][_shelf["at"]]


def _pick(number: int) -> None:
    """A swipe or a tap on the screen."""
    with _lock:
        if _shelf:
            select(number)


models3d.picker = _pick


def _tell(words: str = "", full: bool = True) -> None:
    if push:
        push({"reply": words, "panel": panel() if full else {"type": "close", "kind": "holo"}})


def _build(mine: int, jobs: list, announce: bool) -> None:
    """Make the missing models, a few at a time, putting each on its ring as it arrives."""
    def one(job: tuple) -> None:
        item, make = job
        try:
            parts, why = make()
        except Exception as err:  # noqa: BLE001 - one bad design mustn't stop the rest
            pc_control._log(f"Hologram failed: {err!r}")
            parts, why = [], "I couldn't build that one, {you}."
        with _lock:
            if _shelf.get("id") != mine:
                return  # you've asked for something else since
            if parts:
                first = not any(i["parts"] for i in _shelf["items"])
                _fill(item, parts)
                if _shelf["items"][_shelf["at"]] is item:
                    _on_desk()
                _tell(f"Here's your {item['label']}, {{you}}." if announce and first else "")
                return
            current = _shelf["items"][_shelf["at"]]
            _shelf["items"].remove(item)
            if not _shelf["items"]:
                _shelf.clear()
                if push:
                    push({"reply": why, "panel": {"type": "close", "kind": "holo"}})
                return
            _shelf["at"] = _shelf["items"].index(current) if current in _shelf["items"] else 0
            _on_desk()
            _tell(why if "free questions" in why else "")

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, jobs))


def _start(job, *args) -> None:
    if background:
        threading.Thread(target=job, args=args, daemon=True).start()
    else:
        job(*args)


def _maker(label: str, what: str, topic: str = ""):
    """(parts if they're ready this instant, otherwise how to make them)."""
    key = OTHER_NAMES.get(what, what)
    key = key if key in MODELS else key.removesuffix("s")
    real = bool(token())
    if real and key in ONLINE:  # remember what to search for, so a bad one can be swapped
        return [], lambda: _either(ONLINE[key], lambda: (sculpted(key), ""))
    if key in MODELS:
        parts = ready(key)
        return parts, None if parts else (lambda: (sculpted(key), ""))
    if key in models3d.SHAPES:
        return [(key.capitalize(), models3d.SHAPES[key]())], None
    if real:
        return [], lambda: _either(what, lambda: design(what, f"{topic}: {label}" if topic else label))
    return [], lambda: design(what, f"{topic}: {label}" if topic else label)


def _open(title: str, wanted: list, topic: str = "") -> list:
    """A new row: wanted is [(label, what)]. Returns the models still to be made."""
    with _lock:
        _count[0] += 1
        jobs = []
        _shelf.clear()
        _shelf.update(id=_count[0], title=title, items=[], at=0, info=None)
        for label, what, *group in wanted:
            parts, make = _maker(label, what, topic)
            item = {"label": label, "parts": [], "packed": {}, "rev": 0, "group": group[0] if group else ""}
            _shelf["items"].append(item)
            if parts:
                _fill(item, parts)
            elif make:
                jobs.append((item, make))
        _on_desk()
        return jobs


def show(what: str) -> dict | str:
    """One thing on the table."""
    what = re.sub(r"^(?:a |an |the |my )", "", what.strip())
    if what in ("anything", "something", "something cool", "something random", "anything you want", "whatever", "surprise me"):
        what = random.choice(SURPRISES)
    spelled = re.fullmatch(r"(?:(?:the )?(?:word|words|text|letters)|name) (?P<words>.{1,30})|(?P<mine>name)", what)
    if spelled:
        words = spelled.group("words") or str(skills.load().get("profile", {}).get("name") or "")
        parts = lettered(words)
        if not parts:
            return "Tell me what to spell, {you}. Say: hologram of the word Jarvis."
        _open(words.title(), [(words.title(), "cube")])
        with _lock:
            _fill(_shelf["items"][0], parts)
            _on_desk()
        return {"reply": "Spelling it out, {you}. Say print it if you like it.", "panel": panel(), "effect": "scan"}
    key = OTHER_NAMES.get(what, what)
    key = key if key in MODELS else key.removesuffix("s")
    if WEAPONS.search(what.lower()) or GROWN_UP.search(what.lower()):
        return "I don't design weapons, {you}. Pick something else and I'll project it." if WEAPONS.search(what.lower()) else "I won't pull that one up, {you}."
    known = key in MODELS or key in models3d.SHAPES or what in skills.load().get("holograms", {})
    if not known and not token():
        if WEAPONS.search(what):
            return "I don't design weapons, {you}. Pick something else and I'll project it."
        if (not ask) or len(what) > 60:
            return "I can't design new things right now, {you}. Try Spider-Man, a spider, a human, an arc reactor, a rocket, a drone or a robot."
    label = TITLES.get(key, key.capitalize()) if key in MODELS else what[:30].capitalize()
    jobs = _open("Spider-Man" if key == "spider man" else label, [(label, key if known and key in MODELS else what)])
    if PHOTOS and key not in MODELS and key not in models3d.SHAPES and background:
        with _lock:
            scan = _scan(f"{label} scan")
            _shelf["items"].insert(0, scan)
            _shelf["at"] = 0
            _on_desk()
        mine = _shelf["id"]

        def look() -> None:
            _photo(mine, scan, intel(what).get("photo", ""))
            with _lock:
                if _shelf.get("id") == mine:
                    _tell()

        _start(look)
    if jobs:
        _start(_build, _shelf["id"], jobs, True)
    with _lock:
        if not _shelf:
            return "I couldn't build that one, {you}."
        ready_now = bool(_shelf["items"][-1]["parts"])
        words = (f"Projecting the {label}, {{you}}." if ready_now else
                 f"{'Sculpting' if key in MODELS else 'Designing'} {'the' if key in MODELS else 'your'} {label.lower()}, {{you}}. Give me a few seconds.")
        return {"reply": words, "panel": panel(), "effect": "scan"}


def everything(topic: str) -> dict | str:
    """Facts, pictures and a row of holograms about one subject."""
    topic = re.sub(r"^(?:a |an |the )", "", topic.strip())
    if GROWN_UP.search(topic):
        return "I won't pull that one up, {you}."
    key = OTHER_NAMES.get(topic, topic.replace("-", " "))
    if key in SETS:
        title, wanted = SETS[key]
        search = title
    else:
        title = search = topic[:40].title()
        wanted = [(title, topic)]
    jobs = _open(title, wanted, topic=title)
    mine = _shelf["id"]
    scan = None
    with _lock:
        if key in SETS:
            _shelf["chip"] = "Suits"
            select(1)  # one on each side of the middle ring
        elif PHOTOS:
            scan = _scan(title)
            _shelf["items"][0]["label"] = f"{title} model"
            _shelf["items"].insert(0, scan)
            _shelf["at"] = 0
            _on_desk()

    def facts() -> None:
        try:
            found = intel(search)
        except Exception as err:  # noqa: BLE001 - the models still show
            pc_control._log(f"No facts for {search}: {err!r}")
            found = {}
        _photo(mine, scan, found.get("photo", ""))
        with _lock:
            if _shelf.get("id") != mine:
                return
            if not found:
                _tell()
                return
            _shelf["info"] = found
            _tell(" ".join(found["facts"][:2]) or f"Here's what I found on {title}, {{you}}.")

    def models() -> None:
        _build(mine, jobs, False)
        if key not in SETS:  # a few related things, designed one set at a time
            more = ideas(title)
            with _lock:
                if _shelf.get("id") != mine or not more:
                    return
                added = []
                for name, looks in more:
                    item = {"label": name, "parts": [], "packed": {}, "rev": 0}
                    _shelf["items"].append(item)
                    added.append((item, lambda looks=looks, name=name: design(looks, f"{title}: {name}")))
                _tell()
            _build(mine, added, False)

    _start(facts)
    _start(models)
    with _lock:
        if not _shelf:
            return f"I couldn't pull up {title}, {{you}}."
        return {"reply": f"Pulling up everything on {title}, {{you}}.", "panel": {**panel(), "intro": True}, "effect": "scan"}


# ---------------------------------------------------------------- choosing a machine, like in the video
CHOOSE = (r"(?:(?:let'?s |lets )?(?:3d )?print(?: (?:it|this|that|the [a-z ]{2,24}))?(?: out)?|send (?:it|that|this) to (?:a|the|my|one of the) "
          r"(?:machines?|printers?)|(?:(?:we|you|i) )?(?:just )?(?:can )?select (?:one of |a |the )?(?:the )?(?:machines?|ma[a-z]*ines?|printers?)|"
          r"(?:show(?: me)?|open|pull up|bring up) (?:the )?(?:machines|printers)(?: available)?|(?:what )?(?:machines|printers) "
          r"(?:are )?(?:available|do (?:we|i) have))")


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def choose() -> dict:
    with _lock:
        if _shelf["items"][_shelf["at"]].get("scan"):
            return {"reply": "That one's a photo scan, {you}. Say next and pick a model to print."}
        if not _shelf["items"][_shelf["at"]]["parts"]:
            return {"reply": "That one's still being designed, {you}. Give me a moment."}
        _on_desk()
        names = [m["name"] for m in models3d.machines()]
        _shelf["machines"] = names
        listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        return {"reply": f"Machines available: {listed}. Which one, {{you}}?", "panel": panel(), "effect": "ask"}


def machine(said: str) -> dict | None:
    """The answer while the machines are on screen."""
    names = _shelf.get("machines") or []
    if re.fullmatch(r"cancel(?: (?:it|that|printing))?|never ?mind|no|nope|stop|not (?:yet|now)|no(?: no)+|don'?t print(?: it)?", said):
        _shelf.pop("machines", None)
        return {"reply": "Not printing, {you}. It stays on the table.", "panel": panel()}
    pick = None
    if re.fullmatch(r"yes|yeah|yep|do it|go(?: ahead)?|that one|print(?: it)?|(?:use )?the first(?: one)?|first one", said):
        pick = names[0]
    elif re.fullmatch(r"(?:use )?the (?:second|last|other)(?: one)?|second one|last one", said):
        pick = names[-1] if "last" in said else names[min(1, len(names) - 1)]
    elif re.search(r"\bsave\b|\bfile\b", said):
        pick = next((n for n in names if n.startswith("Save")), None)
    else:
        wanted = (re.search(r"\b(?:use|using|pick|choose|select|send (?:it )?to|print (?:it )?(?:on|with)) (?:my |the |a )?(?P<m>[a-z0-9' -]{3,30})$", said)
                  or re.fullmatch(r"(?:my |the |a )?(?P<m>[a-z0-9' -]{3,24})", said))
        if wanted:
            asked = _plain(wanted.group("m"))
            asked = "preform" if re.search(r"form ?(?:4|labs|3|four)", wanted.group("m")) else "flash" if "flash" in asked else asked
            pick = next((n for n in names if asked and (asked in _plain(n) or _plain(n) in asked)), None)
            if not pick and re.search(r"\b(?:use|using|form|printer|machine)\b", said):
                return {"reply": f"I don't see a {wanted.group('m')} on this computer, {{you}}. I've got {' and '.join(names)}. Which one?",
                        "panel": panel(), "effect": "ask"}
    if not pick:
        return None
    done = models3d.send_to_printer(pick)
    _shelf.pop("machines", None)
    return {**done, "panel": {**panel(), "sent": pick}}


def swap() -> dict | str:
    """Never use the model on the middle ring again, and fetch the next best one."""
    with _lock:
        item = _shelf["items"][_shelf["at"]]
        query = next((q for key, q in ONLINE.items() if TITLES.get(key) == item["label"]), item.get("query"))
        data = skills.load()
        uid = data.get("online_models", {}).get(str(query).lower(), {}).get("uid")
        if not query or not uid:
            return "That one isn't a downloaded model, {you}, so there's no other version to swap in."
        data["bad_models"] = [*data.get("bad_models", []), uid][-200:]
        data["online_models"].pop(str(query).lower(), None)
        skills.save(data)
        _read.pop((uid, query), None)
        item["parts"], item["packed"], item["rev"] = [], {}, item["rev"] + 1
        mine = _shelf["id"]
    _start(_build, mine, [(item, lambda: online(query))], False)
    return {"reply": "Swapping it for a different model, {you}.", "panel": panel()}


def showing() -> bool:
    return bool(_shelf) and time.time() - models3d._touched < 1800


CONTROLS = (
    ("explode", r"(?:take|pull|break) (?:it|that|the (?:model|hologram|suit)) apart|explode (?:it|that|the (?:model|hologram|view))|exploded view|"
                r"show me the (?:parts|pieces)", "Taking it apart, {you}."),
    ("join", r"put (?:it|that|the (?:model|hologram|parts|suit)) (?:back )?together|(?:re)?assemble(?: it| that)?|close it (?:back )?up", "Reassembling, {you}."),
    ("spin", r"spin(?: it| the (?:model|hologram))?|rotate(?: it| the (?:model|hologram))?|start (?:spinning|rotating)", "Spinning, {you}."),
    ("still", r"(?:stop|quit) (?:spinning|rotating)(?: it)?|hold it still|freeze(?: it)?", "Holding still, {you}."),
    ("in", r"zoom in|(?:come|move|bring it) closer|enhance", "Zooming in, {you}."),
    ("out", r"zoom out|(?:move|pull) (?:it )?(?:back|further away)", "Zooming out, {you}."),
)
EVERYTHING = re.compile(
    r"(?:(?:can you )?(?:pull up|show(?: me)?|bring up|display|project|give me|open|load|tell me|get me|find me)(?: me)? )?"
    r"(?:(?:literally )?(?:anything|everything|all)(?: (?:the )?(?:you (?:know|have|got)|stuff|info(?:rmation)?|things))?(?: you (?:know|have|got|can(?: find)?))?"
    r" (?:about|on|of|for)) (?P<topic>.+)|(?:pull up|bring up|display|project) (?P<topic2>.+?) (?:stuff|files?|everything)")


def handle(text: str) -> dict | str | None:
    done = _handle(text)
    if isinstance(done, dict) and (done.get("panel") or {}).get("type") == "holo":
        done["panel"]["asked"] = True
    return done


def _handle(text: str) -> dict | str | None:
    said = skills.clean(text)
    spell = re.search(r"(?i)\bholo(?:gram)? (?:of )?(?:the )?(?:word|words|text|name) +([a-z0-9 ]{1,30}?)[ .!?]*$", text)
    if spell:  # taken from the words as said, so spelling "Jarvis" isn't mistaken for calling him
        return show(f"word {spell.group(1).lower()}")
    found = EVERYTHING.fullmatch(said)
    if found:
        topic = found.group("topic") or found.group("topic2")
        if re.fullmatch(r"(?:me|us|myself|my .*|that|this|it|today|tomorrow|the weather.*)", topic):
            return None  # about you, or about the last thing said: memory and the brain handle those
        return everything(topic)
    found = (re.fullmatch(r"(?:(?:can you )?(?:show|give|make|project|create|build|generate|display|pull up|bring up|load|open|run)(?: me)? )?"
                          r"(?:a |an |the )?(?:3d )?holo(?:gram|graphic (?:model|view))(?: model)? (?:of )?(?P<what>(?!viewer|table|desk|mode|workshop|projector|off$|on$).+)", said)
             or re.fullmatch(r"(?:show|give|make|project|create|display|pull up|bring up|load)(?: me)? (?:a |an |the )?(?P<what2>.+?) "
                             r"(?:as a )?hologram|(?:project|holograph) (?:a |an |the )?(?P<what3>(?:" + "|".join(sorted([*MODELS, *OTHER_NAMES], key=len, reverse=True)) + r"))", said))
    if found:
        what = next((v for v in found.groupdict().values() if v), None)
        return show(what) if what else None
    if re.fullmatch(r"(?:(?:open|show(?: me)?|start|pull up|bring up|launch) )?(?:the |a |your )?hologram(?: (?:viewer|table|mode|projector))?|"
                    r"hologram", said):
        return everything("spider man")
    shut = r"(?:close|hide|turn off|stop|exit|dismiss|shut off|clear)(?: the| that| your| all)? holo(?:gram)?s?(?: viewer| table)?|hologram off"
    if not showing() and not re.fullmatch(shut, said):
        return None
    with _lock:
        if _shelf.get("machines"):
            done = machine(said)
            if done:
                return done
        if re.fullmatch(CHOOSE, said):
            return choose()
        if re.fullmatch(r"(?:(?:ok )?there we go|that'?s (?:the one|it|perfect)|perfect|yes that(?:'s the)? one|got it)", said):
            return {"reply": f"{_shelf['items'][_shelf['at']]['label']}. Say the word, {{you}}."}
    if re.fullmatch(r"(?:close|hide|turn off|stop|exit|dismiss|shut off|clear)(?: the| that| your| all)? (?:holo(?:gram)?s?|everything|all that)(?: viewer| table)?|hologram off|close it", said):
        with _lock:
            _shelf.clear()
        models3d._model = None
        return {"reply": "Hologram off, {you}.", "panel": {"type": "close", "kind": "holo"}}
    step = (1 if re.fullmatch(r"next(?: one)?|swipe (?:left|forward)|(?:go |move )?right|no(?: no)+|not that(?: one)?", said) else
            -1 if re.fullmatch(r"previous(?: one)?|go back|(?:the )?last one|back one|swipe (?:right|back)|(?:go |move )?left", said) else 0)
    with _lock:
        if step and len(_shelf["items"]) > 1:
            item = globals()["step"](step)
            return {"reply": f"{item['label']}.", "panel": panel()}
        tab = re.fullmatch(r"(?:(?:show(?: me)?|open|go to|switch to|pull up|let'?s see)(?: the)? )?(?P<g>[a-z]+?)(?: tab)?", said)
        if tab:
            for number, item in enumerate(_shelf["items"]):
                if item.get("group") and item["group"].lower().rstrip("s") == tab.group("g").rstrip("s"):
                    select(number)
                    return {"reply": f"{item['group']}.", "panel": panel()}
        wanted = re.fullmatch(r"(?:(?:let'?s |lets )?(?:start|begin) with|show(?: me)?|select|open|go to|pull up|display|pick|choose|grab|"
                              r"(?:let'?s|lets) (?:see|look at))(?: the| that| my)? (?P<label>.+)", said)
        if wanted:
            name = wanted.group("label").replace("-", " ")
            for number, item in enumerate(_shelf["items"]):
                label = item["label"].lower().replace("-", " ")
                if name in (label, label.removeprefix("the ")) or (len(name) >= 4 and name in label):
                    select(number)
                    return {"reply": f"{item['label']}.", "panel": panel()}
    if re.fullmatch(r"(?:try |get |show me |find )?(?:a |another |a different |a new |the next )(?:one|model|version)|(?:that(?:'s| is| one is| looks) )?"
                    r"(?:wrong|broken|bad|ugly|messed up)(?: (?:one|model))?|different (?:one|model)|swap (?:it|that)(?: out)?|replace (?:it|that)", said):
        return swap()
    for effect, pattern, reply in CONTROLS:
        if re.fullmatch(pattern, said):
            models3d.touch()
            return {"reply": reply, "effect": f"gram_{effect}"}
    return None


def warm() -> None:
    """Read the downloaded suits once at start-up, so they appear at once when asked for."""
    if not token():
        return
    for what in ONLINE.values():
        try:
            parts, _ = online(what)
            if parts:
                _packs[id(parts)] = (parts, _packed([m for _, m in parts], [n for n, _ in parts]))
        except Exception:  # noqa: BLE001 - warming up is only a head start
            pass
