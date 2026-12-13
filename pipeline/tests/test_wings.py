"""Complex roofs (#0008): footprints fitted as several wings, and the geometry of their upper envelope."""
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import Polygon

from vuckfield import roofs, wings
from vuckfield.osm import Way
from vuckfield.terrain import Terrain

GROUND = 40.0
U = roofs.Frame  # Frame(cx, cy, ux, uy, hl, hw): u along the ridge


def box_wing(x0, x1, y0, y1, shape, eave, rise, along="x"):
    """A wing over an axis-aligned box; `along` is the axis its frame's u runs along."""
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    frame = U(cx, cy, 1.0, 0.0, hx, hy) if along == "x" else U(cx, cy, 0.0, 1.0, hy, hx)
    return roofs.Wing(frame, shape, eave, rise)


def envelope_z(ws, x, y):
    """The true roof: the highest wing over each point (heights above ground)."""
    z = np.full(np.shape(x), -np.inf)
    for w in ws:
        a, b = w.frame.to_ab(x, y)
        m = (np.abs(a) <= w.frame.hl + 1e-9) & (np.abs(b) <= w.frame.hw + 1e-9)
        z = np.where(m, np.maximum(z, roofs._wing_z(w, 0.0, x, y)), z)
    return z


def lidar_for(poly, ws, res=0.25):
    n = int(120 / res)
    dtm = Terrain(np.full((n, n), GROUND), west=0, north=120, res=res)
    xs = np.arange(n) * res + res / 2
    X, Y = np.meshgrid(xs, 120 - xs)
    inside = shapely.contains_xy(poly, X, Y)
    return dtm, Terrain(GROUND + np.where(inside, envelope_z(ws, X, Y), 0.0), west=0, north=120, res=res)


def way_of(poly, wid=1, tags=None):
    return Way(wid, tags or {"building": "house"}, list(poly.exterior.coords))


def model_rms(roof, poly, truth):
    """RMS of the fitted roof against the true one over the footprint (1 m in from the walls)."""
    p = shapely.get_coordinates(shapely.points(np.mgrid[0:120:0.5, 0:120:0.5].reshape(2, -1).T))
    p = p[shapely.contains_xy(poly.buffer(-1.0), p[:, 0], p[:, 1])]
    ws = roof.wings or (roofs.Wing(roofs.Frame.of(poly), roof.shape, roof.eave, roof.rise),)
    got = envelope_z(ws, p[:, 0], p[:, 1]) + (roof.ground - GROUND)
    return float(np.sqrt(np.mean((got - envelope_z(truth, p[:, 0], p[:, 1])) ** 2)))


L_PLAN = Polygon([(40, 40), (52, 40), (52, 46), (46, 46), (46, 56), (40, 56)])
L_ROOF = [box_wing(40, 52, 40, 46, "gabled", 5.0, 3.0), box_wing(40, 46, 40, 56, "gabled", 5.0, 3.0, along="y")]
CROSS_PLAN = Polygon([(40, 40), (58, 40), (58, 48), (40, 48)])
CROSS_ROOF = [box_wing(40, 58, 40, 48, "gabled", 5.0, 3.0), box_wing(46, 52, 40, 48, "gabled", 5.0, 3.0, along="y")]
EXT_PLAN = Polygon([(40, 40), (50, 40), (50, 52), (40, 52)])
EXT_ROOF = [box_wing(40, 50, 44, 52, "gabled", 5.0, 3.0), box_wing(40, 50, 40, 44, "flat", 2.8, 0.0)]
CASES = {"l_plan": (L_PLAN, L_ROOF), "cross_gable": (CROSS_PLAN, CROSS_ROOF), "extension": (EXT_PLAN, EXT_ROOF)}


@pytest.mark.parametrize("name", list(CASES))
def test_complex_roof_is_fitted_as_wings(name):
    poly, truth = CASES[name]
    dtm, dsm = lidar_for(poly, truth)
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert roof.shape == "complex" and len(roof.wings) >= 2
    got = model_rms(roof, poly, truth)
    assert got < 0.3, "the wings follow the true roof"
    # ... far better than the main roof alone
    assert got < 0.5 * model_rms(roofs.Roof("gabled", GROUND, 5.0, 3.0, "lidar"), poly, truth)


def test_l_plan_gets_a_ridge_down_each_arm():
    dtm, dsm = lidar_for(L_PLAN, L_ROOF)
    roof = roofs.fit_roof(way_of(L_PLAN), dtm, dsm)
    ridges = [w for w in roof.wings if w.shape in ("gabled", "gabled_x", "hipped")]
    # one ridge runs east-west (the 12 m arm), one north-south (the 16 m arm)
    dirs = set()
    for w in ridges:
        u = np.array([w.frame.ux, w.frame.uy]) if w.shape != "gabled_x" else np.array([-w.frame.uy, w.frame.ux])
        dirs.add("ew" if abs(u[0]) > abs(u[1]) else "ns")
    assert dirs == {"ew", "ns"}
    assert max(w.ridge for w in roof.wings) == pytest.approx(8.0, abs=0.4)


def test_simple_house_stays_one_roof():
    poly = Polygon([(40, 40), (50, 40), (50, 47), (40, 47)])
    truth = [box_wing(40, 50, 40, 47, "gabled", 5.0, 3.0)]
    dtm, dsm = lidar_for(poly, truth)
    assert roofs.fit_roof(way_of(poly), dtm, dsm).shape == "gabled"


@pytest.mark.parametrize("high", ["north", "south", "east", "west"])
def test_lean_to_is_fitted_high_on_the_right_side(high):
    poly = Polygon([(40, 40), (48, 40), (48, 44), (40, 44)])
    frames = {"north": U(44, 42, 1, 0, 4, 2), "south": U(44, 42, -1, 0, 4, 2),
              "east": U(44, 42, 0, -1, 2, 4), "west": U(44, 42, 0, 1, 2, 4)}
    truth = [roofs.Wing(frames[high], "shed", 2.5, 1.5)]  # "shed" is high along its frame's +b edge
    dtm, dsm = lidar_for(poly, truth)
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert roof.shape in ("shed", "shed_x") and len(roof.wings) == 1
    assert model_rms(roof, poly, truth) < 0.1


