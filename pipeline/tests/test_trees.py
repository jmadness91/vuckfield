import json
from pathlib import Path

import numpy as np
import pytest
import shapely

from vuckfield import meshes, streets, trees
from vuckfield.osm import Way
from vuckfield.region import Region
from vuckfield.terrain import Terrain

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]
GROUND = 10.0


def region():
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=120, max_n=120, origin_e=60, origin_n=60,
                  mesh_spacing_m=2.0)


def raster(fn):
    e = -9.5 + np.arange(140)
    n = 129.5 - np.arange(140)
    ee, nn = np.meshgrid(e, n)
    return Terrain(fn(ee, nn).astype(float), west=-10.0, north=130.0, res=1.0)


def crown(ee, nn, e, n, h, r):
    return h * np.clip(1 - ((ee - e) ** 2 + (nn - n) ** 2) / r ** 2, 0, None) ** 0.5


ROAD = Way(1, {"highway": "primary", "width": "16"}, [(0.0, 90.0), (120.0, 90.0)])  # 16 m wide, n = 82..98
HOUSE = Way(2, {"building": "house"}, [(80.0, 20.0), (95.0, 20.0), (95.0, 32.0), (80.0, 32.0), (80.0, 20.0)])


def scene():
    def first(ee, nn):
        z = np.full(ee.shape, GROUND)
        trees_ = [crown(ee, nn, 25, 25, 12, 5), crown(ee, nn, 50, 50, 8, 3.5),
                  crown(ee, nn, 30, 81, 9, 3.5),     # street tree: top 1 m inside the road edge
                  crown(ee, nn, 70, 90, 9, 3.5)]     # in the middle of the road: no verge within 4 m
        z = z + np.maximum.reduce(trees_)
        shed = (np.abs(ee - 100) < 3) & (np.abs(nn - 60) < 3)
        z = np.where(shed, GROUND + 5, z)
        post = (np.abs(ee - 10.5) < 0.5) & (np.abs(nn - 60.5) < 0.5)
        z = np.where(post, GROUND + 7, z)
        house = (ee > 80) & (ee < 95) & (nn > 20) & (nn < 32)
        return np.where(house, GROUND + 8, z)

    def last(ee, nn):  # pulses reach the ground under foliage; solid things return from their top
        f = first(ee, nn)
        solid = ((np.abs(ee - 100) < 3) & (np.abs(nn - 60) < 3)) | ((ee > 80) & (ee < 95) & (nn > 20) & (nn < 32))
        return np.where(solid, f, np.maximum(GROUND, f - 3.0 * (f > GROUND + 1)))

    return raster(lambda ee, nn: np.full(ee.shape, GROUND)), raster(last), raster(first)


class Flat:
    def sample(self, e, n):
        return np.full(np.shape(e), GROUND) if np.ndim(e) else GROUND


def detected():
    dtm, last, first = scene()
    return trees.detect(region(), dtm, last, first, [HOUSE], [ROAD], Flat())


def near(ts, e, n, d=2.5):
    return [t for t in ts if np.hypot(t.e - e, t.n - n) < d]


def test_trees_are_found_with_lidar_height_and_crown():
    ts = detected()
    (big,) = near(ts, 25, 25)
    (small,) = near(ts, 50, 50)
    assert big.height == pytest.approx(12, abs=0.6) and small.height == pytest.approx(8, abs=0.6)
    assert big.radius > small.radius and 3 <= big.radius <= 7
    assert big.ground == GROUND


def test_solid_shed_lamp_post_and_mapped_house_are_not_trees():
    ts = detected()
    assert not near(ts, 100, 60, 4) and not near(ts, 10.5, 60.5, 3) and not near(ts, 87, 26, 8)


