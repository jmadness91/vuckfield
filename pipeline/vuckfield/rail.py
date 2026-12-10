"""Railways (#10): the track bed and rails of each running line, and the platforms beside them (D34, D45).

OSM maps a line as its centreline (railway=rail, light_rail, narrow_gauge, preserved; abandoned, disused and
razed lines are history and are not drawn) and a platform as a line along the track or as an area
(railway=platform). The bed is a ballast strip with sleepers in its texture, triangulated inside the terrain's own
triangles (like streets, D23), BED_LIFT_M above the track's level (TrackLevel: level across, at the highest ground
between the rails' outer edges) or above the ground where that is higher, so the ground never shows through; it
rides bridge decks where the LIDAR ground drops away (bridges.py: the Uckfield line crosses the River Uck twice at
the station). On a deck its sides are a slab's; off one, ballast shoulders slope down from its edges into the
ground. Two rails stand on it at standard gauge, rusty sides under a bright running head, sinking to flush with the
road at a level crossing.

A platform line is the platform's centre line: its near edge is PLATFORM_EDGE_M from the track, and it is as wide
again on the other side (a mapped area is taken as it is). It stops at buildings (Uckfield's runs into the station
building) but not canopies. Its top is PLATFORM_ABOVE_TRACK_M above the ground at the nearest point of the track,
where Uckfield's last-return DSM shows it (the DTM has no platforms in it): 0.88 m above the drawn rail head, inside
the UK standard's 915 mm +0/-50 mm. It never dips below the ground under it. Along the track it has a coping strip (white edge line, coping
stones, tactile paving, yellow line) on a tarmac top, over brick walls capped by the coping's face. Each end of a
platform line ramps down to the ground: at the step-free 1:12 where a footway reaches it, at the 1:8 of a
platform's end ramp elsewhere. Everything is clipped to the region, like roads; walls go into the ground, or a
fixed depth where the ground drops away, and an underside closes what spans a drop.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.ops
import trimesh
from scipy import ndimage
from shapely.geometry import LineString, box
from shapely.geometry.polygon import orient

from . import bridges, meshes, streets
from .osm import Way
from .region import Region

LINE_CLASSES = {"rail", "light_rail", "narrow_gauge", "preserved"}
BED_WIDTH_M = 3.25        # ballast shoulder to shoulder; one "track" texture tile across, 5 sleepers along
BED_LIFT_M = meshes.LIFT_ROAD_M - 0.01  # ballast top above the DTM (which holds the ballast): a road lies over it
BED_DEPTH_M = meshes.DECK_THICKNESS_M  # a bed spanning a drop is a deck this thick
RAIL_OFFSET_M = 0.7525    # rail centre from the track centre: half of 1435 mm gauge + half a 70 mm rail head
RAIL_WIDTH_M = 0.07
RAIL_HEIGHT_M = 0.16      # rail head above the ballast top (a 159 mm rail on its pad)
RAIL_FLUSH_M = 0.008      # at a level crossing the rail heads stand this far over the road surface (#51): within
#                          1 cm of it where the road bends between the heads' vertices, 0.5 m apart
PLATFORM_WIDTH_M = 5.0    # a platform line with no track near
PLATFORM_MIN_HALF_M = 1.0
PLATFORM_EDGE_M = 1.45    # track centreline to platform edge (730 mm from the running edge of the rail)
PLATFORM_ABOVE_RAIL_M = 0.89  # over the drawn near rail's head: the UK standard's 915 mm +0/-50 mm (D45, D46)
# 1.07 m above the DTM at the track: where Uckfield's last-return DSM shows its platform (D34)
PLATFORM_ABOVE_TRACK_M = BED_LIFT_M + RAIL_HEIGHT_M + PLATFORM_ABOVE_RAIL_M
PLATFORM_ABOVE_GROUND_M = 0.05  # and at least this above the ground under it
COPING_EDGE_M = PLATFORM_EDGE_M + 1.0  # a platform's boundary this close to a track, along it, is its edge
PLATFORM_DEPTH_M = 2.0    # walls run at most this far below the top where the ground drops away (over the river)
FOOT_M = 0.3              # walls run this far below the ground
OPEN_BUILDINGS = {"roof", "canopy", "carport"}  # platforms run on under these
NEAR_TRACK_M = 15.0       # a platform further than this from any drawn track sits on its own ground
REACH_M = 10.0            # a line is drawn this far past the region's edge and then cut exactly on it (#39)
COPING_BAND_M = 1.2       # the strip along the track edge: white line, coping, tactile paving, yellow line
RAMP_ACCESS = 1 / 12      # where a footway reaches a platform's end: the steepest step-free ramp
RAMP_END = 1 / 8          # a platform's other ends: the steepest end ramp the UK standard allows
RAMP_JOIN_M = 2.0         # a footway (any highway) this close to a platform line's end reaches the platform there
RAMP_LIP_M = 0.02         # an access ramp starts this far above the paving it meets; a platform stands this far
                          # above any paving under it
RAMP_MAX_RISE_M = 1.5     # an end higher than this above its ground (over a drop) keeps its wall, no ramp
LEVEL_HALF_M = 0.95       # the track is level across this far either side of its centre: the rails and their feet
LEVEL_SAMPLES = 21        # ground samples across that width (the centre among them): every 0.095 m
RAIL_STEP_M = 0.5         # a rail has a vertex at least this often, so it follows the track's level closely
MAX_TWIST_M = 0.04        # in a level crossing the rails differ in height by at most this (#49: within 0.05 m)
TRACK_SMOOTH_M = 5.0      # the level is the highest ground over this length along the track, averaged over it again
CHAIN_STEP_M = 0.25       # the track's level is read this often along the whole way, from its start (seams agree)
CROSSING_RAMP_M = 8.0     # the rails sink to flush with a level crossing's road over this far either side (#51)
RAIL_SINK_M = BED_LIFT_M + RAIL_HEIGHT_M - meshes.LIFT_ROAD_M - RAIL_FLUSH_M  # how far they sink there
RAIL_SHOW_M = 0.02        # near a crossing the bed keeps this far under the sinking rail heads (where it can)
SHOULDER_SLOPE = 1 / 1.5  # off a deck the bed's sides fall this much per metre out: a ballast shoulder (#49)
SHOULDER_MAX_M = 4.0      # a shoulder reaches at most this far out, then drops into the ground
CROSSING_TAPER_M = 6.0    # round a level crossing raised to lie level across the track, the raise runs out over this (#51)
PLATFORM_CELLS = 2.0      # by a platform the ground is lowered out to this many cell diagonals past LEVEL_HALF_M (#64)


def is_line(way: Way) -> bool:
    return way.tags.get("railway") in LINE_CLASSES and not way.closed


def is_platform(way: Way) -> bool:
    return way.tags.get("railway") == "platform" or (
        way.tags.get("public_transport") == "platform" and way.tags.get("train") == "yes")


def _ground(way: Way, surface, decks):
    mine = bridges.decks_for(way, decks)
    return bridges.DeckedSurface(surface, mine) if mine else surface


def _frame(line: LineString, c: np.ndarray):
    """Points on `line` at chainages c and the unit normals to their left."""
    q = shapely.line_interpolate_point(line, c)
    p0 = shapely.line_interpolate_point(line, np.clip(c - 0.5, 0, line.length))
    p1 = shapely.line_interpolate_point(line, np.clip(c + 0.5, 0, line.length))
    tx, ty = shapely.get_x(p1) - shapely.get_x(p0), shapely.get_y(p1) - shapely.get_y(p0)
    t = np.maximum(np.hypot(tx, ty), 1e-9)
    return shapely.get_x(q), shapely.get_y(q), -ty / t, tx / t


class TrackLevel:
    """The running level of one line, by chainage along the whole way (#49): the highest ground across the track
    out past its rails (LEVEL_HALF_M), so the bed is level across and nothing between the rails pokes
    through it, and neither rail is buried. Read about every CHAIN_STEP_M, a whole number of steps along the way, so
    both sides of a seam read the same level at the same place, and smoothed along the track over TRACK_SMOOTH_M (the highest over it, then the
    mean of that), so it never dips under the ground and has no kink a rail could ride over between the bed's
    vertices: the 2 m grid smears a platform's edge into the track, and the level jumped 0.2 m within 2 m by
    Uckfield's platform (review of D56). Before, each rail was draped on the DTM where it lay, and a track twisted
    across its bed by up to 0.59 m (hempstead); then the level was the higher of the ground under the two rails
    (D53), and the ground between them showed through by up to 9 cm.

    At a level crossing (`crossing`, BNG: wherever its road covers any of the track's width at a chainage, however
    the road slants, or comes within CHAIN_STEP_M of it) each rail sinks into the bed until its head is RAIL_FLUSH_M
    over the road surface where it lies (`road_ground`), and the sink runs out along a straight ramp CROSSING_RAMP_M
    long either side. (Without that margin a rail on the road's edge lay between a chainage that sank it and one that
    had begun to ramp out: up to 5 mm more proud of Hempstead Lane at its edge.) Before, a rail
    dropped 0.14 m within one 2 m step at the road's edge, and a slanting road took one rail before the other (#51).
    So within a crossing a track is as twisted as the road across it, at most MAX_TWIST_M: where the road falls
    across the track more, the rail on its lower side stands proud of it by the rest. Hempstead Lane fell 7 cm across
    it; `shape_ground` now raises the road to the rails (#51)."""

    def __init__(self, whole: LineString, ground, crossing=None, road_ground=None, path=None, offset: float = 0.0):
        """`path`: the line the track runs on, `whole` with the lines joined to its ends (_paths), along which the
        level is read and smoothed, so two ways meet at the same level; `whole` starts `offset` along it."""
        self.whole, self.ground = whole, ground
        self.path, self.offset = (whole, 0.0) if path is None else (path, offset)
        self.road_ground = ground if road_ground is None else road_ground
        # chainages this close to the road sink its rails fully, so a rail on the road's edge lies between two of them
        self.crossing = None if crossing is None or crossing.is_empty else crossing.buffer(CHAIN_STEP_M)
        # the chainage grid: a whole number of steps along the way, so it lands on both its ends, where a way joined
        # to it has a grid point too (the two then read the same level at the joint)
        self.step = whole.length / max(int(round(whole.length / CHAIN_STEP_M)), 1)
        self.c = None  # the chainages read so far; the level and each rail's sink (left, right) there

    def _read(self, c_min: float, c_max: float) -> None:
        if self.c is not None and self.lo <= c_min and c_max <= self.hi:
            return
        if self.c is not None:
            c_min, c_max = min(c_min, self.lo), max(c_max, self.hi)
        # a crossing this far past the range still ramps the rails in it; ground this far past it smooths the level
        pad = CROSSING_RAMP_M + 2 * TRACK_SMOOTH_M + CHAIN_STEP_M
        first = int(np.ceil(-self.offset / self.step - 1e-9))  # the path's own ends bound it
        last = int(np.floor((self.path.length - self.offset) / self.step + 1e-9))
        k = np.arange(max(int(np.floor((c_min - pad) / self.step)), first),
                      min(int(np.ceil((c_max + pad) / self.step)), last) + 1)
        c = k * self.step
        qx, qy, nx, ny = _frame(self.path, np.clip(c + self.offset, 0.0, self.path.length))
        off = np.linspace(-LEVEL_HALF_M, LEVEL_HALF_M, LEVEL_SAMPLES)
        e, n = qx[:, None] + off * nx[:, None], qy[:, None] + off * ny[:, None]
        z = np.asarray(self.ground.sample(e.ravel(), n.ravel()), dtype=float).reshape(e.shape).max(axis=1)
        size = 2 * int(round(TRACK_SMOOTH_M / CHAIN_STEP_M / 2)) + 1  # over it, then smoothed: never under it
        z = ndimage.uniform_filter1d(ndimage.maximum_filter1d(z, size, mode="nearest"), size, mode="nearest")
        sink = np.zeros((2, len(c)))
        if self.crossing is not None:
            on = shapely.contains_xy(self.crossing, e.ravel(), n.ravel()).reshape(e.shape).any(axis=1)
            if on.any():
                x = np.flatnonzero(on)
                i = np.clip(np.searchsorted(x, np.arange(len(c))), 1, len(x)) - 1
                j = np.minimum(i + 1, len(x) - 1)
                near = np.where(np.abs(c - c[x[i]]) <= np.abs(c - c[x[j]]), x[i], x[j])  # the nearest chainage on it
                w = np.clip(1 - np.abs(c - c[near]) / CROSSING_RAMP_M, 0.0, 1.0)
                flush = np.zeros((2, len(c)))
                for s, side in enumerate((RAIL_OFFSET_M, -RAIL_OFFSET_M)):
                    road = np.asarray(self.road_ground.sample(qx[x] + side * nx[x], qy[x] + side * ny[x]), dtype=float)
                    flush[s, x] = np.maximum(z[x] - (road - RAIL_SINK_M), 0.0)
                # the rail on the lower side of a road falling across the track stays within MAX_TWIST_M of the other
                flush = np.minimum(flush, flush[::-1] + MAX_TWIST_M)
                sink = w * flush[:, near]
        self.c, self.z, self.s, self.lo, self.hi = c, z, sink, c_min, c_max

    def _at(self, e, n):
        e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
        a = shapely.line_locate_point(self.whole, shapely.points(e.ravel(), n.ravel()))
        if len(a):
            self._read(float(a.min()), float(a.max()))
        return a, e.shape

    def level(self, e, n) -> np.ndarray:
        a, shape = self._at(e, n)
        return np.interp(a, self.c, self.z).reshape(shape) if len(a) else np.zeros(shape)

    def bed(self, e, n) -> np.ndarray:
        """The level, lowered near a level crossing to keep RAIL_SHOW_M under the lower of the two sinking rail heads,
        so a rail sunk toward a road lower than the track's level does not vanish into the ballast; level across."""
        a, shape = self._at(e, n)
        if not len(a):
            return np.zeros(shape)
        sink = np.maximum(np.interp(a, self.c, self.s[0]), np.interp(a, self.c, self.s[1]))
        return (np.interp(a, self.c, self.z) - np.maximum(sink - (RAIL_HEIGHT_M - RAIL_SHOW_M), 0.0)).reshape(shape)

    def rails(self, e, n) -> np.ndarray:
        """The level less a rail's sink toward a level crossing (the left rail's at points left of the line, the
        right's at points right of it): what the rails stand on."""
        a, shape = self._at(e, n)
        if not len(a):
            return np.zeros(shape)
        qx, qy, nx, ny = _frame(self.whole, a)
        left = (np.ravel(e) - qx) * nx + (np.ravel(n) - qy) * ny >= 0
        sink = np.where(left, np.interp(a, self.c, self.s[0]), np.interp(a, self.c, self.s[1]))
        return (np.interp(a, self.c, self.z) - sink).reshape(shape)


class _BedGround:
    """What a line's bed is drawn on, as a surface: the track's level (TrackLevel), or the ground where that is higher
    (beyond the rails, up a cutting's side), so the ground never shows through the bed; near a level crossing,
    RAIL_SHOW_M under the sinking rail heads where the ground lets it (TrackLevel.bed). Where a carriageway crosses
    it on the ground (`crossing`) it is `cap` above that road's own ground at most: at a level crossing the road lies
    over the bed (#51)."""

    def __init__(self, track: TrackLevel, ground, crossing=None, road_ground=None, cap: float = 0.0):
        self.track, self.ground, self.road_ground, self.cap = track, ground, road_ground, cap
        self.crossing = None if crossing is None or crossing.is_empty else crossing

    def sample(self, e, n):
        e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
        z = np.maximum(self.track.bed(e, n), np.asarray(self.ground.sample(e, n), dtype=float))
        if self.crossing is not None:
            on = shapely.contains_xy(self.crossing, e, n)
            if np.any(on):
                road = np.asarray(self.road_ground.sample(e, n), dtype=float) + self.cap
                z = np.where(on, np.minimum(z, road), z)
        return z


class _RailGround:
    """What a line's rails are drawn on: the track's level, sunk toward a level crossing (TrackLevel.rails)."""

    def __init__(self, track: TrackLevel):
        self.track = track

    def sample(self, e, n):
        return self.track.rails(e, n)


def _rail_body(head: trimesh.Trimesh) -> tuple[trimesh.Trimesh, np.ndarray]:
    """A rail's sides and end caps, from its head ribbon's edges (no gap under the bright head) down through the
    ballast into the ground."""
    k = len(head.vertices) // 2
    L, R = head.vertices[:k], head.vertices[k:]
    down = np.array([0.0, 0.0, RAIL_HEIGHT_M + BED_LIFT_M + FOOT_M])
    left = np.c_[(L - R)[:, :2], np.zeros(k)]
    left /= np.maximum(np.linalg.norm(left, axis=1), 1e-9)[:, None]
    fwd = np.c_[np.diff(L[:, :2], axis=0), np.zeros(k - 1)]
    pieces = [meshes._strip(L, L - down, left[:-1]), meshes._strip(R, R - down, -left[:-1]),
              meshes._strip(np.array([L[0], L[0] - down]), np.array([R[0], R[0] - down]), -fwd[0]),
              meshes._strip(np.array([L[-1], L[-1] - down]), np.array([R[-1], R[-1] - down]), fwd[-1])]
    return trimesh.util.concatenate([m for m, _ in pieces]), np.vstack([uv for _, uv in pieces])


def _reach(way: Way, region: Region) -> list[LineString]:
    """The way's line within REACH_M of the region, in the pieces that reach into it: drawn past the edge and cut on
    it, so a line crossing a seam at a slant ends exactly on the edge from both sides (#39), as decks do (D43)."""
    grown = box(region.min_e - REACH_M, region.min_n - REACH_M, region.max_e + REACH_M, region.max_n + REACH_M)
    g = way.line().intersection(grown)
    parts = [g] if isinstance(g, LineString) else [x for x in getattr(g, "geoms", []) if isinstance(x, LineString)]
    bbox = box(region.min_e, region.min_n, region.max_e, region.max_n)
    return [x for x in parts if not x.is_empty and x.length > 0 and x.intersects(bbox)]


def _cut(piece: tuple[trimesh.Trimesh, np.ndarray], region: Region) -> tuple[trimesh.Trimesh, np.ndarray] | None:
    """A mesh (z-up local) and its UVs cut exactly on the region's edge, with no vertex left past it."""
    m, uv = meshes._clip_to_region(*piece, region)
    if not len(m.faces):
        return None
    used = np.unique(m.faces)
    remap = np.full(len(m.vertices), -1)
    remap[used] = np.arange(len(used))
    return trimesh.Trimesh(m.vertices[used], remap[m.faces], process=False), np.asarray(uv)[used]


PATH_REACH_M = 2 * TRACK_SMOOTH_M + CROSSING_RAMP_M + 1.0  # a way's level reads this far along the lines joined to it


def _paths(lines: list[Way]) -> dict:
    """way id -> (path, offset): the way's line with up to PATH_REACH_M of the line joined to each of its ends
    (another way's end at the same point; of several, the straightest on), and how far along the path the way starts.
    Two ways joined end to end then read the same level where they meet."""
    at = {}
    for w in lines:
        for end in (0, -1):
            at.setdefault(tuple(np.round(w.coords[end], 3)), []).append((w, end))

    def beyond(w, end):
        """The joined line running on from w's end (0: its start, -1: its end), as coords leading away from it."""
        here = np.asarray(w.coords[end], dtype=float)
        inward = np.asarray(w.coords[1 if end == 0 else -2], dtype=float) - here
        best, score = None, -np.inf
        for o, o_end in at.get(tuple(np.round(w.coords[end], 3)), []):
            if o.id == w.id:
                continue
            c = np.asarray(o.coords, dtype=float)
            c = c if o_end == 0 else c[::-1]  # leading away from the joint
            out = c[1] - c[0]
            cos = -np.dot(inward, out) / max(np.linalg.norm(inward) * np.linalg.norm(out), 1e-12)
            if cos > score:
                best, score = c, cos
        if best is None:
            return np.zeros((0, 2))
        line = LineString(best)
        return np.asarray(shapely.ops.substring(line, 0.0, min(PATH_REACH_M, line.length)).coords)[1:]

    out = {}
    for w in lines:
        before, after = beyond(w, 0)[::-1], beyond(w, -1)
        coords = np.vstack([before, np.asarray(w.coords, dtype=float), after])
        offset = float(LineString(np.vstack([before, w.coords[0]])).length) if len(before) else 0.0
        out[w.id] = (LineString(coords), offset)
    return out


def _conformed(parts, region: Region) -> tuple[np.ndarray, np.ndarray]:
    """streets.conform of each geometry in `parts`, as one (verts, faces)."""
    vs, fs, k = [], [], 0
    for part in parts:
        v, f = streets.conform(part, region) if not part.is_empty else (np.zeros((0, 2)), np.zeros((0, 3), int))
        vs.append(np.asarray(v, dtype=float).reshape(-1, 2))
        fs.append(np.asarray(f, dtype=int).reshape(-1, 3) + k)
        k += len(vs[-1])
    return np.vstack(vs), np.vstack(fs)


def _on_decks(decks):
    """(e, n) -> where they lie on one of a way's decks."""
    def on(e, n):
        e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
        out = np.zeros(e.shape, dtype=bool)
        for deck in decks:
            out |= np.isfinite(deck.heights(e, n))
        return out
    return on


def _shoulders(c: np.ndarray, seg: np.ndarray, line, along, region: Region, top_at, ground, footprints=None,
               ends=()):
    """Ballast shoulders under the ring segments `seg` (indices into the BNG ring `c`): from the bed's edge out
    (square to `line`) and down at SHOULDER_SLOPE to FOOT_M under the ground (`ground`, read past the region's edge
    too), or SHOULDER_MAX_M out and then down to that. A level bed over ground falling away across it had a vertical
    ballast wall up to 1.14 m tall (#49). (mesh, uv) z-up local, uv in metres: u along `along`, v down the slope;
    each segment's footprint (BNG) is added to `footprints`. `ends`: (vertex, -1 where the shoulders start there, +1
    where they stop, a key) at a deck's slab or a line's end, where a shoulder's flank stood open over a drop (a fin
    5 m long at hempstead's Uck bridge): each is closed by a triangle from the top down to FOOT_M under the ground and
    out to the foot, returned as {key: (mesh, uv)} after the shoulders' own (mesh, uv)."""
    near = shapely.line_interpolate_point(line, shapely.line_locate_point(line, shapely.points(c)))
    out = c - np.column_stack([shapely.get_x(near), shapely.get_y(near)])
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]
    zt = top_at(c[:, 0], c[:, 1])
    d = np.linspace(0.0, SHOULDER_MAX_M, int(round(SHOULDER_MAX_M / 0.1)) + 1)
    pe, pn = c[:, :1] + d * out[:, :1], c[:, 1:] + d * out[:, 1:]
    below = np.asarray(ground.sample(pe.ravel(), pn.ravel()), dtype=float).reshape(pe.shape) - FOOT_M
    slope = zt[:, None] - SHOULDER_SLOPE * d
    met = slope <= below
    j = np.where(met.any(axis=1), met.argmax(axis=1), len(d) - 1)
    k = np.arange(len(c))
    foot = np.column_stack([pe[k, j], pn[k, j], np.minimum(slope[k, j], below[k, j])])
    a, b = seg, seg + 1
    m = len(seg)
    top = np.column_stack([c, zt])
    bng = np.vstack([top[a], top[b], foot[b], foot[a]])
    lx, ly = region.to_local(bng[:, 0], bng[:, 1])
    i = np.arange(m)
    faces = np.vstack([np.column_stack([i, m + i, 2 * m + i]), np.column_stack([i, 2 * m + i, 3 * m + i])])
    mesh = trimesh.Trimesh(np.column_stack([lx, ly, bng[:, 2]]), faces, process=False)
    outward = np.column_stack([out[a] + out[b], np.zeros(m)])
    flip = np.einsum("ij,ij->i", mesh.face_normals, np.vstack([outward, outward])) < 0
    mesh.faces[flip] = mesh.faces[flip][:, ::-1]
    u = shapely.line_locate_point(along, shapely.points(c))
    slant = np.linalg.norm(foot - top, axis=1)
    uv = np.vstack([np.column_stack([u[a], np.zeros(m)]), np.column_stack([u[b], np.zeros(m)]),
                    np.column_stack([u[b], slant[b]]), np.column_stack([u[a], slant[a]])])
    if footprints is not None:
        quads = shapely.polygons(np.stack([c[a], c[b], foot[b, :2], foot[a, :2], c[a]], axis=1))
        footprints += list(quads[shapely.is_valid(quads) & (shapely.area(quads) > 1e-6)])
    caps = {}
    for k, sign, key in ends:
        k = k % (len(c) - 1)
        under = np.array([*c[k], float(ground.sample(c[k, 0], c[k, 1])) - FOOT_M])
        tri = np.vstack([top[k], foot[k], under])
        if under[2] >= top[k, 2] - 1e-6:
            continue
        lx, ly = region.to_local(tri[:, 0], tri[:, 1])
        cap = trimesh.Trimesh(np.column_stack([lx, ly, tri[:, 2]]), [[0, 1, 2]], process=False)
        along_ring = c[k + 1] - c[k] if sign < 0 else c[k] - c[(k - 1) % (len(c) - 1)]  # out of the shoulders' end
        if np.dot(cap.face_normals[0][:2], -along_ring if sign < 0 else along_ring) < 0:
            cap.faces = cap.faces[:, ::-1]
        caps.setdefault(key, []).append(
            (cap, np.column_stack([np.linalg.norm(tri[:, :2] - c[k], axis=1), top[k, 2] - tri[:, 2]])))
    return mesh, uv, {key: (trimesh.util.concatenate([m for m, _ in pieces]), np.vstack([t for _, t in pieces]))
                      for key, pieces in caps.items()}


def _on_grid(c: np.ndarray, region: Region) -> np.ndarray:
    """The ring `c` (BNG) split wherever it crosses a line of the terrain's grid or a cell's SW-NE diagonal: where the
    bed's top, conformed to the terrain's triangles, has its edge's vertices, so walls and shoulders through the same
    vertices meet it with no slit. The grid is the world's (every region's lies on it), so a neighbour splits the
    ring past a seam at the same places, the seam itself among them, and both draw the same sides there."""
    s = region.mesh_spacing_m
    out = [c[:1]]
    for p, q in zip(c[:-1], c[1:]):
        t = []
        for f in (lambda x: (x[0] - region.min_e) / s, lambda x: (x[1] - region.min_n) / s,
                  lambda x: ((x[0] - region.min_e) - (x[1] - region.min_n)) / s):
            a, b = f(p), f(q)
            if abs(b - a) > 1e-12:
                k = np.arange(np.ceil(min(a, b) - 1e-9), np.floor(max(a, b) + 1e-9) + 1)
                t.append((k - a) / (b - a))
        t = np.unique(np.clip(np.concatenate(t), 0.0, 1.0)) if t else np.zeros(0)
        t = t[(t > 1e-9) & (t < 1 - 1e-9)]
        out += [p + t[:, None] * (q - p), q[None]]
    pts = np.vstack(out)
    keep = np.r_[True, np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-6]
    return pts[keep]


def _walls(c: np.ndarray, seg: np.ndarray, region: Region, top_at, bottom_at):
    """Vertical walls under the ring segments `seg` of the BNG ring `c` (counter-clockwise round a solid, clockwise
    round a hole), from top_at down to bottom_at(e, n, top), each segment's own quad; (mesh, uv) z-up local."""
    zt = top_at(c[:, 0], c[:, 1])
    pieces = []
    for i in seg:
        e, n = c[i:i + 2, 0], c[i:i + 2, 1]
        zb = np.minimum(bottom_at(e, n, zt[i:i + 2]), zt[i:i + 2])
        rx, ry = region.to_local(e, n)
        d = c[i + 1] - c[i]
        outward = np.array([d[1], -d[0], 0.0]) / max(float(np.hypot(*d)), 1e-9)  # right of travel: out of the solid
        pieces.append(meshes._strip(np.column_stack([rx, ry, zt[i:i + 2]]), np.column_stack([rx, ry, zb]), outward))
    if not pieces:
        return None
    return trimesh.util.concatenate([m for m, _ in pieces]), np.vstack([uv for _, uv in pieces])


def _bed(line, region: Region, ground, surface, along=None, on_deck=None, footprints=None,
         joints=None) -> tuple[tuple, list, list]:
    """The ballast top of one line, cut on the region's edge and conformed to the terrain triangles, with UVs across
    (u) and along (v) the line (`along`: the whole way, so a seam's two sides keep the sleepers in step); and its
    sides, drawn round the whole piece (`line` runs REACH_M past the region's edge) and cut on the edge, so both sides
    of a seam draw the same: where the bed lies on a deck (`on_deck(e, n)`), a slab's walls and underside spanning the
    drop; off a deck, a ballast shoulder down each side (_shoulders) and a wall into the ground at the line's ends,
    but not where another line carries on (`joints`, BNG points). The slab was decided per way, so the bed of any
    way with a bridge on it hung 0.05-0.34 m over the grass off the deck (#49). `surface`: the ground, past the
    region's edge too. Returns the top, its sides, and the wing walls closing the shoulders at a deck's ends."""
    piece = orient(line.buffer(BED_WIDTH_M / 2, cap_style="flat"), 1.0)
    poly = piece.intersection(box(region.min_e, region.min_n, region.max_e, region.max_n))
    # Conformed in three strips, split LEVEL_HALF_M either side of the line: the middle one is level across, and no
    # triangle reaches from a shoulder the ground lifts into it, which drew ballast up over a rail (review of D56).
    core = line.buffer(LEVEL_HALF_M, cap_style="flat")
    verts, faces = _conformed([poly.intersection(core), poly.difference(core)], region)
    if not len(faces):
        return None, [], []
    along = line if along is None else along
    pts = shapely.points(verts)
    a = shapely.line_locate_point(along, pts)
    p0 = shapely.line_interpolate_point(along, np.clip(a - 0.05, 0, along.length))
    p1 = shapely.line_interpolate_point(along, np.clip(a + 0.05, 0, along.length))
    q = shapely.line_interpolate_point(along, a)
    tx, ty = shapely.get_x(p1) - shapely.get_x(p0), shapely.get_y(p1) - shapely.get_y(p0)
    dx, dy = verts[:, 0] - shapely.get_x(q), verts[:, 1] - shapely.get_y(q)
    u = BED_WIDTH_M / 2 + np.sign(tx * dy - ty * dx) * np.hypot(dx, dy)

    def top_at(e, n):
        return np.asarray(ground.sample(e, n), dtype=float) + BED_LIFT_M

    def slab_at(e, n, top):  # on a deck: a slab BED_DEPTH_M thick, or down into the ground where that is nearer
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - FOOT_M, top - BED_DEPTH_M)

    def foot_at(e, n, top):
        return np.asarray(surface.sample(e, n), dtype=float) - FOOT_M

    z = top_at(verts[:, 0], verts[:, 1])
    lx, ly = region.to_local(verts[:, 0], verts[:, 1])
    top = (trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False), np.column_stack([u, a]))
    sides, abutments = [], []
    for ring in [piece.exterior, *piece.interiors]:
        c = _on_grid(np.asarray(ring.coords)[:, :2], region)  # through the bed's own edge vertices
        if len(c) < 2:
            continue
        mid = (c[:-1] + c[1:]) / 2
        deck = on_deck(mid[:, 0], mid[:, 1]) if on_deck is not None else np.zeros(len(mid), dtype=bool)
        side = np.abs(shapely.distance(line, shapely.points(mid)) - BED_WIDTH_M / 2) < 0.05  # not an end
        inner = ~side & (shapely.distance(joints, shapely.points(mid)) < BED_WIDTH_M / 2 + 0.01
                         if joints is not None and not joints.is_empty else False)  # an end where a line carries on
        shoulder = ~deck & side
        walled = ~shoulder & ~inner  # a deck's slab or a line's end: a shoulder ending against one is closed
        kind = np.where(deck, "abutment", "end")
        ends = [(i, -1, kind[i - 1]) for i in np.flatnonzero(shoulder & np.roll(walled, 1))]
        ends += [(i + 1, 1, kind[(i + 1) % len(mid)]) for i in np.flatnonzero(shoulder & np.roll(walled, -1))]
        for seg, bottom in ((np.flatnonzero(deck & ~inner), slab_at),
                            (np.flatnonzero(~deck & ~side & ~inner), foot_at)):
            if len(seg):
                _add(_walls(c, seg, region, top_at, bottom), region, sides)
        seg = np.flatnonzero(shoulder)
        if len(seg):
            mesh, uv, caps = _shoulders(c, seg, line, along, region, top_at, surface, footprints, ends)
            _add((mesh, uv), region, sides)
            _add(caps.get("end"), region, sides)
            _add(caps.get("abutment"), region, abutments)  # a deck's end: concrete, as the abutment's wing wall
    if on_deck is not None:
        spans = on_deck(verts[:, 0], verts[:, 1])[faces].any(axis=1)
        if spans.any():
            m = trimesh.Trimesh(np.column_stack([lx, ly, slab_at(verts[:, 0], verts[:, 1], z)]),
                                faces[spans][:, ::-1].copy(), process=False)
            _add((m, np.column_stack([lx, ly])), region, sides)  # cut: drops the vertices off the deck
    return top, sides, abutments


