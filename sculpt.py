"""Smooth solid shapes, the way a sculptor would: simple forms that melt into each other, turned into one clean skin.

Each form is a "distance to the surface" function (millimetres, z up). Forms in a part blend together, parts join
with a slight blend, and the skin is found on a fine grid ("surface nets"). The result is watertight, so what you see
on the hologram table is exactly what the 3D printer gets.
"""
from __future__ import annotations

import math

hypot = math.hypot


class Form:
    __slots__ = ("d", "low", "high")

    def __init__(self, d, low, high) -> None:
        self.d, self.low, self.high = d, low, high


# ---------------------------------------------------------------- the forms
def ball(c, r) -> Form:
    """A ball, or with three radii a stretched one."""
    cx, cy, cz = c
    if isinstance(r, (int, float)):
        r = (r, r, r)
    rx, ry, rz = (max(0.3, v) for v in r)
    if rx == ry == rz:
        def d(x, y, z):
            return math.sqrt((x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2) - rx
    else:
        ix, iy, iz, jx, jy, jz, small = 1 / rx, 1 / ry, 1 / rz, 1 / rx ** 2, 1 / ry ** 2, 1 / rz ** 2, min(rx, ry, rz)

        def d(x, y, z):
            x, y, z = x - cx, y - cy, z - cz
            a = math.sqrt((x * ix) ** 2 + (y * iy) ** 2 + (z * iz) ** 2)
            b = math.sqrt((x * jx) ** 2 + (y * jy) ** 2 + (z * jz) ** 2)
            return a * (a - 1) / b if b > 1e-9 else -small
    return Form(d, (cx - rx, cy - ry, cz - rz), (cx + rx, cy + ry, cz + rz))


def cone(a, b, r1: float, r2: float | None = None) -> Form:
    """A rounded bar from a to b that can get thinner or thicker along the way."""
    r1 = max(0.25, r1)
    r2 = r1 if r2 is None else max(0.25, r2)
    ax, ay, az = a
    bx, by, bz = b[0] - ax, b[1] - ay, b[2] - az
    l2 = bx * bx + by * by + bz * bz
    rr = r1 - r2
    if l2 <= rr * rr + 0.01:
        return ball(a if r1 >= r2 else b, max(r1, r2))
    a2, il2, s = l2 - rr * rr, 1.0 / l2, (rr > 0) - (rr < 0)

    def d(x, y, z):
        px, py, pz = x - ax, y - ay, z - az
        along = px * bx + py * by + pz * bz
        past = along - l2
        qx, qy, qz = px * l2 - bx * along, py * l2 - by * along, pz * l2 - bz * along
        x2 = qx * qx + qy * qy + qz * qz
        y2, z2 = along * along * l2, past * past * l2
        k = s * rr * rr * x2
        if ((past > 0) - (past < 0)) * a2 * z2 > k:
            return math.sqrt(x2 + z2) * il2 - r2
        if ((along > 0) - (along < 0)) * a2 * y2 < k:
            return math.sqrt(x2 + y2) * il2 - r1
        return (math.sqrt(x2 * a2 * il2) + along * rr) * il2 - r1

    big = max(r1, r2)
    ends = (a, b)
    return Form(d, tuple(min(p[i] for p in ends) - big for i in range(3)), tuple(max(p[i] for p in ends) + big for i in range(3)))


def box(c, size, round_: float = 1.0, yaw: float = 0.0) -> Form:
    """A box with rounded edges, centred on c, turned by yaw (radians) about the upright axis."""
    cx, cy, cz = c
    hx, hy, hz = (max(0.3, v / 2) for v in size)
    r = max(0.0, min(round_, hx, hy, hz))
    ca, sa = math.cos(yaw), math.sin(yaw)

    def d(x, y, z):
        x, y = x - cx, y - cy
        qx, qy, qz = abs(x * ca + y * sa) - hx + r, abs(y * ca - x * sa) - hy + r, abs(z - cz) - hz + r
        return hypot(max(qx, 0.0), max(qy, 0.0), max(qz, 0.0)) + min(max(qx, qy, qz), 0.0) - r

    wide = abs(hx * ca) + abs(hy * sa), abs(hx * sa) + abs(hy * ca)
    return Form(d, (cx - wide[0], cy - wide[1], cz - hz), (cx + wide[0], cy + wide[1], cz + hz))


def ring(c, big: float, small: float, axis: str = "z") -> Form:
    """A doughnut around the x, y or z axis."""
    cx, cy, cz = c
    small = max(0.25, small)

    def d(x, y, z):
        x, y, z = x - cx, y - cy, z - cz
        if axis == "x":
            return hypot(hypot(y, z) - big, x) - small
        if axis == "y":
            return hypot(hypot(x, z) - big, y) - small
        return hypot(hypot(x, y) - big, z) - small

    out = big + small
    span = {"x": (small, out, out), "y": (out, small, out)}.get(axis, (out, out, small))
    return Form(d, (cx - span[0], cy - span[1], cz - span[2]), (cx + span[0], cy + span[1], cz + span[2]))


def drum(a, b, r: float, round_: float = 0.6) -> Form:
    """A cylinder with flat ends, its rim slightly rounded."""
    ax, ay, az = a
    bx, by, bz = b[0] - ax, b[1] - ay, b[2] - az
    long = math.sqrt(bx * bx + by * by + bz * bz) or 0.001
    ux, uy, uz = bx / long, by / long, bz / long
    e = max(0.0, min(round_, r * 0.9, long * 0.45))

    def d(x, y, z):
        px, py, pz = x - ax, y - ay, z - az
        along = px * ux + py * uy + pz * uz
        out = math.sqrt(max(px * px + py * py + pz * pz - along * along, 0.0)) - r + e
        up = abs(along - long / 2) - long / 2 + e
        return min(max(out, up), 0.0) + hypot(max(out, 0.0), max(up, 0.0)) - e

    ends = (a, b)
    return Form(d, tuple(min(p[i] for p in ends) - r for i in range(3)), tuple(max(p[i] for p in ends) + r for i in range(3)))


def plate(outline: list, z0: float, z1: float, round_: float = 0.5, upright: float | None = None, thick: float = 2.0) -> Form:
    """A flat shape with thickness. Lying down: outline is (x, y), from z0 to z1. Upright (a fin or a wing): give the
    angle it points; the outline is (distance out, height) and it is `thick` wide."""
    points = [(float(u), float(v)) for u, v in outline]
    edges = list(zip(points, points[1:] + points[:1]))

    def flat(u, v):
        best, inside = 1e18, False
        for (ax, ay), (bx, by) in edges:
            ex, ey, wx, wy = bx - ax, by - ay, u - ax, v - ay
            t = max(0.0, min(1.0, (wx * ex + wy * ey) / (ex * ex + ey * ey or 1.0)))
            best = min(best, (wx - ex * t) ** 2 + (wy - ey * t) ** 2)
            if (ay > v) != (by > v) and u < ax + (v - ay) / (by - ay) * ex:
                inside = not inside
        return -math.sqrt(best) if inside else math.sqrt(best)

    us, vs = [p[0] for p in points], [p[1] for p in points]
    e = round_
    if upright is None:
        mid, half = (z0 + z1) / 2, abs(z1 - z0) / 2

        def d(x, y, z):
            a, b = flat(x, y) + e, abs(z - mid) - half + e
            return min(max(a, b), 0.0) + hypot(max(a, 0.0), max(b, 0.0)) - e
        return Form(d, (min(us), min(vs), mid - half), (max(us), max(vs), mid + half))
    ca, sa, half = math.cos(upright), math.sin(upright), thick / 2

    def d(x, y, z):
        a, b = flat(x * ca + y * sa, z) + e, abs(y * ca - x * sa) - half + e
        return min(max(a, b), 0.0) + hypot(max(a, 0.0), max(b, 0.0)) - e

    xs = [u * ca for u in (min(us), max(us))]
    ys = [u * sa for u in (min(us), max(us))]
    return Form(d, (min(xs) - half, min(ys) - half, min(vs)), (max(xs) + half, max(ys) + half, max(vs)))


# ---------------------------------------------------------------- a part, and the skin around all of them
class Part:
    def __init__(self, name: str, forms: list, blend: float = 2.0, cuts: list | None = None) -> None:
        self.name, self.forms, self.blend, self.cuts = name, [f for f in forms if f], max(0.01, blend), cuts or []


def _melt(a: float, b: float, k: float) -> float:
    gap = k - abs(a - b)
    if gap <= 0:
        return a if a < b else b
    return (a if a < b else b) - gap * gap * 0.25 / k


def _distance(local: list, x: float, y: float, z: float, join: float) -> float:
    whole = 1e9
    for _, forms, blend, cuts in local:
        d = 1e9
        for f in forms:
            d = _melt(d, f(x, y, z), blend)
        for f in cuts:
            d = max(d, -f(x, y, z))
        whole = _melt(whole, d, join)
    return whole


def skin(parts: list, detail: int = 128, join: float = 1.2) -> list:
    """[(part name, triangles)] for the one surface around all the parts. Triangles come in pairs that make a square."""
    every = [f for p in parts for f in p.forms]
    if not every:
        return []
    low = [min(f.low[i] for f in every) for i in range(3)]
    high = [max(f.high[i] for f in every) for i in range(3)]
    cell = max(high[i] - low[i] for i in range(3)) / detail
    origin = [low[i] - cell * 2.5 for i in range(3)]
    nx, ny, nz = (int(math.ceil((high[i] - low[i]) / cell)) + 6 for i in range(3))
    wide, area = nx + 1, (nx + 1) * (ny + 1)
    size = 6  # cells along each side of a block
    half = size * cell * 0.8661  # from a block's middle to its corner
    soft = max([join, *[p.blend for p in parts]])
    reach = soft + cell * 2
    values: dict[int, float] = {}
    spots: dict[int, int] = {}  # cell -> its point on the skin
    points: list = []
    nearby: list = []  # the forms that matter around each point
    corners = [(i, j, k) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    sides = [(a, b) for a in range(8) for b in range(a + 1, 8) if sum(abs(corners[a][t] - corners[b][t]) for t in range(3)) == 1]
    for bk in range(0, nz, size):
        z0, z1 = origin[2] + bk * cell, origin[2] + (bk + size) * cell
        for bj in range(0, ny, size):
            y0, y1 = origin[1] + bj * cell, origin[1] + (bj + size) * cell
            for bi in range(0, nx, size):
                x0, x1 = origin[0] + bi * cell, origin[0] + (bi + size) * cell
                local = []
                for part in parts:
                    forms = [f.d for f in part.forms if f.low[0] - reach <= x1 and f.high[0] + reach >= x0 and f.low[1] - reach <= y1
                             and f.high[1] + reach >= y0 and f.low[2] - reach <= z1 and f.high[2] + reach >= z0]
                    if forms:
                        local.append((part, forms, part.blend, [c.d for c in part.cuts]))
                if not local or abs(_distance(local, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, join)) > half * 1.5 + soft:
                    continue
                for k in range(bk, min(bk + size, nz)):
                    for j in range(bj, min(bj + size, ny)):
                        for i in range(bi, min(bi + size, nx)):
                            found = []
                            for di, dj, dk in corners:
                                key = (i + di) + (j + dj) * wide + (k + dk) * area
                                v = values.get(key)
                                if v is None:
                                    v = values[key] = _distance(local, origin[0] + (i + di) * cell, origin[1] + (j + dj) * cell,
                                                                origin[2] + (k + dk) * cell, join) or 1e-6
                                found.append(v)
                            if min(found) > 0 or max(found) < 0:
                                continue
                            sx = sy = sz = 0.0
                            count = 0
                            for a, b in sides:
                                va, vb = found[a], found[b]
                                if (va < 0) != (vb < 0):
                                    t = va / (va - vb)
                                    ca, cb = corners[a], corners[b]
                                    sx += ca[0] + (cb[0] - ca[0]) * t
                                    sy += ca[1] + (cb[1] - ca[1]) * t
                                    sz += ca[2] + (cb[2] - ca[2]) * t
                                    count += 1
                            spots[i + j * wide + k * area] = len(points)
                            points.append((origin[0] + (i + sx / count) * cell, origin[1] + (j + sy / count) * cell,
                                           origin[2] + (k + sz / count) * cell))
                            nearby.append(local)
    owned: dict[str, list] = {p.name: [] for p in parts}
    step = (1, wide, area)
    for key, mine in spots.items():
        inside = values[key] < 0
        for axis in range(3):
            other = values.get(key + step[axis])
            if other is None or (other < 0) == inside:
                continue
            a, b = step[(axis + 1) % 3], step[(axis + 2) % 3]
            ring_ = [spots.get(key - a - b), spots.get(key - b), mine, spots.get(key - a)]
            if None in ring_:
                continue
            if not inside:
                ring_.reverse()
            p0, p1, p2, p3 = (points[n] for n in ring_)
            mx, my, mz = ((p0[t] + p1[t] + p2[t] + p3[t]) / 4 for t in range(3))
            best, owner = 1e18, None
            for part, forms, _, cuts in nearby[mine]:
                d = min(f(mx, my, mz) for f in forms)
                for f in cuts:
                    d = max(d, -f(mx, my, mz))
                if d < best:
                    best, owner = d, part
            owned[owner.name] += [(p0, p1, p2), (p0, p2, p3)]
    return [(name, mesh) for name, mesh in owned.items() if mesh]
