"""The ready-made holograms, sculpted from smooth forms (millimetres, z up, the front faces -y)."""
from __future__ import annotations

import math

from sculpt import Part, ball, box, cone, drum, plate, ring

TAU = math.tau


def chain(points: list, radii: list) -> list:
    return [cone(points[i], points[i + 1], radii[i], radii[i + 1]) for i in range(len(points) - 1)]


def human() -> list:
    parts = [Part("Head", [ball((0, 0, 111.5), (6.4, 7.2, 8.2)), ball((0, -2.2, 107.2), (4.8, 4.9, 4.2)), cone((0, -6.8, 112), (0, -8.2, 108.6), .8, 1.1),
                           ball((-6.4, .6, 110.5), (1.1, 1.8, 2.5)), ball((6.4, .6, 110.5), (1.1, 1.8, 2.5))], 2.2,
                  cuts=[ball((-2.6, -7.3, 111.6), (1.7, 1.5, .9)), ball((2.6, -7.3, 111.6), (1.7, 1.5, .9))]),
             Part("Neck", [cone((0, .8, 98), (0, .2, 107), 3.9, 3.4), cone((0, 1.5, 100), (-8.5, 1.2, 94.5), 3.2, 2.4),
                           cone((0, 1.5, 100), (8.5, 1.2, 94.5), 3.2, 2.4)], 2.4),
             Part("Chest", [ball((0, .8, 86), (13.2, 8.2, 11)), ball((-5.8, -3.8, 89), (6.8, 4.4, 5.2)), ball((5.8, -3.8, 89), (6.8, 4.4, 5.2)),
                            cone((-12, .8, 93), (12, .8, 93), 3.8, 3.8), ball((-7.6, 3, 85), (6.4, 5.6, 9)), ball((7.6, 3, 85), (6.4, 5.6, 9))], 3.2),
             Part("Stomach", [ball((0, .4, 74), (9.4, 6.3, 9)), cone((0, .6, 66), (0, .6, 78), 8, 8.6),
                              *[ball((sx * 2.7, -5.2, z), (2.4, 1.6, 2.0)) for sx in (-1, 1) for z in (68.5, 72.8, 77)]], 2.6),
             Part("Hips", [ball((0, .8, 62), (11.4, 7.6, 7.4)), ball((-5.2, 4, 59.5), (5.8, 5.4, 6)), ball((5.2, 4, 59.5), (5.8, 5.4, 6))], 3)]
    for s, side in ((-1, "Left"), (1, "Right")):
        shoulder, elbow, wrist = (s * 16.5, .8, 91.5), (s * 27.5, 1.6, 77), (s * 36.5, -.6, 63.5)
        parts.append(Part(f"{side} arm", [ball(shoulder, (5.4, 5, 5.6)), cone(shoulder, elbow, 4.4, 2.8),
                                          ball((s * 21.4, .2, 85), (3.9, 3.8, 5.2)), cone(elbow, wrist, 3.2, 1.9),
                                          ball((s * 30, .9, 73.5), (3.5, 3.4, 4.6))], 2.4))
        palm = (s * 39.2, -1.2, 59.2)
        fingers = [ball(palm, (2.7, 1.5, 3.4)), cone(wrist, palm, 1.9, 2.2)]
        for n, (spread, long) in enumerate(((-2.1, 6.2), (-.7, 7.2), (.7, 6.8), (2.0, 5.4))):
            knuckle = (palm[0] + s * (1.5 + spread * .55), palm[1] - .1, palm[2] - 2.2 + spread * .55)
            tip = (knuckle[0] + s * (long * .52 + spread * .22), knuckle[1] - .7, knuckle[2] - long * .78 + spread * .3)
            fingers += chain([knuckle, tip], [.95, .65])
        fingers += chain([(palm[0] - s * 1.4, -2.2, 60.6), (palm[0] - s * 2.8, -4.2, 56.8), (palm[0] - s * 2.4, -4.8, 54.2)], [1.25, .95, .7])
        parts.append(Part(f"{side} hand", fingers, .9))
        hip, knee, ankle = (s * 6.2, 1, 58), (s * 8.4, -.2, 33), (s * 9.6, 1.4, 7)
        parts.append(Part(f"{side} thigh", [cone(hip, knee, 6.4, 3.8), ball((s * 7.4, -1.6, 46), (4.6, 4.3, 9.5)), ball((s * 5.4, 1.8, 50), (4.4, 4.2, 8))], 3))
        parts.append(Part(f"{side} shin", [ball((knee[0], -1.2, 33), (3.5, 3.4, 3.8)), cone(knee, ankle, 3.5, 2.0),
                                           ball((s * 8.9, 2.4, 24), (3.8, 3.9, 8.4))], 2.4))
        parts.append(Part(f"{side} foot", [ball((s * 9.7, 2.2, 4.4), (2.6, 3.1, 2.9)), cone((s * 9.8, 1.4, 3.4), (s * 11, -7.4, 1.9), 3, 1.9),
                                           ball((s * 11.2, -7.8, 1.5), (3.1, 2.7, 1.5))], 2,
                          cuts=[box((s * 10, 0, -3), (30, 40, 6), 0)]))
    return parts


