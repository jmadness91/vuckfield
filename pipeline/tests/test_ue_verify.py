"""Tests for the in-editor verifier (unreal/Content/Python/vuckfield_ue/verify.py), which has no
`unreal` dependency. Simulates what Unreal could do to the import and checks each is caught."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "ue_verify", ROOT / "unreal" / "Content" / "Python" / "vuckfield_ue" / "verify.py")
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

import regions  # noqa: E402 - tests/regions.py

MANIFEST = regions.fixture_manifest("nursery-lane")  # committed fixture: tests need its shape, not a build


def simulate(transform, scale=100.0, z_offset_cm=0.0, drop=()):
    """Measured bounds as Unreal would report them under a given (east, north) -> (x, y) transform."""
    out = {}
    for key, info in MANIFEST["files"].items():
        if key in drop:
            continue
        b = info["bounds_local_m"]
        corners = [transform(e, n) for e in b["x_east"] for n in b["y_north"]]
        xs, ys = [c[0] * scale for c in corners], [c[1] * scale for c in corners]
        zc = (b["z"][0] + b["z"][1]) / 2 * scale + z_offset_cm
        out[key] = {
            "centre": ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, zc),
            "extent": ((max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2, (b["z"][1] - b["z"][0]) / 2 * scale),
        }
    return out


# Faithful maps for a left-handed Z-up world: facing north, east is on the right.
FAITHFUL = {
    "east=+X, north=-Y": lambda e, n: (e, -n),
    "north=+X, east=+Y": lambda e, n: (n, e),
}
MIRRORED = {
    "east=+X, north=+Y": lambda e, n: (e, n),
    "east=-X, north=-Y": lambda e, n: (-e, -n),
}


@pytest.mark.parametrize("name", FAITHFUL)
def test_faithful_import_passes(name):
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL[name]))
    assert r["verdict"] == "PASS", r["checks"]
    assert r["fit"]["worst_error_cm"] < 1
    assert r["fit"]["next_best_worst_error_cm"] > 2000  # orientation is unambiguous, not a near-tie


@pytest.mark.parametrize("name", MIRRORED)
def test_mirrored_import_fails(name):
    r = verify.evaluate(MANIFEST, simulate(MIRRORED[name]))
    assert r["verdict"] == "FAIL"
    assert not next(c for c in r["checks"] if c["name"] == "not mirrored")["ok"]


def test_import_left_in_metres_fails_scale():
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"], scale=1.0))
    assert not next(c for c in r["checks"] if c["name"] == "scale is metres -> centimetres")["ok"]


def test_meshes_recentred_on_import_fails():
    measured = simulate(FAITHFUL["east=+X, north=-Y"])
    for m in measured.values():
        m["centre"] = (0.0, 0.0, m["centre"][2])
    assert verify.evaluate(MANIFEST, measured)["verdict"] == "FAIL"


def test_height_offset_fails():
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"], z_offset_cm=-5000))
    assert not next(c for c in r["checks"] if c["name"].startswith("heights"))["ok"]


def test_missing_file_fails():
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"], drop=("roads",)))
    assert r["verdict"] == "FAIL"
    assert "PASS" not in verify.summary_line("nursery-lane", r)


@pytest.mark.parametrize("key", ["roads", "buildings", "terrain", "landmark_the-highlands"])
def test_single_file_shifted_one_metre_fails(key):
    # Reviewer finding: an rms over all files let one file sit 4 m off and still PASS.
    measured = simulate(FAITHFUL["east=+X, north=-Y"])
    c = measured[key]["centre"]
    measured[key]["centre"] = (c[0] + 100, c[1], c[2])
    r = verify.evaluate(MANIFEST, measured)
    assert r["verdict"] == "FAIL"
    assert key in next(c for c in r["checks"] if c["name"].startswith("every file"))["detail"]


def test_roads_sunk_below_terrain_fail():
    # Reviewer finding: roads sit 15 cm above terrain; 99 cm low used to PASS.
    measured = simulate(FAITHFUL["east=+X, north=-Y"])
    c = measured["roads"]["centre"]
    measured["roads"]["centre"] = (c[0], c[1], c[2] - 20)
    assert verify.evaluate(MANIFEST, measured)["verdict"] == "FAIL"


def test_swapped_axes_with_wrong_size_detected():
    # Terrain imported with east/north extents swapped is caught by the size comparison.
    measured = simulate(FAITHFUL["east=+X, north=-Y"])
    e = measured["terrain"]["extent"]
    measured["terrain"]["extent"] = (e[1], e[0], e[2])
    assert verify.evaluate(MANIFEST, measured)["verdict"] == "FAIL"


GOOD_MATERIALS = {"terrain": {"slots": 1, "textured": 1, "default": 0},
                  "roads": {"slots": 2, "textured": 2, "default": 0},
                  "buildings": {"slots": 8, "textured": 8, "default": 0},
                  "landmark_the-highlands": {"slots": 1, "textured": 0, "default": 0},
                  "landmark_nursery-lane": {"slots": 1, "textured": 0, "default": 0}}


def _check(result, name_start):
    (c,) = [c for c in result["checks"] if c["name"].startswith(name_start)]
    return c["ok"]


def test_materials_check_passes_textured_files_and_flat_landmarks():
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), materials=GOOD_MATERIALS)
    assert r["verdict"] == "PASS" and _check(r, "materials")


@pytest.mark.parametrize("key, bad", [
    ("buildings", {"slots": 8, "textured": 7, "default": 0}),             # one material lost its texture
    ("roads", {"slots": 2, "textured": 2, "default": 1}),                 # engine default material
    ("landmark_the-highlands", {"slots": 1, "textured": 0, "default": 1}),
    ("terrain", {"slots": 0, "textured": 0, "default": 0}),               # no materials at all
])
def test_materials_check_fails_on_lost_textures_or_defaults(key, bad):
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), materials={**GOOD_MATERIALS, key: bad})
    assert r["verdict"] == "FAIL" and not _check(r, "materials")


@pytest.mark.parametrize("ground, ok", [
    ([{"id": "a", "hit": True, "distance_m": 1.85, "eye_m": 1.7}], True),    # road 15 cm above terrain
    ([{"id": "a", "hit": False, "distance_m": 0.0, "eye_m": 1.7}], False),   # no collision: falls through
    ([{"id": "a", "hit": True, "distance_m": 0.2, "eye_m": 1.7}], False),    # standing inside something
    ([], True),
])
def test_ground_check(ground, ok):
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), ground=ground)
    assert _check(r, "walkable ground") is ok


def _full_triangles():
    return {k: v["triangles"] for k, v in MANIFEST["files"].items()}


def test_triangle_check_passes_full_detail_and_a_few_degenerates():
    tris = _full_triangles()
    tris["buildings"] -= 3  # Unreal dropping a handful of degenerate triangles is fine
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), triangles=tris)
    assert _check(r, "full detail")


def test_triangle_check_fails_on_simplified_terrain():
    tris = {**_full_triangles(), "terrain": 1046}  # what Nanite's fallback did to region 2
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), triangles=tris)
    assert r["verdict"] == "FAIL" and not _check(r, "full detail")


@pytest.mark.parametrize("trees, ok", [
    ({"expected": 10, "trunk": 10, "crown_0": 4, "crown_1": 6}, True),
    ({"expected": 10, "trunk": 0, "crown_0": 4, "crown_1": 6}, False),   # instances not added or not saved
    ({"expected": 10, "trunk": 10, "crown_0": 4}, False),                # a crown variant missing
])
def test_tree_check(trees, ok):
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), trees=trees)
    assert _check(r, "every LIDAR tree") is ok


def test_material_showing_another_materials_texture_fails():
    # UE 5.8 re-import kept M_render pointing at the old buildings_texture_2 (now the buff facade)
    bad = {**GOOD_MATERIALS, "buildings": {"slots": 8, "textured": 8, "default": 0, "mismatched": 2}}
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), materials=bad)
    assert r["verdict"] == "FAIL" and not _check(r, "materials")


@pytest.mark.parametrize("unmapped, untiled, ok", [(0, 0, True), (1, 0, False), (0, 1, False)])
def test_a_material_that_drops_a_glb_map_or_its_tiling_fails(unmapped, untiled, ok):
    """Textures lane (D70): a wall whose glb material carries T_x_N or T_x_ORM that its Unreal material does not
    use shows flat, and a two-storey facade that repeats where the glb mirrors shows a seam: nothing else says so."""
    materials = {**GOOD_MATERIALS, "buildings": {"slots": 8, "textured": 8, "default": 0, "mismatched": 0,
                                                 "unmapped": unmapped, "untiled": untiled, "problems": []}}
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), materials=materials)
    assert _check(r, "materials") is ok


@pytest.mark.parametrize("foliage, ok", [(2, True), (1, False), (0, False)])
def test_every_crown_prototype_must_be_on_the_foliage_material(foliage, ok):
    """#0024: a crown left on the default-lit glTF material renders black from below."""
    trees = {"expected": 10, "trunk": 10, "crown_0": 4, "crown_1": 6, "foliage": foliage, "no_distance_field": 2}
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), trees=trees)
    assert _check(r, "tree crowns let light through") is ok and _check(r, "every LIDAR tree")



