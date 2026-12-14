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


def test_an_outline_standing_in_a_larger_building_is_rejected_as_running_on():
    """#59 (D59.2): a house drawn partly over a long shed the point cloud saw (Sawmill Close on the old sawmill's
    sheds): open ground deep inside it, and the building class beside it running on past the window. Rejected with
    outlines.RUNS_ON (roofs.fit_roof's `replaced`). A shed that ends within the window is not that."""
    house = _way(box(44, 56, 52, 63))
    k = _check(house, _classes(buildings=[box(20, 40, 80, 59)]))
    assert (k.verdict, k.why) == ("rejected", outlines.RUNS_ON) and k.outline is None
    assert k.seen >= outlines.SEEN_SHARE and k.open_deep >= outlines.EVIDENCE_M2
    k = _check(house, _classes(buildings=[box(42, 47, 54, 59)]))
    assert k.why != outlines.RUNS_ON and k.verdict != "not-seen"
    checks = {wid: outlines.Check(wid, 56.0, 0.6, 12.0, verdict, why=why) for wid, verdict, why in (
        (1, "rejected", outlines.RUNS_ON), (2, "rejected", "checks"), (3, "shared-walls", "group: " + outlines.RUNS_ON),
        (4, "ok", ""), (5, "not-seen", ""), (6, "rejected", "two blocks"))}
    assert outlines.runs_on(checks) == {1}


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


def test_semis_drawn_too_deep_are_trimmed_together_and_keep_their_shared_wall():
    """#41: both halves of a semi drawn 6 m too deep (over the gardens). Alone, neither may be redrawn: the building
    class cannot split them. Judged together they are trimmed to the building, their shared wall where OSM draws it."""
    pc = _classes(buildings=[box(30, 40, 46, 49)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 55), 2)
    k = _check(west, pc, [east])
    assert k.verdict == "shared-walls" and k.bad and k.outline is None  # on its own
    checks = outlines.check_all([west, east], pc)
    assert {c.verdict for c in checks.values()} == {"redrawn"}
    w, e = checks[1].outline, checks[2].outline
    assert w.symmetric_difference(box(30, 40, 38, 49)).area < 2.0 and e.symmetric_difference(box(38, 40, 46, 49)).area < 2.0
    assert w.bounds[2] == 38.0 and e.bounds[0] == 38.0 and w.intersection(e).area == 0.0  # the wall: exactly OSM's
    assert w.boundary.intersection(e.boundary).length == pytest.approx(9.0, abs=0.5)


def test_a_part_added_along_two_houses_is_cut_on_their_shared_wall():
    """The building class runs on 6 m past both halves of a semi (a rear extension the width of both): the part is
    cut where their shared wall runs on, and each half takes its own."""
    pc = _classes(buildings=[box(30, 34, 46, 49)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 55), 2)
    checks = outlines.check_all([west, east], pc)
    assert {c.verdict for c in checks.values()} == {"redrawn"}
    w, e = checks[1].outline, checks[2].outline
    assert w.symmetric_difference(box(30, 34, 38, 49)).area < 3.0 and e.symmetric_difference(box(38, 34, 46, 49)).area < 3.0
    assert w.bounds[2] == 38.0 and e.bounds[0] == 38.0 and w.intersection(e).area < 1e-9
    assert w.boundary.intersection(e.boundary).length == pytest.approx(15.0, abs=0.5)


def test_a_house_the_point_cloud_does_not_show_wrong_is_trimmed_with_its_row_but_never_grown():
    """A semi's west half drawn 6 m too deep, its east half right but for an unmapped extension behind it. Judged
    together, the west half is trimmed; the east half keeps its outline, extension and all left out (D44 grows no
    outline it does not show wrong)."""
    pc = _classes(buildings=[box(30, 40, 46, 49), box(40, 49, 46, 53)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 49), 2)
    assert _check(east, pc, [west]).verdict == "ok"
    checks = outlines.check_all([west, east], pc)
    assert checks[1].verdict == "redrawn" and checks[1].outline.symmetric_difference(box(30, 40, 38, 49)).area < 2.0
    assert checks[2].outline is None or checks[2].outline.difference(east.polygon()).area < 1e-6


def test_an_extension_behind_both_halves_is_not_given_to_the_one_shown_wrong():
    """Review of #41: the building class runs on behind both halves of a semi; only the west half is shown wrong.
    The east half is never grown, so the west half's piece would step out past its side: neither takes it."""
    pc = _classes(buildings=[box(30, 34, 46, 49)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 49), 2)
    checks = outlines.check_all([west, east], pc)
    assert checks[1].verdict == "redrawn" and checks[2].verdict == "ok" and checks[2].outline is None
    assert checks[1].outline.symmetric_difference(box(30, 40, 38, 49)).area < 2.0


