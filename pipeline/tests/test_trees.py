import json
from pathlib import Path

import numpy as np
import pytest
import shapely

from vuckfield import meshes, streets, textures, trees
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
    ts = detected()
    ts = [*trees.with_contexts(ts[:1], lambda e, n: (np.full(len(e), "lawn"), np.zeros(len(e))), None, None), *ts[1:]]
    entry = trees.export(ts, region(), tmp_path)
    data = json.loads((tmp_path / "trees.json").read_text())
    assert entry["count"] == len(data["trees"]) == 3
    x, y, z, h, r, variant, yaw = data["trees"][0]  # seven fields a row, as the importer unpacks them
    assert 0 <= variant < trees.CROWN_VARIANTS and 0 <= yaw < 360
    # each tree's context beside the rows, in the rows' order (#158, D158.4): -1 where none was given
    assert data["contexts"] == list(trees.CONTEXTS) and data["context"] == [3, -1, -1]
    assert entry["contexts"] == {"riverside": 0, "woods": 0, "street": 0, "garden": 1, "field": 0}
    assert set(entry["prototypes"]) == {"trunk", *(f"crown_{k}" for k in range(trees.CROWN_VARIANTS))}
    for p in entry["prototypes"].values():
        assert (tmp_path / p["file"]).stat().st_size == p["bytes"]


