"""Geometry generation. Everything is built z-up in local metres
(x east, y north, z = height above Ordnance Datum) and converted to glTF's
y-up convention only at export time.
"""
from __future__ import annotations

import re

import numpy as np
import shapely
import shapely.ops
import trimesh
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.geometry.polygon import orient

from . import aerial, bridges, roofs, textures
from .osm import Way
from .region import Region
from .terrain import Terrain

# Road half-widths in metres by OSM highway class. Unknown classes are skipped.
ROAD_WIDTH_M = {
    "trunk": 8.0, "primary": 7.5, "secondary": 7.0, "tertiary": 6.5,
    "unclassified": 5.5, "residential": 5.5, "living_street": 5.0,
    "service": 3.5, "track": 3.0,
    "footway": 1.8, "path": 1.5, "cycleway": 2.0, "pedestrian": 3.0,
    "bridleway": 1.8, "steps": 1.5,
}
FOOTWAY_CLASSES = {"footway", "path", "cycleway", "pedestrian", "bridleway", "steps"}
# Street surfaces lie on the terrain's own triangles (streets.py), so a small lift clears it; pavements and
# paths sit a kerb higher than the carriageway. Ribbons over bridge decks use the same lifts.
LIFT_ROAD_M = 0.03
LIFT_FOOTWAY_M = 0.15
RIBBON_STEP_M = 2.0
BUILDING_SINK_M = 0.5


# Untextured materials. Landmarks stay a flat, unmistakable red (region acceptance criterion).
COLOURS = {
    "landmark": (0.75, 0.18, 0.12, 1.0),
    "water": (0.03, 0.07, 0.08, 1.0),  # dark: water shows the sky it reflects, not its own colour
}
ROUGHNESS = {"water": 0.03}
ROAD_MATERIAL = {"road": "tarmac", "footway": "paving", "structure": "paving"}
DECK_THICKNESS_M = 0.8

# z-up local -> glTF y-up. A proper rotation (det +1), so winding is preserved
# and the map is not mirrored: glTF x = east, y = up, z = south.
Z_UP_TO_Y_UP = np.array([
    [1, 0, 0, 0],
    [0, 0, 1, 0],
    [0, -1, 0, 0],
    [0, 0, 0, 1],
], dtype=np.float64)


def _material(name: str) -> trimesh.visual.material.PBRMaterial:
    if name in textures.ALPHA:  # foliage cards: cut out by the texture's alpha, lit on both sides
        return trimesh.visual.material.PBRMaterial(
            name=f"M_{name}", baseColorTexture=textures.image(name), baseColorFactor=(255, 255, 255, 255),
            metallicFactor=0.0, roughnessFactor=textures.SPECS[name].roughness,
            alphaMode="MASK", alphaCutoff=0.5, doubleSided=True)
    if name in textures.SPECS:
        return trimesh.visual.material.PBRMaterial(
            name=f"M_{name}", baseColorTexture=textures.image(name), baseColorFactor=(255, 255, 255, 255),
            metallicFactor=0.0, roughnessFactor=textures.SPECS[name].roughness)
    return trimesh.visual.material.PBRMaterial(
        name=f"M_{name}", baseColorFactor=COLOURS[name], metallicFactor=0.0,
        roughnessFactor=ROUGHNESS.get(name, 0.9))


def _tile(material: str) -> float:
    """Metres per texture repeat; UVs are written as metres / tile."""
    return textures.SPECS[material].tile_m if material in textures.SPECS else 1.0


def _finish(mesh: trimesh.Trimesh, material: str, uv_m: np.ndarray | None = None) -> trimesh.Trimesh:
    """uv_m: texture coordinates in metres (scaled here to the material's tile size)."""
    uv = None if uv_m is None else uv_m / _tile(material)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=_material(material))
    mesh.apply_transform(Z_UP_TO_Y_UP)
    return mesh


# --- terrain -----------------------------------------------------------------

