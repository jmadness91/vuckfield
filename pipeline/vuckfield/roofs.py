"""Building heights and roof shapes, fitted to the LIDAR, and the geometry that follows from them.

Every roof is described in the building's own frame: its minimum rotated rectangle, with `a` along
the long side and `b` across it (half-sizes hl >= hw). A roof shape is a set of planar regions in
that frame, each with a height function f in [0, 1] (0 at the eaves, 1 at the ridge):

    flat      one region, f = 0
    gabled    ridge along a: two halves, f = 1 - |b| / hw
    gabled_x  ridge across (along b): two halves, f = 1 - |a| / hl
    hipped    four regions split by the hip lines, f = (hw - |b|) / hw on the sides and
              (hl - |a|) / hw on the ends (equal pitch all round)
    shed      one slope (a lean-to), high along the +b edge: f = (b + hw) / 2hw
    shed_x    one slope, high along the +a edge: f = (a + hl) / 2hl

A complex roof (#0008) is several such roofs, its wings, each over its own rectangle (`Wing`); where wings
overlap the highest wins, so a cross gable meets the main roof in valleys and a lower extension meets the
taller wall above it (`wings.py` fits them to the LIDAR).

The footprint is cut by those regions, so every roof piece is planar and the walls under it
follow the roof line exactly: gable ends come out as walls rising to the ridge.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
import trimesh
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from .align import footprint_samples
from .osm import Way
from .terrain import Terrain

SHAPES = ("flat", "gabled", "gabled_x", "hipped", "shed", "shed_x")
MIN_LIDAR_COVERAGE = 0.5   # fraction of footprint samples on raised ground to trust the LIDAR
ROOF_SAMPLE_MIN_M = 1.5    # samples lower than this above ground are not roof
MIN_PITCHED_RISE_M = 0.8   # less rise than this is a flat roof
FLAT_TOLERANCE = 1.1       # flat wins only if it fits within 10% of the best pitched model
HIP_GAIN = 0.9             # hipped must beat gabled by 10% to be chosen (gabled is commoner here)
SHED_GAIN = 0.8            # a lean-to must beat a gable by 20% (a gable whose other half is off the footprint)
WINGS_MIN_RMS_M = 0.2      # a single roof fitting worse than this may be several wings (#0008)
FIT_INSET_M = 1.0          # ignore 1 m round the edge: 1 m pixels there blend roof, gutter and ground
TRIM_FRACTION = 0.15       # refit without the worst 15% of samples (trees, chimneys, dormers)
LOCAL_SHIFT_M = 1.0        # per-building search radius for sampling (after the region-wide shift)
HOUSE_SPREAD_M = 2.0       # a house whose roof spans more height than this is not flat
HOUSE_TYPES = {"house", "detached", "semidetached_house", "terrace", "residential", "bungalow"}
SMALL_UNTYPED_M2 = 200.0   # building=yes this small is almost always a house in Ridgewood
EAVE_RANGE_M = (2.0, 30.0)
RISE_RANGE_M = (0.0, 8.0)
DEFAULT_PITCH_DEG = 35.0
GRID_M = 1e-4

OSM_ROOF_SHAPES = {"flat": "flat", "gabled": "gabled", "hipped": "hipped", "pyramidal": "hipped",
                   "half-hipped": "hipped", "skillion": "gabled", "gambrel": "gabled", "mansard": "hipped"}
DEFAULT_EAVE_M = {"house": 5.2, "detached": 5.2, "semidetached_house": 5.2, "terrace": 5.2,
                  "residential": 5.2, "bungalow": 2.6, "apartments": 9.0, "garage": 2.4,
                  "garages": 2.4, "shed": 2.2, "roof": 2.6}
FLAT_BY_DEFAULT = {"garage", "garages", "shed", "commercial", "retail", "industrial", "warehouse", "roof"}
FALLBACK_EAVE_M = 5.0


@dataclass(frozen=True)
class Frame:
    cx: float
    cy: float
    ux: float  # unit vector along the long side
    uy: float
    hl: float  # half-length (along u)
    hw: float  # half-width (across)

    @classmethod
    def of(cls, poly: Polygon) -> "Frame":
        rect = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        e1, e2 = rect[1] - rect[0], rect[2] - rect[1]
        long_, short = (e1, e2) if np.linalg.norm(e1) >= np.linalg.norm(e2) else (e2, e1)
        u = long_ / np.linalg.norm(long_)
        c = rect.mean(axis=0)
        return cls(float(c[0]), float(c[1]), float(u[0]), float(u[1]),
                   float(np.linalg.norm(long_) / 2), float(np.linalg.norm(short) / 2))

    def to_ab(self, x, y):
        dx, dy = np.asarray(x) - self.cx, np.asarray(y) - self.cy
        return dx * self.ux + dy * self.uy, -dx * self.uy + dy * self.ux

    def from_ab(self, a, b):
        a, b = np.asarray(a), np.asarray(b)
        return self.cx + a * self.ux - b * self.uy, self.cy + a * self.uy + b * self.ux

    def shifted(self, dx: float, dy: float) -> "Frame":
        return Frame(self.cx + dx, self.cy + dy, self.ux, self.uy, self.hl, self.hw)

    def flipped(self) -> "Frame":
        """The same rectangle seen from the other end: a -> -a, b -> -b."""
        return Frame(self.cx, self.cy, -self.ux, -self.uy, self.hl, self.hw)

    def turned(self) -> "Frame":
        """The same rectangle with a along the old b (and b along the old -a)."""
        return Frame(self.cx, self.cy, -self.uy, self.ux, self.hw, self.hl)

    def rectangle(self, grow: float = 0.0) -> Polygon:
        a = np.array([-1, 1, 1, -1]) * (self.hl + grow)
        b = np.array([-1, -1, 1, 1]) * (self.hw + grow)
        return Polygon(np.column_stack(self.from_ab(a, b)))


@dataclass(frozen=True)
class Wing:
    """One section of a roof: a simple shape over its frame's rectangle (BNG metres). Hipped wings keep hl >= hw."""
    frame: Frame
    shape: str
    eave: float    # metres above Roof.ground
    rise: float

    @property
    def ridge(self) -> float:
        return self.eave + self.rise


