"""Geometry generation. Everything is built z-up in local metres
(x east, y north, z = height above Ordnance Datum) and converted to glTF's
y-up convention only at export time.
"""
from __future__ import annotations

import copy
import math
import re
from collections import Counter

import numpy as np
import shapely
import shapely.ops
import trimesh
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.geometry.polygon import orient

from . import aerial, bridges, roofs, steps, textures
from .osm import SHOP_AMENITIES, Way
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
WALL_STEP_M = 1.0  # a building's base is the lowest ground along its walls, sampled this often


# Flat colours, no base colour map. Landmarks stay a flat, unmistakable red (region acceptance criterion); water has
# a normal map (textures.NORMAL_ONLY, #156).
COLOURS = {
    "landmark": (0.5225, 0.0272, 0.0134, 1.0),  # brick red, sRGB (0.75, 0.18, 0.12); glTF's factor is linear (#16)
    "water": (0.03, 0.07, 0.08, 1.0),  # dark: water shows the sky it reflects, not its own colour
}
ROAD_MATERIAL = {"road": "tarmac", "footway": "footway", "structure": "paving"}  # footway: as its approaches (#127)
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
    if name in textures.NORMAL_ONLY:  # water (#156): its flat colour, rippled by its normal map (M_Water's in Unreal)
        return trimesh.visual.material.PBRMaterial(
            name=f"M_{name}", baseColorFactor=COLOURS[name], normalTexture=textures.maps(name)[1], metallicFactor=0.0,
            roughnessFactor=textures.SPECS[name].roughness)
    if name in textures.SPECS:
        base, normal, orm = textures.maps(name)
        if normal is not None:  # photographic (D76): roughness and metal come from the ORM map, which factors scale
            return trimesh.visual.material.PBRMaterial(
                name=f"M_{name}", baseColorTexture=base, baseColorFactor=(255, 255, 255, 255), normalTexture=normal,
                metallicRoughnessTexture=orm, occlusionTexture=orm, metallicFactor=1.0, roughnessFactor=1.0)
        return trimesh.visual.material.PBRMaterial(
            name=f"M_{name}", baseColorTexture=base, baseColorFactor=(255, 255, 255, 255),
            metallicFactor=0.0, roughnessFactor=textures.SPECS[name].roughness)
    return trimesh.visual.material.PBRMaterial(
        name=f"M_{name}", baseColorFactor=COLOURS[name], metallicFactor=0.0,
        roughnessFactor=0.9)


def _tile(material: str) -> float:
    """Metres per texture repeat; UVs are written as metres / tile."""
    return textures.SPECS[material].tile_m if material in textures.SPECS else 1.0


def _finish(mesh: trimesh.Trimesh, material: str, uv_m: np.ndarray | None = None,
            colours: np.ndarray | None = None) -> trimesh.Trimesh:
    """uv_m: texture coordinates in metres (scaled here to the material's tile size). colours: (vertices, 4) uint8
    vertex colours (glTF COLOR_0, linear), which multiply the base colour (the ground's, ground.py)."""
    uv = None if uv_m is None else uv_m / _tile(material)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=_material(material))
    if colours is not None:
        mesh.visual.vertex_attributes["color"] = np.asarray(colours, np.uint8)
    mesh.apply_transform(Z_UP_TO_Y_UP)
    return mesh


# --- terrain -----------------------------------------------------------------

class TerrainSurface:
    """The terrain mesh's exact surface: heights on the region grid, interpolated on the same two
    triangles per cell that the mesh uses. Roads and buildings sample this, not the raw 1 m DTM,
    so nothing dips below the triangles that are actually drawn. margin_m: the same grid carried on that far
    (rounded up to whole cells) past every edge: what a neighbouring region on that grid draws there."""

    def __init__(self, region: Region, terrain: Terrain, margin_m: float = 0.0):
        s = region.mesh_spacing_m
        pad = math.ceil(margin_m / s - 1e-9) * s
        self.es = np.arange(region.min_e - pad, region.max_e + pad + s / 2, s)
        self.ns = np.arange(region.min_n - pad, region.max_n + pad + s / 2, s)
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


def terrain_mesh(region: Region, surface: TerrainSurface, apron: tuple | None = None, ground=None,
                 drawn=None) -> trimesh.Trimesh:
    """The region's grid, and with `apron` = (grid, cells) (apron_cells) those cells of the wider grid past its
    edge too, with a skirt APRON_SKIRT_M deep round the apron's open edge (in the world level the surround's coarse
    ring lies under it, metres lower in places). Vertices: the region's grid first, row-major south -> north, then
    the apron's own, then the skirt's; an apron cell on the edge uses the region's edge vertices, so the two are one
    surface with no crack. UVs are BNG metres (a seam's two sides agree; the glb keeps them small, build._export);
    ground (ground.Ground): each vertex's colour, which tints the grass, and the grass grown on it (#159: its
    density and length, vertex attribute GRASS_ATTRIBUTE, TEXCOORD_1 in the glb), none on a triangle that touches
    `drawn` (a BNG geometry: what is drawn over the ground; ground.AROUND); the skirt's, its top's."""
    x, y = region.to_local(surface.E, surface.N)
    verts = np.column_stack([x.ravel(), y.ravel(), surface.Z.ravel()])
    bng = np.column_stack([surface.E.ravel(), surface.N.ravel()])
    skirt_of = None
    rows, cols = surface.E.shape
    idx = np.arange(rows * cols).reshape(rows, cols)
    a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
    c, d = idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    # Counter-clockwise seen from above (+z) so normals face up. Must match TerrainSurface.sample.
    faces = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])
    uv = bng
    if apron is not None and apron[1].any():
        grid, cells = apron
        j0 = int(round((region.min_e - grid.es[0]) / grid.spacing))
        i0 = int(round((region.min_n - grid.ns[0]) / grid.spacing))
        wide = np.full(grid.Z.shape, -1)  # the wider grid's vertex -> index in verts
        wide[i0:i0 + rows, j0:j0 + cols] = idx
        ii, jj = np.nonzero(cells)
        corners = np.concatenate([np.column_stack([ii + di, jj + dj]) for di in (0, 1) for dj in (0, 1)])
        new = np.unique(corners[wide[corners[:, 0], corners[:, 1]] < 0], axis=0)
        wide[new[:, 0], new[:, 1]] = rows * cols + np.arange(len(new))
        nx, ny = region.to_local(grid.E[new[:, 0], new[:, 1]], grid.N[new[:, 0], new[:, 1]])
        verts = np.vstack([verts, np.column_stack([nx, ny, grid.Z[new[:, 0], new[:, 1]]])])
        bng = np.vstack([bng, np.column_stack([grid.E[new[:, 0], new[:, 1]], grid.N[new[:, 0], new[:, 1]]])])
        a, b, c, d = wide[ii, jj], wide[ii, jj + 1], wide[ii + 1, jj], wide[ii + 1, jj + 1]
        first = len(faces)
        faces = np.concatenate([faces, np.column_stack([a, b, d]), np.column_stack([a, d, c])])
        # The apron's open edge: directed edges of its faces (the surface on their left) that no other face shares.
        directed = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        owner = np.tile(np.arange(len(faces)), 3)
        _, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True)
        rim = directed[(counts[inverse.ravel()] == 1) & (owner >= first)]
        top = verts[rim.ravel()]  # a0, b0, a1, b1, ...: the skirt's own vertices, so its UVs run along and down
        k, n0 = len(rim), len(verts)
        verts = np.vstack([verts, top, top - [0.0, 0.0, APRON_SKIRT_M]])
        ia, ib = n0 + 2 * np.arange(k), n0 + 2 * np.arange(k) + 1
        # Outward is to the right of a -> b, away from the apron (as streets.surface_mesh's skirts).
        faces = np.concatenate([faces, np.column_stack([ia, ia + 2 * k, ib + 2 * k]),
                                np.column_stack([ia, ib + 2 * k, ib])])
        skirt = verts[n0:]
        uv = np.vstack([bng, np.column_stack([skirt[:, 0] + skirt[:, 1], skirt[:, 2]])])
        skirt_of = np.concatenate([rim.ravel(), rim.ravel()])  # each skirt vertex's top on the apron
    colours, grown = None, {}
    if ground is not None:
        colours = ground.colours(bng[:, 0], bng[:, 1])
        grass = ground.grass(bng[:, 0], bng[:, 1], drawn, surface.spacing)
        if skirt_of is not None:
            colours, grass = np.vstack([colours, colours[skirt_of]]), np.vstack([grass, grass[skirt_of]])
        grown = {GRASS_ATTRIBUTE: grass}
    return _finish(trimesh.Trimesh(verts, faces, process=False, vertex_attributes=grown), "grass", uv_m=uv,
                   colours=colours)


GRASS_ATTRIBUTE = "grass"  # trimesh writes it as "_grass"; glb.name_images makes it TEXCOORD_1 (glb.ATTRIBUTES)


APRON_PAD_M = 2.0    # ground drawn this far round the part of a building past the world's edge
APRON_SKIRT_M = 3.0  # the apron's skirt reaches this far down (it stood up to 2.55 m above the surround, D37)