class TerrainSurface:
    """The terrain mesh's exact surface: heights on the region grid, interpolated on the same two
    triangles per cell that the mesh uses. Roads and buildings sample this, not the raw 1 m DTM,
    so nothing dips below the triangles that are actually drawn."""

    def __init__(self, region: Region, terrain: Terrain):
        s = region.mesh_spacing_m
        self.es = np.arange(region.min_e, region.max_e + s / 2, s)
        self.ns = np.arange(region.min_n, region.max_n + s / 2, s)
        self.E, self.N = np.meshgrid(self.es, self.ns)  # rows run south -> north
        self.Z = terrain.sample(self.E, self.N)
        self.spacing = s

    def sample(self, e, n):
        e = np.asarray(e, dtype=np.float64)
        n = np.asarray(n, dtype=np.float64)
        rows, cols = self.Z.shape
        fx = np.clip((e - self.es[0]) / self.spacing, 0, cols - 1.000001)
        fy = np.clip((n - self.ns[0]) / self.spacing, 0, rows - 1.000001)
        j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
        fx, fy = fx - j, fy - i
        za, zb = self.Z[i, j], self.Z[i, j + 1]          # south-west, south-east
        zc, zd = self.Z[i + 1, j], self.Z[i + 1, j + 1]  # north-west, north-east
        # Cells are split on the SW-NE diagonal: triangle (a, b, d) where fx >= fy, else (a, d, c).
        lower = za + fx * (zb - za) + fy * (zd - zb)
        upper = za + fy * (zc - za) + fx * (zd - zc)
        return np.where(fx >= fy, lower, upper)


def terrain_mesh(region: Region, surface: TerrainSurface) -> trimesh.Trimesh:
    x, y = region.to_local(surface.E, surface.N)
    verts = np.column_stack([x.ravel(), y.ravel(), surface.Z.ravel()])
    rows, cols = surface.E.shape
    idx = np.arange(rows * cols).reshape(rows, cols)
    a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
    c, d = idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    # Counter-clockwise seen from above (+z) so normals face up. Must match TerrainSurface.sample.
    faces = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])
    return _finish(trimesh.Trimesh(verts, faces, process=False), "grass", uv_m=verts[:, :2])


# --- roads -------------------------------------------------------------------

def road_width(way: Way) -> float | None:
    w = way.tags.get("width")
    if w:
        m = re.match(r"^\s*([\d.]+)", w)
        if m:
            return float(m.group(1))
    return ROAD_WIDTH_M.get(way.tags.get("highway", ""))


def _ribbon(line: LineString, width: float, lift: float, region: Region,
            terrain: Terrain | TerrainSurface) -> tuple[trimesh.Trimesh, np.ndarray] | None:
    """A strip draped on the terrain, with UVs in metres: u across, v along the centreline."""
    line = line.segmentize(RIBBON_STEP_M)
    pts = np.asarray(line.coords)[:, :2]
    # Drop consecutive duplicates, which would give zero-length tangents.
    keep = np.r_[True, np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-6]
    pts = pts[keep]
    if len(pts) < 2:
        return None
    seg = np.diff(pts, axis=0)
    seg /= np.linalg.norm(seg, axis=1)[:, None]
    tangent = np.vstack([seg[:1], seg[:-1] + seg[1:], seg[-1:]])
    norms = np.linalg.norm(tangent, axis=1)
    tangent[norms < 1e-9] = np.vstack([seg[:1], seg])[norms < 1e-9]  # hairpin fallback
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    left = np.column_stack([-tangent[:, 1], tangent[:, 0]])
    half = width / 2.0
    edges = [pts + left * half, pts - left * half]
    verts = []
    for edge in edges:
        z = terrain.sample(edge[:, 0], edge[:, 1]) + lift
        lx, ly = region.to_local(edge[:, 0], edge[:, 1])
        verts.append(np.column_stack([lx, ly, z]))
    L, R = verts
    k = len(pts)
    v = np.vstack([L, R])
    i = np.arange(k - 1)
    # L[i], R[i], R[i+1] / L[i], R[i+1], L[i+1]: CCW from above for a left-pointing L edge.
    faces = np.vstack([
        np.column_stack([i, k + i, k + i + 1]),
        np.column_stack([i, k + i + 1, i + 1]),
    ])
    along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    uv = np.vstack([np.column_stack([np.zeros(k), along]), np.column_stack([np.full(k, width), along])])
    return trimesh.Trimesh(v, faces, process=False), uv