def test_crowns_that_still_occlude_through_distance_fields_fail():
    """Distance fields turned every crown into an opaque blob for Lumen: black inside (median luminance 2)."""
    trees = {"expected": 10, "trunk": 10, "crown_0": 4, "crown_1": 6, "foliage": 2, "no_distance_field": 1}
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), trees=trees)
    assert _check(r, "tree crowns let light through") is False



def test_wide_files_are_the_region_sized_ones():
    wide = verify.wide_files(MANIFEST)
    assert {"terrain", "roads", "buildings"} <= set(wide)
    small = [k for k in MANIFEST["files"] if k not in wide]
    assert all(max(b["x_east"][1] - b["x_east"][0], b["y_north"][1] - b["y_north"][0]) <= 100
               for b in (MANIFEST["files"][k]["bounds_local_m"] for k in small))


@pytest.mark.parametrize("still_in, ok", [(0, True), (1, False), (None, False)])
def test_wide_meshes_must_be_out_of_distance_field_lighting(still_in, ok):
    """#29: the terrain's or buildings' distance field (5 m voxels) left near-black smudges by walls in shade."""
    df = {k: 0 for k in verify.wide_files(MANIFEST)}
    if still_in is None:
        del df["buildings"]  # not reported: not verified
    else:
        df["buildings"] = still_in
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), distance_fields=df)
    assert _check(r, "wide meshes out of distance-field lighting") is ok


