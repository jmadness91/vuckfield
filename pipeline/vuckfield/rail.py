"""Railways (#10): the track bed and rails of each running line, and the platforms beside them.

OSM maps a line as its centreline (railway=rail, light_rail, narrow_gauge, preserved; abandoned, disused and
razed lines are history and are not drawn) and a platform as a line along the track or as an area
(railway=platform). The bed is a ballast ribbon with sleepers in its texture, draped on the terrain like a road
(the DTM is the formation the ballast lies on) with sides into the ground, riding bridge decks where the LIDAR
ground drops away (bridges.py: the Uckfield line crosses the River Uck at the station). Two rails stand on it at
standard gauge. A platform is the OSM line widened to PLATFORM_WIDTH_M (or the mapped area), kept
PLATFORM_EDGE_M clear of every track centreline and stopping at buildings (Uckfield's runs into the station
building), its top PLATFORM_ABOVE_TRACK_M above the ground at the nearest
point of the track, with walls into the ground. The DTM has no platforms in it (filtered out as non-ground); the
last-return DSM puts Uckfield's 1.05-1.10 m above the DTM at the track, which sets that height. Everything is
clipped to the region, like roads.
"""
from __future__ import annotations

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
BED_LIFT_M = 0.10         # drawn ballast top above the DTM (which already holds the ballast)
RAIL_OFFSET_M = 0.7525    # rail centre from the track centre: half of 1435 mm gauge + half a 70 mm rail head
RAIL_WIDTH_M = 0.07
RAIL_HEIGHT_M = 0.16      # rail head above the ballast top
PLATFORM_WIDTH_M = 5.0
PLATFORM_EDGE_M = 1.45    # track centreline to platform edge (730 mm from the running edge of the rail)
PLATFORM_ABOVE_TRACK_M = 1.07  # platform top above the DTM at the track: Uckfield's DSM (UK standard: 915 mm
                              # above the rail head)
PLATFORM_FOOT_M = 0.3     # walls run this far below the ground...
PLATFORM_DEPTH_M = 2.0    # ...or at most this far below the top, where the ground drops away (over the river)
OPEN_BUILDINGS = {"roof", "canopy", "carport"}  # platforms run on under these
NEAR_TRACK_M = 15.0       # a platform further than this from any drawn track sits on its own ground
STEP_M = 2.0


def is_line(way: Way) -> bool:
    return way.tags.get("railway") in LINE_CLASSES and not way.closed


def is_platform(way: Way) -> bool:
    return way.tags.get("railway") == "platform" or (
        way.tags.get("public_transport") == "platform" and way.tags.get("train") == "yes")


def _ground(way: Way, surface, decks):
    mine = bridges.decks_for(way, decks)
    return bridges.DeckedSurface(surface, mine) if mine else surface


def track_meshes(lines: list[Way], region: Region, surface, decks) -> list[trimesh.Trimesh]:
    """Bed (textured "track", sides into the ground or a deck slab on bridges) and the two rails."""
    bed, rails, sides = [], [], {"ballast": [], "render": []}
    for way in lines:
        ground = _ground(way, surface, decks)
        for line in meshes._clip_lines(way, region):
            r = meshes._ribbon(line, BED_WIDTH_M, BED_LIFT_M, region, ground)
            if r is None:
                continue
            bed.append(r)
            if len(r[0].vertices) >= 4:  # shoulders into the ground; a deck's concrete slab on a bridge
                sides["render" if bridges.is_bridge(way) else "ballast"].append(meshes._slab(r[0]))
            for side in (RAIL_OFFSET_M, -RAIL_OFFSET_M):
                off = line.offset_curve(side)
                for part in getattr(off, "geoms", [off]):
                    rr = meshes._ribbon(part, RAIL_WIDTH_M, BED_LIFT_M + RAIL_HEIGHT_M, region, ground)
                    if rr is not None and len(rr[0].vertices) >= 4:
                        rails += [rr, meshes._slab(rr[0])]  # sides down through the ballast
    out = []
    if bed:
        out.append(meshes._finish(trimesh.util.concatenate([m for m, _ in bed]), "track",
                                  uv_m=np.vstack([uv for _, uv in bed])))
    for material, parts in sides.items():
        if parts:
            out.append(meshes._finish(trimesh.util.concatenate([m for m, _ in parts]), material,
                                      uv_m=np.vstack([uv for _, uv in parts])))
    if rails:
        out.append(meshes._finish(trimesh.util.concatenate([m for m, _ in rails]), "rail",
                                  uv_m=np.vstack([uv for _, uv in rails])))
    return out