def spider() -> list:
    parts = [Part("Abdomen", [ball((0, 22, 21), (13.5, 17.5, 12)), ball((0, 30, 22), (10.5, 11, 9.5)), cone((0, 36, 17), (0, 40.5, 14.5), 2.4, .9),
                              cone((0, 6, 18), (0, 12, 19), 3.4, 4.5)], 3),
             Part("Body", [ball((0, -2, 17.5), (8.8, 10.5, 6.2)), ball((0, -8.5, 18.8), (6.2, 6, 5.4)), ball((0, 1, 20), (5, 6, 4))], 2.6),
             Part("Eyes", [ball((-2.1, -13.9, 21), 1.75), ball((2.1, -13.9, 21), 1.75), ball((-4.5, -12.4, 21.6), 1.15), ball((4.5, -12.4, 21.6), 1.15),
                           ball((-1.6, -11.6, 23.8), .9), ball((1.6, -11.6, 23.8), .9), ball((-4, -10, 23.4), .85), ball((4, -10, 23.4), .85)], .5),
             Part("Fangs", sum((chain([(s * 2.4, -12.5, 16), (s * 3.4, -17.5, 12.5), (s * 3, -19.8, 8), (s * 1.1, -19.6, 4.6)], [2.6, 2.0, 1.1, .35])
                                for s in (-1, 1)), []), 1.2),
             Part("Feelers", sum((chain([(s * 4.8, -11, 15), (s * 9, -18, 17), (s * 10, -24, 11), (s * 8.4, -27, 6)], [1.5, 1.35, 1.1, .8])
                                  for s in (-1, 1)), []), .8)]
    # each leg: out from the body, up to a high knee, then down to a pointed foot
    legs = ((-.95, 36, -34), (-.36, 41, -17), (.24, 40, 13), (.84, 38, 33))
    for s, side in ((-1, "Left"), (1, "Right")):
        for n, (_, out, back) in enumerate(legs):
            hip = (s * 5.6, -8 + n * 4.1, 17)
            a = (s * 11, -9 + n * 5 + back * .12, 21.5)
            knee = (s * (out * .62), back * .62, 36 - abs(n - 1.5) * 2.4)
            shin = (s * (out * .86), back * .86, 24)
            ankle = (s * (out * 1.06), back * 1.05, 9)
            foot = (s * (out * 1.2), back * 1.17, 1)
            points = [hip, a, knee, shin, ankle, foot]
            forms = chain(points, [2.5, 2.15, 1.75, 1.35, .95, .5]) + [ball(a, 2.35), ball(knee, 2.15), ball(shin, 1.55), ball(ankle, 1.15)]
            parts.append(Part(f"{side} leg {n + 1}", forms, .7))
    return parts