def test_crown_lighting_unreported_is_not_a_pass():
    trees = {"expected": 10, "trunk": 10, "crown_0": 4, "crown_1": 6, "foliage": 2}
    r = verify.evaluate(MANIFEST, simulate(FAITHFUL["east=+X, north=-Y"]), trees=trees)
    assert _check(r, "tree crowns let light through") is False


# --- D159.3: water solid to the grass's rays alone; the terrain's grass channel kept past the lightmap UVs ---------------

def _with(**files):
    """MANIFEST with these files' entries changed (a copy)."""
    m = json.loads(json.dumps(MANIFEST))
    for key, info in files.items():
        m["files"][key] = {**m["files"].get(key, m["files"]["terrain"]), **info}
    return m


def _evaluate(manifest, **kw):
    measured = simulate(FAITHFUL["east=+X, north=-Y"])
    for key in manifest["files"]:  # a file added by _with lies where its entry (the terrain's bounds) says
        measured.setdefault(key, measured["terrain"])
    return verify.evaluate(manifest, measured, **kw)


WATER = {"file": "water.glb", "collision": False, "untextured": True}


@pytest.mark.parametrize("report, ok", [({"water": 0}, True), ({"water": 2}, False), ({}, False),
                                        ({"water": None}, False)])
def test_water_must_stop_the_grass_rays_and_not_the_walker(report, ok):
    m = _with(water=WATER)
    m["files"]["water"].pop("grass", None)
    r = _evaluate(m, queries_alone=report)
    assert _check(r, "water stops the grass's rays, not the walker") is ok
    assert (r["verdict"] == "PASS") is ok