def _add(piece, region: Region, into: list) -> None:
    """A (mesh, uv) piece cut on the region's edge, added to `into` unless nothing is left."""
    cut = _cut(piece, region) if piece is not None else None
    if cut is not None:
        into.append(cut)


def track_meshes(lines: list[Way], region: Region, surface, decks, beyond=None, crossing=None,
                 footprints: list | None = None) -> list[trimesh.Trimesh]:
    """Bed (textured "track"), its sides (ballast; concrete on a bridge) and the two rails: a bright running head
    ("rail_head", what makes a rail show from the platform or the bank) on rusty sides ("rail") down into the bed.
    Each is drawn REACH_M past the region's edge and cut exactly on it (#39); the rails past the edge stand on the
    ground there (`beyond`, D41), so both sides of a seam cut the same rail. Bed and rails are level across the
    track (TrackLevel, #49); where a carriageway crosses on the ground (`crossing`, BNG), the bed lies under the road
    and the rail heads are flush with it, sinking to it along a ramp (#51). The shoulders' footprints (BNG) are
    added to `footprints`."""
    bed, heads, rails, sides = [], [], [], {"ballast": [], "render": []}
    road_ground = beyond if beyond is not None else surface
    paths = _paths(lines)
    ends = [tuple(np.round(p, 3)) for w in lines for p in (w.coords[0], w.coords[-1])]
    joints = shapely.multipoints([p for p in set(ends) if ends.count(p) > 1]) if len(ends) > len(set(ends)) else None
    for way in lines:
        mine = bridges.decks_for(way, decks)
        past = _ground(way, road_ground, decks)
        whole = way.line()
        track = TrackLevel(whole, past, crossing, road_ground, *paths[way.id])
        bed_ground = _BedGround(track, past, crossing, road_ground,
                                meshes.LIFT_ROAD_M - 0.01 - BED_LIFT_M)  # 1 cm under the road (D46)
        rail_ground = _RailGround(track)
        for line in _reach(way, region):
            top, walls, abutments = _bed(line, region, bed_ground, road_ground, whole,
                                         _on_decks(mine) if mine else None, footprints, joints)
            if top is None:
                continue
            bed.append(top)
            sides["render" if bridges.is_bridge(way) else "ballast"] += walls
            sides["render"] += abutments
            for side in (RAIL_OFFSET_M, -RAIL_OFFSET_M):
                off = line.offset_curve(side).segmentize(RAIL_STEP_M)
                for part in getattr(off, "geoms", [off]):
                    rr = meshes._ribbon(part, RAIL_WIDTH_M, BED_LIFT_M + RAIL_HEIGHT_M, region, rail_ground)
                    if rr is None or len(rr[0].vertices) < 4:
                        continue
                    for into, piece in ((heads, rr), (rails, _rail_body(rr[0]))):
                        cut = _cut(piece, region)
                        if cut is not None:
                            into.append(cut)
    out = []
    for material, parts in (("track", bed), *sides.items(), ("rail", rails), ("rail_head", heads)):
        if parts:
            out.append(meshes._finish(trimesh.util.concatenate([m for m, _ in parts]), material,
                                      uv_m=np.vstack([uv for _, uv in parts])))
    return out


