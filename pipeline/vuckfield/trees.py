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
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import shapely
import trimesh
from scipy import ndimage
from shapely.geometry import Point
from shapely.ops import nearest_points, unary_union

from . import glb, meshes, textures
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
# Crown prototypes by size (#158). An instance is scaled (crown radius, crown radius, height), so a card's size in the
# world grows with its crown's radius, and photographed leaves on it would too (radii run 1.7-7 m, 5th-95th
# percentile): each band of radius has its own prototype, whose cards' texture is made for the size they come out at
# its typical radius (textures.LEAVES; a conifer's cards are about textures.NEEDLE_SEG_M wide there, more of them on a
# bigger tree). And a broadleaf's cards are drawn squashed so the instance's stretch upwards leaves them undistorted at
# its band's typical height / radius (a squat and a tall prototype in each). PROTOTYPES: (kind, its cards' material,
# typical crown radius in m, typical height / radius), the index each tree's crown_variant. The typical values are
# geometric means over the 11 regions' 32,379 trees (2026-12-13): the radius over the band's trees (both shapes share
# its texture), the height / radius over the prototype's own. The small tall band's spreads widest (h/r 3.4-9.3,
# 5th-95th): a fifth of its trees come out over 1.5 times taller or squatter than its cards were made for.
BROADLEAF_RADII = (2.6, 4.2)  # crown radius (m) from which a broadleaf takes the next band's prototype
BROADLEAF_TALL = 3.2          # height / crown radius from which it takes its band's tall one
CONIFER_RADII = (3.3,)
PROTOTYPES = (("broadleaf", "leaves_s", 2.0, 2.4), ("broadleaf", "leaves_s", 2.0, 5.3),
              ("broadleaf", "leaves_m", 3.4, 2.3), ("broadleaf", "leaves_m", 3.4, 4.3),
              ("broadleaf", "leaves_l", 5.5, 2.3), ("broadleaf", "leaves_l", 5.5, 3.75),
              ("conifer", "needles", 2.1, 2.8), ("conifer", "needles", 4.9, 2.3))
CROWN_VARIANTS = len(PROTOTYPES)
CROWN_KINDS = [p[0] for p in PROTOTYPES]
BROADLEAF_VARIANTS, CONIFER_VARIANTS = CROWN_KINDS.count("broadleaf"), CROWN_KINDS.count("conifer")
EVERGREEN_MAX_DEEP = 0.3  # a conifer: under this share of its crown lets the last return into the lower half
LEAF_OFF_MIN_MEDIAN_DEEP, LEAF_OFF_MIN_TREES = 0.4, 20  # in these surveys the median crown is 0.64 - 0.91
MAX_DOWN_DEG = 20.0       # leaves face no further down than this in the world (at the prototype's typical height /
                          # radius), so they still see the sky
BROADLEAF_CARDS = 76      # cards in a broadleaf crown, 12 of them in its core
CONIFER_TIERS = 11
CONIFER_COVER = 1.1       # a conifer tier's cards, side by side, go this many times round it
# How far card corners reach in plan (crown radii), so the foliage itself reaches about 1, the LIDAR crown radius: a
# broadleaf card's corners are transparent (its spray is inside the card's circle); a conifer card's needle strip
# fills it out to its corners (textures._branch), so those reach about 1 themselves (#158).
BROADLEAF_REACH, CONIFER_REACH = 1.18, 1.06

TRUNK_TOP = 0.45          # prototype, in units of tree height
CROWN_BASE, CROWN_TOP = 0.24, 1.0
CONIFER_BASE = 0.12       # conifers keep their branches nearly to the ground
TRUNK_RADIUS = 0.045      # in units of crown radius (a 5 m crown: 45 cm across at the foot)
BRANCHES = 4              # limbs from the trunk into the crown, so a see-through crown is not on a bare pole
RADIAL_NORMALS = 0.6      # card normals leaned this far towards "out from the crown's middle": shaded as a mass
# Each tree's context (#158, D158.4): where it grows, for crown prototypes by context (textures), the first that holds
# for its trunk. Over the 11 regions' 32,379 trees (2026-12-14): riverside 8 %, woods 60 %, street 7 %, garden 20 %,
# field 5 %. Scrub goes with the woods: ground.Ground's scrub is a mapped wood's clearings and edges (where its canopy
# is not dense) and mapped scrub, whose trees stand as a wood's do (canopy share 0.73, height / crown radius 3.2;
# a wood's 3.4, medians), not as a field's (2.7-2.8). A street is any carriageway, service ways and tracks too.
# trees.json holds it beside the rows, not in them: the importer unpacks a row by position.
CONTEXTS = ("riverside", "woods", "street", "garden", "field")
RIVERSIDE_M = 10.0                # a trunk this close to water (water.outline)
STREET_M = 6.0                    # ...to a carriageway (the street plan's roads_near)
WOODS_COVERS = ("wood", "scrub")  # ground.Ground.cover_at's names
GARDEN_COVERS = ("lawn",)         # the town's; meadow and the countryside's: field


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
    context: int = -1  # CONTEXTS' index (with_contexts); -1: not given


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
                 crown_variant(leaf_off and t.deep < EVERGREEN_MAX_DEEP, t.radius, t.height), t.yaw, t.deep)
            for t in out]


