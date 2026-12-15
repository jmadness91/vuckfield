import math
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import Polygon

from vuckfield import outlines, roofs
from vuckfield.osm import Way
from vuckfield.terrain import Terrain

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

GROUND = 40.0


def house_way(x0=50, y0=50, w=10, d=7, wid=1, tags=None):
    return Way(wid, tags or {"building": "house"},
               [(x0, y0), (x0 + w, y0), (x0 + w, y0 + d), (x0, y0 + d), (x0, y0)])


def lidar_for(way, shape, eave, rise, res=0.25):
    """Synthetic DTM/DSM at 0.25 m with a roof of the given shape over the footprint."""
    n = int(120 / res)
    dtm = Terrain(np.full((n, n), GROUND), west=0, north=120, res=res)
    xs = np.arange(n) * res + res / 2
    X, Y = np.meshgrid(xs, 120 - xs)
    frame = roofs.Frame.of(way.polygon())
    a, b = frame.to_ab(X, Y)
    inside = shapely.contains_xy(way.polygon(), X, Y)
    h = GROUND + np.where(inside, eave + rise * roofs._f(shape, a, b, frame), 0.0)
    return dtm, Terrain(h, west=0, north=120, res=res)


# 9 Harlands Mews (harlands 442957853) as the build draws it: six corners whose walls are 0.03-0.13 deg off parallel
MEWS_9 = [(547971.2078851264, 120314.58875821704), (547960.2623829261, 120308.56745991368),
          (547964.8274940089, 120300.29606037568), (547969.6565992378, 120302.96005025045),
          (547968.4932215431, 120305.06343423568), (547974.6093124284, 120308.43186977437)]


@pytest.mark.parametrize("deg", [0.0, 17.37, 140.37])
def test_a_frame_moves_no_more_than_its_outline(deg):
    """#87: CI (Linux) fitted 9 Harlands Mews another roof than Windows did (rms 0.19 against 0.16): the platforms'
    projections place its corners up to 3e-9 m apart, GEOS's minimum rotated rectangle moved its corners by up to
    1e-5 m for that, and the wings fit rounds its cut lines to 0.1 mm. The frame must move no more than the outline,
    and stay the outline's minimum-area rectangle."""
    from shapely import affinity
    plan = affinity.rotate(Polygon(MEWS_9), deg, origin=MEWS_9[0])
    f0 = roofs.Frame.of(plan)
    rect = f0.rectangle()
    # GEOS's own rectangle falls short of the outline by up to 1e-5 m (its area is 6e-5 m^2 under this one's)
    assert rect.buffer(1e-6).contains(plan) and rect.area <= plan.minimum_rotated_rectangle.area + 1e-3
    rng = np.random.default_rng(87)
    pts = np.asarray(plan.exterior.coords)[:-1]
    for _ in range(25):
        moved = pts + rng.uniform(-3e-9, 3e-9, pts.shape)
        f1 = roofs.Frame.of(Polygon(moved))
        for k in ("cx", "cy", "hl", "hw"):
            assert abs(getattr(f1, k) - getattr(f0, k)) < 2e-8, k
        assert abs(f1.ux - f0.ux) < 1e-8 and abs(f1.uy - f0.uy) < 1e-8


@pytest.mark.parametrize("shape", ["flat", "gabled", "gabled_x", "hipped"])
def test_fit_recovers_shape_and_heights(shape):
    way = house_way()
    rise = 0.0 if shape == "flat" else 3.0
    dtm, dsm = lidar_for(way, shape, 5.0, rise)
    roof = roofs.fit_roof(way, dtm, dsm)
    assert roof.shape == shape
    assert roof.eave == pytest.approx(5.0, abs=0.3)
    assert roof.rise == pytest.approx(rise, abs=0.4)
    assert roof.ground == pytest.approx(GROUND)
    assert roof.source == "lidar"


@pytest.mark.parametrize("shape", ["gabled", "gabled_x", "hipped"])
def test_a_floored_eave_keeps_the_ridge(shape):
    """#72: a chalet bungalow, eave 1.6 m and ridge 5.6 m, fits an eave under the 2 m floor. Raised to the floor with
    its rise kept, the whole roof stood 0.4 m too high. Refitted with the eave there, the ridge is never above the
    LIDAR's; on this sharp synthetic roof it comes 0.16-0.30 m under it, as the shallower slopes share the floor's
    error (on the 1 m LIDAR, whose ridges are blurred, it stands 0.04-0.14 m over the highest sample)."""
    way = house_way(w=10, d=8)
    dtm, dsm = lidar_for(way, shape, 1.6, 4.0)
    roof = roofs.fit_roof(way, dtm, dsm)
    assert roof.shape == shape and roof.eave == roofs.EAVE_RANGE_M[0]
    assert 5.6 - 0.35 < roof.eave + roof.rise < 5.6 + 0.05


@pytest.mark.parametrize("region_id, ids", [
    ("town-centre", (424326302, 424326299, 424326292, 424326303, 424326307)),  # Oaklea Way 9, 11, 13, 15, 17
])
def test_a_floored_eave_keeps_the_ridge_on_real_roofs(region_id, ids):
    """#72 on the LIDAR: Oaklea Way's chalet bungalows fit eaves of 1.56-1.71 m. Floored with their rise kept, four
    ridges stood 0.46-0.72 m above the highest LIDAR sample over the house; refitted at the floor, within 0.2 m, and
    never far under it (no. 9: 0.61 m under its highest, 6.40 m, while its ridge band's 90th percentile is 5.87 m)."""
    import importlib.util
    from test_outlines import _need_classes
    from vuckfield.align import footprint_samples
    cache = Path(__file__).resolve().parents[2] / "data" / "cache" / region_id
    if not (cache / "dsm_lz_1m.tif").exists():
        pytest.skip(f"needs {region_id} LIDAR")
    _need_classes(region_id)
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings(region_id)
    for way in (w for w in ways if w.id in ids):
        shift = roof_report.SHIFTS[region_id].get(way.id, (0.0, 0.0))
        roof = roofs.fit_roof(way, dtm, dsm, way.id not in roof_report.UNSEEN[region_id], shift)
        dx, dy = roofs._local_offset(way, dtm, dsm, shift)
        pts = footprint_samples(way, inset=0.5)
        top = float((dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy) - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)).max())
        ridge = roof.eave + roof.rise
        assert roof.eave == roofs.EAVE_RANGE_M[0] and top - 0.7 < ridge <= top + 0.2, (way.id, roof, top)


def test_building_missing_from_lidar_is_not_fitted():
    way = house_way()
    dtm, _ = lidar_for(way, "flat", 5.0, 0.0)
    assert roofs.fit_roof(way, dtm, dtm) is None


def test_osm_roof_shape_tag_wins():
    way = house_way(tags={"building": "house", "roof:shape": "hipped"})
    dtm, dsm = lidar_for(way, "gabled", 5.0, 3.0)
    assert roofs.fit_roof(way, dtm, dsm).shape == "hipped"


@pytest.mark.parametrize("orientation, lidar, drawn", [
    ("across", "gabled_x", "gabled_x"),  # the LIDAR agrees: the fit's own gable stands, its rise with it
    ("across", "flat", "gabled_x"),      # the LIDAR cannot tell (a flat roof here): the tag wins, as roof:shape does
    ("along", "flat", "gabled"),
    (None, "flat", "gabled"),            # untagged orientation is along (OSM's default)
    ("across", "gabled", "gabled"),      # the LIDAR plainly shows the ridge the other way: it wins (Lion Mews 1, 4, 7)
    ("along", "gabled_x", "gabled_x"),
])
def test_roof_orientation_turns_a_tagged_gable(orientation, lidar, drawn):
    """#71: `roof:orientation=across` puts a tagged gable's ridge across the long axis. Oaklea Way's semis (town-centre
    424326307/303) are tagged so; read as along, one half drew a gable of no rise. Unless the other way fits plainly
    better (by ORIENTATION_GAIN)."""
    tags = {"building": "house", "roof:shape": "gabled", **({"roof:orientation": orientation} if orientation else {})}
    way = house_way(tags=tags)
    dtm, dsm = lidar_for(way, lidar, 5.0, 0.0 if lidar == "flat" else 3.0)
    roof = roofs.fit_roof(way, dtm, dsm)
    assert roof.shape == drawn
    if drawn == lidar:
        assert roof.eave == pytest.approx(5.0, abs=0.3) and roof.rise == pytest.approx(3.0, abs=0.4)


@pytest.mark.parametrize("past, drawn", [(-0.01, "gabled_x"), (0.01, "gabled")])
def test_roof_orientation_gives_way_only_to_a_plainly_better_fit(monkeypatch, past, drawn):
    """#71, probed at the limit: a roof between the two gables (0.6 of the heights of the gable along, 0.4 of the one
    across), tagged across, the gable along fitting with `ratio` of the tagged one's rms. With ORIENTATION_GAIN just
    under the ratio the tag stands; just over, the ridge turns. (The trimmed fit is too jumpy under a small change of
    roof to set the ratio itself to a hundredth.)"""
    way = house_way(tags={"building": "house", "roof:shape": "gabled", "roof:orientation": "across"})
    dtm, _ = lidar_for(way, "flat", 5.0, 0.0)
    _, along = lidar_for(way, "gabled", 5.0, 3.0)
    _, across = lidar_for(way, "gabled_x", 5.0, 3.0)
    dsm = Terrain(0.6 * along.h + 0.4 * across.h, west=0, north=120, res=0.25)
    pts = roofs.footprint_samples(way, inset=roofs.FIT_INSET_M)
    h = dsm.sample(pts[:, 0], pts[:, 1]) - GROUND
    frame = roofs.Frame.of(way.polygon())
    a, b = frame.to_ab(pts[:, 0], pts[:, 1])
    ratio = (roofs._trimmed_fit(roofs._f("gabled", a, b, frame), h)[0]
             / roofs._trimmed_fit(roofs._f("gabled_x", a, b, frame), h)[0])
    assert 0.6 < ratio < 0.9
    monkeypatch.setattr(roofs, "ORIENTATION_GAIN", ratio + past)
    assert roofs.fit_roof(way, dtm, dsm).shape == drawn