def _half_width(platform: Way, lines: list[Way]) -> float:
    """A platform line is the platform's centre line: as wide either side as its near edge is from the track."""
    pts = [platform.line().interpolate(t, normalized=True) for t in np.linspace(0, 1, 9)]
    near = [min((w.line().distance(p) for w in lines), default=np.inf) for p in pts]
    d = float(np.median(near))
    if d > NEAR_TRACK_M:
        return PLATFORM_WIDTH_M / 2
    return float(np.clip(d - PLATFORM_EDGE_M, PLATFORM_MIN_HALF_M, PLATFORM_WIDTH_M / 2))


def platform_outline(platforms: list[Way], lines: list[Way], region: Region, buildings: list[Way] = (),
                     clip: bool = True):
    """Platform areas (BNG): OSM lines widened about their centre, areas as mapped, clear of every track (also
    past its end) and of buildings (not canopies), inside the region (unless not `clip`)."""
    shapes = [w.polygon() if w.closed and len(w.coords) >= 4
              else w.line().buffer(_half_width(w, lines), cap_style="flat") for w in platforms]
    shapes = [s for s in shapes if s.is_valid and not s.is_empty]
    if not shapes:
        return None
    area = shapely.union_all(shapes)
    if lines:
        area = area.difference(shapely.union_all([w.line() for w in lines]).buffer(PLATFORM_EDGE_M))
    walls = [w.polygon() for w in buildings if w.tags.get("building") not in OPEN_BUILDINGS]
    walls = [b for b in walls if b.is_valid and b.intersects(area)]
    if walls:
        area = area.difference(shapely.union_all(walls))
    if clip:
        area = area.intersection(box(region.min_e, region.min_n, region.max_e, region.max_n))
    return None if area.is_empty else area


