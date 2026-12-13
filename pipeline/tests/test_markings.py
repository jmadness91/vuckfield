"""Road markings (#127 step 4, markings.py): centre lines and give-way lines, TSRGD 2016's diagrams 1008 and 1003A."""
import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, box

from vuckfield import markings, meshes, streets
from vuckfield.osm import Way
from vuckfield.region import Region
from vuckfield.terrain import Terrain

# Roads at BNG coordinates on a bearing 24 deg north of east, not straight ones at the origin (lesson D32.1).
E0, N0 = 547300.0, 121100.0
ALONG = np.array([np.cos(np.radians(24.0)), np.sin(np.radians(24.0))])
LEFT = np.array([-ALONG[1], ALONG[0]])


def at(s, d=0.0):
    """The point s metres along the main road (east-north-east) and d metres to its left (north-north-west)."""
    p = np.array([E0, N0]) + s * ALONG + d * LEFT
    return float(p[0]), float(p[1])


def frame(xy):
    """(s, d) of BNG points: metres along the main road and to its left."""
    q = np.asarray(xy, float) - [E0, N0]
    return q @ ALONG, q @ LEFT


def region(min_e=547200, max_e=547400):
    return Region(id="t", name="t", min_e=min_e, min_n=121000, max_e=max_e, max_n=121200,
                  origin_e=(min_e + max_e) / 2, origin_n=121100, mesh_spacing_m=2.0)


def way(i, coords, **tags):
    return Way(i, {"highway": "tertiary", **tags}, [tuple(map(float, c)) for c in coords])


def entry(w):
    return (w, w.line(), meshes.road_width(w))


def polys(g):
    return [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 1e-9]


MAIN = way(1, [at(s) for s in range(-200, 201, 20)])
H = meshes.road_width(MAIN) / 2


@pytest.mark.parametrize("tags, width, has", [
    ({}, None, True),
    ({"highway": "secondary", "maxspeed": "30 mph"}, None, True),
    ({"highway": "trunk", "maxspeed": "40 mph"}, None, True),
    ({"highway": "residential"}, None, False),               # estate roads: no centre line here
    ({"oneway": "yes"}, None, False),
    ({"oneway": "-1"}, None, False),
    ({"junction": "roundabout"}, None, False),
    ({"maxspeed": "60 mph"}, None, False),                    # the larger module: not pinned yet
    ({"maxspeed": "50"}, None, True),                         # km/h: 31 mph
    ({"maxspeed": "70"}, None, False),                        # km/h: 43.5 mph
    ({"lane_markings": "no"}, None, False),
    ({}, 5.5, True),
    ({}, 5.4, False),                                         # TSM 5 2.5.9: none under 5.5 m
])
def test_centre_lines_are_on_two_way_main_roads_wide_and_slow_enough(tags, width, has):
    w = way(1, [at(0), at(10)], **tags)
    assert markings.centred(w, width or meshes.road_width(w)) is has


def _dashes(g):
    """Each dash's (s0, s1) along the main road and its width, sorted."""
    out = []
    for p in polys(g):
        s, d = frame(np.asarray(p.exterior.coords))
        out.append((round(float(s.min()), 6), round(float(s.max()), 6), round(float(d.max() - d.min()), 6)))
    return sorted(out)


@pytest.mark.parametrize("reverse", [False, True])
def test_centre_line_dashes_are_2_m_every_6_m_centred_where_the_road_crosses_the_regions_outline(reverse):
    r = region()
    w = way(1, [at(s) for s in (range(200, -201, -20) if reverse else range(-200, 201, 20))])
    g = markings.marks([entry(w)], r)
    dashes = _dashes(g)
    lengths = np.array([b - a for a, b, _ in dashes])
    widths = np.array([wd for _, _, wd in dashes])
    assert np.allclose(widths, markings.CENTRE_W_M, atol=1e-6)
    inner = lengths[1:-1]
    assert np.allclose(inner, markings.CENTRE_MARK_M, atol=1e-6)
    # the road crosses the west and east edges; each crossing is the middle of a dash
    crossings = sorted(float(frame([p.coords[0]])[0][0]) for p in shapely.get_parts(
        w.line().intersection(box(r.min_e, r.min_n, r.max_e, r.max_n).exterior)))
    assert len(crossings) == 2
    mids = np.array([(a + b) / 2 for a, b, _ in dashes])
    for c in crossings:
        assert np.min(np.abs(mids - c)) < 1e-6
    # between them a whole number of periods (219 m: 36), each stretched alike, by under 2 %
    period = np.diff(mids[(mids > crossings[0] - 1) & (mids < crossings[1] + 1)])
    assert np.allclose(period, period[0], atol=1e-6) and abs(period[0] - markings.CENTRE_PERIOD_M) < 0.1
    assert _dashes(markings.marks([entry(way(1, w.coords[::-1]))], r)) == dashes  # whichever way it runs


