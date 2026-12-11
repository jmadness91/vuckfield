"""#19 step (a): roads moved onto the floor of the sunken lane they run in (floors.py)."""
import json

import numpy as np
import pytest
import shapely

from vuckfield import floors, streets
from vuckfield.osm import Way
from vuckfield.region import Region


def _road(wid, pts, **tags):
    return Way(wid, {"highway": "tertiary", **tags}, [tuple(map(float, p)) for p in pts])


def _line(offset=3.0, x0=0.0, x1=100.0, taper=10.0, step=2.0):
    """A floor line beside a road along y = 0: `offset` to its left from x0 + taper to x1 - taper, leaving it for the
    road over `taper` at each end, as tools/road_floors.py writes one."""
    x = np.arange(x0, x1 + 1e-9, step)
    w = np.clip(np.minimum(x - x0, x1 - x) / taper, 0.0, 1.0)
    return np.column_stack([x, offset * w]).round(2).tolist()


def test_a_road_beside_its_floor_goes_onto_it_and_keeps_its_ends():
    road = _road(1, [(x, 0.0) for x in range(-40, 141, 10)])
    out, = floors.snap([road], [{"ways": [1], "floor": _line()}])
    line = shapely.LineString(_line())
    c = np.asarray(out.coords)
    beside = (c[:, 0] > 0) & (c[:, 0] < 100)
    assert np.allclose(shapely.distance(line, shapely.points(c[beside])), 0.0, atol=1e-9)
    # the middle on the floor, 3 m over; past the line's ends the road as it was
    assert np.allclose(c[(c[:, 0] >= 10) & (c[:, 0] <= 90), 1], 3.0)
    assert [p for p in out.coords if p[0] <= 0 or p[0] >= 100] == [p for p in road.coords if p[0] <= 0 or p[0] >= 100]
    # the line's own points are added, so the road follows it, and nothing runs back
    assert len(out.coords) > len(road.coords) and np.all(np.diff(c[:, 0]) > 0)
    assert shapely.LineString(out.coords).hausdorff_distance(
        shapely.LineString([(-40, 0)] + [tuple(p) for p in _line()] + [(140, 0)])) < 1e-6


def test_a_road_drawn_the_other_way_round_follows_it_too():
    road = _road(1, [(x, 0.0) for x in range(140, -41, -10)])
    out, = floors.snap([road], [{"ways": [1], "floor": _line()}])
    c = np.asarray(out.coords)
    assert np.all(np.diff(c[:, 0]) < 0)
    assert np.allclose(c[(c[:, 0] >= 10) & (c[:, 0] <= 90), 1], 3.0)


def test_only_the_listed_ways_move_and_a_way_joined_to_one_moves_with_it_there():
    road = _road(1, [(x, 0.0) for x in range(-40, 141, 10)])
    side = _road(2, [(50.0, 0.0), (50.0, -20.0), (50.0, -40.0)], highway="residential")  # joins at (50, 0)
    near = _road(3, [(0.0, 2.0), (100.0, 2.0)], highway="footway")  # within reach, not listed, not joined
    house = Way(4, {"building": "yes"}, [(40.0, 5.0), (45.0, 5.0), (45.0, 9.0), (40.0, 5.0)])
    out = floors.snap([road, side, near, house], [{"ways": [1], "floor": _line()}])
    assert (50.0, 3.0) in out[0].coords
    assert out[1].coords == [(50.0, 3.0), (50.0, -20.0), (50.0, -40.0)]
    assert out[2] is near and out[3] is house


def test_two_listed_ways_meeting_beside_the_line_meet_after():
    a = _road(1, [(x, 0.0) for x in range(-40, 51, 10)])
    b = _road(2, [(x, 0.0) for x in range(50, 141, 10)])
    out = floors.snap([a, b], [{"ways": [1, 2], "floor": _line()}])
    assert out[0].coords[-1] == out[1].coords[0] == (50.0, 3.0)


