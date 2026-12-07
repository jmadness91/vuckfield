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

from dataclasses import dataclass

import numpy as np
import shapely
import trimesh
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from . import bridges, meshes, streets
from .osm import Way
from .region import Region

LINE_CLASSES = {"rail", "light_rail", "narrow_gauge", "preserved"}
BED_WIDTH_M = 3.25        # ballast shoulder to shoulder; one "track" texture tile across, 5 sleepers along
BED_LIFT_M = meshes.LIFT_ROAD_M  # drawn ballast top above the DTM, which already holds the ballast: a road's lift
BED_DEPTH_M = meshes.DECK_THICKNESS_M  # a bed spanning a drop is a deck this thick
RAIL_OFFSET_M = 0.7525    # rail centre from the track centre: half of 1435 mm gauge + half a 70 mm rail head
RAIL_WIDTH_M = 0.07
RAIL_HEIGHT_M = 0.16      # rail head above the ballast top (a 159 mm rail on its pad)
PLATFORM_WIDTH_M = 5.0    # a platform line with no track near
PLATFORM_MIN_HALF_M = 1.0
PLATFORM_EDGE_M = 1.45    # track centreline to platform edge (730 mm from the running edge of the rail)
PLATFORM_ABOVE_TRACK_M = 1.07  # platform top above the DTM at the track, as Uckfield's last-return DSM shows it
# 0.88 m above the drawn rail head: inside the UK standard's 915 mm +0/-50 mm (D45)
PLATFORM_ABOVE_RAIL_M = PLATFORM_ABOVE_TRACK_M - BED_LIFT_M - RAIL_HEIGHT_M
PLATFORM_ABOVE_GROUND_M = 0.05  # and at least this above the ground under it
PLATFORM_DEPTH_M = 2.0    # walls run at most this far below the top where the ground drops away (over the river)
FOOT_M = 0.3              # walls run this far below the ground
OPEN_BUILDINGS = {"roof", "canopy", "carport"}  # platforms run on under these
NEAR_TRACK_M = 15.0       # a platform further than this from any drawn track sits on its own ground
COPING_BAND_M = 1.2       # the strip along the track edge: white line, coping, tactile paving, yellow line
RAMP_ACCESS = 1 / 12      # where a footway reaches a platform's end: the steepest step-free ramp
RAMP_END = 1 / 8          # a platform's other ends: the steepest end ramp the UK standard allows
RAMP_JOIN_M = 2.0         # a footway (any highway) this close to a platform line's end reaches the platform there
RAMP_LIP_M = 0.02         # an access ramp starts this far above the paving it meets
RAMP_MAX_RISE_M = 1.5     # an end higher than this above its ground (over a drop) keeps its wall, no ramp

def is_line(way: Way) -> bool:
    return way.tags.get("railway") in LINE_CLASSES and not way.closed


def is_platform(way: Way) -> bool:
    return way.tags.get("railway") == "platform" or (
        way.tags.get("public_transport") == "platform" and way.tags.get("train") == "yes")


def _ground(way: Way, surface, decks):
    mine = bridges.decks_for(way, decks)
    return bridges.DeckedSurface(surface, mine) if mine else surface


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


def _bed(line, region: Region, ground, surface) -> tuple[tuple, list]:
    """The ballast top of one clipped line, conformed to the terrain triangles, with UVs across (u) and along (v)
    the line; and its sides (a deck's slab and underside where it spans a drop)."""
    poly = line.buffer(BED_WIDTH_M / 2, cap_style="flat").intersection(
        box(region.min_e, region.min_n, region.max_e, region.max_n))
    verts, faces = streets.conform(poly, region)
    if not len(faces):
        return None, []
    pts = shapely.points(verts)
    a = shapely.line_locate_point(line, pts)
    p0 = shapely.line_interpolate_point(line, np.clip(a - 0.05, 0, line.length))
    p1 = shapely.line_interpolate_point(line, np.clip(a + 0.05, 0, line.length))
    q = shapely.line_interpolate_point(line, a)
    tx, ty = shapely.get_x(p1) - shapely.get_x(p0), shapely.get_y(p1) - shapely.get_y(p0)
    dx, dy = verts[:, 0] - shapely.get_x(q), verts[:, 1] - shapely.get_y(q)
    u = BED_WIDTH_M / 2 + np.sign(tx * dy - ty * dx) * np.hypot(dx, dy)

    def top_at(e, n):
        return np.asarray(ground.sample(e, n), dtype=float) + BED_LIFT_M

    def bottom_at(e, n, top):
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - FOOT_M, top - BED_DEPTH_M)

    z = top_at(verts[:, 0], verts[:, 1])
    lx, ly = region.to_local(verts[:, 0], verts[:, 1])
    top = (trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False), np.column_stack([u, a]))
    spans = ground is not surface  # on a deck: close it underneath
    sides = []
    for p in streets._polygons(poly):
        sides += _solid(orient(p, 1.0), region, z, verts, faces, top_at, bottom_at, False)
    if spans:
        sides += _solid(Polygon(), region, z, verts, faces, top_at, bottom_at, True)
    return top, sides


