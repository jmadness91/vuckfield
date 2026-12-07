"""Building outlines checked against the EA's 2020 point cloud (D44, #18): tools/point_classes.py bins it,
vuckfield/outlines.py checks every outline and redraws the ones it shows are wrong."""
import importlib.util
import os
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import Polygon, box

from vuckfield import outlines, sources
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

TOOLS = Path(__file__).resolve().parents[1] / "tools"
RES = 0.5
SIZE = 100.0


def _tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _classes(buildings=(), canopy=(), unseen=(), unclassified=()):
    """A 100 m square of point counts at 0.5 m: low returns (ground) everywhere, two building returns per cell in
    `buildings`, canopy only in `canopy`, unclassified (raised) returns only in `unclassified`, nothing in `unseen`."""
    n = int(SIZE / RES)
    counts = np.zeros((4, n, n), np.uint8)
    counts[1] = 2
    xs = (np.arange(n) + 0.5) * RES
    X, Y = np.meshgrid(xs, SIZE - xs)  # rows run north to south
    for band, geoms in ((0, buildings), (2, canopy), (3, unclassified), (None, unseen)):
        for g in geoms:
            m = shapely.contains_xy(g, X, Y)
            counts[:, m] = 0
            if band is not None:
                counts[band, m] = 2
    return outlines.PointClasses(counts, 0.0, SIZE, RES)


def _way(geom, wid=1, kind="house"):
    return Way(wid, {"building": kind}, list(geom.exterior.coords))


def _check(way, pc, others=()):
    return outlines.check(way, [o.polygon() for o in others], pc)


def test_labels_from_counts():
    pc = _classes(buildings=[box(10, 10, 30, 30)], canopy=[box(50, 50, 70, 70)], unseen=[box(80, 10, 95, 25)])
    assert pc.at(20, 20) == outlines.BUILDING
    assert pc.at(40, 40) == outlines.OPEN
    assert pc.at(60, 60) == outlines.HIDDEN       # only the canopy answered: a roof could be under it
    assert pc.at(88, 18) == outlines.UNKNOWN
    assert pc.at(-5, 20) == outlines.UNKNOWN      # off the raster


def test_an_outline_off_its_building_is_redrawn_on_it():
    """OSM's outline 3 m north of the building the point cloud sees (as The Highlands' north side): moved onto it."""
    true = box(40, 40, 52, 48)
    pc = _classes(buildings=[true])
    k = _check(_way(box(40, 43, 52, 51)), pc)
    assert k.verdict == "redrawn" and k.bad
    assert k.outline.symmetric_difference(true).area < 3.0
    assert k.removed == pytest.approx(36, abs=3) and k.added == pytest.approx(36, abs=3)
    (way,) = outlines.apply([_way(box(40, 43, 52, 51), kind="pub")], {1: k})
    assert way.id == 1 and way.tags == {"building": "pub"} and way.closed
    assert way.polygon().symmetric_difference(true).area < 3.0


def test_a_good_outline_is_left_alone():
    pc = _classes(buildings=[box(40, 40, 52, 48)])
    k = _check(_way(box(40.3, 40.2, 52.4, 48.3)), pc)
    assert k.verdict == "ok" and k.outline is None and not k.bad
    assert outlines.apply([_way(box(40.3, 40.2, 52.4, 48.3))], {1: k})[0].coords == list(
        box(40.3, 40.2, 52.4, 48.3).exterior.coords)


def test_a_building_the_point_cloud_does_not_see_is_left_alone():
    """Built since 2020, a glass roof, a carport: OSM is all there is."""
    k = _check(_way(box(40, 40, 52, 50)), _classes())
    assert k.verdict == "not-seen" and k.outline is None


def test_trees_over_a_roof_do_not_trim_it():
    """Only the canopy answered over the north strip: a roof could be under it, so OSM's outline stands."""
    pc = _classes(buildings=[box(40, 40, 52, 47)], canopy=[box(38, 47, 54, 54)])
    assert _check(_way(box(40, 40, 52, 50)), pc).verdict == "ok"


