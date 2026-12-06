"""Geometry generation. Everything is built z-up in local metres
(x east, y north, z = height above Ordnance Datum) and converted to glTF's
y-up convention only at export time.
"""
from __future__ import annotations

import re

import numpy as np
import trimesh
from shapely.geometry import LineString, MultiLineString, Polygon, box

from . import bridges, roofs, textures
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
# Small lifts above terrain; distinct per layer to avoid z-fighting where they overlap.
LIFT_ROAD_M = 0.15
LIFT_FOOTWAY_M = 0.10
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


def _clip_lines(way: Way, region: Region, margin: float = 0.0) -> list[LineString]:
    clipped = way.line().intersection(box(region.min_e - margin, region.min_n - margin,
                                          region.max_e + margin, region.max_n + margin))
    if isinstance(clipped, LineString):
        return [] if clipped.is_empty else [clipped]
    if isinstance(clipped, MultiLineString):
        return list(clipped.geoms)
    return [g for g in getattr(clipped, "geoms", []) if isinstance(g, LineString)]


def _clip_polygon(poly: list[np.ndarray], axis: int, bound: float, keep_above: bool) -> list[np.ndarray]:
    """Sutherland-Hodgman against one axis-aligned half-plane; points are rows of attributes (x, y, ...)."""
    out = []
    for i, cur in enumerate(poly):
        prev = poly[i - 1]
        cur_in = cur[axis] >= bound if keep_above else cur[axis] <= bound
        prev_in = prev[axis] >= bound if keep_above else prev[axis] <= bound
        if cur_in != prev_in:
            p = prev + (bound - prev[axis]) / (cur[axis] - prev[axis]) * (cur - prev)
            p[axis] = bound
            out.append(p)
        if cur_in:
            out.append(cur)
    return out


def _cut_to_region(mesh: trimesh.Trimesh, uv: np.ndarray, region: Region, ground, lift: float):
    """Only the part of a draped strip inside the region's bbox, cut exactly on its edges and draped again.
    A road crossing a seam is then drawn by each neighbour up to the same line, at the same height (D22);
    a square end through the crossing point would leave a gap or overlap wherever it crosses at a slant."""
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
    planes = ((0, x0, True), (0, x1, False), (1, y0, True), (1, y1, False))
    outside = [(v[:, a] < b) if above else (v[:, a] > b) for a, b, above in planes]
    whole = ~np.any([o[f].any(axis=1) for o in outside], axis=0)
    gone = np.any([o[f].all(axis=1) for o in outside], axis=0)
    attrs = np.column_stack([v, uv])
    rows, faces = [attrs], [f[whole]]
    count = len(attrs)
    for tri in f[~whole & ~gone]:
        poly = [attrs[i].copy() for i in tri]
        for plane in planes:
            poly = _clip_polygon(poly, *plane)
            if len(poly) < 3:
                break
        if len(poly) < 3:
            continue
        rows.append(np.array(poly))
        faces.append(np.array([[count, count + i, count + i + 1] for i in range(1, len(poly) - 1)]))
        count += len(poly)
    f2 = np.vstack(faces)
    if not len(f2):
        return None
    attrs = np.vstack(rows)
    used, f2 = np.unique(f2, return_inverse=True)
    attrs = attrs[used]
    attrs[:, 2] = ground.sample(attrs[:, 0] + region.origin_e, attrs[:, 1] + region.origin_n) + lift
    return trimesh.Trimesh(attrs[:, :3], f2.reshape(-1, 3), process=False), attrs[:, 3:5]