REACH_BEYOND_M = 60.0  # the DTM is fetched 64 m past the region (sources.DTM_MARGIN_M)


class GroundBeyond:
    """The drawn surface inside the region and the raw DTM up to REACH_BEYOND_M past its edge, where the drawn
    surface only repeats its edge: for fits that look past the edge (a river's level, a bridge's abutments), so
    neighbours read the same LIDAR near their seam."""

    def __init__(self, region: Region, surface: TerrainSurface, terrain: Terrain, reach: float = REACH_BEYOND_M):
        self.region, self.surface, self.terrain, self.reach = region, surface, terrain, reach

    def covers(self, e, n):
        r, m = self.region, self.reach
        return (np.asarray(e) >= r.min_e - m) & (np.asarray(e) <= r.max_e + m) & \
            (np.asarray(n) >= r.min_n - m) & (np.asarray(n) <= r.max_n + m)

    def extent(self):
        r, m = self.region, self.reach
        return box(r.min_e - m, r.min_n - m, r.max_e + m, r.max_n + m)

    def sample(self, e, n):
        e, n = np.asarray(e, dtype=np.float64), np.asarray(n, dtype=np.float64)
        r = self.region
        inside = (e >= r.min_e) & (e <= r.max_e) & (n >= r.min_n) & (n <= r.max_n)
        return np.where(inside, self.surface.sample(e, n), self.terrain.sample(e, n))


def _clip_lines(way: Way, region: Region) -> list[LineString]:
    clipped = way.line().intersection(box(region.min_e, region.min_n, region.max_e, region.max_n))
    if isinstance(clipped, LineString):
        return [] if clipped.is_empty else [clipped]
    if isinstance(clipped, MultiLineString):
        return list(clipped.geoms)
    return [g for g in getattr(clipped, "geoms", []) if isinstance(g, LineString)]


def _strip(a: np.ndarray, b: np.ndarray, outward: np.ndarray) -> tuple[trimesh.Trimesh, np.ndarray]:
    """Quads between two k-point polylines, own vertices, UVs in metres; faces turned to `outward`
    (one vector, or one per quad)."""
    k = len(a)
    i = np.arange(k - 1)
    faces = np.vstack([np.column_stack([i, k + i, k + i + 1]), np.column_stack([i, k + i + 1, i + 1])])
    mesh = trimesh.Trimesh(np.vstack([a, b]), faces, process=False)
    want = np.broadcast_to(outward, (k - 1, 3))
    flip = np.einsum("ij,ij->i", mesh.face_normals, np.vstack([want, want])) < 0
    mesh.faces[flip] = mesh.faces[flip][:, ::-1]
    along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(a, axis=0), axis=1))]
    across = np.linalg.norm(b - a, axis=1)
    uv = np.vstack([np.column_stack([along, np.zeros(k)]), np.column_stack([along, across])])
    return mesh, uv


def _slab(top: trimesh.Trimesh) -> tuple[trimesh.Trimesh, np.ndarray]:
    """Underside, sides and end caps below a bridge's road ribbon, so it is solid from any angle."""
    k = len(top.vertices) // 2
    L, R = top.vertices[:k] - [0, 0, 0.02], top.vertices[k:] - [0, 0, 0.02]  # just under the road surface
    Lb, Rb = L - [0, 0, DECK_THICKNESS_M], R - [0, 0, DECK_THICKNESS_M]
    left = np.c_[(L - R)[:, :2], np.zeros(k)]
    left /= np.linalg.norm(left, axis=1)[:, None]
    fwd = np.c_[np.diff(L[:, :2], axis=0), np.zeros(k - 1)]
    pieces = [
        _strip(Lb, Rb, np.array([0.0, 0.0, -1.0])),        # underside
        _strip(L, Lb, left[:-1]),                          # left side
        _strip(R, Rb, -left[:-1]),                         # right side
        _strip(np.array([L[0], Lb[0]]), np.array([R[0], Rb[0]]), -fwd[0]),     # start cap
        _strip(np.array([L[-1], Lb[-1]]), np.array([R[-1], Rb[-1]]), fwd[-1]),  # end cap
    ]
    return trimesh.util.concatenate([m for m, _ in pieces]), np.vstack([uv for _, uv in pieces])