def test_unclassified_raised_returns_are_not_ground():
    """Unclassified returns are nearly all raised (roof edges, walls): where they answer as often as the ground,
    the outline is not trimmed (review of D44: town-centre houses were halved on such strips)."""
    pc = _classes(buildings=[box(40, 40, 52, 46)], unclassified=[box(40, 46, 52, 50)])
    assert _check(_way(box(40, 40, 52, 50)), pc).verdict == "ok"


def test_two_blocks_joined_by_a_neck_are_not_one_outline():
    """A separate block 3 m beside the house, joined to it by a 2.5 m strip of building class: rejected, not drawn
    as one dumbbell outline (review of D44: town-centre 470803696). Joined by 1 m, the strip is smoothed away and
    the house is redrawn alone."""
    pc = _classes(buildings=[box(40, 40, 56, 50), box(59, 40, 63, 50), box(56, 40, 59, 42.5)])
    k = _check(_way(box(40, 42.5, 56, 52.5)), pc)
    assert k.verdict == "rejected" and k.why == "two blocks"
    pc = _classes(buildings=[box(40, 40, 56, 50), box(59, 40, 63, 50), box(56, 40, 59, 41)])
    k = _check(_way(box(40, 42.5, 56, 52.5)), pc)
    assert k.verdict == "redrawn" and k.outline.symmetric_difference(box(40, 40, 56, 50)).area < 3.0


def test_a_redraw_onto_a_road_is_rejected():
    pc = _classes(buildings=[box(40, 40, 52, 48)])
    road = box(30, 39, 60, 42)  # a service road's carriageway where the building class lies
    k = outlines.check(_way(box(40, 43, 52, 51)), [], pc, avoid=road)
    assert k.verdict == "rejected" and k.why == "on a road"
    assert outlines.check(_way(box(40, 43, 52, 51)), [], pc, avoid=box(30, 20, 60, 25)).verdict == "redrawn"
    lane = Way(9, {"highway": "service"}, [(30.0, 40.5), (60.0, 40.5)])
    assert outlines.carriageways([lane, _way(box(0, 0, 5, 5))], lambda w: 3.0).area == pytest.approx(90.0)


def test_two_redraws_that_would_overlap_are_both_rejected(monkeypatch):
    a, b = _way(box(40, 40, 50, 50), 1), _way(box(52, 40, 62, 50), 2)
    shared = box(45, 40, 57, 50)
    monkeypatch.setattr(outlines, "check", lambda w, near, pc, avoid=None, neighbours=None: outlines.Check(
        w.id, 100.0, 1.0, 20.0, "redrawn", shared, 5.0, 5.0))
    checks = outlines.check_all([a, b], _classes())
    assert {k.verdict for k in checks.values()} == {"rejected"} and {k.why for k in checks.values()} == {"clash"}


def test_ground_inside_an_outline_trims_it():
    """Ground (low returns) over the north strip: the outline is too big there."""
    pc = _classes(buildings=[box(40, 40, 52, 46)])
    k = _check(_way(box(40, 40, 52, 50)), pc)
    assert k.verdict == "redrawn"
    assert k.outline.symmetric_difference(box(40, 40, 52, 46)).area < 3.0 and k.added < 1.0


def test_a_missing_wing_is_added_but_not_a_separate_building():
    """The building class carries on into a wing OSM left out (The Highlands' south-east): it joins; a separate
    unmapped building 2 m away (ground between) does not."""
    main, wing, shed = box(40, 40, 56, 48), box(50, 36, 56, 40), box(58, 36, 62, 48)
    pc = _classes(buildings=[main, wing, shed])
    k = _check(_way(box(40, 42, 56, 50)), pc)
    assert k.verdict == "redrawn"
    assert k.outline.symmetric_difference(main.union(wing)).area < 6.0
    assert k.outline.bounds[2] < 57.0


def test_it_never_grows_into_another_outline():
    true, neighbour = box(40, 40, 52, 48), box(40, 33, 52, 39.5)
    pc = _classes(buildings=[true, box(40, 33, 52, 40)])  # the neighbour's roof joins this one's (no gap seen)
    k = _check(_way(box(40, 43, 52, 51)), pc, [_way(neighbour, 2)])
    assert k.verdict == "redrawn"
    assert k.outline.intersection(neighbour).area < 1e-6