def track_meshes(lines: list[Way], region: Region, surface, decks) -> list[trimesh.Trimesh]:
    """Bed (textured "track"), its sides (ballast; concrete on a bridge) and the two rails: a bright running head
    ("rail_head", what makes a rail show from the platform or the bank) on rusty sides ("rail") down into the bed."""
    bed, heads, rails, sides = [], [], [], {"ballast": [], "render": []}
    for way in lines:
        ground = _ground(way, surface, decks)
        for line in meshes._clip_lines(way, region):
            top, walls = _bed(line, region, ground, surface)
            if top is None:
                continue
            bed.append(top)
            sides["render" if bridges.is_bridge(way) else "ballast"] += walls
            for side in (RAIL_OFFSET_M, -RAIL_OFFSET_M):
                off = line.offset_curve(side)
                for part in getattr(off, "geoms", [off]):
                    rr = meshes._ribbon(part, RAIL_WIDTH_M, BED_LIFT_M + RAIL_HEIGHT_M, region, ground)
                    if rr is not None and len(rr[0].vertices) >= 4:
                        heads.append(rr)
                        rails.append(meshes._slab(rr[0]))  # sides down through the ballast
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


def platform_outline(platforms: list[Way], lines: list[Way], region: Region, buildings: list[Way] = ()):
    """Platform areas (BNG): OSM lines widened about their centre, areas as mapped, clear of every track (also
    past its end) and of buildings (not canopies), inside the region."""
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
    area = area.intersection(box(region.min_e, region.min_n, region.max_e, region.max_n))
    return None if area.is_empty else area


@dataclass(frozen=True)
class Ramp:
    """The end of a platform line sloping down to the ground: `foot` (m AOD) at (e, n), rising `gradient` per metre
    along (te, tn), into the platform, across `half` either side of the line."""
    e: float
    n: float
    te: float
    tn: float
    foot: float
    gradient: float
    half: float

    def height(self, e, n) -> np.ndarray:
        """The ramp's surface at (e, n); +inf where it does not reach (behind its foot, or beside the platform)."""
        de, dn = np.asarray(e, dtype=float) - self.e, np.asarray(n, dtype=float) - self.n
        s = de * self.te + dn * self.tn
        across = np.abs(dn * self.te - de * self.tn)
        z = self.foot + self.gradient * np.maximum(s, 0.0)
        return np.where((s >= -0.5) & (across <= self.half + 0.5), z, np.inf)


def ramps(platforms: list[Way], lines: list[Way], ways: list[Way], region: Region, surface, decks,
          area) -> list[Ramp]:
    """A ramp at each end of each platform line that the drawn platform reaches: at RAMP_ACCESS up from the
    paving where a footway (any highway) comes within RAMP_JOIN_M of the end, else at RAMP_END down to the ground.
    None where the end is outside the region (the neighbour draws it), cut away (a building), or stands more than
    RAMP_MAX_RISE_M above its ground (a platform end over a drop keeps its wall)."""
    if area is None:
        return []
    bbox = box(region.min_e, region.min_n, region.max_e, region.max_n)
    open_lines = [w for w in platforms if not w.closed]
    merged = shapely.line_merge(shapely.union_all([w.line() for w in open_lines])) if open_lines else None
    paths = [w.line() for w in ways if "highway" in w.tags and w.tags.get("highway") != "platform" and len(w.coords) >= 2]
    out = []
    for part in ([] if merged is None else [g for g in getattr(merged, "geoms", [merged]) if g.length > 1.0]):
        for end, inward in ((0.0, 1.0), (part.length, part.length - 1.0)):
            p, q = part.interpolate(end), part.interpolate(inward)
            if not bbox.contains(p) or area.distance(p) > 0.5:
                continue
            t = np.array([q.x - p.x, q.y - p.y])
            t /= np.linalg.norm(t)
            ground = float(surface.sample(p.x, p.y))
            top = float(platform_top(lines, surface, decks, np.array([p.x]), np.array([p.y]))[0])
            if top - ground > RAMP_MAX_RISE_M:
                continue
            way = min(open_lines, key=lambda w: w.line().distance(p))
            joined = any(path.distance(p) <= RAMP_JOIN_M for path in paths)
            foot = ground + (meshes.LIFT_FOOTWAY_M + RAMP_LIP_M if joined else PLATFORM_ABOVE_GROUND_M)
            out.append(Ramp(p.x, p.y, float(t[0]), float(t[1]), foot, RAMP_ACCESS if joined else RAMP_END,
                            _half_width(way, lines)))
    return out


def platform_top(lines: list[Way], surface, decks, e: np.ndarray, n: np.ndarray, ramps: list[Ramp] = ()) -> np.ndarray:
    """Platform top height at (e, n): PLATFORM_ABOVE_TRACK_M above the ground at the nearest point of the nearest
    track (its deck on a bridge), down any ramp at a platform's end, and never less than PLATFORM_ABOVE_GROUND_M
    above the ground under it; where no track is near, PLATFORM_ABOVE_TRACK_M above that ground."""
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
        z[closer] = np.asarray(_ground(way, surface, decks).sample(qe, qn), dtype=float) + PLATFORM_ABOVE_TRACK_M
        best_d[closer] = d[closer]
    for ramp in ramps:
        z = np.minimum(z, ramp.height(e, n))
    return np.maximum(z, ground + PLATFORM_ABOVE_GROUND_M)


