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
from dataclasses import dataclass, replace

import numpy as np
import shapely
import trimesh
from shapely import affinity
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
ORIENTATION_GAIN = 0.85    # a tagged gable turns the other way only if that fits better by 15 % (#71)
WINGS_MIN_RMS_M = 0.2      # a single roof fitting worse than this may be several wings (#0008)
RIDGE_GAIN = 0.85          # a gable fitted with its ridge anywhere and each slope its own pitch must beat the plain
                           # one (or a lean-to) by 15 % (#31) ...
RIDGE_MIN_RUN_M = 1.0      # ... with at least this much roof each side of its ridge, measured too (else a lean-to)
RIDGE_STEP_M = 0.25        # ridge positions tried, this far apart
RIDGE_MIN_GAIN_M = 0.03    # and by this much rms at least (on clean LIDAR both fit to noise)
RIDGE_MIN_SLOPE = math.tan(math.radians(12))  # each slope rises at least this to the ridge ...
RIDGE_MAX_SLOPE = math.tan(math.radians(60))  # ... and at most this,
RIDGE_MAX_PITCH_DIFF_DEG = 20.0  # the two pitches at most this far apart (review of D38: 7 against 55 degrees),
RIDGE_MAX_EAVE_DIFF_M = 1.5      # the two eaves at most this far apart,
RIDGE_MIN_EAVE_M = 2.5           # neither eave lower than this (the fit leant on the 2 m floor),
RIDGE_MIN_SIDE = 0.1             # and each slope stands on at least this share of the samples (at least 6)
FIT_INSET_M = 1.0          # ignore 1 m round the edge: 1 m pixels there blend roof, gutter and ground
TRIM_FRACTION = 0.15       # refit without the worst 15% of samples (trees, chimneys, dormers)
LOCAL_SHIFT_M = 1.0        # per-building search radius for sampling (after the region-wide shift)
LOCAL_BATCH = 200_000      # _local_offset reads the LIDAR for this many samples at once (shifts x points; ~2 MB each)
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
MAX_HOUSE_STOREYS = 3      # a house the LIDAR does not see, tagged taller (or over a 5 m roof on them), is drawn at
                           # its kind's default (#59)
SHELL_EAVE_M = 4.0         # a house the point cloud does not see, flat in the LIDAR this high: walls without a roof
# #59: a home the point cloud does see, flat, is a shell too when scaffold stands on its deck (_scaffolded): the deck is
# flat (DECK_SHARE of its LIDAR samples within DECK_WITHIN_M of it), and see-through tops (outlines.PointTops) stand
# RAIL_M over it in the cells over the outline and SCAFFOLD_REACH_M round it, SCAFFOLD_M2_PER_M of them per metre of
# outline. Ridgewood's six 2020 shells read 0.18-0.45 m^2/m on decks of 0.86-0.98; no other flat roof in eleven
# regions passes both (other homes: 0.17 from a tree on a deck share of 0.39; on a deck as flat, 0.06 at most).
HOMES = HOUSE_TYPES | {"apartments"}
DECK_WITHIN_M = 0.25
DECK_SHARE = 0.8
RAIL_M = (0.6, 2.2)        # a guard rail stands ~1 m over a scaffold's boards, the next lift ~2 m
SCAFFOLD_REACH_M = 0.6
SCAFFOLD_M2_PER_M = 0.15
# #59 (D59.2): a home whose outline the point cloud shows standing in a larger building (the outline check's
# outlines.RUNS_ON: open ground deep inside the outline, and the building class beside it running on past GROW_M) is
# taken to be built since 2020 where that building stood; the LIDAR over it is the older building's roof, so it takes
# the default roof (fit_roof's `replaced`). Sawmill Close's two on the old sawmill's sheds are the only such outlines in
# eleven regions. The verdict does not prove it: a house in a terrace OSM leaves unmapped, its outline drawn 3 m off
# its walls, reads so too (the review's synthetic case) and would lose a fair fit; a new one is looked at in the points.


def tagged_shape(tags: dict) -> str | None:
    """The roof shape OSM's tags give, if any: `roof:shape`, its gable turned across the building's long axis by
    `roof:orientation=across` (#71: a semi's halves are often deeper than wide, so the ridge running along the street
    runs across each half). A hip keeps its ridge along: this module draws no other."""
    shape = OSM_ROOF_SHAPES.get(tags.get("roof:shape", ""))
    if shape == "gabled" and tags.get("roof:orientation") == "across":
        return "gabled_x"
    return shape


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
        """The outline's minimum-area rectangle. GEOS gives its sides' directions (along one of the hull's edges);
        its extent and centre are read here from the outline's own corners, relative to the first: GEOS's corners
        moved by up to 1e-5 m when the outline moved by 1e-9 m (as the two platforms' projections differ), and the
        wings fit, whose cut lines are rounded to 0.1 mm, then drew another roof on CI (#87)."""
        rect = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        pts = np.asarray(poly.exterior.coords)
        pts = pts - pts[0]
        sides = []
        for e in (rect[1] - rect[0], rect[2] - rect[1]):
            u = e / np.linalg.norm(e)
            a, b = pts @ u, pts @ np.array([-u[1], u[0]])
            sides.append((float(a.max() - a.min()), u, (a.max() + a.min()) / 2, (b.max() - b.min()) / 2,
                          (b.max() + b.min()) / 2))
        length, u, mid_a, hw, mid_b = sides[0] if sides[0][0] >= sides[1][0] else sides[1]
        c = np.asarray(poly.exterior.coords)[0] + mid_a * u + mid_b * np.array([-u[1], u[0]])
        return cls(float(c[0]), float(c[1]), float(u[0]), float(u[1]), length / 2, float(hw))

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
    shared: bool = False  # #96: on a gable its neighbours share (shared_gable): courses from its ridge (D106.1)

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
    wings: tuple[Wing, ...] = ()  # complex roofs, lean-tos, and gables whose ridge is off the middle or whose
                                  # slopes differ (two lean-tos meeting at the ridge, #31); otherwise none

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


def _capped_rms(z: np.ndarray, h: np.ndarray) -> float:
    """RMS against every sample, residuals capped at 1 m (trees): what a sliver of roof the trimmed fit threw away
    still costs."""
    return float(np.sqrt(np.mean(np.minimum((z - h) ** 2, 1.0))))


@dataclass(frozen=True)
class Ridge:
    """A gable as two slopes meeting at a ridge at `at` across [lo, hi] (#31): off the middle, each slope its own
    pitch, so the eaves may differ (a house on a slope, a catslide, an outline offset from its roof)."""
    lo: float
    hi: float
    at: float
    top: float      # ridge height above ground
    s_lo: float     # rise per metre of the slope down to lo, and of the one down to hi
    s_hi: float

    def z(self, c):
        c = np.asarray(c, dtype=float)
        return self.top - self.s_lo * np.clip(self.at - c, 0, None) - self.s_hi * np.clip(c - self.at, 0, None)

    @property
    def eaves(self) -> tuple[float, float]:
        return self.top - self.s_lo * (self.at - self.lo), self.top - self.s_hi * (self.hi - self.at)


def _trimmed_lstsq(X: np.ndarray, h: np.ndarray) -> np.ndarray:
    """Least squares, then again without the worst TRIM_FRACTION of samples (as _trimmed_fit)."""
    p = np.linalg.lstsq(X, h, rcond=None)[0]
    if len(h) >= 10:
        r = np.abs(X @ p - h)
        keep = r <= np.quantile(r, 1 - TRIM_FRACTION)
        p = np.linalg.lstsq(X[keep], h[keep], rcond=None)[0]
    return p


def fit_ridge(c, lo: float, hi: float, h: np.ndarray) -> tuple[float, Ridge] | None:
    """The best Ridge over [lo, hi] (c: the samples' coordinate across): for each ridge position at least
    RIDGE_MIN_RUN_M inside both the outline and the samples, ridge height and the two pitches by trimmed least
    squares; the position by the untrimmed capped rms (trimming would throw away a narrow far slope). (capped rms,
    ridge), or None if no position gives a plausible roof: both slopes 12-60 degrees and within 20 of each other,
    both eaves above 2.5 m and within 1.5 m of each other, the rise within RISE_RANGE_M, each slope on at least a
    tenth of the samples."""
    c = np.asarray(c, dtype=float)
    if len(c) < 12:
        return None
    ridges = np.arange(lo + RIDGE_MIN_RUN_M, hi - RIDGE_MIN_RUN_M + 1e-9, RIDGE_STEP_M)
    ridges = ridges[(ridges >= c.min() + RIDGE_MIN_RUN_M - 1e-9) & (ridges <= c.max() - RIDGE_MIN_RUN_M + 1e-9)]
    best = None
    side = max(6, RIDGE_MIN_SIDE * len(c))
    for at in ridges:
        if (c < at).sum() < side or (c > at).sum() < side:
            continue
        X = np.column_stack([np.ones_like(c), -np.clip(at - c, 0, None), -np.clip(c - at, 0, None)])
        top, s_lo, s_hi = _trimmed_lstsq(X, h)
        if not (RIDGE_MIN_SLOPE <= s_lo <= RIDGE_MAX_SLOPE and RIDGE_MIN_SLOPE <= s_hi <= RIDGE_MAX_SLOPE):
            continue
        if abs(math.degrees(math.atan(s_lo) - math.atan(s_hi))) > RIDGE_MAX_PITCH_DIFF_DEG:
            continue
        r = Ridge(lo, hi, float(at), float(top), float(s_lo), float(s_hi))
        e_lo, e_hi = r.eaves
        if (min(e_lo, e_hi) < RIDGE_MIN_EAVE_M or max(e_lo, e_hi) > EAVE_RANGE_M[1]
                or abs(e_lo - e_hi) > RIDGE_MAX_EAVE_DIFF_M or r.top - min(e_lo, e_hi) > RISE_RANGE_M[1]):
            continue
        score = _capped_rms(r.z(c), h)
        if best is None or score < best[0]:
            best = (score, r)
    return best


def ridge_wings(frame: Frame, along: str, r: Ridge) -> tuple[Wing, Wing]:
    """A Ridge whose ridge runs along `along` ("a" | "b") of `frame`, drawn as two lean-tos that meet exactly at it
    (both reach r.top there)."""
    out = []
    for lo, hi, high_at_hi, eave in ((r.lo, r.at, True, r.eaves[0]), (r.at, r.hi, False, r.eaves[1])):
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        if along == "a":
            cx, cy = frame.from_ab(0.0, mid)
            f, shape = Frame(float(cx), float(cy), frame.ux, frame.uy, frame.hl, half), "shed"
        else:
            cx, cy = frame.from_ab(mid, 0.0)
            f, shape = Frame(float(cx), float(cy), frame.ux, frame.uy, half, frame.hw), "shed_x"
        out.append(Wing(f if high_at_hi else f.flipped(), shape, eave, r.top - eave))
    return out[0], out[1]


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


def _trimmed_rise(f: np.ndarray, h: np.ndarray, eave: float) -> float:
    """The rise by least squares with the eave held at `eave`, then again without the worst TRIM_FRACTION of samples
    (as _trimmed_fit)."""
    d = h - eave
    rise = float(f @ d / max(float(f @ f), 1e-9))
    if len(h) >= 10:
        r = np.abs(rise * f - d)
        keep = r <= np.quantile(r, 1 - TRIM_FRACTION)
        rise = float(f[keep] @ d[keep] / max(float(f[keep] @ f[keep]), 1e-9))
    return rise


