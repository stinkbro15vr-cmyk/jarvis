"""Read the shapes out of a binary FBX 3D model file (the kind game asset packs use). Just the meshes: no textures,
bones or animation. Returns triangles in millimetres, standing on z 0, facing -y."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _node(data: bytes, at: int, wide: bool):
    """(name, properties, children, where the next node starts), or None at a list's end."""
    if wide:
        end, count, _length = struct.unpack_from("<QQQ", data, at)
        at += 24
    else:
        end, count, _length = struct.unpack_from("<III", data, at)
        at += 12
    size = data[at]
    name = data[at + 1:at + 1 + size].decode("ascii", "replace")
    at += 1 + size
    if end == 0:
        return None
    props = []
    for _ in range(count):
        kind = chr(data[at])
        at += 1
        if kind in "YCIFDL":
            fmt = {"Y": "<h", "C": "<?", "I": "<i", "F": "<f", "D": "<d", "L": "<q"}[kind]
            props.append(struct.unpack_from(fmt, data, at)[0])
            at += struct.calcsize(fmt)
        elif kind in "fdlibc":
            length, encoding, packed = struct.unpack_from("<III", data, at)
            at += 12
            raw = data[at:at + packed]
            at += packed
            if encoding == 1:
                raw = zlib.decompress(raw)
            fmt = {"f": "f", "d": "d", "l": "q", "i": "i", "b": "?", "c": "B"}[kind]
            props.append(struct.unpack(f"<{length}{fmt}", raw[:length * struct.calcsize(fmt)]))
        elif kind in "SR":
            length = struct.unpack_from("<I", data, at)[0]
            at += 4
            props.append(data[at:at + length])
            at += length
        else:
            raise ValueError(f"unknown FBX property {kind!r}")
    children = []
    while at < end:
        child = _node(data, at, wide)
        if child is None:
            break
        children.append(child[:3])
        at = child[3]
    return name, props, children, end


def meshes(path: Path) -> list[tuple[str, list]]:
    """[(mesh name, [(x, y, z) triangle corners...])] in the file's own units and axes."""
    data = Path(path).read_bytes()
    if not data.startswith(b"Kaydara FBX Binary"):
        raise ValueError("only binary FBX files can be read")
    wide = struct.unpack_from("<I", data, 23)[0] >= 7500
    at, top = 27, []
    while at < len(data) - 160:
        found = _node(data, at, wide)
        if found is None:
            break
        top.append(found[:3])
        at = found[3]
    found_meshes = []
    for name, _, children in top:
        if name != "Objects":
            continue
        for kind, props, inner in children:
            if kind != "Geometry" or (len(props) > 2 and props[2] != b"Mesh"):
                continue
            parts = {n: p for n, p, _ in inner}
            points, order = parts.get("Vertices", [()])[0], parts.get("PolygonVertexIndex", [()])[0]
            corners = [tuple(points[i * 3:i * 3 + 3]) for i in range(len(points) // 3)]
            triangles, polygon = [], []
            for value in order:
                polygon.append(value if value >= 0 else ~value)
                if value < 0:
                    for k in range(1, len(polygon) - 1):
                        triangles.append((corners[polygon[0]], corners[polygon[k]], corners[polygon[k + 1]]))
                    polygon = []
            label = props[1].split(b"\x00")[0].decode("utf-8", "replace") if len(props) > 1 else "Mesh"
            found_meshes.append((label, triangles))
    return found_meshes


def standing(found: list, height: float = 120.0) -> list:
    """Turn the meshes so the tallest direction is up, scale to height millimetres, and stand them on z 0."""
    every = [v for _, tris in found for t in tris for v in t]
    low0 = [min(v[i] for v in every) for i in range(3)]
    span = [max(v[i] for v in every) - low0[i] or 1e-9 for i in range(3)]
    up = span.index(max(span))
    face = [v for name, tris in found if name.lower().startswith(("face", "head")) for t in tris for v in t]
    if face:  # a face sits at the top: that tells which way is up better than size does (arms out are as wide as tall)
        where = [abs((sum(v[i] for v in face) / len(face) - low0[i]) / span[i] - 0.5) for i in range(3)]
        up = where.index(max(where))
    if up == 1:  # y up (most game files): y becomes z, and z (towards you) becomes -y
        move = lambda v: (v[0], -v[2], v[1])  # noqa: E731
    elif up == 0:
        move = lambda v: (v[1], -v[2], v[0])  # noqa: E731
    else:
        move = lambda v: v  # noqa: E731
    turned = [(name, [tuple(move(v) for v in t) for t in tris]) for name, tris in found]
    every = [v for _, tris in turned for t in tris for v in t]
    low = [min(v[i] for v in every) for i in range(3)]
    high = [max(v[i] for v in every) for i in range(3)]
    grow = height / (high[2] - low[2])
    mid = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]
    return [(name, [tuple(tuple((v[i] - mid[i]) * grow for i in range(3)) for v in t) for t in tris]) for name, tris in turned]
