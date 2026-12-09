"""Front steps (#81): a flight of steps, or a landing block, under a front door whose sill stands over the ground.

A door's sill stands on the highest ground across the door as the wall draws it (D74, meshes.door_ground), so where
the ground falls across the door, or away from the wall, the sill stands over it (up to 1.12 m in the nine regions)
and the door floated. The owner's call (2026-12-09): steps or a landing under it, not the ground graded up.

A flight is read from the drawn "door" part (its first two corners are the sill's ends, as door_ground reads them),
so it follows the door wherever the wall draws it. It runs straight out from the wall, WIDTH_M wide on the door's
middle (the leaf and a little each side), as one closed solid: the stepped side profile carried across its width.
- Its top tread is a landing level with the sill, LANDING_M deep; below it treads GOING_M deep, and equal risers of
  at most RISE_MAX_M down to the terrain at the flight's foot (UK Building Regulations Part M approach steps: rises
  of 150-170 mm, goings of at least 280 mm); at most RISERS_MAX, where the ground falls away faster than steps can.
  A pavement or road drawn there lies over the terrain (by at most a kerb, 0.15 m, and on a bank less: the kerb caps
  it), so it buries the bottom tread a little rather than leave a taller last riser.
- Treads are level, as real steps are; the solid runs down to `sink` under the lowest ground beneath it, so on ground
  falling across the flight its low side shows as a plinth and its high side meets the ground.
- Hard limits: it keeps ROAD_CLEAR_M off a carriageway and BUILDING_CLEAR_M off any building, its own included, on
  every line across it. A door with not even a LANDING_MIN_M doorstep's room before one of them gets none (`treads`
  empty: a door on a party wall, or on a carriageway's edge; counted).
- A soft limit: it leaves FOOTWAY_CLEAR_M of a footway clear (the walks run along footways), read on every line
  across it. Where it would not fit, it is drawn as steep as a private stair may be (Part K: rises up to RISE_TIGHT_M,
  goings down to GOING_TIGHT_M, a LANDING_TIGHT_M landing); where even that does not fit, it stops where it must and
  its last riser takes the rest (`short`); a doorstep (LANDING_TIGHT_M, or as much as the hard limits leave) even
  where a footway has no room for it.
- Two flights side by side (the doors of a pair of semis, a terrace) that would touch are each trimmed at the line
  midway between them, on its own wall (`apart`): each keeps its own sill (D74's).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import roofs

STEP_MIN_M = 0.15       # a sill no more than this over its ground gets no step
RISE_MAX_M = 0.18       # equal risers of at most this ...
GOING_M = 0.28          # ... on treads this deep ...
LANDING_M = 0.6         # ... under a landing this deep, level with the sill
WIDTH_M = 1.3           # a flight's width, on the door's middle (a 1 m leaf and 0.15 m each side)
RISERS_MAX = 8          # a flight's risers at most (1.44 m at RISE_MAX_M; the highest sill over its ground is 1.12 m):
                        # where the ground falls away from the door faster than steps can, the flight stops there
RISE_TIGHT_M = 0.22     # where a flight does not fit: Part K's steepest private stair ...
GOING_TIGHT_M = 0.22
LANDING_TIGHT_M = 0.3   # ... and a doorstep for a landing
LANDING_MIN_M = 0.15    # a doorstep is no shallower than this; with less room before a hard limit, no step
ROAD_CLEAR_M = 0.3      # a flight stops this far off a carriageway ...
BUILDING_CLEAR_M = 0.05  # ... and off a building (both hard limits) ...
FOOTWAY_CLEAR_M = 1.2   # ... and leaves this much of a footway clear (a soft one)
REACH_M = 6.0           # how far out from the wall the ground and the streets are read
READ_M = 0.05           # every this far
LINES = 5               # on this many lines across the flight
APART_M = 0.02          # two flights trimmed at their midline stand this far apart
APART_COS = math.cos(math.radians(18))  # flights facing within this are side by side, and trimmed


@dataclass(frozen=True)
class Flight:
    """A flight in BNG: from `mid` on the wall, `out` away from it and `along` it (to the right looking out);
    across lo..hi along it; treads ((d0, d1, top), ...) out from the wall, the landing first (none: no room for a
    step); its solid's foot."""
    way_id: int
    mid: tuple[float, float]
    out: tuple[float, float]
    along: tuple[float, float]
    lo: float
    hi: float
    sill: float
    treads: tuple[tuple[float, float, float], ...]
    bottom: float
    short: bool = False

    @property
    def depth(self) -> float:
        return self.treads[-1][1] if self.treads else 0.0

    def footprint(self) -> Polygon:
        m, o, t = (np.asarray(x) for x in (self.mid, self.out, self.along))
        return Polygon([m + t * self.lo, m + t * self.hi, m + t * self.hi + o * self.depth,
                        m + t * self.lo + o * self.depth])


