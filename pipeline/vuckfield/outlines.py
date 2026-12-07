"""Building outlines checked against the Environment Agency's 2020 point cloud (D44, #18).

OSM outlines are traced from aerial imagery; most sit on their building once the region's shift is applied (D9),
but some are off by metres or drawn too big: The Highlands' runs 2-8 m north over its garden and misses its
south-east wing. The EA's point cloud classifies every return, and tools/point_classes.py bins it into 0.5 m cells
(data/cache/<region>/point_classes_2020.tif): returns classed building, returns within ~2 m of the ground
(ground, low and medium vegetation), the canopy, and unclassified returns (nearly all raised: roof edges, walls,
cars). Per cell, over a 1 m disc: BUILDING where building returns are at least as many as low ones, OPEN where
low returns outnumber building and unclassified ones together (mostly the ground answered: no roof there), HIDDEN
where only the canopy answered (a roof could be under it), else UNKNOWN.

An outline is redrawn only when the point cloud shows it is wrong, and then from the point cloud:
- the point cloud sees the building (a share of the outline is BUILDING), so a building built since 2020, a glass
  roof or a carport is left alone;
- OPEN ground lies more than 1 m inside the outline, over EVIDENCE_M2 and a share of its area (1 m: the 1 m disc
  and the outline's own fit blur its edge);
- it touches no other building: the building class does not split terraces and semis, so shared walls stay as
  OSM draws them (reported, not changed);
- the new outline overlaps the old one by half the smaller, adds at most MAX_ADDED_SHARE of it, and is mostly
  BUILDING;
- no shift of up to OFFSET_M puts OSM's outline right as its neighbours' shift puts them (D49): an outline offset
  with its street is left as OSM draws it, in line with neighbours offset alike (recorded as offset, with the shift,
  for #43).
The new outline is the old one less the OPEN ground in it, plus the BUILDING cells next to it, out to GROW_M,
that lie nearer to it than to any other outline and in no other outline, in parts that meet it along CONTACT_M
and stop short of GROW_M (else the building class runs on into something else: rejected); smoothed, squared to the
old outline's axes, and snapped to its edges where they agree. A redraw that cannot be squared, would have to be
cut to clear a neighbour, or would stand on a carriageway is rejected. HIDDEN and UNKNOWN cells keep what OSM
says. The way keeps its
id and tags; only its outline changes, in the LIDAR's frame (the region's shift is applied before). Without the
raster the outlines stay as OSM draws them, which the build says (an error in CI).
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio import features
from rasterio.transform import Affine
from scipy import ndimage
from shapely import affinity
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from .osm import Way
from .sources import POINT_CLASSES_FILE

UNKNOWN, OPEN, HIDDEN, BUILDING = 0, 1, 2, 3
DISC_M = 1.0            # cells are labelled by the returns within this radius (~8 returns at 2.5 / m^2)
STEP_M = 0.5            # the new outline is worked out on cells this size, square to the old outline
GROW_M = 12.0           # how far past the old outline it may reach (The Highlands' south-east wing ends ~10 m out)
EDGE_M = 1.0            # ground nearer the old outline's edge than this is not evidence (blurred edges)
EVIDENCE_M2 = 10.0      # OPEN ground deeper than EDGE_M inside the outline: at least this ...
EVIDENCE_SHARE = 0.10   # ... and this share of the outline's area
SEEN_SHARE = 0.30       # the point cloud must see the building: at least this share of the outline is BUILDING
MIN_PART_M2 = 4.0       # building cells joined to the outline count only if this much of them is inside it
NECK_M = 1.5            # a redrawn outline that comes apart when shrunk by this is two blocks: rejected
CONTACT_M = 3.0         # a part added outside the outline must meet it along at least this (not a neck)
SMOOTH_M = 1.0          # opening and closing: no sliver or notch narrower than twice this
SIMPLIFY_M = 0.75       # the cells' staircase is simplified this far first
SQUARE_DEG = 20.0       # sides within this of the old outline's axes are squared to them
MIN_TILT_DEG = 1.0      # the point cloud's shape turned more than this from OSM's is also tried square to itself
SNAP_M = 0.75           # a side this close to the old outline's parallel side takes its line
MIN_SIDE_M = 1.5        # shorter sides (steps, bumps) are smoothed away
MAX_SLANT_M = 7.0       # slanted sides shorter than this become square corners where the old outline is square
MAX_OFF_AXIS = 0.1      # a squared outline may have at most this much more of its perimeter slanted than the old
MIN_OVERLAP = 0.5       # the new outline overlaps the old by at least this share of the smaller
MAX_AREA_RATIO = 2.0    # and is within this factor of its area,
MAX_ADDED_SHARE = 0.6   # and adds at most this share of it (more is an unmapped neighbour taken in),
MAX_CUT_M2 = 1.0        # and overlaps no other outline, nor a carriageway it did not stand on, by more than this
NEW_BUILDING_SHARE = 0.75  # and at least this share of it is BUILDING
TOUCH_M = 0.3           # outlines nearer than this share a wall
OFFSET_M = 3.0          # an outline that a shift of at most this would make right is offset, not wrong, when ...
OFFSET_NEAR_M = 15.0    # ... at least half its neighbours within this (one at least) that the point cloud sees ...
OFFSET_GAIN = 0.05      # ... would stand this much more on BUILDING moved by it too: left as OSM draws it, in line
                        # with them (local shifts are the alignment's job, #43)
FOOTWAYS = {"footway", "path", "cycleway", "pedestrian", "bridleway", "steps", "corridor"}
SKIP_KINDS = {"greenhouse", "glasshouse", "conservatory", "carport", "roof", "canopy", "construction", "ruins"}
MITRE = dict(join_style="mitre", mitre_limit=10.0)


class PointClasses:
    """Per 0.5 m cell, what the point cloud says is there (UNKNOWN / OPEN / HIDDEN / BUILDING), in BNG."""

    def __init__(self, counts: np.ndarray, west: float, north: float, res: float):
        self.west, self.north, self.res = west, north, res
        building, low, canopy = (c.astype(np.float32) for c in counts[:3])
        other = counts[3].astype(np.float32) if len(counts) > 3 else np.zeros_like(building)
        r = int(round(DISC_M / res))
        k = np.arange(-r, r + 1)
        disc = ((k[:, None] ** 2 + k[None, :] ** 2) <= r * r).astype(np.float32)
        nb, nl, nc, nu = (ndimage.convolve(c, disc, mode="constant") for c in (building, low, canopy, other))
        lab = np.full(building.shape, UNKNOWN, np.uint8)
        lab[(nc > 0) & (nb == 0) & (nl == 0) & (nu == 0)] = HIDDEN
        lab[nl > nb + nu] = OPEN
        lab[(nb > 0) & (nb >= nl)] = BUILDING
        self.labels = lab

    @classmethod
    def from_geotiff(cls, path: Path) -> "PointClasses":
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 27700:
                raise ValueError(f"{path}: expected EPSG:27700, got {ds.crs}")
            return cls(ds.read(), ds.bounds.left, ds.bounds.top, ds.res[0])

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        rows, cols = self.labels.shape
        return self.west, self.north - rows * self.res, self.west + cols * self.res, self.north

    def covers(self, geom, inset: float = DISC_M) -> bool:
        """Whether `geom` lies inside the raster by at least `inset` (cells there were labelled from whole discs)."""
        w, s, e, n = self.bounds
        x0, y0, x1, y1 = geom.bounds
        return x0 >= w + inset and y0 >= s + inset and x1 <= e - inset and y1 <= n - inset

    def at(self, e, n) -> np.ndarray:
        """Labels at BNG points (the cell each lies in); UNKNOWN off the raster."""
        e, n = np.asarray(e, dtype=np.float64), np.asarray(n, dtype=np.float64)
        rows, cols = self.labels.shape
        col = np.floor((e - self.west) / self.res).astype(np.int64)
        row = np.floor((self.north - n) / self.res).astype(np.int64)
        ok = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
        out = np.full(e.shape, UNKNOWN, np.uint8)
        out[ok] = self.labels[row[ok], col[ok]]
        return out


def load(cache_dir: Path, bbox: tuple[float, float, float, float] | None = None) -> PointClasses | None:
    """The region's point classes, if tools/point_classes.py made them (D44); the build never downloads them. bbox
    (min e, min n, max e, max n): they must cover it, else they are stale (the region grew). Missing, the outlines
    stay as OSM draws them, unchecked: said on stderr for every region (a quiet None let a new region's first build
    and Unreal check run on outlines that changed later), and an error under VUCKFIELD_OFFLINE=1 (CI's seed lacks
    them)."""
    path = cache_dir / POINT_CLASSES_FILE
    if not path.exists():
        how = (f"make them where laspy[lazrs] is installed (python tools/point_classes.py {cache_dir.name}) and "
               f"refresh the CI seed (python tools/publish_source_data.py)")
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            raise FileNotFoundError(f"{path} is not in the source-data cache and VUCKFIELD_OFFLINE=1: {how}")
        print(f"WARNING: no point classes for {cache_dir.name} ({path}): its outlines are OSM's, not checked against "
              f"the 2020 point cloud (D44); {how}", file=sys.stderr)
        return None
    pc = PointClasses.from_geotiff(path)
    if bbox is not None:
        w, s, e, n = pc.bounds
        if w > bbox[0] + 1e-6 or s > bbox[1] + 1e-6 or e < bbox[2] - 1e-6 or n < bbox[3] - 1e-6:
            raise ValueError(f"{path} covers {pc.bounds}, not the region {bbox}: remake it (python "
                             f"tools/point_classes.py {cache_dir.name}) and refresh the CI seed")
    return pc


@dataclass(frozen=True)
class Check:
    """What the point cloud says about one outline (areas in m^2), and the outline drawn from it if it is redrawn."""
    way_id: int
    area: float
    seen: float           # share of the outline that is BUILDING
    open_deep: float      # OPEN ground more than EDGE_M inside it
    verdict: str          # "ok" | "redrawn" | "offset" | "shared-walls" | "not-seen" | "rejected" | "skipped"
    outline: Polygon | None = None
    removed: float = 0.0  # old outline not in the new one
    added: float = 0.0    # new outline not in the old one
    why: str = ""         # what a rejected redraw failed
    shift: tuple[float, float] | None = None  # offset: the shift (BNG east, north) that would put it right

    @property
    def bad(self) -> bool:
        return self.verdict in ("redrawn", "offset", "shared-walls", "rejected")

    def as_dict(self) -> dict:
        d = {"osm_way_id": self.way_id, "verdict": self.verdict, "area_m2": round(self.area, 1),
             "seen": round(self.seen, 3), "open_deep_m2": round(self.open_deep, 1)}
        if self.why:
            d["why"] = self.why
        if self.shift is not None:
            d["shift_m"] = [round(self.shift[0], 2), round(self.shift[1], 2)]
        if self.outline is not None:
            d.update(new_area_m2=round(self.outline.area, 1), removed_m2=round(self.removed, 1),
                     added_m2=round(self.added, 1))
        return d


def _orientation(poly: Polygon) -> float:
    """The outline's axes: its sides' directions, length-weighted, modulo 90 degrees (radians)."""
    c = np.asarray(poly.exterior.coords)
    d = np.diff(c, axis=0)
    length = np.hypot(d[:, 0], d[:, 1])
    ang = np.arctan2(d[:, 1], d[:, 0])
    return float(np.angle((length * np.exp(4j * ang)).sum()) / 4)


def _cells_polygon(mask: np.ndarray, a0: float, b0: float):
    """The cells set in `mask` (rows along b from b0, columns along a from a0) as one geometry."""
    if not mask.any():
        return Polygon()
    t = Affine(STEP_M, 0, a0, 0, STEP_M, b0)
    shapes = [shapely.geometry.shape(g) for g, v in features.shapes(mask.astype(np.uint8), mask=mask, transform=t)
              if v == 1]
    return shapely.union_all(shapes)


def _largest(geom) -> Polygon | None:
    polys = [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and not g.is_empty]
    return max(polys, key=lambda g: g.area) if polys else None


def _axis_sides(poly: Polygon) -> list[tuple[str, float, float, float]]:
    """The old outline's sides that run along an axis: (kind, position, from, to); 'h' runs along a (b fixed)."""
    c = np.asarray(poly.exterior.coords)
    out = []
    for p, q in zip(c[:-1], c[1:]):
        d = q - p
        if np.hypot(*d) < 0.5:
            continue
        ang = math.degrees(math.atan2(abs(d[1]), abs(d[0])))
        if ang <= 3:
            out.append(("h", (p[1] + q[1]) / 2, min(p[0], q[0]), max(p[0], q[0])))
        elif ang >= 87:
            out.append(("v", (p[0] + q[0]) / 2, min(p[1], q[1]), max(p[1], q[1])))
    return out


