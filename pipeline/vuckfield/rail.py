"""Railways (#10): the track bed and rails of each running line, and the platforms beside them (D34).

OSM maps a line as its centreline (railway=rail, light_rail, narrow_gauge, preserved; abandoned, disused and
razed lines are history and are not drawn) and a platform as a line along the track or as an area
(railway=platform). The bed is a ballast strip with sleepers in its texture, triangulated inside the terrain's own
triangles (like streets, D23) so the ground never shows through, BED_LIFT_M above it and riding bridge decks where
the LIDAR ground drops away (bridges.py: the Uckfield line crosses the River Uck twice at the station). Two rails
stand on it at standard gauge.

A platform line is the platform's centre line: its near edge is PLATFORM_EDGE_M from the track, and it is as wide
again on the other side (a mapped area is taken as it is). It stops at buildings (Uckfield's runs into the station
building) but not canopies. Its top is PLATFORM_ABOVE_TRACK_M above the ground at the nearest point of the track,
and never below the ground under it. The DTM has no platforms in it (filtered out as non-ground); Uckfield's
last-return DSM puts the platform 1.05-1.10 m above the DTM at the track, which sets that height. Everything is
clipped to the region, like roads; walls go into the ground, or a fixed depth where the ground drops away, and an
underside closes what spans a drop.
"""
from __future__ import annotations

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
BED_LIFT_M = 0.10         # drawn ballast top above the DTM (which already holds the ballast)
BED_DEPTH_M = meshes.DECK_THICKNESS_M  # a bed spanning a drop is a deck this thick
RAIL_OFFSET_M = 0.7525    # rail centre from the track centre: half of 1435 mm gauge + half a 70 mm rail head
RAIL_WIDTH_M = 0.07
RAIL_HEIGHT_M = 0.16      # rail head above the ballast top
PLATFORM_WIDTH_M = 5.0    # a platform line with no track near
PLATFORM_MIN_HALF_M = 1.0
PLATFORM_EDGE_M = 1.45    # track centreline to platform edge (730 mm from the running edge of the rail)
PLATFORM_ABOVE_TRACK_M = 1.07  # platform top above the DTM at the track, as Uckfield's DSM shows it
PLATFORM_ABOVE_GROUND_M = 0.05  # and at least this above the ground under it
PLATFORM_DEPTH_M = 2.0    # walls run at most this far below the top where the ground drops away (over the river)
FOOT_M = 0.3              # walls run this far below the ground
OPEN_BUILDINGS = {"roof", "canopy", "carport"}  # platforms run on under these
NEAR_TRACK_M = 15.0       # a platform further than this from any drawn track sits on its own ground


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
    """Bed (textured "track"), its sides (ballast; concrete on a bridge) and the two rails."""
    bed, rails, sides = [], [], {"ballast": [], "render": []}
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
                        rails += [rr, meshes._slab(rr[0])]  # sides down through the ballast
    out = []
    for material, parts in (("track", bed), *sides.items(), ("rail", rails)):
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


def platform_top(lines: list[Way], surface, decks, e: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Platform top height at (e, n): PLATFORM_ABOVE_TRACK_M above the ground at the nearest point of the nearest
    track (its deck on a bridge), never less than PLATFORM_ABOVE_GROUND_M above the ground under it; where no
    track is near, PLATFORM_ABOVE_TRACK_M above that ground."""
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
    return np.maximum(z, ground + PLATFORM_ABOVE_GROUND_M)


def platform_meshes(area, lines: list[Way], region: Region, surface, decks) -> list[trimesh.Trimesh]:
    """A paved top conformed to the terrain triangles, walls into the ground and an underside, so it is solid
    where the ground drops away beneath it (the platform over the River Uck)."""
    if area is None:
        return []

    def top_at(e, n):
        return platform_top(lines, surface, decks, e, n)

    def bottom_at(e, n, top):
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - FOOT_M, top - PLATFORM_DEPTH_M)

    tops, walls = [], []
    for poly in streets._polygons(area):
        poly = orient(Polygon(poly.exterior, poly.interiors), 1.0)  # CCW outside, CW holes
        verts, faces = streets.conform(poly, region)
        if not len(faces):
            continue
        z = top_at(verts[:, 0], verts[:, 1])
        lx, ly = region.to_local(verts[:, 0], verts[:, 1])
        tops.append((trimesh.Trimesh(np.column_stack([lx, ly, z]), faces, process=False), np.column_stack([lx, ly])))
        walls += _solid(poly, region, z, verts, faces, top_at, bottom_at, True)
    if not tops:
        return []
    return [meshes._finish(trimesh.util.concatenate([m for m, _ in tops]), "paving",
                           uv_m=np.vstack([uv for _, uv in tops])),
            meshes._finish(trimesh.util.concatenate([m for m, _ in walls]), "render",
                           uv_m=np.vstack([uv for _, uv in walls]))]


def build(ways: list[Way], region: Region, surface, dsm, beyond=None):
    """ways: warped OSM ways. Returns the meshes for rail.glb, the manifest's rail counts, and the ground they
    cover (BNG; trees keep off it)."""
    lines = [w for w in ways if is_line(w)]
    drawn = [w for w in lines if meshes._clip_lines(w, region)]
    decks = bridges.find_decks(lines, surface, dsm, lambda w: BED_WIDTH_M, region, beyond) if lines else []
    every_building = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
    area = platform_outline([w for w in ways if is_platform(w)], lines, region, every_building)
    parts = track_meshes(drawn, region, surface, decks) + platform_meshes(area, lines, region, surface, decks)
    beds = [w.line().buffer(BED_WIDTH_M / 2 + 0.5, cap_style="flat") for w in drawn]
    covered = shapely.union_all(beds + ([area] if area is not None else [])) if (beds or area is not None) else None
    counts = {"rail_ways_drawn": len(drawn), "rail_bridges": len(decks),
              "platform_area_m2": round(float(area.area), 1) if area is not None else 0.0}
    return parts, counts, covered