def _on_ground(way: Way) -> bool:
    return (way.tags.get("bridge", "no") == "no" and way.tags.get("tunnel", "no") == "no"
            and way.tags.get("layer", "0") == "0")


def paving(ways: list[Way], near) -> object:
    """Where streets.py may draw paving (or a carriageway) on the ground near `near`: each highway's width and, for
    a road, a pavement each side. A platform stands RAMP_LIP_M above it, so no paving shows through a ramp."""
    if near is None:
        return None
    reach = near.buffer(20.0)
    shapes = []
    for w in ways:
        width = meshes.road_width(w) if "highway" in w.tags and len(w.coords) >= 2 and _on_ground(w) else None
        if width is None or w.tags.get("highway") == "platform":
            continue
        g = w.polygon() if w.closed and w.tags.get("area") == "yes" else w.line()
        if not g.intersects(reach):
            continue
        foot = w.tags.get("highway") in meshes.FOOTWAY_CLASSES
        shapes.append(g.buffer(width / 2 + (0.5 if foot else streets.PAVEMENT_M + 0.5)))
    return shapely.union_all(shapes).intersection(reach) if shapes else None


@dataclass(frozen=True)
class Ramp:
    """The end of a platform line sloping down to the ground: across its foot (the line through (e, n) square to
    (te, tn)) it stands `lift` above the ground, and it rises `gradient` per metre along (te, tn), into the platform,
    across `half` either side of the line."""
    e: float
    n: float
    te: float
    tn: float
    lift: float
    gradient: float
    half: float
    ground: object = field(compare=False, repr=False)

    def height(self, e, n) -> np.ndarray:
        """The ramp's surface at (e, n); +inf where it does not reach (behind its foot, or beside the platform)."""
        e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
        de, dn = e - self.e, n - self.n
        s = de * self.te + dn * self.tn
        across = np.abs(dn * self.te - de * self.tn)
        foot = np.asarray(self.ground.sample(e - s * self.te, n - s * self.tn), dtype=float)
        z = foot + self.lift + self.gradient * np.maximum(s, 0.0)
        return np.where((s >= -0.5) & (across <= self.half + 0.5), z, np.inf)