def test_a_wrong_outline_touching_only_outlines_the_point_cloud_does_not_judge_stays():
    # (open ground across its middle, roof at both ends: no one side's trim puts it right, #41)
    pc = _classes(buildings=[box(30, 40, 38, 49), box(30, 54, 38, 55)], unseen=[box(37, 38, 60, 60)])
    west, east = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 55), 2)
    checks = outlines.check_all([west, east], pc)
    assert checks[2].verdict == "not-seen"
    assert checks[1].verdict == "shared-walls" and checks[1].why == "touches only unjudged outlines"


def test_outlines_meeting_at_a_corner_stay():
    pc = _classes(buildings=[box(30, 40, 38, 49), box(38, 49, 46, 58), box(30, 54, 38, 55)])  # (no trim puts 1 right)
    west, east = _way(box(30, 40, 38, 49 + 6), 1), _way(box(38, 55, 46, 58 + 6), 2)
    checks = outlines.check_all([west, east], pc)
    assert checks[1].verdict == "shared-walls" and checks[1].why == "group: members meet at a corner"


def test_a_group_member_that_clashes_with_another_redraw_sends_the_group_back(monkeypatch):
    """No real group clashes today, so one is forced: the group's redraw of 1 runs into 3's redraw. Both go back:
    1 to `shared-walls` (why: group: clash), its ok neighbour 2 to `ok`, and 3 is rejected (why: clash)."""
    pc = _classes(buildings=[box(30, 40, 46, 47), box(60, 40, 72, 48), box(30, 54, 38, 55)])  # (no trim puts 1 right)
    west, east, other = _way(box(30, 40, 38, 55), 1), _way(box(38, 40, 46, 48), 2), _way(box(60, 43, 72, 51), 3)
    assert outlines.check_all([west, east, other], pc)[3].verdict == "redrawn"
    group = outlines._group

    def into_3(members, *args, **kwargs):
        out = group(members, *args, **kwargs)
        k = out[1]
        out[1] = outlines.Check(k.way_id, k.area, k.seen, k.open_deep, "redrawn", box(30, 40, 65, 47), 1.0, 1.0)
        return out

    monkeypatch.setattr(outlines, "_group", into_3)
    checks = outlines.check_all([west, east, other], pc)
    assert (checks[1].verdict, checks[1].why, checks[1].outline) == ("shared-walls", "group: clash", None)
    assert checks[2].verdict == "ok" and checks[2].outline is None
    assert (checks[3].verdict, checks[3].why) == ("rejected", "clash")


def test_a_semi_drawn_off_its_building_moves_with_its_street():
    """Both halves of a semi drawn 3 m north of it. Alone, they are redrawn onto it together; in a street of semis
    drawn alike, all are offsets, left in line as OSM draws them (D49), for the alignment (#43)."""
    pc = _classes(buildings=[box(30, 40, 46, 49)])
    west, east = _way(box(30, 43, 38, 52), 1), _way(box(38, 43, 46, 52), 2)
    checks = outlines.check_all([west, east], pc)
    assert {c.verdict for c in checks.values()} == {"redrawn"}
    assert checks[1].outline.symmetric_difference(box(30, 40, 38, 49)).area < 3.0
    assert checks[1].outline.bounds[2] == checks[2].outline.bounds[0] == 38.0
    semis = [box(16 + 22 * i, 40, 32 + 22 * i, 49) for i in range(3)]
    halves = [h for s in semis for h in (box(s.bounds[0], 43, s.bounds[0] + 8, 52), box(s.bounds[0] + 8, 43, s.bounds[2], 52))]
    checks = outlines.check_all([_way(h, i + 1) for i, h in enumerate(halves)], _classes(buildings=semis))
    assert {k.verdict for k in checks.values()} == {"offset"}
    assert all(abs(k.shift[0]) <= 0.6 and k.shift[1] == pytest.approx(-3.0, abs=0.6) for k in checks.values())


def test_both_halves_of_a_semi_left_offset_are_sampled_at_its_shift():
    """Review of #52: in a street of semis drawn 2.5 m off their buildings, each wide half is shown wrong and the
    narrow half (under the evidence) is not; the semi is judged as one and left offset. The narrow half stays ok but
    carries the semi's shift, so the two halves' roofs are sampled alike (outlines.offset_shifts)."""
    semis = [box(16 + 22 * i, 40, 32 + 22 * i, 49) for i in range(3)]
    halves = [h for s in semis for h in (box(s.bounds[0], 42.5, s.bounds[0] + 10, 51.5),
                                         box(s.bounds[0] + 10, 42.5, s.bounds[2], 51.5))]
    checks = outlines.check_all([_way(h, i + 1) for i, h in enumerate(halves)], _classes(buildings=semis))
    assert [checks[i].verdict for i in range(1, 7)] == ["offset", "ok"] * 3
    shifts = outlines.offset_shifts(checks)
    assert sorted(shifts) == list(range(1, 7)) and len(set(shifts.values())) == 1
    assert shifts[2] == pytest.approx((0.0, -2.5), abs=0.3)
    assert outlines.offset_shifts({7: outlines.Check(7, 50.0, 1.0, 0.0, "ok")}) == {}  # an ok outline alone: none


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


E0, N0 = 547900.0, 121300.0  # a real origin (BNG): coordinates there carry the rounding the build's do


