"""Road markings (#127 step 4, markings.py): centre lines and give-way lines, TSRGD 2016's diagrams 1008 and 1003A."""
import dataclasses

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, box

from vuckfield import bridges, markings, meshes, streets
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
    """The road runs from s = -199 to 199: the dashes nearest its ends are centred 0.46 m past them (outside the
    crossings the period is not stretched: 109.46 + 15 x 6), so only part of each is drawn."""
    r = region()
    ss = [-199, *range(-180, 181, 20), 199]
    w = way(1, [at(s) for s in (ss[::-1] if reverse else ss)])
    g = markings.marks([entry(w)], r)
    dashes = _dashes(g)
    lengths = np.array([b - a for a, b, _ in dashes])
    widths = np.array([wd for _, _, wd in dashes])
    assert np.allclose(widths, markings.CENTRE_W_M, atol=1e-6)
    inner = lengths[1:-1]
    assert np.allclose(inner, markings.CENTRE_MARK_M, atol=1e-6)
    assert dashes[0][0] == pytest.approx(-199.0) and dashes[-1][1] == pytest.approx(199.0)  # part dashes at its ends
    assert 0.0 < lengths[0] < 1.0 and 0.0 < lengths[-1] < 1.0  # each one's middle past the road's end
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


WIDE = way(1, [at(s) for s in range(-200, 201, 20)], width="7")  # a main road 7 m wide, not the class's 6.5 m
WH = 3.5


@pytest.mark.parametrize("side", [1.0, -1.0])        # on the main road's left (+LEFT) or right
@pytest.mark.parametrize("towards", [True, False])   # the side road's way ends at the junction, or starts there
@pytest.mark.parametrize("oneway", [None, "yes", "-1", "reversible"])
def test_a_side_road_gives_way_across_its_approach_half_with_two_dashed_lines_on_the_main_roads_edge(
        side, towards, oneway):
    """A residential road (5.5 m) meeting the 7 m main road, bent 60 deg 10 m out. Two lines 200 mm wide, 300 mm
    apart, their near edge on the main road's edge (3.5 m out, not the 5.6 m main road's 30 m off on the far side);
    600 mm marks, 300 mm gaps. Two-way: from its centreline to its kerb on a car's left as it arrives (from +LEFT
    heading -LEFT, its left is +ALONG; from -LEFT, -ALONG); one-way into the junction (`yes` along the way, `-1`
    against it) or reversible: across it, a mark centred; one-way out of it: none."""
    bend = side * np.array([np.sin(np.radians(60.0)), np.cos(np.radians(60.0))])  # in (s, d)
    pts = [at(0.0, 0.0), at(0.0, side * 10.0), at(50.0 * bend[0], side * 10.0 + 50.0 * bend[1])]
    side_road = Way(2, {"highway": "residential", **({"oneway": oneway} if oneway else {})},
                    pts[::-1] if towards else pts)
    far = way(3, [at(s, -side * 30.0) for s in range(-200, 201, 20)], width="5.6")
    g = markings.marks([entry(WIDE), entry(side_road), entry(far)], region())
    blocks = _give_ways(g, WIDE, far)
    if (oneway == "yes" and not towards) or (oneway == "-1" and towards):
        assert not blocks  # traffic leaves the main road here: nobody gives way
        return
    oneway = oneway is not None
    assert blocks
    s, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in blocks]))
    d = side * d
    assert d.min() == pytest.approx(WH, abs=1e-6) and d.max() == pytest.approx(WH + 0.7, abs=1e-6)
    assert not ((d > WH + 0.2 + 1e-6) & (d < WH + 0.5 - 1e-6)).any()  # the 300 mm between the two lines
    half = meshes.road_width(side_road) / 2
    if oneway:
        assert s.min() == pytest.approx(-half, abs=1e-6) and s.max() == pytest.approx(half, abs=1e-6)
        assert any(abs(frame(np.asarray(p.centroid.coords))[0][0]) < 1e-6 for p in blocks)  # a mark centred
    else:
        s = side * s  # the approach half lies along +ALONG from the left, -ALONG from the right
        assert s.min() == pytest.approx(0.0, abs=1e-6) and s.max() == pytest.approx(half, abs=1e-6)
    marked = sum(p.area for p in blocks) / 2 / markings.GIVE_W_M  # metres of mark along each line
    span = 2 * half if oneway else half
    pitch = markings.GIVE_MARK_M + markings.GIVE_SPACE_M
    assert marked == pytest.approx(span * markings.GIVE_MARK_M / pitch, abs=0.35)