def ramps(platforms: list[Way], lines: list[Way], ways: list[Way], region: Region, surface, decks,
          beyond=None, buildings: list[Way] = ()) -> list[Ramp]:
    """A ramp at each end of each platform line: at RAMP_ACCESS up from the paving where a highway on the ground
    comes within RAMP_JOIN_M of the end, else at RAMP_END up from the ground. None where the end is cut away (a
    building), where the platform carries on past it (another platform way, or an area), or where it stands more than
    RAMP_MAX_RISE_M above its ground (a platform end over a drop keeps its wall). An end past the region's edge gets
    its ramp too, on the ground there (`beyond`), so both sides of a seam draw the same one."""
    whole = platform_outline(platforms, lines, region, buildings, clip=False)
    open_lines = [w for w in platforms if not w.closed]
    if whole is None or not open_lines:
        return []
    ground = beyond if beyond is not None else surface
    merged = shapely.line_merge(shapely.union_all([w.line() for w in open_lines]))
    paths = [w.polygon() if w.closed and w.tags.get("area") == "yes" else w.line() for w in ways
             if "highway" in w.tags and w.tags.get("highway") != "platform" and len(w.coords) >= 2 and _on_ground(w)]
    out = []
    for part in [g for g in getattr(merged, "geoms", [merged]) if g.length > 1.0]:
        for end, inward in ((0.0, 1.0), (part.length, part.length - 1.0)):
            p, q = part.interpolate(end), part.interpolate(inward)
            t = np.array([q.x - p.x, q.y - p.y])
            t /= np.linalg.norm(t)
            past = shapely.LineString([(p.x - 0.05 * t[0], p.y - 0.05 * t[1]), (p.x - 2 * t[0], p.y - 2 * t[1])])
            if whole.distance(p) > 0.5 or whole.intersects(past):  # cut away, or more platform within 2 m past it
                continue
            rise = float(platform_top(lines, ground, decks, np.array([p.x]), np.array([p.y]))[0]
                         - ground.sample(p.x, p.y))
            if rise > RAMP_MAX_RISE_M:
                continue
            way = min(open_lines, key=lambda w: w.line().distance(p))
            joined = any(path.distance(p) <= RAMP_JOIN_M for path in paths)
            out.append(Ramp(p.x, p.y, float(t[0]), float(t[1]),
                            meshes.LIFT_FOOTWAY_M + RAMP_LIP_M if joined else PLATFORM_ABOVE_GROUND_M,
                            RAMP_ACCESS if joined else RAMP_END, _half_width(way, lines), surface))
    return out


