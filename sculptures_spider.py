"""The Spider-Man set, like the one in the video: suits in real poses and real colours, a web shooter, and the eye
lenses to print. Also the colours of the other ready-made models.

A part's name can carry its hologram colour: "Torso|#ff2a30|w" (w: web lines, h: the web on the head).
"""
from __future__ import annotations

import math

from pathlib import Path

import fbx
from sculpt import Part, ball, box, cone, drum, plate, ring, skin
from sculptures import TAU, chain

HERE = Path(__file__).parent / "models"
_bodies: dict = {}


def body(which: str = "Male", drop: float = 52.0) -> dict:
    """The real superhero model (CC0, by Quaternius), facing -y, 120 mm tall, arms lowered by drop degrees.
    {"mesh": [(name, triangles)], "head": (x, y, z), "chest": front of the chest, "shoulders": ((x, y, z), ...)}"""
    if (which, drop) in _bodies:
        return _bodies[(which, drop)]
    found = fbx.standing(fbx.meshes(HERE / f"Superhero_{which}_FullBody.fbx"))
    every = [v for _, tris in found for t in tris for v in t]
    span = [max(v[i] for v in every) - min(v[i] for v in every) for i in range(2)]
    if span[1] > span[0]:  # arms should run left to right
        found = [(n, [tuple((v[1], -v[0], v[2]) for v in t) for t in tris]) for n, tris in found]
    face = [v for n, tris in found if n.startswith("Face") for t in tris for v in t]
    middle = sum(v[1] for _, tris in found for t in tris for v in t) / max(1, sum(len(t) * 3 for _, t in found))
    if face and sum(v[1] for v in face) / len(face) > middle:  # the face should look towards -y
        found = [(n, [tuple((-v[0], -v[1], v[2]) for v in t) for t in tris]) for n, tris in found]
    every = [v for _, tris in found for t in tris for v in t]
    reach = max(abs(v[0]) for v in every)
    arm = [v for v in every if abs(v[0]) > reach * 0.62]
    high = sum(v[2] for v in arm) / len(arm)  # how high the arms are held out
    joint = reach * 0.24  # where the shoulder turns
    angle = math.radians(drop)

    def lower(v):
        x, y, z = v
        out = abs(x) - joint
        if out <= 0 or abs(z - high) > 16:
            return v
        bend = angle * min(1.0, out / 7.0)  # eases in, so the shoulder stays round
        side = 1 if x > 0 else -1
        c, s = math.cos(bend), math.sin(bend)
        return side * (joint + out * c + (z - high) * s), y, high - out * s + (z - high) * c

    mesh = [(n, [tuple(lower(v) for v in t) for t in tris]) for n, tris in found]
    every = [v for _, tris in mesh for t in tris for v in t]
    floor = min(v[2] for v in every)
    mesh = [(n, [tuple((v[0], v[1], v[2] - floor) for v in t) for t in tris]) for n, tris in mesh]
    every = [v for _, tris in mesh for t in tris for v in t]
    top = max(v[2] for v in every)
    front = lambda z0, z1, wide: min((v[1] for v in every if z0 < v[2] < z1 and abs(v[0]) < wide), default=-8)  # noqa: E731
    head_z = top - 8.5
    made = {"mesh": [("Body", [t for _, tris in mesh for t in tris])], "head": (0, front(head_z - 1, head_z + 1, 2.5), head_z),
            "chest": (0, front(top * .7, top * .74, 3), top * .72), "top": top, "joint": joint, "high": high - floor}
    _bodies[(which, drop)] = made
    return made


def _with(made: dict, extras: list, wide: float = 1.0) -> list:
    """The body, plus smooth extras (lenses, emblem, claws) skinned on their own."""
    mesh = made["mesh"]
    if wide != 1.0:
        mesh = [(n, [tuple((v[0] * wide, v[1] * wide, v[2]) for v in t) for t in tris]) for n, tris in mesh]
    return mesh + skin(extras, 150, .6) if extras else mesh


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _plus(a: tuple, x: float = 0, y: float = 0, z: float = 0) -> tuple:
    return a[0] + x, a[1] + y, a[2] + z


