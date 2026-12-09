"""Roads moved onto the floor of the sunken lane they run in (#19 step (a)).

Where a road runs in a sunken lane, the 1 m DTM shows its floor plainly: a flat strip 4-6.5 m wide between banks
1-4 m high. OSM draws some of these roads metres to one side of it, one edge on the floor and the other up the bank,
and levelling the street across (D66, at most 1 m) cannot put that right: Rocks Road, Eastbourne Road and Bird in Eye
Hill lay 2-4.6 m off theirs. Such stretches are decided one by one: `tools/road_floors.py` finds them in the DTM and
proposes each one's floor line, and the region whose box holds the stretch keeps the ones taken in its JSON
(`road_floors`). The line runs along the floor's centre and leaves it, at each end, for the road as drawn, so the
road joins it without a step. Every region's build moves the listed ways onto the lines of all the regions near it,
from the same lines and the same warped ways (D22), so neighbours at a seam draw a moved road alike. Each line also
keeps its floor's width as the tool read it (`floor_width_m`): where that leaves no room beside the road for a
pavement, none is drawn along the line (streets.no_room, #85).
"""
from __future__ import annotations

import numpy as np
import shapely

from .osm import Way

SNAP_REACH_M = 6.0   # a listed way's vertex this close to a floor line, beside it (not past its ends), goes onto it
FLOOR_STEP_M = 2.0   # the tool reads the DTM across a road this often along it
TAPER_M = 10.0       # the tool's line leaves the floor for the road as drawn over at least this far at each end
TAPER_SLOPE = 1 / 8  # and turns off the road no more steeply than this
SAME_M = 1e-6        # two points this close are one
NEARBY_M = float("inf")  # every region of the world: a long stretch kept by one may reach into any near it


def stretches(region, nearby=()) -> list[dict]:
    """The floor lines a build applies: its own region's and its neighbours' (`nearby`: world.nearby_regions)."""
    out = []
    for r in (region, *nearby):
        out += list(getattr(r, "road_floors", ()) or ())
    return out


def _onto(line, coords: np.ndarray):
    """(chainage on `line`, distance from it) of each point."""
    pts = shapely.points(coords)
    return shapely.line_locate_point(line, pts), shapely.distance(line, pts)


def snap(ways: list[Way], floors: list[dict]) -> list[Way]:
    """`ways` with each floor's listed ways (`ways`: OSM ids) moved onto its line (`floor`: BNG points): every vertex
    within SNAP_REACH_M of the line and beside it (its nearest point not an end of the line) goes to its nearest point
    on the line, and the line's own points are added between such vertices, so the road follows the floor's curve. A
    vertex past either end stays where it is: the line's ends lie on the road as drawn. Any other way's vertex at a
    moved vertex's place (a side road or a footway joined to it there) moves with it."""
    if not floors:
        return ways
    out = list(ways)
    by_id = {w.id: i for i, w in enumerate(ways)}
    for f in floors:
        line = shapely.LineString(np.asarray(f["floor"], dtype=float))
        L = line.length
        fc = np.asarray(line.coords, dtype=float)
        ft, _ = _onto(line, fc)
        moved: dict[tuple[float, float], tuple[float, float]] = {}
        for wid in f["ways"]:
            i = by_id.get(wid)
            if i is None:
                continue
            w = out[i]
            c = np.asarray(w.coords, dtype=float)
            if len(c) < 2:
                continue
            t, dist = _onto(line, c)
            near = dist <= SNAP_REACH_M
            inside = near & (t > SAME_M) & (t < L - SAME_M)
            if not inside.any():
                continue
            new = c.copy()
            on = shapely.line_interpolate_point(line, t[inside])
            new[inside] = np.column_stack([shapely.get_x(on), shapely.get_y(on)])
            coords = [tuple(new[0])]
            for k in range(len(c) - 1):
                a, b = k, k + 1
                spans = near[a] and near[b] and (inside[a] or inside[b] or abs(t[b] - t[a]) >= L - 2 * SAME_M)
                if spans:
                    lo, hi = sorted((t[a], t[b]))
                    pick = (ft >= lo - SAME_M) & (ft <= hi + SAME_M)
                    order = np.argsort(ft[pick]) if t[b] >= t[a] else np.argsort(-ft[pick])
                    for p in fc[pick][order]:
                        if (np.hypot(*(p - new[a])) > SAME_M and np.hypot(*(p - new[b])) > SAME_M
                                and np.hypot(*(p - np.asarray(coords[-1]))) > SAME_M):
                            coords.append((float(p[0]), float(p[1])))
                coords.append(tuple(new[b]))
            for k in np.flatnonzero(inside):
                moved[(float(c[k, 0]), float(c[k, 1]))] = (float(new[k, 0]), float(new[k, 1]))
            out[i] = Way(w.id, w.tags, [(float(x), float(y)) for x, y in coords], w.holes, w.replaces)
        if moved:  # before the next floor, so a junction both list moves once, the same way in every way
            mine = set(f["ways"])
            for i, w in enumerate(out):
                if w.id not in mine and any(p in moved for p in w.coords):
                    out[i] = Way(w.id, w.tags, [moved.get(p, p) for p in w.coords], w.holes, w.replaces)
    return out


def sections(line, dtm, c: np.ndarray, half_m: float = 15.0, step_m: float = 0.25, search_m: float = 6.0,
             min_floor_m: float = 4.0, floor_tol_m: float = 0.15, bank_reach_m: float = 4.0) -> dict:
    """The DTM across `line` at chainages c (every step_m out to half_m either side; + is left of the line): the
    floor (the lowest min_floor_m window whose centre lies within search_m of the line, then the run round it within
    floor_tol_m of its lowest point), its centre's offset `d` and width `width`, its height `z`, and the banks (the
    highest ground within bank_reach_m past each end of the floor over it: `bank_left`, `bank_right`)."""
    from .rail import _frame
    offs = np.arange(-half_m, half_m + step_m / 2, step_m)
    qx, qy, nx, ny = _frame(line, c)
    E, N = qx[:, None] + offs * nx[:, None], qy[:, None] + offs * ny[:, None]
    Z = np.asarray(dtm.sample(E.ravel(), N.ravel()), dtype=float).reshape(E.shape)
    k = int(round(min_floor_m / step_m))
    reach = int(round(bank_reach_m / step_m))
    cand = np.flatnonzero(np.abs(offs[k // 2:len(offs) - k + k // 2]) <= search_m)
    out = {key: np.zeros(len(c)) for key in ("d", "width", "z", "bank_left", "bank_right", "lo", "hi")}
    for i in range(len(c)):
        z = Z[i]
        means = np.convolve(z, np.ones(k + 1) / (k + 1), mode="valid")
        best = cand[np.argmin(means[cand])]
        floor = z[best:best + k + 1].min()
        m = best + k // 2
        lo, hi = m, m
        while lo > 0 and z[lo - 1] <= floor + floor_tol_m:
            lo -= 1
        while hi < len(z) - 1 and z[hi + 1] <= floor + floor_tol_m:
            hi += 1
        out["d"][i] = (offs[lo] + offs[hi]) / 2
        out["width"][i] = offs[hi] - offs[lo]
        out["z"][i] = floor
        out["bank_right"][i] = z[max(lo - reach, 0):lo + 1].max() - floor
        out["bank_left"][i] = z[hi:hi + reach + 1].max() - floor
        out["lo"][i], out["hi"][i] = offs[lo], offs[hi]
    out.update(qx=qx, qy=qy, nx=nx, ny=ny, offs=offs, Z=Z)
    return out