@pytest.mark.parametrize("region_id, drawn", [
    ("town-centre", {424326303: "gabled_x", 424326307: "gabled_x"}),  # Oaklea Way 15/17: #52's fourth semi matches
    ("new-town", {518086811: "gabled", 518086814: "gabled_x", 518086817: "gabled_x", 518086820: "gabled",  # Lion
                  518086822: "gabled_x", 518086824: "gabled_x", 518086827: "gabled"}),  # Mews 1-7, all tagged across
])
def test_tagged_gables_on_real_roofs(region_id, drawn):
    """#71 on the LIDAR: the tag turns Oaklea Way's semi across, as the LIDAR does; Lion Mews 1, 4 and 7, tagged
    across with the rest of their terrace, fit plainly along (ratios 0.36-0.76) and stay so."""
    import importlib.util
    from test_outlines import _need_classes
    cache = Path(__file__).resolve().parents[2] / "data" / "cache" / region_id
    if not (cache / "dsm_lz_1m.tif").exists():
        pytest.skip(f"needs {region_id} LIDAR")
    _need_classes(region_id)
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings(region_id)
    got = {w.id: roofs.fit_roof(w, dtm, dsm, w.id not in roof_report.UNSEEN[region_id],
                                roof_report.SHIFTS[region_id].get(w.id, (0.0, 0.0))).shape
           for w in ways if w.id in drawn}
    assert got == drawn


def test_roof_orientation_is_read_for_gables_only():
    """A hip (or a half-hip, drawn as one) keeps its ridge along: across, it would be shorter than nothing."""
    for shape in ("hipped", "half-hipped"):
        assert roofs.tagged_shape({"roof:shape": shape, "roof:orientation": "across"}) == "hipped"
    assert roofs.tagged_shape({"roof:shape": "gabled", "roof:orientation": "across"}) == "gabled_x"
    assert roofs.tagged_shape({"roof:orientation": "across"}) is None


def test_default_roof_turns_a_tagged_gable_and_keeps_its_pitch():
    """A house the LIDAR does not see, tagged across: the ridge across, rising at the default pitch over its half-length
    (the slopes run along the long side), not over its half-width."""
    r = roofs.default_roof(house_way(tags={"building": "house", "roof:shape": "gabled",
                                           "roof:orientation": "across"}), GROUND)  # 10 x 7 m
    assert r.shape == "gabled_x" and r.rise == pytest.approx(5.0 * math.tan(math.radians(35)))
    walls, top = roofs.building_parts(house_way().polygon(), r, GROUND - 0.5, (0.0, 0.0))
    ridge = top.verts[np.isclose(top.verts[:, 2], GROUND + r.eave + r.rise)]
    assert len(ridge) >= 2 and np.allclose(ridge[:, 0], 55.0) and np.ptp(ridge[:, 1]) == pytest.approx(7.0)


def test_default_roof_uses_levels_and_pitch():
    r = roofs.default_roof(house_way(tags={"building": "house", "building:levels": "3"}), GROUND)
    assert r.shape == "gabled" and r.eave == pytest.approx(8.4) and r.source == "tags"
    assert r.rise == pytest.approx(3.5 * math.tan(math.radians(35)))
    assert roofs.default_roof(house_way(tags={"building": "garage"}), GROUND).shape == "flat"


def test_a_house_tagged_taller_than_any_house_takes_the_default():
    """#59: a house the LIDAR cannot check, tagged 8 levels on a two-storey estate, stood 25 m tall. A house is
    believed up to 3 storeys from a tag alone; a block of flats keeps its tag."""
    r = roofs.default_roof(house_way(tags={"building": "yes", "building:levels": "8"}), GROUND)
    assert r.eave == pytest.approx(roofs.FALLBACK_EAVE_M) and r.source == "default"
    for tags in ({"height": "30"}, {"building:levels": "3", "height": "40"}):  # a roof 22-32 m high on 3 storeys
        r = roofs.default_roof(house_way(tags={"building": "house", **tags}), GROUND)
        assert r.eave + r.rise <= 13.4 and r.source == "default", tags
    r = roofs.default_roof(house_way(tags={"building": "house", "building:levels": "3", "height": "12"}), GROUND)
    assert r.source == "tags" and r.eave + r.rise == pytest.approx(12.0)
    flats = Way(2, {"building": "apartments", "building:levels": "5"}, [(0, 0), (30, 0), (30, 12), (0, 12), (0, 0)])
    assert roofs.default_roof(flats, GROUND).eave == pytest.approx(13.8)
    block = Way(3, {"building": "residential", "building:levels": "4"}, [(0, 0), (40, 0), (40, 25), (0, 25), (0, 0)])
    assert roofs.default_roof(block, GROUND).eave == pytest.approx(11.1)  # residential, but no house's footprint


def test_a_house_the_point_cloud_does_not_see_flat_at_two_storeys_is_a_shell():
    """#59: walls up and no roof in 2020 (ridgewood's new estate): the LIDAR fit drew flat boxes 4.5-5 m high among
    pitched roofs. Where the point cloud sees no building there, such a house takes the default roof; a low flat
    roof it does not see (a carport, a shed) stays."""
    way = house_way()
    dtm, dsm = lidar_for(way, "flat", 4.6, 0.0)
    assert roofs.fit_roof(way, dtm, dsm).shape == "flat"
    assert roofs.fit_roof(way, dtm, dsm, seen=False) is None
    dtm, dsm = lidar_for(way, "flat", 2.4, 0.0)
    assert roofs.fit_roof(way, dtm, dsm, seen=False).shape == "flat"
    dtm, dsm = lidar_for(way, "gabled", 5.0, 3.0)
    assert roofs.fit_roof(way, dtm, dsm, seen=False).shape == "gabled"


SITE = (547150.0, 119460.0)  # west, north of the synthetic LIDAR below: ridgewood's estate


def _estate_way(deg=30.0, tags=None):
    """A 10 x 7 m outline at ridgewood's estate, turned `deg` about its first corner."""
    plan = affinity.rotate(Polygon([(547175, 119425), (547185, 119425), (547185, 119432), (547175, 119432)]), deg,
                           origin=(547175, 119425))
    return Way(7, tags or {"building": "house"}, list(plan.exterior.coords))


def _site(way, eave, rails=None, shape="flat", rise=0.0, size=60.0):
    """#59: a `shape` roof `eave` m over flat ground round `way`: the DTM and the DSM at 0.25 m, and the point cloud's
    see-through tops at 0.5 m, `rails(e, n)` giving each cell's top over the DTM (0: none) from its centre."""
    west, north = SITE
    k = int(size / 0.25)
    X, Y = np.meshgrid(west + (np.arange(k) + 0.5) * 0.25, north - (np.arange(k) + 0.5) * 0.25)
    frame = roofs.Frame.of(way.polygon())
    a, b = frame.to_ab(X, Y)
    inside = shapely.contains_xy(way.polygon(), X, Y)
    dtm = Terrain(np.full((k, k), GROUND), west, north, 0.25)
    dsm = Terrain(GROUND + np.where(inside, eave + rise * roofs._f(shape, a, b, frame), 0.0), west, north, 0.25)
    m = int(size / 0.5)
    E, N = np.meshgrid(west + (np.arange(m) + 0.5) * 0.5, north - (np.arange(m) + 0.5) * 0.5)
    cm = np.zeros((m, m)) if rails is None else np.round(rails(E, N) * 100)
    return dtm, dsm, outlines.PointTops(cm.astype(np.uint16), west, north, 0.5)


def _along_walls(way, top):
    """Tops `top` m over the ground in every cell within 0.5 m of the outline's walls (a scaffold round a deck)."""
    walls = way.polygon().boundary
    return lambda e, n: np.where(shapely.distance(walls, shapely.points(e, n)) < 0.5, top, 0.0)


@pytest.mark.parametrize("deck", [2.8, 4.5])
def test_a_flat_home_with_scaffold_standing_on_its_deck_is_a_shell(deck):
    """#59: ridgewood's estate was half built in January 2020. The point cloud sees 18, 20, 53 and 55 Trefoil Way and
    two blocks of flats, flat at 2.8-4.5 m among pitched houses: decks with guard rails ~1 m over them and a scaffold's
    next lift, which the laser saw through. Such a home takes the default roof; a flat roof keeps its fit when nothing
    see-through stands on it, or only what stands lower (a parapet's height) or higher (a tree), and so does any home
    the mapper tagged flat, any roof fitted pitched and any building that is not a home."""
    way = _estate_way()
    dtm, dsm, tops = _site(way, deck, _along_walls(way, deck + 1.0))
    assert roofs.fit_roof(way, dtm, dsm).shape == "flat"            # without the tops, as before
    shells = {}
    assert roofs.fit_roof(way, dtm, dsm, tops=tops, shells=shells) is None and shells == {"scaffolded": 1}
    for kind in ("apartments", "semidetached_house", "yes"):
        home = _estate_way(tags={"building": kind})
        assert roofs.fit_roof(home, dtm, dsm, tops=tops) is None, kind
    for tags in ({"building": "commercial"}, {"building": "garages"},
                 {"building": "house", "roof:shape": "flat"}):
        assert roofs.fit_roof(_estate_way(tags=tags), dtm, dsm, tops=tops).shape == "flat", tags
    _, _, none = _site(way, deck)
    assert roofs.fit_roof(way, dtm, dsm, tops=none).shape == "flat"
    for over in (0.5, 2.3):  # under a rail's height; over the next lift's (a branch)
        _, _, t = _site(way, deck, _along_walls(way, deck + over))
        assert roofs.fit_roof(way, dtm, dsm, tops=t).shape == "flat", over
    for over in (0.7, 2.1):
        _, _, t = _site(way, deck, _along_walls(way, deck + over))
        assert roofs.fit_roof(way, dtm, dsm, tops=t) is None, over
    dtm, dsm, tops = _site(way, deck, _along_walls(way, deck + 1.0), "gabled", 3.0)
    assert roofs.fit_roof(way, dtm, dsm, tops=tops).shape == "gabled"  # a roof on, the scaffold still up