def fit_roof(way: Way, dtm: Terrain, dsm: Terrain, seen: bool = True,
             shift: tuple[float, float] = (0.0, 0.0), tops=None, shells: dict | None = None,
             replaced: bool = False) -> Roof | None:
    """Least-squares eave/rise for each shape against LIDAR heights; None if the LIDAR doesn't
    show this building (e.g. built after the survey). `seen`: whether the 2020 point cloud sees a building in the
    outline (outlines.py); a house it does not see that the LIDAR shows flat at two storeys' height is a shell,
    walls built and no roof yet (#59: three on ridgewood's new estate), so None: the default roof. `tops`
    (outlines.PointTops, or None): a home fitted flat with scaffold standing on its deck is a shell too
    (_scaffolded). `replaced`: whether the outline check found the outline standing in a larger building
    (outlines.runs_on); a home there is taken to be built since, the LIDAR showing the building it replaced: None
    (D59.2).
    `shells`, if given, counts them by kind ("not_seen", "scaffolded", "replaced"). `shift` (BNG
    east, north): where the outline check found the building, offset with its street (verdict "offset", D49/D50):
    the LIDAR is sampled within LOCAL_SHIFT_M of it, not of the outline (#52); the mesh stays on the outline."""
    got = roof_samples(way, dtm, dsm, shift)
    if got is None:
        return None
    pts, h, ground, (dx, dy) = got
    if replaced and _is_home(way):
        return _shell(shells, "replaced")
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
    # A gable fitted with its ridge anywhere and each slope its own pitch (an outline offset from the roof, a house on
    # a slope, a catslide, #31): it must beat the best so far, a lean-to included.
    ridge = None
    _, e0, r0 = fits[pitched]
    so_far = _capped_rms(e0 + r0 * _f(pitched, *wing_frame.to_ab(pts[:, 0], pts[:, 1]), wing_frame), h)
    for shape, along, c, half in (("gabled", "a", b, frame.hw), ("gabled_x", "b", a, frame.hl)):
        o = fit_ridge(c, -half, half, h)
        if (o is not None and o[0] < min(RIDGE_GAIN * so_far, so_far - RIDGE_MIN_GAIN_M)
                and (ridge is None or o[0] < ridge[1][0])):
            ridge = (shape, o, along, c)
    if ridge is not None:
        pitched, wing_frame = ridge[0], frame
        rg = ridge[1][1]
        rms = float(np.sqrt(np.mean(np.sort((rg.z(ridge[3]) - h) ** 2)[:max(1, int(len(h) * (1 - TRIM_FRACTION)))])))
        eave, rise = min(rg.eaves), rg.top - min(rg.eaves)
    else:
        rms, eave, rise = fits[pitched]
    # Pitched is the norm for houses here; flat has to earn it by fitting about as well.
    source = "lidar"
    fitted = True  # eave and rise are a least-squares fit of `pitched` (for the eave floor, #72)
    flat = rise < MIN_PITCHED_RISE_M or fits["flat"][0] <= FLAT_TOLERANCE * rms
    tag_shape = tagged_shape(way.tags)
    if tag_shape in ("gabled", "gabled_x"):
        other = "gabled" if tag_shape == "gabled_x" else "gabled_x"
        if fits[other][0] < ORIENTATION_GAIN * fits[tag_shape][0]:
            # The ridge runs the other way, plainly: the LIDAR sees which way a ridge runs far better than whether a
            # roof is hipped or gabled. Lion Mews 1, 4 and 7 (new-town), tagged across with their neighbours, fit along
            # (rms 0.11-0.22 against 0.24-0.30); Bolton Close's square units (west-park), tagged along, fit across.
            tag_shape = other
    if flat:
        miss = fits["flat"][1] - h
    elif ridge is not None:
        miss = ridge[1][1].z(ridge[3]) - h
    else:
        f_best = _f(pitched, *(wing_frame.to_ab(pts[:, 0], pts[:, 1])), wing_frame)
        miss = eave + rise * f_best - h
    # Untrimmed (a cross gable is a minority of the samples, which trimming throws away), capped at 1 m (trees).
    if tag_shape is None and np.sqrt(np.mean(np.minimum(miss ** 2, 1.0))) > WINGS_MIN_RMS_M:
        # No one shape fits: try the roof as several wings (cross gables, extensions, L and T plans).
        from . import wings
        sections = wings.fit(way, dtm, dsm, frame, (dx, dy),
                             None if ridge is None or flat else (ridge[2], ridge[1][1]))
        if sections:
            roof = complex_roof(sections, ground)
            if _scaffolded(way, roof, pts, h, dtm, tops, (dx, dy)):
                return _shell(shells, "scaffolded")
            return roof
    if flat:
        pitched, (rms, eave, rise), ridge = "flat", fits["flat"], None
        spread = float(np.percentile(h, 95) - np.percentile(h, 5))
        if _is_house(way) and spread > HOUSE_SPREAD_M:
            # A roof too complex for one ridge (cross gables, extensions). A pitched roof at the
            # measured eave and ridge heights is far closer than a flat slab at the mean.
            pitched, source = "gabled", "lidar-percentiles"
            fitted = False  # eave and rise are percentiles, not a fit
            eave, rise = float(np.percentile(h, 10)), float(np.percentile(h, 90) - np.percentile(h, 10))
    if tag_shape and tag_shape != pitched:  # mapper knowledge beats the fit for shape
        pitched, ridge = tag_shape, None
        _, eave, rise = fits[tag_shape if tag_shape in fits else "gabled"]
        fitted = True
    if pitched == "flat":
        ridge = None
        if not seen and _is_house(way) and eave >= SHELL_EAVE_M:
            return _shell(shells, "not_seen")
        if tag_shape != "flat" and _scaffolded(way, Roof("flat", ground, eave, 0.0, source), pts, h, dtm, tops,
                                               (dx, dy)):
            return _shell(shells, "scaffolded")
    elif eave < EAVE_RANGE_M[0]:
        # An eave fitted under the floor (a chalet bungalow's, 1.6 m) is raised to it, and the roof refitted with its
        # eave there, so its ridge stays about where the LIDAR has it: keeping the fitted rise lifted the whole roof by
        # as much (#72; Oaklea Way's ridges stood 0.5-0.7 m above the LIDAR). A free ridge's eaves are never so low
        # (RIDGE_MIN_EAVE_M); percentiles (no fit) keep their ridge. The refit rise may come under MIN_PITCHED_RISE_M:
        # the shape stays as fitted, shallower (town-centre 548588542, rise 0.41 m).
        if fitted:
            fr = wing_frame if pitched in ("shed", "shed_x") else frame
            rise = _trimmed_rise(_f(pitched, *fr.to_ab(pts[:, 0], pts[:, 1]), fr), h, EAVE_RANGE_M[0])
        else:
            rise = eave + rise - EAVE_RANGE_M[0]
        eave = EAVE_RANGE_M[0]
    eave = float(np.clip(eave, *EAVE_RANGE_M))
    rise = float(np.clip(rise, *RISE_RANGE_M)) if pitched != "flat" else 0.0
    drawn = (Wing(wing_frame, pitched, eave, rise),) if pitched in ("shed", "shed_x") else ()
    if ridge is not None:  # drawn as two lean-tos meeting exactly at the ridge
        drawn = ridge_wings(frame, ridge[2], ridge[1][1])
    return Roof(pitched, ground, eave, rise, source, drawn)


def roof_samples(way: Way, dtm: Terrain, dsm: Terrain, shift: tuple[float, float] = (0.0, 0.0)
                 ) -> tuple[np.ndarray, np.ndarray, float, tuple[float, float]] | None:
    """The LIDAR a roof is fitted to (fit_roof): the sample points (BNG) on raised ground and their heights above the
    ground, the median ground under every sample (Roof.ground), and where they are read (_local_offset). None where
    the LIDAR does not show the building (too few samples, or too few of them raised)."""
    dx, dy = _local_offset(way, dtm, dsm, shift)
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
    return pts[roof], h[roof], float(np.median(ground)), (dx, dy)


def complex_roof(sections, ground: float, source: str = "lidar") -> Roof:
    eave = min(w.eave for w in sections)
    return Roof("complex", ground, eave, max(w.ridge for w in sections) - eave, source, tuple(sections))


# --- houses sharing a roof (#96) ------------------------------------------------

SHARED_STEP_M = 0.3     # houses sharing a roof whose gables stand less than this apart at their party wall ...
SHARED_WORSE_M = 0.05   # ... take one gable's slopes, unless a house then fits its LIDAR worse than this (rms)
SHARED_TURN_DEG = 3.0   # their ridges parallel within this ...
SHARED_ACROSS_M = 0.75  # ... and their ridge lines within this of one another (further apart: a staggered row)
SHARED_AT_M = 0.05      # the shared ridge's position is tried this finely
SHARED_MOVE_M = 0.15    # a complex roof's gable moves by at most this: its other wings were fitted to meet it there
SHARED_WALL_M = 0.05    # and no party wall of theirs stands this much further apart than before, anywhere along it
SHARED_CREASE_M = 0.3   # and a complex roof's ridges and hips (its caps, #95) grow by at most this: no new crease


def drawn_z(roof: Roof, poly: Polygon, x, y, reach: float = 1e-6) -> tuple[np.ndarray, np.ndarray]:
    """The roof as drawn over points (BNG, absolute heights): the highest wing whose box holds each point (within
    `reach`), and its index in roof.wings (0 for a roof drawn as one wing). A point no wing holds takes the roof's
    eave, index -1."""
    ws = roof.wings or (Wing(Frame.of(poly), roof.shape, roof.eave, roof.rise),)
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    z, k = np.full(len(x), -np.inf), np.full(len(x), -1)
    for i, w in enumerate(ws):
        zi = _wing_z(w, roof.ground, x, y)
        up = zi > z
        if len(ws) > 1:
            a, b = w.frame.to_ab(x, y)
            up &= (np.abs(a) <= w.frame.hl + reach) & (np.abs(b) <= w.frame.hw + reach)
        z[up], k[up] = zi[up], i
    z[k < 0] = roof.ground + roof.eave
    return z, k


def drawn_rms(roof: Roof, poly: Polygon, pts: np.ndarray, h: np.ndarray) -> float:
    """The roof as drawn against LIDAR samples (roof_samples: heights over the ground), residuals capped at 1 m, as
    tools/roof_report.py measures a roof."""
    return _capped_rms(drawn_z(roof, poly, pts[:, 0], pts[:, 1])[0] - roof.ground, h)


@dataclass(frozen=True)
class Gable:
    """#96: a gable a roof draws: its wings (indices into Roof.wings; () for a roof drawn as one gable) over the box
    `frame` (BNG), the ridge along the frame's `along` axis ("a" | "b")."""
    wings: tuple[int, ...]
    frame: Frame
    along: str
    at: float = 0.0  # where its ridge runs, across (c)

    @property
    def ridge_point(self) -> np.ndarray:
        """A point on its ridge line (BNG)."""
        x, y = self.frame.from_ab(0.0, self.at) if self.along == "a" else self.frame.from_ab(self.at, 0.0)
        return np.array([float(x), float(y)])

    @property
    def ridge_dir(self) -> np.ndarray:
        f = self.frame
        return np.array([f.ux, f.uy]) if self.along == "a" else np.array([-f.uy, f.ux])

    @property
    def across(self) -> np.ndarray:
        """Unit vector across the ridge, the way its coordinate `c` grows."""
        f = self.frame
        return np.array([-f.uy, f.ux]) if self.along == "a" else np.array([f.ux, f.uy])

    @property
    def half(self) -> float:
        """Half its width across the ridge."""
        return self.frame.hw if self.along == "a" else self.frame.hl

    def c(self, x, y) -> np.ndarray:
        a, b = self.frame.to_ab(x, y)
        return b if self.along == "a" else a


def gable(roof: Roof, poly: Polygon, k: int) -> Gable | None:
    """The gable wing k of the roof (drawn_z's index) belongs to: a gabled wing (or a roof drawn as one), or a lean-to
    and the one meeting it at its ridge from the other side (a gable drawn as two lean-tos, #31). None for any other
    wing: a hip, a lean-to on its own, a flat roof."""
    if not roof.wings:
        return Gable((), Frame.of(poly), "a" if roof.shape == "gabled" else "b") if (
            k == 0 and roof.shape in ("gabled", "gabled_x")) else None
    if not 0 <= k < len(roof.wings):
        return None
    w = roof.wings[k]
    if w.shape in ("gabled", "gabled_x"):
        return Gable((k,), w.frame, "a" if w.shape == "gabled" else "b")
    if w.shape not in ("shed", "shed_x"):
        return None

    def high_edge(v: Wing) -> np.ndarray:  # a lean-to's ridge: the ends of its high edge
        f = v.frame
        a, b = ((np.array([-f.hl, f.hl]), np.array([f.hw, f.hw])) if v.shape == "shed"
                else (np.array([f.hl, f.hl]), np.array([-f.hw, f.hw])))
        return np.column_stack(f.from_ab(a, b))

    mine = high_edge(w)
    for m, v in enumerate(roof.wings):
        if m == k or v.shape != w.shape or abs(v.ridge - w.ridge) > Z_TOL_M:
            continue
        theirs = high_edge(v)
        if min(np.abs(mine - theirs).max(), np.abs(mine - theirs[::-1]).max()) > 1e-3:
            continue
        first = roof.wings[min(k, m)].frame  # the box in the first one's axes, whichever was asked for
        corners = np.vstack([np.asarray(u.frame.rectangle().exterior.coords)[:4] for u in (w, v)])
        a, b = first.to_ab(corners[:, 0], corners[:, 1])
        width = 2 * (w.frame.hw + v.frame.hw) if w.shape == "shed" else 2 * (w.frame.hl + v.frame.hl)
        if abs((b.max() - b.min() if w.shape == "shed" else a.max() - a.min()) - width) > 1e-3:
            continue  # both on one side of the ridge
        cx, cy = first.from_ab((a.min() + a.max()) / 2, (b.min() + b.max()) / 2)
        box_ = Frame(float(cx), float(cy), first.ux, first.uy, float(a.max() - a.min()) / 2,
                     float(b.max() - b.min()) / 2)
        g = Gable(tuple(sorted((k, m))), box_, "a" if w.shape == "shed" else "b")
        return replace(g, at=float(g.c(*mine.mean(0))))
    return None


def gable_moved(old: Roof, new: Roof, g: Gable) -> float:
    """#96: how far a roof's gable `g` (old.wings[g.wings]) moved up or down in `new`, where shared_gable drew the
    pair in its place (new.wings[min(g.wings)], and the next): the largest difference in height across its box, read
    along its middle. 0 for a gable that is the whole roof (no other wing to meet)."""
    if len(g.wings) == len(old.wings):
        return 0.0
    c = np.linspace(-g.half, g.half, 41)
    a, b = (np.zeros_like(c), c) if g.along == "a" else (c, np.zeros_like(c))
    x, y = g.frame.from_ab(a, b)
    first = min(g.wings)

    def z(ws, ground):  # the highest of the wings whose box holds each point (a lean-to runs on level past its box)
        out = np.full(len(x), -np.inf)
        for w in ws:
            wa, wb = w.frame.to_ab(x, y)
            m = (np.abs(wa) <= w.frame.hl + 1e-6) & (np.abs(wb) <= w.frame.hw + 1e-6)
            out[m] = np.maximum(out[m], _wing_z(w, ground, x[m], y[m]))
        return out

    z0, z1 = z([old.wings[k] for k in g.wings], old.ground), z(new.wings[first:first + 2], new.ground)
    ok = np.isfinite(z0) & np.isfinite(z1)
    return float(np.abs(z1 - z0)[ok].max()) if ok.any() else 0.0


def _shared_fit(c: np.ndarray, h: np.ndarray, parts: list, free: bool):
    """shared_gable's fit on the houses' samples together (c across the shared ridge, h absolute): (capped rms, ridge
    position, top, slope below it, slope above it), or None. Symmetric (`free` false): one slope both sides, eaves as
    a plain gable's may be (EAVE_RANGE_M[0] up); free: each its own, as fit_ridge allows them (RIDGE_MIN_EAVE_M up, the
    pitches and the eaves within its limits of each other). The ridge stands at least RIDGE_MIN_RUN_M inside every
    house's box, tried every SHARED_AT_M; every house's eaves (`parts`: its box's sides across, lo and hi, and its
    ground) must stand where those limits allow."""
    first = max(p[2] for p in parts) + RIDGE_MIN_RUN_M
    last = min(p[3] for p in parts) - RIDGE_MIN_RUN_M
    side = max(6, RIDGE_MIN_SIDE * len(c))
    floor = RIDGE_MIN_EAVE_M if free else EAVE_RANGE_M[0]
    best = None
    for at in np.arange(first, last + 1e-9, SHARED_AT_M):
        if (c < at).sum() < side or (c > at).sum() < side:
            continue
        below, above = np.clip(at - c, 0, None), np.clip(c - at, 0, None)
        if free:
            top, s_lo, s_hi = _trimmed_lstsq(np.column_stack([np.ones_like(c), -below, -above]), h)
        else:
            top, s_lo = _trimmed_lstsq(np.column_stack([np.ones_like(c), -(below + above)]), h)
            s_hi = s_lo
        if not (RIDGE_MIN_SLOPE <= s_lo <= RIDGE_MAX_SLOPE and RIDGE_MIN_SLOPE <= s_hi <= RIDGE_MAX_SLOPE):
            continue
        if abs(math.degrees(math.atan(s_lo) - math.atan(s_hi))) > RIDGE_MAX_PITCH_DIFF_DEG:
            continue
        ok = True
        for _, _, lo, hi, ground in parts:
            e_lo, e_hi = top - s_lo * (at - lo) - ground, top - s_hi * (hi - at) - ground
            if (min(e_lo, e_hi) < floor or max(e_lo, e_hi) > EAVE_RANGE_M[1]
                    or abs(e_lo - e_hi) > RIDGE_MAX_EAVE_DIFF_M or top - ground - min(e_lo, e_hi) > RISE_RANGE_M[1]):
                ok = False
                break
        if not ok:
            continue
        score = _capped_rms(top - s_lo * below - s_hi * above, h)
        if best is None or score < best[0]:
            best = (score, float(at), float(top), float(s_lo), float(s_hi))
    return best