def _real(pc, *geoms, turn=23.0):
    """`pc` and `geoms` turned by `turn` degrees about the square's middle (the classes are built from geoms turned
    alike) and moved to the real origin E0, N0."""
    pc.west, pc.north = pc.west + E0, pc.north + N0
    return [shapely.affinity.translate(shapely.affinity.rotate(g, turn, origin=(50, 50)), E0, N0) for g in geoms]


def _turned(*geoms, turn=23.0):
    return [shapely.affinity.rotate(g, turn, origin=(50, 50)) for g in geoms]


def test_an_outline_left_for_its_shared_wall_is_trimmed_on_its_open_side():
    """#41: the west half of a semi drawn 6 m too deep, over its garden; the east half not seen (D59 leaves the west
    half: it touches only an outline the point cloud does not judge). Its open side is moved in, its other sides and
    its shared wall kept exactly where OSM draws them: turned, at a real origin."""
    west, east, true = box(30, 40, 38, 55), box(38, 40, 46, 55), box(30, 40, 38, 49)
    pc = _classes(buildings=_turned(true), unseen=_turned(box(37, 38, 60, 60)))
    west, east, true = _real(pc, west, east, true)
    checks = outlines.check_all([_way(west, 1), _way(east, 2)], pc)
    k = checks[1]
    assert (k.verdict, k.why) == ("redrawn", outlines.TRIMMED) and checks[2].verdict == "not-seen"
    assert 8.5 * 8 <= k.outline.area <= 9.5 * 8 and k.outline.difference(west).area < 1e-6  # to its roof's edge
    assert k.removed == pytest.approx(west.area - k.outline.area, abs=1e-6) and k.added == 0.0
    assert k.outline.symmetric_difference(true).area <= 0.5 * 8
    new = set(k.outline.exterior.coords)
    kept = [p for p in west.exterior.coords if shapely.Point(p).distance(true) < 1.0]
    assert len(set(kept)) == 2 and set(kept) <= new  # OSM's corners on the far side, exactly (BNG, no rounding)
    wall = k.outline.boundary.intersection(east.buffer(1e-6))
    assert 8.5 <= wall.length <= 9.5 and wall.difference(west.boundary.buffer(1e-6)).length < 1e-6
    (way,) = outlines.apply([_way(west, 1)], {1: k})
    assert way.polygon().equals(k.outline)


def test_a_trim_is_refused_where_an_offset_explains_the_open_ground():
    """#41: a house drawn 5 m north of its building has open ground along one side, as one drawn 5 m too deep does; a
    shift putting it right, clear of the other outlines, says it is offset (left for the alignment, #43), not too big.
    Where every such shift runs into another outline, its neighbours decide (D49's vote): offset alike, so is it, even
    when drawn so far off that the point cloud does not see them where drawn (town-centre's Oaklea Way)."""
    building = box(40, 40, 52, 52)
    pc = _classes(buildings=[building])
    off, deep = box(40, 45, 52, 57), box(40, 40, 52, 57)
    assert outlines._trim(off, [], [], pc) == (None, "offset")
    # drawn 5.75 m off: a shift of D49's 3 m leaves it wrong, one of 5.5 m puts it right (a trim of 5.5 m would too)
    assert outlines._trim(box(40, 45.75, 52, 57.75), [], [], pc) == (None, "offset")
    new, note = outlines._trim(deep, [], [], pc)
    assert note == "trimmed" and new.difference(building).area <= 0.5 * 12 and building.difference(new).area < 1e-6
    # a row: every shift putting the house right runs into the shed drawn south of it, which the point cloud does
    # not see (only its north edge is on the building class)
    row = box(16, 40, 76, 52)
    pc = _classes(buildings=[row])
    shed = box(16, 33, 76, 42.5)
    for gap in (5.0, 9.0):  # the neighbours drawn as far off (seen where drawn), or further (not seen there)
        sides = [box(16, 40 + gap, 40, 52 + gap), box(52, 40 + gap, 76, 52 + gap)]
        assert outlines._trim(off, [shed] + sides, [shed] + sides, pc) == (None, "offset"), gap
    sides = [box(16, 40, 40, 52), box(52, 40, 76, 52)]  # the neighbours where they stand: no vote for the shift
    assert outlines._trim(off, [shed] + sides, [shed] + sides, pc)[1] != "offset"


def test_an_offset_is_moved_in_the_outlines_own_frame():
    """Review of D41.2 (R1): the shifts that put an outline right are found on cells square to it, then turned back to
    BNG to be tested against the other outlines. Turned 23 degrees at a real origin: a house drawn 5 m off its
    building, a neighbour drawn 0.5 m beside where it stands (one the point cloud does not show: no vote, and no
    building class for the house to be shifted onto). Moved onto its building it stands clear of the neighbour:
    offset. Turned back the wrong way (46 degrees off), every such shift would run into the neighbour."""
    building, house, neighbour = box(40, 40, 52, 49), box(40, 45, 52, 54), box(27.5, 40, 39.5, 49)
    pc = _classes(buildings=_turned(building))
    building, house, neighbour = _real(pc, building, house, neighbour)
    assert outlines._trim(house, [neighbour], [neighbour], pc) == (None, "offset")