@dataclass(frozen=True)
class Roof:
    shape: str     # one of SHAPES, or "complex" (several wings)
    ground: float  # metres OD the eave/ridge heights are measured from
    eave: float    # metres above ground (complex: the lowest wing's)
    rise: float    # ridge minus eave, metres (complex: highest ridge minus lowest eave)
    source: str    # "lidar" | "lidar-percentiles" | "tags" | "default"
    wings: tuple[Wing, ...] = ()  # complex roofs and lean-tos; otherwise one wing over the footprint's frame

    @property
    def ridge(self) -> float:
        return self.eave + self.rise


def _f(shape: str, a, b, frame: Frame):
    """Height fraction over the whole rectangle (the max of the region planes, i.e. the roof)."""
    hl, hw = frame.hl, frame.hw
    if shape == "shed":
        return np.clip((np.asarray(b, dtype=float) + hw) / (2 * hw), 0, 1)
    if shape == "shed_x":
        return np.clip((np.asarray(a, dtype=float) + hl) / (2 * hl), 0, 1)
    a, b = np.abs(a), np.abs(b)
    if shape == "flat":
        return np.zeros_like(a)
    if shape == "gabled":
        return np.clip(1 - b / hw, 0, 1)
    if shape == "gabled_x":
        return np.clip(1 - a / hl, 0, 1)
    return np.clip(np.minimum(hw - b, hl - a) / hw, 0, 1)  # hipped


def _regions(shape: str, frame: Frame) -> list[Polygon]:
    """Planar roof regions in a/b frame coords, covering the rectangle with margin. Heights always
    come from the single continuous `_f`, so points shared by neighbouring pieces agree exactly."""
    hl, hw = frame.hl, frame.hw
    big = 2 * (hl + hw) + 10
    if shape in ("flat", "shed", "shed_x"):
        return [box(-big, -big, big, big)]
    if shape == "gabled":
        return [box(-big, 0, big, big), box(-big, -big, big, 0)]
    if shape == "gabled_x":
        return [box(0, -big, big, big), box(-big, -big, 0, big)]
    # hipped: hip lines leave the ridge ends (+-r, 0) at 45 degrees to the corners.
    # A square footprint has no ridge (r = 0): the sides become triangles, i.e. a pyramid.
    r, k = hl - hw, 1.5
    far = (r + k * hw, k * hw)
    ridge_n = [(r, 0), (-r, 0)] if r > GRID_M else [(0, 0)]
    ridge_s = [(-r, 0), (r, 0)] if r > GRID_M else [(0, 0)]
    return [
        Polygon([(-far[0], far[1]), (far[0], far[1]), *ridge_n]),
        Polygon([(-far[0], -far[1]), *ridge_s, (far[0], -far[1])]),
        Polygon([(far[0], far[1]), (far[0], -far[1]), (r, 0)]),
        Polygon([(-far[0], far[1]), (-r, 0), (-far[0], -far[1])]),
    ]


# --- fitting -----------------------------------------------------------------

def _lstsq(f: np.ndarray, h: np.ndarray) -> tuple[float, float]:
    if np.ptp(f) < 1e-6:
        return float(h.mean()), 0.0
    (eave, rise), *_ = np.linalg.lstsq(np.column_stack([np.ones_like(f), f]), h, rcond=None)
    return (float(h.mean()), 0.0) if rise < 0 else (float(eave), float(rise))


