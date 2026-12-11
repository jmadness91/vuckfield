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
- outlines that touch (terraces, semis, rows of shops) are judged together, as one outline, and redrawn together:
  the building class does not split houses, so their shared walls stay where OSM draws them (#41);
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
says. An outline left so (shared walls, a rejected redraw) that one side moved in over open ground puts right is
trimmed, its other sides exact, unless an offset explains the open ground or what is left stands on a neighbour's
roof (_trim, #41). The way keeps its
id and tags; only its outline changes, in the LIDAR's frame (the region's shift is applied before). Without the
raster the outlines stay as OSM draws them, which the build says (an error in CI).
"""
from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio import features
from rasterio.transform import Affine
from scipy import ndimage
from shapely import affinity, ops
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from .osm import Way
from .sources import POINT_CLASSES_FILE, POINT_TOPS_FILE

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
GAP_M = 0.6             # a redrawn group may open no slit narrower than twice this to the buildings round it ...
GAP_M2 = 1.0            # ... over this area
OK_REMOVED_BUILDING = 0.2  # a group member not shown wrong alone loses only what is at most this share BUILDING (D44's
                           # own redraws remove at most 18 %), else it stays as OSM draws it
ADDED_BUILDING = 0.5    # a part added to a group member is at least this share BUILDING (D44's own: 68-100 %)
FINE_M = 0.25           # those shares are read this often (strips 1-2 m wide; at the cells' 0.5 m one strip read 12 %
                        # BUILDING, 32 % at 0.25 m)
OFFSET_M = 3.0          # an outline that a shift of at most this would make right is offset, not wrong, when ...
OFFSET_NEAR_M = 15.0    # ... at least half its neighbours within this (one at least) that the point cloud sees ...
OFFSET_GAIN = 0.05      # ... would stand this much more on BUILDING moved by it too: left as OSM draws it, in line
                        # with them (local shifts are the alignment's job, #43)
TRIM_MAX_M = 6.0        # an outline left as OSM draws it (shared walls, a rejected redraw) may have one side moved in
                        # by up to this, in steps of STEP_M, the others kept exactly (#41) ...
TRIM_SHIFT_M = 10.0     # ... unless a shift of up to this puts it right as drawn: an offset explains its open ground
TRIM_OPEN = 0.5         # what a trim cuts off is at least this share OPEN (canopy and unknown cells say nothing)
TRIMMED = "one side trimmed"  # a trimmed outline's `why` (verdict redrawn)
FOOTWAYS = {"footway", "path", "cycleway", "pedestrian", "bridleway", "steps", "corridor"}
SKIP_KINDS = {"greenhouse", "glasshouse", "conservatory", "carport", "roof", "canopy", "construction", "ruins"}
RUNS_ON = "runs on past the window"  # a rejected redraw's `why`: the building class beside the outline runs on past
                                     # GROW_M into something larger (roofs.fit_roof's `replaced`, #59)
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


class PointTops:
    """#59: per 0.5 m cell, the highest return of a laser pulse that came back more than once (it saw through
    something there: scaffolding, rails, branches, wires), in m above the DTM; 0 where there is none
    (tools/point_classes.py, data/cache/<region>/point_tops_2020.tif)."""

    def __init__(self, cm: np.ndarray, west: float, north: float, res: float):
        self.h = np.asarray(cm, np.float64) / 100.0
        self.west, self.north, self.res = west, north, res

    @classmethod
    def from_geotiff(cls, path: Path) -> "PointTops":
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 27700:
                raise ValueError(f"{path}: expected EPSG:27700, got {ds.crs}")
            return cls(ds.read(1), ds.bounds.left, ds.bounds.top, ds.res[0])

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        rows, cols = self.h.shape
        return self.west, self.north - rows * self.res, self.west + cols * self.res, self.north

    def cells(self, geom) -> tuple[np.ndarray, np.ndarray]:
        """The centres (BNG) of the cells whose centre lies in `geom`."""
        x0, y0, x1, y1 = geom.bounds
        c = np.arange(math.floor((x0 - self.west) / self.res), math.ceil((x1 - self.west) / self.res))
        r = np.arange(math.floor((self.north - y1) / self.res), math.ceil((self.north - y0) / self.res))
        e, n = np.meshgrid(self.west + (c + 0.5) * self.res, self.north - (r + 0.5) * self.res)
        e, n = e.ravel(), n.ravel()
        inside = shapely.contains_xy(geom, e, n)
        return e[inside], n[inside]

    def at(self, e, n) -> np.ndarray:
        """Heights above the DTM at BNG points (the cell each lies in); 0 off the raster."""
        e, n = np.asarray(e, dtype=np.float64), np.asarray(n, dtype=np.float64)
        rows, cols = self.h.shape
        col = np.floor((e - self.west) / self.res).astype(np.int64)
        row = np.floor((self.north - n) / self.res).astype(np.int64)
        ok = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
        out = np.zeros(e.shape)
        out[ok] = self.h[row[ok], col[ok]]
        return out


def load_tops(cache_dir: Path, bbox: tuple[float, float, float, float] | None = None) -> PointTops | None:
    """The region's see-through tops (#59), as `load` the point classes: made by tools/point_classes.py, never
    downloaded by the build; missing, said on stderr (2020 shells the point cloud sees stay flat) and an error under
    VUCKFIELD_OFFLINE=1; refused when they do not cover `bbox`."""
    path = cache_dir / POINT_TOPS_FILE
    how = (f"make them where laspy[lazrs] is installed (python tools/point_classes.py {cache_dir.name}) and refresh "
           f"the CI seed (python tools/publish_source_data.py)")
    if not path.exists():
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            raise FileNotFoundError(f"{path} is not in the source-data cache and VUCKFIELD_OFFLINE=1: {how}")
        print(f"WARNING: no point tops for {cache_dir.name} ({path}): a 2020 shell the point cloud sees is drawn "
              f"flat (#59); {how}", file=sys.stderr)
        return None
    tops = PointTops.from_geotiff(path)
    if bbox is not None:
        w, s, e, n = tops.bounds
        if w > bbox[0] + 1e-6 or s > bbox[1] + 1e-6 or e < bbox[2] - 1e-6 or n < bbox[3] - 1e-6:
            raise ValueError(f"{path} covers {tops.bounds}, not the region {bbox}: {how}")
    return tops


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
    shift: tuple[float, float] | None = None  # offset (or ok in a group left offset): the shift (BNG east, north)
    # that would put it right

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


def _squared(poly: Polygon, ref: Polygon, turn: bool = True) -> Polygon | None:
    """`poly` (in the old outline's frame) squared to the old outline's axes, or (`turn`) to its own where the point
    cloud shows the building turned from OSM's (The Highlands: ~6 degrees), whichever keeps closer to it."""
    cands = [_square(poly, ref)]
    tilt = _orientation(poly.simplify(SIMPLIFY_M))
    if turn and abs(math.degrees(tilt)) > MIN_TILT_DEG:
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


def _share(poly: Polygon, pc: PointClasses, dx: float = 0.0, dy: float = 0.0, step: float = STEP_M,
           of: int = BUILDING) -> float | None:
    """The share of `poly` (BNG) that is BUILDING (or `of`) when moved by (dx, dy), sampled every `step`; None if it
    covers no sample. A strip a metre or two wide needs a finer step than the cells (FINE_M)."""
    x0, y0, x1, y1 = poly.bounds
    xs, ys = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
    m = shapely.contains_xy(poly, xs, ys)
    return float((pc.at(xs[m] + dx, ys[m] + dy) == of).mean()) if m.any() else None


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


def check(way: Way, others: list[Polygon], pc: PointClasses, avoid=None, neighbours=None,
          evidence: float | None = None, touch: bool = True) -> Check:
    """What the point cloud says about `way`'s outline (BNG, already shifted onto the LIDAR); `others`: the other
    buildings' outlines near it, as drawn; `avoid`: carriageways a redrawn outline must not newly stand on;
    `neighbours`: the other outlines within OFFSET_NEAR_M, which say whether it is offset with them (default
    `others`). `evidence` (m^2): OPEN ground deeper than EDGE_M that shows it wrong, if not D44's; `touch`: whether
    an outline touching another is left for its shared walls; a group's union (_group) is not, and is squared to
    OSM's axes only, which its members' shared walls keep."""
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
    if evidence is None:
        evidence = max(EVIDENCE_M2, EVIDENCE_SHARE * area)
    if open_deep < evidence:
        return Check(way.id, area, seen, open_deep, "ok")
    # building cells near it: nearer to it than to any other outline, in no other outline
    mine = ~inside(rest)
    if near:
        mine &= shapely.distance(o, pts).reshape(A.shape) <= shapely.distance(rest, pts).reshape(A.shape)
    building = (lab == BUILDING) & inside(window) & mine
    rim = inside(window.difference(window.buffer(-STEP_M, **MITRE)))
    if touch and near and min(q.distance(o) for q in near) < TOUCH_M:
        return Check(way.id, area, seen, open_deep, "shared-walls")

    rejected = lambda why: Check(way.id, area, seen, open_deep, "rejected", why=why)  # noqa: E731
    # what would be added: each part must meet the outline along CONTACT_M (else it hangs on by a neck: another
    # building) and stop inside the window (else the building class runs on into something larger)
    added = _additions(o, in_o, building, rim, a0, b0)
    if added is None:
        return rejected(RUNS_ON)
    new = o.difference(_cells_polygon((lab == OPEN) & in_o, a0, b0)).union(_cells_polygon(added, a0, b0))
    new = new.buffer(-SMOOTH_M, **MITRE).buffer(SMOOTH_M, **MITRE)
    new = new.buffer(SMOOTH_M, **MITRE).buffer(-SMOOTH_M, **MITRE)
    new = _largest(shapely.make_valid(new))
    if new is not None:
        new = _squared(Polygon(new.exterior), o, touch)  # no holes: a courtyard the point cloud finds stays roofed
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


def _polygons(geom) -> list[Polygon]:
    return [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and not g.is_empty]


def _solid(geom):
    """Only the polygons of `geom` (an overlay's stray lines and points dropped), as one geometry."""
    parts = _polygons(shapely.make_valid(geom))
    return shapely.union_all(parts) if parts else Polygon()


def _split(parts: list[Polygon], polys: list[Polygon]) -> list[Polygon]:
    """Parts added beside touching outlines `polys`, cut where their shared walls run on: a part along two outlines
    that share a wall is cut on the line of the wall's straight stretch nearest it (the longest of those as near),
    carried on across the part."""
    def along(q, p):
        return shapely.intersection(q.boundary, p.buffer(0.01, **MITRE)).length > 0.1

    for i, a in enumerate(polys):
        for j in range(i + 1, len(polys)):
            b = polys[j]
            if a.distance(b) >= TOUCH_M or not any(along(q, a) and along(q, b) for q in parts):
                continue
            shared = a.boundary.intersection(b.buffer(TOUCH_M, **MITRE))
            segs = [np.asarray(g.coords) for g in getattr(shared, "geoms", [shared]) if g.geom_type == "LineString"]
            segs = [(s[k], s[k + 1]) for s in segs for k in range(len(s) - 1)]
            if not segs:
                continue
            out = []
            for q in parts:
                if not (along(q, a) and along(q, b)):
                    out.append(q)
                    continue
                p0, p1 = min(segs, key=lambda s: (round(shapely.LineString(s).distance(q), 3),
                                                  -np.hypot(*(s[1] - s[0]))))
                d = (p1 - p0) / max(np.hypot(*(p1 - p0)), 1e-9)
                out += _polygons(ops.split(q, shapely.LineString([p0 - d * 2 * GROW_M, p1 + d * 2 * GROW_M])))
            parts = out
    return parts


def _group(members: list[tuple[Way, Polygon, Check]], others: list[Polygon], pc: PointClasses, avoid=None,
           neighbours=None) -> dict[int, Check]:
    """Touching outlines (a terrace, a pair of semis, a row of shops) judged together (#41): their union is checked
    as one outline, shown wrong if one of them is (D44's evidence for the strictest of those), and offset, redrawn or
    left as one. A redrawn union is cut back into its members along their shared walls, which stay exactly where OSM
    draws them (the building class cannot split houses, so it never moves one); each member keeps what is left of
    its own outline, and takes the parts added beside it (at least ADDED_BUILDING of each BUILDING), cut on a shared
    wall's line where one runs along two. A member not shown wrong alone (verdict `ok`) is never grown, as D44 grows
    no outline it does not show wrong (most houses have unmapped extensions): a part running along it is left out,
    and it is trimmed only where what it loses is open ground (OK_REMOVED_BUILDING). All are left as OSM draws them
    (still `shared-walls`, with why) if no member shown wrong changes, two members overlap, one ends up in two
    blocks, fails D44's checks or turns unsquare, or a slit narrower than twice GAP_M opens between them and the
    buildings round them. `members`: (way, outline, its own check); `others`, `avoid`, `neighbours`: as for check(),
    round the union."""
    polys = [p for _, p, _ in members]
    wrong = [k for _, _, k in members if k.verdict == "shared-walls"]

    def left(why):
        return {k.way_id: (Check(k.way_id, k.area, k.seen, k.open_deep, k.verdict, why=f"group: {why}")
                           if k.verdict == "shared-walls" else k) for _, _, k in members}

    u = shapely.make_valid(shapely.union_all([p.buffer(TOUCH_M / 2, **MITRE) for p in polys])
                           .buffer(-TOUCH_M / 2, **MITRE))
    if len(_polygons(u)) != 1:
        return left("members meet at a corner")
    u = _polygons(u)[0]
    if u.interiors:
        return left("round a courtyard")
    union = Way(max(w.id for w, _, _ in members), {"building": "yes"}, list(u.exterior.coords))
    evidence = min(max(EVIDENCE_M2, EVIDENCE_SHARE * k.area) for k in wrong)
    k = check(union, others, pc, avoid, neighbours, evidence=evidence, touch=False)
    if k.verdict == "offset":  # the group is offset with its neighbours: all of it left in line with them; its ok
        # members (not shown wrong alone) stay ok, but carry the group's shift: where their roofs are sampled (#52)
        return {m.way_id: (Check(m.way_id, m.area, m.seen, m.open_deep, "offset", shift=k.shift)
                           if m.verdict == "shared-walls" else replace(m, shift=k.shift)) for _, _, m in members}
    if k.verdict != "redrawn":
        return left(k.why or ("not shown wrong as one" if k.verdict == "ok" else k.verdict))
    # What changed, less what is narrower than EDGE_M: the members' sides seldom line up, and a side squared between
    # them takes slivers from one and gives them to the next; there OSM's sides stay.
    # (an opening; g's own edges kept exactly where it reaches them, so what is added meets a member's side exactly)
    thick = lambda g: g.intersection(shapely.make_valid(g).buffer(-EDGE_M / 2, **MITRE)  # noqa: E731
                                     .buffer(EDGE_M / 2 + 1e-6, **MITRE))
    drawn = shapely.union_all(polys)  # not `u`: what is added must meet the members' own sides exactly
    removed = thick(drawn.difference(k.outline))
    pieces = {w.id: _solid(p.difference(removed)) for w, p, _ in members}
    for (w, p, own) in members:  # a member not shown wrong alone loses only open ground, else stays as drawn
        lost = p.difference(pieces[w.id])
        if own.verdict == "ok" and lost.area > 0.5 and (_share(lost, pc, step=FINE_M) or 0.0) > OK_REMOVED_BUILDING:
            pieces[w.id] = p  # (town-centre 422954705: a third of its trim was roof, and left a ledge)
    kept = {wid: g.buffer(0.01, **MITRE) for wid, g in pieces.items()}  # what each keeps of its own, before additions
    for whole in _polygons(shapely.make_valid(thick(k.outline.difference(drawn)))):
        # Added only beside members shown wrong, and mostly roof: one that runs on along a member not shown wrong
        # would step out past that member's side (town-centre 460094940 beside 460094840), and the union's squared
        # side can carry on over a lawn (422968688)
        if any(o.verdict == "ok" and shapely.intersection(whole.boundary, kept[w.id]).length >= EDGE_M
               for w, _, o in members) or (_share(whole, pc, step=FINE_M) or 0.0) < ADDED_BUILDING:
            continue
        for part in _split([whole], polys):  # (a part cut on a shared wall's line runs along the other member's
            # part there, which says nothing about whose it is: contact is with what each keeps of its own)
            contact = [shapely.intersection(part.boundary, kept[w.id]).length for w, _, _ in members]
            best = int(np.argmax(contact))
            # it joins the one member it runs along; along two (whose it is, nothing says) or none, it is left out
            if contact[best] >= EDGE_M and contact[best] >= 0.9 * sum(contact):
                wid = members[best][0].id
                pieces[wid] = _solid(shapely.union(pieces[wid], part, grid_size=1e-6))  # one block, not two apart
    out = {}
    for w, p, own in members:
        parts = _polygons(shapely.make_valid(pieces[w.id]))
        new = max(parts, key=lambda g: g.area) if parts else None
        if new is None or sum(g.area for g in parts) - new.area > MIN_PART_M2:
            return left("a member in two blocks")
        new = orient(Polygon(new.exterior))
        if new.symmetric_difference(p).area < 0.5:
            out[w.id] = own  # untouched: as OSM draws it
            continue
        share = _share(new, pc)
        for failed, what in ((new.intersection(p).area < MIN_OVERLAP * min(new.area, p.area), "overlap"),
                             (not 1 / MAX_AREA_RATIO <= new.area / p.area <= MAX_AREA_RATIO, "area"),
                             (new.difference(p).area > MAX_ADDED_SHARE * p.area, "added"),
                             (share is None or share < NEW_BUILDING_SHARE, "building share")):
            if failed:
                return left(f"a member's {what}")
        turn = lambda g: affinity.rotate(g, -_orientation(p), origin=p.centroid, use_radians=True)  # noqa: E731
        if _off_axis(turn(new)) > _off_axis(turn(p)) + MAX_OFF_AXIS:
            return left("not square")
        out[w.id] = Check(w.id, own.area, own.seen, own.open_deep, "redrawn", new, float(p.difference(new).area),
                          float(new.difference(p).area))
    after = [c.outline if c.outline is not None else p for (_, p, _), c in zip(members, out.values())]
    if any(after[i].intersection(after[j]).area > 0.01 for i in range(len(after)) for j in range(i + 1, len(after))):
        return left("members overlap")
    if not any(out[k.way_id].outline is not None for k in wrong):  # what showed the group wrong is not what changed
        return left("its wrong members unchanged")  # (ringles-cross 460347878: a corner off the square; its ok
        # neighbour alone would have been trimmed)
    fixed = [q for q in others if q.distance(u) < 2 * GAP_M]
    slit = lambda g: g.buffer(GAP_M, **MITRE).buffer(-GAP_M, **MITRE).difference(g).area  # noqa: E731
    if slit(shapely.union_all(after + fixed)) > slit(shapely.union_all(polys + fixed)) + GAP_M2:
        return left("a gap at a wall")
    return out


def _trim(poly: Polygon, others: list[Polygon], neighbours: list[Polygon], pc: PointClasses
          ) -> tuple[Polygon | None, str]:
    """#41: an outline left as OSM draws it (shared walls, a rejected redraw; BNG) put right by moving one side in, by
    at most TRIM_MAX_M in steps of STEP_M, every other side kept exactly (shared walls among them): the side moved is
    no shared wall (along it, no other outline within TOUCH_M), what it cuts off is open ground (at most
    OK_REMOVED_BUILDING BUILDING and at least TRIM_OPEN OPEN, read every FINE_M), and what is left is one block of
    at least half the area that D44 would leave as it is: OPEN ground deeper than EDGE_M under its own evidence, and
    at least NEW_BUILDING_SHARE BUILDING. Once it is, the side moves on while each further step it cuts off is open
    ground too, to the building class's edge (D44's own test leaves up to its evidence, a strip 2.5 m deep along a
    12 m side). Open ground that would part what is left in two runs across the outline: two buildings drawn as one,
    so that side is not moved at all. Of the sides that can be, the one cutting off least is moved. `others`: the
    other outlines near it as drawn now; `neighbours`: OSM's within OFFSET_NEAR_M.
    No side is moved where an offset explains the open ground: a shift of up to TRIM_SHIFT_M that puts the outline
    right as drawn (D49's test) and leaves it clear of `others`, or that its neighbours want too (D49's vote, among
    those the point cloud sees where drawn or moved by it). A row drawn 5 m off its houses (ringles-cross
    484248781-785) would be halved, a house drawn 7 m off (town-centre 471248309) cut to its southern half.
    Nor where what is left stands on a neighbour's roof: the building class under it runs on, through no other
    outline, MIN_PART_M2 into an outline it does not touch (town-centre 488343698's strip is 439592136's roof, seen
    past that outline across a 1.6 m gap): nothing then says where this building stands. Nor where a neighbour it
    touches is drawn over the same open ground in line (its part of the band cut off open ground too): trimmed alone,
    the row would step (D49).
    (No slit test, as D59's: a side moved is refused where a neighbour touches it, and a neighbour TOUCH_M off or more
    is left further than twice GAP_M off, the open ground that shows an outline wrong lying deeper than EDGE_M. A wall
    shared across the side moved can be cut away whole, leaving the two at a corner: town-centre 548750613 and
    421838039 stand 0.41 m apart there, a notch 0.4 by 0.35 m, under D59's GAP_M2.)
    Returns (the trimmed outline, oriented, in BNG, or None; what was found: "trimmed", "offset", "no trim",
    "a neighbour's roof")."""
    th, c = _orientation(poly), poly.centroid
    to_frame = lambda g: affinity.rotate(affinity.translate(g, -c.x, -c.y), -th, origin=(0, 0), use_radians=True)  # noqa: E731
    to_bng = lambda g: affinity.translate(affinity.rotate(g, th, origin=(0, 0), use_radians=True), c.x, c.y)  # noqa: E731
    o = to_frame(poly)
    a0, b0, a1, b1 = o.buffer(GROW_M, **MITRE).bounds
    a0, b0 = math.floor(a0 / STEP_M) * STEP_M, math.floor(b0 / STEP_M) * STEP_M
    A, B = np.meshgrid(a0 + (np.arange(math.ceil((a1 - a0) / STEP_M)) + 0.5) * STEP_M,
                       b0 + (np.arange(math.ceil((b1 - b0) / STEP_M)) + 0.5) * STEP_M)
    cos, sin = math.cos(th), math.sin(th)
    lab = pc.at(c.x + A * cos - B * sin, c.y + A * sin + B * cos)
    is_open, is_building = lab == OPEN, lab == BUILDING
    pts = shapely.points(A.ravel(), B.ravel())
    inside = lambda g: (shapely.contains(g, pts).reshape(A.shape) if not g.is_empty  # noqa: E731
                        else np.zeros(A.shape, bool))
    cell = STEP_M * STEP_M
    in_o, deep = inside(o), inside(o.buffer(-EDGE_M, **MITRE))
    evidence = max(EVIDENCE_M2, EVIDENCE_SHARE * poly.area)

    # an offset: shifts (cells; the window runs GROW_M past the outline, so a roll wraps nothing in) that put it right
    n = int(round(TRIM_SHIFT_M / STEP_M))
    cands = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            if (i == 0 and j == 0) or math.hypot(i, j) * STEP_M > TRIM_SHIFT_M + 1e-9:
                continue
            if (is_open & np.roll(deep, (j, i), axis=(0, 1))).sum() * cell >= evidence:
                continue
            share = float(is_building[np.roll(in_o, (j, i), axis=(0, 1))].mean())
            if share >= NEW_BUILDING_SHARE:
                cands.append((share, -math.hypot(i, j), (i * cos - j * sin) * STEP_M, (i * sin + j * cos) * STEP_M))
    if cands:
        cands.sort(reverse=True)
        drawn = shapely.union_all(others) if others else Polygon()
        if any(affinity.translate(poly, dx, dy).intersection(drawn).area <= MAX_CUT_M2 for _, _, dx, dy in cands):
            return None, "offset"
        samples = []  # each neighbour's sample points (as _share takes them) and its share of BUILDING as drawn
        for q in neighbours:
            x0, y0, x1, y1 = q.bounds
            xs, ys = np.meshgrid(np.arange(x0 + STEP_M / 2, x1, STEP_M), np.arange(y0 + STEP_M / 2, y1, STEP_M))
            m = shapely.contains_xy(q, xs, ys)
            if m.any():
                samples.append((xs[m], ys[m], float((pc.at(xs[m], ys[m]) == BUILDING).mean())))
        for _, _, dx, dy in cands:
            shifted = [(s, float((pc.at(xs + dx, ys + dy) == BUILDING).mean())) for xs, ys, s in samples]
            votes = [t - s for s, t in shifted if max(s, t) >= SEEN_SHARE]
            if votes and 2 * sum(g >= OFFSET_GAIN for g in votes) >= len(votes):
                return None, "offset"

    # the sides: half-planes in the frame keeping all but a strip d deep along one side of the bounds
    x0, y0, x1, y1 = o.bounds
    far = 2 * GROW_M
    touching = shapely.union_all([to_frame(q) for q in others if q.distance(poly) < TOUCH_M]).buffer(TOUCH_M)
    beside = [q for q in others if q.distance(poly) < TOUCH_M]

    def open_ground(g):  # at most OK_REMOVED_BUILDING of it BUILDING, at least TRIM_OPEN OPEN
        return ((_share(g, pc, step=FINE_M) or 0.0) <= OK_REMOVED_BUILDING
                and (_share(g, pc, step=FINE_M, of=OPEN) or 0.0) >= TRIM_OPEN)

    best = None
    for side in range(4):
        found, prev = None, poly
        for d in np.arange(1, int(round(TRIM_MAX_M / STEP_M)) + 1) * STEP_M:
            half = (shapely.box(x0 + d, y0 - far, x1 + far, y1 + far),
                    shapely.box(x0 - far, y0 - far, x1 - d, y1 + far),
                    shapely.box(x0 - far, y0 + d, x1 + far, y1 + far),
                    shapely.box(x0 - far, y0 - far, x1 + far, y1 - d))[side]
            inter = shapely.make_valid(poly.intersection(to_bng(half)))  # in BNG: OSM's vertices exact
            parts = _polygons(inter)
            if not parts:
                break
            if not open_ground(shapely.make_valid(poly.difference(inter))):
                break  # the strip is roof, or says nothing: deeper ones too
            if found is not None and not open_ground(shapely.make_valid(prev.difference(inter))):
                break  # past the open ground's edge
            kept = max(parts, key=lambda g: g.area)
            if sum(g.area for g in parts) - kept.area > MIN_PART_M2:
                found = None  # the open ground runs across it: two buildings drawn as one, not one too big
                break
            if kept.area < poly.area / MAX_AREA_RATIO:
                break
            # a neighbour it touches drawn over the same open ground in line (its part of the band cut off is open
            # ground too): trimmed alone, the row would step (D49; review of D41.2: Paws N Claws, 441743636, 1.5 m
            # out of line with 676049742, whose strip is as open but under D44's evidence)
            band = to_bng(half.envelope.symmetric_difference(shapely.box(x0 - far, y0 - far, x1 + far, y1 + far)))
            if any((p := shapely.make_valid(q.intersection(band))).area >= MIN_PART_M2 and open_ground(p)
                   for q in beside):
                found = None
                break
            # the side moved: OSM's sides in the strip that run along the cut (a shared wall across it is shortened)
            moved = o.boundary.difference(half)
            along = [seg for g in getattr(moved, "geoms", [moved]) if g.geom_type == "LineString"
                     for seg in zip(g.coords[:-1], g.coords[1:])
                     if (abs(seg[1][1] - seg[0][1]) >= abs(seg[1][0] - seg[0][0])) == (side < 2)]
            if along and not touching.is_empty and \
                    shapely.MultiLineString(along).intersection(touching).length > STEP_M:
                break  # a shared wall: it stays where OSM draws it
            k = to_frame(kept)
            in_k = inside(k)
            if not in_k.any():
                break
            open_k = float((is_open & inside(k.buffer(-EDGE_M, **MITRE))).sum() * cell)
            if (open_k < max(EVIDENCE_M2, EVIDENCE_SHARE * kept.area)
                    and float(is_building[in_k].mean()) >= NEW_BUILDING_SHARE):
                found = (float(poly.area - kept.area), kept)  # right: on while what it cuts off is open ground
            elif found is not None:
                break
            prev = inter
        if found is not None and (best is None or found[0] < best[0]):
            best = found
    if best is None:
        return None, "no trim"
    new = orient(Polygon(best[1].exterior))
    in_k = inside(to_frame(new))
    masks = [inside(to_frame(q)) for q in others]
    for idx, q in enumerate(others):
        if q.distance(poly) < TOUCH_M or not masks[idx].any():
            continue
        blocked = np.zeros(A.shape, bool)  # every other outline: a row's class runs on through its party walls
        for jdx, m in enumerate(masks):
            if jdx != idx:
                blocked |= m
        parts, _ = ndimage.label(is_building & ~blocked, structure=np.ones((3, 3)))
        ids = np.intersect1d(parts[in_k], parts[masks[idx]])
        if (np.isin(parts, ids[ids > 0]) & masks[idx]).sum() * cell >= MIN_PART_M2:
            return None, "a neighbour's roof"
    return new, "trimmed"


def _touching(idx: list[int], polys: list[Polygon], tree) -> list[list[int]]:
    """The outlines among `idx` that touch (nearer than TOUCH_M), in connected groups."""
    parent = {i: i for i in idx}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in idx:
        for j in tree.query(polys[i].buffer(TOUCH_M)):
            j = int(j)
            if j in parent and j != i and polys[i].distance(polys[j]) < TOUCH_M:
                parent[root(i)] = root(j)
    groups: dict[int, list[int]] = {}
    for i in idx:
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


def check_all(ways: list[Way], pc: PointClasses | None, width=None) -> dict[int, Check]:
    """Every closed building way checked against the point cloud (none without one). `width`: a road's width
    (meshes.road_width), so no redraw newly stands on a carriageway. Touching outlines one of which is shown wrong
    are judged together (_group, #41). Two redrawn outlines that would overlap are both kept as OSM draws them (with
    their groups)."""
    if pc is None:
        return {}
    roads = carriageways(ways, width) if width is not None else None
    blds = [w for w in ways if "building" in w.tags and w.closed]
    polys = [shapely.make_valid(w.polygon()) for w in blds]
    tree = shapely.STRtree(polys)

    def around(geom, skip):
        near = [polys[j] for j in tree.query(geom.buffer(GROW_M + 1.0)) if j not in skip]
        avoid = None
        if roads is not None and not roads.is_empty:
            avoid = roads.intersection(geom.buffer(GROW_M + 1.0))
        neighbours = [polys[j] for j in tree.query(geom.buffer(OFFSET_NEAR_M)) if j not in skip]
        return near, avoid, neighbours

    out = {}
    for i, w in enumerate(blds):
        near, avoid, neighbours = around(polys[i], {i})
        out[w.id] = check(w, near, pc, avoid, neighbours)
    own = dict(out)
    group_of: dict[int, tuple[int, ...]] = {}
    for g in _touching([i for i, w in enumerate(blds) if out[w.id].verdict in ("ok", "shared-walls")], polys, tree):
        if not any(out[blds[i].id].verdict == "shared-walls" for i in g):
            continue
        if len(g) < 2:  # it touches only outlines the point cloud does not judge (not seen, glasshouses): left
            k = out[blds[g[0]].id]
            out[k.way_id] = Check(k.way_id, k.area, k.seen, k.open_deep, k.verdict,
                                  why="touches only unjudged outlines")
            continue
        near, avoid, neighbours = around(shapely.union_all([polys[i] for i in g]), set(g))
        out.update(_group([(blds[i], polys[i], out[blds[i].id]) for i in g], near, pc, avoid, neighbours))
        for i in g:
            group_of[blds[i].id] = tuple(blds[j].id for j in g)
    redrawn = [k for k in out.values() if k.outline is not None]
    rtree = shapely.STRtree([k.outline for k in redrawn])
    clash = set()
    for i, k in enumerate(redrawn):
        for j in rtree.query(k.outline):
            if (j != i and redrawn[j].way_id not in group_of.get(k.way_id, ())
                    and k.outline.intersection(redrawn[j].outline).area > 0.01):
                clash |= {k.way_id, redrawn[j].way_id}
    for wid in clash | {m for wid in clash for m in group_of.get(wid, ())}:
        k = own[wid]
        if wid in group_of:  # the whole group goes back to OSM's outlines
            out[wid] = k if k.verdict != "shared-walls" else Check(k.way_id, k.area, k.seen, k.open_deep, k.verdict,
                                                                  why="group: clash")
        else:
            out[wid] = Check(k.way_id, k.area, k.seen, k.open_deep, "rejected", why="clash")
    # #41: an outline left as OSM draws it that one side moved in puts right, no offset explaining it, is trimmed
    # (_trim; not one standing in a larger building, RUNS_ON). Each is judged against the others as drawn before.
    drawn = [out[w.id].outline if out[w.id].outline is not None else polys[i] for i, w in enumerate(blds)]
    trimmed = {}
    for i, w in enumerate(blds):
        k = out[w.id]
        if k.verdict not in ("shared-walls", "rejected") or k.why == RUNS_ON:
            continue
        near = [drawn[j] for j in tree.query(polys[i].buffer(GROW_M + 1.0)) if j != i]
        neighbours = [polys[j] for j in tree.query(polys[i].buffer(OFFSET_NEAR_M)) if j != i]
        new, _ = _trim(polys[i], near, neighbours, pc)
        if new is not None:
            trimmed[w.id] = Check(k.way_id, k.area, k.seen, k.open_deep, "redrawn", new,
                                  float(polys[i].difference(new).area), 0.0, why=TRIMMED)
    out.update(trimmed)
    return out


def offset_shifts(checks: dict[int, Check]) -> dict[int, tuple[float, float]]:
    """The recorded shift of each outline left offset with its street (D49/D50), and of each ok member of a group left
    offset (so the two halves of a semi are sampled alike): where its roof is sampled (#52)."""
    return {wid: k.shift for wid, k in checks.items() if k.verdict in ("offset", "ok") and k.shift is not None}


def runs_on(checks: dict[int, Check]) -> set[int]:
    """The outlines whose redraw was refused because the building class beside them runs on past the window (RUNS_ON):
    each stands in a larger building the point cloud saw (roofs.fit_roof's `replaced`, D59.2). A group's union refused
    so (a member's verdict "shared-walls", why "group: " + RUNS_ON) is not one: none in eleven regions."""
    return {wid for wid, k in checks.items() if (k.verdict, k.why) == ("rejected", RUNS_ON)}


def apply(ways: list[Way], checks: dict[int, Check]) -> list[Way]:
    """The ways with each redrawn outline in place of OSM's (same id, tags)."""
    out = []
    for w in ways:
        k = checks.get(w.id)
        if k is not None and k.outline is not None:
            w = Way(w.id, w.tags, [tuple(p) for p in k.outline.exterior.coords], [], w.replaces)
        out.append(w)
    return out