def test_a_file_that_collides_is_not_asked_to_be_solid_to_queries_alone():
    r = _evaluate(MANIFEST, queries_alone={})  # nursery-lane: every file collides
    assert _check(r, "water stops the grass's rays") and r["verdict"] == "PASS"


@pytest.mark.parametrize("attribute, meshes, ok", [
    # [channels of the mesh's own, lightmap UVs built into, lightmap coordinate index]
    ("TEXCOORD_1", [[2, 2, 1]], True),             # TEXCOORD_0, the grass; lightmap UVs built into channel 2; the
    #                                                index as the editor reads it (pcg-159b2), reported only
    ("TEXCOORD_1", [[2, 2, 2]], True),             # the index is not asserted: nothing reads it (dynamic lighting)
    ("TEXCOORD_1", [[2, 2, 0]], True),
    ("TEXCOORD_1", [[2, 2, 1], [2, 2, 2]], True),
    ("TEXCOORD_1", [[2, 1, 1]], False),            # lightmap UVs built over the grass
    ("TEXCOORD_1", [[2, 1, 2]], False),
    ("TEXCOORD_1", [[1, 1, 1]], False),            # the grass channel dropped, the lightmap UVs in its place
    ("TEXCOORD_1", [[1, 2, 1]], False),            # the grass channel dropped
    ("TEXCOORD_1", [[2, 2, 1], [2, 1, 1]], False),  # one mesh of several
    ("TEXCOORD_1", [[3, 2, 2]], False),            # lightmap UVs over a third UV set
    ("TEXCOORD_1", [[3, 3, 2]], True),             # a third UV set, the lightmap UVs past it: the grass kept
    ("TEXCOORD_1", [[2, 3, 1]], True),             # a channel to spare between
    ("TEXCOORD_1", [[2, 2]], False),               # a report of another shape
    ("TEXCOORD_2", [[3, 3, 3]], True),
    ("TEXCOORD_2", [[2, 2, 2]], False),
    ("COLOR_0", [[2, 2, 2]], False),               # not a UV set: no channel to keep
    ("COLOR_0", [[1, 1, 1]], False),               # nor channel 0
    ("TEXCOORD_1", [], False),
])
def test_the_terrain_keeps_its_grass_channel_past_the_lightmap_uvs(attribute, meshes, ok):
    m = _with(terrain={"grass": {"attribute": attribute, "density": "u", "length": "v"}})
    r = _evaluate(m, uv_sets={"terrain": meshes})
    assert _check(r, "the grass's UV channel kept") is ok
    assert (r["verdict"] == "PASS") is ok


def test_a_grass_channel_unreported_is_not_a_pass():
    assert MANIFEST["files"]["terrain"]["grass"]["attribute"] == "TEXCOORD_1"  # the fixture carries D159.1's channel
    assert _check(_evaluate(MANIFEST, uv_sets={}), "the grass's UV channel kept") is False
    assert _check(_evaluate(MANIFEST, uv_sets={"roads": [[2, 2, 2]]}), "the grass's UV channel kept") is False


def test_files_without_grass_need_no_uv_report():
    m = _with(terrain={})
    m["files"]["terrain"].pop("grass")
    r = _evaluate(m, uv_sets={})
    assert _check(r, "the grass's UV channel kept") and r["verdict"] == "PASS"