def _off_axis(poly: Polygon) -> float:
    """The share of the outline's perimeter more than 5 degrees off the frame's axes."""
    d = np.diff(np.asarray(poly.exterior.coords), axis=0)
    length = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(np.abs(d[:, 1]), np.abs(d[:, 0])))
    off = (ang > 5) & (ang < 85)
    return float(length[off].sum() / max(length.sum(), 1e-9))


def _square(poly: Polygon, ref: Polygon) -> Polygon | None:
    """Square an outline to the axes (it is in the old outline's frame): simplify, turn sides within SQUARE_DEG of an
    axis onto it, snap them to the old outline's sides within SNAP_M, smooth away steps under MIN_SIDE_M. Sides far
    from both axes stay as they are. None if that goes wrong (the caller keeps the unsquared outline)."""
    poly = orient(poly)
    full = np.asarray(poly.exterior.coords)[:-1]
    ring = np.asarray(poly.simplify(SIMPLIFY_M).exterior.coords)[:-1]  # a subset of `full`'s vertices, in order
    if len(ring) < 3:
        return None
    index = {}
    for i, p in enumerate(full):
        index.setdefault((p[0], p[1]), i)
    # each side: [kind, position, start point, end point, length]; kind h (b fixed), v (a fixed) or d (as is)
    sides = []
    for p, q in zip(ring, np.roll(ring, -1, axis=0)):
        d = q - p
        ang = math.degrees(math.atan2(abs(d[1]), abs(d[0])))
        kind = "h" if ang <= SQUARE_DEG else "v" if ang >= 90 - SQUARE_DEG else "d"
        pos = (p[1] + q[1]) / 2 if kind == "h" else (p[0] + q[0]) / 2
        i, j = index.get((p[0], p[1])), index.get((q[0], q[1]))
        if kind != "d" and i is not None and j is not None:
            # where the cells' own run along this side mostly lies (a weighted median: a cut corner the
            # simplification shortened, or a short step, does not pull it)
            path = np.roll(full, -i, axis=0)[:(j - i) % len(full) + 1]
            e = np.diff(path, axis=0)
            run = np.abs(e[:, 1 if kind == "v" else 0]) > np.abs(e[:, 0 if kind == "v" else 1])
            if run.any():
                at = ((path[:-1, 1] + path[1:, 1]) / 2 if kind == "h" else (path[:-1, 0] + path[1:, 0]) / 2)[run]
                w = np.hypot(e[run, 0], e[run, 1])
                order = np.argsort(at)
                pos = float(at[order][np.searchsorted(np.cumsum(w[order]), w.sum() / 2)])
        sides.append([kind, pos, p, q, float(np.hypot(*d))])
    ref_sides = _axis_sides(ref)
    for s in sides:  # snap to the old outline where it agrees
        if s[0] == "d":
            continue
        lo, hi = sorted((s[2][0], s[3][0]) if s[0] == "h" else (s[2][1], s[3][1]))
        near = [(abs(pos - s[1]), pos) for kind, pos, f, t in ref_sides
                if kind == s[0] and abs(pos - s[1]) <= SNAP_M and min(hi, t) - max(lo, f) > 0.25 * (hi - lo)]
        if near:
            s[1] = min(near)[1]

    def merged(sides):
        """Consecutive sides of the same axis become one (length-weighted position)."""
        out = []
        for s in sides:
            if out and s[0] != "d" and out[-1][0] == s[0]:
                t = out[-1]
                w = t[4] + s[4]
                out[-1] = [t[0], (t[1] * t[4] + s[1] * s[4]) / max(w, 1e-9), t[2], s[3], w]
            else:
                out.append(list(s))
        if len(out) > 1 and out[0][0] != "d" and out[0][0] == out[-1][0]:
            t, s = out.pop(), out[0]
            w = t[4] + s[4]
            out[0] = [s[0], (t[1] * t[4] + s[1] * s[4]) / max(w, 1e-9), t[2], s[3], w]
        return out

    def corner(s, t):
        """Where side s meets the next side t."""
        if s[0] == "h" and t[0] == "v":
            return np.array([t[1], s[1]])
        if s[0] == "v" and t[0] == "h":
            return np.array([s[1], t[1]])
        p1, d1 = (np.array([s[2][0], s[1]]), np.array([1.0, 0])) if s[0] == "h" else \
            (np.array([s[1], s[2][1]]), np.array([0, 1.0])) if s[0] == "v" else (s[2], s[3] - s[2])
        p2, d2 = (np.array([t[2][0], t[1]]), np.array([1.0, 0])) if t[0] == "h" else \
            (np.array([t[1], t[2][1]]), np.array([0, 1.0])) if t[0] == "v" else (t[2], t[3] - t[2])
        m = np.array([d1, -d2]).T
        if abs(np.linalg.det(m)) < 1e-6:
            return (s[3] + t[2]) / 2
        k = np.linalg.solve(m, p2 - p1)
        return p1 + k[0] * d1

    sides = merged(sides)
    square_ref = _off_axis(ref) < 0.05  # the old outline is square: a slanted side is a ragged corner, cut square
    for _ in range(50):
        if len(sides) < 4:
            return None
        pts = [corner(sides[i - 1], sides[i]) for i in range(len(sides))]  # pts[i]: where side i starts
        lengths = [float(np.hypot(*(pts[(i + 1) % len(sides)] - pts[i]))) for i in range(len(sides))]
        short = [i for i in range(len(sides)) if lengths[i] < MIN_SIDE_M
                 or (square_ref and sides[i][0] == "d" and lengths[i] < MAX_SLANT_M
                     and {sides[i - 1][0], sides[(i + 1) % len(sides)][0]} == {"h", "v"})]
        if not short:
            break
        i = min(short, key=lambda k: lengths[k])
        del sides[i]  # its neighbours now meet: if they run along the same axis they merge (a step smoothed away)
        sides = merged(sides)
    else:
        return None
    out = Polygon(pts)
    if not out.is_valid or out.area <= 0:
        return None
    if _off_axis(out) > _off_axis(ref) + MAX_OFF_AXIS:
        return None  # slanted sides the old outline did not have: a rounded blob, not a building's plan
    if out.symmetric_difference(poly).area > 0.15 * poly.area:
        return None
    return out