# where the joints are, front facing -y: (left, right) for limbs
POSES = {
    "stand": {"head": (0, -.4, 112), "chest": (0, .4, 87), "waist": (0, .8, 72), "pelvis": (0, .8, 61),
              "shoulder": ((-15, .6, 93), (15, .6, 93)), "elbow": ((-22, 2, 76), (22, 2, 76)), "wrist": ((-25, -1.5, 61), (25, -1.5, 61)),
              "hip": ((-6.2, .8, 58), (6.2, .8, 58)), "knee": ((-9, -.4, 33), (9, -.4, 33)), "ankle": ((-11, 1.2, 7), (11, 1.2, 7)),
              "toe": ((-13, -8, 2), (13, -8, 2))},
    "hero": {"head": (0, -1, 112), "chest": (0, .4, 87), "waist": (0, 1, 72), "pelvis": (0, 1, 61),
             "shoulder": ((-17, .4, 93), (17, .4, 93)), "elbow": ((-29, 1, 79), (29, 1, 79)), "wrist": ((-31, -9, 66), (31, -9, 66)),
             "hip": ((-7, 1, 58), (7, 1, 58)), "knee": ((-15, -3, 34), (15, -3, 34)), "ankle": ((-22, 1.5, 7), (22, 1.5, 7)),
             "toe": ((-26, -8, 2), (26, -8, 2))},
    # the famous low crouch: one hand on the ground, the other flung back
    "crouch": {"head": (0, -15, 66), "chest": (0, -4, 48), "waist": (0, 4, 37), "pelvis": (0, 10, 29),
               "shoulder": ((-14, -3, 54), (14, -2, 55)), "elbow": ((-13, -15, 33), (31, 6, 60)), "wrist": ((-5, -22, 9), (43, -4, 71)),
               "hip": ((-7, 10, 28), (7, 10, 28)), "knee": ((-29, -9, 37), (29, -6, 33)), "ankle": ((-20, 8, 8), (23, 12, 8)),
               "toe": ((-24, -2, 2), (29, 3, 2))},
    "shoot": {"head": (0, -3, 111), "chest": (0, -.5, 87), "waist": (0, 1, 72), "pelvis": (0, 2, 61),
              "shoulder": ((-15, 1.5, 93), (15, -1.5, 93)), "elbow": ((-26, 10, 80), (19, -15, 88)), "wrist": ((-33, 3, 67), (22, -32, 93)),
              "hip": ((-6.5, 2, 58), (6.5, 2, 58)), "knee": ((-12, -9, 35), (13, 9, 33)), "ankle": ((-16, -13, 8), (18, 18, 7)),
              "toe": ((-18, -22, 2), (21, 9, 2))},
}


