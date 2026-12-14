"""Rivers, streams and ponds: a water surface where OSM maps water, at the level the LIDAR shows.

LIDAR does not see through water, so the DTM across a river channel is the water surface: flat, and
lowest across the channel. For each OSM waterway line, the level every STEP_M is a low percentile of the
drawn ground across the channel (the minimum is bank noise, 0.3-0.5 m too low); the best never-rising
curve through those (isotonic regression) is the level, so weirs become steps and no single low reading
drags the rest of the river down. Lines drawn against the slope are reversed. Ponds and reservoirs with no
waterway get one flat level.

Where a waterway crosses a seam with a world neighbour, its level is pinned there to the median of the readings
at up to PIN_STATIONS stations either side of the crossing (as many on each side, so a way's end or a short reach
does not make it one-sided), on the ground both neighbours read there (meshes.GroundBeyond), and each stretch
between pins is fitted on its own between their levels. Neighbours fit their never-rising curves over different
reaches, so without the pins a bad reading one region sees and the other does not set different levels at the
seam (#37: 0.15 m at town-centre|west-park). Both sides compute the same pin when both reach PIN_STATIONS x STEP_M
past the seam (GroundBeyond's 60 m; not nursery-lane's 8 m) and a river crosses no other seam upstream at a lower
level (pins are made never rising). Outer edges get no pin: there is nothing to meet, and a pin there only takes
whatever the ground reads (a culvert, a road over a stream: #37's review). D43.

The outline is the OSM water areas (natural=water, waterway=riverbank, reservoirs and basins) plus each
waterway line widened to its width (tag, or a default by kind), so streams without a mapped area still
show. The surface is meshed on the terrain's own triangles (streets.conform) so it can follow the river's fall,
sits LIFT_M above the level (the drawn ground at the waterline is the level itself) and has no collision in Unreal.

The water never stands above its bank (#44): a stream narrower than the 2 m grid is not resolved by the drawn
ground, which then undulates 0.5-1 m along it, and the never-rising level runs through the middle of that, up to
2 m proud in every trough. So the surface is held down to its banks: at any vertex it stands at most BANK_TOL_M
above the lowest bank within BANK_REACH_M, plus BANK_SLOPE per metre from that bank (the river's middle may stand
over a low spot on one bank; a deep reading in the middle, which is not a bank, holds nothing down). Banks are
the outline's vertices and its crossings of the terrain's lattice (grid lines and diagonals), which are exactly
the mesh's outline vertices, read on the unclipped outline up to BANK_REACH_M past the region, so both sides of a
seam hold their water down alike. Within a terrain triangle water and ground are both planar, so the bound holds
along every edge, not only at vertices.

Each vertex carries its flow in COLOR_0 (#156, D156.2), for a material that pans a normal map along it (Unreal's
M_Water): the direction of the waterway that sets its level, downstream along its line (the line's chord CHORD_M either
side of the vertex's nearest point, so the line's kinks do not crease the flow), at a speed typical of its kind
(SPEED_MPS). Not from the level's fall: over the 50-100 m a region reads alike with its neighbour, the LIDAR's fall is
noise (a third of the stations read the river rising), and the fitted level's is a staircase each region fits over its
own reach. Ponds and water no waterway reaches stand still. flow_colours() gives the encoding. Its UVs are in the
world level's phase (uv_m, #156 D156.4), where M_Water samples its ripples (textures' T_water_N).
"""
from __future__ import annotations


import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Point, Polygon, box
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.ops import unary_union

from . import meshes, world
from .osm import Way
from .region import Region

