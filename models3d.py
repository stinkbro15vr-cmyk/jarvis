"""The workshop: make a 3D model by voice, see it as a hologram, and send it to your 3D printer.

Models are built here and saved as STL files in Documents/JARVIS 3D. Printing opens the file in your
printer's own app (Bambu Studio, Cura, PrusaSlicer...), where you check it and press print: JARVIS
never drives the printer himself. Sizes are in millimetres, with z pointing up.
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
import subprocess
import time
from pathlib import Path

import pc_control
import skills

TAU = math.tau
FOLDER = Path.home() / "Documents" / "JARVIS 3D"
design = None  # jarvis.py supplies the AI designer: (what) -> reply text
packer = None  # hologram.py: how a hologram is sent to the screen
picker = None  # and which one in its row was chosen
Triangle = tuple


# ---------------------------------------------------------------- shapes

def box(x: float, y: float, z: float, w: float, d: float, h: float) -> list:
    """A box centred on x, y whose bottom is at z."""
    a, b, c, e = (x - w / 2, y - d / 2), (x + w / 2, y - d / 2), (x + w / 2, y + d / 2), (x - w / 2, y + d / 2)
    return prism([a, b, c, e], z, z + h)


def prism(outline: list, z0: float, z1: float) -> list:
    """Push a flat outline (anticlockwise, visible from its middle) up into a solid."""
    mx = sum(p[0] for p in outline) / len(outline)
    my = sum(p[1] for p in outline) / len(outline)
    out = []
    for i, (ax, ay) in enumerate(outline):
        bx, by = outline[(i + 1) % len(outline)]
        out += [((mx, my, z1), (ax, ay, z1), (bx, by, z1)), ((mx, my, z0), (bx, by, z0), (ax, ay, z0)),
                ((ax, ay, z0), (bx, by, z0), (bx, by, z1)), ((ax, ay, z0), (bx, by, z1), (ax, ay, z1))]
    return out


def revolve(profile: list, x: float = 0, y: float = 0, turns: int = 40) -> list:
    """Spin a closed (radius, height) outline around an upright line."""
    out = []
    for k in range(turns):
        a, b = TAU * k / turns, TAU * (k + 1) / turns
        for i, (r1, z1) in enumerate(profile):
            r2, z2 = profile[(i + 1) % len(profile)]
            p = (x + r1 * math.cos(a), y + r1 * math.sin(a), z1)
            q = (x + r1 * math.cos(b), y + r1 * math.sin(b), z1)
            s = (x + r2 * math.cos(b), y + r2 * math.sin(b), z2)
            t = (x + r2 * math.cos(a), y + r2 * math.sin(a), z2)
            if r1 > 1e-6:
                out.append((p, q, s))
            if r2 > 1e-6:
                out.append((p, s, t))
    return out


def cylinder(x, y, z, r, h, top=None, turns=40) -> list:
    return revolve([(0, z), (r, z), (r if top is None else top, z + h), (0, z + h)], x, y, turns)


def sphere(x, y, z, r, turns=28, rings=16) -> list:
    profile = [(r * math.sin(math.pi * i / rings), z - r * math.cos(math.pi * i / rings)) for i in range(rings + 1)]
    return revolve(profile, x, y, turns)


def torus(x, y, z, big, small, turns=40, around=16) -> list:
    profile = [(big + small * math.cos(TAU * i / around), z + small * math.sin(TAU * i / around)) for i in range(around)]
    return revolve(profile, x, y, turns)


def star_outline(points=5, outer=25.0, inner=11.0) -> list:
    return [((outer if i % 2 == 0 else inner) * math.cos(math.pi / 2 + i * math.pi / points),
             (outer if i % 2 == 0 else inner) * math.sin(math.pi / 2 + i * math.pi / points)) for i in range(points * 2)]


def heart_outline(size=25.0) -> list:
    out = []
    for i in range(80):
        t = -TAU * i / 80
        out.append((size * 16 * math.sin(t) ** 3 / 16,
                    size * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16))
    return out


def gear_outline(teeth=14, outer=25.0, inner=20.0) -> list:
    out = []
    for i in range(teeth):
        for part, radius in ((0, inner), (.2, outer), (.5, outer), (.7, inner)):
            a = TAU * (i + part) / teeth
            out.append((radius * math.cos(a), radius * math.sin(a)))
    return out


# 5 x 7 block letters
FONT = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", """
01110 10001 10001 11111 10001 10001 10001|11110 10001 10001 11110 10001 10001 11110|01110 10001 10000 10000 10000 10001 01110
11110 10001 10001 10001 10001 10001 11110|11111 10000 10000 11110 10000 10000 11111|11111 10000 10000 11110 10000 10000 10000
01110 10001 10000 10111 10001 10001 01110|10001 10001 10001 11111 10001 10001 10001|01110 00100 00100 00100 00100 00100 01110
00111 00010 00010 00010 00010 10010 01100|10001 10010 10100 11000 10100 10010 10001|10000 10000 10000 10000 10000 10000 11111
10001 11011 10101 10101 10001 10001 10001|10001 11001 10101 10011 10001 10001 10001|01110 10001 10001 10001 10001 10001 01110
11110 10001 10001 11110 10000 10000 10000|01110 10001 10001 10001 10101 10010 01101|11110 10001 10001 11110 10100 10010 10001
01111 10000 10000 01110 00001 00001 11110|11111 00100 00100 00100 00100 00100 00100|10001 10001 10001 10001 10001 10001 01110
10001 10001 10001 10001 10001 01010 00100|10001 10001 10001 10101 10101 10101 01010|10001 10001 01010 00100 01010 10001 10001
10001 10001 01010 00100 00100 00100 00100|11111 00001 00010 00100 01000 10000 11111|01110 10001 10011 10101 11001 10001 01110
00100 01100 00100 00100 00100 00100 01110|01110 10001 00001 00010 00100 01000 11111|11111 00010 00100 00010 00001 10001 01110
00010 00110 01010 10010 11111 00010 00010|11111 10000 11110 00001 00001 10001 01110|00110 01000 10000 11110 10001 10001 01110
11111 00001 00010 00100 01000 01000 01000|01110 10001 10001 01110 10001 10001 01110|01110 10001 10001 01111 00001 00010 01100
""".replace("\n", "|").strip("|").split("|")))


def letters(text: str, x: float, y: float, z: float, cell: float, high: float) -> tuple[list, float]:
    """Raised block letters starting at x, centred on y. Returns the mesh and its width."""
    out, at = [], x
    for letter in text:
        rows = FONT.get(letter, "").split()
        for row, bits in enumerate(rows):
            column = 0
            while column < 5:
                if bits[column] == "1":
                    run = column
                    while run < 5 and bits[run] == "1":
                        run += 1
                    out += box(at + (column + run) / 2 * cell, y + (3 - row) * cell, z, (run - column) * cell + .02, cell + .02, high)
                    column = run
                else:
                    column += 1
        at += cell * (6 if rows else 3)
    return out, at - x - cell


def tag(text: str, loop: bool) -> list:
    text = re.sub(r"[^A-Z0-9 ]", "", text.upper())[:14].strip() or "JARVIS"
    cell = 1.6
    mesh, width = letters(text, 0, 0, 3, cell, 1.6)
    plate_w, plate_d = width + 8, cell * 7 + 6
    mesh += box(width / 2, 0, 0, plate_w, plate_d, 3.01)
    if loop:
        mesh += torus(-6.5, 0, 1.5, 4.2, 1.5, 30, 12)
    return mesh


SHAPES = {
    "cube": lambda: box(0, 0, 0, 25, 25, 25),
    "box": lambda: box(0, 0, 0, 50, 35, 20),
    "cylinder": lambda: cylinder(0, 0, 0, 15, 35),
    "sphere": lambda: sphere(0, 0, 18, 18),
    "ball": lambda: sphere(0, 0, 18, 18),
    "cone": lambda: cylinder(0, 0, 0, 18, 35, 0),
    "pyramid": lambda: cylinder(0, 0, 0, 25, 30, 0, 4),
    "ring": lambda: torus(0, 0, 3, 11, 3),
    "donut": lambda: torus(0, 0, 8, 18, 8),
    "tube": lambda: revolve([(12, 0), (16, 0), (16, 30), (12, 30)]),
    "cup": lambda: revolve([(0, 0), (20, 0), (24, 50), (22, 50), (18.3, 3), (0, 3)]),
    "vase": lambda: revolve([(0, 0), (18, 0), (26, 18), (13, 48), (19, 62), (17, 62), (11, 48), (23.5, 19), (16.5, 3), (0, 3)]),
    "star": lambda: prism(star_outline(), 0, 6),
    "heart": lambda: prism(heart_outline(), 0, 8),
    "gear": lambda: prism(gear_outline(), 0, 7),
    "coin": lambda: cylinder(0, 0, 0, 18, 3) + prism(star_outline(5, 11, 5), 3, 4.5),
    "phone stand": lambda: box(0, 0, 0, 80, 75, 5) + box(0, 28, 5, 80, 8, 55) + box(0, -30, 5, 80, 6, 12) + box(0, 4, 5, 80, 6, 8),
    "rocket": lambda: cylinder(0, 0, 8, 11, 45) + cylinder(0, 0, 53, 11, 22, 0) + cylinder(0, 0, 0, 7, 8, 9)
    + box(14, 0, 0, 12, 3, 24) + box(-14, 0, 0, 12, 3, 24) + box(0, 14, 0, 3, 12, 24) + box(0, -14, 0, 3, 12, 24),
    "house": lambda: box(0, 0, 0, 40, 40, 28) + cylinder(0, 0, 28, 32, 22, 0, 4) + box(0, -20, 0, 9, 2, 16),
    "snowman": lambda: sphere(0, 0, 18, 18) + sphere(0, 0, 44, 13) + sphere(0, 0, 62, 9) + cylinder(0, 0, 69, 7, 8),
    "tree": lambda: cylinder(0, 0, 0, 5, 14) + cylinder(0, 0, 12, 22, 22, 4) + cylinder(0, 0, 28, 17, 20, 3) + cylinder(0, 0, 43, 12, 18, 0),
    "table": lambda: box(0, 0, 30, 60, 40, 4) + sum((box(sx * 26, sy * 16, 0, 5, 5, 30.01) for sx in (-1, 1) for sy in (-1, 1)), []),
}


def from_parts(answer: str) -> list:
    """Build what the AI designed, keeping only sensible shapes and sizes."""
    found = re.search(r"\{.*\}", answer or "", re.S)
    try:
        parts = json.loads(found.group(0))["parts"] if found else []
    except (json.JSONDecodeError, KeyError, TypeError):
        return []
    mesh: list = []
    for part in parts[:30] if isinstance(parts, list) else []:
        try:
            def size(key: str, low=0.8, high=150.0, other=None) -> float:
                return max(low, min(high, float(part.get(key, other))))

            def at(key: str) -> float:
                return max(-100.0, min(150.0, float(part.get(key, 0))))
            shape = part.get("shape")
            if shape == "box":
                mesh += box(at("x"), at("y"), at("z"), size("w"), size("d"), size("h"))
            elif shape == "cylinder":
                mesh += cylinder(at("x"), at("y"), at("z"), size("r", high=75), size("h"),
                                 max(0.0, min(75.0, float(part["top"]))) if "top" in part else None, 28)
            elif shape == "sphere":
                mesh += sphere(at("x"), at("y"), at("z"), size("r", high=60), 20, 12)
        except (TypeError, ValueError, AttributeError):
            continue
    if mesh:
        floor = min(v[2] for t in mesh for v in t)
        mesh = [tuple((x, y, z - floor) for x, y, z in t) for t in mesh]  # sit it on the print bed
    return mesh


# ---------------------------------------------------------------- the model on the desk

_model: dict | None = None  # {"name", "parts": [{"mesh", "at", "s"}], "sel"}
_history: list = []
_asked = 0.0  # when he asked "print it?"
_touched = 0.0  # when the model was last worked on


def _placed(part: dict) -> list:
    at, s = part["at"], part["s"]
    return [tuple(tuple(v[i] * s[i] + at[i] for i in range(3)) for v in t) for t in part["mesh"]]


def whole() -> list:
    return [t for part in _model["parts"] for t in _placed(part)]


def sizes(mesh: list) -> list[int]:
    return [round(max(v[i] for t in mesh for v in t) - min(v[i] for t in mesh for v in t)) for i in range(3)]


def _bounds(mesh: list) -> tuple[list, list]:
    return ([min(v[i] for t in mesh for v in t) for i in range(3)], [max(v[i] for t in mesh for v in t) for i in range(3)])


def panel(confirm: bool = False) -> dict:
    global _touched
    _touched = time.time()
    meshes = [_placed(p) for p in _model["parts"]]
    if _model.get("holo") and packer:  # the hologram table takes the whole detailed model
        return packer(_model, meshes, confirm)
    step = max(1, -(-sum(map(len, meshes)) // 2600))  # the screen can be a little coarser than the print
    drawn, groups = [], []
    for mesh in meshes:
        some = mesh[::step]
        groups.append(len(some))
        drawn += [[round(c, 1) for v in t for c in v] for t in some]
    return {"type": "model", "name": _model["name"], "tris": drawn, "groups": groups, "sel": _model["sel"],
            "size": sizes([t for m in meshes for t in m]), "confirm": confirm}


def show(name: str, mesh: list, reply: str) -> dict:
    """Put a new model on the desk."""
    global _model
    _remember()
    _model = {"name": name, "parts": [{"mesh": mesh, "at": [0.0, 0.0, 0.0], "s": [1.0, 1.0, 1.0]}], "sel": 0}
    return {"reply": reply, "panel": panel()}


def show_parts(name: str, parts: list, reply: str) -> dict:
    """A model made of named parts, shown on the hologram table."""
    global _model
    _remember()
    _model = {"name": name, "holo": True, "sel": 0,
              "parts": [{"mesh": mesh, "label": label, "at": [0.0, 0.0, 0.0], "s": [1.0, 1.0, 1.0]} for label, mesh in parts]}
    return {"reply": reply, "panel": panel()}


def touch() -> None:
    """The model is still being looked at."""
    global _touched
    _touched = time.time()


def _remember() -> None:
    if _model:
        _history.append({**_model, "parts": [{**p, "at": list(p["at"]), "s": list(p["s"])} for p in _model["parts"]]})
        del _history[:-30]


def undo() -> dict | str:
    global _model
    if not _history:
        return "There's nothing to undo, {you}."
    _model = _history.pop()
    return {"reply": "Undone, {you}.", "panel": panel()}


def scale(factor: float, axes=(True, True, True), one: bool = False) -> dict | str:
    """Resize the whole model, or just the selected part (about its own middle)."""
    if not _model:
        return "Make a model first, {you}. Say: make a 3D model of a star."
    parts = [_model["parts"][_model["sel"]]] if one else _model["parts"]
    _remember()
    for part in parts:
        low, high = _bounds(_placed(part))
        pivot = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]] if one else [0.0, 0.0, 0.0]
        for i in range(3):
            if axes[i]:
                part["s"][i] *= factor
                part["at"][i] = pivot[i] + (part["at"][i] - pivot[i]) * factor
    big = max(sizes(whole()))
    if big > 250 or big < 5:
        undo()
        return "That's as far as I can take the size, {you}."
    w, d, h = sizes(whole())
    return {"reply": f"Now {w} by {d} by {h} millimetres, {{you}}.", "panel": panel()}


def move(dx: float, dy: float, dz: float) -> dict | str:
    if not _model:
        return "Make a model first, {you}."
    _remember()
    part = _model["parts"][_model["sel"]]
    for i, d in enumerate((dx, dy, dz)):
        part["at"][i] = max(-150.0, min(150.0, part["at"][i] + d))
    return {"reply": "Moved, {you}.", "panel": panel()}


SIDES = {"top": (2, 1), "bottom": (2, -1), "left": (0, -1), "right": (0, 1), "front": (1, -1), "back": (1, 1)}


def add(kind: str, side: str = "top") -> dict | str:
    """Join another shape on, touching the model on the side asked for."""
    if not _model:
        return show(kind, SHAPES[kind](), f"One {kind}, on the desk, {{you}}.")
    if len(_model["parts"]) >= 20:
        return "That's twenty parts, {you}. Delete one before adding more."
    low, high = _bounds(whole())
    mesh = SHAPES[kind]()
    own_low, own_high = _bounds(mesh)
    at = [(low[i] + high[i]) / 2 - (own_low[i] + own_high[i]) / 2 for i in range(2)] + [low[2] - own_low[2]]
    axis, way = SIDES[side]
    at[axis] = high[axis] - own_low[axis] - 1 if way > 0 else low[axis] - own_high[axis] + 1  # overlap 1 mm so it prints as one
    _remember()
    _model["parts"].append({"mesh": mesh, "at": at, "s": [1.0, 1.0, 1.0]})
    _model["sel"] = len(_model["parts"]) - 1
    return {"reply": f"Added a {kind}, {{you}}.", "panel": panel()}


def select(number: int | None = None) -> dict | str:
    if not _model:
        return "Make a model first, {you}."
    count = len(_model["parts"])
    _model["sel"] = (_model["sel"] + 1) % count if number is None else max(0, min(count - 1, number))
    return {"reply": f"Part {_model['sel'] + 1} of {count}, {{you}}.", "panel": panel()}


def delete() -> dict | str:
    if not _model or len(_model["parts"]) < 2:
        return "That's the only part. Say start over to clear the desk, {you}."
    _remember()
    _model["parts"].pop(_model["sel"])
    _model["sel"] = len(_model["parts"]) - 1
    return {"reply": "Part removed, {you}.", "panel": panel()}


def act(data: dict) -> dict:
    """Edits made with the mouse or a pinch in the workshop pop-up."""
    def number(key: str, low: float, high: float, other: float = 0.0) -> float:
        try:
            return max(low, min(high, float(data.get(key, other))))
        except (TypeError, ValueError):
            return other
    op = data.get("op")
    if op == "item" and picker:
        picker(int(number("index", 0, 99)))
        return {"ok": True}
    if op == "select" and _model and _model.get("holo"):  # a part tapped on the hologram table: nothing to redraw
        _model["sel"] = int(number("index", 0, len(_model["parts"]) - 1))
        return {"ok": True}
    if op == "move":
        done = move(number("dx", -60, 60), number("dy", -60, 60), number("dz", -60, 60))
    elif op == "size":
        done = scale(number("factor", 0.4, 2.5, 1.0), one=True)
    elif op == "select":
        done = select(int(number("index", 0, 99)))
    elif op == "next":
        done = select()
    elif op == "delete":
        done = delete()
    elif op == "undo":
        done = undo()
    else:
        return {"ok": False}
    return {"ok": True, "panel": done.get("panel")} if isinstance(done, dict) else {"ok": False}


def save() -> Path:
    """Write the model as a binary STL file sitting on the print bed, never over an older one."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9 _-]", "", _model["name"]).strip()[:40] or "model"
    path, count = FOLDER / f"{name}.stl", 2
    while path.exists():
        path, count = FOLDER / f"{name} {count}.stl", count + 1
    mesh = whole()
    floor = _bounds(mesh)[0][2]
    data = bytearray(b"JARVIS workshop".ljust(80, b" ") + struct.pack("<I", len(mesh)))
    for triangle in mesh:
        a, b, c = [(v[0], v[1], v[2] - floor) for v in triangle]
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        long = math.sqrt(sum(x * x for x in n)) or 1.0
        data += struct.pack("<12fH", *(x / long for x in n), *a, *b, *c, 0)
    path.write_bytes(bytes(data))
    return path


