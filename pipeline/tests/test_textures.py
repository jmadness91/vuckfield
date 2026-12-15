"""Photographic walls (D76) on a synthetic set, so they are tested in CI too (which has no texture sets), and the
wall rule: which building gets which wall."""
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

from vuckfield import glb, meshes, photos, roofs, textures
from vuckfield.osm import Way
from vuckfield.region import REGIONS_DIR


def _brick_set(d, courses=8, w=512, h=256):
    """Synthetic stretcher-bond brick maps: light mortar joints, a groove for each in the normal map (OpenGL), rough
    bricks and dark joints in AO. The image tiles, with `courses` courses."""
    y, x = np.mgrid[0:h, 0:w]
    hs, bl = h / courses, 3 * h / courses  # a stretcher is three courses long
    row = (y // hs).astype(int)
    shift = np.where(row % 2, bl / 2, 0)
    bed = (y % hs) < 4
    perp = ((x + shift) % bl) < 4
    joint = bed | perp
    rng = np.random.default_rng(5)
    shade = rng.uniform(0.8, 1.2, (courses, int(w / bl) + 2))[row, ((x + shift) // bl).astype(int)]
    colour = np.where(joint[..., None], [190, 182, 168], np.array([150, 70, 52]) * shade[..., None])
    normal = np.zeros((h, w, 3)) + [128, 128, 255]
    normal[bed & ~perp] = [128, 170, 230]
    rough = np.where(joint, 230, 200)
    ao = np.where(joint, 150, 245)
    maps = {"color": colour, "normal": normal, "roughness": rough, "ao": ao}
    d.mkdir(parents=True)
    pins = {}
    for role, a in maps.items():
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB" if a.ndim == 3 else "L")
        im.save(d / f"{role}.png")
        pins[role] = hashlib.sha256((d / f"{role}.png").read_bytes()).hexdigest()
    return pins


@pytest.fixture
def photo_walls(tmp_path, monkeypatch):
    """Every wall kind made from one synthetic brick set (render and boards without its joints), as if fetched."""
    pins = _brick_set(tmp_path / "test-bricks")
    s = photos.PhotoSet("test-bricks", "test", "bricks", "", "CC0 1.0", "",
                        tuple((r, f"{r}.png", pins[r]) for r in photos.ROLES))
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    monkeypatch.setattr(photos, "SETS", {s.id: s})
    kinds = {k: photos.Kind(s.id, 8, 0.075, (2.4, 1.2), None, 0.85, True) for k in ("brick_red", "brick_buff",
                                                                                      "tile_hung")}
    kinds |= {k: photos.Kind(s.id, None, None, (2.4, 1.2), (226, 224, 216), 0.9, False) for k in ("render",
                                                                                                 "render_cream")}
    kinds["weatherboard"] = photos.Kind(s.id, 8, 0.15, (2.4, 1.2), (226, 224, 214), 0.75, False)
    monkeypatch.setattr(photos, "KINDS", kinds)
    monkeypatch.delenv("VUCKFIELD_PHOTOS", raising=False)
    textures.clear_caches()
    yield s
    textures.clear_caches()


def _seam_ok(a):
    """Wrapping a tile must look like an ordinary boundary inside it (test_textures_tile_seamlessly's rule)."""
    for img in (a, a.transpose(1, 0, 2)):
        seam = np.abs(img[0] - img[-1]).mean()
        interior = np.abs(np.diff(img, axis=0)).mean(axis=(1, 2)).max()
        if seam > 1.05 * interior + 1:
            return False
    return True


def test_a_photographic_wall_tile_is_one_bay_by_one_storey_and_wraps(photo_walls):
    base, normal, rough, occ = photos.wall_tile("brick_red", 3.0, 2.7, 128, 128)
    assert base.shape == (128, 128, 3) and normal.shape == (128, 128, 3) and rough.shape == occ.shape == (128, 128)
    assert _seam_ok(base * 255)
    assert np.allclose(np.linalg.norm(normal * 2 - 1, axis=2), 1, atol=1e-3)  # unit normals
    assert rough.mean() == pytest.approx(0.85, abs=0.01)                       # pulled to the kind's roughness
    for kind in ("render", "weatherboard"):                                    # crossfaded, not cut at joints
        assert _seam_ok(photos.wall_tile(kind, 3.0, 2.7, 128, 128)[0] * 255), kind
    photos.wall_tile.cache_clear()
    assert np.array_equal(base, photos.wall_tile("brick_red", 3.0, 2.7, 128, 128)[0])  # deterministic


def test_courses_keep_their_bond_across_the_bay_edge(photo_walls):
    """Cutting every course at a joint near the tile's edge lined all the perpend joints up there: one vertical
    seam up the wall every 3 m. Each course keeps its own place, so a column of joints never runs a storey high."""
    base = photos.wall_tile("brick_red", 3.0, 2.7, 256, 256)[0]
    luma = base.mean(axis=2)
    mortar = luma > np.percentile(luma, 75)  # the light joints
    column = mortar.mean(axis=0)              # each column's share of mortar
    assert column.max() < 0.75                # no column is mortar (nearly) all the way up


def test_photographic_materials_have_normal_and_orm_maps_and_procedural_ones_do_not(photo_walls):
    base, normal, orm = textures.maps("facade_brick_red")
    assert base.size == normal.size == (textures.PHOTO_PX, textures.PHOTO_PX) and orm.size == (512, 512)
    assert textures.source("facade_brick_red") == "test:bricks"
    a, o = np.asarray(base, float), np.asarray(orm, float)
    rows, cols = a.shape[:2]

    def at(img, x_m, y_m):  # metres across the bay and up from the floor
        h, w = img.shape[:2]
        return img[h - 1 - int(y_m / textures.STOREY_M * h), int(x_m / textures.BAY_M * w)]
    glass, brick = at(a, 1.2, 1.4), at(a, 0.3, 1.4)
    assert glass.sum() < brick.sum() and glass[2] > glass[0]                 # the window is where the UVs expect it
    assert at(o, 1.2, 1.4)[1] < 0.1 * 255 < at(o, 0.3, 1.4)[1]               # glass smooth, brick rough
    assert textures.maps("roof_clay")[1] is None and textures.source("roof_clay") == "procedural"
    clad = textures.maps("facade_tile_hung")[0]
    assert clad.size == (textures.PHOTO_PX, 4 * textures.PHOTO_PX)           # three storeys of cladding over brick


def _doc(data: bytes) -> dict:
    n = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + n])


def test_the_glb_stores_photographic_maps_as_named_jpegs_once_each(photo_walls, tmp_path):
    names = ["brick_red", "door_brick_red_0", "door_brick_red_1", "facade_tile_hung", "roof_clay"]
    parts = [meshes._finish(trimesh.creation.box(), n, uv_m=np.zeros((8, 2))) for n in names]
    out = glb.name_images(trimesh.Scene(parts).export(file_type="glb"))
    doc = _doc(out)
    images = {i["name"]: i["mimeType"] for i in doc["images"]}
    assert images == {**{f"T_{n}{s}": "image/jpeg" for n in ("brick_red", "facade_tile_hung")
                         for s in ("", "_N", "_ORM")},
                      "T_door_brick_red_0": "image/jpeg", "T_door_brick_red_1": "image/jpeg",
                      "T_door_brick_red_0_N": "image/jpeg", "T_door_brick_red_0_ORM": "image/jpeg",  # shared
                      "T_roof_clay": "image/png"}
    mats = {m["name"]: m for m in doc["materials"]}
    tex = doc["textures"]
    door = [mats[f"M_door_brick_red_{k}"] for k in (0, 1)]
    assert door[0]["normalTexture"] == door[1]["normalTexture"]
    for m in mats.values():  # ORM is one texture in both slots
        if "occlusionTexture" in m:
            assert m["occlusionTexture"]["index"] == m["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]
    mirrored = {tex[i]["name"] for i, t in enumerate(tex) if "sampler" in t}
    assert mirrored == {"T_facade_tile_hung", "T_facade_tile_hung_N", "T_facade_tile_hung_ORM"}
    assert doc["samplers"] == [{"wrapS": glb.REPEAT, "wrapT": glb.MIRRORED_REPEAT}]
    assert struct.unpack("<I", out[8:12])[0] == len(out) and len(out) % 4 == 0
    (tmp_path / "x.glb").write_bytes(out)
    loaded = trimesh.load(tmp_path / "x.glb", force="scene")
    assert len(loaded.geometry) == len(names)
    sizes = {g.visual.material.name: g.visual.material.normalTexture.size for g in loaded.geometry.values()
             if getattr(g.visual.material, "normalTexture", None) is not None}
    assert sizes["M_facade_tile_hung"] == (textures.PHOTO_PX, 4 * textures.PHOTO_PX)


def test_a_set_is_used_whole_as_pinned_or_not_at_all(photo_walls, monkeypatch):
    (photos.TEXTURES_DIR / photo_walls.id / "ao.png").write_bytes(b"changed")
    textures.clear_caches()
    with pytest.raises(RuntimeError, match="pinned"):
        textures.maps("brick_red")                                   # never a silent fallback
    (photos.TEXTURES_DIR / photo_walls.id / "ao.png").unlink()
    textures.clear_caches()
    with pytest.raises(RuntimeError, match="lacks"):
        textures.maps("brick_red")                                   # half a set: an error too
    for f in (photos.TEXTURES_DIR / photo_walls.id).iterdir():
        f.unlink()
    (photos.TEXTURES_DIR / photo_walls.id).rmdir()
    textures.clear_caches()
    assert textures.source("brick_red") == "procedural"              # absent: procedural (CI)
    assert textures.maps("brick_red")[1] is None


def test_without_photos_every_wall_is_procedural(photo_walls, monkeypatch):
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    assert set(textures.sources().values()) == {"procedural"}
    assert textures.image("facade_weatherboard").size == (textures.SIZE, 4 * textures.SIZE)


# --- which wall --------------------------------------------------------------------------------------------------

def _house(i, kind="house", **tags):
    return Way(i, {"building": kind, **tags}, [(40, 40), (50, 40), (50, 48), (40, 48), (40, 40)])


PITCHED = roofs.Roof("gabled", 30.0, 5.2, 3.0, "lidar")


def test_cladding_only_on_houses_of_two_storeys_under_a_pitched_roof():
    clad = {"tile_hung", "weatherboard"}
    three = roofs.Roof("gabled", 30.0, 8.5, 3.0, "lidar")
    flat = roofs.Roof("flat", 30.0, 5.2, 0.0, "lidar")
    got = Counter(meshes.wall_material(_house(i), PITCHED) for i in range(1, 5001))
    assert 0.18 < (got["tile_hung"] + got["weatherboard"]) / 5000 < 0.26                     # HOUSE_WALLS: 22 %
    for way, roof in [(_house(i, "retail"), PITCHED) for i in range(1, 400)] + \
                     [(_house(i), three) for i in range(1, 400)] + [(_house(i), flat) for i in range(1, 400)] + \
                     [(_house(i, shop="bakery"), PITCHED) for i in range(1, 400)]:
        assert meshes.wall_material(way, roof) not in clad
    others = Counter(meshes.wall_material(_house(i, "retail"), PITCHED) for i in range(1, 5001))
    assert set(others) == {"brick_red", "brick_buff", "render", "render_cream"}


def test_tags_win():
    assert meshes.wall_material(_house(1, **{"building:material": "brick", "building:colour": "yellow"})) == \
        "brick_buff"
    assert meshes.wall_material(_house(1, **{"building:material": "render", "building:colour": "cream"})) == \
        "render_cream"
    assert meshes.wall_material(_house(1, **{"building:facade:material": "wood"}), PITCHED) == "weatherboard"
    assert meshes.wall_material(_house(1, **{"building:material": "tiles"}), PITCHED) == "tile_hung"


def test_the_halves_of_a_semi_take_one_wall():
    """As for roofs (#63, D60): one draw for a semi or a terrace, from its lowest id; a member's tag is the group's."""
    west = [i for i in range(1, 300) if meshes.wall_material(_house(i), PITCHED) == "tile_hung"][0]
    east = [i for i in range(west + 1, 600) if meshes.wall_material(_house(i), PITCHED) == "render"][0]
    ways = [Way(west, {"building": "house"}, [(40, 40), (48, 40), (48, 49), (40, 49), (40, 40)]),
            Way(east, {"building": "house"}, [(48, 40), (56, 40), (56, 49), (48, 49), (48, 40)])]
    assert meshes.wall_choices(ways, lambda w: PITCHED) == {west: "tile_hung", east: "tile_hung"}
    ways[1].tags["building:material"] = "brick"
    assert meshes.wall_choices(ways, lambda w: PITCHED) == {west: "brick_red", east: "brick_red"}


def test_a_clad_house_has_its_door_in_the_brick_below():
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    way = _house(7)
    street = __import__("shapely").box(30, 30, 60, 36)  # a road 4 m south of the house
    names = {m.visual.material.name for m in meshes.building_meshes(
        [way], region, surface, street=street, roads=street, walls={7: "weatherboard"})}
    assert "M_weatherboard" in names and "M_facade_weatherboard" in names
    assert any(n.startswith("M_door_brick_red_") for n in names)


def test_a_clad_houses_plain_walls_are_brick_below_its_first_floor():
    """#84: a clad house's narrow end wall (too short for windows) was clad from its eaves to the ground. Its plain
    walls below the first floor are its ground storey's brick, the cladding above; nothing clad below that line."""
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    # a 1.2 m step in the outline at the north-east corner: two short walls without windows
    way = Way(7, {"building": "house"}, [(40, 40), (50, 40), (50, 46.8), (48.8, 46.8), (48.8, 48), (40, 48), (40, 40)])
    ground = surface.sample(45, 44).item()
    fitted = {7: roofs.Roof("gabled", ground, 5.4, 3.0, "lidar")}
    parts = {m.visual.material.name: m for m in meshes.building_meshes([way], region, surface, fitted,
                                                                         walls={7: "tile_hung"})}
    first = ground + 5.4 / 2  # two storeys of 2.7 m from the floor
    clad = parts["M_tile_hung"]
    walls = np.abs(clad.face_normals[:, 1]) < 0.5
    assert clad.triangles[walls][:, :, 1].min() >= first - 1e-6               # cladding only above the first floor
    brick = parts["M_brick_red"]
    up = brick.triangles[np.abs(brick.face_normals[:, 1]) < 0.5][:, :, 1]
    assert up.max() == pytest.approx(first) and (up.min(axis=1) < first - 1).any()  # brick below it, to the plinth


def test_a_clad_facade_three_storeys_high_is_clad_to_its_eaves_not_mirrored():
    """Review of #76: a clad house's facade can count three storeys (a taller wing's eave, a slope at its front), and
    a two-storey texture mirrored past its top drew the third upside down. The texture holds CLAD_STOREYS of
    cladding: v stays inside it."""
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    way = _house(9)
    tall = {9: roofs.Roof("gabled", surface.sample(45, 44).item(), 8.1, 3.0, "lidar")}  # eaves three storeys up
    parts = {m.visual.material.name: m for m in meshes.building_meshes([way], region, surface, tall,
                                                                         walls={9: "tile_hung"})}
    v = parts["M_facade_tile_hung"].visual.uv[:, 1]
    assert v.max() == pytest.approx(3 / (1 + textures.CLAD_STOREYS), abs=0.02)
    assert v.max() <= 1.0


@pytest.mark.parametrize("region", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))  # every region, as defined
def test_no_built_clad_facade_reaches_past_its_texture(region):
    """The same on the real build (the review's measure: 1,745 m2 past it before the fix): every clad facade's v is
    within its texture's storeys, the plinth below the floor aside (v < 0, mirrored onto the ground storey's brick).
    Each triangle by its highest corner: a facade triangle runs from the foot to the eaves, so its mean v saw only 56
    of the 295 past it on the old harlands build."""
    import regions
    if not regions.built(region):
        pytest.skip(f"{region} not built")
    scene = trimesh.load(regions.path(region) / "buildings.glb", force="scene")
    past = 0.0
    for g in scene.geometry.values():
        if g.visual.material.name in {f"M_{n}" for n in textures.MIRROR_V}:
            v = g.visual.uv[g.faces][:, :, 1].max(axis=1)
            past += float(g.area_faces[v > 1.0 + 1e-6].sum())
    assert past == 0.0


def test_a_house_with_a_three_storey_wing_is_not_clad():
    """Coordinator's review of #76: a block with a three-storey part drew weatherboarded. A complex roof's own eave is
    its lowest wing's: cladding goes by the highest eaves (meshes._top_eave)."""
    frame = roofs.Frame(45.0, 44.0, 1.0, 0.0, 5.0, 4.0)
    tall_wing = roofs.Roof("complex", 30.0, 5.0, 4.0, "lidar",
                           wings=(roofs.Wing(frame, "gabled", 5.0, 3.0), roofs.Wing(frame, "gabled", 7.6, 3.0)))
    assert meshes._top_eave(tall_wing) == 7.6
    assert not any(meshes.wall_material(_house(i), tall_wing) in ("tile_hung", "weatherboard") for i in range(1, 400))


def test_houses_of_different_heights_side_by_side_draw_their_own_walls():
    """One wall for houses built as one (like ridges and like highest eaves), not for a two-storey house against a
    taller part, which roof_pairs joins by their lowest eaves."""
    ways = [Way(1, {"building": "house"}, [(40, 40), (48, 40), (48, 49), (40, 49), (40, 40)]),
            Way(2, {"building": "house"}, [(48, 40), (56, 40), (56, 49), (48, 49), (48, 40)])]
    low = roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar")
    taller = roofs.Roof("gabled", 30.0, 5.4, 4.8, "lidar")  # eaves within 1 m, ridge 2.2 m higher
    roof = {1: low, 2: taller}
    assert len(meshes.roof_pairs(ways, lambda w: roof[w.id])) == 1   # one roof material suits them
    assert meshes.wall_groups(ways, lambda w: roof[w.id]) == []      # but each draws its own wall
    assert len(meshes.wall_groups(ways, lambda w: low)) == 1
    # A semi's halves fitted as mirrored gables of different eaves, ridges level: still one house, one wall.
    mirrored = {1: roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar"), 2: roofs.Roof("gabled_x", 30.0, 6.6, 1.4, "lidar")}
    assert len(meshes.wall_groups(ways, lambda w: mirrored[w.id])) == 1


def test_bricks_and_mortar_are_coloured_apart(photo_walls, monkeypatch):
    """Coordinator's review of #76: one pull for the whole wall left Bricks085 a greyed pink from afar, its pale joints
    a third of it. Bricks (saturated) and mortar (grey) each go to their own colour."""
    k = photos.KINDS["brick_red"]
    monkeypatch.setitem(photos.KINDS, "brick_red", photos.Kind(k.set_id, k.courses, k.course_m, k.size_m,
                                                               (152, 70, 46), 0.85, True, mortar=(150, 143, 130)))
    photos.wall_tile.cache_clear()
    base = photos.wall_tile("brick_red", 3.0, 2.7, 512, 512)[0].reshape(-1, 3) * 255
    sat = (base.max(axis=1) - base.min(axis=1)) / np.maximum(base.max(axis=1), 1e-6)
    bricks, mortar = base[sat > 0.3].mean(axis=0), base[sat <= np.percentile(sat, 5)].mean(axis=0)
    assert np.allclose(bricks, (152, 70, 46), atol=12), bricks
    assert np.allclose(mortar, (150, 143, 130), atol=25), mortar  # the joints are thin: their pixels blend


def _joint_rows(base, n):
    """For each of the tile's n bed joints, how many rows around it are mortar-light."""
    luma = base.mean(axis=2).mean(axis=1)
    light = luma > (luma.max() + luma.min()) / 2
    h = len(luma)
    per = h / n
    return [int(light[np.round(j * per + np.arange(-per / 2, per / 2)).astype(int) % h].sum()) for j in range(n)]


def test_the_storey_seam_is_one_joint_wide_where_the_photographs_courses_are_uneven(tmp_path, monkeypatch):
    """#84 (the owner's look at the walls-76 pairs): a faint lighter course every storey on plain brick from afar. The
    tile's courses were cut on an even grid from the photograph, whose joints are a few rows either way of it, and at
    the storey seam two courses that are not neighbours in it meet: one joint's half and most of another's, a joint
    twice as wide. Cut course by course at each one's own joint, the seam is a joint like the others."""
    rows, h, w, courses = np.mgrid[0:256, 0:512], 256, 512, 8
    y, x = rows
    tops = np.arange(courses) * h / courses + np.array([0, 3, -2, 3, -3, 1, -3, 2])  # joints off an even grid
    d = np.min(np.abs((y[..., None] - tops[None, None, :] + h / 2) % h - h / 2), axis=-1)
    bed = d < 2.5
    colour = np.where(bed[..., None], [200, 195, 185], [140, 66, 50])
    ao = np.where(bed, 150, 245)
    pins = {}
    (tmp_path / "uneven").mkdir()
    for role, a in {"color": colour, "normal": np.zeros((h, w, 3)) + [128, 128, 255], "roughness": np.full((h, w), 200),
                    "ao": ao}.items():
        Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB" if np.ndim(a) == 3 else "L").save(
            tmp_path / "uneven" / f"{role}.png")
        pins[role] = hashlib.sha256((tmp_path / "uneven" / f"{role}.png").read_bytes()).hexdigest()
    st = photos.PhotoSet("uneven", "test", "uneven", "", "CC0 1.0", "", tuple((r, f"{r}.png", pins[r]) for r in photos.ROLES))
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    monkeypatch.setattr(photos, "SETS", {st.id: st})
    monkeypatch.setattr(photos, "KINDS", {"brick_red": photos.Kind(st.id, courses, 0.075, (2.4, 1.2), None, 0.85, True)})
    monkeypatch.delenv("VUCKFIELD_PHOTOS", raising=False)
    textures.clear_caches()
    try:
        base = photos.wall_tile("brick_red", 3.0, 2.7, 512, 720)[0]  # 36 courses of 20 rows; 36 % 8: a seam splice
    finally:
        textures.clear_caches()
    widths = _joint_rows(base, 36)
    assert widths[0] <= np.median(widths[1:]) + 1, widths  # (the even grid: 5 rows against 3)


def test_paint_keeps_the_photographs_light_and_shade_in_the_targets_hue(photo_walls, monkeypatch):
    """#84: weatherboard pulled to white per channel kept WoodSiding009's yellow-green in its grain (a mint cast in the
    previews). Painted (paint=1), every pixel has the target's hue: its colour in linear light is the target's
    scaled, so only light and shade vary."""
    k = photos.KINDS["weatherboard"]
    target = (226, 224, 214)
    monkeypatch.setitem(photos.KINDS, "weatherboard", photos.Kind(k.set_id, k.courses, k.course_m, k.size_m, target,
                                                                  0.75, False, laps=0.45, paint=1.0))
    photos.wall_tile.cache_clear()
    base = photos.wall_tile("weatherboard", 3.0, 2.7, 256, 256)[0].reshape(-1, 3)
    lin = photos._srgb_to_linear(base)
    lin = lin[(base.max(axis=1) < 0.999) & (lin.sum(axis=1) > 0.02)]     # (unclipped, not black)
    tgt = photos._srgb_to_linear(np.array(target) / 255)
    chroma = lin / lin.sum(axis=1, keepdims=True)
    assert np.abs(chroma - tgt / tgt.sum()).max() < 0.005
    assert lin.sum(axis=1).std() > 0.05                                    # the grain and the laps' shadows stay



# --- roofs (#95) ---------------------------------------------------------------------------------------------------

def _roof_photo(d, courses=9, w=512, h=512, band=60):
    """A synthetic roof photograph: a green ridge band across its top (nothing of it may be drawn), then `courses`
    courses of uneven heights, each with the dark shadow under its lower edge, its tiles 40 px wide, staggered."""
    rng = np.random.default_rng(9)
    heights = rng.uniform(0.85, 1.15, courses)
    tops = band + np.concatenate([[0.0], np.cumsum(heights / heights.sum() * (h - band - 8))])
    y, x = np.mgrid[0:h, 0:w]
    colour = np.zeros((h, w, 3)) + [160, 80, 60]
    ao = np.full((h, w), 240.0)
    colour[y < band] = [40, 200, 40]
    for c in range(courses + 1):
        shadow = (y >= tops[c] - 5) & (y < tops[c])
        colour[shadow], ao[shadow] = [50, 25, 20], 90
    for c in range(courses):
        gap = (y >= tops[c]) & (y < tops[c + 1]) & (((x + 20 * c) % 40) < 3)
        colour[gap], ao[gap] = [60, 30, 24], 110
    maps = {"color": colour, "normal": np.zeros((h, w, 3)) + [128, 128, 255], "roughness": np.full((h, w), 200.0),
            "ao": ao}
    d.mkdir(parents=True)
    pins = {}
    for role, a in maps.items():
        Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB" if a.ndim == 3 else "L").save(d / f"{role}.png")
        pins[role] = hashlib.sha256((d / f"{role}.png").read_bytes()).hexdigest()
    return pins


@pytest.fixture
def photo_roofs(photo_walls, tmp_path, monkeypatch):
    """Every roof covering made from one synthetic roof photograph (its ridge band above its courses)."""
    pins = _roof_photo(tmp_path / "test-roof")
    s = photos.PhotoSet("test-roof", "test", "roof", "", "CC0 1.0", "", tuple((r, f"{r}.png", pins[r])
                                                                              for r in photos.ROLES))
    monkeypatch.setattr(photos, "SETS", {**photos.SETS, s.id: s})
    kinds = dict(photos.KINDS)
    kinds["roof_clay"] = photos.Kind(s.id, 10, 0.11, (3.5, 3.5), None, 0.75, True, span=(0.15, 0.99))
    kinds["roof_slate"] = photos.Kind(s.id, 10, 0.2, (3.0, 3.0), None, 0.6, True, span=(0.15, 0.99))
    kinds["roof_felt"] = photos.Kind(s.id, None, None, (20.0, 20.0), (64, 64, 66), 0.9, False)
    kinds["roof_metal"] = photos.Kind(s.id, None, None, (2.5, 2.5), (146, 151, 150), 0.5, False, paint=1.0)
    monkeypatch.setattr(photos, "KINDS", kinds)
    textures.clear_caches()
    yield s
    textures.clear_caches()


def test_a_roof_tile_is_whole_courses_from_below_the_photographs_ridge(photo_roofs):
    """The roof photograph's courses are found where they are (uneven), below its ridge band: the tile is 20 courses
    of 110 mm, each ending in its shadow at the tile's foot and every 1/20 of it above, and nothing of the band."""
    base = photos.wall_tile("roof_clay", 2.2, 2.2, 160, 160)[0] * 255
    assert ((base[..., 1] - base[..., 0]) > 40).mean() < 1e-3            # no ridge band: it was green
    luma = base.mean(axis=2).mean(axis=1)
    for k in range(20):  # each course's shadow on the joint at its edges (cut through its middle), light between
        rows = luma[k * 8:(k + 1) * 8]
        assert max(rows[0], rows[7]) < rows[2:6].min() - 10, k
    assert _seam_ok(base)


def test_roofs_are_photographic_with_their_sets_and_procedural_without(photo_roofs, monkeypatch):
    for name in ("roof_clay", "roof_slate", "roof_felt", "roof_metal", "roof_ridge_clay", "roof_ridge_slate"):
        base, normal, orm = textures.maps(name)
        assert normal is not None and orm is not None, name
        assert textures.source(name) == ("drawn" if name in textures.RIDGES else "test:roof")
    assert textures.maps("roof_clay")[0].size == (textures.PHOTO_PX, textures.PHOTO_PX)
    assert textures.maps("roof_ridge_clay")[0].size == textures.RIDGE_PX
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    for name in ("roof_clay", "roof_metal", "roof_ridge_slate"):
        assert textures.maps(name)[1] is None and textures.source(name) == "procedural"


def test_a_ridge_tile_is_round_from_its_apex_to_its_bedding():
    """The cap's texture (v from the apex, the image's bottom row, to its bedding, the top rows): the normal map leans
    the surface back towards the apex there and away from it at the round's foot; tiles RIDGE_TILE_M long, each with a
    mortar joint, so four repeat exactly along the tile."""
    base, normal, rough, occ, metal = textures._ridge("roof_ridge_clay", 360, 64)
    ny = normal[..., 1] * 2 - 1
    assert ny[-1].mean() < -0.3 and ny[int(64 * 0.25)].mean() > 0.4      # rows run from the bedding to the apex
    cols = np.abs(np.diff(base.mean(axis=2)[-10], append=base.mean(axis=2)[-10, :1])) > 30
    assert cols.sum() == 8                                                 # 4 joints, each with two edges


def test_a_stretched_roof_draws_its_tiles_wider(photo_roofs, monkeypatch):
    """Kind.stretch (#95: the clay photograph's tiles are taller than a UK plain tile's 165 x 100 mm face): the same
    courses, their tiles drawn that much wider, so half as many gaps across the tile at 2."""
    import dataclasses

    def gaps(stretch):
        monkeypatch.setitem(photos.KINDS, "roof_clay", dataclasses.replace(photos.KINDS["roof_clay"], stretch=stretch))
        photos.wall_tile.cache_clear()
        base = photos.wall_tile("roof_clay", 2.2, 2.2, 320, 320)[0] * 255
        row = base[4 * 16 + 8].mean(axis=1)  # the middle of the fifth of 20 courses (16 px each)
        dark = row < row.mean() - 20
        return int((dark & ~np.roll(dark, 1)).sum())
    plain, wide = gaps(1.0), gaps(2.0)
    assert plain >= 8 and wide == pytest.approx(plain / 2, abs=1)


# --- the maps made once and kept on disk (#125) ---------------------------------------------------------------------

def _decode(data: bytes) -> np.ndarray:
    import io
    return np.asarray(Image.open(io.BytesIO(data)))


def test_disk_cache_holds_the_encoders_bytes_and_builds_read_them(photo_walls, tmp_path, monkeypatch):
    """#125: a map kept on disk is the JPEG made in memory, byte for byte, in an entry named for the material, its key
    and the role; a later build (a fresh process: memory caches cleared) reads the entry rather than making it again,
    and maps() is what the entries decode to (what the glb stores); a procedural material is never kept."""
    names = ("brick_red", "facade_tile_hung", "door_brick_red_1")
    made = {(n, r): textures.encoded(n, r) for n in names for r in textures.MAP_ROLES}
    sizes = {n: [m.size for m in textures.maps(n)] for n in names}
    d = tmp_path / "made"
    monkeypatch.setattr(textures, "DISK_CACHE", d)
    textures.clear_caches()
    for (n, r), data in made.items():
        assert textures.encoded(n, r) == data
        assert (d / f"{n}-{textures.key(n)}.{r}.jpg").read_bytes() == data
    assert len(list(d.iterdir())) == len(made)  # and no temporary file left
    for n in names:
        got = textures.maps(n)
        assert [m.size for m in got] == sizes[n]
        for m, r in zip(got, textures.MAP_ROLES):
            assert np.array_equal(np.asarray(m), _decode(made[n, r]))
    assert textures.encoded("paving", "base") is None and textures.maps("paving")[1] is None
    assert len(list(d.iterdir())) == len(made)
    # A later build reads what is there, making nothing: an entry changed on disk is what it gets, in both.
    other = made["facade_tile_hung", "base"]
    (d / f"brick_red-{textures.key('brick_red')}.base.jpg").write_bytes(other)
    textures.clear_caches()
    def unmade(name):
        pytest.fail(f"{name} made again")
    unmade.cache_clear = lambda: None
    monkeypatch.setattr(textures, "_made", unmade)
    assert textures.encoded("brick_red", "base") == other
    assert np.array_equal(np.asarray(textures.maps("brick_red")[0]), _decode(other))
    assert all(textures.encoded(n, r) == made[n, r] for n, r in made if (n, r) != ("brick_red", "base"))


def test_disk_cache_keeps_the_first_entry_written(photo_walls, tmp_path, monkeypatch):
    """#125: builds running at once may each make an entry; the first written stays and the others read it, so every
    build agrees on its bytes (#135: a map made twice can differ by a level); an entry is linked whole from a
    temporary file, never half-written; the material's entries of that role from other inputs go, all else stays."""
    d = tmp_path / "made"
    d.mkdir()
    monkeypatch.setattr(textures, "DISK_CACHE", d)
    old = d / "brick_red-0000000000000000.base.jpg"
    others = [d / "brick_red-0000000000000000.normal.jpg", d / "brick_buff-0000000000000000.base.jpg",
              d / "facade_brick_red-0000000000000000.base.jpg"]
    for f in [old, *others]:
        f.write_bytes(b"other inputs")
    p = textures._keep("brick_red", "base", b"first")
    assert p == d / f"brick_red-{textures.key('brick_red')}.base.jpg" and p.read_bytes() == b"first"
    assert textures._keep("brick_red", "base", b"second") == p and p.read_bytes() == b"first"
    assert not old.exists() and all(f.read_bytes() == b"other inputs" for f in others)
    assert sorted(f.name for f in d.iterdir()) == sorted([p.name, *(f.name for f in others)])
    # An old entry another build is reading (Windows refuses to delete it) stays, for a later build to remove.
    import pathlib
    held, unlink = others[1], pathlib.Path.unlink

    def refused(self, *a, **k):
        if self == held:
            raise PermissionError(32, "in use by another process")
        return unlink(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "unlink", refused)
    q = textures._keep("brick_buff", "base", b"buff")
    assert q.read_bytes() == b"buff" and held.exists()
    monkeypatch.setattr(pathlib.Path, "unlink", unlink)
    # A build that found no entry, made the map and then lost the race to another build reads the winner's.
    winner, made = d / f"brick_red-{textures.key('brick_red')}.normal.jpg", textures._jpeg

    def racing(im, role):
        out = made(im, role)
        if role == "normal":
            winner.write_bytes(b"the other build's")
        return out
    monkeypatch.setattr(textures, "_jpeg", racing)
    assert textures.encoded("brick_red", "normal") == b"the other build's"
    assert textures.encoded("brick_red", "orm") == winner.with_name(winner.name.replace("normal", "orm")).read_bytes()


def test_disk_cache_key_changes_with_each_input(photo_walls, tmp_path, monkeypatch):
    """#125: an entry's key changes when what makes the maps does, each input once: the code (KEY_CODE, each file), a
    package, the material, each kind it is made of (both storeys of a clad facade), its set's pinned files; and not
    for the same code checked out with CRLF line ends."""
    import dataclasses
    import importlib.metadata
    from pathlib import Path

    name = "facade_tile_hung"
    base = textures.key(name)
    here = Path(textures.__file__).parent
    code = tmp_path / "code"
    code.mkdir()
    for f in ("textures.py", "photos.py"):
        (code / f).write_bytes((here / f).read_bytes().replace(b"\r\n", b"\n"))
    imported = textures._code_key(here)
    assert textures.CODE_KEY == imported == textures._code_key(code)
    for f in ("textures.py", "photos.py"):
        text = (code / f).read_bytes()
        (code / f).write_bytes(text.replace(b"\n", b"\r\n"))
        assert textures._code_key(code) == imported, f"{f} with CRLF"
        (code / f).write_bytes(text + b"x = 1\n")
        assert textures._code_key(code) != imported, f"{f} changed"
        # A process keeps the key of the code it imported: the files edited under it (a rebase mid-build) change
        # nothing until the next process.
        monkeypatch.setattr(textures, "__file__", str(code / "textures.py"))
        textures.clear_caches()
        assert textures.key(name) == base, f"{f} edited after import"
        monkeypatch.setattr(textures, "__file__", str(here / "textures.py"))
        (code / f).write_bytes(text)
    version = importlib.metadata.version
    for p in ("numpy", "scipy", "pillow"):
        monkeypatch.setattr(importlib.metadata, "version", lambda q, p=p: "0" if q == p else version(q))
        assert textures._code_key(code) != imported, p
    monkeypatch.setattr(importlib.metadata, "version", version)
    assert textures._code_key(code) == imported
    monkeypatch.setattr(textures, "CODE_KEY", b"other code")
    assert textures.key(name) != base
    monkeypatch.setattr(textures, "CODE_KEY", imported)
    assert textures.key(name) == base

    def key_now():
        textures.clear_caches()
        return textures.key(name)
    made_of_brick = ("brick_red", "facade_brick_red", "door_brick_red_0", "door_brick_red_1")  # one kind each
    assert len({base, *(textures.key(n) for n in made_of_brick)}) == 1 + len(made_of_brick)
    kinds = photos.KINDS
    for k in ("tile_hung", "brick_red"):  # the cladding and the ground storey under it
        monkeypatch.setattr(photos, "KINDS", {**kinds, k: dataclasses.replace(kinds[k], roughness=0.5)})
        assert key_now() != base, k
    monkeypatch.setattr(photos, "KINDS", kinds)
    s = photo_walls
    files = ((s.files[0][0], s.files[0][1], "0" * 64), *s.files[1:])
    monkeypatch.setattr(photos, "SETS", {s.id: dataclasses.replace(s, files=files)})
    assert key_now() != base


def test_disk_cache_is_the_command_lines_alone(tmp_path, monkeypatch):
    """#125: in a process of its own (the tests, which swap sets and parameters no key can see) maps are made in
    memory; the command line, which every build runs through (build changed, the Unreal check's pipeline), keeps them
    in build/textures."""
    import subprocess
    import sys
    from pathlib import Path

    from vuckfield import cli
    from vuckfield import region

    out = subprocess.run([sys.executable, "-c", "from vuckfield import textures; print(textures.DISK_CACHE)"],
                         capture_output=True, text=True, cwd=Path(textures.__file__).parents[1])
    assert out.returncode == 0 and out.stdout.strip() == "None", out.stderr
    monkeypatch.setattr(textures, "DISK_CACHE", None)
    monkeypatch.setattr(cli, "REGIONS_DIR", tmp_path)  # nothing to list: other tests' worlds come and go
    assert cli.main(["regions"]) == 0
    assert textures.DISK_CACHE == region.BUILD_DIR.parent / "textures"


def test_disk_cache_key_covers_the_code_maps_are_made_by():
    """#125: the key hashes textures.py and photos.py and three packages' versions, so the maps must be made by those
    alone: what the two import from the pipeline is each other, and region's CACHE_DIR (where the sets are; their
    pinned files are in the key); from outside the standard library, numpy, scipy and Pillow."""
    import ast
    import sys
    from pathlib import Path

    assert set(textures.KEY_CODE) == {"textures.py", "photos.py"}
    assert set(textures.KEY_PACKAGES) == {"numpy", "scipy", "pillow"}
    here = Path(textures.__file__).parent
    outside = set()
    for f in ("textures.py", "photos.py"):
        for node in ast.walk(ast.parse((here / f).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                outside |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and not node.level:
                outside.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                names = {a.name for a in node.names}
                if node.module == "region":
                    assert names == {"CACHE_DIR"}, f
                elif node.module:
                    assert node.module in ("textures", "photos"), (f, node.module)
                else:
                    assert names <= {"textures", "photos"}, (f, names)
    assert outside - set(sys.stdlib_module_names) == {"numpy", "scipy", "PIL"}


# --- paved surfaces and the kerb (#127 step 2) -----------------------------------------------------------------------

def test_the_glb_clamps_an_axis_that_never_leaves_one_tile_and_mirrors_v_as_before():
    """#127 step 2 (review note 4): each texture takes its material's wrap (glb.wrap). The kerb's v and the ridge
    caps' v (textures.ONE_TILE) are clamped, so a filter or a mip never blends the kerb's top with its deepest row;
    the platform edge's u likewise; a MIRROR_V facade mirrors v; the rest repeat, with no sampler (glTF's default)."""
    assert glb.wrap("kerb") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("roof_ridge_clay") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("platform_edge") == (glb.CLAMP_TO_EDGE, glb.REPEAT)
    assert glb.wrap("platform_wall") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("facade_tile_hung") == (glb.REPEAT, glb.MIRRORED_REPEAT)
    assert glb.wrap("paving") == glb.wrap("tarmac") == (glb.REPEAT, glb.REPEAT)
    names = ["kerb", "paving", "facade_tile_hung", "roof_ridge_slate", "platform_edge"]
    parts = [meshes._finish(trimesh.creation.box(), n, uv_m=np.zeros((8, 2))) for n in names]
    doc = _doc(glb.name_images(trimesh.Scene(parts).export(file_type="glb")))
    tex, samplers = doc["textures"], doc["samplers"]
    for m in doc["materials"]:
        x = m["name"][2:]
        refs = [m["pbrMetallicRoughness"].get("baseColorTexture"), m.get("normalTexture"),
                m["pbrMetallicRoughness"].get("metallicRoughnessTexture")]
        for ref in filter(None, refs):
            t = tex[ref["index"]]
            got = (glb.REPEAT, glb.REPEAT) if "sampler" not in t else \
                (samplers[t["sampler"]]["wrapS"], samplers[t["sampler"]]["wrapT"])
            assert got == glb.wrap(x), (x, t["name"])
    assert len(samplers) == len({(s["wrapS"], s["wrapT"]) for s in samplers}) == 3  # one each, none a default


def test_the_pavings_sets_colours_and_kerb_are_the_ones_chosen():
    """#127 step 2 (D127.3), named here (review note 1: a test that reads a constant cannot catch a change to it): the
    pinned set each piece is drawn from, at what mean and wear; the flags' scale and colour; the kerb's units, depth
    and face, its foot at the road's level (streets' kerb height over the carriageway)."""
    from vuckfield import streets
    assert textures.PAVED == ("footway", "paving", "path") == streets.SURFACES
    assert {n: photos.KINDS[n].set_id for n in textures.PAVED} == {
        "footway": "ambientcg-Asphalt031", "paving": "polyhaven-concrete_pavement_02",
        "path": "polyhaven-gravel_ground_01"}
    assert (photos.FOOTWAY_MEAN, photos.PAVING_MEAN, photos.PATH_MEAN) == ((92, 92, 90), (150, 146, 138), (126, 110, 84))
    assert min(photos.FOOTWAY_MEAN) > max(photos.TARMAC_MEAN)  # a footway a little lighter than the road
    assert textures.FOOTWAY_VARY == 0.12 < textures.TARMAC_VARY
    k = photos.KINDS["paving"]
    assert (k.size_m, k.paint, k.ao, k.flatten_m) == ((2.7, 2.7), 0.5, 0.6, 0.15)  # 450 mm flags, 6 x 6 a tile
    assert {n: (photos.KINDS[n].size_m, photos.KINDS[n].flatten_m) for n in ("footway", "path")} == {
        "footway": ((1.0, 1.0), 0.1), "path": ((3.0, 3.0), 0.08)}
    assert (textures.KERB_UNIT_M, textures.KERB_UNITS, textures.KERB_V_M) == (0.915, 4, 0.3)  # BS 7263's 915 mm
    assert textures.KERB_FACE_M == pytest.approx(streets.KERB_M)


def test_each_paved_piece_has_a_material_drawn_at_its_photographs_scale(monkeypatch):
    """The pieces of streets' paving (footway, paving, path) each have a material whose tile, the metres its UVs are
    scaled by, is the scale its photograph is drawn at, from a pinned CC0 set; the kerb is drawn, in the flags' company,
    one tile down (v never wraps). Without the sets (CI) each is procedural, the footway and the path at the same
    mean as their photographs (the footway's wear and the path beside the grass draw alike either way)."""
    for name in textures.PAVED:
        kind = photos.KINDS[name]
        assert meshes._tile(name) == textures.FLAT[name] == kind.size_m[0] == kind.size_m[1], name
        s = photos.SETS[kind.set_id]
        assert s.licence == "CC0 1.0" and {r for r, _, _ in s.files} == set(photos.ROLES), name
        assert all(len(p) == 64 for _, _, p in s.files), name
        assert textures._wall_kinds(name) == (name,)
    assert textures._wall_kinds("kerb") == ("paving",) and textures.ONE_TILE["kerb"] == "v"
    assert meshes._tile("kerb") == (textures.KERB_UNITS * textures.KERB_UNIT_M, textures.KERB_V_M)
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    try:
        assert {textures.source(n) for n in (*textures.PAVED, "kerb")} == {"procedural"}
        means = {n: np.asarray(textures.image(n), float).reshape(-1, 3).mean(axis=0) for n in ("footway", "path")}
        kerb = np.asarray(textures.image("kerb"), float)
        flags = np.asarray(textures.image("paving"), float).mean(axis=2)
    finally:
        textures.clear_caches()
    # within the half level the image's uint8 floors off (scaled to the mean: path 0.50 off; as made, 0.98)
    assert np.allclose(means["footway"], photos.FOOTWAY_MEAN, atol=0.51)
    assert np.allclose(means["path"], photos.PATH_MEAN, atol=0.51)
    assert kerb.shape[1] == 16 * kerb.shape[0]  # 3.66 m by 0.3 m: its joints a few pixels wide
    joints = flags.mean(axis=0) < 0.85 * np.median(flags.mean(axis=0))  # dark columns: the joints across u
    assert (joints & ~np.roll(joints, 1)).sum() == 6  # 450 mm flags, 6 a 2.7 m tile, procedural too
    face = np.flipud(kerb.mean(axis=2))[int(0.15 * kerb.shape[0]):int(0.3 * kerb.shape[0])].mean(axis=0)  # 45-90 mm
    dark = face < 0.8 * np.median(face)
    # the joints' shade painted into the colour (no normal map without the sets): 0.34 of the face, unshaded 0.61
    assert face[dark].mean() < 0.45 * face[~dark].mean()


DRIVE_SET = "ambientcg-PavingStones118"


def test_the_drive_wears_red_clay_pavers_at_their_photographs_scale():
    """#172 (D172.1), named here: a house's drive is red clay pavers in a herringbone, ambientCG PavingStones118 at its
    own 1.75 m (175 x 58 mm a paver), its mean a redder, darker clay than photographed (about the footway's lightness),
    flattened as the flags are, with their share of the occlusion; the drive's UVs are scaled by that tile."""
    k = photos.KINDS["drive"]
    assert (k.set_id, k.courses, k.course_m, k.size_m, k.colour, k.roughness, k.joints, k.ao, k.paint, k.flatten_m) == (
        DRIVE_SET, None, None, (1.75, 1.75), (126, 80, 64), 0.85, False, 0.6, 0.0, 0.15)
    assert photos.DRIVE_MEAN == (126, 80, 64)
    lum = np.array([0.2126, 0.7152, 0.0722])
    assert abs(lum @ photos.DRIVE_MEAN - lum @ photos.FOOTWAY_MEAN) < 5
    assert meshes._tile("drive") == textures.FLAT["drive"] == textures.DRIVE_TILE_M == 1.75
    assert textures.SPECS["drive"] == textures.Spec(1.75, 0.85)
    assert textures._wall_kinds("drive") == ("drive",)
    s = photos.SETS[DRIVE_SET]
    assert (s.source, s.asset, s.licence) == ("ambientcg", "PavingStones118", "CC0 1.0")
    assert {r: p for r, _, p in s.files} == {
        "color": "1500d9841f174b8171d5af3d8fb5bf2f2162044df17733a66985c9f8f4f11996",
        "normal": "124c567cf8b0dfd52b9ef836c02425106cb49f902b786dfc4c76f95ce7aeb6f2",
        "roughness": "43351a10f2ef97c27d37fb1f6e5897b99c055525ea34b97adbae570c7667a1c5",
        "ao": "6da8fd3373c56a9e1bd6a365ac945051d646bc452f5f1295d1175189fe35a3fd"}


def test_without_its_set_the_drive_is_pavers_in_stretcher_bond_at_their_mean(monkeypatch):
    """Without the set (CI) the drive is procedural: DRIVE_COURSES courses of DRIVE_UNITS pavers a tile (175 x 58 mm),
    each course half a paver along from the last, a joint round every paver, at the photographed pavers' mean (a build
    without the set draws the drive's colour)."""
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    try:
        assert textures.source("drive") == "procedural"
        img = np.asarray(textures.image("drive"), float)
    finally:
        textures.clear_caches()
    assert (textures.DRIVE_COURSES, textures.DRIVE_UNITS) == (30, 10)
    assert np.allclose(img.reshape(-1, 3).mean(axis=0), photos.DRIVE_MEAN, atol=0.51)
    joint = img[..., 0] - img[..., 1] < 17  # the joints' grey (red - green 5-7) against the clay's red (38-54)
    bed = joint.mean(axis=1) > 0.5
    starts = np.flatnonzero(bed & ~np.roll(bed, 1))
    assert len(starts) == 30
    perpends = []
    for a, b in zip(starts, np.roll(starts, -1)):
        row = joint[(a + (b - a) % len(bed) // 2) % len(bed)]  # a row across the middle of the course
        cols = np.flatnonzero(row & ~np.roll(row, 1))
        assert len(cols) == 10
        perpends.append(cols[0] % (img.shape[1] / 10))
    unit = img.shape[1] / 10
    steps = np.abs((np.diff(perpends) + unit / 2) % unit - unit / 2)  # how far along each course is from the last
    assert np.allclose(steps, unit / 2, atol=1.01)


def test_the_drive_is_its_photograph_when_the_set_is_there():
    """With the set in the cache, the drive is drawn from it: its source in the manifest is the set, its colour at
    DRIVE_MEAN (in linear light, where Kind.colour pulls it), its relief and joints from the set's normal and occlusion
    maps."""
    if not photos.available(DRIVE_SET):
        pytest.skip("the drive's set is not in the cache")
    textures.clear_caches()
    try:
        assert textures.source("drive") == "ambientcg:PavingStones118"
        assert textures.sources()["drive"] == "ambientcg:PavingStones118"
        base, nrm, rough, occ, _ = (np.asarray(m, float) for m in textures._photo_arrays("drive"))
    finally:
        textures.clear_caches()
    assert base.shape[:2] == (textures.PHOTO_PX, textures.PHOTO_PX)
    lin = photos._srgb_to_linear(base / 255).reshape(-1, 3).mean(axis=0)
    assert np.allclose(lin, photos._srgb_to_linear(np.array(photos.DRIVE_MEAN, np.float32) / 255), rtol=0.005)
    assert nrm[..., :2].std() > 0.02 and occ.min() < 0.9 < occ.mean() < 1.0
    ao = float(photos.load(DRIVE_SET, "ao").mean())  # 0.93: kept at 0.6 of its depth, 0.96 (rv172: all of it, 0.93)
    assert abs((1 - occ.mean()) - 0.6 * (1 - ao)) < 0.01
    assert abs(rough.mean() - 0.85) < 0.02


def _upright_kerb():
    """The kerb's maps upright (row 0 the kerb's top), with each row's metres down and each column's metres along."""
    base, nrm, rough, occ, _ = textures._kerb(*textures.KERB_PX)
    px_u, px_v = textures.KERB_PX
    d = (np.arange(px_v) + 0.5) / px_v * textures.KERB_V_M
    u = (np.arange(px_u) + 0.5) / px_u * textures.KERB_UNITS * textures.KERB_UNIT_M
    return np.flipud(base).mean(axis=2), np.flipud(nrm), np.flipud(occ), d, u


def test_the_kerb_is_units_with_their_joints_an_arris_and_a_darker_foot():
    """KERB_UNITS units along the tile, a joint starting each (so the tile's seam is a joint), each unit its own tone;
    the top KERB_ARRIS_M rounded (the normal map tilts it towards the kerb's top, the image's bottom as stored: v = 0
    there), the face flat, and the foot darker from 4 cm above the road (KERB_FACE_M down) on."""
    luma, nrm, occ, d, u = _upright_kerb()
    unit, n = textures.KERB_UNIT_M, textures.KERB_UNITS
    face = (d > textures.KERB_ARRIS_M) & (d < textures.KERB_FACE_M - 0.04)
    cols = luma[face].mean(axis=0)
    dark = cols < 0.75 * np.median(cols)  # a joint (92 grey) against the units (about 150, each its own tone)
    starts = u[dark & ~np.roll(dark, 1)]
    du = u[1] - u[0]
    assert len(starts) == n and dark[0]
    assert np.all(np.abs(starts - unit * np.round(starts / unit)) < du)  # every KERB_UNIT_M, from 0
    assert np.all(np.abs(u[dark] - unit * np.floor(u[dark] / unit) - textures.KERB_JOINT_M / 2)
                  <= textures.KERB_JOINT_M / 2 + du)  # each a joint wide
    tones = [luma[face][:, (np.floor(u / unit) == k) & ~dark].mean() for k in range(n)]
    assert max(tones) - min(tones) > 15  # each unit its own: 21.8 levels apart (its speckle alone leaves under 15)
    green = nrm[..., 1] - 0.5  # OpenGL: + is up the image as stored, which is down the kerb
    assert green[d < 0.6 * textures.KERB_ARRIS_M][:, ~dark].mean() < -0.1  # the arris faces up, out of the face
    assert abs(green[face][:, ~dark].mean()) < 0.02
    arris = d < 0.6 * textures.KERB_ARRIS_M
    assert luma[arris][:, ~dark].mean() > 1.03 * luma[face][:, ~dark].mean()  # worn pale
    red = nrm[..., 0] - 0.5  # + leans along u
    edges = dark ^ np.roll(dark, 1)  # a joint's two sides: its walls lean in
    assert np.abs(red[face][:, edges]).mean() > 10 * np.abs(red[face][:, ~dark & ~edges]).mean()
    foot = (d > textures.KERB_FACE_M) & (d < textures.KERB_FACE_M + 0.03)
    assert luma[foot][:, ~dark].mean() < 0.85 * luma[face][:, ~dark].mean()
    assert occ[foot].mean() < occ[face].mean()


def _ring(n, r=5.0, c=(0.0, 0.0), first=0):
    """n points round a circle, counter-clockwise, and its closed chain of edges (indices from `first`)."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    xy = np.column_stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)])
    return xy, np.column_stack([np.arange(n), (np.arange(n) + 1) % n]) + first


def test_rim_starts_marks_one_vertex_on_each_closed_rim_with_no_split():
    """A closed rim with no split vertex (and every vertex one rim edge in, one out) gets one start, where it turns
    least, among equal turns its first by x then y, whatever order its edges and vertices come in; a rim already
    split, an open chain, a vertex where two rims touch (two in, two out: a split of its own in surface_mesh) get
    none."""
    a, ea = _ring(12)                       # its first by x: angle 180 deg, index 6
    b, eb = _ring(8, c=(30, 0), first=12)   # split at 15 by the caller
    c = np.array([[50.0, 0], [51, 0], [52, 1]])
    ec = np.array([[20, 21], [21, 22]])     # open
    xy = np.vstack([a, b, c])
    rim = np.vstack([ea, eb, ec])
    split = np.zeros(len(xy), bool)
    split[15] = True
    assert np.nonzero(textures.rim_starts(rim, xy, split))[0].tolist() == [6]
    assert np.nonzero(textures.rim_starts(rim, xy))[0].tolist() == [6, 16]
    rng = np.random.default_rng(3)
    perm = rng.permutation(len(xy))  # perm[new] = old
    inv = np.argsort(perm)
    got = textures.rim_starts(inv[rim][rng.permutation(len(rim))], xy[perm])
    assert sorted(perm[np.nonzero(got)[0]].tolist()) == [6, 16]
    # Two rings touching at one vertex: it has two edges in and two out, so neither ring needs a start.
    d, ed = _ring(6, c=(10, 0))   # its index 3 is (5, 0)... moved onto ring a's index 0, (5, 0)
    ed = np.where(ed == 3, -1, ed + 12)
    ed = np.where(ed == -1, 0, ed)
    xy2 = np.vstack([a, d])
    assert not textures.rim_starts(np.vstack([ea, ed]), xy2).any()
    assert not textures.rim_starts(np.empty((0, 2), int), xy2).any()
    # A ring that runs straight on at one vertex starts there (no shading break), not at a 2 degree bend first by x.
    e = np.array([[0.0, 0], [2, 0], [4, 0], [6, 1], [4, 2], [0, 2], [-0.0175, 1]])  # straight on at (2, 0)
    ee = np.column_stack([np.arange(7), (np.arange(7) + 1) % 7])
    assert np.nonzero(textures.rim_starts(ee, e))[0].tolist() == [1]


def test_kerb_uv_runs_along_each_chain_of_the_top_and_down_from_it():
    """u is metres along the kerb's top (its slope included) from where its chain starts, the same for a skirt vertex
    and the one under it; v metres down from the top, held under KERB_V_M (one tile). A closed rim must be split
    first; a vertex starting two edges is an error; an edge from a vertex to itself (a face whose corners merged) is
    let be."""
    top = np.array([[0.0, 0, 10.0], [4, 0, 10.3], [4, 4, 10.3], [0, 4, 10.0], [0, 0, 10.0]])  # 4 = 0, split
    rim = np.array([[0, 1], [1, 2], [2, 3], [3, 4]])
    depth = np.array([0.2, 0.15, 0.2, 0.9, 0.2])
    low = top - np.column_stack([np.zeros((5, 2)), depth])
    uv = textures.kerb_uv(rim, top, low)
    side = np.hypot(4.0, 0.3)
    want_u = np.array([0, side, side + 4, 2 * side + 4, 2 * side + 8])
    assert np.allclose(uv[:5, 0], want_u) and np.allclose(uv[5:, 0], want_u)
    assert np.allclose(uv[:5, 1], 0)
    assert np.allclose(uv[5:, 1], np.minimum(depth, textures.KERB_V_M * (1 - 1e-3)))
    assert uv[8, 1] < textures.KERB_V_M
    # The same rim given in another order, and with a self-loop at a vertex of its own.
    loop_top = np.vstack([top, [[9.0, 9, 10]]])
    loop_rim = np.vstack([rim[::-1], [[5, 5]]])
    got = textures.kerb_uv(loop_rim, loop_top, np.vstack([low, [[9.0, 9, 9.8]]]))
    assert np.allclose(got[:5, 0], want_u)
    with pytest.raises(ValueError, match="closed"):
        textures.kerb_uv(np.array([[0, 1], [1, 2], [2, 3], [3, 0]]), top[:4], low[:4])
    with pytest.raises(ValueError, match="two rim edges"):
        textures.kerb_uv(np.array([[0, 1], [0, 2]]), top[:3], low[:3])


def test_a_kerbs_uvs_run_along_its_top_round_every_rim_surface_mesh_draws():
    """On a street surface as streets.surface_mesh draws it (a ring round a hole, a bend, a spike, cut by the region's
    edge), within every skirt triangle u changes by the length of the top between its corners and no more (it never
    wraps round a closed rim: each has its start), and v is how far each corner lies under the top above it."""
    from vuckfield import streets
    from vuckfield.region import Region
    from vuckfield.terrain import Terrain
    r = Region(id="t", name="t", min_e=0, min_n=0, max_e=200, max_n=200, origin_e=100, origin_n=100,
               mesh_spacing_m=2.0)
    e, n = -9.5 + np.arange(220), 209.5 - np.arange(220)
    ee, nn = np.meshgrid(e, n)
    surface = meshes.TerrainSurface(r, Terrain(10 + 2 * np.sin(ee / 7) + 1.5 * np.cos(nn / 5), west=-10.0,
                                               north=210.0, res=1.0))
    from shapely.geometry import Point, Polygon
    ring = Point(60, 60).buffer(20, quad_segs=16).difference(Point(60, 60).buffer(16, quad_segs=16))
    spike = Polygon([(120, 60), (180, 60), (180, 80), (150.4, 80), (150.2, 95), (150.0, 80), (120, 80)])
    edge = Point(190, 150).buffer(25, quad_segs=8)  # crosses the region's east edge: an open chain
    for geom in (ring, spike, edge):
        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, "paving")
        _assert_skirt_uv_runs_along_its_top(mesh, "paving")
        # Where u restarts (two skirt vertices at one place with different u): the ring's two circles once each;
        # the spike only at its corners, which already split (none more); none on the edge's open chain.
        v3, uv = np.asarray(mesh.vertices), np.asarray(mesh.visual.uv) * textures.FLAT["paving"]
        side = np.unique(mesh.faces[np.abs(mesh.face_normals[:, 1]) < 0.1].ravel())
        top = side  # every skirt vertex, by place
        _, place = np.unique(np.round(v3[top][:, [0, 2]], 4), axis=0, return_inverse=True)
        place = place.ravel()
        lo, hi = np.full(place.max() + 1, np.inf), np.full(place.max() + 1, -np.inf)
        np.minimum.at(lo, place, uv[top, 0])
        np.maximum.at(hi, place, uv[top, 0])
        restarts = np.unique(np.round(v3[top][:, [0, 2]], 4), axis=0)[hi - lo > 1e-3]
        if geom is ring:
            assert len(restarts) == 2, restarts
        elif geom is spike:  # its 7 corners (x, z local: z is minus local y), all already split
            corners = np.array([(120, 60), (180, 60), (180, 80), (150.4, 80), (150.2, 95), (150.0, 80), (120, 80)])
            want = np.column_stack([corners[:, 0] - r.origin_e, r.origin_n - corners[:, 1]])
            near = np.hypot(*(restarts[:, None, :] - want[None]).transpose(2, 0, 1)).min(axis=1)
            assert len(restarts) <= len(corners) and (near < 1e-3).all(), restarts
        else:  # an open chain, cut by the region's edge, turning less than SKIRT_CREASE_DEG everywhere
            assert len(restarts) == 0, restarts


def _assert_skirt_uv_runs_along_its_top(mesh, material: str, at_least: int = 20) -> None:
    """Within every skirt triangle of `mesh` (drawn in `material`, its UVs metres / its tile) u changes by the length
    of the top between its corners and no more, and v is how far each corner lies under the top above it (to
    textures.KERB_V_M: a deeper skirt's foot is the kerb tile's last row)."""
    uv = np.asarray(mesh.visual.uv) * np.asarray(meshes._tile(material), float)  # back to metres
    v3 = np.asarray(mesh.vertices)  # glTF y-up
    side = np.abs(mesh.face_normals[:, 1]) < 0.1
    assert side.sum() > at_least, material
    f = mesh.faces[side]
    xz = np.round(v3[:, [0, 2]], 5)
    _, place = np.unique(xz, axis=0, return_inverse=True)
    place = place.ravel()
    top_y = np.full(place.max() + 1, -np.inf)
    np.maximum.at(top_y, place[f.ravel()], v3[f.ravel(), 1])  # the top over each place, among the skirt's
    for i, j in ((0, 1), (1, 2), (0, 2)):
        a, b = f[:, i], f[:, j]
        same = place[a] == place[b]
        run = np.sqrt(((v3[a][:, [0, 2]] - v3[b][:, [0, 2]]) ** 2).sum(axis=1)
                      + (top_y[place[a]] - top_y[place[b]]) ** 2)
        du = np.abs(uv[a, 0] - uv[b, 0])
        assert np.allclose(du[same], 0, atol=1e-6), material
        assert np.allclose(du[~same], run[~same], atol=1e-4), (material, (du[~same] - run[~same]).max())
    corners = np.unique(f.ravel())
    depth = np.minimum(top_y[place[corners]] - v3[corners, 1], textures.KERB_V_M * (1 - 1e-3))
    assert np.allclose(uv[corners, 1], depth, atol=1e-6), material


def test_the_paving_is_drawn_in_its_pieces_materials_with_kerbs_on_the_footways_and_flags_and_earth_on_paths():
    """#127 step 2, the tables town's paved_meshes draws by (streets.PAVED_MATERIALS, SKIRT_MATERIALS): each piece's top
    in its own material; a footway's and the flags' skirts precast kerb units on a carriageway's edge and at the
    pavement's back alike, a path's its own earth both sides; a footbridge's deck the footway's asphalt as its
    approaches. On a street with a shop, flags, gravel and country paths (town's test of the pieces): every skirt's
    u runs along its top in each material it is drawn in."""
    from test_streets import _every_kind, _west_town, bumpy_surface, region

    from vuckfield import streets
    assert streets.PAVED_MATERIALS == {"footway": "footway", "paving": "paving", "path": "path"}
    assert streets.SKIRT_MATERIALS == {("kerb", "footway"): "kerb", ("kerb", "paving"): "kerb", ("kerb", "path"): "path",
                                       ("edge", "footway"): "kerb", ("edge", "paving"): "kerb", ("edge", "path"): "path"}
    assert meshes.ROAD_MATERIAL["footway"] == "footway"
    r, surface = region(), bumpy_surface()
    plan = _every_kind(_west_town)
    ms = {m.visual.material.name[2:]: m for m in streets.paved_meshes(plan, r, surface)}
    assert set(ms) == {"footway", "paving", "path", "kerb"}
    for name in ("footway", "paving"):  # tops only: their skirts are the kerb's
        assert (ms[name].face_normals[:, 1] > 0.5).all(), name
    assert (np.abs(ms["kerb"].face_normals[:, 1]) < 0.1).all()
    for name in ("kerb", "path"):
        _assert_skirt_uv_runs_along_its_top(ms[name], name, at_least=4)


def test_road_markings_are_worn_white_paint():
    """#127 step 4's material (the markings' triangles are town's): white, the tarmac showing through a tenth or so of
    it, at MARKING_TILE_M a repeat, tiling."""
    a = np.asarray(textures.image("marking"), float)
    assert meshes._tile("marking") == textures.MARKING_TILE_M and textures.source("marking") == "procedural"
    luma = a.mean(axis=2)
    worn = luma < 0.75 * np.mean(textures.MARKING_COLOUR)
    assert 0.05 < worn.mean() < 0.25
    assert abs(luma[~worn].mean() - np.mean(textures.MARKING_COLOUR)) < 6
    assert luma[worn].mean() < 0.75 * luma[~worn].mean()


# --- water (#156, D156.4) ------------------------------------------------------------------------------------------

WATER_TILE_M = 4.0  # M_Water's TileM (unreal/.../vuckfield_ue/water.py's DEFAULTS), its ripples' repeat in metres


def _water_map() -> np.ndarray:
    """The water's one map, its normal map, as bytes (glTF: 0..255 for -1..1)."""
    base, normal, orm = textures.maps("water")
    assert base is None and orm is None and normal.mode == "RGB"
    return np.asarray(normal)


def _water_slopes(a: np.ndarray):
    """The water map's slopes dh/dE and dh/dS (east, and south: down the image's rows), read as glTF reads a normal map
    (x east along u, y up the image, z out of the surface), and its wavenumbers along those axes (cycles a metre)."""
    n = a.astype(float) / 255 * 2 - 1
    k = np.fft.fftfreq(len(a), d=WATER_TILE_M / len(a))
    ke, ks = np.meshgrid(k, k)
    return -n[..., 0] / n[..., 2], n[..., 1] / n[..., 2], ke, ks


def test_water_is_flat_coloured_with_a_normal_map_of_unit_normals_facing_up_the_same_every_build():
    """#156: water keeps its colour (meshes.COLOURS) and gains one map, 512 px of normals over WATER_TILE_M (8 mm a
    pixel), each a unit vector to 8 bits and leaning under 20 degrees, made alike every time."""
    a = _water_map()
    n = a.astype(float) / 255 * 2 - 1
    assert a.shape == (512, 512, 3)
    assert np.abs(np.linalg.norm(n, axis=-1) - 1).max() < 0.01
    assert n[..., 2].min() > np.cos(np.radians(20))
    assert textures.SPECS["water"].tile_m == WATER_TILE_M == meshes._tile("water")
    textures.clear_caches()
    assert np.array_equal(_water_map(), a)


def test_water_ripples_are_the_slopes_of_one_height_field_as_gltf_reads_them():
    """A normal map with green down the image (DirectX's way), red or the image flipped, or its axes swapped, leans
    its ripples so that no surface has them: their slopes curl. In glTF's convention they are one height field's
    (curl 0 to the 8 bits' rounding; flipped, 2). Interchange flips green for Unreal itself. Measured over the
    ripples' wavenumbers: past them is only the rounding's white noise, which the curl weighs by wavenumber."""
    ge, gs, ke, ks = _water_slopes(_water_map())
    band = np.hypot(ke, ks) <= 10.0

    def curl(e, s):
        p, q = ks * np.fft.fft2(e), ke * np.fft.fft2(s)
        return float((np.abs(p - q)[band] ** 2).sum() / ((np.abs(p)[band] ** 2).sum() + (np.abs(q)[band] ** 2).sum()))

    assert curl(ge, gs) < 0.01
    assert curl(ge, -gs) > 1.5 and curl(gs, ge) > 0.5  # the measure sees a flip and a swap


def test_water_ripples_run_10_cm_to_a_third_of_the_tile_with_more_slope_in_the_longer():
    """Ripples 0.1 m (12.8 px: no aliasing) to 4/3 m long, none longer (a ripple seen repeating every 4 m reads as
    a pattern; 2 m waves did, in a lit preview), each a whole number of cycles over the tile; their slopes' rms 0.1 at
    full strength (M_Water scales it), its power per wavenumber falling as k^-2: the longer ripples carry more of it
    (k^-1 made sandpaper). The band's ends are its strongest and weakest modes over the 8 bits' rounding noise."""
    ge, gs, ke, ks = _water_slopes(_water_map())
    assert np.sqrt((ge ** 2 + gs ** 2).mean()) == pytest.approx(0.1, rel=0.02)
    power = np.abs(np.fft.fft2(ge)) ** 2 + np.abs(np.fft.fft2(gs)) ** 2
    k = np.hypot(ke, ks)
    strong = power > 1000 * np.median(power[k > 20])  # the rounding's noise, far past the ripples
    assert k[strong].min() == pytest.approx(0.75) and k[strong].max() == pytest.approx(10.0)
    edges = np.geomspace(0.75, 10.0, 9)
    per_k = [power[(k >= a) & (k < b)].sum() / (b - a) for a, b in zip(edges[:-1], edges[1:])]
    assert -2.3 < np.polyfit(np.log(np.sqrt(edges[:-1] * edges[1:])), np.log(per_k), 1)[0] < -1.7


def test_water_tile_is_m_waters():
    """M_Water samples the map at world XY / TileM (its default until the importer reads the manifest's
    normal_tile_m, which the build writes from WATER_TILE_M): one value, in two lanes' files. vuckfield_ue.water is
    imported under test_ue_water's fake unreal."""
    import importlib
    import sys
    from unittest import mock

    from test_ue_water import UE_PY, fake_unreal
    with mock.patch.dict(sys.modules, {"unreal": fake_unreal()}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            w = importlib.import_module("vuckfield_ue.water")
        finally:
            sys.path.remove(str(UE_PY))
    assert w.DEFAULTS[w.TILE] == textures.WATER_TILE_M == WATER_TILE_M


def test_water_material_keeps_its_colour_and_gains_the_ripples_as_t_water_n():
    """#156: M_water as the glb stores it: its colour and roughness factors as before (0.03: a mirror's), no base
    colour, ORM or other map, the normal map named T_water_N (the facades' _N, which Unreal's map check follows) and
    tiled (glTF's default sampler: REPEAT, so no sampler at all), as the PNG trimesh writes (it is not photographic)."""
    m = meshes._material("water")
    assert m.baseColorTexture is None and m.metallicRoughnessTexture is None and m.occlusionTexture is None
    assert m.normalTexture is textures.maps("water")[1]
    assert m.roughnessFactor == 0.03 and m.metallicFactor == 0.0
    mesh = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], process=False)
    mesh = meshes._finish(mesh, "water", uv_m=np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]))
    data = glb.name_images(trimesh.Scene(mesh).export(file_type="glb"))
    doc = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])
    (mat,) = doc["materials"]
    assert mat["name"] == "M_water" and set(mat) == {"name", "pbrMetallicRoughness", "normalTexture", "doubleSided"}
    assert mat["doubleSided"] is False
    pbr = mat["pbrMetallicRoughness"]
    assert set(pbr) == {"baseColorFactor", "roughnessFactor", "metallicFactor"}
    assert pbr["baseColorFactor"] == pytest.approx([round(c * 255) / 255 for c in meshes.COLOURS["water"]])
    assert pbr["roughnessFactor"] == pytest.approx(0.03)
    tex = doc["textures"][mat["normalTexture"]["index"]]
    assert "sampler" not in tex and doc["images"][tex["source"]]["name"] == "T_water_N"
    assert doc["images"][tex["source"]]["mimeType"] == "image/png"


def _water_glb(region: str):
    """A built water.glb's positions (glTF: x east, y up, z south, local metres), TEXCOORD_0, and its document."""
    import regions
    data = (regions.path(region) / "water.glb").read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc, blob = json.loads(data[20:20 + jl]), data[20 + jl + 8:]

    def acc(i, width):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        assert a["componentType"] == 5126 and v.get("byteStride", 4 * width) == 4 * width
        return np.frombuffer(blob, np.float32, a["count"] * width,
                             v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width).astype(float)
    assert all("matrix" not in n and "translation" not in n for n in doc.get("nodes", []))
    prims = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
    return (np.vstack([acc(p["attributes"]["POSITION"], 3) for p in prims]),
            np.vstack([acc(p["attributes"]["TEXCOORD_0"], 2) for p in prims]), doc)


@pytest.mark.parametrize("region", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))  # every region, as defined
def test_built_water_ripples_in_the_worlds_phase(region):
    """#156 on the built glbs: every water.glb's M_water has T_water_N, its manifest the tile M_Water must sample it
    at, and every vertex's UV, in whole repeats of that tile, is where the world's origin (world.json) puts it: east
    and south of it, as M_Water reads world X and Y, so the ripples meet in phase across every seam."""
    import regions
    if not regions.built(region):
        pytest.skip(f"{region} not built")
    m = regions.manifest(region)
    if "water" not in m["files"]:
        return
    assert m["files"]["water"]["flow"]["normal_tile_m"] == WATER_TILE_M and m["files"]["water"]["untextured"]
    pos, uv, doc = _water_glb(region)
    (mat,) = doc["materials"]
    assert doc["images"][doc["textures"][mat["normalTexture"]["index"]]["source"]]["name"] == "T_water_N"
    world = json.loads((Path(__file__).resolve().parents[2] / "world.json").read_text())["origin_bng"]
    o = m["coordinates"]["origin_bng"]
    want = np.column_stack([pos[:, 0] + o["e"] - world["e"], world["n"] - (o["n"] - pos[:, 2])]) / WATER_TILE_M
    off = (uv - want + 0.5) % 1.0 - 0.5  # in repeats, whole ones aside (compact_uv)
    assert np.abs(off).max() < 1e-3