def test_the_vote_counts_the_neighbours_seen_where_drawn_or_moved_and_half_is_enough():
    """Review of D41.2 (R8, R9): D49's vote, where every shift putting a house right runs into another outline (the
    shed south of it). Of two neighbours, one drawn off alike and one where it stands, half want the shift: offset.
    Three garages north of the house, seen where drawn and on open ground moved by it, vote against it too: two of
    five want it, and the house is not left offset (a trim is then judged as for any other outline)."""
    garages = [box(18 + 14 * i, 60, 28 + 14 * i, 64) for i in range(3)]
    pc = _classes(buildings=[box(16, 40, 76, 52), *garages])
    off, shed = box(40, 45, 52, 57), box(16, 33, 76, 42.5)  # the shed is not seen: 26 % of it on the building class
    alike, there = box(16, 45, 39.5, 57), box(52.5, 40, 76, 52)
    assert outlines._trim(off, [shed, alike, there], [shed, alike, there], pc) == (None, "offset")
    sides = [alike, box(52.5, 45, 76, 57)]  # both drawn off alike
    assert outlines._trim(off, [shed] + sides, [shed] + sides, pc) == (None, "offset")
    assert outlines._trim(off, [shed] + sides + garages, [shed] + sides + garages, pc)[1] != "offset"


def test_a_trim_moves_whichever_side_is_open():
    """Review of D41.2 (R19): any of the four sides may be the one moved, the first and second of the outline's frame
    too (its ends). Turned at a real origin, a house drawn 5 m too long at either end is trimmed there to its roof."""
    for drawn in (box(35, 40, 52, 49), box(40, 40, 57, 49)):
        building, house = box(40, 40, 52, 49), drawn
        pc = _classes(buildings=_turned(building))
        building, house = _real(pc, building, house)
        new, note = outlines._trim(house, [], [], pc)
        assert note == "trimmed" and building.difference(new).area < 1e-6, drawn.bounds
        assert new.difference(building).area <= 0.5 * 9, drawn.bounds


def test_a_trim_keeps_a_side_sharing_even_a_short_wall():
    """Review of D41.2 (R7): a neighbour sharing 1.5 m of the side open ground would move (its corner against the
    house's) holds that side where OSM draws it; 0.5 m off, it does not."""
    house = box(40, 40, 52, 55)
    for gap, want in ((0.0, "no trim"), (0.5, "trimmed")):
        neighbour = box(50.5, 55 + gap, 60, 62)
        pc = _classes(buildings=[box(40, 40, 52, 49), neighbour])
        assert outlines._trim(house, [neighbour], [neighbour], pc)[1] == want, gap


def test_a_trim_never_moves_a_shared_wall_but_may_shorten_one():
    """#41: open ground along the side a house shares with its neighbour says nothing about which of them OSM drew
    wrong: that side stays. A wall shared across the side moved in is shortened, as D59 shortens one."""
    pc = _classes(buildings=[box(40, 40, 47, 52)])
    house = box(40, 40, 52, 52)
    assert outlines._trim(house, [box(52, 40, 60, 52)], [], pc) == (None, "no trim")
    new, note = outlines._trim(house, [box(52.5, 40, 60.5, 52)], [], pc)  # 0.5 m apart: no shared wall
    assert note == "trimmed" and 47.0 <= new.bounds[2] <= 47.5 and new.bounds[0] == 40.0
    pc = _classes(buildings=[box(40, 40, 52, 49), box(28, 40, 40, 52)])
    neighbour = box(28, 40, 40, 52)
    new, note = outlines._trim(box(40, 40, 52, 55), [neighbour], [neighbour], pc)
    assert note == "trimmed" and 49.0 <= new.bounds[3] <= 49.5
    assert new.boundary.intersection(neighbour.buffer(1e-6)).length == pytest.approx(new.bounds[3] - 40.0)


def test_a_trim_never_steps_a_house_out_of_line_with_its_neighbour():
    """Review of D41.2 (town-centre 441743636, Paws N Claws): the house it touches is drawn over the same open ground
    in line with it (under D44's evidence, so left alone): trimmed alone it would stand 1.5 m out of line (D49). Where
    the neighbour's part of that band is roof, it stands deeper, and the house is trimmed."""
    house, neighbour = box(40, 40, 52, 55), box(52, 40, 60, 55)
    pc = _classes(buildings=[box(40, 40, 60, 49)])
    assert outlines._trim(house, [neighbour], [neighbour], pc) == (None, "no trim")
    pc = _classes(buildings=[box(40, 40, 52, 49), box(52, 40, 60, 55)])
    new, note = outlines._trim(house, [neighbour], [neighbour], pc)
    assert note == "trimmed" and 49.0 <= new.bounds[3] <= 49.5


