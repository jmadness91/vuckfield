"""Low-detail ground round the world, so the horizon is land and not the sky's empty lower half (#17).

Rings of coarse EA LIDAR DTM (the same OGL source as the regions, resampled by the EA's WCS) out to RINGS' reach
beyond the world's regions. Each ring has a hole where the finer layer is (the regions' drawn terrain, then the finer
ring), so it can never stand above it. Along that layer's outline the ring takes the layer's own edge heights,
lowered where the layer dips between two ring vertices (a straight ring edge would stand above the dip), and a skirt
hangs from the layer's edge to just below the ring, facing out, so a crack between them shows ground, not sky.
Heights away from the outline are the WCS resample, which picks single 1 m pixels (up to 7 m off a cell's mean), so
the first version, sunk under the finer layers by fixed drops, still stood up to 3 m above a region and 20 m above
the finer ring (reviewer, 2026-12-07). Boxes are snapped to the next ring's cell, so every outline lies on grid lines.
Where a region draws ground past the world's edge under an edge building (its apron, #20, D41), the finest ring's
cells there are lowered under it.

    python -m vuckfield surround   ->  build/world/surround.glb + surround.json (local metres from the world origin)

The Unreal importer places it in the world level only. A separate command, not part of `world`: it downloads,
and CI (offline, seeded per region) has no surround data.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
import shapely.geometry
import trimesh

from . import ground as ground_colour
from . import meshes, sources, world
from .build import _export
from .region import CACHE_DIR, Region
from .terrain import Terrain

SURROUND_VERSION = 3  # 3: under the regions' aprons (#20); holes in the regions' union get an edge too
APRON_STEP_M = 0.5    # how finely the ring is checked against an apron (its triangles are 2 m)
OUTLINE_MARGIN_M = 0.05  # a ring's outline vertices sit this far below the finer layer's edge
SKIRT_BELOW_M = 1.0      # a skirt reaches this far below the ring's edge
REGION_OUTLINE_STEP_M = 1.0  # the regions' edge is walked at 1 m: exact, as it is straight between its 2 m vertices


@dataclass(frozen=True)
class Ring:
    cell_m: float   # grid spacing
    reach_m: float  # how far beyond the world's regions
    uv_scale: float = 1.0  # its grass drawn this many times larger: past 5 km only the grass's mean shows, and the
                           # outer ring's UVs (16.6 km at 1.4 m a tile) stay within test_unreal_contract.UV_MAX


# Reaches stop short of the coast (Seaford is ~21 km south of the town): the DTM has no data on the sea, and filled
# gaps would draw the Channel as land.
RINGS = (Ring(25.0, 1000.0), Ring(100.0, 5000.0), Ring(400.0, 15000.0, 4.0))


class Grid(meshes.TerrainSurface):
    """Heights on a regular grid, sampled on the same two triangles per cell as the drawn mesh."""

    def __init__(self, es: np.ndarray, ns: np.ndarray, Z: np.ndarray):
        self.es, self.ns, self.Z = es, ns, Z  # rows run south -> north
        self.E, self.N = np.meshgrid(es, ns)
        self.spacing = float(es[1] - es[0])


@dataclass
class Layer:
    """A ring: its grid, which cells it draws, and the skirts along the finer layer's outline."""
    box: tuple
    grid: Grid
    keep: np.ndarray                 # (rows - 1, cols - 1): cells outside the finer layer
    skirts: list[tuple[np.ndarray, np.ndarray, np.ndarray]]  # (points (k, 2), top z, bottom z) per outline loop
    colours: np.ndarray | None = None       # (rows, cols, 4) uint8: each grid vertex's colour (ground.py's COLOR_0)
    skirt_colours: list[np.ndarray] | None = None  # (k, 4) per skirt: the finer layer's edge colour at its points


def _snap_out(box, step):
    w, s, e, n = box
    return (math.floor(w / step) * step, math.floor(s / step) * step, math.ceil(e / step) * step, math.ceil(n / step) * step)


def ring_boxes(region_boxes: list[tuple[float, float, float, float]], rings=RINGS):
    """Each ring's (west, south, east, north): the regions' extent plus its reach, snapped out to its own cell and
    the next ring's, so the next ring's grid has vertices on this ring's outline."""
    w = min(b[0] for b in region_boxes)
    s = min(b[1] for b in region_boxes)
    e = max(b[2] for b in region_boxes)
    n = max(b[3] for b in region_boxes)
    out = []
    for i, ring in enumerate(rings):
        box = (w - ring.reach_m, s - ring.reach_m, e + ring.reach_m, n + ring.reach_m)
        step = rings[i + 1].cell_m if i + 1 < len(rings) else ring.cell_m
        out.append(_snap_out(box, math.lcm(int(ring.cell_m), int(step))))
    return out