def test_two_regions_at_a_seam_draw_a_dash_on_it_half_each():
    """D22: the west region and the east one both hold the road 30 m past the seam (E 547300) and both anchor its
    dashes there: drawn each in its own box, the two halves of the dash on the seam make one dash of 2 m."""
    west, east = region(547100, 547300), region(547300, 547500)
    line = LineString([at(s) for s in range(-250, 251, 10)])
    drawn = []
    for r in (west, east):
        reach = box(r.min_e, r.min_n, r.max_e, r.max_n).buffer(streets.REACH_M, join_style="mitre")
        w = way(1, list(line.intersection(reach).coords))
        drawn.append(markings.marks([entry(w)], r).intersection(box(r.min_e, r.min_n, r.max_e, r.max_n)))
    both = shapely.union_all(drawn).buffer(1e-7).buffer(-1e-7)
    on_seam = [p for p in polys(both) if p.intersects(LineString([(547300.0, 120000.0), (547300.0, 122000.0)]))]
    assert len(on_seam) == 1
    s, _ = frame(np.asarray(on_seam[0].exterior.coords))
    assert s.max() - s.min() == pytest.approx(markings.CENTRE_MARK_M, abs=1e-4)


def _give_ways(g, *centred):
    """The give-way blocks: marks on no centred road's centreline (MAIN's unless others are given)."""
    lines = [w.line() for w in centred or (MAIN,)]
    return [p for p in polys(g) if min(line.distance(p.centroid) for line in lines) > 1.0]


@pytest.mark.parametrize("oneway", [False, True])
def test_a_side_road_gives_way_across_its_approach_half_with_two_dashed_lines_on_the_main_roads_edge(oneway):
    """A residential road (5.5 m) ending on the main road from its left. Two lines 200 mm wide, 300 mm apart, their
    near edge on the main road's edge (H to its left); 600 mm marks, 300 mm gaps. Two-way: from its centreline to its
    kerb on a car's left as it arrives (heading -LEFT, its left is +ALONG); one-way: across it, a mark centred."""
    side = Way(2, {"highway": "residential", **({"oneway": "yes"} if oneway else {})},
               [at(0.0, 60.0), at(0.0, 30.0), at(0.0, 0.0)])
    g = markings.marks([entry(MAIN), entry(side)], region())
    blocks = _give_ways(g)
    assert blocks
    pts = np.vstack([np.asarray(p.exterior.coords) for p in blocks])
    s, d = frame(pts)
    assert d.min() == pytest.approx(H, abs=1e-6) and d.max() == pytest.approx(H + 0.7, abs=1e-6)
    assert not ((d > H + 0.2 + 1e-6) & (d < H + 0.5 - 1e-6)).any()  # the 300 mm between the two lines
    half = meshes.road_width(side) / 2
    if oneway:
        assert s.min() == pytest.approx(-half, abs=1e-6) and s.max() == pytest.approx(half, abs=1e-6)
        assert any(abs(frame(np.asarray(p.centroid.coords))[0][0]) < 1e-6 for p in blocks)  # a mark centred
    else:
        assert s.min() == pytest.approx(0.0, abs=1e-6) and s.max() == pytest.approx(half, abs=1e-6)
    marked = sum(p.area for p in blocks) / 2 / markings.GIVE_W_M  # metres of mark along each line
    span = 2 * half if oneway else half
    pitch = markings.GIVE_MARK_M + markings.GIVE_SPACE_M
    assert marked == pytest.approx(span * markings.GIVE_MARK_M / pitch, abs=0.35)


