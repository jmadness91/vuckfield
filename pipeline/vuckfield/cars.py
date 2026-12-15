"""Parked cars (#157): where each stands, which way it faces, its shape and colour; cars.json for Unreal's stand-ins.

Seeded per house or car park (its OSM way id), so a rebuild puts the same car in the same place; and a house's cars are
its region's (the house's, D21), so a car on a drive across a seam is placed once.

Households. A house (HOUSES) with a front door drawn (meshes.building_meshes' `doors`) is a household. Its cars or vans
are Census 2021 TS045's over Uckfield's four wards (HOUSEHOLD_CARS: none 13.0 %, one 39.5, two 34.2, three or more 13.3;
1.48 a household, so three for "three or more").

Drives. A house's drive is where the gap between its front and its street leaves room for a car (DRIVE_W_M by
DRIVE_L_M): a spot square to the street, from the back of the street's surfaces (carriageway and pavement) in towards
the house; clear of every building (BUILDING_CLEAR_M; front steps too), of the door's path (PATH_W_M: straight out
to the street ahead, and the shortest way to any street surface), of tree trunks, of hedges (`place(hedges=)`: the
survey saw them, the drive is inferred; D157.2; car park bays too) and of the other drives; nearer this
house than any other building (its plot), and with no carriageway between the door and it (round a corner, the
street's side turns away from the house). Of those within DRIVE_REACH_M along the street of the door, the one nearest
the door's path is the drive; a spot beside it (away from the path) takes a second car, one behind it a third. Its
hard standing (`place(drives=)`, for town) is those spots as one slab, down to the street's surfaces. The
2009 photo would tell a paved spot from a lawn, but it covers none of the first slice: room decides (D157.1). A mapped
driveway is drawn as a carriageway, so no spot lies on one yet (the town-wide step). A car is not parked on a spot
where its floor would stand in the ground as drawn (D157.6: FLOOR_M over its wheel plane, read at every corner of the
drive's faces under it, `floor_clear`): a crest between its wheels, the drive's own top meeting the pavement's grading
(#174); it parks at the kerb as the cars its drive cannot hold, its drive drawn all the same.

Kerbs. A household's cars its drive cannot hold, or will not take (their floors), park at a kerb, parallel, KERB_GAP_M
off it, the nose with the traffic on its side (rule 248), where the Highway Code's rule 243 allows (D157.1, with town
on #157):
- on residential and unclassified roads only (KERB_CLASSES);
- not within JUNCTION_M of a junction's mouth as drawn (D157.5): a stretch of the kerb past which the drawn carriageway
  (Streets.roads_near) runs on and joins another carriageway, off the street's own surface: a side road's mouth with
  its rounded corners, or a way the drawing merged in short of the kerb (streets._fillet's closing; within JOIN_M);
  not a driveway's (its mouth is one), nor the way continuing the street where only the two meet, nor the drawing's
  rounding of the street's own kink; opposite one on a road too narrow for two sides; nor of a dead end;
- not on a bend (the whole BEND_M over which the line turns more than BEND_DEG);
- not across a drive's mouth or a path's end (MOUTH_M either side of it; a path mapped to the kerb, with no node on
  the road, whose drawn end comes within MOUTH_END_M of it, counts);
- not within CROSSING_M of a crossing or a bus stop;
- one side only where the carriageway is narrower than TWO_SIDES_M (two rows of cars and a lane): the side with more
  room once its drives' mouths are taken out (`one_side`), on a tie the way's right.
A car takes the free place nearest its house's door, on its own street's kerbs first (its own side first), then on
any other kerb within KERB_REACH_M; CAR_GAP_M from the next car; or none (counted). Every household's first car
(its drive's counted) takes its place before any household's second (`kerb_order`).

Car parks. Bays BAY_W_M by BAY_L_M square to each mapped aisle, on both sides, wholly inside the car park and off every
building, street surface (the aisles are drawn as service roads) and trunk; occupied OCCUPANCY by access, at most
`capacity` where tagged; no body longer than a bay (a van) in one. A car park with no aisle mapped gets none yet.

cars.json: rows read by name (`fields`), in trees.json's frame: x_cm east and y_cm = -(north) from the region's
origin, ground_z_cm the ground as drawn under the car's middle (steps.DrawnGround, AOD); yaw_deg as Unreal turns (0
nose east, 90 south: the compass bearing - 90); body, colour and where index the manifest entry's lists. A car stands
on its wheels (`stance`, D157.3): on the plane through the ground as drawn at its four wheel points (its body's half
wheelbase and half track about its middle, D157.6: the tyres Unreal draws stand there; the manifest's `bodies`
publish both), wheels_z_cm that plane's height under its middle (AOD), pitch_deg (nose up +) and
roll_deg (left side up +) as Unreal's FRotator turns a body's up axis onto the plane's normal: a drive slopes with the
streets' grading down to the pavement (12-31 % under nursery-lane's drive cars), and a level car would bury or float
its ends by up to 0.67 m.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from . import meshes, osm, steps, trees
from .osm import Way
from .streets import FILLET_M
from .region import Region

HOUSES = frozenset({"house", "detached", "semidetached_house", "terrace", "bungalow"})
HOUSEHOLD_CARS = ((0, 13.0), (1, 39.5), (2, 34.2), (3, 13.3))  # Census 2021 TS045, Uckfield's four wards (6,535)
# name, length, width (no mirrors), height (m), share (%): the UK fleet's eight shapes (D160.1; sources.md; research
# report world-builder/memory/research/2026-12-13-foliage-water-cars.md, section 4: DfT VEH0120's top ten are
# superminis and hatches; VEH0105: Wealden's vans 14.5 % of its cars and vans, fewer at homes). Shares are judgement.
# Then half the wheelbase and half the track (m), where its tyres stand about its middle (D157.6, with unreal on #157:
# its stand-ins' axles, 0.30-0.32 of the length out, and the tyres' middles, (width - 0.2) / 2; a Fiesta's wheelbase
# is about 2.49 m, a Golf's 2.63, a 3 Series' 2.85, a Transit Custom's 2.93).
BODIES = (
    ("city_car", 3.60, 1.65, 1.50, 8.0, 1.15, 0.725),
    ("supermini", 4.05, 1.75, 1.47, 27.0, 1.26, 0.775),
    ("family_hatch", 4.35, 1.80, 1.46, 21.0, 1.35, 0.80),
    ("compact_suv", 4.40, 1.84, 1.62, 16.0, 1.36, 0.82),
    ("executive_saloon", 4.70, 1.83, 1.44, 6.0, 1.41, 0.815),
    ("estate", 4.70, 1.83, 1.48, 6.0, 1.41, 0.815),
    ("mpv", 4.50, 1.82, 1.68, 6.0, 1.40, 0.81),
    ("van", 5.00, 2.00, 1.95, 10.0, 1.50, 0.90),
)
# name, sRGB 0-1, share (%): DVLA figures as the RAC reported them (2020; sources.md); "other" (5.8 %) as green and
# bronze
PALETTE = (
    ("black", (0.03, 0.03, 0.035), 20.0),
    ("silver", (0.62, 0.63, 0.65), 18.0),
    ("blue", (0.10, 0.18, 0.40), 17.0),
    ("grey", (0.30, 0.31, 0.33), 15.0),
    ("white", (0.90, 0.90, 0.89), 13.5),
    ("red", (0.55, 0.05, 0.05), 10.7),
    ("green", (0.10, 0.24, 0.15), 2.9),
    ("bronze", (0.45, 0.30, 0.16), 2.9),
)
WHERE = ("drive", "kerb", "park")
FIELDS = ("x_cm", "y_cm", "ground_z_cm", "yaw_deg", "body", "colour", "where", "wheels_z_cm", "pitch_deg", "roll_deg")
FLOOR_M = 0.16       # a body's floor over its wheel plane: the importer's stand-ins' (vuckfield_ue/parked.CLEARANCE_M)
FLOOR_STEP_M = 0.1   # a drive car's floor is read this far apart or less over its footprint, as well as at the street faces'
# corners under it (floor_clear): no point of it is more than this / sqrt(2) from a reading, so a crest of the terrain
# hides at most that times its turn of slope (0.5 mm on nursery-lane's drives, 2.3 mm in its car park)
# The first slice (#157): these streets' houses and kerbs, and these car parks; the rest of the town follows
FIRST_SLICE = {"nursery-lane": {"streets": ("Nursery Lane",), "parks": (416461234,)}}

DRIVE_W_M, DRIVE_L_M = 2.6, 5.5  # a drive's room for one car: a van (5.0 by 2.0 m) and a little round it
BUILDING_CLEAR_M = 0.3           # a drive stays this far off every building
PATH_W_M = 1.2                   # the path from the front door to the street, kept clear
TRUNK_CLEAR_M = 0.5              # a car stays this far off a tree's trunk
DRIVE_REACH_M = 12.0             # a drive is looked for this far either way along the street from the door
DRIVE_STEP_M = 0.25              # every this far
STREET_DEPTH_M = 20.0            # the back of the street's surfaces is looked for this far from its centreline
READ_M = 0.1                     # every this far
DRIVE_LINES = 5                  # on this many lines across a spot
NOSE_HOME = 0.5                  # share of drive cars driven in forwards, nose to the house
DRIVE_SEAM_M = 0.25              # gaps between a drive's spots up to twice this are paved over

KERB_CLASSES = frozenset({"residential", "unclassified", "living_street"})
KERB_GAP_M = 0.25                # a kerb car's side this far off the kerb
JUNCTION_M = 10.0                # rule 243: not within 10 m of a junction('s mouth as drawn)
MOUTH_READ_M = 0.02              # a kerb's drawn edge is read this far past its line
MOUTH_STEP_M = 0.05              # every this far along it
MOUTH_GAP_M = 0.5                # gaps in it shorter than this are read as drawn on
JOIN_M = 2 * FILLET_M            # drawn tarmac past a kerb is a mouth where it reaches another carriageway this near:
                                 # streets._fillet's closing (radius FILLET_M) bridges no wider gap
BEND_M, BEND_DEG = 20.0, 30.0    # a bend: the kerb turning more than this over this length (a curve of radius under
                                 # 38 m; town on #157)
BEND_STEP_M = 1.0                # the turn read every this far
MOUTH_M = 1.0                    # a drive's or a path's mouth kept clear this far either side
MOUTH_END_M = 1.0                # a path or drive whose drawn end comes this near the kerb still opens onto it
CROSSING_M = 15.0                # nor within this of a crossing or a bus stop (zig-zags; a stop's cage)
POINT_REACH_M = 5.0              # a crossing or stop this far past a carriageway's edge is its
TWO_SIDES_M = 7.5                # 2 x (2.0 m car + KERB_GAP_M) + a 3 m lane: narrower, one side only
KERB_REACH_M = 50.0              # a kerb car stands at most this far from its house's door, and along its kerb (under a
                                 # minute's walk: a house on a turning head parks round the corner, 33-48 m off)
KERB_STEP_M = 0.25
CAR_GAP_M = 1.0                  # bumper to bumper at the kerb
ROOM_CAR_M = 4.4                 # a kerb's room is counted in cars this long (a family hatch, a compact SUV)

BAY_W_M, BAY_L_M = 2.4, 4.8      # a car park's bay
OCCUPANCY = {"customers": 0.6, "private": 0.75}
OCCUPANCY_DEFAULT = 0.7          # public, or untagged
NOSE_IN = 0.7                    # share of car park cars driven in forwards
FIT_M = 1e-3                     # a car or bay "inside" a surface may cross its edge by this much (float noise)


@dataclass(frozen=True)
class Car:
    e: float
    n: float
    ground: float              # AOD: the ground as drawn under its middle
    nose: tuple[float, float]  # unit vector, BNG (east, north)
    body: int
    colour: int
    where: int
    owner: int                 # the house's or the car park's way id
    wheels: float              # AOD under its middle, on the plane its wheels stand on (stance)
    pitch: float               # degrees, nose up +
    roll: float                # degrees, left side up +

    def footprint(self) -> Polygon:
        _, length, width, *_ = BODIES[self.body]
        return rectangle((self.e, self.n), self.nose, length, width)

    @property
    def yaw_deg(self) -> float:
        return yaw_deg(*self.nose)


def yaw_deg(east: float, north: float) -> float:
    """Unreal's yaw for a nose pointing (east, north): 0 east, 90 south, 180 west, 270 north (its y is -north): the
    compass bearing - 90, mod 360."""
    bearing = math.degrees(math.atan2(east, north))
    return round((bearing - 90.0) % 360.0, 1) % 360.0


def rectangle(centre, along, length: float, width: float) -> Polygon:
    """A length x width rectangle (BNG) on `centre`, its length along the unit vector `along`."""
    c, f = np.asarray(centre, float), np.asarray(along, float)
    q = np.array([-f[1], f[0]])
    a, b = f * length / 2, q * width / 2
    return Polygon([c + a + b, c + a - b, c - a - b, c - a + b])


def _unit(*key) -> float:
    """A number in [0, 1) fixed by `key` (ints and strings): the same on every machine and every build."""
    digest = hashlib.blake2b(repr(key).encode(), digest_size=8).digest()
    return int.from_bytes(digest, "little") / 2.0 ** 64


def _pick(shares, u: float) -> int:
    """The index of the share u falls in (shares in any units, cumulated in order)."""
    total, run = float(sum(shares)), 0.0
    for i, s in enumerate(shares):
        run += s
        if u * total < run:
            return i
    return max(i for i, s in enumerate(shares) if s > 0)


def household_cars(house_id: int) -> int:
    return HOUSEHOLD_CARS[_pick([s for _, s in HOUSEHOLD_CARS], _unit("household", house_id))][0]


def _body(*key, longest: float = math.inf) -> int:
    """A body by its share, among those no longer than `longest` (a bay: a van parks elsewhere)."""
    return _pick([b[4] if b[1] <= longest else 0.0 for b in BODIES], _unit("body", *key))


def _colour(*key) -> int:
    return _pick([p[2] for p in PALETTE], _unit("colour", *key))


# --- streets -----------------------------------------------------------------------------------------------------

@dataclass
class Street:
    """One drawn carriageway's line (a part of Streets.ways' line, off any deck), half its width, its way."""
    way: Way
    line: LineString
    half: float

    def at(self, s):
        """Points (n, 2) and unit tangents (n, 2) at distances s along the line."""
        s = np.clip(np.atleast_1d(np.asarray(s, float)), 0.0, self.line.length)
        return shapely.get_coordinates(shapely.line_interpolate_point(self.line, s)), _tangents(self.line, s)

    def body(self):
        return self.line.buffer(self.half, quad_segs=4)


def _tangents(line: LineString, s) -> np.ndarray:
    """Unit tangents (n, 2) at distances s along the line (clipped to it), each the chord a metre long about s."""
    s = np.clip(np.atleast_1d(np.asarray(s, float)), 0.0, line.length)
    a = shapely.get_coordinates(shapely.line_interpolate_point(line, np.clip(s - 0.5, 0, line.length)))
    b = shapely.get_coordinates(shapely.line_interpolate_point(line, np.clip(s + 0.5, 0, line.length)))
    t = b - a
    return t / np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-12)[:, None]


def _left(t: np.ndarray) -> np.ndarray:
    return np.column_stack([-t[:, 1], t[:, 0]])


def streets_of(plan) -> list[Street]:
    out = []
    for way, line, width in plan.ways:
        for part in getattr(line, "geoms", [line]):
            if part.length > 1.0:
                out.append(Street(way, part, width / 2))
    return out


def _key(p) -> tuple[int, int]:
    return round(p[0] * 1000), round(p[1] * 1000)


def _degrees(ways) -> Counter:
    """How many carriageway segments meet at each node (an end counts once, a node along a way twice)."""
    deg: Counter = Counter()
    for w in ways:
        deg[_key(w.coords[0])] += 1
        deg[_key(w.coords[-1])] += 1
        for p in w.coords[1:-1]:
            deg[_key(p)] += 2
    return deg


def _intervals_of(street: Street, geom, side: float) -> tuple[float, float] | None:
    """The stretch (s0, s1) along `street` of the kerb on `side` (+1 left, -1 right) that `geom` covers, or None."""
    kerb = street.line.offset_curve(side * street.half, quad_segs=4)
    if kerb.is_empty:
        return None
    hit = kerb.intersection(geom)
    if hit.is_empty:
        return None
    xy = shapely.get_coordinates(hit)
    s = shapely.line_locate_point(street.line, shapely.points(xy))
    return float(s.min()), float(s.max())


class Kerb:
    """One side of a street a car may park on: where it may not (footprints' stretches along the street), and the
    cars standing on it; the carriageway and the paving drawn near it (`local`)."""

    def __init__(self, street: Street, side: float):
        self.street, self.side = street, side
        self.forbidden: list[tuple[float, float]] = []
        self.taken: list[tuple[float, float]] = []
        self._local = None

    def local(self, carriageway, paved):
        """The drawn carriageway and paving within a few metres of the street, cut once."""
        if self._local is None:
            near = self.street.line.buffer(self.street.half + 3.0)
            self._local = (carriageway.intersection(near).buffer(FIT_M),
                           paved.intersection(near) if paved is not None else shapely.Polygon())
        return self._local

    def forbid(self, s0: float, s1: float) -> None:
        self.forbidden.append((s0, s1))

    def room(self) -> int:
        """How many cars of ROOM_CAR_M stand on it, CAR_GAP_M apart, where none is forbidden."""
        free, at = 0, 0.0
        for a, b in sorted(self.forbidden) + [(self.street.line.length, math.inf)]:
            if a > at:
                free += int((min(a, self.street.line.length) - at + CAR_GAP_M) // (ROOM_CAR_M + CAR_GAP_M))
            at = max(at, b)
        return free

    def free(self, s: float, length: float) -> bool:
        lo, hi = s - length / 2, s + length / 2
        if lo < 0.0 or hi > self.street.line.length:
            return False
        if any(lo < b and hi > a for a, b in self.forbidden):
            return False
        return not any(lo - CAR_GAP_M < b and hi + CAR_GAP_M > a for a, b in self.taken)

    def place(self, s: float, body: int):
        """The car's middle and nose at s along the street."""
        _, length, width, *_ = BODIES[body]
        p, t = self.street.at(s)
        n = _left(t)[0] * self.side
        off = self.street.half - KERB_GAP_M - width / 2
        return p[0] + n * off, t[0] * self.side


def _carried_on(st: Street, at_node: dict, through: Counter) -> tuple[LineString, float]:
    """The street's line carried on BEND_M past each end that is a node where exactly one other carriageway continues
    it (two segments meet), and the length added before its start."""
    coords = [tuple(p) for p in st.line.coords]
    before = 0.0
    for end in (0, -1):
        k = _key(coords[end])
        others = [o for o in at_node.get(k, []) if o is not st.way and o.tags.get("service") != "driveway"]
        if through[k] != 2 or len(others) != 1:
            continue
        o = others[0].coords
        if _key(o[-1]) == k:
            o = o[::-1]
        if _key(o[0]) != k:
            continue
        part = substring(LineString(o), 0.0, BEND_M)
        extra = [tuple(p) for p in part.coords][1:]
        if end == 0:
            coords = extra[::-1] + coords
            before = part.length
        else:
            coords = coords + extra
    return LineString(coords), before


def _departures(st: Street, side: float, carriageway) -> list[tuple[float, float, np.ndarray]]:
    """The stretches (s0, s1, points) of a kerb past which the drawn carriageway runs on beyond its line: read
    MOUTH_READ_M out every MOUTH_STEP_M, gaps under MOUTH_GAP_M read as drawn on; the points those of the stretch off
    the street's own surface (a kink's inside is its own; a stretch with none is not one)."""
    s = np.arange(0.0, st.line.length + 1e-9, MOUTH_STEP_M)
    q, t = st.at(s)
    x = q + _left(t) * side * (st.half + MOUTH_READ_M)
    drawn = shapely.contains_xy(carriageway, x[:, 0], x[:, 1])
    past = drawn & ~shapely.contains_xy(_own(st), x[:, 0], x[:, 1])
    idx = np.flatnonzero(drawn)
    if not len(idx):
        return []
    out = []
    for run in np.split(idx, np.flatnonzero(np.diff(s[idx]) > MOUTH_GAP_M) + 1):
        hit = run[past[run]]
        if len(hit):
            out.append((float(s[run[0]]), float(s[run[-1]]), x[hit]))
    return out


def _own(st: Street):
    """The street's own surface, a hair wider than drawn (MOUTH_READ_M / 2), so its own edge is never read past."""
    return st.line.buffer(st.half + MOUTH_READ_M / 2, quad_segs=16)


def _surfaces_near(st: Street, others, tree, through: Counter) -> tuple[list, list]:
    """The other carriageways' surfaces (`others`: (way, its surface), no driveway's) within JOIN_M of the street's
    kerbs, not its own way's; and, apart, the surface of the way that continues it within STREET_DEPTH_M of a node where
    only the two meet: (surfaces, continuing)."""
    ends = {_key(p) for p in (st.way.coords[0], st.way.coords[-1])}
    out, on = [], []
    for j in tree.query(st.line.buffer(st.half + JOIN_M, quad_segs=4)):
        o, g = others[int(j)]
        if o is st.way:
            continue
        for e in (o.coords[0], o.coords[-1]):
            if _key(e) in ends and through[_key(e)] == 2:
                disk = Point(e).buffer(STREET_DEPTH_M)
                on.append(g.intersection(disk))
                g = g.difference(disk)
        if not g.is_empty:
            out.append(g)
    return out, on


def _mouths(st: Street, runs, carriageway, surfaces, continuing=()) -> list[tuple[float, float]]:
    """Of a kerb's departures (`_departures`), the mouths: those whose drawn tarmac past the kerb, off the street's own
    surface and the continuing way's (`_surfaces_near`), reaches another carriageway's surface within JOIN_M of the kerb
    (a side road's mouth and its fillets, or a way streets._fillet's closing merged in, short of the kerb; not the
    drawing's rounding of the street's own kink, nor of its turn into the way continuing it)."""
    if not runs or not surfaces:
        return []
    free = carriageway.intersection(st.line.buffer(st.half + JOIN_M, quad_segs=4)).difference(_own(st))
    if continuing:
        free = free.difference(shapely.union_all(continuing))
    parts = list(shapely.get_parts(free))
    tree = shapely.STRtree(parts)
    joined = shapely.union_all(surfaces)
    out = []
    for a, b, x in runs:
        hit = {int(j) for j in tree.query(shapely.points(x), predicate="intersects")[1]}
        if any(parts[j].intersects(joined) for j in hit):
            out.append((a, b))
    return out


def kerbs(streets: list[Street], which, all_ways, points, carriageway) -> dict:
    """Both kerbs, by (street index, side), of the streets `which` (indices) of the kerbs' classes, each with its
    forbidden stretches (junctions, dead ends, bends, mouths of driveways and paths, crossings and stops); a narrow
    street's side is chosen later (`one_side`), once the drives' mouths are known. all_ways: every warped way (roads
    and paths); points: (e, n, tags) of crossings and bus stops; carriageway: the carriageways as drawn
    (streets.Streets.roads_near), whose edges the junctions are read off."""
    carriage = [w for w in all_ways if "highway" in w.tags and w.tags.get("area") != "yes"
                and meshes.road_width(w) is not None and w.tags["highway"] not in meshes.FOOTWAY_CLASSES]
    through = _degrees([w for w in carriage if w.tags.get("service") != "driveway"])
    every = _degrees(carriage)
    at_node: dict[tuple, list[Way]] = {}
    for w in carriage:
        for k in {_key(p) for p in w.coords}:
            at_node.setdefault(k, []).append(w)
    mouths = [w for w in all_ways if "highway" in w.tags and w.tags.get("area") != "yes"
              and (w.tags.get("service") == "driveway" or w.tags["highway"] in meshes.FOOTWAY_CLASSES)
              and meshes.road_width(w) is not None]
    mouth_tree = shapely.STRtree([w.line() for w in mouths]) if mouths else None
    others = [(w, w.line().buffer(meshes.road_width(w) / 2, quad_segs=4)) for w in carriage
              if w.tags.get("service") != "driveway" and len(w.coords) >= 2]
    other_tree = shapely.STRtree([g for _, g in others])
    out = {}
    for i in which:
        st = streets[i]
        if st.way.tags.get("highway") not in KERB_CLASSES:
            continue
        narrow = 2 * st.half < TWO_SIDES_M
        mine = {side: Kerb(st, side) for side in (1.0, -1.0)}
        nodes = {_key(p): p for p in st.way.coords}
        # junctions as drawn: every stretch of the kerb past which the drawn carriageway runs on and joins another
        # carriageway (`_mouths`), closed JUNCTION_M past each end; on a street too narrow for two sides, the far kerb
        # opposite it too
        surfaces, continuing = _surfaces_near(st, others, other_tree, through)
        mouths_of = {side: _mouths(st, _departures(st, side, carriageway), carriageway, surfaces, continuing)
                     for side in (1.0, -1.0)}
        for side, kerb in mine.items():
            for a, b in mouths_of[side] + (mouths_of[-side] if narrow else []):
                kerb.forbid(a - JUNCTION_M, b + JUNCTION_M)
        # dead ends: a way's end no other carriageway meets
        for p in (st.way.coords[0], st.way.coords[-1]):
            if every[_key(p)] == 1:
                s = float(st.line.project(Point(p)))
                if st.line.distance(Point(p)) < 1e-3:
                    for kerb in mine.values():
                        kerb.forbid(s - JUNCTION_M, s + JUNCTION_M)
        # bends: the line turning more than BEND_DEG over BEND_M (its tangents BEND_M apart: chords either side of a
        # point would read a curve's turn over half that), judged every BEND_STEP_M; the whole BEND_M is the bend; read
        # on the line carried on through a node where one other carriageway continues it (a corner between two ways)
        line, before = _carried_on(st, at_node, through)
        ss = np.arange(0.0, line.length + 1e-9, BEND_STEP_M)
        cos = np.einsum("ij,ij->i", _tangents(line, ss - BEND_M / 2), _tangents(line, ss + BEND_M / 2))
        for s in ss[cos < math.cos(math.radians(BEND_DEG))] - before:
            for kerb in mine.values():  # a reading's step more: a bend between two readings is refused too
                kerb.forbid(s - BEND_M / 2 - BEND_STEP_M, s + BEND_M / 2 + BEND_STEP_M)
        # the mouths of driveways and paths: where one shares a node with it, crosses it, or ends with its drawn edge
        # within MOUTH_END_M of its kerb (a path mapped to the kerb without a node on the road), carried on to the
        # street's line; only the way's part near each such point, so one that meets the street twice closes two
        # mouths, not the kerb between them
        for j in (mouth_tree.query(st.line.buffer(st.half + 3.0)) if mouth_tree is not None else ()):
            o = mouths[int(j)]
            line, w = o.line(), meshes.road_width(o)
            at = [q for q in o.coords if _key(q) in nodes]
            if line.crosses(st.line):
                at += [tuple(q) for q in shapely.get_coordinates(line.intersection(st.line))]
            at += [q for q in (o.coords[0], o.coords[-1])
                   if st.line.distance(Point(q)) <= st.half + w / 2 + MOUTH_END_M]
            for q in at:
                body = shapely.union(line.intersection(Point(q).buffer(st.half + 3.0)),
                                     shapely.shortest_line(Point(q), st.line)).buffer(w / 2, quad_segs=4)
                for side, kerb in mine.items():
                    near = _intervals_of(st, body, side)
                    if near is not None:
                        kerb.forbid(near[0] - MOUTH_M, near[1] + MOUTH_M)
        # crossings and bus stops
        for e, n, _ in points:
            q = Point(e, n)
            if st.line.distance(q) <= st.half + POINT_REACH_M:
                s = float(st.line.project(q))
                for kerb in mine.values():
                    kerb.forbid(s - CROSSING_M, s + CROSSING_M)
        for side, kerb in mine.items():
            out[(i, side)] = kerb
    return out


# --- houses and drives -------------------------------------------------------------------------------------------

@dataclass
class Home:
    """A household: its house, its door's foot and middle (BNG), the street it faces, where along it and on which
    side, its cars, and its drive's spots."""
    way: Way
    foot: np.ndarray
    street: int
    s: float
    side: float
    cars: int
    spots: list  # (centre, unit vector from the street in to the house) of each car's place on the drive
    mouth: tuple[float, float] | None = None  # the drive's stretch along the street
    drive: object = None                      # its hard standing (BNG): the spots as one slab, down to the street
    out: np.ndarray | None = None             # the unit vector straight out of its door


def _facing_street(mid: np.ndarray, out: np.ndarray, streets: list[Street], bodies) -> int | None:
    """The street a door faces: the first carriageway straight out from it within meshes.FRONT_REACH_M (public ones
    before service ways), else the nearest within that reach."""
    ray = LineString([mid + out * 0.05, mid + out * meshes.FRONT_REACH_M])
    best = None
    for private in (False, True):
        for i, st in enumerate(streets):
            if (st.way.tags.get("highway") in {"service", "track"}) != private:
                continue
            if ray.intersects(bodies[i]):
                d = Point(mid).distance(ray.intersection(bodies[i]))
                if best is None or d < best[0]:
                    best = (d, i)
        if best is not None:
            return best[1]
    near = [(Point(mid).distance(bodies[i]), i) for i in range(len(streets))]
    near = [x for x in near if x[0] <= meshes.FRONT_REACH_M]
    return min(near)[1] if near else None


def _spots(home: Home, st: Street, us: np.ndarray, surfaces, carriageway, blocked, outline: Polygon, others_tree,
           deeper: float = 0.0):
    """Drive spots at `us` along the street from the house's door, each square to it from the back of its surfaces
    (`deeper` further in): their middles, unit vectors from the street in to the house, polygons, and whether each is
    free (see the module's docstring)."""
    s = home.s + us
    keep = (s >= DRIVE_W_M / 2) & (s <= st.line.length - DRIVE_W_M / 2)
    p, t = st.at(s)
    n = _left(t) * home.side
    across = np.linspace(-DRIVE_W_M / 2, DRIVE_W_M / 2, DRIVE_LINES)
    ds = np.arange(0.0, STREET_DEPTH_M + 1e-9, READ_M)
    pts = (p[:, None, None, :] + across[None, :, None, None] * t[:, None, None, :]
           + ds[None, None, :, None] * n[:, None, None, :])       # (u, line, d, 2)
    off = ~shapely.contains_xy(surfaces, pts[..., 0], pts[..., 1])
    first = np.where(off.any(axis=2), np.argmax(off, axis=2), len(ds))  # the first reading off the street, per line
    d0 = ds[np.minimum(first.max(axis=1), len(ds) - 1)] + READ_M / 2 + deeper
    ok = keep & (first.max(axis=1) < len(ds)) & (d0 - deeper >= st.half - 0.5)
    centres = p + n * (d0 + DRIVE_L_M / 2)[:, None]
    polys = shapely.polygons([rectangle(c, f, DRIVE_L_M, DRIVE_W_M).exterior.coords for c, f in zip(centres, n)])
    ok &= ~shapely.intersects(polys, blocked) & ~shapely.intersects(polys, surfaces)
    # on the house's side of its street: the way from the door to it crosses no carriageway (at a corner the street's
    # side turns away from the house)
    door = home.foot.mean(axis=0)
    ok &= ~shapely.intersects(shapely.linestrings(np.stack([np.broadcast_to(door, centres.shape), centres], axis=1)),
                              carriageway)
    for k in (0.5, DRIVE_L_M / 2, DRIVE_L_M - 0.5):  # its plot: points along its middle nearer this house than another
        pq = shapely.points(p + n * (d0 + k)[:, None])
        own = shapely.distance(pq, outline)
        if others_tree is not None:
            idx, dist = others_tree.query_nearest(pq, return_distance=True, all_matches=False)
            other = np.full(len(us), np.inf)
            other[idx[0]] = dist
            ok &= own <= other
    return centres, n, polys, ok


def _drive(home: Home, st: Street, outline: Polygon, surfaces, carriageway, blocked, others_tree) -> None:
    """Find the house's drive (home.spots, home.mouth, home.drive): see the module's docstring."""
    us = np.arange(-DRIVE_REACH_M, DRIVE_REACH_M + 1e-9, DRIVE_STEP_M)
    centres, n, polys, ok = _spots(home, st, us, surfaces, carriageway, blocked, outline, others_tree)
    if not ok.any():
        return
    i = int(next(j for j in np.lexsort((us, np.abs(us))) if ok[j]))  # nearest the door's path (a tie: the left)
    home.spots.append((centres[i], n[i]))
    used = [polys[i]]
    at = [us[i]]
    # beside it, away from the door's path: a second car
    side = np.array([us[i] + (DRIVE_W_M if us[i] >= 0 else -DRIVE_W_M)])
    c2, n2, p2, ok2 = _spots(home, st, side, surfaces, carriageway, blocked, outline, others_tree)
    if ok2[0] and p2[0].intersection(polys[i]).area < 1e-6:
        home.spots.append((c2[0], n2[0]))
        used.append(p2[0])
        at.append(side[0])
    beside = list(used)
    # behind it: one more
    c3, n3, p3, ok3 = _spots(home, st, us[i:i + 1], surfaces, carriageway, blocked, outline, others_tree, DRIVE_L_M)
    if ok3[0]:
        home.spots.append((c3[0], n3[0]))
        used.append(p3[0])
    span = [float(st.line.project(Point(*xy))) for g in used for xy in np.asarray(g.exterior.coords)[:-1]]
    home.mouth = (min(span), max(span))
    # one slab, down to the street: a spot stands up to READ_M and a half behind the back of its street's surfaces (more
    # where that runs aslant), so each spot facing the street reaches forward into it; spots side by side fan out round
    # a curving street (the wedge between them is paved too), and meet along an edge float noise leaves open (4 of
    # nursery-lane's 9 drives were two polygons 0.0 m apart); then the street is cut off again, and all a drive keeps
    # clear of, and only what holds the spots is kept
    fronts = []
    for u, (c, f) in zip(at, home.spots):
        reach = float((c - st.at(np.array([home.s + u]))[0][0]) @ f) - DRIVE_L_M / 2 - st.half / 2
        fronts.append(rectangle(c - f * (DRIVE_L_M + reach) / 2, f, reach, DRIVE_W_M))
    pair = shapely.union_all(beside)
    slab = shapely.union_all([shapely.union_all([*beside, *fronts]).convex_hull, *used])
    slab = slab.buffer(DRIVE_SEAM_M, join_style="mitre").buffer(-DRIVE_SEAM_M, join_style="mitre")
    slab = slab.difference(blocked).difference(surfaces.intersection(slab.envelope))
    home.drive = shapely.union_all([q for q in shapely.get_parts(slab) if q.intersects(pair)])


def _door_paths(mid: np.ndarray, out: np.ndarray, near):
    """The ground a door's path keeps (PATH_W_M wide): straight out of the door to the first street surface ahead, and
    the shortest way to any (which a path beside the door, or a side street, can draw away from the front)."""
    paths = [Point(mid).buffer(PATH_W_M / 2)]
    if near.is_empty:
        return paths[0]
    to = shapely.shortest_line(Point(mid), near)
    if to is not None and to.length > 1e-6:
        paths.append(to.buffer(PATH_W_M / 2, cap_style="flat"))
    ray = LineString([mid, mid + out * meshes.FRONT_REACH_M])
    hit = ray.intersection(near)
    ahead = Point(mid).distance(hit) if not hit.is_empty else meshes.FRONT_REACH_M
    if ahead > 1e-6:
        paths.append(LineString([mid, mid + out * ahead]).buffer(PATH_W_M / 2, cap_style="flat"))
    return shapely.union_all(paths)


def homes(region: Region, houses: list[Way], doors: dict, streets: list[Street], surfaces, carriageway,
          every_building: list[Way], trunks, want_streets=None) -> list[Home]:
    """The households (HOUSES with a drawn door), their streets and their drives. surfaces: every street surface;
    carriageway: the carriageways alone; want_streets: names of the streets whose houses are placed (the first slice),
    or None for all."""
    bodies = [st.body() for st in streets]
    polys = [shapely.make_valid(w.polygon()) for w in every_building]
    out = []
    flights = [f for _, f in doors.values() if f is not None]
    flight_tree = shapely.STRtree(flights) if flights else None
    for w in sorted(houses, key=lambda w: w.id):
        if w.tags.get("building") not in HOUSES or w.id not in doors:
            continue
        foot = np.asarray(doors[w.id][0], float)
        outline = w.polygon()
        mid = foot.mean(axis=0)
        dirs = steps._outward(foot, outline)
        if dirs is None:
            continue
        i = _facing_street(mid, dirs[0], streets, bodies)
        if i is None:
            continue
        st = streets[i]
        if want_streets is not None and st.way.tags.get("name") not in want_streets:
            continue
        s = float(st.line.project(Point(mid)))
        out.append(Home(w, foot, i, s, _side_of(st, mid), household_cars(w.id), [], out=np.asarray(dirs[0], float)))
    # drives, house by house (by id), each clear of those found before it
    near_tree = shapely.STRtree(polys) if polys else None
    taken = []
    for h in out:
        st = streets[h.street]
        outline = h.way.polygon()
        reach = outline.buffer(DRIVE_REACH_M + STREET_DEPTH_M)
        others = [polys[j] for j in near_tree.query(reach)] if near_tree is not None else []
        others = [g for g in others if not g.equals(shapely.make_valid(outline))]
        mid = h.foot.mean(axis=0)
        path = _door_paths(mid, h.out, surfaces.intersection(Point(mid).buffer(meshes.FRONT_REACH_M)))
        near_flights = [flights[j] for j in flight_tree.query(reach)] if flight_tree is not None else []
        blocked = shapely.union_all([g.buffer(BUILDING_CLEAR_M, join_style="mitre") for g in others]
                                    + [outline.buffer(BUILDING_CLEAR_M, join_style="mitre"), path]
                                    + [f.buffer(0.1) for f in near_flights]
                                    + [g for g in trunks if g.intersects(reach)]
                                    + taken)
        other_tree = shapely.STRtree(others) if others else None
        _drive(h, st, outline, surfaces, carriageway, blocked, other_tree)
        if h.spots:
            taken.append(h.drive)
    return out


# --- car parks ---------------------------------------------------------------------------------------------------

def bays(park: Polygon, streets: list[Street], surfaces, blocked) -> list[tuple[np.ndarray, np.ndarray]]:
    """(middle, unit vector from its aisle into it) of each bay along the car park's mapped aisles (service ways
    crossing it), both sides, in order along each aisle."""
    inner = park.buffer(-FIT_M)
    out, polys = [], []
    for st in streets:
        if st.way.tags.get("highway") != "service" or not st.line.intersects(park):
            continue
        length = st.line.length
        ss = np.arange(BAY_W_M / 2, length - BAY_W_M / 2 + 1e-9, BAY_W_M)
        if not len(ss):
            continue
        p, t = st.at(ss)
        for side in (1.0, -1.0):
            n = _left(t) * side
            centres = p + n * (st.half + BAY_L_M / 2 + 0.05)
            for c, f in zip(centres, n):
                r = rectangle(c, f, BAY_L_M, BAY_W_M)
                if (not inner.contains(r.buffer(-2 * FIT_M)) or r.intersects(blocked)
                        or r.intersection(surfaces).area > 1e-3
                        or any(r.intersection(q).area > 1e-6 for q in polys)):  # side by side, they share an edge
                    continue
                out.append((c, f))
                polys.append(r)
    return out


def keeps_clear(tags: dict) -> bool:
    """A node a parked car keeps CROSSING_M off: a crossing or a bus stop (osm.read_points' `want`)."""
    return (tags.get("highway") in ("crossing", "bus_stop")
            or (tags.get("public_transport") == "platform" and tags.get("bus") == "yes"))


def stops(osm_path: Path, field) -> list[tuple[float, float, dict]]:
    """The crossings and bus stops (`keeps_clear`) in the OSM, shifted by the region's shift field (align.ShiftField)
    as its ways are."""
    raw = osm.read_points(osm_path, keeps_clear)
    if not raw:
        return []
    dx, dy = field.at(np.array([p[0] for p in raw], float), np.array([p[1] for p in raw], float))
    return [(float(e + x), float(n + y), tags) for (e, n, tags), x, y in zip(raw, dx, dy)]


def occupancy(way: Way) -> float:
    return OCCUPANCY.get(way.tags.get("access", ""), OCCUPANCY_DEFAULT)


def _capacity(way: Way) -> int | None:
    try:
        return int(way.tags["capacity"])
    except (KeyError, ValueError):
        return None


# --- all together ------------------------------------------------------------------------------------------------

def place(region: Region, plan, surfaces, houses: list[Way], every_building: list[Way], doors: dict, drawn,
          ways: list[Way], points, trees_: list, slice_=None, drives: list | None = None,
          hedges=()) -> tuple[list[Car], dict]:
    """The region's parked cars and their counts. plan: the street plan (streets.plan); surfaces: every street surface
    near (carriageways and paving, BNG); houses: the buildings the region draws; every_building: all near, owned or
    not; doors: building way id -> (its drawn front door's foot (2, 2) BNG, its flight's footprint or None)
    (meshes.building_meshes); drawn: the ground as drawn (steps.DrawnGround); ways: every warped way (car parks,
    driveways, paths); points: (e, n, tags) of crossings and bus stops; trees_: trees.Tree; slice_: FIRST_SLICE's
    entry for the region (streets' names, car parks' way ids), None: nothing yet. drives: gets the households' drives
    (BNG Polygons, in households' order; one each, unless what a drive keeps clear of cuts its slab, then its parts in
    turn), whether a car stands on it or not, the hard standing town draws (#157): its spots (DRIVE_W_M by DRIVE_L_M
    each, from the back of the street's surfaces in) as one slab, the wedge between two side by side round a curve
    and the strip between them and the street's surfaces paved, down to the street, off it. It is known only
    after building_meshes (the doors) and trees.detect (the trunks), which read the shaped ground and the drawn streets:
    a layer drawn from it comes after those, and cannot reshape the ground they stood on. hedges: BNG Polygons drives
    and bays keep off, as they keep off trunks (hedges.build's third value: the hedges as the 2020 survey saw them,
    over its window past the region, so a drive near a seam keeps off the neighbour's too; #157, D157.2)."""
    stats = {"households": 0, "household_cars": {str(k): 0 for k, _ in HOUSEHOLD_CARS}, "wanted": 0,
             "drives": 0, "drive_spots": 0, "drive_refused": 0, "placed": {w: 0 for w in WHERE}, "kerb_none": 0,
             "kerb_unplaced": 0, "bays": 0}
    if not slice_:
        return [], stats
    shapely.prepare(surfaces)
    streets = streets_of(plan)
    trunks = [Point(t.e, t.n).buffer(trees.TRUNK_RADIUS * t.radius + TRUNK_CLEAR_M, quad_segs=4) for t in trees_]
    trunks += list(hedges)  # kept clear of alike (D157.2)
    want = set(slice_.get("streets", ()))
    hs = homes(region, houses, doors, streets, surfaces, plan.roads_near, every_building, trunks, want)
    if drives is not None:  # Polygons: a slab something it keeps clear of cuts is handed over in parts
        drives.extend(part for h in hs if h.spots for part in shapely.get_parts(h.drive))
    cars: list[Car] = []
    refused: dict[int, list[int]] = {}  # a household's drive cars whose floor would stand in the ground (D157.6)
    for h in hs:
        stats["households"] += 1
        stats["household_cars"][str(h.cars)] += 1
        stats["wanted"] += h.cars
        if h.spots:
            stats["drives"] += 1
            stats["drive_spots"] += len(h.spots)
        for k, (c, n) in enumerate(h.spots[:h.cars]):
            nose = n if _unit("nose", h.way.id, k) < NOSE_HOME else -n
            nose = np.asarray(nose, float) / max(float(np.hypot(*nose)), 1e-12)
            if floor_clear(drawn, c, nose, _body(h.way.id, k)) < 0.0:  # to the kerb, as a car the drive cannot hold
                refused.setdefault(h.way.id, []).append(k)
                stats["drive_refused"] += 1
                continue
            cars.append(_car(c, nose, drawn, _body(h.way.id, k), _colour(h.way.id, k), 0, h.way.id))
    # kerbs: both sides, less the drives' mouths; a narrow street's cars on the side with more room
    named = [i for i, st in enumerate(streets) if st.way.tags.get("name") in want]
    kb = kerbs(streets, named, ways, points, plan.roads_near)
    for h in hs:
        if h.mouth is not None and (h.street, h.side) in kb:
            kb[(h.street, h.side)].forbid(h.mouth[0] - MOUTH_M, h.mouth[1] + MOUTH_M)
    kb = one_side(kb)
    options = {h.way.id: _kerbs_near(kb, h) for h in hs if h.cars > len(h.spots) or h.way.id in refused}
    for k, h in kerb_order(hs, refused):
        if not options[h.way.id]:
            stats["kerb_none"] += 1
            continue
        body = _body(h.way.id, k)
        spot = _kerb_spot(options[h.way.id], h, body, plan.roads_near, plan.paved_near, region)
        if spot is None:
            stats["kerb_unplaced"] += 1
            continue
        c, nose = spot
        cars.append(_car(c, nose, drawn, body, _colour(h.way.id, k), 1, h.way.id))
    # car parks
    parks = [w for w in ways if w.id in set(slice_.get("parks", ())) and w.closed]
    walls = [shapely.make_valid(w.polygon()).buffer(BUILDING_CLEAR_M, join_style="mitre") for w in every_building]
    tree = shapely.STRtree(walls + trunks) if walls or trunks else None
    for w in parks:
        park = shapely.make_valid(w.polygon())
        near = [(walls + trunks)[int(j)] for j in tree.query(park)] if tree is not None else []
        blocked = shapely.union_all(near) if near else shapely.Polygon()
        found = bays(park, streets, surfaces.intersection(park.buffer(BAY_L_M)), blocked)
        cap = _capacity(w)
        if cap is not None:
            found = found[:cap]
        stats["bays"] += len(found)
        k = int(round(occupancy(w) * len(found)))
        chosen = sorted(range(len(found)), key=lambda i: _unit("bay", w.id, i))[:k]
        for i in sorted(chosen):
            c, f = found[i]
            body = _body(w.id, i, longest=BAY_L_M)
            if not _mine(region, c):
                continue
            nose = f if _unit("nose", w.id, i) < NOSE_IN else -f
            cars.append(_car(c, nose, drawn, body, _colour(w.id, i), 2, w.id))
    for c in cars:
        stats["placed"][WHERE[c.where]] += 1
    return cars, stats


def kerb_order(hs: list[Home], refused: dict | None = None) -> list[tuple[int, Home]]:
    """(k, household) of each car its drive does not hold, or would not take (`refused`: way id -> the drive cars' k
    whose floor would stand in the ground, D157.6), in the order they take the kerb: every household's first car
    before any household's second (its drive's cars counted), then along each street."""
    refused = refused or {}
    return sorted(((k, h) for h in hs for k in [*refused.get(h.way.id, ()), *range(len(h.spots), h.cars)]),
                  key=lambda kh: (kh[0], kh[1].street, kh[1].s, kh[1].way.id))


def one_side(kb: dict) -> dict:
    """The kerbs left once each street narrower than TWO_SIDES_M keeps one side: the one with more room (`Kerb.room`:
    its frontage's drives take theirs); on a tie its right (-1), so neighbours choose alike."""
    out = {}
    for (i, side), kerb in kb.items():
        other = kb.get((i, -side))
        if 2 * kerb.street.half < TWO_SIDES_M and other is not None:
            mine, theirs = kerb.room(), other.room()
            if mine < theirs or (mine == theirs and side > 0):
                continue
        out[(i, side)] = kerb
    return out


def _side_of(st: Street, xy) -> float:
    """Which side of the street a point is on: +1 its left, -1 its right."""
    s = float(st.line.project(Point(*xy)))
    p, t = st.at(s)
    d = np.asarray(xy, float) - p[0]
    return 1.0 if float(t[0, 0] * d[1] - t[0, 1] * d[0]) >= 0 else -1.0


def _kerbs_near(kb: dict, h: Home) -> list[tuple["Kerb", float]]:
    """The kerbs a household's cars may take, best first, each with where along it the door is: its own street's (its
    own side first), then any other whose street passes within KERB_REACH_M of the door, nearest first, the door's side
    of it first (a house on a turning head, whose kerbs rule 243 forbids, parks round the corner)."""
    mid = Point(*h.foot.mean(axis=0))
    ranked = []
    for (i, side), kerb in kb.items():
        mine = i == h.street
        d = 0.0 if mine else round(kerb.street.line.distance(mid), 3)
        if d > KERB_REACH_M:
            continue
        door_side = h.side if mine else _side_of(kerb.street, h.foot.mean(axis=0))
        at = h.s if mine else float(kerb.street.line.project(mid))
        ranked.append(((not mine, d, i, side != door_side), kerb, at))
    return [(kerb, s) for _, kerb, s in sorted(ranked, key=lambda r: r[0])]


def _kerb_spot(options, h: Home, body: int, carriageway, paved, region: Region):
    """The free place nearest the house's door at the first of its kerbs (`_kerbs_near`) with one within KERB_REACH_M
    along it and of the door, taken; or None. It lies wholly on the carriageway drawn (FIT_M) and off any paving, its
    middle in the region's half-open box."""
    _, length, width, *_ = BODIES[body]
    reach = np.arange(0.0, KERB_REACH_M + 1e-9, KERB_STEP_M)
    mid = h.foot.mean(axis=0)
    for kerb, s0 in options:
        road, paving = kerb.local(carriageway, paved)
        for d in reach:
            for s in ((s0 + d,) if d == 0 else (s0 - d, s0 + d)):
                if not kerb.free(s, length):
                    continue
                c, nose = kerb.place(s, body)
                if not _mine(region, c) or math.hypot(*(c - mid)) > KERB_REACH_M:
                    continue
                r = rectangle(c, nose, length, width)
                if not road.contains(r) or r.intersection(paving).area > 1e-3:
                    continue
                kerb.taken.append((s - length / 2, s + length / 2))
                return c, nose
    return None


def _mine(region: Region, c) -> bool:
    """Is the point in the region's half-open box (a car is drawn by one region, as a tree, #48)?"""
    return region.min_e <= c[0] < region.max_e and region.min_n <= c[1] < region.max_n


def _car(c, nose, drawn, body: int, colour: int, where: int, owner: int) -> Car:
    nose = np.asarray(nose, float)
    nose = nose / max(float(np.hypot(*nose)), 1e-12)
    z = float(np.asarray(drawn.sample(np.array([c[0]]), np.array([c[1]])), float)[0])
    wheels, pitch, roll = stance(drawn, c, nose, body)
    return Car(float(c[0]), float(c[1]), z, (float(nose[0]), float(nose[1])), body, colour, where, owner, wheels, pitch,
               roll)


def stance(drawn, c, nose, body: int) -> tuple[float, float, float]:
    """(wheels, pitch_deg, roll_deg) of a body standing at c (BNG) with its nose along `nose` (a unit vector): the plane
    through the ground as drawn at its four wheel points (its body's half wheelbase and half track about its middle,
    D157.6; the least squares plane, each wheel off it by the ground's twist alone): its height under the middle (the
    four's mean), and the turns Unreal's FRotator(pitch, yaw, roll) needs to bring the body's up axis onto the plane's
    normal: pitch nose up +, atan(rise towards the nose); roll left side up +, atan2(rise towards the left, hypot(1,
    that)), as FRotationMatrix rolls about the axis it has already pitched (D157.3)."""
    z, up_nose, up_left = _plane(drawn, c, nose, body)
    pitch = math.degrees(math.atan(up_nose))
    roll = math.degrees(math.atan2(up_left, math.hypot(1.0, up_nose)))
    return z, pitch, roll


def _plane(drawn, c, nose, body: int) -> tuple[float, float, float]:
    """The wheel plane `stance` turns a car onto: its height under the car's middle, and its rise towards the nose and
    towards the left (metres per metre)."""
    a, b = BODIES[body][5:7]  # half the wheelbase, half the track
    f = np.asarray(nose, float)
    left = np.array([-f[1], f[0]])
    pts = np.array([np.asarray(c, float) + sa * a * f + sb * b * left for sa in (1, -1) for sb in (1, -1)])
    fl, fr, rl, rr = np.asarray(drawn.sample(pts[:, 0], pts[:, 1]), float)
    return float((fl + fr + rl + rr) / 4), float(((fl + fr) - (rl + rr)) / (4 * a)), float(((fl + rl) - (fr + rr)) / (4 * b))


def floor_clear(drawn, c, nose, body: int) -> float:
    """How far a body standing at c (BNG), nose along `nose` (a unit vector), on its wheel plane (`stance`) keeps its
    floor over the ground as drawn: its floor FLOOR_M over the plane, as long and wide as the body and turned with it
    (along the plane towards the nose, across it to the left, out along its normal); the least height of that floor
    over the ground drawn under it. Read at every corner of the pieces its footprint cuts the street faces into
    (`drawn.corners`, where the ground has them: on a piece the gap is linear, so its least is at a corner, exactly; a
    drive is one), and every FLOOR_STEP_M or less over the footprint, edges and corners included (the terrain).
    Negative: some of its floor is in the ground (D157.6)."""
    _, length, width, *_ = BODIES[body]
    z, up_nose, up_left = _plane(drawn, c, nose, body)
    f = np.asarray(nose, float)
    left = np.array([-f[1], f[0]])
    ahead = np.array([f[0], f[1], up_nose])  # in the plane, towards the nose
    ahead /= np.linalg.norm(ahead)
    up = np.array([*(-up_nose * f - up_left * left), 1.0])
    up /= np.linalg.norm(up)
    side = np.cross(up, ahead)  # in the plane, to the left
    mid = np.array([c[0], c[1], z]) + FLOOR_M * up  # the floor's middle
    x, y = np.meshgrid(np.linspace(-length / 2, length / 2, math.ceil(length / FLOOR_STEP_M - 1e-9) + 1),
                       np.linspace(-width / 2, width / 2, math.ceil(width / FLOOR_STEP_M - 1e-9) + 1))
    xy = (mid + x.reshape(-1, 1) * ahead + y.reshape(-1, 1) * side)[:, :2]
    if hasattr(drawn, "corners"):
        ends = np.array([[1, 1], [1, -1], [-1, -1], [-1, 1]]) * [length / 2, width / 2]
        foot = shapely.Polygon((mid + ends @ np.array([ahead, side]))[:, :2])
        xy = np.vstack([xy, np.asarray(drawn.corners(foot), float).reshape(-1, 2)])
    floor = mid[2] - (xy - mid[:2]) @ up[:2] / up[2]  # the floor's plane over each point
    return float(np.min(floor - np.asarray(drawn.sample(xy[:, 0], xy[:, 1]), float)))


def export(cars: list[Car], stats: dict, region: Region, out_dir: Path) -> dict:
    """cars.json; returns the manifest's `cars` entry (never under `files`: the importer loads every file there as a
    glb)."""
    rows = [[round((c.e - region.origin_e) * 100, 1), round(-(c.n - region.origin_n) * 100, 1),
             round(c.ground * 100, 1), c.yaw_deg, c.body, c.colour, c.where, round(c.wheels * 100, 1),
             round(c.pitch, 2), round(c.roll, 2)] for c in cars]
    path = out_dir / "cars.json"
    path.write_text(json.dumps({"fields": list(FIELDS), "cars": rows}, separators=(",", ":")))
    return {
        "file": path.name, "bytes": path.stat().st_size, "count": len(cars),
        "bodies": [{"name": b[0], "length_m": b[1], "width_m": b[2], "height_m": b[3], "half_wheelbase_m": b[5],
                    "half_track_m": b[6]} for b in BODIES],
        "palette": [{"name": p[0], "srgb": list(p[1])} for p in PALETTE],
        "where": list(WHERE),
        "stats": stats,
    }