def _trimmed_fit(f: np.ndarray, h: np.ndarray) -> tuple[float, float, float]:
    """(rms, eave, rise): least squares, then again without the worst TRIM_FRACTION of samples."""
    eave, rise = _lstsq(f, h)
    resid = np.abs(eave + rise * f - h)
    keep = resid <= np.quantile(resid, 1 - TRIM_FRACTION) if len(h) >= 10 else np.ones(len(h), bool)
    eave, rise = _lstsq(f[keep], h[keep])
    rms = float(np.sqrt(np.mean((eave + rise * f[keep] - h[keep]) ** 2)))
    return rms, eave, rise


def fit_roof(way: Way, dtm: Terrain, dsm: Terrain) -> Roof | None:
    """Least-squares eave/rise for each shape against LIDAR heights; None if the LIDAR doesn't
    show this building (e.g. built after the survey)."""
    dx, dy = _local_offset(way, dtm, dsm)
    pts = footprint_samples(way, inset=FIT_INSET_M)
    if len(pts) < 6:
        pts = footprint_samples(way, inset=0.5)  # small buildings: accept some edge blur
    if len(pts) < 6:
        return None
    # Sample where the LIDAR shows this building; the mesh keeps the OSM footprint (moving
    # each half of a semi independently would open gaps between them).
    ground = dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
    h = dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy) - ground
    roof = h > ROOF_SAMPLE_MIN_M
    if roof.mean() < MIN_LIDAR_COVERAGE:
        return None
    pts, h = pts[roof], h[roof]
    frame = Frame.of(way.polygon())
    a, b = frame.to_ab(pts[:, 0], pts[:, 1])

    fits = {shape: _trimmed_fit(_f(shape, a, b, frame), h) for shape in SHAPES}
    pitched = min(("gabled", "gabled_x"), key=lambda s: fits[s][0])
    if fits["hipped"][0] < HIP_GAIN * fits[pitched][0]:
        pitched = "hipped"
    # A lean-to may be high on either side: the other side is the same slope seen from the other end.
    wing_frame = frame
    sheds = [(fits[s], s, frame) for s in ("shed", "shed_x")]
    sheds += [(_trimmed_fit(_f(s, -a, -b, frame), h), s, frame.flipped()) for s in ("shed", "shed_x")]
    shed_fit, shed, shed_frame = min(sheds, key=lambda t: t[0][0])
    if shed_fit[0] < SHED_GAIN * fits[pitched][0]:
        pitched, wing_frame = shed, shed_frame
        fits[shed] = shed_fit
    rms, eave, rise = fits[pitched]
    # Pitched is the norm for houses here; flat has to earn it by fitting about as well.
    source = "lidar"
    flat = rise < MIN_PITCHED_RISE_M or fits["flat"][0] <= FLAT_TOLERANCE * rms
    tag_shape = OSM_ROOF_SHAPES.get(way.tags.get("roof:shape", ""))
    if flat:
        miss = fits["flat"][1] - h
    else:
        f_best = _f(pitched, *(wing_frame.to_ab(pts[:, 0], pts[:, 1])), wing_frame)
        miss = eave + rise * f_best - h
    # Untrimmed (a cross gable is a minority of the samples, which trimming throws away), capped at 1 m (trees).
    if tag_shape is None and np.sqrt(np.mean(np.minimum(miss ** 2, 1.0))) > WINGS_MIN_RMS_M:
        # No one shape fits: try the roof as several wings (cross gables, extensions, L and T plans).
        from . import wings
        sections = wings.fit(way, dtm, dsm, frame, (dx, dy))
        if sections:
            return complex_roof(sections, float(np.median(ground)))
    if flat:
        pitched, (rms, eave, rise) = "flat", fits["flat"]
        spread = float(np.percentile(h, 95) - np.percentile(h, 5))
        if _is_house(way) and spread > HOUSE_SPREAD_M:
            # A roof too complex for one ridge (cross gables, extensions). A pitched roof at the
            # measured eave and ridge heights is far closer than a flat slab at the mean.
            pitched, source = "gabled", "lidar-percentiles"
            eave, rise = float(np.percentile(h, 10)), float(np.percentile(h, 90) - np.percentile(h, 10))
    if tag_shape and tag_shape != pitched:  # mapper knowledge beats the fit for shape
        pitched = tag_shape
        _, eave, rise = fits[tag_shape if tag_shape in fits else "gabled"]
    eave = float(np.clip(eave, *EAVE_RANGE_M))
    rise = float(np.clip(rise, *RISE_RANGE_M)) if pitched != "flat" else 0.0
    sheds = (Wing(wing_frame, pitched, eave, rise),) if pitched in ("shed", "shed_x") else ()
    return Roof(pitched, float(np.median(ground)), eave, rise, source, sheds)


def complex_roof(sections, ground: float, source: str = "lidar") -> Roof:
    eave = min(w.eave for w in sections)
    return Roof("complex", ground, eave, max(w.ridge for w in sections) - eave, source, tuple(sections))


def _is_house(way: Way) -> bool:
    kind = way.tags.get("building", "")
    return kind in HOUSE_TYPES or (kind == "yes" and way.polygon().area < SMALL_UNTYPED_M2)


