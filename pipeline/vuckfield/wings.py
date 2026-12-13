"""Complex roofs (#0008): a footprint that no single roof shape fits is fitted to the LIDAR as several wings.

A roof here is the upper envelope of simple roofs (`roofs.Wing`), each over a rectangle aligned with the
footprint's frame: where wings overlap the highest wins, so a cross gable meets the main roof in valleys, a lower
extension meets the taller wall above it, and an L or T plan gets a ridge down each arm. The fit is a cell
decomposition in the spirit of Kada & McKinley (2009, "3D building reconstruction from LiDAR based on a cell
decomposition approach"), chosen greedily against the LIDAR:

1. Hypotheses: every strip of the footprint between cut lines (1 m apart) along either axis of its frame, boxed
   tight to the footprint inside the strip, as each simple shape (gabled along or across, hipped, flat, a lean-to
   high on any side); narrow strips also from a side to a cut line inside (D30), and from a wall the LIDAR shows
   inside the footprint (a wing's end standing up from a lower roof) to a cut line, as a gable, a pair or a hip; a
   strip ending where the outline turns, short of its side by less than a wing, as a gable whose slope runs on to
   that side (#74). Each gets its eave and rise by least squares on the LIDAR inside its box.
2. Selection: from a flat roof at the lowest heights, add the hypothesis that most lowers the error of the
   envelope, while that pays a penalty per wing (PENALTY: no wing for edge blur or a chimney).
3. Refinement: refit each wing where it is the highest; slide its ridge ends along the ridge (a cross gable stops
   at the main ridge, a wing runs on to a gable end); drop wings the others cover.
4. Acceptance: the wings must cut the error of the best single roof (or of the gable with its ridge off the middle
   that roofs.fit_roof chose, #31), refitted on the same samples, by ACCEPT.
5. Run-ons: a gable or lean-to of the chosen set that ends short of the outline with the flat base showing past it (a
   ledge, D50) is run on to the outline at its own pitch where the LIDAR does not show the step (#79).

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
RUNON_LOW_M = 1.0        # a gable's slope run on past where the building turns (#74) ends no lower than this
RUNON_GAIN = 0.9         # and a set with one must fit with at most this share of the squared error of the set without
TURN_MIN_DEG = 30.0      # an outline turns at a corner whose walls meet this far from straight (not a party-wall point)
SPIRE_MAX_M = 8.0        # a spire (#53): a pyramid on a tower at most this wide ...
SPIRE_ASPECT = 1.3       # ... and about square ...
SPIRE_RISE_M = 25.0      # ... rising at most this ...
SPIRE_PITCH = math.tan(math.radians(80))  # ... at most this steep; offered on places of worship only
WORSHIP = {"church", "chapel", "cathedral"}  # building=* (or amenity=place_of_worship) that may carry a spire
TOWER_RISE_M = 1.5       # a tower inside the footprint (D41.3): the LIDAR stands this far over the roof chosen without
TOWER_MIN_SAMPLES = 6    # ... towers, at this many samples at least, and a tower's box holds this many of them


@dataclass(frozen=True)
class _Box:
    """A wing in the building frame: box [a0, a1] x [b0, b1]; ridge (or a lean-to's high edge) along `along`."""
    a0: float
    a1: float
    b0: float
    b1: float
    along: str | None   # "a" | "b" | None (flat)
    shape: str          # flat | gabled | hipped | shed | spire (a hip on a tower, steeper and taller: #53) | runon (a
                        # gable over a strip, one slope run on past its eave to the box's edge, #74: _runon_boxes)
    high: float         # shed: the coordinate (across) of its high edge; runon: of its ridge
    eave: float
    rise: float
    n: int = 1          # gabled: this many equal gables side by side across the box (a double-pile or M roof)
    wall: bool = False  # it starts at a wall inside the footprint (_wall_boxes), and must draw no ledge (#55)
    turn: bool = False  # a run-on gable, or a lean-to drawn of one (_split): it must draw no ledge (#74)
    tower: bool = False  # a tower inside the footprint (_tower_boxes): it must stand up through the roof (#41)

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
        if self.shape == "runon":  # its strip's half-width from the ridge to the near edge; past it, below its eave
            return 1 - np.abs(y - self.high) / min(self.high - y0, y1 - self.high)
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
        if self.shape == "runon":
            lo, hi = (self.b0, self.b1) if self.along == "a" else (self.a0, self.a1)
            return min(self.high - lo, hi - self.high)
        if self.shape in ("hipped", "spire"):
            return min(self.a1 - self.a0, self.b1 - self.b0) / 2
        return across / 2 / self.n

    def plausible(self) -> bool:
        if self.eave < LOW_M - 1e-6 or self.eave > roofs.EAVE_RANGE_M[1]:
            return False
        if self.shape == "flat":
            return True
        if self.shape == "runon":  # a gable over its strip, whose slope run on ends at least RUNON_LOW_M up
            lo, hi = (self.b0, self.b1) if self.along == "a" else (self.a0, self.a1)
            foot = self.eave + self.rise * (1 - max(self.high - lo, hi - self.high) / self.run)
            return (roofs.MIN_PITCHED_RISE_M <= self.rise <= roofs.RISE_RANGE_M[1]
                    and self.rise <= MAX_PITCH * self.run and foot >= RUNON_LOW_M)
        if self.shape == "shed":  # a lean-to is an extension's roof, not a second storey
            return roofs.MIN_PITCHED_RISE_M <= self.rise <= SHED_MAX_RISE_M and self.rise <= self.run
        if self.shape == "spire":
            return _spire_box(self.a0, self.a1, self.b0, self.b1) and (
                roofs.MIN_PITCHED_RISE_M <= self.rise <= SPIRE_RISE_M and self.rise <= SPIRE_PITCH * self.run)
        return roofs.MIN_PITCHED_RISE_M <= self.rise <= roofs.RISE_RANGE_M[1] and self.rise <= MAX_PITCH * self.run


_BOX_FIELDS = frozenset(_Box.__dataclass_fields__)


def _with(w: _Box, **fields) -> _Box:
    """dataclasses.replace(w, **fields), cheaper: a build makes millions of these (#124). The same fields, so an
    equal box with the same hash; _Box has no __post_init__ for replace() to run. A name that is no field is a
    TypeError, as replace() says."""
    if not _BOX_FIELDS.issuperset(fields):
        raise TypeError(f"_Box has no field {sorted(set(fields) - _BOX_FIELDS)}")
    nw = object.__new__(_Box)
    nw.__dict__.update(w.__dict__)
    nw.__dict__.update(fields)
    return nw


def _spire_box(a0: float, a1: float, b0: float, b1: float) -> bool:
    """A box a spire may stand on (#53): a tower, at most SPIRE_MAX_M wide and about square."""
    lo, hi = sorted((a1 - a0, b1 - b0))
    return hi <= SPIRE_MAX_M + 1e-6 and hi <= SPIRE_ASPECT * lo


def _cost(z, h) -> float:
    return float(np.sum(np.minimum((z - h) ** 2, CLIP_M ** 2)))


def _costs(z: np.ndarray, Z: np.ndarray, h: np.ndarray, buf: np.ndarray) -> np.ndarray:
    """The error of the envelope `z` raised by each hypothesis (a row of Z), for every row at once:
    `np.minimum((np.maximum(z[None, :], Z) - h[None, :]) ** 2, CLIP_M ** 2).sum(1)`, worked in `buf` (Z's shape)
    instead of four temporaries as large. The same operations in the same order, so the same bits; the search spent
    a third of the roof fit on those temporaries (#124). `buf` must be like Z: out= would cast into a narrower one
    without a word."""
    if buf.dtype != Z.dtype or buf.shape != Z.shape:
        raise ValueError(f"buffer {buf.dtype} {buf.shape} for Z {Z.dtype} {Z.shape}")
    np.maximum(z[None, :], Z, out=buf)
    np.subtract(buf, h[None, :], out=buf)
    np.square(buf, out=buf)
    np.minimum(buf, CLIP_M ** 2, out=buf)
    return buf.sum(1)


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


def _boxes(ring_ab: np.ndarray, whole, corners_ab,
           turns_ab=None) -> tuple[list[tuple], list[tuple], list[tuple], list[tuple]]:
    """Every strip between cut lines along a and along b, ending at its cut lines and tight across to the footprint
    inside it (its outline sampled every 0.1 m); and, as projecting wings, each such strip from one side of the
    footprint to a cut line inside it (a front gable that stops at the main ridge, a rear extension), with the side
    it projects to: (box, axis across, the cut it stops at). Also the narrow strips themselves, for wings ending at
    a wall inside the footprint (_wall_boxes): (axis, t0, t1, c0, c1, the cut lines across). And the strips refused
    only for leaving a strip under a wing wide (`_sliver`) where the outline turns (the cut line of a corner in
    `turns_ab`, _turning), as wings may still cover it (#74, _runon_boxes): (box, axis, the footprint's sides past
    such ends)."""
    A0, A1, B0, B1 = whole
    ra, rb = ring_ab
    out, projecting, narrow, turns = set(), set(), set(), set()
    turns_ab = (np.empty(0), np.empty(0)) if turns_ab is None else turns_ab
    corner = lambda axis, v: bool(np.any(np.abs(turns_ab[0 if axis == "a" else 1] - v) < 1e-3))  # noqa: E731 (rounded)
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
                thin = [(s, e) for s, e in ((s0, lo), (s1, hi)) if _sliver(s, e)]
                if thin and not all(corner(axis, s) for s, _ in thin):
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
                if thin:  # it ends where the building turns: only as a run-on gable (#74)
                    turns.add((tuple(round(float(x), 4) for x in bx), axis, tuple(round(float(e), 4) for _, e in thin)))
                    continue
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
    return (sorted(out), sorted(projecting), [(*s, all_cuts["b" if s[0] == "a" else "a"]) for s in sorted(narrow)],
            sorted(x for x in turns if x[0] not in out))


def _turning(poly: Polygon) -> np.ndarray:
    """The outline's corners where it turns (TURN_MIN_DEG or more), not the points along a straight or slightly bent
    wall (a party wall's ends, a slanted front): (n, 2)."""
    out = []
    for ring in (poly.exterior, *poly.interiors):
        p = np.asarray(ring.coords)[:-1]
        p = p[np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1) > 1e-9]  # a repeated vertex would hide its corner
        d_in, d_out = p - np.roll(p, 1, axis=0), np.roll(p, -1, axis=0) - p
        cross, dot = d_in[:, 0] * d_out[:, 1] - d_in[:, 1] * d_out[:, 0], (d_in * d_out).sum(1)
        turn = np.degrees(np.abs(np.arctan2(cross, dot)))
        out.append(p[turn >= TURN_MIN_DEG])
    return np.vstack(out) if out else np.empty((0, 2))


