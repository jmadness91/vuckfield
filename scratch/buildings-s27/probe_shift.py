"""Outlines the point cloud's building class shows standing off their building by more than the roof fit's own
search (roofs.LOCAL_SHIFT_M): for each captured building, the BUILDING share of its outline as drawn and at the best
shift within WIDE m (plateau centre within 0.02 of the best); those gaining GAIN or more with a shift past the fit's
square, refitted around it (fit_roof's `shift`), against the roof drawn.

usage: python -I probe_shift.py <checkout> <bm pkl> [WIDE] [GAIN] [--refit] [ids...]
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import outlines, roofs, sources  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
rest = [a for a in sys.argv[3:] if a != "--refit"]
refit = "--refit" in sys.argv
WIDE = float(rest[0]) if rest else 3.0
GAIN = float(rest[1]) if len(rest) > 1 else 0.1
show = set(map(int, rest[2:]))
ways, region, surface = args[:3]
fitted = args[3] if len(args) > 3 else kwargs.get("fitted", {})
bbox = (region.min_e, region.min_n, region.max_e, region.max_n)
pc = outlines.load(region.cache_dir, bbox)
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
STEP = 0.25
g = np.arange(-WIDE, WIDE + 1e-9, STEP)
DX, DY = (a.ravel() for a in np.meshgrid(g, g, indexing="ij"))
keep = np.hypot(DX, DY) <= WIDE + 1e-9
DX, DY = DX[keep], DY[keep]


def shares(poly):
    x0, y0, x1, y1 = poly.bounds
    xs, ys = np.meshgrid(np.arange(x0 + 0.125, x1, 0.25), np.arange(y0 + 0.125, y1, 0.25))
    m = shapely.contains_xy(poly, xs, ys)
    xs, ys = xs[m], ys[m]
    if not len(xs):
        return None
    lab = pc.at(xs[None, :] + DX[:, None], ys[None, :] + DY[:, None])
    return (lab == outlines.BUILDING).mean(1)


def rms_of(way, r, at):
    got = roofs.roof_samples(way, dtm, dsm, at)
    if got is None or r is None:
        return float("nan")
    pts, h = got[:2]
    z = roofs.drawn_z(r, way.polygon(), pts[:, 0], pts[:, 1])[0] - r.ground
    return float(np.sqrt(np.mean(np.minimum((z - h) ** 2, 1.0))))


def desc(r):
    if r is None:
        return "None"
    return f"{r.shape} {r.eave:.2f}+{r.rise:.2f}" + (" [" + "; ".join(f"{w.shape} {w.eave:.2f}+{w.rise:.2f}"
                                                                     for w in r.wings) + "]" if r.wings else "")


zero = int(np.flatnonzero((DX == 0) & (DY == 0))[0])
hits, n = [], 0
for w in ways:
    if w.id not in fitted or fitted[w.id].source not in ("lidar", "lidar-percentiles"):
        continue
    s = shares(w.polygon())
    if s is None:
        continue
    n += 1
    top = s.max()
    plateau = s >= top - 0.02
    sx, sy = float(DX[plateau].mean()), float(DY[plateau].mean())
    gain = float(top - s[zero])
    past = max(abs(sx), abs(sy)) > roofs.LOCAL_SHIFT_M
    if (gain >= GAIN and past) or w.id in show:
        hits.append((gain, w, float(s[zero]), float(top), (sx, sy)))
hits.sort(key=lambda t: -t[0])
print(f"{region.id}: {sum(1 for h in hits if h[0] >= GAIN)} of {n} fitted roofs gain >= {GAIN} BUILDING share at a "
      f"shift past {roofs.LOCAL_SHIFT_M} m (within {WIDE} m)")
for gain, w, s0, s1, (sx, sy) in hits:
    line = (f"{w.id} {w.tags.get('building', ''):10s} {w.polygon().area:6.1f} m2 share {s0:.2f} -> {s1:.2f} "
            f"at ({sx:+.2f},{sy:+.2f})")
    if refit:
        r0 = fitted[w.id]
        r1 = roofs.fit_roof(w, dtm, dsm, shift=(sx, sy))
        at0 = roofs._local_offset(w, dtm, dsm)
        at1 = roofs._local_offset(w, dtm, dsm, (sx, sy))
        line += (f" | drawn {desc(r0)} rms {rms_of(w, r0, (0.0, 0.0)):.2f} -> {desc(r1)} rms "
                 f"{rms_of(w, r1, (sx, sy)):.2f} (read at {at0[0]:+.2f},{at0[1]:+.2f} -> {at1[0]:+.2f},{at1[1]:+.2f})")
    print(line)