def test_a_trim_cuts_off_only_open_ground():
    """#41: what a trim cuts off is open ground: not roof (at most OK_REMOVED_BUILDING of it BUILDING), and not a
    strip only the canopy answered over (a roof could be under it, as D44 keeps)."""
    house = box(40, 40, 52, 55)
    assert outlines._trim(house, [], [], _classes(buildings=[box(40, 40, 52, 49)]))[1] == "trimmed"
    assert outlines._trim(house, [], [], _classes(buildings=[box(40, 40, 52, 49)], canopy=[box(38, 49, 54, 57)])
                          ) == (None, "no trim")
    assert outlines._trim(house, [], [], _classes(buildings=[box(40, 40, 52, 49), box(40, 54, 52, 55)])
                          ) == (None, "no trim")
    # a wing a third of the strip's width: the strip is 2/3 open ground, but a third of it is roof
    assert outlines._trim(house, [], [], _classes(buildings=[box(40, 40, 52, 49), box(40, 49, 44, 55)])
                          ) == (None, "no trim")


def test_what_a_trim_leaves_is_right_by_itself_one_block_and_at_least_half():
    """#41: what is left must pass D44's test on its own evidence (10 % of its own area, not of the outline it was):
    12 m^2 of open ground deep inside it stays wrong. It is one block (a U's foot cut off leaves two arms), and at least
    half the outline."""
    house = box(40, 40, 52, 55)
    hole = box(44, 42, 48, 45.5)  # ~14 m^2 OPEN: under the outline's evidence (18), over the trimmed one's
    pc = _classes(buildings=[box(40, 40, 52, 49).difference(hole)])
    assert outlines._trim(house, [], [], pc) == (None, "no trim")
    arm, stub = box(40, 44, 50, 60), box(51, 44, 52, 49)  # a U on open ground at its foot; the short arm 5 m^2
    u = shapely.union_all([arm, stub, box(40, 40, 52, 44)])
    north = box(40, 60.4, 50, 70)  # 0.4 m past the long arm: every shift putting the U right runs into it
    assert outlines._trim(u, [north], [], _classes(buildings=[arm, stub])) == (None, "no trim")
    assert outlines._trim(box(40, 40, 52, 50), [], [], _classes(buildings=[box(40, 40, 52, 43.5)])) == (None, "no trim")
    assert outlines._trim(box(40, 40, 52, 50), [], [], _classes(buildings=[box(40, 40, 52, 45)]))[1] == "trimmed"


def test_of_two_sides_that_could_be_moved_the_one_cutting_off_least_is():
    """#41: open ground along the north (2 m) and the west (2 m) of a house; either trim leaves it right by D44's
    test. The north side cuts off 24 m^2, the west 28: the north side moves."""
    new, note = outlines._trim(box(40, 40, 52, 54), [], [], _classes(buildings=[box(42, 40, 52, 52)]))
    assert note == "trimmed" and new.bounds == (40.0, 40.0, 52.0, 52.0)


def test_a_trim_is_refused_where_what_is_left_stands_on_a_neighbours_roof():
    """#41 (town-centre 488343698, Ashgrove): the building class under what a trim keeps runs on, across the gap
    between them, from a neighbour's roof seen past that neighbour's outline. Nothing then says where the house
    stands. With open ground in the gap, the house is trimmed to its own roof."""
    neighbour, house = box(30, 30, 42, 38.4), box(30, 40, 42, 51)
    pc = _classes(buildings=[box(30, 30, 42, 46)])
    assert outlines._trim(house, [neighbour], [neighbour], pc) == (None, "a neighbour's roof")
    pc = _classes(buildings=[neighbour, box(30, 40, 42, 46)])
    new, note = outlines._trim(house, [neighbour], [neighbour], pc)
    assert note == "trimmed" and 46.0 <= new.bounds[3] <= 46.5
    # in a row (town-centre 548750613): the class runs on through the house it shares a wall with, and on into the
    # next; through another outline, that is no neighbour's roof seen past its outline
    row, next_door = box(42, 40, 48, 51), box(49, 40, 54, 51)
    pc = _classes(buildings=[box(30, 40, 42, 46), box(42, 40, 54, 51)])
    new, note = outlines._trim(house, [row, next_door], [row, next_door], pc)
    assert note == "trimmed" and 46.0 <= new.bounds[3] <= 46.5