def shared_gable(members: list[tuple[Way, Roof, Gable, np.ndarray, np.ndarray, np.ndarray]]
                 ) -> dict[int, Roof] | None:
    """#96: houses sharing a roof (a semi's halves, a terrace's houses), each fitted on its own, stood apart at their
    party walls (a semi's ridges a median 8.7 cm apart, their eaves more, ridges 0.25 m or more apart across). Their
    gables (`gable`) are fitted as one: one ridge line, at one height, one slope each side (`_shared_fit`, on the
    houses' LIDAR together, heights over each house's own ground made absolute), so every house's slopes lie in the
    same two planes and meet its neighbour's along the party wall. As fit_roof does for one house, the slopes are one
    pitch unless each its own fits plainly better (RIDGE_GAIN and RIDGE_MIN_GAIN_M). Each house keeps its gable's box
    and its other wings; a house whose roof was one plain gable, with one pitch shared, stays one gabled wing, its box
    widened to centre its ridge (so its walls, and the door and bays on them, are laid out as before); otherwise its
    gable is drawn as two lean-tos meeting at the ridge (#31). members: (way, its roof, its gable, its LIDAR samples
    and their heights over the ground: roof_samples, and the middle of its party walls with the others), sorted by
    way id; a gable's samples are those it draws on top. Their ridges must run within SHARED_TURN_DEG of one another;
    each house's is placed on the shared ridge line at its party walls (so where two meet, their ridges meet, even a
    hair out of parallel). The new roofs by way id, or None where no shared ridge fits every house."""
    g0 = members[0][2]
    o, v0 = np.asarray(members[0][5], float), g0.across
    parts, cs, hs = [], [], []
    for way, roof, g, pts, h, wall in members:
        if abs(float(g.ridge_dir @ g0.ridge_dir)) < math.cos(math.radians(SHARED_TURN_DEG)):
            return None
        s = 1.0 if float(g.across @ v0) > 0 else -1.0
        d = float((np.asarray(wall) - o) @ v0) - s * float(g.c(*wall))  # its c = 0 on the shared axis, at its walls
        lo, hi = sorted((d - g.half, d + g.half))
        keep = np.ones(len(h), bool) if len(g.wings) == len(roof.wings) else np.isin(
            drawn_z(roof, way.polygon(), pts[:, 0], pts[:, 1])[1], g.wings)
        cs.append(s * g.c(pts[keep, 0], pts[keep, 1]) + d)
        hs.append(roof.ground + h[keep])
        parts.append((s, d, lo, hi, roof.ground))
    c, h = np.concatenate(cs), np.concatenate(hs)
    if len(c) < 12:
        return None
    one, own = _shared_fit(c, h, parts, False), _shared_fit(c, h, parts, True)
    free = own is not None and (one is None or own[0] < min(RIDGE_GAIN * one[0], one[0] - RIDGE_MIN_GAIN_M))
    if free:
        one = own
    if one is None:
        return None
    _, at, top, s_lo, s_hi = one
    out = {}
    for (way, roof, g, *_), (s, d, _, _, ground) in zip(members, parts):
        at_m = s * (at - d)  # its ridge, across its own box
        r = Ridge(-g.half, g.half, at_m, top - ground, *((s_lo, s_hi) if s > 0 else (s_hi, s_lo)))
        if not roof.wings and not free:  # one plain gable, one pitch: one wing, its box centred on the ridge
            half = g.half + abs(at_m)
            f = g.frame
            if g.along == "a":
                cx, cy = f.from_ab(0.0, at_m)
                frame, shape = Frame(float(cx), float(cy), f.ux, f.uy, f.hl, half), "gabled"
            else:
                cx, cy = f.from_ab(at_m, 0.0)
                frame, shape = Frame(float(cx), float(cy), f.ux, f.uy, half, f.hw), "gabled_x"
            eave = r.top - s_lo * half
            wing = Wing(frame, shape, eave, r.top - eave, shared=True)
            out[way.id] = Roof(roof.shape, ground, eave, r.top - eave, roof.source, (wing,))
            continue
        pair = tuple(replace(w, shared=True) for w in ridge_wings(g.frame, g.along, r))
        if len(g.wings) == len(roof.wings):  # the whole roof: one gable, drawn as two lean-tos meeting at the ridge
            eave = min(r.eaves)
            out[way.id] = Roof(roof.shape, ground, eave, r.top - eave, roof.source, pair)
        else:  # a complex roof: its other wings as they were
            ws = [w for i, w in enumerate(roof.wings) if i not in g.wings]
            ws[min(g.wings):min(g.wings)] = pair
            out[way.id] = complex_roof(ws, ground, roof.source)
    return out


def _is_house(way: Way) -> bool:
    kind = way.tags.get("building", "")
    return kind in HOUSE_TYPES or (kind == "yes" and way.polygon().area < SMALL_UNTYPED_M2)


def _is_home(way: Way) -> bool:
    """A house kind, a small untyped building (_is_house), or apartments."""
    return way.tags.get("building", "") in HOMES or _is_house(way)


def _shell(shells: dict | None, kind: str) -> None:
    """A 2020 shell (or a home built since where a larger building stood) takes the default roof (fit_roof returns
    None); counted by kind in `shells` if given."""
    if shells is not None:
        shells[kind] = shells.get(kind, 0) + 1
    return None


def _scaffolded(way: Way, roof: Roof, pts: np.ndarray, h: np.ndarray, dtm: Terrain, tops,
                at: tuple[float, float]) -> bool:
    """#59: a home whose roof is fitted flat (or as flat wings) on a deck with scaffold standing on it: walls up and no
    roof yet in January 2020. Ridgewood's estate was half built: 53 and 55 Trefoil Way stood at 4.5 m, 18 and 20 and
    two blocks of flats at 2.8-3.0 m, flat among pitched houses, each with guard rails and a scaffold's next lift
    standing on its deck, which the laser saw through (outlines.PointTops). A flat roof seldom has anything
    see-through a rail's height over it (a parapet or a taller wall beside it returns once); branches can be
    (town-centre's 27 Church Street reads 0.17 m^2/m from a tree), which is why the deck must be flat too. Railings
    round a roof terrace, or a hedge a metre over the deck by the walls, would read as scaffold.
    - the deck is flat: DECK_SHARE of the roof's LIDAR samples (`pts`, BNG; `h`, over the ground, read at `at` as
      roof_samples reads them) within DECK_WITHIN_M of the roof as drawn;
    - tops stand RAIL_M above the deck in the cells over the outline and SCAFFOLD_REACH_M round it (read at `at`;
      a cell past the walls over the highest wing within SCAFFOLD_REACH_M of it), SCAFFOLD_M2_PER_M of them per metre
      of outline at least."""
    if tops is None or not _is_home(way):
        return False
    if not all(w.shape == "flat" for w in (roof.wings or (roof,))):
        return False
    poly = way.polygon()
    deck = drawn_z(roof, poly, pts[:, 0], pts[:, 1])[0] - roof.ground
    if np.mean(np.abs(h - deck) < DECK_WITHIN_M) < DECK_SHARE:
        return False
    e, n = tops.cells(affinity.translate(poly, *at).buffer(SCAFFOLD_REACH_M))
    top = tops.at(e, n)
    deck, k = drawn_z(roof, poly, e - at[0], n - at[1])
    past = k < 0  # past every wing's box: beside the highest wing within reach
    deck[past] = drawn_z(roof, poly, e[past] - at[0], n[past] - at[1], reach=SCAFFOLD_REACH_M)[0]
    over = top + dtm.sample(e, n) - deck
    rail = (top > 0) & (over > RAIL_M[0]) & (over < RAIL_M[1])
    return float(rail.sum()) * tops.res ** 2 / poly.length >= SCAFFOLD_M2_PER_M


def _local_offset(way: Way, dtm: Terrain, dsm: Terrain,
                  around: tuple[float, float] = (0.0, 0.0)) -> tuple[float, float]:
    """Small per-building shift that best puts the footprint over raised ground (centre of the
    plateau of equally good shifts, as in align.estimate_offset), within LOCAL_SHIFT_M of `around`."""
    pts = footprint_samples(way, inset=0.5)
    if len(pts) < 6:
        return float(around[0]), float(around[1])
    steps = np.arange(-LOCAL_SHIFT_M, LOCAL_SHIFT_M + 1e-9, 0.25)
    # every shift (dx outer, dy inner), a row each, read in chunks of about LOCAL_BATCH samples: one LIDAR read a
    # chunk, not two a shift (#124: 459,000 reads a town-centre build). Shares of booleans sum exactly, so the same
    # scores and plateau as a shift at a time.
    dxs, dys = (g.ravel() for g in np.meshgrid(steps + around[0], steps + around[1], indexing="ij"))
    scores = np.empty(len(dxs))
    rows = max(1, LOCAL_BATCH // len(pts))
    for i in range(0, len(dxs), rows):
        e = pts[None, :, 0] + dxs[i:i + rows, None]
        n = pts[None, :, 1] + dys[i:i + rows, None]
        scores[i:i + rows] = ((dsm.sample(e, n) - dtm.sample(e, n)) > 2.0).mean(1)
    top = scores.max()
    plateau = scores >= top - 0.02
    return float(dxs[plateau].mean()), float(dys[plateau].mean())


def default_roof(way: Way, ground: float) -> Roof:
    t = way.tags
    kind = t.get("building", "")
    try:
        levels = int(float(t["building:levels"]))
        eave, source = levels * 2.7 + 0.3, "tags"
    except (KeyError, ValueError):
        eave, source = DEFAULT_EAVE_M.get(kind, FALLBACK_EAVE_M), "default"
    shape = tagged_shape(t) or ("flat" if kind in FLAT_BY_DEFAULT else "gabled")
    frame = Frame.of(way.polygon())
    span = frame.hl if shape == "gabled_x" else frame.hw  # eave to ridge
    rise = 0.0 if shape == "flat" else min(span * math.tan(math.radians(DEFAULT_PITCH_DEG)), 5.0)
    default_rise = rise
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
    if (source == "tags" and _is_house(way) and way.polygon().area < SMALL_UNTYPED_M2
            and (eave > MAX_HOUSE_STOREYS * 2.7 + 0.3 or eave + rise > MAX_HOUSE_STOREYS * 2.7 + 0.3 + 5.0)):
        # a tag nothing can check (the LIDAR does not see this house) and no house here has: a mapping slip
        # (#59: a 66 m^2 house on a two-storey estate tagged 8 levels stood 25 m tall). A block of flats keeps it.
        eave, rise, source = DEFAULT_EAVE_M.get(kind, FALLBACK_EAVE_M), default_rise, "default"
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

    def without_slivers(self, plan: bool = False) -> "Part":
        """#78: without its slivers, triangles of under SLIVER_M2 (as computed, and at the glb's float32 precision;
        plan: in plan too, for roofs, where earcut lays a triangle across collinear points and the heights its corners
        take from neighbouring faces can stand it on end). A sliver's normal is rounding noise, and each vertex's normal
        is its triangles' normals weighted by their angles there: at a sliver's 180-degree corner the noise outweighed
        the real faces and turned the normal into the building (3 Shepherds Way's west wall). But a sliver often
        closes the part: its long side is the triangle beside it, its two short ones meet other faces at the point
        between them. So each goes by an edge flip: the triangle across its longest side (else another side, if the
        split is clean) split at its third corner, which covers the sliver too. A split along a row of slivers leaves
        slivers of its own, flipped in turn. What is left a sliver is dropped: halves of such rows, and small specks
        with nothing across any side (a pinhole of under a square millimetre). Vertices only slivers used go with
        them."""
        if not len(self.faces):
            return self
        v64, v32 = self.verts, self.verts.astype(np.float32).astype(np.float64)

        def thin(f: np.ndarray) -> np.ndarray:  # (n, 3) faces -> sliver or not
            out = np.zeros(len(f), bool)
            for v in (v64, v32):
                t = v[f]
                e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
                out |= 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1) < SLIVER_M2
                if plan:
                    out |= 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) < SLIVER_M2
            return out

        queue = list(np.flatnonzero(thin(self.faces)))
        if not queue:
            return self
        faces = [tuple(int(i) for i in f) for f in self.faces]
        alive = [True] * len(faces)
        across = {(f[i], f[(i + 1) % 3]): k for k, f in enumerate(faces) for i in range(3)}
        for _ in range(4 * len(queue) + 16):  # a split along a row of slivers leaves one of its own: a few rounds
            if not queue:
                break
            k = queue.pop()
            if not alive[k]:
                continue
            f = faces[k]
            alive[k] = False
            for i in range(3):
                across.pop((f[i], f[(i + 1) % 3]), None)
            lengths = [float(np.linalg.norm(v64[f[(i + 1) % 3]] - v64[f[i]])) for i in range(3)]
            for rank, i in enumerate(np.argsort(lengths)[::-1]):
                p, q, m = f[i], f[(i + 1) % 3], f[(i + 2) % 3]
                j = across.get((q, p))
                if j is None or m in faces[j]:
                    continue
                if rank == 0:
                    break  # its longest side: a sliver's third corner lies on it, so the split covers it
                d = faces[j][(faces[j].index(q) + 2) % 3]
                facing = np.cross(v64[p] - v64[q], v64[d] - v64[q])
                split = np.array([(q, m, d), (m, p, d)])
                if not thin(split).any() and all(np.cross(v64[g[1]] - v64[g[0]], v64[g[2]] - v64[g[0]]) @ facing > 0
                                                 for g in split):
                    break  # another side, where the split faces as the triangle it splits and is no sliver itself
            else:
                continue  # nothing to flip across: dropped
            n = faces[j]
            d = n[(n.index(q) + 2) % 3]
            alive[j] = False
            for a in range(3):
                across.pop((n[a], n[(a + 1) % 3]), None)
            for g in ((q, m, d), (m, p, d)):
                faces.append(g)
                alive.append(True)
                for a in range(3):
                    across[(g[a], g[(a + 1) % 3])] = len(faces) - 1
                if thin(np.array([g]))[0]:
                    queue.append(len(faces) - 1)
        kept = np.array([f for f, ok in zip(faces, alive) if ok], dtype=np.int64).reshape(-1, 3)
        kept = kept[~thin(kept)] if len(kept) else kept  # any left when the rounds ran out: dropped
        used = np.unique(kept)
        index = np.full(len(self.verts), -1)
        index[used] = np.arange(len(used))
        return Part(self.verts[used], index[kept], self.uv[used])

def _polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 1e-6 else []
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon) and g.area > 1e-6]


def _triangulate(poly: Polygon) -> tuple[np.ndarray, np.ndarray]:
    v2, f = trimesh.creation.triangulate_polygon(poly, engine="earcut")
    return np.asarray(v2, dtype=np.float64), np.asarray(f, dtype=np.int64)


