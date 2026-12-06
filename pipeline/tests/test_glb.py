import json
import struct

import numpy as np
import trimesh

from vuckfield import glb, meshes


def _doc(data: bytes) -> dict:
    n = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + n])


def test_images_are_named_after_their_materials_and_the_glb_still_loads(tmp_path):
    parts = [meshes._finish(trimesh.creation.box(), name, uv_m=np.zeros((8, 2))) for name in ("brick_red", "render")]
    parts.append(meshes._finish(trimesh.creation.box(), "landmark"))  # flat colour: no image to name
    raw = trimesh.Scene(parts).export(file_type="glb")
    named = glb.name_images(raw)
    doc = _doc(named)
    by_material = {m["name"]: doc["images"][doc["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]["name"]
                   for m in doc["materials"] if "baseColorTexture" in m.get("pbrMetallicRoughness", {})}
    assert by_material == {"M_brick_red": "T_brick_red", "M_render": "T_render"}
    assert struct.unpack("<I", named[8:12])[0] == len(named) and len(named) % 4 == 0
    (tmp_path / "x.glb").write_bytes(named)
    assert len(trimesh.load(tmp_path / "x.glb", force="scene").geometry) == 3