STEP_M = 2.0
LIFT_M = 0.15            # above the level: the drawn 2 m ground is not perfectly flat across the channel
LEVEL_PERCENTILE = 25
MEDIAN_STATIONS = 5      # a one-off deep hole (a pool, a LIDAR void) must not set the level for the reach
REVERSE_M = 0.3          # a line whose end is this much higher than its start is drawn against the flow
PIN_STATIONS = 10        # a seam's level: the median of the readings this many stations either side (#37)
SEARCH_M = 30.0  # outline pieces take the level of the nearest waterway within this distance
BANK_TOL_M = 0.1         # the surface stands at most LIFT_M + this above the drawn ground at its bank (#44)
BANK_SLOPE = 0.25        # and rises at most this much per metre away from a bank
BANK_REACH_M = 8.0       # banks further away hold nothing down
WIDTH_M = {"river": 6.0, "canal": 6.0, "stream": 2.0, "ditch": 1.0, "drain": 1.0}
# Flow (#156): a lowland river's and its brooks' ordinary flow, m/s (Unreal's spike panned the Uck at 0.3)
SPEED_MPS = {"river": 0.4, "canal": 0.1, "stream": 0.3, "ditch": 0.15, "drain": 0.15}
DEFAULT_SPEED_MPS = 0.2
SPEED_SCALE_MPS = 1.0    # COLOR_0's blue is speed / this
CHORD_M = 4.0            # a vertex flows along its line's chord this far either side of its nearest point
AREA_TAGS = (("natural", "water"), ("waterway", "riverbank"), ("landuse", "reservoir"), ("landuse", "basin"))


def is_area(way: Way) -> bool:
    return way.closed and any(way.tags.get(k) == v for k, v in AREA_TAGS)


def width(way: Way) -> float | None:
    w = way.tags.get("width")
    if w:
        try:
            return float(w.split()[0])
        except ValueError:
            pass
    return WIDTH_M.get(way.tags.get("waterway", ""))


def speed(way: Way) -> float:
    """A waterway's speed in m/s, by kind (#156)."""
    return SPEED_MPS.get(way.tags.get("waterway", ""), DEFAULT_SPEED_MPS)


def _fit(c: np.ndarray, z: np.ndarray, pins: list[tuple[float, float]]) -> tuple[np.ndarray, np.ndarray]:
    """Never-rising levels at chainages c from filtered readings z, passing exactly through each pin (chainage,
    level; in order, levels never rising): each stretch between pins is fitted on its own and kept between the
    levels of the pins either side. Returns (chainages, levels) with a station at every pin."""
    if not pins:
        return c, _non_increasing(z)
    cuts, levels = [pc for pc, _ in pins], [lv for _, lv in pins]
    bounds, upper, lower = [-np.inf, *cuts, np.inf], [np.inf, *levels], [*levels, -np.inf]
    out_c, out_z = [], []
    for k in range(len(bounds) - 1):
        sel = (c > bounds[k] + 1e-6) & (c < bounds[k + 1] - 1e-6)
        if sel.any():
            out_c.append(c[sel])
            out_z.append(np.clip(_non_increasing(z[sel]), lower[k], upper[k]))
        if k < len(cuts):
            out_c.append(np.array([cuts[k]]))
            out_z.append(np.array([levels[k]]))
    return np.concatenate(out_c), np.concatenate(out_z)


def _non_increasing(y: np.ndarray) -> np.ndarray:
    """Least-squares non-increasing fit (pool adjacent violators)."""
    blocks: list[list[float]] = []  # [mean, weight]
    for v in y:
        blocks.append([float(v), 1.0])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            m2, w2 = blocks.pop()
            m1, w1 = blocks.pop()
            blocks.append([(m1 * w1 + m2 * w2) / (w1 + w2), w1 + w2])
    return np.concatenate([np.full(int(w), m) for m, w in blocks])