def _roof_uv(v3: np.ndarray, f: np.ndarray, origin_z: float = 0.0, frame: "Frame | None" = None,
             flat: bool = False) -> np.ndarray:
    """UVs in metres for one planar roof piece: u along the eaves (horizontal), v up the slope, both true surface
    distances, so tile courses run level whichever way the piece faces. origin_z: the height where v is 0, a course's
    foot (`_course_origin`): its wing's eaves (#95: every slope starts with a whole course there), or the ridge of a
    gable its neighbours share (D106.1: one line at one height for every house on it, so their courses meet across
    the party walls, whatever their depths and eaves; their eaves then end in a part course). A wing's slopes of one
    pitch meet course for course at their hips either way. A flat piece (`flat`: its plane's, exact; its corners'
    heights, made one with its neighbours', can tilt it by 1e-5, and v over that sine smeared felt: #95 review) takes
    plan metres, along and across `frame` (its wing's: felt laid along the building) if given."""
    if not len(f):
        return v3[:, :2].copy()
    n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
    n = n[np.argmax(np.linalg.norm(n, axis=1))]
    n = n / np.linalg.norm(n)
    horizontal = math.hypot(n[0], n[1])
    if flat or horizontal < 1e-6:  # flat roof: plan coordinates
        if frame is None:
            return v3[:, :2].copy()
        a, b = frame.to_ab(v3[:, 0], v3[:, 1])
        return np.column_stack([a, b])
    down = n[:2] / horizontal                    # the normal leans downhill
    eave = np.array([-down[1], down[0]])
    return np.column_stack([v3[:, :2] @ eave, (v3[:, 2] - origin_z) / horizontal])  # its rise over sin(pitch)


def _course_origin(w: Wing, ground: float) -> float:
    """Where a wing's courses start (v = 0, _roof_uv): its ridge if its neighbours share it (#96, D106.1), else its
    eaves (#95)."""
    return ground + (w.ridge if w.shared else w.eave)


FACADE_MIN_M = 1.5  # walls shorter than this (porch returns, offsets) get no windows
EPS_M = 1e-6
Z_TOL_M = 1e-3  # heights this close are one (where two wings' roofs meet, or a wall's top meets an eave cut)
SLIVER_M2 = 1e-6  # a triangle of less area is a sliver, and is not drawn (#78: Part.without_slivers)
# Wall textures at a fixed scale (#80): bays BAY_M wide and one storey height per building, so brick keeps one size
# where wall pieces meet.
STOREY_RANGE_M = (2.0, 3.4)  # a building's storey: its main wing's eaves over whole storeys, kept within this
RUN_TURN_DEG = 5.0  # outline pieces that turn by less than this where they meet are one wall to the texture
DOOR_EDGE_M = 0.05  # wall kept between a door's notch and its wall piece's end
DOOR_HEAD_M = 0.05  # and between its top and its facade's top (a notch up to the eaves is no polygon)
# #105: a front door's bay is read along its wall's whole run (_door_on_run). Two bays within TIE_M as near its point
# are a tie, the later taken (noise in the point is 5e-5 m); a door stands across the joint of two pieces of its run
# turning by less than DOOR_TURN_DEG (a gable end cut at its ridge is straight), and a side of the door or of its
# cell within JOINT_SNAP_M of a joint is moved onto it (no hair-thin notch on the next piece)
TIE_M = 0.01
DOOR_TURN_DEG = 1.0
JOINT_SNAP_M = 1e-3
DOOR_STOREY_M = 2.5  # the storey a door is drawn at, at least: its leaf (2.1 of 2.7) 1.94 m (#80 review)
BLANK_MARGIN_M = 0.05  # plain wall kept round a buried window's reach (#88)


LOW_PITCH = math.tan(math.radians(12))  # #95: a slope under this is no place for tiles: felt or sheet (meshes)
# Ridge and hip caps (#95, _caps): over each convex crease between two tiled slopes, RIDGE_CAP_M down each (textures),
# CAP_RISE_M proud at the crease and CAP_FOOT_M at their foot.
CAP_RISE_M, CAP_FOOT_M = 0.09, 0.025
CAP_MIN_TURN_DEG = 20.0  # the slopes' normals at least this far apart (pieces nearly in one plane are no crease)
CAP_MIN_LINE_M = 0.3     # a crease line shorter than this gets no cap
CAP_SIDE_M = 0.03        # #100: a crease is judged on the roof this far out on each side (a hair-thin slope unseen)
CAP_STEP_M = 0.1         # ... every this far along it
CAP_TINY_M = 0.005       # #100: a crease segment shorter than this (a millimetre hip where four meet) is mitred over


def building_parts(footprint: Polygon, roof: Roof, base: float, origin: tuple[float, float]) -> tuple[Part, Part]:
    """(walls incl. floor, roof) for a footprint in BNG metres. Output in local metres (minus origin)."""
    g = building_part_groups(footprint, roof, base, origin)
    return (Part.join([g["plain"], g["ground"], g["facade"], g["shopfront"]]),
            Part.join([g["roof"], g["roof_low"], g["roof_flat"]]))


def _plane_z(plane, p):
    p = np.asarray(p, float)
    return plane[0] + p[..., 0] * plane[1] + p[..., 1] * plane[2]


def _cap_slopes(faces: list[tuple[Polygon, np.ndarray]], ks: list[int]) -> list[tuple[Polygon, np.ndarray]]:
    """The roof's slopes: each wing's pieces in one plane joined (the network cuts a slope where other wings' lines
    cross it), without the network's precision grid (a cap's offsets are finer than it)."""
    groups: dict[tuple, list] = {}
    for (poly, plane), k in zip(faces, ks):
        key = (k, round(float(plane[0]), 3), round(float(plane[1]), 4), round(float(plane[2]), 4))
        groups.setdefault(key, []).append((poly, plane))
    out = []
    for items in groups.values():
        joined = shapely.set_precision(shapely.union_all([p for p, _ in items]), 0.0)
        # every ring counter-clockwise (holes clockwise): a union of several pieces comes back clockwise (GEOS), and a
        # crease is found only where one slope's edge runs the other's backwards (#95 review: 12 % of creases missed)
        parts = [orient(q, 1.0) for q in shapely.get_parts(joined) if isinstance(q, Polygon) and not q.is_empty]
        if parts:
            out.append((parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts), items[0][1]))
    return out


def _beside(slopes: list[tuple[Polygon, np.ndarray]], pts: np.ndarray, own: np.ndarray) -> np.ndarray:
    """The roof's height at plan points pts (n, 2): the highest slope covering each, or `own` carried there where none
    does (past the outline)."""
    z = np.full(len(pts), -np.inf)
    at = shapely.points(pts)
    for s, pl in slopes:
        z = np.where(shapely.covers(s, at), np.maximum(z, _plane_z(pl, pts)), z)
    return np.where(np.isfinite(z), z, _plane_z(own, pts))


def _creases(slopes: list[tuple[Polygon, np.ndarray]]) -> dict[int, list[tuple[np.ndarray, np.ndarray]]]:
    """Ridges and hips: {slope: [(p0, p1)]}, the lines two tiled slopes share at one height (not a step), turning by
    CAP_MIN_TURN_DEG or more, each slope falling away from the line on its own side (not a valley, nor a change of
    pitch where both fall the same way), and the roof drawn CAP_SIDE_M out on each side below the line too (#100: a
    slope a hair thin between two others is not seen, and a cap over it lay on a change of pitch). Read on the slopes'
    shared boundary, not by matching their rings' edges: a slope in pieces is split at other points than its
    neighbour, and the union of pieces turns its ring (#95 review: 12 % of creases went unpaired). Each segment is
    given with its slope on its left."""
    out: dict[int, list] = {}
    tiled = [i for i, (_, pl) in enumerate(slopes) if math.hypot(pl[1], pl[2]) >= LOW_PITCH]
    up = {i: np.array([-slopes[i][1][1], -slopes[i][1][2], 1.0]) / math.hypot(slopes[i][1][1], slopes[i][1][2], 1.0)
          for i in tiled}
    for x, i in enumerate(tiled):
        for j in tiled[x + 1:]:
            (si, pi), (sj, pj) = slopes[i], slopes[j]
            if si.distance(sj) > 1e-6 or math.degrees(math.acos(np.clip(up[i] @ up[j], -1, 1))) < CAP_MIN_TURN_DEG:
                continue
            shared = shapely.line_merge(shapely.intersection(si.boundary, sj.boundary))
            for line in shapely.get_parts(shared):
                if not isinstance(line, shapely.LineString) or line.length < 1e-6:
                    continue
                c = np.asarray(line.coords)[:, :2]
                for p0, p1 in zip(c[:-1], c[1:]):
                    length = float(np.hypot(*(p1 - p0)))
                    if length < 1e-6 or max(abs(_plane_z(pi, p) - _plane_z(pj, p)) for p in (p0, p1)) > 2e-3:
                        continue  # a step: a wall closes it
                    left = np.array([p0[1] - p1[1], p1[0] - p0[0]]) / length
                    if not si.covers(shapely.Point((p0 + p1) / 2 + 1e-3 * left)):
                        p0, p1, left = p1, p0, -left  # slope i on the left
                    # downhill across the line, into each slope: i lies to its left, j to its right
                    if not (np.array([pi[1], pi[2]]) @ left < -1e-6 and np.array([pj[1], pj[2]]) @ left > 1e-6):
                        continue
                    # #100: and the roof CAP_SIDE_M out on each side below the line, judged every CAP_STEP_M along
                    # it (a thin slope tapers along a crease); the runs where it is, each slope's part of the crease
                    k = max(1, math.ceil(length / CAP_STEP_M))
                    cut = np.linspace(0.0, 1.0, k + 1)
                    mids = p0 + ((cut[:-1] + cut[1:]) / 2)[:, None] * (p1 - p0)
                    z = _plane_z(pi, mids) - 1e-3
                    ok = ((_beside(slopes, mids + CAP_SIDE_M * left, pi) < z)
                          & (_beside(slopes, mids - CAP_SIDE_M * left, pj) < z))
                    s = 0
                    while s < k:
                        if not ok[s]:
                            s += 1
                            continue
                        e = s
                        while e < k and ok[e]:
                            e += 1
                        q0 = p0 if s == 0 else p0 + cut[s] * (p1 - p0)
                        q1 = p1 if e == k else p0 + cut[e] * (p1 - p0)
                        out.setdefault(i, []).append((q0, q1))
                        out.setdefault(j, []).append((q1, q0))
                        s = e
    return out


