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

Each tree is a broadleaf or a conifer (#0024): the survey is leaf-off (in most crowns the last return reaches the
lower half), so a crown that stops the pulses high up is an evergreen, in these gardens nearly always a conifer.
Crowns are foliage cards (cut-out leaf or needle textures, both sides lit), so light and sky show through.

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
SEARCH_PAST_M = 30.0     # crowns are searched this far past the region; a tree is the region's whose box holds its
                         # crown peak (half-open, as buildings, D21), so a tree on a seam is found once (#48)
BROADLEAF_VARIANTS, CONIFER_VARIANTS = 3, 2
CROWN_VARIANTS = BROADLEAF_VARIANTS + CONIFER_VARIANTS
CROWN_KINDS = ["broadleaf"] * BROADLEAF_VARIANTS + ["conifer"] * CONIFER_VARIANTS
EVERGREEN_MAX_DEEP = 0.3  # a conifer: under this share of its crown lets the last return into the lower half
LEAF_OFF_MIN_MEDIAN_DEEP, LEAF_OFF_MIN_TREES = 0.4, 20  # in these surveys the median crown is 0.64 - 0.91
TYPICAL_STRETCH = 3.0     # height / crown radius of a typical tree: how much instances stretch crowns upwards
MAX_DOWN_DEG = 20.0       # leaves face no further down than this in the world, so they still see the sky
BROADLEAF_REACH, CONIFER_REACH = 1.18, 1.25  # card corners are transparent: the leaves themselves reach radius 1

TRUNK_TOP = 0.45          # prototype, in units of tree height
CROWN_BASE, CROWN_TOP = 0.24, 1.0
CONIFER_BASE = 0.12       # conifers keep their branches nearly to the ground
TRUNK_RADIUS = 0.045      # in units of crown radius (a 5 m crown: 45 cm across at the foot)
BRANCHES = 4              # limbs from the trunk into the crown, so a see-through crown is not on a bare pole
RADIAL_NORMALS = 0.6      # card normals leaned this far towards "out from the crown's middle": shaded as a mass
# Instances are stretched to (radius, radius, height); crowns are about 2.5 times taller than wide, so cards are
# authored squashed by these factors to come out roughly square.
BROADLEAF_ASPECT, CONIFER_ASPECT = 0.4, 0.3


