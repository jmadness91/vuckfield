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


def test_the_landmark_colour_is_written_linear_so_it_shows_brick_red():
    """#16: glTF's baseColorFactor is linear. The sRGB red written as it was rendered salmon in Unreal."""
    doc = _doc(trimesh.Scene([meshes._finish(trimesh.creation.box(), "landmark")]).export(file_type="glb"))
    (m,) = doc["materials"]
    linear = m["pbrMetallicRoughness"]["baseColorFactor"][:3]
    srgb = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in linear]
    assert np.allclose(srgb, (0.75, 0.18, 0.12), atol=0.02), srgb


def test_a_base_colour_is_never_shared_even_when_two_materials_have_the_same_pixels():
    """The in-editor check wants M_x to show T_x itself (vuckfield_ue._measure_materials): identical normal or ORM
    maps may be stored once (glb.name_images, D76), base colours may not."""
    from PIL import Image
    img = Image.new("RGB", (8, 8), (120, 60, 40))
    parts = []
    for name in ("M_a", "M_b"):
        m = trimesh.creation.box()
        m.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(m.vertices), 2)),
                                                 material=trimesh.visual.material.PBRMaterial(
                                                     name=name, baseColorTexture=img))
        parts.append(m)
    doc = _doc(glb.name_images(trimesh.Scene(parts).export(file_type="glb")))
    shown = {m["name"]: doc["images"][doc["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
                                      ["source"]]["name"] for m in doc["materials"]}
    assert shown == {"M_a": "T_a", "M_b": "T_b"}


def test_a_texture_slot_name_images_does_not_rebuild_is_an_error():
    """name_images rebuilds the textures from the slots it knows (glb.SLOTS); any other reference would be left
    pointing at a texture that is gone."""
    import pytest
    from PIL import Image
    m = trimesh.creation.box()
    img = Image.new("RGB", (4, 4), (10, 20, 30))
    m.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(m.vertices), 2)), material=trimesh.visual.material.PBRMaterial(
        name="M_x", baseColorTexture=img, emissiveTexture=img))
    with pytest.raises(ValueError, match="emissiveTexture"):
        glb.name_images(trimesh.Scene([m]).export(file_type="glb"))