def road_meshes(ways: list[Way], region: Region, terrain: Terrain | TerrainSurface, material: str | None = None,
                decks: list | tuple = ()) -> list[trimesh.Trimesh]:
    """Ribbons, one per way: what draws a bridge deck's span (streets.street_meshes). decks: bridges.Deck
    list; each way rides over the decks of its own road (bridges.py)."""
    parts: dict[str, list[tuple[trimesh.Trimesh, np.ndarray]]] = {"road": [], "footway": [], "structure": []}
    for way in ways:
        width = road_width(way)
        if width is None:
            continue
        kind = "footway" if way.tags.get("highway") in FOOTWAY_CLASSES else "road"
        lift = LIFT_FOOTWAY_M if kind == "footway" else LIFT_ROAD_M
        mine = bridges.decks_for(way, list(decks))
        ground = bridges.DeckedSurface(terrain, mine) if mine else terrain
        for line in _clip_lines(way, region):
            r = _ribbon(line, width, lift, region, ground)
            if r is not None:
                parts[kind].append(r)
                if bridges.is_bridge(way) and len(r[0].vertices) >= 4:
                    parts["structure"].append(_slab(r[0]))
    meshes = []
    for kind, rs in parts.items():
        if rs:
            mesh = trimesh.util.concatenate([m for m, _ in rs])
            meshes.append(_finish(mesh, material or ROAD_MATERIAL[kind], uv_m=np.vstack([uv for _, uv in rs])))
    return meshes


# --- buildings ---------------------------------------------------------------

def _from_part(part: roofs.Part, material: str) -> trimesh.Trimesh:
    return _finish(trimesh.Trimesh(part.verts, part.faces, process=False), material, uv_m=part.uv)


def _pick(way: Way, salt: int, table: list[tuple[int, str]]) -> str:
    """Deterministic weighted choice per building, so rebuilds don't reshuffle the street."""
    roll = (way.id * 2654435761 + salt) % 100
    for cutoff, name in table:
        if roll < cutoff:
            return name
    return table[-1][1]


# Ridgewood estates: mostly red/brown brick, some buff brick and white render. OSM material tags win where mappers
# recorded them. Roofs the 2009 aerial photo does not reach (D35) follow its mix where it does: 42 % of the pitched
# roofs it saw are clay (red, brown), the rest slate or grey concrete tiles, so 45 % clay (owner, #34, D39).
WALL_MIX = [(60, "brick_red"), (80, "brick_buff"), (100, "render")]
ROOF_MIX = [(45, "roof_clay"), (100, "roof_slate")]


def wall_material(way: Way) -> str:
    mat = way.tags.get("building:material", "")
    colour = way.tags.get("building:colour", "")
    if mat in ("plaster", "render", "stucco") or colour in ("white", "cream"):
        return "render"
    if mat == "brick":
        return "brick_buff" if colour in ("yellow", "beige", "buff") else "brick_red"
    return _pick(way, 0, WALL_MIX)


def roof_choice(way: Way, roof: roofs.Roof, seen: aerial.Seen | None = None) -> tuple[str, str]:
    """(material, where it came from) for a building's roof: a flat roof is felt; an OSM roof:material that fixes
    the colour wins (mapped now); then the colour in the 2009 aerial photo (`seen`, D35; it also colours a plain
    "tiles" tag); else the tag's clay, else a weighted pick per building."""
    mat = way.tags.get("roof:material", "")
    if roof.shape == "flat":
        return "roof_felt", "flat"
    if mat in ("slate", "concrete"):
        return "roof_slate", "tags"
    if mat == "clay":
        return "roof_clay", "tags"
    if seen is not None:
        return seen.material, "photo"
    if mat in ("roof_tiles", "tile"):
        return "roof_clay", "tags"
    return _pick(way, 7, ROOF_MIX), "default"