def _outward(foot: np.ndarray, footprint: Polygon) -> tuple[np.ndarray, np.ndarray] | None:
    """(out, along): unit vectors away from the wall the door's foot lies on, and along it to the right looking out."""
    t = foot[1] - foot[0]
    length = float(np.hypot(*t))
    if length < 1e-6:
        return None
    t = t / length
    n = np.array([t[1], -t[0]])
    mid = foot.mean(axis=0)
    inside = [bool(shapely.contains_xy(footprint, *(mid + s * 0.25 * n))) for s in (1.0, -1.0)]
    if inside[0] and not inside[1]:
        n = -n
    elif inside[0] == inside[1]:  # a door on a wall too thin to tell: the outline's own turning sense decides
        if not footprint.exterior.is_ccw:
            n = -n
    return n, np.array([n[1], -n[0]])


def _across(foot: np.ndarray) -> np.ndarray:
    """The door's foot read at 9 points from one jamb to the other, as meshes.door_ground reads it."""
    return foot[0] + np.linspace(0.0, 1.0, 9)[:, None] * (foot[1] - foot[0])


def over(foot: np.ndarray, sill: float, surface) -> float:
    """How far a door's sill stands over the lowest ground across it (#81's measure)."""
    q = _across(np.asarray(foot, dtype=float))
    return sill - float(np.min(surface.sample(q[:, 0], q[:, 1])))


def needed(foot: np.ndarray, sill: float, surface) -> bool:
    return over(foot, sill, surface) > STEP_MIN_M


def _first(hit: np.ndarray, ds: np.ndarray) -> float:
    """How far out a line meets something (the last reading before it), or inf."""
    return float(ds[np.argmax(hit)] - READ_M) if hit.any() else math.inf