def reactor() -> list:
    spin = [TAU * k / 10 for k in range(10)]
    slots = [box((31.5 * math.cos(a + TAU / 20), 31.5 * math.sin(a + TAU / 20), 10), (13, 2.2, 14), .4, a + TAU / 20) for a in spin]
    triangle = [(17 * math.cos(math.pi / 2 + TAU * k / 3), 17 * math.sin(math.pi / 2 + TAU * k / 3)) for k in range(3)]
    hole = [(10.5 * math.cos(math.pi / 2 + TAU * k / 3), 10.5 * math.sin(math.pi / 2 + TAU * k / 3)) for k in range(3)]
    return [Part("Back plate", [drum((0, 0, 0), (0, 0, 5), 39, 1.4)], .5, cuts=[ring((0, 0, 5), 30, 1.1)]),
            Part("Housing", [ring((0, 0, 8.5), 36, 3.6), ring((0, 0, 12), 36, 1.5)], .6, cuts=slots),
            Part("Coils", [box((26.5 * math.cos(a), 26.5 * math.sin(a), 8.8), (11, 8.6, 7), 1.4, a) for a in spin], .5,
                 cuts=[box((26.5 * math.cos(a), 26.5 * math.sin(a), 12.4), (9, 1.0, 2.4), .2, a + off) for a in spin for off in (0,)]
                 + [ring((0, 0, 12.4), r, .55) for r in (23.4, 26.5, 29.6)]),
            Part("Inner ring", [ring((0, 0, 9), 18.6, 2.1), drum((0, 0, 4), (0, 0, 7), 19.5, .5)], .5),
            Part("Triangle", [plate(triangle, 7, 11.4, .8)], .5, cuts=[plate(hole, 6, 14, .4)]),
            Part("Core", [ball((0, 0, 8.2), (7.4, 7.4, 5.2))], .5, cuts=[ring((0, 0, 12.6), 4.3, .7)]),
            Part("Spokes", [cone((16 * math.cos(a), 16 * math.sin(a), 8), (22 * math.cos(a), 22 * math.sin(a), 8), 1.7, 1.7)
                            for a in (math.pi / 6, math.pi * 5 / 6, math.pi * 3 / 2)], .5),
            Part("Bolts", [drum((36 * math.cos(a + TAU / 20), 36 * math.sin(a + TAU / 20), 10), (36 * math.cos(a + TAU / 20), 36 * math.sin(a + TAU / 20), 14.6), 1.5, .5)
                           for a in spin[::2]], .3)]


def rocket() -> list:
    fins = []
    for k in range(4):
        a = TAU * k / 4 + TAU / 8
        fins.append(plate([(9, 38), (14, 31), (26, 12), (28, 0), (21, 0), (17, 9), (9, 15)], 0, 0, .8, upright=a, thick=2.6))
    return [Part("Engine", [cone((0, 0, 12), (0, 0, 4), 6.4, 8.6)], .6, cuts=[cone((0, 0, 6), (0, 0, -4), 4.4, 8.2), box((0, 0, -6), (40, 40, 12), 0)]),
            Part("Fins", fins, .6),
            Part("Body", [cone((0, 0, 20), (0, 0, 40), 10.5, 13), cone((0, 0, 40), (0, 0, 58), 13, 11.8), drum((0, 0, 12), (0, 0, 24), 10.4, 1.5)], 5,
                 cuts=[ring((0, 0, 29), 12.6, .6), ring((0, 0, 59), 12.4, .6)]),
            Part("Window", [ring((0, -12.6, 45), 5, 1.35, "y"), ball((0, -11, 45), (4.4, 3.2, 4.4))], .5),
            Part("Nose cone", [cone((0, 0, 58), (0, 0, 76), 11.8, 7), cone((0, 0, 76), (0, 0, 89), 7, 1)], 3,
                 cuts=[ring((0, 0, 72), 9.4, .5)]),
            Part("Antenna", [cone((0, 0, 89), (0, 0, 97), .8, .45), ball((0, 0, 97.5), 1.2)], .4)]