@dataclass(frozen=True)
class Tree:
    e: float
    n: float
    ground: float
    height: float
    radius: float
    variant: int
    yaw: float
    deep: float = 1.0  # share of the crown letting the last return into its lower half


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
           roads: list[Way], surface, clear=None) -> list[Tree]:
    """roads: drawn road ways (shifted); buildings: every building near (owned or not, so neighbours agree at a seam);
    surface: the drawn terrain (trees stand on what is drawn); clear: more ground kept free of trunks like a road (BNG
    geometry: the railway's track bed and platforms, street surfaces, water). Crowns are found on the LIDAR
    SEARCH_PAST_M past the region, so the search sees the same crowns as a neighbour's near a seam, and only those
    whose peak lies in the region's half-open box are kept: one tree, one region (#48; before, each region found a
    peak in its own edge cells, so 31 trees on seams were drawn twice, 0.7-1.7 m apart)."""
    m = SEARCH_PAST_M
    E, N = np.meshgrid(np.arange(region.min_e - m, region.max_e + m, 1.0) + 0.5,
                       np.arange(region.max_n + m, region.min_n - m, -1.0) - 0.5)  # row 0 = north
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
    pe, pn = E[rows, cols], N[rows, cols]
    mine = (pe >= region.min_e) & (pe < region.max_e) & (pn >= region.min_n) & (pn < region.max_n)
    rows, cols = rows[mine], cols[mine]

    keep_off = [w.line().buffer(meshes.road_width(w) / 2 + 0.5) for w in roads] + ([clear] if clear is not None else [])
    road_area = unary_union(keep_off) if keep_off else None
    near_road = None
    if road_area is not None:
        shapely.prepare(road_area)
        near_road = road_area.buffer(TRUNK_RADIUS * 10.0)  # within a trunk's radius (crowns reach 10 m at most)
        shapely.prepare(near_road)
    walls = unary_union([w.polygon() for w in buildings]) if buildings else None  # a moved trunk must not land in one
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
        deep = float((pen[win][canopy] > 0.5 * veg[win][canopy]).mean())
        e, n = float(E[r, c]), float(N[r, c])
        foot = TRUNK_RADIUS * radius  # the trunk's own radius at the ground: all of it clears the street
        if near_road is not None and near_road.contains(Point(e, n)) and road_area.distance(Point(e, n)) < foot:
            q = nearest_points(road_area.boundary, Point(e, n))[0]
            d = math.hypot(q.x - e, q.y - n)
            if d > NUDGE_M:
                continue
            if d > 1e-6:  # into the street: out past the nearest edge; beside it: on away from it
                inside = road_area.contains(Point(e, n))
                out_e, out_n = ((q.x - e) / d, (q.y - n) / d) if inside else ((e - q.x) / d, (n - q.y) / d)
            else:  # on the edge itself: whichever way leads off the street soonest
                a = max(np.linspace(0, 2 * np.pi, 16, endpoint=False),
                        key=lambda t: road_area.distance(Point(e + 0.5 * np.cos(t), n + 0.5 * np.sin(t))))
                out_e, out_n = float(np.cos(a)), float(np.sin(a))
            e, n = q.x + out_e * (0.3 + foot), q.y + out_n * (0.3 + foot)
            moved = Point(e, n)
            if road_area.distance(moved) < foot or (walls is not None and walls.distance(moved) < foot):
                continue  # pushed across a thin gap onto the next street surface, or into a building (#45)
        seed = (int(round(e)) * 73856093) ^ (int(round(n)) * 19349663)  # stable per position
        out.append(Tree(e, n, float(surface.sample(e, n)), top, radius, seed, float(seed % 360), deep))
    leaf_off = surveyed_leaf_off(out)
    return [Tree(t.e, t.n, t.ground, t.height, t.radius,
                 BROADLEAF_VARIANTS + t.variant % CONIFER_VARIANTS if leaf_off and t.deep < EVERGREEN_MAX_DEEP
                 else t.variant % BROADLEAF_VARIANTS, t.yaw, t.deep) for t in out]


def surveyed_leaf_off(trees_: list[Tree]) -> bool:
    """Was the LIDAR flown with the leaves off? Then most crowns let pulses deep in. If not (a leaf-on survey),
    every crown would look evergreen: draw no conifers rather than all of them. Few trees: assume leaf-off."""
    if len(trees_) < LEAF_OFF_MIN_TREES:
        return True
    return float(np.median([t.deep for t in trees_])) >= LEAF_OFF_MIN_MEDIAN_DEEP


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
        "crown_kinds": {f"crown_{k}": kind for k, kind in enumerate(CROWN_KINDS)},
        "conifers": sum(1 for t in trees if CROWN_KINDS[t.variant] == "conifer"),
        "survey_leaf_off": surveyed_leaf_off(trees),  # False: no conifers drawn (every crown looked evergreen)
        "instance_scale": "x, y = crown_radius_m; z = height_m (prototypes are 1 m tall, 1 m crown radius)",
    }


def _export_glb(mesh: trimesh.Trimesh, path: Path) -> dict:
    path.write_bytes(glb.name_images(trimesh.Scene([mesh]).export(file_type="glb", include_normals=True)))
    return {"file": path.name, "bytes": path.stat().st_size, "triangles": len(mesh.faces)}


# --- prototypes: 1 m tall, crown radius 1 m, trunk at the origin, z-up then converted like all meshes ----

