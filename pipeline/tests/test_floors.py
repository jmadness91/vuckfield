"""#19 step (a): roads moved onto the floor of the sunken lane they run in (floors.py)."""
import json

import numpy as np
import pytest
import shapely

from vuckfield import floors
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


def test_each_moved_road_lies_on_its_floor():
    """On the built world (#19 step (a)): each kept floor line runs on the DTM's floor for most of its length (the
    rest leaves it for the road as drawn), and there the carriageway drawn is on the floor, not up the bank beside it.
    Before (main at c66d47e) the carriageway covered 61-94 % of the points on the floor of five of the six lines, up to
    0.88 m over it (Rocks Road W); Eastbourne Road N's it already covered, at most 0.16 m over, so this does not pin
    that one. After, all of them, at most 0.17 m over."""
    import regions
    from vuckfield import sources
    from vuckfield.terrain import Terrain
    d = json.loads((regions.ROOT / "world.json").read_text())
    kept = [(rid, f) for rid in d["regions"] for f in Region.load(rid).road_floors]
    assert kept, "no road_floors kept"
    for rid, f in kept:
        if not regions.built(rid):
            pytest.skip(f"{rid} not built")
        line = shapely.LineString(f["floor"])
        c = np.arange(1.0, line.length - 1.0, 1.0)
        s = floors.sections(line, Terrain.from_geotiff(sources.fetch_dtm(Region.load(rid))), c)
        on = np.abs(s["d"]) <= ON_FLOOR_M
        assert on.mean() >= 0.6, f"{f['road']}: on its floor along {on.mean():.0%} of its line"
        r = Region.load(rid)  # the region drawing it there (a line may run on past its edge)
        on &= (s["qx"] >= r.min_e) & (s["qx"] <= r.max_e) & (s["qy"] >= r.min_n) & (s["qy"] <= r.max_n)
        tris, tree = _tarmac(rid)
        z = _height(tris, tree, s["qx"][on], s["qy"][on])
        drawn = ~np.isnan(z)
        assert drawn.mean() >= 0.98, f"{f['road']}: carriageway drawn at {drawn.mean():.0%} of its floor line"
        over = z[drawn] - s["z"][on][drawn]
        assert over.max() <= ROAD_OVER_FLOOR_M, (
            f"{f['road']} ({rid}): the carriageway up to {over.max():.2f} m over its floor "
            f"(at {s['qx'][on][drawn][over.argmax()]:.0f}/{s['qy'][on][drawn][over.argmax()]:.0f})")


FIT_M = 0.05  # a kept line's ends lie this close to its ways as drawn (the tool put them there; 1-6 mm as kept)


def test_each_kept_line_still_fits_its_ways():
    """A floor line is kept in the shifted frame its ways are drawn in, and its ends join the road as drawn there. An
    OSM refresh that redraws a way, or a new alignment for its region, would leave a step at each end, and floors.snap
    would quietly skip a way gone from the map: re-run tools/road_floors.py for that region then (D77)."""
    import regions
    from vuckfield import align, osm, rail
    d = json.loads((regions.ROOT / "world.json").read_text())
    kept = [(rid, f) for rid in d["regions"] for f in Region.load(rid).road_floors]
    for rid, f in kept:
        if not regions.built(rid):
            pytest.skip(f"{rid} not built")
        r = Region.load(rid)
        a = regions.manifest(rid)["osm_alignment"]
        field = align.ShiftField([(r, (a["dx_east_m"], a["dy_north_m"]))] + [
            (Region.load(o), (v["dx_east_m"], v["dy_north_m"])) for o, v in a.get("nearby", {}).items()])
        ways = {w.id: w for w in align.warp_ways(osm.read_ways(r.cache_dir / "map.osm"), field,
                                                 densify_if=lambda w: "highway" in w.tags or rail.is_line(w))
                if w.id in f["ways"]}
        assert set(ways) == set(f["ways"]), f"{f['road']}: ways {set(f['ways']) - set(ways)} gone from {rid}'s map"
        road = shapely.union_all([w.line() for w in ways.values()])
        for end in (f["floor"][0], f["floor"][-1]):
            gap = road.distance(shapely.Point(end))
            assert gap <= FIT_M, f"{f['road']} ({rid}): its line's end {end} lies {gap:.3f} m off the road as drawn"


