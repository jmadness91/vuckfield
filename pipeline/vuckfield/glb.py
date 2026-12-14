"""glb post-processing."""
from __future__ import annotations

import hashlib
import json
import struct

from . import textures

JSON_CHUNK, BIN_CHUNK = 0x4E4F534A, 0x004E4942
REPEAT, MIRRORED_REPEAT, CLAMP_TO_EDGE = 10497, 33648, 33071
PNG = b"\x89PNG\r\n\x1a\n"  # a PNG's first bytes (textures.encoded gives a foliage card's as one, the rest JPEG)
# (where the texture reference sits, its key, the image name's suffix, textures.encoded's role)
SLOTS = (("pbr", "baseColorTexture", "", "base"), ("material", "normalTexture", "_N", "normal"),
         ("pbr", "metallicRoughnessTexture", "_ORM", "orm"), ("material", "occlusionTexture", "_ORM", "orm"))
# Vertex attributes trimesh writes as its own ("_" + the mesh's vertex_attributes key) that are glTF's: the terrain's
# grass (#159, meshes.GRASS_ATTRIBUTE: float VEC2, a second UV set the engine imports as UV channel 1)
ATTRIBUTES = {"_grass": "TEXCOORD_1"}


def _rename_attributes(doc: dict) -> None:
    for mesh in doc.get("meshes", []):
        for p in mesh.get("primitives", []):
            att = p.get("attributes", {})
            for old, new in ATTRIBUTES.items():
                if old in att:
                    if new in att:
                        raise ValueError(f"{mesh.get('name')}: both {old} and {new}")
                    att[new] = att.pop(old)


def wrap(x: str) -> tuple[int, int]:
    """(wrapS, wrapT) of material M_x's textures: mirrored in v for a textures.MIRROR_V material; clamped along an
    axis whose UVs never leave one tile (textures.ONE_TILE), so filtering and mips never blend the tile's two ends
    (the kerb's top with its deepest row, #127; a leaf card's spray with its other side, #158); else repeated."""
    one = textures.ONE_TILE.get(x, "")
    return (CLAMP_TO_EDGE if "u" in one else REPEAT,
            MIRRORED_REPEAT if x in textures.MIRROR_V else CLAMP_TO_EDGE if "v" in one else REPEAT)


def _pad(b: bytes, fill: bytes) -> bytes:
    return b + fill * (-len(b) % 4)