ROAD_REACH_M = 30.0  # roads are laid this far past the region edge, then cut exactly on it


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
    """decks: bridges.Deck list; each way rides over the decks of its own road (bridges.py)."""
    parts: dict[str, list[tuple[trimesh.Trimesh, np.ndarray]]] = {"road": [], "footway": [], "structure": []}
    for way in ways:
        width = road_width(way)
        if width is None:
            continue
        kind = "footway" if way.tags.get("highway") in FOOTWAY_CLASSES else "road"
        lift = LIFT_FOOTWAY_M if kind == "footway" else LIFT_ROAD_M
        mine = bridges.decks_for(way, list(decks))
        ground = bridges.DeckedSurface(terrain, mine) if mine else terrain
        if bridges.is_bridge(way):  # the deck's slab is built from the whole strip, so it is not cut
            for line in _clip_lines(way, region):
                r = _ribbon(line, width, lift, region, ground)
                if r is not None:
                    parts[kind].append(r)
                    if len(r[0].vertices) >= 4:
                        parts["structure"].append(_slab(r[0]))
            continue
        for line in _clip_lines(way, region, margin=ROAD_REACH_M):
            r = _ribbon(line, width, lift, region, ground)
            if r is not None and (r := _cut_to_region(*r, region, ground, lift)) is not None:
                parts[kind].append(r)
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


# Ridgewood estates: mostly red/brown brick, some buff brick and white render; clay tile roofs
# dominate, with concrete/slate grey. OSM material tags win where mappers recorded them.
WALL_MIX = [(60, "brick_red"), (80, "brick_buff"), (100, "render")]
ROOF_MIX = [(70, "roof_clay"), (100, "roof_slate")]


def wall_material(way: Way) -> str:
    mat = way.tags.get("building:material", "")
    colour = way.tags.get("building:colour", "")
    if mat in ("plaster", "render", "stucco") or colour in ("white", "cream"):
        return "render"
    if mat == "brick":
        return "brick_buff" if colour in ("yellow", "beige", "buff") else "brick_red"
    return _pick(way, 0, WALL_MIX)


def roof_material(way: Way, roof: roofs.Roof) -> str:
    mat = way.tags.get("roof:material", "")
    if roof.shape == "flat":
        return "roof_felt"
    if mat in ("slate", "concrete"):
        return "roof_slate"
    if mat in ("roof_tiles", "tile", "clay"):
        return "roof_clay"
    return _pick(way, 7, ROOF_MIX)


NO_WINDOWS = {"garage", "garages", "shed", "industrial", "warehouse", "roof", "carport", "hut", "greenhouse",
              "service", "transformer_tower", "storage_tank", "barn", "farm_auxiliary", "stable", "bunker",
              "ruins", "container", "silo", "toilets"}
SHOP_BUILDINGS = {"retail", "commercial", "supermarket", "kiosk", "shop"}
SHOP_MIX = [(25, "shopfront_0"), (50, "shopfront_1"), (75, "shopfront_2"), (100, "shopfront_3")]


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
                    override: str | None = None, shops: frozenset[int] = frozenset()) -> list[trimesh.Trimesh]:
    """One mesh per material (walls incl. floors, roofs). `fitted` holds LIDAR roofs by way id;
    buildings without one get tag/default heights. `override` forces one material for walls and
    roof (landmarks: the whole building stays highlighted)."""
    fitted = fitted or {}
    groups: dict[str, list[roofs.Part]] = {}
    for way in ways:
        ring = np.asarray(way.polygon().exterior.coords)
        base = float(surface.sample(ring[:, 0], ring[:, 1]).min()) - BUILDING_SINK_M
        roof = building_roof(way, surface, fitted)
        facade = override is None and has_windows(way)
        shop = facade and is_shop(way, shops)
        g = roofs.building_part_groups(way.polygon(), roof, base, (region.origin_e, region.origin_n),
                                       floor_z=base + BUILDING_SINK_M, facade=facade,
                                       shop_band=textures.SHOP_BAND_M if shop else None)
        wall = override or wall_material(way)
        groups.setdefault(wall, []).append(g["plain"])
        if facade:
            groups.setdefault(f"facade_{wall}", []).append(g["facade"])
            groups.setdefault(_pick(way, 13, SHOP_MIX), []).append(g["shopfront"])
        groups.setdefault(override or roof_material(way, roof), []).append(g["roof"])
    out = []
    for material in sorted(groups):
        joined = roofs.Part.join(groups[material])
        if len(joined.faces):
            out.append(_from_part(joined, material))
    return out