def planet() -> list:
    moon = (40, -6, 66)
    return [Part("Stand", [drum((0, 0, 0), (0, 0, 4), 17, 1.2), cone((0, 0, 3), (0, 0, 12), 7, 2.6), cone((0, 0, 12), (0, 0, 22), 2.6, 3.4)], 2.4),
            Part("Planet", [ball((0, 0, 42), 22)], .5, cuts=[ring((0, 0, z), math.sqrt(22 ** 2 - (z - 42) ** 2), .55) for z in (30, 36, 45, 52, 57)]),
            Part("Inner rings", [plate([(25 * math.cos(TAU * k / 48), 25 * math.sin(TAU * k / 48)) for k in range(48)], 41.2, 42.8, .5)], .4,
                 cuts=[drum((0, 0, 36), (0, 0, 48), 22.8, 0)]),
            Part("Outer ring", [ring((0, 0, 42), 29.5, 1.5), ring((0, 0, 42), 33.6, 1.0),
                                *[cone((22 * math.cos(a), 22 * math.sin(a), 42), (33.6 * math.cos(a), 33.6 * math.sin(a), 42), .8) for a in (.4, 2.5, 4.6)]], .5),
            Part("Moon", [ball(moon, 6.5)], .4, cuts=[ball((moon[0] - 2, moon[1] - 5.8, moon[2] + 2), 2.2), ball((moon[0] + 3.8, moon[1] - 4.4, moon[2] - 2.4), 1.7),
                                                     ball((moon[0] + 1, moon[1] - 2, moon[2] + 6), 2)]),
            Part("Moon arm", [cone((0, 0, 16), (28, -4, 38), 1.2), cone((28, -4, 38), moon, 1.2)], .8)]


def dna() -> list:
    points = [(15 * math.cos(i * .3), 15 * math.sin(i * .3), 9 + i * 2.15) for i in range(46)]
    other = [(-x, -y, z) for x, y, z in points]
    rungs = []
    for i in range(1, 46, 3):
        a, b = points[i], other[i]
        gap = tuple(a[t] + (b[t] - a[t]) * .5 for t in range(3))
        rungs += [cone(a, gap, 1.35, 1.0), cone(gap, b, 1.0, 1.35), ball(tuple(a[t] + (b[t] - a[t]) * .3 for t in range(3)), 1.9),
                  ball(tuple(a[t] + (b[t] - a[t]) * .7 for t in range(3)), 1.9)]
    return [Part("Base", [drum((0, 0, 0), (0, 0, 4), 23, 1.2), cone(points[0], (points[0][0], points[0][1], 2), 2.6, 3.2),
                          cone(other[0], (other[0][0], other[0][1], 2), 2.6, 3.2)], 2),
            Part("First strand", chain(points, [2.7] * 46) + [ball(p, 3.5) for p in points[1::3]], 1.1),
            Part("Second strand", chain(other, [2.7] * 46) + [ball(p, 3.5) for p in other[1::3]], 1.1),
            Part("Base pairs", rungs, .9)]


def drone() -> list:
    parts = [Part("Body", [ball((0, 0, 19), (13, 19, 6.4)), box((0, 2, 17), (19, 24, 7), 3.2), ball((0, -3, 22.6), (8, 11, 4.2))], 3.4,
                  cuts=[box((0, 4, 26.6), (1.2, 18, 3), .4), ring((0, -3, 24.4), 5.4, .6)]),
             Part("Camera", [cone((0, -14, 15), (0, -16.5, 11), 2.2, 2.6), ball((0, -17.5, 9.6), (4.6, 4.4, 4.4)), ring((0, -21.3, 9.6), 2.5, .8, "y")], .8,
                  cuts=[ball((0, -23.1, 9.6), 2.1)]),
             Part("Landing legs", sum((chain([(sx * 8, -9, 15), (sx * 14, -13, 2)], [1.5, 1.2]) + chain([(sx * 8, 11, 15), (sx * 14, 15, 2)], [1.5, 1.2])
                                       + [cone((sx * 14, -19, 1.6), (sx * 14, 21, 1.6), 1.6)] for sx in (-1, 1)), []), 1)]
    for sx, sy, name in ((-1, -1, "Front left"), (1, -1, "Front right"), (-1, 1, "Back left"), (1, 1, "Back right")):
        tip = (sx * 33, sy * 33, 21)
        turn = math.atan2(sy, sx) + .5
        blade = [ball((tip[0] + math.cos(turn) * 7.4 * k, tip[1] + math.sin(turn) * 7.4 * k, 27.6), (6.8, 2.1, .7)) if False else
                 box((tip[0] + math.cos(turn) * 6.6 * k, tip[1] + math.sin(turn) * 6.6 * k, 27.8), (12.4, 2.6, 1.0), .5, turn) for k in (-1, 1)]
        parts.append(Part(f"{name} arm", [cone((sx * 8, sy * 10, 19), tip, 3.2, 2.2), drum((tip[0], tip[1], 17.5), (tip[0], tip[1], 25), 4.2, 1.2)], 1.8))
        parts.append(Part(f"{name} rotor", [ball((tip[0], tip[1], 27.8), (1.9, 1.9, 1.5)), cone((tip[0], tip[1], 24), (tip[0], tip[1], 27.8), 1.1), *blade], .6))
        parts.append(Part(f"{name} guard", [ring((tip[0], tip[1], 26.5), 15.4, .95),
                                            *[cone((tip[0], tip[1], 19.5), (tip[0] + 15.4 * math.cos(a), tip[1] + 15.4 * math.sin(a), 26.5), .75)
                                              for a in (math.atan2(sy, sx) + o for o in (-1.4, 0, 1.4))]], .5))
    return parts


