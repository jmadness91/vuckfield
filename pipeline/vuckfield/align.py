"""Align OpenStreetMap geometry to the LIDAR.

OSM outlines are traced from aerial imagery that is often offset by a few metres. The EA LIDAR is
surveyed (~0.5 m horizontal), so it is the reference: we find the single (dx, dy) shift that puts
the most OSM building footprint over raised ground (DSM - DTM), and apply it to all OSM geometry
so roads and buildings stay consistent with each other and with the terrain.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shapely

from .osm import Way
from .terrain import Terrain

ROOF_MIN_HEIGHT_M = 2.0   # nDSM above this counts as "building here"
EDGE_INSET_M = 0.7        # ignore footprint edges where 1 m LIDAR pixels blend roof and ground
SAMPLE_STEP_M = 0.5
MAX_SHIFT_M = 4.0
MIN_IMPROVEMENT = 0.05    # apply a shift only if it raises coverage by 5 percentage points
PLATEAU_TOLERANCE = 0.005  # shifts within 0.5 points of the best count as equally good


@dataclass
class Alignment:
    dx: float
    dy: float
    coverage_before: float
    coverage_after: float
    applied: bool

    def as_dict(self) -> dict:
        return {"dx_east_m": self.dx, "dy_north_m": self.dy, "applied": self.applied,
                "roof_coverage_before": round(self.coverage_before, 3),
                "roof_coverage_after": round(self.coverage_after, 3)}


def footprint_samples(way: Way, inset: float = EDGE_INSET_M, step: float = SAMPLE_STEP_M) -> np.ndarray:
    """Grid points (BNG) inside a building footprint, inset from its edges. Empty if too small."""
    poly = way.polygon().buffer(-inset)
    if poly.is_empty:
        return np.empty((0, 2))
    minx, miny, maxx, maxy = poly.bounds
    xs, ys = np.meshgrid(np.arange(minx + step / 2, maxx, step), np.arange(miny + step / 2, maxy, step))
    xs, ys = xs.ravel(), ys.ravel()
    inside = shapely.contains_xy(poly, xs, ys)
    return np.column_stack([xs[inside], ys[inside]])


def _coverage(samples: list[np.ndarray], dtm: Terrain, dsm: Terrain, dx: float, dy: float) -> float:
    """Mean over buildings of the fraction of footprint samples over raised ground."""
    pts = np.vstack(samples)
    sizes = [len(s) for s in samples]
    raised = (dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy) - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)) > ROOF_MIN_HEIGHT_M
    per_building = np.add.reduceat(raised.astype(float), np.cumsum([0] + sizes[:-1])) / sizes
    return float(per_building.mean())


def estimate_offset(buildings: list[Way], dtm: Terrain, dsm: Terrain) -> Alignment:
    samples = [s for s in (footprint_samples(w) for w in buildings) if len(s) >= 3]
    if len(samples) < 10:
        return Alignment(0.0, 0.0, 0.0, 0.0, applied=False)
    before = _coverage(samples, dtm, dsm, 0.0, 0.0)

    def search(cx, cy, half, step):
        """Best shift on a grid. Inset footprints give a plateau of equally good shifts; take its
        centre rather than whichever edge the loop order happens to favour."""
        scores = [(_coverage(samples, dtm, dsm, dx, dy), dx, dy)
                  for dx in np.arange(cx - half, cx + half + 1e-9, step)
                  for dy in np.arange(cy - half, cy + half + 1e-9, step)]
        top = max(s for s, _, _ in scores)
        plateau = np.array([(dx, dy) for s, dx, dy in scores if s >= top - PLATEAU_TOLERANCE])
        return top, float(plateau[:, 0].mean()), float(plateau[:, 1].mean())

    _, cx, cy = search(0.0, 0.0, MAX_SHIFT_M, 0.5)
    _, dx, dy = search(cx, cy, 1.0, 0.125)
    dx, dy = round(float(dx), 3), round(float(dy), 3)
    score = _coverage(samples, dtm, dsm, dx, dy)  # report the shift actually applied
    applied = score - before >= MIN_IMPROVEMENT and max(abs(dx), abs(dy)) < MAX_SHIFT_M
    if not applied:
        return Alignment(0.0, 0.0, before, before, applied=False)
    return Alignment(dx, dy, before, score, applied=True)


def shift_ways(ways: list[Way], dx: float, dy: float) -> list[Way]:
    if dx == 0 and dy == 0:
        return ways
    return [Way(w.id, w.tags, [(x + dx, y + dy) for x, y in w.coords],
                [[(x + dx, y + dy) for x, y in h] for h in w.holes], w.replaces) for w in ways]


# --- one shift field for the whole world (D22) ---------------------------------------------------

BLEND_M = 50.0     # a region's own shift holds from this far inside its edge; on a seam, the neighbours' mean
DENSIFY_M = 10.0   # line ways get a vertex at least this often, so both regions warp a seam crossing alike


def _signed_distance(box, e: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Metres from the box edge: positive inside, negative outside. box: anything with min_e .. max_n."""
    out_e = np.maximum(np.maximum(box.min_e - e, e - box.max_e), 0.0)
    out_n = np.maximum(np.maximum(box.min_n - n, n - box.max_n), 0.0)
    inside = np.minimum(np.minimum(e - box.min_e, box.max_e - e), np.minimum(n - box.min_n, box.max_n - n))
    return np.where((out_e > 0) | (out_n > 0), -np.hypot(out_e, out_n), inside)