def _local_offset(way: Way, dtm: Terrain, dsm: Terrain) -> tuple[float, float]:
    """Small per-building shift that best puts the footprint over raised ground (centre of the
    plateau of equally good shifts, as in align.estimate_offset)."""
    pts = footprint_samples(way, inset=0.5)
    if len(pts) < 6:
        return 0.0, 0.0
    steps = np.arange(-LOCAL_SHIFT_M, LOCAL_SHIFT_M + 1e-9, 0.25)
    scores = [(float(((dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
                       - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)) > 2.0).mean()), dx, dy)
              for dx in steps for dy in steps]
    top = max(sc for sc, _, _ in scores)
    plateau = np.array([(dx, dy) for sc, dx, dy in scores if sc >= top - 0.02])
    return float(plateau[:, 0].mean()), float(plateau[:, 1].mean())


def default_roof(way: Way, ground: float) -> Roof:
    t = way.tags
    kind = t.get("building", "")
    try:
        levels = int(float(t["building:levels"]))
        eave, source = levels * 2.7 + 0.3, "tags"
    except (KeyError, ValueError):
        eave, source = DEFAULT_EAVE_M.get(kind, FALLBACK_EAVE_M), "default"
    shape = OSM_ROOF_SHAPES.get(t.get("roof:shape", ""), "flat" if kind in FLAT_BY_DEFAULT else "gabled")
    hw = Frame.of(way.polygon()).hw
    rise = 0.0 if shape == "flat" else min(hw * math.tan(math.radians(DEFAULT_PITCH_DEG)), 5.0)
    try:
        total = float(t.get("height", t.get("building:height", "")).split()[0])
        if shape == "flat":
            eave, rise = total, 0.0
        else:  # keep the eave below the tagged total height, whatever the default said
            eave = min(eave, total * 0.65)
            rise = total - eave
        source = "tags"
    except (ValueError, IndexError):
        pass
    return Roof(shape, ground, eave, rise, source)


# --- geometry ----------------------------------------------------------------

@dataclass
class Part:
    """Raw geometry for one material: z-up local metres, with texture coordinates in metres."""
    verts: np.ndarray
    faces: np.ndarray
    uv: np.ndarray

    @staticmethod
    def join(parts: list["Part"]) -> "Part":
        parts = [p for p in parts if len(p.faces)]
        if not parts:
            return Part(np.empty((0, 3)), np.empty((0, 3), int), np.empty((0, 2)))
        offsets = np.cumsum([0] + [len(p.verts) for p in parts[:-1]])
        return Part(np.vstack([p.verts for p in parts]),
                    np.vstack([p.faces + o for p, o in zip(parts, offsets)]),
                    np.vstack([p.uv for p in parts]))


def _polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 1e-6 else []
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon) and g.area > 1e-6]


def _triangulate(poly: Polygon) -> tuple[np.ndarray, np.ndarray]:
    v2, f = trimesh.creation.triangulate_polygon(poly, engine="earcut")
    return np.asarray(v2, dtype=np.float64), np.asarray(f, dtype=np.int64)


def _roof_uv(v3: np.ndarray, f: np.ndarray) -> np.ndarray:
    """UVs in metres for one planar roof piece: u along the eaves (horizontal), v up the slope,
    both true surface distances, so tile courses run level whichever way the piece faces."""
    if not len(f):
        return v3[:, :2].copy()
    n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
    n = n[np.argmax(np.linalg.norm(n, axis=1))]
    n = n / np.linalg.norm(n)
    horizontal = math.hypot(n[0], n[1])
    if horizontal < 1e-6:  # flat roof: plan coordinates
        return v3[:, :2].copy()
    down = n[:2] / horizontal                    # the normal leans downhill
    eave = np.array([-down[1], down[0]])
    stretch = math.sqrt(1 + (horizontal / n[2]) ** 2)  # plan distance -> distance along the slope
    return np.column_stack([v3[:, :2] @ eave, -(v3[:, :2] @ down) * stretch])


FACADE_MIN_M = 1.5  # walls shorter than this (porch returns, offsets) get no windows
DOOR_SPAN = (0.2, 0.8)  # of its bay: the door tile's door and lintel, clear of the bay's edges
EPS_M = 1e-6


def building_parts(footprint: Polygon, roof: Roof, base: float, origin: tuple[float, float]) -> tuple[Part, Part]:
    """(walls incl. floor, roof) for a footprint in BNG metres. Output in local metres (minus origin)."""
    g = building_part_groups(footprint, roof, base, origin)
    return Part.join([g["plain"], g["facade"], g["shopfront"]]), Part.join([g["roof"], g["roof_flat"]])


