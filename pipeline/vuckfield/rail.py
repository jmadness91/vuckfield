"""Railways (#10): the track bed and rails of each running line, and the platforms beside them (D34, D45).

OSM maps a line as its centreline (railway=rail, light_rail, narrow_gauge, preserved; abandoned, disused and
razed lines are history and are not drawn) and a platform as a line along the track or as an area
(railway=platform). The bed is a ballast strip with sleepers in its texture, triangulated inside the terrain's own
triangles (like streets, D23) so the ground never shows through, BED_LIFT_M above it and riding bridge decks where
the LIDAR ground drops away (bridges.py: the Uckfield line crosses the River Uck twice at the station). Two rails
stand on it at standard gauge, rusty sides under a bright running head.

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

from dataclasses import dataclass, field

import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Polygon, box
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
RAIL_FLUSH_M = 0.01       # at a level crossing the rail heads stand this far over the road surface (#51)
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

def is_line(way: Way) -> bool:
    return way.tags.get("railway") in LINE_CLASSES and not way.closed


def is_platform(way: Way) -> bool:
    return way.tags.get("railway") == "platform" or (
        way.tags.get("public_transport") == "platform" and way.tags.get("train") == "yes")


def _ground(way: Way, surface, decks):
    mine = bridges.decks_for(way, decks)
    return bridges.DeckedSurface(surface, mine) if mine else surface


def _level(line: LineString, ground, e, n) -> np.ndarray:
    """The running level of the track along `line` at points (e, n) beside it: the higher of the ground under its
    two rails at the point's chainage, so the track is level across (#49) and neither rail is buried. Before, each
    rail was draped on the DTM where it lay, and a track twisted across its bed by up to 0.59 m (hempstead)."""
    e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    shape = e.shape
    pts = shapely.points(e.ravel(), n.ravel())
    a = shapely.line_locate_point(line, pts)
    p0 = shapely.line_interpolate_point(line, np.clip(a - 0.5, 0, line.length))
    p1 = shapely.line_interpolate_point(line, np.clip(a + 0.5, 0, line.length))
    tx, ty = shapely.get_x(p1) - shapely.get_x(p0), shapely.get_y(p1) - shapely.get_y(p0)
    t = np.maximum(np.hypot(tx, ty), 1e-9)
    nx, ny = -ty / t, tx / t
    q = shapely.line_interpolate_point(line, a)
    qx, qy = shapely.get_x(q), shapely.get_y(q)
    left = np.asarray(ground.sample(qx + RAIL_OFFSET_M * nx, qy + RAIL_OFFSET_M * ny), dtype=float)
    right = np.asarray(ground.sample(qx - RAIL_OFFSET_M * nx, qy - RAIL_OFFSET_M * ny), dtype=float)
    return np.maximum(left, right).reshape(shape)


class _TrackGround:
    """What a line's bed (or its rails) is drawn on, as a surface: the level across the track (_level), except where
    a carriageway crosses it on the ground (`crossing`), where it is `cap` above that road's own ground at most: at
    a level crossing the road lies over the bed and the rail heads are flush with it (#51)."""

    def __init__(self, line: LineString, ground, crossing=None, road_ground=None, cap: float = 0.0):
        self.line, self.ground, self.crossing, self.road_ground, self.cap = line, ground, crossing, road_ground, cap

    def sample(self, e, n):
        z = _level(self.line, self.ground, e, n)
        if self.crossing is not None and not self.crossing.is_empty:
            e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
            on = shapely.contains_xy(self.crossing, e, n)
            if np.any(on):
                road = np.asarray(self.road_ground.sample(e, n), dtype=float) + self.cap
                z = np.where(on, np.minimum(z, road), z)
        return z


def _solid(poly, region: Region, top: np.ndarray, verts: np.ndarray, faces: np.ndarray, top_at, bottom_at,
           underside: bool) -> list[tuple[trimesh.Trimesh, np.ndarray]]:
    """Walls round `poly` from top_at(e, n) down to bottom_at(e, n, top), except along the region's own edge (the
    neighbour carries on from there), and optionally an underside under the conformed top (verts, faces)."""
    out = []
    edge = box(region.min_e, region.min_n, region.max_e, region.max_n).exterior
    for ring in [poly.exterior, *poly.interiors]:
        c = np.asarray(ring.coords)
        if len(c) < 2:
            continue
        mid = shapely.points((c[:-1] + c[1:]) / 2)
        keep = shapely.distance(edge, mid) > 1e-6
        zt = top_at(c[:, 0], c[:, 1])
        zb = np.minimum(bottom_at(c[:, 0], c[:, 1], zt), zt)
        rx, ry = region.to_local(c[:, 0], c[:, 1])
        d = np.diff(c, axis=0)
        outward = np.column_stack([d[:, 1], -d[:, 0], np.zeros(len(d))])  # right of travel: out of the solid
        outward /= np.maximum(np.linalg.norm(outward, axis=1), 1e-9)[:, None]
        for i in np.flatnonzero(keep):
            out.append(meshes._strip(np.array([[rx[i], ry[i], zt[i]], [rx[i + 1], ry[i + 1], zt[i + 1]]]),
                                     np.array([[rx[i], ry[i], zb[i]], [rx[i + 1], ry[i + 1], zb[i + 1]]]),
                                     outward[i]))
    if underside and len(faces):
        lx, ly = region.to_local(verts[:, 0], verts[:, 1])
        m = trimesh.Trimesh(np.column_stack([lx, ly, bottom_at(verts[:, 0], verts[:, 1], top)]), faces[:, ::-1].copy(),
                            process=False)
        out.append((m, np.column_stack([lx, ly])))
    return out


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


def _bed(line, region: Region, ground, surface, along=None, spans: bool | None = None) -> tuple[tuple, list]:
    """The ballast top of one line, cut on the region's edge and conformed to the terrain triangles, with UVs across
    (u) and along (v) the line (`along`: the whole way, so a seam's two sides keep the sleepers in step); and its
    sides (a deck's slab and underside where it spans a drop)."""
    poly = line.buffer(BED_WIDTH_M / 2, cap_style="flat").intersection(
        box(region.min_e, region.min_n, region.max_e, region.max_n))
    verts, faces = streets.conform(poly, region)
    if not len(faces):
        return None, []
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

    spans = (ground is not surface) if spans is None else spans  # on a deck: a slab, closed underneath

    def bottom_at(e, n, top):  # off a deck, a level bed over falling ground has its ballast side down to the ground
        below = np.asarray(surface.sample(e, n), dtype=float) - FOOT_M
        return np.maximum(below, top - BED_DEPTH_M) if spans else below

    z = top_at(verts[:, 0], verts[:, 1])
    lx, ly = region.to_local(verts[:, 0], verts[:, 1])
    top = (trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False), np.column_stack([u, a]))
    sides = []
    for p in streets._polygons(poly):
        sides += _solid(orient(p, 1.0), region, z, verts, faces, top_at, bottom_at, False)
    if spans:
        sides += _solid(Polygon(), region, z, verts, faces, top_at, bottom_at, True)
    return top, sides


