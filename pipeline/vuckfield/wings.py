"""Complex roofs (#0008): a footprint that no single roof shape fits is fitted to the LIDAR as several wings.

A roof here is the upper envelope of simple roofs (`roofs.Wing`), each over a rectangle aligned with the
footprint's frame: where wings overlap the highest wins, so a cross gable meets the main roof in valleys, a lower
extension meets the taller wall above it, and an L or T plan gets a ridge down each arm. The fit is a cell
decomposition in the spirit of Kada & McKinley (2009, "3D building reconstruction from LiDAR based on a cell
decomposition approach"), chosen greedily against the LIDAR:

1. Hypotheses: every strip of the footprint between cut lines (1 m apart) along either axis of its frame, boxed
   tight to the footprint inside the strip, as each simple shape (gabled along or across, hipped, flat, a lean-to
   high on any side); narrow strips also from a side to a cut line inside (D30), and from a wall the LIDAR shows
   inside the footprint (a wing's end standing up from a lower roof) to a cut line, as a gable, a pair or a hip.
   Each gets its eave and rise by least squares on the LIDAR inside its box.
2. Selection: from a flat roof at the lowest heights, add the hypothesis that most lowers the error of the
   envelope, while that pays a penalty per wing (PENALTY: no wing for edge blur or a chimney).
3. Refinement: refit each wing where it is the highest; slide its ridge ends along the ridge (a cross gable stops
   at the main ridge, a wing runs on to a gable end); drop wings the others cover.
4. Acceptance: the wings must cut the error of the best single roof (or of the gable with its ridge off the middle
   that roofs.fit_roof chose, #31), refitted on the same samples, by ACCEPT.

Heights are above the local ground; LIDAR ground inside a footprint (an outline drawn too big, a yard) is left
out, as for a single roof.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from . import roofs
from .align import footprint_samples
from .osm import Way
from .terrain import Terrain

MIN_WING_M = 3.0         # no wing narrower than this (a 1 m LIDAR cannot place one)
MAX_CUTS = 24            # cut lines per axis at most (1 m apart, wider on big buildings)
MAX_SAMPLES = 1000       # LIDAR samples per building at most (every k-th beyond)
MAX_WINGS = 8
LOW_M = 2.0              # LIDAR lower than this inside a footprint counts as this (the lowest roof drawn)
CLIP_M = 1.0             # residuals beyond this count as this (trees, chimneys, aerials)
PENALTY = 0.10           # an extra wing must remove this share of the single roof's squared error ...
PENALTY_MIN_M2 = 4.0     # ... but at least this (m^2: small houses) ...
PENALTY_MAX_M2 = 15.0    # ... and at most this (a big pub's cross gable is small against its whole roof)
ACCEPT = 0.7             # the wings must leave at most this share of the single roof's squared error
PROJECT_MAX_M = 12.0     # projecting wings (stopping inside the footprint) at most this wide
MAX_PITCH = math.tan(math.radians(60))
SLIDE_M = 0.5
SHED_MAX_RISE_M = 3.5     # lean-tos rise at most this, at most 45 degrees
SHED_PENALTY = 1.5       # lean-tos pay more: most are small extensions, not the main roof
BEAM = 6                 # sets of wings kept at each size in the search
FINALISTS = 6            # best sets refined
SAME_IOU = 0.6           # two wings overlapping this much (intersection over union) are near copies
WALL_RISE_M = 2.0        # a wing's end inside the footprint, a wall up from a lower roof: its ridge line climbs this
WALL_RUN_M = 1.5         # ... within this (a 45-degree slope, blurred by the 1 m LIDAR, climbs ~1.5 m)
WALL_STEP_M = 0.25       # ridge lines are read this often
WALL_PAIR_M = 1.0        # a pair of gables' two ridge lines must step within this of each other
WALL_SIDE_M = 0.75       # and lines this far inside the strip's sides (its eaves) must step up there too ...
WALL_EAVE_M = 1.0        # ... by this much: the wall runs across the wing's whole width
WALL_DEPTH_STEP_M = 0.05  # the lower roof's depth in front of a wall is read this finely along the ridge line (#55)
LEDGE_M = (0.3, 2.9)     # a pitched wing end this far short of the outline is a ledge (D50; a wing is 3 m)
HIDE_M = 0.3             # a wing standing this far above a higher one's roof ...
HIDE_SHARE = 0.1         # ... over this share of it hides it (#61)
STEP_IN_M = 0.3          # a lean-to's end this far inside a higher pitched wing's box, standing HIDE_M above its
                         # roof, draws a face on that roof: it ends at the other's eave line instead (#70) ...
STEP_COST = 0.1          # ... if that adds at most this share to the wings' squared error
SPIRE_MAX_M = 8.0        # a spire (#53): a pyramid on a tower at most this wide ...
SPIRE_ASPECT = 1.3       # ... and about square ...
SPIRE_RISE_M = 25.0      # ... rising at most this ...
SPIRE_PITCH = math.tan(math.radians(80))  # ... at most this steep; offered on places of worship only
WORSHIP = {"church", "chapel", "cathedral"}  # building=* (or amenity=place_of_worship) that may carry a spire


@dataclass(frozen=True)
class _Box:
    """A wing in the building frame: box [a0, a1] x [b0, b1]; ridge (or a lean-to's high edge) along `along`."""
    a0: float
    a1: float
    b0: float
    b1: float
    along: str | None   # "a" | "b" | None (flat)
    shape: str          # flat | gabled | hipped | shed | spire (a hip on a tower, steeper and taller: #53)
    high: float         # shed: the coordinate (across) of its high edge
    eave: float
    rise: float
    n: int = 1          # gabled: this many equal gables side by side across the box (a double-pile or M roof)
    wall: bool = False  # it starts at a wall inside the footprint (_wall_boxes), and must draw no ledge (#55)

    def f(self, a, b):
        if self.shape == "flat":
            return np.zeros(np.shape(a))
        if self.along == "a":
            x, y, x0, x1, y0, y1 = a, b, self.a0, self.a1, self.b0, self.b1
        else:
            x, y, x0, x1, y0, y1 = b, a, self.b0, self.b1, self.a0, self.a1
        if self.shape == "shed":
            low = y0 if self.high == y1 else y1
            return np.clip((y - low) / (self.high - low), 0, 1)
        if self.n > 1:  # fold across into one gable's width
            w = (y1 - y0) / self.n
            y = y0 + np.mod(np.clip(y, y0, y1 - 1e-9) - y0, w)
            y1 = y0 + w
        hw = (y1 - y0) / 2
        side = 1 - np.abs(y - (y0 + y1) / 2) / hw
        if self.shape in ("hipped", "spire"):
            side = np.minimum(side, (x1 - x0) / 2 / hw - np.abs(x - (x0 + x1) / 2) / hw)
        return np.clip(side, 0, 1)

    def z(self, a, b):
        return self.eave + self.rise * self.f(a, b)

    def inside(self, a, b):
        return (a >= self.a0 - 1e-9) & (a <= self.a1 + 1e-9) & (b >= self.b0 - 1e-9) & (b <= self.b1 + 1e-9)

    @property
    def run(self) -> float:
        """Horizontal distance from eave to ridge (lean-to: across its whole width)."""
        across = (self.b1 - self.b0) if self.along == "a" else (self.a1 - self.a0)
        if self.shape == "shed":
            return across
        if self.shape in ("hipped", "spire"):
            return min(self.a1 - self.a0, self.b1 - self.b0) / 2
        return across / 2 / self.n

    def plausible(self) -> bool:
        if self.eave < LOW_M - 1e-6 or self.eave > roofs.EAVE_RANGE_M[1]:
            return False
        if self.shape == "flat":
            return True
        if self.shape == "shed":  # a lean-to is an extension's roof, not a second storey
            return roofs.MIN_PITCHED_RISE_M <= self.rise <= SHED_MAX_RISE_M and self.rise <= self.run
        if self.shape == "spire":
            return _spire_box(self.a0, self.a1, self.b0, self.b1) and (
                roofs.MIN_PITCHED_RISE_M <= self.rise <= SPIRE_RISE_M and self.rise <= SPIRE_PITCH * self.run)
        return roofs.MIN_PITCHED_RISE_M <= self.rise <= roofs.RISE_RANGE_M[1] and self.rise <= MAX_PITCH * self.run


def _spire_box(a0: float, a1: float, b0: float, b1: float) -> bool:
    """A box a spire may stand on (#53): a tower, at most SPIRE_MAX_M wide and about square."""
    lo, hi = sorted((a1 - a0, b1 - b0))
    return hi <= SPIRE_MAX_M + 1e-6 and hi <= SPIRE_ASPECT * lo


def _cost(z, h) -> float:
    return float(np.sum(np.minimum((z - h) ** 2, CLIP_M ** 2)))


_ZCACHE: dict | None = None  # a wing's heights over the samples, kept while fit() runs (the search retries the same
                             # wings thousands of times); None outside fit()


def _box_z(w: _Box, a, b) -> np.ndarray:
    """The wing's height at every sample, -inf outside its box."""
    key = (id(a), id(b), w)
    if _ZCACHE is not None and key in _ZCACHE:
        return _ZCACHE[key]
    m = w.inside(a, b)
    z = np.full(len(a), -np.inf)
    z[m] = w.z(a[m], b[m])
    if _ZCACHE is not None:
        _ZCACHE[key] = z
    return z


def _envelope(boxes, a, b):
    z = np.full(len(a), -np.inf)
    for w in boxes:
        z = np.maximum(z, _box_z(w, a, b))
    return z


def _pairs(a0, a1, b0, b1, along: str) -> list[_Box]:
    """Two equal gables side by side, ridges along `along`, if each is still a wing wide."""
    across = (b1 - b0) if along == "a" else (a1 - a0)
    return [_Box(a0, a1, b0, b1, along, "gabled", 0.0, 0.0, 1.0, 2)] if across >= 2 * MIN_WING_M - 1e-6 else []


def _shapes(a0, a1, b0, b1) -> list[_Box]:
    long_a = (a1 - a0) >= (b1 - b0)
    return [*_pairs(a0, a1, b0, b1, "a"), *_pairs(a0, a1, b0, b1, "b"),
            _Box(a0, a1, b0, b1, "a", "gabled", 0.0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, "b", "gabled", 0.0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, "a" if long_a else "b", "hipped", 0.0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, None, "flat", 0.0, 0.0, 0.0),
            _Box(a0, a1, b0, b1, "a", "shed", b1, 0.0, 1.0), _Box(a0, a1, b0, b1, "a", "shed", b0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, "b", "shed", a1, 0.0, 1.0), _Box(a0, a1, b0, b1, "b", "shed", a0, 0.0, 1.0)]


def _projecting_shapes(a0, a1, b0, b1, across: str, stop: float) -> list[_Box]:
    """A wing projecting from a side of the footprint across it: gabled with its ridge running in from that side,
    hipped, flat, or a lean-to high where it stops (an outshut against the main wall)."""
    long_a = (a1 - a0) >= (b1 - b0)
    return [*_pairs(a0, a1, b0, b1, across),
            _Box(a0, a1, b0, b1, across, "gabled", 0.0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, "a" if long_a else "b", "hipped", 0.0, 0.0, 1.0),
            _Box(a0, a1, b0, b1, None, "flat", 0.0, 0.0, 0.0),
            _Box(a0, a1, b0, b1, "b" if across == "a" else "a", "shed", stop, 0.0, 1.0)]


def _sliver(v: float, edge: float) -> bool:
    """A wing ending at v leaves a gap to the footprint's edge too thin for any other wing to fill."""
    return 1e-6 < abs(v - edge) < MIN_WING_M - 1e-6


def _cuts(lo: float, hi: float, corners: np.ndarray) -> np.ndarray:
    """Cut lines along one axis: the outline's corners (so wings end where the building turns) and a regular grid
    between them (1 m, wider on big buildings), none closer than half a step to a corner."""
    step = max(1.0, (hi - lo) / MAX_CUTS)
    corners = np.unique(np.round(corners[(corners > lo + 0.5) & (corners < hi - 0.5)], 4))
    keep = []
    for c in corners:  # corners closer than half a metre are one cut
        if not keep or c - keep[-1] >= 0.5:
            keep.append(float(c))
    grid = [g for g in np.arange(lo + step, hi - 1e-6, step) if all(abs(g - c) >= step / 2 for c in keep)]
    return np.array(sorted([lo, hi, *keep, *grid]))


def _boxes(ring_ab: np.ndarray, whole, corners_ab) -> tuple[list[tuple], list[tuple], list[tuple]]:
    """Every strip between cut lines along a and along b, ending at its cut lines and tight across to the footprint
    inside it (its outline sampled every 0.1 m); and, as projecting wings, each such strip from one side of the
    footprint to a cut line inside it (a front gable that stops at the main ridge, a rear extension), with the side
    it projects to: (box, axis across, the cut it stops at). Also the narrow strips themselves, for wings ending at
    a wall inside the footprint (_wall_boxes): (axis, t0, t1, c0, c1, the cut lines across)."""
    A0, A1, B0, B1 = whole
    ra, rb = ring_ab
    out, projecting, narrow = set(), set(), set()
    all_cuts = {"a": _cuts(A0, A1, corners_ab[0]), "b": _cuts(B0, B1, corners_ab[1])}

    def snap(c, axis, out):  # an extent just short of a cut line (the outline sampled every 0.1 m) is that line:
        cuts = all_cuts[axis]  # boxes then meet exactly; only outward, so a box never uncovers the outline
        near = cuts[(cuts - c) * out >= 0]
        near = near[np.argmin(np.abs(near - c))] if len(near) else c
        return float(near) if abs(near - c) < 0.15 else float(c)

    for axis in "ab":
        lo, hi = (A0, A1) if axis == "a" else (B0, B1)
        cuts = all_cuts[axis]
        u, v = (ra, rb) if axis == "a" else (rb, ra)
        for i in range(len(cuts)):
            for j in range(i + 1, len(cuts)):
                s0, s1 = cuts[i], cuts[j]
                if s1 - s0 < MIN_WING_M - 1e-9 and not (i == 0 and j == len(cuts) - 1):
                    continue
                if _sliver(s0, lo) or _sliver(hi, s1):
                    continue  # it would leave a strip too thin for a wing of its own (an outline drawn too big)
                m = (u >= s0 - 1e-9) & (u <= s1 + 1e-9)
                if not m.any():
                    continue
                t0, t1 = s0, s1  # the cut lines themselves: neighbouring strips meet exactly
                other = "b" if axis == "a" else "a"
                c0, c1 = snap(v[m].min(), other, -1), snap(v[m].max(), other, 1)
                if t1 - t0 < MIN_WING_M - 1e-6 or c1 - c0 < MIN_WING_M - 1e-6:
                    continue
                bx = (t0, t1, c0, c1) if axis == "a" else (c0, c1, t0, t1)
                out.add(tuple(round(float(x), 4) for x in bx))
                if t1 - t0 > PROJECT_MAX_M + 1e-6:
                    continue
                narrow.add((axis, round(float(t0), 4), round(float(t1), 4), round(float(c0), 4), round(float(c1), 4)))
                for c in all_cuts[other]:  # stop short on a cut line, at least a wing from either side
                    for p0, p1 in ((c0, c), (c, c1)):
                        if p1 - p0 < MIN_WING_M - 1e-6 or (c - c0) < MIN_WING_M - 1e-6 or (c1 - c) < MIN_WING_M - 1e-6:
                            continue
                        bx = (t0, t1, p0, p1) if axis == "a" else (p0, p1, t0, t1)
                        projecting.add((tuple(round(float(x), 4) for x in bx), other, round(float(c), 4)))
    return sorted(out), sorted(projecting), [(*s, all_cuts["b" if s[0] == "a" else "a"]) for s in sorted(narrow)]


def _steps(ys: np.ndarray, rise: np.ndarray) -> list[tuple[float, int]]:
    """Where a line climbs WALL_RISE_M within WALL_RUN_M: (position, +1 if it climbs towards +y). The position is the
    middle of where the climb is (nearly) greatest: a sharp wall climbs the same over a whole WALL_RUN_M."""
    out = []
    for sign in (1, -1):
        hit = sign * rise >= WALL_RISE_M
        labels, n = _runs(hit)
        for j in range(1, n + 1):
            k = np.flatnonzero(labels == j)
            top = k[sign * rise[k] >= 0.9 * (sign * rise[k]).max()]
            out.append((float(ys[top].mean()), sign))
    return out


def _runs(hit: np.ndarray) -> tuple[np.ndarray, int]:
    """Consecutive True entries numbered 1, 2, ... (0 elsewhere), and how many runs."""
    start = hit & ~np.concatenate([[False], hit[:-1]])
    labels = np.cumsum(start) * hit
    return labels, int(start.sum())


def _wall_boxes(narrow: list[tuple], height, inside, contains=None) -> list[_Box]:
    """Wings whose end is a wall inside the footprint, standing up from a lower roof (The Highlands' two front gables
    behind its single-storey front, a house's gable or hip behind a front extension): every other hypothesis starts at
    the footprint's sides, so such a wing was only searched as a box running on over the lower roof, which fits badly
    until refined, and the beam dropped it (D48). Along each narrow strip's ridge line (a pair of gables: both ridge
    lines, at the same line), a climb of WALL_RISE_M within WALL_RUN_M, steeper than a roof's slope, is such a wall;
    it must also show (WALL_EAVE_M) just inside the strip's sides, as a wall runs across the whole wing, so a strip
    wider than the wing is not offered; and the lower roof must be a wing deep (MIN_WING_M, as `_sliver` asks of a
    refined end) along each of the wing's ridge lines, from the wall to where the line leaves the footprint (#55: not
    from the strip's end, as the footprint stops sooner at a notch or an inner corner), else the wall is the
    footprint's own edge. From it a gable, a pair of gables or a hip runs to each cut line on the high side; least
    squares chooses among them as for every other box. `height(a, b)`: the LIDAR above the ground; `inside(a, b)`: in
    the footprint (read on a grid: fast); `contains(a, b)`: in the footprint, exactly (the depth; default `inside`)."""
    contains = contains or inside
    out = set()
    half = WALL_RUN_M / 2
    for axis, t0, t1, c0, c1, cuts in narrow:
        ys = np.arange(c0 + half, c1 - half + 1e-9, WALL_STEP_M)
        if len(ys) < 2:
            continue

        def rise_along(x0):  # the climb over WALL_RUN_M along the line at x0 (0 where it leaves the footprint)
            x = np.full(len(ys), x0)
            lo, hi = ((x, ys - half), (x, ys + half)) if axis == "a" else ((ys - half, x), (ys + half, x))
            return np.where(inside(*lo) & inside(*hi), height(*hi) - height(*lo), 0.0)

        def depth(x0, y, sign):  # how far the footprint runs on from y to the low side, along the line at x0 (#55):
            s = np.arange(0.0, c1 - c0 + WALL_DEPTH_STEP_M, WALL_DEPTH_STEP_M)  # to the last point inside it
            x, yl = np.full(len(s), x0), y - sign * s
            out = np.flatnonzero(~(contains(x, yl) if axis == "a" else contains(yl, x)))
            return float(s[max(out[0] - 1, 0)]) if len(out) else float(s[-1])

        sides = None
        for k in (1, 2):
            if (t1 - t0) / k < MIN_WING_M - 1e-6:
                continue
            found = [_steps(ys, rise_along(t0 + (i + 0.5) * (t1 - t0) / k)) for i in range(k)]
            if k == 2:  # both ridges step at the same line
                found = [[((y + q) / 2, s) for y, s in found[0] for q, r in found[1]
                          if r == s and abs(y - q) <= WALL_PAIR_M]]
            if found[0] and sides is None:
                sides = [rise_along(t0 + WALL_SIDE_M), rise_along(t1 - WALL_SIDE_M)]
            for y, sign in found[0]:
                lines = [t0 + (i + 0.5) * (t1 - t0) / k for i in range(k)]
                if min(depth(x0, y, sign) for x0 in lines) < MIN_WING_M - 1e-6:
                    continue  # the lower roof is no wing wide: the footprint's own edge (eave blur, an outline over
                    # the garden), which wings from the side cover; a wing ending here draws a ledge (review of D48)
                near = np.abs(ys - y) <= half
                if any((sign * r[near]).max(initial=0.0) < WALL_EAVE_M for r in sides):
                    continue  # no wall at the strip's sides: the wing is narrower than the strip
                ends = [float(c) for c in cuts if c0 < c < c1] + [c0, c1]
                for c in ends:
                    if sign * (c - y) < MIN_WING_M - 1e-6:
                        continue  # on the low side, or too short
                    p0, p1 = sorted((round(y, 4), round(c, 4)))
                    bx = (t0, t1, p0, p1) if axis == "a" else (p0, p1, t0, t1)
                    out.add((bx, "b" if axis == "a" else "a", k))
    shapes = []
    for bx, along, k in sorted(out):
        shapes.append(_Box(*bx, along, "gabled", 0.0, 0.0, 1.0, k, wall=True))
        if k == 1:  # a hip whose eaves stand well above the lower roof shows the same wall: the fit decides
            a0, a1, b0, b1 = bx
            shapes.append(_Box(*bx, "a" if (a1 - a0) >= (b1 - b0) else "b", "hipped", 0.0, 0.0, 1.0, wall=True))
    return shapes


def _masks_and_heights(hyps: list[_Box], a, b) -> tuple[np.ndarray, np.ndarray]:
    """np.array([w.inside(a, b) for w in hyps]) and np.array([w.f(a, b) for w in hyps]), computed a shape at a time
    with the same arithmetic (so the same bits): the per-wing loop was a fifth of the build."""
    col = lambda name, k: np.array([getattr(hyps[i], name) for i in k], dtype=float)[:, None]  # noqa: E731
    every = np.arange(len(hyps))
    a0, a1, b0, b1 = (col(nm, every) for nm in ("a0", "a1", "b0", "b1"))
    M = (a >= a0 - 1e-9) & (a <= a1 + 1e-9) & (b >= b0 - 1e-9) & (b <= b1 + 1e-9)
    F = np.zeros((len(hyps), len(a)))
    shape = np.array([w.shape for w in hyps])
    along_a = np.array([w.along == "a" for w in hyps])
    n = np.array([w.n for w in hyps])
    for rows in (np.flatnonzero(shape == "shed"), np.flatnonzero((shape == "gabled") & (n == 1)),
                 np.flatnonzero((shape == "gabled") & (n > 1)), np.flatnonzero(shape == "hipped"),
                 np.flatnonzero(shape == "spire")):
        if not len(rows):
            continue
        kind = shape[rows[0]]
        al = along_a[rows][:, None]
        x, y = np.where(al, a, b), np.where(al, b, a)
        x0, x1 = np.where(al, a0[rows], b0[rows]), np.where(al, a1[rows], b1[rows])
        y0, y1 = np.where(al, b0[rows], a0[rows]), np.where(al, b1[rows], a1[rows])
        if kind == "shed":
            high = col("high", rows)
            low = np.where(high == y1, y0, y1)
            F[rows] = np.clip((y - low) / (high - low), 0, 1)
            continue
        if n[rows[0]] > 1:  # fold across into one gable's width
            w = (y1 - y0) / n[rows][:, None]
            y = y0 + np.mod(np.clip(y, y0, y1 - 1e-9) - y0, w)
            y1 = y0 + w
        hw = (y1 - y0) / 2
        side = 1 - np.abs(y - (y0 + y1) / 2) / hw
        if kind in ("hipped", "spire"):
            side = np.minimum(side, (x1 - x0) / 2 / hw - np.abs(x - (x0 + x1) / 2) / hw)
        F[rows] = np.clip(side, 0, 1)
    return M, F


def _fit_all(hyps: list[_Box], a, b, h, chunk: int = 2000) -> tuple[list[_Box], np.ndarray]:
    """Least-squares eave and rise for every hypothesis at once (in chunks); the plausible ones and their heights
    (-inf outside their box)."""
    if len(hyps) > chunk:
        parts = [_fit_all(hyps[i:i + chunk], a, b, h, chunk) for i in range(0, len(hyps), chunk)]
        kept = [w for p in parts for w in p[0]]
        return kept, (np.vstack([p[1] for p in parts if len(p[0])]) if kept else np.empty((0, len(h))))
    M, F = _masks_and_heights(hyps, a, b)
    F = F * M
    n = M.sum(1).astype(float)
    S1, S2 = F.sum(1), (F * F).sum(1)
    Sh, Sfh = (M * h).sum(1), (F * h).sum(1)
    det = n * S2 - S1 ** 2
    ok = det > 1e-9
    rise = np.where(ok, (n * Sfh - S1 * Sh) / np.where(ok, det, 1.0), 0.0)
    eave = (Sh - rise * S1) / np.maximum(n, 1)
    out, Z = [], []
    for k, w in enumerate(hyps):
        if n[k] < 6:
            continue
        if w.shape == "flat":
            w = replace(w, eave=float(np.median(h[M[k]])), rise=0.0)
        else:
            w = replace(w, eave=float(eave[k]), rise=float(rise[k]))
        if not w.plausible():
            continue
        out.append(w)
        Z.append(np.where(M[k], w.eave + w.rise * F[k], -np.inf))
    return out, np.array(Z) if Z else np.empty((0, len(h)))


def _refit_one(w: _Box, a, b, h, where) -> _Box:
    if where.sum() < 6:
        return w
    if w.shape == "flat":
        return replace(w, eave=float(max(np.median(h[where]), LOW_M)))
    _, eave, rise = roofs._trimmed_fit(w.f(a[where], b[where]), h[where])
    nw = replace(w, eave=eave, rise=rise)
    return nw if nw.plausible() else w


def _refit(boxes: list[_Box], a, b, h) -> list[_Box]:
    """Each wing's heights again, from where it is the highest (twice: the envelope moves). The base (boxes[0], flat
    under everything) stays at or below the eaves of the pitched wings: above them it would slice the foot off every
    slope; a flat roof higher than an eave is a wing of its own."""
    for _ in range(2):
        zs = np.array([_box_z(w, a, b) for w in boxes])
        top = zs.argmax(0)
        boxes = [_refit_one(w, a, b, h, (top == k) & np.isfinite(zs[k])) for k, w in enumerate(boxes)]
        boxes[0] = _under_eaves(boxes[0], boxes[1:])
    return boxes


def _under_eaves(base: _Box, others: list[_Box]) -> _Box:
    eaves = [w.eave for w in others if w.shape != "flat"]
    return replace(base, eave=max(min(base.eave, *eaves), LOW_M)) if eaves else base


def _covers(F: roofs.Frame, poly: Polygon, boxes) -> bool:
    rects = []
    for w in boxes:
        xs, ys = F.from_ab(np.array([w.a0, w.a1, w.a1, w.a0]), np.array([w.b0, w.b0, w.b1, w.b1]))
        rects.append(Polygon(np.column_stack([xs, ys])))
    return poly.difference(shapely.union_all(rects)).area < 0.05


def _split(w: _Box) -> list[_Box]:
    """Gables side by side as single gables, meeting exactly in their valleys."""
    if w.n == 1:
        return [w]
    if w.along == "a":
        cuts = [w.b0 + (w.b1 - w.b0) * i / w.n for i in range(w.n)] + [w.b1]
        return [replace(w, b0=cuts[i], b1=cuts[i + 1], n=1) for i in range(w.n)]
    cuts = [w.a0 + (w.a1 - w.a0) * i / w.n for i in range(w.n)] + [w.a1]
    return [replace(w, a0=cuts[i], a1=cuts[i + 1], n=1) for i in range(w.n)]


def _to_wing(F: roofs.Frame, w: _Box) -> roofs.Wing:
    cx, cy = F.from_ab((w.a0 + w.a1) / 2, (w.b0 + w.b1) / 2)
    ha, hb = (w.a1 - w.a0) / 2, (w.b1 - w.b0) / 2
    frame = roofs.Frame(float(cx), float(cy), F.ux, F.uy, ha, hb)
    if w.shape == "flat":
        return roofs.Wing(frame, "flat", w.eave, 0.0)
    if w.shape == "gabled":
        return roofs.Wing(frame, "gabled" if w.along == "a" else "gabled_x", w.eave, w.rise)
    if w.shape in ("hipped", "spire"):  # roofs keeps hipped frames long along a; a spire is drawn as a steep hip
        return roofs.Wing(frame if w.along == "a" else frame.turned(), "hipped", w.eave, w.rise)
    if w.along == "a":  # lean-to high along an a edge: "shed" is high at +b
        return roofs.Wing(frame if w.high == w.b1 else frame.flipped(), "shed", w.eave, w.rise)
    return roofs.Wing(frame if w.high == w.a1 else frame.flipped(), "shed_x", w.eave, w.rise)


def _penalty(w: _Box, lam: float) -> float:
    return SHED_PENALTY * lam if w.shape == "shed" else lam


def _overlap(p: _Box, q: _Box) -> float:
    return max(0.0, min(p.a1, q.a1) - max(p.a0, q.a0)) * max(0.0, min(p.b1, q.b1) - max(p.b0, q.b0))


def _alike(p: _Box, q: _Box) -> bool:
    """The same shape over nearly the same box (intersection over union above SAME_IOU). A spire is a hip (#53): below
    the hip's limits the two are the same roof."""
    side = lambda w: w.shape == "shed" and w.high == (w.b1 if w.along == "a" else w.a1)  # a lean-to's high side
    kind = lambda w: "hipped" if w.shape == "spire" else w.shape  # noqa: E731
    if (kind(p), p.along, p.n, side(p)) != (kind(q), q.along, q.n, side(q)):
        return False
    o = _overlap(p, q)
    return o / ((p.a1 - p.a0) * (p.b1 - p.b0) + (q.a1 - q.a0) * (q.b1 - q.b0) - o) > SAME_IOU


def _compatible(p: _Box, q: _Box) -> bool:
    """A lean-to over part of a pitched wing must sit below its eaves (an extension's roof); one higher is the
    other half of an off-centre gable, which the LIDAR fit only half-explains. Two lean-tos back to back (high edges
    on one line) must meet at their ridge: apart, they draw a step along it."""
    for shed, other in ((p, q), (q, p)):
        if shed.shape == "shed" and other.shape in ("gabled", "hipped", "spire"):
            area = (shed.a1 - shed.a0) * (shed.b1 - shed.b0)
            if _overlap(shed, other) > 0.1 * area and shed.eave > other.eave + 0.3:
                return False
    if p.shape == q.shape == "shed" and p.along == q.along and abs(p.high - q.high) < 0.6:
        lo_p, hi_p, lo_q, hi_q = ((p.a0, p.a1, q.a0, q.a1) if p.along == "a" else (p.b0, p.b1, q.b0, q.b1))
        if min(hi_p, hi_q) - max(lo_p, lo_q) > 0 and abs((p.eave + p.rise) - (q.eave + q.rise)) > 0.3:
            return False
    return True


def _all_compatible(boxes: list[_Box]) -> bool:
    return all(_compatible(p, q) for i, p in enumerate(boxes) for q in boxes[i + 1:])


def _search(hyps: list[_Box], Z: np.ndarray, h: np.ndarray, base: _Box, lam: float) -> list[tuple[int, ...]]:
    """Beam search over sets of wings on top of the base: the BEAM best sets at each size (error of the envelope
    plus a penalty per wing); returns the FINALISTS best sets seen at any size."""
    pen = np.array([_penalty(w, lam) for w in hyps])
    beam = [(_cost(np.full(len(h), base.eave), h), (), np.full(len(h), base.eave))]
    seen = {(): beam[0][0]}
    for _ in range(MAX_WINGS - 1):
        grown = []
        for score, picked, cur_z in beam:
            costs = np.minimum((np.maximum(cur_z[None, :], Z) - h[None, :]) ** 2, CLIP_M ** 2).sum(1) + pen
            spent = sum(pen[k] for k in picked)
            taken = []
            for k in np.argsort(costs)[:BEAM * 40]:
                if len(taken) == BEAM:
                    break
                if not all(_compatible(hyps[k], hyps[j]) for j in picked):
                    continue
                if any(_alike(hyps[k], hyps[j]) for j in taken):
                    continue  # a near copy of a better choice here: keep the beam's choices apart
                taken.append(int(k))
                key = tuple(sorted(picked + (int(k),)))
                sc = float(costs[k] + spent)
                if key in seen or sc >= score:  # a wing must pay for itself
                    continue
                seen[key] = sc
                grown.append((sc, key, np.maximum(cur_z, Z[k])))
        if not grown:
            break
        beam = sorted(grown, key=lambda t: t[0])[:BEAM]
    return [k for k, _ in sorted(seen.items(), key=lambda t: t[1])[:FINALISTS]]


def _improve(picked: tuple[int, ...], hyps: list[_Box], Z: np.ndarray, h: np.ndarray, base: _Box,
             lam: float) -> tuple[int, ...]:
    """A set the beam found, improved a wing at a time: swap one of its wings for another hypothesis, or add one,
    while that lowers its score (the beam's: the envelope's error plus the penalties). The beam keeps only the best
    few sets at each size and no two near copies of one wing, so it can miss a set two wings from its own: the hip of
    a block and the lean-to beside it, neither the best start alone (#61: new-town 424502977, where a lean-to over
    the whole length won and hid the hip)."""
    pen = np.array([_penalty(w, lam) for w in hyps])
    flat = np.full(len(h), base.eave)

    def score(ks):
        z = np.maximum(flat, Z[list(ks)].max(0)) if ks else flat
        return float(np.minimum((z - h) ** 2, CLIP_M ** 2).sum() + pen[list(ks)].sum())

    cur, best = list(picked), score(picked)
    for _ in range(MAX_WINGS):
        found = None
        for i in range(len(cur) + 1):  # swap wing i, or (i == len) add one
            if i == len(cur) and len(cur) >= MAX_WINGS - 1:
                continue
            rest = cur[:i] + cur[i + 1:]
            z = np.maximum(flat, Z[rest].max(0)) if rest else flat
            costs = np.minimum((np.maximum(z[None, :], Z) - h[None, :]) ** 2, CLIP_M ** 2).sum(1) + pen
            costs += pen[rest].sum()
            for k in np.argsort(costs)[:BEAM * 40]:
                if costs[k] >= best - 1e-6 or (found is not None and costs[k] >= found[0]):
                    break
                if int(k) in rest or not all(_compatible(hyps[k], hyps[j]) for j in rest):
                    continue
                found = (float(costs[k]), rest + [int(k)])
                break
        if found is None:
            break
        best, cur = found
    return tuple(sorted(cur))


def ledges(ws, poly: Polygon) -> list[tuple[int, float]]:
    """A roof's ledges (D50): pitched wing ends whose median gap to the outline, over five rays along the end, is
    within LEDGE_M, with no other pitched wing just past the end, so the flat base shows there as a step. They lie in
    the rim the fit never samples, so its error does not see them. (pitched wing index, gap in m); `ws`: roofs.Wing."""
    out = []
    pitched = [k for k in ws if k.shape != "flat"]
    for i, k in enumerate(pitched):
        f = k.frame
        u, v, c = np.array([f.ux, f.uy]), np.array([-f.uy, f.ux]), np.array([f.cx, f.cy])
        for d, half, along_half in ((u, f.hl, f.hw), (-u, f.hl, f.hw), (v, f.hw, f.hl), (-v, f.hw, f.hl)):
            perp = v if abs(d @ u) > 0.5 else u
            gaps = []
            for s in np.linspace(-0.8, 0.8, 5) * along_half:
                p0 = c + d * half + perp * s
                if not poly.contains(Point(*(p0 - d * 0.1))):
                    continue
                hit = LineString([p0, p0 + d * 4.0]).intersection(poly.exterior)
                if hit.is_empty:
                    gaps.append(4.0)
                    continue
                g = min(Point(*p0).distance(q) for q in getattr(hit, "geoms", [hit]))
                q = p0 + d * min(0.2, g / 2)  # covered by another pitched wing just past the end?
                covered = any(abs((q[0] - o.frame.cx) * o.frame.ux + (q[1] - o.frame.cy) * o.frame.uy)
                              <= o.frame.hl + 1e-3
                              and abs(-(q[0] - o.frame.cx) * o.frame.uy + (q[1] - o.frame.cy) * o.frame.ux)
                              <= o.frame.hw + 1e-3 for j, o in enumerate(pitched) if j != i)
                gaps.append(None if covered else g)
            gs = [g for g in gaps if g is not None]
            if len(gs) >= 3 and LEDGE_M[0] < np.median(gs) < LEDGE_M[1]:
                out.append((i, round(float(np.median(gs)), 2)))
    return out


def _wall_ledge(boxes: list[_Box], frame: roofs.Frame, poly: Polygon) -> bool:
    """#55: whether a wing from a wall inside the footprint (`wall`, _wall_boxes) draws a ledge (D50, `ledges`). A
    ledge another wing draws is not the wall box's, so does not count against it."""
    if not any(w.wall for w in boxes):
        return False
    parts = [p for w in boxes for p in _split(w)]
    pitched = [p for p in parts if p.shape != "flat"]  # `ledges` numbers the pitched wings in this order
    return any(pitched[i].wall for i, _ in ledges([_to_wing(frame, p) for p in parts], poly))


def _hides(boxes: list[_Box]) -> bool:
    """#61: a wing whose box holds a higher pitched wing's box (95 % of it, within 0.5 m) stands HIDE_M above that
    wing's roof over more than HIDE_SHARE of it: a lean-to or a flat roof run on under a hip, its walls rising past
    the hip's eaves and hiding it from the street (new-town 424502977 under D50). A cross wing projecting past the
    other's box is not held by it (one inside it is, and counts: a higher gable inside a lower hip's box, new-town
    449581749); the base stays under every eave. Judged on the wings as drawn, a pair of gables as its two gables
    (_split), as roof_report's `hidden` judges them: the pair's whole box can hold a cross gable that neither of its
    gables holds (review of #61: new-town 456824134)."""
    boxes = [p for w in boxes for p in _split(w)]
    for hi in boxes:
        if hi.shape == "flat":
            continue
        ga, gb = np.meshgrid(np.linspace(hi.a0, hi.a1, 25), np.linspace(hi.b0, hi.b1, 25))
        ga, gb = ga.ravel(), gb.ravel()
        zh = hi.z(ga, gb)
        for lo in boxes:
            if lo is hi or lo.eave + lo.rise > hi.eave + hi.rise - HIDE_M:
                continue
            held = (ga >= lo.a0 - 0.5) & (ga <= lo.a1 + 0.5) & (gb >= lo.b0 - 0.5) & (gb <= lo.b1 + 0.5)
            if held.mean() >= 0.95 and ((lo.z(ga, gb) > zh + HIDE_M) & held).mean() > HIDE_SHARE:
                return True
    return False


def _step_end(boxes: list[_Box]) -> tuple[int, str, float] | None:
    """#70: a lean-to reaching into a higher pitched wing's box (a ridge HIDE_M higher) from outside it, its end
    STEP_IN_M or more inside, standing there more than HIDE_M above the roof drawn just past the end: a face on the
    other's roof (new-town 424502977 under D62: a lean-to run 1.2 m up a hip's end slope, 1.4 m above it at the eave).
    (the lean-to's index, its end "a0" | "a1" | "b0" | "b1", the other's eave line facing it), the tallest face first;
    None if there is none. Judged on the wings as drawn (_split), the envelope of all the others just past the end.
    Lean-tos only: a gable or a flat roof stopped part-way up another roof is as often what the LIDAR shows (a cross
    wing, a dormer, a flat-roofed block against a pitched one); ending them all moved 103 roofs, 29 of them worse."""
    parts = [(i, p) for i, w in enumerate(boxes) for p in _split(w)]
    worst = None
    for i, lo in parts:
        if i == 0 or lo.shape != "shed":
            continue  # the base (flat under everything) ends on the outline
        for j, hi in parts:
            if j == i or hi.shape == "flat" or hi.eave + hi.rise < lo.eave + lo.rise + HIDE_M:
                continue
            for key in ("a0", "a1", "b0", "b1"):
                ax, sgn = key[0], 1 if key[1] == "1" else -1
                v, far = getattr(lo, key), getattr(lo, ax + ("0" if sgn == 1 else "1"))
                h0, h1 = getattr(hi, ax + "0"), getattr(hi, ax + "1")
                edge = h0 if sgn == 1 else h1  # the other's eave line facing the lean-to
                if not h0 + STEP_IN_M < v < h1 - STEP_IN_M or (far - edge) * sgn > -1e-6:
                    continue  # not well inside the other's box, or not reaching it from outside
                o0, o1 = ("b0", "b1") if ax == "a" else ("a0", "a1")
                s0, s1 = max(getattr(lo, o0), getattr(hi, o0) + STEP_IN_M), min(getattr(lo, o1), getattr(hi, o1) - STEP_IN_M)
                if s1 <= s0:
                    continue
                t = np.linspace(s0, s1, 9)
                at_in, at_out = np.full(9, v - sgn * 0.02), np.full(9, v + sgn * 0.02)
                p_in, p_out = ((at_in, t), (at_out, t)) if ax == "a" else ((t, at_in), (t, at_out))
                env = np.full(9, -np.inf)
                for _, o in parts:
                    if o is not lo:
                        env = np.where(o.inside(*p_out), np.maximum(env, o.z(*p_out)), env)
                face = float((lo.z(*p_in) - env).max())
                if face > HIDE_M and (worst is None or face > worst[0]):
                    worst = (face, i, key, float(edge))
    return None if worst is None else worst[1:]


def _off_slopes(boxes: list[_Box], a, b, h) -> list[_Box] | None:
    """#70: each lean-to whose end stands on a higher pitched wing's roof (_step_end) ends at that wing's eave line
    instead, and the wings are refitted; None if one would then be narrower than a wing. The lean-to beside a hip stops
    where the hip begins: a wall from the hip's eave up to the lean-to, not a slab on the hip's end slope."""
    for _ in range(MAX_WINGS):
        end = _step_end(boxes)
        if end is None:
            return boxes
        i, key, v = end
        w = boxes[i]
        nw = replace(w, **{key: v})
        if key[0] != w.along and w.high == getattr(w, key):
            nw = replace(nw, high=v)  # its high edge moves with the end
        if nw.a1 - nw.a0 < MIN_WING_M - 1e-6 or nw.b1 - nw.b0 < MIN_WING_M - 1e-6:
            return None
        boxes = _refit(boxes[:i] + [nw] + boxes[i + 1:], a, b, h)
    return None


def _refine(boxes: list[_Box], a, b, h, whole, frame, poly, total) -> list[_Box]:
    """Refit, slide ridge ends along their ridges (refitting after), and drop wings the others make redundant."""
    A0, A1, B0, B1 = whole
    boxes = _refit(boxes, a, b, h)
    cur = total(boxes)
    for _ in range(2):
        for i in range(1, len(boxes)):
            w = boxes[i]
            if w.along is None or w.shape == "spire":
                continue  # a flat roof has no ridge; a spire stays on its tower
            keys, lims = (("a0", "a1"), (A0, A1)) if w.along == "a" else (("b0", "b1"), (B0, B1))
            for end in (0, 1):
                v0, other = getattr(w, keys[end]), getattr(w, keys[1 - end])
                for v in np.arange(lims[end], other, SLIDE_M if end == 0 else -SLIDE_M):
                    nw = replace(w, **{keys[end]: float(v)})
                    if abs(v - other) < MIN_WING_M or abs(v - v0) < 1e-6 or _sliver(v, lims[end]):
                        continue
                    if nw.shape == "hipped" and (nw.a1 - nw.a0 < nw.b1 - nw.b0) == (nw.along == "a"):
                        continue  # hips stay on the short ends
                    trial = boxes[:i] + [nw] + boxes[i + 1:]
                    t = total(trial)
                    if t < cur - 1e-6:
                        boxes, cur, w = trial, t, nw
        boxes = _refit(boxes, a, b, h)
        cur = total(boxes)
    changed = True
    while changed and len(boxes) > 1:
        changed = False
        for i in range(len(boxes) - 1, -1, -1):
            trial = boxes[:i] + boxes[i + 1:]
            if not np.isfinite(_envelope(trial, a, b)).all() or not _covers(frame, poly, trial):
                continue
            t = total(trial)
            if t <= cur:
                boxes, cur, changed = trial, t, True
                break
    return boxes


def _without_clashes(boxes: list[_Box], a, b, h, frame, poly, total) -> list[_Box] | None:
    """Refitting can move a lean-to above its neighbour's eaves, or apart from its partner's ridge: drop such
    lean-tos (the one whose loss costs least first) and refit, while the rest still cover the footprint."""
    while not _all_compatible(boxes):
        clash = {i for i, p in enumerate(boxes) for j, q in enumerate(boxes) if i != j and not _compatible(p, q)
                 and p.shape == "shed"}
        trials = []
        for i in clash:
            trial = _refit(boxes[:i] + boxes[i + 1:], a, b, h)
            if np.isfinite(_envelope(trial, a, b)).all() and _covers(frame, poly, trial):
                trials.append((total(trial), trial))
        if not trials:
            return None
        boxes = min(trials, key=lambda t: t[0])[1]
    return boxes


def fit(way: Way, dtm: Terrain, dsm: Terrain, frame: roofs.Frame,
        offset: tuple[float, float], ridge: tuple[str, roofs.Ridge] | None = None) -> list[roofs.Wing] | None:
    global _ZCACHE
    _ZCACHE = {}
    try:
        return _fit(way, dtm, dsm, frame, offset, ridge)
    finally:
        _ZCACHE = None


def _fit(way: Way, dtm: Terrain, dsm: Terrain, frame: roofs.Frame,
         offset: tuple[float, float], ridge: tuple[str, roofs.Ridge] | None = None) -> list[roofs.Wing] | None:
    """The roof as several wings (BNG frames, heights above the median ground), or None if no set of wings fits
    the LIDAR clearly better than the best single roof. ridge: (axis it runs along, roofs.Ridge in `frame`) when
    the single roof is a gable with its ridge off the middle (#31), which the wings must then beat."""
    poly = way.polygon()
    dx, dy = offset
    pts = footprint_samples(way, inset=roofs.FIT_INSET_M)
    if len(pts) < 24:
        pts = footprint_samples(way, inset=0.5)
    if len(pts) < 12:
        return None
    if len(pts) > MAX_SAMPLES:
        pts = pts[:: int(math.ceil(len(pts) / MAX_SAMPLES))]
    h = dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy) - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
    # Ground inside the outline is not roof (an outline drawn bigger than the house, a yard): as for one roof, it
    # does not vote. Fitting it as a 2 m roof invented wings round houses whose outline overruns them.
    roof = h > roofs.ROOF_SAMPLE_MIN_M
    if roof.sum() < 12:
        return None
    pts, h = pts[roof], np.maximum(h[roof], LOW_M)
    a, b = frame.to_ab(pts[:, 0], pts[:, 1])
    ring = shapely.segmentize(poly.boundary, 0.1)
    ring_ab = frame.to_ab(*shapely.get_coordinates(ring).T)
    whole = (float(ring_ab[0].min()), float(ring_ab[0].max()), float(ring_ab[1].min()), float(ring_ab[1].max()))

    corners = np.vstack([np.asarray(r.coords) for r in (poly.exterior, *poly.interiors)])
    full, projecting, narrow = _boxes(ring_ab, whole, frame.to_ab(corners[:, 0], corners[:, 1]))
    candidates = [w for bx in full for w in _shapes(*bx)]
    candidates += [w for bx, across, stop in projecting for w in _projecting_shapes(*bx, across, stop)]
    if way.tags.get("building") in WORSHIP or way.tags.get("amenity") == "place_of_worship":  # a tower's spire
        towers = {bx for bx in [*full, *(bx for bx, _, _ in projecting)] if _spire_box(*bx)}
        candidates += [_Box(*bx, "a" if bx[1] - bx[0] >= bx[3] - bx[2] else "b", "spire", 0.0, 0.0, 1.0)
                       for bx in sorted(towers)]

    # the LIDAR above the ground (read where the samples are: the building's own offset), and the footprint, on a grid
    # WALL_STEP_M apart in the building's frame, read at the nearest point: the ridge lines are read thousands of times
    ga = np.arange(whole[0] - 1.0, whole[1] + 1.0 + WALL_STEP_M, WALL_STEP_M)
    gb = np.arange(whole[2] - 1.0, whole[3] + 1.0 + WALL_STEP_M, WALL_STEP_M)
    gx, gy = frame.from_ab(*np.meshgrid(ga, gb))
    grids = dsm.sample(gx + dx, gy + dy) - dtm.sample(gx + dx, gy + dy), shapely.contains_xy(poly, gx, gy)

    def on_grid(k):
        def read(a_, b_):
            i = np.clip(np.rint((np.asarray(b_) - gb[0]) / WALL_STEP_M).astype(int), 0, len(gb) - 1)
            j = np.clip(np.rint((np.asarray(a_) - ga[0]) / WALL_STEP_M).astype(int), 0, len(ga) - 1)
            return grids[k][i, j]
        return read

    known = {(w.a0, w.a1, w.b0, w.b1, w.along, w.shape, w.n) for w in candidates}
    exact = lambda a_, b_: shapely.contains_xy(poly, *frame.from_ab(a_, b_))  # noqa: E731
    ends = [w for w in _wall_boxes(narrow, on_grid(0), on_grid(1), exact)
            if (w.a0, w.a1, w.b0, w.b1, w.along, w.shape, w.n) not in known]
    if not candidates:
        return None  # narrower than a wing
    hyps, Z = _fit_all(candidates, a, b, h)
    extra = np.zeros(len(hyps), bool)  # wings from a wall inside the footprint: searched as extra options
    if ends:
        ends, Z_ends = _fit_all(ends, a, b, h)
        if ends:
            extra = np.r_[extra, np.ones(len(ends), bool)]
            hyps, Z = hyps + ends, np.vstack([Z, Z_ends]) if len(Z) else Z_ends
    singles = [_refit_one(w, a, b, h, np.ones(len(h), bool)) for w in hyps  # one roof as fit_roof can draw it
               if (w.a0, w.a1, w.b0, w.b1) == tuple(round(x, 4) for x in whole) and w.n == 1 and w.shape != "spire"]
    if not singles:
        return None
    single = min(_cost(w.z(a, b), h) for w in singles)
    lam = min(max(PENALTY * single, PENALTY_MIN_M2), PENALTY_MAX_M2)
    A0, A1, B0, B1 = whole
    if ridge is not None:  # the single roof is a gable with its ridge off the middle, slopes free (#31)
        single = min(single, _cost(ridge[1].z(b if ridge[0] == "a" else a), h))

    base = _Box(A0, A1, B0, B1, None, "flat", 0.0, float(max(np.percentile(h, 10), LOW_M)), 0.0)
    total = lambda bs: _cost(_envelope(bs, a, b), h) + sum(_penalty(w, lam) for w in bs[1:])
    # A wing that does not pay for itself over the base alone is left out of the search (it is the flat base's job)
    alone = np.minimum((np.maximum(Z, base.eave) - h[None, :]) ** 2, CLIP_M ** 2).sum(1)
    useful = alone + np.array([_penalty(w, lam) for w in hyps]) < _cost(np.full(len(h), base.eave), h)
    hyps, Z, extra = [w for w, u in zip(hyps, useful) if u], Z[useful], extra[useful]
    # The search without the wall boxes, then with them: a beam is not monotone (new boxes can crowd out the
    # sets that would have won), so they only ever add finalists: no building's chosen set costs more for them.
    old = np.flatnonzero(~extra)
    finalists = [tuple(sorted(int(old[k]) for k in s)) for s in _search([hyps[i] for i in old], Z[old], h, base, lam)]
    if extra.any():
        finalists += [s for s in _search(hyps, Z, h, base, lam) if extra[list(s)].any()]
    best = None

    def consider(picked, best, hide_ok=True):
        boxes = _refine([base] + [hyps[k] for k in picked], a, b, h, whole, frame, poly, total)
        boxes = _without_clashes(boxes, a, b, h, frame, poly, total)
        if boxes is None or sum(w.n for w in boxes) < 2:
            return best  # pruned to one roof: that is the single roof's job (and it pays no penalty, so would win)
        if _cost(_envelope(boxes, a, b), h) > ACCEPT * single:
            return best  # not clearly better than one roof
        if _wall_ledge(boxes, frame, poly):
            return best  # a wing from a wall inside the footprint draws a ledge: another set stands (#55)
        if not hide_ok and _hides(boxes):
            return best
        t = total(boxes)
        return (t, boxes) if best is None or t < best[0] else best

    for picked in finalists:
        best = consider(picked, best)
    if best is not None and _hides(best[1]):
        # A wing run on under a higher one hides it (#61): the beam may have missed the set two wings away that does
        # not. Each finalist improved a wing at a time, and the cheapest of those that hide nothing replaces it, if it
        # costs less. Only for such roofs: elsewhere a cheaper set is as often a flat box with a bump on it as a
        # better roof (new-town 454072521), so the search is not widened for every roof.
        for picked in sorted({s for f in finalists if (s := _improve(f, hyps, Z, h, base, lam)) not in finalists}):
            best = consider(picked, best, hide_ok=False)
    if best is None:
        return None
    boxes = best[1]
    if _step_end(boxes) is not None:
        # A lean-to's end stands on a higher wing's roof (#70): ended at that wing's eave line, if the wings still pass
        # every test a set must and fit the LIDAR nearly as well (the set is not searched again: nothing else moves).
        off = _off_slopes(boxes, a, b, h)
        if (off is not None and _all_compatible(off) and _covers(frame, poly, off)
                and _cost(_envelope(off, a, b), h) <= min(ACCEPT * single, (1 + STEP_COST) * _cost(_envelope(boxes, a, b), h))
                and not _wall_ledge(off, frame, poly) and not _hides(off)):
            boxes = off
    return [_to_wing(frame, p) for w in boxes for p in _split(w)]