def test_street_tree_is_moved_to_the_verge_and_mid_road_tree_dropped():
    ts = detected()
    (street,) = near(ts, 30, 81, 3)
    road = ROAD.line().buffer(meshes.road_width(ROAD) / 2 + 0.5)
    assert not road.contains(shapely.Point(street.e, street.n))
    assert not near(ts, 70, 90, 6)
    assert len(ts) == 3


def test_export_writes_the_list_and_unit_prototypes(tmp_path):
    entry = trees.export(detected(), region(), tmp_path)
    data = json.loads((tmp_path / "trees.json").read_text())
    assert entry["count"] == len(data["trees"]) == 3
    x, y, z, h, r, variant, yaw = data["trees"][0]
    assert 0 <= variant < trees.CROWN_VARIANTS and 0 <= yaw < 360
    assert set(entry["prototypes"]) == {"trunk", *(f"crown_{k}" for k in range(trees.CROWN_VARIANTS))}
    for p in entry["prototypes"].values():
        assert (tmp_path / p["file"]).stat().st_size == p["bytes"]


def test_trunk_is_a_closed_unit_prototype():
    m = trees.trunk_mesh()
    assert m.is_watertight and m.volume > 0
    assert m.vertices[:, 1].max() <= 1.0 + 1e-9 and np.abs(m.vertices[:, [0, 2]]).max() <= 1.0 + 1e-9


@pytest.mark.parametrize("k", range(trees.CROWN_VARIANTS))
def test_crowns_are_unit_sized_foliage_cards_cut_out_and_lit_on_both_sides(k):
    """#0024: solid crowns were black underneath; cards let light and sky through."""
    m = trees.crown_mesh(k)
    v = m.vertices  # glTF y-up
    broad = trees.CROWN_KINDS[k] == "broadleaf"
    base = trees.CROWN_BASE if broad else trees.CONIFER_BASE
    reach = trees.BROADLEAF_REACH if broad else trees.CONIFER_REACH
    assert v[:, 1].max() == pytest.approx(1.0) and v[:, 1].min() == pytest.approx(base)
    # Card corners reach `reach` (diagonals included); the opaque leaves on them about the LIDAR radius, 1.
    assert np.hypot(v[:, 0], v[:, 2]).max() == pytest.approx(reach)
    mat = m.visual.material
    assert mat.alphaMode == "MASK" and mat.doubleSided
    assert np.asarray(mat.baseColorTexture).shape[-1] == 4  # the cut-out is the texture's alpha


def test_conifers_narrow_to_a_tip_and_broadleaves_are_round():
    def spread(k, lo, hi):
        v = trees.crown_mesh(k).vertices
        band = (v[:, 1] >= lo) & (v[:, 1] <= hi)
        return np.hypot(v[band, 0], v[band, 2]).max()
    conifer, broadleaf = trees.CROWN_KINDS.index("conifer"), trees.CROWN_KINDS.index("broadleaf")
    assert spread(conifer, 0.85, 1.0) < 0.35 and spread(conifer, 0.12, 0.3) > 0.8
    assert spread(broadleaf, 0.85, 1.0) > 0.4


def test_a_crown_that_stops_the_pulses_high_up_is_a_conifer_and_a_leaf_off_one_broadleaf():
    def first(ee, nn):
        return GROUND + np.maximum(crown(ee, nn, 30, 30, 10, 4), crown(ee, nn, 80, 80, 10, 4))

    def last(ee, nn):  # winter survey: through a bare broadleaf to the ground; an evergreen stops them near the top
        evergreen = np.hypot(ee - 80, nn - 80) < 5
        return np.where(evergreen, np.maximum(GROUND, first(ee, nn) - 1.0), GROUND)

    ts = trees.detect(region(), raster(lambda ee, nn: np.full(ee.shape, GROUND)), raster(last), raster(first),
                      [], [], Flat())
    (bare,) = near(ts, 30, 30)
    (dense,) = near(ts, 80, 80)
    assert trees.CROWN_KINDS[bare.variant] == "broadleaf" and trees.CROWN_KINDS[dense.variant] == "conifer"


