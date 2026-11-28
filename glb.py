"""Read the shapes out of a .glb 3D model (the kind Sketchfab gives). Just the meshes: no textures or animation.
Returns triangles standing on z 0, facing -y, scaled to a height in millimetres."""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

SIZES = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
FORMS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _matrix(node: dict) -> list:
    """The node's own placement as a 4x4 matrix (column by column, like glTF)."""
    if "matrix" in node:
        return list(node["matrix"])
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    return [(1 - 2 * (y * y + z * z)) * sx, (2 * (x * y + z * w)) * sx, (2 * (x * z - y * w)) * sx, 0,
            (2 * (x * y - z * w)) * sy, (1 - 2 * (x * x + z * z)) * sy, (2 * (y * z + x * w)) * sy, 0,
            (2 * (x * z + y * w)) * sz, (2 * (y * z - x * w)) * sz, (1 - 2 * (x * x + y * y)) * sz, 0, tx, ty, tz, 1]


def _times(a: list, b: list) -> list:
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def triangles(path: Path, budget: int = 160_000, extra: dict | None = None) -> list:
    """Every triangle in the model, placed where its nodes put it, in the file's own units (y up)."""
    data = Path(path).read_bytes()
    if data[:4] != b"glTF":
        raise ValueError("not a .glb file")
    at, info, blob = 12, None, b""
    while at < len(data):
        length, kind = struct.unpack_from("<II", data, at)
        chunk = data[at + 8:at + 8 + length]
        if kind == 0x4E4F534A:
            info = json.loads(chunk)
        elif kind == 0x004E4942:
            blob = chunk
        at += 8 + length
    if not info:
        raise ValueError("no model inside")
    if any(e in (info.get("extensionsRequired") or []) for e in ("KHR_draco_mesh_compression", "EXT_meshopt_compression")):
        raise ValueError("compressed models can't be read")
    views, accessors = info.get("bufferViews", []), info.get("accessors", [])

    def read(number: int) -> list:
        acc = accessors[number]
        view = views[acc["bufferView"]]
        width, kind = WIDTH[acc["type"]], acc["componentType"]
        step = view.get("byteStride") or width * SIZES[kind]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        form = "<" + FORMS[kind] * width
        return [struct.unpack_from(form, blob, start + i * step) for i in range(acc["count"])]

    out: list = []
    pictures: dict[int, int] = {}  # image number in the file -> slot (up to 4)
    uvs: list = []
    slots: list = []

    def picture_of(prim: dict) -> int:
        """Which of the (up to 4) pictures paints this primitive, or -1."""
        try:
            material = info["materials"][prim["material"]]
            texture = info["textures"][material["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
            image = texture.get("source", (texture.get("extensions") or {}).get("EXT_texture_webp", {}).get("source"))
        except (KeyError, IndexError, TypeError):
            return -1
        if image is None:
            return -1
        if image not in pictures and len(pictures) < 4:
            pictures[image] = len(pictures)
        return pictures.get(image, -1)

    total = sum(accessors[p["indices"]]["count"] // 3 if "indices" in p else accessors[p["attributes"]["POSITION"]]["count"] // 3
                for m in info.get("meshes", []) for p in m.get("primitives", []) if "POSITION" in p.get("attributes", {}))
    keep = max(1, math.ceil(total / budget))  # very detailed models are thinned to what the screen can draw

    def visit(number: int, parent: list) -> None:
        node = info["nodes"][number]
        place = _times(parent, _matrix(node))
        for prim in info["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            points = read(prim["attributes"]["POSITION"])
            moved = [(place[0] * x + place[4] * y + place[8] * z + place[12], place[1] * x + place[5] * y + place[9] * z + place[13],
                      place[2] * x + place[6] * y + place[10] * z + place[14]) for x, y, z in points]
            order = [i[0] for i in read(prim["indices"])] if "indices" in prim else list(range(len(points)))
            coords = read(prim["attributes"]["TEXCOORD_0"]) if extra is not None and "TEXCOORD_0" in prim["attributes"] else None
            slot = picture_of(prim) if coords else -1
            for t in range(0, len(order) - 2, 3 * keep):
                out.append((moved[order[t]], moved[order[t + 1]], moved[order[t + 2]]))
                if extra is not None:
                    uvs.append(tuple(tuple(coords[order[t + k]][:2]) for k in range(3)) if coords else ((0, 0),) * 3)
                    slots.append(slot)
        for child in node.get("children", []):
            visit(child, place)

    scene = info.get("scenes", [{}])[info.get("scene", 0)] if info.get("scenes") else {"nodes": range(len(info.get("nodes", [])))}
    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    for number in scene.get("nodes", []):
        visit(number, identity)
    if extra is not None:
        images = []
        for image in sorted(pictures, key=pictures.get):
            about = info["images"][image]
            if "bufferView" in about:
                view = views[about["bufferView"]]
                start = view.get("byteOffset", 0)
                images.append((about.get("mimeType", "image/png"), blob[start:start + view["byteLength"]]))
            else:
                images.append(("", b""))
        extra.update(uv=uvs, tex=slots, images=images)
    return out


def standing(tris: list, height: float = 110.0) -> list:
    """glTF is y up and faces +z: turn it to z up facing -y, fit it in height millimetres, and stand it on z 0."""
    turned = [tuple((v[0], -v[2], v[1]) for v in t) for t in tris]
    every = [v for t in turned for v in t]
    low = [min(v[i] for v in every) for i in range(3)]
    high = [max(v[i] for v in every) for i in range(3)]
    grow = height / max(high[2] - low[2], (high[0] - low[0]) * 0.8, (high[1] - low[1]) * 0.8, 1e-9)
    mid = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]
    return [tuple(tuple((v[i] - mid[i]) * grow for i in range(3)) for v in t) for t in turned]