def _limb(p0: np.ndarray, p1: np.ndarray, r0: float, r1: float, sections: int = 7) -> trimesh.Trimesh:
    """A closed tapered cylinder from p0 (radius r0) to p1 (radius r1), in prototype units."""
    axis = p1 - p0
    length = float(np.linalg.norm(axis))
    c = trimesh.creation.cylinder(radius=1.0, height=length, sections=sections)
    v = c.vertices.copy()
    t = (v[:, 2] + length / 2) / length                  # 0 at p0, 1 at p1
    v[:, :2] *= (r0 + (r1 - r0) * t)[:, None]
    v[:, 2] += length / 2
    z = axis / length
    x = np.cross([0.0, 0.0, 1.0], z) if abs(z[2]) < 0.99 else np.array([1.0, 0.0, 0.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return trimesh.Trimesh(v @ np.vstack([x, y, z]) + p0, c.faces, process=False)


def trunk_mesh() -> trimesh.Trimesh:
    """A tapering trunk from just below ground into the crown, with BRANCHES limbs fanning up into it."""
    r = TRUNK_RADIUS
    parts = [_limb(np.array([0.0, 0.0, -0.05]), np.array([0.0, 0.0, 0.62]), r, r * 0.45)]
    for k in range(BRANCHES):
        ang = 2 * np.pi * k / BRANCHES + 0.4
        start = np.array([0.0, 0.0, 0.36 + 0.06 * k])
        end = np.array([np.cos(ang) * 0.3, np.sin(ang) * 0.3, 0.62 + 0.05 * (k % 2)])  # inside a cone too
        parts.append(_limb(start, end, r * 0.42, r * 0.15, sections=6))
    m = trimesh.util.concatenate(parts)
    v = m.vertices
    uv = np.column_stack([np.arctan2(v[:, 1], v[:, 0]) / (2 * np.pi), v[:, 2] * 4])
    return meshes._finish(trimesh.Trimesh(v, m.faces, process=False), "bark", uv_m=uv * meshes._tile("bark"))


def _radial_normals(m: trimesh.Trimesh, centre_y: float, axis_only: bool = False) -> trimesh.Trimesh:
    """Lean each card's normals out from the crown's middle (glTF y-up), so the crown shades as one volume."""
    v = m.vertices
    out = v - [0.0, centre_y, 0.0]
    if axis_only:  # conifers: out from the trunk, level
        out[:, 1] = 0.0
    else:  # out from the middle of the crown as it stands in the world (instances stretch it upwards), not of
        out[:, 1] *= TYPICAL_STRETCH ** 2  # the squashed prototype: normals transform by the inverse stretch
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]
    face = m.face_normals[np.repeat(np.arange(len(m.faces)), 3)]
    normals = np.zeros_like(v)
    normals[m.faces.ravel()] = face  # each card has its own vertices: one face normal per vertex
    blended = (1 - RADIAL_NORMALS) * normals + RADIAL_NORMALS * out
    # Normals scale by the inverse of the instance stretch, so a prototype slope k is k / TYPICAL_STRETCH in the
    # world: keep world normals within MAX_DOWN_DEG of level (the reviewer measured 73-89 % black pixels under
    # crowns whose lower leaves faced 64 degrees down).
    level = np.hypot(blended[:, 0], blended[:, 2])
    blended[:, 1] = np.maximum(blended[:, 1], -np.tan(np.radians(MAX_DOWN_DEG)) * TYPICAL_STRETCH * level)
    m.vertex_normals = blended / np.maximum(np.linalg.norm(blended, axis=1), 1e-9)[:, None]
    return m


def _cards(cards: list[tuple[np.ndarray, np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Quads from (centre, half-width vector, half-height vector); UV 0..1 over each (v along the height)."""
    verts, faces, uv = [], [], []
    for i, (c, a, b) in enumerate(cards):
        verts += [c - a - b, c + a - b, c + a + b, c - a + b]
        faces += [[4 * i, 4 * i + 1, 4 * i + 2], [4 * i, 4 * i + 2, 4 * i + 3]]
        uv += [[0, 0], [1, 0], [1, 1], [0, 1]]
    return np.array(verts), np.array(faces), np.array(uv, dtype=float)


def _unit(v):
    return v / np.linalg.norm(v)


def _fit(v: np.ndarray, base: float, reach: float = 1.0) -> np.ndarray:
    """Centred on the trunk, card corners reaching `reach` in plan (so the leaves on them reach about 1, the
    LIDAR crown radius; radial, so diagonals do not overshoot) and base..1 up (the top is the LIDAR height)."""
    lo, hi = v.min(axis=0), v.max(axis=0)
    out = v - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0]
    out[:, :2] *= reach / np.hypot(out[:, 0], out[:, 1]).max()
    out[:, 2] = base + (v[:, 2] - lo[2]) / (hi[2] - lo[2]) * (1.0 - base)
    return out


def broadleaf_crown(variant: int) -> trimesh.Trimesh:
    """Leaf-spray cards in an ellipsoid shell, facing outwards, plus a few in the core so it is not hollow."""
    rng = np.random.default_rng(1000 + variant)
    squash = np.array([1.0, 1.0, BROADLEAF_ASPECT])
    cards = []
    for i in range(76):
        d = _unit(rng.normal(size=3))
        rho = rng.uniform(0.1, 0.35) if i < 12 else rng.uniform(0.4, 0.8)
        centre = d * rho * [1.0, 1.0, 0.95]
        normal = _unit(d + rng.normal(scale=0.45, size=3)) if i >= 12 else _unit(rng.normal(size=3))
        a = _unit(np.cross([0.0, 0.0, 1.0], normal) if abs(normal[2]) < 0.95 else np.cross([1.0, 0.0, 0.0], normal))
        b = np.cross(normal, a)
        roll = rng.uniform(0, 2 * np.pi)
        a, b = a * np.cos(roll) + b * np.sin(roll), b * np.cos(roll) - a * np.sin(roll)
        size = rng.uniform(0.3, 0.42)
        cards.append((centre * [1, 1, 1 / BROADLEAF_ASPECT] * squash, a * size * squash, b * size * squash))
    v, f, uv = _cards(cards)
    m = trimesh.Trimesh(_fit(v, CROWN_BASE, BROADLEAF_REACH), f, process=False)
    return _radial_normals(meshes._finish(m, "leaves", uv_m=uv * meshes._tile("leaves")), (CROWN_BASE + 1) / 2)


def conifer_crown(variant: int) -> trimesh.Trimesh:
    """Tiers of needle-spray cards drooping out from the trunk, narrowing to a tip: a cone."""
    rng = np.random.default_rng(2000 + variant)
    cards = []
    tiers = 11
    for t in range(tiers):
        frac = t / tiers                      # 0 at the bottom tier
        z = frac                               # cone height 0..1 before fitting
        reach = 1.0 - frac * 0.92
        k = max(4, int(round(8 - 4 * frac)))
        spin = rng.uniform(0, 2 * np.pi)
        for j in range(k):
            ang = spin + 2 * np.pi * j / k + rng.normal(scale=0.15)
            out = np.array([np.cos(ang), np.sin(ang), 0.0])
            side = np.array([-np.sin(ang), np.cos(ang), 0.0])
            droop = 0.35 * reach
            inner = np.array([0.0, 0.0, z * 1.0]) + out * 0.04
            tip = out * reach + [0.0, 0.0, z - droop]
            along = (tip - inner) / 2               # card height runs from the trunk (v = 0) to the tip (v = 1)
            width = -side * reach * rng.uniform(0.45, 0.6)  # mirrored: the front face looks up and out
            cards.append(((inner + tip) / 2, width, along))
    for ang in (0.0, np.pi / 2):  # the leader: two crossed cards at the tip, pointing up
        side = np.array([np.cos(ang), np.sin(ang), 0.0]) * 0.18
        cards.append((np.array([0.0, 0.0, 0.97]), side, np.array([0.0, 0.0, 0.1])))
    v, f, uv = _cards(cards)
    m = trimesh.Trimesh(_fit(v, CONIFER_BASE, CONIFER_REACH), f, process=False)
    return _radial_normals(meshes._finish(m, "needles", uv_m=uv * meshes._tile("needles")), 0.0, axis_only=True)


def crown_mesh(variant: int) -> trimesh.Trimesh:
    return broadleaf_crown(variant) if variant < BROADLEAF_VARIANTS else conifer_crown(variant - BROADLEAF_VARIANTS)