def figure(pose: str, bulk: float = 1.0) -> list:
    """An athletic figure in the pose. Parts are split where a suit changes colour."""
    j = POSES[pose]
    head, chest, waist, pelvis = j["head"], j["chest"], j["waist"], j["pelvis"]
    neck_low = _mix(chest, head, .46)
    b = bulk
    parts = [
        Part("Head", [ball(head, (6.5, 7.1, 8.1)), ball(_plus(head, 0, -2.1, -4.3), (4.6, 4.7, 4.1)),
                      ball(_plus(head, -6.3, .8, -1), (1, 1.7, 2.4)), ball(_plus(head, 6.3, .8, -1), (1, 1.7, 2.4))], 2),
        Part("Neck", [cone(neck_low, _plus(head, 0, .8, -4.5), 4.6 * b, 3.7)], 2),
        Part("Torso", [cone(waist, chest, 7.6 * b, 10.2 * b), ball(chest, (12.6 * b, 8.2 * b, 9.6 * b)),
                       *[ball(_plus(chest, s * 5.6, -4.6, 1.2), (6.2 * b, 4.1 * b, 5.0 * b)) for s in (-1, 1)],
                       *[cone(_mix(chest, head, .38), _mix(chest, j["shoulder"][i], .82), 4.8 * b, 3.6 * b) for i in (0, 1)],
                       *[ball(_plus(_mix(waist, chest, t), s * 2.6, -6.4 + abs(t - .3), 0), (2.4, 1.7, 2.1)) for s in (-1, 1) for t in (.02, .3, .56)]], 2.8),
        Part("Sides", [cone(_mix(chest, j["shoulder"][i], .62), _plus(waist, (-1, 1)[i] * 5.6, 0, 1), 5.2 * b, 3.4) for i in (0, 1)], 2),
        Part("Hips", [cone(pelvis, waist, 9 * b, 7.2 * b), ball(pelvis, (10.8 * b, 7.8 * b, 7.2)),
                      *[ball(_plus(pelvis, s * 5, 3.4, -2), (5.6, 5.2, 5.6)) for s in (-1, 1)]], 3)]
    for i, side in ((0, "Left"), (1, "Right")):
        s = (-1, 1)[i]
        shoulder, elbow, wrist = j["shoulder"][i], j["elbow"][i], j["wrist"][i]
        parts.append(Part(f"{side} shoulder", [ball(shoulder, (5.9 * b, 5.5 * b, 6 * b)), cone(shoulder, elbow, 4.7 * b, 3.1),
                                               ball(_mix(shoulder, elbow, .46), 4.1 * b)], 2.2))
        parts.append(Part(f"{side} forearm", [cone(elbow, wrist, 3.5 * b, 2.0), ball(_mix(elbow, wrist, .27), 3.75 * b)], 1.8))
        reach = [wrist[k] - elbow[k] for k in range(3)]
        long = math.sqrt(sum(v * v for v in reach)) or 1
        along = [v / long for v in reach]
        flat = wrist[2] < 14  # a hand on the ground spreads out
        if flat:
            along = [along[0] * .35, -.92, -.2]
        palm = tuple(wrist[k] + along[k] * 3.6 for k in range(3))
        hand = [cone(wrist, palm, 2.0, 2.7), ball(palm, (2.9, 2.6, 2.2 if flat else 3.0))]
        for n, spread in enumerate((-2.4, -.8, .8, 2.3)):
            base = (palm[0] + spread * .8, palm[1] + along[1] * .8, palm[2] + along[2] * .8)
            bend = .55 if pose in ("shoot", "crouch") and not flat and n in (1, 2) else 0  # middle fingers curl: the web gesture
            tip = (base[0] + along[0] * 5 * (1 - bend) + spread * .75, base[1] + along[1] * 5 * (1 - bend) + bend * 1.6,
                   base[2] + along[2] * 5 * (1 - bend) - bend * 2.4)
            hand += chain([base, tip], [1.05, .68])
        hand += chain([palm, (palm[0] - s * 3.6 + along[0] * 2, palm[1] - 2.4 + along[1] * 2, palm[2] + along[2] * 2.4)], [1.4, .75])
        parts.append(Part(f"{side} hand", hand, .8))
        hip, knee, ankle, toe = j["hip"][i], j["knee"][i], j["ankle"][i], j["toe"][i]
        middle = _mix(knee, ankle, .46)
        parts.append(Part(f"{side} thigh", [cone(hip, knee, 6.8 * b, 3.9), ball(_plus(_mix(hip, knee, .42), 0, -1.4, 0), (5 * b, 4.7 * b, 5.6 * b))], 3))
        parts.append(Part(f"{side} shin", [ball(knee, 4.0), cone(knee, middle, 3.7 * b, 3.3), ball(_plus(_mix(knee, ankle, .26), 0, 1.8, 0), 3.9 * b)], 2.2))
        parts.append(Part(f"{side} boot", [cone(middle, ankle, 3.35, 2.35), ball(ankle, 2.7), cone(ankle, toe, 3.1, 1.9), ball(toe, (2.9, 2.7, 1.7))], 1.8))
    return parts


def _lenses_on(head: tuple, big: float = 1.0) -> list:
    """Raised eye lenses on the mask."""
    forms = []
    for s in (-1, 1):
        a, b, c = _plus(head, s * .9, -7.3, .1), _plus(head, s * 3.3 * big, -6.9, 1.5), _plus(head, s * 5.0 * big, -5.2, 3.8 * big)
        forms += [cone(a, b, .8, 1.85 * big), cone(b, c, 1.85 * big, .45)]
    return forms


def _emblem(at: tuple, size: float = 1.0) -> list:
    x, y, z = at
    forms = [ball((x, y, z), (1.5 * size, 1.1, 2.6 * size)), ball((x, y + .1, z + 3 * size), (1.05 * size, 1, 1.15 * size))]
    for s in (-1, 1):
        for rise, out, end in ((2.4, 4.6, 7.4), (.8, 5.8, 3.4), (-1.0, 5.6, -3.2), (-2.6, 4.0, -7.8)):
            knee = (x + s * out * size, y + .5, z + rise * size * 1.5)
            forms += chain([(x + s * .8 * size, y, z + rise * size * .4), knee, (x + s * (out + 1.4) * size, y + 1.7, z + end * size)],
                           [.66 * size, .55, .34])
    return forms


def _coloured(parts: list, rules: tuple) -> list:
    """Give each part the colour of the first rule whose words are in its name."""
    for part in parts:
        for words, colour in rules:
            if any(w in part.name.lower() for w in words.split(",")):
                part.name = f"{part.name}|{colour}"
                break
    return parts


RED, BLUE, WHITE, BLACK, GOLD = "#ff1f2c", "#1f5bff", "#f2fbff", "#2a1650", "#ffae1f"