def _storey_scale(start: float, top: float) -> float:
    """UV v per metre for a facade band from `start` (a floor) to `top` (the eaves): a whole number of storeys
    near STOREY_M, so the top row of windows ends just under the roof instead of being cut by it. A band too
    low for one storey maps to the plain wall below the window sills."""
    from . import textures
    h = top - start
    storeys = round(h / textures.STOREY_M)
    if storeys < 1:
        return 0.3 / max(h, 1e-6)  # the whole band within v 0..0.3: below the sill (0.9 / 2.7)
    return storeys / h


def _clip_band(pts: list, lo: float | None, hi: float | None) -> list:
    """The part of a convex polygon in (along, up) between heights lo and hi (None: unbounded)."""
    def clip(pts, keep, level):
        out = []
        for i, p in enumerate(pts):
            q = pts[(i + 1) % len(pts)]
            kp, kq = keep(p), keep(q)
            if kp:
                out.append(p)
            if kp != kq:
                t = (level - p[1]) / (q[1] - p[1])
                out.append((p[0] + (q[0] - p[0]) * t, level))
        return out
    if lo is not None:
        pts = clip(pts, lambda p: p[1] >= lo - EPS_M, lo)
    if pts and hi is not None:
        pts = clip(pts, lambda p: p[1] <= hi + EPS_M, hi)
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > EPS_M or abs(p[1] - out[-1][1]) > EPS_M:
            out.append(p)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) <= EPS_M and abs(out[0][1] - out[-1][1]) <= EPS_M:
        out.pop()
    return out


def _with_joins(pts: list, length: float, joins) -> tuple[list, bool]:
    """Insert, on the polygon's vertical edges at along = 0 and along = length, the heights where other walls'
    edges meet (joins[0], joins[1]); returns (points, any inserted)."""
    out, added = [], False
    for i, p in enumerate(pts):
        out.append(p)
        q = pts[(i + 1) % len(pts)]
        for end, s in ((0, 0.0), (1, length)):
            if abs(p[0] - s) <= EPS_M and abs(q[0] - s) <= EPS_M and joins[end]:
                lo, hi = sorted((p[1], q[1]))
                mid = [z for z in joins[end] if lo + 1e-5 < z < hi - 1e-5]
                if mid:
                    out += [(s, z) for z in sorted(mid, reverse=p[1] > q[1])]
                    added = True
    return out, added