def apron_cells(grid: TerrainSurface, footprints: list, world, limit=None) -> np.ndarray:
    """Cells of `grid` (the region's grid carried on past its edge) to draw beyond the region (#20): those under, or
    within APRON_PAD_M of, the parts of `footprints` (the region's own buildings, BNG polygons; D21 gives it a
    building by its centroid, so one on the edge hangs over it) that no region of the world covers. `world`: the
    union of the world's region boxes, this region's included. At a seam the neighbour's terrain is there already
    and draws the same heights, so no cell inside any region is drawn. limit: cells must lie inside it
    (GroundBeyond.extent(): where the DTM was downloaded). Returns (rows - 1, cols - 1) booleans."""
    keep = np.zeros((len(grid.ns) - 1, len(grid.es) - 1), bool)
    past = shapely.union_all(footprints).difference(world) if footprints else shapely.Polygon()
    if past.is_empty or past.area < 1e-6:
        return keep
    pad = past.buffer(APRON_PAD_M)
    s = grid.spacing
    w, so, e, n = pad.bounds
    ja, jb = max(int(np.floor((w - grid.es[0]) / s)), 0), min(int(np.ceil((e - grid.es[0]) / s)), keep.shape[1])
    ia, ib = max(int(np.floor((so - grid.ns[0]) / s)), 0), min(int(np.ceil((n - grid.ns[0]) / s)), keep.shape[0])
    jj, ii = np.meshgrid(np.arange(ja, jb), np.arange(ia, ib))
    jj, ii = jj.ravel(), ii.ravel()
    cells = shapely.box(grid.es[jj], grid.ns[ii], grid.es[jj] + s, grid.ns[ii] + s)
    under = shapely.area(shapely.intersection(cells, pad)) > 1e-6
    taken = shapely.area(shapely.intersection(cells, world)) > 1e-6
    if limit is not None:
        taken |= ~shapely.covers(limit, cells)
    keep[ii[under & ~taken], jj[under & ~taken]] = True
    return keep


def apron_boxes(grid: TerrainSurface, cells: np.ndarray) -> list[list[float]]:
    """[west, south, east, north] (BNG) of each connected patch of apron cells, for the world's check that no region
    draws ground where another region now is."""
    from scipy import ndimage
    labels, count = ndimage.label(cells)
    s = grid.spacing
    out = []
    for sl in ndimage.find_objects(labels):
        rows, cols = sl
        out.append([float(grid.es[cols.start]), float(grid.ns[rows.start]),
                    float(grid.es[cols.stop - 1] + s), float(grid.ns[rows.stop - 1] + s)])
    return out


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
    """The drawn surface inside the region and, past its edge (where the drawn surface only repeats its edge), the
    same grid carried on over the DTM (`grid`): exactly what a neighbour on that grid draws there, and the region's
    own apron under buildings past the world's edge (#20, D41). For fits that look past the edge (a river's level, a
    bridge's abutments) and for the ground under a building on the edge, so neighbours read the same heights near
    their seam. It reaches REACH_BEYOND_M past each edge, or less where the DTM raster stops sooner (an old cache
    holds 10 m), in whole grid cells; past that it repeats its own edge, like the drawn surface."""

    def __init__(self, region: Region, surface: TerrainSurface, terrain: Terrain, reach: float = REACH_BEYOND_M):
        self.region, self.surface, self.terrain = region, surface, terrain
        s = region.mesh_spacing_m
        # (west, south, east, north), in whole cells
        self.reaches = tuple(math.floor(min(reach, max(r, 0.0)) / s + 1e-9) * s for r in _raster_room(region, terrain))
        self.reach = max(self.reaches)
        self.grid = TerrainSurface(region, terrain, margin_m=self.reach)

    def _box(self):
        r, (w, s, e, n) = self.region, self.reaches
        return r.min_e - w, r.min_n - s, r.max_e + e, r.max_n + n

    def covers(self, e, n):
        w, s, e_, n_ = self._box()
        return (np.asarray(e) >= w) & (np.asarray(e) <= e_) & (np.asarray(n) >= s) & (np.asarray(n) <= n_)

    def extent(self):
        return box(*self._box())

    def sample(self, e, n):
        e, n = np.asarray(e, dtype=np.float64), np.asarray(n, dtype=np.float64)
        r = self.region
        inside = (e >= r.min_e) & (e <= r.max_e) & (n >= r.min_n) & (n <= r.max_n)
        w, s, e_, n_ = self._box()
        return np.where(inside, self.surface.sample(e, n), self.grid.sample(np.clip(e, w, e_), np.clip(n, s, n_)))


def regraded(region: Region, beyond: "GroundBeyond", Z: np.ndarray) -> tuple[TerrainSurface, "GroundBeyond"]:
    """The region's surface and its ground beyond, on heights Z of `beyond.grid` (streets.graded, D58)."""
    grid = copy.copy(beyond.grid)
    grid.Z = Z
    s = grid.spacing
    i0, j0 = int(round((region.min_n - grid.ns[0]) / s)), int(round((region.min_e - grid.es[0]) / s))
    surface = copy.copy(beyond.surface)
    rows, cols = surface.Z.shape
    surface.Z = Z[i0:i0 + rows, j0:j0 + cols]
    out = copy.copy(beyond)
    out.grid, out.surface = grid, surface
    return surface, out


def _raster_room(region: Region, terrain) -> tuple[float, float, float, float]:
    """How far past each edge (west, south, east, north) the DTM raster has data: to its outermost cell centres.
    Unlimited for a height function that is not a raster (tests)."""
    h = getattr(terrain, "h", None)
    if h is None:
        return (math.inf,) * 4
    rows, cols = h.shape
    half = terrain.res / 2
    return (region.min_e - (terrain.west + half), region.min_n - (terrain.north - rows * terrain.res + half),
            (terrain.west + cols * terrain.res - half) - region.max_e, (terrain.north - half) - region.max_n)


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


def _clip_to_region(mesh: trimesh.Trimesh, uv: np.ndarray, region: Region) -> tuple[trimesh.Trimesh, np.ndarray]:
    """A z-up local mesh's triangles cut exactly on the region's edge (UVs carried along), slivers dropped."""
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    v, f, t = np.asarray(mesh.vertices, float), np.asarray(mesh.faces), np.asarray(uv, float)
    for normal, origin in (((1, 0, 0), (x0, 0, 0)), ((-1, 0, 0), (x1, 0, 0)),
                           ((0, 1, 0), (0, y0, 0)), ((0, -1, 0), (0, y1, 0))):
        if not len(f):
            break
        v, f, t = trimesh.intersections.slice_faces_plane(v, f, np.array(normal, float), np.array(origin, float), uv=t)
    cut = trimesh.Trimesh(v, f, process=False)
    keep = cut.area_faces > 1e-8 if len(f) else np.zeros(0, bool)
    return trimesh.Trimesh(v, f[keep], process=False), t


def _cut_caps(top: trimesh.Trimesh, region: Region) -> list[tuple[trimesh.Trimesh, np.ndarray]]:
    """Where a deck's road ribbon `top` (from _ribbon) crosses the region's edge, the slab's end there: a quad on
    the edge from the ribbon's two sides down DECK_THICKNESS_M, facing out of the region, so a deck cut on the
    world's edge is not left hollow. At a seam the neighbour's cap meets it back to back inside the joined slab."""
    k = len(top.vertices) // 2
    sides = (top.vertices[:k] - [0, 0, 0.02], top.vertices[k:] - [0, 0, 0.02])  # just under the road, as _slab
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    out = []
    for axis, value, sign, (lo, hi) in ((0, x0, -1.0, (y0, y1)), (0, x1, 1.0, (y0, y1)),
                                        (1, y0, -1.0, (x0, x1)), (1, y1, 1.0, (x0, x1))):
        crossings = []
        for p in sides:
            d = p[:, axis] - value
            i = np.flatnonzero((d[:-1] >= 0) != (d[1:] >= 0))
            t = d[i] / (d[i] - d[i + 1])
            crossings.append(p[i] + (p[i + 1] - p[i]) * t[:, None])
        outward = np.zeros(3)
        outward[axis] = sign
        for a, b in zip(*crossings):  # the n-th crossing of the left side pairs with the n-th of the right
            if not all(lo - 1e-6 <= q[1 - axis] <= hi + 1e-6 for q in (a, b)):
                continue
            down = np.array([0.0, 0.0, DECK_THICKNESS_M])
            out.append(_strip(np.array([a, a - down]), np.array([b, b - down]), outward))
    return out