def _squared(poly: Polygon, ref: Polygon) -> Polygon | None:
    """`poly` (in the old outline's frame) squared to the old outline's axes, or to its own where the point cloud
    shows the building turned from OSM's (The Highlands: ~6 degrees), whichever keeps closer to it."""
    cands = [_square(poly, ref)]
    tilt = _orientation(poly.simplify(SIMPLIFY_M))
    if abs(math.degrees(tilt)) > MIN_TILT_DEG:
        turned = _square(affinity.rotate(poly, -tilt, origin=(0, 0), use_radians=True),
                         affinity.rotate(ref, -tilt, origin=(0, 0), use_radians=True))
        cands.append(None if turned is None else affinity.rotate(turned, tilt, origin=(0, 0), use_radians=True))
    cands = [c for c in cands if c is not None]
    return min(cands, key=lambda c: c.symmetric_difference(poly).area) if cands else None


def _additions(o: Polygon, in_o: np.ndarray, building: np.ndarray, rim: np.ndarray, a0: float, b0: float):
    """The cells a redraw adds to outline `o` (in its frame; `in_o`: the cells inside it): the parts of `building`
    (BUILDING cells nearer to it than to any other outline) that hold MIN_PART_M2 inside it, outside it, meeting it
    along CONTACT_M (else a part hangs on by a neck: another building). None if one runs on past the window (`rim`):
    the building class carries on into something larger."""
    cell = STEP_M * STEP_M
    parts, n = ndimage.label(building, structure=np.ones((3, 3)))
    if n:
        inner = np.bincount(parts[in_o], minlength=n + 1) * cell
        building = np.isin(parts, np.flatnonzero(inner >= MIN_PART_M2)) & (parts > 0)
    outside, k = ndimage.label(building & ~in_o, structure=np.ones((3, 3)))
    added = np.zeros(in_o.shape, bool)
    for j in range(1, k + 1):
        part = outside == j
        if part.sum() * cell < MIN_PART_M2:
            continue
        if (part & rim).any():
            return None
        if o.exterior.intersection(_cells_polygon(part, a0, b0).buffer(STEP_M / 2, **MITRE)).length < CONTACT_M:
            continue
        added |= part
    return added