def track_meshes(lines: list[Way], region: Region, surface, decks, beyond=None, crossing=None) -> list[trimesh.Trimesh]:
    """Bed (textured "track"), its sides (ballast; concrete on a bridge) and the two rails: a bright running head
    ("rail_head", what makes a rail show from the platform or the bank) on rusty sides ("rail") down into the bed.
    Each is drawn REACH_M past the region's edge and cut exactly on it (#39); the rails past the edge stand on the
    ground there (`beyond`, D41), so both sides of a seam cut the same rail. Bed and rails are level across the
    track (#49); where a carriageway crosses on the ground (`crossing`, BNG), the bed lies under the road and the rail
    heads are flush with it (#51)."""
    bed, heads, rails, sides = [], [], [], {"ballast": [], "render": []}
    road_ground = beyond if beyond is not None else surface
    for way in lines:
        on_deck = bool(bridges.decks_for(way, decks))
        past = _ground(way, road_ground, decks)
        whole = way.line()
        bed_ground = _TrackGround(whole, past, crossing, road_ground,
                                  meshes.LIFT_ROAD_M - 0.01 - BED_LIFT_M)  # 1 cm under the road (D46)
        rail_ground = _TrackGround(whole, past, crossing, road_ground,
                                   meshes.LIFT_ROAD_M + RAIL_FLUSH_M - BED_LIFT_M - RAIL_HEIGHT_M)
        for line in _reach(way, region):
            top, walls = _bed(line, region, bed_ground, surface, whole, spans=on_deck)
            if top is None:
                continue
            bed.append(top)
            sides["render" if bridges.is_bridge(way) else "ballast"] += walls
            for side in (RAIL_OFFSET_M, -RAIL_OFFSET_M):
                off = line.offset_curve(side)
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
    for way in lines:
        line = way.line()
        d = shapely.distance(line, pts)
        closer = (d < best_d) & (d <= NEAR_TRACK_M)
        if not closer.any():
            continue
        q = shapely.line_interpolate_point(line, shapely.line_locate_point(line, pts[closer]))
        qe, qn = shapely.get_x(q), shapely.get_y(q)
        de, dn = e[closer] - qe, n[closer] - qn
        k = RAIL_OFFSET_M / np.maximum(np.hypot(de, dn), 1e-9)  # the near rail, between the track and the point
        g = _ground(way, surface, decks)  # and the far one: the track is level across at the higher (#49)
        rail = np.maximum(np.asarray(g.sample(qe + de * k, qn + dn * k), dtype=float),
                          np.asarray(g.sample(qe - de * k, qn - dn * k), dtype=float))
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
    parts = track_meshes(drawn, region, surface, decks, beyond, crossing) + platform_meshes(area, lines, region, surface,
                                                                                    decks, ends, paved)
    beds = [w.line().buffer(BED_WIDTH_M / 2 + 0.5, cap_style="flat") for w in drawn]
    covered = shapely.union_all(beds + ([area] if area is not None else [])) if (beds or area is not None) else None
    counts = {"rail_ways_drawn": len(drawn), "rail_bridges": len(decks),
              "platform_area_m2": round(float(area.area), 1) if area is not None else 0.0,
              # ramps whose foot is in this region (a ramp from a neighbour's end may reach in too)
              "platform_ramps": {kind: sum(r.gradient == g and region.min_e <= r.e <= region.max_e
                                         and region.min_n <= r.n <= region.max_n for r in ends)
                                 for kind, g in (("access", RAMP_ACCESS), ("end", RAMP_END))}}
    return parts, counts, covered