def surveyed_leaf_off(trees_: list[Tree]) -> bool:
    """Was the LIDAR flown with the leaves off? Then most crowns let pulses deep in. If not (a leaf-on survey),
    every crown would look evergreen: draw no conifers rather than all of them. Few trees: assume leaf-off."""
    if len(trees_) < LEAF_OFF_MIN_TREES:
        return True
    return float(np.median([t.deep for t in trees_])) >= LEAF_OFF_MIN_MEDIAN_DEEP


def with_contexts(trees_: list[Tree], cover_at, carriageway, water) -> list[Tree]:
    """The trees, each with its context (CONTEXTS' index), the first that holds for its trunk: riverside (within
    RIVERSIDE_M of `water`), woods (cover_at names one of WOODS_COVERS), street (within STREET_M of `carriageway`),
    garden (GARDEN_COVERS), field (the rest). cover_at(e, n) -> (names, canopy shares): ground.Ground.cover_at;
    carriageway, water: BNG geometries, or None. Each tree is drawn by one region (#48), so no seam reads it twice."""
    if not trees_:
        return []
    e, n = np.array([t.e for t in trees_]), np.array([t.n for t in trees_])
    pts = shapely.points(e, n)

    def near(geom, reach):
        if geom is None or geom.is_empty:
            return np.zeros(len(e), bool)
        return shapely.dwithin(geom, pts, reach)

    names = np.asarray(cover_at(e, n)[0]).astype(str)
    ctx = np.full(len(e), CONTEXTS.index("field"))
    ctx[np.isin(names, GARDEN_COVERS)] = CONTEXTS.index("garden")
    ctx[near(carriageway, STREET_M)] = CONTEXTS.index("street")
    ctx[np.isin(names, WOODS_COVERS)] = CONTEXTS.index("woods")
    ctx[near(water, RIVERSIDE_M)] = CONTEXTS.index("riverside")
    return [replace(t, context=int(c)) for t, c in zip(trees_, ctx)]


def export(trees: list[Tree], region: Region, out_dir: Path) -> dict:
    """trees.json + prototype meshes; returns the manifest `trees` entry. Each tree's context (with_contexts) goes
    beside the rows, `contexts` (CONTEXTS) and `context` (an index a row, -1 where none was given), not in them: the
    importer unpacks each row's seven fields by position (#158, D158.4)."""
    rows = [[round((t.e - region.origin_e) * 100, 1), round(-(t.n - region.origin_n) * 100, 1),
             round(t.ground * 100, 1), round(t.height, 2), round(t.radius, 2), t.variant, round(t.yaw, 1)]
            for t in trees]
    path = out_dir / "trees.json"
    path.write_text(json.dumps({"fields": ["x_cm", "y_cm", "ground_z_cm", "height_m", "crown_radius_m",
                                           "crown_variant", "yaw_deg"], "trees": rows,
                                "contexts": list(CONTEXTS), "context": [t.context for t in trees]},
                               separators=(",", ":")))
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
        "contexts": {c: sum(1 for t in trees if t.context == k) for k, c in enumerate(CONTEXTS)},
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


def crown_variant(conifer: bool, radius: float, height: float) -> int:
    """The prototype (PROTOTYPES' index) a tree's crown is drawn with: its kind's band of crown radius, and for a
    broadleaf, squat or tall (BROADLEAF_TALL)."""
    if conifer:
        return BROADLEAF_VARIANTS + int(np.searchsorted(CONIFER_RADII, radius, side="right"))
    band = int(np.searchsorted(BROADLEAF_RADII, radius, side="right"))
    return 2 * band + int(height >= BROADLEAF_TALL * radius)


