"""Road markings (#127 step 4): white lines painted on the tarmac, as the Traffic Signs Regulations and General
Directions 2016 (TSRGD, SI 2016/362) draw them, with the Traffic Signs Manual's rules for where (chapters 3 and 5).
The dimensions were pinned against those sources on #127 (2026-12-13).

- **Centre lines** (diagram 1008: CENTRE_MARK_M marks, CENTRE_GAP_M gaps, CENTRE_W_M wide) along two-way main roads
  CENTRE_MIN_WIDTH_M wide or more (`centred`). They run along the chain of ways that carries straight on through a
  junction (flags.chains), and stop short of a give-way line where a chain ends on another such road.
- **Give-way lines** (diagram 1003A: two lines GIVE_W_M wide, GIVE_GAP_M apart, GIVE_MARK_M marks and GIVE_SPACE_M
  gaps) across the mouth of a public road (GIVE_CLASSES) whose way ends on a road with a centre line: their near edge
  on that road's edge, over the minor road's own carriageway, to its centre (the approach side; UK traffic keeps
  left), or across it where it is one-way or half of it is under GIVE_FULL_HALF_M; none where a one-way road leads
  away from the junction.

The marks are clipped to the drawn tarmac and the landmark roads, conformed to the terrain's triangles as the tarmac
is (streets.conform) and lifted MARK_LIFT_M over it: one mesh in M_marking (textures: worn white paint). Not on decks
(their ribbons are drawn apart) nor on roads over CENTRE_MAX_MPH, whose larger module is not pinned yet.

Phase at a seam (D22): along a chain, u is a whole number of CENTRE_PERIOD_M wherever the chain crosses the region's
own outline (flags._anchored, stretched between two), and every dash is centred on a whole period, so it lies alike
whichever way the chain runs. The two regions at a seam both anchor there, so a dash centred on the seam is drawn
half by each. Anchored at every line of the 25 m grid instead (as the flags are), two crossings 5 m apart would
stretch a 6 m period by up to 60 %.
"""
from __future__ import annotations

import math
import re

import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring

from . import flags, streets
from .osm import Way
from .region import Region

MARK_LIFT_M = 0.005                 # over the tarmac: a coat of thermoplastic paint
CENTRE_W_M = 0.1                    # diagram 1008: 100 mm (150 mm on roads 10 m wide or more: none here)
CENTRE_MARK_M, CENTRE_GAP_M = 2.0, 4.0
CENTRE_PERIOD_M = CENTRE_MARK_M + CENTRE_GAP_M
CENTRE_MIN_WIDTH_M = 5.5            # TSM 5 2.5.9: no centre line on a road narrower than this
CENTRE_CLASSES = frozenset({"trunk", "primary", "secondary", "tertiary"})
CENTRE_MAX_MPH = 40.0               # the small module (2 m / 4 m) is for roads of 40 mph or less
GIVE_W_M, GIVE_GAP_M = 0.2, 0.3     # diagram 1003A: two lines each 200 mm wide, 300 mm apart
GIVE_MARK_M, GIVE_SPACE_M = 0.6, 0.3
GIVE_CLASSES = frozenset({"trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street"})
GIVE_FULL_HALF_M = 2.75             # TSM 3 3.2.4: across the whole mouth where half of it would be narrower than this
STEM_CLEAR_M = 0.5                  # a stem's centre line stops this far short of its give-way line
ON_M = 1e-3                         # a way's end this close to a road's line lies on it (they share the node)
SHALLOW = 0.3                       # a road meeting another at under asin(this) (17 deg) to its edge: no give-way line
ONEWAY = frozenset({"yes", "1", "true", "-1", "reversible"})
ROUNDABOUT = frozenset({"roundabout", "circular"})


def two_way(way: Way) -> bool:
    return way.tags.get("oneway") not in ONEWAY and way.tags.get("junction") not in ROUNDABOUT


def mph(way: Way) -> float | None:
    """The way's speed limit in mph (a bare number is km/h, as OSM has it), or None."""
    m = re.match(r"^\s*([\d.]+)\s*(mph)?", way.tags.get("maxspeed", ""))
    if not m:
        return None
    return float(m.group(1)) if m.group(2) else float(m.group(1)) / 1.609344


def centred(way: Way, width: float) -> bool:
    """Has a centre line: a two-way main road CENTRE_MIN_WIDTH_M wide or more, of CENTRE_MAX_MPH or less, not tagged
    `lane_markings=no`."""
    speed = mph(way)
    return (way.tags.get("highway") in CENTRE_CLASSES and two_way(way) and width >= CENTRE_MIN_WIDTH_M - 1e-9
            and (speed is None or speed <= CENTRE_MAX_MPH + 1e-9) and way.tags.get("lane_markings") != "no")


def _parts(line) -> list[LineString]:
    return [p for p in shapely.get_parts(line) if p.geom_type == "LineString" and p.length > 0]


