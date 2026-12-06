"""Trees from LIDAR: where they stand, how tall, how wide; plus the prototype meshes Unreal instances.

Canopy height = first-return DSM (top of the canopy) - DTM. With OSM buildings masked out, every local
peak of the smoothed canopy is a candidate tree top; the search window grows with height (big trees have
wide crowns with bumps that are not separate trees). A candidate is kept only if it is
  - at least MIN_HEIGHT_M tall,
  - wide enough to be a crown (lamp posts and wires are not), and
  - penetrable: across its crown the first and last returns differ by > PENETRATION_M in at least
    MIN_PENETRABLE of cells (pulses pass through foliage; walls, vans and unmapped sheds are solid).
Street trees often lean over the road; a trunk that would stand on a road is moved up to NUDGE_M to the
verge, otherwise dropped, so no tree blocks a walking route.

Trees ship as a compact list (trees.json) plus unit prototypes (tree_trunk.glb, tree_crown_<k>.glb);
Unreal scales each instance by (crown radius, crown radius, height).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
import trimesh
from scipy import ndimage
from shapely.geometry import Point
from shapely.ops import nearest_points, unary_union

from . import glb, meshes
from .osm import Way
from .region import Region
from .terrain import Terrain

MIN_CANOPY_M = 2.5        # cells lower than this are ground, cars, low walls
MIN_HEIGHT_M = 3.0
BUILDING_BUFFER_M = 2.0   # eaves and the OSM/LIDAR offset
PEAK_WINDOWS = ((3.0, 8.0, 2), (8.0, 15.0, 3), (15.0, 99.0, 4))  # (min h, max h, window radius in cells)
MIN_CROWN_RADIUS_M = 1.5
PENETRATION_M = 0.5
MIN_PENETRABLE = 0.3
NUDGE_M = 4.0
CROWN_VARIANTS = 3

TRUNK_TOP = 0.45          # prototype, in units of tree height
CROWN_BASE, CROWN_TOP = 0.24, 1.0
TRUNK_RADIUS = 0.08       # in units of crown radius


@dataclass(frozen=True)
class Tree:
    e: float
    n: float
    ground: float
    height: float
    radius: float
    variant: int
    yaw: float


def _disk(rad: int) -> np.ndarray:
    y, x = np.mgrid[-rad:rad + 1, -rad:rad + 1]
    return x * x + y * y <= rad * rad + 0.5


def _crown_radius(sm: np.ndarray, r: int, c: int, top: float) -> float:
    """Median over 8 directions of how far the canopy stays above half the top without rising again."""
    out = []
    for dr, dc in ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)):
        prev, d = sm[r, c], 0.0
        for k in range(1, 11):
            y, x = r + dr * k, c + dc * k
            if not (0 <= y < sm.shape[0] and 0 <= x < sm.shape[1]):
                break
            v = sm[y, x]
            if v < 0.5 * top or v > prev + 0.3:
                break
            prev, d = v, k * (math.sqrt(2) if dr and dc else 1.0)
        out.append(d)
    return float(np.clip(np.median(out) + 0.5, 1.0, 10.0))


def detect(region: Region, dtm: Terrain, dsm_last: Terrain, dsm_first: Terrain, buildings: list[Way],
           roads: list[Way], surface) -> list[Tree]:
    """roads: drawn road ways (shifted); surface: the drawn terrain (trees stand on what is drawn)."""
    E, N = np.meshgrid(np.arange(region.min_e, region.max_e, 1.0) + 0.5,
                       np.arange(region.max_n, region.min_n, -1.0) - 0.5)  # row 0 = north
    ground = dtm.sample(E, N)
    chm = dsm_first.sample(E, N) - ground
    pen = dsm_first.sample(E, N) - dsm_last.sample(E, N)
    blocked = unary_union([w.polygon().buffer(BUILDING_BUFFER_M) for w in buildings]) if buildings else None
    if blocked is not None:
        shapely.prepare(blocked)
        in_bld = shapely.contains_xy(blocked, E, N)
    else:
        in_bld = np.zeros(E.shape, bool)
    veg = np.where(in_bld | (chm < MIN_CANOPY_M), 0.0, chm)
    sm = ndimage.gaussian_filter(veg, 1.0)

    peaks = np.zeros(sm.shape, bool)
    window = np.zeros(sm.shape)
    for lo, hi, rad in PEAK_WINDOWS:
        band = (sm >= lo) & (sm < hi)
        peaks |= (sm == ndimage.maximum_filter(sm, footprint=_disk(rad))) & band
        window[band] = rad
    rows, cols = np.nonzero(peaks)
    # Flat crown tops tie: neighbouring cells are all "the" maximum. Keep the tallest, suppress the rest
    # within its window (non-maximum suppression).
    order = np.argsort(-sm[rows, cols], kind="stable")
    suppressed = np.zeros(sm.shape, bool)
    kept: list[tuple[int, int]] = []
    for i in order:
        r, c = int(rows[i]), int(cols[i])
        if suppressed[r, c]:
            continue
        kept.append((r, c))
        rad = int(window[r, c])
        d = _disk(rad)
        r0, c0 = r - rad, c - rad
        rs, cs = slice(max(r0, 0), min(r0 + d.shape[0], sm.shape[0])), slice(max(c0, 0), min(c0 + d.shape[1], sm.shape[1]))
        suppressed[rs, cs] |= d[rs.start - r0:rs.stop - r0, cs.start - c0:cs.stop - c0]
    rows, cols = np.array([k[0] for k in kept], int), np.array([k[1] for k in kept], int)

    road_area = unary_union([w.line().buffer(meshes.road_width(w) / 2 + 0.5) for w in roads]) if roads else None
    if road_area is not None:
        shapely.prepare(road_area)
    out = []
    for r, c in zip(rows, cols):
        top = float(veg[r, c])
        if top < MIN_HEIGHT_M:
            continue
        radius = _crown_radius(sm, r, c, top)
        if radius < MIN_CROWN_RADIUS_M:
            continue  # posts, wires, thin edges
        k = int(max(2, round(radius)))
        win = (slice(max(r - k, 0), r + k + 1), slice(max(c - k, 0), c + k + 1))
        canopy = veg[win] > 0
        if not canopy.any() or (pen[win][canopy] > PENETRATION_M).mean() < MIN_PENETRABLE:
            continue  # solid: an unmapped shed, a van, a wall
        e, n = float(E[r, c]), float(N[r, c])
        if road_area is not None and road_area.contains(Point(e, n)):
            q = nearest_points(road_area.boundary, Point(e, n))[0]
            d = math.hypot(q.x - e, q.y - n)
            if d > NUDGE_M:
                continue
            e, n = q.x + (q.x - e) / max(d, 1e-9) * 0.3, q.y + (q.y - n) / max(d, 1e-9) * 0.3
        seed = (int(round(e)) * 73856093) ^ (int(round(n)) * 19349663)  # stable per position
        out.append(Tree(e, n, float(surface.sample(e, n)), top, radius, seed % CROWN_VARIANTS,
                        float(seed % 360)))
    return out


def export(trees: list[Tree], region: Region, out_dir: Path) -> dict:
    """trees.json + prototype meshes; returns the manifest `trees` entry."""
    rows = [[round((t.e - region.origin_e) * 100, 1), round(-(t.n - region.origin_n) * 100, 1),
             round(t.ground * 100, 1), round(t.height, 2), round(t.radius, 2), t.variant, round(t.yaw, 1)]
            for t in trees]
    path = out_dir / "trees.json"
    path.write_text(json.dumps({"fields": ["x_cm", "y_cm", "ground_z_cm", "height_m", "crown_radius_m",
                                           "crown_variant", "yaw_deg"], "trees": rows}, separators=(",", ":")))
    protos = {"trunk": _export_glb(trunk_mesh(), out_dir / "tree_trunk.glb")}
    for k in range(CROWN_VARIANTS):
        protos[f"crown_{k}"] = _export_glb(crown_mesh(k), out_dir / f"tree_crown_{k}.glb")
    h = np.array([t.height for t in trees]) if trees else np.zeros(1)
    return {
        "file": path.name, "bytes": path.stat().st_size, "count": len(trees),
        "height_m": {"median": round(float(np.median(h)), 1), "p90": round(float(np.percentile(h, 90)), 1),
                     "max": round(float(h.max()), 1)},
        "prototypes": protos,
        "instance_scale": "x, y = crown_radius_m; z = height_m (prototypes are 1 m tall, 1 m crown radius)",
    }


def _export_glb(mesh: trimesh.Trimesh, path: Path) -> dict:
    path.write_bytes(glb.name_images(trimesh.Scene([mesh]).export(file_type="glb", include_normals=True)))
    return {"file": path.name, "bytes": path.stat().st_size, "triangles": len(mesh.faces)}


# --- prototypes: 1 m tall, crown radius 1 m, trunk at the origin, z-up then converted like all meshes ----

def trunk_mesh() -> trimesh.Trimesh:
    t = trimesh.creation.cylinder(radius=TRUNK_RADIUS, height=TRUNK_TOP + 0.05, sections=8)
    t.apply_translation([0, 0, (TRUNK_TOP + 0.05) / 2 - 0.05])  # 5% below ground so it never floats
    v = t.vertices
    uv = np.column_stack([np.arctan2(v[:, 1], v[:, 0]) / (2 * np.pi), v[:, 2] * 4])
    return meshes._finish(trimesh.Trimesh(v, t.faces, process=False), "bark", uv_m=uv * meshes._tile("bark"))


def crown_mesh(variant: int) -> trimesh.Trimesh:
    """A lumpy ellipsoid: icosphere pushed in and out by smooth noise (deterministic per variant)."""
    s = trimesh.creation.icosphere(subdivisions=2)
    rng = np.random.default_rng(1000 + variant)
    dirs = rng.normal(size=(6, 3))
    dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    bumps = sum(0.12 * np.exp(-3.0 * (1 - s.vertices @ d)) for d in dirs) + 0.06 * rng.random(len(s.vertices))
    v = s.vertices * (0.88 + bumps)[:, None]
    lo, hi = v.min(axis=0), v.max(axis=0)
    v = (v - (lo + hi) / 2) / ((hi - lo) / 2)  # exactly -1..1 on every axis, so the top is the LIDAR height
    half = (CROWN_TOP - CROWN_BASE) / 2
    v = v * [1.0, 1.0, half] + [0, 0, CROWN_BASE + half]
    uv = np.column_stack([np.arctan2(v[:, 1], v[:, 0]) / (2 * np.pi) * 6, v[:, 2] * 6])
    m = trimesh.Trimesh(v, s.faces, process=False)
    return meshes._finish(m, "foliage", uv_m=uv * meshes._tile("foliage"))