class ShiftField:
    """The OSM -> LIDAR shift as one smooth function of position over the world.

    Each region weighs in with clip(0.5 + d / (2 * BLEND_M), 0, 1), d its signed distance from the point, and
    the field is the weighted mean of the regions' own shifts: a region's shift from BLEND_M inside its edge,
    the mean of the two on a seam. It depends only on the regions and their shifts, so neighbours that build
    independently put every road and building near their shared seam in the same place.
    """

    def __init__(self, regions: list[tuple[object, tuple[float, float]]], blend_m: float = BLEND_M):
        """regions: (box, (dx, dy)); the first is the region being built, whose shift applies where no
        region reaches (far outside, where nothing is drawn)."""
        self.regions = regions
        self.blend_m = blend_m

    def at(self, e, n) -> tuple[np.ndarray, np.ndarray]:
        e = np.asarray(e, dtype=np.float64)
        n = np.asarray(n, dtype=np.float64)
        total = np.zeros(e.shape)
        sx, sy = np.zeros(e.shape), np.zeros(e.shape)
        for box, (dx, dy) in self.regions:
            w = np.clip(0.5 + _signed_distance(box, e, n) / (2 * self.blend_m), 0.0, 1.0)
            total += w
            sx += w * dx
            sy += w * dy
        own_dx, own_dy = self.regions[0][1]
        safe = np.where(total > 0, total, 1.0)
        return np.where(total > 0, sx / safe, own_dx), np.where(total > 0, sy / safe, own_dy)


def densify(coords: list[tuple[float, float]], step: float = DENSIFY_M) -> list[tuple[float, float]]:
    """Extra vertices on long segments, at positions fixed by the raw way alone (same in every region)."""
    out = [coords[0]]
    for (x0, y0), (x1, y1) in zip(coords[:-1], coords[1:]):
        k = int(np.ceil(np.hypot(x1 - x0, y1 - y0) / step))
        out += [(x0 + (x1 - x0) * i / k, y0 + (y1 - y0) * i / k) for i in range(1, k)]
        out.append((x1, y1))
    return out


def warp_ways(ways: list[Way], field: ShiftField, densify_if=lambda w: False) -> list[Way]:
    """Every vertex moved by the field at that vertex. Ways for which densify_if(way) holds (lines that may
    cross a seam: roads) are densified first, so the segment over a seam is short and warps the same way in
    both regions; building outlines are not, so their shapes and shared walls are kept."""
    rings = []  # (way index, ring index or -1 for the outline, coords)
    for i, w in enumerate(ways):
        rings.append((i, -1, densify(w.coords) if densify_if(w) and len(w.coords) > 1 else w.coords))
        rings += [(i, j, h) for j, h in enumerate(w.holes)]
    flat = np.array([p for _, _, c in rings for p in c], dtype=np.float64).reshape(-1, 2)
    dx, dy = field.at(flat[:, 0], flat[:, 1])
    moved = np.column_stack([flat[:, 0] + dx, flat[:, 1] + dy])
    coords: list[list] = [None] * len(ways)
    holes: list[list] = [[None] * len(w.holes) for w in ways]
    k = 0
    for i, j, c in rings:
        pts = [tuple(p) for p in moved[k:k + len(c)].tolist()]
        k += len(c)
        if j < 0:
            coords[i] = pts
        else:
            holes[i][j] = pts
    return [Way(w.id, w.tags, coords[i], holes[i], w.replaces) for i, w in enumerate(ways)]