def test_scaffold_must_stand_along_enough_of_the_walls():
    """#59: at least SCAFFOLD_M2_PER_M of cells per metre of outline. Square to the grid at the real origin: one row of
    cells along the 10 m south wall is 5.0 m^2 on a 34 m outline (0.147: a flat roof), one cell more past its corner
    5.25 (0.154: a shell)."""
    way = _estate_way(deg=0.0)
    for cells, shell in ((20, False), (21, True)):
        def rails(e, n, cells=cells):
            return np.where((np.abs(n - 119424.75) < 0.01) & (e > 547175) & (e < 547175 + 0.5 * cells), 3.8, 0.0)
        dtm, dsm, tops = _site(way, 2.8, rails)
        assert (roofs.fit_roof(way, dtm, dsm, tops=tops) is None) == shell, cells


def test_scaffold_is_read_within_reach_of_the_walls():
    """#59: tops further than SCAFFOLD_REACH_M from the walls are no scaffold: a hedge a metre over the deck, 0.75-1.5 m
    out all round (the review of D59.1: read 1.5 m out, or over the band's bounding box, hempstead 513100938 turned)."""
    way = _estate_way()
    plan = way.polygon()

    def hedge(e, n):
        d = shapely.distance(plan, shapely.points(e, n))
        return np.where((d > 0.75) & (d < 1.5), 3.8, 0.0)
    dtm, dsm, tops = _site(way, 2.8, hedge)
    assert roofs.fit_roof(way, dtm, dsm, tops=tops).shape == "flat"


def test_scaffold_on_flat_wings_is_read_where_the_building_stands_over_each_wing():
    """#59: an L of apartments as two flat wings (decks 2.8 and 4.0 m), its outline drawn 14 m south of where it
    stands, on a terrace 2 m over the ground beneath the outline as drawn. A rail 2.0 m over the high wing's deck
    (along the walls just past it: read over the highest wing within reach) and 0.7 m over the low wing's: each alone
    under SCAFFOLD_M2_PER_M (0.14 and 0.12 m^2/m), together a shell; the tops read over the DTM where they stand."""
    plan = Polygon([(547175, 119425), (547191, 119425), (547191, 119431), (547181, 119431), (547181, 119439),
                    (547175, 119439)])
    high = shapely.box(547181, 119425, 547191, 119431)
    drawn = Way(7, {"building": "apartments"}, [(x, y - 14.0) for x, y in plan.exterior.coords])
    west, north = SITE
    X, Y = np.meshgrid(west + (np.arange(240) + 0.5) * 0.25, north - (np.arange(240) + 0.5) * 0.25)
    ground = np.where(Y > 119423.5, GROUND, GROUND - 2.0)
    deck = np.where(shapely.contains_xy(high.buffer(-0.01), X, Y), 4.0, 2.8)
    dtm = Terrain(ground, west, north, 0.25)
    dsm = Terrain(ground + np.where(shapely.contains_xy(plan, X, Y), deck, 0.0), west, north, 0.25)
    roof = roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0))
    assert roof.shape == "complex" and sorted(round(w.eave, 1) for w in roof.wings) == [2.8, 4.0]
    E, N = np.meshgrid(west + (np.arange(120) + 0.5) * 0.5, north - (np.arange(120) + 0.5) * 0.5)
    by_high = (((E > 547191) & (E < 547191.5) & (N > 119425) & (N < 119431))     # east of the high wing
               | ((N > 119424.5) & (N < 119425) & (E > 547181) & (E < 547191.5)))  # and south of it
    by_low = (E > 547174.5) & (E < 547175) & (N > 119425) & (N < 119439)         # west of the low wing
    for rails, shell in ((by_high, False), (by_low, False), (by_high | by_low, True)):
        cm = np.where(by_high & rails, 600, np.where(by_low & rails, 350, 0))     # over the DTM (40 m) there
        tops = outlines.PointTops(cm.astype(np.uint16), west, north, 0.5)
        assert (roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0), tops) is None) == shell
    # the high wing roofed (a gable along it, 2 m rise), the scaffold still up: no shell
    a = np.abs(Y - 119428.0) / 3.0
    deck = np.where(shapely.contains_xy(high.buffer(-0.01), X, Y), 4.0 + 2.0 * (1 - a), 2.8)
    dsm = Terrain(ground + np.where(shapely.contains_xy(plan, X, Y), deck, 0.0), west, north, 0.25)
    roof = roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0))
    assert roof.shape == "complex" and {w.shape for w in roof.wings} != {"flat"}
    assert roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0), tops) == roof


def test_scaffold_is_read_where_the_building_stands():
    """#59: an outline drawn 14 m south of its building (an offset street, D49/D50: fit_roof's `shift`) is read where
    the building stands, its deck and the scaffold on it alike."""
    stands = _estate_way()
    drawn = Way(7, {"building": "house"}, [(x, y - 14.0) for x, y in stands.coords])
    dtm, dsm, tops = _site(stands, 2.8, _along_walls(stands, 3.8))
    assert roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0)).shape == "flat"
    assert roofs.fit_roof(drawn, dtm, dsm, True, (0.0, 14.0), tops) is None


def test_a_home_fitted_as_flat_wings_with_scaffold_on_them_is_a_shell():
    """#59: 35-51 Trefoil Way, a block of flats, fitted as two flat wings (2.96 and 3.44 m): an L of apartments, its
    arms' decks 2.8 and 4.0 m high, rails 1 m over each; a roof with a pitched wing is no shell."""
    plan = affinity.rotate(Polygon([(547175, 119425), (547191, 119425), (547191, 119431), (547181, 119431),
                                    (547181, 119439), (547175, 119439)]), 30.0, origin=(547175, 119425))
    arm = affinity.rotate(shapely.box(547181, 119425, 547191, 119431), 30.0, origin=(547175, 119425))
    way = Way(7, {"building": "apartments"}, list(plan.exterior.coords))
    west, north = SITE
    X, Y = np.meshgrid(west + (np.arange(240) + 0.5) * 0.25, north - (np.arange(240) + 0.5) * 0.25)
    deck = np.where(shapely.contains_xy(arm.buffer(-0.01), X, Y), 4.0, 2.8)
    dsm = Terrain(GROUND + np.where(shapely.contains_xy(plan, X, Y), deck, 0.0), west, north, 0.25)
    dtm = Terrain(np.full((240, 240), GROUND), west, north, 0.25)
    roof = roofs.fit_roof(way, dtm, dsm)
    assert roof.shape == "complex" and sorted(round(w.eave, 1) for w in roof.wings) == [2.8, 4.0]
    walls = plan.boundary
    E, N = np.meshgrid(west + (np.arange(120) + 0.5) * 0.5, north - (np.arange(120) + 0.5) * 0.5)
    top = np.where(shapely.contains_xy(arm.buffer(0.6), E, N), 5.0, 3.8)
    rails = np.where(shapely.distance(walls, shapely.points(E, N)) < 0.5, top, 0.0)
    tops = outlines.PointTops(np.round(rails * 100).astype(np.uint16), west, north, 0.5)
    shells = {}
    assert roofs.fit_roof(way, dtm, dsm, tops=tops, shells=shells) is None and shells == {"scaffolded": 1}


def test_a_shells_deck_is_flat():
    """#59: DECK_SHARE of the roof's samples within DECK_WITHIN_M of it: a flat roof fitted over something rougher
    (a pitched roof read as flat wings, town-centre's 25 Woodlands Close: 0.78) is no deck."""
    way = _estate_way()
    dtm, dsm, tops = _site(way, 2.8, _along_walls(way, 3.8))
    pts = roofs.footprint_samples(way, inset=1.0)
    roof = roofs.Roof("flat", GROUND, 2.8, 0.0, "lidar")
    for share, deck in ((0.75, False), (0.85, True)):
        h = np.full(len(pts), 2.8)
        h[int(len(pts) * share):] += 0.3  # off the deck by more than DECK_WITHIN_M
        h[:int(len(pts) * share)] += 0.2  # on it, within
        assert roofs._scaffolded(way, roof, pts, h, dtm, tops, (0.0, 0.0)) == deck, share


SCAFFOLDED = {1082551500: "18", 1355410271: "20", 1160659297: "23;25;27;29;31;33",
              1160659296: "35;37;39;41;43;45;47;49;51", 1160659299: "53", 1082551503: "55"}  # Trefoil Way


@regions.needs("ridgewood")
def test_ridgewoods_shells_with_scaffold_on_their_decks_take_the_default_roof():
    """#59: the six homes of Trefoil Way the point cloud saw as decks with scaffold on them take the default roof, as
    D54's shells it did not see. No other building in any region does: every flat roof in eleven regions was measured
    (a home on a deck as flat reads 0.06 m^2/m at most; one under a tree 0.17, on a deck share of 0.39)."""
    from test_outlines import _need_tops
    _need_tops("ridgewood")
    rr = _roof_report()
    _, dtm, dsm, ways = rr.region_buildings("ridgewood")
    by_id = {w.id: w for w in ways}
    for wid, num in SCAFFOLDED.items():
        w = by_id[wid]
        assert (w.tags.get("addr:street"), w.tags.get("addr:housenumber")) == ("Trefoil Way", num)
        args = (w, dtm, dsm, wid not in rr.UNSEEN["ridgewood"], rr.SHIFTS["ridgewood"].get(wid, (0.0, 0.0)))
        alone = roofs.fit_roof(*args)
        assert alone is not None and all(x.shape == "flat" for x in (alone.wings or (alone,))), num
        shells = {}
        assert roofs.fit_roof(*args, rr.TOPS["ridgewood"], shells) is None and shells == {"scaffolded": 1}, num
    # tools/roof_report.py fits them as the build does
    assert not set(rr.region_roofs("ridgewood", [by_id[w] for w in SCAFFOLDED], dtm, dsm, alone=True))
    counts, old = _shell_counts("point_tops")
    if "ridgewood" in old:
        pytest.skip("ridgewood built before #59's roof_shells: python -m vuckfield build changed")
    for rid, shells in counts.items():
        assert shells["point_tops"], f"{rid} built without point tops (python tools/point_classes.py {rid})"
        # a new shell elsewhere (a region added, a tops file remade): look at it, then name it here
        assert shells["scaffolded"] == (len(SCAFFOLDED) if rid == "ridgewood" else 0), rid
    assert counts["ridgewood"]["not_seen"] == 3  # D54's: 59, 61, 24 Red Clover Road
    if old:
        pytest.skip(f"{old} built before #59's roof_shells, not checked: python -m vuckfield build changed")