def outline_loops(geom) -> list[np.ndarray]:
    """Every boundary of the layer, the layer on its left (exteriors counter-clockwise, holes clockwise), as closed
    (k, 2) corner arrays. A hole (regions round an unbuilt block) gets the same edge and skirt as the outside."""
    polys = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    out = []
    for p in polys:
        p = shapely.geometry.polygon.orient(p, 1.0)
        out += [np.asarray(p.exterior.coords)] + [np.asarray(ring.coords) for ring in p.interiors]
    return out


def densify(loop: np.ndarray, step: float) -> np.ndarray:
    """Points every `step` along a closed loop whose edge lengths are multiples of step; last point = first."""
    pts = []
    for a, b in zip(loop[:-1], loop[1:]):
        k = int(round(math.dist(a, b) / step))
        if k:
            pts.append(a + (b - a) * (np.arange(k) / k)[:, None])
    return np.vstack(pts + [loop[:1]])


def outline(loop: np.ndarray, cell: float, fine: float, profile):
    """Along one outline loop of the finer layer: the fine points, their heights (the layer's edge), the ring's
    vertex indices among them, the ring's heights there (the edge, lowered by the largest dip under a straight ring
    edge either side, then OUTLINE_MARGIN_M) and the ring's own edge height at every fine point."""
    pts = densify(loop, fine)
    top = profile(pts[:, 0], pts[:, 1])
    k = int(round(cell / fine))
    idx = np.arange(0, len(pts), k)
    if idx[-1] != len(pts) - 1:
        raise ValueError(f"outline not on the {cell:g} m grid")
    lower = np.zeros(len(idx))
    for s, (i0, i1) in enumerate(zip(idx[:-1], idx[1:])):
        t = np.linspace(0.0, 1.0, i1 - i0 + 1)
        sag = max(0.0, float((top[i0] * (1 - t) + top[i1] * t - top[i0:i1 + 1]).max()))
        lower[s], lower[s + 1] = max(lower[s], sag), max(lower[s + 1], sag)
    lower[0] = lower[-1] = max(lower[0], lower[-1])  # the loop's first and last vertex are one point
    ring_z = top[idx] - lower - OUTLINE_MARGIN_M
    edge = np.interp(np.arange(len(pts)), idx, ring_z)
    return pts, top, idx, ring_z, edge