def roof_material(way: Way, roof: roofs.Roof, seen: aerial.Seen | None = None) -> str:
    return roof_choice(way, roof, seen)[0]


NO_WINDOWS = {"garage", "garages", "shed", "industrial", "warehouse", "roof", "carport", "hut", "greenhouse",
              "service", "transformer_tower", "storage_tank", "barn", "farm_auxiliary", "stable", "bunker",
              "ruins", "container", "silo", "toilets"}
SHOP_BUILDINGS = {"retail", "commercial", "supermarket", "kiosk", "shop"}
SHOP_MIX = [(25, "shopfront_0"), (50, "shopfront_1"), (75, "shopfront_2"), (100, "shopfront_3")]
DOOR_MIX = [(40, "0"), (60, "1"), (80, "2"), (100, "3")]  # textures.DOORS: white uPVC is the commonest
FRONT_REACH_M = 25.0   # a wall faces the street if a street or path lies this close straight in front of it
SHOP_REACH_M = 15.0
DOOR_AT = (0.5, 0.25, 0.75)  # where along the front wall the door goes, varied by building


def _facing(p0: np.ndarray, p1: np.ndarray, street, reach: float) -> np.ndarray:
    """Distance to the street straight out from each wall's middle (walls p0 -> p1 of a counter-clockwise
    ring, so outward is to the right), inf where none lies within `reach`."""
    d = p1 - p0
    length = np.hypot(d[:, 0], d[:, 1])
    out = np.full(len(d), np.inf)
    ok = length > 1e-9
    if not ok.any():
        return out
    normal = np.column_stack([d[ok, 1], -d[ok, 0]]) / length[ok, None]
    mid = (p0[ok] + p1[ok]) / 2
    rays = shapely.linestrings(np.stack([mid + normal * 0.05, mid + normal * reach], axis=1))
    hit = shapely.intersects(rays, street)
    dist = np.full(len(mid), np.inf)
    if hit.any():
        dist[hit] = shapely.distance(shapely.points(mid[hit]), shapely.intersection(rays[hit], street))
    out[ok] = dist
    return out


def front_door(way: Way, roads, street=None, public=None) -> tuple[float, float] | None:
    """Where the front door goes (BNG), on the front wall: the one with the nearest public road straight in front
    of it; failing that any road (a service lane), then the nearest street or path; failing that (nothing within
    FRONT_REACH_M), the wall turned most towards the nearest road. Ties go to the longer wall. None only if there
    is no street at all."""
    ring = np.asarray(orient(way.polygon(), 1.0).exterior.coords)
    p0, p1 = ring[:-1], ring[1:]
    length = np.hypot(*(p1 - p0).T)
    long = length >= roofs.FACADE_MIN_M
    if not long.any():
        return None
    i = None
    for target in (public, roads, street):
        if target is None or target.is_empty:
            continue
        dist = _facing(p0, p1, target, FRONT_REACH_M)
        dist[~long] = np.inf
        if np.isfinite(dist).any():
            i = int(np.lexsort((-length, np.round(dist, 1)))[0])
            break
    if i is None:
        target = next((g for g in (public, roads, street) if g is not None and not g.is_empty), None)
        if target is None:
            return None
        aim = np.asarray(shapely.ops.nearest_points(target, way.polygon().centroid)[0].coords[0])
        mid = (p0 + p1) / 2
        normal = np.column_stack([(p1 - p0)[:, 1], -(p1 - p0)[:, 0]]) / np.maximum(length, 1e-9)[:, None]
        towards = aim - mid
        score = np.einsum("ij,ij->i", normal, towards / np.maximum(np.linalg.norm(towards, axis=1), 1e-9)[:, None])
        score[~long] = -np.inf
        i = int(np.argmax(score))
    t = DOOR_AT[way.id % len(DOOR_AT)]
    return float(p0[i, 0] + (p1[i, 0] - p0[i, 0]) * t), float(p0[i, 1] + (p1[i, 1] - p0[i, 1]) * t)


def has_windows(way: Way) -> bool:
    return way.tags.get("building", "yes") not in NO_WINDOWS