def test_only_outlines_left_as_osm_draws_them_are_offered_a_trim(monkeypatch):
    """#41: shared walls and rejected redraws are offered a trim, judged against the other outlines as drawn (a redraw
    in place of its OSM outline); not one standing in a larger building (RUNS_ON: D59.2 gives it the default roof),
    nor an outline ok, offset, not seen, or redrawn."""
    ways = [_way(box(10 + 14 * i, 40, 20 + 14 * i, 50), i + 1) for i in range(7)]
    redrawn = box(94, 40, 103, 49)  # way 7's, beside way 6
    verdicts = {1: ("rejected", "checks", None), 2: ("rejected", outlines.RUNS_ON, None), 3: ("ok", "", None),
                4: ("offset", "", None), 5: ("not-seen", "", None), 6: ("shared-walls", "", None),
                7: ("redrawn", "", redrawn)}
    monkeypatch.setattr(outlines, "check", lambda w, near, pc, avoid=None, neighbours=None: outlines.Check(
        w.id, 100.0, 0.7, 20.0, verdicts[w.id][0], verdicts[w.id][2], why=verdicts[w.id][1]))
    offered = {}

    def trim(poly, others, neighbours, pc):
        offered[round(poly.centroid.x)] = others
        return poly.buffer(-0.5, join_style="mitre"), "trimmed"

    monkeypatch.setattr(outlines, "_trim", trim)
    checks = outlines.check_all(ways, _classes())
    assert sorted(offered) == [15, 85]  # ways 1 and 6 (shared walls touching nothing: left alone, D59)
    assert any(o.equals(redrawn) for o in offered[85]) and not any(o.equals(ways[6].polygon()) for o in offered[85])
    for wid in (1, 6):
        k = checks[wid]
        assert (k.verdict, k.why, k.added) == ("redrawn", outlines.TRIMMED, 0.0)
        assert k.outline.equals(ways[wid - 1].polygon().buffer(-0.5, join_style="mitre"))
        assert k.removed == pytest.approx(100.0 - 81.0)
    assert (checks[2].verdict, checks[2].why) == ("rejected", outlines.RUNS_ON) and outlines.runs_on(checks) == {2}
    assert [checks[i].verdict for i in (3, 4, 5, 7)] == ["ok", "offset", "not-seen", "redrawn"]
    assert checks[7].outline.equals(redrawn) and checks[6].why == outlines.TRIMMED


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


def test_point_tops_keep_the_highest_see_through_return(tmp_path):
    """#59: per 0.5 m cell, the highest return of a pulse that came back more than once, in cm above the DTM (a
    scaffold's rails over a deck); a single return (a roof, a parapet) or one under the DTM leaves a cell at 0."""
    tool = _tool("point_classes")
    x = np.array([1.1, 1.2, 1.3, 1.4, 5.2, 5.3, 9.9, 10.0, 7.0])
    y = np.array([8.9, 8.8, 8.7, 8.6, 0.2, 0.3, 5.0, 5.0, 3.0])
    h = np.array([3.0, 4.054, 2.0, 9.0, -0.3, 1.0, 2.5, 2.5, 0.004])
    returns = np.array([2, 3, 2, 1, 2, 1, 2, 2, 4])  # 9.0 and 1.0 are single returns; x = 10.0 is past the edge
    tops = tool.bin_tops(x, y, h, returns, 0, 0, 10, 10)
    assert tops.shape == (20, 20) and tops.dtype == np.uint16
    assert tops[2, 2] == 405                       # the highest of three, not the single return over them
    assert tops[19, 10] == 0                       # under the DTM, and a single return
    assert tops[10, 19] == 250 and tops[14, 14] == 1  # 4 mm over the DTM is 1 cm, not "none"
    assert (tops > 0).sum() == 3
    tool.bin_tops(np.array([1.2, 1.2]), np.array([8.8, 8.8]), np.array([5.0, 1.0]), np.array([2, 2]), 0, 0, 10, 10,
                  out=tops)                        # a later chunk raises a cell ...
    tool.bin_tops(np.array([9.9]), np.array([5.0]), np.array([1.0]), np.array([2]), 0, 0, 10, 10, out=tops)
    assert tops[2, 2] == 500 and tops[10, 19] == 250  # ... and never lowers one
    out = tmp_path / sources.POINT_TOPS_FILE
    tool.write_tops(tops, 0.0, 10.0, out)
    pt = outlines.PointTops.from_geotiff(out)
    assert pt.bounds == (0.0, 0.0, 10.0, 10.0) and pt.res == 0.5
    assert pt.at(1.2, 8.8) == pytest.approx(5.0) and pt.at(3.0, 3.0) == 0.0 and pt.at(-1.0, 5.0) == 0.0
    assert pt.at(9.9, 5.0) == pytest.approx(2.5) and pt.at(5.0, 9.9) == 0.0  # rows north to south, columns east
    e, n = pt.cells(box(1.0, 1.0, 2.0, 3.0))       # the cells whose centre lies inside
    assert sorted(set(e.tolist())) == [1.25, 1.75] and sorted(set(n.tolist())) == [1.25, 1.75, 2.25, 2.75]
    assert len(e) == 8
    e, n = pt.cells(box(1.1, 1.1, 1.9, 2.9))       # off the grid's lines: the same cells
    assert len(e) == 8 and sorted(set(e.tolist())) == [1.25, 1.75]