def _shell_counts(key: str) -> tuple[dict, list]:
    """Each built region's manifest `roof_shells` that has `key`, by region id, and the regions whose build lacks it.
    Those must be built by older code (inputs.stale): one the current code made without it fails (the review of D59.2:
    a dropped counter read as an old build, and the check of every region skipped)."""
    from vuckfield import inputs
    every = sorted(p.stem for p in (Path(__file__).resolve().parents[2] / "regions").glob("*.json"))
    counts, old = {}, []
    for rid in [rid for rid in every if regions.built(rid)]:
        shells = regions.manifest(rid)["counts"].get("roof_shells", {})
        if key in shells:
            counts[rid] = shells
        else:
            assert inputs.stale(rid), f"{rid} built by the current code without roof_shells.{key}"
            old.append(rid)
    return counts, old


def test_a_home_standing_in_a_larger_building_the_point_cloud_saw_takes_the_default_roof():
    """#59 (D59.2): where the outline check finds the outline standing in a larger building (outlines.RUNS_ON), a home
    is taken to be built since, the LIDAR over it the older building's roof: None, the default roof, whatever shape that
    roof fits (one shape, or wings: 1322256897 was fitted as a flat wing and a lean-to), counted as "replaced". A
    building that is no home keeps its fit; so does a home without the flag."""
    way = _estate_way()
    dtm, dsm, tops = _site(way, 3.2)
    X, Y = np.meshgrid(SITE[0] + (np.arange(240) + 0.5) * 0.25, SITE[1] - (np.arange(240) + 0.5) * 0.25)  # _site's grid
    a, _ = roofs.Frame.of(way.polygon()).to_ab(X, Y)
    low = (a < 0) & (dsm.h > GROUND + 1.0)  # the west half of the house, 1.2 m lower: two flat wings
    two = (dtm, Terrain(np.where(low, dsm.h - 1.2, dsm.h), dsm.west, dsm.north, dsm.res), tops)
    for shape, (dtm, dsm, tops) in (("flat", _site(way, 3.2)), ("gabled", _site(way, 3.2, shape="gabled", rise=3.0)),
                                    ("complex", two)):
        assert roofs.fit_roof(way, dtm, dsm, True, (0.0, 0.0), tops).shape == shape
        assert roofs.fit_roof(way, dtm, dsm, True, (0.0, 0.0), tops, replaced=False).shape == shape
        shells = {}
        assert roofs.fit_roof(way, dtm, dsm, True, (0.0, 0.0), tops, shells, replaced=True) is None, shape
        assert shells == {"replaced": 1}, shape
        for kind in ("apartments", "semidetached_house", "yes"):
            assert roofs.fit_roof(_estate_way(tags={"building": kind}), dtm, dsm, replaced=True) is None, kind
        for kind in ("commercial", "garages", "industrial"):
            assert roofs.fit_roof(_estate_way(tags={"building": kind}), dtm, dsm, replaced=True) is not None, kind
    big = Way(8, {"building": "yes"}, list(affinity.scale(way.polygon(), 2.5, 2.5).exterior.coords))
    dtm, dsm, _ = _site(big, 3.2)
    assert big.polygon().area > roofs.SMALL_UNTYPED_M2
    assert roofs.fit_roof(big, dtm, dsm, replaced=True).shape == "flat"  # an untyped building this large: no home
    shells = {}
    assert roofs.fit_roof(way, dtm, dtm, shells=shells, replaced=True) is None and shells == {}  # the LIDAR shows none


SAWMILL = {1322256901: "", 1322256897: "Sawmill Close"}  # ridgewood: the two of Sawmill Close's nine it sees
SAWMILL_UNSEEN = (1322256898, 1322256903)  # two it does not, 3-4 m from the sheds (D183.1's REACH_FROM)


@regions.needs("ridgewood")
def test_ridgewoods_homes_standing_in_the_old_sawmills_sheds_take_the_default_roof():
    """#59 (D59.2): Sawmill Close was built after 2020 on the sawmill's site. The point cloud sees seven of its nine
    houses not at all (the default roof already); two stand partly over the sheds it saw, which run on past their walls
    (outlines.RUNS_ON), and were fitted flat at 3.2 m and as a flat wing at 2.1 m with a lean-to. They take the default
    roof, as their neighbours; no other outline in eleven regions runs on so (every outline check read)."""
    from test_outlines import _need_tops
    _need_tops("ridgewood")
    rr = _roof_report()
    _, dtm, dsm, ways = rr.region_buildings("ridgewood")
    assert rr.REPLACED["ridgewood"] == set(SAWMILL)
    by_id = {w.id: w for w in ways}
    for wid, street in SAWMILL.items():
        w = by_id[wid]
        assert (w.tags.get("building"), w.tags.get("building:levels"), w.tags.get("addr:street", "")) == (
            "house", "2", street)
        args = (w, dtm, dsm, wid not in rr.UNSEEN["ridgewood"], rr.SHIFTS["ridgewood"].get(wid, (0.0, 0.0)),
                rr.TOPS["ridgewood"])
        alone = roofs.fit_roof(*args)  # flat wings over part of the sheds; since D183.1 the sheds' roof read in full
        assert alone is not None, wid
        shells = {}
        assert roofs.fit_roof(*args, shells, replaced=True) is None and shells == {"replaced": 1}, wid
    # tools/roof_report.py fits them as the build does
    assert not set(rr.region_roofs("ridgewood", [by_id[w] for w in SAWMILL], dtm, dsm, alone=True))
    # D183.1: two of the seven it does not see stand 3-4 m from the sheds; the reach is not read for them (the 1 m
    # search covers 0.29 and 0.32: under REACH_FROM), so they keep the default roof
    for wid in SAWMILL_UNSEEN:
        w = by_id[wid]
        assert w.tags.get("addr:street") == "Sawmill Close"
        assert roofs.fit_roof(w, dtm, dsm, wid not in rr.UNSEEN["ridgewood"],
                              rr.SHIFTS["ridgewood"].get(wid, (0.0, 0.0)), rr.TOPS["ridgewood"]) is None, wid
    counts, old = _shell_counts("replaced")
    if "ridgewood" in old:
        pytest.skip("ridgewood built before D59.2's roof_shells.replaced: python -m vuckfield build changed")
    for rid, shells in counts.items():
        # a new one elsewhere (a region added, the point classes remade): look at it in the points (D59.2 names a
        # house in an unmapped terrace, drawn 3 m off, as reading so too), then name it here
        assert shells["replaced"] == (len(SAWMILL) if rid == "ridgewood" else 0), rid
        # a terrace or a semi standing in a larger building is not covered (outlines.runs_on): none yet, look first
        left = regions.manifest(rid)["outlines"]["left"]
        assert not [k["osm_way_id"] for k in left if k.get("why") == "group: " + outlines.RUNS_ON], rid
        assert {k["osm_way_id"] for k in left if k.get("why") == outlines.RUNS_ON} == (
            set(SAWMILL) if rid == "ridgewood" else set()), rid
    if old:
        pytest.skip(f"{old} built before D59.2's roof_shells.replaced, not checked: python -m vuckfield build changed")


FOOTPRINTS = {
    "rectangle": Polygon([(0, 0), (10, 0), (10, 7), (0, 7)]),
    "rotated": Polygon([(0, 0), (8, 6), (4, 11.2), (-4, 5.2)]),
    "l_shape": Polygon([(0, 0), (12, 0), (12, 5), (5, 5), (5, 10), (0, 10)]),
    "courtyard": Polygon([(0, 0), (20, 0), (20, 14), (0, 14)], [[(6, 4), (6, 10), (14, 10), (14, 4)]]),
    "square": Polygon([(0, 0), (8, 0), (8, 8), (0, 8)]),
}


def _mesh(part):
    m = trimesh.Trimesh(part.verts, part.faces, process=False)
    m.merge_vertices(digits_vertex=5)
    return m


@pytest.mark.parametrize("shape", ["flat", "gabled", "gabled_x", "hipped"])
@pytest.mark.parametrize("name", list(FOOTPRINTS))
def test_building_is_closed_outward_and_reaches_ridge(name, shape):
    fp = FOOTPRINTS[name]
    roof = roofs.Roof(shape, GROUND, 5.0, 0.0 if shape == "flat" else 3.0, "lidar")
    walls, top = roofs.building_parts(fp, roof, GROUND - 0.5, (0.0, 0.0))
    m = _mesh(roofs.Part.join([walls, top]))
    assert m.is_watertight, f"{name}/{shape} has holes"
    assert m.volume > 0, f"{name}/{shape} faces point inwards"
    # Footprint area x eave height is a lower bound; ridge is the top.
    assert m.volume >= fp.area * 5.4
    expected_top = GROUND + 5.0 + (0 if shape == "flat" else 3.0)
    assert m.vertices[:, 2].max() <= expected_top + 1e-6
    if name in ("rectangle", "square", "rotated"):
        assert m.vertices[:, 2].max() == pytest.approx(expected_top, abs=1e-6)
    # Roof faces point up; texture coordinates exist for every vertex.
    rm = trimesh.Trimesh(top.verts, top.faces, process=False)
    assert (rm.face_normals[:, 2] > 0).all()
    assert len(walls.uv) == len(walls.verts) and len(top.uv) == len(top.verts)


def test_gable_end_wall_rises_to_ridge():
    fp = FOOTPRINTS["rectangle"]
    walls, _ = roofs.building_parts(fp, roofs.Roof("gabled", 0.0, 5.0, 3.0, "lidar"), 0.0, (0.0, 0.0))
    # Gable ends are the short (7 m) walls at x = 0 and x = 10; their top reaches the 8 m ridge.
    end = walls.verts[np.isclose(walls.verts[:, 0], 0.0)]
    assert end[:, 2].max() == pytest.approx(8.0)


def _uv_jacobians(part):
    """Per triangle: 3D displacement per unit u and per unit v."""
    P, T, f = part.verts, part.uv, part.faces
    dp = np.stack([P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]], axis=2)   # (n, 3, 2)
    dt = np.stack([T[f[:, 1]] - T[f[:, 0]], T[f[:, 2]] - T[f[:, 0]]], axis=2)   # (n, 2, 2)
    return dp @ np.linalg.inv(dt)                                                 # (n, 3, 2)


