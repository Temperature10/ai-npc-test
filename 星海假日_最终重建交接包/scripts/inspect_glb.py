"""Print a compact structural summary of one or more .glb files (no third-party deps).

Usage: python scripts/inspect_glb.py path/to/a.glb [more.glb ...]
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError(f"{path} is not a GLB file")
    offset = 12
    doc: dict = {}
    binary = b""
    while offset < length:
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8 : offset + 8 + chunk_len]
        if chunk_type == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8"))
        elif chunk_type == 0x004E4942:
            binary = chunk
        offset += 8 + chunk_len
    return doc, binary


def mat_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return out


def node_matrix(node: dict) -> list[float]:
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    t = node.get("translation", [0, 0, 0])
    r = node.get("rotation", [0, 0, 0, 1])
    s = node.get("scale", [1, 1, 1])
    x, y, z, w = r
    rot = [
        1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0,
        2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0,
        2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0,
        0, 0, 0, 1,
    ]
    scale = [s[0], 0, 0, 0, 0, s[1], 0, 0, 0, 0, s[2], 0, 0, 0, 0, 1]
    trans = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1]
    return mat_mul(trans, mat_mul(rot, scale))


def transform(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def summarize(path: Path) -> None:
    doc, binary = read_glb(path)
    print(f"=== {path.name}  ({path.stat().st_size / 1e6:.1f} MB)")
    print("  extensionsUsed:", doc.get("extensionsUsed", []), "required:", doc.get("extensionsRequired", []))
    print(f"  nodes={len(doc.get('nodes', []))} meshes={len(doc.get('meshes', []))} "
          f"materials={len(doc.get('materials', []))} textures={len(doc.get('textures', []))} "
          f"images={len(doc.get('images', []))} skins={len(doc.get('skins', []))}")
    views = doc.get("bufferViews", [])
    for i, img in enumerate(doc.get("images", [])):
        size = views[img["bufferView"]]["byteLength"] if "bufferView" in img else 0
        dims = ""
        if "bufferView" in img and binary:
            view = views[img["bufferView"]]
            blob = binary[view.get("byteOffset", 0) : view.get("byteOffset", 0) + view["byteLength"]]
            if blob[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", blob[16:24])
                dims = f"{w}x{h}"
            elif blob[:2] == b"\xff\xd8":
                idx = 2
                while idx < len(blob) - 9:
                    if blob[idx] != 0xFF:
                        idx += 1
                        continue
                    marker = blob[idx + 1]
                    seg_len = struct.unpack(">H", blob[idx + 2 : idx + 4])[0]
                    if marker in (0xC0, 0xC1, 0xC2):
                        h, w = struct.unpack(">HH", blob[idx + 5 : idx + 9])
                        dims = f"{w}x{h}"
                        break
                    idx += 2 + seg_len
        print(f"   image[{i}] {img.get('mimeType')} {size / 1e6:.2f} MB {dims} name={img.get('name')}")
    accessors = doc.get("accessors", [])
    for anim in doc.get("animations", []):
        duration = 0.0
        for sampler in anim.get("samplers", []):
            acc = accessors[sampler["input"]]
            if "max" in acc:
                duration = max(duration, float(acc["max"][0]))
        print(f"   animation '{anim.get('name')}' channels={len(anim.get('channels', []))} duration={duration:.2f}s")
    nodes = doc.get("nodes", [])
    scenes = doc.get("scenes", [])
    roots = scenes[doc.get("scene", 0)]["nodes"] if scenes else []
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    tri_count = 0

    def visit(idx: int, parent: list[float]) -> None:
        nonlocal tri_count
        node = nodes[idx]
        world = mat_mul(parent, node_matrix(node))
        if "mesh" in node:
            for prim in doc["meshes"][node["mesh"]]["primitives"]:
                acc = accessors[prim["attributes"]["POSITION"]]
                if "indices" in prim:
                    tri_count += accessors[prim["indices"]]["count"] // 3
                else:
                    tri_count += acc["count"] // 3
                if "min" not in acc:
                    continue
                mn, mx = acc["min"], acc["max"]
                for cx in (mn[0], mx[0]):
                    for cy in (mn[1], mx[1]):
                        for cz in (mn[2], mx[2]):
                            p = transform(world, (cx, cy, cz))
                            for k in range(3):
                                lo[k] = min(lo[k], p[k])
                                hi[k] = max(hi[k], p[k])
        for child in node.get("children", []):
            visit(child, world)

    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    for root in roots:
        visit(root, identity)
    if lo[0] != math.inf:
        size = [hi[k] - lo[k] for k in range(3)]
        print(f"  bbox min={[round(v, 3) for v in lo]} max={[round(v, 3) for v in hi]} size={[round(v, 3) for v in size]}")
    print(f"  triangles~{tri_count}")
    root_names = [nodes[r].get("name") for r in roots]
    print("  root nodes:", root_names[:12])


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        summarize(Path(arg))