def test_no_give_way_where_a_road_carries_on_from_the_main_roads_end_or_meets_a_road_with_no_centre_line():
    main_end = way(1, [at(s) for s in range(-200, 1, 20)])
    on = Way(2, {"highway": "residential"}, [at(0.0), at(30.0), at(60.0)])  # the main road becomes residential
    assert not _give_ways(markings.marks([entry(main_end), entry(on)], region()))
    turn = Way(9, {"highway": "residential"}, [at(0.0), at(30.0, 52.0)])  # ...turning 60 deg as it does
    assert not _give_ways(markings.marks([entry(main_end), entry(turn)], region()))
    estate = Way(3, {"highway": "residential"}, [at(s) for s in range(-200, 201, 20)])
    side = Way(4, {"highway": "residential"}, [at(0.0, 60.0), at(0.0, 0.0)])
    assert markings.marks([entry(estate), entry(side)], region()).is_empty
    service = Way(5, {"highway": "service"}, [at(0.0, 30.0), at(0.0, 0.0)])  # a driveway: no give-way line
    assert not _give_ways(markings.marks([entry(MAIN), entry(service)], region()))
    # the main road in two ways meeting mid-chain, turning 30 deg there: each one's end lies on the chain, itself
    bend = np.array([np.cos(np.radians(30.0)), np.sin(np.radians(30.0))])
    west = way(6, [at(s) for s in range(-200, 1, 20)])
    east = way(7, [at(s * bend[0], s * bend[1]) for s in range(0, 201, 20)])
    assert not _give_ways(markings.marks([entry(west), entry(east)], region()), west, east)
    # a road meeting the main one at 10 deg to its edge: too shallow to say where a give-way line would lie
    shallow = Way(8, {"highway": "residential"}, [at(-60.0, 60.0 * np.tan(np.radians(10.0))), at(0.0, 0.0)])
    assert not _give_ways(markings.marks([entry(MAIN), entry(shallow)], region()))


COS, SIN = np.cos(np.radians(24.0)), np.sin(np.radians(24.0))


def test_a_main_road_ending_on_another_stops_its_centre_line_short_of_its_give_way_line():
    """A main road (along LEFT) ending on MAIN at s_j: its centre line stops `clear` from MAIN's centreline (its edge,
    the give-way line's depth, STEM_CLEAR_M). s_j puts a dash's middle there (the stem's dashes are anchored where it
    crosses the region's north edge, N 121200), so the stop cuts it in half."""
    clear = H + 2 * markings.GIVE_W_M + markings.GIVE_GAP_M + markings.STEM_CLEAR_M
    s_j = (100.0 - (clear + 17 * markings.CENTRE_PERIOD_M) * COS) / SIN
    stem = way(2, [at(s_j, 150.0), at(s_j, 40.0), at(s_j, 0.0)])
    alone = markings.marks([entry(MAIN)], region())
    g = markings.marks([entry(MAIN), entry(stem)], region())
    stem_dashes = [p for p in polys(g) if abs(frame(np.asarray(p.centroid.coords))[0][0] - s_j) < 0.06
                   and frame(np.asarray(p.centroid.coords))[1][0] > H + 1.0]
    assert stem_dashes
    _, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in stem_dashes]))
    assert d.min() == pytest.approx(clear, abs=1e-6)
    # the main road's own centre line runs on past the stem's mouth as it was
    main_only = g.intersection(LineString([at(-200), at(200)]).buffer(0.06, cap_style="flat"))
    assert main_only.symmetric_difference(alone.intersection(main_only.envelope)).area < 1e-6


def test_a_centre_line_stops_short_of_a_roundabout_it_runs_into_but_not_where_its_road_carries_on():
    """The main road's end on a roundabout's ring (no centre line of its own) and on a residential way carrying it on
    straight: the first stops STEM_CLEAR_M short of the ring's edge, the second runs to its end."""
    # the main road from the north-north-west (along -LEFT), ending on the ring's top at(0, t), a vertex of it, where
    # the ring runs along ALONG; its dashes are anchored where it crosses the north edge (d = 100 / COS), and t puts
    # the stop in a dash's middle
    half = meshes.road_width(way(3, [at(0), at(1)])) / 2
    t = 100.0 / COS - 17 * markings.CENTRE_PERIOD_M - half - markings.STEM_CLEAR_M
    ring_c = np.array(at(0.0, t - 20.0))
    top = np.radians(114.0)  # LEFT's bearing from east
    ring = way(3, [tuple(ring_c + 20.0 * np.array([np.cos(a), np.sin(a)])) for a in top + np.linspace(0, 2 * np.pi, 73)],
               junction="roundabout")
    into = way(1, [at(0.0, 200.0), at(0.0, t)])
    alone = markings.marks([entry(into)], region())
    g = markings.marks([entry(into), entry(ring)], region())
    _, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in polys(g)]))
    assert d.min() == pytest.approx(t + half + markings.STEM_CLEAR_M, abs=0.02)  # a buffer's round end, in chords
    on = Way(2, {"highway": "residential"}, [at(0.0, t), at(0.0, t - 60.0)])
    assert markings.marks([entry(into), entry(on)], region()).symmetric_difference(alone).area < 1e-9
    # and alone, a road's centre line runs to its own end: its own way is not a road it runs into
    r = region()
    full = markings.centre_lines([np.asarray(into.coords)], box(r.min_e, r.min_n, r.max_e, r.max_n).exterior)
    assert alone.area == pytest.approx(sum(p.area for p in full), abs=1e-9)