@pytest.mark.parametrize("deg", [17.6, 18.0, 18.5, 21.0, 27.0, 33.0, 39.0, 60.0, 90.0])  # SHALLOW: 17.46 deg
@pytest.mark.parametrize("side", [1.0, -1.0])
@pytest.mark.parametrize("full", [False, True])
def test_give_way_lines_run_to_the_kerb_however_obliquely_the_side_road_meets(deg, side, full):
    """A straight side road (5.5 m) meeting the 7 m main road at `deg`: along each of the two lines, the marks run
    to within one 300 mm gap of the kerb where the side road's carriageway crosses that line (both kerbs when
    `full`; the approach side's otherwise), so no mark is missing at the end of an oblique mouth."""
    a = np.radians(deg)
    j, far = at(0.0, 0.0), at(40.0 * np.cos(a), side * 40.0 * np.sin(a))
    minor = LineString([far, j])
    blocks = markings.give_way(np.array(j), WIDE.line(), WH, minor, 2.75, full)
    marks = shapely.union_all(blocks)
    body = minor.buffer(2.75, cap_style="flat")
    for depth in (WH + markings.GIVE_W_M / 2, WH + 1.5 * markings.GIVE_W_M + markings.GIVE_GAP_M):  # each line's middle
        line = LineString([at(-60.0, side * depth), at(60.0, side * depth)])
        lo, hi = sorted(frame(np.asarray(body.intersection(line).coords))[0])
        s = frame(np.vstack([np.asarray(g.coords) for g in shapely.get_parts(marks.intersection(line))]))[0]
        if full or side > 0:  # the approach side lies along +ALONG from the left (side +1)
            assert -1e-6 <= hi - s.max() <= markings.GIVE_SPACE_M + 1e-6
        if full or side < 0:
            assert -1e-6 <= s.min() - lo <= markings.GIVE_SPACE_M + 1e-6


def test_where_the_main_road_changes_width_at_the_junction_the_give_way_line_lies_on_the_narrower_ones_edge():
    """The main road 7 m wide west of the side road's node and 6.5 m east of it: the line's near edge on the
    narrower carriageway's edge (3.25 m out), so it lies on tarmac either side of the node."""
    west = way(6, [at(s) for s in range(-200, 1, 20)], width="7")
    east = way(7, [at(s) for s in range(0, 201, 20)])
    side = Way(2, {"highway": "residential"}, [at(0.0, 30.0), at(0.0, 0.0)])
    blocks = _give_ways(markings.marks([entry(west), entry(east), entry(side)], region()), west, east)
    assert blocks
    _, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in blocks]))
    assert d.min() == pytest.approx(H, abs=1e-6)


def test_no_give_way_where_a_road_carries_on_from_the_main_roads_end_or_meets_a_road_with_no_centre_line():
    main_end = way(1, [at(s) for s in range(-200, 1, 20)])
    on = Way(2, {"highway": "residential"}, [at(0.0), at(30.0), at(60.0)])  # the main road becomes residential
    assert not _give_ways(markings.marks([entry(main_end), entry(on)], region()))
    turn = Way(9, {"highway": "residential"}, [at(0.0), at(30.0, 52.0)])  # ...turning 60 deg as it does
    assert not _give_ways(markings.marks([entry(main_end), entry(turn)], region()))
    estate = Way(3, {"highway": "residential"}, [at(s) for s in range(-200, 201, 20)])
    side = Way(4, {"highway": "residential"}, [at(0.0, 60.0), at(0.0, 0.0)])
    assert markings.marks([entry(estate), entry(side)], region()).is_empty
    short = Way(10, {"highway": "residential"}, [at(0.0, 60.0), at(0.0, 2.0)])  # ends 2 m short of its line: unjoined
    assert not _give_ways(markings.marks([entry(MAIN), entry(short)], region()))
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


@pytest.mark.parametrize("towards", [True, False])  # the stem's way ends at the junction (its chain's last vertex)
def test_a_main_road_ending_on_another_stops_its_centre_line_short_of_its_give_way_line(towards):
    """A 6.5 m main road (along LEFT) ending on the 7 m one at s_j: its give-way line's near edge on the wide road's
    edge (3.5 m out, not its own half width), its centre line stopping `clear` from the wide road's centreline (its
    edge, the give-way line's depth, STEM_CLEAR_M). s_j puts a dash's middle there (the stem's dashes are anchored
    where it crosses the region's north edge, N 121200), so the stop cuts it in half."""
    clear = WH + 2 * markings.GIVE_W_M + markings.GIVE_GAP_M + markings.STEM_CLEAR_M
    s_j = (100.0 - (clear + 17 * markings.CENTRE_PERIOD_M) * COS) / SIN
    pts = [at(s_j, 150.0), at(s_j, 40.0), at(s_j, 0.0)]
    stem = way(2, pts if towards else pts[::-1])
    alone = markings.marks([entry(WIDE)], region())
    g = markings.marks([entry(WIDE), entry(stem)], region())
    stem_dashes = [p for p in polys(g) if abs(frame(np.asarray(p.centroid.coords))[0][0] - s_j) < 0.06
                   and frame(np.asarray(p.centroid.coords))[1][0] > WH + 1.0]
    assert stem_dashes
    _, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in stem_dashes]))
    assert d.min() == pytest.approx(clear, abs=1e-6)
    _, d = frame(np.vstack([np.asarray(p.exterior.coords) for p in _give_ways(g, WIDE, stem)]))
    assert d.min() == pytest.approx(WH, abs=1e-6)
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