class Profile:
    """Water level along one waterway, falling (never rising) in its direction of flow. edges: lines (the region's
    seams with its world neighbours) where the level is pinned so that the neighbour across meets it (#37)."""

    def __init__(self, line: LineString, half_width: float, surface, edges=None, way_line: LineString | None = None,
                 speed_mps: float = DEFAULT_SPEED_MPS):
        """way_line: the whole waterway `line` was cut from. Stations are placed every STEP_M from its start, not the
        piece's, so neighbours, whose pieces start in different places, read the same stations and fit the same
        level between two pins (#50: 2.3 cm apart at the Uck and Framfield Stream confluence on E 547900).
        speed_mps: how fast it flows (speed())."""
        self.speed = speed_mps
        start = way_line.project(Point(line.coords[0])) if way_line is not None else 0.0
        total = way_line.length if way_line is not None else line.length
        raw = self._raw(line, half_width, surface)
        if raw[-1] > raw[0] + REVERSE_M:  # drawn uphill: flow runs the other way
            line = LineString(list(line.coords)[::-1])
            start = total - start - line.length
            raw = self._raw(line, half_width, surface)
        self.line = line
        c = np.arange((-start) % STEP_M, line.length + STEP_M / 2, STEP_M)
        if not len(c) or c[0] > 1e-9:
            c = np.r_[0.0, c] if len(c) else np.array([0.0])  # and one at the piece's start, as before
        raw = self._raw(line, half_width, surface, c)
        self.pins = self._pins(line, half_width, surface, edges)
        self.c, self.z = _fit(c, ndimage.median_filter(raw, size=MEDIAN_STATIONS, mode="nearest"), self.pins)

    @classmethod
    def _pins(cls, line: LineString, half_width: float, surface, edges) -> list[tuple[float, float]]:
        """(chainage, level) where the line crosses `edges`: the median reading at stations STEP_M apart, as many
        either side of the crossing (up to PIN_STATIONS) as the line reaches on both, placed from the crossing itself
        so a neighbour (whose line starts elsewhere) samples the same points. In flow order, levels made never
        rising."""
        if edges is None:
            return []
        hits = line.intersection(edges)
        points = [g for g in getattr(hits, "geoms", [hits]) if g.geom_type == "Point" and not g.is_empty]
        at = sorted({round(line.project(p), 6) for p in points})
        pins = []
        for c in at:
            k = int(min(PIN_STATIONS, np.floor(c / STEP_M + 1e-9), np.floor((line.length - c) / STEP_M + 1e-9)))
            cs = c + STEP_M * np.arange(-k, k + 1)
            pins.append((c, float(np.median(cls._raw(line, half_width, surface, cs)))))
        level = np.minimum.accumulate([lv for _, lv in pins]) if pins else []
        return [(c, float(lv)) for (c, _), lv in zip(pins, level)]

    @staticmethod
    def _raw(line: LineString, half_width: float, surface, chainages=None) -> np.ndarray:
        levels = []
        for c in (np.arange(0.0, line.length + STEP_M / 2, STEP_M) if chainages is None else chainages):
            p = line.interpolate(min(c, line.length))
            a, b = line.interpolate(max(c - 0.5, 0)), line.interpolate(min(c + 0.5, line.length))
            t = np.array([b.x - a.x, b.y - a.y])
            t = t / (np.linalg.norm(t) or 1.0)
            offs = np.linspace(-1, 1, 9) * max(half_width, 1.0)
            levels.append(float(np.percentile(surface.sample(p.x - offs * t[1], p.y + offs * t[0]), LEVEL_PERCENTILE)))
        return np.array(levels)

    def at(self, e, n) -> np.ndarray:
        c = shapely.line_locate_point(self.line, shapely.points(np.asarray(e, float), np.asarray(n, float)))
        return np.interp(c, self.c, self.z)

    def direction(self, c) -> np.ndarray:
        """(k, 2) unit vectors east, north at chainages c: downstream along the line's chord CHORD_M either side."""
        c = np.asarray(c, float)  # shapely holds a distance past the end to the end, but counts a negative one from it
        a = shapely.get_coordinates(shapely.line_interpolate_point(self.line, np.maximum(c - CHORD_M, 0.0)))
        b = shapely.get_coordinates(shapely.line_interpolate_point(self.line, c + CHORD_M))
        d = b - a
        return d / np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]