def test_point_classes_make_writes_its_three_rasters_from_every_chunk(tmp_path, monkeypatch):
    """#59: make() reads a point cloud chunk by chunk into the rasters; a top is a return of a pulse with more than one
    return (its number of returns, not the return's own number), over the region's DTM. #158: and the vegetation's
    tops, any return classed 3, 4 or 5, single or not."""
    from types import SimpleNamespace

    from vuckfield.terrain import Terrain
    laspy = pytest.importorskip("laspy")
    tool = _tool("point_classes")
    monkeypatch.setattr(tool, "CHUNK", 2)  # five points, three chunks
    header = laspy.LasHeader(point_format=1, version="1.2")
    header.scales, header.offsets = np.array([0.01, 0.01, 0.01]), np.array([0.0, 0.0, 0.0])
    las = laspy.LasData(header)
    las.x = np.array([1000.25, 1000.25, 1003.25, 1005.75, 1007.25])
    las.y = np.array([2000.25, 2000.25, 2001.25, 2002.75, 2004.25])
    las.z = np.array([13.0, 11.0, 12.0, 14.5, 11.2])
    las.classification = np.array([6, 2, 1, 5, 3], np.uint8)
    las.return_number = np.array([1, 2, 1, 3, 1], np.uint8)  # the first of two; its last; a single; the last of three;
    las.number_of_returns = np.array([2, 2, 1, 3, 1], np.uint8)  # a single (a low shrub's top)
    path = tmp_path / "t.las"
    las.write(path)
    region = SimpleNamespace(min_e=1000.0, min_n=2000.0, max_e=1010.0, max_n=2010.0)
    dtm = Terrain(np.full((200, 200), 10.0), 900.0, 2100.0, 1.0)
    out, tops_out = tmp_path / sources.POINT_CLASSES_FILE, tmp_path / sources.POINT_TOPS_FILE
    veg_out = tmp_path / sources.VEG_TOPS_FILE
    assert tool.make(region, [path], out, tops_out, dtm, veg_out) == 5
    pc = outlines.PointClasses.from_geotiff(out)
    assert pc.at(1000.25, 2000.25) == outlines.BUILDING
    tops = outlines.PointTops.from_geotiff(tops_out)
    assert tops.bounds == outlines.PointClasses.from_geotiff(out).bounds
    assert tops.at(1000.25, 2000.25) == pytest.approx(3.0)       # the higher of the pulse's two returns
    assert tops.at(1003.25, 2001.25) == 0.0 and tops.at(1005.75, 2002.75) == pytest.approx(4.5)
    assert tops.at(1007.25, 2004.25) == 0.0
    veg = outlines.PointTops.from_geotiff(veg_out)
    assert veg.bounds == tops.bounds
    assert veg.at(1005.75, 2002.75) == pytest.approx(4.5) and veg.at(1007.25, 2004.25) == pytest.approx(1.2)
    assert veg.at(1000.25, 2000.25) == 0.0 and veg.at(1003.25, 2001.25) == 0.0  # a building's, the ground's, class 1
    import rasterio
    with rasterio.open(veg_out) as ds:
        assert ds.descriptions == ("vegetation_top_cm",) and "vegetation" in ds.tags()["band"]
    with rasterio.open(tops_out) as ds:
        assert ds.descriptions == ("see_through_top_cm",)


def test_missing_or_stale_point_tops_are_said_and_fail_offline(tmp_path, monkeypatch, capsys):
    """#59: as the point classes (review of D44): a missing raster is said, an error in CI, refused when stale."""
    monkeypatch.delenv("VUCKFIELD_OFFLINE", raising=False)
    assert outlines.load_tops(tmp_path / "nowhere") is None
    assert "WARNING: no point tops for nowhere" in capsys.readouterr().err
    tool = _tool("point_classes")
    tops = tool.bin_tops(np.array([10.25]), np.array([10.25]), np.array([3.0]), np.array([2]), 0, 0, 20, 20)
    tool.write_tops(tops, 0.0, 20.0, tmp_path / sources.POINT_TOPS_FILE)
    assert outlines.load_tops(tmp_path, (1, 1, 19, 19)).at(10.25, 10.25) == pytest.approx(3.0)
    for grown in ((1, 1, 19, 25), (-1, 1, 19, 19), (1, -1, 19, 19), (1, 1, 21, 19)):
        with pytest.raises(ValueError, match="point_classes.py"):  # the region grew past its raster: remake it
            outlines.load_tops(tmp_path, grown)
    monkeypatch.setenv("VUCKFIELD_OFFLINE", "1")  # CI: the seed must carry them
    with pytest.raises(FileNotFoundError, match="publish_source_data.py"):
        outlines.load_tops(tmp_path / "nowhere")