def _chest_front(pose: str) -> tuple:
    return _plus(POSES[pose]["chest"], 0, -9.4, -.6)


def _face(made: dict, big: float = 1.0) -> list:
    hx, hy, hz = made["head"]
    forms = []
    for s in (-1, 1):  # the big curved eyes, sitting proud of the mask
        a, b, c = (s * 1.0, hy + .3, hz + .2), (s * 3.1 * big, hy + .6, hz + 1.2), (s * 4.7 * big, hy + 1.9, hz + 3.2 * big)
        forms += [cone(a, b, .7, 1.7 * big), cone(b, c, 1.7 * big, .4)]
    return forms


def _on_chest(made: dict, size: float, out: float = .4) -> list:
    x, y, z = made["chest"]
    return _emblem((x, y - out, z), size)


def classic() -> list:
    made = body("Male")
    return _with(made, [Part("Mask lenses", _face(made), .3), Part("Spider emblem", _on_chest(made, .7), .3)])


def symbiote() -> list:
    made = body("Male", 46)
    return _with(made, [Part("Mask lenses", _face(made, 1.35), .3), Part("Giant emblem", _on_chest(made, 1.45, 1.2), .5)])


def iron() -> list:
    made = body("Male", 40)
    x, y, z = made["chest"]
    claws = []
    for s in (-1, 1):
        for n, (mid, tip) in enumerate((((s * 34, y + 22, z + 30), (s * 50, y + 2, z + 6)), ((s * 38, y + 26, z - 20), (s * 34, y + 6, z - 58)))):
            root, bend = (s * 4, y + 15, z - n * 6), (s * 18, y + 25, z + 12 - n * 24)
            claws += chain([root, bend, mid, tip], [1.9, 1.6, 1.25, .3]) + [ball(bend, 2.3), ball(mid, 1.9)]
    return _with(made, [Part("Mask lenses", _face(made, 1.1), .3), Part("Spider emblem", _on_chest(made, .9), .35),
                        Part("Claws", claws, .5), Part("Back pack", [box((0, y + 15.5, z - 2), (11, 4.4, 15), 1.6)], .8)])


def homemade() -> list:
    """The first suit: a hoodie with the hood up, goggles, and a hand-drawn spider."""
    made = body("Male", 60)
    hx, hy, hz = made["head"]
    x, y, z = made["chest"]
    hood = Part("Hood", [ball((0, hy + 8.6, hz + .8), (9.8, 10.6, 11)), cone((0, hy + 10, hz - 5), (0, hy + 9, hz - 16), 7.6, 9.6)], 3,
                cuts=[ball((0, hy + 1.6, hz - 1.2), (7.2, 8.4, 9)), ball((0, hy + 7.6, hz), (7, 7.6, 8.6))])
    goggles = [ring((s * 3.3, hy - .2, hz + .6), 2.4, .9, "y") for s in (-1, 1)] + [cone((-1.1, hy - .3, hz + .6), (1.1, hy - .3, hz + .6), .65)]
    return _with(made, [hood, Part("Goggles", goggles, .35), Part("Spider emblem", _on_chest(made, .55, .9), .3)], 1.04)


def shooter() -> list:
    """A wrist web shooter, lying on its side."""
    wrist = [ring((0, y, 22), 15, 3.2, "y") for y in (-7, 0, 7)]
    parts = [Part("Wrist band", wrist + [drum((15 * math.cos(a), -8, 22 + 15 * math.sin(a)), (15 * math.cos(a), 8, 22 + 15 * math.sin(a)), 2.2)
                                         for a in (TAU * .62, TAU * .88)], 1.6),
             Part("Housing", [box((0, 0, 41), (17, 24, 8), 3.4), box((0, 3, 45.5), (11, 13, 4), 1.8)], 1.2,
                  cuts=[box((0, y, 47.8), (8, 1.1, 2), .3) for y in (-1, 2.4, 5.8)]),
             Part("Nozzle", [drum((0, -11, 41), (0, -25, 41), 3.6), drum((0, -25, 41), (0, -31, 41), 2.3), ring((0, -18, 41), 4, 1, "y"), ring((0, -31, 41), 2.4, .8, "y")], .5,
                  cuts=[drum((0, -26, 41), (0, -35, 41), 1.2, 0)]),
             Part("Web cartridges", [drum((s * 11.5, -7, 38), (s * 11.5, 11, 38), 3.4, 1.4) for s in (-1, 1)]
                  + [ring((s * 11.5, y, 38), 3.6, .7, "y") for s in (-1, 1) for y in (-3, 5)], .35),
             Part("Trigger", chain([(0, 9, 36), (0, 17, 20), (0, 13, 2.5)], [1.4, 1.2, 1.1]) + [box((0, 12.4, 2.2), (9, 7, 2.6), 1.1)], .8),
             Part("Stand", [drum((0, 0, 0), (0, 0, 1.6), 13, .6), cone((0, 0, 1), (0, 0, 6), 3, 2)], 1)]
    return _coloured(parts, (("cartridges", WHITE), ("nozzle,trigger", GOLD), ("housing", RED), ("band", "#3a4a70"), ("stand", BLUE)))