def platform_outline(platforms: list[Way], lines: list[Way], region: Region, buildings: list[Way] = ()):
    """Platform areas (BNG): OSM lines widened, areas as mapped, clear of every track and building (but not of
    canopies), inside the region."""
    shapes = [w.polygon() if w.closed and len(w.coords) >= 4 else w.line().buffer(PLATFORM_WIDTH_M / 2, cap_style="flat")
              for w in platforms]
    shapes = [s for s in shapes if s.is_valid and not s.is_empty]
    if not shapes:
        return None
    area = shapely.union_all(shapes)
    if lines:
        area = area.difference(shapely.union_all([w.line() for w in lines]).buffer(PLATFORM_EDGE_M, cap_style="flat"))
    walls = [w.polygon() for w in buildings if w.tags.get("building") not in OPEN_BUILDINGS]
    walls = [b for b in walls if b.is_valid and b.intersects(area)]
    if walls:
        area = area.difference(shapely.union_all(walls))
    area = area.intersection(box(region.min_e, region.min_n, region.max_e, region.max_n))
    return None if area.is_empty else area


def platform_top(lines: list[Way], surface, decks, e: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Platform top height at (e, n): PLATFORM_ABOVE_TRACK_M above the ground at the nearest point of the nearest
    track (its deck on a bridge); where no track is near, above the ground itself."""
    e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    pts = shapely.points(e, n)
    best_d = np.full(len(e), np.inf)
    z = np.asarray(surface.sample(e, n), dtype=float) + PLATFORM_ABOVE_TRACK_M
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
    return z


def platform_meshes(area, lines: list[Way], region: Region, surface, decks) -> list[trimesh.Trimesh]:
    """A paved top over the area, walls from its edge into the ground and an underside, so it is solid where the
    ground drops away beneath it (the platform over the River Uck)."""
    if area is None:
        return []
    tops, walls = [], []

    def bottom(e, n, top):
        return np.maximum(np.asarray(surface.sample(e, n), dtype=float) - PLATFORM_FOOT_M, top - PLATFORM_DEPTH_M)

    for poly in streets._polygons(area):
        poly = orient(Polygon(poly.exterior, poly.interiors).segmentize(STEP_M), 1.0)  # CCW outside, CW holes
        verts, faces = streets._earcut(poly)
        z = platform_top(lines, surface, decks, verts[:, 0], verts[:, 1])
        lx, ly = region.to_local(verts[:, 0], verts[:, 1])
        for zz, facing in ((z, 1.0), (bottom(verts[:, 0], verts[:, 1], z), -1.0)):
            m = trimesh.Trimesh(np.column_stack([lx, ly, zz]), faces.copy(), process=False)
            wrong = m.face_normals[:, 2] * facing < 0
            m.faces[wrong] = m.faces[wrong][:, ::-1]
            (tops if facing > 0 else walls).append((m, np.column_stack([lx, ly])))
        for ring in [poly.exterior, *poly.interiors]:
            c = np.asarray(ring.coords)
            zt = platform_top(lines, surface, decks, c[:, 0], c[:, 1])
            rx, ry = region.to_local(c[:, 0], c[:, 1])
            d = np.diff(c, axis=0)
            outward = np.column_stack([d[:, 1], -d[:, 0], np.zeros(len(d))])  # right of travel: out of the solid
            outward /= np.maximum(np.linalg.norm(outward, axis=1), 1e-9)[:, None]
            walls.append(meshes._strip(np.column_stack([rx, ry, zt]),
                                       np.column_stack([rx, ry, bottom(c[:, 0], c[:, 1], zt)]), outward))
    return [meshes._finish(trimesh.util.concatenate([m for m, _ in tops]), "paving",
                           uv_m=np.vstack([uv for _, uv in tops])),
            meshes._finish(trimesh.util.concatenate([m for m, _ in walls]), "render",
                           uv_m=np.vstack([uv for _, uv in walls]))]


def build(ways: list[Way], region: Region, surface, dsm) -> tuple[list[trimesh.Trimesh], dict]:
    """ways: warped OSM ways. Returns the meshes for rail.glb and the manifest's rail counts."""
    lines = [w for w in ways if is_line(w)]
    drawn = [w for w in lines if meshes._clip_lines(w, region)]
    decks = bridges.find_decks(lines, surface, dsm, lambda w: BED_WIDTH_M, region) if lines else []
    every_building = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
    area = platform_outline([w for w in ways if is_platform(w)], lines, region, every_building)
    parts = track_meshes(drawn, region, surface, decks) + platform_meshes(area, lines, region, surface, decks)
    counts = {"rail_ways_drawn": len(drawn), "rail_bridges": len(decks),
              "platform_area_m2": round(float(area.area), 1) if area is not None else 0.0}
    return parts, counts