@pytest.mark.parametrize("shape", ["gabled", "gabled_x", "hipped"])
@pytest.mark.parametrize("name", ["rectangle", "rotated", "l_shape"])
def test_roof_texture_runs_level_at_true_scale(name, shape):
    # Reviewer finding: gabled_x and hip-end faces had tile courses running down the slope.
    _, top = roofs.building_parts(FOOTPRINTS[name], roofs.Roof(shape, 0.0, 5.0, 3.0, "lidar"), 0.0, (0, 0))
    J = _uv_jacobians(top)
    du, dv = J[:, :, 0], J[:, :, 1]
    # 0.1% tolerance: the 0.1 mm snapping grid makes pieces planar only to ~1e-4.
    assert np.allclose(np.linalg.norm(du, axis=1), 1.0, atol=1e-3)  # 1 uv unit = 1 m along the eave
    assert np.allclose(np.linalg.norm(dv, axis=1), 1.0, atol=1e-3)  # ... and 1 m up the slope
    assert np.allclose(du[:, 2], 0.0, atol=1e-3)                     # courses are level
    assert (dv[:, 2] > 0).all()                                      # v increases uphill


def test_low_height_tag_is_respected():
    # Reviewer finding: height=4 on a house used to keep the 5.2 m default eave.
    r = roofs.default_roof(house_way(tags={"building": "house", "height": "4"}), GROUND)
    assert r.ridge == pytest.approx(4.0) and r.eave < 4.0


def test_pitched_roof_survives_offset_footprint_and_noise():
    # Reviewer finding: edge blur + misalignment made every model fit badly, so flat won.
    true = house_way(x0=50.8, y0=49.4)                   # where the LIDAR sees the house
    osm_way = house_way(x0=50.0, y0=50.0)                # OSM outline 1 m off
    dtm, dsm = lidar_for(true, "gabled", 5.0, 3.0)
    rng = np.random.default_rng(3)
    dsm.h += rng.normal(0, 0.3, dsm.h.shape)             # LIDAR noise
    roof = roofs.fit_roof(osm_way, dtm, dsm)
    assert roof.shape == "gabled"
    assert roof.eave == pytest.approx(5.0, abs=0.6) and roof.rise == pytest.approx(3.0, abs=0.8)


def test_an_offset_outline_is_sampled_at_its_recorded_shift():
    # #52: an outline left offset with its street (D49/D50) stands up to 3 m off its building; sampled within 1 m of
    # the outline, the roof took in the garden. The outline check's shift says where the building is.
    true = house_way(x0=52.5, y0=48.5)                   # where the LIDAR sees the house: 2.5 m east, 1.5 m south
    osm_way = house_way(x0=50.0, y0=50.0)
    dtm, dsm = lidar_for(true, "gabled", 5.0, 3.0)
    assert roofs._local_offset(osm_way, dtm, dsm, (2.4, -1.6)) == pytest.approx((2.5, -1.5), abs=0.15)
    roof = roofs.fit_roof(osm_way, dtm, dsm, shift=(2.4, -1.6))
    assert roof.shape == "gabled"
    assert roof.eave == pytest.approx(5.0, abs=0.2) and roof.rise == pytest.approx(3.0, abs=0.3)
    # without it, D183.1's reach finds it as well (2.9 m off: within REACH_M); without that too, read within 1 m, half
    # over the garden, the ridge was read off-centre
    reached = roofs.fit_roof(osm_way, dtm, dsm)
    assert reached.shape == "gabled" and not reached.wings
    assert reached.eave == pytest.approx(roof.eave, abs=0.05) and reached.rise == pytest.approx(roof.rise, abs=0.05)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(roofs, "REACH_GAIN", math.inf)
        near = roofs.fit_roof(osm_way, dtm, dsm)
    eaves = [near.eave, *(w.eave for w in near.wings)]
    assert max(eaves) - min(eaves) > 1.0


def test_a_roof_whose_outline_stands_2_m_off_its_building_is_read_where_it_stands():
    """D183.1: Maltmead Cottage's outline stands 2 m north of its building, and the outline check passes it (under its
    evidence of open ground). Read within 1 m, the footprint was 0.81 over raised ground with its best shifts on the
    search's edge, and the roof fitted as a lean-to and a flat wing. The search then reaches REACH_M: a gable. Here a
    house at ridgewood's estate, turned 30 degrees, its outline 2.6 m off across it; houses the LIDAR does not show,
    beside an older roof (not read); and one 0.6 m off, read as before."""
    from vuckfield.align import footprint_samples
    osm_way = _estate_way(deg=30.0)
    true = Way(7, {"building": "house"}, list(affinity.translate(osm_way.polygon(), 1.3, -2.25).exterior.coords))
    dtm, dsm, _ = _site(true, 2.6, shape="gabled", rise=2.4)
    got = roofs._local_offset(osm_way, dtm, dsm)
    assert got == pytest.approx((1.3, -2.25), abs=0.15)
    roof = roofs.fit_roof(osm_way, dtm, dsm)
    assert roof.shape == "gabled" and not roof.wings
    assert roof.eave == pytest.approx(2.6, abs=0.2) and roof.rise == pytest.approx(2.4, abs=0.3)
    with pytest.MonkeyPatch.context() as mp:  # within 1 m alone: on the search's edge, under REACH_COVER
        mp.setattr(roofs, "REACH_GAIN", math.inf)
        near = roofs._local_offset(osm_way, dtm, dsm)
        pts = footprint_samples(osm_way, inset=0.5)
        _, _, scores = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.LOCAL_SHIFT_M)
        assert scores.max() < roofs.REACH_COVER and max(abs(near[0]), abs(near[1])) > 0.5
        assert roofs.fit_roof(osm_way, dtm, dsm) != roof
    # a house the LIDAR does not show (built since 2020) beside an older roof 5.3 m off across it: the 1 m search covers
    # under REACH_FROM, and the reach does not find the older roof whole (under REACH_COVER), so neither is read and the
    # house takes the default roof (as Sawmill Close's: 0.29 and 0.32 within 1 m, 0.54 and 0.69 within 3 m)
    older = Way(8, {"building": "yes"}, list(affinity.translate(osm_way.polygon(), -2.65, 4.59).exterior.coords))
    dtm, dsm, _ = _site(older, 2.6, shape="gabled", rise=2.4)
    pts = footprint_samples(osm_way, inset=0.5)
    _, _, scores = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.LOCAL_SHIFT_M)
    _, _, reach = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.REACH_M)
    assert 0.3 < scores.max() < roofs.REACH_FROM and scores.max() + roofs.REACH_GAIN < reach.max() < roofs.REACH_COVER
    assert roofs.fit_roof(osm_way, dtm, dsm) is None
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(roofs, "REACH_FROM", 0.0)
        assert roofs.fit_roof(osm_way, dtm, dsm) is None
        mp.setattr(roofs, "REACH_COVER", reach.max() - 0.01)
        assert roofs.fit_roof(osm_way, dtm, dsm) is not None  # the reach would read part of the older roof
    # a shed the LIDAR does not show, 3 m from an older one of its size: the reach would find that whole, and only
    # REACH_FROM refuses it (as two small buildings in town-centre: 0.36 and 0.05 within 1 m, 0.99 and 0.95 within 3 m)
    shed = Way(9, {"building": "yes"}, [(547175, 119425), (547181, 119425), (547181, 119428.5), (547175, 119428.5),
                                        (547175, 119425)])
    old = Way(10, {"building": "yes"}, list(affinity.translate(shed.polygon(), 0.0, 3.0).exterior.coords))
    dtm, dsm, _ = _site(old, 2.4, shape="gabled", rise=1.5)
    pts = footprint_samples(shed, inset=0.5)
    _, _, scores = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.LOCAL_SHIFT_M)
    _, _, reach = roofs._raised_shares(pts, dtm, dsm, (0.0, 0.0), roofs.REACH_M)
    assert 0.3 < scores.max() < roofs.REACH_FROM and reach.max() >= roofs.REACH_COVER
    assert roofs.fit_roof(shed, dtm, dsm) is None
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(roofs, "REACH_FROM", 0.0)
        assert roofs._local_offset(shed, dtm, dsm) == pytest.approx((0.0, 3.0), abs=0.3)  # its eaves: a plateau
        assert roofs.fit_roof(shed, dtm, dsm) is not None
    # 0.6 m off: the fit's own search finds it, and the reach is never read
    close = Way(7, {"building": "house"}, list(affinity.translate(osm_way.polygon(), 0.5, -0.35).exterior.coords))
    dtm, dsm, _ = _site(close, 2.6, shape="gabled", rise=2.4)
    with pytest.MonkeyPatch.context() as mp:
        calls = []
        real = roofs._raised_shares
        mp.setattr(roofs, "_raised_shares", lambda *a: calls.append(a[-1]) or real(*a))
        assert roofs._local_offset(osm_way, dtm, dsm) == pytest.approx((0.5, -0.35), abs=0.15)
        assert calls == [roofs.LOCAL_SHIFT_M]


def _scored(monkeypatch, f):
    """roofs._raised_shares giving each shift the share f(dx, dy) (relative to the search's centre)."""
    def shares(pts, dtm, dsm, around, half):
        steps = np.arange(-half, half + 1e-9, 0.25)
        dx, dy = (g.ravel() for g in np.meshgrid(steps, steps, indexing="ij"))
        return dx + around[0], dy + around[1], np.array([f(a, b) for a, b in zip(dx, dy)], dtype=float)
    monkeypatch.setattr(roofs, "_raised_shares", shares)