def edge_colours(fine_colours: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """The colour at each ring vertex on an outline (idx into a loop's fine points, the loop closed): the fine
    points' colours between its two neighbours, weighted as the ring's triangles spread its own (a tent), so the
    ring carries the finer layer's edge on average, not its colour at one point."""
    c = fine_colours.astype(np.float64)
    k = len(c) - 1  # the loop's last fine point (and ring vertex) is its first
    u = np.asarray(idx[:-1])
    out = np.zeros((len(u), c.shape[1]))
    for i, at in enumerate(u):
        lo = u[i - 1] if i > 0 else u[-1] - k  # the neighbouring ring vertices, round the loop
        hi = u[i + 1] if i + 1 < len(u) else u[0] + k
        span = np.arange(lo, hi + 1)
        wgt = np.where(span <= at, (span - lo) / max(at - lo, 1), (hi - span) / max(hi - at, 1))
        out[i] = (c[span % k] * wgt[:, None]).sum(axis=0) / wgt.sum()
    return np.round(np.vstack([out, out[:1]])).astype(np.uint8)


def ring_layer(box, ring: Ring, terrain: Terrain, finer: shapely.Geometry, profile, fine: float,
               under: list[tuple[tuple, object]] = (), colour_profile=None) -> Layer:
    """The ring over `box`: heights from `terrain`, a hole where `finer` is, its outline on the finer edge.
    under: [(BNG box, height sampler)] of ground drawn past the finer layer's edge (a region's apron under an edge
    building, #20). Every corner of the cells over such a box drops by the same amount: the most the ring stands
    above that ground anywhere in the box (read every APRON_STEP_M), plus OUTLINE_MARGIN_M. A uniform drop lowers
    those whole cells by exactly that, so the ring ends under the ground by the least it must (not to the box's
    lowest point, which dug pits up to 5.9 m beside edge buildings, below the apron's own 3 m skirt: reviewer).
    colour_profile(e, n) -> (k, 4) uint8: the finer layer's colour at points on its edge (ground.py; default the
    countryside's): the ring's outline vertices take it (edge_colours), the rest the countryside's."""
    west, south, east, north = box
    es = np.arange(west, east + ring.cell_m / 2, ring.cell_m)
    ns = np.arange(south, north + ring.cell_m / 2, ring.cell_m)
    E, N = np.meshgrid(es, ns)
    Z = terrain.sample(E, N)
    on_outline = np.full(Z.shape, np.inf)
    min_wl = 2 * ring.cell_m  # noise shorter than two cells would alias on the ring's vertices
    colours = ground_colour.countryside(E.ravel(), N.ravel(), min_wl).reshape(*E.shape, 4)
    colour_profile = colour_profile or (lambda e, n: ground_colour.countryside(e, n, min_wl))
    outlines, skirt_colours = [], []
    for loop in outline_loops(finer):
        pts, top, idx, ring_z, _ = outline(loop, ring.cell_m, fine, profile)
        col = np.rint((pts[idx, 0] - west) / ring.cell_m).astype(int)
        row = np.rint((pts[idx, 1] - south) / ring.cell_m).astype(int)
        np.minimum.at(on_outline, (row, col), ring_z)
        outlines.append((pts, top))
        fine_colours = colour_profile(pts[:, 0], pts[:, 1])
        colours[row, col] = edge_colours(fine_colours, idx)
        skirt_colours.append(fine_colours)
    Z = np.where(np.isfinite(on_outline), on_outline, Z)
    for (w, s, e, n), ground in under:
        j0, j1 = max(int(np.floor((w - west) / ring.cell_m)), 0), int(np.ceil((e - west) / ring.cell_m))
        i0, i1 = max(int(np.floor((s - south) / ring.cell_m)), 0), int(np.ceil((n - south) / ring.cell_m))
        pe, pn = np.meshgrid(np.arange(w, e + APRON_STEP_M / 2, APRON_STEP_M), np.arange(s, n + APRON_STEP_M / 2, APRON_STEP_M))
        over = float((Grid(es, ns, Z).sample(pe, pn) - ground(pe, pn)).max())
        if over > -OUTLINE_MARGIN_M:
            Z[i0:i1 + 1, j0:j1 + 1] -= over + OUTLINE_MARGIN_M
    grid = Grid(es, ns, Z)
    # Skirts last: from the finer edge down to below the ring's edge as finally lowered.
    skirts = [(pts, top, np.minimum(top, grid.sample(pts[:, 0], pts[:, 1])) - SKIRT_BELOW_M) for pts, top in outlines]
    h = ring.cell_m / 2
    keep = ~shapely.contains_xy(finer, E[:-1, :-1] + h, N[:-1, :-1] + h)
    return Layer(box, grid, keep, skirts, colours, skirt_colours)


def ring_mesh(layer: Layer, origin: tuple[float, float], uv_scale: float = 1.0) -> trimesh.Trimesh:
    """The kept cells (two triangles each, split as Grid.sample splits them) and the skirts, in local metres; the
    grass uv_scale times its size (Ring.uv_scale)."""
    g = layer.grid
    idx = np.arange(g.E.size).reshape(g.E.shape)
    a, b = idx[:-1, :-1][layer.keep], idx[:-1, 1:][layer.keep]
    c, d = idx[1:, :-1][layer.keep], idx[1:, 1:][layer.keep]
    faces = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])  # counter-clockwise from above
    used, faces = np.unique(faces, return_inverse=True)
    faces = faces.reshape(-1, 3)
    verts = [np.column_stack([g.E.ravel()[used], g.N.ravel()[used], g.Z.ravel()[used]])]
    # In metres from the world origin, not BNG: BNG metres are ~94,000 grass tiles, past float16 (Unreal's default
    # UV store, #102) and coarse even in float32 for sampling (a 1/90 tile step at 94,000). From the origin moved to a
    # whole tile, so the rings' grass lines up with the regions' (theirs from BNG, the glb keeping them small).
    tile = meshes._tile("grass")
    anchor = np.round(np.asarray(origin, dtype=np.float64) / tile) * tile
    uv = [(verts[0][:, :2] - anchor) / uv_scale]
    colours = None if layer.colours is None else [layer.colours.reshape(-1, 4)[used]]
    n = len(verts[0])
    for s, (pts, top, bottom) in enumerate(layer.skirts):  # vertical strips facing out (the layer on the loop's left)
        k = len(pts)
        verts.append(np.vstack([np.column_stack([pts, top]), np.column_stack([pts, bottom])]))
        if colours is not None:
            colours += [layer.skirt_colours[s]] * 2
        # Along the skirt: east + north from the anchor, as the ground's UVs. Every outline runs east-west or
        # north-south (boxes), so this changes by a metre a metre all round the loop with no seam, and stays as small
        # as the ground's own. Measured along the loop from its middle (#102), the 100 m ring's skirt reached 8,357 tiles
        # once budletts joined (D32.2), past UV_MAX: an outline runs tens of km.
        along = (pts[:, 0] - anchor[0]) + (pts[:, 1] - anchor[1])
        uv.append(np.vstack([np.column_stack([along, top]), np.column_stack([along, bottom])]) / uv_scale)
        i = np.arange(k - 1) + n
        faces = np.vstack([faces, np.column_stack([i, i + k, i + 1]), np.column_stack([i + 1, i + k, i + k + 1])])
        n += 2 * k
    v = np.vstack(verts)
    v[:, 0] -= origin[0]
    v[:, 1] -= origin[1]
    return meshes._finish(trimesh.Trimesh(v, faces, process=False), "grass", uv_m=np.vstack(uv),
                          colours=None if colours is None else np.vstack(colours))