def test_crown_top_is_the_tree_height_and_trunk_reaches_below_ground():
    assert trees.crown_mesh(0).vertices[:, 1].max() == pytest.approx(1.0)
    assert trees.trunk_mesh().vertices[:, 1].min() < 0


@regions.needs("town-centre")
def test_town_centre_has_a_plausible_number_of_trees():
    m = json.loads((ROOT / "build" / "regions" / "town-centre" / "manifest.json").read_text())
    t = m["trees"]
    assert 1500 < t["count"] < 6000 and 6 < t["height_m"]["median"] < 14


def _exported(m):
    import io
    import trimesh
    return list(trimesh.load(io.BytesIO(trimesh.Scene([m]).export(file_type="glb", include_normals=True)),
                             file_type="glb").geometry.values())[0]


def test_crown_normals_lean_out_from_the_middle_so_the_crown_shades_as_one_volume():
    back = _exported(trees.crown_mesh(0))
    out = back.vertices - [0, (trees.CROWN_BASE + 1) / 2, 0]
    out[:, 1] *= trees.TYPICAL_STRETCH ** 2
    out /= np.linalg.norm(out, axis=1)[:, None]
    assert np.einsum("ij,ij->i", back.vertex_normals, out).mean() > 0.8  # survives the glb export


def test_conifer_cards_face_up_and_out_so_the_sunlit_side_is_lit():
    """Reviewer: needle cards faced down and in; on a two-sided material the sunny side then shades as dark."""
    k = trees.CROWN_KINDS.index("conifer")
    m = trees.crown_mesh(k)
    tiers = m.face_normals[np.abs(m.face_normals[:, 1]) > 0.2]  # not the vertical leader cards
    assert (tiers[:, 1] > 0).mean() > 0.95
    back = _exported(m)
    out = back.vertices * [1, 0, 1]
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]
    assert np.einsum("ij,ij->i", back.vertex_normals, out).mean() > 0.5 and back.vertex_normals[:, 1].mean() > 0


def test_limbs_stay_inside_a_conifer():
    t = trees.trunk_mesh().vertices
    limb_ends = t[t[:, 1] > 0.6]
    v = trees.crown_mesh(trees.CROWN_KINDS.index("conifer")).vertices
    cone = np.hypot(v[:, 0], v[:, 2])[(v[:, 1] > 0.6) & (v[:, 1] < 0.7)].max()
    assert np.hypot(limb_ends[:, 0], limb_ends[:, 2]).max() < cone


def test_a_leaf_on_survey_draws_no_conifers_rather_than_all():
    dense = [trees.Tree(i * 10.0, 0.0, 0.0, 10.0, 3.0, 0, 0.0, deep=0.05) for i in range(25)]
    assert not trees.surveyed_leaf_off(dense)
    leaf_off = [trees.Tree(i * 10.0, 0.0, 0.0, 10.0, 3.0, 0, 0.0, deep=0.8) for i in range(25)]
    assert trees.surveyed_leaf_off(leaf_off)



@pytest.mark.parametrize("k", [0, trees.CROWN_KINDS.index("conifer")])
def test_no_leaf_faces_steeply_down_once_the_tree_stands_in_the_world(k):
    """Reviewer: lower leaves facing 64 degrees down saw neither sun nor sky: 73-89 % black under crowns."""
    n = _exported(trees.crown_mesh(k)).vertex_normals
    world = n / [1.0, trees.TYPICAL_STRETCH, 1.0]  # normals under the (r, h, r) stretch, h = 3 r
    down = np.degrees(np.arctan2(-world[:, 1], np.hypot(world[:, 0], world[:, 2])))
    assert down.max() <= trees.MAX_DOWN_DEG + 0.5


WORLD = json.loads((ROOT / "world.json").read_text())["regions"]