def is_shop(way: Way, shops: frozenset[int] = frozenset()) -> bool:
    """Tagged as one, or a shop/cafe/pub/bank point lies inside it (`shops`, from build)."""
    return way.id in shops or "shop" in way.tags or way.tags.get("building") in SHOP_BUILDINGS


def building_roof(way: Way, surface: TerrainSurface, fitted: dict[int, roofs.Roof]) -> roofs.Roof:
    if way.id in fitted:
        return fitted[way.id]
    ring = np.asarray(way.polygon().exterior.coords)
    return roofs.default_roof(way, float(np.median(surface.sample(ring[:, 0], ring[:, 1]))))


def building_meshes(ways: list[Way], region: Region, surface: TerrainSurface,
                    fitted: dict[int, roofs.Roof] | None = None,
                    override: str | None = None, shops: frozenset[int] = frozenset(),
                    street=None, roads=None, public=None, stats: dict | None = None,
                    seen: dict[int, aerial.Seen] | None = None) -> list[trimesh.Trimesh]:
    """One mesh per material (walls incl. floors, roofs). `fitted` holds LIDAR roofs by way id;
    buildings without one get tag/default heights. `override` forces one material for walls and
    roof (landmarks: the whole building stays highlighted). street: the street and path surfaces, roads: the
    carriageways (BNG, not cut to the region, so a road across a seam still counts): a house gets its front door
    on its front wall (front_door), a shop its shopfronts only on walls facing a street, and both count their
    storeys from the ground at the front (#0026). stats: gets "front_doors", the doors drawn. seen: roofs seen in
    the aerial photo by way id (roof_choice)."""
    fitted, seen = fitted or {}, seen or {}
    groups: dict[str, list[roofs.Part]] = {}
    if street is not None and not street.is_empty:
        shapely.prepare(street)
    else:
        street = None
    if roads is not None and not roads.is_empty:
        shapely.prepare(roads)
    else:
        roads = None
    if public is not None and not public.is_empty:
        shapely.prepare(public)
    else:
        public = None
    ox, oy = region.origin_e, region.origin_n

    def street_wall(p0, p1):  # local metres -> faces a street?
        a, b = np.array([[p0[0] + ox, p0[1] + oy]]), np.array([[p1[0] + ox, p1[1] + oy]])
        return bool(np.isfinite(_facing(a, b, street, SHOP_REACH_M)[0]))

    for way in ways:
        ring = np.asarray(way.polygon().exterior.coords)
        lowest = float(surface.sample(ring[:, 0], ring[:, 1]).min())
        base = lowest - BUILDING_SINK_M
        roof = building_roof(way, surface, fitted)
        facade = override is None and has_windows(way)
        shop = facade and is_shop(way, shops)
        front = (front_door(way, roads, street, public) if (facade and (street is not None or roads is not None))
                 else None)
        door = None if shop else front
        # The ground floor is at the street, not at the lowest corner: on a slope the front door would be buried.
        floor_z = max(lowest, float(surface.sample(*front))) if front else lowest
        g = roofs.building_part_groups(way.polygon(), roof, base, (region.origin_e, region.origin_n),
                                       floor_z=floor_z, facade=facade,
                                       shop_band=textures.SHOP_BAND_M if shop else None,
                                       street_wall=street_wall if street is not None else None, door=door)
        wall = override or wall_material(way)
        groups.setdefault(wall, []).append(g["plain"])
        if facade:
            groups.setdefault(f"facade_{wall}", []).append(g["facade"])
            groups.setdefault(_pick(way, 13, SHOP_MIX), []).append(g["shopfront"])
            groups.setdefault(f"door_{wall}_{_pick(way, 17, DOOR_MIX)}", []).append(g["door"])
            if stats is not None and len(g["door"].faces):
                stats["front_doors"] = stats.get("front_doors", 0) + 1
        groups.setdefault(override or roof_material(way, roof, seen.get(way.id)), []).append(g["roof"])
        groups.setdefault(override or "roof_felt", []).append(g["roof_flat"])  # flat parts of any roof: felt
    out = []
    for material in sorted(groups):
        joined = roofs.Part.join(groups[material])
        if len(joined.faces):
            out.append(_from_part(joined, material))
    return out