def _mitred(c: np.ndarray, normals: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Points d[s] off each segment s of polyline c along normals[s], mitred where it turns (a sharp turn's point
    kept within four widths). A segment under CAP_TINY_M is mitred over (#100): both its ends take the mitre of the
    segments either side of it (a millimetre hip between two at an apex turned the band twice, its pieces' heights
    parted there and left slots)."""
    o = np.empty_like(c)
    long_ = [s for s in range(len(c) - 1) if np.hypot(*(c[s + 1] - c[s])) >= CAP_TINY_M] or list(range(len(c) - 1))
    first, last = long_[0], long_[-1]
    o[0], o[-1] = c[0] + normals[first] * d[first], c[-1] + normals[last] * d[last]
    for i in range(1, len(c) - 1):
        p = max((s for s in long_ if s < i), default=None)  # the long segments before and after vertex i
        q = min((s for s in long_ if s >= i), default=None)
        if p is None or q is None:
            s = q if p is None else p
            o[i] = c[i] + normals[s] * d[s]
            continue
        a0, b0 = c[p] + normals[p] * d[p], c[q] + normals[q] * d[q]
        d1, d2 = c[p + 1] - c[p], c[q + 1] - c[q]
        den = d1[0] * d2[1] - d1[1] * d2[0]
        m = (a0 + ((b0[0] - a0[0]) * d2[1] - (b0[1] - a0[1]) * d2[0]) / den * d1) if abs(den) > 1e-12 else b0
        if np.linalg.norm(m - c[i]) > 4 * max(d[p], d[q]):
            bis = normals[p] + normals[q]
            m = c[i] + bis / max(np.linalg.norm(bis), 1e-9) * max(d[p], d[q])
        o[i] = m
    return o


def _areal(g):
    """g's polygons alone (#123): where a band only touches its slope along a line or at a point, the clip returns
    those with the polygon as a GeometryCollection, and so do the bands placed, which then have no boundary (shapely
    2.2: None); anything else as it is. Only the outline reads it: the clips stay as they were, so no cap that was
    drawn changes (one in town-centre would have, by the order of its vertices)."""
    if g.geom_type != "GeometryCollection":
        return g
    return shapely.union_all([q for p in shapely.get_parts(g) for q in shapely.get_parts(p) if isinstance(q, Polygon)])


def _caps(faces: list[tuple[Polygon, np.ndarray]], ks: list[int]) -> Part:
    """Ridge and hip caps (#95), their own part: no vertex of the roof or the walls moves, and none is added.
    Over each crease line (_creases; a ridge running into a hip is one line), each slope gets a band RIDGE_CAP_M down
    the slope on its side, mitred where the line turns and clipped to the slope, CAP_RISE_M over the roof at the crease
    and CAP_FOOT_M at its foot; the two slopes' bands meet at the crease, and a crease is capped on both sides or
    neither (#100). Every edge of a band that is neither on the crease nor shared with another piece of it is closed
    down to the roof (its ends at a gable or a hip's foot, its foot); one shared with a lower piece of another line's
    band is closed down onto that (#100: where lines meet). UVs in metres: u along the crease (measured from the origin
    along it, so both slopes agree), v across from the crease; the closing faces show the cap's foot (its mortar
    bedding)."""
    from . import textures
    if not faces:
        return Part(np.empty((0, 3)), np.empty((0, 3), int), np.empty((0, 2)))
    slopes = _cap_slopes(faces, ks)
    creases = _creases(slopes)
    lines_of, long_ = {}, set()
    for i, segs in creases.items():
        # directed: _creases gives each segment with this slope on its left, and a merged line keeps their direction
        # (undirected, a line could start at either end, and the side read off its first segment by a 1 cm probe
        # went wrong beside a neck of the slope: half a cap missing along a whole ridge, buildings' review)
        lines = shapely.line_merge(shapely.MultiLineString([[p0, p1] for p0, p1 in segs]), directed=True)
        lines_of[i] = [np.asarray(line.coords)[:, :2] for line in shapely.get_parts(lines)]
        for c in lines_of[i]:
            if np.linalg.norm(np.diff(c, axis=0), axis=1).sum() >= CAP_MIN_LINE_M:
                long_ |= {frozenset((_key(a), _key(b))) for a, b in zip(c[:-1], c[1:])}
    out = []
    for i, segs in creases.items():
        poly, plane = slopes[i]
        g = np.array([plane[1], plane[2]])
        bands = []
        for c in lines_of[i]:
            # #100: a line is capped where it, or the other slope's line over any of its segments, is CAP_MIN_LINE_M
            # long (each slope merges its own lines: a short hip went on one side only, where it ran on into a ridge)
            if not any(frozenset((_key(a), _key(b))) in long_ for a, b in zip(c[:-1], c[1:])):
                continue
            t = np.diff(c, axis=0)
            t /= np.linalg.norm(t, axis=1, keepdims=True)
            nrm = np.column_stack([-t[:, 1], t[:, 0]])  # into the slope: its left
            d = textures.RIDGE_CAP_M / np.sqrt(1 + (nrm @ g) ** 2)  # plan width of RIDGE_CAP_M down the slope
            o = _mitred(c, nrm, d)
            for s in range(len(c) - 1):
                if np.hypot(*(c[s + 1] - c[s])) < CAP_TINY_M:
                    # #100: a tiny segment's piece is the triangle between the long ones' mitres (o[s] is o[s + 1]),
                    # its foot that point (w = 1 there, as for the pieces either side, so their heights meet)
                    d[s] = float((o[s] - c[s]) @ nrm[s])
                    if d[s] < CAP_TINY_M:
                        continue
                quad = shapely.make_valid(Polygon([c[s], c[s + 1], o[s + 1], o[s]]))
                along = t[s] if (t[s][0], t[s][1]) > (0.0, 0.0) else -t[s]  # one way along a crease, either slope
                bands.append((quad, c[s], nrm[s], d[s], along, math.sqrt(1 + float(t[s] @ g) ** 2)))
        placed, drawn = None, []
        for quad, a, nrm, d, along, scale in bands:
            shape = quad.intersection(poly)
            if placed is not None:
                shape = shape.difference(placed)  # where crease lines meet, no two bands overlap
            pieces = [p for p in shapely.get_parts(shape) if isinstance(p, Polygon) and p.area > 1e-6]
            if not pieces:
                continue
            placed = shape if placed is None else shapely.union(placed, shape)
            drawn += [(orient(p, 1.0), a, nrm, d, along, scale) for p in pieces]

        def lift(v2, a, nrm, d):  # over the slope, falling from the crease to the band's foot
            w = np.clip(((v2 - a) @ nrm) / d, 0, 1)
            return _plane_z(plane, v2) + CAP_RISE_M + (CAP_FOOT_M - CAP_RISE_M) * w, w

        crease = shapely.MultiLineString([[p0, p1] for p0, p1 in segs])
        # the band's own edge (its pieces' inner ones not): of its polygons, as a clip can bring a line along (#123)
        outline = _areal(placed).boundary if placed is not None else None
        for k, (p, a, nrm, d, along, scale) in enumerate(drawn):
            v2, f = _triangulate(p)
            z, w = lift(v2, a, nrm, d)
            v3 = np.column_stack([v2, z])
            n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
            if len(f) and n[:, 2].sum() < 0:
                f = f[:, ::-1]
            out.append(Part(v3, f, np.column_stack([(v2 @ along) * scale, w * textures.RIDGE_CAP_M])))
            ring = np.asarray(p.exterior.coords)
            for p0, p1 in zip(ring[:-1], ring[1:]):
                mid = shapely.Point((p0 + p1) / 2)
                e = np.array([p0, p1])
                top, we = lift(e, a, nrm, d)
                if outline.distance(mid) > 1e-5:
                    # inside the band: another of its pieces is across the edge. Where that one is lower (another
                    # line's band where lines meet, #100: a slot between them), the face closes down onto it; where
                    # they are one surface (a line's own pieces, at a mitre) there is none (it would be hidden)
                    across = [lift(e, *q[1:4])[0] for j, q in enumerate(drawn)
                              if j != k and q[0].boundary.distance(mid) < 1e-5]
                    bottom = np.minimum(top, np.min(across, axis=0)) if across else top
                    if (top - bottom).max() < 1e-3:
                        continue
                elif all(crease.distance(shapely.Point(q)) < 1e-4 for q in (p0, p1, (p0 + p1) / 2)):
                    continue  # on the crease: the other slope's band meets it there
                else:
                    bottom = _plane_z(plane, e)
                foot = 0.97 * textures.RIDGE_CAP_M  # the bedding's colour, short of the tile's edge
                # a counter-clockwise ring's outside is to the right of each edge: the face looks out there
                out.append(Part(np.array([[*p0, top[0]], [*p1, top[1]], [*p1, bottom[1]], [*p0, bottom[0]]]),
                                np.array([[0, 2, 1], [0, 3, 2]]),
                                np.array([[(p0 @ along) * scale, we[0] * foot], [(p1 @ along) * scale, we[1] * foot],
                                          [(p1 @ along) * scale, foot], [(p0 @ along) * scale, foot]])))
    return Part.join(out).without_slivers()


@dataclass(frozen=True)
class WallFrame:
    """Where the texture lies on one wall piece (#80): metres along its run (collinear pieces laid out as one wall,
    _frames) from the run's start, the run's length (None: the piece alone), the building's storey height (None:
    textures.STOREY_M) and where its wing's storeys start (None: the floor, or above a shop band its top), so a plain
    wall's courses run on from its facade's, and from a shop wing's facade round to its walls on a lower roof."""
    s_off: float = 0.0
    run: float | None = None
    storey: float | None = None
    origin: float | None = None
    chain: int | None = None  # which run (its first piece's index), when it is one


def _bays(length: float) -> tuple[int, float]:
    """(bays, margin) for a wall `length` long in bays of BAY_M (#80): whole bays with the windows centred, what is
    left split between the two ends; where that margin would show part of the next window (its lintel's end), one bay
    more, overhanging both ends by less than that, so every window drawn is whole."""
    from . import textures
    bay, reach = textures.BAY_M, textures.WINDOW_REACH["x"][0]
    n = int(length // bay)
    margin = (length - n * bay) / 2
    if n == 0 or margin > reach:
        n, margin = n + 1, margin - bay / 2
    return n, margin


def _storey_height(eave: float) -> float:
    """A building's storey height (#80): its main wing's eaves `eave` metres over its floor, as whole storeys of about
    STOREY_M, so that wing's top row of windows ends under its roof; within STOREY_RANGE_M."""
    from . import textures
    n = round(eave / textures.STOREY_M)
    return textures.STOREY_M if n < 1 else min(max(eave / n, STOREY_RANGE_M[0]), STOREY_RANGE_M[1])


def _building_storey(wings: list[tuple[float, float]]) -> float:
    """A building's one storey height (#80) from its wings' (eaves over where their storeys start, weight: roof
    area). Each wing alone would take _storey_height (whole storeys of about STOREY_M filling it, its rows of windows
    round(eaves / STOREY_M)). Of those heights, the ones that just fit each wing's rows, and STOREY_M, the one that
    costs least: for each wing, by its weight, the rows it gains or loses plus how far its storey (and bricks) move
    from its own, as a share; a wing too low for one row at it keeps a storey of its own (storey_of), at a cost of
    one. Taking the main wing's alone (the first version) cost 1,020 wings in 901 buildings a row of windows (review)."""
    from . import textures
    lo, hi = STOREY_RANGE_M
    lintel = textures.WINDOW_REACH["y"][1] / textures.STOREY_M
    own = [(e, w, round(e / textures.STOREY_M), _storey_height(e)) for e, w in wings]
    own = [(e, w, n, s) for e, w, n, s in own if n >= 1]
    if not own:
        return textures.STOREY_M
    candidates = {textures.STOREY_M} | {s for *_, s in own} | {
        min(max(e / (n - 1 + lintel), lo), hi) for e, _, n, _ in own}

    def cost(h):
        total = 0.0
        for e, w, n, s in own:
            rows = _storeys(e, h)
            total += w * (1.0 if rows == 0 else abs(rows - n) + abs(h - s) / s)
        return total
    return min(sorted(candidates), key=lambda h: (round(cost(h), 9), abs(h - textures.STOREY_M)))


def _storeys(eave: float, storey: float) -> int:
    """How many rows of windows (lintels included) fit under eaves `eave` metres over the floor, storeys `storey`
    high."""
    from . import textures
    top = textures.WINDOW_REACH["y"][1] / textures.STOREY_M  # a window's lintel, as a share of its storey
    return max(0, math.floor(eave / storey - top + 1e-9) + 1)


def _facade_top(start: float, eave: float, storey: float) -> float | None:
    """Where a wing's facade ends (#80): its eaves, unless they stand above the next storey's sill, whose window would
    not fit; then that storey's floor, plain wall above it. None: no row of windows fits."""
    from . import textures
    n = _storeys(eave - start, storey)
    if n == 0:
        return None
    sill = textures.WINDOW_REACH["y"][0] / textures.STOREY_M
    return eave if eave - start <= (n + sill) * storey + EPS_M else start + n * storey


def _door_bay(door_s: float, length: float, s_off: float, bays: int, margin: float):
    """(bay, s0, s1) for the front door on a wall piece `length` long, `s_off` along its run: the run's bay nearest
    the door's point (`door_s` along the piece) whose door, lintel included, lies on the piece, and the door's notch
    (the door and its lintel: DOOR_REACH across that bay, kept DOOR_EDGE_M inside the piece); None if no bay's
    does."""
    from . import textures
    bay, (r0, r1) = textures.BAY_M, textures.DOOR_REACH["x"]
    best = None
    for j in range(bays):
        a = margin + j * bay - s_off  # the bay's start along the piece
        if a + r0 < DOOR_EDGE_M or a + r1 > length - DOOR_EDGE_M:
            continue
        d = abs(a + bay / 2 - door_s)
        if best is None or d <= best[0] + EPS_M:  # a point on a bay boundary: the later bay, as before #80
            best = (d, j, max(a + r0, DOOR_EDGE_M), min(a + r1, length - DOOR_EDGE_M))
    return None if best is None else best[1:]


@dataclass(frozen=True)
class DoorAt:
    """#105: the front door laid out on its wall's run (`chain`, _frames): its bay, its notch (the door and its lintel,
    s0..s1) and the plain cell round it (c0..c1, its bay's ground-floor window's reach), in metres along the run, and
    their tops (_door_heights), one for every piece they lie on."""
    chain: int
    bay: int
    s0: float
    s1: float
    c0: float
    c1: float
    head: float
    cell_top: float


def _door_heights(start: float, storey: float, top: float) -> tuple[float, float]:
    """(the top of a door's notch, of the plain cell round it) on a facade from `start` (the floor) up to `top`, its
    storeys `storey` high, as _wall_bands draws them: the door at a storey of its own, DOOR_STOREY_M at least, its
    lintel whole; the cell up to its bay's ground-floor window's lintel; both DOOR_HEAD_M under the top."""
    from . import textures
    lintel = textures.DOOR_REACH["y"][1] / textures.STOREY_M
    return (min(start + max(storey, DOOR_STOREY_M) * lintel, top - DOOR_HEAD_M),
            min(start + textures.WINDOW_REACH["y"][1] / textures.STOREY_M * storey + BLANK_MARGIN_M,
                top - DOOR_HEAD_M))


def _door_on_run(walls: list, frames: list, i: int, door_s: float, heights_of) -> DoorAt | None:
    """#105: the front door's bay, read along its wall's whole run (its point `door_s` along wall piece i, plus the
    piece's offset), not along the piece: of the run's bays whose door lies on pieces that can hold it
    (heights_of(piece): its door's and cell's tops, _door_heights; None where it can hold none) at the same heights,
    joined straight (DOOR_TURN_DEG), and DOOR_EDGE_M inside the stretch of such pieces round it, the one nearest the
    point; two within TIE_M (the middle of a wall of an even number of bays), the later. Before, the door went to the
    nearest bay whole on the piece the point lay on: a gable end is cut at its ridge, where front_door puts the point
    on most of them (its middle), so noise of 5e-5 m chose the piece and the door went to a bay on it up to 6 m away,
    and a moved ridge moved it (#96). The cell round it runs on over that stretch. None: no bay holds it (its piece is
    laid out alone, _wall_bands)."""
    from . import textures
    f = frames[i]
    if f.chain is None:
        return None
    members = sorted((m for m, g in enumerate(frames) if g.chain == f.chain), key=lambda m: frames[m].s_off)
    tops = [heights_of(m) for m in members]
    starts = [frames[m].s_off for m in members]
    ends = [frames[m].s_off + walls[m][2] for m in members]
    bays, margin = _bays(f.run)
    bay, (r0, r1), (w0, w1) = textures.BAY_M, textures.DOOR_REACH["x"], textures.WINDOW_REACH["x"]
    cos = math.cos(math.radians(DOOR_TURN_DEG))

    def direction(m):
        return (walls[m][1] - walls[m][0]) / walls[m][2]

    def alike(k, top):  # member k holds a door at the heights `top`
        return tops[k] is not None and max(abs(tops[k][0] - top[0]), abs(tops[k][1] - top[1])) < Z_TOL_M

    at, best = f.s_off + door_s, None
    for j in range(bays):
        a = margin + j * bay
        s0, s1 = a + r0, a + r1
        on = [k for k in range(len(members)) if starts[k] < s1 - JOINT_SNAP_M and ends[k] > s0 + JOINT_SNAP_M]
        if not on or tops[on[0]] is None or not all(alike(k, tops[on[0]]) for k in on):
            continue
        if any(float(direction(members[k]) @ direction(members[k + 1])) < cos for k in on[:-1]):
            continue
        k0, k1 = on[0], on[-1]  # the stretch of pieces round it at its heights
        while k0 > 0 and alike(k0 - 1, tops[on[0]]):
            k0 -= 1
        while k1 < len(members) - 1 and alike(k1 + 1, tops[on[0]]):
            k1 += 1
        if s0 < starts[k0] + DOOR_EDGE_M or s1 > ends[k1] - DOOR_EDGE_M:
            continue
        d = abs(a + bay / 2 - at)
        if best is None or d <= best[0] + TIE_M:  # (bays in order: within TIE_M, the later)
            best = (d, j, s0, s1, k0, k1, tops[on[0]])
    if best is None:
        return None
    _, j, s0, s1, k0, k1, (head, cell_top) = best
    a = margin + j * bay
    c0 = max(min(a + w0 - BLANK_MARGIN_M, s0), starts[k0] + DOOR_EDGE_M)
    c1 = min(max(a + w1 + BLANK_MARGIN_M, s1), ends[k1] - DOOR_EDGE_M)

    def snap(s, joints, reach):
        return next((x for x in joints if abs(x - s) <= reach), s)
    # the cell's sides onto a joint inside the stretch within DOOR_EDGE_M (it is plain wall: moving its side by up to
    # 5 cm does not show; a strip of facade a few mm wide beside it lost a sliver at the joint's heights, review)
    inner = starts[k0 + 1:k1 + 1]
    return DoorAt(f.chain, j, snap(s0, starts[1:], JOINT_SNAP_M), snap(s1, starts[1:], JOINT_SNAP_M),
                  snap(c0, inner, DOOR_EDGE_M), snap(c1, inner, DOOR_EDGE_M), head, cell_top)


def _door_share(door: DoorAt, walls: list, frames: list, i: int):
    """#105: wall piece i's share of a door laid out on its run (_door_on_run), for _wall_bands: (bay, s0, s1, c0, c1,
    beyond, head, cell_top) along the piece (beyond its ends where the door or its cell runs on over the next pieces),
    or None where none of it is on piece i. beyond: where the piece draws the door (its notch starts on it), the next
    pieces of the run the door runs on over, (start along this piece, p0, p1, length); else None."""
    f = frames[i]
    if f.chain != door.chain or f.chain is None:
        return None
    so, length = f.s_off, walls[i][2]
    if so >= door.c1 - EPS_M or so + length <= door.c0 + EPS_M:
        return None
    beyond = None
    if so <= door.s0 + EPS_M and door.s0 < so + length - EPS_M:
        nxt = sorted((m for m, g in enumerate(frames) if g.chain == f.chain and m != i
                      and so + length - EPS_M <= g.s_off < door.s1 - EPS_M), key=lambda m: frames[m].s_off)
        beyond = [(frames[m].s_off - so, walls[m][0], walls[m][1], walls[m][2]) for m in nxt]
    return door.bay, door.s0 - so, door.s1 - so, door.c0 - so, door.c1 - so, beyond, door.head, door.cell_top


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
                # on the edge: kept within EPS_M of the level, an end can lie just past it, and t past 0..1 put the
                # point off the wall's end, folding a sliver back over the wall's face (#78)
                t = min(max((level - p[1]) / (q[1] - p[1]), 0.0), 1.0)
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


def _on_edges(ring: list, points: list) -> list:
    """The ring with each point inserted into the edge it lies on (within EPS_M), in order along that edge."""
    if not points:
        return ring
    out = []
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        out.append(p)
        dx, dz = q[0] - p[0], q[1] - p[1]
        n = dx * dx + dz * dz
        if n < 1e-18:
            continue
        on = []
        for x, z in points:
            t = ((x - p[0]) * dx + (z - p[1]) * dz) / n
            if EPS_M / n ** 0.5 < t < 1 - EPS_M / n ** 0.5 and abs((x - p[0]) * dz - (z - p[1]) * dx) / n ** 0.5 <= EPS_M:
                on.append((t, (x, z)))
        out += [pt for _, pt in sorted(on)]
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
                mid = []
                for z in sorted(z for z in joins[end] if lo + 1e-5 < z < hi - 1e-5):
                    if not mid or z - mid[-1] > 1e-5:
                        mid.append(z)
                if mid:
                    out += [(s, z) for z in sorted(mid, reverse=p[1] > q[1])]
                    added = True
    return out, added


def _wall_bands(p0, p1, length: float, base: float, z0: float, z1: float, cuts: list[tuple[float, str]],
                floor_z: float, shop_top: float | None, street: bool = True,
                door_s: float | None = None, bottom: tuple[float, float] | None = None,
                joins=((), ()), frame: WallFrame | None = None,
                ground_top: float | None = None, ground=None, blanks=None,
                door_span=None) -> list[tuple[str, Part]]:
    """One wall split at the building's cut heights into (role, Part). Walls are cut at their wing's heights, and
    `joins` adds the heights where neighbouring walls' edges meet this one's vertical edges, so corners still share
    their edges. Cuts (height, role of the band below it): 'plinth' at the floor (#83: the wall below the ground floor
    is plain, never a facade's storey repeated downwards), 'shopfront' at the shop band's top (only on a wall facing a
    street; elsewhere that band is 'plain'), 'facade' where the windows end; above every cut, 'plain' (gable
    triangles), as is every band of a building without a facade. ground_top: plain wall below it is 'ground' (a clad
    house's brick ground storey, #84), where that line can cut it from wall end to wall end. door_s: distance along
    the wall of a front door, which takes a ground-storey bay ('door', UVs 0..1 over the bay and storey). bottom: the
    wall's foot at p0 and p1 when it stands on a lower roof (the step between two wings); default the base.
    ground(s): the ground's height at distances s along the wall: a window whose sill it stands over is not drawn
    (#88: on a wall cut into a slope, ground-floor windows sat in the bank); its cell, and every cell under it, is
    plain wall. blanks: those cells as (s0, s1, top), worked out over the wall's whole run (_buried_windows); a piece
    laid out alone (its door's) works out its own. door_span (#105, in place of door_s): the piece's share of a door
    laid out on its run (_door_share): its notch and cell are cut from this piece where they lie on it, and the piece
    whose share holds the notch's start draws the whole door, over the next pieces too (`beyond`).
    UVs (#80) are at one scale on every wall: u in bays of BAY_M along the wall's run (`frame`, _frames), the windows
    centred on it (_bays); v in the building's storeys (frame.storey) from the floor (above a shop band, from its
    top); plain walls the same in metres (their texture is one bay by one STOREY_M), so courses run on at every
    joint."""
    from . import textures  # local: textures imports nothing from here, but keep roofs light to import
    out = []
    frame = frame or WallFrame()
    h = frame.storey or textures.STOREY_M
    run = length if frame.run is None else frame.run
    windows = run >= FACADE_MIN_M
    s_off, (bays, margin) = frame.s_off, _bays(run)
    start = shop_top if shop_top is not None else floor_z
    origin = start if frame.origin is None else frame.origin
    zb0, zb1 = bottom if bottom is not None else (base, base)
    wall = [(0.0, zb0), (length, zb1), (length, z1), (0.0, z0)]

    # The front door: in the facade's band from the floor, flat-topped, in the bay of the run _door_on_run chose (its
    # share of it on this piece, door_span, #105); where no bay of the run holds it, this piece is laid out alone.
    # door: (bay, s0, s1) of its notch on this piece (s0 None: only its cell is on it, #105); drawn: (s0, s1, beyond)
    # of the whole door where this piece draws it
    door, alone, drawn, span_cell, span_tops = None, False, None, None, None
    fc = next((c for c, r in cuts if r == "facade"), None)
    if (door_s is not None or door_span is not None) and windows and fc is not None and shop_top is None \
            and bottom is None:
        top0, top1 = min(fc, z0), min(fc, z1)
        if abs(top0 - top1) < Z_TOL_M:  # (an outline a hair off square tilts the eave line by a fraction of a mm)
            if door_span is not None:  # laid out on the run (_door_on_run read these conditions as here)
                j, a0, a1, b0, b1, beyond, *span_tops = door_span
                n0, n1 = max(a0, 0.0), min(a1, length)
                door = (j, n0, n1) if n1 - n0 > EPS_M else (j, None, None)
                span_cell = (max(b0, 0.0), min(b1, length))
                drawn = (a0, a1, beyond) if beyond is not None else None
            else:
                door = _door_bay(door_s, length, s_off, bays, margin)
                if door is None and frame.run is not None:
                    s_off, (bays, margin) = 0.0, _bays(length)
                    door = _door_bay(door_s, length, s_off, bays, margin)
                    alone = True
                if door is not None:
                    drawn = (door[1], door[2], [])

    # Window cells under the ground (#88): (s0, s1, top) of plain wall from the facade's foot over each bay's buried
    # windows: the run's (`blanks`, _buried_windows), or for a piece laid out alone (or outside any run) its own whole
    # windows', on a facade from the floor (not above a shop band).
    local = alone or frame.chain is None
    blanks = [] if local else list(blanks or [])
    if local and ground is not None and windows and fc is not None and bottom is None and shop_top is None:
        (wx0, wx1), (wy0, wy1) = textures.WINDOW_REACH["x"], textures.WINDOW_REACH["y"]
        rows = _storeys(fc - start, h)
        for j in range(bays):
            a = margin + j * textures.BAY_M - s_off
            if (door is not None and j == door[0]) or a + wx0 < 0 or a + wx1 > length:
                continue
            g = float(np.max(ground(np.linspace(a + wx0, a + wx1, 9))))
            m = 0
            while m < rows and g > start + (m + wy0 / textures.STOREY_M) * h:  # that row's sill under the ground
                m += 1
            if m:
                blanks.append((max(a + wx0 - BLANK_MARGIN_M, DOOR_EDGE_M), min(a + wx1 + BLANK_MARGIN_M,
                                                                              length - DOOR_EDGE_M),
                               min(start + (m - 1 + wy1 / textures.STOREY_M) * h + BLANK_MARGIN_M,
                                   min(fc, z0, z1) - DOOR_HEAD_M)))

    door_cell = None  # (s0, s1, top): plain wall round the door, over its bay's ground-floor window (the tile's)
    if door is not None:
        (wx0, wx1), (_, wy1) = textures.WINDOW_REACH["x"], textures.WINDOW_REACH["y"]
        top = min(start + wy1 / textures.STOREY_M * h + BLANK_MARGIN_M, min(fc, z0, z1) - DOOR_HEAD_M)
        if span_cell is not None:  # (one height on every piece of the run it lies on: _door_on_run)
            door_cell = (*span_cell, span_tops[1])
        else:
            a_d = margin + door[0] * textures.BAY_M - s_off
            door_cell = (max(min(a_d + wx0 - BLANK_MARGIN_M, door[1]), DOOR_EDGE_M),
                         min(max(a_d + wx1 + BLANK_MARGIN_M, door[2]), length - DOOR_EDGE_M), top)

    def uv_of(role, s, z):
        u = s_off + s - margin  # metres from the run's first bay
        if role in ("plain", "ground"):
            return [u, (z - origin) * textures.STOREY_M / h]
        if role == "shopfront":  # its own tile, whole bays fitted to each piece as before #80: its glass reaches to
            # 0.16 m of a bay's ends, so a run's end margin (up to 0.8 m) would cut a shop window (#80 review)
            return [s / length * max(1, round(length / textures.BAY_M)), (z - floor_z) / textures.SHOP_BAND_M]
        return [u / textures.BAY_M, (z - start) / h]

    def place(sv, zv):
        return np.array([[*(p0 + (p1 - p0) * (s / length)), z] for s, z in zip(sv, zv)])

    def piece(role, pts, fan=False):
        """pts: (s along the wall, z) round a convex face, counter-clockwise in (along, up). fan: it has points in a
        line on a side."""
        pts, added = _with_joins(pts, length, joins)
        if len(pts) < 3:
            return
        if added or fan:  # collinear vertices on a side: fan from the middle so no triangle is degenerate
            c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            pts = [c] + pts
            f = np.array([[0, i, i % (len(pts) - 1) + 1] for i in range(1, len(pts))])
        else:
            f = np.array([[0, i, i + 1] for i in range(1, len(pts) - 1)])
        s, z = np.array(pts).T
        out.append((role, Part(place(s, z), f, np.array([uv_of(role, a, b) for a, b in pts]))))

    def plain(pts, fan):
        """A plain band: 'ground' below ground_top, 'plain' above; cut there only where the cut runs from one of the
        wall's vertical ends to the other (across a roof's edge it would leave a T-junction against the roof)."""
        if ground_top is None:
            return piece("plain", pts, fan)
        zs = [p[1] for p in pts]
        if max(zs) <= ground_top + Z_TOL_M:
            return piece("ground", pts, fan)
        if min(zs) < ground_top - Z_TOL_M:
            below, above = _clip_band(pts, None, ground_top), _clip_band(pts, ground_top, None)
            if all(abs(s) <= EPS_M or abs(s - length) <= EPS_M for s, z in below if abs(z - ground_top) <= EPS_M):
                piece("ground", below, fan)
                piece("plain", above)
                return
        piece("plain", pts, fan)

    def face(role, ring):
        """A face of the wall (a polygon in (along, up), maybe not convex), earcut."""
        v2, f = _triangulate(Polygon(ring))
        if len(f):
            a, b, c = v2[f[:, 0]], v2[f[:, 1]], v2[f[:, 2]]
            cw = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) < 0
            f[cw] = f[cw][:, ::-1]  # counter-clockwise in (along, up), like every other wall piece
            uv = np.array([uv_of(role, sv, zv) for sv, zv in v2])
            out.append((role, Part(place(v2[:, 0], v2[:, 1]), f, uv)))

    def facade_face(ring):
        face("facade", ring)

    def rings(geom):
        """Counter-clockwise exterior rings of a polygon or of each part of a multipolygon."""
        for poly in getattr(geom, "geoms", [geom]):
            if poly.is_empty or poly.area < 1e-9:
                continue
            ring = list(poly.exterior.coords)[:-1]
            yield ring if Polygon(ring).exterior.is_ccw else ring[::-1]

    def notches(pts, foot, rects, door_notch=None, door_cell=None):
        """The facade band `pts` with rectangles (s0, s1, top) taken out from its foot: the door's (drawn by the
        caller), the plain cell round it (door_cell: its bay's ground-floor window, which the facade tile draws there,
        gives way to plain wall at the building's storey round the door) and buried windows' cells (#88), which are
        plain wall ('ground' below ground_top on a clad house, the facade's sides taking the split's corners)."""
        import shapely
        region = Polygon(pts)
        face_ = region.difference(shapely.union_all([shapely.box(a, foot - 1.0, b, t) for a, b, t in rects]))
        splits = []  # where a cell's plain wall is cut at ground_top: its sides' points, for the facade's ring too
        if door_cell is not None:
            a, b, t = door_cell
            around = region.intersection(shapely.box(a, foot - 1.0, b, t))
            if door_notch is not None:  # (none: only the cell runs on over this piece, #105)
                s0_, s1_, zd = door_notch
                around = around.difference(shapely.box(s0_, foot - 1.0, s1_, zd))
            role_ = "ground" if ground_top is not None and t <= ground_top + Z_TOL_M else "plain"
            for ring in rings(around):
                face(role_, _with_joins(ring, length, joins)[0])
        for a, b, t in rects:
            if (a, b, t) in (door_notch, door_cell):
                continue
            cell = region.intersection(shapely.box(a, foot - 1.0, b, t))
            if cell.is_empty or cell.area < 1e-9:
                continue
            if ground_top is not None and foot + Z_TOL_M < ground_top < t - Z_TOL_M:
                piece("ground", [(a, foot), (b, foot), (b, ground_top), (a, ground_top)])
                piece("plain", [(a, ground_top), (b, ground_top), (b, t), (a, t)])
                splits += [(a, ground_top), (b, ground_top)]
            else:
                piece("ground" if ground_top is not None and t <= ground_top + Z_TOL_M else "plain",
                      [(a, foot), (b, foot), (b, t), (a, t)])
        for ring in rings(face_):
            ring = _on_edges(ring, splits)
            ring, _ = _with_joins(ring, length, joins)
            facade_face(ring)

    def band(lo, hi, role):
        if role == "plinth" or not windows or (role == "shopfront" and not street):
            role = "plain"
        pts = _clip_band(wall, lo, hi)
        if len(pts) < 3:
            return
        foot = zb0 if lo is None else lo
        door_here = role == "facade" and door is not None and abs(foot - floor_z) < Z_TOL_M
        blank_here = [b for b in blanks if b[2] > foot + Z_TOL_M] if role == "facade" and abs(foot - start) < Z_TOL_M \
            else []
        if blank_here and not door_here:
            notches(pts, foot, [(a, b, t) for a, b, t in blank_here])
            return
        if door_here:
            # The door: its bay's door and lintel (DOOR_REACH), from the floor; the facade round it is one notched
            # polygon, so the building's corners and the eave line keep only their end vertices (no T-junction
            # against the side walls or the roof). Only the door and its lintel: the brick round it is the facade's, at
            # the building's storey, whatever storey the door is drawn at (below).
            j, s0, s1 = door
            top0, top1 = (z0, z1) if hi is None else (min(hi, z0), min(hi, z1))
            # The door is drawn at a storey of its own, DOOR_STOREY_M at least, so its leaf stays a person's height
            # where the building's storey is low (#80 review: one storey per building made 707 doors under 1.71 m);
            # under the facade's top and the next row's sills, with its lintel whole.
            lintel = textures.DOOR_REACH["y"][1] / textures.STOREY_M
            hd = max(h, DOOR_STOREY_M)
            z_d = min(start + hd * lintel, top0 - DOOR_HEAD_M) if span_tops is None else span_tops[0]
            hd = (z_d - start) / lintel  # (the lintel's top at the notch's)
            cx0, cx1, ct = door_cell
            notch = (s0, s1, z_d) if s0 is not None else None
            notches(pts, foot, [door_cell] + ([notch] if notch else []) + blank_here, door_notch=notch,
                    door_cell=door_cell)
            if drawn is None:
                return
            # the door: its foot's two corners first (meshes.door_ground reads them), then up its sides, taking the
            # plain cell's top where the door stands taller than it; fanned from its middle. Where it stands across
            # joints of its run (#105), its foot and head take each joint's corner (no T-junction against the pieces'
            # notches), and its points past this piece lie on the next pieces.
            s0, s1, beyond = drawn
            cuts_at = [s for s, *_ in beyond if s0 + EPS_M < s < s1 - EPS_M]
            tall = ct < z_d - EPS_M
            ring = ([(s0, foot)] + [(s, foot) for s in cuts_at] + [(s1, foot)] + ([(s1, ct)] if tall else [])
                    + [(s1, z_d)] + [(s, z_d) for s in reversed(cuts_at)] + [(s0, z_d)] + ([(s0, ct)] if tall else []))
            n = len(ring)
            order = [0, len(cuts_at) + 1] + [k for k in range(1, n) if k != len(cuts_at) + 1]
            at = {k: v for v, k in enumerate(order)}  # ring index -> vertex index
            k_door = [ring[k] for k in order]
            k_door.append((sum(x for x, _ in ring) / n, sum(z for _, z in ring) / n))
            f = np.array([[n, at[i], at[(i + 1) % n]] for i in range(n)])
            uv = np.array([[uv_of("facade", sv, zv)[0] - j, (zv - start) / hd] for sv, zv in k_door])
            sv, zv = np.array(k_door).T
            xyz = place(sv, zv)
            for s_b, b0, b1, b_len in beyond:  # points past this piece: on the piece they lie on
                on_b = sv > s_b + EPS_M
                xyz[on_b, :2] = b0 + np.outer((sv[on_b] - s_b) / b_len, b1 - b0)
            out.append(("door", Part(xyz, f, uv)))
            return
        if role != "plain":
            return piece(role, pts)
        fan = False
        feet = ([x for x in (door[1], door[2], door_cell[0], door_cell[1])
                 if x is not None and EPS_M < x < length - EPS_M]  # (#105: the shares on this piece)
                if door is not None and abs(hi - floor_z) < Z_TOL_M else []) if hi is not None else []
        if hi is not None and abs(hi - start) < Z_TOL_M:
            feet += [x for a, b, t in blanks for x in (a, b) if EPS_M < x < length - EPS_M]
        if feet:
            # the band under the door and the buried windows' cells (#88): its top edge takes their corners (no
            # T-junction against them)
            i = next((i for i in range(len(pts)) if abs(pts[i][1] - hi) <= EPS_M
                      and abs(pts[(i + 1) % len(pts)][1] - hi) <= EPS_M and pts[i][0] > pts[(i + 1) % len(pts)][0]),
                     None)
            if i is not None:
                pts = pts[:i + 1] + [(x, hi) for x in sorted(feet, reverse=True)] + pts[i + 1:]
                fan = True
        plain(pts, fan)

    lo = None
    top = max(z0, z1)
    for cut, role in cuts:
        # Within a millimetre counts as level: heights where wings meet agree only that closely (_roof_faces).
        if cut <= (min(zb0, zb1) if lo is None else lo) + Z_TOL_M or cut >= top - Z_TOL_M:
            continue  # nothing of this wall below (or above) the cut
        band(lo, cut, role)
        lo = cut
    floor = min(zb0, zb1) if lo is None else lo
    if z0 - floor < Z_TOL_M and z1 - floor < Z_TOL_M:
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
    # One network of lines: the outline, each wing's rectangle and its ridge and hip lines, and where two wings'
    # planes cross. Snap-rounded together, so lines that meet share their vertices exactly (pieces snapped one by
    # one leave hair-thin slivers along a rotated outline).
    margins = [_reach(w.frame, local) for w in wings]
    lines = [local.boundary]
    for w, m in zip(wings, margins):
        rect = _rectangle(w.frame, m)
        lines.append(rect.boundary)
        for region_ab in _regions(w.shape, w.frame):
            region = Polygon(np.column_stack(w.frame.from_ab(*np.asarray(region_ab.exterior.coords).T)))
            lines.append(region.boundary.intersection(rect))
    reach = local.length + 10
    exact = []  # the same pieces unsnapped: snapped in plan their sides move, and a valley clipped to them ends short
    for k, w in enumerate(wings):
        dom = local.intersection(_rectangle(w.frame, margins[k]))
        for region_ab in _regions(w.shape, w.frame):
            region = Polygon(np.column_stack(w.frame.from_ab(*np.asarray(region_ab.exterior.coords).T)))
            for piece in _polygons(dom.intersection(region)):
                exact.append((piece, _plane(w, ground, piece), k))
    for i, (pi, li, ki) in enumerate(exact):
        for pj, lj, kj in exact[i + 1:]:
            if kj == ki or pi.distance(pj) > 1e-3:  # (touching wings are often a float's width apart)
                continue
            both = pi.intersection(pj)
            d = lj - li  # z_j - z_i = d0 + dx x + dy y: they cross where it is 0
            if math.hypot(d[1], d[2]) < 1e-9:
                continue
            if both.area < 1e-8:  # wings that only touch: a stub across their common side marks where they cross
                both = pi.buffer(1e-3).intersection(pj.buffer(1e-3))
                if both.is_empty:
                    continue
            g = d[1:]
            c = np.asarray(both.centroid.coords[0])
            p = c - (d[0] + g @ c) / (g @ g) * g  # the point of the line nearest the overlap
            t = np.array([-g[1], g[0]]) / math.hypot(*g)
            cross = shapely.LineString([p - reach * t, p + reach * t]).intersection(both)
            if not cross.is_empty and cross.length > GRID_M:
                lines.append(cross)
    # Noded in the wings' frame (they share its axes): there, edges meant to coincide (a rectangle's side on the
    # outline, two wings' common side) snap to one line; rotated in plan they leave slivers that take the wrong
    # wing's height.
    F = wings[0].frame
    to_f = lambda g: shapely.transform(g, lambda c: np.column_stack(F.to_ab(c[:, 0], c[:, 1])))
    from_f = lambda g: shapely.transform(g, lambda c: np.column_stack(F.from_ab(c[:, 0], c[:, 1])))
    net = shapely.union_all([to_f(g) for g in lines if not g.is_empty], grid_size=GRID_M)
    local_f = shapely.set_precision(to_f(local), GRID_M)  # the outline as the network has it
    faces = []
    for f in shapely.get_parts(shapely.polygonize(list(shapely.get_parts(net)))):
        if f.area < 1e-12 or not local_f.covers(f.representative_point()):
            continue  # outside the outline, or a courtyard
        rp_f = f.representative_point()
        f = from_f(f)
        x, y = (float(v) for v in F.from_ab(rp_f.x, rp_f.y))
        over = [k for k in range(len(wings)) if _covers_point(wings[k].frame, x, y, margins[k])] or range(len(wings))
        z, k = max((float(_wing_z(wings[k], ground, x, y)), k) for k in over)
        faces.append((orient(f, 1.0), _plane(wings[k], ground, f), k))
    # A face under 5 mm wide (a wing's rectangle a hair short of a skewed outline) takes the wing of the
    # neighbour it shares most edge with: a step that small is rounding, and its walls would only make T-junctions.
    owner = {}
    for i, (f, _, _) in enumerate(faces):
        for ring in [f.exterior, *f.interiors]:
            c = np.asarray(ring.coords)
            for p0, p1 in zip(c[:-1], c[1:]):
                owner[(_key(p0), _key(p1))] = i
    for i, (f, plane, k) in enumerate(faces):
        if 2 * f.area / max(f.length, 1e-12) >= 5e-3:
            continue
        shared: dict[int, float] = {}
        c = np.asarray(f.exterior.coords)
        for p0, p1 in zip(c[:-1], c[1:]):
            j = owner.get((_key(p1), _key(p0)))
            if j is not None and j != i:
                shared[j] = shared.get(j, 0.0) + float(np.hypot(*(p1 - p0)))
        if shared:
            kj = faces[max(shared, key=shared.get)][2]
            faces[i] = (f, _plane(wings[kj], ground, f), kj)
    return faces


def _covers_point(frame: Frame, x: float, y: float, margins=(0.0, 0.0, 0.0, 0.0)) -> bool:
    a, b = (float(v) for v in frame.to_ab(x, y))
    return (-frame.hl - margins[0] - 1e-6 <= a <= frame.hl + margins[1] + 1e-6
            and -frame.hw - margins[2] - 1e-6 <= b <= frame.hw + margins[3] + 1e-6)


def _rectangle(frame: Frame, margins) -> Polygon:
    a = np.array([-frame.hl - margins[0], frame.hl + margins[1], frame.hl + margins[1], -frame.hl - margins[0]])
    b = np.array([-frame.hw - margins[2], -frame.hw - margins[2], frame.hw + margins[3], frame.hw + margins[3]])
    return Polygon(np.column_stack(frame.from_ab(a, b)))


def _reach(frame: Frame, local: Polygon, near: float = 2e-3, grow: float = 5e-3) -> tuple[float, float, float, float]:
    """Margins (-a, +a, -b, +b) growing a wing's rectangle outward on each side that runs along the outline (within
    `near` wherever it is inside it): a side a hair inside a skewed outline otherwise leaves a strip a snap step wide
    that one wing takes whole, standing a wall fin or vertical tiles along the building. The roof's heights do not
    move; only where the wing applies."""
    t = np.linspace(-1, 1, 21)
    sides = [(np.full(21, -frame.hl), t * frame.hw), (np.full(21, frame.hl), t * frame.hw),
             (t * frame.hl, np.full(21, -frame.hw)), (t * frame.hl, np.full(21, frame.hw))]
    out = []
    for a, b in sides:
        x, y = frame.from_ab(a, b)
        inside = shapely.contains_xy(local, x, y)
        d = shapely.distance(local.boundary, shapely.points(x[inside], y[inside])) if inside.any() else np.zeros(0)
        out.append(grow if (d <= near).all() else 0.0)
    return tuple(out)


def _door_piece(walls, door_xy) -> tuple[int, float] | None:
    """(wall index, distance along it) for the front door: the outer wall piece the door point lies on, or, when the
    wings cut that wall into a piece too short for a facade, the longest piece of the same wall, as near the point as
    it allows."""
    def along(w):
        p0, p1, length = w[0], w[1], w[2]
        s = float(np.dot(door_xy - p0, (p1 - p0) / length))
        return s, float(np.hypot(*(p0 + (p1 - p0) * (s / length) - door_xy)))

    outer = [i for i, w in enumerate(walls) if w[7]]
    hit = next((i for i in outer if along(walls[i])[1] < 0.01 and 0 <= along(walls[i])[0] <= walls[i][2]), None)
    if hit is None:
        return None
    if walls[hit][2] >= FACADE_MIN_M:
        return hit, along(walls[hit])[0]
    p0, p1 = walls[hit][0], walls[hit][1]
    d = (p1 - p0) / walls[hit][2]
    n = np.array([-d[1], d[0]])
    same = [i for i in outer if abs(float(np.dot(walls[i][0] - p0, n))) < 0.01
            and abs(float(np.dot(walls[i][1] - p0, n))) < 0.01 and walls[i][2] >= FACADE_MIN_M]
    if not same:
        return hit, along(walls[hit])[0]
    best = max(same, key=lambda i: walls[i][2])
    return best, float(np.clip(along(walls[best])[0], 0.0, walls[best][2]))


def _key(p) -> tuple[float, float]:
    return (round(float(p[0]), 5), round(float(p[1]), 5))


def _local_roof(footprint: Polygon, roof: Roof, origin: tuple[float, float]):
    """(outline, wings, faces) of a building in local metres (minus origin): its outline on the GRID_M grid, its
    roof's wings, and the planar faces covering it (_roof_faces)."""
    ox, oy = origin
    local = Polygon([(x - ox, y - oy) for x, y in footprint.exterior.coords],
                    [[(x - ox, y - oy) for x, y in r.coords] for r in footprint.interiors]).buffer(0)
    raw = local  # several wings: snapped with them in their own frame (_roof_faces), not on its own here
    local = shapely.set_precision(local, GRID_M)
    if roof.wings:
        wings = [replace(w, frame=w.frame.shifted(-ox, -oy)) for w in roof.wings]
    else:
        wings = [Wing(Frame.of(local), roof.shape, roof.eave, roof.rise)]
    return local, wings, _roof_faces(local if len(wings) == 1 else raw, wings, roof.ground)


def ridge_caps(footprint: Polygon, roof: Roof, origin: tuple[float, float]) -> Part:
    """The caps over a building's ridges and hips (#95, _caps), in local metres: a part of their own, apart from
    building_part_groups' shell (they sit on it and close only down onto it)."""
    _, _, faces = _local_roof(footprint, roof, origin)
    return _caps([(f, plane) for f, plane, _ in faces], [k for _, _, k in faces])


def crease_length(footprint: Polygon, roof: Roof) -> float:
    """#96: the length of a roof's ridges and hips as drawn (_creases: the lines its caps cover, #95), in plan metres.
    Read about a corner of the outline rounded to the metre (lengths do not depend on where the origin is)."""
    x0, y0 = footprint.exterior.coords[0]
    _, _, faces = _local_roof(footprint, roof, (float(round(x0)), float(round(y0))))
    slopes = _cap_slopes([(f, plane) for f, plane, _ in faces], [k for _, _, k in faces])
    return sum(float(np.hypot(*(p1 - p0))) for segs in _creases(slopes).values() for p0, p1 in segs) / 2  # both sides


def building_part_groups(footprint: Polygon, roof: Roof, base: float, origin: tuple[float, float],
                         floor_z: float | None = None, facade: bool = False,
                         shop_band: float | None = None, street_wall=None,
                         door: tuple[float, float] | None = None, clad: bool = False,
                         wall_ground=None) -> dict[str, Part]:
    """Parts by role for a footprint in BNG metres, in local metres (minus origin): 'plain' walls (and the
    floor), 'facade' walls (windows: UVs in bays x storeys), 'shopfront' walls (UVs in bays x shop band),
    'roof' (pitched) and 'roof_flat' (flat pieces: felt). Without `facade`, every wall is plain, as before facades
    existed. floor_z: ground level, where storeys are counted from (base is below it: buildings are sunk into the
    terrain; the wall below the floor is plain, #83). street_wall(p0, p1) (local metres): does this wall face a street
    (shopfronts only go there; default all). door: a point (BNG) on the wall that gets the front door (#0026). clad:
    plain walls below the first floor are 'ground' (#84: a clad house's ground storey is brick, its cladding above). A
    complex roof's wings each get their own eave line; where one wing's roof stands above its neighbour's, a plain wall
    closes the step. Every wall's texture is at one scale (#80): bays of BAY_M, one storey height per building.
    wall_ground(x, y) (local metres): the ground's height, for windows not to be drawn under it (#88)."""
    from . import textures
    ox, oy = origin
    local, wings, faces = _local_roof(footprint, roof, origin)
    boundary = local.boundary

    groups: dict[str, list[Part]] = {"plain": [], "ground": [], "facade": [], "shopfront": [], "door": [],
                                     "roof": [], "roof_low": [], "roof_flat": []}
    floors = []
    door_xy = None if door is None else np.array([door[0] - ox, door[1] - oy])
    floor_z = base if floor_z is None else floor_z
    eaves = [roof.ground + w.eave for w in wings]

    def shop_top_of(k):  # each wing's walls: a shop band only under eaves high enough for it
        return floor_z + shop_band if (facade and shop_band and floor_z + shop_band < eaves[k] - 0.5) else None

    def start_of(k):  # where a wing's storeys of windows start: the floor, or the shop band's top
        st = shop_top_of(k)
        return floor_z if st is None else st

    # One storey height for the building (#80), so storeys and courses keep their size from wing to wing, chosen so
    # each wing keeps its own rows of windows where it can (_building_storey).
    storey = textures.STOREY_M
    if facade and faces:
        area: dict[int, float] = {}
        for face, _, k in faces:
            area[k] = area.get(k, 0.0) + face.area
        storey = _building_storey([(eaves[k] - start_of(k), area[k]) for k in sorted(area)])
    ground_top = floor_z + storey if clad else None

    def storey_of(k):
        """A wing's storey: the building's, unless its eaves are too low for one row of its windows even so (a porch):
        then one storey of its own up to them, as every wing had before #80, so it keeps its windows and door."""
        e = eaves[k] - start_of(k)
        return storey if _storeys(e, storey) or e < textures.STOREY_M / 2 else e

    def layout_of(k):
        """What the pieces of one run share (#80, _frames): the shop band's top, the storey and the rows of windows.
        Their cut heights may differ: two wings' eaves a little apart hold the same windows."""
        if not facade:
            return None, storey, 0
        s = storey_of(k)
        top = _facade_top(start_of(k), eaves[k], s)
        return shop_top_of(k), s, 0 if top is None else _storeys(top - start_of(k), s)

    def cuts_of(k):
        if not facade:
            return []
        st, top = shop_top_of(k), _facade_top(start_of(k), eaves[k], storey_of(k))
        return ([(floor_z, "plinth")] + ([(st, "shopfront")] if st is not None else [])
                + ([(top, "facade")] if top is not None else []))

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
        low = not flat and math.hypot(plane[1], plane[2]) < LOW_PITCH  # #95: no tiles on it
        groups["roof_flat" if flat else "roof_low" if low else "roof"].append(
            Part(v3, f, _roof_uv(v3, f, _course_origin(wings[k], roof.ground), wings[k].frame,
                                 math.hypot(plane[1], plane[2]) < 1e-3)))
        floors.append(Part(np.column_stack([v2, np.full(len(v2), base)]), f[:, ::-1] if len(f) else f, v2.copy()))
        for ring in [face.exterior, *face.interiors]:
            pts = np.asarray(ring.coords)
            zs = [unify(p, float(z)) for p, z in zip(pts, np.atleast_1d(_wing_z(wings[k], roof.ground,
                                                                                    pts[:, 0], pts[:, 1])))]
            for (p0, z0), (p1, z1) in zip(zip(pts[:-1], zs[:-1]), zip(pts[1:], zs[1:])):
                length = float(np.hypot(*(p1 - p0)))
                if length < 1e-9:
                    continue
                j = edges.get((_key(p1), _key(p0)))
                # Several wings: an edge with no face beyond it is the outline (exact, from one network). One wing:
                # its pieces are snapped one by one, so the outline is found by distance, as it always was.
                if len(wings) > 1:
                    outer = j is None
                else:
                    outer = boundary.distance(shapely.Point((p0 + p1) / 2)) <= 2 * GRID_M
                if outer:
                    walls.append((p0, p1, length, z0, z1, None, k, True))
                    continue
                if j is None:
                    continue  # (an edge of a face the network did not pair; creases never are)
                kj = faces[j][2]
                y0 = unify(p0, float(_wing_z(wings[kj], roof.ground, *p0)))
                y1 = unify(p1, float(_wing_z(wings[kj], roof.ground, *p1)))
                d0, d1 = z0 - y0, z1 - y1
                if d0 <= 1e-3 and d1 <= 1e-3:
                    continue  # a crease, or the other side is the higher one and draws this step
                if -1e-3 <= min(d0, d1):  # the step closes to nothing at one end (rounding): no new vertex there
                    y0, y1 = min(y0, z0), min(y1, z1)
                else:  # the planes cross along this edge (the network splits edges there, so only by rounding)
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
            hs.update((zb, zt))  # exact: a rounded copy can fall either side of a rounding when meshes are merged
            hs.update(c for c, _ in (cuts_of(k) if outer else []) if zb + EPS_M < c < zt - EPS_M)
            if ground_top is not None and zb + EPS_M < ground_top < zt - EPS_M:
                hs.add(ground_top)

    door_at = _door_piece(walls, door_xy) if door_xy is not None else None
    frames = _frames(walls, layout_of, [storey_of(w[6]) for w in walls], [start_of(w[6]) for w in walls])

    def door_heights(i):
        """#105: the tops of a door's notch and its cell on wall piece i (_door_heights), where _wall_bands draws a door
        on it; None where it draws none (no facade, a shop band, a wall on a lower roof, an eave line not level)."""
        p0, p1, length, z0, z1, bottom, k, outer = walls[i]
        fc = next((c for c, r in cuts_of(k) if r == "facade"), None)
        run = length if frames[i].run is None else frames[i].run
        if not outer or bottom is not None or fc is None or shop_top_of(k) is not None or run < FACADE_MIN_M \
                or abs(min(fc, z0) - min(fc, z1)) >= Z_TOL_M:
            return None
        return _door_heights(start_of(k), frames[i].storey or textures.STOREY_M, min(fc, z0, z1))

    if door_at is not None:  # on its run (#105); where no bay of it holds the door, its piece alone (_wall_bands)
        door_at = _door_on_run(walls, frames, *door_at, door_heights) or door_at
    if isinstance(door_at, DoorAt):
        # a joint of the run under the door or its cell takes their tops, so the pieces either side of it, notched
        # to it or across it, and the door's side standing on it, share their corners there (no T-junction)
        for m, g in enumerate(frames):
            if g.chain == door_at.chain and door_at.c0 - EPS_M <= g.s_off <= door_at.c1 + EPS_M:
                joins.setdefault(_key(walls[m][0]), set()).update((door_at.head, door_at.cell_top))
    blanks = (_buried_windows(walls, frames, door_at, wall_ground, joins, cuts_of, start_of, shop_top_of)
              if wall_ground is not None and facade else {})
    for i, (p0, p1, length, z0, z1, bottom, k, outer) in enumerate(walls):
        door_s = door_at[1] if isinstance(door_at, tuple) and door_at[0] == i else None
        span = _door_share(door_at, walls, frames, i) if isinstance(door_at, DoorAt) else None
        shop_top = shop_top_of(k) if outer else None
        street = street_wall(p0, p1) if (street_wall is not None and shop_top is not None) else True
        ends = (sorted(joins.get(_key(p0), ())), sorted(joins.get(_key(p1), ())))
        along = None
        if wall_ground is not None and outer:
            def along(s, p0=p0, p1=p1, length=length):
                q = p0 + np.outer(np.asarray(s, float) / length, p1 - p0)
                return np.asarray(wall_ground(q[:, 0], q[:, 1]), float)
        for role, part in _wall_bands(p0, p1, length, base, z0, z1, cuts_of(k) if outer else [], floor_z,
                                      shop_top, street, door_s, bottom, ends, frames[i], ground_top, along,
                                      blanks.get(i), span):
            groups[role].append(part)
    # Slivers (a fan over points in a line, earcut across collinear vertices, a door notch reaching the eave) go,
    # last, so they cannot turn the vertex normals of the faces they touch (#78)
    return {"plain": Part.join(groups["plain"] + floors).without_slivers(),
            "ground": Part.join(groups["ground"]).without_slivers(),
            "facade": Part.join(groups["facade"]).without_slivers(),
            "shopfront": Part.join(groups["shopfront"]).without_slivers(),
            "door": Part.join(groups["door"]).without_slivers(),
            "roof": Part.join(groups["roof"]).without_slivers(plan=True),
            "roof_low": Part.join(groups["roof_low"]).without_slivers(plan=True),
            "roof_flat": Part.join(groups["roof_flat"]).without_slivers(plan=True)}


def _buried_windows(walls: list, frames: list, door_at, wall_ground, joins: dict, cuts_of, start_of,
                    shop_top_of) -> dict[int, list]:
    """#88: for each outer wall piece, the window cells to draw as plain wall, (s0, s1, top) along the piece: a bay's
    windows whose sill the ground along the wall stands over, and every one under them, from the facade's foot. Worked
    out along each run, so a window across a joint of two pieces is judged once; where a cell runs to such a joint,
    its top is added to the joint's heights (no T-junction). Facades from the floor only (not over a shop band)."""
    from . import textures
    (wx0, wx1), (wy0, wy1) = textures.WINDOW_REACH["x"], textures.WINDOW_REACH["y"]
    chains: dict[int, list[int]] = {}
    for i, f in enumerate(frames):
        if f.chain is not None and walls[i][7]:
            chains.setdefault(f.chain, []).append(i)
    out: dict[int, list] = {}
    for chain, members in chains.items():
        members.sort(key=lambda i: frames[i].s_off)
        f0, k = frames[members[0]], walls[members[0]][6]
        cuts = cuts_of(k)
        fc = next((c for c, r in cuts if r == "facade"), None)
        if fc is None or shop_top_of(k) is not None or f0.run < FACADE_MIN_M:
            continue
        start, h = start_of(k), f0.storey
        rows = _storeys(fc - start, h)
        bays, margin = _bays(f0.run)

        def at(s):  # run distances -> plan points on its pieces
            s = np.asarray(s, float)
            out_ = np.zeros((len(s), 2))
            for i in members:
                p0, p1, length = walls[i][0], walls[i][1], walls[i][2]
                t = np.clip((s - frames[i].s_off) / length, 0.0, 1.0)
                on = (s >= frames[i].s_off - 1e-9) | (i == members[0])
                out_[on] = p0 + np.outer(t[on], p1 - p0)
            return out_
        door_bay = None
        if isinstance(door_at, DoorAt):  # laid out on its run (#105)
            door_bay = door_at.bay if door_at.chain == chain else None
        elif door_at is not None and door_at[0] in members:
            i = door_at[0]
            hit = _door_bay(door_at[1], walls[i][2], frames[i].s_off, bays, margin)
            door_bay = None if hit is None else hit[0]
        tops = []  # (run s0, run s1, top)
        for j in range(bays):
            a = margin + j * textures.BAY_M
            if j == door_bay or a + wx0 < 0 or a + wx1 > f0.run:
                continue
            q = at(np.linspace(a + wx0, a + wx1, 9))
            g = float(np.max(wall_ground(q[:, 0], q[:, 1])))
            m = 0
            while m < rows and g > start + (m + wy0 / textures.STOREY_M) * h:
                m += 1
            if m:
                tops.append((a + wx0 - BLANK_MARGIN_M, a + wx1 + BLANK_MARGIN_M,
                             min(start + (m - 1 + wy1 / textures.STOREY_M) * h + BLANK_MARGIN_M,
                                 min(min(walls[i][3], walls[i][4]) for i in members if walls[i][3] > start)
                                 - DOOR_HEAD_M, fc - DOOR_HEAD_M)))
        for i in members:
            so, length = frames[i].s_off, walls[i][2]
            for r0, r1, t in tops:
                a, b = max(r0, so) - so, min(r1, so + length) - so
                if b - a <= EPS_M or t <= start + Z_TOL_M:
                    continue  # (every share holding any of the window is drawn: a 2 cm one left it showing, review)
                for s_end, pt in ((0.0, walls[i][0]), (length, walls[i][1])):
                    if abs((a if s_end == 0.0 else b) - s_end) < DOOR_EDGE_M:  # to a joint: exactly, and its height
                        if s_end == 0.0:
                            a = 0.0
                        else:
                            b = length
                        joins.setdefault(_key(pt), set()).add(t)
                if b - a > EPS_M:
                    out.setdefault(i, []).append((a, b, t))
    return out


def _frames(walls: list, layout_of, storeys: list[float], origins: list[float]) -> list[WallFrame]:
    """Each wall's texture frame (#80). Outer wall pieces that carry on one another (the next starts where one ends,
    turning by less than RUN_TURN_DEG: a gable end split at its ridge, an outline's extra nodes along a straight wall,
    two wings' fronts in line) and are laid out alike (layout_of their wings: the same shop band, storey and rows of
    windows) make one run, laid out in bays as one wall, so brick and windows run on across the joint; a wing with
    fewer rows of windows starts a run of its own (a window across the joint would be cut by its eaves). storeys: each
    wall's storey height, origins: where its storeys start."""
    cos = math.cos(math.radians(RUN_TURN_DEG))
    frames = [WallFrame(storey=h, origin=o) for h, o in zip(storeys, origins)]
    outer = [i for i, w in enumerate(walls) if w[7]]
    starting: dict[tuple[float, float], list[int]] = {}
    for i in outer:
        starting.setdefault(_key(walls[i][0]), []).append(i)

    def alike(a, b):
        (sa, ha, na), (sb, hb, nb) = layout_of(walls[a][6]), layout_of(walls[b][6])
        return ((sa is None) == (sb is None) and (sa is None or abs(sa - sb) < Z_TOL_M) and abs(ha - hb) < Z_TOL_M
                and na == nb)

    after, before = {}, {}
    for i in outer:
        d = (walls[i][1] - walls[i][0]) / walls[i][2]
        for j in starting.get(_key(walls[i][1]), []):
            if j != i and j not in before and float(np.dot(d, (walls[j][1] - walls[j][0]) / walls[j][2])) >= cos \
                    and alike(i, j):
                after[i], before[j] = j, i
                break
    for i in outer:
        if i in before:
            continue
        chain = [i]
        while chain[-1] in after and after[chain[-1]] not in chain:
            chain.append(after[chain[-1]])
        run, s = sum(walls[j][2] for j in chain), 0.0
        for j in chain:
            frames[j] = WallFrame(s, run, storeys[j], origins[j], i)
            s += walls[j][2]
    return frames