def test_a_junction_with_a_way_another_floor_lists_still_joins():
    """Rocks Road and Snatts Road (west-park): Snatts Road, listed in a floor of its own that does not reach the
    junction, met Rocks Road at a vertex Rocks Road's floor moved, and the two came apart."""
    rocks = _road(1, [(x, 0.0) for x in range(-40, 141, 10)])
    snatts = _road(2, [(50.0, 0.0), (50.0, -10.0), (50.0, -20.0), (50.0, -60.0), (50.0, -140.0)])
    snatts_floor = [[50.0, -40.0], [52.0, -60.0], [52.0, -80.0], [50.0, -120.0]]
    for order in ((0, 1), (1, 0)):
        fl = [{"ways": [1], "floor": _line()}, {"ways": [2], "floor": snatts_floor}]
        out = floors.snap([rocks, snatts], [fl[i] for i in order])
        assert out[1].coords[0] == (50.0, 3.0) and out[1].coords[0] in out[0].coords


def test_neighbours_holding_different_ways_move_the_shared_ones_alike():
    """Both regions at a seam warp the same ways alike (D22); whatever else each holds, the snap moves the ways both
    hold the same, as long as each holds the ways a moved junction joins. (One that lacks a listed way leaves the far
    end of a way joined to it unmoved: ringles-cross, without Rocks Road, keeps Snatts Road's south end 2 m off
    west-park's, where it draws none of it.)"""
    road = _road(1, [(x, 0.0) for x in range(-40, 141, 10)])
    side = _road(2, [(50.0, 0.0), (50.0, -40.0)])
    fl = [{"ways": [1, 9], "floor": _line()}]
    here, = floors.snap([road], fl)
    there = floors.snap([_road(7, [(0, 50), (10, 50)]), side, road], fl)
    assert here.coords == there[2].coords


def test_no_floors_change_nothing_and_a_far_vertex_stays():
    road = _road(1, [(x, 0.0) for x in range(-40, 141, 10)])
    assert floors.snap([road], [])[0] is road
    far = _road(1, [(x, 20.0) for x in range(-40, 141, 10)])  # 17 m off the line: not this road's floor
    assert floors.snap([far], [{"ways": [1], "floor": _line()}])[0].coords == far.coords


def test_a_region_keeps_its_floors_and_checks_them(tmp_path, monkeypatch):
    import vuckfield.region as reg
    base = json.loads((reg.REGIONS_DIR / "west-park.json").read_text())
    monkeypatch.setattr(reg, "REGIONS_DIR", tmp_path)
    good = {"road": "x", "ways": [1], "floor": [[546500, 121000], [546510, 121000]], "floor_width_m": 5.2}
    base["road_floors"] = [good]
    (tmp_path / "west-park.json").write_text(json.dumps(base))
    assert Region.load("west-park").road_floors[0]["ways"] == [1]
    for bad in (dict(good, ways=[]), dict(good, floor=[[546500, 121000]]),
                dict(good, floor=[[540000, 121000], [540010, 121000]]),
                {k: v for k, v in good.items() if k != "floor_width_m"},  # #85 reads it: room for pavements?
                dict(good, floor_width_m=0), dict(good, floor_width_m="5.2"), dict(good, floor_width_m=True)):
        base["road_floors"] = [bad]
        (tmp_path / "west-park.json").write_text(json.dumps(base))
        with pytest.raises(ValueError):
            Region.load("west-park")


def test_stretches_gathers_the_region_and_its_neighbours():
    class R:
        def __init__(self, f):
            self.road_floors = f
    assert floors.stretches(R([1]), [R([2, 3]), R([])]) == [1, 2, 3]


def test_sections_find_a_floor_beside_the_line():
    class Trough:  # a 6 m floor centred 3 m left of the x axis, banks rising 1:1 to 3 m either side
        def sample(self, e, n):
            d = np.abs(np.asarray(n, float) - 3.0)
            return np.clip(d - 3.0, 0.0, 3.0)
    line = shapely.LineString([(0, 0), (100, 0)])
    s = floors.sections(line, Trough(), np.array([20.0, 50.0]))
    assert np.allclose(s["d"], 3.0, atol=0.13) and np.all(s["width"] >= 6.0) and np.all(s["width"] <= 6.5)
    assert np.all(s["bank_left"] > 2.5) and np.all(s["bank_right"] > 2.5)