def _runon_boxes(turns: list[tuple]) -> list[_Box]:
    """#74: for each strip ending where the outline turns, less than a wing short of the footprint's side (_boxes),
    the gable across it (its ridge along the cut lines, in the strip's middle) whose slope runs on at its pitch to
    that side: a catslide over the strip the turn leaves, which no wing of its own could fill (ringles-cross
    874824086's garages; 7 Harlands Mews' main roof, its north slope run on beside the cross wing). Searched only as
    extra options, and must draw no ledge (_wall_ledge)."""
    out = []
    for (a0, a1, b0, b1), axis, sides in turns:
        s0, s1 = (a0, a1) if axis == "a" else (b0, b1)
        lo, hi = min(s0, *sides), max(s1, *sides)
        box = (lo, hi, b0, b1) if axis == "a" else (a0, a1, lo, hi)
        out.append(_Box(*box, "b" if axis == "a" else "a", "runon", (s0 + s1) / 2, 0.0, 1.0, turn=True))
    return out


def _tower_boxes(cuts_ab: tuple[np.ndarray, np.ndarray], a, b, h, top: float, contains,
                 spire: bool = False) -> list[_Box]:
    """D41.3: a tower standing up through the roof inside the footprint: The Oast House's roundel (town-centre
    462396005), its kiln 11 m up beside a 7.8 m ridge, once its outline is trimmed to the building, a 7.5 m-wide
    rectangle with the roundel in its middle. Every other box reaches the footprint's sides, or stops a wing's width
    short of them (_sliver), so a tower in the middle of a narrow roof was no hypothesis, and the roof was fitted as one
    gable. Offered only where the LIDAR stands TOWER_RISE_M above the top of the roof found without towers (`top`: the
    set of wings chosen, else the single roof) at TOWER_MIN_SAMPLES samples or more (any other roof is chosen as
    before): a hip, and a spire where one may stand (`spire`), on every box between the cut lines (`cuts_ab`) that a
    tower may be (_spire_box) which lies inside the footprint (`contains(a, b)`: its rim, 0.05 m in, every 0.5 m) and
    holds TOWER_MIN_SAMPLES of those samples. Searched after that roof is chosen (_fit); fitted, and in the set that
    replaces it, a tower's top stands TOWER_RISE_M above that roof's too. It may stand short of the outline, the roof
    round it showing (a ledge to `ledges`): a tower's sides are walls up from that roof, and the samples there say what
    it is (The Oast House's: lower than the gable beside the roundel)."""
    peak = h >= top + TOWER_RISE_M
    if np.count_nonzero(peak) < TOWER_MIN_SAMPLES:
        return []
    pa, pb = a[peak], b[peak]

    def spans(cuts):  # every pair of cut lines a tower's side apart
        return [(float(c0), float(c1)) for i, c0 in enumerate(cuts) for c1 in cuts[i + 1:]
                if MIN_WING_M - 1e-6 <= c1 - c0 <= SPIRE_MAX_M + 1e-6]

    def rim(a0, a1, b0, b1):
        sa = np.linspace(a0 + 0.05, a1 - 0.05, max(2, int(math.ceil((a1 - a0) / 0.5)) + 1))
        sb = np.linspace(b0 + 0.05, b1 - 0.05, max(2, int(math.ceil((b1 - b0) / 0.5)) + 1))
        return (np.r_[sa, sa, np.full(len(sb), sa[0]), np.full(len(sb), sa[-1])],
                np.r_[np.full(len(sa), sb[0]), np.full(len(sa), sb[-1]), sb, sb])

    out = []
    for a0, a1 in spans(cuts_ab[0]):
        in_a = (pa >= a0 - 1e-9) & (pa <= a1 + 1e-9)
        if np.count_nonzero(in_a) < TOWER_MIN_SAMPLES:
            continue
        for b0, b1 in spans(cuts_ab[1]):
            if not _spire_box(a0, a1, b0, b1):
                continue
            if np.count_nonzero(in_a & (pb >= b0 - 1e-9) & (pb <= b1 + 1e-9)) < TOWER_MIN_SAMPLES:
                continue
            if not np.all(contains(*rim(a0, a1, b0, b1))):
                continue
            box = tuple(round(x, 4) for x in (a0, a1, b0, b1))
            along = "a" if box[1] - box[0] >= box[3] - box[2] else "b"
            out += [_Box(*box, along, shape, 0.0, 0.0, 1.0, tower=True) for shape in (("hipped", "spire") if spire
                                                                                      else ("hipped",))]
    return out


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
    for rows in (np.flatnonzero(shape == "runon"), np.flatnonzero(shape == "shed"),
                 np.flatnonzero((shape == "gabled") & (n == 1)),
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
        if kind == "runon":
            high = col("high", rows)
            F[rows] = 1 - np.abs(y - high) / np.minimum(high - y0, y1 - high)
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
    out, keep = [], []
    for k, w in enumerate(hyps):
        if n[k] < 6:
            continue
        if w.shape == "flat":
            w = _with(w, eave=float(np.median(h[M[k]])), rise=0.0)
        else:
            w = _with(w, eave=float(eave[k]), rise=float(rise[k]))
        if not w.plausible():
            continue
        out.append(w)
        keep.append(k)
    if not out:
        return out, np.empty((0, len(h)))
    # each kept row's heights as w.eave + w.rise * F[k], all rows in one call (a row at a time cost 10 s a build)
    eaves, rises = np.array([w.eave for w in out])[:, None], np.array([w.rise for w in out])[:, None]
    return out, np.where(M[keep], eaves + rises * F[keep], -np.inf)


def _refit_one(w: _Box, a, b, h, where) -> _Box:
    if where.sum() < 6:
        return w
    if w.shape == "flat":
        return _with(w, eave=float(max(np.median(h[where]), LOW_M)))
    _, eave, rise = roofs._trimmed_fit(w.f(a[where], b[where]), h[where])
    nw = _with(w, eave=eave, rise=rise)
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
    """Gables side by side as single gables, meeting exactly in their valleys; a run-on gable as two lean-tos meeting
    exactly at its ridge, each from its own edge's height (the lean-tos keep `turn`)."""
    if w.shape == "runon":
        top, (lo, hi) = w.eave + w.rise, ((w.b0, w.b1) if w.along == "a" else (w.a0, w.a1))
        parts = []
        for y0, y1, edge in ((lo, w.high, lo), (w.high, hi, hi)):
            low = float(w.z(w.a0, edge) if w.along == "a" else w.z(edge, w.b0))
            box = dict(b0=y0, b1=y1) if w.along == "a" else dict(a0=y0, a1=y1)
            parts.append(replace(w, shape="shed", eave=low, rise=float(top - low), **box))
        return parts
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
        if shed.shape == "shed" and other.shape in ("gabled", "hipped", "spire", "runon"):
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
    buf = np.empty_like(Z)
    for _ in range(MAX_WINGS - 1):
        grown = []
        for score, picked, cur_z in beam:
            costs = _costs(cur_z, Z, h, buf) + pen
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
    buf = np.empty_like(Z)
    for _ in range(MAX_WINGS):
        found = None
        for i in range(len(cur) + 1):  # swap wing i, or (i == len) add one
            if i == len(cur) and len(cur) >= MAX_WINGS - 1:
                continue
            rest = cur[:i] + cur[i + 1:]
            z = np.maximum(flat, Z[rest].max(0)) if rest else flat
            costs = _costs(z, Z, h, buf) + pen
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


def ledges(ws, poly: Polygon, d50: bool = False) -> list[tuple[int, float]]:
    """A roof's ledges (D50): pitched wing sides short of the outline by a gap within LEDGE_M, with no other pitched
    wing just past them, so the flat base shows there as a step (`_ledge_sides`). They lie in the rim the fit never
    samples, so its error does not see them. (pitched wing index, gap in m: the median of the side's rays that read
    one); `ws`: roofs.Wing. d50: read as D50 did, for D63's refusal (_wall_ledge)."""
    return [(i, round(float(np.median(gaps)), 2)) for i, _, gaps in _ledge_sides(ws, poly, d50)]


def _ledge_sides(ws, poly: Polygon, d50: bool = False) -> list[tuple[int, np.ndarray, list[float]]]:
    """The sides `ledges` counts: (pitched wing index, the side's outward direction (BNG), the gaps its open rays read
    within LEDGE_M). Five rays go out from a side; one that starts outside the outline is not read. Each reads the gap
    to the outline: 0 from a point on it or past it (#79: a hair outside, it read 4 m), 4 if the outline is further. A
    ray is open unless another pitched wing lies just past the side (within 0.2 m, or half the gap); every ray is tested
    so (#79: one that read 0 or 4 m was not, and two covered 4 m rays with two at 0 made a 2 m ledge). Two or more open
    rays reading a gap within LEDGE_M make a ledge, whatever the others read (#79's review: the median of three or more
    open rays let a side leave the count when another wing came to cover one ray that read 4 m, its 0.7 m strip of base
    still showing over the other two: 3 Shepherds Way's west gable). `_run_on` reads sides only through this. d50:
    as D50 read them, for D63 (_wall_ledge): three or more open rays whose median lies within LEDGE_M (and the
    median's gaps); read so, D63's choices stay as they were (the count of two moved four roofs: The Highlands' front
    gables turned hips, town-centre 460094886 0.443 -> 0.496)."""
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
                if not poly.contains(Point(*p0)):
                    g = 0.0  # the end reaches the outline here (on it, or past it)
                else:
                    hit = LineString([p0, p0 + d * 4.0]).intersection(poly.exterior)
                    g = 4.0 if hit.is_empty else min(Point(*p0).distance(q) for q in getattr(hit, "geoms", [hit]))
                q = p0 + d * min(0.2, g / 2)  # covered by another pitched wing just past the end?
                covered = any(abs((q[0] - o.frame.cx) * o.frame.ux + (q[1] - o.frame.cy) * o.frame.uy)
                              <= o.frame.hl + 1e-3
                              and abs(-(q[0] - o.frame.cx) * o.frame.uy + (q[1] - o.frame.cy) * o.frame.ux)
                              <= o.frame.hw + 1e-3 for j, o in enumerate(pitched) if j != i)
                if not covered:
                    gaps.append(g)
            if d50:
                if len(gaps) >= 3 and LEDGE_M[0] < np.median(gaps) < LEDGE_M[1]:
                    out.append((i, d, gaps))
                continue
            inside = [g for g in gaps if LEDGE_M[0] < g < LEDGE_M[1]]
            if len(inside) >= 2:
                out.append((i, d, inside))
    return out


def _wall_ledge(boxes: list[_Box], frame: roofs.Frame, poly: Polygon) -> bool:
    """#55: whether a wing from a wall inside the footprint (`wall`, _wall_boxes) draws a ledge (D50, `ledges`). A
    ledge another wing draws is not the wall box's, so does not count against it. Read as D50 did (`ledges`' d50),
    so #79's count leaves D63's choices as they were."""
    if not any(w.wall or w.turn for w in boxes):
        return False
    parts = [p for w in boxes for p in _split(w)]
    pitched = [p for p in parts if p.shape != "flat"]  # `ledges` numbers the pitched wings in this order
    drawn = ledges([_to_wing(frame, p) for p in parts], poly, d50=True)
    return any(pitched[i].wall or pitched[i].turn for i, _ in drawn)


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
                    nw = _with(w, **{keys[end]: float(v)})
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
    turning = _turning(poly)
    full, projecting, narrow, turns = _boxes(ring_ab, whole, frame.to_ab(corners[:, 0], corners[:, 1]),
                                             frame.to_ab(turning[:, 0], turning[:, 1]))
    candidates = [w for bx in full for w in _shapes(*bx)]
    candidates += [w for bx, across, stop in projecting for w in _projecting_shapes(*bx, across, stop)]
    worship = way.tags.get("building") in WORSHIP or way.tags.get("amenity") == "place_of_worship"
    if worship:  # a tower's spire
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
    # extra options: 1, wings from a wall inside the footprint; 2, run-on gables; 3 (below), towers inside it
    extra = np.zeros(len(hyps), int)
    for kind, more in ((1, ends), (2, _runon_boxes(turns))):
        if more:
            more, Z_more = _fit_all(more, a, b, h)
            if more:
                extra = np.r_[extra, np.full(len(more), kind)]
                hyps, Z = hyps + more, np.vstack([Z, Z_more]) if len(Z) else Z_more
    singles = [_refit_one(w, a, b, h, np.ones(len(h), bool)) for w in hyps  # one roof as fit_roof can draw it
               if (w.a0, w.a1, w.b0, w.b1) == tuple(round(x, 4) for x in whole) and w.n == 1 and w.shape != "spire"
               and not w.turn]
    if not singles:
        return None
    costs = [_cost(w.z(a, b), h) for w in singles]
    single = min(costs)
    high = singles[costs.index(single)].eave + singles[costs.index(single)].rise  # the single roof's top (#41)
    lam = min(max(PENALTY * single, PENALTY_MIN_M2), PENALTY_MAX_M2)
    A0, A1, B0, B1 = whole
    if ridge is not None:  # the single roof is a gable with its ridge off the middle, slopes free (#31)
        off = _cost(ridge[1].z(b if ridge[0] == "a" else a), h)
        single, high = (off, ridge[1].top) if off < single else (single, high)

    base = _Box(A0, A1, B0, B1, None, "flat", 0.0, float(max(np.percentile(h, 10), LOW_M)), 0.0)
    total = lambda bs: _cost(_envelope(bs, a, b), h) + sum(_penalty(w, lam) for w in bs[1:])
    # A wing that does not pay for itself over the base alone is left out of the search (it is the flat base's job)
    flat_cost = _cost(np.full(len(h), base.eave), h)
    alone = np.minimum((np.maximum(Z, base.eave) - h[None, :]) ** 2, CLIP_M ** 2).sum(1)
    useful = alone + np.array([_penalty(w, lam) for w in hyps]) < flat_cost
    hyps, Z, extra = [w for w, u in zip(hyps, useful) if u], Z[useful], extra[useful]
    # The search without the extra options, then with each kind: a beam is not monotone (new boxes can crowd out the
    # sets that would have won), so they only ever add finalists: no building's chosen set costs more for them.
    old = np.flatnonzero(extra == 0)
    finalists = [tuple(sorted(int(old[k]) for k in s)) for s in _search([hyps[i] for i in old], Z[old], h, base, lam)]
    for kind in (1, 2):  # each with the old hypotheses alone, so neither crowds out the other's sets
        if (extra == kind).any():
            use = np.flatnonzero((extra == 0) | (extra == kind))
            sets = [tuple(sorted(int(use[k]) for k in ks))
                    for ks in _search([hyps[i] for i in use], Z[use], h, base, lam)]
            finalists += [s for s in sets if (extra[list(s)] == kind).any()]
    best = None

    def consider(picked, best, hide_ok=True, tower=False):
        boxes = _refine([base] + [hyps[k] for k in picked], a, b, h, whole, frame, poly, total)
        boxes = _without_clashes(boxes, a, b, h, frame, poly, total)
        if boxes is None or sum(w.n for w in boxes) < 2:
            return best  # pruned to one roof: that is the single roof's job (and it pays no penalty, so would win)
        if _cost(_envelope(boxes, a, b), h) > ACCEPT * single:
            return best  # not clearly better than one roof
        if _wall_ledge(boxes, frame, poly):
            return best  # a wing from a wall inside the footprint draws a ledge: another set stands (#55)
        if any(w.tower and w.eave + w.rise < high + TOWER_RISE_M for w in boxes):
            return best  # refitted, a tower no longer stands up through the roof found without it (D41.3)
        if tower and not any(w.tower for w in boxes):
            return best  # from the tower search, refined to no tower: no set the search before it chose (D41.3)
        if not hide_ok and _hides(boxes):
            return best
        t = total(boxes)
        return (t, boxes) if best is None or t < best[0] else best

    runon = extra == 2
    plain = [s for s in finalists if not runon[list(s)].any()]  # chosen among as before #74
    for picked in plain:
        best = consider(picked, best)
    if best is not None and _hides(best[1]):
        # A wing run on under a higher one hides it (#61): the beam may have missed the set two wings away that does
        # not. Each finalist improved a wing at a time, and the cheapest of those that hide nothing replaces it, if it
        # costs less. Only for such roofs: elsewhere a cheaper set is as often a flat box with a bump on it as a
        # better roof (new-town 454072521), so the search is not widened for every roof.
        keep = np.flatnonzero(~runon)  # among the hypotheses as before #74, which offer no run-on gable
        back = {int(k): i for i, k in enumerate(keep)}
        improved = {tuple(sorted(int(keep[k]) for k in _improve(tuple(back[j] for j in f), [hyps[i] for i in keep],
                                                                Z[keep], h, base, lam))) for f in plain}
        for picked in sorted(s for s in improved if s not in plain):
            best = consider(picked, best, hide_ok=False)
    # #74: a set with a run-on gable replaces that choice only if it costs less and also fits the LIDAR plainly better
    # (RUNON_GAIN): not on fewer wings alone (9 Harlands Mews: two pieces, the base dropped, against four that fit far
    # better), nor for a sliver of fit (132 High Street: 0.986 of the error, and a 0.94 m step); and it hides nothing.
    # With no set of wings to replace, it must only beat the single roof (ACCEPT), as any set must
    best_runon = None
    for picked in (s for s in finalists if runon[list(s)].any()):
        best_runon = consider(picked, best_runon, hide_ok=False)
    if best_runon is not None and (best is None or (
            best_runon[0] < best[0]
            and _cost(_envelope(best_runon[1], a, b), h) < RUNON_GAIN * _cost(_envelope(best[1], a, b), h))):
        best = best_runon
    # D41.3: towers inside the footprint, only where the LIDAR stands TOWER_RISE_M above the roof found without them
    # (the set chosen, else the single roof), so every other roof is chosen as before: searched with the hypotheses as
    # before them (D48), a set with one replaces the choice if it costs less, hides nothing and, refined, still has a
    # tower standing that high
    if best is not None:
        high = max(w.eave + w.rise for w in best[1])
    corners_ab = frame.to_ab(corners[:, 0], corners[:, 1])
    raised = [w for w in _tower_boxes((_cuts(A0, A1, corners_ab[0]), _cuts(B0, B1, corners_ab[1])), a, b, h, high,
                                      exact, worship)
              if (w.a0, w.a1, w.b0, w.b1, w.along, w.shape, w.n) not in known]
    if raised:
        raised, Z_more = _fit_all(raised, a, b, h)
        alone = np.minimum((np.maximum(Z_more, base.eave) - h[None, :]) ** 2, CLIP_M ** 2).sum(1)
        up = [k for k, w in enumerate(raised)  # it stands up through that roof, and pays for itself as any wing must
              if w.eave + w.rise >= high + TOWER_RISE_M and alone[k] + _penalty(w, lam) < flat_cost]
        if up:
            hyps, Z = hyps + [raised[k] for k in up], np.vstack([Z, Z_more[up]]) if len(Z) else Z_more[up]
            extra = np.r_[extra, np.full(len(up), 3)]
            use = np.flatnonzero((extra == 0) | (extra == 3))
            for ks in _search([hyps[i] for i in use], Z[use], h, base, lam):
                picked = tuple(sorted(int(use[k]) for k in ks))
                if (extra[list(picked)] == 3).any():
                    best = consider(picked, best, hide_ok=False, tower=True)
    if best is None:
        return None
    return [_to_wing(frame, p) for p in _run_on([p for w in best[1] for p in _split(w)], a, b, h, frame, poly)]


def _open_sides(parts: list[_Box], frame: roofs.Frame, poly: Polygon) -> list[tuple[int, str, int, float]]:
    """#79: the sides `ledges` counts (read by _ledge_sides, so the two never disagree), as (index in parts, the axis
    the side lies across, +1 or -1, how far to run it on: its longest open gap under LEDGE_M[1], so the part reaches
    the outline all along over them; it is drawn only inside it)."""
    pitched = [j for j, p in enumerate(parts) if p.shape != "flat"]  # _ledge_sides numbers them in this order
    u, v = np.array([frame.ux, frame.uy]), np.array([-frame.uy, frame.ux])
    out = []
    for k, d, gaps in _ledge_sides([_to_wing(frame, p) for p in parts], poly):
        da, db = float(d @ u), float(d @ v)
        axis, sign = ("a", 1 if da > 0 else -1) if abs(da) > 0.5 else ("b", 1 if db > 0 else -1)
        out.append((pitched[k], axis, sign, max(gaps)))
    return out


def _partner(parts: list[_Box], i: int) -> int | None:
    """The other slope of the gable lean-to i is drawn as half of (_split of a run-on gable, or a catslide): a lean-to
    along the same ridge, over the same length, meeting it there at the same height."""
    p = parts[i]
    if p.shape != "shed":
        return None
    ends = (p.a0, p.a1) if p.along == "a" else (p.b0, p.b1)
    across = (p.b0, p.b1) if p.along == "a" else (p.a0, p.a1)
    for j, q in enumerate(parts):
        if j == i or q.shape != "shed" or q.along != p.along or abs(q.high - p.high) > 1e-9:
            continue
        q_ends = (q.a0, q.a1) if q.along == "a" else (q.b0, q.b1)
        q_across = (q.b0, q.b1) if q.along == "a" else (q.a0, q.a1)
        if (max(abs(x - y) for x, y in zip(ends, q_ends)) < 1e-9 and abs(p.eave + p.rise - q.eave - q.rise) < 1e-3
                and (abs(across[1] - q_across[0]) < 1e-9 or abs(across[0] - q_across[1]) < 1e-9)):
            return j
    return None


def _run_one(parts: list[_Box], i: int, axis: str, sign: int, g: float) -> tuple[list[_Box], list[int]] | None:
    """#79: part i run on by g past its side (the one across `axis`, at `sign`), at its own pitch: (the parts then,
    the indices of those run on). A gable's or a lean-to's end runs on along its ridge, a gable drawn as two lean-tos
    both together (review of #79: one alone left an upright face over the base); a lean-to's low side down its slope;
    a gable's eave side as its two slopes, the one on that side run on (a catslide, drawn as two lean-tos meeting at
    the ridge, as a run-on gable is, #74). None for a pair of gables, a hip, a spire or a lean-to's high side."""
    p = parts[i]
    key = ("a1" if sign > 0 else "a0") if axis == "a" else ("b1" if sign > 0 else "b0")
    if p.shape in ("gabled", "shed") and axis == p.along and p.n == 1:  # an end: the ridge runs on
        both = [i] + [j for j in [_partner(parts, i)] if j is not None]
        return [replace(q, **{key: getattr(q, key) + sign * g}) if j in both else q
                for j, q in enumerate(parts)], both
    if p.shape == "gabled" and p.n == 1:
        lo, hi = (p.b0, p.b1) if axis == "b" else (p.a0, p.a1)
        ridge = (lo + hi) / 2
        halves = [replace(p, shape="shed", high=ridge,
                          **({"b0": y0, "b1": y1} if axis == "b" else {"a0": y0, "a1": y1}))
                  for y0, y1 in ((lo, ridge), (ridge, hi))]
        k = 1 if sign > 0 else 0
        run, _ = _run_one([halves[k]], 0, axis, sign, g)
        return parts[:i] + [halves[1 - k]] + run + parts[i + 1:], [i + 1]
    if p.shape == "shed" and abs(getattr(p, key) - p.high) > 1e-9:  # its low side, down its slope
        run = abs(getattr(p, key) - p.high)
        r = replace(p, **{key: getattr(p, key) + sign * g}, eave=p.eave - p.rise * g / run,
                    rise=p.rise * (run + g) / run)
        return parts[:i] + [r] + parts[i + 1:], [i]
    return None


def _closes(before: list, after: list, ran: list[int], axis: str, sign: int) -> bool:
    """#79: whether running a side on did what it was for: the side is a ledge no more (no part run on keeps one
    facing that way), and `ledges` finds fewer in all. before, after: _open_sides' sides."""
    return len(after) < len(before) and not any(j in ran and (a, s) == (axis, sign) for j, a, s, _ in after)


def _run_on(parts: list[_Box], a, b, h, frame: roofs.Frame, poly: Polygon) -> list[_Box]:
    """#79: the chosen set's ledges (D50) closed where the LIDAR does not show them. A gable or a lean-to that ends
    short of the outline, with the flat base showing past it, is run on to the outline at its own pitch (_run_one); a
    slope runs on no lower than the base under the gap, only to where it meets it (a foot under the base left the base
    showing over it, a ledge `ledges` no longer saw, and lowered the roof's eave: review of #79, 441976345, 430027303).
    It is run on if then:
    - the fit's samples fit no worse. They start FIT_INSET_M inside the outline, on a grid a further 0.25 m or so in,
      so a gap narrower than about 1.25 m holds none (review of #79: 5 of the 13 run on, 3 Shepherds Way's among them)
      and is decided on geometry alone: the rim's 1 m LIDAR blends roof, gutter and ground, and a flat strip that
      narrow beside a pitched roof is no building's roof. A wider gap does hold samples; where they read the lower
      roof, the ledge stays. Without this a 0.1 m shift of the outline could flip a roof to a set with a ledge;
    - the side is a ledge no more, and `ledges` finds fewer in all (_closes): what is counted is what changed;
    - its foot stands at least RUNON_LOW_M up, and no lower than the flat roof under the gap (a slope stops where it
      meets it, above; an end runs on only over a flat roof no higher than its eave, or its ridge would stand through
      it: review of #79);
    - it hides no wing (#61).
    Hips stay as they are (a hip run on is no shape roofs draws). The set itself is not chosen again, so no other roof
    moves. parts: the set as drawn (_split), the base first if it has one."""
    cost = _cost(_envelope(parts, a, b), h)
    sides = _open_sides(parts, frame, poly)
    while sides:
        for i, axis, sign, g in sides:
            p = parts[i]
            edge = (p.a1 if sign > 0 else p.a0) if axis == "a" else (p.b1 if sign > 0 else p.b0)
            mid = ((edge + sign * g / 2, (p.b0 + p.b1) / 2) if axis == "a"
                   else ((p.a0 + p.a1) / 2, edge + sign * g / 2))  # the gap's middle
            base = max((q.eave for q in parts if q.shape == "flat" and q.inside(*mid)), default=-np.inf)
            if axis != p.along and p.shape in ("gabled", "shed") and p.rise > 0:  # down its slope: to the base at most
                g = min(g, (p.eave - base) / (p.rise / p.run))
            got = _run_one(parts, i, axis, sign, g) if g > roofs.EPS_M else None
            if got is None:
                continue
            trial, ran = got
            if any(trial[j].eave < max(RUNON_LOW_M, base - roofs.Z_TOL_M) for j in ran):
                continue  # too low a foot; or an end run on into a flat roof higher than its eave (a slope stops at it)
            if _cost(_envelope(trial, a, b), h) > cost + 1e-9 or _hides(trial):
                continue
            after = _open_sides(trial, frame, poly)
            if not _closes(sides, after, ran, axis, sign):
                continue
            parts, cost, sides = trial, _cost(_envelope(trial, a, b), h), after
            break
        else:
            break
    return parts