def test_terraces_and_semis_keep_their_shared_walls():
    """Both halves of a semi drawn 6 m too deep (over the gardens): bad, but the building class cannot split them,
    so they stay."""
    pc = _classes(buildings=[box(30, 40, 46, 49)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 55), 2)
    k = _check(west, pc, [east])
    assert k.verdict == "shared-walls" and k.bad and k.outline is None
    checks = outlines.check_all([west, east], pc)
    assert {c.verdict for c in checks.values()} == {"shared-walls"}
    assert [w.coords for w in outlines.apply([west, east], checks)] == [west.coords, east.coords]


def test_a_semi_drawn_off_its_building_keeps_its_shared_walls_label():
    """Both halves of a semi drawn 3 m north of it: OSM's outlines stay either way, and they stay in #41's queue as
    shared walls; only a would-be redraw becomes an offset (review of D49)."""
    pc = _classes(buildings=[box(30, 40, 46, 49)])
    west, east = _way(box(30, 43, 38, 52), 1), _way(box(38, 43, 46, 52), 2)
    checks = outlines.check_all([west, east], pc)
    assert {c.verdict for c in checks.values()} == {"shared-walls"}


def test_a_street_drawn_off_its_houses_stays_in_line():
    """Review of D44 (ringles-cross): houses in a row drawn 2-3 m off their building class were redrawn one by one,
    those with enough open ground inside, and stood out of line with their neighbours. A shift puts each right and
    its neighbours want it too: all stay as OSM draws them, in line. Among neighbours that sit where they should
    (The Highlands), such an outline is redrawn onto its building."""
    houses = [box(20 + 12 * i, 40, 30 + 12 * i, 50) for i in range(4)]
    drawn = [_way(shapely.affinity.translate(h, 0, 3), i + 1) for i, h in enumerate(houses)]
    checks = outlines.check_all(drawn, _classes(buildings=houses))
    assert {k.verdict for k in checks.values()} == {"offset"} and all(k.bad and k.outline is None for k in checks.values())
    assert all(abs(k.shift[0]) <= 0.6 and k.shift[1] == pytest.approx(-3.0, abs=0.6) for k in checks.values())
    assert checks[1].as_dict()["shift_m"] == [round(checks[1].shift[0], 2), round(checks[1].shift[1], 2)]
    ws = [_way(houses[0], 1), _way(shapely.affinity.translate(houses[1], 0, 3), 2), _way(houses[2], 3)]
    checks = outlines.check_all(ws, _classes(buildings=houses[:3]))
    assert checks[2].verdict == "redrawn" and checks[1].verdict == checks[3].verdict == "ok"
    assert checks[2].outline.symmetric_difference(houses[1]).area < 3.0


def test_a_redraw_that_would_take_in_a_neighbour_is_rejected():
    """Twice the area of building class joined to a small outline: more likely an unmapped neighbour than this
    building, so OSM's outline stays."""
    pc = _classes(buildings=[box(40, 40, 48, 47), box(48, 40, 56, 47)])
    k = _check(_way(box(40, 42, 47, 50)), pc)
    assert k.verdict == "rejected" and k.outline is None


def test_outlines_past_the_raster_and_glasshouses_are_skipped():
    pc = _classes(buildings=[box(1, 40, 9, 48)])
    assert _check(_way(box(1, 43, 9, 51)), pc).verdict == "skipped"   # the window runs off the raster
    pc = _classes(buildings=[box(40, 40, 52, 48)])
    assert _check(_way(box(40, 43, 52, 51), kind="greenhouse"), pc).verdict == "skipped"


