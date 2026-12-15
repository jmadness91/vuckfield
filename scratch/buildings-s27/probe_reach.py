"""A narrow reach rule for roofs._local_offset, measured on a capture: where the fit's own search (LOCAL_SHIFT_M)
leaves the footprint under COVER over raised ground with its best shifts on the search's edge, search REACH m and
take that plateau if it covers GAIN more. For each building it moves: raised cover and the point cloud's BUILDING
share before and after, and fit_roof's roof before and after (rms against the samples each reads).

usage: python -I probe_reach.py <checkout> <bm pkl> [REACH COVER GAIN] [ids...]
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
from vuckfield.align import footprint_samples  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
args, kwargs = pickle.load(open(sys.argv[2], "rb"))
rest = sys.argv[3:]
REACH, COVER, GAIN = (float(x) for x in rest[:3]) if len(rest) >= 3 else (3.0, 0.9, 0.1)
show = set(map(int, rest[3:]))
ways, region, surface = args[:3]
fitted = args[3] if len(args) > 3 else kwargs.get("fitted", {})
bbox = (region.min_e, region.min_n, region.max_e, region.max_n)
pc = outlines.load(region.cache_dir, bbox)
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
original = roofs._local_offset


def scores_at(pts, dxs, dys):
    e = pts[None, :, 0] + dxs[:, None]
    n = pts[None, :, 1] + dys[:, None]
    return ((dsm.sample(e, n) - dtm.sample(e, n)) > 2.0).mean(1)


def grid(half, around):
    steps = np.arange(-half, half + 1e-9, 0.25)
    dxs, dys = (g.ravel() for g in np.meshgrid(steps + around[0], steps + around[1], indexing="ij"))
    return dxs, dys


def reached(way, dtm_, dsm_, around=(0.0, 0.0)):
    pts = footprint_samples(way, inset=0.5)
    if len(pts) < 6:
        return original(way, dtm_, dsm_, around)
    dxs, dys = grid(roofs.LOCAL_SHIFT_M, around)
    s = scores_at(pts, dxs, dys)
    top = s.max()
    plateau = s >= top - 0.02
    near = (float(dxs[plateau].mean()), float(dys[plateau].mean()))
    edge = (np.abs(dxs - around[0]) >= roofs.LOCAL_SHIFT_M - 1e-9) | (np.abs(dys - around[1]) >= roofs.LOCAL_SHIFT_M - 1e-9)
    if top >= COVER or not (plateau & edge).any():
        return near
    wx, wy = grid(REACH, around)
    w = scores_at(pts, wx, wy)
    wtop = w.max()
    if wtop < top + GAIN:
        return near
    wp = w >= wtop - 0.02
    return float(wx[wp].mean()), float(wy[wp].mean())


def bshare(poly, at):
    x0, y0, x1, y1 = poly.bounds
    xs, ys = np.meshgrid(np.arange(x0 + 0.125, x1, 0.25), np.arange(y0 + 0.125, y1, 0.25))
    m = shapely.contains_xy(poly, xs, ys)
    return float((pc.at(xs[m] + at[0], ys[m] + at[1]) == outlines.BUILDING).mean()) if m.any() else float("nan")


def cover(way, at):
    pts = footprint_samples(way, inset=0.5)
    return float(scores_at(pts, np.array([at[0]]), np.array([at[1]]))[0])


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


n = moved = 0
dcover, dshare, drms = [], [], []
for w in ways:
    if w.id not in fitted or fitted[w.id].source not in ("lidar", "lidar-percentiles"):
        continue
    n += 1
    a0 = original(w, dtm, dsm)
    a1 = reached(w, dtm, dsm)
    if np.hypot(a1[0] - a0[0], a1[1] - a0[1]) < 1e-9 and w.id not in show:
        continue
    moved += 1
    poly = w.polygon()
    roofs._local_offset = original
    r0 = roofs.fit_roof(w, dtm, dsm)
    roofs._local_offset = reached
    r1 = roofs.fit_roof(w, dtm, dsm)
    roofs._local_offset = original
    c0, c1, b0, b1 = cover(w, a0), cover(w, a1), bshare(poly, a0), bshare(poly, a1)
    m0, m1 = rms_of(w, r0, a0) if r0 else float("nan"), float("nan")
    roofs._local_offset = reached
    m1 = rms_of(w, r1, (0.0, 0.0)) if r1 else float("nan")
    roofs._local_offset = original
    m0 = rms_of(w, r0, (0.0, 0.0)) if r0 else float("nan")
    dcover.append(c1 - c0)
    dshare.append(b1 - b0)
    drms.append(m1 - m0)
    print(f"{w.id} {w.tags.get('building', ''):10s} {poly.area:6.1f} m2 read ({a0[0]:+.2f},{a0[1]:+.2f}) -> "
          f"({a1[0]:+.2f},{a1[1]:+.2f}) cover {c0:.2f}->{c1:.2f} BUILDING {b0:.2f}->{b1:.2f} | {desc(r0)} rms {m0:.2f}"
          f" -> {desc(r1)} rms {m1:.2f}")
print(f"{region.id}: {moved} of {n} fitted roofs read elsewhere (REACH {REACH}, COVER {COVER}, GAIN {GAIN})")
if moved:
    dshare, drms = np.array(dshare), np.array(drms)
    print(f"  BUILDING share: rose {np.sum(dshare > 0.05)}, fell {np.sum(dshare < -0.05)}; rms: better by >0.05 "
          f"{np.sum(drms < -0.05)}, worse by >0.05 {np.sum(drms > 0.05)}")
