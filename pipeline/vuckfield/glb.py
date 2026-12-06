"""glb post-processing."""
from __future__ import annotations

import json
import struct


def name_images(glb: bytes) -> bytes:
    """Name every image after the material that uses it (M_brick_red -> T_brick_red).

    trimesh writes unnamed images, and Unreal's Interchange then names the textures by position
    (<file>_texture_<n>): add or remove a material and every later texture shifts, while re-imported
    materials keep pointing at the old names - walls showed the wrong textures. Stable names fix that and
    let the in-editor check confirm each material M_x shows texture T_x."""
    magic, version, _ = struct.unpack("<4sII", glb[:12])
    json_len, json_type = struct.unpack("<II", glb[12:20])
    if magic != b"glTF" or json_type != 0x4E4F534A:
        raise ValueError("not a glb with a JSON first chunk")
    doc = json.loads(glb[20:20 + json_len])
    rest = glb[20 + json_len:]
    for mat in doc.get("materials", []):
        tex = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if tex is not None and mat.get("name"):
            image = doc["images"][doc["textures"][tex["index"]]["source"]]
            image["name"] = "T_" + mat["name"].removeprefix("M_")
    body = json.dumps(doc, separators=(",", ":")).encode()
    body += b" " * (-len(body) % 4)  # chunks are 4-byte aligned; JSON pads with spaces
    head = struct.pack("<4sII", magic, version, 12 + 8 + len(body) + len(rest))
    return head + struct.pack("<II", len(body), json_type) + body + rest