def test_redrawn_outlines_are_squared_to_the_old_ones_axes():
    """A building turned 30 degrees: the new outline's sides run along the old outline's, not the cells'."""
    true = shapely.affinity.rotate(box(40, 40, 56, 48), 30, origin=(48, 44))
    pc = _classes(buildings=[true])
    old = shapely.affinity.translate(true, 0, 3)
    k = _check(Way(1, {"building": "house"}, list(old.exterior.coords)), pc)
    assert k.verdict == "redrawn"
    assert len(k.outline.exterior.coords) == 5                          # a rectangle, not a staircase
    assert k.outline.symmetric_difference(true).area < 0.15 * true.area  # cells square to BNG, read turned
    d = np.diff(np.asarray(k.outline.exterior.coords), axis=0)
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
    assert np.all(np.minimum(np.abs(ang - 30), np.abs(ang - 30 + 90) % 90) < 1.5)


def test_load_refuses_a_stale_raster(tmp_path, monkeypatch):
    monkeypatch.delenv("VUCKFIELD_OFFLINE", raising=False)
    tool = _tool("point_classes")
    counts = tool.bin_points(np.array([10.25]), np.array([10.25]), np.array([6]), 0, 0, 20, 20)
    tool.write(counts, 0.0, 20.0, tmp_path / sources.POINT_CLASSES_FILE)
    assert outlines.load(tmp_path, (1, 1, 19, 19)) is not None
    with pytest.raises(ValueError, match="point_classes.py"):  # the region grew past its raster: remake it
        outlines.load(tmp_path, (1, 1, 25, 19))


def test_missing_point_classes_are_said_and_fail_offline(tmp_path, monkeypatch, capsys):
    """Review of D44: a missing raster was silent (the build carried on with OSM's outlines, the manifest said only
    "point_cloud": false), so a new region's first build and Unreal check saw outlines that changed later."""
    monkeypatch.delenv("VUCKFIELD_OFFLINE", raising=False)
    assert outlines.load(tmp_path / "nowhere") is None
    assert "WARNING: no point classes for nowhere" in capsys.readouterr().err
    monkeypatch.setenv("VUCKFIELD_OFFLINE", "1")  # CI: the seed must carry them
    with pytest.raises(FileNotFoundError, match="publish_source_data.py"):
        outlines.load(tmp_path / "nowhere")


def test_point_classes_bins_points_by_class(tmp_path):
    tool = _tool("point_classes")
    x = np.array([0.1, 0.4, 0.6, 5.2, 5.3, 5.4, 9.9, 10.0, 3.0])
    y = np.array([9.9, 9.6, 9.9, 0.2, 0.3, 0.1, 5.0, 5.0, 5.0])
    cls = np.array([6, 6, 2, 3, 4, 5, 6, 6, 1])  # x = 10.0 is past the edge
    counts = tool.bin_points(x, y, cls, 0, 0, 10, 10)
    assert counts.shape == (4, 20, 20) and counts.dtype == np.uint8
    assert counts[0, 0, 0] == 2 and counts[1, 0, 1] == 1                # north-west corner: two building, one ground
    assert counts[1, 19, 10] == 2 and counts[2, 19, 10] == 1            # low and medium vegetation are low
    assert counts[0, 10, 19] == 1 and counts[3, 10, 6] == 1 and counts.sum() == 8
    assert tool.bin_points(np.array([3.0]), np.array([5.0]), np.array([7]), 0, 0, 10, 10).sum() == 0  # noise
    many = tool.bin_points(np.full(300, 1.0), np.full(300, 1.0), np.full(300, 6), 0, 0, 10, 10)
    assert many[0].max() == 255                                         # counts stop at 255
    out = tmp_path / sources.POINT_CLASSES_FILE
    tool.write(counts, 0.0, 10.0, out)
    pc = outlines.PointClasses.from_geotiff(out)
    assert pc.bounds == (0.0, 0.0, 10.0, 10.0) and pc.res == 0.5
    assert pc.at(0.3, 9.7) == outlines.BUILDING


def _need_classes(rid):
    """CI's seed carries the point classes (D44): there a missing raster is a stale seed, not a reason to skip."""
    if not (Region.load(rid).cache_dir / sources.POINT_CLASSES_FILE).exists():
        msg = f"{rid}: no point classes (python tools/point_classes.py, with laspy[lazrs])"
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            pytest.fail(msg + "; refresh the CI seed: python tools/publish_source_data.py")
        pytest.skip(msg)