def build(region: Region, ways: list[Way], surface, beyond=None,
          seams=None) -> tuple[list[Polygon], list[Profile], list]:
    """Water outline pieces clipped to the region, the waterway profiles, and flat-level areas. beyond
    (meshes.GroundBeyond): profiles are fitted on the LIDAR up to its reach past the region and no further; the
    drawn surface only repeats its edge out there, which once floated west-park's River Uck 1.5 m and stepped it
    1.4 m at the seam. seams: the region's edges shared with world neighbours (world.seams), where levels are
    pinned so both sides meet (#37)."""
    bbox = box(region.min_e, region.min_n, region.max_e, region.max_n)
    lines, areas = _sources(ways, bbox)
    profiles = []
    for w in lines:
        line = w.line() if beyond is None else w.line().intersection(beyond.extent())
        for part in getattr(line, "geoms", [line]):
            if isinstance(part, LineString) and part.length > 2 * STEP_M:
                profiles.append(Profile(part, width(w) / 2, beyond if beyond is not None else surface,
                                        edges=seams if beyond is not None else None, way_line=w.line(),
                                        speed_mps=speed(w)))
    flats = []  # (polygon, level): water areas no waterway runs through (ponds, reservoirs)
    for a in areas:
        poly = a.polygon()
        if not any(p.line.intersects(poly) for p in profiles):
            inside = _grid_points(poly.intersection(bbox), 1.0)
            if len(inside):
                flats.append((poly, float(np.percentile(surface.sample(inside[:, 0], inside[:, 1]), 10))))
    edge = bbox.exterior  # a sliver on the edge is kept: the neighbour's piece carries on from it (#50)
    pieces = [g for g in _polygons(outline(ways, bbox)) if g.area > 0.5 or g.boundary.intersection(edge).length > 0.01]
    return pieces, profiles, flats


def _sources(ways: list[Way], area) -> tuple[list[Way], list[Way]]:
    """(waterway lines, water areas) that reach into `area`."""
    lines = [w for w in ways if width(w) is not None and "waterway" in w.tags and not w.closed
             and w.line().intersects(area)]
    areas = [w for w in ways if is_area(w) and w.polygon().is_valid and w.polygon().intersects(area)]
    return lines, areas


def outline(ways: list[Way], area):
    """The water's outline within `area`: OSM water areas and each waterway line widened to its width."""
    lines, areas = _sources(ways, area)
    return unary_union([a.polygon() for a in areas] + [w.line().buffer(width(w) / 2) for w in lines]).intersection(area)


def banks(region: Region, ways: list[Way], ground) -> np.ndarray:
    """(k, 3) east, north, drawn ground: the water's banks up to BANK_REACH_M past the region, at the outline's
    vertices and where it crosses the terrain's lattice (meshes.terrain_mesh: grid lines every mesh_spacing_m and
    the SW-NE diagonals). Those are the outline vertices of the conformed water mesh, and the same points in every
    region on the grid, so neighbours hold their water down alike at a seam. ground: meshes.GroundBeyond (past the
    edge, the ground the neighbour draws), or the drawn surface."""
    r = BANK_REACH_M
    reach = box(region.min_e - r, region.min_n - r, region.max_e + r, region.max_n + r)
    return _bank_points(outline(ways, reach), reach, region, ground)


def _bank_points(geom, cut, region: Region, ground) -> np.ndarray:
    """banks() of an outline `geom` that was cut on the box `cut` (a stretch along it is not a bank)."""
    edge = cut.exterior.buffer(1e-6)
    s, ox, oy = region.mesh_spacing_m, region.min_e, region.min_n
    pts = []
    for poly in _polygons(geom):
        for ring in [poly.exterior, *poly.interiors]:
            c = np.asarray(ring.coords)
            p, q = c[:-1], c[1:]
            along = [shapely.intersects(edge, shapely.points(x)) for x in (p, q, (p + q) / 2)]
            p, q = p[~(along[0] & along[1] & along[2])], q[~(along[0] & along[1] & along[2])]  # along the box: cut
            pts += [p, q]
            for f in (lambda v: (v[:, 0] - ox) / s, lambda v: (v[:, 1] - oy) / s,
                      lambda v: ((v[:, 0] - v[:, 1]) - (ox - oy)) / s):
                a, b = f(p), f(q)
                k0, k1 = np.floor(np.minimum(a, b)) + 1, np.ceil(np.maximum(a, b)) - 1  # lines strictly between
                n = np.maximum(k1 - k0 + 1, 0).astype(int)
                if not n.sum():
                    continue
                seg = np.repeat(np.arange(len(p)), n)
                k = k0[seg] + (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n))
                t = ((k - a[seg]) / (b[seg] - a[seg]))[:, None]
                pts.append(p[seg] + t * (q[seg] - p[seg]))
    if not pts:
        return np.empty((0, 3))
    xy = np.vstack(pts)
    return np.column_stack([xy, np.asarray(ground.sample(xy[:, 0], xy[:, 1]), float)])