UNDER_M = 0.1  # #85's done-when: no paving along a kept line lies more than this under the ground drawn


def _strips():
    """(region id, line, its ways' widths, the strip no_room would draw for it or None if it has room) of each kept
    floor line, its ways read from the keeping region's map."""
    import regions
    from vuckfield import meshes, osm, streets
    d = json.loads((regions.ROOT / "world.json").read_text())
    out = []
    for rid in d["regions"]:
        for f in Region.load(rid).road_floors:
            ways = [w for w in osm.read_ways(Region.load(rid).cache_dir / "map.osm") if w.id in f["ways"]]
            widths = {meshes.road_width(w) for w in ways}
            strip = streets.no_room([f], {w.id: meshes.road_width(w) for w in ways})
            out.append((rid, f, widths, None if strip.is_empty else strip))
    return out


def test_every_region_a_strip_reaches_draws_it_alike():
    """#85: no_room's strip is drawn by every region whose streets reach it (streets.REACH_M), from the line's ways
    in that region's own map; it is the same strip in each only if the line's ways share one width and each such
    region's map holds one of them. A mixed-width line, or a map missing its ways, would leave a band at a seam."""
    import regions
    from vuckfield import osm, streets
    d = json.loads((regions.ROOT / "world.json").read_text())
    for rid, f, widths, strip in _strips():
        assert len(widths) == 1, f"{f['road']}: its ways' widths differ ({sorted(widths)})"
        if strip is None:
            continue
        for other in d["regions"]:
            r = Region.load(other)
            reach = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).buffer(streets.REACH_M, join_style="mitre")
            if strip.intersects(reach):
                held = {w.id for w in osm.read_ways(r.cache_dir / "map.osm")} & set(f["ways"])
                assert held, f"{f['road']}: {other} draws streets over its strip but holds none of its ways"


def paving_under_along_kept_lines(path):
    """{(region, road): (m^2 of paving more than UNDER_M under the ground drawn inside the strip, the deepest (depth,
    e, n))} on the built world at `path` (regions.path): the paving's top faces, 10 points a face."""
    import regions
    import trimesh
    from test_world import _drawn_grid
    bary = (np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)], float) / 3 + 1 / 3) / 2
    strips = [(f"{f['road']} from E {f['floor'][0][0]:.0f}", strip) for _, f, _, strip in _strips() if strip is not None]
    import regions
    d = json.loads((regions.ROOT / "world.json").read_text())
    out = {}
    for rid in d["regions"]:
        r = Region.load(rid)
        box = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
        mine = [(name, s.intersection(box)) for name, s in strips if s.intersects(box)]
        if not mine:
            continue
        if not (path(rid) / "manifest.json").exists() or rid in regions.STALE:  # stale: D108.2
            pytest.skip(f"{rid} not built, or built from other inputs")
        o = json.loads((path(rid) / "manifest.json").read_text())["coordinates"]["origin_bng"]
        tops = []
        for g in trimesh.load(path(rid) / "roads.glb", force="scene").geometry.values():
            if getattr(g.visual.material, "name", "") == "M_paving":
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
    return out


def test_no_paving_lies_under_the_ground_along_a_kept_line():
    """#85 on the built world. Along a kept floor line whose floor leaves no room for a pavement (all six: floors
    4.6-7.5 m, roads 5.5-7 m), the default pavements (OSM tags none) lay on the banks; levelling and grading cut them
    in by at most 1 m each and the bank covered the rest. Inside the strips, paving more than 0.1 m under the ground
    (this test's measure, on d01a57c's build): Rocks Road W 17.9 m^2 (the deepest 0.60 m at 546634/121730), Snatts Road
    3.7, Eastbourne Road N 0.2, B2102 0.1. Now none is drawn there (streets.no_room)."""
    import regions
    for (rid, name), (deep, worst) in paving_under_along_kept_lines(regions.path).items():
        assert deep == 0.0, (f"{name} ({rid}): {deep:.1f} m^2 of paving more than {UNDER_M} m under the ground, "
                             f"the deepest {worst[0]:.2f} m at {worst[1]:.0f}/{worst[2]:.0f}")