def plan(way_id: int, foot: np.ndarray, sill: float, footprint: Polygon, surface, roads=None, paved=None,
         others=None, sink: float = 0.5) -> Flight | None:
    """The flight under a door (foot: its sill's two ends, BNG; sill: its height), None if it needs none (`needed`),
    or one with no treads if not even a doorstep has room. roads: carriageways; paved: street surfaces, of which those
    not on a carriageway are footways; others: other buildings' outlines near it (shapely, BNG; or None)."""
    foot = np.asarray(foot, dtype=float)
    q = _across(foot)
    if not needed(foot, sill, surface):
        return None
    dirs = _outward(foot, footprint)
    if dirs is None:
        return None
    out, along = dirs
    mid = foot.mean(axis=0)
    half = WIDTH_M / 2  # on the door's middle, whatever its quad's width (textures' batch 2 narrows it to 1.2 m)

    # the ground out from the wall, read on lines across the flight, and what lies there
    ds = np.arange(READ_M, REACH_M + READ_M / 2, READ_M)
    across = np.linspace(-half, half, LINES)
    pts = mid + ds[:, None, None] * out + across[None, :, None] * along  # (d, line, 2)
    e, n = pts[..., 0], pts[..., 1]
    ground = surface.sample(e, n)
    centre = ground[:, LINES // 2]
    none = np.zeros(e.shape, bool)
    on_road = shapely.contains_xy(roads, e, n) if roads is not None and not roads.is_empty else none
    on_paved = shapely.contains_xy(paved, e, n) & ~on_road if paved is not None and not paved.is_empty else none
    blocked = shapely.contains_xy(footprint, e, n)  # its own outline, where it turns back across the flight
    if others is not None:
        blocked = blocked | shapely.contains_xy(others, e, n)

    hard = soft = math.inf
    for j in range(LINES):  # each line on its own: a kerb or a wall at an angle to this one meets them at different d
        hard = min(hard, _first(on_road[:, j], ds) - ROAD_CLEAR_M, _first(blocked[:, j], ds) - BUILDING_CLEAR_M)
        if on_paved[:, j].any():
            i0 = int(np.argmax(on_paved[:, j]))
            i1 = i0 + (int(np.argmax(~on_paved[i0:, j])) if (~on_paved[i0:, j]).any() else len(ds) - i0)
            start, width = ds[i0] - READ_M, ds[i1 - 1] - ds[i0] + READ_M  # the footway this line crosses
            soft = min(soft, max(start, start + width - FOOTWAY_CLEAR_M))
    limit = min(hard, soft)
    sides = (float(mid[0]), float(mid[1])), (float(out[0]), float(out[1])), (float(along[0]), float(along[1]))
    if hard < LANDING_MIN_M:  # not even a doorstep: the door is on a party wall, or on the carriageway's edge
        return Flight(way_id, *sides, -half, half, float(sill), (), float(sill), True)

    def foot_at(d):
        return float(np.interp(d, ds, centre))

    def sized(rise_max, going, landing):
        """(risers, depth, drop): equal risers of at most rise_max from the sill to the ground at the flight's foot
        (that foot moves out as risers are added: a few rounds settle it); at most RISERS_MAX."""
        k = 1
        for _ in range(RISERS_MAX):
            depth = landing + (k - 1) * going
            more = max(1, math.ceil((sill - foot_at(depth)) / rise_max - 1e-9))
            if more <= k or k == RISERS_MAX:
                break
            k = min(more, RISERS_MAX)
        depth = landing + (k - 1) * going
        return k, depth, sill - foot_at(depth)

    short = False
    k, depth, drop = sized(RISE_MAX_M, GOING_M, LANDING_M)
    going, landing, rise_max = GOING_M, LANDING_M, RISE_MAX_M
    if depth > limit:
        k, depth, drop = sized(RISE_TIGHT_M, GOING_TIGHT_M, LANDING_TIGHT_M)
        going, landing, rise_max = GOING_TIGHT_M, LANDING_TIGHT_M, RISE_TIGHT_M
    if depth > limit:  # it does not fit: a doorstep, and as many treads as fit; the last riser takes the rest
        short = True
        landing = min(LANDING_TIGHT_M, hard)
        k = 1 + max(0, int(math.floor((limit - landing) / going + 1e-9)))
        depth = landing + (k - 1) * going
        rise = min(RISE_TIGHT_M if k > 1 else 0.0, max(sill - foot_at(depth), 0.0) / k)
    else:
        rise = max(drop, 0.0) / k
        if rise > rise_max + 1e-9:  # RISERS_MAX reached: the ground falls away faster than steps do; the last riser
            short, rise = True, rise_max  # takes the rest
    treads = [(0.0, landing, sill)] + [(landing + (j - 1) * going, landing + j * going, sill - j * rise)
                                       for j in range(1, k)]
    under = ds <= depth + READ_M / 2
    low = float(np.min(ground[under])) if under.any() else float(np.min(ground[0]))
    low = min(low, float(np.min(surface.sample(q[:, 0], q[:, 1]))))
    return Flight(way_id, *sides, -half, half, float(sill), tuple(treads), min(low, treads[-1][2]) - sink, short)


def apart(flights: list[Flight]) -> tuple[list[Flight], int, int]:
    """Flights that would touch, trimmed: two side by side (facing within APART_COS: the doors of semis or a terrace)
    each on its own wall at the line midway between their middles. (the flights, pairs trimmed, pairs still touching:
    any other pair, or one the trim leaves touching, as two walls at an angle can)."""
    flights = list(flights)
    if len(flights) < 2:
        return flights, 0, 0
    trimmed = left = 0
    tree = shapely.STRtree([f.footprint() for f in flights])
    for i, j in zip(*tree.query([f.footprint().buffer(APART_M) for f in flights], predicate="intersects")):
        if i >= j or not (flights[i].treads and flights[j].treads):
            continue
        a, b = flights[i], flights[j]
        if float(np.asarray(a.out) @ np.asarray(b.out)) < APART_COS:
            left += 1
            continue
        gap = np.asarray(b.mid) - np.asarray(a.mid)
        sa, sb = float(gap @ np.asarray(a.along)), float(-gap @ np.asarray(b.along))  # each one's neighbour, along it
        if abs(sa) < 1e-6 or abs(sb) < 1e-6:
            left += 1
            continue

        def trim(f, s):
            return (replace(f, hi=min(f.hi, s / 2 - APART_M / 2)) if s > 0
                    else replace(f, lo=max(f.lo, s / 2 + APART_M / 2)))

        na, nb = trim(a, sa), trim(b, sb)
        if (na, nb) != (a, b):
            trimmed += 1
        if na.footprint().distance(nb.footprint()) < APART_M / 2:
            left += 1
        flights[i], flights[j] = na, nb
    return flights, trimmed, left


def part(flight: Flight, origin: tuple[float, float]) -> roofs.Part:
    """The flight as one closed solid (local metres), each face its own vertices (flat, sharp-edged), UVs in metres:
    treads and the foot in plan, risers and the back across and up, the two sides out and up. The sides are drawn a
    tread's column at a time, each fanned from its foot (earcut across the profile laid needles along the treads'
    corners, which stand in a line); the foot is drawn under each column, so every edge meets its twin."""
    m = np.asarray(flight.mid) - np.asarray(origin, dtype=float)
    o, t = np.asarray(flight.out), np.asarray(flight.along)
    lo, hi, bottom, treads = flight.lo, flight.hi, flight.bottom, flight.treads
    if hi - lo < 1e-3 or not treads:
        return roofs.Part(np.empty((0, 3)), np.empty((0, 3), int), np.empty((0, 2)))

    def at(d, s, z):
        p = m + o * d + t * s
        return [p[0], p[1], z]

    verts, faces, uvs = [], [], []

    def poly(corners, uv, normal):
        """A convex face, fanned from its first corner, wound to face `normal`."""
        base = len(verts)
        verts.extend(corners)
        uvs.extend(uv)
        c = np.asarray(corners)
        flip = np.cross(c[1] - c[0], c[2] - c[0]) @ normal < 0
        faces.extend([[base, base + k + 1, base + k] if flip else [base, base + k, base + k + 1]
                      for k in range(1, len(corners) - 1)])

    up, down = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])
    out3, back3 = np.array([*o, 0.0]), np.array([*-o, 0.0])
    for k, (d0, d1, z) in enumerate(treads):
        below = treads[k + 1][2] if k + 1 < len(treads) else bottom
        poly([at(d0, lo, z), at(d0, hi, z), at(d1, hi, z), at(d1, lo, z)], [[lo, d0], [hi, d0], [hi, d1], [lo, d1]], up)
        poly([at(d1, lo, z), at(d1, hi, z), at(d1, hi, below), at(d1, lo, below)],
             [[lo, z], [hi, z], [hi, below], [lo, below]], out3)
        poly([at(d0, lo, bottom), at(d1, lo, bottom), at(d1, hi, bottom), at(d0, hi, bottom)],
             [[lo, d0], [lo, d1], [hi, d1], [hi, d0]], down)
        # the column's side, from its foot: (d0, foot), (d1, foot), (d1, the next tread's top), (d1, z), (d0, z)
        profile = [(d0, bottom), (d1, bottom)] + ([(d1, below)] if k + 1 < len(treads) else []) + [(d1, z), (d0, z)]
        for s, sense in ((lo, -1.0), (hi, 1.0)):
            poly([at(d, s, zz) for d, zz in profile], [[d, zz] for d, zz in profile], np.array([*(t * sense), 0.0]))
    z0 = treads[0][2]
    poly([at(0, lo, bottom), at(0, hi, bottom), at(0, hi, z0), at(0, lo, z0)],
         [[lo, bottom], [hi, bottom], [hi, z0], [lo, z0]], back3)
    return roofs.Part(np.asarray(verts, dtype=float), np.asarray(faces, dtype=int), np.asarray(uvs, dtype=float))