def _unanchored(u: np.ndarray, anchors: np.ndarray, module: float) -> np.ndarray:
    """The inverse of flags._anchored: metres along the chain at which u falls."""
    u = np.asarray(u, float)
    if not len(anchors):
        return u
    n = np.maximum(np.round(np.diff(anchors) / module), 1.0)
    at = np.concatenate([[0.0], np.cumsum(n * module)])
    s = np.interp(u, at, anchors)
    return np.where(u < 0.0, anchors[0] + u, np.where(u > at[-1], anchors[-1] + u - at[-1], s))


def _outline_anchors(line: LineString, outline) -> np.ndarray:
    """Metres along `line` at which it crosses the region's outline, ascending."""
    hits = line.intersection(outline)
    s = sorted({round(line.project(p), 9) for p in shapely.get_parts(hits) if p.geom_type == "Point"})
    return np.array(s, float)


def centre_lines(chains: list[np.ndarray], outline, cuts: dict | None = None) -> list:
    """The centre line's dashes along each chain (polygons, BNG): CENTRE_MARK_M long, each centred on a whole
    CENTRE_PERIOD_M of u (its chain's metres, anchored on the outline). A chain wholly inside the region crosses no
    outline: its dashes are phased from its first vertex, as flags.chains runs it (the same every build; it meets no
    seam, so no neighbour has to agree). cuts: chain index -> where its dashes are not drawn (a stem's end at its
    give-way line)."""
    out = []
    for i, p in enumerate(chains):
        cut = (cuts or {}).get(i)
        line = LineString(p)
        length = line.length
        anchors = _outline_anchors(line, outline)
        u0, u1 = flags._anchored(np.array([0.0, length]), anchors, CENTRE_PERIOD_M)
        half = CENTRE_MARK_M / 2
        for k in range(math.ceil((u0 - half) / CENTRE_PERIOD_M), math.floor((u1 + half) / CENTRE_PERIOD_M) + 1):
            mid = float(_unanchored(np.array([k * CENTRE_PERIOD_M]), anchors, CENTRE_PERIOD_M)[0])
            s0, s1 = max(mid - half, 0.0), min(mid + half, length)  # whole marks: the gaps take any stretch
            if s1 - s0 < 1e-3:
                continue
            dash = substring(line, s0, s1).buffer(CENTRE_W_M / 2, cap_style="flat")
            out.append(dash.difference(cut) if cut is not None else dash)
    return out


def _tangent(line: LineString, at: Point) -> np.ndarray:
    """The unit direction of `line`'s segment nearest `at`."""
    p = np.asarray(line.coords)[:, :2]
    s = line.project(at)
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    j = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(p) - 2))
    t = p[j + 1] - p[j]
    return t / np.linalg.norm(t)


def give_way(at: np.ndarray, major: LineString, half: float, minor: LineString, minor_half: float,
             full: bool) -> list:
    """Diagram 1003A where `minor` (its line ending at `at`, half width minor_half) meets `major` (half width `half`):
    two dashed lines along the major road's edge, the first's near edge on it, clipped to the minor road's
    carriageway (and to its approach side unless `full`). Polygons, BNG; [] where the minor road meets too shallow."""
    j = Point(at)
    end = minor.project(j)
    ahead = minor.interpolate(min(3.0, minor.length) if end < minor.length / 2 else max(minor.length - 3.0, 0.0))
    d = np.asarray(ahead.coords[0])[:2] - at
    if np.linalg.norm(d) < 1e-6:
        return []
    d /= np.linalg.norm(d)
    t = _tangent(major, j)
    n = np.array([-t[1], t[0]])
    if n @ d < 0:
        n = -n
    if n @ d < SHALLOW:
        return []
    c0 = at + d * (half / (n @ d))                 # where the minor road's centreline crosses the major's edge
    left = np.array([d[1], -d[0]])                 # left of a car approaching the junction (along -d)
    sign = 1.0 if t @ left >= 0 else -1.0          # which way along the edge the approach side lies
    # how far along the edge the mouth runs from c0, out to the second line's far side (the mouth shifts along the
    # edge with depth where the roads meet obliquely)
    reach = (minor_half + (2 * GIVE_W_M + GIVE_GAP_M) * abs(t @ d)) / (n @ d)
    body = minor.buffer(minor_half, cap_style="flat")
    if not full:  # the approach side: left of the minor road's centreline, as a car arriving at the junction sees it
        body = body.intersection(Polygon([c0 - d * 50, c0 - d * 50 + left * 50, c0 + d * 50 + left * 50, c0 + d * 50]))
    pitch = GIVE_MARK_M + GIVE_SPACE_M
    starts = (np.arange(-math.ceil(reach / pitch) - 1, math.ceil(reach / pitch) + 1) * pitch
              - (GIVE_MARK_M / 2 if full else 0.0))
    out = []
    for off in (0.0, GIVE_W_M + GIVE_GAP_M):
        for a in starts:
            a0, a1 = sign * a, sign * (a + GIVE_MARK_M)
            q = [c0 + t * a0 + n * off, c0 + t * a1 + n * off, c0 + t * a1 + n * (off + GIVE_W_M),
                 c0 + t * a0 + n * (off + GIVE_W_M)]
            g = Polygon(q).intersection(body)
            if not g.is_empty and g.area > 1e-6:
                out.append(g)
    return out