def test_a_centre_line_stops_only_at_its_own_end_on_a_road_it_meets():
    """The main road ends at s = 0 across a residential road that loops back to cross it again at s = -100 (a
    crossroads it runs through): its dashes stop clear of the road (half its width and STEM_CLEAR_M) at its end,
    and run on as they were through the crossroads. Ending 2 m short of a road it does not meet, it runs to its end;
    so it does where a way carries it on and turns there, whichever way that way runs."""
    r = region()
    main_end = way(1, [at(s) for s in range(-200, 1, 20)])
    alone = markings.marks([entry(main_end)], r)
    loop = Way(2, {"highway": "residential"}, [at(-100.0, -30.0), at(-100.0, 30.0), at(0.0, 30.0), at(0.0, -30.0)])
    clear = meshes.road_width(loop) / 2 + markings.STEM_CLEAR_M
    assert _dashes(alone)[-1][1] == pytest.approx(-0.4636, abs=1e-3)  # a dash within `clear` (3.25 m) of its end
    g = markings.marks([entry(main_end), entry(loop)], r)
    assert max(b for _, b, _ in _dashes(g)) <= -clear + 1e-6
    window = LineString([at(-110.0), at(-90.0)]).buffer(1.0, cap_style="flat")
    assert g.intersection(window).symmetric_difference(alone.intersection(window)).area < 1e-9
    beyond = Way(3, {"highway": "residential"}, [at(2.0, -30.0), at(2.0, 30.0)])  # unjoined: 2 m past its end
    assert markings.marks([entry(main_end), entry(beyond)], r).symmetric_difference(alone).area < 1e-9
    for pts in ([at(60.0), at(0.0), at(0.0, -40.0)], [at(0.0, -40.0), at(0.0), at(60.0)]):
        on = Way(4, {"highway": "residential"}, pts)  # carries the road on, and turns off it at its end
        assert markings.marks([entry(main_end), entry(on)], r).symmetric_difference(alone).area < 1e-9


def test_no_marks_on_a_bridge_deck():
    """A deck carries the main road from s = -20 to 20. The deck draws its own ribbon (meshes.road_meshes, unmarked
    until #163), so the marks stop at its abutments and run on either side of it."""
    r = region()
    surface = meshes.TerrainSurface(r, _Bumpy().terrain())
    deck = bridges.Deck(MAIN.id, frozenset({MAIN.id}), MAIN.line(), 180.0, 220.0, 35.0, 35.0, H)
    plan = streets.plan([MAIN], [], [deck], r)
    m = markings.marking_mesh(plan, r, surface)
    v = np.asarray(m.vertices)
    tri = np.column_stack([v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n])[np.asarray(m.faces)]
    s, _ = frame(tri.mean(axis=1))
    assert not ((s > -20.0) & (s < 20.0)).any()
    assert (s < -20.0).any() and (s > 20.0).any()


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
    tarmac's drawn surface wherever they lie (on ground nowhere flat). The region's origin is off the paint tile's
    grid, so UVs in the region's own phase would show."""
    r = dataclasses.replace(region(), origin_e=547300.37, origin_n=121099.61)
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
    # every triangle faces up and lies in one terrain triangle (cells of mesh_spacing_m, split SW-NE), so it is
    # parallel to the tarmac drawn there (town: a mark draped at its own corners would cut into a cell's fold)
    assert (m.face_normals[:, 1] > 0.9).all()
    step = r.mesh_spacing_m
    mid = tri.mean(axis=1)
    cell = np.floor((mid - [r.min_e, r.min_n]) / step)
    f = (mid - [r.min_e, r.min_n]) / step - cell
    lower = f[:, 0] >= f[:, 1]  # the SE half (a, b, d) of the cell
    q = (tri - ([r.min_e, r.min_n] + cell * step)[:, None, :]) / step
    eps = 1e-6
    inside = (q >= -eps).all(axis=2) & (q <= 1 + eps).all(axis=2)
    half = np.where(lower[:, None], q[..., 0] - q[..., 1], q[..., 1] - q[..., 0]) >= -eps
    assert (inside & half).all()
    # UVs in metres in world phase (the paint's speckle runs on across a seam)
    tile = meshes._tile("marking")
    assert np.allclose(np.asarray(m.visual.uv) * tile - np.column_stack([x, y]),
                       np.mod([r.origin_e, r.origin_n], tile), atol=1e-6)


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