@pytest.mark.parametrize("name", list(CASES))
def test_complex_building_is_closed_outward_with_roof_up(name):
    poly, truth = CASES[name]
    roof = roofs.complex_roof(truth, GROUND)
    walls, top = roofs.building_parts(poly, roof, GROUND - 0.5, (0.0, 0.0))
    m = trimesh.Trimesh(*_geometry(roofs.Part.join([walls, top])), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight, f"{name} has holes"
    assert m.volume > 0
    assert m.vertices[:, 2].max() == pytest.approx(GROUND + 8.0, abs=1e-6)
    rm = trimesh.Trimesh(top.verts, top.faces, process=False)
    assert (rm.face_normals[:, 2] > 0).all()
    # the roof is the envelope: every point of it is at the true height
    c = rm.triangles_center
    assert np.allclose(c[:, 2] - GROUND, envelope_z(truth, c[:, 0], c[:, 1]), atol=1e-3)


def _turned(poly, ws, deg, about=(49.0, 44.0)):
    """A case rotated about a point: its outline and its wings' frames."""
    from shapely import affinity
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    out = []
    for w in ws:
        f = w.frame
        dx, dy = f.cx - about[0], f.cy - about[1]
        out.append(roofs.Wing(U(about[0] + c * dx - s * dy, about[1] + s * dx + c * dy,
                                c * f.ux - s * f.uy, s * f.ux + c * f.uy, f.hl, f.hw), w.shape, w.eave, w.rise))
    return affinity.rotate(poly, deg, origin=about), out


@pytest.mark.parametrize("deg", [17.37, 28.37, 61.67, 140.37])
@pytest.mark.parametrize("name", list(CASES))
def test_rotated_complex_building_is_closed_with_each_wall_once(name, deg):
    # Reviewer finding (#0008): pieces snapped one by one left 0.05 mm slivers along a rotated outline, every edge of
    # which became an outer wall: walls drawn three times, holes. Region origin as in a real build.
    poly, truth = _turned(*CASES[name], deg)
    walls, top = roofs.building_parts(poly, roofs.complex_roof(truth, GROUND), GROUND - 0.5, (547600.0, 119800.0))
    m = trimesh.Trimesh(*_geometry(roofs.Part.join([walls, top])), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight
    upright, _ = roofs.building_parts(CASES[name][0], roofs.complex_roof(CASES[name][1], GROUND), GROUND - 0.5,
                                      (0.0, 0.0))
    area = lambda p: trimesh.Trimesh(p.verts, p.faces, process=False).area
    assert area(walls) == pytest.approx(area(upright), abs=0.05)  # each wall once, whatever the angle


def test_touching_wings_whose_roofs_cross_close_up():
    # Two lean-tos side by side, sloping different ways: along their common side one is higher, then the other.
    poly = Polygon([(40, 40), (52, 40), (52, 46), (40, 46)])
    ws = [roofs.Wing(U(43, 43, 1, 0, 3, 3), "shed_x", 3.0, 3.0), roofs.Wing(U(49, 43, 0, 1, 3, 3), "shed", 3.5, 2.0)]
    poly, ws = _turned(poly, ws, 23.0)
    walls, top = roofs.building_parts(poly, roofs.complex_roof(ws, GROUND), GROUND - 0.5, (547600.0, 119800.0))
    m = trimesh.Trimesh(*_geometry(roofs.Part.join([walls, top])), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight and m.volume > 0


def test_a_low_wing_keeps_the_shopfronts_of_the_rest():
    # Reviewer finding (#0009 regression): the shop band was tested against the lowest wing's eaves, so a low
    # back extension took the shopfronts off the whole building.
    roof = roofs.complex_roof([box_wing(40, 50, 44, 52, "gabled", 6.0, 3.0), box_wing(40, 50, 40, 44, "flat", 2.5, 0.0)],
                              GROUND)
    g = roofs.building_part_groups(EXT_PLAN, roof, GROUND - 0.5, (0.0, 0.0), floor_z=GROUND, facade=True, shop_band=3.3)
    shop = g["shopfront"].verts
    assert len(shop) and (shop[:, 1] >= 44.0 - 1e-6).all()  # on the tall wing's walls, not the extension's


def test_extension_meets_the_wall_above_it():
    walls, _ = roofs.building_parts(EXT_PLAN, roofs.complex_roof(EXT_ROOF, GROUND), GROUND - 0.5, (0.0, 0.0))
    # the house's back wall stands on the extension's flat roof, up to the house's eaves (and the gable above)
    tris = walls.verts[walls.faces]
    step = tris[np.isclose(tris[:, :, 1], 44.0).all(1)]
    assert len(step)
    assert step[:, :, 2].min() == pytest.approx(GROUND + 2.8, abs=1e-6)
    assert step[:, :, 2].max() == pytest.approx(GROUND + 5.0, abs=1e-6)


def test_flat_pieces_of_a_complex_roof_are_kept_apart():
    g = roofs.building_part_groups(EXT_PLAN, roofs.complex_roof(EXT_ROOF, GROUND), GROUND - 0.5, (0.0, 0.0))
    assert np.allclose(g["roof_flat"].verts[:, 2], GROUND + 2.8)
    assert len(g["roof"].faces) and (g["roof"].verts[:, 2] >= GROUND + 5.0 - 1e-6).all()


def _geometry(part):
    return part.verts, part.faces


REGION_CACHE = Path(__file__).resolve().parents[2] / "data" / "cache" / "nursery-lane"


def _highlands_like(front):
    """In a frame (a, b): a 34 x 18 m plan, a single-storey front (flat, 3 m) across it, a hipped main roof over the
    back half (ridge 6 m at b = 5) and `front` wings standing up from the front's roof at b = -3."""
    boxes = [wings._Box(-17, 17, -9, 9, None, "flat", 0.0, 3.0, 0.0),
             wings._Box(-17, 17, 1, 9, "a", "hipped", 0.0, 3.3, 2.7), *front]
    height = lambda a, b: wings._envelope(boxes, np.asarray(a, float), np.asarray(b, float))  # noqa: E731
    inside = lambda a, b: (np.abs(a) <= 17) & (np.abs(b) <= 9)  # noqa: E731
    return height, inside


def _strip(a0, a1):
    return [("a", a0, a1, -9.0, 9.0, np.arange(-9.0, 9.01, 1.0))]


def test_a_pair_of_gables_behind_a_lower_front_is_offered_from_its_wall():
    # The Highlands (D30, D48): two front gables stand up from the single-storey front and stop at the main ridge;
    # no hypothesis started inside the footprint, so the search lost them to hips on the redrawn outline.
    pair = wings._Box(-9, 1.5, -3, 5, "b", "gabled", 0.0, 5.1, 2.0, 2)
    height, inside = _highlands_like([pair])
    got = wings._wall_boxes(_strip(-9.0, 1.5), height, inside)
    pairs = [w for w in got if w.n == 2 and w.along == "b"]
    assert any(abs(w.b0 + 3) <= 0.25 and w.b1 == 5.0 for w in pairs)  # from the wall to the main ridge
    assert not any(abs(w.b1 + 3) <= 0.25 for w in got)  # and only towards the high side, never over the front


def test_no_wall_boxes_for_a_ramp_or_a_strip_wider_than_the_wing():
    hip = wings._Box(-6, 0, -3, 5, "b", "hipped", 0.0, 3.0, 3.0)  # 45 degrees up from the front's roof: no wall
    assert wings._wall_boxes(_strip(-6.0, 0.0), *_highlands_like([hip])) == []
    pair = wings._Box(-9, 1.5, -3, 5, "b", "gabled", 0.0, 5.1, 2.0, 2)
    assert wings._wall_boxes(_strip(-12.0, 1.5), *_highlands_like([pair])) == []  # its west side is over the front


def test_no_wall_box_where_the_lower_roof_stops_short_along_the_ridge_line():
    # #55: the lower roof must be a wing deep where the ridge line crosses it, not only at the strip's end. A notch in
    # the front under the ridge line (b < -5.5 for -5 < a < -1) leaves 2.5 m of lower roof before the wall at b = -3;
    # the strip's sides run on to b = -9, 6 m. A wing ending at that wall draws a ledge in the notch's corners.
    gable = wings._Box(-6, 0, -3, 5, "b", "gabled", 0.0, 5.1, 2.0)
    height, inside = _highlands_like([gable])
    # boxes from the front wall up to a cut line (the others run from the gable's back end, b = 5.75, over the hip)
    front = lambda got: [w for w in got if abs(w.b0 + 3) <= 0.25 and abs(w.b1 - 5.75) > 0.3]  # noqa: E731
    assert front(wings._wall_boxes(_strip(-6.0, 0.0), height, inside))  # without the notch: offered
    notched = lambda a, b: inside(a, b) & ~((np.asarray(a) > -5) & (np.asarray(a) < -1) & (np.asarray(b) < -5.5))  # noqa: E731
    assert front(wings._wall_boxes(_strip(-6.0, 0.0), height, notched)) == []
    for d, offered in ((2.9, False), (3.1, True)):  # review of #55: a wing deep, read finely, never rounded up
        edge = lambda a, b, d=d: inside(a, b) & (np.asarray(b) >= -3.125 - d)  # noqa: E731  (the wall: b = -3.125)
        assert bool(front(wings._wall_boxes(_strip(-6.0, 0.0), height, edge))) == offered, d
        assert bool(front(wings._wall_boxes(_strip(-6.0, 0.0), height, inside, edge))) == offered, d  # `contains`


def test_a_ledge_counts_against_a_wing_from_a_wall_only_if_that_wing_draws_it():
    # Review of #55: a set is refused for a ledge its wing from a wall draws (wings._wall_ledge), not for one that
    # another wing draws, which the set without the wall box would draw as well.
    frame = roofs.Frame(0.0, 0.0, 1.0, 0.0, 10.0, 6.0)  # the building's frame: a = x, b = y
    poly = Polygon([(-10, -6), (10, -6), (10, 6), (-10, 6)])
    base = wings._Box(-10, 10, -6, 6, None, "flat", 0.0, 3.0, 0.0)
    short = wings._Box(-10, 8.5, -6, 6, "a", "hipped", 0.0, 4.0, 3.0)  # stops 1.5 m short of the east wall
    assert wings._wall_ledge([base, wings._Box(-10, 8.5, -6, 6, "a", "hipped", 0.0, 4.0, 3.0, wall=True)], frame, poly)
    assert not wings._wall_ledge([base, short], frame, poly)  # the same ledge, drawn by an ordinary wing
    cross = wings._Box(-4, 4, -6, 6, "b", "gabled", 0.0, 4.0, 3.0, wall=True)  # a wall box from wall to wall
    assert not wings._wall_ledge([base, short, cross], frame, poly)


def test_wall_boxes_offer_a_gable_and_a_hip_alike():
    gable = wings._Box(-6, 0, -3, 5, "b", "gabled", 0.0, 5.1, 2.0)
    got = wings._wall_boxes(_strip(-6.0, 0.0), *_highlands_like([gable]))
    assert {w.shape for w in got if w.n == 1} == {"gabled", "hipped"}  # least squares chooses, not the wall


def test_a_wing_ending_short_of_the_outline_draws_a_ledge_unless_another_covers_the_gap():
    # D50's ledge (wings.ledges): a pitched wing end 0.3-2.9 m short of the outline, the flat base showing as a step.
    poly = Polygon([(40, 40), (56, 40), (56, 49), (40, 49)])
    hip = box_wing(40, 54.5, 40, 49, "hipped", 5.0, 3.0)  # stops 1.5 m short of the east wall
    base = box_wing(40, 56, 40, 49, "flat", 3.0, 0.0)
    assert [g for _, g in wings.ledges([base, hip], poly)] == [pytest.approx(1.5, abs=0.05)]
    assert wings.ledges([base, box_wing(40, 56, 40, 49, "hipped", 5.0, 3.0)], poly) == []  # to the wall: none
    lean_to = box_wing(54.5, 56, 40, 49, "shed", 3.5, 1.0, along="y")  # a pitched wing over the gap: none
    assert wings.ledges([base, hip, lean_to], poly) == []


@pytest.mark.skipif(not (REGION_CACHE / "dsm_lz_1m.tif").exists(), reason="needs cached region 1 LIDAR")
def test_wings_from_a_wall_draw_no_ledge():
    # #55: nursery-lane 452763325's wing from a wall inside the footprint stopped 0.25 m short of its outline, a ledge
    # (D50's review): the lower roof in front of that wall is under a wing deep along the ridge line.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("nursery-lane")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("nursery-lane")
    way = next(w for w in ways if w.id == 452763325)
    roof = roofs.fit_roof(way, dtm, dsm, way.id not in roof_report.UNSEEN["nursery-lane"])
    assert roof.shape == "complex" and not wings.ledges(roof.wings, way.polygon())


@pytest.mark.skipif(not (REGION_CACHE / "dsm_lz_1m.tif").exists(), reason="needs cached region 1 LIDAR")
def test_the_highlands_gets_its_two_front_gables():
    # #0008's reference case: a long hipped main roof with two cross gables side by side at the front (photos on
    # Wikimedia Commons, Category:Highlands Inn, Uckfield; LIDAR profiles: the ridge line steps 4.7 -> 7.1 m within
    # 1 m at their front wall), which no single roof fits. Fitted on the outline the build draws (D44: from the point
    # cloud), where the search had lost them to two hips (D48).
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("nursery-lane")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("nursery-lane")
    pub = next(w for w in ways if w.tags.get("name") == "The Highlands")
    roof = roofs.fit_roof(pub, dtm, dsm)
    assert roof.shape == "complex"
    pitched = [w for w in roof.wings if w.shape != "flat"]
    main = max(pitched, key=lambda w: max(w.frame.hl, w.frame.hw))
    ridge = lambda w: (np.array([-w.frame.uy, w.frame.ux]) if w.shape == "gabled_x"  # noqa: E731
                       else np.array([w.frame.ux, w.frame.uy]))
    front = [w for w in pitched if w is not main and abs(ridge(w) @ ridge(main)) < 0.2
             and w.frame.cy < main.frame.cy - 2]  # ridges across the main one, south of it (the pub faces south)
    assert len(front) == 2 and all(w.shape in ("gabled", "gabled_x") for w in front), roof.wings
    (w0, w1) = front
    assert abs(np.hypot(w0.frame.cx - w1.frame.cx, w0.frame.cy - w1.frame.cy) - 2 * min(w0.frame.hl, w0.frame.hw)) < 1.0
    assert min(w.ridge for w in front) > main.ridge  # their ridges stand above the main one, as the LIDAR shows


def test_a_church_tower_carries_its_spire():
    # #53: Holy Cross's spire was fitted as a gable at the 60-degree limit, a wedge that read as a spike. A place of
    # worship may carry a spire: a pyramid on a tower at most SPIRE_MAX_M wide, up to 80 degrees and SPIRE_RISE_M.
    poly = Polygon([(40, 40), (70, 40), (70, 56), (40, 56), (40, 51.5), (33, 51.5), (33, 44.5), (40, 44.5)])
    truth = [box_wing(40, 70, 40, 56, "gabled", 7.0, 5.0), box_wing(33, 40, 44.5, 51.5, "hipped", 12.5, 11.0)]
    dtm, dsm = lidar_for(poly, truth)
    church = roofs.fit_roof(way_of(poly, tags={"building": "church", "amenity": "place_of_worship"}), dtm, dsm)
    spire = max(church.wings, key=lambda w: w.ridge)
    assert spire.shape == "hipped" and spire.ridge == pytest.approx(23.5, abs=1.0)
    assert spire.eave == pytest.approx(12.5, abs=1.0) and max(spire.frame.hl, spire.frame.hw) <= 4.0
    assert model_rms(church, poly, truth) < 0.3
    hip, spire_box = (wings._Box(0, 7, 0, 7, "a", shape, 0.0, 12.0, 4.0) for shape in ("hipped", "spire"))
    assert wings._alike(hip, spire_box)  # review of #53: near copies to the beam, which keeps them apart
    for tags in ({"building": "yes"}, {"building": "house"}):  # no spire elsewhere: at most 60 degrees, 8 m
        roof = roofs.fit_roof(way_of(poly, tags=tags), dtm, dsm)
        assert all(w.rise <= roofs.RISE_RANGE_M[1] + 1e-6 for w in (roof.wings or [roof]))


def test_a_set_two_wings_from_the_beams_is_found_by_swapping_a_wing():
    # #61: the beam keeps a few sets per size and no near copies, so it can miss a set two wings from its own. A
    # block 8 m high beside one 5 m high: the beam's set is one roof over both at 6.5 m; one swap and one addition
    # reach the two, which fit exactly.
    a = np.repeat(np.arange(0.25, 10, 0.5), 8)
    b = np.tile(np.arange(0.25, 4, 0.5), 20)
    h = np.where(a < 5, 5.0, 8.0)
    hyps = [wings._Box(0, 10, 0, 4, None, "flat", 0.0, 6.5, 0.0), wings._Box(0, 5, 0, 4, None, "flat", 0.0, 5.0, 0.0),
            wings._Box(5, 10, 0, 4, None, "flat", 0.0, 8.0, 0.0)]
    Z = np.array([wings._box_z(w, a, b) for w in hyps])
    base = wings._Box(0, 10, 0, 4, None, "flat", 0.0, wings.LOW_M, 0.0)
    assert wings._improve((0,), hyps, Z, h, base, lam=1.0) == (1, 2)
    assert wings._improve((1, 2), hyps, Z, h, base, lam=1.0) == (1, 2)  # nothing better: left as it is


def test_a_lean_to_run_on_under_a_hip_hides_it_and_a_cross_wing_does_not():
    # #61: the search looks a wing further only for a roof whose chosen wings hide a higher one (wings._hides).
    hip = wings._Box(4, 14, 0, 9, "a", "hipped", 0.0, 5.8, 2.6)
    run_on = wings._Box(0, 14, 0, 9, "a", "shed", 9.0, 5.3, 1.8)  # a lean-to over the hip's length: 7.1 m at its back
    beside = wings._Box(0, 4, 0, 9, "a", "shed", 9.0, 5.3, 1.8)   # the same lean-to beside the hip: hides nothing
    base = wings._Box(0, 14, 0, 9, None, "flat", 0.0, 3.3, 0.0)
    assert wings._hides([base, run_on, hip])
    assert not wings._hides([base, beside, hip])
    main = wings._Box(0, 20, 0, 8, "a", "gabled", 0.0, 5.0, 3.0)  # a cross gable projecting 6 m from the main roof,
    cross = wings._Box(8, 14, 0, 14, "b", "gabled", 0.0, 5.0, 3.5)  # its ridge above the main one: valleys, not hiding
    assert not wings._hides([base, main, cross])


def test_roof_report_steps_counts_a_face_on_a_higher_roof_from_0_3_m_inside():
    # #70: roof_report's `steps`, the face a wing's end draws on a higher wing's roof (52 New Town's lean-to, 1.2 m
    # into its hip's box), probed each side of STEP_IN_M; a lean-to ending on the hip's eave line draws none.
    import importlib.util
    from shapely.geometry import box
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    hip = roofs.Wing(U(4.5, 0, 1, 0, 4.5, 4.5), "hipped", 5.7, 3.0)
    base = roofs.Wing(U(2, 0, 1, 0, 7, 4.5), "flat", 3.3, 0.0)

    def face(end):  # a lean-to from x = -5 to `end`, high (7.1 m) along y = -4.5
        lean_to = roofs.Wing(U((end - 5) / 2, 0, -1, 0, (end + 5) / 2, 4.5), "shed", 5.3, 1.8)
        return roof_report.steps(roofs.Roof("complex", 0.0, 3.3, 5.4, "lidar", (base, lean_to, hip)),
                                 box(-5, -4.5, 9, 4.5))

    assert face(0.0) == (0.0, "") and face(0.29) == (0.0, "")
    assert face(0.30)[1] == "shed" and face(0.30)[0] == pytest.approx(1.1, abs=0.01)
    assert face(1.2)[0] > 1.0


def test_a_pair_of_gables_is_judged_gable_by_gable():
    # Review of #61 (new-town 456824134): the whole box of a pair of gables holds a higher cross gable across their
    # valley; neither of its two gables does, as roof_report's `hidden` sees them, so nothing is hidden.
    pair = wings._Box(0, 12, 0, 12, "a", "gabled", 0.0, 5.0, 2.5, 2)
    cross = wings._Box(3, 9, 3, 9, "b", "gabled", 0.0, 5.0, 3.0)
    assert not wings._hides([pair, cross])
    assert wings._hides([wings._Box(0, 12, 0, 12, "a", "gabled", 0.0, 5.0, 2.5, 1), cross])  # one gable over it all


@pytest.mark.skipif(not (REGION_CACHE.parent / "new-town" / "dsm_lz_1m.tif").exists(), reason="needs new-town LIDAR")
def test_new_town_424502977_shows_its_hip():
    # #61: under D50 a lean-to ran on under this building's hip, up to 1 m above its eaves, and hid it from the
    # street (the unreal lane's seam-north pair). The search missed the lean-to beside the hip; a swap finds it.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("new-town")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("new-town")
    way = next(w for w in ways if w.id == 424502977)
    roof = roofs.fit_roof(way, dtm, dsm, way.id not in roof_report.UNSEEN["new-town"])  # as the build fits it
    assert max(roof.wings, key=lambda w: w.ridge).shape == "hipped"
    assert roof_report.hidden(roof) == 0.0 and not roof_report.ledges(roof, way.polygon())
    assert roof_report.roof_rms(way, roof, dtm, dsm)[0] < 0.40  # 0.433 under D50
    # #70: its lean-to ends 1.2 m inside the hip's box, standing about 1 m above the hip's end slope there (roof_report's
    # steps), where the LIDAR drops from the lean-to to the hip: the step is the building's, not the fit's
    assert 0.8 < roof_report.steps(roof, way.polygon())[0] < 1.3


@pytest.mark.skipif(not (REGION_CACHE / "dsm_lz_1m.tif").exists(), reason="needs cached region 1 LIDAR")
def test_region_1_complex_roofs_draw_each_wall_once_without_cracks():
    # Reviewer finding (#0008): on real outlines only 25 of 128 complex buildings were closed and most had walls
    # drawn three times. Now: no triangle drawn twice, and every open edge closes against another within 1 mm
    # (T-junctions where wings' heights agree to rounding), with facades, shop bands and doors.
    from collections import Counter
    from vuckfield import align, build, osm, sources, textures
    from vuckfield.region import Region
    region = Region.load("nursery-lane")
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
    ways = osm.read_ways(sources.fetch_osm(region))
    a = align.estimate_offset(osm.buildings(ways, region), dtm, dsm)
    n = 0
    for w in osm.buildings(align.shift_ways(ways, a.dx, a.dy), region):
        r = roofs.fit_roof(w, dtm, dsm)
        if r is None or len(r.wings) < 2:  # complex roofs, and gables drawn as two lean-tos (#31)
            continue
        n += 1
        ring = np.asarray(w.polygon().exterior.coords)
        i = int(np.argmax(np.hypot(*(ring[1:] - ring[:-1]).T)))
        g = roofs.building_part_groups(w.polygon(), r, r.ground - 0.5, (region.origin_e, region.origin_n),
                                       floor_z=r.ground, facade=True, shop_band=textures.SHOP_BAND_M if n % 2 else None,
                                       door=None if n % 2 else tuple((ring[i] + ring[i + 1]) / 2))
        top = roofs.Part.join([g["roof"], g["roof_flat"]])
        rm = trimesh.Trimesh(top.verts, top.faces, process=False)
        # Reviewer finding: a strip one snap step wide along a side took one wing's heights whole, standing roof
        # tiles on end against the gable wall (they flicker) or a wall fin above the roof.
        assert rm.area_faces[np.abs(rm.face_normals[:, 2]) < 0.05].sum() < 0.05, f"way {w.id} has tiles on end"
        part = roofs.Part.join(list(g.values()))
        tri = part.verts[part.faces]
        big = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) > 1e-2  # (sub-mm slivers at corners may round alike)
        keys = Counter(tuple(sorted(map(tuple, np.round(t, 3)))) for t in tri[big])
        assert max(keys.values()) == 1, f"way {w.id} draws a triangle twice"
        m = trimesh.Trimesh(part.verts, part.faces, process=False)
        m.merge_vertices(digits_vertex=5)
        ec = Counter(map(tuple, np.sort(m.edges, axis=1)))
        open_e = [shapely.LineString(m.vertices[list(k)]) for k, c in ec.items() if c == 1]
        for j, e in enumerate(open_e):
            rest = shapely.union_all([o for i2, o in enumerate(open_e) if i2 != j and o.distance(e) < 1e-3])
            assert e.difference(rest.buffer(1e-3)).length < 1e-3, f"way {w.id} has a crack at {e}"
    assert n > 50


# --- #31: a gable whose ridge is off the middle of its outline --------------------------------------------------

def offset_truth(ridge_y=45.5, eave=5.0, rise=3.0):
    """One gable over (40, 40)-(50, 48) whose ridge runs east-west at y = ridge_y, not 44: both eaves at `eave`."""
    return [box_wing(40, 50, 40, ridge_y, "shed", eave, rise),                          # high at +y: its north edge
            roofs.Wing(box_wing(40, 50, ridge_y, 48, "shed", eave, rise).frame.flipped(), "shed", eave, rise)]


OFFSET_PLAN = Polygon([(40, 40), (50, 40), (50, 48), (40, 48)])


@pytest.mark.parametrize("ridge_y", [42.75, 45.0])  # 1.25 m and 1 m off the middle of 8 m (pitches 18 and 14 degrees apart)
def test_offcentre_gable_is_one_roof_with_level_eaves(ridge_y):
    truth = offset_truth(ridge_y)
    dtm, dsm = lidar_for(OFFSET_PLAN, truth)
    roof = roofs.fit_roof(way_of(OFFSET_PLAN), dtm, dsm)
    assert roof.shape == "gabled" and len(roof.wings) == 2  # one roof, drawn as two lean-tos meeting at the ridge
    assert {w.shape for w in roof.wings} == {"shed"}
    assert roof.wings[0].eave == pytest.approx(roof.wings[1].eave, abs=0.05)  # level, as built
    assert roof.wings[0].ridge == pytest.approx(roof.wings[1].ridge, abs=1e-9)  # they meet: no step at the ridge
    assert model_rms(roof, OFFSET_PLAN, truth) < 0.15


def test_offcentre_gable_across_the_long_side():
    poly = Polygon([(40, 40), (52, 40), (52, 47), (40, 47)])  # ridge north-south at x = 44, not 46
    f = lambda x0, x1: U((x0 + x1) / 2, 43.5, 0.0, 1.0, 3.5, (x1 - x0) / 2)  # noqa: E731 - u north, +b west
    truth = [roofs.Wing(f(40, 44).flipped(), "shed", 4.0, 3.0), roofs.Wing(f(44, 52), "shed", 4.0, 3.0)]
    dtm, dsm = lidar_for(poly, truth)
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert roof.shape == "gabled_x" and len(roof.wings) == 2
    assert model_rms(roof, poly, truth) < 0.15


def test_centred_gable_stays_plain():
    poly = Polygon([(40, 40), (50, 40), (50, 47), (40, 47)])
    dtm, dsm = lidar_for(poly, [box_wing(40, 50, 40, 47, "gabled", 5.0, 3.0)])
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert roof.shape == "gabled" and roof.wings == ()


@pytest.mark.parametrize("deg", [0.0, 28.37, 140.37])
def test_offcentre_gable_is_closed_and_meets_at_its_ridge(deg):
    poly, truth = _turned(OFFSET_PLAN, offset_truth(45.5), deg)
    walls, top = roofs.building_parts(poly, roofs.Roof("gabled", GROUND, 5.0, 3.0, "lidar", tuple(truth)),
                                      GROUND - 0.5, (0.0, 0.0))
    m = trimesh.Trimesh(*_geometry(roofs.Part.join([walls, top])), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight and m.volume > 0
    assert m.vertices[:, 2].max() == pytest.approx(GROUND + 8.0, abs=1e-6)
    rm = trimesh.Trimesh(top.verts, top.faces, process=False)
    assert (rm.face_normals[:, 2] > 0).all()
    c = rm.triangles_center
    assert np.allclose(c[:, 2] - GROUND, envelope_z(truth, c[:, 0], c[:, 1]), atol=1e-3)


def test_gable_with_eaves_at_different_heights_is_one_roof():
    """Two slopes of different pitch meeting at one ridge off the middle, eaves 1 m apart (a house on a slope, a
    catslide): one roof, not two lean-tos with a step between them."""
    truth = [box_wing(40, 50, 40, 43.5, "shed", 5.5, 2.5),
             roofs.Wing(box_wing(40, 50, 43.5, 48, "shed", 4.5, 3.5).frame.flipped(), "shed", 4.5, 3.5)]
    dtm, dsm = lidar_for(OFFSET_PLAN, truth)
    roof = roofs.fit_roof(way_of(OFFSET_PLAN), dtm, dsm)
    assert roof.shape == "gabled" and len(roof.wings) == 2
    assert roof.wings[0].ridge == pytest.approx(roof.wings[1].ridge, abs=1e-9)
    assert sorted(w.eave for w in roof.wings) == pytest.approx([4.5, 5.5], abs=0.15)
    assert model_rms(roof, OFFSET_PLAN, truth) < 0.15


@pytest.mark.skipif(not (REGION_CACHE / "dsm_lz_1m.tif").exists(), reason="needs cached region 1 LIDAR")
def test_a_clean_gable_off_its_outline_is_one_roof():
    """#31's example: 449273799's LIDAR is one gable with its ridge 0.3 m off the middle and its eaves ~0.9 m apart;
    it was two lean-tos (eaves 6.53 / 5.68 m)."""
    from vuckfield import align, osm, sources
    from vuckfield.region import Region
    region = Region.load("nursery-lane")
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
    ways = osm.read_ways(sources.fetch_osm(region))
    a = align.estimate_offset(osm.buildings(ways, region), dtm, dsm)
    house = next(w for w in osm.buildings(align.shift_ways(ways, a.dx, a.dy), region) if w.id == 449273799)
    roof = roofs.fit_roof(house, dtm, dsm)
    assert roof.shape in ("gabled", "gabled_x") and len(roof.wings) == 2
    assert roof.wings[0].ridge == pytest.approx(roof.wings[1].ridge, abs=1e-9)


def test_free_ridge_gables_stay_plausible():
    """Review of D38: a 7 degree slope against a 55 degree one, eaves 2.1 and 7.7 m, is not a gable to draw. Ridge
    roofs keep both pitches within 20 degrees, eaves above 2.5 m and within 1.5 m of each other."""
    truth = [box_wing(40, 50, 40, 46, "shed", 7.0, 0.7),                                 # 6 m at 7 degrees
             roofs.Wing(box_wing(40, 50, 46, 48, "shed", 4.85, 2.85).frame.flipped(), "shed", 4.85, 2.85)]
    dtm, dsm = lidar_for(OFFSET_PLAN, truth)
    roof = roofs.fit_roof(way_of(OFFSET_PLAN), dtm, dsm)
    if roof.shape in ("gabled", "gabled_x") and len(roof.wings) == 2:
        pitch = [np.degrees(np.arctan(w.rise / (2 * (w.frame.hw if w.shape == "shed" else w.frame.hl))))
                 for w in roof.wings]
        assert abs(pitch[0] - pitch[1]) <= roofs.RIDGE_MAX_PITCH_DIFF_DEG + 1e-6
        assert min(w.eave for w in roof.wings) >= roofs.RIDGE_MIN_EAVE_M - 1e-6
        assert abs(roof.wings[0].eave - roof.wings[1].eave) <= roofs.RIDGE_MAX_EAVE_DIFF_M + 1e-6


@pytest.mark.skipif(not (REGION_CACHE.parent / "town-centre" / "dsm_lz_1m.tif").exists(),
                    reason="needs town-centre LIDAR")
def test_holy_cross_has_a_tower_and_a_spire():
    # #53: its west tower (LIDAR: the top 12-13 m, the spire's point 25.5 m) was a gable at the 60-degree limit, eave
    # 12.1 m, ridge 18.4 m. Now the tower stands to its top and the spire rises from it.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("town-centre")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("town-centre")
    church = next(w for w in ways if w.id == 420045085)
    roof = roofs.fit_roof(church, dtm, dsm, church.id not in roof_report.UNSEEN["town-centre"])
    spire = max(roof.wings, key=lambda w: w.ridge)
    assert spire.shape == "hipped" and max(spire.frame.hl, spire.frame.hw) <= wings.SPIRE_MAX_M / 2 + 1e-6
    assert spire.eave > 11.0 and spire.ridge > 20.0
    assert spire.rise > roofs.RISE_RANGE_M[1]  # steeper and taller than any other wing may be
    assert not roof_report.ledges(roof, church.polygon()) and roof_report.hidden(roof) == 0.0


OAST = Polygon([(40, 40), (57, 40), (57, 48), (40, 48)])  # about The Oast House's trimmed outline (17.1 x 7.5 m)
OAST_ROOF = [box_wing(44, 57, 40, 48, "gabled", 4.0, 3.8), box_wing(40, 44, 40, 48, "flat", 4.0, 0.0),
             box_wing(40, 44, 42, 46, "hipped", 7.6, 3.2)]  # its kiln, 2 m in from either side


@pytest.mark.parametrize("deg", [0.0, 23.0])
def test_a_tower_in_the_middle_of_a_narrow_roof_is_found(deg, monkeypatch):
    # #41: The Oast House (town-centre 462396005) on its trimmed outline: a 7.5 m-wide rectangle with the roundel's
    # kiln, 11 m up, in the middle of its width. Every box reached the sides or stopped a wing short of them, so none
    # landed on the kiln, though the cost prefers it (D48's lesson: the search was to blame), and the roof was one
    # gable. A tower inside the footprint is now a hypothesis of its own. (The kiln here stands on the cut lines read
    # from either side, so the fit can be exact whichever way the frame runs.)
    poly, truth = _turned(OAST, OAST_ROOF, deg) if deg else (OAST, OAST_ROOF)
    dtm, dsm = lidar_for(poly, truth)
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    kiln = max(roof.wings, key=lambda w: w.ridge)
    assert kiln.shape == "hipped" and 10.0 < kiln.ridge < 11.2
    assert math.hypot(kiln.frame.cx - truth[2].frame.cx, kiln.frame.cy - truth[2].frame.cy) < 1.0
    assert model_rms(roof, poly, truth) < 0.3
    monkeypatch.setattr(wings, "_tower_boxes", lambda *args, **kw: [])
    without = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert max(w.ridge for w in (without.wings or [without])) < 9.0  # the other boxes alone miss it
    assert model_rms(without, poly, truth) > 1.0


def test_a_set_from_the_tower_search_refined_to_no_tower_is_not_taken(monkeypatch):
    # Review of D41.3: a set the tower search found replaces the choice only with its tower. Refined to none, it is a
    # set of the kind the search before it weighed, and the choice stands. Here refining unflags every tower, so The
    # Oast House's kiln set comes back as a plain one: refused, the roof is the one found without towers.
    dtm, dsm = lidar_for(OAST, OAST_ROOF)
    refine = wings._refine
    monkeypatch.setattr(wings, "_refine", lambda *args: [wings._with(w, tower=False) for w in refine(*args)])
    roof = roofs.fit_roof(way_of(OAST), dtm, dsm)
    assert max(w.ridge for w in (roof.wings or [roof])) < 9.0


TALL_END = Polygon([(40, 40), (60, 40), (60, 46), (40, 46)])
TALL_END_ROOF = [box_wing(40, 54, 40, 46, "gabled", 4.0, 2.5), box_wing(54, 60, 40, 46, "hipped", 10.0, 3.0)]
ROUGH = Polygon([(40, 40), (52, 40), (52, 48), (40, 48)])


@pytest.mark.parametrize("name", ["rough", "tall_end", "l_plan"])
def test_no_tower_is_offered_through_the_roof_chosen_without_one(name, monkeypatch):
    # D41.3: towers are offered only where the LIDAR stands TOWER_RISE_M above the roof chosen without them: not over a
    # gable's ridge where no set of wings is chosen (the gate is the single roof's top, not its eave: a gable read
    # rough, up to 1 m either way, so that wings are searched and none taken), nor over a wing of the chosen set
    # standing above the single roof (a block 6.5 m higher at one end: the gate is the set's top). Gated on the single
    # roof's top, 124 buildings were offered towers and 13 complex roofs were reshuffled.
    poly, truth = {"rough": (ROUGH, [box_wing(40, 52, 40, 48, "gabled", 5.0, 3.0)]),
                   "tall_end": (TALL_END, TALL_END_ROOF), "l_plan": (L_PLAN, L_ROOF)}[name]
    dtm, dsm = lidar_for(poly, truth)
    if name == "rough":
        noise = np.random.default_rng(41).uniform(-1.0, 1.0, dsm.h.shape)
        dsm = Terrain(dsm.h + np.where(dsm.h > GROUND, noise, 0.0), west=dsm.west, north=dsm.north, res=dsm.res)
    offered, tower_boxes = [], wings._tower_boxes
    monkeypatch.setattr(wings, "_tower_boxes", lambda *args: offered.append(tower_boxes(*args)) or offered[-1])
    roof = roofs.fit_roof(way_of(poly), dtm, dsm)
    assert offered and not any(offered)
    if name == "rough":
        assert not roof.wings and roof.shape == "gabled"  # no set of wings chosen: the gate is the single roof's
    if name == "tall_end":
        assert max(w.ridge for w in roof.wings) > 12.5  # the block is a wing of the set chosen


def test_towers_are_offered_only_up_through_the_roof_and_inside_the_footprint():
    # D41.3: no tower is offered unless TOWER_MIN_SAMPLES samples stand TOWER_RISE_M above `top` (the roof chosen
    # without towers); each box holds that many of them, is a wing's width at least, may be a tower (_spire_box) and
    # lies inside the footprint (an L: none over its notch; none over a slot in the middle of a side); a spire too
    # where one may stand.
    a, b = (g.ravel() for g in np.meshgrid(np.arange(0.25, 12, 0.5), np.arange(0.25, 8, 0.5)))
    cuts = (np.arange(0.0, 12.1, 1.0), np.arange(0.0, 8.1, 1.0))
    notch = lambda a_, b_: (np.asarray(a_) > 8) & (np.asarray(b_) > 5)  # noqa: E731
    inside = lambda a_, b_: (np.asarray(a_) >= 0) & (np.asarray(a_) <= 12) & (np.asarray(b_) >= 0) & (  # noqa: E731
        np.asarray(b_) <= 8) & ~notch(a_, b_)
    peak = (np.abs(a - 4) < 1.2) & (np.abs(b - 4) < 1.2)  # 16 samples
    for rise in (0.0, wings.TOWER_RISE_M - 0.01):
        assert wings._tower_boxes(cuts, a, b, np.where(peak, 6.0 + rise, 6.0), 6.0, inside) == []
    few = peak & (a < 4) & (b < 4.5)  # 2 x 3 samples: just enough; one fewer is not
    assert wings._tower_boxes(cuts, a, b, np.where(few, 8.0, 6.0), 6.0, inside)
    assert wings._tower_boxes(cuts, a, b, np.where(few & ~((a == 3.75) & (b == 4.25)), 8.0, 6.0), 6.0, inside) == []
    got = wings._tower_boxes(cuts, a, b, np.where(peak, 6.0 + wings.TOWER_RISE_M, 6.0), 6.0, inside)
    assert got and all(w.tower and w.shape == "hipped" and wings._spire_box(w.a0, w.a1, w.b0, w.b1) for w in got)
    assert any(w.a1 > 8 for w in got) and any(w.b1 > 5 for w in got)  # boxes reach either way past the notch's lines
    for w in got:
        assert np.count_nonzero(peak & w.inside(a, b)) >= wings.TOWER_MIN_SAMPLES
        assert min(w.a1 - w.a0, w.b1 - w.b0) >= wings.MIN_WING_M - 1e-6, (w.a0, w.a1, w.b0, w.b1)
        assert not (w.a1 > 8 and w.b1 > 5), (w.a0, w.a1, w.b0, w.b1)  # none over the notch
    spires = wings._tower_boxes(cuts, a, b, np.where(peak, 8.0, 6.0), 6.0, inside, spire=True)
    assert [w.shape for w in spires] == ["hipped", "spire"] * len(got)
    # a slot 2 m wide into the middle of a side, its corners clear of every box's corners: the rim is read along it,
    # on a side across either axis (into the top, b > 6; into the end, a > 10)
    for (a0, a1, b0, b1), (ca, cb) in (((5, 7, 6, 9), (6, 4.5)), ((10, 13, 3, 5), (9, 4))):
        slot = lambda a_, b_: ((np.asarray(a_) > a0) & (np.asarray(a_) < a1)  # noqa: E731
                               & (np.asarray(b_) > b0) & (np.asarray(b_) < b1))
        open_ = lambda a_, b_: (np.asarray(a_) >= 0) & (np.asarray(a_) <= 12) & (  # noqa: E731
            np.asarray(b_) >= 0) & (np.asarray(b_) <= 8) & ~slot(a_, b_)
        under = (np.abs(a - ca) < 1.2) & (np.abs(b - cb) < 1.2)
        got = wings._tower_boxes(cuts, a, b, np.where(under & ~slot(a, b), 8.0, 6.0), 6.0, open_)
        assert got  # boxes beside the slot
        assert not [(w.a0, w.a1, w.b0, w.b1) for w in got if w.a0 < a1 and w.a1 > a0 and w.b0 < b1 and w.b1 > b0]


@pytest.mark.skipif(not (REGION_CACHE.parent / "town-centre" / "dsm_lz_1m.tif").exists(),
                    reason="needs town-centre LIDAR")
def test_the_oast_house_keeps_its_kiln_on_its_trimmed_outline():
    # #41: OSM draws The Oast House 3 m deep over open ground to the north; trimmed to the building (outlines._trim),
    # its roof lost the roundel's kiln (review of D41.2): no box landed on it. The kiln stands 11 m up as a hip.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("town-centre")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("town-centre")
    oast = next(w for w in ways if w.id == 462396005)
    assert oast.polygon().area < 140.0  # trimmed (OSM's is 180 m^2)
    roof = roofs.fit_roof(oast, dtm, dsm, oast.id not in roof_report.UNSEEN["town-centre"],
                          roof_report.SHIFTS["town-centre"].get(oast.id, (0.0, 0.0)), roof_report.TOPS["town-centre"])
    kiln = max(roof.wings, key=lambda w: w.ridge)
    assert kiln.shape == "hipped" and 10.0 < kiln.ridge < 12.0 and max(kiln.frame.hl, kiln.frame.hw) <= 4.0
    assert math.hypot(kiln.frame.cx - 546963.8, kiln.frame.cy - 121107.5) < 1.5  # the roundel's peak in the DSM


@pytest.mark.skipif(not (REGION_CACHE.parent / "new-town" / "dsm_lz_1m.tif").exists(), reason="needs new-town LIDAR")
def test_a_wall_box_drawing_a_ledge_is_refused_on_real_data():
    # #55: new-town 449581737's best set had a wing from a wall that stopped short of the outline at both ends, two
    # ledges (1.32 and 1.42 m). The set is refused for the wall box's ledges (wings._wall_ledge); the roof chosen
    # instead has one, drawn by an ordinary gable over almost the same box, as without wall boxes.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("new-town")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("new-town")
    way = next(w for w in ways if w.id == 449581737)
    roof = roofs.fit_roof(way, dtm, dsm, way.id not in roof_report.UNSEEN["new-town"],
                          roof_report.SHIFTS["new-town"].get(way.id, (0.0, 0.0)))
    assert len(wings.ledges(roof.wings, way.polygon())) <= 1  # 2 with the wall box's


def test_heights_computed_a_shape_at_a_time_are_each_boxs_own():
    # _fit_all computes every hypothesis' heights a shape at a time (_masks_and_heights); they must be the same as each
    # box's own `f`, a run-on gable's (#74) included, whose slope runs on below its eave.
    a, b = np.meshgrid(np.linspace(-6, 6, 25), np.linspace(-5, 5, 21))
    a, b = a.ravel(), b.ravel()
    hyps = [wings._Box(-6, 6, -5, 5, "a", "gabled", 0.0, 4.0, 2.0),
            wings._Box(-6, 6, -5, 5, "a", "gabled", 0.0, 4.0, 2.0, 2),
            wings._Box(-6, 2, -5, 5, "b", "hipped", 0.0, 4.0, 2.0),
            wings._Box(-6, 6, -5, 1, "a", "shed", 1.0, 3.0, 1.0),
            wings._Box(-6, 6, -5, 5, "b", "runon", -1.5, 4.0, 2.0, turn=True),
            wings._Box(-6, 6, -5, 5, "a", "runon", 2.0, 4.0, 2.0, turn=True),
            wings._Box(-2, 2, -2, 2, None, "flat", 0.0, 3.0, 0.0)]
    M, F = wings._masks_and_heights(hyps, a, b)
    for k, w in enumerate(hyps):
        assert np.array_equal(M[k], w.inside(a, b))
        assert np.allclose(F[k][M[k]], w.f(a[M[k]], b[M[k]]), atol=1e-12), w


def test_a_run_on_gable_is_drawn_as_two_lean_tos_meeting_at_its_ridge():
    # #74: a gable over a[-3, 2] (ridge at -0.5) whose west slope runs on to a = -6, at its pitch: 2.5 m of run from the
    # ridge to the near eave, 5.5 m to the far foot. Drawn as two lean-tos, the same heights everywhere, flagged `turn`.
    w = wings._Box(-6, 2, -4, 4, "b", "runon", -0.5, 4.0, 2.0, turn=True)
    assert w.run == pytest.approx(2.5) and w.plausible()
    assert w.z(np.array([-6.0, -3.0, -0.5, 2.0]), np.zeros(4)) == pytest.approx([1.6, 4.0, 6.0, 4.0])
    parts = wings._split(w)
    assert [p.shape for p in parts] == ["shed", "shed"] and all(p.turn for p in parts)
    a, b = np.meshgrid(np.linspace(-6, 2, 33), np.linspace(-4, 4, 9))
    assert np.allclose(wings._envelope(parts, a.ravel(), b.ravel()), w.z(a.ravel(), b.ravel()))
    assert not dataclasses.replace(w, rise=3.0).plausible()  # its foot at 0.4 m: under RUNON_LOW_M


GARAGES = Polygon([(37.5, 48), (40, 48), (40, 40), (49, 40), (49, 48), (45, 48), (45, 56), (37.5, 56)])
GARAGES_ROOF = [box_wing(40, 45, 40, 56, "gabled", 4.5, 2.0, along="y"),  # ridge along y at x = 42.5, 6.5 m
                # its west slope run on over x 37.5-40, in its plane (2.5 m at x = 37.5)
                roofs.Wing(box_wing(37.5, 42.5, 48, 56, "shed", 2.5, 4.0, along="y").frame.flipped(), "shed", 2.5, 4.0),
                box_wing(45, 49, 40, 48, "gabled", 3.0, 1.5)]  # the east arm, lower, its ridge along x


@pytest.mark.parametrize("deg", [0.0, 17.37, 140.37])
def test_a_gable_whose_slope_runs_on_where_the_building_turns(deg):
    # #74 (ringles-cross 874824086's garages): a gable along y over x 40-45 whose west slope runs on, at its pitch, over
    # the 2.5 m the north block reaches past it (x 37.5-40), and a lower gable on the east arm. The gable's strip leaves
    # less than a wing beside it, so it was never offered (_sliver), and the fit drew a gable over the plan's empty
    # corner instead (rms against the truth 0.11-0.23 m); offered as a run-on gable, the roof is found.
    from shapely import affinity
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    plan = affinity.rotate(GARAGES, deg, origin=(45, 45))
    truth = []
    for w in GARAGES_ROOF:
        f = w.frame
        cx, cy = affinity.rotate(shapely.Point(f.cx, f.cy), deg, origin=(45, 45)).coords[0]
        truth.append(roofs.Wing(roofs.Frame(cx, cy, c * f.ux - s * f.uy, s * f.ux + c * f.uy, f.hl, f.hw), w.shape,
                                w.eave, w.rise))
    dtm, dsm = lidar_for(plan, truth)
    roof = roofs.fit_roof(way_of(plan), dtm, dsm)
    assert roof.shape == "complex" and not wings.ledges(roof.wings, plan)
    assert model_rms(roof, plan, truth) < 0.05


@pytest.mark.parametrize("region_id, wid, most, shapes", [
    ("ringles-cross", 874824086, 0.32, ("shed_x", "shed_x")),  # the garages: their N-S gable, its west slope run on
    ("harlands", 442957842, 0.24, ("gabled_x",)),              # 7 Harlands Mews: its wing a cross gable, not flat
    # 9 Harlands Mews: kept (a run-on fits it worse); its cross gable's eave side run on as a catslide (#79): the step
    # it left over the flat base (0.49 m) gone, rms as fitted
    ("harlands", 442957853, 0.17, ("shed_x", "shed_x", "hipped")),
])
def test_roofs_at_a_turn_follow_their_lidar(region_id, wid, most, shapes):
    # #74 on the LIDAR: two roofs D63 (#55) made worse than the ledges they lost (rms 0.40 and 0.27), now without a
    # ledge either; and 9 Harlands Mews, whose run-on set costs less (fewer wings) but fits worse, as it was.
    import importlib.util
    from test_outlines import _need_classes
    if not (REGION_CACHE.parent / region_id / "dsm_lz_1m.tif").exists():
        pytest.skip(f"needs {region_id} LIDAR")
    _need_classes(region_id)
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings(region_id)
    way = next(w for w in ways if w.id == wid)
    shift = roof_report.SHIFTS[region_id].get(wid, (0.0, 0.0))
    roof = roofs.fit_roof(way, dtm, dsm, wid not in roof_report.UNSEEN[region_id], shift)
    assert roof.shape == "complex" and not wings.ledges(roof.wings, way.polygon())
    assert roof_report.roof_rms(way, roof, dtm, dsm, shift)[0] < most
    kinds = [w.shape for w in roof.wings]
    assert all(kinds.count(k) >= shapes.count(k) for k in shapes), kinds
    assert not any(w.shape == "flat" and w.eave > 6.0 for w in roof.wings)  # 7 Harlands Mews' flat-topped wing


def test_an_outline_turns_at_its_corners_not_along_a_wall():
    # Review of #74: a run-on gable is offered where the outline turns, not at a point along a straight wall (a party
    # wall's end) or a slight bend (a slanted front): those offered run-ons where nothing turns (41/43 Barnett Way: two
    # run-ons over almost one box, a valley along the LIDAR's single ridge).
    poly = Polygon([(0, 0), (5, 0), (10, 0), (10.0, 4.0), (10.5, 8.0), (4, 8), (4, 10), (0, 10)])
    got = {tuple(np.round(p, 6)) for p in wings._turning(poly)}
    assert got == {(0.0, 0.0), (10.0, 0.0), (10.5, 8.0), (4.0, 8.0), (4.0, 10.0), (0.0, 10.0)}  # not (5, 0), (10, 4)
    assert len(wings._turning(Polygon([(0, 0), (8, 0), (8, 6), (0, 6)]).buffer(0))) == 4
    l_plan = Polygon([(0, 0), (8, 0), (8, 4), (4, 4), (4, 4), (4, 9), (0, 9)])  # its inner corner given twice
    assert len(wings._turning(l_plan)) == 6


@pytest.mark.skipif(not (REGION_CACHE.parent / "hempstead" / "dsm_lz_1m.tif").exists(), reason="needs hempstead LIDAR")
def test_no_run_on_where_the_outline_does_not_turn_on_real_data():
    # Review of #74: 41/43 Barnett Way's run-on strips end at a party-wall point, not a turn; offered there, two
    # run-ons over almost one box drew a valley along the LIDAR's single ridge. It stays one gable across.
    import importlib.util
    from test_outlines import _need_classes
    _need_classes("hempstead")
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("hempstead")
    way = next(w for w in ways if w.id == 432951946)
    roof = roofs.fit_roof(way, dtm, dsm, way.id not in roof_report.UNSEEN["hempstead"],
                          roof_report.SHIFTS["hempstead"].get(way.id, (0.0, 0.0)))
    assert roof.shape == "gabled_x" and not roof.wings


FRAME_79 = roofs.Frame(100.0, 200.0, 1.0, 0.0, 5.0, 4.0)
PLOT_79 = Polygon([(95, 196), (105, 196), (105, 204), (95, 204)])  # 10 x 8 m: a -5..5, b -4..4 in FRAME_79


def _samples(truth, inset=roofs.FIT_INSET_M):
    """The fit's samples of a roof drawn as `truth` (_Box parts, their envelope), every 0.5 m from `inset` in."""
    a, b = (g.ravel() for g in np.meshgrid(np.arange(-5 + inset, 5 - inset + 0.01, 0.5),
                                           np.arange(-4 + inset, 4 - inset + 0.01, 0.5)))
    return a, b, wings._envelope(truth, a, b)


def _ledged_gable(gap: float = 1.0, base_eave: float = 3.0):
    """A flat base and a gable (eave 4, rise 2) along the 10 x 8 m plot, its south eave side `gap` short of the
    outline (b = -4): a ledge (D50). Samples as the fit takes them, of that roof."""
    base = wings._Box(-5, 5, -4, 4, None, "flat", 0.0, base_eave, 0.0)
    gable = wings._Box(-5, 5, -4 + gap, 4, "a", "gabled", 0.0, 4.0, 2.0)
    return [base, gable], *_samples([base, gable])


def _ledged(parts):
    return wings.ledges([wings._to_wing(FRAME_79, p) for p in parts], PLOT_79)


def _cost(parts, a, b, h):
    return wings._cost(wings._envelope(parts, a, b), h)


def test_a_ledge_the_lidar_does_not_show_is_run_on_to_the_outline():
    # #79: a gap under 1 m lies in the rim the fit leaves out, so nothing there chose the set: the geometry alone decides,
    # and the slope runs on to the outline at its pitch (a catslide, as two lean-tos meeting at the ridge)
    parts, a, b, h = _ledged_gable()
    assert len(_ledged(parts)) == 1
    out = wings._run_on(parts, a, b, h, FRAME_79, PLOT_79)
    assert not _ledged(out) and _cost(out, a, b, h) == pytest.approx(_cost(parts, a, b, h))
    south = min((p for p in out if p.shape == "shed"), key=lambda p: p.b0)
    assert (south.b0, south.b1, south.high) == pytest.approx((-4.0, 0.5, 0.5))
    assert south.z(0.0, -3.0) == pytest.approx(4.0) and south.z(0.0, -4.0) == pytest.approx(4.0 - 2.0 / 3.5)


@pytest.mark.parametrize("lower", [2.5, 2.7])
def test_a_ledge_the_lidar_shows_stays(lower):
    # ... but a gap wider than the rim has samples in it: where they read the lower roof, the ledge is the building's
    # (a flat-roofed front), and stays. 2 m here, so the fit's first row (1 m in) lies in it; the catslide's foot
    # would be 4 - 2 * 2 / 3 = 2.67 m, over the base at 2.5 m.
    parts, a, b, _ = _ledged_gable(gap=2.0, base_eave=2.5)
    h = wings._envelope([replace_box(parts[0], eave=lower), parts[1]], a, b)
    assert len(_ledged(parts)) == 1
    assert wings._run_on(parts, a, b, h, FRAME_79, PLOT_79) == parts
    # (and where they read the slope run on, it runs on: the samples decide, not the gap's width)
    run = [parts[0], *wings._run_one(parts, 1, "b", -1, 2.0)[0][1:]]
    h = wings._envelope(run, a, b)
    assert not _ledged(wings._run_on(parts, a, b, h, FRAME_79, PLOT_79))


def replace_box(p, **kw):
    return dataclasses.replace(p, **kw)


@pytest.mark.parametrize("base_eave, runs_on", [(3.5, True), (3.9, False)])
def test_a_run_on_foot_stops_at_the_base(base_eave, runs_on):
    # Review of #79: a slope run on to a foot under the flat base left the base showing over it, a ledge `ledges` no
    # longer saw, and lowered the roof's eave under the base. The catslide's foot at the outline would be 4 - 2 / 3.5 =
    # 3.43 m. It runs on only to where it meets the base: a base at 3.5 m leaves a 0.125 m strip, no ledge (LEDGE_M);
    # one at 3.9 m leaves 0.825 m, still a ledge, so nothing runs on.
    parts, a, b, h = _ledged_gable(base_eave=base_eave)
    assert len(_ledged(parts)) == 1
    out = wings._run_on(parts, a, b, h, FRAME_79, PLOT_79)
    assert (out != parts) == runs_on
    if runs_on:
        assert not _ledged(out) and min(p.eave for p in out[1:]) == pytest.approx(base_eave)
        south = min(out[1:], key=lambda p: p.b0)
        assert south.b0 == pytest.approx(-3.0 - (4.0 - base_eave) / (2.0 / 3.5))


def test_an_end_runs_on_along_its_ridge():
    # a gable's end 1 m short of the outline runs on along its ridge; its eaves and ridge stay at their heights
    base = wings._Box(-5, 5, -4, 4, None, "flat", 0.0, 3.0, 0.0)
    gable = wings._Box(-5, 4, -4, 4, "a", "gabled", 0.0, 4.0, 2.0)
    a, b, h = _samples([base, gable])
    assert len(_ledged([base, gable])) == 1
    out = wings._run_on([base, gable], a, b, h, FRAME_79, PLOT_79)
    assert out == [base, dataclasses.replace(gable, a1=5.0)] and not _ledged(out)


def test_a_gable_drawn_as_two_lean_tos_runs_on_its_end_as_one():
    # Review of #79: a gable drawn as two lean-tos (a run-on gable, #74, or a catslide) ran its end on half by half. Here
    # only the south half's end is a ledge (a lean-to past the north half's end covers its rays): run on alone, its
    # ridge would end past the north half's, an upright face over the lean-to. Both halves run on together.
    base = wings._Box(-5, 5, -4, 4, None, "flat", 0.0, 3.0, 0.0)
    south = wings._Box(-5, 4, -4, 0, "a", "shed", 0.0, 4.0, 2.0)
    north = wings._Box(-5, 4, 0, 4, "a", "shed", 0.0, 4.0, 2.0)
    porch = wings._Box(4, 5, 0, 4, "b", "shed", 4.0, 3.0, 1.0)  # high against the north half's end
    parts = [base, south, north, porch]
    assert wings._partner(parts, 1) == 2 and wings._partner(parts, 2) == 1 and wings._partner(parts, 3) is None
    assert [i for i, *_ in wings._open_sides(parts, FRAME_79, PLOT_79)] == [1]
    a, b, h = _samples(parts)
    out = wings._run_on(parts, a, b, h, FRAME_79, PLOT_79)
    assert [p.a1 for p in out[1:3]] == [5.0, 5.0] and out[3] == porch and not _ledged(out)


def test_an_end_is_not_run_on_into_a_higher_flat_roof():
    # Review of #79: a gable's end (eave 4, ridge 6) 1 m short of the outline, a flat block 5 m up in the gap: run on, its
    # ridge would stand through the block's roof. A slope stops where it meets a flat roof; an end does not run on over
    # one higher than its eave.
    base = wings._Box(-5, 5, -4, 4, None, "flat", 0.0, 3.0, 0.0)
    block = wings._Box(4, 5, -4, 4, None, "flat", 0.0, 5.0, 0.0)
    gable = wings._Box(-5, 4, -4, 4, "a", "gabled", 0.0, 4.0, 2.0)
    parts = [base, block, gable]
    a, b, h = _samples(parts)
    assert wings._run_on(parts, a, b, h, FRAME_79, PLOT_79) == parts
    low = dataclasses.replace(block, eave=3.5)  # one under its eave: the end runs on over it
    assert wings._run_on([base, low, gable], a, b, _samples([base, low, gable])[2], FRAME_79, PLOT_79)[2].a1 == 5.0


def test_a_lean_to_runs_on_down_its_slope():
    # a lean-to (high at b = 4) whose low side stops 1 m short of the outline runs on in its own plane
    base = wings._Box(-5, 5, -4, 4, None, "flat", 0.0, 2.5, 0.0)
    shed = wings._Box(-5, 5, -3, 4, "a", "shed", 4.0, 3.0, 1.4)
    a, b, h = _samples([base, shed])
    out = wings._run_on([base, shed], a, b, h, FRAME_79, PLOT_79)
    r = out[1]
    assert (r.b0, r.b1) == (-4.0, 4.0) and not _ledged(out)
    for bb in (-3.0, 0.0, 4.0):
        assert r.z(0.0, bb) == pytest.approx(shed.z(0.0, bb))
    assert r.z(0.0, -4.0) == pytest.approx(3.0 - 1.4 / 7)


@pytest.mark.parametrize("eave, runs_on", [(1.1, False), (1.5, True)])
def test_a_run_on_foot_stays_runon_low_m_up(eave, runs_on):
    # with no base under the gap, a lean-to's foot run on must still end RUNON_LOW_M up (1.1 - 2 / 7 = 0.81 m: no)
    shed = wings._Box(-5, 5, -3, 4, "a", "shed", 4.0, eave, 2.0)
    a, b, h = _samples([shed])
    out = wings._run_on([shed], a, b, h, FRAME_79, PLOT_79)
    assert (out != [shed]) == runs_on


def test_a_run_on_that_would_hide_a_wing_stays(monkeypatch):
    # #61's veto holds for a run-on too
    parts, a, b, h = _ledged_gable()
    monkeypatch.setattr(wings, "_hides", lambda boxes: True)
    assert wings._run_on(parts, a, b, h, FRAME_79, PLOT_79) == parts


def test_covered_rays_make_no_ledge():
    # Review of #79: a ray that read 0 (the end on the outline) or 4 m (the outline further) skipped the "covered by
    # another wing" test. A gable's east end on the outline for two rays, 2 m short for one, and 4 m short for two that
    # a wing beyond it covers made a median of 2.0: a false ledge. Every ray is tested now: (0, 0, 2) is no ledge.
    poly = Polygon([(-5, -2.5), (5, -2.5), (5, -0.5), (7, -0.5), (7, 0.5), (12, 0.5), (12, 2.5), (-5, 2.5)])
    gable = roofs.Wing(roofs.Frame(0.0, 0.0, 1.0, 0.0, 5.0, 2.5), "gabled", 4.0, 2.0)
    beyond = roofs.Wing(roofs.Frame(8.5, 1.5, 1.0, 0.0, 3.5, 1.0), "gabled", 4.0, 1.0)
    assert wings.ledges([gable, beyond], poly) == []
    assert wings.ledges([gable, beyond], poly, d50=True) == []  # D63's reading too: (0, 0, 2) has a median of 0


def test_a_run_on_closes_its_side_and_the_count_falls():
    # Review of #79: a run-on counts only if the side run on is a ledge no more (not merely out of the count because
    # another side left it) and `ledges` finds fewer in all (not one closed and another opened)
    before = [(1, "b", -1, 1.0), (2, "a", 1, 0.7)]
    assert wings._closes(before, [(2, "a", 1, 0.7)], [1], "b", -1)
    assert not wings._closes(before, [(1, "b", -1, 0.4)], [1], "b", -1)  # fewer, but the side run on still a ledge
    assert not wings._closes(before, [(2, "a", 1, 0.7), (3, "a", -1, 0.5)], [1], "b", -1)  # closed, another opened
    assert wings._closes(before, [(2, "a", 1, 0.7)], [1, 2], "a", -1)  # part 2 keeps its other side's ledge


def test_a_side_stays_a_ledge_while_two_of_its_rays_read_one():
    # Review of #79: 3 Shepherds Way's west gable ends 0.7 m short of the outline over two of its five rays, a wing
    # covers the others. Read as the median of three or more open rays, it left the count when a catslide came to cover
    # the third (it read 4 m), its strip of base still showing. Two open rays reading a gap within LEDGE_M make a ledge.
    poly = Polygon([(-5, -2.5), (4.7, -2.5), (4.7, -0.5), (9.5, -0.5), (9.5, 2.5), (-5, 2.5)])
    gable = roofs.Wing(roofs.Frame(-0.5, 0.0, 1.0, 0.0, 4.5, 2.5), "gabled", 4.0, 2.0)
    for b0 in (0.5, -0.5):  # beyond it, a wing covering two rays (one open ray reads 4 m), then three
        beyond = roofs.Wing(roofs.Frame(6.75, (b0 + 2.5) / 2, 1.0, 0.0, 2.75, (2.5 - b0) / 2), "gabled", 4.0, 1.0)
        assert (0, 0.7) in wings.ledges([gable, beyond], poly)


@pytest.mark.parametrize("region_id, wid, left", [
    # 3 Shepherds Way: the new-barn-lane join's outline shift flipped it to a set with a 1.01 m ledge, run on; its west
    # gable's end keeps a 0.7 m strip over two rays (its end run on fits the samples worse), as the review of #79 found
    ("new-town", 424502950, [0.72]),
    ("nursery-lane", 430027303, []),  # its west arm's south eave, 0.92 m short: run on to the base, 0.23 m short
])
def test_ledges_the_join_drew_are_run_on(region_id, wid, left):
    # #79 on the LIDAR: each keeps the set it was fitted (rms as chosen), its ledge run on as a catslide
    import importlib.util
    from test_outlines import _need_classes
    if not (REGION_CACHE.parent / region_id / "dsm_lz_1m.tif").exists():
        pytest.skip(f"needs {region_id} LIDAR")
    _need_classes(region_id)
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings(region_id)
    way = next(w for w in ways if w.id == wid)
    shift = roof_report.SHIFTS[region_id].get(wid, (0.0, 0.0))
    roof = roofs.fit_roof(way, dtm, dsm, wid not in roof_report.UNSEEN[region_id], shift)
    assert roof.shape == "complex"
    assert [g for _, g in wings.ledges(roof.wings, way.polygon())] == pytest.approx(left, abs=0.02)
    assert sum(w.shape == "shed" or w.shape == "shed_x" for w in roof.wings) >= 2  # a gable's two slopes, one run on


def test_an_end_on_the_outline_reads_no_gap():
    # #79: a ray from a wing's end lying on the outline, or a hair past it, read 4 m (no hit from a point just outside):
    # two such rays, two on it and one into a 2 m bay made a median of 2.0, a ledge where the end meets the outline
    poly = Polygon([(0, -4), (10 - 4e-9, -4), (10 + 2.5e-9, 2.5), (12, 2.5), (12, 4), (0, 4)])
    gable = roofs.Wing(roofs.Frame(5.0, 0.0, 1.0, 0.0, 5.0, 4.0), "gabled", 4.0, 2.0)
    assert wings.ledges([gable], poly) == [] and wings.ledges([gable], poly, d50=True) == []


# #124: the roof fit's hot lines rewritten for speed must give the same bits as the lines they replaced (the bar for
# the change was every region's glbs byte for byte); each is checked here against the old line, kept as written.

def _hypothesis_samples(seed=7):
    """Samples over L_PLAN's roof in the frame of its outline (a along x), with noise, a tree and some ground."""
    rng = np.random.default_rng(seed)
    x, y = rng.uniform(40, 52, 700), rng.uniform(40, 56, 700)
    keep = shapely.contains_xy(L_PLAN, x, y)
    x, y = x[keep], y[keep]
    h = envelope_z(L_ROOF, x, y) + rng.normal(0, 0.15, len(x))
    h[:9] += 4.0  # a tree over a corner: residuals past CLIP_M
    return x - 46.0, y - 48.0, np.maximum(h, wings.LOW_M)


def _hypotheses():
    boxes = [(-6, 6, -8, -2), (-6, 0, -8, 8), (-6, 6, -8, 8), (-3, 0, 2, 8), (0, 6, -5, -2), (20, 24, 20, 24)]
    return [w for bx in boxes for w in wings._shapes(*bx)]


def test_with_is_replace():
    w = wings._shapes(0.0, 6.0, 0.0, 4.0)[3]
    for fields in ({"eave": 3.25, "rise": 1.5}, {"a1": 5.5}, {"shape": "shed", "high": 4.0, "n": 2}, {}):
        new, old = wings._with(w, **fields), dataclasses.replace(w, **fields)
        assert new == old and hash(new) == hash(old) and vars(new) == vars(old) and type(new) is wings._Box
        assert new is not w
    assert vars(w) == vars(wings._shapes(0.0, 6.0, 0.0, 4.0)[3])  # the original is left as it was
    with pytest.raises(dataclasses.FrozenInstanceError):
        wings._with(w, eave=1.0).eave = 2.0
    for bad in ({"eaves": 3.0}, {"eave": 3.0, "ridge": 1.0}):  # a misspelt field fails as replace() fails
        with pytest.raises(TypeError):
            dataclasses.replace(w, **bad)
        with pytest.raises(TypeError):
            wings._with(w, **bad)


def test_costs_refuse_a_buffer_unlike_z():
    # #124 review: out= casts into a float32 buffer without a word, and the costs lose their bits; _search and _improve
    # allocate their own, which the bits test below does not reach
    a, b, h = _hypothesis_samples()
    _, Z = wings._fit_all(_hypotheses(), a, b, h)
    z = np.full(len(h), 2.5)
    for buf in (np.empty_like(Z, dtype=np.float32), np.empty((len(Z) + 1, len(h)))):
        with pytest.raises(ValueError):
            wings._costs(z, Z, h, buf)


def test_costs_are_the_old_lines_bits():
    a, b, h = _hypothesis_samples()
    _, Z = wings._fit_all(_hypotheses(), a, b, h)
    rng = np.random.default_rng(1)
    buf = np.empty_like(Z)
    for z in (np.full(len(h), 2.5), Z[3], np.maximum(Z[0], rng.uniform(2, 9, len(h)))):  # one buffer, reused
        old = np.minimum((np.maximum(z[None, :], Z) - h[None, :]) ** 2, wings.CLIP_M ** 2).sum(1)
        new = wings._costs(z, Z, h, buf)
        assert new.dtype == old.dtype and np.array_equal(new, old) and new.tobytes() == old.tobytes()
    assert np.isinf(Z).any() and (np.minimum((np.maximum(2.5, Z) - h) ** 2, 1.0) == 1.0).any()  # boxes and clips


def _fit_all_old(hyps, a, b, h):
    """wings._fit_all as it was before #124 (one chunk)."""
    M, F = wings._masks_and_heights(hyps, a, b)
    F = F * M
    n = M.sum(1).astype(float)
    S1, S2 = F.sum(1), (F * F).sum(1)
    Sh, Sfh = (M * h).sum(1), (F * h).sum(1)
    det = n * S2 - S1 ** 2
    ok = det > 1e-9
    rise = np.where(ok, (n * Sfh - S1 * Sh) / np.where(ok, det, 1.0), 0.0)
    eave = (Sh - rise * S1) / np.maximum(n, 1)
    out, Z = [], []
    for k, w in enumerate(hyps):
        if n[k] < 6:
            continue
        if w.shape == "flat":
            w = dataclasses.replace(w, eave=float(np.median(h[M[k]])), rise=0.0)
        else:
            w = dataclasses.replace(w, eave=float(eave[k]), rise=float(rise[k]))
        if not w.plausible():
            continue
        out.append(w)
        Z.append(np.where(M[k], w.eave + w.rise * F[k], -np.inf))
    return out, np.array(Z) if Z else np.empty((0, len(h)))


def test_fit_all_is_the_old_loops_bits():
    a, b, h = _hypothesis_samples()
    hyps = _hypotheses()
    new, Z = wings._fit_all(hyps, a, b, h)
    old, Z0 = _fit_all_old(hyps, a, b, h)
    assert new == old and [vars(w) for w in new] == [vars(w) for w in old]
    assert Z.shape == Z0.shape and Z.dtype == Z0.dtype and Z.tobytes() == Z0.tobytes()
    assert 0 < len(new) < len(hyps) - 5  # some kept, the empty box's and some implausible ones not
    assert any(w.shape == "flat" for w in new) and any(w.shape != "flat" for w in new)
    nothing, Ze = wings._fit_all([w for w in hyps if w.a0 == 20], a, b, h)  # only the box without samples
    assert nothing == [] and Ze.shape == (0, len(h))
