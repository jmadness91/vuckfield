import math
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import Polygon

from vuckfield import roofs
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
    near = roofs.fit_roof(osm_way, dtm, dsm)  # without it: within 1 m, half over the garden, the ridge read off-centre
    eaves = [near.eave, *(w.eave for w in near.wings)]
    assert max(eaves) - min(eaves) > 1.0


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