def platform_top(lines: list[Way], surface, decks, e: np.ndarray, n: np.ndarray, ramps: list[Ramp] = (),
                 paved=None) -> np.ndarray:
    """Platform top height at (e, n): PLATFORM_ABOVE_RAIL_M above the head of the nearest track's near rail as
    drawn (the ground under it, or its deck on a bridge), down any ramp at a platform's end, never less than
    PLATFORM_ABOVE_GROUND_M above the ground under it, nor less than RAMP_LIP_M above any paving (`paved`) there;
    where no track is near, PLATFORM_ABOVE_TRACK_M above that ground."""
    e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    pts = shapely.points(e, n)
    best_d = np.full(len(e), np.inf)
    ground = np.asarray(surface.sample(e, n), dtype=float)
    z = ground + PLATFORM_ABOVE_TRACK_M
    paths = _paths(lines)
    for way in lines:
        line = way.line()
        d = shapely.distance(line, pts)
        closer = (d < best_d) & (d <= NEAR_TRACK_M)
        if not closer.any():
            continue
        rail = TrackLevel(line, _ground(way, surface, decks), path=paths[way.id][0],
                          offset=paths[way.id][1]).level(e[closer], n[closer])  # as drawn (#49)
        z[closer] = rail + BED_LIFT_M + RAIL_HEIGHT_M + PLATFORM_ABOVE_RAIL_M
        best_d[closer] = d[closer]
    for ramp in ramps:
        z = np.minimum(z, ramp.height(e, n))
    z = np.maximum(z, ground + PLATFORM_ABOVE_GROUND_M)
    if paved is not None:
        on = shapely.contains_xy(paved, e, n)
        z[on] = np.maximum(z[on], ground[on] + meshes.LIFT_FOOTWAY_M + RAMP_LIP_M)
    return z


def _tracks(lines: list[Way]) -> list:
    """The running lines as continuous lines (ways joined end to end), so the coping's texture runs on unbroken."""
    if not lines:
        return []
    merged = shapely.line_merge(shapely.union_all([w.line() for w in lines]))
    return [g for g in getattr(merged, "geoms", [merged]) if g.length > 0]


def platform_edges(area, lines: list[Way]):
    """The platform's edges along the track: stretches of its boundary within COPING_EDGE_M of a track and
    running with it (within 25 degrees)."""
    tracks = _tracks(lines)
    if area is None or not tracks:
        return None
    segments = []
    for poly in streets._polygons(area):
        for ring in [poly.exterior, *poly.interiors]:
            c = np.asarray(ring.coords)
            segments += [c[i:i + 2] for i in range(len(c) - 1) if np.linalg.norm(c[i + 1] - c[i]) > 1e-6]
    if not segments:
        return None
    seg = np.array(segments)
    mid = shapely.points(seg.mean(axis=1))
    d = np.stack([shapely.distance(t, mid) for t in tracks])
    k = np.argmin(d, axis=0)
    keep = d[k, np.arange(len(seg))] <= COPING_EDGE_M
    for i in np.flatnonzero(keep):
        t = tracks[k[i]]
        a = t.line_locate_point(mid[i])
        p0, p1 = t.interpolate(max(a - 0.5, 0.0)), t.interpolate(min(a + 0.5, t.length))
        along = np.array([p1.x - p0.x, p1.y - p0.y])
        s = seg[i][1] - seg[i][0]
        cos = abs(along @ s) / max(np.linalg.norm(along) * np.linalg.norm(s), 1e-12)
        keep[i] = cos >= np.cos(np.radians(25))
    if not keep.any():
        return None
    return shapely.line_merge(shapely.MultiLineString([s for s in seg[keep]]))


def coping_band(area, lines: list[Way]):
    """The strip of the platform within COPING_BAND_M of its edges along the track (not round a track's end)."""
    edges = platform_edges(area, lines)
    if edges is None:
        return None, None
    zone = shapely.union_all([g.buffer(COPING_BAND_M, cap_style="flat") for g in getattr(edges, "geoms", [edges])])
    band = area.intersection(zone)
    return (None, None) if band.is_empty else (band, edges)


def _coping_uv(verts: np.ndarray, edges, tracks: list) -> np.ndarray:
    """u: metres in from the platform's edge; v: metres along the nearest track."""
    pts = shapely.points(verts)
    u = np.clip(shapely.distance(edges, pts), 0.0, COPING_BAND_M)
    d = np.stack([shapely.distance(t, pts) for t in tracks])
    k = np.argmin(d, axis=0)
    along = np.stack([shapely.line_locate_point(t, pts) for t in tracks])
    return np.column_stack([u, along[k, np.arange(len(verts))]])


def _merge(pieces: list[tuple[np.ndarray, np.ndarray, np.ndarray]]):
    """Conformed pieces (verts BNG, faces, z) as one mesh, vertices shared where pieces meet (to 0.1 mm)."""
    verts = np.vstack([v for v, _, _ in pieces])
    z = np.concatenate([h for _, _, h in pieces])
    offsets = np.cumsum([0] + [len(v) for v, _, _ in pieces[:-1]])
    faces = np.vstack([f + o for (_, f, _), o in zip(pieces, offsets)])
    _, first, inverse = np.unique(np.round(verts * 1e4).astype(np.int64), axis=0, return_index=True,
                                  return_inverse=True)
    return verts[first], z[first], inverse.reshape(-1)[faces]