def _share(poly: Polygon, pc: PointClasses, dx: float = 0.0, dy: float = 0.0) -> float | None:
    """The share of `poly` (BNG) that is BUILDING when moved by (dx, dy); None if it covers no cell."""
    x0, y0, x1, y1 = poly.bounds
    xs, ys = np.meshgrid(np.arange(x0 + STEP_M / 2, x1, STEP_M), np.arange(y0 + STEP_M / 2, y1, STEP_M))
    m = shapely.contains_xy(poly, xs, ys)
    return float((pc.at(xs[m] + dx, ys[m] + dy) == BUILDING).mean()) if m.any() else None


def _offset(lab: np.ndarray, in_o: np.ndarray, deep: np.ndarray, evidence: float, to_bng, neighbours, pc):
    """The shift (BNG east, north) of at most OFFSET_M that makes the outline right as OSM draws it (less OPEN ground
    than `evidence` deeper than EDGE_M inside it, at least NEW_BUILDING_SHARE of it BUILDING) and that its
    `neighbours` share: at least half of those the point cloud sees (one at least) stand OFFSET_GAIN more on BUILDING
    moved by it too. Then the street is offset, not this outline (an alignment error, #43): redrawn alone it would
    step out of line with neighbours left as they are (review of D44: a ringles-cross estate 2.5 m off). The
    Highlands' neighbours sit where they should, so it is redrawn. The shift putting most of the outline on BUILDING
    (then the shortest) is tried first. Cells are STEP_M apart in the outline's frame and the window runs GROW_M past
    it, so a shift is a roll that wraps nothing in. None if no shift qualifies."""
    n = int(round(OFFSET_M / STEP_M))
    is_open = lab == OPEN
    cands = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            if (i == 0 and j == 0) or math.hypot(i, j) * STEP_M > OFFSET_M + 1e-9:
                continue
            if (is_open & np.roll(deep, (j, i), axis=(0, 1))).sum() * STEP_M * STEP_M >= evidence:
                continue
            share = float((lab[np.roll(in_o, (j, i), axis=(0, 1))] == BUILDING).mean())
            if share >= NEW_BUILDING_SHARE:
                cands.append((share, -math.hypot(i, j), i, j))
    if not cands:
        return None
    here = [(q, s) for q in neighbours if (s := _share(q, pc)) is not None and s >= SEEN_SHARE]
    if not here:
        return None
    for _, _, i, j in sorted(cands, reverse=True)[:5]:
        (dx, dy), (ox, oy) = to_bng(i * STEP_M, j * STEP_M), to_bng(0.0, 0.0)
        dx, dy = dx - ox, dy - oy
        gain = [_share(q, pc, dx, dy) - s for q, s in here]
        if 2 * sum(g >= OFFSET_GAIN for g in gain) >= len(gain):
            return dx, dy
    return None