def test_each_tree_takes_the_first_context_that_holds_for_its_trunk():
    """#158 (D158.4): riverside (within RIVERSIDE_M of water), woods (a wood's or scrub's cover), street (within
    STREET_M of a carriageway), garden (the town's lawn), field (the rest), in that order. Only the context changes."""
    water = shapely.box(0, 0, 10, 1000)        # a river along E 0..10
    road = shapely.box(500, 0, 508, 1000)      # a carriageway along E 500..508
    wood = shapely.box(0, 500, 1000, 1000)     # north of N 500 a wood, south of it the town; east of E 700 a meadow,
    scrub = shapely.box(300, 300, 400, 400)    # east of E 850 the countryside (no cover mapped)
    # the rule reads distances and cover names only, nothing that turns with the map: boxes at the origin will do

    def cover_at(e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        names = np.where(shapely.contains_xy(wood, e, n), "wood", np.where(
            shapely.contains_xy(scrub, e, n), "scrub", np.where(e > 850, "countryside", np.where(
                e > 700, "meadow", "lawn"))))
        return names, np.zeros(len(e))

    r, s = trees.RIVERSIDE_M, trees.STREET_M
    assert (r, s) == (10.0, 6.0)  # D158.4's reaches
    want = [("riverside", (10 + r - 0.1, 700)),  # in the wood, by the river
            ("woods", (10 + r + 0.1, 700)),      # past the river's reach
            ("woods", (508 + s - 1.0, 700)),     # in the wood, by the road: a wood's tree
            ("woods", (350, 350)),               # scrub
            ("riverside", (12, 200)),            # in the town, by the river
            ("street", (508 + s - 0.1, 200)),    # in the town, by the road
            ("garden", (508 + s + 0.1, 200)),    # past the road's reach
            ("street", (500 - s + 0.1, 200)),    # on its other side
            ("field", (800, 200)),               # the meadow
            ("field", (900, 200))]               # the countryside
    given = [trees.Tree(e, n, 10.0, 12.0, 4.0, k, 30.0, 0.8) for k, (_, (e, n)) in enumerate(want)]
    got = trees.with_contexts(given, cover_at, road, water)
    assert [trees.CONTEXTS[t.context] for t in got] == [w for w, _ in want]
    assert [t.__class__(**{**t.__dict__, "context": -1}) for t in got] == given  # nothing else moves
    assert trees.with_contexts([], cover_at, road, water) == []
    alone = trees.with_contexts(given[4:7], cover_at, None, shapely.Polygon())  # no carriageway, no water near
    assert [trees.CONTEXTS[t.context] for t in alone] == ["garden"] * 3
    assert trees.CONTEXTS.index("riverside") == 0 and len(set(trees.CONTEXTS)) == 5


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


@pytest.mark.parametrize("k", [k for k, kind in enumerate(trees.CROWN_KINDS) if kind == "broadleaf"])
def test_crown_normals_lean_out_from_the_middle_so_the_crown_shades_as_one_volume(k):
    back = _exported(trees.crown_mesh(k))
    out = back.vertices - [0, (trees.CROWN_BASE + 1) / 2, 0]
    out[:, 1] *= trees.PROTOTYPES[k][3] ** 2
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


# --- prototypes by size (#158) ---------------------------------------------------------------------------------------

def _z_up(m):
    return m.vertices @ np.linalg.inv(meshes.Z_UP_TO_Y_UP[:3, :3]).T


@pytest.mark.parametrize("conifer", [False, True])
def test_crown_variant_takes_its_kinds_band_of_radius_and_squat_or_tall(conifer):
    """Each band's edge read just either side of it (off the edges' own values), at heights either side of the tall
    line; every prototype is reached, each of the kind asked for, in order of size."""
    edges = trees.CONIFER_RADII if conifer else trees.BROADLEAF_RADII
    radii = [1.37, *(e + d for e in edges for d in (-0.013, 0.017)), 9.71]
    got = {}
    for r in radii:
        for hr in (1.9, trees.BROADLEAF_TALL - 0.011, trees.BROADLEAF_TALL + 0.013, 5.3):
            k = trees.crown_variant(conifer, r, hr * r)
            assert trees.CROWN_KINDS[k] == ("conifer" if conifer else "broadleaf")
            band = int(sum(r >= e for e in edges))
            got[k] = (band, False if conifer else hr >= trees.BROADLEAF_TALL)
            p = trees.PROTOTYPES[k]
            others = [q for q in trees.PROTOTYPES if q[0] == p[0]]
            assert sorted({q[2] for q in others}).index(p[2]) == band  # the band's own typical radius
            if not conifer:
                assert (p[3] > trees.BROADLEAF_TALL) == (hr >= trees.BROADLEAF_TALL)
    assert sorted(got) == [k for k, kind in enumerate(trees.CROWN_KINDS) if kind == ("conifer" if conifer else
                                                                                        "broadleaf")]


def test_detect_draws_each_tree_with_the_prototype_for_its_kind_and_size():
    ts = detected()  # under LEAF_OFF_MIN_TREES: leaf-off, so a crown stopping the pulses high up is a conifer
    conifer = [t.deep < trees.EVERGREEN_MAX_DEEP for t in ts]
    assert any(conifer) and not all(conifer)
    assert all(t.variant == trees.crown_variant(c, t.radius, t.height) for t, c in zip(ts, conifer))


def crowns_scene(crowns, pen=None):
    """Crowns (e, n, height, radius) on flat open ground; the last return gets `pen` metres into each (None: to the
    ground, as with the leaves off)."""
    def first(ee, nn):
        return GROUND + np.maximum.reduce([crown(ee, nn, *c) for c in crowns])

    def last(ee, nn):
        f = first(ee, nn)
        return np.full(ee.shape, GROUND) if pen is None else np.where(f > GROUND + 1, f - pen, GROUND)

    dtm, lst, fst = raster(lambda ee, nn: np.full(ee.shape, GROUND)), raster(last), raster(first)
    return trees.detect(region(), dtm, lst, fst, [], [], Flat())


def test_detect_draws_a_tall_narrow_crown_on_its_bands_tall_prototype_and_a_squat_one_on_the_squat():
    ts = crowns_scene([(30, 30, 14, 2.5), (80, 80, 7, 4.0)])
    (tall,) = near(ts, 30, 30)
    (squat,) = near(ts, 80, 80)
    for t, want in ((tall, True), (squat, False)):
        assert t.variant == trees.crown_variant(False, t.radius, t.height)
        assert trees.CROWN_KINDS[t.variant] == "broadleaf"
        assert (trees.PROTOTYPES[t.variant][3] > trees.BROADLEAF_TALL) == want


def test_a_leaf_on_survey_draws_no_conifer_through_detect():
    """Enough crowns that the survey is judged (LEAF_OFF_MIN_TREES), every one stopping the pulses a metre in, as
    leaves on do: none is drawn as a conifer, though each alone would read as one."""
    grid = [(e, n, 9.0, 3.0) for e in (15, 37, 59, 81, 103) for n in (15, 37, 59, 81, 103)]
    ts = crowns_scene(grid, pen=1.0)
    assert len(ts) >= trees.LEAF_OFF_MIN_TREES and not trees.surveyed_leaf_off(ts)
    assert all(t.deep < trees.EVERGREEN_MAX_DEEP for t in ts)
    assert {trees.CROWN_KINDS[t.variant] for t in ts} == {"broadleaf"}


def test_each_prototypes_band_holds_its_typical_size():
    for kind, material, r, hr in trees.PROTOTYPES:
        k = trees.PROTOTYPES.index((kind, material, r, hr))
        assert trees.crown_variant(kind == "conifer", r, r * hr) == k


@pytest.mark.parametrize("k", [k for k, kind in enumerate(trees.CROWN_KINDS) if kind == "broadleaf"])
def test_a_broadleaf_cards_come_out_undistorted_and_as_wide_as_their_leaves_texture(k):
    """On a tree of its typical size, every card is square and right-angled in the world, whatever way it faces (the
    instance's stretch upwards undone by the card's squash), and as wide as its texture's spray was laid for."""
    m = trees.crown_mesh(k)
    _, material, r, hr = trees.PROTOTYPES[k]
    c = _z_up(m).reshape(-1, 4, 3) * [r, r, r * hr]
    e1, e2 = c[:, 1] - c[:, 0], c[:, 3] - c[:, 0]
    cos = np.abs(np.einsum("ij,ij->i", e1, e2)) / np.linalg.norm(e1, axis=1) / np.linalg.norm(e2, axis=1)
    ratio = np.linalg.norm(e2, axis=1) / np.linalg.norm(e1, axis=1)
    assert np.degrees(np.arccos(cos)).min() > 80 and np.abs(ratio - 1).max() < 0.06
    width, _ = trees.world_cards(_z_up(m), r, r * hr)
    assert np.median(width) == pytest.approx(textures.LEAVES[material], rel=0.08)
    assert m.visual.material.name == f"M_{material}"


def test_bigger_broadleaf_bands_lay_their_leaves_on_wider_textures():
    by_band = sorted({(r, textures.LEAVES[m]) for kind, m, r, _ in trees.PROTOTYPES if kind == "broadleaf"})
    assert [w for _, w in by_band] == sorted(w for _, w in by_band) and len(by_band) == len(textures.LEAVES)


@pytest.mark.parametrize("k", [k for k, kind in enumerate(trees.CROWN_KINDS) if kind == "conifer"])
def test_conifer_cards_are_a_needle_texture_wide_and_repeat_along_in_metres(k):
    """A conifer's cards come out about textures.NEEDLE_SEG_M wide on a tree of its typical size, so a bigger tree
    has more of them, and their texture repeats along each at its own length: v = metres from the trunk end /
    NEEDLE_SEG_M, u 0..1 across."""
    m = trees.crown_mesh(k)
    _, material, r, hr = trees.PROTOTYPES[k]
    v = _z_up(m)
    width, length = trees.world_cards(v, r, r * hr)
    tiers = width[:-2]  # less the leader's two cards
    assert np.median(tiers) == pytest.approx(textures.NEEDLE_SEG_M, rel=0.1)
    assert width[-2:].max() <= 1.1 * textures.NEEDLE_SEG_M  # the leader's no wider than a tier's
    assert (tiers / length[:-2]).max() < 1.5  # a short card near the tip is not much wider than it is long
    # the needle strip fills each card out to its corners (textures._branch): those reach about the LIDAR radius
    assert np.hypot(v[:, 0], v[:, 1]).max() <= 1.07
    uv = m.visual.uv.reshape(-1, 4, 2)
    assert np.array_equal(uv[:, :, 0], np.tile([0.0, 1.0, 1.0, 0.0], (len(uv), 1)))
    assert np.all(uv[:, :2, 1] == 0)
    assert np.allclose(uv[:, 2, 1], length / textures.NEEDLE_SEG_M) and np.allclose(uv[:, 3, 1], uv[:, 2, 1])
    assert m.visual.material.name == f"M_{material}"


def test_a_bigger_conifer_has_more_cards_and_longer_ones():
    small, big = (k for k, kind in enumerate(trees.CROWN_KINDS) if kind == "conifer")
    ms, mb = trees.crown_mesh(small), trees.crown_mesh(big)
    assert len(mb.faces) > 1.5 * len(ms.faces)
    assert mb.visual.uv[:, 1].max() > 1.5 * ms.visual.uv[:, 1].max()


def test_a_leaf_on_survey_draws_no_conifers_rather_than_all():
    dense = [trees.Tree(i * 10.0, 0.0, 0.0, 10.0, 3.0, 0, 0.0, deep=0.05) for i in range(25)]
    assert not trees.surveyed_leaf_off(dense)
    leaf_off = [trees.Tree(i * 10.0, 0.0, 0.0, 10.0, 3.0, 0, 0.0, deep=0.8) for i in range(25)]
    assert trees.surveyed_leaf_off(leaf_off)



@pytest.mark.parametrize("k", range(trees.CROWN_VARIANTS))
def test_no_leaf_faces_steeply_down_once_the_tree_stands_in_the_world(k):
    """Reviewer: lower leaves facing 64 degrees down saw neither sun nor sky: 73-89 % black under crowns. On a tree
    of the prototype's typical height / radius."""
    n = _exported(trees.crown_mesh(k)).vertex_normals
    world = n / [1.0, trees.PROTOTYPES[k][3], 1.0]  # normals under the (r, h, r) stretch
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
def test_built_trees_each_have_a_context_by_the_water_and_streets_drawn(region_id):
    """#158 (D158.4): trees.json gives every row a context, beside the rows, and the manifest counts them. Against
    what is drawn (the build reads the plan's carriageways, landmark roads and road bridges' decks included, and
    water.outline: what roads.glb's tarmac, the landmark roads and water.glb draw): a trunk within RIVERSIDE_M of
    drawn water is riverside, one within STREET_M of a drawn carriageway riverside, woods or street (CONTEXT_TOL_M
    inside each: the drawn meshes reach ~3 mm past the plan; west-park's tree 5.4 m from a road deck and budletts'
    5.5 m from one caught the decks left out). The converse more than CONTEXT_INSIDE_M inside the box, where the
    neighbour draws nothing: a street trunk stands within STREET_M of a drawn carriageway, a riverside one within
    RIVERSIDE_M of drawn water (CONTEXT_FAR_M past each: the meshes' vertices, the carriageway's fillets)."""
    import trimesh
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    o = m["coordinates"]["origin_bng"]
    data = json.loads((regions.path(region_id) / m["trees"]["file"]).read_text())
    ctx = np.array(data["context"])
    assert data["contexts"] == list(trees.CONTEXTS) and len(ctx) == len(data["trees"])
    assert ((ctx >= 0) & (ctx < len(trees.CONTEXTS))).all()
    assert m["trees"]["contexts"] == {c: int((ctx == k).sum()) for k, c in enumerate(trees.CONTEXTS)}
    xy = np.array([[r[0] / 100 + o["e"], -r[1] / 100 + o["n"]] for r in data["trees"]]).reshape(-1, 2)
    pts = shapely.points(xy)

    def drawn(files, material=None):
        polys = []
        for f in files:
            for g in trimesh.load(regions.path(region_id) / f, force="scene").dump():
                if material is not None and g.visual.material.name != material:
                    continue
                v = np.asarray(g.vertices)[np.asarray(g.faces)]
                tri = np.stack([v[:, :, 0] + o["e"], -v[:, :, 2] + o["n"]], axis=2)
                polys.append(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))
        return shapely.union_all(np.concatenate(polys)) if polys else shapely.Polygon()

    r = Region.load(region_id)
    lm_roads = [f"landmark_{lm['id']}.glb" for lm in r.landmarks if lm["osm"].startswith("highway=")]
    water = drawn([m["files"]["water"]["file"]] if "water" in m["files"] else [])
    roads = shapely.union_all([drawn([m["files"]["roads"]["file"]], "M_tarmac"),
                               drawn([f for f in lm_roads if (regions.path(region_id) / f).exists()])])
    k = {c: i for i, c in enumerate(trees.CONTEXTS)}
    river = shapely.dwithin(water, pts, trees.RIVERSIDE_M - CONTEXT_TOL_M)
    assert (ctx[river] == k["riverside"]).all(), xy[river & (ctx != k["riverside"])][:3].round(1).tolist()
    road = shapely.dwithin(roads, pts, trees.STREET_M - CONTEXT_TOL_M)
    by_road = np.isin(ctx[road], [k["riverside"], k["woods"], k["street"]])
    assert by_road.all(), xy[road][~by_road][:3].round(1).tolist()
    inner = shapely.contains_xy(shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).buffer(-CONTEXT_INSIDE_M),
                                xy[:, 0], xy[:, 1])
    for name, geom, reach in (("street", roads, trees.STREET_M), ("riverside", water, trees.RIVERSIDE_M)):
        far = inner & (ctx == k[name]) & ~shapely.dwithin(geom, pts, reach + CONTEXT_FAR_M)
        assert not far.any(), (name, xy[far][:3].round(1).tolist())


CONTEXT_TOL_M = 0.05  # the drawn meshes reach ~3 mm past the plan's geometry (review rv158ctx)
CONTEXT_INSIDE_M = 30.0  # the converse only this far inside the box: nearer the edge the neighbour draws
CONTEXT_FAR_M = 0.5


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