def machines() -> list[dict]:
    """The 3D printer apps on this computer, then just saving the file: [{"name", "app"}]."""
    found: list[dict] = []
    if pc_control.DRY_RUN:
        found = [{"name": "Flash Studio", "app": "test"}]
    elif pc_control.MAC:
        for app in ("Flash Studio", "Flash Studio Desktop", "Orca-Flashforge", "Flashforge/Orca-Flashforge", "PreForm", "BambuStudio", "OrcaSlicer",
                    "UltiMaker Cura", "PrusaSlicer", "Original Prusa Drivers/PrusaSlicer", "Creality Print", "AnycubicSlicer", "FlashPrint 5"):
            for root in (Path("/Applications"), Path.home() / "Applications"):
                if (root / f"{app}.app").exists():
                    found.append({"name": app.split("/")[-1], "app": str(root / f"{app}.app")})
    else:
        for root in filter(None, (os.environ.get(n) for n in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"))):
            for name, pattern in (("Flash Studio", "Flashforge/Flash Studio Desktop/flash studio.exe"),
                                  ("Orca-Flashforge", "Flashforge/Orca-Flashforge/orca-flashforge.exe"),
                                  ("FlashPrint", "FlashForge/FlashPrint*/FlashPrint.exe"), ("PreForm", "Formlabs/PreForm/PreForm.exe"),
                                  ("Bambu Studio", "Bambu Studio/bambu-studio.exe"), ("OrcaSlicer", "OrcaSlicer/orca-slicer.exe"),
                                  ("Cura", "UltiMaker Cura*/UltiMaker-Cura.exe"), ("PrusaSlicer", "Prusa3D/PrusaSlicer/prusa-slicer.exe"),
                                  ("Creality Print", "Creality/Creality Print*/CrealityPrint.exe"), ("Anycubic Slicer", "AnycubicSlicer*/AnycubicSlicer.exe")):
                hit = next(iter(sorted(Path(root).glob(pattern))), None)
                if hit and all(m["name"] != name for m in found):
                    found.append({"name": name, "app": str(hit)})
    return [*found[:4], {"name": "Save file", "app": ""}]


def slicer() -> tuple[str, str] | None:
    """The first 3D printer app on this computer: (name, program)."""
    return next(((m["name"], m["app"]) for m in machines() if m["app"]), None)


def send_to_printer(choice: str = "") -> dict:
    """Open the model in a printer app (or just save it). JARVIS never starts the printer himself."""
    if pc_control.DRY_RUN:
        pc_control._log(f"(would print) {_model['name']} {choice}")
        return {"reply": "Sent to the printer app, {you}.", "effect": "printed"}
    path = save()
    app = next(((m["name"], m["app"]) for m in machines() if m["name"] == choice), None) if choice else slicer()
    if app and app[1]:
        subprocess.Popen(["open", "-a", app[1], str(path)] if pc_control.MAC else [app[1], str(path)])
        return {"reply": f"I've opened it in {app[0]}, {{you}}. Check the settings there and press print.", "effect": "printed"}
    subprocess.Popen(["open", "-R", str(path)] if pc_control.MAC else ["explorer.exe", "/select,", str(path)])
    if choice:
        return {"reply": f"Saved it as {path.name} and I'm showing you the file, {{you}}.", "effect": "printed"}
    return {"reply": "I saved the file and I'm showing it to you, {you}. I can't find a printer app here: install your "
                     "printer's one, such as Bambu Studio or Cura, then open that file.", "effect": "printed"}


# ---------------------------------------------------------------- spoken commands

def follow_up(text: str) -> dict | None:
    global _asked
    if not _asked:
        return None
    asked, _asked = _asked, 0.0
    said = skills.clean(text)
    if time.time() - asked < 90 and re.fullmatch(r"(?:yes|yeah|yep|sure|do it|print(?: it)?|confirm|go ahead)(?: please| do it| print it)?", said):
        return send_to_printer()
    if re.fullmatch(r"no|nope|cancel|not yet|don'?t|never ?mind|stop|wait", said):
        return {"reply": "Not printing, {you}. It stays on the desk.", "panel": panel()}
    return None


def handle(text: str) -> dict | str | None:
    global _asked
    said = skills.clean(text)

    def match(pattern: str):
        return re.fullmatch(pattern, said)

    found = (match(r"(?:make|create|design|build|print)(?: me)? (?:a |an )?(?:3d (?:model of |print of )?)?(?:a |an )?(?P<kind>key ?chain|key ring|name ?tag|name ?plate)(?: (?:with|that says|saying|for|called|of))?(?: (?:the )?name)? (?P<text>.+)"))
    if found:
        words = found.group("text").upper()
        loop = "key" in found.group("kind")
        return show(f"{'keychain' if loop else 'name tag'} {words.title()}", tag(words, loop),
                    f"Here's your {'keychain' if loop else 'name tag'}, {{you}}. Say print it when you're happy.")
    working = _model is not None and time.time() - _touched < 600
    found = match(r"(?:add|put|attach|stick)(?: on)? (?:a |an |another )(?P<kind>[a-z ]+?)(?: (?:on|to|at)(?: the| its)?(?: (?P<side>top|bottom|left|right|front|back))(?: (?:of it|side))?| (?:on|to) (?:it|the model|that))?")
    if found and found.group("kind") in SHAPES and (working or "model" in said or found.group("side")):
        return add(found.group("kind"), found.group("side") or "top")
    if working:
        found = match(r"(?:move|slide|nudge) (?:it|that|the part|this part|the shape) (left|right|up|down|forwards?|backwards?|back)(?: (a (?:bit|little)|a lot))?")
        if found:
            step = {None: 5, "a bit": 2, "a little": 2, "a lot": 15}[found.group(2)]
            way = {"left": (-1, 0, 0), "right": (1, 0, 0), "up": (0, 0, 1), "down": (0, 0, -1), "forward": (0, -1, 0),
                   "forwards": (0, -1, 0), "back": (0, 1, 0), "backward": (0, 1, 0), "backwards": (0, 1, 0)}[found.group(1)]
            return move(*(c * step for c in way))
        found = match(r"make (?:that|this|the) (?:part|shape|piece) (bigger|larger|smaller|taller|shorter|wider|thinner)")
        if found:
            word = found.group(1)
            axes = (False, False, True) if word in ("taller", "shorter") else (True, True, False) if word in ("wider", "thinner") else (True, True, True)
            return scale(1.25 if word in ("bigger", "larger", "taller", "wider") else 0.8, axes, one=True)
        if match(r"(?:select |pick |choose )?(?:the )?next (?:part|shape|piece)"):
            return select()
        if match(r"(?:delete|remove)(?: this| that| the)? (?:part|shape|piece)"):
            return delete()
        if match(r"undo(?: that| it| the last (?:change|thing))?"):
            return undo()
        if match(r"(?:start (?:over|again)|new model|clear the (?:model|desk|workshop))"):
            return show("cube", SHAPES["cube"](), "Fresh cube on the desk, {you}.")
    found = (match(r"(?:make|create|design|build|generate|model|show)(?: me)? (?:a |an )?3d (?:model|print|design|object) (?:of )?(?:a |an )?(?P<what>.+)")
             or match(r"(?:make|create|design|build|generate)(?: me)? (?:a |an )?3d (?!printer)(?P<what>.+?)(?: model)?")
             or match(r"(?:make|create|design|build|generate)(?: me)? (?:a |an )?(?P<what>.+?) (?:3d )?model")
             or match(r"(?:3d (?:model|design)|3d print)(?: me)? (?:a |an )?(?P<what>(?!it$|this$|that$|the model$).+)"))
    if found:
        what = re.sub(r" (?:please|for printing|to print)$", "", found.group("what"))
        key = what if what in SHAPES else what.removesuffix("s") if what.removesuffix("s") in SHAPES else None
        if key:
            return show(key, SHAPES[key](), f"One {key}, on the desk, {{you}}. Say bigger, smaller or print it.")
        mesh = from_parts(design(what)) if design and len(what) <= 60 else []
        if not mesh:
            return f"I couldn't design a {what}, {{you}}. Try a star, rocket, phone stand, house or a keychain with your name."
        return show(what[:30], mesh, f"Here's my design for a {what}, {{you}}. Say bigger, smaller or print it.")
    if match(r"(?:open|show(?: me)?|pull up|start)(?: the| my)? (?:3d )?(?:workshop|printing(?: desk| station)?|3d (?:printer|printing|lab))"):
        return show("cube", SHAPES["cube"](), "The workshop is open, {you}. Tell me what to make.")
    if not _model:
        return "Make a model first, {you}. Say: make a 3D model of a rocket." if match(r"(?:3d )?print (?:it|this|that|the model)|send (?:it|that) to the (?:3d )?printer") else None
    if match(r"(?:3d )?print (?:it|this|that|the model)(?: now)?|send (?:it|that|this|the model) to the (?:3d )?printer(?: app)?"):
        _asked = time.time()
        w, d, h = sizes(whole())
        return {"reply": f"Send the {_model['name']}, {w} by {d} by {h} millimetres, to your printer app, {{you}}?", "effect": "ask",
                "panel": panel(confirm=True)}
    if match(r"(?:make (?:it|the model) )?(?:bigger|larger)(?: model)?|scale (?:it |the model )?up") and "hand" not in said:
        return scale(1.25)
    if match(r"(?:make (?:it|the model) )?(?:smaller|tinier)(?: model)?|scale (?:it |the model )?down"):
        return scale(0.8)
    found = match(r"make (?:it|the model) (taller|shorter|wider|thinner)")
    if found:
        word = found.group(1)
        return scale(1.25 if word in ("taller", "wider") else 0.8,
                     (False, False, True) if word in ("taller", "shorter") else (True, True, False))
    if match(r"save (?:the|this|that|my) (?:3d )?model|save the stl|export (?:it|the model)"):
        if pc_control.DRY_RUN:
            return "Saved, {you}."
        return f"Saved as {save().name} in your Documents, JARVIS 3D folder, {{you}}."
    return None