def lenses() -> list:
    """The two eye lenses from the video, standing up, with a mesh of holes to see through."""
    outline = [(3, 22), (9, 33), (20, 43), (34, 51), (39, 49), (38, 37), (33, 24), (24, 15), (13, 14), (6, 17)]
    parts = []
    for s, side in ((-1, "Left"), (1, "Right")):
        shape = [(s * x, z) for x, z in outline]
        mid = (s * sum(x for x, _ in outline) / len(outline), sum(z for _, z in outline) / len(outline))
        inner = [(mid[0] + (x - mid[0]) * .8, mid[1] + (z - mid[1]) * .8) for x, z in shape]
        holes = [drum((s * x, -8, z), (s * x, 8, z), 1.15, 0) for row in range(10) for x, z in
                 [(10 + col * 4.2 + (row % 2) * 2.1, 19 + row * 3.1) for col in range(8)]
                 if _inside((s * x, z), inner)]
        parts.append(Part(f"{side} lens frame", [plate(shape, 0, 0, .9, upright=0.0, thick=4.6)], .5, cuts=[plate(inner, 0, 0, .2, upright=0.0, thick=14)]))
        parts.append(Part(f"{side} lens mesh", [plate([(mid[0] + (x - mid[0]) * .86, mid[1] + (z - mid[1]) * .86) for x, z in shape], 0, 0, .4, upright=0.0, thick=1.9)],
                          .3, cuts=holes))
        parts.append(Part(f"{side} stand", [drum((mid[0], 0, 0), (mid[0], 0, 2), 8, .7), cone((mid[0], 0, 1), (mid[0], 0, 17), 2.2, 1.4)], 1))
    return _coloured(parts, (("frame", "#1fa8ff"), ("mesh", WHITE), ("stand", BLUE)))


def _inside(point: tuple, outline: list) -> bool:
    x, y, inside = point[0], point[1], False
    for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) / (by - ay) * (bx - ax):
            inside = not inside
    return inside


# the colours of the other ready-made models: words in a part's name, then its colour
LOOKS = {
    "spider": (("eyes", "#ff2233"), ("fangs", "#ffb020"), ("abdomen", "#b3541e"), ("", "#d98a3d")),
    "rocket": (("fins,nose", "#ff2a35"), ("window", "#22d0ff"), ("engine", GOLD), ("antenna", "#ff2a35"), ("body", "#dfeaff")),
    "planet": (("planet", "#ff8a2a"), ("moon arm", "#4a6a90"), ("moon", "#cfd8e8"), ("ring", "#59d6ff"), ("stand", "#2f6bd0")),
    "dna": (("first", "#1fa8ff"), ("second", "#ff3da6"), ("pairs", "#6dffb4"), ("base", "#2f6bd0")),
    "drone": (("camera", "#ff2a35"), ("rotor", "#8ff4ff"), ("guard", "#1fa8ff"), ("body", "#dfeaff"), ("", "#5b8de0")),
    "robot": (("eyes,antenna", "#ffd21f"), ("core", "#6dffee"), ("head,chest", "#bcd6ff"), ("", "#5f93e8")),
    "arc reactor": (("core", "#d8fbff"), ("triangle", "#55e0ff"), ("coils", "#ffb347"), ("", "#2f9dff")),
}


def paint(key: str, parts: list) -> list:
    return _coloured([p for p in parts if isinstance(p, Part)], LOOKS[key]) and parts if key in LOOKS else parts


def human() -> list:
    return body("Male", 50)["mesh"]


SET = {"human": human, "homemade suit": homemade, "spider man": classic, "symbiote suit": symbiote, "iron spider": iron, "web shooter": shooter, "mask lenses": lenses}
DETAIL = {"homemade suit": 140, "spider man": 150, "symbiote suit": 140, "iron spider": 144, "web shooter": 120, "mask lenses": 130}