@pytest.mark.parametrize("region_id", WORLD)
def test_no_trunk_stands_on_a_street_surface_or_under_a_roof(region_id):
    """#45: trunks kept off the carriageway's centreline width only stood on pavements (ringles-cross: 78) and, near
    edges, on the carriageway (3). No trunk, its foot's radius included, now touches a carriageway or paving triangle
    of roads.glb or a landmark road; and none stands under a roof (review: one moved off a pavement into the water
    tower, its crown through the roof)."""
    import trimesh
    from shapely import STRtree, points, polygons
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    o = m["coordinates"]["origin_bng"]

    def plan(names, files, up):
        tris = []
        for f in files:
            for g in trimesh.load(regions.path(region_id) / f, force="scene").geometry.values():
                if names is None or g.visual.material.name in names:
                    keep = g.face_normals[:, 1] > up  # surfaces (and roofs), not their skirts or walls
                    v = g.vertices[g.faces[keep]]
                    tris.append(np.stack([v[:, :, 0] + o["e"], -v[:, :, 2] + o["n"]], axis=2))
        tris = np.concatenate(tris) if tris else np.empty((0, 3, 2))
        return STRtree(polygons(np.concatenate([tris, tris[:, :1]], axis=1)))
    landmarks = [x["file"] for x in m["landmarks"]]
    streets_ = plan({"M_tarmac", "M_landmark", *(f"M_{p}" for p in streets.PAVED_MATERIALS.values())},
                    [m["files"]["roads"]["file"]], 0.5)
    roads_ = plan({"M_landmark"}, [f for f in landmarks if "road" in f or "street" in f], 0.5)
    roofs = plan(None, [m["files"]["buildings"]["file"]] + landmarks, 0.2)
    rows = json.loads((regions.path(region_id) / "trees.json").read_text())["trees"]
    xy = np.array([[r[0] / 100 + o["e"], -r[1] / 100 + o["n"]] for r in rows])
    foot = np.array([r[4] for r in rows]) * trees.TRUNK_RADIUS
    for name, tree, reach in (("a street surface", streets_, foot - 0.01), ("a landmark road", roads_, foot - 0.01),
                              ("a roof", roofs, np.zeros(len(xy)))):
        hits = tree.query(points(xy), predicate="dwithin", distance=np.maximum(reach, 0.0))
        bad = np.unique(hits[0])
        assert len(bad) == 0, f"{len(bad)} trunks on {name}, e.g. at {xy[bad[:3]].round(1).tolist()}"


@pytest.mark.parametrize("region_id", WORLD)
def test_no_trunk_stands_in_the_water(region_id):
    """#57: a trunk stood in the stream by Hempstead Lane (Unreal check of 7a8b4ef): #45 kept trunks off streets, not
    water. No trunk, its foot's radius included, now touches a water triangle."""
    import trimesh
    from shapely import STRtree, points, polygons
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    if "water" not in m["files"]:
        return
    o = m["coordinates"]["origin_bng"]
    g = trimesh.load(regions.path(region_id) / m["files"]["water"]["file"], force="mesh")
    v = g.vertices[g.faces]
    tris = np.stack([v[:, :, 0] + o["e"], -v[:, :, 2] + o["n"]], axis=2)
    water_ = STRtree(polygons(np.concatenate([tris, tris[:, :1]], axis=1)))
    rows = json.loads((regions.path(region_id) / "trees.json").read_text())["trees"]
    xy = np.array([[r[0] / 100 + o["e"], -r[1] / 100 + o["n"]] for r in rows])
    foot = np.array([r[4] for r in rows]) * trees.TRUNK_RADIUS
    hits = water_.query(points(xy), predicate="dwithin", distance=np.maximum(foot - 0.01, 0.0))
    bad = np.unique(hits[0])
    assert len(bad) == 0, f"{len(bad)} trunks in the water, e.g. at {xy[bad[:3]].round(1).tolist()}"