def test_the_reach_is_read_only_past_a_search_on_its_edge_under_its_cover_and_for_its_gain(monkeypatch):
    """D183.1's conditions, each on both sides, on shares set by hand: the fit's own search (1 m) leaves the footprint
    under REACH_COVER over raised ground and not under REACH_FROM, some of its best shifts on its edge, and the reach
    (3 m) covers REACH_COVER and REACH_GAIN more. Shifts are around the recorded one (`around`). Plateaus: within 0.02
    of the best, their centre."""
    way = house_way()
    dtm = dsm = None  # _raised_shares is replaced: nothing reads them
    peak = lambda at, top: lambda a, b: top - 0.1 * abs(a - at) - 0.1 * abs(b)  # noqa: E731
    # best at 1 m (on the edge), 0.8: the reach's best, 1.0 at 2.5 m, is read
    _scored(monkeypatch, lambda a, b: min(0.8, peak(1.0, 0.8)(a, b)) if abs(a) <= 1 else peak(2.5, 1.0)(a, b))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0))
    assert roofs._local_offset(way, dtm, dsm, (0.3, -0.7)) == pytest.approx((2.8, -0.7))  # around a recorded shift
    # best inside the 1 m search (0.25 m), 0.8; 1.0 at 2.5 m is not read
    _scored(monkeypatch, lambda a, b: peak(0.25, 0.8)(a, b) if abs(a) <= 1 else peak(2.5, 1.0)(a, b))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((0.25, 0.0))
    # on the edge in dy alone (dx inside): read
    _scored(monkeypatch, lambda a, b: min(0.8, peak(1.0, 0.8)(b, a)) if abs(b) <= 1 else peak(2.5, 1.0)(b, a))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((0.0, 2.5))
    for cover, read in ((roofs.REACH_COVER, False), (roofs.REACH_COVER - 1e-6, True)):
        _scored(monkeypatch, lambda a, b: min(cover, peak(1.0, cover)(a, b)) if abs(a) <= 1 else peak(2.5, 1.0)(a, b))
        assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0) if read else (1.0, 0.0)), cover
    for gain, read in ((roofs.REACH_GAIN - 1e-6, False), (roofs.REACH_GAIN + 1e-6, True)):
        _scored(monkeypatch, lambda a, b: min(0.85, peak(1.0, 0.85)(a, b)) if abs(a) <= 1 else (
            peak(2.5, 0.85 + gain)(a, b)))
        assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0) if read else (1.0, 0.0)), gain
    for low, read in ((roofs.REACH_FROM, True), (roofs.REACH_FROM - 1e-6, False)):  # the LIDAR shows it at its outline
        _scored(monkeypatch, lambda a, b: min(low, peak(1.0, low)(a, b)) if abs(a) <= 1 else peak(2.5, 1.0)(a, b))
        assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0) if read else (1.0, 0.0)), low
    for far, read in ((roofs.REACH_COVER, True), (roofs.REACH_COVER - 1e-6, False)):  # the reach finds it whole
        _scored(monkeypatch, lambda a, b: min(0.6, peak(1.0, 0.6)(a, b)) if abs(a) <= 1 else peak(2.5, far)(a, b))
        assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0) if read else (1.0, 0.0)), far
    top = 0.85  # covering exactly REACH_GAIN more: read
    _scored(monkeypatch, lambda a, b: min(top, peak(1.0, top)(a, b)) if abs(a) <= 1 else (
        peak(2.5, top + roofs.REACH_GAIN)(a, b)))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0))
    # a plateau from inside to the edge (its best, the first, inside): read
    _scored(monkeypatch, lambda a, b: (0.8 - 0.1 * abs(b) if a >= 0.5 else 0.5) if abs(a) <= 1 else (
        peak(2.5, 1.0)(a, b)))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0))
    # the edge is the search's, round the recorded shift: 1.05 m east of the outline is inside it
    _scored(monkeypatch, lambda a, b: peak(0.75, 0.8)(a, b) if abs(a) <= 1 else peak(2.5, 1.0)(a, b))
    assert roofs._local_offset(way, dtm, dsm, (0.3, -0.7)) == pytest.approx((1.05, -0.7))
    # the reach's plateau, its centre: 1.0 from 2.0 to 3.0 m
    _scored(monkeypatch, lambda a, b: min(0.8, peak(1.0, 0.8)(a, b)) if abs(a) <= 1 else (
        1.0 - 0.1 * abs(b) if a >= 2.0 else 0.5))
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((2.5, 0.0))


MALTMEAD = 676049742  # town-centre: Maltmead Cottage, Olives Yard (a bungalow), its outline 2 m north of its building


@regions.needs("town-centre")
def test_maltmead_cottage_is_read_where_it_stands_a_gable():
    """D183.1 on the real outline (#153's view 08): read within 1 m of its outline the roof fitted as a lean-to over
    the whole cottage and a flat wing at 4.19 m over its south half; read where it stands, a plain gable."""
    rr = _roof_report()
    _, dtm, dsm, ways = rr.region_buildings("town-centre")
    way = next(w for w in ways if w.id == MALTMEAD)
    assert way.tags.get("addr:housename") == "Maltmead Cottage"
    shift = rr.SHIFTS["town-centre"].get(MALTMEAD, (0.0, 0.0))
    assert shift == (0.0, 0.0)  # the outline check passes it: no recorded shift
    assert roofs._local_offset(way, dtm, dsm) == pytest.approx((-1.6, -2.0), abs=0.25)
    roof = roofs.fit_roof(way, dtm, dsm, MALTMEAD not in rr.UNSEEN["town-centre"], shift, rr.TOPS["town-centre"])
    assert roof.shape == "gabled" and all(w.shape != "flat" for w in roof.wings)
    assert roof.eave == pytest.approx(2.57, abs=0.15) and roof.ridge == pytest.approx(4.6, abs=0.2)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(roofs, "REACH_GAIN", math.inf)
        near = roofs.fit_roof(way, dtm, dsm, MALTMEAD not in rr.UNSEEN["town-centre"], shift, rr.TOPS["town-centre"])
    assert near.shape == "complex" and any(w.shape == "flat" for w in near.wings)
    assert rr.region_roofs("town-centre", [way], dtm, dsm)[MALTMEAD] == roof  # tools/roof_report.py fits it so too


REGION_CACHE = Path(__file__).resolve().parents[2] / "data" / "cache" / "nursery-lane"


@pytest.mark.skipif(not (REGION_CACHE / "dsm_lz_1m.tif").exists(), reason="needs cached region 1 LIDAR")
def test_region_1_has_no_flat_houses_with_sloped_lidar():
    # Regression on real data for the reviewer's H1: houses with >2 m of roof height spread were flat.
    from vuckfield import align, osm, sources
    from vuckfield.region import Region
    region = Region.load("nursery-lane")
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
    ways = osm.read_ways(sources.fetch_osm(region))
    a = align.estimate_offset(osm.buildings(ways, region), dtm, dsm)
    flat_houses = [w.id for w in osm.buildings(align.shift_ways(ways, a.dx, a.dy), region)
                   if roofs._is_house(w) and (r := roofs.fit_roof(w, dtm, dsm)) and r.shape == "flat"
                   and _spread(w, dtm, dsm) > roofs.HOUSE_SPREAD_M]
    assert flat_houses == []


def _spread(way, dtm, dsm):
    from vuckfield.align import footprint_samples
    dx, dy = roofs._local_offset(way, dtm, dsm)  # measure where the fit samples
    p = footprint_samples(way, inset=1.0)
    h = dsm.sample(p[:, 0] + dx, p[:, 1] + dy) - dtm.sample(p[:, 0] + dx, p[:, 1] + dy)
    h = h[h > roofs.ROOF_SAMPLE_MIN_M]
    return np.percentile(h, 95) - np.percentile(h, 5) if len(h) >= 6 else 0.0


def _roof_report():
    import importlib.util
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools" / "roof_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@regions.needs("ridgewood")
def test_no_house_the_lidar_cannot_see_stands_over_three_storeys_on_a_tag_alone():
    """#59: in every built region, a house drawn from its tags (the LIDAR does not see it, or saw a shell) is at most
    three storeys; ridgewood's w1495918020, tagged 8 levels, stands at a house's default height, and its three 2020
    shells (59 and 61 Trefoil Way, 24 Red Clover Road) take the default pitched roof."""
    every = sorted(p.stem for p in (Path(__file__).resolve().parents[2] / "regions").glob("*.json"))
    rr = _roof_report()
    checked = 0
    for rid in [rid for rid in every if regions.built(rid)]:
        _, dtm, dsm, ways = rr.region_buildings(rid)
        for w in ways:
            if not roofs._is_house(w) or not ({"building:levels", "height", "building:height"} & set(w.tags)):
                continue
            if roofs.fit_roof(w, dtm, dsm, w.id not in rr.UNSEEN[rid]) is None:
                checked += 1
                r = roofs.default_roof(w, 0.0)
                assert r.eave + r.rise <= roofs.MAX_HOUSE_STOREYS * 2.7 + 0.3 + 5.0 + 1e-6, (rid, w.id)
        if rid == "ridgewood":
            by_id = {w.id: w for w in ways}
            assert roofs.fit_roof(by_id[1495918020], dtm, dsm, 1495918020 not in rr.UNSEEN[rid]) is None
            assert roofs.default_roof(by_id[1495918020], 0.0).eave == pytest.approx(roofs.FALLBACK_EAVE_M)
            for shell in (1160659300, 1082551501, 1082551505):
                assert shell in rr.UNSEEN[rid] and roofs.fit_roof(by_id[shell], dtm, dsm, False) is None, shell
    assert checked >= 1


@regions.needs("ringles-cross")
def test_the_ringles_cross_estates_offset_roofs_are_sampled_where_they_stand():
    """#52: the estate's outlines are left offset with their street, ~2.5 m off the LIDAR (D49/D50); sampled within
    1 m of the outline their roofs took in the gardens (461011506: rms 0.46, a fifth of it ground). Sampled at the
    recorded shift, as the build fits them, they fit as their redraws did (0.17)."""
    from test_outlines import _need_classes
    _need_classes("ringles-cross")
    rr = _roof_report()
    _, dtm, dsm, ways = rr.region_buildings("ringles-cross")
    shifts = rr.SHIFTS["ringles-cross"]
    way = next(w for w in ways if w.id == 461011506)
    assert math.hypot(*shifts[way.id]) > 2.0  # left offset, by more than the 1 m the fit searches
    roof = roofs.fit_roof(way, dtm, dsm, way.id not in rr.UNSEEN["ringles-cross"], shifts[way.id])
    rms, _, cover = rr.roof_rms(way, roof, dtm, dsm, shifts[way.id])
    assert rms < 0.25 and cover > 0.95


# --- #96: houses sharing a roof share their gable --------------------------------------------------------------------

ROW_AT = (547380.0, 120420.0)  # a terrace at the real origin's scale, turned off the grid (lesson 2026-12-07)
ROW_DEG = 17.37
ROW_ORIGIN = np.array(ROW_AT)  # meshes are drawn in local metres about it