def road_meshes(ways: list[Way], region: Region, terrain: Terrain | TerrainSurface, material: str | None = None,
                decks: list | tuple = ()) -> list[trimesh.Trimesh]:
    """Ribbons, one per way: what draws a bridge deck's span (streets.street_meshes). decks: bridges.Deck
    list; each way rides over the decks of its own road (bridges.py). A bridge on a deck is drawn whole (its
    slab too) and then cut exactly on the region's edge, so a deck over a seam meets its neighbour's there (#28);
    past the edge `terrain` should be the ground there (GroundBeyond), as both sides then draw the same ribbon."""
    parts: dict[str, list[tuple[trimesh.Trimesh, np.ndarray]]] = {"road": [], "footway": [], "structure": []}
    for way in ways:
        width = road_width(way)
        if width is None:
            continue
        kind = "footway" if way.tags.get("highway") in FOOTWAY_CLASSES else "road"
        lift = LIFT_FOOTWAY_M if kind == "footway" else LIFT_ROAD_M
        mine = bridges.decks_for(way, list(decks))
        ground = bridges.DeckedSurface(terrain, mine) if mine else terrain
        if mine and bridges.is_bridge(way):
            r = _ribbon(way.line(), width, lift, region, ground)
            if r is None or len(r[0].vertices) < 4:
                continue
            for k, piece in ((kind, r), ("structure", _slab(r[0]))):
                m, uv = _clip_to_region(*piece, region)
                if len(m.faces):
                    parts[k].append((m, uv))
            parts["structure"] += _cut_caps(r[0], region)
            continue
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