def held_down(e: np.ndarray, n: np.ndarray, z: np.ndarray, bank: np.ndarray) -> np.ndarray:
    """Water levels z at (e, n), held to at most BANK_TOL_M over the lowest bank within BANK_REACH_M, plus
    BANK_SLOPE per metre from it (#44)."""
    if not len(bank) or not len(z):
        return z
    tree = cKDTree(bank[:, :2])
    near = tree.query_ball_point(np.column_stack([e, n]), BANK_REACH_M)
    counts = np.array([len(x) for x in near])
    if not counts.sum():
        return z
    vi = np.repeat(np.arange(len(z)), counts)
    bi = np.concatenate([np.asarray(x, int) for x in near if x])
    cap = bank[bi, 2] + BANK_SLOPE * np.hypot(bank[bi, 0] - e[vi], bank[bi, 1] - n[vi]) + BANK_TOL_M
    lowest = np.full(len(z), np.inf)
    np.minimum.at(lowest, vi, cap)
    return np.minimum(z, lowest)


def _nearest(e: np.ndarray, n: np.ndarray, profiles: list[Profile]) -> np.ndarray:
    """Index into profiles of the waterway nearest each point within SEARCH_M (the first of equals; -1: none)."""
    best, which = np.full(e.shape, np.inf), np.full(e.shape, -1)
    pts = shapely.points(e, n)
    for i, p in enumerate(profiles):
        d = shapely.distance(p.line, pts)
        use = (d < best) & (d < SEARCH_M)
        which[use], best[use] = i, d[use]
    return which


def level(e: np.ndarray, n: np.ndarray, profiles: list[Profile], flats: list, surface) -> np.ndarray:
    e, n = np.asarray(e, float), np.asarray(n, float)
    z = np.asarray(surface.sample(e, n), float).copy()
    which = _nearest(e, n, profiles)  # the nearest waterway within SEARCH_M sets the level
    for i, p in enumerate(profiles):
        if (use := which == i).any():
            z[use] = p.at(e[use], n[use])
    for poly, flat in flats:  # a pond keeps its own level even beside a river
        z[shapely.intersects_xy(poly, e, n)] = flat  # includes its outline: no lip of river level round the edge
    return z


def flow(e: np.ndarray, n: np.ndarray, profiles: list[Profile], flats: list) -> np.ndarray:
    """(k, 3) each point's flow: east and north (a unit vector; 0, 0 where it stands still) and speed in m/s. Water
    flows as the waterway that sets its level (level()) runs there; ponds and water no waterway reaches stand still."""
    e, n = np.asarray(e, float), np.asarray(n, float)
    out = np.zeros((len(e), 3))
    which = _nearest(e, n, profiles)
    for i, p in enumerate(profiles):
        if (use := which == i).any():
            c = shapely.line_locate_point(p.line, shapely.points(e[use], n[use]))
            out[use, :2], out[use, 2] = p.direction(c), p.speed
    for poly, _ in flats:
        out[shapely.intersects_xy(poly, e, n)] = 0.0
    return out