def regions_profile(regions: list[Region], surface_for):
    """Height of the regions' drawn terrain at points on their outline (each point from a region holding it)."""
    surfaces = [(r, surface_for(r)) for r in regions]

    def profile(e, n):
        z = np.full(np.shape(e), np.nan)
        for r, s in surfaces:
            m = np.isnan(z) & (e >= r.min_e) & (e <= r.max_e) & (n >= r.min_n) & (n <= r.max_n)
            z[m] = s.sample(e[m], n[m])
        if np.isnan(z).any():
            raise ValueError("an outline point lies in no region")
        return z
    return profile


def check_aligned(regions: list[Region], rings=RINGS) -> None:
    """Region outlines must lie on the finest ring's grid lines, and their terrain's edge vertices on the 1 m walk."""
    bad = [r.id for r in regions if any(v % rings[0].cell_m for v in (r.min_e, r.min_n, r.max_e, r.max_n))
           or r.mesh_spacing_m % REGION_OUTLINE_STEP_M
           or (r.max_e - r.min_e) % r.mesh_spacing_m or (r.max_n - r.min_n) % r.mesh_spacing_m]  # mesh to the edge
    if bad:
        raise ValueError(f"regions {bad}: bbox not on a {rings[0].cell_m:g} m grid, which the surround needs (#17)")


def apron_grounds(regions: list[Region], surface_for, aprons: dict[str, list]) -> list[tuple[tuple, object]]:
    """[(box, height sampler)] of each region's apron patches (manifest terrain_apron.boxes_bng, #20); the sampler
    is the region's drawn ground, its grid carried on past its edge (surface_for gives that, GroundBeyond)."""
    return [(tuple(b), surface_for(r).sample) for r in regions for b in aprons.get(r.id, [])]


def regions_colour(regions: list[Region], colour_for):
    """The regions' ground colour (COLOR_0) at points on their outline (each point from a region holding it)."""
    grounds = [(r, colour_for(r)) for r in regions]

    def colour(e, n):
        out = np.zeros((len(e), 4), np.uint8)
        todo = np.ones(len(e), bool)
        for r, g in grounds:
            m = todo & (e >= r.min_e) & (e <= r.max_e) & (n >= r.min_n) & (n <= r.max_n)
            out[m] = g.colours(e[m], n[m])
            todo &= ~m
        if todo.any():
            raise ValueError("an outline point lies in no region")
        return out
    return colour


def ring_colour(layer: Layer):
    """A ring's colour at points on its outer edge (its grid's vertex colours, interpolated as its triangles do)."""
    def colour(e, n):
        g, c = layer.grid, layer.colours.astype(np.float64)
        rows, cols = g.Z.shape
        fx = np.clip((e - g.es[0]) / g.spacing, 0, cols - 1.000001)
        fy = np.clip((n - g.ns[0]) / g.spacing, 0, rows - 1.000001)
        j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
        fx, fy = (fx - j)[:, None], (fy - i)[:, None]
        a, b, cc, d = c[i, j], c[i, j + 1], c[i + 1, j], c[i + 1, j + 1]
        lower = a + fx * (b - a) + fy * (d - b)  # as Grid.sample splits a cell (SW-NE)
        upper = a + fy * (cc - a) + fx * (d - cc)
        return np.round(np.where(fx >= fy, lower, upper)).astype(np.uint8)
    return colour