def check(way: Way, others: list[Polygon], pc: PointClasses, avoid=None, neighbours=None) -> Check:
    """What the point cloud says about `way`'s outline (BNG, already shifted onto the LIDAR); `others`: the other
    buildings' outlines near it, as drawn; `avoid`: carriageways a redrawn outline must not newly stand on;
    `neighbours`: the other outlines within OFFSET_NEAR_M, which say whether it is offset with them (default
    `others`)."""
    poly = way.polygon()
    area = float(poly.area) if poly.is_valid else 0.0
    if (way.tags.get("building") in SKIP_KINDS or way.holes or way.id < 0 or not poly.is_valid or area < 4.0
            or not pc.covers(poly.buffer(GROW_M + 1.0))):
        return Check(way.id, area, 0.0, 0.0, "skipped")
    # work in the outline's own frame, on cells square to it
    th, c = _orientation(poly), poly.centroid
    to_frame = lambda g: affinity.rotate(affinity.translate(g, -c.x, -c.y), -th, origin=(0, 0), use_radians=True)  # noqa: E731
    to_bng = lambda g: affinity.translate(affinity.rotate(g, th, origin=(0, 0), use_radians=True), c.x, c.y)  # noqa: E731
    o = to_frame(poly)
    near = [to_frame(q) for q in others if q.distance(poly) <= GROW_M + 1.0]
    rest = shapely.union_all(near) if near else Polygon()
    window = o.buffer(GROW_M, **MITRE)
    a0, b0, a1, b1 = window.bounds
    a0, b0 = math.floor(a0 / STEP_M) * STEP_M, math.floor(b0 / STEP_M) * STEP_M
    A, B = np.meshgrid(a0 + (np.arange(math.ceil((a1 - a0) / STEP_M)) + 0.5) * STEP_M,
                       b0 + (np.arange(math.ceil((b1 - b0) / STEP_M)) + 0.5) * STEP_M)
    cos, sin = math.cos(th), math.sin(th)
    lab = pc.at(c.x + A * cos - B * sin, c.y + A * sin + B * cos)
    pts = shapely.points(A.ravel(), B.ravel())
    inside = lambda g: (shapely.contains(g, pts).reshape(A.shape) if not g.is_empty  # noqa: E731
                        else np.zeros(A.shape, bool))
    in_o, deep = inside(o), inside(o.buffer(-EDGE_M, **MITRE))
    cell = STEP_M * STEP_M
    seen = float((lab[in_o] == BUILDING).mean()) if in_o.any() else 0.0
    open_deep = float(((lab == OPEN) & deep).sum() * cell)
    if seen < SEEN_SHARE:
        return Check(way.id, area, seen, open_deep, "not-seen")
    evidence = max(EVIDENCE_M2, EVIDENCE_SHARE * area)
    if open_deep < evidence:
        return Check(way.id, area, seen, open_deep, "ok")
    # building cells near it: nearer to it than to any other outline, in no other outline
    mine = ~inside(rest)
    if near:
        mine &= shapely.distance(o, pts).reshape(A.shape) <= shapely.distance(rest, pts).reshape(A.shape)
    building = (lab == BUILDING) & inside(window) & mine
    rim = inside(window.difference(window.buffer(-STEP_M, **MITRE)))
    if near and min(q.distance(o) for q in near) < TOUCH_M:
        return Check(way.id, area, seen, open_deep, "shared-walls")

    rejected = lambda why: Check(way.id, area, seen, open_deep, "rejected", why=why)  # noqa: E731
    # what would be added: each part must meet the outline along CONTACT_M (else it hangs on by a neck: another
    # building) and stop inside the window (else the building class runs on into something larger)
    added = _additions(o, in_o, building, rim, a0, b0)
    if added is None:
        return rejected("runs on past the window")
    new = o.difference(_cells_polygon((lab == OPEN) & in_o, a0, b0)).union(_cells_polygon(added, a0, b0))
    new = new.buffer(-SMOOTH_M, **MITRE).buffer(SMOOTH_M, **MITRE)
    new = new.buffer(SMOOTH_M, **MITRE).buffer(-SMOOTH_M, **MITRE)
    new = _largest(shapely.make_valid(new))
    if new is not None:
        new = _squared(Polygon(new.exterior), o)  # no holes: a courtyard the point cloud finds stays roofed
    if new is None:  # it would not square: a staircase is no outline
        return rejected("not square")
    opened = shapely.make_valid(new.buffer(-NECK_M, **MITRE))
    if sum(g.area >= MIN_PART_M2 for g in getattr(opened, "geoms", [opened]) if g.geom_type == "Polygon") > 1:
        return rejected("two blocks")  # joined by a neck narrower than twice NECK_M: two buildings, not one
    if not rest.is_empty and new.intersection(rest).area > MAX_CUT_M2:
        return rejected("over a neighbour")  # cutting it clear would leave a slanted side
    if not rest.is_empty:
        new = _largest(shapely.make_valid(new.difference(rest)))
    if avoid is not None and new is not None and not avoid.is_empty:
        if new.difference(o).intersection(to_frame(avoid)).area > MAX_CUT_M2:
            return rejected("on a road")
    ok = new is not None and new.is_valid and new.area > 0
    if ok:
        overlap = new.intersection(o).area
        share = float((lab[inside(new)] == BUILDING).mean()) if inside(new).any() else 0.0
        ok = (overlap >= MIN_OVERLAP * min(new.area, o.area) and 1 / MAX_AREA_RATIO <= new.area / o.area
              <= MAX_AREA_RATIO and new.difference(o).area <= MAX_ADDED_SHARE * o.area
              and share >= NEW_BUILDING_SHARE)
    if not ok:
        return rejected("checks")
    # A redraw only: shared walls and rejected redraws keep OSM's outline anyway, and stay what they are (#41)
    shift = _offset(lab, in_o, deep, evidence, lambda x, y: (c.x + x * cos - y * sin, c.y + x * sin + y * cos),
                    others if neighbours is None else neighbours, pc)
    if shift is not None:  # right but for where it stands, as its neighbours are: left as they are
        return Check(way.id, area, seen, open_deep, "offset", shift=shift)
    return Check(way.id, area, seen, open_deep, "redrawn", orient(to_bng(new)), float(o.difference(new).area),
                 float(new.difference(o).area))