def area_weighted_normals(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """#78: each vertex's normal is its faces' weighted by their area, not by their angle there (trimesh's default,
    written to the glb). A building's pieces are planar; a needle a tenth of a millimetre wide (two corners a hair
    apart, their heights unified across roof faces) has a 90-degree corner and a normal off by up to 30 degrees, and
    tilted its vertices' normals as far. Set last: any later edit of the mesh drops them."""
    if len(mesh.faces):
        mesh.vertex_normals = trimesh.geometry.weighted_vertex_normals(
            len(mesh.vertices), mesh.faces, mesh.face_normals, np.repeat(mesh.area_faces[:, None], 3, axis=1))
    return mesh


def _from_part(part: roofs.Part, material: str) -> trimesh.Trimesh:
    return area_weighted_normals(_finish(trimesh.Trimesh(part.verts, part.faces, process=False), material,
                                         uv_m=part.uv))


def _pick(way: Way, salt: int, table: list[tuple[int, str]]) -> str:
    """Deterministic weighted choice per building, so rebuilds don't reshuffle the street."""
    roll = (way.id * 2654435761 + salt) % 100
    for cutoff, name in table:
        if roll < cutoff:
            return name
    return table[-1][1]


# Walls (D76): a Sussex market town's are mostly red and buff brick and white or cream render, with tile-hung and
# weatherboarded upper storeys. OSM material tags win where mapped (no building in Uckfield's data has one,
# 2026-12-08); otherwise a weighted draw per building, one per semi or terrace of like houses (wall_groups). Only a
# house of at most two storeys under a pitched roof, every wing's eaves included (_can_clad), draws tile-hanging or
# weatherboarding over its brick ground storey: cottages and two-storey houses, not three-storey blocks. The cut-offs
# extend the old 60/20/20 red/buff/render rolls, so most buildings keep their kind.
# Roofs the 2009 aerial photo does not reach (D35) follow its mix where it does: 42 % of the pitched roofs it saw
# are clay (red, brown), the rest slate or grey concrete tiles, so 45 % clay (owner, #34, D39).
WALL_MIX = [(60, "brick_red"), (80, "brick_buff"), (92, "render"), (100, "render_cream")]
HOUSE_WALLS = [(44, "brick_red"), (58, "tile_hung"), (66, "weatherboard"), (80, "brick_buff"), (92, "render"),
               (100, "render_cream")]
CLAD_MAX_EAVE_M = 6.0  # tile-hanging and weatherboarding: houses whose highest eaves are at most two storeys up
ROOF_MIX = [(45, "roof_clay"), (100, "roof_slate")]


def wall_tag(way: Way) -> str | None:
    """The wall a mapper recorded (building:facade:material, else building:material, and building:colour)."""
    t = way.tags
    mat = t.get("building:facade:material") or t.get("building:material", "")
    colour = t.get("building:colour", "")
    if mat in ("wood", "timber", "weatherboard", "weatherboarding"):
        return "weatherboard"
    if mat in ("tile", "tiles", "tile_hanging"):
        return "tile_hung"
    if mat in ("plaster", "render", "stucco") or colour in ("white", "cream"):  # painted brick reads as render
        return "render_cream" if colour in ("cream", "beige", "yellow") else "render"
    if mat == "brick":
        return "brick_buff" if colour in ("yellow", "beige", "buff") else "brick_red"
    return None


def _top_eave(roof: roofs.Roof) -> float:
    """The highest eaves of any wing (a complex roof's own eave is its lowest wing's)."""
    return max([roof.eave, *(w.eave for w in roof.wings)])


def _can_clad(way: Way, roof: roofs.Roof, shops: frozenset[int] = frozenset()) -> bool:
    return _house_kind(way, shops) and roof.shape != "flat" and _top_eave(roof) <= CLAD_MAX_EAVE_M


def wall_material(way: Way, roof: roofs.Roof | None = None, shops: frozenset[int] = frozenset()) -> str:
    """A building's wall kind (textures.WALLS): its tag, else its draw (HOUSE_WALLS if it may be clad)."""
    return wall_tag(way) or _pick(way, 0, HOUSE_WALLS if roof is not None and _can_clad(way, roof, shops)
                                  else WALL_MIX)


def wall_groups(ways: list[Way], roof_of, shops: frozenset[int] = frozenset()) -> list[list[Way]]:
    """Houses built as one, so with one wall: a semi or a terrace of like houses, touching along a party wall
    (_touching_houses, as roof_pairs) with their ridges within PAIR_HEIGHT_M. Stricter than roof_pairs, which also
    joins a two-storey house to a taller part by their eaves (one roof material suits both; one wall drew a mixed block
    as one). Not by the highest eaves too: a semi's halves often fit mirrored gables of different eaves (gabled_x
    against gabled; review of #76: 14 of 337 semis split). A part too tall to clad keeps its group unclad
    (wall_choices). Groups of two or more, each sorted by id."""
    houses, pairs = _touching_houses(ways, roof_of, shops)
    parent = list(range(len(houses)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in pairs:
        r, q = roof_of(houses[i]), roof_of(houses[j])
        if abs(r.ridge - q.ridge) <= PAIR_HEIGHT_M:
            parent[root(i)] = root(j)
    groups: dict[int, list[Way]] = {}
    for i, w in enumerate(houses):
        groups.setdefault(root(i), []).append(w)
    return [sorted(g, key=lambda w: w.id) for g in groups.values() if len(g) > 1]


def wall_choices(ways: list[Way], roof_of, shops: frozenset[int] = frozenset()) -> dict[int, str]:
    """wall_material for every way, the houses of a semi or terrace matched (wall_groups): the group's wall is its
    members' tag (the commonest, then the lowest id's), as a tag fixes a group's roof (D60); else one draw, from its
    lowest id, cladding only if every member may be clad. A member keeps a tag of its own."""
    out = {w.id: wall_material(w, roof_of(w), shops) for w in ways}
    for group in wall_groups(ways, roof_of, shops):
        tags = [t for t in (wall_tag(w) for w in group) if t]
        if tags:
            count = Counter(tags)
            material = max(tags, key=lambda t: (count[t], -tags.index(t)))
        else:
            clad = all(_can_clad(w, roof_of(w), shops) for w in group)
            material = _pick(group[0], 0, HOUSE_WALLS if clad else WALL_MIX)
        for w in group:
            if wall_tag(w) is None:
                out[w.id] = material
    return out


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


PAIR_TOUCH_M = 0.3   # houses nearer than this share a party wall (outlines.TOUCH_M) ...
PAIR_HEIGHT_M = 1.0  # ... and, pitched with ridges (or eaves) within this of each other, one roof
COMMERCIAL = ("shop", "amenity", "office", "craft", "tourism")  # tags of a frontage, not a house, whatever its kind


def _house_kind(way: Way, shops: frozenset[int] = frozenset()) -> bool:
    """A house by its tags (and the shop points inside it): not a shop (is_shop: tagged, or a shop point inside it, as
    for its shopfronts), not tagged as a business, not a named building=yes (a pub, a bank: the High Street's
    frontages are building=yes under 200 m^2, which roofs._is_house counts as houses)."""
    t = way.tags
    return (roofs._is_house(way) and not is_shop(way, shops) and not any(k in t for k in COMMERCIAL)
            and not (t.get("building") == "yes" and "name" in t))


def _house_row_member(way: Way, roof: roofs.Roof, shops: frozenset[int]) -> bool:
    """A house (_house_kind) with a pitched roof, which it can share with its neighbour."""
    return roof.shape != "flat" and _house_kind(way, shops)


def seam_neighbours(owned: list[Way], others: list[Way], reach) -> list[Way]:
    """#69: the houses among `others` (buildings another region draws, D21) that touch one of `owned`, directly or
    through a row of such houses (_house_kind: a semi split by a seam, a terrace running across it), as far as
    `reach` (a polygon: where this region's data cover them) holds them whole."""
    houses = [w for w in others if _house_kind(w) and reach.contains(w.polygon())]
    if not houses:
        return []
    polys = [shapely.make_valid(w.polygon()) for w in houses]
    tree = shapely.STRtree(polys)
    frontier = [shapely.make_valid(w.polygon()) for w in owned if _house_kind(w)]
    found: set[int] = set()
    while frontier:
        nxt = []
        for p in frontier:
            for j in tree.query(p.buffer(PAIR_TOUCH_M)):
                if int(j) not in found and p.distance(polys[int(j)]) < PAIR_TOUCH_M:
                    found.add(int(j))
                    nxt.append(polys[int(j)])
        frontier = nxt
    return [houses[j] for j in sorted(found)]


def _touching_houses(ways: list[Way], roof_of, shops: frozenset[int]) -> tuple[list[Way], list[tuple[int, int]]]:
    """The house-row members among `ways` (_house_row_member), and the pairs of them that touch (indices)."""
    houses = [w for w in ways if _house_row_member(w, roof_of(w), shops)]
    polys = [shapely.make_valid(w.polygon()) for w in houses]
    tree = shapely.STRtree(polys)
    pairs = [(i, int(j)) for i, p in enumerate(polys) for j in tree.query(p.buffer(PAIR_TOUCH_M))
             if int(j) > i and p.distance(polys[int(j)]) < PAIR_TOUCH_M]
    return houses, pairs


def roof_pairs(ways: list[Way], roof_of, shops: frozenset[int] = frozenset()) -> list[list[Way]]:
    """Houses that share one roof (#63): a semi-detached pair or a terrace, houses touching along a party wall
    (_house_row_member: no shops or other frontages) with ridges or eaves within PAIR_HEIGHT_M (a bungalow against a
    house is two roofs; the ridge too, because a complex roof's eave is its lowest wing's, often a flat extension,
    and the fit can turn one mirrored half's gable). Chains of such pairs are one group. `roof_of(way)`: its
    roofs.Roof. Groups of two or more, each sorted by id."""
    houses, pairs = _touching_houses(ways, roof_of, shops)
    parent = list(range(len(houses)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in pairs:
        r, q = roof_of(houses[i]), roof_of(houses[j])
        if (abs((r.eave + r.rise) - (q.eave + q.rise)) <= PAIR_HEIGHT_M
                or abs(r.eave - q.eave) <= PAIR_HEIGHT_M):
            parent[root(i)] = root(j)
    groups: dict[int, list[Way]] = {}
    for i, w in enumerate(houses):
        groups.setdefault(root(i), []).append(w)
    return [sorted(g, key=lambda w: w.id) for g in groups.values() if len(g) > 1]


WALL_READ_M = 0.25       # a party wall is read this often (#96)
WALL_MIN_POINTS = 8      # and is one if it runs this many readings (2 m) at least
WALL_TOP_SHARE = 0.5     # a gable shows at a party wall if it is the roof drawn over this share of it at least
WALL_ACROSS_COS = 0.5    # and its ridge crosses the wall: more than 60 degrees to it


def party_wall(p: Polygon, q: Polygon) -> tuple[np.ndarray, np.ndarray]:
    """#96: the wall p shares with q, read every WALL_READ_M in order along it: the middles of p's outline pieces whose
    outward normal meets q within PAIR_TOUCH_M, and the nearest points of q's outline to them (BNG, (n, 2) each: where
    each house's roof is read). Empty if they share none."""
    ring = orient(p, 1.0).exterior
    c = shapely.get_coordinates(shapely.segmentize(ring, WALL_READ_M))
    d = c[1:] - c[:-1]
    length = np.hypot(d[:, 0], d[:, 1])
    ok = length > 1e-9
    mid, d, length = c[:-1][ok] + d[ok] / 2, d[ok], length[ok]
    out = np.column_stack([d[:, 1], -d[:, 0]]) / length[:, None]  # outward of a counter-clockwise ring
    probe = mid + (PAIR_TOUCH_M + 0.05) * out
    mid = mid[shapely.contains_xy(q.buffer(0.02), probe[:, 0], probe[:, 1])]
    if len(mid) < 2:
        return np.empty((0, 2)), np.empty((0, 2))
    near = shapely.get_coordinates(shapely.shortest_line(shapely.points(mid), q.boundary)).reshape(-1, 2, 2)[:, 1]
    u = np.linalg.svd(mid - mid.mean(0), full_matrices=False)[2][0]
    order = np.argsort(mid @ u, kind="stable")
    return mid[order], near[order]


WALL_REACH_M = 0.01  # a roof is read at its own outline: a wing's box may stop a hair inside it


def _wall_heights(a: Way, ra: roofs.Roof, b: Way, rb: roofs.Roof, pa: np.ndarray, pb: np.ndarray):
    """Both roofs as drawn along their party wall (party_wall's points): (heights, wing) for each."""
    return (roofs.drawn_z(ra, a.polygon(), pa[:, 0], pa[:, 1], reach=WALL_REACH_M),
            roofs.drawn_z(rb, b.polygon(), pb[:, 0], pb[:, 1], reach=WALL_REACH_M))


def _wall_gables(a: Way, b: Way, ra: roofs.Roof, rb: roofs.Roof):
    """#96: the gables two touching houses show at their party wall, and how far apart their roofs stand there: the
    larger of their ridges' heights' difference and their mean difference along the wall (a step of one roof over the
    other; ridge lines apart across, or slopes of different pitch, make the eaves differ either way, which this
    averages out). None unless each shows one gable over most of the wall (WALL_TOP_SHARE), its ridge across the wall,
    the two ridges parallel."""
    pa, pb = party_wall(a.polygon(), b.polygon())
    if len(pa) < WALL_MIN_POINTS:
        return None
    wall = pa[-1] - pa[0]
    wall = wall / max(float(np.hypot(*wall)), 1e-9)
    found, zs = [], []
    for (z, k), roof, way in zip(_wall_heights(a, ra, b, rb, pa, pb), (ra, rb), (a, b)):
        g = roofs.gable(roof, way.polygon(), Counter(k.tolist()).most_common(1)[0][0])
        if g is None or np.isin(k, g.wings or (0,)).mean() < WALL_TOP_SHARE:
            return None
        if abs(float(g.ridge_dir @ wall)) > WALL_ACROSS_COS:
            return None
        found.append(g)
        zs.append(z)
    ga, gb = found
    if abs(float(ga.ridge_dir @ gb.ridge_dir)) < math.cos(math.radians(roofs.SHARED_TURN_DEG)):
        return None
    za, zb = zs
    across = abs(float((ga.ridge_point - gb.ridge_point) @ ga.across))  # ridge lines this far apart
    wall_mid = (pa.mean(0) + pb.mean(0)) / 2
    return ga, gb, max(abs(float(za.max() - zb.max())), abs(float(np.mean(za - zb)))), across, wall_mid


def wall_steps(ways: list[Way], roof_of, shops: frozenset[int] = frozenset(), group_of=None
               ) -> dict[tuple[int, int], float]:
    """#96's measure: for every touching pair of houses that roof_pairs puts in one group (by their way ids, lower
    first), the largest step between their roofs as drawn along their party wall (party_wall; whatever the roofs are,
    gables or not). group_of: the roofs the pairs are grouped by (default roof_of), so that two measures can count the
    same pairs (sharing a gable can move a house's heights over its own ground, which roof_pairs reads)."""
    group_of = group_of or roof_of
    houses, pairs = _touching_houses(ways, group_of, shops)
    group = {w.id: k for k, g in enumerate(roof_pairs(ways, group_of, shops)) for w in g}
    out = {}
    for i, j in pairs:
        a, b = sorted((houses[i], houses[j]), key=lambda w: w.id)
        if a.id not in group or group[a.id] != group.get(b.id):
            continue
        pa, pb = party_wall(a.polygon(), b.polygon())
        if len(pa) < 2:
            continue
        (za, _), (zb, _) = _wall_heights(a, roof_of(a), b, roof_of(b), pa, pb)
        out[a.id, b.id] = float(np.abs(za - zb).max())
    return out


def shared_roofs(ways: list[Way], fitted: dict[int, roofs.Roof], dtm: Terrain, dsm: Terrain,
                 shifts: dict | None = None, shops: frozenset[int] = frozenset(),
                 stats: dict | None = None) -> dict[int, roofs.Roof]:
    """#96: houses sharing a roof (roof_pairs: a semi's halves, a terrace's houses) were fitted one by one, so their
    roofs stood apart at the party wall: ridges a median 8.7 cm apart in height, eaves more, and ridge lines across.
    A pair is fitted as one gable (roofs.shared_gable), with every pair it chains to, where both show a gable at their
    party wall (_wall_gables: its ridge across the wall, the two parallel), their roofs stand less than SHARED_STEP_M
    apart there, and their ridge lines less than SHARED_ACROSS_M apart across (else a real step: a bungalow against a
    house, a terrace stepping down a slope, a staggered row). A chain is refused where any house would then:
    - fit its LIDAR worse by more than SHARED_WORSE_M (rms, roofs.drawn_rms);
    - move a complex roof's gable by more than SHARED_MOVE_M (roofs.gable_moved: its other wings were fitted to meet
      it where it stood);
    - stand more than SHARED_WALL_M further apart than fitted alone from a neighbour sharing its roof, anywhere along
      their party wall: one left out of the chain (a chain split here must not open a step there), or one in it whose
      other wings meet the wall;
    - draw a complex roof's ridges and hips (its caps, #95) longer by more than SHARED_CREASE_M (roofs.crease_length):
      a new crease where the gable now meets another wing above or below where it did (a hip's ridge standing over
      the shared slopes; the review of #96 found three).
    A refused chain is split at that house's pair that stood furthest apart (if no shared ridge fits them all, at its
    pair that did), and each part is tried again. fitted: LIDAR roofs by way id (only those are matched); shifts:
    offset outlines' shifts (fit_roof's `shift`). Returns the roofs that change, by way id. stats gets "groups",
    "houses" (fitted together), "refused" (chains refused, each then split) and "refused_fit", "_rms", "_moved",
    "_walls", "_creases" (why: no shared ridge, and the four tests above; a chain may fail on several)."""
    shifts = shifts or {}
    mine = [w for w in ways if w.id in fitted]
    roof_of = lambda w: fitted[w.id]  # noqa: E731
    houses, pairs = _touching_houses(mine, roof_of, shops)
    group = {w.id: k for k, g in enumerate(roof_pairs(mine, roof_of, shops)) for w in g}
    by_id = {w.id: w for w in houses}
    edges, gables, walls_of = [], {}, {}
    for a, b in sorted(tuple(sorted((houses[i].id, houses[j].id))) for i, j in pairs):
        if a not in group or group[a] != group.get(b):
            continue
        pa, pb = party_wall(by_id[a].polygon(), by_id[b].polygon())
        if len(pa) >= 2:  # every party wall of houses sharing a roof, for the test of walls left out of a chain
            walls_of.setdefault(a, []).append((a, b, pa, pb))
            walls_of.setdefault(b, []).append((a, b, pa, pb))
        got = _wall_gables(by_id[a], by_id[b], fitted[a], fitted[b])
        if got is None or got[2] >= roofs.SHARED_STEP_M or got[3] >= roofs.SHARED_ACROSS_M:
            continue
        if gables.get(a, got[0]) != got[0] or gables.get(b, got[1]) != got[1]:
            continue  # a house showing another gable at another wall: matched at the first only
        gables[a], gables[b] = got[0], got[1]
        edges.append((got[2], a, b, got[4]))
    samples: dict[int, tuple | None] = {}

    def samples_of(wid):
        if wid not in samples:
            got = roofs.roof_samples(by_id[wid], dtm, dsm, shifts.get(wid, (0.0, 0.0)))
            samples[wid] = None if got is None else got[:2]
        return samples[wid]

    def chains(es):
        parent = {}

        def root(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for _, a, b, _ in es:
            parent[root(a)] = root(b)
        out: dict[int, list] = {}
        for e in es:
            out.setdefault(root(e[1]), []).append(e)
        return sorted(out.values(), key=lambda c: min(min(e[1], e[2]) for e in c))

    stats = stats if stats is not None else {}
    for key in ("groups", "houses", "refused"):
        stats.setdefault(key, 0)
    out: dict[int, roofs.Roof] = {}

    def step(a, b, pa, pb, ra, rb):
        (za, _), (zb, _) = _wall_heights(by_id[a], ra, by_id[b], rb, pa, pb)
        return float(np.abs(za - zb).max())

    def opens_a_step(i, got):  # a party wall of its, further apart than fitted alone
        now = lambda k: got[k] if k in got else out.get(k, fitted[k])  # noqa: E731
        return any(step(a, b, pa, pb, now(a), now(b)) > step(a, b, pa, pb, fitted[a], fitted[b]) + roofs.SHARED_WALL_M
                   for a, b, pa, pb in walls_of.get(i, ()))

    creases: dict[int, float] = {}

    def crease_alone(wid):  # a complex roof's ridges and hips, fitted alone
        if wid not in creases:
            creases[wid] = roofs.crease_length(by_id[wid].polygon(), fitted[wid])
        return creases[wid]

    todo = chains(edges)
    while todo:
        es = todo.pop(0)
        ids = sorted({x for _, a, b, _ in es for x in (a, b)})
        walls = {i: np.mean([e[3] for e in es if i in (e[1], e[2])], axis=0) for i in ids}
        members = [(by_id[i], fitted[i], gables[i], *samples_of(i), walls[i]) for i in ids if samples_of(i) is not None]
        got = roofs.shared_gable(members) if len(members) == len(ids) else None
        why = {"fit": set(ids)} if got is None else {
            "rms": {i for i in ids if roofs.drawn_rms(got[i], by_id[i].polygon(), *samples_of(i))
                    > roofs.drawn_rms(fitted[i], by_id[i].polygon(), *samples_of(i)) + roofs.SHARED_WORSE_M},
            "moved": {i for i in ids if roofs.gable_moved(fitted[i], got[i], gables[i]) > roofs.SHARED_MOVE_M},
            "walls": {i for i in ids if opens_a_step(i, got)},
            "creases": {i for i in ids if fitted[i].shape == "complex" and roofs.crease_length(by_id[i].polygon(), got[i])
                        > crease_alone(i) + roofs.SHARED_CREASE_M}}
        failing = set().union(*why.values())
        if not failing:
            out.update(got)
            stats["groups"] += 1
            stats["houses"] += len(ids)
            continue
        stats["refused"] += 1
        for k, v in why.items():  # a chain may fail on several counts
            stats[f"refused_{k}"] = stats.get(f"refused_{k}", 0) + bool(v)
        worst = max((e for e in es if e[1] in failing or e[2] in failing), key=lambda e: (e[0], -e[1], -e[2]))
        todo = chains([e for e in es if e is not worst]) + todo
    return out


GREY_MODE, BROWN_MODE = -0.055, 0.025  # the photo's two modes of roof warmth (aerial.WARM's comment)


def _clarity(seen: aerial.Seen) -> float:
    """How clearly a photo reading says clay or slate: its warmth's distance from the clay line (aerial.WARM), as a
    share of the distance from the line to that side's mode (the modes lie at -0.063 and +0.017 from it, so raw
    distance would favour slate). A pale roof (aerial.PALE_V) is no tile at all (D35): the least clear."""
    if seen.brightness > aerial.PALE_V:
        return 0.0
    d = seen.warmth - aerial.WARM
    return d / (BROWN_MODE - aerial.WARM) if d >= 0 else -d / (aerial.WARM - GREY_MODE)


def roof_choices(ways: list[Way], roof_of, seen: dict[int, aerial.Seen] | None = None,
                 shops: frozenset[int] = frozenset()) -> dict[int, tuple[str, str]]:
    """roof_choice for every way, the halves of a semi (and the houses of a terrace) matched (#63): they share one
    roof (roof_pairs). The group's material is, in order: a member's tag that fixes the colour (roof:material slate,
    concrete or clay: the commonest, then the lowest id's); the clearest of its members' readings in the 2009 photo
    (D35, _clarity: halves read apart are mostly one reading just by the clay line beside a clear one); clay, if a
    member is tagged plain tiles (D35's order for one building); else one D39 draw for the group, from its lowest
    id. A member keeps a tag that fixes its colour; the others take the group's material, source "pair" where it
    overrides their own evidence or the group's comes from another member's, "default" for a group's draw."""
    seen = seen or {}
    out = {w.id: roof_choice(w, roof_of(w), seen.get(w.id)) for w in ways}
    for group in roof_pairs(ways, roof_of, shops):
        fixed = [w for w in group if out[w.id][1] == "tags" and w.tags.get("roof:material") in
                 ("slate", "concrete", "clay")]
        read = [w for w in group if out[w.id][1] == "photo"]
        tiles = [w for w in group if out[w.id][1] == "tags" and w not in fixed]
        if fixed:
            mats = [out[w.id][0] for w in fixed]
            count = Counter(mats)
            material = max(mats, key=lambda m: (count[m], -mats.index(m)))
        elif read:
            material = seen[max(read, key=lambda w: (_clarity(seen[w.id]), -w.id)).id].material
        elif tiles:
            material = "roof_clay"
        else:
            material = _pick(group[0], 7, ROOF_MIX)
        for w in group:
            own, source = out[w.id]
            if w in fixed or (own == material and source in ("tags", "photo")):
                continue
            out[w.id] = (material, "pair" if fixed or read or tiles else "default")
    return out


def mismatched_pairs(ways: list[Way], roof_of, materials: dict[int, str],
                     shops: frozenset[int] = frozenset(), groups: list[list[Way]] | None = None) -> dict[str, int]:
    """Pairs of touching houses with pitched roofs (_house_row_member) and those with two materials: all of
    them ("touching", "touching_mismatched", whatever the grouping makes of them) and those it puts in one
    group ("pairs", "mismatched"). `materials`: by way id; `groups`: roof_pairs unless given (wall_groups)."""
    houses, pairs = _touching_houses(ways, roof_of, shops)
    groups = roof_pairs(ways, roof_of, shops) if groups is None else groups
    group = {w.id: k for k, g in enumerate(groups) for w in g}
    out = dict.fromkeys(("touching", "touching_mismatched", "pairs", "mismatched"), 0)
    for i, j in pairs:
        a, b = houses[i].id, houses[j].id
        apart = materials[a] != materials[b]
        out["touching"] += 1
        out["touching_mismatched"] += apart
        if a in group and group.get(a) == group.get(b):
            out["pairs"] += 1
            out["mismatched"] += apart
    return out


NO_WINDOWS = {"garage", "garages", "shed", "industrial", "warehouse", "roof", "carport", "hut", "greenhouse",
              "service", "transformer_tower", "storage_tank", "barn", "farm_auxiliary", "stable", "bunker",
              "ruins", "container", "silo", "toilets"}
SHOP_BUILDINGS = {"retail", "commercial", "supermarket", "kiosk", "shop"}
SHOP_MIX = [(25, "shopfront_0"), (50, "shopfront_1"), (75, "shopfront_2"), (100, "shopfront_3")]
DOOR_MIX = [(40, "0"), (60, "1"), (80, "2"), (100, "3")]  # textures.DOORS: white uPVC is the commonest
FRONT_REACH_M = 25.0   # a wall faces the street if a street or path lies this close straight in front of it
SHOP_REACH_M = 15.0
DOOR_AT = (0.5, 0.25, 0.75)  # where along the front wall the door goes, varied by building
DOOR_TRIES = 4  # floors tried for a front door's sill to stand on the ground across it as drawn (building_meshes)
METAL_MIN_M2 = 200.0  # #95: a footprint over this, no house's, with slopes too low for tiles has profiled sheet on them
LOW_SPECK_M2 = 0.01  # #95: a building's low slopes under this in all (a speck the network left) take its covering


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


def _faces_street(outline: Polygon, street) -> bool:
    """Does a wall of the outline face a street within SHOP_REACH_M (_facing, from its middle), as building_part_groups'
    street_wall reads a wall for a shopfront (#148)? With no street, every wall is taken to face one, as there."""
    if street is None:
        return True
    ring = np.asarray(orient(outline, 1.0).exterior.coords)
    return bool(np.isfinite(_facing(ring[:-1], ring[1:], street, SHOP_REACH_M)).any())


def front_door(way: Way, roads, street=None, public=None, skip=()) -> tuple[float, float] | None:
    """Where the front door goes (BNG), on the front wall: the one with the nearest public road straight in front
    of it; failing that any road (a service lane), then the nearest street or path; failing that (nothing within
    FRONT_REACH_M), the wall turned most towards the nearest road. Ties go to the longer wall. None only if there
    is no street at all, or every wall long enough is in `skip` (points on walls not to use: #91, `_walled`). Picking
    again past a skipped wall, a wall faces a street if one lies straight out from a quarter, the middle or three
    quarters along it (REPICK_AT), and the door goes there: a road in front of only one end of a wall was missed from
    its middle, and the door went to a wall facing a back garden."""
    ring = np.asarray(orient(way.polygon(), 1.0).exterior.coords)
    p0, p1 = ring[:-1], ring[1:]
    length = np.hypot(*(p1 - p0).T)
    long = length >= roofs.FACADE_MIN_M
    for q in skip:  # the walls these points lie on
        d = p1 - p0
        t = np.clip(np.einsum("ij,ij->i", np.asarray(q) - p0, d) / np.maximum(length ** 2, 1e-18), 0.0, 1.0)
        long &= np.hypot(*(p0 + t[:, None] * d - np.asarray(q)).T) > 1e-6
    if not long.any():
        return None
    i, at = None, None
    for target in (public, roads, street):
        if target is None or target.is_empty:
            continue
        if not skip:
            dist = _facing(p0, p1, target, FRONT_REACH_M)
        else:  # each wall read at REPICK_AT along it (a short piece there, so _facing reads from its middle)
            reads = np.stack([_facing(p0 + (p1 - p0) * (f - 0.01), p0 + (p1 - p0) * (f + 0.01), target, FRONT_REACH_M)
                              for f in REPICK_AT])
            dist, best = reads.min(axis=0), reads.argmin(axis=0)
        dist[~long] = np.inf
        if np.isfinite(dist).any():
            i = int(np.lexsort((-length, np.round(dist, 1)))[0])
            at = REPICK_AT[int(best[i])] if skip else None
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
    t = DOOR_AT[way.id % len(DOOR_AT)] if at is None else at
    return float(p0[i, 0] + (p1[i, 0] - p0[i, 0]) * t), float(p0[i, 1] + (p1[i, 1] - p0[i, 1]) * t)


REPICK_AT = (0.5, 0.25, 0.75)  # where along a wall front_door looks for a street when picking again (#91)
FRONT_CLEAR_M = 0.2  # a front door with a building (another, or its own) this close in front of it cannot be seen (#91)


def _walled(door: roofs.Part, origin: tuple[float, float], outline, buildings) -> bool:
    """Whether a drawn front door ("door" part, local metres; its first two corners its foot) has a building within
    FRONT_CLEAR_M straight in front of it, anywhere across the width its step would take (steps.WIDTH_M, on its
    middle): `buildings` (shapely, BNG: other buildings near it) or its own outline turning back across it. A door
    front_door put on a wall shared with the next house was drawn against that house's wall (#91)."""
    return _walled_at(np.asarray(door.verts)[:2, :2] + np.asarray(origin, dtype=float), outline, buildings)


def _walled_at(foot: np.ndarray, outline, buildings) -> bool:
    """_walled for a door's foot ((2, 2), BNG), drawn or not."""
    dirs = steps._outward(foot, outline)
    if dirs is None:
        return False
    q = foot.mean(axis=0) + np.linspace(-steps.WIDTH_M / 2, steps.WIDTH_M / 2, 9)[:, None] * dirs[1]
    pts = (q[None, :, :] + np.arange(0.05, FRONT_CLEAR_M + 1e-9, 0.05)[:, None, None] * dirs[0]).reshape(-1, 2)
    hit = shapely.contains_xy(outline, pts[:, 0], pts[:, 1])
    if buildings is not None:
        hit |= shapely.contains_xy(buildings, pts[:, 0], pts[:, 1])
    return bool(hit.any())


def _facing_rank(door: roofs.Part, origin: tuple[float, float], outline, targets) -> tuple[int, float]:
    """#131: how well a drawn front door ("door" part, local metres) faces its street, read as front_door reads a wall
    (_facing, from the door's middle): (k, d) for the first of `targets` (public roads, roads, streets: best first)
    lying straight out in front of it within FRONT_REACH_M, d its distance to 0.1 m; (len(targets), inf) for none.
    Lower is better."""
    foot = np.asarray(door.verts)[:2, :2] + np.asarray(origin, dtype=float)
    dirs = steps._outward(foot, outline)
    if dirs is not None:
        mid, d = foot.mean(axis=0), np.array([-dirs[0][1], dirs[0][0]]) * 0.01  # _facing looks to the right of p0 -> p1
        for k, target in enumerate(targets):
            if target is not None and not target.is_empty:
                dist = float(_facing((mid - d)[None], (mid + d)[None], target, FRONT_REACH_M)[0])
                if math.isfinite(dist):
                    return k, round(dist, 1)
    return len(targets), math.inf


def _other_bays(outline: Polygon, point: tuple[float, float], foot: np.ndarray) -> list[tuple[tuple, np.ndarray]]:
    """#131: (point, foot) for each bay of a drawn door's wall but its own: points (BNG) on the outline whole bays
    (textures.BAY_M) along from the middle of the door's foot (`foot`, (2, 2) BNG), either way, while the outline runs
    on as the door's wall (every corner passed turning by less than roofs.RUN_TURN_DEG, as roofs._frames joins a run;
    unlike it, on across a change of wings' rows of windows, the same wall), nearest the door's point first (along the
    outline; two within roofs.TIE_M: the later along it), and the foot moved as far. A run lays its bays out BAY_M
    apart, so each point is in the next bay's middle and _door_on_run draws the door there (on that foot), or in the
    nearest bay that can hold it."""
    ring = orient(outline, 1.0).exterior
    xy = np.asarray(ring.coords)
    d = np.diff(xy, axis=0)
    length = np.hypot(*d.T)
    d, length = d[length > roofs.GRID_M], length[length > roofs.GRID_M]  # (roofs snaps the outline to GRID_M)
    if len(d) < 3:
        return []
    u = d / length[:, None]
    cos = math.cos(math.radians(roofs.RUN_TURN_DEG))
    at = np.concatenate([[0.0], np.cumsum(length)[:-1]])  # each corner along the ring (corner i starts edge i)
    corners = at[np.einsum("ij,ij->i", np.roll(u, 1, axis=0), u) < cos]  # those that end a run
    total = float(length.sum())
    foot = np.asarray(foot, dtype=float)
    s_door, s_point = ring.project(shapely.Point(*foot.mean(axis=0))), ring.project(shapely.Point(point))
    s_foot = [ring.project(shapely.Point(*p)) for p in foot]
    out = []
    for sign in (1, -1):
        for j in range(1, int(total / textures.BAY_M) + 1):
            # a corner between the door and this bay (the bay's own position included) ends the wall
            if ((sign * (corners - s_door)) % total <= j * textures.BAY_M).any():
                break
            s = (s_door + sign * j * textures.BAY_M) % total
            off = abs((s - s_point + total / 2) % total - total / 2)
            out.append((off, sign * j, s))
    out.sort(key=lambda c: c[0])
    for i in range(len(out) - 1):  # two as near the point within TIE_M: the later along the ring first
        if out[i + 1][0] - out[i][0] <= roofs.TIE_M and out[i + 1][1] > out[i][1]:
            out[i], out[i + 1] = out[i + 1], out[i]
    return [(tuple(ring.interpolate(s).coords[0]),
             np.array([ring.interpolate((f + j * textures.BAY_M) % total).coords[0] for f in s_foot]))
            for _, j, s in out]


DOORSTEP_M = 0.6  # a door's sill stands on the highest ground drawn this far in front of it (#94; steps.LANDING_M)


def door_ground(door: roofs.Part, origin: tuple[float, float], surface, drawn=None, outline=None) -> float:
    """The highest ground across a drawn front door (roofs.building_part_groups' "door" part, local metres): along
    its foot, from one jamb to the other (its first two corners: roofs._wall_bands lists the door foot first, and a
    building has one door). Read at 9 points, so where the ground peaks between them at a terrain triangle's edge
    the sill can sit up to a few cm low (10 doors by 1-3 cm in the nine regions).
    With the ground as drawn (`drawn`, steps.DrawnGround: the terrain and the street surfaces drawn on it, read from
    their own triangles, kerb caps included) and the building's outline, also the highest of it over a doorstep's
    depth in front (DOORSTEP_M, from steps.READ_M out: paving drawn up to a wall ends on it), at the same 9 points
    across (#94): read on the terrain alone, drawn paving stood over 424 sills by more than 5 cm, and ground raised
    against a wall (D74) climbed up to 0.55 m over a sill within a doorstep of it. Over a street surface the sill
    stands steps.CLEAR_M higher, so a landing under it stands clear of the paving (D83); level with it, 29 treads
    stood within 2 cm over part of a pavement."""
    foot = np.asarray(door.verts)[:2, :2] + np.asarray(origin, dtype=float)
    q = foot[0] + np.linspace(0.0, 1.0, 9)[:, None] * (foot[1] - foot[0])
    on_wall = float(np.max(surface.sample(q[:, 0], q[:, 1])))
    dirs = steps._outward(foot, outline) if drawn is not None and outline is not None else None
    if dirs is None:
        return on_wall
    ds = np.arange(steps.READ_M, DOORSTEP_M + steps.READ_M / 2, steps.READ_M)
    pts = (q[None, :, :] + ds[:, None, None] * dirs[0]).reshape(-1, 2)
    terrain = float(np.max(drawn.ground.sample(pts[:, 0], pts[:, 1])))
    street = float(np.max(drawn.streets(pts[:, 0], pts[:, 1])))  # -inf where none is drawn
    return max(on_wall, terrain, street + steps.CLEAR_M)


def has_windows(way: Way) -> bool:
    return way.tags.get("building", "yes") not in NO_WINDOWS


def is_shop(way: Way, shops: frozenset[int] = frozenset()) -> bool:
    """Tagged as one (`shop`, a retail building, or a shop's trade on its own way: an amenity of SHOP_AMENITIES, as
    Greggs and The Grill are, #148), or a shop/cafe/pub/bank point lies inside it (`shops`, from build)."""
    return (way.id in shops or "shop" in way.tags or way.tags.get("building") in SHOP_BUILDINGS
            or way.tags.get("amenity") in SHOP_AMENITIES)


def building_roof(way: Way, surface: TerrainSurface, fitted: dict[int, roofs.Roof]) -> roofs.Roof:
    if way.id in fitted:
        return fitted[way.id]
    ring = np.asarray(way.polygon().exterior.coords)
    return roofs.default_roof(way, float(np.median(surface.sample(ring[:, 0], ring[:, 1]))))


def building_meshes(ways: list[Way], region: Region, surface: TerrainSurface,
                    fitted: dict[int, roofs.Roof] | None = None,
                    override: str | None = None, shops: frozenset[int] = frozenset(),
                    street=None, roads=None, public=None, stats: dict | None = None,
                    seen: dict[int, aerial.Seen] | None = None,
                    choices: dict[int, tuple[str, str]] | None = None,
                    walls: dict[int, str] | None = None, drawn=None,
                    doors: dict | None = None) -> list[trimesh.Trimesh]:
    """One mesh per material (walls incl. floors, roofs). `fitted` holds LIDAR roofs by way id;
    buildings without one get tag/default heights. `override` forces one material for walls and
    roof (landmarks: the whole building stays highlighted). street: the street and path surfaces, roads: the
    carriageways (BNG, not cut to the region, so a road across a seam still counts): a house gets its front door
    on its front wall (front_door), a shop its shopfronts only on walls facing a street (one drawing none: a front
    door as a house, unless a blank band, #148), and both count their storeys from the ground at the front (#0026).
    stats: gets "front_doors", the doors drawn, and "doors_kept_low", those whose sill could not rise to the ground
    across them (`door_ground`); "shopfronts", the buildings drawing one; "storeys_recounted", those whose storeys are
    counted over their door's sill on the bare ground, under their floor, and "storeys_recount_refused", those kept as
    they were because that moved their door (#153). seen: roofs seen in the aerial photo by
    way id (roof_choice). choices: roof materials by way id (roof_choices: semis matched, #63);
    a way not in it takes its own roof_choice. walls: wall kinds by way id (wall_choices: semis matched); a way not in
    it takes its own wall_material. drawn: the ground as drawn, streets on the terrain (steps.DrawnGround), which front
    steps are planned on (#92; default `surface`). doors: gets each drawn front door by way id, as (its foot: its sill's
    two ends, (2, 2) BNG; its flight's footprint (BNG) or None), which parked cars keep clear of (cars.py, #157)."""
    fitted, seen, choices, walls = fitted or {}, seen or {}, choices or {}, walls or {}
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
    targets = (public, roads, street)  # what a front door faces, best first (front_door, _facing_rank)

    def wall_ground(x, y):  # local metres -> the ground's height there (#88: no window drawn under it)
        return surface.sample(np.asarray(x, float) + ox, np.asarray(y, float) + oy)

    def street_wall(p0, p1):  # local metres -> faces a street?
        a, b = np.array([[p0[0] + ox, p0[1] + oy]]), np.array([[p1[0] + ox, p1[1] + oy]])
        return bool(np.isfinite(_facing(a, b, street, SHOP_REACH_M)[0]))

    outlines = [w.polygon() for w in ways]
    near_tree, flights = shapely.STRtree(outlines), []
    bare = None if drawn is None else steps.DrawnGround(drawn.ground, [], (ox, oy))  # the ground with no street on it

    for k, way in enumerate(ways):
        # The ground along every wall, not just at the corners: it dips between them (a 0.5 m gap under the Police
        # Station's wall at the town-centre|new-town seam).
        ring = np.asarray(way.polygon().exterior.segmentize(WALL_STEP_M).coords)
        lowest = float(surface.sample(ring[:, 0], ring[:, 1]).min())
        base = lowest - BUILDING_SINK_M
        roof = building_roof(way, surface, fitted)
        facade = override is None and has_windows(way)
        shop = facade and is_shop(way, shops)
        front = (front_door(way, roads, street, public) if (facade and (street is not None or roads is not None))
                 else None)
        # The ground floor is at the street, not at the lowest corner: on a slope the front door would be buried.
        floor_z = max(lowest, float(surface.sample(*front))) if front else lowest
        door = None if shop else front
        wall = override or walls.get(way.id) or wall_material(way, roof, shops)

        def parts(floor, at=None, count=None):  # the building drawn with its floor at `floor`, its door at `at`
            # (default `door`); its storeys counted over `count` (default its floor, #153)
            return roofs.building_part_groups(way.polygon(), roof, base, (ox, oy), floor_z=floor, facade=facade,
                                              shop_band=textures.SHOP_BAND_M if shop else None,
                                              street_wall=street_wall if street is not None else None,
                                              door=door if at is None else at, clad=wall in textures.UPPER,
                                              wall_ground=wall_ground if facade else None, count_from=count)
        g = parts(floor_z)
        # #148: a shop draws its shopfronts only on the walls facing a street of wings tall enough for the shop band.
        # One that draws none, and has no band at all (one storey: Maximum Diner, Millets) or a wall facing a street
        # (only its low wing on the street: Amira's Kitchen), is drawn as any building with windows, its front door
        # included, not with no way in. One with a band and no wall facing a street keeps its blank band (#154).
        if shop and not len(g["shopfront"].faces) and (
                not roofs.shop_band_fits(roof, floor_z, textures.SHOP_BAND_M) or _faces_street(way.polygon(), street)):
            shop, door = False, front
            g = parts(floor_z)
        if stats is not None and len(g["shopfront"].faces):
            stats["shopfronts"] = stats.get("shopfronts", 0) + 1  # drawn, not every shop: the manifest's count
        # #91: a door drawn against a building (the next house's wall: front_door's wall shares it) goes to the next
        # best wall; with none free it stays where it was, counted. Then its floor follows it (below). #131: but to a
        # free bay of its own wall (_other_bays: nearest its point first; each bay tested where its door would be drawn
        # before it is drawn, then as drawn) where that faces its street as well as the next wall's (_facing_rank), the
        # floor following it from where it was: moved off its wall, town-centre 420045089's door took the floor up
        # 2.78 m, and its old wall's ground-floor windows went under it.
        if door is not None and len(g["door"].faces):
            near = [outlines[j] for j in near_tree.query(outlines[k].buffer(FRONT_CLEAR_M)) if j != k]
            near = shapely.union_all(near) if near else None
            if _walled(g["door"], (ox, oy), outlines[k], near):
                kept, own = (front, floor_z, g), None
                for q, foot_q in _other_bays(outlines[k], front, g["door"].verts[:2, :2] + (ox, oy)):
                    if _walled_at(foot_q, outlines[k], near):  # (every bay of a party wall: not drawn)
                        continue
                    g_q = parts(floor_z, q)
                    if len(g_q["door"].faces) and not _walled(g_q["door"], (ox, oy), outlines[k], near):
                        own = (q, floor_z, g_q)
                        break
                found, skipped = None, [front]
                while found is None and (door := front_door(way, roads, street, public, skip=skipped)) is not None:
                    floor_z = max(lowest, float(surface.sample(*door)))
                    g = parts(floor_z)
                    if len(g["door"].faces) and not _walled(g["door"], (ox, oy), outlines[k], near):
                        found = (door, floor_z, g)
                    skipped.append(door)
                key = "front_doors_walled" if found is None else "front_doors_moved"
                # the free bay of its own wall, unless the next best wall faces its street better (#131: a terrace
                # house's door front_door read through its neighbour is in its row with theirs, not on the stagger)
                if own is not None and (found is None or _facing_rank(own[2]["door"], (ox, oy), outlines[k], targets)
                                        <= _facing_rank(found[2]["door"], (ox, oy), outlines[k], targets)):
                    found, key = own, "front_doors_rebayed"
                door, floor_z, g = found or kept
                if stats is not None:
                    stats[key] = stats.get(key, 0) + 1
        # And a door's sill is on the highest ground across the door as drawn, not only at its point: ground sloping
        # along the front wall, or raised against it (#73), buried 1,286 sills by more than 5 cm, up to 0.945 m. The
        # door is drawn in its wall's bay nearest the point, up to a bay or more from it (#80), so the floor follows
        # the drawn door down as well as up (else 50 sills stood over 0.1 m above their ground, up to 0.55 m); a new
        # floor can move the door (storeys count from it, and with them which wing's walls run on as one), so this is
        # repeated until it stays; where it goes back and forth between two bays, the floor tried whose door is not
        # buried and stands least over its ground. Unless the higher floor leaves no storey under the eaves for the
        # door: then the door stays where it was. The ground is the ground as drawn, paving included, at the door and
        # over a doorstep in front of it (door_ground, #94); a flight fills under the sill where that leaves it high.
        if door is not None and len(g["door"].faces):
            def sill_of(parts_, drawn_=drawn):  # on the ground as drawn, over a doorstep in front (#94)
                return max(lowest, door_ground(parts_["door"], (ox, oy), surface, drawn_, outlines[k]))
            tried = [(floor_z, g)]
            for _ in range(DOOR_TRIES):
                sill = sill_of(g)
                if abs(sill - floor_z) <= 1e-6:
                    break
                moved = parts(sill)
                if not len(moved["door"].faces):
                    # raised to the ground as drawn, the door has no storey under the eaves: on the terrain alone, as
                    # D74 had it, if that leaves one (#94)
                    on_terrain = sill_of(g, None)
                    lower = parts(on_terrain) if floor_z + 1e-6 < on_terrain < sill - 1e-6 else None
                    if lower is not None and len(lower["door"].faces):
                        floor_z, g = on_terrain, lower
                        if stats is not None:
                            stats["doors_on_terrain"] = stats.get("doors_on_terrain", 0) + 1
                    elif sill > floor_z and stats is not None:
                        stats["doors_kept_low"] = stats.get("doors_kept_low", 0) + 1
                    break
                floor_z, g = sill, moved
                tried.append((floor_z, g))
            else:
                standing = [(f - sill_of(t), f, t) for f, t in tried]
                standing = [x for x in standing if x[0] >= -1e-6]
                if standing:
                    _, floor_z, g = min(standing, key=lambda x: x[0])
            # #153: its storeys are counted over the sill its door would have on the ground alone, not over the paving
            # drawn on it (its floor stays there): 0.15 m of paving before a door turned a row of windows in 24 of
            # town-centre's 1,968 buildings, 171 Framfield Road's when #97 took the paving away. Only where its door
            # stays put: the new storey height can part the walls its door's bay ran over (their heads no longer alike,
            # roofs._door_on_run) and move the door to another bay, off the ground its floor and flight were found on
            # (nursery-lane 452763465: 2.75 m along its wall, the flight of 1.95 m under it lost).
            if bare is not None and len(g["door"].faces):
                count = sill_of(g, bare)
                if count < floor_z - 1e-6:
                    recounted = parts(floor_z, count=count)
                    stays = len(recounted["door"].faces) and np.allclose(
                        recounted["door"].verts[:2, :2], g["door"].verts[:2, :2], rtol=0.0, atol=1e-6)
                    if stays:
                        g = recounted
                    if stats is not None:
                        key = "storeys_recounted" if stays else "storeys_recount_refused"
                        stats[key] = stats.get(key, 0) + 1
        groups.setdefault(wall, []).append(g["plain"])
        if len(g["ground"].faces):  # a clad house's plain walls below its first floor: its ground storey's brick (#84)
            groups.setdefault(textures.ground_wall(wall), []).append(g["ground"])
        if facade:
            groups.setdefault(f"facade_{wall}", []).append(g["facade"])
            groups.setdefault(_pick(way, 13, SHOP_MIX), []).append(g["shopfront"])
            groups.setdefault(f"door_{textures.ground_wall(wall)}_{_pick(way, 17, DOOR_MIX)}", []).append(g["door"])
            if stats is not None and len(g["door"].faces):
                stats["front_doors"] = stats.get("front_doors", 0) + 1
            foot = g["door"].verts[:2, :2] + (ox, oy) if len(g["door"].faces) else None
            if doors is not None and foot is not None:
                doors[way.id] = (foot, None)
            if foot is not None and steps.needed(foot, floor_z, surface if drawn is None else drawn, outlines[k]):
                if stats is not None:
                    stats["front_doors_over_ground"] = stats.get("front_doors_over_ground", 0) + 1
                reach = shapely.box(*foot.min(0), *foot.max(0)).buffer(steps.REACH_M)
                near = [outlines[j] for j in near_tree.query(reach) if j != k]  # other buildings a flight could meet
                flights.append(steps.plan(way.id, foot, floor_z, outlines[k], surface, roads, street,
                                          shapely.union_all(near) if near else None, BUILDING_SINK_M, drawn))
        material = choices[way.id][0] if way.id in choices else roof_material(way, roof, seen.get(way.id))
        groups.setdefault(override or material, []).append(g["roof"])
        groups.setdefault(override or "roof_felt", []).append(g["roof_flat"])  # flat parts of any roof: felt
        # #95: slopes too low for tiles are felt, or profiled sheet on a big building that is no house (a supermarket, a
        # unit, a school; a big house's low roof is felt: the review found The Quarry House all sheet)
        sheet_roof = way.polygon().area > METAL_MIN_M2 and not _house_kind(way, shops)
        low_cover = "roof_metal" if sheet_roof else "roof_felt"
        low_part = g["roof_low"]
        if len(low_part.faces):
            low_tris = low_part.verts[low_part.faces]
            low_m2 = 0.5 * float(np.linalg.norm(np.cross(low_tris[:, 1] - low_tris[:, 0],
                                                         low_tris[:, 2] - low_tris[:, 0]), axis=1).sum())
            if low_m2 < LOW_SPECK_M2:  # a speck of low slope goes with the roof round it, not a material of its own
                low_cover = material
        groups.setdefault(override or low_cover, []).append(low_part)
        if (cap_material := textures.ridge_of(material)) is not None:  # its ridges' and hips' caps
            groups.setdefault(override or cap_material, []).append(roofs.ridge_caps(way.polygon(), roof, (ox, oy)))
    flights, trimmed, touching = steps.apart([f for f in flights if f is not None])
    groups.setdefault("paving", []).extend(steps.part(f, (ox, oy)) for f in flights if f.treads)
    if doors is not None:
        for f in flights:
            if f.treads and f.way_id in doors:
                doors[f.way_id] = (doors[f.way_id][0], f.footprint())
    if stats is not None:  # drawn; short of the ground; none (no room for even a doorstep, or a pavement at the sill)
        counts = {"front_steps": sum(bool(f.treads) for f in flights),
                  "front_steps_short": sum(bool(f.short and f.treads) for f in flights),
                  "front_steps_none": sum(not f.treads for f in flights),
                  "front_steps_trimmed": trimmed, "front_steps_touching": touching}
        for key, n in counts.items():
            stats[key] = stats.get(key, 0) + n
    out = []
    for material in sorted(groups):
        joined = roofs.Part.join(groups[material])
        if len(joined.faces):
            out.append(_from_part(joined, material))
    return out