def layers(regions: list[Region], terrain_for, surface_for, aprons: dict[str, list] | None = None,
           colour_for=None) -> list[Layer]:
    """One Layer per ring, finest first. aprons: {region id: [BNG box]} of ground drawn past the world's edge.
    colour_for(region) -> its ground.Ground (the colours its terrain draws), so the finest ring meets them."""
    check_aligned(regions)
    finer = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in regions])
    profile, fine = regions_profile(regions, surface_for), REGION_OUTLINE_STEP_M
    colour = regions_colour(regions, colour_for) if colour_for else None
    under = apron_grounds(regions, surface_for, aprons or {})
    out = []
    for ring, box in zip(RINGS, ring_boxes([(r.min_e, r.min_n, r.max_e, r.max_n) for r in regions])):
        layer = ring_layer(box, ring, terrain_for(box, ring.cell_m), finer, profile, fine, under, colour)
        out.append(layer)
        finer, profile, fine, under, colour = shapely.box(*box), layer.grid.sample, ring.cell_m, [], ring_colour(layer)
    return out


def built_aprons(regions: list[Region]) -> dict[str, list]:
    """Each region's apron patches from its built manifest (the surround is built after the regions)."""
    out = {}
    for r in regions:
        path = r.build_dir / "manifest.json"
        if not path.exists():
            raise FileNotFoundError(f"region {r.id} is not built: python -m vuckfield build {r.id}")
        out[r.id] = json.loads(path.read_text()).get("terrain_apron", {}).get("boxes_bng", [])
    return out


def fetch(box, cell_m: float, refresh: bool = False) -> Path:
    """The EA DTM over `box`, resampled by the WCS to cell_m (SCALEFACTOR): tens of km at 400 m is ~100 KB."""
    west, south, east, north = box
    dest = CACHE_DIR / "surround" / f"dtm_{cell_m:g}m_{west:.0f}_{south:.0f}_{east:.0f}_{north:.0f}.tif"
    if dest.exists() and not refresh:
        return dest
    m = cell_m  # one cell beyond the box, so bilinear samples on the outline have data on both sides
    params = [
        ("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
        ("CoverageId", sources.EA_DTM_COVERAGE), ("format", "image/tiff"),
        ("subset", f"E({west - m:.0f},{east + m:.0f})"), ("subset", f"N({south - m:.0f},{north + m:.0f})"),
        ("SCALEFACTOR", f"{1.0 / cell_m:g}"),
    ]
    return sources._download(sources.EA_WCS_URL, params, dest)


def default_sources(refresh: bool = False):
    """(terrain_for, surface_for): the EA's WCS resample per ring; each region's drawn terrain from its 1 m DTM, its
    grid carried on past the edge as far as its apron can reach (meshes.GroundBeyond)."""
    def surface_for(r):
        t = Terrain.from_geotiff(sources.fetch_dtm(r))
        return meshes.GroundBeyond(r, meshes.TerrainSurface(r, t), t)
    return (lambda box, cell: Terrain.from_geotiff(fetch(box, cell, refresh))), surface_for


def build(definition: dict | None = None, out_dir: Path = world.WORLD_BUILD, refresh: bool = False,
          terrain_for=None, surface_for=None, aprons=None, colour_for=None) -> dict:
    """terrain_for(box, cell_m) -> Terrain; surface_for(region) -> its drawn terrain (default_sources); aprons:
    {region id: [BNG box]} (default: the built manifests); colour_for(region) -> its ground.Ground (default: from its
    OSM download, as its build reads it). Tests pass synthetic ones."""
    definition = definition or world.load_definition()
    origin = (definition["origin_bng"]["e"], definition["origin_bng"]["n"])
    regions = [Region.load(rid) for rid in definition["regions"]]
    default_terrain, default_surface = default_sources(refresh)
    aprons = built_aprons(regions) if aprons is None else aprons
    rings_ = layers(regions, terrain_for or default_terrain, surface_for or default_surface, aprons,
                    colour_for or (lambda r: ground_colour.for_region(r, sources.fetch_osm(r))))
    parts = [ring_mesh(layer, origin, ring.uv_scale) for ring, layer in zip(RINGS, rings_)]
    rings = [{"cell_m": ring.cell_m, "box_bng": list(layer.box), "triangles": len(part.faces)}
             for ring, layer, part in zip(RINGS, rings_, parts)]
    out_dir.mkdir(parents=True, exist_ok=True)
    info = _export(parts, out_dir / "surround.glb", "Surround")
    manifest = {"surround_version": SURROUND_VERSION, "world": definition["id"], "origin_bng": definition["origin_bng"],
                "regions": list(definition["regions"]),  # the importer refuses a surround made for other regions
                **info, "rings": rings, "collision": True,
                "source": "Environment Agency LIDAR Composite DTM 1m, resampled by its WCS (OGL v3)"}
    (out_dir / "surround.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