def _need_tops(rid):
    """CI's seed carries the point tops (#59): there a missing raster is a stale seed, not a reason to skip."""
    if not (Region.load(rid).cache_dir / sources.POINT_TOPS_FILE).exists():
        msg = f"{rid}: no point tops (python tools/point_classes.py, with laspy[lazrs])"
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            pytest.fail(msg + "; refresh the CI seed: python tools/publish_source_data.py")
        pytest.skip(msg)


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
    classes); no redrawn outline overlaps another building, or comes within 0.3 m of one its OSM outline did not
    touch (outlines that touch are redrawn together and keep their shared walls, #41)."""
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
        drawn = {w.id: w.polygon() for w in region_buildings(rid, redraw=False)[3]}
        tree_ids = list(polys)
        tree = shapely.STRtree([polys[i] for i in tree_ids])
        for wid in ids:
            for j in tree.query(polys[wid].buffer(0.3)):
                other = tree_ids[j]
                if other == wid:
                    continue
                assert polys[wid].intersection(polys[other]).area < 0.01, (rid, wid, other)
                if drawn[wid].distance(drawn[other]) >= 0.3:
                    assert polys[wid].distance(polys[other]) >= 0.3 - 1e-6, (rid, wid, other)
    assert 30 <= redrawn <= 0.03 * total


@regions.needs("town-centre")
def test_a_row_of_shops_is_trimmed_together():
    """#41: Swindells, J&S Accessories, Topps Tiles and Howdens share walls, and OSM draws all four over their yard,
    3-6 m too far north. They are trimmed together, and each pair still shares its wall, where OSM draws it."""
    _need_classes("town-centre")
    row = {274789601, 422288880, 422288893, 424502973}
    assert row <= {k["osm_way_id"] for k in regions.manifest("town-centre")["outlines"]["redrawn"]}
    region_buildings = _tool("roof_report").region_buildings
    new = {w.id: w.polygon() for w in region_buildings("town-centre")[3] if w.id in row}
    osm = {w.id: w.polygon() for w in region_buildings("town-centre", redraw=False)[3] if w.id in row}
    walls = 0
    for a in row:
        assert osm[a].difference(new[a]).area > 0.1 * osm[a].area and new[a].difference(osm[a]).area < 0.05 * osm[a].area
        for b in row:
            if a < b and osm[a].distance(osm[b]) < 1e-6:
                walls += 1
                assert new[a].intersection(new[b]).area < 0.01 and new[a].distance(new[b]) < 1e-6
                old_wall = osm[a].boundary.intersection(osm[b].buffer(1e-6))
                wall = new[a].boundary.intersection(new[b].buffer(1e-6))
                assert 0.6 * old_wall.length < wall.length <= old_wall.length + 1e-6
                assert wall.difference(old_wall.buffer(1e-3)).length < 1e-3  # on OSM's wall, not beside it
    assert walls == 3


@regions.needs("town-centre")
def test_a_house_in_a_row_keeps_its_outline_unless_its_trim_is_open_ground():
    """Review of #41: members the point cloud does not show wrong alone were trimmed into their roofs (422954705:
    36 % of its trim BUILDING, which left a ledge; 420010942: 32 %) and a part was added beside one past its
    neighbour's side (460094940 beside 460094840). Now they keep OSM's outlines, and nothing is added along them."""
    _need_classes("town-centre")
    region_buildings = _tool("roof_report").region_buildings
    ids = {422954705, 420010942, 460094940, 422968690}
    new = {w.id: w.polygon() for w in region_buildings("town-centre")[3] if w.id in ids}  # the code, not the build
    osm = {w.id: w.polygon() for w in region_buildings("town-centre", redraw=False)[3] if w.id in ids}
    for wid in (422954705, 420010942):
        assert new[wid].symmetric_difference(osm[wid]).area < 1e-6, wid
    assert new[460094940].difference(osm[460094940]).area < 0.01 < osm[460094940].difference(new[460094940]).area
    assert osm[422968690].difference(new[422968690]).area > 10.0  # an ok member losing open ground (83 % OPEN)


TRIMMED = {"budletts": {492854646}, "hempstead": {464603929}, "new-town": {454072680}, "ringles-cross": {460347873},
           "town-centre": {421838035, 424171399, 462396005, 548750613}}


@regions.needs(*EVERY)
def test_outlines_left_as_drawn_are_trimmed_on_one_side_where_nothing_else_explains_them():
    """#41 (D41.2): of the 56 outlines D44 and D59 left as OSM draws them, these 8 are trimmed on one side, each to
    its building class's edge, and nothing is added. A row drawn 5 m off its houses (ringles-cross 484248781-785) and
    a house drawn 7 m off (town-centre 471248309) stay offset; Ashgrove (488343698) stays where OSM draws it: what
    a trim would keep is its neighbour's roof. A new one (a region added, the point classes remade): look at it over
    the point classes and the DSM, then name it here."""
    for rid in EVERY:
        _need_classes(rid)
        o = regions.manifest(rid)["outlines"]
        trimmed = {k["osm_way_id"]: k for k in o["redrawn"] if k.get("why") == outlines.TRIMMED}
        assert set(trimmed) == TRIMMED.get(rid, set()), rid
        for k in trimmed.values():
            assert k["added_m2"] == 0.0 and 0.0 < k["removed_m2"] <= k["area_m2"] / 2, (rid, k)
            assert k["new_area_m2"] == pytest.approx(k["area_m2"] - k["removed_m2"], abs=0.16), (rid, k)
    left = {rid: {k["osm_way_id"] for k in regions.manifest(rid)["outlines"]["left"]}
            for rid in ("ringles-cross", "town-centre")}
    assert {484248781, 484248782, 484248785} <= left["ringles-cross"]
    assert {471248309, 488343698} <= left["town-centre"]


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