class _Bumpy:
    def __init__(self):
        e = 547150.5 + np.arange(300)
        n = 121249.5 - np.arange(300)
        self.ee, self.nn = np.meshgrid(e, n)

    def terrain(self):
        return Terrain(30 + 2 * np.sin(self.ee / 7) + 1.5 * np.cos(self.nn / 5), west=547150.0, north=121250.0,
                       res=1.0)


def test_marks_are_drawn_on_the_tarmacs_own_triangles_a_coat_of_paint_over_it():
    """The plan's carriageway, the marks clipped to it, conformed to the terrain's triangles and MARK_LIFT_M over the
    tarmac's drawn surface wherever they lie (on ground nowhere flat)."""
    r = region()
    surface = meshes.TerrainSurface(r, _Bumpy().terrain())
    side = Way(2, {"highway": "residential"}, [at(0.0, 60.0), at(0.0, 30.0), at(0.0, 0.0)])
    plan = streets.plan([MAIN, side], [], [], r)
    m = markings.marking_mesh(plan, r, surface)
    v = np.asarray(m.vertices)
    x, y, z = v[:, 0], -v[:, 2], v[:, 1]
    e, n = x + r.origin_e, y + r.origin_n
    ground = np.asarray(surface.sample(e, n))
    assert np.allclose(z - ground, streets.LIFT_CARRIAGEWAY_M + markings.MARK_LIFT_M, atol=1e-5)
    assert m.visual.material.name == "M_marking"
    # within the drawn tarmac, and as much of it as the marks clipped to it
    tri = np.column_stack([e, n])[np.asarray(m.faces)]
    drawn = shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))
    assert shapely.union_all(drawn).difference(plan.carriageway.buffer(1e-6)).area < 1e-6
    want = markings.marks(plan.ways, r).intersection(plan.carriageway).area
    assert float(shapely.area(drawn).sum()) == pytest.approx(want, rel=1e-3)
    # the main road's centre line and the side road's give-way line are both there
    assert want > 10 * markings.CENTRE_W_M * markings.CENTRE_MARK_M


def test_marks_are_drawn_only_where_the_plan_draws_tarmac():
    """Clipped to the plan's carriageway (and landmark roads): half of the main road drawn, half its centre line."""
    r = region()
    surface = meshes.TerrainSurface(r, _Bumpy().terrain())
    west = shapely.Polygon([at(-300, -50), at(0, -50), at(0, 50), at(-300, 50)])  # the road for s < 0
    plan = streets.Streets(carriageway=MAIN.line().buffer(H).intersection(west), ways=[entry(MAIN)])
    m = markings.marking_mesh(plan, r, surface)
    v = np.asarray(m.vertices)
    s, _ = frame(np.column_stack([v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n]))
    assert s.min() < -50.0 and s.max() <= 1e-6


def test_roads_glb_carries_the_marks_on_a_landmark_road_too():
    """street_meshes puts the marks in roads.glb (M_marking), on the landmark roads as well: the main road drawn in a
    landmark's colour (the High Street, New Town) keeps its centre line."""
    r = region()
    surface = meshes.TerrainSurface(r, _Bumpy().terrain())
    side = Way(2, {"highway": "residential"}, [at(0.0, 60.0), at(0.0, 30.0), at(0.0, 0.0)])
    plan = streets.plan([MAIN, side], [], [], r, landmark_ways={"high-street": {MAIN.id}})
    assert not plan.landmarks["high-street"].is_empty
    out, _ = streets.street_meshes(plan, r, surface, [MAIN, side], {"high-street": {MAIN.id}})
    paint = [m for m in out if m.visual.material.name == "M_marking"]
    assert len(paint) == 1
    on_main = markings.marks(plan.ways, r).intersection(plan.landmarks["high-street"]).area
    assert on_main > 10 * markings.CENTRE_W_M * markings.CENTRE_MARK_M
    v = np.asarray(paint[0].vertices)
    tri = np.column_stack([v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n])[np.asarray(paint[0].faces)]
    drawn = shapely.area(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))).sum()
    everything = markings.marks(plan.ways, r).intersection(
        shapely.union_all([plan.carriageway, plan.landmarks["high-street"]])).area
    assert float(drawn) == pytest.approx(everything, rel=1e-3)