def _road_floors_tool():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("road_floors", Path(__file__).resolve().parents[1] / "tools"
                                                  / "road_floors.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


_O = np.array([547100.0, 123400.0])  # the synthetic road's start, in BNG, running 27 degrees north of east
_U = np.array([np.cos(np.radians(27.0)), np.sin(np.radians(27.0))])
_V = np.array([-_U[1], _U[0]])  # its left


class _Lane:
    """A sunken lane beside a road running x = 0-300 m along _U from _O: a 5 m floor between banks rising 1:1 to 2 m,
    its centre `centre(x)` off the road (negative: to the right), flat open ground before x = 40, past x = 250 and
    across `lost` (an x range: no floor there)."""
    def __init__(self, centre, lost=(0.0, 0.0)):
        self.centre, self.lost = centre, lost

    def sample(self, e, n):
        p = np.stack([np.asarray(e, float) - _O[0], np.asarray(n, float) - _O[1]], axis=-1)
        x, y = p @ _U, p @ _V
        z = np.clip(np.abs(y - self.centre(x)) - 2.5, 0.0, 2.0)
        return np.where((x < 40) | (x > 250) | ((x > self.lost[0]) & (x < self.lost[1])), 0.0, z)


def _propose(centre, lost=(0.0, 0.0)):
    """The tool's proposals for _Lane(centre, lost), in order along the road, each with its line in the road's frame
    (`xy`: along, left of the drawn road)."""
    import types
    tool = _road_floors_tool()
    road = Way(7, {"highway": "residential", "name": "Test Lane"},
               [tuple(map(float, _O + x * _U)) for x in range(0, 301, 10)])
    region = types.SimpleNamespace(id="synthetic", min_e=_O[0] - 100, min_n=_O[1] - 100, max_e=_O[0] + 350,
                                   max_n=_O[1] + 250)
    found = tool.propose(region, [road], _Lane(centre, lost))
    for p in found:
        q = np.asarray(p["floor"]) - _O
        p["xy"] = np.column_stack([q @ _U, q @ _V])
    return sorted(found, key=lambda p: p["xy"][0, 0])


def _offset_at(p, x):
    return float(np.interp(x, p["xy"][:, 0], p["xy"][:, 1]))


def test_the_tool_makes_one_stretch_of_a_lane_whose_offset_dips_for_a_few_metres():
    """budletts' A272 (D32.1): the floor runs 2 m off the drawn road for 100 m, comes within 1 m of it for 10 m (a
    natural end for the stretches on either side, 8 m apart: under MAX_MISS_M, over half of it), then runs on 2.5 m
    off, on a road at 27 degrees, at the region's coordinates. Kept as two lines, each tapering back to the road where
    the other leaves it, the second would pull the road back onto its drawn line inside the first's taper and out
    again; the tool proposes one line, on the floor throughout, bridging the dip: neither natural end is read into it
    (either one kept draws the line under 1.85 m off there)."""
    dip = lambda x: np.where(x < 140, -2.0, np.where(x < 150, -0.7, -2.5))  # noqa: E731
    found = _propose(dip)
    assert len(found) == 1, [(p["_from"], p["_to"]) for p in found]
    p = found[0]
    xy = p["xy"]
    assert np.abs(xy[[0, -1], 1]).max() < 0.01  # its ends lie on the road as drawn
    first, second = (xy[:, 0] > 70) & (xy[:, 0] < 125), (xy[:, 0] > 165) & (xy[:, 0] < 230)
    assert np.abs(xy[first, 1] + 2.0).max() <= 0.15 and np.abs(xy[second, 1] + 2.5).max() <= 0.15, xy
    bridge = (xy[:, 0] >= 125) & (xy[:, 0] <= 165)
    assert xy[bridge, 1].min() >= -2.65 and xy[bridge, 1].max() <= -1.85, xy[bridge]
    # tapers at 1:8 from each end's offset (16 and 20 m): half way along each, half its offset
    assert abs(_offset_at(p, xy[0, 0] + 8.0) + 1.0) <= 0.2 and abs(_offset_at(p, xy[-1, 0] - 10.0) + 1.25) <= 0.2
    assert p["_core_m"] > 150 and p["_overlap_m"] == 0


@pytest.mark.parametrize("case, centre, lost", [
    ("back on its floor 18 m", lambda x: np.where(x < 130, -2.8, np.where(x < 150, 0.0, -2.5)), (0.0, 0.0)),
    ("no floor for 30 m", lambda x: np.where(x < 140, -2.8, -2.5), (125.0, 155.0)),
    ("the floor changes side", lambda x: np.where(x < 140, -2.8, np.where(x < 146, 0.0, 2.5)), (0.0, 0.0)),
])
def test_the_tool_leaves_two_stretches_apart_further_than_one_carries_lost_floor_or_on_two_sides(case, centre, lost):
    """D32.1's limits: two stretches are one only within MAX_MISS_M (12 m, as much lost floor as one stretch carries
    across) and on one side of the road. Further apart, a merged line would hold the road off its drawn line across
    open ground or up the bank where the road is back on its floor. Their lines still overlap (tapers of 20-22 m), so
    each is flagged, `_overlap_m`, to be decided together."""
    found = _propose(centre, lost)
    assert len(found) == 2, (case, [(p["_from"], p["_to"]) for p in found])
    a, b = found
    assert abs(_offset_at(a, 100.0) + 2.8) <= 0.1 and abs(_offset_at(b, 200.0) - np.sign(centre(200.0)) * 2.5) <= 0.1
    assert a["_overlap_m"] > 0 and b["_overlap_m"] > 0, case


@pytest.mark.parametrize("dip_to, lines", [(154.0, 1), (156.0, 2)])
def test_the_tool_merges_two_stretches_at_most_max_miss_apart(dip_to, lines):
    """MAX_MISS_M's edge (D32.1): the floor 2 m off, within 1 m from x = 140 to `dip_to`, then 2.5 m off. The two
    stretches' natural ends lie at the dip's first and last sections, 12 m apart (one line) or 14 m (two, flagged)."""
    found = _propose(lambda x: np.where(x < 140, -2.0, np.where(x < dip_to, -0.7, -2.5)))
    assert len(found) == lines, [(p["_from"], p["_to"]) for p in found]
    assert all((p["_overlap_m"] > 0) == (lines == 2) for p in found)


def test_the_tool_keeps_two_stretches_apart_where_the_road_is_back_on_its_floor_between_them():
    """Where the road as drawn lies on the floor's middle for longer than the two tapers need (x 120-190 here, 70 m
    against tapers of 32 and 28 m), the stretches stay two lines that do not overlap, and the road stays as drawn
    between them."""
    apart = lambda x: np.where(x < 120, -4.0, np.where(x < 190, 0.0, -3.5))  # noqa: E731
    found = _propose(apart)
    assert len(found) == 2, [(p["_from"], p["_to"]) for p in found]
    a, b = found
    assert a["xy"][-1, 0] < b["xy"][0, 0] and a["_overlap_m"] == 0 and b["_overlap_m"] == 0


ON_FLOOR_M = 1.0      # a floor line's point whose floor (the DTM across the line there) is centred this close to it
ROAD_OVER_FLOOR_M = 0.25  # the drawn carriageway's top there at most this far over the floor (built: 0.17 at most)


def _tarmac(region_id):
    """(triangles (k, 3, 3) BNG, STRtree of their footprints) of a built region's carriageway tops."""
    import trimesh
    import regions
    o = regions.manifest(region_id)["coordinates"]["origin_bng"]
    tops = []
    for g in trimesh.load(regions.path(region_id) / "roads.glb", force="scene").geometry.values():
        if getattr(g.visual.material, "name", "") != "M_tarmac":
            continue
        t = g.vertices[g.faces[g.face_normals[:, 1] > 1e-3]]
        tops.append(np.stack([t[..., 0] + o["e"], o["n"] - t[..., 2], t[..., 1]], axis=-1))
    t = np.concatenate(tops)
    return t, shapely.STRtree(shapely.polygons(t[:, [0, 1, 2, 0], :2]))


def _height(tris, tree, e, n):
    """The highest carriageway top over each point (nan where none is drawn)."""
    out = np.full(len(e), np.nan)
    pi, ti = tree.query(shapely.points(e, n), predicate="intersects")
    for p, t in zip(pi, ti):
        a, b, c = tris[t]
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        u, v = np.linalg.solve(m, [e[p] - a[0], n[p] - a[1]])
        z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
        out[p] = z if np.isnan(out[p]) else max(out[p], z)
    return out


def _kept():
    """(region id, floor line) of every line a region keeps, joined to the world or not yet (budletts before its
    join, D32.1)."""
    from vuckfield.region import REGIONS_DIR
    return [(p.stem, f) for p in sorted(REGIONS_DIR.glob("*.json")) for f in Region.load(p.stem).road_floors]


def _drawn_ways(rid, f):
    """{id: way} of a kept line's ways as its region draws them: OSM shifted by the built region's alignment."""
    import regions
    from vuckfield import align, osm, rail
    r = Region.load(rid)
    a = regions.manifest(rid)["osm_alignment"]
    field = align.ShiftField([(r, (a["dx_east_m"], a["dy_north_m"]))] + [
        (Region.load(o), (v["dx_east_m"], v["dy_north_m"])) for o, v in a.get("nearby", {}).items()])
    return {w.id: w for w in align.warp_ways(osm.read_ways(r.cache_dir / "map.osm"), field,
                                             densify_if=lambda w: "highway" in w.tags or rail.is_line(w))
            if w.id in f["ways"]}


MIN_FLOOR_WIDTH_M = 3.0  # a floor narrowing to a V under this is no floor a road lies on: it covers it, over its bottom


def test_each_moved_road_lies_on_its_floor():
    """On the built world (#19 step (a)): where each kept floor line moves its road (lies more than ON_FLOOR_M off the
    road as drawn; nearer, it is leaving the floor for the road at an end), it runs on the DTM's floor for most of its
    length, and there the carriageway drawn is on the floor, not up the bank beside it.
    Before (main at c66d47e) the carriageway covered 61-94 % of the points on the floor of five of the six lines, up to
    0.88 m over it (Rocks Road W); Eastbourne Road N's it already covered, at most 0.16 m over, so this does not pin
    that one. After, all of them, at most 0.17 m over.
    D32.1 (budletts): Millwood Lane's line is on its floor along 58 % of its length, 65 % of where it moves the road:
    its 1:8 tapers from 3.6 and 4.7 m off take 65 m of its 143 m. Where the A272's holloway narrows to a V 1.5-2.5 m
    wide at the bottom (547348-547352 and two shorter places), its 7.5 m carriageway covers the V, up to 0.34 m over
    its bottom; where the floor is at least MIN_FLOOR_WIDTH_M wide, 0.18 m at most."""
    import regions
    from vuckfield import sources
    from vuckfield.terrain import Terrain
    kept = _kept()
    assert kept, "no road_floors kept"
    unbuilt = set()
    for rid, f in kept:
        if not regions.built(rid):
            unbuilt.add(rid)  # the others' lines are still checked
            continue
        line = shapely.LineString(f["floor"])
        c = np.arange(1.0, line.length - 1.0, 1.0)
        s = floors.sections(line, Terrain.from_geotiff(sources.fetch_dtm(Region.load(rid))), c)
        road = shapely.union_all([w.line() for w in _drawn_ways(rid, f).values()])
        moves = shapely.distance(road, shapely.points(s["qx"], s["qy"])) > ON_FLOOR_M
        on = np.abs(s["d"]) <= ON_FLOOR_M
        assert on[moves].mean() >= 0.6, f"{f['road']}: on its floor along {on[moves].mean():.0%} of where it moves it"
        r = Region.load(rid)  # the region drawing it there (a line may run on past its edge)
        on &= (s["qx"] >= r.min_e) & (s["qx"] <= r.max_e) & (s["qy"] >= r.min_n) & (s["qy"] <= r.max_n)
        tris, tree = _tarmac(rid)
        z = _height(tris, tree, s["qx"][on], s["qy"][on])
        drawn = ~np.isnan(z)
        assert drawn.mean() >= 0.98, f"{f['road']}: carriageway drawn at {drawn.mean():.0%} of its floor line"
        floor = drawn & (s["width"][on] >= MIN_FLOOR_WIDTH_M)
        over = z[floor] - s["z"][on][floor]
        assert over.max() <= ROAD_OVER_FLOOR_M, (
            f"{f['road']} ({rid}): the carriageway up to {over.max():.2f} m over its floor "
            f"(at {s['qx'][on][floor][over.argmax()]:.0f}/{s['qy'][on][floor][over.argmax()]:.0f})")
    if unbuilt:
        pytest.skip(f"the other lines pass; not checked, not built: {sorted(unbuilt)}")


FIT_M = 0.05  # a kept line's ends lie this close to its ways as drawn (the tool put them there; 1-6 mm as kept)


def test_each_kept_line_still_fits_its_ways():
    """A floor line is kept in the shifted frame its ways are drawn in, and its ends join the road as drawn there. An
    OSM refresh that redraws a way, or a new alignment for its region, would leave a step at each end, and floors.snap
    would quietly skip a way gone from the map: re-run tools/road_floors.py for that region then (D77)."""
    import regions
    unbuilt = set()
    for rid, f in _kept():
        if not regions.built(rid):
            unbuilt.add(rid)  # the others' lines are still checked
            continue
        ways = _drawn_ways(rid, f)
        assert set(ways) == set(f["ways"]), f"{f['road']}: ways {set(f['ways']) - set(ways)} gone from {rid}'s map"
        road = shapely.union_all([w.line() for w in ways.values()])
        for end in (f["floor"][0], f["floor"][-1]):
            gap = road.distance(shapely.Point(end))
            assert gap <= FIT_M, f"{f['road']} ({rid}): its line's end {end} lies {gap:.3f} m off the road as drawn"
    if unbuilt:
        pytest.skip(f"the other lines pass; not checked, not built: {sorted(unbuilt)}")


UNDER_M = 0.1  # #85's done-when: no paving along a kept line lies more than this under the ground drawn


def _strips():
    """(region id, line, its ways' widths, the strip no_room would draw for it or None if it has room) of each kept
    floor line, its ways read from the keeping region's map."""
    from vuckfield import meshes, osm, streets
    out = []
    for rid, f in _kept():
        ways = [w for w in osm.read_ways(Region.load(rid).cache_dir / "map.osm") if w.id in f["ways"]]
        widths = {meshes.road_width(w) for w in ways}
        strip = streets.no_room([f], {w.id: meshes.road_width(w) for w in ways})
        out.append((rid, f, widths, None if strip.is_empty else strip))
    return out


def _defined():
    """Every region defined (regions/*.json), joined to the world or not yet."""
    from vuckfield.region import REGIONS_DIR
    return sorted(p.stem for p in REGIONS_DIR.glob("*.json"))


def test_every_region_a_strip_reaches_draws_it_alike():
    """#85: no_room's strip is drawn by every region whose streets reach it (streets.REACH_M), from the line's ways
    in that region's own map; it is the same strip in each only if the line's ways share one width and each such
    region's map holds one of them. A mixed-width line, or a map missing its ways, would leave a band at a seam."""
    from vuckfield import osm, streets
    for rid, f, widths, strip in _strips():
        assert len(widths) == 1, f"{f['road']}: its ways' widths differ ({sorted(widths)})"
        if strip is None:
            continue
        for other in _defined():
            r = Region.load(other)
            reach = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).buffer(streets.REACH_M, join_style="mitre")
            if strip.intersects(reach):
                held = {w.id for w in osm.read_ways(r.cache_dir / "map.osm")} & set(f["ways"])
                assert held, f"{f['road']}: {other} draws streets over its strip but holds none of its ways"