def robot() -> list:
    parts = [Part("Head", [box((0, 0, 85), (28, 21, 20), 7), drum((-15.6, 0, 85), (-12.6, 0, 85), 4.6), drum((12.6, 0, 85), (15.6, 0, 85), 4.6)], .8,
                  cuts=[box((0, -11.4, 87), (21, 4, 8), 2.6), box((0, -10.8, 78.4), (11, 2, 1.1), .4)]),
             Part("Eyes", [ball((-5.2, -9.2, 87), (3, 2, 2.6)), ball((5.2, -9.2, 87), (3, 2, 2.6))], .4),
             Part("Antenna", [cone((0, 0, 94), (0, 0, 104), 1.1, .7), ball((0, 0, 106), 2.8), ring((0, 0, 96), 2.6, .8)], .5),
             Part("Neck", [drum((0, 0, 69), (0, 0, 76), 5.2), ring((0, 0, 71.5), 5.4, 1), ring((0, 0, 74), 5.4, 1)], .5),
             Part("Chest", [box((0, 0, 56), (34, 23, 27), 8), box((0, -1, 62), (30, 22, 14), 6)], 4,
                  cuts=[drum((0, -16, 57), (0, -9.4, 57), 7.4), box((-10, -11.6, 47.5), (7, 2, 1), .3), box((10, -11.6, 47.5), (7, 2, 1), .3)]),
             Part("Power core", [ring((0, -10, 57), 5.2, 1.1, "y"), ball((0, -9.2, 57), (3.2, 2.2, 3.2))], .4),
             Part("Waist", [cone((0, 0, 38), (0, 0, 44), 8.5, 10), box((0, 0, 34), (23, 17, 8), 3)], 2)]
    for s, side in ((-1, "Left"), (1, "Right")):
        shoulder, elbow, wrist = (s * 21, 0, 63), (s * 28.5, 1, 48), (s * 30.5, -6, 34)
        parts.append(Part(f"{side} arm", [ball(shoulder, 6.4), cone(shoulder, elbow, 3.4, 3), ball(elbow, 4.2), cone(elbow, wrist, 3.2, 4.4), drum(
            (s * 30.2, -5, 36.4), (s * 30.8, -6.8, 32.6), 4.8)], .9))
        claw = []
        for k in (-1, 1):
            claw += chain([(s * 30.8 + k * 2.4, -7, 32), (s * 31 + k * 5, -8.6, 27.4), (s * 31 + k * 2.4, -10, 23.6)], [1.7, 1.5, .9])
        parts.append(Part(f"{side} hand", claw + [ball((s * 30.8, -7, 31.6), 3.1)], .8))
        parts.append(Part(f"{side} leg", [ball((s * 8.5, 0, 31), 4.6), cone((s * 8.5, 0, 31), (s * 10, -1, 19), 4, 3.4), ball((s * 10, -1, 18.4), 4.4),
                                          cone((s * 10, -1, 18), (s * 10.4, 0, 7), 4.2, 5)], 1.1))
        parts.append(Part(f"{side} foot", [box((s * 10.6, -3, 4), (13.5, 21, 8), 3.4)], .6, cuts=[box((s * 10.6, -3, -3), (30, 34, 6), 0),
                                                                                                 box((s * 10.6, -14, 3), (1.1, 6, 8), .3)]))
    return parts


MODELS = {"spider": spider, "human": human, "arc reactor": reactor, "rocket": rocket, "planet": planet, "dna": dna,
          "drone": drone, "robot": robot}