def _radial_normals(m: trimesh.Trimesh, centre_y: float, stretch: float, axis_only: bool = False) -> trimesh.Trimesh:
    """Lean each card's normals out from the crown's middle (glTF y-up), so the crown shades as one volume. stretch:
    height / crown radius of the tree it stands for (instances stretch it upwards by that)."""
    v = m.vertices
    out = v - [0.0, centre_y, 0.0]
    if axis_only:  # conifers: out from the trunk, level
        out[:, 1] = 0.0
    else:  # out from the middle of the crown as it stands in the world (instances stretch it upwards), not of
        out[:, 1] *= stretch ** 2  # the squashed prototype: normals transform by the inverse stretch
    out /= np.maximum(np.linalg.norm(out, axis=1), 1e-9)[:, None]
    face = m.face_normals[np.repeat(np.arange(len(m.faces)), 3)]
    normals = np.zeros_like(v)
    normals[m.faces.ravel()] = face  # each card has its own vertices: one face normal per vertex
    blended = (1 - RADIAL_NORMALS) * normals + RADIAL_NORMALS * out
    # Normals scale by the inverse of the instance stretch, so a prototype slope k is k / stretch in the world: keep
    # world normals within MAX_DOWN_DEG of level (the reviewer measured 73-89 % black pixels under crowns whose lower
    # leaves faced 64 degrees down).
    level = np.hypot(blended[:, 0], blended[:, 2])
    blended[:, 1] = np.maximum(blended[:, 1], -np.tan(np.radians(MAX_DOWN_DEG)) * stretch * level)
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


def _fit(v: np.ndarray, base: float, reach: float = 1.0) -> tuple[np.ndarray, float, float]:
    """Centred on the trunk, card corners reaching `reach` in plan (so the leaves on them reach about 1, the
    LIDAR crown radius; radial, so diagonals do not overshoot) and base..1 up (the top is the LIDAR height); and
    the scales it took across and up."""
    lo, hi = v.min(axis=0), v.max(axis=0)
    out = v - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0]
    across = reach / np.hypot(out[:, 0], out[:, 1]).max()
    up = (1.0 - base) / (hi[2] - lo[2])
    out[:, :2] *= across
    out[:, 2] = base + (v[:, 2] - lo[2]) * up
    return out, float(across), float(up)


def world_cards(v: np.ndarray, radius: float, height: float) -> tuple[np.ndarray, np.ndarray]:
    """Each card's (width, length) in metres on a tree of this crown radius and height: prototype vertices v (z-up,
    four a card, as _cards lays them) as the instance scales them."""
    w = v.reshape(-1, 4, 3) * [radius, radius, height]
    return (np.linalg.norm(w[:, 1] - w[:, 0], axis=1),
            np.linalg.norm((w[:, 2] + w[:, 3]) / 2 - (w[:, 0] + w[:, 1]) / 2, axis=1))


def _broadleaf_cards(variant: int, squash: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, float]:
    rng = np.random.default_rng(1000 + variant)
    cards = []
    for i in range(BROADLEAF_CARDS):
        d = _unit(rng.normal(size=3))
        rho = rng.uniform(0.1, 0.35) if i < 12 else rng.uniform(0.4, 0.8)
        centre = d * rho * [1.0, 1.0, 0.95]
        normal = _unit(d + rng.normal(scale=0.45, size=3)) if i >= 12 else _unit(rng.normal(size=3))
        a = _unit(np.cross([0.0, 0.0, 1.0], normal) if abs(normal[2]) < 0.95 else np.cross([1.0, 0.0, 0.0], normal))
        b = np.cross(normal, a)
        roll = rng.uniform(0, 2 * np.pi)
        a, b = a * np.cos(roll) + b * np.sin(roll), b * np.cos(roll) - a * np.sin(roll)
        size = rng.uniform(0.3, 0.42)
        flat = np.array([1.0, 1.0, squash])
        cards.append((centre, a * size * flat, b * size * flat))
    v, f, uv = _cards(cards)
    v, across, up = _fit(v, CROWN_BASE, BROADLEAF_REACH)
    return v, f, uv, across, up