def _row_ways(n=2, width=5.5, depth=8.0, back=(), widths=None):
    """n houses side by side along the row, party walls across it, turned ROW_DEG about ROW_AT; house k in `back`
    stands set back by back[k] m; `widths`: each house's own width (else `width`)."""
    from shapely import affinity
    out, x0 = [], 0.0
    for k in range(n):
        y0, wd = dict(back).get(k, 0.0), widths[k] if widths else width
        p = Polygon([(x0, y0), (x0 + wd, y0), (x0 + wd, y0 + depth), (x0, y0 + depth)])
        x0 += wd
        p = affinity.rotate(affinity.translate(p, *ROW_AT), ROW_DEG, origin=ROW_AT)
        out.append(Way(100 + k, {"building": "house"}, [*np.asarray(p.exterior.coords)[:-1].tolist(),
                                                         list(p.exterior.coords[0])]))
    return out


def _row_lidar(ways, eaves, ridges, depth=8.0, back=(), noise=0.05, seed=96, off=0.0, steeper=1.0):
    """DTM and DSM at 0.25 m over the row: each house a gable across the row (its ridge along it, mid-depth, or `off`
    m deeper; its back slope `steeper` times its front's), at its own eave and ridge (above GROUND: at the walls with
    off 0 and steeper 1), with Gaussian noise."""
    res = 0.25
    west, north = ROW_AT[0] - 30, ROW_AT[1] + 50
    n = int(100 / res)
    xs = west + (np.arange(n) + 0.5) * res
    X, Y = np.meshgrid(xs, north - (np.arange(n) + 0.5) * res)
    t = math.radians(ROW_DEG)
    u = (X - ROW_AT[0]) * math.cos(t) + (Y - ROW_AT[1]) * math.sin(t)  # along the row, unturned
    v = -(X - ROW_AT[0]) * math.sin(t) + (Y - ROW_AT[1]) * math.cos(t)  # across it
    h = np.full(X.shape, GROUND)
    for k, (way, e, r) in enumerate(zip(ways, eaves, ridges)):
        y0 = dict(back).get(k, 0.0)
        inside = shapely.contains_xy(way.polygon(), X, Y)
        d = v - y0 - depth / 2 - off
        f = 1 - np.where(d > 0, steeper, 1.0) * np.abs(d) / (depth / 2)
        h = np.where(inside, GROUND + e + (r - e) * f, h)
    h = h + np.random.default_rng(seed).normal(0, noise, h.shape) * (h > GROUND)
    return Terrain(np.full(X.shape, GROUND), west, north, res), Terrain(h, west, north, res)


def _row_fits(ways, dtm, dsm):
    from vuckfield import meshes
    alone = {w.id: roofs.fit_roof(w, dtm, dsm) for w in ways}
    stats = {}
    shared = {**alone, **meshes.shared_roofs(ways, alone, dtm, dsm, stats=stats)}
    steps = [meshes.wall_steps(ways, lambda w: f[w.id]) for f in (alone, shared)]
    rms = {}
    for w in ways:
        pts, h = roofs.roof_samples(w, dtm, dsm)[:2]
        rms[w.id] = tuple(roofs.drawn_rms(f[w.id], w.polygon(), pts, h) for f in (alone, shared))
    return alone, shared, steps, rms, stats


def test_a_semis_halves_share_one_gable():
    """#96: each half fitted on its own stood apart at the party wall (a semi's ridges a median 8.7 cm apart, its eaves
    more, ridge lines up to 0.5 m apart across). Fitted as one gable, the halves meet along the whole wall, and neither
    fits its LIDAR worse by more than roofs.SHARED_WORSE_M."""
    ways = _row_ways(2)
    dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.08), ridges=(8.5, 8.6))
    alone, shared, (before, after), rms, stats = _row_fits(ways, dtm, dsm)
    assert max(before.values()) > 0.05  # apart, alone
    assert max(after.values()) < 0.01  # one roof
    assert stats == {"groups": 1, "houses": 2, "refused": 0}
    for wid, (a, b) in rms.items():
        assert b <= a + roofs.SHARED_WORSE_M, wid
    a, b = (shared[w.id] for w in ways)
    assert a.ground + a.ridge == pytest.approx(b.ground + b.ridge, abs=1e-9)
    assert 8.5 < a.ridge < 8.6  # between the two
    # each was one plain gable, and one pitch fits both: each stays one gabled wing (its box widened to centre the
    # shared ridge), so its walls, and the door and bays on them, are laid out as before
    assert len(a.wings) == 1 and a.shape == alone[ways[0].id].shape == {"a": "gabled", "b": "gabled_x"}[
        roofs.gable(a, ways[0].polygon(), 0).along]
    for w in ways:
        p = w.polygon()
        door = tuple(np.asarray(p.exterior.coords)[0] + (np.asarray(p.exterior.coords)[1]
                                                          - np.asarray(p.exterior.coords)[0]) / 2)
        walls = [roofs.building_part_groups(p, f[w.id], GROUND - 0.5, ROW_AT, floor_z=GROUND, facade=True, door=door)
                 for f in (alone, shared)]
        assert np.allclose(walls[0]["door"].verts[:2, :2], walls[1]["door"].verts[:2, :2], atol=1e-6), w.id  # its foot
        foot = [g["facade"].verts[np.isclose(g["facade"].verts[:, 2], g["facade"].verts[:, 2].min()), :2]
                for g in walls]  # the bays' edges at the facade's foot, in plan
        gap = np.hypot(*(foot[0][:, None, :] - foot[1][None, :, :]).transpose(2, 0, 1))
        assert gap.min(1).max() < 1e-3 and gap.min(0).max() < 1e-3, w.id


def test_a_terrace_shares_one_gable_and_draws_closed():
    """Four houses: every party wall meets, and each house's roof and walls still close (#96 draws a plain gable as one
    wing over a box widened to centre the shared ridge, a gable whose slopes differ as two lean-tos)."""
    ways = _row_ways(4)
    dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.03, 4.98, 5.02), ridges=(8.5, 8.53, 8.48, 8.52))
    _, shared, (_, after), _, stats = _row_fits(ways, dtm, dsm)
    assert len(after) == 3 and max(after.values()) < 0.01 and stats["houses"] == 4
    for w in ways:
        part = roofs.Part.join(list(roofs.building_part_groups(w.polygon(), shared[w.id], GROUND - 0.5,
                                                               ROW_AT, floor_z=GROUND).values()))
        mesh = trimesh.Trimesh(part.verts, part.faces, process=False)
        mesh.merge_vertices(digits_vertex=4)
        assert mesh.is_watertight, w.id


@pytest.mark.parametrize("off,steeper", [(0.05, 1.0), (0.1, 1.0), (0.0, 1.25)])
def test_a_shared_ridge_off_the_middle_widens_a_plain_gables_box(off, steeper):
    """#96 review: a semi whose shared ridge stands `off` m off its outlines' middle, the second half wider than deep
    (its frame turned, so its gable runs along its other axis and its across vector the other way: s = -1). Each half
    fitted alone as one plain gable stays one gabled wing, its box widened by `off` to centre the shared ridge and still
    covering the outline, its long walls, door and bays as before; at 0.1 m the wider half fits a free ridge alone and
    is drawn as two lean-tos, and with the back slope steeper both are, the shared fit free. Either way the halves meet
    along the party wall, the ridge and both slopes where the LIDAR has them (so a widened half's eaves stand
    2 * off * its slope apart at its front and back walls). (A gable end is cut at its ridge, so its facade's foot has
    a vertex there that moves with the ridge; its door does not since #105.)"""
    ways = _row_ways(2, widths=(5.5, 8.4))
    dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.0), ridges=(8.5, 8.5), off=off, steeper=steeper)
    alone, shared, (_, after), _, stats = _row_fits(ways, dtm, dsm)
    assert stats == {"groups": 1, "houses": 2, "refused": 0} and max(after.values()) < 0.01
    g = [roofs.gable(shared[w.id], w.polygon(), 0) for w in ways]
    assert {x.along for x in g} == {"a", "b"} and float(g[0].across @ g[1].across) < -0.99  # turned, and flipped
    t = math.radians(ROW_DEG)
    across, slope = np.array([-math.sin(t), math.cos(t)]), 3.5 / 4.0  # deeper into the row; the LIDAR's pitch
    plain, eaves = 0, []
    for w, x in zip(ways, g):
        p, new, old = w.polygon(), shared[w.id], alone[w.id]
        mid = np.asarray(p.centroid.coords[0])
        assert float((x.ridge_point - mid) @ across) == pytest.approx(off, abs=roofs.SHARED_AT_M + 1e-6), w.id
        front, back = mid - 4.0 * across, mid + 4.0 * across  # the middles of its front and back walls
        eaves.append(roofs.drawn_z(new, p, *np.array([front, back]).T)[0])
        if old.wings:  # a free ridge alone: two lean-tos again
            assert len(new.wings) == 2 and {v.shape for v in new.wings} <= {"shed", "shed_x"}
            continue
        plain += 1
        (wing,) = new.wings
        assert wing.shape == ("gabled" if x.along == "a" else "gabled_x") and new.shape == old.shape
        assert wing.frame.rectangle().buffer(1e-6).covers(p), w.id
        assert (wing.frame.hw if x.along == "a" else wing.frame.hl) == pytest.approx(x.half, abs=1e-9)
        assert eaves[-1][1] - eaves[-1][0] == pytest.approx(2 * off * slope, abs=0.02), w.id
        door = tuple(np.asarray(p.exterior.coords)[0] + (np.asarray(p.exterior.coords)[1]
                                                          - np.asarray(p.exterior.coords)[0]) / 2)
        walls = [roofs.building_part_groups(p, f, GROUND - 0.5, ROW_AT, floor_z=GROUND, facade=True, door=door)
                 for f in (old, new)]
        assert np.allclose(walls[0]["door"].verts[:2, :2], walls[1]["door"].verts[:2, :2], atol=1e-6), w.id
        foot = [q["facade"].verts[np.isclose(q["facade"].verts[:, 2], q["facade"].verts[:, 2].min()), :2]
                for q in walls]  # the bays' edges at the facade's foot, in plan, on the front and back walls: a gable
        foot = [f[np.isclose(np.abs((f + ROW_ORIGIN - mid) @ across), 4.0, atol=1e-3)] for f in foot]  # end is cut
        gap = np.hypot(*(foot[0][:, None, :] - foot[1][None, :, :]).transpose(2, 0, 1))  # at the ridge (#105)
        assert len(foot[0]) >= 4 and gap.min(1).max() < 1e-3 and gap.min(0).max() < 1e-3, w.id
        part = roofs.Part.join(list(roofs.building_part_groups(p, new, GROUND - 0.5, ROW_AT, floor_z=GROUND).values()))
        mesh = trimesh.Trimesh(part.verts, part.faces, process=False)
        mesh.merge_vertices(digits_vertex=4)
        assert mesh.is_watertight, w.id
    assert plain == (0 if steeper > 1 else 2 if off < 0.075 else 1)
    assert eaves[0] == pytest.approx(eaves[1], abs=1e-3)  # both halves' slopes in the same two planes
    if steeper > 1:
        assert eaves[0][0] - eaves[0][1] > 0.3  # the steeper back slope's eave lower, on both