def _skirt(verts: np.ndarray, z: np.ndarray, faces: np.ndarray, region: Region, bottom_at):
    """Walls under every edge of a conformed top (faces counter-clockwise from above) that only one face uses,
    except along the region's own edge (the neighbour carries on from there): they follow the top exactly, ramps and
    all. UVs in metres: u along the wall, v down from the top."""
    e = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    key = np.sort(e, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    e = e[counts[inverse.reshape(-1)] == 1]
    a, b = verts[e[:, 0]], verts[e[:, 1]]
    mid = (a + b) / 2
    on_edge = ((np.abs(mid[:, 0] - region.min_e) < 1e-6) | (np.abs(mid[:, 0] - region.max_e) < 1e-6)
               | (np.abs(mid[:, 1] - region.min_n) < 1e-6) | (np.abs(mid[:, 1] - region.max_n) < 1e-6))
    e, a, b = e[~on_edge], a[~on_edge], b[~on_edge]
    if not len(e):
        return None
    ta, tb = z[e[:, 0]], z[e[:, 1]]
    ba = np.minimum(bottom_at(a[:, 0], a[:, 1], ta), ta)
    bb = np.minimum(bottom_at(b[:, 0], b[:, 1], tb), tb)
    ax, ay = region.to_local(a[:, 0], a[:, 1])
    bx, by = region.to_local(b[:, 0], b[:, 1])
    m = len(e)
    v = np.vstack([np.column_stack([ax, ay, ta]), np.column_stack([bx, by, tb]),
                   np.column_stack([ax, ay, ba]), np.column_stack([bx, by, bb])])
    i = np.arange(m)
    # a-top, b-top, b-bottom / a-top, b-bottom, a-bottom; turned to face out (right of a -> b, the top on its left)
    f = np.vstack([np.column_stack([i, m + i, 3 * m + i]), np.column_stack([i, 3 * m + i, 2 * m + i])])
    d = b - a
    t = d / np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    ua, ub = (a * t).sum(axis=1), (b * t).sum(axis=1)  # along the wall: runs on unbroken where it runs straight
    uv = np.vstack([np.column_stack([ua, np.zeros(m)]), np.column_stack([ub, np.zeros(m)]),
                    np.column_stack([ua, ta - ba]), np.column_stack([ub, tb - bb])])
    mesh = trimesh.Trimesh(v, f, process=False)
    out = np.column_stack([d[:, 1], -d[:, 0], np.zeros(m)])
    flip = np.einsum("ij,ij->i", mesh.face_normals, np.vstack([out, out])) < 0
    mesh.faces[flip] = mesh.faces[flip][:, ::-1]
    return mesh, uv


def platform_meshes(area, lines: list[Way], region: Region, surface, decks,
                    ramps: list[Ramp] = (), paved=None) -> list[trimesh.Trimesh]:
    """A tarmac top conformed to the terrain triangles with the coping strip along the track edge; brick walls
    under its outline into the ground (capped by the coping's face), following the top; a concrete underside, so it
    is solid where the ground drops away beneath it (the platform over the River Uck)."""
    if area is None:
        return []

    def top_at(e, n):
        return platform_top(lines, surface, decks, e, n, ramps, paved)

    def bottom_at(e, n, top):
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - FOOT_M, top - PLATFORM_DEPTH_M)

    tracks = _tracks(lines)
    band, edges = coping_band(area, lines)
    tops, copings, pieces = [], [], []
    for part, into, edge in ((area if band is None else area.difference(band), tops, False), (band, copings, True)):
        if part is None or part.is_empty:
            continue
        verts, faces = streets.conform(part, region)
        if not len(faces):
            continue
        z = top_at(verts[:, 0], verts[:, 1])
        pieces.append((verts, faces, z))
        lx, ly = region.to_local(verts[:, 0], verts[:, 1])
        into.append((trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False),
                     _coping_uv(verts, edges, tracks) if edge else np.column_stack([lx, ly])))
    if not pieces:
        return []
    verts, z, faces = _merge(pieces)
    lx, ly = region.to_local(verts[:, 0], verts[:, 1])
    under = trimesh.Trimesh(np.column_stack([lx, ly, np.minimum(bottom_at(verts[:, 0], verts[:, 1], z), z)]),
                            faces[:, ::-1].copy(), process=False)
    walls = _skirt(verts, z, faces, region, bottom_at)
    out = [meshes._finish(trimesh.util.concatenate([m for m, _ in parts]), material,
                          uv_m=np.vstack([uv for _, uv in parts]))
           for material, parts in (("tarmac", tops), ("platform_edge", copings),
                                   ("platform_wall", [walls] if walls else []),
                                   ("render", [(under, np.column_stack([lx, ly]))])) if parts]
    return out


def _vertices(grid, geom) -> np.ndarray:
    """(rows, cols) of `grid`: True at each vertex inside polygonal `geom`."""
    out = np.zeros(grid.Z.shape, bool)
    if geom is None or geom.is_empty:
        return out
    E, N = np.meshgrid(grid.es, grid.ns)
    x0, y0, x1, y1 = geom.bounds
    m = (E >= x0) & (E <= x1) & (N >= y0) & (N <= y1)
    out[m] = shapely.contains_xy(geom, E[m], N[m])
    return out


def _by_platforms(grid, Z: np.ndarray, ways: list[Way], terrain, decks, spare) -> np.ndarray:
    """Z with the ground by each platform lowered to its track's own ground (`shape_ground`)."""
    lines = [w for w in ways if is_line(w)]
    platforms = [w for w in ways if is_platform(w)]
    buildings = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
    area = platform_outline(platforms, lines, None, buildings, clip=False) if lines and platforms else None
    if area is None:
        return Z
    Z = Z.copy()
    on_deck = shapely.union_all([streets.deck_footprint(d) for d in decks]) if decks else None
    keep = streets.spared(grid, paving(ways, area))  # a footway reaching a platform's end keeps its ground
    if spare is not None:
        keep |= spare
    reach = LEVEL_HALF_M + PLATFORM_CELLS * np.sqrt(2) * grid.spacing
    E, N = np.meshgrid(grid.es, grid.ns)
    for w in lines:
        if bridges.is_bridge(w):
            continue
        whole = w.line()
        gap = area.buffer(PLATFORM_EDGE_M + 0.05).intersection(whole.buffer(PLATFORM_EDGE_M + 0.05))
        zone = shapely.union_all([area, gap]).intersection(whole.buffer(reach, cap_style="flat"))
        if zone.is_empty:
            continue
        # a vertex whose triangles also hold open ground (past the platform's back edge or its ends, off the bed)
        # keeps its height: lowered, it pulled that ground down into a ditch behind the platform (review of #64)
        hidden = shapely.union_all([area, gap, whole.buffer(BED_WIDTH_M / 2, cap_style="flat")])
        held = streets.spared(grid, zone.buffer(2 * grid.spacing).difference(hidden))
        m = _vertices(grid, zone) & ~keep & ~held
        if not m.any():
            continue
        c = np.linspace(0.0, whole.length, max(int(round(whole.length / CHAIN_STEP_M)), 1) + 1)
        p = shapely.line_interpolate_point(whole, c)
        x, y = shapely.get_x(p), shapely.get_y(p)
        off = np.ones(len(c), bool) if on_deck is None else ~shapely.contains_xy(on_deck, x, y)
        if off.sum() < 2:
            continue
        g = ndimage.median_filter(np.asarray(terrain.sample(x[off], y[off]), dtype=float),
                                  size=int(round(TRACK_SMOOTH_M / (c[1] - c[0]))) | 1, mode="nearest")
        Z[m] = np.minimum(Z[m], np.interp(shapely.line_locate_point(whole, shapely.points(E[m], N[m])), c[off], g))
    return Z


def _holding(grid, geom):
    """The terrain triangles of `grid` that hold part of polygonal `geom` (streets.spared's), as one polygon."""
    s = grid.spacing
    x0, y0, x1, y1 = geom.bounds
    j0, j1 = max(int(np.floor((x0 - grid.es[0]) / s)), 0), min(int(np.ceil((x1 - grid.es[0]) / s)), len(grid.es) - 1)
    i0, i1 = max(int(np.floor((y0 - grid.ns[0]) / s)), 0), min(int(np.ceil((y1 - grid.ns[0]) / s)), len(grid.ns) - 1)
    if j1 <= j0 or i1 <= i0:
        return shapely.Polygon()
    rc = streets._grid_triangles(grid, i0, i1, j0, j1)
    tri = np.stack([grid.es[rc[..., 1]], grid.ns[rc[..., 0]]], axis=-1)
    tri = tri[shapely.is_geometry(streets._held(geom, tri, s))]
    return shapely.union_all(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))