def carriageways(ways: list[Way], width) -> Polygon:
    """The drivable roads among `ways` as areas: each line buffered by half its `width(way)` (meshes.road_width)."""
    lines = [w.line().buffer(wd / 2, cap_style="flat") for w in ways
             if "highway" in w.tags and w.tags.get("highway") not in FOOTWAYS and w.tags.get("area") != "yes"
             and len(w.coords) > 1 and (wd := width(w))]
    return shapely.union_all(lines) if lines else Polygon()


def check_all(ways: list[Way], pc: PointClasses | None, width=None) -> dict[int, Check]:
    """Every closed building way checked against the point cloud (none without one). `width`: a road's width
    (meshes.road_width), so no redraw newly stands on a carriageway. Two redrawn outlines that would overlap are both
    kept as OSM draws them."""
    if pc is None:
        return {}
    roads = carriageways(ways, width) if width is not None else None
    blds = [w for w in ways if "building" in w.tags and w.closed]
    polys = [shapely.make_valid(w.polygon()) for w in blds]
    tree = shapely.STRtree(polys)
    out = {}
    for i, w in enumerate(blds):
        near = [polys[j] for j in tree.query(polys[i].buffer(GROW_M + 1.0)) if j != i]
        avoid = None
        if roads is not None and not roads.is_empty:
            avoid = roads.intersection(polys[i].buffer(GROW_M + 1.0))
        neighbours = [polys[j] for j in tree.query(polys[i].buffer(OFFSET_NEAR_M)) if j != i]
        out[w.id] = check(w, near, pc, avoid, neighbours)
    redrawn = [k for k in out.values() if k.outline is not None]
    rtree = shapely.STRtree([k.outline for k in redrawn])
    clash = set()
    for i, k in enumerate(redrawn):
        for j in rtree.query(k.outline):
            if j != i and k.outline.intersection(redrawn[j].outline).area > 0.01:
                clash |= {k.way_id, redrawn[j].way_id}
    for wid in clash:
        k = out[wid]
        out[wid] = Check(k.way_id, k.area, k.seen, k.open_deep, "rejected", why="clash")
    return out


def apply(ways: list[Way], checks: dict[int, Check]) -> list[Way]:
    """The ways with each redrawn outline in place of OSM's (same id, tags)."""
    out = []
    for w in ways:
        k = checks.get(w.id)
        if k is not None and k.outline is not None:
            w = Way(w.id, w.tags, [tuple(p) for p in k.outline.exterior.coords], [], w.replaces)
        out.append(w)
    return out