def _tracks(lines: list[Way]) -> list:
    """The running lines as continuous lines (ways joined end to end), so the coping's texture runs on unbroken."""
    if not lines:
        return []
    merged = shapely.line_merge(shapely.union_all([w.line() for w in lines]))
    return [g for g in getattr(merged, "geoms", [merged]) if g.length > 0]


def coping_band(area, lines: list[Way]):
    """The strip of the platform within COPING_BAND_M of its track edge, beside the track (not round its end)."""
    tracks = _tracks(lines)
    if area is None or not tracks:
        return None
    zone = shapely.union_all([t.buffer(PLATFORM_EDGE_M + COPING_BAND_M, cap_style="flat") for t in tracks])
    band = area.intersection(zone)
    return None if band.is_empty else band


def _coping_uv(verts: np.ndarray, tracks: list) -> np.ndarray:
    """u: metres in from the platform edge; v: metres along the nearest track."""
    pts = shapely.points(verts)
    d = np.stack([shapely.distance(t, pts) for t in tracks])
    k = np.argmin(d, axis=0)
    along = np.stack([shapely.line_locate_point(t, pts) for t in tracks])
    u = np.clip(d[k, np.arange(len(verts))] - PLATFORM_EDGE_M, 0.0, COPING_BAND_M)
    return np.column_stack([u, along[k, np.arange(len(verts))]])


def platform_meshes(area, lines: list[Way], region: Region, surface, decks,
                    ramps: list[Ramp] = ()) -> list[trimesh.Trimesh]:
    """A tarmac top conformed to the terrain triangles with the coping strip along the track edge, brick walls
    into the ground (capped by the coping's face) and an underside, so it is solid where the ground drops away
    beneath it (the platform over the River Uck)."""
    if area is None:
        return []

    def top_at(e, n):
        return platform_top(lines, surface, decks, e, n, ramps)

    def bottom_at(e, n, top):
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - FOOT_M, top - PLATFORM_DEPTH_M)

    tracks = _tracks(lines)
    band = coping_band(area, lines)
    tops, edges, walls = [], [], []
    for poly in streets._polygons(area):
        poly = orient(Polygon(poly.exterior, poly.interiors), 1.0)  # CCW outside, CW holes
        mine = None if band is None else band.intersection(poly)
        for part, into, edge in ((poly if mine is None else poly.difference(mine), tops, False), (mine, edges, True)):
            if part is None or part.is_empty:
                continue
            verts, faces = streets.conform(part, region)
            if not len(faces):
                continue
            z = top_at(verts[:, 0], verts[:, 1])
            lx, ly = region.to_local(verts[:, 0], verts[:, 1])
            into.append((trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False),
                         _coping_uv(verts, tracks) if edge else np.column_stack([lx, ly])))
        verts, faces = streets.conform(poly, region)
        if len(faces):
            walls += _solid(poly, region, top_at(verts[:, 0], verts[:, 1]), verts, faces, top_at, bottom_at, True)
    out = [meshes._finish(trimesh.util.concatenate([m for m, _ in parts]), material,
                          uv_m=np.vstack([uv for _, uv in parts]))
           for material, parts in (("tarmac", tops), ("platform_edge", edges), ("platform_wall", walls)) if parts]
    return out


def build(ways: list[Way], region: Region, surface, dsm, beyond=None):
    """ways: warped OSM ways. Returns the meshes for rail.glb, the manifest's rail counts, and the ground they
    cover (BNG; trees keep off it)."""
    lines = [w for w in ways if is_line(w)]
    drawn = [w for w in lines if meshes._clip_lines(w, region)]
    decks = bridges.find_decks(lines, surface, dsm, lambda w: BED_WIDTH_M, region, beyond) if lines else []
    every_building = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
    platforms = [w for w in ways if is_platform(w)]
    area = platform_outline(platforms, lines, region, every_building)
    ends = ramps(platforms, lines, ways, region, surface, decks, area)
    parts = track_meshes(drawn, region, surface, decks) + platform_meshes(area, lines, region, surface, decks, ends)
    beds = [w.line().buffer(BED_WIDTH_M / 2 + 0.5, cap_style="flat") for w in drawn]
    covered = shapely.union_all(beds + ([area] if area is not None else [])) if (beds or area is not None) else None
    counts = {"rail_ways_drawn": len(drawn), "rail_bridges": len(decks),
              "platform_area_m2": round(float(area.area), 1) if area is not None else 0.0,
              "platform_ramps": {"access": sum(r.gradient == RAMP_ACCESS for r in ends),
                                 "end": sum(r.gradient == RAMP_END for r in ends)}}
    return parts, counts, covered