def name_images(glb: bytes) -> bytes:
    """Name every image after the material that uses it and its role: M_brick_red -> T_brick_red (base colour),
    T_brick_red_N (normal map), T_brick_red_ORM (occlusion, roughness, metallic: one image in both glTF slots).

    trimesh writes unnamed images, and Unreal's Interchange then names the textures by position
    (<file>_texture_<n>): add or remove a material and every later texture shifts, while re-imported
    materials keep pointing at the old names - walls showed the wrong textures. Stable names fix that and
    let the in-editor check confirm each material M_x shows texture T_x.

    Also (D76): a photographic material's maps are stored as the JPEG textures.encoded gives (trimesh writes PNG,
    several times larger for a photograph; a photographic foliage card's as the PNG it gives, #158); normal and ORM maps with the same bytes and sampler are stored once (the
    four door colours of a wall share its normal map), named after the first material by name that uses them, but a
    base colour never is (the in-editor check wants M_x to show its own T_x); and each texture takes its material's
    wrap (`wrap`: a MIRROR_V material's mirrored in v, a ONE_TILE axis clamped). And trimesh's own vertex attributes
    that are glTF's take their names (ATTRIBUTES: the terrain's grass is TEXCOORD_1, #159)."""
    magic, version, _ = struct.unpack("<4sII", glb[:12])
    json_len, json_type = struct.unpack("<II", glb[12:20])
    if magic != b"glTF" or json_type != JSON_CHUNK:
        raise ValueError("not a glb with a JSON first chunk")
    doc = json.loads(glb[20:20 + json_len])
    _rename_attributes(doc)
    rest = glb[20 + json_len:]
    if not doc.get("images"):  # nothing to name: the JSON re-serialised as before, the binary as it was
        body = _pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")
        head = struct.pack("<4sII", magic, version, 12 + 8 + len(body) + len(rest))
        return head + struct.pack("<II", len(body), json_type) + body + rest
    bin_len, bin_type = struct.unpack("<II", rest[:8])
    if bin_type != BIN_CHUNK:
        raise ValueError("a glb with images but no BIN chunk")
    blob = rest[8:8 + bin_len]
    views = doc["bufferViews"]

    def view_bytes(i: int) -> bytes:
        v = views[i]
        return blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]

    # What each material's texture slots should hold, materials in name order (so a shared image is named after
    # the first); the textures and images are then rebuilt from these, one per distinct (bytes, type, sampler).
    wanted = []
    for mat in sorted(doc.get("materials", []), key=lambda m: m.get("name", "")):
        x = mat.get("name", "").removeprefix("M_")
        pbr = mat.get("pbrMetallicRoughness", {})
        known = {key for _, key, _, _ in SLOTS}
        other = [k for k in (*mat, *pbr) if k.endswith("Texture") and k not in known] + list(mat.get("extensions", {}))
        if other:  # the textures are rebuilt from SLOTS: any other reference would be left pointing at nothing
            raise ValueError(f"{mat.get('name')}: texture references glb.name_images does not rebuild: {other}")
        for holder, key, suffix, role in SLOTS:
            ref = (pbr if holder == "pbr" else mat).get(key)
            if ref is None:
                continue
            old = doc["images"][doc["textures"][ref["index"]]["source"]]
            data = textures.encoded(x, role) if x else None
            mime = old["mimeType"] if data is None else "image/png" if data.startswith(PNG) else "image/jpeg"
            data = data if data is not None else view_bytes(old["bufferView"])
            # A base colour is never shared: the in-editor check expects M_x to show T_x itself; maps may be.
            wanted.append((ref, f"T_{x}{suffix}" if x else old.get("name", ""), data, mime, wrap(x),
                           x if role == "base" else None))

    # Rebuild the binary chunk: geometry views first, as they were (renumbered), then each distinct image.
    image_views = {img["bufferView"] for img in doc["images"]}
    remap, new_views, out = {}, [], bytearray()
    for i, v in enumerate(views):
        if i in image_views:
            continue
        remap[i] = len(new_views)
        new_views.append({**v, "byteOffset": len(out)})
        out += _pad(view_bytes(i), b"\0")
    for acc in doc.get("accessors", []):
        if "bufferView" in acc:
            acc["bufferView"] = remap[acc["bufferView"]]
        for part in ("indices", "values"):
            if part in acc.get("sparse", {}):
                acc["sparse"][part]["bufferView"] = remap[acc["sparse"][part]["bufferView"]]
    images, texs, index, samplers = [], [], {}, {}
    for ref, name, data, mime, wraps, own in wanted:
        key = (hashlib.sha256(data).hexdigest(), mime, wraps, own)
        if key not in index:
            new_views.append({"buffer": 0, "byteOffset": len(out), "byteLength": len(data)})
            out += _pad(data, b"\0")
            images.append({"bufferView": len(new_views) - 1, "mimeType": mime, "name": name})
            tex = {"source": len(images) - 1, "name": name}
            if wraps != (REPEAT, REPEAT):  # glTF's default: no sampler
                tex["sampler"] = samplers.setdefault(wraps, len(samplers))
            index[key] = len(texs)
            texs.append(tex)
        ref["index"] = index[key]
    doc["images"], doc["textures"], doc["bufferViews"] = images, texs, new_views
    if samplers:
        doc["samplers"] = [{"wrapS": s, "wrapT": t} for s, t in samplers]  # in the order first used
    doc["buffers"][0]["byteLength"] = len(out)

    body = _pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")  # JSON pads with spaces
    binary = bytes(out)
    total = 12 + 8 + len(body) + 8 + len(binary)
    return (struct.pack("<4sII", magic, version, total) + struct.pack("<II", len(body), JSON_CHUNK) + body
            + struct.pack("<II", len(binary), BIN_CHUNK) + binary)