def _at_crossings(grid, Z: np.ndarray, ways: list[Way], spare) -> np.ndarray:
    """Z with the road at each level crossing raised to lie level across the track (`shape_ground`)."""
    lines = [w for w in ways if is_line(w)]
    crossing = level_crossings(ways, lines) if lines else None
    if crossing is None or crossing.is_empty:
        return Z
    ground = copy.copy(grid)
    ground.Z = Z.copy()  # the road as it was, which every raise reads
    Z = Z.copy()
    E, N = np.meshgrid(grid.es, grid.ns)
    offs = np.linspace(-LEVEL_HALF_M, LEVEL_HALF_M, LEVEL_SAMPLES)
    for w in lines:
        whole = w.line()
        for strip in streets._polygons(crossing.intersection(whole.buffer(LEVEL_HALF_M, cap_style="flat"))):
            cs = shapely.line_locate_point(whole, shapely.points(np.asarray(strip.exterior.coords)))
            ca, cb = float(cs.min()), float(cs.max())
            # the strip's level by chainage: the highest road across it there
            cc = np.linspace(ca, cb, max(int(np.ceil((cb - ca) / 0.1)), 1) + 1)
            fx, fy, fnx, fny = _frame(whole, cc)
            lv = np.asarray(ground.sample((fx[:, None] + offs * fnx[:, None]).ravel(),
                                          (fy[:, None] + offs * fny[:, None]).ravel())).reshape(len(cc), -1).max(axis=1)
            # every corner of a terrain triangle that holds the strip goes up to that level, so the road under the
            # rails is nowhere lower between the grid's vertices either; round them the raise runs out
            flat = _holding(grid, strip)
            near = _vertices(grid, flat.buffer(CROSSING_TAPER_M))
            if spare is not None:
                near &= ~spare
            if not near.any():
                continue
            e, n = E[near], N[near]
            pts = shapely.points(e, n)
            corner = shapely.distance(flat, pts) < 1e-6
            level = np.interp(np.clip(shapely.line_locate_point(whole, pts), ca, cb), cc, lv)
            # past them: the raise at the nearest point of those triangles, running out over CROSSING_TAPER_M
            q = shapely.get_coordinates(shapely.shortest_line(pts, flat))[1::2]
            at = np.interp(np.clip(shapely.line_locate_point(whole, shapely.points(q)), ca, cb), cc, lv)
            r = np.maximum(at - np.asarray(ground.sample(q[:, 0], q[:, 1])), 0.0)
            taper = np.clip(1.0 - shapely.distance(flat, pts) / CROSSING_TAPER_M, 0.0, 1.0)
            Z[near] = np.maximum(Z[near], np.where(corner, level, ground.Z[near] + r * taper))
    return Z


def shape_ground(ways: list[Way], region: Region, beyond, Z: np.ndarray, dsm, spare=None) -> np.ndarray:
    """The shaped ground's heights Z on beyond.grid (streets.shape) as the railway needs them; nothing in `spare`
    (build.py: under a building, or in a triangle holding water or a road's deck) moves:
    - by a platform (#64, the owner's call), the ground under it and between it and the track goes down to the
      track's own ground, where it was higher: the DTM along the centreline, median over TRACK_SMOOTH_M, read off
      the line's decks (under one it is the river's bed); within LEVEL_HALF_M plus PLATFORM_CELLS cell diagonals of
      the line, where the track's level reads it. The 2 m grid smeared the platform's edge into the track: the rails
      rode a 0.5 m hump by Uckfield's platform (E 547504) and another at E 547424, and the platform's top with them.
      Paving near the platform keeps its ground (`paving`: every highway within 20 m, a road's pavements too, so a
      footway reaching its end), and so does any vertex whose triangles also hold open ground past the platform's
      back edge or ends: lowered, it pulled that ground into a ditch behind the platform, 0.94 m deep at E 547303.
      The decks are found again on the ground so shaped; no deck's end moved at the station (not guaranteed: rail
      decks are not in `spare`);
    - at a level crossing (#51, the owner's call), the road goes up to the rails: every corner of the terrain
      triangles that hold it within LEVEL_HALF_M of the track's centre (the track's own width) goes up to the highest
      road across that width at its chainage, so the road under the rails is nowhere lower between the grid's
      vertices either (never down: a corner on the high side keeps its ground, and the rails twist by less than
      MAX_TWIST_M); past them the ground rises by the raise at their nearest point, running out over
      CROSSING_TAPER_M. Hempstead Lane fell 7 cm across the track, so its lower rail stood 3-5 cm proud of it
      (MAX_TWIST_M); now both are flush.
    Both reach a few metres round a platform or a crossing, from the ways alone, except the decks: called with no
    reach, find_decks keeps only those crossing the region (the streets' call reaches past it, #32), so a seam through
    a platform beside a deck would need both regions' decks alike (none does: the station and Hempstead Lane lie well
    inside their regions)."""
    if not any(is_line(w) for w in ways):
        return Z
    surface, ground = meshes.regraded(region, beyond, Z)
    lines = [w for w in ways if is_line(w)]
    decks = bridges.find_decks(lines, surface, dsm, lambda w: BED_WIDTH_M, region, ground)
    Z = _by_platforms(beyond.grid, Z, ways, beyond.terrain, decks, spare)
    return _at_crossings(beyond.grid, Z, ways, spare)


def level_crossings(ways: list[Way], lines: list[Way]):
    """Where a carriageway on the ground (no bridge, tunnel or layer) crosses a drawn line's bed: its width over the
    bed's (BNG), or None."""
    beds = [w.line().buffer(BED_WIDTH_M / 2 + 1.0, cap_style="flat") for w in lines]
    if not beds:
        return None
    bed = shapely.union_all(beds)
    roads = [w.line().buffer(width / 2, cap_style="flat") for w in ways
             if "highway" in w.tags and w.tags["highway"] not in meshes.FOOTWAY_CLASSES and _on_ground(w)
             and (width := meshes.road_width(w)) is not None and len(w.coords) >= 2 and w.line().intersects(bed)]
    return shapely.union_all(roads).intersection(bed) if roads else None


def build(ways: list[Way], region: Region, surface, dsm, beyond=None):
    """ways: warped OSM ways. Returns the meshes for rail.glb, the manifest's rail counts, and the ground they
    cover (BNG; trees keep off it)."""
    lines = [w for w in ways if is_line(w)]
    drawn = [w for w in lines if meshes._clip_lines(w, region)]
    decks = bridges.find_decks(lines, surface, dsm, lambda w: BED_WIDTH_M, region, beyond) if lines else []
    every_building = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
    platforms = [w for w in ways if is_platform(w)]
    area = platform_outline(platforms, lines, region, every_building)
    ends = ramps(platforms, lines, ways, region, surface, decks, beyond, every_building) if area is not None else []
    paved = paving(ways, area)
    crossing = level_crossings(ways, drawn)
    shoulders = []
    parts = track_meshes(drawn, region, surface, decks, beyond, crossing, shoulders) + platform_meshes(
        area, lines, region, surface, decks, ends, paved)
    beds = [w.line().buffer(BED_WIDTH_M / 2 + 0.5, cap_style="flat") for w in drawn] + shoulders
    covered = shapely.union_all(beds + ([area] if area is not None else [])) if (beds or area is not None) else None
    counts = {"rail_ways_drawn": len(drawn), "rail_bridges": len(decks),
              "platform_area_m2": round(float(area.area), 1) if area is not None else 0.0,
              # ramps whose foot is in this region (a ramp from a neighbour's end may reach in too)
              "platform_ramps": {kind: sum(r.gradient == g and region.min_e <= r.e <= region.max_e
                                         and region.min_n <= r.n <= region.max_n for r in ends)
                                 for kind, g in (("access", RAMP_ACCESS), ("end", RAMP_END))}}
    # #78's rule: normals weighted by area, not by the corner's angle. Every material's normals lie closer to their
    # faces (the worst corner: bed 64 -> 29 deg, platform tarmac 83 -> 16); the rail heads move under 2 deg. A fold
    # under the Uck deck's slab keeps one normal just past 90 deg (dot -0.49 -> -0.26).
    parts = [meshes.area_weighted_normals(m) for m in parts]
    return parts, counts, covered