HIGHLANDS = 416462289


@regions.needs("nursery-lane")
def test_the_highlands_is_drawn_from_the_point_cloud():
    """#18 (owner, 2026-12-07): OSM's outline runs 2-8 m north over the pub's garden (ground and shrubs in the point
    cloud) and misses its south-east wing; the build draws it from the point cloud, and it stays the landmark."""
    _need_classes("nursery-lane")
    m = regions.manifest("nursery-lane")
    (k,) = [k for k in m["outlines"]["redrawn"] if k["osm_way_id"] == HIGHLANDS]
    assert 500 <= k["new_area_m2"] <= 600 and k["removed_m2"] >= 100 and k["added_m2"] >= 150
    (lm,) = [lm for lm in m["landmarks"] if lm["id"] == "the-highlands"]
    assert lm["osm_way_ids"] == [HIGHLANDS]
    region_buildings = _tool("roof_report").region_buildings
    pub = {w.id: w for w in region_buildings("nursery-lane")[3]}[HIGHLANDS].polygon()
    osm = {w.id: w for w in region_buildings("nursery-lane", redraw=False)[3]}[HIGHLANDS].polygon()
    removed, added = osm.difference(pub), pub.difference(osm)
    assert removed.centroid.y > pub.centroid.y + 3                  # the garden strip to the north
    assert added.centroid.x > osm.centroid.x and added.centroid.y < osm.centroid.y  # the south-east wing
    assert pub.intersection(osm).area >= 0.6 * osm.area


EVERY = sorted(p.stem for p in (Path(__file__).resolve().parents[2] / "regions").glob("*.json"))


@regions.needs(*EVERY)
def test_few_outlines_are_redrawn_and_none_overlaps_or_meets_another():
    """Conservative (D44): about 1 % of the outlines are redrawn, in every region (a new region needs its point
    classes); no redrawn outline overlaps another building or comes within 0.3 m of one (shared walls are left)."""
    region_buildings = _tool("roof_report").region_buildings
    redrawn = total = 0
    for rid in EVERY:
        _need_classes(rid)
        o = regions.manifest(rid)["outlines"]
        assert o["point_cloud"], rid
        total += sum(o["verdicts"].values())
        redrawn += len(o["redrawn"])
        assert o["verdicts"].get("redrawn", 0) == len(o["redrawn"])
        ids = {k["osm_way_id"] for k in o["redrawn"]}
        polys = {w.id: w.polygon() for w in region_buildings(rid)[3]}
        tree_ids = list(polys)
        tree = shapely.STRtree([polys[i] for i in tree_ids])
        for wid in ids:
            for j in tree.query(polys[wid].buffer(0.3)):
                if tree_ids[j] != wid:
                    assert polys[wid].distance(polys[tree_ids[j]]) >= 0.3 - 1e-6, (rid, wid, tree_ids[j])
    assert 30 <= redrawn <= 0.03 * total


@regions.needs("ringles-cross")
def test_the_ringles_cross_estate_stays_in_line():
    """Review of D44: on this estate D44 redrew 9 houses 1.3-3.2 m south onto the point cloud while 8 neighbours, offset
    alike, stayed: a stepped street. Now none is redrawn; the 9 are offsets, about 2.5 m south (D49, #43)."""
    _need_classes("ringles-cross")
    o = regions.manifest("ringles-cross")["outlines"]
    estate = range(461011479, 461011515)
    assert not [k["osm_way_id"] for k in o["redrawn"] if k["osm_way_id"] in estate]
    offset = {k["osm_way_id"]: k["shift_m"] for k in o["left"] if k["verdict"] == "offset"}
    nine = (461011479, 461011490, 461011496, 461011497, 461011502, 461011504, 461011506, 461011512, 461011514)
    assert set(nine) <= set(offset)
    assert all(-3.0 <= offset[i][1] <= -2.0 and abs(offset[i][0]) <= 0.6 for i in nine)