@pytest.mark.parametrize("case", ["bungalow", "slope", "staggered"])
def test_real_steps_between_houses_stay(case):
    """A bungalow against a house (more than roofs.SHARED_STEP_M lower), a terrace stepping down a slope (0.25 m a
    house: shared, each would fit its LIDAR worse by more than roofs.SHARED_WORSE_M) and a staggered pair (ridge lines
    1.5 m apart) keep their own roofs."""
    if case == "bungalow":
        ways = _row_ways(2)
        dtm, dsm = _row_lidar(ways, eaves=(5.0, 4.4), ridges=(8.5, 7.9))
    elif case == "slope":
        ways = _row_ways(4)
        dtm, dsm = _row_lidar(ways, eaves=(5.0, 4.75, 4.5, 4.25), ridges=(8.5, 8.25, 8.0, 7.75))
    else:
        ways = _row_ways(2, back=((1, 1.5),))
        dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.0), ridges=(8.5, 8.5), back=((1, 1.5),))
    alone, shared, _, _, stats = _row_fits(ways, dtm, dsm)
    assert shared == alone
    assert stats["houses"] == 0 and stats["refused"] == stats.get("refused_rms", 0) == (3 if case == "slope" else 0)


@regions.needs("nursery-lane")
def test_semis_share_their_gable_on_real_roofs():
    """#96 on the LIDAR (nursery-lane): fitted alone, hardly any two houses sharing a roof met within 1 cm all along
    their party wall; sharing their gable, most do, no house fits its LIDAR worse by more than roofs.SHARED_WORSE_M
    (rms), no party wall stands more than roofs.SHARED_WALL_M further apart, and no complex roof draws a new ridge or
    hip (roofs.SHARED_CREASE_M). The build counts the same over its houses (manifest `roof_shared`)."""
    from vuckfield import meshes
    counts = regions.manifest("nursery-lane")["counts"]
    if "roof_shared" not in counts:
        pytest.skip("nursery-lane was built before #96: rebuild it")
    c = counts["roof_shared"]
    assert c["level_alone"] <= 0.05 * c["party_walls"] and c["level"] >= 0.4 * c["party_walls"]
    assert c["houses"] > 0 and c["under_10cm"] >= c["level"] and c["worse_5cm"] == 0
    rr = _roof_report()
    _, dtm, dsm, ways = rr.region_buildings("nursery-lane")
    shifts, shops = rr.SHIFTS["nursery-lane"], rr.SHOPS["nursery-lane"]
    alone = rr.region_roofs("nursery-lane", ways, dtm, dsm, alone=True)
    stats = {}
    changed = meshes.shared_roofs(ways, alone, dtm, dsm, shifts, shops, stats)
    shared = {**alone, **changed}
    assert stats["houses"] == len(changed) >= 0.5 * c["houses"]
    by_id = {w.id: w for w in ways}
    for wid, roof in changed.items():
        pts, h = roofs.roof_samples(by_id[wid], dtm, dsm, shifts.get(wid, (0.0, 0.0)))[:2]
        poly = by_id[wid].polygon()
        assert roofs.drawn_rms(roof, poly, pts, h) <= roofs.drawn_rms(alone[wid], poly, pts, h) + roofs.SHARED_WORSE_M
        if alone[wid].shape == "complex":  # no new ridge or hip where the gable meets its other wings
            assert roofs.crease_length(poly, roof) <= roofs.crease_length(poly, alone[wid]) + roofs.SHARED_CREASE_M
    fitted = [w for w in ways if w.id in alone]
    before, after = (meshes.wall_steps(fitted, lambda w: f[w.id], shops, lambda w: alone[w.id])
                     for f in (alone, shared))
    level = [sum(v < 0.01 for v in s.values()) for s in (before, after)]
    assert before.keys() == after.keys() and level[0] <= 0.05 * len(before) and level[1] >= 0.4 * len(after)
    assert all(after[k] <= before[k] + roofs.SHARED_WALL_M + 1e-9 for k in before)
    both = [k for k in after if k[0] in changed and k[1] in changed]
    assert sum(after[k] < 0.01 for k in both) >= 0.85 * len(both)  # matched pairs meet (a few differ elsewhere: wings)


def test_a_complex_roofs_gable_moves_by_its_largest_difference():
    """#96: a complex roof's other wings were fitted to meet its gable; roofs.gable_moved reads how far a shared gable
    moved it, across its box (meshes.shared_roofs refuses more than roofs.SHARED_MOVE_M)."""
    frame = roofs.Frame(ROW_AT[0], ROW_AT[1], math.cos(0.3), math.sin(0.3), 4.0, 3.0)
    back = roofs.Wing(frame, "flat", 3.0, 0.0)
    old = roofs.complex_roof([back, roofs.Wing(frame, "gabled", 5.0, 3.0)], GROUND)
    g = roofs.gable(old, frame.rectangle(), 1)
    assert g is not None and g.wings == (1,) and g.along == "a"
    same = roofs.Ridge(-g.half, g.half, 0.0, 8.0, 1.0, 1.0)  # the gable as it was, drawn as two lean-tos
    moved = roofs.Ridge(-g.half, g.half, 0.0, 8.0, 1.0, 0.9)  # one slope 0.3 m higher at its eave
    for r, expect in ((same, 0.0), (moved, 0.3)):
        new = roofs.complex_roof([back, *roofs.ridge_wings(g.frame, "a", r)], GROUND)
        assert roofs.gable_moved(old, new, g) == pytest.approx(expect, abs=1e-6)
    whole = roofs.Roof("gabled", GROUND, 5.0, 3.0, "lidar")
    assert roofs.gable_moved(whole, whole, roofs.gable(whole, frame.rectangle(), 0)) == 0.0


def test_a_roofs_creases_are_its_ridges_and_hips():
    """#96 review: roofs.crease_length reads what the caps cover (#95): a gable's ridge, a hipped roof's ridge and four
    hips, nothing on a flat roof or a lean-to. meshes.shared_roofs refuses a complex roof whose creases grow by more
    than roofs.SHARED_CREASE_M (a hip's ridge left standing over a shared gable's slopes: town-centre 460624243)."""
    frame = roofs.Frame(ROW_AT[0], ROW_AT[1], math.cos(0.3), math.sin(0.3), 5.0, 3.0)
    poly = frame.rectangle()
    want = {"gabled": 10.0, "gabled_x": 6.0, "hipped": 2 * (5.0 - 3.0) + 4 * 3.0 * math.sqrt(2), "flat": 0.0,
            "shed": 0.0}
    for shape, length in want.items():
        roof = roofs.Roof(shape, GROUND, 5.0, 0.0 if shape == "flat" else 3.0, "lidar")
        assert roofs.crease_length(poly, roof) == pytest.approx(length, abs=1e-3), shape



def _local_offset_old(way, dtm, dsm, around=(0.0, 0.0)):
    """roofs._local_offset as it was before #124: two LIDAR reads a shift."""
    from vuckfield.align import footprint_samples
    pts = footprint_samples(way, inset=0.5)
    if len(pts) < 6:
        return float(around[0]), float(around[1])
    steps = np.arange(-roofs.LOCAL_SHIFT_M, roofs.LOCAL_SHIFT_M + 1e-9, 0.25)
    scores = [(float(((dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
                       - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)) > 2.0).mean()), dx, dy)
              for dx in steps + around[0] for dy in steps + around[1]]
    top = max(sc for sc, _, _ in scores)
    plateau = np.array([(dx, dy) for sc, dx, dy in scores if sc >= top - 0.02])
    return float(plateau[:, 0].mean()), float(plateau[:, 1].mean())


@pytest.mark.parametrize("batch", [roofs.LOCAL_BATCH, 1, 1000, 7 * 61])
def test_local_offset_is_the_shift_at_a_time_bits(monkeypatch, batch):
    # #124: every shift read in chunks of LOCAL_BATCH samples gives the same bits as one shift at a time; a house 0.6 m
    # east and 0.35 m north of its outline, a turned one, one at a recorded shift, ragged LIDAR (a plateau of shifts).
    # The review's cases: 5 x 5 m at a shift off the 0.25 m grid, whose plateau's mean changes in its last bit if
    # summed in another order (dy-major, reversed); 16 x 11 m (600 samples), whose plateau changes if the scores are
    # held in float32 (a share 0.02 under the top, read either side of it)
    monkeypatch.setattr(roofs, "LOCAL_BATCH", batch)
    true = house_way(x0=50.6, y0=50.35)
    dtm, dsm = lidar_for(true, "gabled", 5.0, 3.0)
    dsm.h += np.random.default_rng(5).normal(0, 0.8, dsm.h.shape)
    turned = Way(2, {"building": "house"}, list(affinity.rotate(house_way().polygon(), 17).exterior.coords))
    small = house_way(x0=60, y0=60, w=1.4, d=1.4, wid=3)  # under 6 samples: returns `around` as it was
    cases = [(house_way(), (0.0, 0.0)), (house_way(), (0.75, -0.5)), (turned, (0.0, 0.0)), (small, (0.3, 0.2)),
             (house_way(w=5.0, d=5.0, wid=4), (0.13, 0.27)), (house_way(w=16.0, d=11.0, wid=5), (0.0, 0.0))]
    plateaus = 0
    for way, around in cases:
        got = roofs._local_offset(way, dtm, dsm, around)
        assert got == _local_offset_old(way, dtm, dsm, around) and all(type(v) is float for v in got)
        plateaus += got != around
    assert plateaus == 5 and roofs._local_offset(cases[0][0], dtm, dsm) != (0.0, 0.0)