def flow_colours(f: np.ndarray) -> np.ndarray:
    """(k, 4) uint8 COLOR_0 (glTF: linear, 0-255 for 0-1) of flows (flow()), in Unreal's axes (+X east, +Y south, as
    the UVs' u and v): red 0.5 + 0.5 x east, green 0.5 + 0.5 x south, blue speed / SPEED_SCALE_MPS (at most 1),
    alpha 1. Still water is (0.5, 0.5, 0, 1)."""
    f = np.asarray(f, float).reshape(-1, 3)
    c = np.column_stack([0.5 + 0.5 * f[:, 0], 0.5 - 0.5 * f[:, 1], f[:, 2] / SPEED_SCALE_MPS, np.ones(len(f))])
    return np.round(np.clip(c, 0.0, 1.0) * 255).astype(np.uint8)


def uv_m(e, n) -> np.ndarray:
    """(k, 2) UVs in metres of points (e, n) (BNG) from the world's origin (world.json's origin_bng, D2): east, and
    north as trimesh takes v. The glb stores 1 - v (trimesh's export), so there v runs south, down the image: the
    world level's X and Y, where M_Water samples its ripples (over its TileM, #156). A repeating map then lines up
    with M_Water's and across every seam (D156.4). world.json is required: a region with water does not build without
    it. Its origin is not part of a build's inputs yet (inputs.py, #156 town's review note)."""
    o = world.load_definition(world.WORLD_FILE)["origin_bng"]
    return np.column_stack([np.asarray(e, float) - o["e"], np.asarray(n, float) - o["n"]])


def water_mesh(region: Region, pieces: list[Polygon], profiles: list[Profile], flats: list, surface,
               bank: np.ndarray | None = None) -> trimesh.Trimesh | None:
    """Triangulate the outline on the terrain's own triangles, so the surface can bend with the river's fall and
    be held down to its banks along every edge (#44). bank: banks(); by default the pieces' own outline (no reach
    past the region, so only for a region alone)."""
    from .streets import conform, sliver_free  # streets imports bridges, which must not import water

    v2, f = conform(unary_union(pieces), region) if pieces else (np.empty((0, 2)), np.empty((0, 3), int))
    if not len(f):
        return None
    if bank is None:
        bank = _bank_points(unary_union(pieces), box(region.min_e, region.min_n, region.max_e, region.max_n), region,
                            surface)
    z = held_down(v2[:, 0], v2[:, 1], level(v2[:, 0], v2[:, 1], profiles, flats, surface), bank) + LIFT_M
    x, y = region.to_local(v2[:, 0], v2[:, 1])
    v3 = np.column_stack([x, y, z])
    n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
    f[n[:, 2] < 0] = f[n[:, 2] < 0][:, ::-1]  # face up
    m = trimesh.Trimesh(v3, f, process=False)
    m = trimesh.Trimesh(m.vertices, m.faces[sliver_free(m.triangles, m.area_faces)], process=False)
    m = meshes._finish(m, "water", uv_m=uv_m(v2[:, 0], v2[:, 1]),
                       colours=flow_colours(flow(v2[:, 0], v2[:, 1], profiles, flats)))  # #156
    # Water lies level and is lit as level: every vertex's normal points straight up (glTF +y). Averaged from its
    # faces, a fold where an edge is held down to its bank (two steep faces back to back, mostly under the ground)
    # turned vertex normals against their faces (43 in the world, up to 6.2 m^2; 16 more than 120 deg off, to dot -1).
    if len(m.vertices):
        m.vertex_normals = np.tile([0.0, 1.0, 0.0], (len(m.vertices), 1))
    return m


def _grid_points(poly, step: float) -> np.ndarray:
    if poly.is_empty:
        return np.empty((0, 2))
    minx, miny, maxx, maxy = poly.bounds
    xs, ys = np.meshgrid(np.arange(minx + step / 2, maxx, step), np.arange(miny + step / 2, maxy, step))
    xs, ys = xs.ravel(), ys.ravel()
    inside = shapely.contains_xy(poly, xs, ys)
    return np.column_stack([xs[inside], ys[inside]])


def _polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
