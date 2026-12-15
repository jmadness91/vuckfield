"""Parked cars (#157, D157.1): households, drives, kerbs and car parks; cars.json in Unreal's frame."""
import json
import math
from collections import Counter

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import Point

import regions
from vuckfield import cars, streets, trees
from vuckfield.osm import Way
from vuckfield.region import Region

E0, N0 = 547600.0, 119800.0  # a real origin: rounding and float noise as the town has them


class _Flat:
    def sample(self, e, n):
        return np.full(np.shape(e), 40.0)


def _frame(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def to_bng(x, y):
        return E0 + x * c - y * s, N0 + x * s + y * c
    return to_bng, np.array([c, s])


def _region_at(e0, n0):
    return Region(id="t", name="t", min_e=e0 - 200, min_n=n0 - 200, max_e=e0 + 200, max_n=n0 + 200, origin_e=e0,
                  origin_n=n0, mesh_spacing_m=2.0)


def _region():
    return _region_at(E0, N0)


def _drawn(ways, at=None):
    """The carriageways as streets.plan draws them (roads_near), in a region round `at` (default: the ways' first
    node)."""
    return streets.plan(ways, [], [], _region_at(*(at or ways[0].coords[0]))).roads_near


def _box(to_bng, x0, y0, x1, y1):
    return [to_bng(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]


def _local(along, c):
    """A car's middle in the scene's own frame (x along Main Street, y north of it)."""
    d = np.array([c.e - E0, c.n - N0])
    return float(d @ along), float(d @ np.array([-along[1], along[0]]))


def _where(out, kind):
    return [c for c in out if cars.WHERE[c.where] == kind]


# Main Street: residential, west to east along local x from -100 to 100 (5.5 m: one side only). A side street meets it
# from the north at x = 0; a crossing at x = -35; footpaths end on its north kerb at x = 60 and on its south kerb at
# x = -60. Houses face it, 8 m wide: from the north, detached, their fronts 12 m from its middle (room for a drive in
# front); terraces 7.5 m from it, a garage block at each end (no room in front or beside). The south terrace's cars
# want the kerb opposite the side street, the east one's the dead end's, the north terrace's that between the crossing
# and the south path's mouth.
NORTH_DEEP = {101: 20.0, 102: 32.0, 103: 44.0, 104: 80.0}
NORTH_TERRACE = {107: -52.0, 106: -44.0, 105: -36.0}
SOUTH_TERRACE = {201: 6.0, 202: 14.0}
EAST_TERRACE = {203: 92.0}
TERRACES = ((NORTH_TERRACE, True), (SOUTH_TERRACE, False), (EAST_TERRACE, False))
HOUSES = {**NORTH_DEEP, **NORTH_TERRACE, **SOUTH_TERRACE, **EAST_TERRACE}


def _scene(deg, wanted, wide=False, crossing=True, drives=None, ground=None):
    to_bng, along = _frame(deg)
    width = {"width": "8"} if wide else {}
    main = Way(1, {"highway": "residential", "name": "Main Street", **width},
               [to_bng(-100, 0), to_bng(0, 0), to_bng(100, 0)])
    side = Way(2, {"highway": "residential", "name": "Side Street"}, [to_bng(0, 0), to_bng(0, 60)])
    half = 4.0 if wide else 2.75
    paths = [Way(3, {"highway": "footway"}, [to_bng(60, half), to_bng(60, 40)]),
             Way(4, {"highway": "footway"}, [to_bng(-60, -half), to_bng(-60, -40)])]
    houses, doors = [], {}

    def block(wid, x0, x1, front, north, kind):
        y0, y1 = (front, front + 7) if north else (-front - 7, -front)
        houses.append(Way(wid, {"building": kind}, _box(to_bng, x0, y0, x1, y1)))
        return y0 if north else y1

    for wid, x in NORTH_DEEP.items():
        y = block(wid, x - 4, x + 4, 12.0, True, "detached")
        doors[wid] = (np.array([to_bng(x - 0.5, y), to_bng(x + 0.5, y)]), None)
    for k, (terrace, north) in enumerate(TERRACES):
        xs = sorted(terrace.values())
        block(900 + 2 * k, xs[0] - 8, xs[0] - 4, 7.5, north, "garages")
        block(901 + 2 * k, xs[-1] + 4, xs[-1] + 8, 7.5, north, "garages")
        for wid, x in terrace.items():
            y = block(wid, x - 4, x + 4, 7.5, north, "terrace")
            ends = (x - 0.5, x + 0.5) if north else (x + 0.5, x - 0.5)
            doors[wid] = (np.array([to_bng(ends[0], y), to_bng(ends[1], y)]), None)
    region = _region()
    plan = streets.plan([main, side, *paths], houses, [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    pts = [(*to_bng(-35.0, 0.0), {"highway": "crossing"})] if crossing else []
    out, stats = _placed(region, plan, surfaces, houses, doors, [main, side, *paths, *houses], pts, wanted,
                         drives=drives, ground=ground)
    return out, stats, plan, to_bng, along, houses


def _placed(region, plan, surfaces, houses, doors, ways, pts, wanted, parks=(), drives=None, ground=None):
    real = cars.household_cars
    cars.household_cars = lambda i: wanted.get(i, 0)
    try:
        return cars.place(region, plan, surfaces, houses, houses, doors, ground or _Flat(), ways, pts, [],
                          {"streets": ("Main Street",), "parks": tuple(parks)}, drives)
    finally:
        cars.household_cars = real


@pytest.mark.parametrize("deg", [17.0, 107.0, 241.0])
def test_a_house_with_room_in_front_parks_on_its_drive_beside_the_door_path(deg):
    """Each detached house with 7.25 m of garden between its front and the pavement gets a drive (room decides,
    D157.1): a spot square to the street, from the pavement's back edge in, beside the path from its door (the nearest
    such, 0.6 m + half a drive from the door's middle), and one beside that for a second car (none behind: the house).
    A house in a terrace whose front is 2.75 m off the pavement, a garage block at its ends, has none."""
    wanted = {wid: 2 for wid in HOUSES}
    out, stats, plan, to_bng, along, houses = _scene(deg, wanted)
    drive = _where(out, "drive")
    assert Counter(c.owner for c in drive) == {wid: 2 for wid in NORTH_DEEP}
    for c in drive:
        x, y = _local(along, c)
        fp = c.footprint()
        house = next(h for h in houses if h.id == c.owner).polygon()
        assert fp.distance(house) >= cars.BUILDING_CLEAR_M - 1e-6
        assert fp.intersection(plan.paved_near).area < 1e-6 and fp.intersection(plan.roads_near).area < 1e-6
        assert 4.75 < y < 12 - cars.BUILDING_CLEAR_M                     # between the pavement's back and the house
        off = abs(x - NORTH_DEEP[c.owner])
        first = cars.PATH_W_M / 2 + cars.DRIVE_W_M / 2                    # beside the door's path ...
        assert first - 1e-6 <= off <= first + cars.DRIVE_STEP_M + 1e-6 or (
            abs(off - first - cars.DRIVE_W_M) <= cars.DRIVE_STEP_M + 1e-6)  # ... or the spot beside that
        assert abs(float(np.dot(c.nose, along))) < 1e-6                   # square to the street, nose in or out
    assert stats["drives"] == len(NORTH_DEEP) and stats["drive_spots"] == 2 * len(NORTH_DEEP)
    north = np.array([-along[1], along[0]])
    assert {float(np.dot(c.nose, north)) > 0 for c in drive} == {True, False}  # some nose in, some out


def test_each_drive_is_handed_over_whole_as_the_hard_standing_under_its_cars():
    """`place(drives=)` gets each household's drive (BNG), the hard standing town draws: its two spots side by side and
    the strip between them and the pavement's back (a spot stands up to 0.15 m behind it), down to the street with no
    ground left between, whether a car stands on it or not (103 has none, 101 one of two); every drive car wholly on its
    house's, none on a street surface or near a building."""
    drives = []
    out, stats, plan, to_bng, along, houses = _scene(17.0, {101: 1, 102: 2, 103: 0, 104: 2}, drives=drives)
    assert len(drives) == stats["drives"] == len(NORTH_DEEP)
    m = np.column_stack([along, [-along[1], along[0]]])  # BNG to the scene's own frame (x along Main Street, y north)
    street = shapely.transform(shapely.union_all([plan.roads_near, plan.paved_near]), lambda xy: (xy - (E0, N0)) @ m)
    for d in drives:
        assert d.geom_type == "Polygon"
        loc = shapely.transform(d, lambda xy: (xy - (E0, N0)) @ m)
        x0, y0, x1, y1 = loc.bounds
        assert x1 - x0 == pytest.approx(2 * cars.DRIVE_W_M, abs=1e-6)
        assert cars.DRIVE_L_M + cars.READ_M / 2 - 1e-6 <= y1 - y0 <= cars.DRIVE_L_M + 1.5 * cars.READ_M + 1e-6
        assert loc.symmetric_difference(shapely.box(x0, 0.0, x1, y1).difference(street)).area < 1e-6
        assert d.intersection(plan.roads_near).area < 1e-6 and d.intersection(plan.paved_near).area < 1e-6
        assert min(d.distance(h.polygon()) for h in houses) >= cars.BUILDING_CLEAR_M - 1e-6
    drive = _where(out, "drive")
    assert Counter(c.owner for c in drive) == {101: 1, 102: 2, 104: 2}
    for c in drive:  # in the households' order, by way id
        assert drives[sorted(NORTH_DEEP).index(c.owner)].buffer(1e-6).contains(c.footprint())


@pytest.mark.parametrize("deg", [0.0, 37.0, 60.0])
def test_a_deep_gardens_drive_is_one_slab_of_three_spots_and_none_lies_over_another(deg):
    """A house 18 m back has room for a spot behind the first: its drive is one Polygon of three spots (42.9 m2) and the
    strip to the pavement (at 60 degrees float noise leaves the spot behind 0.0 m apart unless closed). A second house
    mapped over it (OSM's duplicates) finds its drive off the first's."""
    to_bng, _ = _frame(deg)
    main = Way(1, {"highway": "residential", "name": "Main Street"}, [to_bng(-100, 0), to_bng(100, 0)])
    houses = [Way(101, {"building": "detached"}, _box(to_bng, -4, 18, 4, 25)),
              Way(102, {"building": "detached"}, _box(to_bng, -4, 18, 4, 25))]
    doors = {w.id: (np.array([to_bng(-0.5, 18.0), to_bng(0.5, 18.0)]), None) for w in houses}
    region = _region()
    plan = streets.plan([main], houses, [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    drives = []
    out, stats = _placed(region, plan, surfaces, houses, doors, [main, *houses], [], {101: 3, 102: 1}, drives=drives)
    assert [d.geom_type for d in drives] == ["Polygon"] * len(drives) and len(drives) >= 2
    three = 3 * cars.DRIVE_W_M * cars.DRIVE_L_M
    strip = 2 * cars.DRIVE_W_M * np.array([cars.READ_M / 2, 1.5 * cars.READ_M])
    assert three + strip[0] - 1e-6 <= drives[0].area <= three + strip[1] + 1e-6, drives[0].area
    assert drives[0].distance(surfaces) < 1e-6
    assert all(a.intersection(b).area < 1e-6 for k, a in enumerate(drives) for b in drives[k + 1:])
    assert Counter(c.owner for c in _where(out, "drive")) == {101: 3, 102: 1}


def _bend_house(deg):
    """A detached house (101) on the outside of a 15 m bend, 27 m from its centre, facing it."""
    to_bng, _ = _frame(deg)
    arc = [(15 * math.sin(t), -15 + 15 * math.cos(t)) for t in np.radians(np.arange(0.0, 90.1, 2.0))]
    main = Way(1, {"highway": "residential", "name": "Main Street"},
               [to_bng(x, y) for x, y in [(-60.0, 0.0), *arc, (15.0, -75.0)]])
    r, half = np.array([math.cos(math.radians(45)), math.sin(math.radians(45))]), 4.0  # out from the bend's centre
    t = np.array([-r[1], r[0]])
    front = np.array([0.0, -15.0]) + r * 27.0
    box = [front + t * half, front - t * half, front - t * half + r * 7, front + t * half + r * 7]
    house = Way(101, {"building": "detached"}, [to_bng(*q) for q in box + box[:1]])
    doors = {101: (np.array([to_bng(*(front + t * 0.5)), to_bng(*(front - t * 0.5))]), None)}
    region = _region()
    plan = streets.plan([main], [house], [], region)
    return region, plan, shapely.union_all([plan.roads_near, plan.paved_near]), main, house, doors


@pytest.mark.parametrize("deg", [0.0, 53.0])
def test_a_drive_on_the_outside_of_a_bend_is_one_slab_with_the_wedge_between_its_spots(deg):
    """Round the outside of a 15 m bend two spots side by side fan apart (0.8 m at the pavement): the drive handed over is
    one Polygon, the whole wedge between them paved and the ground between them and the pavement, off the street's
    surfaces, clear of the house, and no more than the spots' hull and a metre by the street."""
    region, plan, surfaces, main, house, doors = _bend_house(deg)
    drives = []
    out, stats = _placed(region, plan, surfaces, [house], doors, [main, house], [], {101: 2}, drives=drives)
    assert stats["drive_spots"] >= 2 and len(drives) == 1 and drives[0].geom_type == "Polygon", stats
    (d,) = drives
    assert all(d.buffer(1e-6).contains(c.footprint()) for c in _where(out, "drive"))
    (h,) = cars.homes(region, [house], doors, cars.streets_of(plan), surfaces, plan.roads_near, [house], [])
    spots = [cars.rectangle(c, n, cars.DRIVE_L_M, cars.DRIVE_W_M) for c, n in h.spots]
    hull = shapely.union_all(spots).convex_hull
    assert len(spots) == 2 and hull.area > shapely.union_all(spots).area + 0.5  # a wedge ...
    ahead = shapely.union_all(spots + [shapely.affinity.translate(q, *(-3.0 * n)) for q, (_, n) in zip(spots, h.spots)])
    assert ahead.convex_hull.difference(surfaces).difference(d).area < 1e-6  # ... paved, and on 3 m to the street
    assert d.difference(hull).difference(surfaces.buffer(1.0)).area < 1e-6
    assert d.intersection(surfaces).area < 1e-6 and d.distance(house.polygon()) >= cars.BUILDING_CLEAR_M - 1e-6


def test_the_wedge_between_a_drives_spots_keeps_clear_of_a_trunk_in_it():
    """A trunk in that wedge, touching neither spot: the spots stay, the drive paves round it."""
    region, plan, surfaces, main, house, doors = _bend_house(53.0)
    sts = cars.streets_of(plan)

    def home(trunks):
        (h,) = cars.homes(region, [house], doors, sts, surfaces, plan.roads_near, [house], trunks)
        return h
    h = home([])
    spots = shapely.union_all([cars.rectangle(c, n, cars.DRIVE_L_M, cars.DRIVE_W_M) for c, n in h.spots])
    wedge = h.drive.difference(spots)
    assert len(h.spots) == 2 and wedge.area > 0.5
    trunk = wedge.representative_point().buffer(0.05)
    h2 = home([trunk])
    assert [tuple(c) for c, _ in h2.spots] == [tuple(c) for c, _ in h.spots]
    assert h2.drive.intersection(trunk).area < 1e-9 and h2.drive.area < h.drive.area


def test_a_tangent_is_read_on_a_metre_either_side():
    """At a sharp corner the tangent is the way in until half a metre before it and the way out from half a metre past."""
    line = shapely.LineString([(0.0, 0.0), (50.0, 0.0), (50.0, -50.0)])
    t = cars._tangents(line, [49.4, 50.6, 0.0, 100.0])
    assert t == pytest.approx(np.array([[1.0, 0.0], [0.0, -1.0], [1.0, 0.0], [0.0, -1.0]]), abs=1e-9)
    mid = cars._tangents(line, [50.0])[0]
    assert mid == pytest.approx(np.array([1.0, -1.0]) / math.sqrt(2.0), abs=1e-9)


def _one_house(trees_=(), flight=None, paths=(), door=((-0.5, 12.0), (0.5, 12.0))):
    """A detached house (101) 12 m back from Main Street's middle, its door at x = 0 (or `door`, local); its two cars'
    drive spots."""
    main = Way(1, {"highway": "residential", "name": "Main Street"}, [(E0 - 100, N0), (E0 + 100, N0)])
    house = Way(101, {"building": "detached"}, _box(lambda x, y: (E0 + x, N0 + y), -4, 12, 4, 19))
    doors = {101: (np.array([(E0 + x, N0 + y) for x, y in door]), flight)}
    region = _region()
    plan = streets.plan([main, *paths], [house], [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    real = cars.household_cars
    cars.household_cars = lambda i: 2
    try:
        out, _ = cars.place(region, plan, surfaces, [house], [house], doors, _Flat(), [main, *paths, house], [],
                            list(trees_), {"streets": ("Main Street",), "parks": ()})
    finally:
        cars.household_cars = real
    return [c for c in out if cars.WHERE[c.where] == "drive"], plan


def test_a_drive_keeps_off_trunks_front_steps_and_the_way_straight_out_of_the_door():
    """The spot beside the door's path, west of it (x = -1.9), unless a trunk stands there (then east, x = +1.9), or
    the front steps are wider than the path (then clear of them); never in front of the door, though a footway beside
    it draws the shortest path from the door sideways (and never on that footway); never across the shortest way to
    the street from a side door."""
    first, step = cars.PATH_W_M / 2 + cars.DRIVE_W_M / 2, cars.DRIVE_STEP_M
    plain, _ = _one_house()
    xs = sorted(c.e - E0 for c in plain)
    assert len(xs) == 2 and -first - step - 1e-6 <= xs[1] <= -first + 1e-6
    assert xs[0] == pytest.approx(xs[1] - cars.DRIVE_W_M)
    tree = trees.Tree(E0 - first, N0 + 7.5, 40.0, 8.0, 5.0, 0, 0.0)
    shaded, _ = _one_house(trees_=[tree])
    trunk = Point(tree.e, tree.n).buffer(trees.TRUNK_RADIUS * tree.radius + cars.TRUNK_CLEAR_M)
    assert len(shaded) == 2 and all(c.footprint().disjoint(trunk) for c in shaded)
    assert first - 1e-6 <= min(c.e - E0 for c in shaded) <= first + step + 1e-6
    steps_ = shapely.box(E0 - 2.5, N0 + 9.5, E0 + 2.5, N0 + 12.0)
    stepped, _ = _one_house(flight=steps_)
    assert len(stepped) == 2 and all(c.footprint().distance(steps_) >= 0.1 - 1e-6 for c in stepped)
    side = Way(7, {"highway": "footway"}, [(E0 - 3.0, N0 + 4.75), (E0 - 3.0, N0 + 12.0)])
    beside, plan = _one_house(paths=[side])
    corridor = shapely.box(E0 - cars.PATH_W_M / 2, N0 + 2.75, E0 + cars.PATH_W_M / 2, N0 + 12.0)
    assert len(beside) == 2 and all(c.footprint().intersection(corridor).area < 1e-6 for c in beside)
    assert all(c.footprint().intersection(plan.paved_near).area < 1e-6 for c in beside)
    # a footway along the front gardens, between the houses and the pavement: no drive across it
    assert not _one_house(paths=[Way(8, {"highway": "footway"}, [(E0 - 30.0, N0 + 8.0), (E0 + 30.0, N0 + 8.0)])])[0]
    # a side door (on the east wall, facing east, no street ahead): the shortest way from it to the street is kept
    side_door, _ = _one_house(door=((4.0, 13.5), (4.0, 12.5)))
    way_out = shapely.box(E0 + 4.0 - cars.PATH_W_M / 2, N0 + 4.75, E0 + 4.0 + cars.PATH_W_M / 2, N0 + 13.0)
    assert len(side_door) == 2 and all(c.footprint().intersection(way_out).area < 1e-6 for c in side_door)


@pytest.mark.parametrize("deg", [17.0, 241.0])
def test_a_drive_stays_in_its_own_plot_on_its_doors_side_of_every_carriageway(deg):
    """Two terraced houses with no room in front (their fronts 7.5 m from the street) and an 8 m gap between them, a
    garage block at their far ends: each takes the gap's half nearer its walls, a spot and one behind it (not the
    first both spots side by side). A third, a garage block to its west and a mews (a service way) to its east, has no
    drive, though there is room past the mews within reach: the way from its door crosses the mews."""
    to_bng, along = _frame(deg)
    main = Way(1, {"highway": "residential", "name": "Main Street"}, [to_bng(-100, 0), to_bng(-40, 0), to_bng(100, 0)])
    mews = Way(2, {"highway": "service"}, [to_bng(-40, 0), to_bng(-40, 40)])
    houses, doors = [], {}
    for wid, x0, x1, kind in ((401, -10, -2, "terrace"), (402, 6, 14, "terrace"), (403, -50, -42, "terrace"),
                              (905, -14, -10, "garages"), (906, 14, 18, "garages"), (904, -54, -50, "garages")):
        houses.append(Way(wid, {"building": kind}, _box(to_bng, x0, 7.5, x1, 14.5)))
        if kind == "terrace":
            x = (x0 + x1) / 2
            doors[wid] = (np.array([to_bng(x - 0.5, 7.5), to_bng(x + 0.5, 7.5)]), None)
    region = _region()
    plan = streets.plan([main, mews], houses, [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    out, stats = _placed(region, plan, surfaces, houses, doors, [main, mews, *houses], [], {401: 2, 402: 2, 403: 2})
    drive = _where(out, "drive")
    assert Counter(c.owner for c in drive) == {401: 2, 402: 2}, stats
    for c in drive:
        x, y = _local(along, c)
        assert (x < 2.0) if c.owner == 401 else (x > 2.0), (c.owner, x)  # the gap's own half


@pytest.mark.parametrize("blocked_m, drawn, found", [(9.0, 2.75, True), (11.0, 2.75, False), (0.0, 1.0, False)])
def test_a_drive_is_sought_within_reach_of_the_door_along_its_street(blocked_m, drawn, found):
    """The ground in front of a house blocked `blocked_m` either side of its door: the nearest spot clear of it is half
    a drive further along (10.3 or 12.3 m), and only one within DRIVE_REACH_M is taken. Where the street's surfaces are
    drawn narrower than the street (1 m of its 2.75 m half), no spot starts inside it."""
    way = Way(1, {"highway": "residential"}, [(0.0, 0.0), (100.0, 0.0)])
    st = cars.Street(way, way.line(), 2.75)
    house = Way(9, {"building": "house"}, [(46.0, 10.0), (54.0, 10.0), (54.0, 17.0), (46.0, 17.0), (46.0, 10.0)])
    h = cars.Home(house, np.array([[49.5, 10.0], [50.5, 10.0]]), 0, 50.0, 1.0, 2, [])
    outline = house.polygon()
    front = shapely.box(50.0 - blocked_m, 0.0, 50.0 + blocked_m, 30.0) if blocked_m else shapely.Polygon()
    blocked = shapely.union(front, outline.buffer(cars.BUILDING_CLEAR_M, join_style="mitre"))
    surfaces = way.line().buffer(drawn)
    cars._drive(h, st, outline, surfaces, surfaces, blocked, None)
    assert bool(h.spots) == found
    if found:
        first = math.ceil((blocked_m + cars.DRIVE_W_M / 2) / cars.DRIVE_STEP_M) * cars.DRIVE_STEP_M
        assert h.spots[0][0][0] == pytest.approx(50.0 - first)


def test_a_household_parks_at_its_own_kerb_first_then_round_the_corner_within_reach():
    """Its own street's kerbs (its own side first), then another street's within KERB_REACH_M of its door, where along
    that one the door is; one further off is not offered."""
    def street(wid, y):
        way = Way(wid, {"highway": "residential"}, [(0.0, y), (100.0, y)])
        return cars.Street(way, way.line(), 2.75)
    a, b, c = street(1, 0.0), street(2, 30.0), street(3, -8.0 + cars.KERB_REACH_M + 1.0)
    kb = {(0, 1.0): cars.Kerb(a, 1.0), (0, -1.0): cars.Kerb(a, -1.0), (1, 1.0): cars.Kerb(b, 1.0),
          (1, -1.0): cars.Kerb(b, -1.0), (2, -1.0): cars.Kerb(c, -1.0)}
    house = Way(9, {"building": "house"}, [(45.0, -8.0), (55.0, -8.0), (55.0, -16.0), (45.0, -16.0), (45.0, -8.0)])
    h = cars.Home(house, np.array([[49.5, -8.0], [50.5, -8.0]]), 0, 50.0, -1.0, 3, [])
    got = cars._kerbs_near(kb, h)
    assert [(k.street.way.id, k.side) for k, _ in got] == [(1, -1.0), (1, 1.0), (2, -1.0), (2, 1.0)]
    assert [s for _, s in got] == pytest.approx([50.0] * 4)


@pytest.mark.parametrize("case", ["notched", "paved", "boxed"])
def test_a_kerb_car_stands_wholly_on_the_carriageway_drawn_off_its_paving_in_its_region(case):
    """The nearest free place along the kerb to the door, refused where the carriageway drawn is cut back (a build-out)
    or paving reaches onto it, or where its middle lies outside the region's half-open box (the region east of
    x = 50.01 here); a tie goes to the place before the door."""
    way = Way(1, {"highway": "residential"}, [(0.0, 0.0), (100.0, 0.0)])
    st = cars.Street(way, way.line(), 2.75)
    box = shapely.box(44.0, -2.8, 56.0, -1.5)
    carriageway = st.body().difference(box) if case == "notched" else st.body()
    paved = box if case == "paved" else shapely.Polygon()
    region = _region_at(0.0, 0.0)
    if case == "boxed":
        region = Region(id="t", name="t", min_e=50.01, min_n=-200, max_e=200, max_n=200, origin_e=0.0, origin_n=0.0,
                        mesh_spacing_m=2.0)
    house = Way(9, {"building": "house"}, [(45.0, -8.0), (55.0, -8.0), (55.0, -16.0), (45.0, -16.0), (45.0, -8.0)])
    h = cars.Home(house, np.array([[49.5, -8.0], [50.5, -8.0]]), 0, 50.0, -1.0, 1, [])
    kerb = cars.Kerb(st, -1.0)
    c, nose = cars._kerb_spot([(kerb, 50.0)], h, 2, carriageway, paved, region)
    _, length, width, *_ = cars.BODIES[2]
    if case == "boxed":
        assert c[0] == pytest.approx(50.0 + cars.KERB_STEP_M)
    else:
        s = 44.0 - length / 2
        assert c[0] == pytest.approx(math.floor(s / cars.KERB_STEP_M) * cars.KERB_STEP_M, abs=1e-6)
    assert c[1] == pytest.approx(-2.75 + cars.KERB_GAP_M + width / 2) and tuple(nose) == pytest.approx((-1.0, 0.0))


def test_only_residential_unclassified_and_living_streets_take_kerb_cars():
    for highway, kept in (("residential", True), ("unclassified", True), ("living_street", True), ("tertiary", False),
                          ("primary", False), ("service", False)):
        way = Way(1, {"highway": highway}, [(0.0, 0.0), (100.0, 0.0)])
        assert bool(cars.kerbs([cars.Street(way, way.line(), 2.75)], [0], [way], [], _drawn([way]))) == kept, highway


def test_a_crossing_or_stop_by_the_street_closes_15_m_of_both_kerbs():
    """A bus stop mapped on the pavement, 4 m past the kerb, closes both kerbs 15 m either side of it; a crossing on the
    centreline too; one 6 m past the kerb (on another street) none."""
    way = Way(1, {"highway": "residential"}, [(0.0, 0.0), (300.0, 0.0)])
    pts = [(60.0, -(2.75 + 4.0), {"highway": "bus_stop"}), (130.0, 0.0, {"highway": "crossing"}),
           (220.0, 2.75 + 6.0, {"highway": "bus_stop"})]
    kb = cars.kerbs([cars.Street(way, way.line(), 2.75)], [0], [way], pts, _drawn([way]))
    for kerb in kb.values():
        for at in (60.0, 130.0):
            assert not kerb.free(at - 15.0 + 0.1, 0.1) and not kerb.free(at + 15.0 - 0.1, 0.1)
            assert kerb.free(at - 15.0 - 0.1, 0.1) and kerb.free(at + 15.0 + 0.1, 0.1)
        assert kerb.free(220.0, 30.0)


def test_each_bodys_wheels_stand_inside_it_where_a_cars_do():
    """D157.6: every body's half wheelbase is 0.29-0.33 of its length (a car's axles, not its bumpers: a Fiesta's
    2.49 m wheelbase on 4.07 m, a Transit Custom's 2.93 on 4.97) and its half track (width - 0.2) / 2, the tyres'
    middles Unreal draws; the manifest publishes both."""
    for name, length, width, _, _, half_wb, half_track in cars.BODIES:
        assert 0.29 * length <= half_wb <= 0.33 * length, name
        assert half_track == pytest.approx((width - 0.2) / 2, abs=1e-9), name


def test_the_rules_numbers_are_d157_1s():
    """Rule 243 as D157.1 reads it: 10 m of a junction, 15 m of a crossing or stop, a bend turning 30 degrees over 20 m,
    a mouth's metre, 0.25 m off the kerb, two sides from 7.5 m, a door's car within 50 m."""
    assert (cars.JUNCTION_M, cars.CROSSING_M, cars.BEND_M, cars.BEND_DEG, cars.BEND_STEP_M) == (10.0, 15.0, 20.0, 30.0, 1.0)
    assert (cars.MOUTH_M, cars.KERB_GAP_M, cars.TWO_SIDES_M, cars.KERB_REACH_M, cars.CAR_GAP_M) == (1.0, 0.25, 7.5, 50.0, 1.0)


def test_a_kerb_car_stands_wholly_on_its_line_and_in_the_regions_half_open_box():
    """A kerb line ends where its drawn carriageway does (a deck, a split, the reach): no car's span leaves it. A car's
    middle on the box's max edge is the next region's; on its min edge, this one's."""
    st = cars.Street(Way(9, {"highway": "residential"}, [(0.0, 0.0), (30.0, 0.0)]),
                     shapely.LineString([(0.0, 0.0), (30.0, 0.0)]), 2.75)
    kerb = cars.Kerb(st, -1.0)
    assert kerb.free(2.0, 4.0) and kerb.free(28.0, 4.0) and kerb.free(15.0, 30.0)
    assert not kerb.free(1.9, 4.0) and not kerb.free(28.1, 4.0) and not kerb.free(15.0, 30.1)
    region = _region()
    assert cars._mine(region, (region.min_e, region.min_n)) and cars._mine(region, (region.max_e - 1e-6, N0))
    assert not cars._mine(region, (region.max_e, N0)) and not cars._mine(region, (E0, region.max_n))
    assert not cars._mine(region, (region.min_e - 1e-6, N0))


def test_crossings_and_bus_stops_are_read_and_shifted_as_the_osm_is(tmp_path):
    from vuckfield.region import bng_to_lonlat

    def node(i, de, tags):
        lon, lat = bng_to_lonlat(E0 + de, N0)
        return (f'<node id="{i}" lat="{lat:.9f}" lon="{lon:.9f}">'
                + "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items()) + "</node>")
    kinds = [{"highway": "crossing"}, {"highway": "bus_stop"}, {"public_transport": "platform", "bus": "yes"},
             {"public_transport": "platform", "train": "yes"}, {"highway": "traffic_signals"}, {}]
    path = tmp_path / "map.osm"
    path.write_text('<?xml version="1.0"?><osm version="0.6">' + "".join(node(i + 1, 10.0 * i, t)
                                                                          for i, t in enumerate(kinds)) + "</osm>")
    assert [cars.keeps_clear(t) for t in kinds] == [True, True, True, False, False, False]

    class Shift:
        def at(self, e, n):
            return np.full(np.shape(e), 1.5), np.full(np.shape(n), -2.0)
    got = cars.stops(path, Shift())
    assert [t for _, _, t in got] == kinds[:3]
    for (e, n, _), i in zip(got, range(3)):
        assert e == pytest.approx(E0 + 10.0 * i + 1.5, abs=1e-3) and n == pytest.approx(N0 - 2.0, abs=1e-3)


def test_a_door_faces_the_public_street_before_a_service_way_in_front_of_it():
    def street(wid, highway, y):
        way = Way(wid, {"highway": highway}, [(-50.0, y), (50.0, y)])
        return cars.Street(way, way.line(), 1.75 if highway == "service" else 2.75)
    sts = [street(1, "service", -6.0), street(2, "residential", -15.0)]
    assert cars._facing_street(np.array([0.0, 0.0]), np.array([0.0, -1.0]), sts, [s.body() for s in sts]) == 1
    assert cars._facing_street(np.array([0.0, 0.0]), np.array([0.0, -1.0]), sts[:1], [sts[0].body()]) == 0


def test_every_households_first_car_takes_the_kerb_before_any_households_second():
    def home(wid, s, spots, n):
        return cars.Home(Way(wid, {}, []), np.zeros((2, 2)), 0, s, -1.0, n, [None] * spots)
    a, b, c = home(1, 10.0, 2, 3), home(2, 50.0, 0, 2), home(3, 30.0, 0, 1)
    assert [(k, h.way.id) for k, h in cars.kerb_order([a, b, c])] == [(0, 3), (0, 2), (1, 2), (2, 1)]


def test_occupancy_by_access():
    assert [cars.occupancy(Way(1, tags, [])) for tags in ({"access": "customers"}, {"access": "private"}, {},
                                                           {"access": "yes"})] == [0.6, 0.75, 0.7, 0.7]


@pytest.mark.parametrize("closed_to, found", [(130.0, True), (140.0, False)])
def test_a_kerb_car_stands_within_reach_of_its_door(closed_to, found):
    """A door 30 m back from the street: the kerb is closed from 0 to `closed_to`, so the nearest free place is
    32.25 m or 42.25 m along from it; that is 43 m or 51 m from the door: only the first is within KERB_REACH_M."""
    way = Way(1, {"highway": "residential"}, [(0.0, 0.0), (200.0, 0.0)])
    st = cars.Street(way, way.line(), 2.75)
    kerb = cars.Kerb(st, -1.0)
    kerb.forbid(0.0, closed_to)
    house = Way(9, {"building": "house"}, [(95.0, -30.0), (105.0, -30.0), (105.0, -38.0), (95.0, -38.0), (95.0, -30.0)])
    h = cars.Home(house, np.array([[99.5, -30.0], [100.5, -30.0]]), 0, 100.0, -1.0, 1, [])
    spot = cars._kerb_spot([(kerb, 100.0)], h, 2, st.body(), shapely.Polygon(), _region_at(0.0, 0.0))
    assert (spot is not None) == found
    if found:
        assert spot[0][0] == pytest.approx(closed_to + 2.25) and math.hypot(*(spot[0] - (100.0, -30.0))) < 50.0


@pytest.mark.parametrize("deg", [17.0, 107.0, 241.0])
def test_kerb_cars_keep_rule_243_on_the_side_with_room(deg):
    """Main Street is 5.5 m wide: cars at one kerb only, the side with more room once the drives' mouths are out (the
    south: the north's four drives take theirs, though it has more doors), with the traffic (UK: south of a way running
    east, nose west), 0.25 m off the kerb. None within 10 m of the side street's mouth (opposite it here: the street is
    too narrow to pass a car there), nor of a dead end, nor within 15 m of the crossing, nor across the south path's
    mouth (1 m either side); each wholly on the carriageway drawn, off the paving, a metre clear of the next."""
    wanted = {wid: 3 for wid in HOUSES}
    out, stats, plan, to_bng, along, houses = _scene(deg, wanted)
    kerb = _where(out, "kerb")
    assert len(kerb) >= 12, stats
    side = shapely.LineString([to_bng(0, 0), to_bng(0, 60)]).buffer(2.75)
    path = shapely.LineString([to_bng(-60, -2.75), to_bng(-60, -40)]).buffer(0.9)
    main = Way(1, {}, [to_bng(-100, 0), to_bng(0, 0), to_bng(100, 0)])
    lo, hi = (s - 100.0 for s in _drawn_mouth(cars.Street(main, main.line(), 2.75), 1.0, plan.roads_near, to_bng(0, 0)))
    assert -2.75 - cars.FILLET_M <= lo < -2.75 and 2.75 < hi <= 2.75 + cars.FILLET_M  # the side street's, as drawn
    for c in kerb:
        x, y = _local(along, c)
        fp = c.footprint()
        _, length, width, *_ = cars.BODIES[c.body]
        assert abs(y + 2.75 - cars.KERB_GAP_M - width / 2) < 1e-6, (x, y)   # the south kerb, 0.25 m off it
        assert float(np.dot(c.nose, along)) < -1 + 1e-9                   # with the traffic
        assert (x + length / 2 <= lo - cars.JUNCTION_M + 1e-6
                or x - length / 2 >= hi + cars.JUNCTION_M - 1e-6)                   # opposite the junction's mouth
        assert abs(x) + length / 2 <= 100 - cars.JUNCTION_M + 1e-6         # the dead ends
        assert abs(x + 35.0) - length / 2 >= cars.CROSSING_M - 1e-6        # the crossing
        assert fp.distance(path) >= cars.MOUTH_M - 1e-6                    # the path's mouth
        assert plan.roads_near.buffer(1e-3).contains(fp)
        assert fp.intersection(plan.paved_near).area < 1e-6
        assert fp.distance(side) > 0
    xs = sorted((_local(along, c)[0], cars.BODIES[c.body][1]) for c in kerb)
    for (xa, la), (xb, lb) in zip(xs, xs[1:]):
        assert xb - lb / 2 - (xa + la / 2) >= cars.CAR_GAP_M - 1e-6
    fps = [c.footprint() for c in out]
    tree = shapely.STRtree(fps)
    assert not [(i, j) for i, j in zip(*tree.query(fps, predicate="intersects")) if i < j]
    placed = len(kerb) + len(_where(out, "drive"))
    assert stats["placed"]["kerb"] == len(kerb)
    assert stats["kerb_unplaced"] + placed == stats["wanted"] == 3 * len(HOUSES)
    # each nearest its own door: the shallow houses' cars stand within KERB_REACH_M of it
    for c in kerb:
        house = next(h for h in houses if h.id == c.owner)
        assert Point(c.e, c.n).distance(house.polygon()) <= cars.KERB_REACH_M


@pytest.mark.parametrize("deg", [17.0, 241.0])
def test_a_wide_street_takes_cars_on_both_sides_clear_of_the_drives(deg):
    """8 m of carriageway leaves a lane between two rows of cars: each house's kerb cars at its own kerb, with the
    traffic on that side, and never across a drive's mouth (a metre either side of it): the north's four drives, whose
    households want a third car each, stand in front of them."""
    wanted = {101: 3, 102: 3, 103: 3, 104: 3, 201: 2, 202: 2}
    out, stats, plan, to_bng, along, houses = _scene(deg, wanted, wide=True, crossing=False)
    kerb = _where(out, "kerb")
    north = [c for c in kerb if _local(along, c)[1] > 0]
    south = [c for c in kerb if _local(along, c)[1] < 0]
    assert {c.owner for c in north} == set(NORTH_DEEP) and {c.owner for c in south} == set(SOUTH_TERRACE)
    for c in north:
        assert float(np.dot(c.nose, along)) > 1 - 1e-9
        _, length, width, *_ = cars.BODIES[c.body]
        x, y = _local(along, c)
        assert abs(y - (4.0 - cars.KERB_GAP_M - width / 2)) < 1e-6
        for d in _where(out, "drive"):  # every drive's spot, a metre either side of its width along the street
            dx = _local(along, d)[0]
            assert abs(x - dx) >= length / 2 + cars.DRIVE_W_M / 2 + cars.MOUTH_M - 1e-6
    for c in south:
        assert float(np.dot(c.nose, along)) < -1 + 1e-9


def test_a_narrow_streets_side_is_the_one_with_room_and_on_a_tie_its_right():
    st = cars.Street(Way(9, {"highway": "residential"}, [(0.0, 0.0), (100.0, 0.0)]),
                     shapely.LineString([(0.0, 0.0), (100.0, 0.0)]), 2.75)
    left, right = cars.Kerb(st, 1.0), cars.Kerb(st, -1.0)
    assert left.room() == right.room() == int((100 + cars.CAR_GAP_M) // (cars.ROOM_CAR_M + cars.CAR_GAP_M))
    assert list(cars.one_side({(0, 1.0): left, (0, -1.0): right})) == [(0, -1.0)]
    right.forbid(10.0, 30.0)
    assert list(cars.one_side({(0, 1.0): left, (0, -1.0): right})) == [(0, 1.0)]
    left.forbid(-5.0, 4.0)
    left.forbid(3.0, 40.0)  # overlapping stretches count once
    assert left.room() == int((60 + cars.CAR_GAP_M) // (cars.ROOM_CAR_M + cars.CAR_GAP_M))
    short = cars.Kerb(cars.Street(st.way, shapely.LineString([(0.0, 0.0), (26.5, 0.0)]), 2.75), 1.0)
    assert short.room() == 5  # five 4.4 m cars and the four metres between them (26 m) and half a metre
    wide = cars.Street(st.way, st.line, 4.0)
    a, b = cars.Kerb(wide, 1.0), cars.Kerb(wide, -1.0)
    b.forbid(0.0, 90.0)
    assert sorted(cars.one_side({(0, 1.0): a, (0, -1.0): b})) == [(0, -1.0), (0, 1.0)]


def _drawn_mouth(st: cars.Street, side: float, roads, node, reach: float = 16.0):
    """Where the drawn tarmac lies past a kerb's line (by 0.02 m, read every 0.05 m) off the street's own surface,
    within `reach` of the node: (first, last) along the street, or None."""
    ss = np.arange(0.0, st.line.length, 0.05)
    q, t = st.at(ss)
    x = q + cars._left(t) * side * (st.half + 0.02)
    own = st.line.buffer(st.half + 0.01, quad_segs=16)
    drawn = (shapely.contains_xy(roads, x[:, 0], x[:, 1]) & ~shapely.contains_xy(own, x[:, 0], x[:, 1])
             & (np.hypot(*(x - np.asarray(node)).T) < reach))
    return (float(ss[drawn][0]), float(ss[drawn][-1])) if drawn.any() else None


def _margins(st: cars.Street, kerb: cars.Kerb, plan, node, mouth=None) -> list[tuple[float, float]]:
    """How far the kerb is closed before and after a mouth (default: its own as streets.plan draws it, `_drawn_mouth`;
    none drawn: []); a closure the line's end cuts counts as reaching on; none holding the mouth: (0, 0)."""
    m = mouth if mouth is not None else _drawn_mouth(st, kerb.side, plan.roads_near, node)
    if m is None:
        return []
    a, b = m
    merged = []
    for lo, hi in sorted(kerb.forbidden):
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    lo, hi = next(((lo, hi) for lo, hi in merged if lo <= a and hi >= b), (a, b))
    return [(a - lo if lo > 0.0 else np.inf, hi - b if hi < st.line.length else np.inf)]


def _just_past(got) -> bool:
    """Every margin JUNCTION_M, to within the reading's step (a closure the line's end cuts reaches on)."""
    return bool(got) and all(m == np.inf or cars.JUNCTION_M - 1e-6 <= m <= cars.JUNCTION_M + cars.MOUTH_STEP_M + 1e-6
                             for ms in got for m in ms)


def _both_mouths(st, plan, node):
    """The span of both kerbs' drawn mouths: what a street too narrow for two sides closes on each."""
    ms = [m for side in (1.0, -1.0) if (m := _drawn_mouth(st, side, plan.roads_near, node)) is not None]
    return min(a for a, _ in ms), max(b for _, b in ms)


@pytest.mark.parametrize("half", [2.75, 4.0])
def test_a_junction_closes_10_m_past_its_mouth_as_drawn_and_opposite_it_on_a_narrow_street(half):
    """A side street (5.5 m) meets from the north at x = 50: the north kerb is closed JUNCTION_M either side of its
    mouth as streets.plan draws it (where the drawn tarmac leaves the kerb's line: about the corners' kerb radius,
    streets.FILLET_M, past the side street's edges at x = 47.25 and 52.75), and no further; the south kerb opposite it
    too where the street is under TWO_SIDES_M, and open where it is wider."""
    main = Way(1, {"highway": "residential", "width": str(2 * half)}, [(0.0, 0.0), (50.0, 0.0), (100.0, 0.0)])
    side = Way(2, {"highway": "residential"}, [(50.0, 0.0), (50.0, 40.0)])
    plan = streets.plan([main, side], [], [], _region_at(50.0, 0.0))
    st = cars.Street(main, main.line(), half)
    kb = cars.kerbs([st], [0], [main, side], [], plan.roads_near)
    north, south = kb[(0, 1.0)], kb[(0, -1.0)]
    a, b = _drawn_mouth(st, 1.0, plan.roads_near, (50.0, 0.0))
    reach = 2.75 + cars.FILLET_M  # the fillet's tangent point; read 0.02 m off the line, a little inside it
    assert 50.0 - reach <= a < 50.0 - reach + 0.6 and 50.0 + reach - 0.6 < b <= 50.0 + reach, (a, b)
    assert _drawn_mouth(st, -1.0, plan.roads_near, (50.0, 0.0)) is None
    for kerb in [north, south] if 2 * half < cars.TWO_SIDES_M else [north]:
        got = _margins(st, kerb, plan, (50.0, 0.0), (a, b))
        assert _just_past(got), (kerb.side, got)
    if 2 * half >= cars.TWO_SIDES_M:
        assert south.free(50.0, 2 * (reach + cars.JUNCTION_M))


def test_a_driveway_at_a_junctions_node_closes_only_its_mouth():
    """A driveway from the node where a side street meets an 8 m street is a mouth (a metre past its edges), not a
    junction, though the drawing rounds its corners as a junction's: the far kerb stays open past it."""
    main = Way(1, {"highway": "residential", "width": "8"}, [(0.0, 0.0), (50.0, 0.0), (100.0, 0.0)])
    side = Way(2, {"highway": "residential"}, [(50.0, 0.0), (50.0, 40.0)])
    drive = Way(3, {"highway": "service", "service": "driveway"}, [(50.0, 0.0), (50.0, -15.0)])
    st = cars.Street(main, main.line(), 4.0)
    plan = streets.plan([main, side, drive], [], [], _region_at(50.0, 0.0))
    assert _drawn_mouth(st, -1.0, plan.roads_near, (50.0, 0.0)) is not None  # the drive's rounded corners
    kb = cars.kerbs([st], [0], [main, side, drive], [], plan.roads_near)
    south = kb[(0, -1.0)]
    m = 1.75 + cars.MOUTH_M  # a driveway's half width and the mouth's margin
    assert not south.free(50.0 - m + 0.1, 0.1) and not south.free(50.0 + m - 0.1, 0.1)
    assert south.free(50.0 - m - 0.1, 0.1) and south.free(50.0 + m + 0.1, 0.1)


@pytest.mark.parametrize("turn", [23.0, 77.0])
@pytest.mark.parametrize("deg", [45.0, 60.0, 120.0])
def test_a_skewed_junction_closes_10_m_past_its_mouth_as_drawn(deg, turn):
    """A side street leaving a 5.5 m street at 45, 60 or 120 degrees (a real origin, turned): each kerb is closed
    JUNCTION_M past the mouth as streets.plan draws it, and no further: its fillets reach further along the kerb in an
    acute corner, less in an obtuse one, and at some bearings one is not drawn at all (#169); the far kerb opposite it
    too."""
    to_bng, _ = _frame(turn)
    a = math.radians(deg)
    node = to_bng(0, 0)
    main = Way(1, {"highway": "residential"}, [to_bng(-100, 0), node, to_bng(100, 0)])
    side = Way(2, {"highway": "residential"}, [node, to_bng(40 * math.cos(a), 40 * math.sin(a))])
    st = cars.Street(main, main.line(), 2.75)
    plan = streets.plan([main, side], [], [], _region())
    kb = cars.kerbs([st], [0], [main, side], [], plan.roads_near)
    mouth = _both_mouths(st, plan, node)
    got = [m for kerb in kb.values() for m in _margins(st, kerb, plan, node, mouth)]
    assert _just_past(got), got


@pytest.mark.parametrize("shape", ["through", "through back", "vee", "arc", "arc inside", "bent ahead", "bent back"])
def test_a_junction_on_a_curve_or_a_way_through_it_closes_10_m_past_its_mouth_as_drawn(shape):
    """Junctions off the plain T (a real origin, turned 23 degrees), each kerb closed JUNCTION_M past the mouth as
    streets.plan draws it (both kerbs' mouths: the street is too narrow for two sides), and no further:
    - a street ending where another way passes through the node and turns, both its branches on the street's left (drawn
      either way);
    - a street crossed by a way through the node whose two branches leave on its left at 40 and 150 degrees;
    - a street curving through the node (radius 60 m, the node 50 m along), a side road 60 degrees off it on the
      outside; and on the inside of a 40 m curve, where the kerb turns towards the side road past the node;
    - a side road bending within 4 m of the node (70 to 20 degrees off the street; 90 to 130), which no one reading
      of its direction gets right (buildings-s23's probe_bent.py: 1, 5 and 20 m are each short somewhere)."""
    to_bng, _ = _frame(23.0)
    tags = {"highway": "residential"}
    node = to_bng(0, 0)
    if shape.startswith("through"):
        d = math.radians(15.0)
        main = Way(1, tags, [to_bng(0, 80), node])
        coords = [to_bng(80, 0), node, to_bng(60 * math.sin(d), -60 * math.cos(d))]
        other = Way(2, tags, coords[::-1] if shape == "through back" else coords)
    elif shape == "vee":
        main = Way(1, tags, [to_bng(-100, 0), node, to_bng(100, 0)])
        other = Way(2, tags, [to_bng(40 * math.cos(math.radians(40)), 40 * math.sin(math.radians(40))), node,
                              to_bng(40 * math.cos(math.radians(150)), 40 * math.sin(math.radians(150)))])
    elif shape.startswith("arc"):
        r, a = (60.0, -60.0) if shape == "arc" else (40.0, 60.0)
        ts = (np.arange(0.0, 120.1, 2.0) - 50.0) / r  # the node at t = 0
        main = Way(1, tags, [to_bng(r * math.sin(t), r - r * math.cos(t)) for t in ts])
        other = Way(2, tags, [node, to_bng(40 * math.cos(math.radians(a)), 40 * math.sin(math.radians(a)))])
    else:
        (a, b, r) = (70.0, 20.0, 4.0) if shape == "bent ahead" else (90.0, 130.0, 3.0)
        a, b = math.radians(a), math.radians(b)
        bend = (r * math.cos(a), r * math.sin(a))
        main = Way(1, tags, [to_bng(-100, 0), node, to_bng(100, 0)])
        other = Way(2, tags, [node, to_bng(*bend), to_bng(bend[0] + 40 * math.cos(b), bend[1] + 40 * math.sin(b))])
    st = cars.Street(main, main.line(), 2.75)
    plan = streets.plan([main, other], [], [], _region())
    kb = cars.kerbs([st], [0], [main, other], [], plan.roads_near)
    mouth = _both_mouths(st, plan, node)
    got = [m for side in (1.0, -1.0) for m in _margins(st, kb[(0, side)], plan, node, mouth)]
    assert _just_past(got), got


@pytest.mark.parametrize("short_m,deg", [(3.0, 23.0), (6.0, 0.0), (6.0, 23.0), (9.0, 23.0)])
def test_a_way_the_drawing_merges_into_the_street_closes_10_m_past_the_merge(short_m, deg):
    """An 8 m street (two sides) with a side street leaving north at its node, and a service way ending short_m short
    of its south kerb 8 m east of the node, not at it (Belmont Road's service ways 152223055 and 152223047, which end
    3.5-5 m short): 3 or 6 m short, streets._fillet's closing round the node merges it into the street, and the south
    kerb is closed JUNCTION_M past the tarmac drawn past it, and no further; 9 m short, past what the closing bridges
    (2 FILLET_M), nothing is drawn past the south kerb and it stays open. A real origin, turned."""
    to_bng, _ = _frame(deg)
    node = to_bng(0, 0)
    main = Way(1, {"highway": "residential", "width": "8"}, [to_bng(-100, 0), node, to_bng(100, 0)])
    side = Way(2, {"highway": "residential"}, [node, to_bng(0, 40)])
    end, x = -4.0 - short_m - 3.5 / 2, 8.0 if short_m < 8 else 4.0  # a service way is 3.5 m wide; its end within the
    service = Way(3, {"highway": "service"}, [to_bng(x, end), to_bng(x, -60.0)])  # closing's 16 m disk round the node
    ways = [main, side, service]
    st = cars.Street(main, main.line(), 4.0)
    plan = streets.plan(ways, [], [], _region())
    kb = cars.kerbs([st], [0], ways, [], plan.roads_near)
    south = kb[(0, -1.0)]
    mouth = _drawn_mouth(st, -1.0, plan.roads_near, node)
    if short_m < 2 * streets.FILLET_M:
        assert mouth is not None and mouth[1] - mouth[0] > 3.0, mouth
        assert _just_past(_margins(st, south, plan, node)), _margins(st, south, plan, node)
    else:
        assert mouth is None and south.free(100.0, 60.0)


@pytest.mark.parametrize("far_m", [12.0, 16.0])
def test_tarmac_joined_to_a_carriageway_beyond_the_closings_reach_is_no_mouth(far_m):
    """A driveway from a node of an 8 m street runs south to a service way across its end: 12 m off the street's middle
    (6.25 m from the kerb to the service way's edge), the closing merges the service way into the street along 30 m,
    a mouth closed JUNCTION_M past; 16 m off (10.25 m: past JOIN_M, 2 FILLET_M, what the closing bridges) the drawn
    tarmac past the kerb joins it only along the driveway, which is no junction: the south kerb is closed only across
    the driveway's mouth (MOUTH_M past its edges)."""
    to_bng, _ = _frame(23.0)
    node = to_bng(0, 0)
    main = Way(1, {"highway": "residential", "width": "8"}, [to_bng(-100, 0), node, to_bng(100, 0)])
    drive = Way(2, {"highway": "service", "service": "driveway"}, [node, to_bng(0, -far_m)])
    service = Way(3, {"highway": "service"}, [to_bng(-30, -far_m), to_bng(0, -far_m), to_bng(30, -far_m)])
    ways = [main, drive, service]
    st = cars.Street(main, main.line(), 4.0)
    plan = streets.plan(ways, [], [], _region())
    kb = cars.kerbs([st], [0], ways, [], plan.roads_near)
    south = kb[(0, -1.0)]
    mouth = _drawn_mouth(st, -1.0, plan.roads_near, node, reach=40.0)
    if far_m < 14.0:
        assert mouth[1] - mouth[0] > 20.0, mouth  # the service way drawn joined to the street
        assert _just_past(_margins(st, south, plan, node, mouth)), _margins(st, south, plan, node, mouth)
    else:
        m = 1.75 + cars.MOUTH_M
        assert mouth is not None and not south.free(100.0, 2 * m - 0.2)  # the drive's own mouth only
        assert south.free(100.0 - m - 5.1, 10.0) and south.free(100.0 + m + 5.1, 10.0), south.forbidden


@pytest.mark.parametrize("deg", [23.0, 77.0])
def test_a_narrow_streets_far_kerb_is_closed_opposite_a_mouth_and_no_further(deg):
    """A 5.5 m street (one side) with a side street leaving north at its node and a driveway leaving south 6 m along:
    the south kerb is closed JUNCTION_M past the side street's drawn mouth, as the north is, and not carried on along
    the driveway's drawn mouth and corners (a driveway is no junction; its mouth is closed MOUTH_M past its edges)."""
    to_bng, _ = _frame(deg)
    node = to_bng(0, 0)
    main = Way(1, {"highway": "residential"}, [to_bng(-100, 0), node, to_bng(6, 0), to_bng(100, 0)])
    side = Way(2, {"highway": "residential"}, [node, to_bng(0, 40)])
    drive = Way(3, {"highway": "service", "service": "driveway"}, [to_bng(6, 0), to_bng(6, -15)])
    ways = [main, side, drive]
    st = cars.Street(main, main.line(), 2.75)
    plan = streets.plan(ways, [], [], _region())
    kb = cars.kerbs([st], [0], ways, [], plan.roads_near)
    a, b = _drawn_mouth(st, 1.0, plan.roads_near, node)
    c, d = _drawn_mouth(st, -1.0, plan.roads_near, to_bng(6, 0))
    assert c < b + 0.5 and d > b + 4.0, (a, b, c, d)  # the driveway's corners run on past the side street's mouth
    for side_ in (1.0, -1.0):
        assert _just_past(_margins(st, kb[(0, side_)], plan, node, (a, b))), (side_, kb[(0, side_)].forbidden)


@pytest.mark.parametrize("c_off", [4.0, 8.0])
def test_the_drawings_rounding_of_the_streets_turn_into_the_next_way_joins_no_side_road_on_it(c_off):
    """An 8 m street (two sides) continuing into another 8 m way that turns 25 degrees right at their node (only the
    two meet there), a side road leaving that way on the outside of the turn c_off m along it: the closing round the
    side road's node rounds the turn's inside, past the street's south kerb, and that tarmac runs on into the next
    way's, which joins the side road's; but the next way is the street's own carried on, so the south kerb's rounding
    is no mouth and it stays open up to the node (rv157j's finding 3)."""
    to_bng, _ = _frame(23.0)
    node = to_bng(0, 0)
    t = math.radians(-25.0)
    tags = {"highway": "residential", "width": "8"}
    a = Way(1, tags, [to_bng(-100, 0), node])
    cx, cy = c_off * math.cos(t), c_off * math.sin(t)
    b = Way(2, tags, [node, to_bng(cx, cy), to_bng(100 * math.cos(t), 100 * math.sin(t))])
    c = Way(3, {"highway": "residential"}, [to_bng(cx, cy), to_bng(cx - 40 * math.sin(t), cy + 40 * math.cos(t))])
    ways = [a, b, c]
    st = cars.Street(a, a.line(), 4.0)
    plan = streets.plan(ways, [], [], _region())
    assert _drawn_mouth(st, -1.0, plan.roads_near, node) is not None  # the turn's inside, rounded
    kb = cars.kerbs([st], [0], ways, [], plan.roads_near)
    assert kb[(0, -1.0)].free(100.0 - 44.9, 89.8), kb[(0, -1.0)].forbidden  # from the dead end's 10 m to the node


@pytest.mark.parametrize("drawn", ["on", "in", "out", "back"])
@pytest.mark.parametrize("through", [False, True])
def test_a_wider_way_continuing_the_street_is_no_junction_unless_a_third_meets_there(through, drawn):
    """A 5.5 m street running straight on, at a node 100 m along, into an 8 m way (the two ways drawn on through the
    node, both into it, both out of it, or back): the wider way's round end is drawn past both kerbs for the last
    2.9 m, but only the two meet, so it is no mouth, and the kerbs stay open up to the node (the next way's surface
    counts again from STREET_DEPTH_M round the node, which its end lies within here). With a side road at that node too,
    the drawn tarmac past the kerbs is a junction's: closed JUNCTION_M past it."""
    to_bng, _ = _frame(23.0)
    node = to_bng(0, 0)
    first = [to_bng(-100, 0), node] if drawn in ("on", "in") else [node, to_bng(-100, 0)]
    second = [node, to_bng(100, 0)] if drawn in ("on", "out") else [to_bng(100, 0), node]
    main = Way(1, {"highway": "residential"}, first)
    wide = Way(2, {"highway": "residential", "width": "8"}, second)
    ways = [main, wide] + ([Way(3, {"highway": "service"}, [node, to_bng(0, -40)])] if through else [])
    line = shapely.LineString([to_bng(-100, 0), node])  # the street's line runs into the node, however its way runs
    st = cars.Street(main, line, 2.75)
    plan = streets.plan(ways, [], [], _region())
    kb = cars.kerbs([st], [0], ways, [], plan.roads_near)
    a, b = _drawn_mouth(st, 1.0, plan.roads_near, node)
    assert a < 97.3 and b > 99.9 and (through or a > 97.0), (a, b)  # the round end, from 2.9 m short of the node
    mouth = _both_mouths(st, plan, node)  # too narrow for two sides: each kerb closed past both mouths
    for kerb in kb.values():
        if through:
            assert _just_past(_margins(st, kerb, plan, node, mouth)), _margins(st, kerb, plan, node, mouth)
        else:
            assert kerb.free(100.0 - 30.0, 59.9), kerb.forbidden  # open from the dead end's 10 m to the node


def test_a_kinks_rounding_just_before_a_side_roads_corner_does_not_carry_its_closure():
    """An 8 m street turning 25 degrees left at a vertex 10 m before a side road's node, the side road leaving on the
    turn's inside (north): the closing rounds the turn's inside 1.6 m either side of the vertex, 1.75 m short of
    where the side road's corner leaves the kerb; that rounding joins nothing, and the north kerb is closed JUNCTION_M
    before the corner, not before the rounding (Cedars Close 60887347 and Old Timbers Lane 60145712 have one)."""
    to_bng, _ = _frame(23.0)
    node = to_bng(0, 0)
    t = math.radians(25.0)
    main = Way(1, {"highway": "residential", "width": "8"},
               [to_bng(-10 - 100 * math.cos(t), 100 * math.sin(t)), to_bng(-10, 0), node, to_bng(100, 0)])
    side = Way(2, {"highway": "residential"}, [node, to_bng(0, 40)])
    st = cars.Street(main, main.line(), 4.0)
    plan = streets.plan([main, side], [], [], _region())
    kb = cars.kerbs([st], [0], [main, side], [], plan.roads_near)
    runs = [(a, b) for a, b, _ in cars._departures(st, 1.0, plan.roads_near)]
    assert len(runs) == 2 and 1.0 < runs[1][0] - runs[0][1] < 2.5 and runs[0][0] < 100.0 < runs[0][1], runs
    mouth = _drawn_mouth(st, 1.0, plan.roads_near, node, reach=8.0)  # the side road's alone
    assert abs(mouth[0] - runs[1][0]) < 1e-6, (mouth, runs)
    assert _just_past(_margins(st, kb[(0, 1.0)], plan, node, mouth)), kb[(0, 1.0)].forbidden


@pytest.mark.parametrize("deg", [23.0, 77.0])
def test_the_drawings_rounding_of_the_streets_own_kink_is_no_mouth(deg):
    """An 8 m street (two sides) turning 25 degrees right at a node, a side street leaving it north on the outside of
    the turn: streets._fillet's closing rounds the inside of the turn too, so a little tarmac is drawn past the south
    kerb there, but it joins no other carriageway (the street's own surface lies between it and the side street's,
    1.25 m off), and the south kerb stays open. Belmont Road's north kerb at its node with 60828649 has one."""
    to_bng, _ = _frame(deg)
    node = to_bng(0, 0)
    t = math.radians(-25.0)
    main = Way(1, {"highway": "residential", "width": "8"},
               [to_bng(-100, 0), node, to_bng(100 * math.cos(t), 100 * math.sin(t))])
    side = Way(2, {"highway": "residential"}, [node, to_bng(-10, 40)])
    st = cars.Street(main, main.line(), 4.0)
    plan = streets.plan([main, side], [], [], _region())
    assert _drawn_mouth(st, -1.0, plan.roads_near, node) is not None
    kb = cars.kerbs([st], [0], [main, side], [], plan.roads_near)
    assert kb[(0, -1.0)].free(100.0, 60.0)  # the node at 100 m; the dead ends' closures end 10 m in from each end
    assert _just_past(_margins(st, kb[(0, 1.0)], plan, node))


@pytest.mark.parametrize("layout", ["out", "along", "in", "short", "driveway"])
def test_a_corner_between_ways_closes_20_m_of_each_kerb(layout):
    """A 90-degree corner C where ways meet end to end (drawn out of it, through it, into it; through a 12 m way holding
    the corner; with a driveway at C): every kerb within 20 m of C, along each way and on round the corner, is closed,
    and open again a step or two past that."""
    to_bng, _ = _frame(31.0)
    tags = {"highway": "residential"}
    west, south, c = to_bng(-80.2, 0), to_bng(0, -80), to_bng(0, 0)
    ways = {"out": [[c, west], [c, south]], "along": [[west, c], [c, south]], "in": [[west, c], [south, c]],
            "short": [[west, to_bng(-6, 0)], [to_bng(-6, 0), c, to_bng(0, -6)], [to_bng(0, -6), south]],
            "driveway": [[west, c], [c, south]]}[layout]
    ways = [Way(i + 1, tags, w) for i, w in enumerate(ways)]
    extra = [Way(9, {"highway": "service", "service": "driveway"}, [c, to_bng(8, 8)])] if layout == "driveway" else []
    sts = [cars.Street(w, w.line(), 2.75) for w in ways]
    kb = cars.kerbs(sts, range(len(sts)), ways + extra, [], _drawn(ways + extra, c))
    whole = shapely.LineString([west, c, south])
    corner = whole.project(Point(c))
    for (i, side), kerb in kb.items():
        line = sts[i].line
        for s in np.arange(0.0, line.length, 0.25):
            d = abs(whole.project(Point(line.interpolate(s))) - corner)  # from C along the street
            if d < cars.BEND_M - 0.05:
                assert not kerb.free(s, 0.1), (i, side, s, d)
            elif cars.BEND_M + 2.5 < d < 60.0:
                assert kerb.free(s, 0.1), (i, side, s, d)


def test_a_mouth_closes_the_kerb_only_where_its_path_or_drive_meets_it():
    """Mouths (1 m either side): a footway crossing the street twice closes two, not the kerb between them; one ending
    with its drawn edge within MOUTH_END_M of the north kerb, with no node on the road, closes that kerb only; one whose
    edge stops 1.5 m short closes none; a driveway from a node of the street closes its own side."""
    street = Way(1, {"highway": "residential"}, [(0.0, 0.0), (30.0, 0.0), (100.0, 0.0)])
    st = cars.Street(street, street.line(), 2.75)
    ways = [street,
            Way(2, {"highway": "footway"}, [(20.0, -10.0), (20.0, 10.0), (60.0, 10.0), (60.0, -10.0)]),
            Way(3, {"highway": "footway"}, [(80.0, 2.75 + 0.9 + 0.8), (80.0, 30.0)]),
            Way(4, {"highway": "footway"}, [(70.0, -(2.75 + 0.9 + 1.5)), (70.0, -30.0)]),
            Way(5, {"highway": "service", "service": "driveway"}, [(30.0, 0.0), (30.0, 15.0)])]
    kb = cars.kerbs([st], [0], ways, [], _drawn(ways, (50.0, 0.0)))
    north, south = kb[(0, 1.0)], kb[(0, -1.0)]
    m = 0.9 + cars.MOUTH_M  # a footway's half width and the mouth's margin
    for kerb in (north, south):
        assert not kerb.free(20.0 + m - 0.1, 0.1) and not kerb.free(60.0 - m + 0.1, 0.1)
        assert kerb.free(20.0 + m + 0.1, 0.1) and kerb.free(60.0 - m - 0.1, 0.1) and kerb.free(45.0, 20.0)
    assert not north.free(80.0, 0.1) and north.free(80.0 - m - 0.1, 0.1) and south.free(80.0, 0.1)
    assert north.free(70.0, 0.1) and south.free(70.0, 0.1)
    d = 1.75 + cars.MOUTH_M
    assert not north.free(30.0 + d - 0.1, 0.1) and north.free(30.0 + d + 0.1, 0.1) and south.free(30.0, 0.1)


@pytest.mark.parametrize("two_ways", [False, True])
def test_no_kerb_car_on_a_bend(two_ways):
    """A street turning 90 degrees at a corner: no car where its line turns more than 30 degrees over 20 m (every 20 m
    holding the corner), however near the houses that want it (a terrace at the corner, a garage block at each end: no
    drive); the same where the corner joins two ways end to end. The corner lies between two readings (80.2 m along):
    the bend's readings round towards refusing."""
    to_bng, along = _frame(31.0)
    tags = {"highway": "residential", "name": "Main Street"}
    if two_ways:  # both drawn from the corner out, so each one's bend is read on the other's line carried on
        main = [Way(1, tags, [to_bng(0, 0), to_bng(-80.2, 0)]), Way(2, tags, [to_bng(0, 0), to_bng(0, -80)])]
    else:
        main = [Way(1, tags, [to_bng(-80.2, 0), to_bng(0, 0), to_bng(0, -80)])]
    houses, doors = [], {}
    for k, x in enumerate((-6.0, -14.0)):
        wid = 300 + k
        houses.append(Way(wid, {"building": "terrace"}, _box(to_bng, x - 4, 7.5, x + 4, 14.5)))
        doors[wid] = (np.array([to_bng(x - 0.5, 7.5), to_bng(x + 0.5, 7.5)]), None)
    garages = [Way(310, {"building": "garages"}, _box(to_bng, -2, 7.5, 2, 14.5)),
               Way(311, {"building": "garages"}, _box(to_bng, -22, 7.5, -18, 14.5))]
    region = _region()
    plan = streets.plan(main, houses + garages, [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    out, stats = _placed(region, plan, surfaces, houses + garages, doors, [*main, *houses, *garages], [],
                         {300: 3, 301: 3})
    kerb = _where(out, "kerb")
    assert not _where(out, "drive") and len(kerb) == 6, stats
    line = shapely.LineString([to_bng(-80.2, 0), to_bng(0, 0), to_bng(0, -80)])
    ends = []
    for c in kerb:  # the corner is at s = 80.2: every BEND_M holding it turns 90 degrees, so all within BEND_M of it
        s = line.project(Point(c.e, c.n))
        _, length, *_ = cars.BODIES[c.body]
        ends.append(abs(s - 80.2) - length / 2)
        assert ends[-1] >= cars.BEND_M - 1e-6, s
    # and no further: the readings are a metre apart, and each refuses a metre more
    assert min(ends) <= cars.BEND_M + 2.0 + cars.KERB_STEP_M + 1e-6, ends


@pytest.mark.parametrize("deg", [13.0, 200.0])
@pytest.mark.parametrize("radius,bend", [(36.0, True), (40.0, False)])
def test_a_curve_is_a_bend_by_its_turn_over_20_m(deg, radius, bend):
    """A quarter circle between two straights 60 m long: of radius 36 m it turns 31.8 degrees over any 20 m of it, a
    bend (both kerbs closed all round it, and where 20 m holding over 18.8 m of it turns more than 30 degrees); of 40 m,
    28.6 degrees, none (chords 10 m either side of a point read a curve's turn over 10 m: half of it)."""
    to_bng, _ = _frame(deg)
    arc = [(radius * math.sin(a), radius * (1 - math.cos(a))) for a in np.radians(np.arange(0.0, 90.1, 1.0))]
    pts = [(-60.0, 0.0), *arc, (radius, radius + 60.0)]
    way = Way(1, {"highway": "residential"}, [to_bng(x, y) for x, y in pts])
    st = cars.Street(way, way.line(), 2.75)
    kb = cars.kerbs([st], [0], [way], [], _drawn([way], to_bng(radius, radius)))
    assert len(kb) == 2
    a0, a1 = 60.0, way.line().length - 60.0  # the curve's ends along the line
    reach = cars.BEND_M - math.radians(cars.BEND_DEG) * radius  # past each end, 20 m still turn over 30 degrees
    for kerb in kb.values():
        assert kerb.free(a0 - 25.0, 1.0) and kerb.free(a1 + 25.0, 1.0)
        on = [kerb.free(s, 0.1) for s in np.arange(a0 - reach + 0.5, a1 + reach - 0.5, 0.25)]
        assert not any(on) if bend else all(on)
        if bend:  # and no further than the readings' step past that (the arc's 1-degree chords: 0.3 m)
            assert kerb.free(a0 - reach - 2.5, 0.1)
            assert kerb.free(a1 + reach + 2.5, 0.1)


def test_a_car_park_fills_bays_along_its_aisles():
    """Bays square to the mapped aisle, both sides, wholly inside the car park and off the aisle (drawn as a service
    road) and a building in it; filled to the access's occupancy (customers: 60 %); `capacity` caps the bays."""
    to_bng, along = _frame(23.0)
    park = Way(500, {"amenity": "parking", "access": "customers"}, _box(to_bng, 0, 0, 60, 26))
    aisle = Way(501, {"highway": "service", "service": "parking_aisle"}, [to_bng(-5, 13), to_bng(65, 13)])
    kiosk = Way(502, {"building": "kiosk"}, _box(to_bng, 40, 15, 46, 21))
    region = _region()
    plan = streets.plan([aisle], [kiosk], [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    out, stats = cars.place(region, plan, surfaces, [kiosk], [kiosk], {}, _Flat(), [park, aisle, kiosk], [], [],
                            {"streets": (), "parks": (500,)})
    lot = park.polygon()
    found = cars.bays(lot, cars.streets_of(plan), surfaces, kiosk.polygon().buffer(cars.BUILDING_CLEAR_M))
    assert stats["bays"] == len(found) == 2 * 24 - 4  # 24 a side (laid from the aisle's start at -5); the kiosk takes 4
    assert stats["placed"]["park"] == len(out) == round(0.6 * len(found))
    for c in out:
        fp = c.footprint()
        assert lot.buffer(1e-3).contains(fp)
        assert fp.intersection(plan.roads_near).area < 1e-6
        assert fp.distance(kiosk.polygon()) >= cars.BUILDING_CLEAR_M - 1e-6
        assert abs(float(np.dot(c.nose, along))) < 1e-6  # square to the aisle
    bays = [cars.rectangle(c, f, cars.BAY_L_M, cars.BAY_W_M) for c, f in found]
    tree = shapely.STRtree(bays)
    assert not [(i, j) for i, j in zip(*tree.query(bays, predicate="intersects")) if i < j
                and bays[i].intersection(bays[j]).area > 1e-6]
    north = np.array([-along[1], along[0]])
    nose_in = [float(np.dot(c.nose, north)) * (1 if _local(along, c)[1] > 13 else -1) > 0 for c in out]
    assert 0.5 < sum(nose_in) / len(nose_in) < 0.9  # NOSE_IN of them
    capped = Way(500, {**park.tags, "capacity": "10"}, park.coords)
    out2, stats = cars.place(region, plan, surfaces, [kiosk], [kiosk], {}, _Flat(), [capped, aisle, kiosk], [], [],
                             {"streets": (), "parks": (500,)})
    assert stats["bays"] == 10 and len(out2) == 6
    # a region whose box cuts the car park draws the cars whose middles it holds, the same as the whole would
    west = Region(id="w", name="w", min_e=E0 - 200, min_n=N0 - 200, max_e=E0 + 25, max_n=N0 + 200, origin_e=E0,
                  origin_n=N0, mesh_spacing_m=2.0)
    part, _ = cars.place(west, plan, surfaces, [kiosk], [kiosk], {}, _Flat(), [park, aisle, kiosk], [], [],
                         {"streets": (), "parks": (500,)})
    assert part and len(part) < len(out) and set(part) == {c for c in out if c.e < E0 + 25}


def test_bays_of_two_aisles_never_overlap():
    """Two aisles mapped 11 m apart, where a double row of bays needs 13.2: between them, one aisle's row is laid and
    the other's refused, so three rows of 24 and none lying over another."""
    to_bng, along = _frame(23.0)
    park = Way(500, {"amenity": "parking"}, _box(to_bng, 0, 0, 60, 40))
    aisles = [Way(501 + k, {"highway": "service", "service": "parking_aisle"}, [to_bng(-5, y), to_bng(65, y)])
              for k, y in enumerate((10.0, 21.0))]
    plan = streets.plan(aisles, [], [], _region())
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    found = cars.bays(park.polygon(), cars.streets_of(plan), surfaces, shapely.Polygon())
    bays = [cars.rectangle(c, f, cars.BAY_L_M, cars.BAY_W_M) for c, f in found]
    assert len(bays) == 3 * 24
    tree = shapely.STRtree(bays)
    assert not [(i, j) for i, j in zip(*tree.query(bays, predicate="intersects")) if i < j
                and bays[i].intersection(bays[j]).area > 1e-6]


def test_no_bay_on_a_road_through_the_car_park():
    """A road (with its pavements) crossing the car park 5 m past its aisle: the aisle's row on that side would lie on
    it, so only the far row is laid."""
    to_bng, along = _frame(23.0)
    park = Way(500, {"amenity": "parking"}, _box(to_bng, 0, 0, 60, 30))
    aisle = Way(501, {"highway": "service", "service": "parking_aisle"}, [to_bng(-5, 10), to_bng(65, 10)])
    road = Way(502, {"highway": "residential"}, [to_bng(-5, 18), to_bng(65, 18)])
    plan = streets.plan([aisle, road], [], [], _region())
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    found = cars.bays(park.polygon(), cars.streets_of(plan), surfaces, shapely.Polygon())
    assert len(found) == 24
    assert all(cars.rectangle(c, f, cars.BAY_L_M, cars.BAY_W_M).intersection(surfaces).area < 1e-3 for c, f in found)


def test_no_cars_outside_the_slice():
    """A region the first slice does not name places none, and says so in its counts."""
    out, stats = cars.place(_region(), None, shapely.Polygon(), [], [], {}, _Flat(), [], [], [], None)
    assert out == [] and stats["households"] == 0 and stats["placed"] == {"drive": 0, "kerb": 0, "park": 0}
    assert cars.FIRST_SLICE == {"nursery-lane": {"streets": ("Nursery Lane",), "parks": (416461234,)}}


def test_household_cars_bodies_and_colours_follow_their_shares():
    """Seeded per house: TS045's shares over many houses (within a point), the bodies' and the palette's too; the same
    on every call."""
    n = 20000
    got = Counter(cars.household_cars(i) for i in range(1, n + 1))
    for k, share in cars.HOUSEHOLD_CARS:
        assert abs(100 * got[k] / n - share) < 1.0, (k, got[k])
    assert [cars.household_cars(i) for i in range(50)] == [cars.household_cars(i) for i in range(50)]
    bodies = Counter(cars._body(i, 0) for i in range(n))
    for k, b in enumerate(cars.BODIES):
        assert abs(100 * bodies[k] / n - b[4]) < 1.0, b
    colours = Counter(cars._colour(i, 0) for i in range(n))
    for k, p in enumerate(cars.PALETTE):
        assert abs(100 * colours[k] / n - p[2]) < 1.0, p
    assert sum(s for _, s in cars.HOUSEHOLD_CARS) == pytest.approx(100.0)
    assert sum(b[4] for b in cars.BODIES) == pytest.approx(100.0)
    assert sum(p[2] for p in cars.PALETTE) == pytest.approx(100.0)


@pytest.mark.parametrize("east, north, yaw", [(1, 0, 0.0), (0, -1, 90.0), (-1, 0, 180.0), (0, 1, 270.0),
                                              (0.5, math.sqrt(3) / 2, 300.0), (1, -1e-9, 0.0)])
def test_yaw_is_unreals(east, north, yaw):
    """Unreal's yaw in trees.json's frame (y = -north): 0 nose east, 90 south, 180 west, 270 north: the compass
    bearing - 90 (a nose 30 degrees east of north: 300; a hair south of east rounds to 0, not 360)."""
    assert cars.yaw_deg(east, north) == pytest.approx(yaw)


def _ue_axes(pitch, yaw, roll):
    """The rows of Unreal's FRotationMatrix(FRotator(pitch, yaw, roll)), as RotationTranslationMatrix.h writes them: the
    body's forward, right and up axes in Unreal's world (x east, y south, z up)."""
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    sr, cr = math.sin(math.radians(roll)), math.cos(math.radians(roll))
    return (np.array([cp * cy, cp * sy, sp]),
            np.array([sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp]),
            np.array([-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]))


class _Plane:
    """Ground rising `east` metres a metre to the east and `north` to the north, 40 m at the scenes' origin."""

    def __init__(self, east, north):
        self.east, self.north = east, north

    def sample(self, e, n):
        return 40.0 + self.east * (np.asarray(e, float) - E0) + self.north * (np.asarray(n, float) - N0)


def _peak(ground, apex, rise, r):
    """`ground` and a street surface drawn over it, as roads.glb's faces (steps.DrawnGround): a four-sided pyramid
    `rise` over the ground at `apex` (BNG), its base the ground's own within r of it."""
    from vuckfield import steps
    a = np.asarray(apex, float)
    pts = [a + r * np.array(d) for d in ((1, 0), (0, 1), (-1, 0), (0, -1))] + [a]
    h = [float(np.asarray(ground.sample(np.array([p[0]]), np.array([p[1]])), float)[0]) for p in pts]
    h[4] += rise
    v = np.array([[p[0] - E0, z, N0 - p[1]] for p, z in zip(pts, h)])  # glTF: +x east, +y up, +z south
    faces = []
    for i in range(4):
        f = [i, (i + 1) % 4, 4]
        faces.append(f if np.cross(v[f[1]] - v[f[0]], v[f[2]] - v[f[0]])[1] > 0 else [f[0], f[2], f[1]])
    return steps.DrawnGround(ground, [trimesh.Trimesh(v, faces, process=False)], (E0, N0))


@pytest.mark.parametrize("deg", [0.0, 37.0, 151.0, 263.0])
@pytest.mark.parametrize("east, north", [(0.3, 0.0), (0.0, -0.12), (0.21, 0.17), (-0.05, 0.31)])
def test_a_car_stands_on_a_slope_as_unreals_rotator_turns_it(deg, east, north):
    """D157.3: on a sloping plane, FRotator(pitch_deg, yaw, roll_deg) turns the body's up axis onto the plane's normal
    and its forward axis along the nose, in the plane; wheels_z_cm is the plane under its middle. At a real origin,
    the nose turned every way: rolled about the axis it has already pitched, roll is not the bare slope across (nose
    east, 0.21 rise ahead and 0.17 to the left: 9.45 degrees, not atan(0.17)'s 9.65)."""
    ground = _Plane(east, north)
    nose = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    c = (E0 + 31.7, N0 - 12.4)
    for body in (0, 7):
        z, pitch, roll = cars.stance(ground, c, np.array(nose), body)
        assert z == pytest.approx(float(ground.sample(c[0], c[1])), rel=0, abs=1e-9)
        yaw = math.degrees(math.atan2(-nose[1], nose[0]))  # Unreal's y is south
        forward, right, up = _ue_axes(pitch, yaw, roll)
        normal = np.array([-east, north, 1.0]) / math.sqrt(1 + east ** 2 + north ** 2)  # z = ... + east x - north y
        assert float(up @ normal) == pytest.approx(1.0, rel=0, abs=1e-12)
        assert abs(float(forward @ normal)) < 1e-9 and abs(float(right @ normal)) < 1e-9  # both in the plane
        assert float(forward[:2] @ np.array([nose[0], -nose[1]])) > 0.9


@pytest.mark.parametrize("deg", [0.0, 115.0])
def test_a_nose_uphill_pitches_up_and_a_left_side_uphill_rolls_up(deg):
    """D157.3's signs, as unreal asked on #157: pitch_deg positive nose up, roll_deg positive left side up (seen from
    behind, facing the nose)."""
    f = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
    left = np.array([-f[1], f[0]])
    c = (E0 + 3.0, N0 + 4.0)
    _, pitch, roll = cars.stance(_Plane(*(0.1 * f)), c, f, 1)       # uphill ahead
    assert pitch == pytest.approx(math.degrees(math.atan(0.1))) and roll == pytest.approx(0.0, abs=1e-9)
    _, pitch, roll = cars.stance(_Plane(*(0.1 * left)), c, f, 1)    # uphill to the left
    assert roll == pytest.approx(math.degrees(math.atan(0.1))) and pitch == pytest.approx(0.0, abs=1e-9)
    _, pitch, roll = cars.stance(_Plane(*(-0.1 * left)), c, f, 1)   # uphill to the right
    assert roll == pytest.approx(-math.degrees(math.atan(0.1)))


def test_a_car_stands_on_its_wheels_not_its_middle():
    """D157.3: the plane is read at the four wheel points, D157.6: its body's half wheelbase and half track about its
    middle (where Unreal's stand-ins stand their tyres), so a car over a hollow (the drive's grading meeting the
    pavement's) or astride a crown stands on its wheels: wheels_z_cm is their mean, not the ground under its middle."""
    f = np.array([math.cos(0.4), math.sin(0.4)])
    left = np.array([-f[1], f[0]])
    c = np.array([E0 - 17.3, N0 + 8.9])

    class _Hollow:  # 0.1 m per metre squared along the car, 0.3 across it, and twisted (a saddle: no wheel plane's tilt)
        def sample(self, e, n):
            d = np.stack([np.asarray(e, float) - c[0], np.asarray(n, float) - c[1]], axis=-1)
            return 40.0 + 0.1 * (d @ f) ** 2 + 0.3 * (d @ left) ** 2 + 0.05 * (d @ f) * (d @ left)
    for body, (a, b) in ((0, (1.15, 0.725)), (7, (1.50, 0.90))):  # the city car's and the van's
        assert cars.BODIES[body][5:7] == (a, b)
        z, pitch, roll = cars.stance(_Hollow(), c, f, body)
        assert z == pytest.approx(40.0 + 0.1 * a ** 2 + 0.3 * b ** 2, rel=0, abs=1e-9)
        assert abs(pitch) < 1e-6 and abs(roll) < 1e-6


@pytest.mark.parametrize("deg", [0.0, 37.0, 211.0])
def test_a_floor_stands_floor_m_over_a_plane_along_its_normal(deg):
    """D157.6: on ground with no crest, a plane rising both along the car and across it, the floor is FLOOR_M out
    along the plane's normal at every point read, FLOOR_M * sqrt(1 + rise^2) over the ground under it; turned with the
    car, not lifted straight up (that would read FLOOR_M)."""
    f = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
    ground = _Plane(0.12, -0.2)
    clear = cars.floor_clear(ground, (E0 + 31.7, N0 - 12.2), f, 7)
    assert clear == pytest.approx(cars.FLOOR_M * math.sqrt(1 + 0.12 ** 2 + 0.2 ** 2), rel=0, abs=1e-9)


@pytest.mark.parametrize("deg", [0.0, 37.0, 211.0])
@pytest.mark.parametrize("rise,cuts", [(cars.FLOOR_M + 0.01, True), (cars.FLOOR_M - 0.01, False)])
def test_a_floor_over_a_crest_or_a_bank_past_its_wheels_is_read_where_it_is_in_the_ground(deg, rise, cuts):
    """D157.6: the floor is read every FLOOR_STEP_M or less over the body's whole footprint, edges included, so ground
    rising between the wheels (a crest under its middle, out of the wheels' reach) or past them (a bank under the
    nose's overhang, or a corner's) puts it in the ground when it rises past FLOOR_M, and not short of it; the wheels
    stand on the flat either way."""
    f = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
    left = np.array([-f[1], f[0]])
    c = np.array([E0 - 8.4, N0 + 15.1])
    body = 7  # the van: 5.0 m long, its wheels 1.5 m out, a metre of overhang
    length, width = cars.BODIES[body][1:3]

    class _Crest:  # `rise` high within 0.1 m of `top` (some reading falls there), down to the flat 0.3 m out
        def __init__(self, top):
            self.top = top

        def sample(self, e, n):
            r = np.hypot(np.asarray(e, float) - self.top[0], np.asarray(n, float) - self.top[1])
            return 40.0 + rise * np.clip((0.3 - r) / 0.2, 0.0, 1.0)
    # the middle, the nose, a back corner, between the wheels off the middle line, and a bank past the nose whose
    # top reaches 2 cm under it (read at the floor's very edge)
    for top in (c, c + length / 2 * f, c - length / 2 * f + width / 2 * left, c + 1.1 * f + 0.53 * left,
                c + (length / 2 + 0.08) * f):
        clear = cars.floor_clear(_Crest(top), c, f, body)
        assert cars.stance(_Crest(top), c, f, body) == (40.0, 0.0, 0.0)
        assert clear == pytest.approx(cars.FLOOR_M - rise, rel=0, abs=1e-9)
        assert (clear < 0) == cuts


@pytest.mark.parametrize("deg", [0.0, 37.0, 211.0])
@pytest.mark.parametrize("cut", [0.003, -0.003])
def test_a_floor_is_read_exactly_at_the_corners_of_the_drive_faces_under_it(deg, cut):
    """D157.6: on a street surface drawn (a drive: steps.DrawnGround) the floor is read at every corner of the pieces
    its footprint cuts the faces into, exactly: a peak under the nose's overhang of a car on a slope, off any grid's
    readings, cuts in by just what it rises past the floor (FLOOR_M out along the plane's normal), 3 mm, and not when
    it stops 3 mm short; the wheels stand on the plane either way."""
    f = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])
    left = np.array([-f[1], f[0]])
    plane, c, body = _Plane(0.12, -0.2), np.array([E0 + 31.7, N0 - 12.2]), 7  # the van: wheels 1.5 and 0.9 m out
    lift = cars.FLOOR_M * math.sqrt(1 + 0.12 ** 2 + 0.2 ** 2)  # the floor over the plane
    drawn = _peak(plane, c + 2.03 * f + 0.537 * left, lift + cut, 0.25)
    assert cars.stance(drawn, c, f, body) == pytest.approx(cars.stance(plane, c, f, body), rel=0, abs=1e-9)
    assert cars.floor_clear(drawn, c, f, body) == pytest.approx(-cut, rel=0, abs=1e-9)


@pytest.mark.parametrize("past,aside,clear", [(0.12, 0.0, 0.0), (-0.12, 0.0, -0.2), (0.03, 0.037, -0.14)])
def test_a_peak_past_the_nose_of_a_car_on_a_slope_is_not_under_its_floor(past, aside, clear):
    """D157.6: the floor is the body's length along the slope, so on the plan it is shorter: on a 0.5 rise a van's
    floor reaches 2.5 / sqrt(1.25) = 2.236 m ahead of its own middle, which stands FLOOR_M out along the plane's normal,
    0.072 m behind the car's on the plan. A peak 0.2 m high 0.12 m past that stands in front of its bumper, not under
    its floor (were the floor 2.5 m on the plan, it would be); 0.12 m short of it, it cuts in. One 3 cm past, off the
    middle line, reaches under the floor's edge with its flank alone: read where the flank's ridge crosses the edge, 0.7
    of its height."""
    f, plane, c = np.array([1.0, 0.0]), _Plane(0.5, 0.0), np.array([E0 + 5.3, N0 + 2.9])
    lift = cars.FLOOR_M * math.sqrt(1 + 0.5 ** 2)
    reach = (2.5 - cars.FLOOR_M * 0.5) / math.sqrt(1 + 0.5 ** 2)
    drawn = _peak(plane, c + (reach + past) * f + aside * np.array([-f[1], f[0]]), 0.2, 0.1)
    assert len(drawn.top) == 4  # every face drawn, none so steep it reads as a skirt
    assert cars.floor_clear(drawn, c, f, 7) == pytest.approx(lift + clear, rel=0, abs=1e-9)


def _parked():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "unreal" / "Content" / "Python" / "vuckfield_ue" / "parked.py"
    spec = importlib.util.spec_from_file_location("parked_floor", path)
    parked = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parked)
    return parked


def test_the_floor_is_the_importers_stand_ins():
    """D157.6: FLOOR_M is the height Unreal's stand-ins draw their bodies from over the wheel plane: a car refused for
    its floor is one the stand-in's floor would bury."""
    assert cars.FLOOR_M == _parked().CLEARANCE_M


def test_the_floors_numbers_are_d157_6s():
    """D157.6: the floor 0.16 m over the wheel plane, read every 0.1 m or less on the terrain."""
    assert (cars.FLOOR_M, cars.FLOOR_STEP_M) == (0.16, 0.1)


def test_the_wheel_points_are_where_the_importer_draws_the_tyres():
    """D157.6: each body's wheel points (half its wheelbase, half its track) are where Unreal's stand-ins draw their
    tyres' middles: across, exactly; along, within 6 mm (the importer's axle as a share of the length, rounded)."""
    parked = _parked()
    for name, length, width, height, _, half_wb, half_track in cars.BODIES:
        tyres = [centre for kind, centre, _ in parked.parts({"name": name, "length_m": length, "width_m": width,
                                                             "height_m": height}) if kind == "tyre"]
        assert len(tyres) == 4, name
        assert sorted((round(x, 6), round(y, 6)) for x, y, _ in tyres) == sorted(
            (round(sa * abs(tyres[0][0]), 6), round(sb * half_track, 6)) for sa in (1, -1) for sb in (1, -1)), name
        assert abs(tyres[0][0]) == pytest.approx(half_wb, rel=0, abs=0.006), name


@pytest.mark.parametrize("rise,refused", [(cars.FLOOR_M + 0.002, True), (cars.FLOOR_M - 0.002, False)])
def test_a_drive_car_whose_floor_would_stand_in_the_ground_parks_at_the_kerb(rise, refused):
    """D157.6 through `place`: a crest under a drive car's nose higher than its floor sends that car to the kerb, as
    a car its drive cannot hold (its body and colour its own, the first round of `kerb_order`); its drive is drawn all
    the same, and counted (`drive_refused`). A crest under the floor leaves it where it was. The car is read as its own
    body: the crest stands 0.1 m inside a supermini's nose, where a city car's shorter floor would clear it."""
    wanted = {wid: 2 for wid in HOUSES}
    flat, stats0, *_ = _scene(37.0, wanted)
    target = next(c for c in flat if c.owner == 102 and cars.WHERE[c.where] == "drive")
    assert cars.BODIES[target.body][0] == "supermini"
    top = np.array([target.e, target.n]) + (cars.BODIES[target.body][1] / 2 - 0.1) * np.asarray(target.nose)

    class _Crest:  # flat `rise` high within 0.1 m of its top, down to the ground 0.2 m out
        def sample(self, e, n):
            r = np.hypot(np.asarray(e, float) - top[0], np.asarray(n, float) - top[1])
            return 40.0 + rise * np.clip((0.2 - r) / 0.1, 0.0, 1.0)
    drives = []
    out, stats, *_ = _scene(37.0, wanted, drives=drives, ground=_Crest())
    assert len(drives) == len(NORTH_DEEP) == stats["drives"]
    on = [(c.e, c.n) for c in out if c.owner == 102 and cars.WHERE[c.where] == "drive"]
    if not refused:
        assert stats["drive_refused"] == stats0["drive_refused"] == 0
        assert [(c.e, c.n, c.body, c.where) for c in out] == [(c.e, c.n, c.body, c.where) for c in flat]
        return
    assert stats["drive_refused"] == 1 and (target.e, target.n) not in on and len(on) == 1
    kerb = [c for c in out if c.owner == 102 and cars.WHERE[c.where] == "kerb"]
    assert len(kerb) == 1 and (kerb[0].body, kerb[0].colour) == (target.body, target.colour)
    assert stats["placed"]["drive"] == stats0["placed"]["drive"] - 1
    assert stats["placed"]["kerb"] + stats["kerb_unplaced"] == stats0["placed"]["kerb"] + stats0["kerb_unplaced"] + 1


def test_a_refused_drive_car_takes_the_kerb_in_its_own_round():
    """D157.6: a drive car refused for its floor (`refused`: way id -> its k) takes the kerb with the households' cars
    of the same round: a first car before any household's second."""
    def home(wid, s, spots, n):
        return cars.Home(Way(wid, {}, []), np.zeros((2, 2)), 0, s, -1.0, n, [None] * spots)
    a, b, c = home(1, 10.0, 2, 3), home(2, 50.0, 0, 2), home(3, 30.0, 0, 1)
    assert [(k, h.way.id) for k, h in cars.kerb_order([a, b, c], {1: [0]})] == [(0, 1), (0, 3), (0, 2), (1, 2),
                                                                                 (2, 1)]


def test_every_placed_car_stands_on_its_wheels():
    """D157.3 through `place`: every car, on its drive, at the kerb or in a car park's bay, carries the stance of the
    ground under it (here a plane rising across Main Street and along it, and a hump under each car's middle, lower
    than its floor: D157.6 refuses a drive spot whose floor it would reach): its wheels' height, pitch and roll, and
    the ground under its middle as ground_z_cm, as before."""
    plane = _Plane(0.06, -0.09)
    out = _scene(17.0, {wid: 3 for wid in HOUSES}, ground=plane)[0]
    middles = np.array([(c.e, c.n) for c in out])

    class _Humped:  # the plane, and 0.12 m higher within 0.3 m of each car's middle
        def sample(self, e, n):
            e, n = np.asarray(e, float), np.asarray(n, float)
            d = np.min(np.hypot(e[..., None] - middles[:, 0], n[..., None] - middles[:, 1]), axis=-1)
            return plane.sample(e, n) + np.where(d < 0.3, 0.12, 0.0)
    out = _scene(17.0, {wid: 3 for wid in HOUSES}, ground=_Humped())[0]
    assert {cars.WHERE[c.where] for c in out} == {"drive", "kerb"} and len(out) == len(middles)
    for c in out:
        assert (c.wheels, c.pitch, c.roll) == cars.stance(plane, (c.e, c.n), np.array(c.nose), c.body)
        assert c.ground == pytest.approx(float(plane.sample(c.e, c.n)) + 0.12, rel=0, abs=1e-9)
    assert min(abs(c.pitch) for c in out) > 1.0 and min(abs(c.roll) for c in out) > 1.0
    # and in a car park's bays, along an aisle
    to_bng, _ = _frame(23.0)
    park = Way(500, {"amenity": "parking"}, _box(to_bng, 0, 0, 60, 26))
    aisle = Way(501, {"highway": "service", "service": "parking_aisle"}, [to_bng(-5, 13), to_bng(65, 13)])
    region = _region()
    plan = streets.plan([aisle], [], [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])

    def parked(ground):
        return cars.place(region, plan, surfaces, [], [], {}, ground, [park, aisle], [], [],
                          {"streets": (), "parks": (500,)})[0]
    middles = np.array([(c.e, c.n) for c in parked(plane)])  # (_Humped reads these)
    out = parked(_Humped())
    assert {cars.WHERE[c.where] for c in out} == {"park"} and len(out) == len(middles) > 10
    for c in out:
        assert (c.wheels, c.pitch, c.roll) == cars.stance(plane, (c.e, c.n), np.array(c.nose), c.body)
        assert c.ground == pytest.approx(float(plane.sample(c.e, c.n)) + 0.12, rel=0, abs=1e-9)
    assert min(abs(c.pitch) for c in out) > 1.0 and min(abs(c.roll) for c in out) > 1.0


def test_cars_json_is_rows_read_by_name(tmp_path):
    """cars.json: `fields` and rows in the trees' frame (x_cm east, y_cm = -(north), from the region's origin); the
    manifest entry names its bodies with sizes, the palette in sRGB and the places."""
    region = _region()
    car = cars.Car(E0 + 12.345, N0 - 6.5, 41.25, (0.0, 1.0), 3, 2, 1, 7, 41.0712, -3.456, -1.234)
    entry = cars.export([car], {"placed": {}}, region, tmp_path)
    data = json.loads((tmp_path / "cars.json").read_text())
    assert data["fields"] == ["x_cm", "y_cm", "ground_z_cm", "yaw_deg", "body", "colour", "where", "wheels_z_cm",
                              "pitch_deg", "roll_deg"]
    assert dict(zip(data["fields"], data["cars"][0])) == {"x_cm": 1234.5, "y_cm": 650.0, "ground_z_cm": 4125.0,
                                                          "yaw_deg": 270.0, "body": 3, "colour": 2, "where": 1,
                                                          "wheels_z_cm": 4107.1, "pitch_deg": -3.46, "roll_deg": -1.23}
    assert entry["file"] == "cars.json" and entry["count"] == 1 and entry["where"] == ["drive", "kerb", "park"]
    assert entry["bodies"][3] == {"name": "compact_suv", "length_m": 4.4, "width_m": 1.84, "height_m": 1.62,
                                  "half_wheelbase_m": 1.36, "half_track_m": 0.82}
    assert entry["palette"][0]["name"] == "black" and all(0 <= v <= 1 for p in entry["palette"] for v in p["srgb"])


def test_placing_twice_places_the_same_cars():
    wanted = {wid: 3 for wid in HOUSES}
    a, b = _scene(17.0, wanted)[0], _scene(17.0, wanted)[0]
    assert a == b and len(a) > 10


# --- the first slice, as built --------------------------------------------------------------------------------------

def _tops(path, materials=None):
    """A glb's faces looking up (not walls, not skirts), as plan triangles in local metres and their heights."""
    scene = trimesh.load(path, force="scene", process=False)
    tri = [g.vertices[g.faces] for g in scene.geometry.values()
           if materials is None or g.visual.material.name in materials]
    if not tri:
        return np.empty((0, 3, 2)), np.empty((0, 3))
    tri = np.concatenate(tri)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(normal, axis=1)
    up = (length > 1e-9) & (normal[:, 1] > 0.2 * length)
    return np.stack([tri[up][:, :, 0], -tri[up][:, :, 2]], axis=2), tri[up][:, :, 1]


class _Drawn:
    """The highest of some glbs' top faces over a point (BNG), and the area of them a polygon covers."""

    def __init__(self, files, origin, materials=None):
        plans, tops = zip(*[_tops(f, materials) for f in files])
        self.plan = np.concatenate(plans) + np.asarray(origin, float)
        self.top = np.concatenate(tops)
        self.polys = shapely.polygons(np.concatenate([self.plan, self.plan[:, :1]], axis=1))
        self.tree = shapely.STRtree(self.polys)

    def covered(self, poly) -> float:
        near = self.tree.query(poly, predicate="intersects")
        return float(shapely.area(shapely.intersection(self.polys[near], poly)).sum()) if len(near) else 0.0

    def height(self, e, n) -> float:
        out = -math.inf
        for i in self.tree.query(Point(e, n), predicate="intersects"):
            a, b, c = self.plan[i]
            m = np.array([b - a, c - a]).T
            if abs(np.linalg.det(m)) < 1e-12:
                continue
            l1, l2 = np.linalg.solve(m, np.array([e, n]) - a)
            if min(l1, l2) >= -1e-9 and l1 + l2 <= 1 + 1e-9:
                t = self.top[i]
                out = max(out, t[0] + l1 * (t[1] - t[0]) + l2 * (t[2] - t[0]))
        return out

    def sample(self, e, n):  # height over many points, as cars.stance and cars.floor_clear read their ground
        return np.array([self.height(a, b) for a, b in zip(np.ravel(e), np.ravel(n))])

    def corners(self, poly):  # the corners of the pieces poly cuts the faces into, as cars.floor_clear reads them
        near = self.tree.query(poly, predicate="intersects")
        return shapely.get_coordinates(shapely.intersection(self.polys[near], poly)) if len(near) else np.empty((0, 2))


@regions.needs("nursery-lane")
def test_the_first_slice_as_built():
    """nursery-lane's cars.json as built (D157.1): Nursery Lane's drives and kerb, Highlands Car Park's bays. Read
    against what is drawn: no car on a building or its steps (buildings.glb's tops), on paving (roads.glb's footways),
    or on another car; a kerb car wholly on the tarmac drawn (roads.glb's, Nursery Lane's own glb), nose along Nursery
    Lane with the traffic; a car park car inside Highlands Car Park; ground_z_cm the ground drawn under its middle, and
    each standing on its wheels on the ground drawn (D157.3: wheels_z_cm, pitch and roll the plane through the glbs'
    ground at its four wheel points)."""
    from vuckfield import align, inputs, osm
    m = regions.manifest("nursery-lane")
    if "cars" not in m:
        assert inputs.stale("nursery-lane"), "nursery-lane built by the current code without its cars"
        pytest.skip("nursery-lane built before #157: python -m vuckfield build changed")
    entry = m["cars"]
    here = regions.path("nursery-lane")
    data = json.loads((here / entry["file"]).read_text())
    if "wheels_z_cm" not in data["fields"]:
        assert inputs.stale("nursery-lane"), "nursery-lane built by the current code without its cars' pitch"
        pytest.skip("nursery-lane built before D157.3: python -m vuckfield build changed")
    if "half_wheelbase_m" not in entry["bodies"][0]:
        assert inputs.stale("nursery-lane"), "nursery-lane built by the current code without its bodies' wheel points"
        pytest.skip("nursery-lane built before D157.6: python -m vuckfield build changed")
    rows = [dict(zip(data["fields"], r)) for r in data["cars"]]
    assert len(rows) == entry["count"] and entry["where"] == list(cars.WHERE)
    origin = (m["coordinates"]["origin_bng"]["e"], m["coordinates"]["origin_bng"]["n"])
    kinds = [entry["where"][r["where"]] for r in rows]
    placed = Counter(kinds)
    assert placed == entry["stats"]["placed"] and placed["kerb"] >= 1 and placed["park"] >= 10
    # D157.6: a drive car whose floor would stand in the ground parks at the kerb; on #174's drive tops none does (as
    # built on 2026-12-15: 8 on their drives, none refused; 6 refused on the tops before #174)
    assert placed["drive"] >= 5 and entry["stats"]["drive_refused"] == 0
    fps, mids, noses = [], [], []
    for r in rows:
        e, n = origin[0] + r["x_cm"] / 100, origin[1] - r["y_cm"] / 100
        b = entry["bodies"][r["body"]]
        yaw = math.radians(r["yaw_deg"])
        nose = (math.cos(yaw), -math.sin(yaw))  # Unreal's +y is south
        fps.append(cars.rectangle((e, n), nose, b["length_m"], b["width_m"]))
        mids.append((e, n, r["ground_z_cm"] / 100))
        noses.append(nose)
        assert 547400 <= e < 547800 and 119500 <= n < 120150
    tree = shapely.STRtree(fps)
    assert not [(i, j) for i, j in zip(*tree.query(fps, predicate="intersects")) if i < j]
    built = _Drawn([here / "buildings.glb"], origin)
    paving = _Drawn([here / "roads.glb"], origin, {"M_footway", "M_paving", "M_path"})
    tarmac = _Drawn([here / "roads.glb", here / "landmark_nursery-lane.glb"], origin, {"M_tarmac", "M_landmark",
                                                                                       "M_marking"})
    ground = _Drawn([here / "terrain.glb", here / "roads.glb", here / "landmark_nursery-lane.glb"], origin)
    a = m["osm_alignment"]  # the shift field the build warped the OSM by (build.shift_field), from its manifest
    field = align.ShiftField([(Region.load(rid), (v["dx_east_m"], v["dy_north_m"]))
                              for rid, v in [("nursery-lane", a), *a["nearby"].items()]])

    def warped(coords):
        xy = np.asarray(coords, float)
        dx, dy = field.at(xy[:, 0], xy[:, 1])
        return np.column_stack([xy[:, 0] + dx, xy[:, 1] + dy])
    ways = osm.read_ways(regions.ROOT / "data" / "cache" / "nursery-lane" / "map.osm")
    lane = [shapely.LineString(warped(w.coords)) for w in ways
            if w.tags.get("name") == "Nursery Lane" and "highway" in w.tags]
    park = shapely.Polygon(warped(next(w for w in ways if w.id == 416461234).coords))
    for r, fp, kind, (e, n, z), nose in zip(rows, fps, kinds, mids, noses):
        assert built.covered(fp) < 1e-3, (kind, e, n)
        assert paving.covered(fp) < 1e-3, (kind, e, n)
        # D157.3: on its wheels (D157.6: its half wheelbase and half track about its middle, as the manifest
        # publishes them), on the ground drawn under them
        b = entry["bodies"][r["body"]]
        f = np.array(nose)
        wa, wb = b["half_wheelbase_m"], b["half_track_m"]
        fl, fr, rl, rr = [ground.height(*(np.array([e, n]) + sa * wa * f + sb * wb * np.array([-f[1], f[0]])))
                          for sa in (1, -1) for sb in (1, -1)]
        up_nose = ((fl + fr) - (rl + rr)) / (4 * wa)
        # (as built on 2026-12-14: within 0.001 m and 0.014 degrees; a sign flipped or the axes swapped would be off
        # by up to 23 degrees on the drives, 14 in the car park)
        assert abs(z - ground.height(e, n)) < 0.02, (kind, e, n, z)
        assert abs(r["wheels_z_cm"] / 100 - (fl + fr + rl + rr) / 4) < 0.005, (kind, e, n, r["wheels_z_cm"])
        assert abs(r["pitch_deg"] - math.degrees(math.atan(up_nose))) < 0.05, (kind, e, n, r["pitch_deg"])
        assert abs(r["roll_deg"] - math.degrees(math.atan2(((fl + rl) - (fr + rr)) / (4 * wb), math.hypot(1, up_nose)))
                   ) < 0.05, (kind, e, n, r["roll_deg"])
        if kind != "kerb":  # a drive or a bay: off every carriageway and aisle drawn
            assert tarmac.covered(fp) < 1e-3, (kind, e, n)
        if kind == "drive":  # D157.6: its floor, FLOOR_M over its wheel plane, clear of the ground drawn
            assert cars.BODIES[r["body"]][1:3] == (b["length_m"], b["width_m"]), r["body"]
            assert cars.floor_clear(ground, (e, n), nose, r["body"]) >= -0.002, (e, n)
        if kind == "kerb":
            assert tarmac.covered(fp) >= fp.area - 0.01, (e, n)
            line = min(lane, key=lambda g: g.distance(Point(e, n)))
            s = line.project(Point(e, n))
            a, b = line.interpolate(max(s - 1, 0)), line.interpolate(min(s + 1, line.length))
            t = np.array([b.x - a.x, b.y - a.y]) / math.hypot(b.x - a.x, b.y - a.y)
            left = float(t[0] * (n - a.y) - t[1] * (e - a.x)) > 0
            assert float(np.dot(nose, t)) * (1 if left else -1) > math.cos(math.radians(5)), (e, n)
        if kind == "park":
            assert park.buffer(0.05).contains(fp), (e, n)