def broadleaf_crown(variant: int) -> trimesh.Trimesh:
    """Leaf-spray cards in an ellipsoid shell, facing outwards, plus a few in the core so it is not hollow. Each
    card's vectors are squashed upwards just so the instance's stretch, at the prototype's typical height / radius,
    leaves the card as drawn, whatever way it faces (fitting scales across and up apart: the squash is found
    again from the scales the first fit took)."""
    _, material, _, stretch = PROTOTYPES[variant]
    squash, was = 1.0 / stretch, 0.0
    for _ in range(30):  # the squash changes the cards' reach up, and so the scale fitting takes up: settle it
        v, f, uv, across, up = _broadleaf_cards(variant, squash)
        if abs(squash - was) < 1e-6:
            break
        squash, was = across / (up * stretch), squash
    m = trimesh.Trimesh(v, f, process=False)
    return _radial_normals(meshes._finish(m, material, uv_m=uv * meshes._tile(material)), (CROWN_BASE + 1) / 2,
                           stretch)


def _conifer_cards(variant: int, half_width: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Tiers of cards round the trunk, each half_width (crown radii, before fitting) either side of its length;
    with the scale across that fitting took."""
    rng = np.random.default_rng(2000 + variant)
    cards = []
    for t in range(CONIFER_TIERS):
        frac = t / CONIFER_TIERS              # 0 at the bottom tier
        z = frac                              # cone height 0..1 before fitting
        reach = 1.0 - frac * 0.92
        hw = min(half_width, 0.55 * reach)    # a short card near the tip no wider than it is long
        k = max(4, int(np.ceil(CONIFER_COVER * 2 * np.pi * reach / (2 * hw))))
        spin = rng.uniform(0, 2 * np.pi)
        for j in range(k):
            ang = spin + 2 * np.pi * j / k + rng.normal(scale=0.15 / max(1.0, k / 8))
            out = np.array([np.cos(ang), np.sin(ang), 0.0])
            side = np.array([-np.sin(ang), np.cos(ang), 0.0])
            droop = 0.35 * reach
            inner = np.array([0.0, 0.0, z * 1.0]) + out * 0.04
            tip = out * reach * rng.uniform(0.85, 1.0) + [0.0, 0.0, z - droop]
            along = (tip - inner) / 2               # card height runs from the trunk (v = 0) to the tip
            width = -side * hw * rng.uniform(0.9, 1.1)  # mirrored: the front face looks up and out
            cards.append(((inner + tip) / 2, width, along))
    for ang in (0.0, np.pi / 2):  # the leader: two crossed cards at the tip, pointing up
        side = np.array([np.cos(ang), np.sin(ang), 0.0]) * min(0.18, half_width)
        cards.append((np.array([0.0, 0.0, 0.97]), side, np.array([0.0, 0.0, 0.1])))
    v, f, _ = _cards(cards)
    v, across, _ = _fit(v, CONIFER_BASE, CONIFER_REACH)
    return v, f, across


def conifer_crown(variant: int) -> trimesh.Trimesh:
    """Tiers of needle-spray cards drooping out from the trunk, narrowing to a tip: a cone. Its cards are about
    textures.NEEDLE_SEG_M wide on a tree of the prototype's typical size, more of them round a tier the bigger it is,
    and their texture repeats along each: v is metres from the trunk end / NEEDLE_SEG_M there, u 0..1 across."""
    _, material, radius, stretch = PROTOTYPES[variant]
    half = textures.NEEDLE_SEG_M / 2 / radius
    for _ in range(2):  # the width is drawn before fitting scales it: aim again with the scale the first took
        v, f, across = _conifer_cards(variant, half)
        half = textures.NEEDLE_SEG_M / 2 / radius / across
    _, length = world_cards(v, radius, radius * stretch)
    uv = np.zeros((len(v), 2))
    uv[0::4, 0], uv[1::4, 0], uv[2::4, 0], uv[3::4, 0] = 0.0, 1.0, 1.0, 0.0
    uv[2::4, 1] = uv[3::4, 1] = length / textures.NEEDLE_SEG_M
    m = trimesh.Trimesh(v, f, process=False)
    return _radial_normals(meshes._finish(m, material, uv_m=uv * meshes._tile(material)), 0.0, stretch,
                           axis_only=True)


def crown_mesh(variant: int) -> trimesh.Trimesh:
    return broadleaf_crown(variant) if CROWN_KINDS[variant] == "broadleaf" else conifer_crown(variant)