def paving_under_along_kept_lines(path):
    """({(region, road): (m^2 of paving more than UNDER_M under the ground drawn inside the strip, the deepest (depth,
    e, n))}, the regions a strip reaches that are not built or are stale) on the built world at `path`
    (regions.path): the paving's top faces, 10 points a face."""
    import regions
    import trimesh
    from test_world import _drawn_grid
    bary = (np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)], float) / 3 + 1 / 3) / 2
    strips = [(f"{f['road']} from E {f['floor'][0][0]:.0f}", strip) for _, f, _, strip in _strips() if strip is not None]
    out, unchecked = {}, set()
    for rid in _defined():
        r = Region.load(rid)
        box = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
        mine = [(name, s.intersection(box)) for name, s in strips if s.intersects(box)]
        if not mine:
            continue
        if not (path(rid) / "manifest.json").exists() or rid in regions.STALE:  # stale: D108.2
            unchecked.add(rid)  # the other regions are still measured
            continue
        o = json.loads((path(rid) / "manifest.json").read_text())["coordinates"]["origin_bng"]
        tops = []
        for g in trimesh.load(path(rid) / "roads.glb", force="scene").geometry.values():
            if getattr(g.visual.material, "name", "")[2:] in streets.PAVED_MATERIALS.values():  # its tops (#127)
                t = g.vertices[g.faces[g.face_normals[:, 1] > 0.5]]
                tops.append(np.stack([t[..., 0] + o["e"], o["n"] - t[..., 2], t[..., 1]], axis=-1))
        t = np.concatenate(tops)
        p = np.einsum("sk,tkd->tsd", bary, t)
        depth = _drawn_grid(r).sample(p[..., 0], p[..., 1]) - p[..., 2]
        w = np.broadcast_to(0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0])
                                         * (t[:, 1, 1] - t[:, 0, 1]))[:, None] / len(bary), depth.shape)
        for name, s in mine:
            inside = shapely.contains_xy(s, p[..., 0], p[..., 1])
            dd = np.where(inside, depth, -np.inf)
            k = np.unravel_index(np.argmax(dd), dd.shape)
            out[(rid, name)] = (float(w[inside & (depth > UNDER_M)].sum()),
                                (float(dd[k]), float(p[k][0]), float(p[k][1])) if inside.any() else None)
    return out, unchecked


def test_no_paving_lies_under_the_ground_along_a_kept_line():
    """#85 on the built world. Along a kept floor line whose floor leaves no room for a pavement (all six: floors
    4.6-7.5 m, roads 5.5-7 m; and budletts' two, D32.1: floors 4.2-4.5 m, roads 5.5-7.5 m), the default pavements (OSM
    tags none) lay on the banks; levelling and grading cut them in by at most 1 m each and the bank covered the rest.
    Inside the strips, paving more than 0.1 m under the ground (this test's measure, on d01a57c's build): Rocks Road W
    17.9 m^2 (the deepest 0.60 m at 546634/121730), Snatts Road 3.7, Eastbourne Road N 0.2, B2102 0.1. Now none is
    drawn there (streets.no_room)."""
    import regions
    found, unchecked = paving_under_along_kept_lines(regions.path)
    for (rid, name), (deep, worst) in found.items():
        assert deep == 0.0, (f"{name} ({rid}): {deep:.1f} m^2 of paving more than {UNDER_M} m under the ground, "
                             f"the deepest {worst[0]:.2f} m at {worst[1]:.0f}/{worst[2]:.0f}")
    if unchecked:
        pytest.skip(f"the other regions pass; not measured, not built or stale: {sorted(unchecked)}")