def _wall_bands(p0, p1, length: float, base: float, z0: float, z1: float, cuts: list[tuple[float, str]],
                floor_z: float, shop_top: float | None, street: bool = True,
                door_s: float | None = None, bottom: tuple[float, float] | None = None,
                joins=((), ())) -> list[tuple[str, Part]]:
    """One wall split at the building's cut heights into (role, Part). Walls are cut at their wing's heights, and
    `joins` adds the heights where neighbouring walls' edges meet this one's vertical edges, so corners still share
    their edges. Roles: 'shopfront' below the shop band top (only on a wall facing a street; elsewhere that band is
    'plain'), 'facade' up to the eaves, 'plain' above (gable triangles) or when the building has no facade. door_s:
    distance along the wall of a front door, which takes the ground-storey bay there ('door', UVs 0..1 over the
    bay and storey). bottom: the wall's foot at p0 and p1 when it stands on a lower roof (the step between two
    wings); default the base."""
    from . import textures  # local: textures imports nothing from here, but keep roofs light to import
    out = []
    bays = max(1, round(length / textures.BAY_M))
    windows = length >= FACADE_MIN_M
    start = shop_top if shop_top is not None else floor_z
    eave = next((c for c, r in cuts if r == "facade"), max(z0, z1))
    scale = _storey_scale(start, eave)
    zb0, zb1 = bottom if bottom is not None else (base, base)
    wall = [(0.0, zb0), (length, zb1), (length, z1), (0.0, z0)]

    def uv_of(role, s, z):
        if role == "plain":
            return [s, z - base]
        u = s / length * bays
        if role == "shopfront":
            return [u, (z - floor_z) / textures.SHOP_BAND_M]
        return [u, (z - start) * scale]

    def piece(role, pts, du=0.0, uv_role=None):
        """pts: (s along the wall, z) round a convex face, counter-clockwise in (along, up)."""
        pts, added = _with_joins(pts, length, joins)
        if len(pts) < 3:
            return
        if added:  # collinear vertices on a side: fan from the middle so no triangle is degenerate
            c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            pts = [c] + pts
            f = np.array([[0, i, i % (len(pts) - 1) + 1] for i in range(1, len(pts))])
        else:
            f = np.array([[0, i, i + 1] for i in range(1, len(pts) - 1)])
        v = np.array([[*(p0 + (p1 - p0) * (s / length)), z] for s, z in pts])
        uv = np.array([uv_of(uv_role or role, s, z) for s, z in pts]) - [du, 0.0]
        out.append((role, Part(v, f, uv)))

    def band(lo, hi, role):
        if not windows or (role == "shopfront" and not street):
            role = "plain"
        pts = _clip_band(wall, lo, hi)
        if len(pts) < 3:
            return
        top0 = z0 if hi is None else min(hi, z0)
        top1 = z1 if hi is None else min(hi, z1)
        flat = abs(top0 - top1) < EPS_M
        z_g = start + 1.0 / scale  # top of the ground storey
        if (role == "facade" and door_s is not None and flat and shop_top is None and bottom is None
                and lo is None and round((eave - start) / textures.STOREY_M) >= 1 and z_g <= top0 + EPS_M):
            # The door: the middle DOOR_SPAN of its bay, one storey tall; the facade round it is one notched
            # polygon, so the building's corners and the eave line keep only their end vertices (no T-junction
            # against the side walls or the roof).
            bw = length / bays
            k = min(int(door_s // bw), bays - 1)
            s0, s1, top, foot = (k + DOOR_SPAN[0]) * bw, (k + DOOR_SPAN[1]) * bw, top0, zb0
            z_d = min(z_g, top)
            notched = [(0, foot), (s0, foot), (s0, z_d), (s1, z_d), (s1, foot), (length, foot), (length, top),
                       (0, top)]
            notched, _ = _with_joins(notched, length, joins)
            v2, f = _triangulate(Polygon(notched))
            if len(f):
                a, b, c = v2[f[:, 0]], v2[f[:, 1]], v2[f[:, 2]]
                cw = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) < 0
                f[cw] = f[cw][:, ::-1]  # counter-clockwise in (along, up), like every other wall piece
                v = np.array([[*(p0 + (p1 - p0) * (sv / length)), zv] for sv, zv in v2])
                uv = np.array([uv_of("facade", sv, zv) for sv, zv in v2])
                out.append(("facade", Part(v, f, uv)))
            k_door = [(s0, foot), (s1, foot), (s1, z_d), (s0, z_d)]
            v = np.array([[*(p0 + (p1 - p0) * (sv / length)), zv] for sv, zv in k_door])
            uv = np.array([uv_of("facade", sv, zv) for sv, zv in k_door]) - [k, 0.0]
            out.append(("door", Part(v, np.array([[0, 1, 2], [0, 2, 3]]), uv)))
            return
        piece(role, pts)

    lo = None
    top = max(z0, z1)
    for cut, role in cuts:
        if cut <= (min(zb0, zb1) if lo is None else lo) + EPS_M or cut >= top - EPS_M:
            continue  # nothing of this wall below (or above) the cut
        band(lo, cut, role)
        lo = cut
    floor = min(zb0, zb1) if lo is None else lo
    if abs(z0 - floor) < EPS_M and abs(z1 - floor) < EPS_M:
        return out
    # the band up to the first cut not yet applied takes that cut's role (flat roofs: the top is the eave);
    # above every cut (gable triangles) it is plain
    band(lo, None, next((r for c, r in cuts if c > floor + EPS_M), "plain"))
    return out


def _wing_z(w: Wing, ground: float, x, y):
    a, b = w.frame.to_ab(x, y)
    return ground + w.eave + w.rise * _f(w.shape, a, b, w.frame)


def _plane(w: Wing, ground: float, piece: Polygon) -> np.ndarray:
    """(c, gx, gy) with z = c + gx x + gy y over a planar piece of a wing (its height function is linear there)."""
    xy = np.asarray(piece.exterior.coords)[:-1]
    z = _wing_z(w, ground, xy[:, 0], xy[:, 1])
    A = np.column_stack([np.ones(len(xy)), xy])
    coef, *_ = np.linalg.lstsq(A, z, rcond=None)
    if abs(coef[1]) < 1e-9 and abs(coef[2]) < 1e-9:
        coef = np.array([float(np.mean(z)), 0.0, 0.0])
    return coef


def _z(plane, x, y):
    return plane[0] + plane[1] * np.asarray(x) + plane[2] * np.asarray(y)


def _roof_faces(local: Polygon, wings: list[Wing], ground: float) -> list[tuple[Polygon, np.ndarray, int]]:
    """Planar faces covering the footprint: (polygon, plane, wing). One wing: its region pieces, as they always were.
    Several: the upper envelope of every wing over its rectangle, cut where any two wings' planes cross, so each face
    has one highest plane; faces come from one noded network, so neighbours share their vertices exactly."""
    pieces = []
    for k, w in enumerate(wings):
        dom = local if len(wings) == 1 else local.intersection(w.frame.rectangle())
        if dom.is_empty:
            continue
        for region_ab in _regions(w.shape, w.frame):
            region = Polygon(np.column_stack(w.frame.from_ab(*np.asarray(region_ab.exterior.coords).T)))
            # Snap to a 0.1 mm grid: floating-point intersections otherwise leave sub-millimetre edges
            # that open cracks between roof pieces and walls. Snapping is global, so neighbours agree.
            for piece in _polygons(shapely.set_precision(dom.intersection(region), GRID_M)):
                pieces.append((orient(piece, 1.0), _plane(w, ground, piece), k))
    if len(wings) == 1:
        return pieces
    lines = [local.boundary] + [p.boundary for p, _, _ in pieces]
    reach = 4 * (local.length + 10)
    for i, (pi, li, ki) in enumerate(pieces):
        for pj, lj, kj in pieces[i + 1:]:
            if kj == ki or not pi.intersects(pj):
                continue
            both = pi.intersection(pj)
            d = lj - li  # z_j - z_i = d0 + dx x + dy y: they cross where it is 0
            if both.area < 1e-8 or math.hypot(d[1], d[2]) < 1e-9:
                continue
            n = d[1:] / math.hypot(d[1], d[2])
            p = -d[0] / math.hypot(d[1], d[2]) * n  # a point on the line
            t = np.array([-n[1], n[0]])
            cross = shapely.LineString([p - reach * t, p + reach * t]).intersection(both)
            if not cross.is_empty and cross.length > GRID_M:
                lines.append(cross)
    net = shapely.union_all([g for g in lines if not g.is_empty], grid_size=GRID_M)
    faces = []
    for f in shapely.get_parts(shapely.polygonize(list(shapely.get_parts(net)))):
        if f.area < 1e-9:
            continue
        rp = f.representative_point()
        if not local.buffer(GRID_M).covers(rp):
            continue  # a courtyard
        x, y = rp.x, rp.y
        best = None
        for piece, plane, k in pieces:
            if piece.buffer(GRID_M).covers(rp):
                z = float(_z(plane, x, y))
                if best is None or z > best[0] + 1e-9:
                    best = (z, plane, k)
        if best is None:  # a sliver no wing's rectangle quite reaches: the highest wing there
            k = int(np.argmax([float(_wing_z(w, ground, x, y)) for w in wings]))
            best = (0.0, np.array([float(_wing_z(wings[k], ground, x, y)), 0.0, 0.0]), k)
        faces.append((orient(f, 1.0), best[1], best[2]))
    return faces


def _key(p) -> tuple[float, float]:
    return (round(float(p[0]), 5), round(float(p[1]), 5))


def building_part_groups(footprint: Polygon, roof: Roof, base: float, origin: tuple[float, float],
                         floor_z: float | None = None, facade: bool = False,
                         shop_band: float | None = None, street_wall=None,
                         door: tuple[float, float] | None = None) -> dict[str, Part]:
    """Parts by role for a footprint in BNG metres, in local metres (minus origin): 'plain' walls (and the
    floor), 'facade' walls (windows: UVs in bays x storeys), 'shopfront' walls (UVs in bays x shop band),
    'roof' (pitched) and 'roof_flat' (flat pieces: felt). Without `facade`, every wall is plain, as before facades
    existed. floor_z: ground level, where storeys are counted from (base is below it: buildings are sunk into the
    terrain). street_wall(p0, p1) (local metres): does this wall face a street (shopfronts only go there; default
    all). door: a point (BNG) on the wall that gets the front door (#0026). A complex roof's wings each get their
    own eave line; where one wing's roof stands above its neighbour's, a plain wall closes the step."""
    ox, oy = origin
    local = Polygon([(x - ox, y - oy) for x, y in footprint.exterior.coords],
                    [[(x - ox, y - oy) for x, y in r.coords] for r in footprint.interiors]).buffer(0)
    local = shapely.set_precision(local, GRID_M)
    if roof.wings:
        wings = [Wing(w.frame.shifted(-ox, -oy), w.shape, w.eave, w.rise) for w in roof.wings]
    else:
        wings = [Wing(Frame.of(local), roof.shape, roof.eave, roof.rise)]
    boundary = local.boundary

    groups: dict[str, list[Part]] = {"plain": [], "facade": [], "shopfront": [], "door": [], "roof": [],
                                     "roof_flat": []}
    floors = []
    door_xy = None if door is None else np.array([door[0] - ox, door[1] - oy])
    floor_z = base if floor_z is None else floor_z
    eaves = [roof.ground + w.eave for w in wings]
    shop_top = (floor_z + shop_band if (facade and shop_band and floor_z + shop_band < min(eaves) - 0.5)
                else None)

    def cuts_of(k):
        if not facade:
            return []
        return ([(shop_top, "shopfront")] if shop_top is not None else []) + [(eaves[k], "facade")]

    faces = _roof_faces(local, wings, roof.ground)
    edges = {}
    for i, (face, _, _) in enumerate(faces):
        for ring in [face.exterior, *face.interiors]:
            pts = np.asarray(ring.coords)
            for p0, p1 in zip(pts[:-1], pts[1:]):
                edges[(_key(p0), _key(p1))] = i

    # Vertex heights from each face's own wing (continuous within a wing, so its faces agree exactly); where
    # faces of two wings meet on a crease their heights agree to rounding, and become one value.
    seen: dict[tuple[float, float], list[float]] = {}

    def raw_z(k, xy):
        z = np.atleast_1d(_wing_z(wings[k], roof.ground, xy[..., 0], xy[..., 1]))
        for p, zz in zip(np.atleast_2d(xy), z):
            seen.setdefault(_key(p), []).append(float(zz))
        return z

    tri = []
    for face, plane, k in faces:
        v2, f = _triangulate(face)
        tri.append((v2, f, raw_z(k, v2)))
        for ring in [face.exterior, *face.interiors]:
            raw_z(k, np.asarray(ring.coords))

    def unify(p, z):
        close = [v for v in seen.get(_key(p), [z]) if abs(v - z) < 1e-3]
        return max(close) if close else z

    walls = []  # (p0, p1, length, z0, z1, bottom, wing, outer)
    for i, (face, plane, k) in enumerate(faces):
        v2, f, vz = tri[i]
        vz = np.array([unify(p, z) for p, z in zip(v2, vz)])
        v3 = np.column_stack([v2, vz])
        n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]]) if len(f) else np.zeros((0, 3))
        if len(f) and n[:, 2].sum() < 0:
            f = f[:, ::-1]
        flat = abs(plane[1]) < 1e-9 and abs(plane[2]) < 1e-9
        groups["roof_flat" if flat else "roof"].append(Part(v3, f, _roof_uv(v3, f)))
        floors.append(Part(np.column_stack([v2, np.full(len(v2), base)]), f[:, ::-1] if len(f) else f, v2.copy()))
        for ring in [face.exterior, *face.interiors]:
            pts = np.asarray(ring.coords)
            zs = [unify(p, float(z)) for p, z in zip(pts, np.atleast_1d(_wing_z(wings[k], roof.ground,
                                                                                    pts[:, 0], pts[:, 1])))]
            for (p0, z0), (p1, z1) in zip(zip(pts[:-1], zs[:-1]), zip(pts[1:], zs[1:])):
                length = float(np.hypot(*(p1 - p0)))
                if length < GRID_M:
                    continue
                if boundary.distance(shapely.Point((p0 + p1) / 2)) <= 2 * GRID_M:
                    walls.append((p0, p1, length, z0, z1, None, k, True))
                    continue
                j = edges.get((_key(p1), _key(p0)))
                if j is None:
                    continue  # (an edge of a face the network did not pair; creases never are)
                kj = faces[j][2]
                y0 = unify(p0, float(_wing_z(wings[kj], roof.ground, *p0)))
                y1 = unify(p1, float(_wing_z(wings[kj], roof.ground, *p1)))
                d0, d1 = z0 - y0, z1 - y1
                if d0 <= 1e-4 and d1 <= 1e-4:
                    continue  # a crease, or the other side is the higher one and draws this step
                if d0 < -1e-4 or d1 < -1e-4:  # the planes cross along this edge: wall only where this side is higher
                    t = d0 / (d0 - d1)
                    pm = p0 + (p1 - p0) * t
                    zm = z0 + (z1 - z0) * t
                    if d0 > 0:
                        p1, z1, y1 = pm, zm, zm
                    else:
                        p0, z0, y0 = pm, zm, zm
                    length = float(np.hypot(*(p1 - p0)))
                    if length < GRID_M:
                        continue
                walls.append((p0, p1, length, z0, z1, (y0, y1), k, False))

    # Heights where walls' vertical edges meet, so each wall gets every one of them as a vertex (watertight).
    joins: dict[tuple[float, float], set[float]] = {}
    for p0, p1, length, z0, z1, bottom, k, outer in walls:
        b0, b1 = bottom if bottom is not None else (base, base)
        for p, zb, zt in ((p0, b0, z0), (p1, b1, z1)):
            hs = joins.setdefault(_key(p), set())
            hs.update((round(zb, 6), round(zt, 6)))
            hs.update(round(c, 6) for c, _ in (cuts_of(k) if outer else []) if zb + EPS_M < c < zt - EPS_M)

    for p0, p1, length, z0, z1, bottom, k, outer in walls:
        door_s = None
        if outer and door_xy is not None:
            s_along = float(np.dot(door_xy - p0, (p1 - p0) / length))
            off = float(np.hypot(*(p0 + (p1 - p0) * (s_along / length) - door_xy)))
            if off < 0.01 and 0 <= s_along <= length:
                door_s, door_xy = s_along, None  # one door, on the first wall piece it lies on
        street = street_wall(p0, p1) if (street_wall is not None and shop_top is not None) else True
        ends = (sorted(joins.get(_key(p0), ())), sorted(joins.get(_key(p1), ())))
        for role, part in _wall_bands(p0, p1, length, base, z0, z1, cuts_of(k) if outer else [], floor_z,
                                      shop_top if outer else None, street, door_s, bottom, ends):
            groups[role].append(part)
    return {"plain": Part.join(groups["plain"] + floors), "facade": Part.join(groups["facade"]),
            "shopfront": Part.join(groups["shopfront"]), "door": Part.join(groups["door"]),
            "roof": Part.join(groups["roof"]), "roof_flat": Part.join(groups["roof_flat"])}