def marks(ways: list[tuple[Way, object, float]], region: Region) -> object:
    """Every mark of the region's carriageways (streets.Streets.ways), as polygons in BNG, unclipped."""
    outline = box(region.min_e, region.min_n, region.max_e, region.max_n).exterior
    cen = [(w, line, width) for w, line, width in ways if centred(w, width)]
    chains = [c for c, _, _ in flags.chains([(line, 0.0, "centre") for _, line, _ in cen])]
    lines = [LineString(c) for c in chains]
    tree = shapely.STRtree(lines) if lines else None
    out = []
    for w, line, width in ways:
        if w.tags.get("highway") not in GIVE_CLASSES or tree is None:
            continue
        one = {"-1": 1, **dict.fromkeys(ONEWAY - {"-1", "reversible"}, 0)}.get(w.tags.get("oneway"))
        for part in _parts(line):
            for at_end, end in enumerate((np.asarray(part.coords[0])[:2], np.asarray(part.coords[-1])[:2])):
                if one == at_end:
                    continue  # a one-way road leading away from here: no traffic arrives to give way
                j = Point(end)
                for k in tree.query(j, predicate="dwithin", distance=ON_M):
                    major = lines[k]
                    s = major.project(j)
                    if s < 1.0 or s > major.length - 1.0:
                        continue  # at the major chain's own end: the road carries on, or turns a corner
                    step = part.interpolate(2.0 if part.project(j) < part.length / 2 else part.length - 2.0)
                    if major.distance(step) < 0.1:
                        continue  # the minor way is the major chain itself, carrying on through
                    # the major road's half width there: of its ways through here (not this one, a stem's own)
                    half = min((wd / 2 for w2, l, wd in cen if w2 is not w and l.distance(j) < ON_M), default=None)
                    if half is None:
                        continue
                    full = not two_way(w) or width / 2 < GIVE_FULL_HALF_M - 1e-9
                    out += give_way(end, major, half, part, width / 2, full)
    out += centre_lines(chains, outline, _stops(chains, ways))
    return shapely.union_all([g for g in out if not g.is_empty]) if out else shapely.GeometryCollection()


def _stops(chains: list[np.ndarray], ways: list[tuple[Way, object, float]]) -> dict:
    """{chain index: where its dashes stop}: a chain ending on another carriageway (a T-junction's stem, a road into
    a roundabout) stops STEM_CLEAR_M short of its edge, or of its give-way line where that road has a centre line.
    A way running within 45 deg of the chain's line at its end, either way (one of the chain's own ways; the road
    carrying on as another class), is no such road."""
    if not chains:
        return {}
    parts = [(p, width, w) for w, line, width in ways for p in _parts(line)]
    tree = shapely.STRtree([p for p, _, _ in parts])
    cos_max = math.cos(math.radians(45.0))
    out = {}
    for i, c in enumerate(chains):
        for end, inward in ((c[0], c[1] - c[0]), (c[-1], c[-2] - c[-1])):
            outward = -inward / np.linalg.norm(inward)
            j = Point(end)
            for k in tree.query(j, predicate="dwithin", distance=ON_M):
                p, width, w = parts[k]
                s = p.project(j)
                ahead = [p.interpolate(min(s + 1.0, p.length)), p.interpolate(max(s - 1.0, 0.0))]
                away = [a for a in (np.asarray(h.coords[0])[:2] - end for h in ahead) if np.linalg.norm(a) > 1e-6]
                if not away or any(abs(a @ outward) / np.linalg.norm(a) > cos_max for a in away):
                    continue  # along the chain's line: its own way, or the road carrying on
                clear = width / 2 + STEM_CLEAR_M + (2 * GIVE_W_M + GIVE_GAP_M if centred(w, width) else 0.0)
                cut = p.buffer(clear).intersection(j.buffer(width / 2 + 20.0))
                out[i] = cut if i not in out else out[i].union(cut)
    return out


def marking_mesh(s: "streets.Streets", region: Region, surface) -> trimesh.Trimesh | None:
    """The marks (`marks`) on the drawn tarmac and landmark roads, conformed to the terrain's triangles and lifted
    MARK_LIFT_M over the tarmac: one mesh in M_marking, UVs planar in world phase."""
    drawn = shapely.union_all([s.carriageway, *s.landmarks.values()])
    geom = marks(s.ways, region).intersection(drawn)
    if geom.is_empty:
        return None
    verts, faces = streets.conform(geom, region, cdt=True)  # no thin ears for _drawn to drop (#145)
    if not len(faces):
        return None
    z = np.asarray(surface.sample(verts[:, 0], verts[:, 1]), float) + streets.LIFT_CARRIAGEWAY_M + MARK_LIFT_M
    x, y = region.to_local(verts[:, 0], verts[:, 1])
    v = np.column_stack([x, y, z])
    return streets._drawn([(v, faces, streets._planar_uv(v[:, :2], region, "marking"))], "marking")
