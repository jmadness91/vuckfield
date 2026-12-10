"""Propose roads to move onto the floor of the sunken lane they run in (#19 step (a), floors.py).

For each drawn road near a region (same-named ways joined), reads the 1 m DTM across it every FLOOR_STEP_M
(floors.sections) and finds where it runs beside a plain floor:
- a core: at least CORE_RUN_M of sections in a row (one miss allowed) with a floor MIN_FLOOR_M to MAX_FLOOR_M wide (a
  sunken lane's, not a cutting's wide bottom, where the road may lie anywhere across it), banks
  over MIN_BANK_M on both sides, the floor's centre 1-5 m off the drawn centre, the drawn road's near edge on the
  floor (within NEAR_EDGE_M) and its far edge up the bank (over FAR_EDGE_M);
- extended both ways while the floor stays plain and its offset carries on (within STEP_JUMP_M of the last few),
  until the offset falls to END_OFFSET_M (a natural end) or the floor is lost;
- two stretches of one road on the same side at most MAX_MISS_M apart made one, the offset bridged between them
  (D32.1: the A272 at Budletts, whose floor's offset dips under 1 m for 6 m); two left apart whose lines would still
  overlap are flagged (`_overlap_m`), to be decided together.
Each stretch's line runs along the floor's centre (the offset median-filtered over SMOOTH_SECTIONS and averaged), and
leaves it for the road as drawn over floors.TAPER_M at each end (longer where the offset there is larger, by
floors.TAPER_SLOPE): its ends lie on the road, so the build's move (floors.snap) joins it without a step. Printed as
a table and written as JSON objects ready for a region's `road_floors` (the region whose box holds the line's middle
keeps it), with the floor's median width (`floor_width_m`: is there room for pavements, #85): each is a decision,
taken stretch by stretch (D-numbered in memory/decisions.md).

Usage (pipeline dir, the lane's venv): python -I tools/road_floors.py <region> [...] [--out proposals.json]
Reads the region's cached OSM and DTM, and the alignment as a build would (build/regions/<id>/alignment.json).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import shapely  # noqa: E402
from scipy import ndimage  # noqa: E402
from shapely.ops import linemerge  # noqa: E402

from vuckfield import align, bridges, build, floors, meshes, osm, rail, sources, world  # noqa: E402
from vuckfield.region import Region  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

MIN_FLOOR_M, MIN_BANK_M, MIN_OFF_M, MAX_OFF_M = 4.0, 1.0, 1.0, 5.0
NEAR_EDGE_M, FAR_EDGE_M, CORE_RUN_M = 0.2, 0.5, 16.0
KEEP_FLOOR_M, KEEP_BANK_M, STEP_JUMP_M, END_OFFSET_M = 3.0, 0.5, 1.0, 1.0
MAX_FLOOR_M = 9.0  # a floor wider than this is a junction's or a driveway's mouth: lost there, bridged
SMOOTH_SECTIONS = 7
MAX_MISS_M = 12.0  # a stretch carries on past this much of lost floor (a driveway's mouth widens it)
OUT_STEP_M = 4.0


def roads_near(region: Region, ways):
    box = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n).buffer(60.0)
    roads = [w for w in ways if "highway" in w.tags and w.tags["highway"] not in meshes.FOOTWAY_CLASSES
             and meshes.road_width(w) and len(w.coords) > 1 and not bridges.is_bridge(w)
             and w.tags.get("tunnel") in (None, "no") and w.tags.get("layer") in (None, "0")]
    groups = {}
    for w in roads:
        groups.setdefault(w.tags.get("ref") or w.tags.get("name") or f"w{w.id}", []).append(w)  # B2102: two names
    out = []
    for name, ws in groups.items():
        merged = linemerge([w.line() for w in ws])
        for part in getattr(merged, "geoms", [merged]):
            if part.intersects(box):
                mine = [w for w in ws if w.line().distance(part) < 1e-6 and part.buffer(0.01).covers(w.line())]
                out.append((name, part, mine))
    return out


def runs(ok: np.ndarray, sign: np.ndarray, min_len: int):
    """(start, end) index pairs of runs where ok holds with one sign, one miss bridged, at least min_len long."""
    out, i, n = [], 0, len(ok)
    while i < n:
        if not ok[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and ((ok[j + 1] and sign[j + 1] == sign[i])
                             or (not ok[j + 1] and j + 2 < n and ok[j + 2] and sign[j + 2] == sign[i])):
            j += 1
        if j - i + 1 >= min_len:
            out.append((i, j))
        i = j + 1
    return out


def _offsets(a: int, b: int, accepted: np.ndarray, c: np.ndarray, d: np.ndarray):
    """A stretch's sections a..b, the floor's offset along them (taken where accepted, interpolated between, then
    median-filtered over SMOOTH_SECTIONS and averaged over 3), and its tapers' lengths at each end."""
    idx = np.arange(a, b + 1)
    good = accepted[idx]
    dd = np.interp(idx, idx[good], d[idx][good])
    dd = ndimage.uniform_filter1d(ndimage.median_filter(dd, SMOOTH_SECTIONS, mode="nearest"), 3, mode="nearest")
    t0 = max(floors.TAPER_M, abs(dd[0]) / floors.TAPER_SLOPE)
    t1 = max(floors.TAPER_M, abs(dd[-1]) / floors.TAPER_SLOPE)
    return idx, dd, t0, t1


def _merged(spans: list[dict], c: np.ndarray, d: np.ndarray) -> list[dict]:
    """Stretches of one road, in order along it, with any two on the same side of it at most MAX_MISS_M apart (as much
    lost floor as one stretch carries across) made one: the floor runs on between them, so the road stays on it. Each
    one's natural end there (where its offset fell to END_OFFSET_M for a section or two: budletts' A272 at
    547353/123487, both stretches' at one section) is dropped and the offset bridged across. Kept apart, the second line
    would pull the road back onto its drawn line inside the first's taper and out again: a kink. Two left apart whose
    lines still overlap (further apart, or on opposite sides) keep `overlap_m`, how far, for whoever decides them."""
    out = []
    for sp in sorted(spans, key=lambda s: s["a"]):
        sp = {**sp, "overlap_m": 0.0}
        if out:
            prev = out[-1]
            if prev["sign"] == sp["sign"] and c[sp["a"]] - c[prev["b"]] <= MAX_MISS_M:
                accepted = prev["accepted"] | sp["accepted"]
                for k in (prev["natural"][1], sp["natural"][0]):
                    if k is not None and prev["a"] < k < sp["b"]:
                        accepted[k] = False
                out[-1] = {"a": prev["a"], "b": max(prev["b"], sp["b"]), "sign": sp["sign"], "accepted": accepted,
                           "natural": [prev["natural"][0], sp["natural"][1]],
                           "core_m": prev["core_m"] + sp["core_m"], "overlap_m": prev["overlap_m"]}
                continue
            *_, t1 = _offsets(prev["a"], prev["b"], prev["accepted"], c, d)
            _, _, t0, _ = _offsets(sp["a"], sp["b"], sp["accepted"], c, d)
            overlap = float(c[prev["b"]] + t1 - (c[sp["a"]] - t0))
            if overlap > 0:
                prev["overlap_m"] = max(prev["overlap_m"], overlap)
                sp["overlap_m"] = overlap
        out.append(sp)
    return out


def propose(region: Region, ways, dtm) -> list[dict]:
    out = []
    for name, line, mine in roads_near(region, ways):
        name = mine[0].tags.get("name") or name if len({w.tags.get("name") for w in mine}) == 1 else name
        width = max(meshes.road_width(w) for w in mine)
        if line.length < CORE_RUN_M + 2 * floors.TAPER_M:
            continue
        c = np.arange(floors.FLOOR_STEP_M / 2, line.length, floors.FLOOR_STEP_M)
        s = floors.sections(line, dtm, c, search_m=6.0, min_floor_m=MIN_FLOOR_M)
        d, offs, Z = s["d"], s["offs"], s["Z"]
        edge_l = Z[:, np.argmin(np.abs(offs - width / 2))] - s["z"]
        edge_r = Z[:, np.argmin(np.abs(offs + width / 2))] - s["z"]
        near = np.where(d > 0, edge_l, edge_r)  # the drawn edge on the floor's side
        far = np.where(d > 0, edge_r, edge_l)
        core = ((s["width"] >= MIN_FLOOR_M) & (s["width"] <= MAX_FLOOR_M) & (s["bank_left"] > MIN_BANK_M)
                & (s["bank_right"] > MIN_BANK_M)
                & (np.abs(d) >= MIN_OFF_M) & (np.abs(d) <= MAX_OFF_M) & (near <= NEAR_EDGE_M) & (far > FAR_EDGE_M))
        keep = (s["width"] >= KEEP_FLOOR_M) & (s["width"] <= MAX_FLOOR_M) & (
            np.maximum(s["bank_left"], s["bank_right"]) > KEEP_BANK_M) & (np.abs(d) <= MAX_OFF_M + 1.0)
        taken = np.zeros(len(c), bool)
        spans = []
        for i0, i1 in runs(core, np.sign(d), int(CORE_RUN_M / floors.FLOOR_STEP_M)):
            if taken[i0:i1 + 1].any():
                continue
            sg = np.sign(d[i0])
            accepted = np.zeros(len(c), bool)
            accepted[i0:i1 + 1] = keep[i0:i1 + 1] & (np.sign(d[i0:i1 + 1]) == sg)
            ends, natural = [], []
            for step, start in ((-1, i0), (1, i1)):
                k, misses, last, nat = start, 0, start, None
                hist = list(d[i0:i1 + 1][accepted[i0:i1 + 1]][::-step][:5])  # the last few taken, nearest first
                while 0 <= k + step < len(c):
                    k += step
                    recent = np.median(hist[:5])
                    if keep[k] and abs(d[k]) <= END_OFFSET_M and abs(d[k] - recent) <= 2 * STEP_JUMP_M:
                        last = nat = k  # a natural end: the road as drawn is back on (or beside) the floor's middle
                        accepted[k] = True
                        break
                    if keep[k] and np.sign(d[k]) == sg and abs(d[k] - recent) <= STEP_JUMP_M:
                        last, misses = k, 0
                        accepted[k] = True
                        hist.insert(0, d[k])
                    else:
                        misses += 1
                        if misses * floors.FLOOR_STEP_M > MAX_MISS_M:
                            break
                ends.append(last)
                natural.append(nat)
            a, b = ends
            taken[a:b + 1] = True
            spans.append({"a": a, "b": b, "sign": sg, "accepted": accepted, "natural": natural,
                          "core_m": float(c[i1] - c[i0] + floors.FLOOR_STEP_M)})
        for sp in _merged(spans, c, d):
            a, b, accepted = sp["a"], sp["b"], sp["accepted"]
            idx, dd, t0, t1 = _offsets(a, b, accepted, c, d)
            # the line: the floor's centre, leaving it for the road as drawn over a taper at each end
            ca, cb = c[a] - t0, c[b] + t1
            cut = []
            if ca < 0:
                cut.append(f"start {-ca:.1f} m short")
            if cb > line.length:
                cut.append(f"end {cb - line.length:.1f} m short")
            cs = np.unique(np.r_[np.arange(max(ca, 0.0), min(cb, line.length), OUT_STEP_M), min(cb, line.length)])
            off = np.interp(cs, c[idx], dd) * np.clip(np.minimum((cs - ca) / t0, (cb - cs) / t1), 0.0, 1.0)
            qx, qy, nx, ny = rail._frame(line, cs)
            pts = np.round(np.column_stack([qx + off * nx, qy + off * ny]), 2)
            mid = pts[len(pts) // 2]
            ids = [w.id for w in mine if w.line().distance(shapely.LineString(np.column_stack([qx, qy]))) < 0.01
                   and w.line().intersection(shapely.LineString(np.column_stack([qx, qy])).buffer(0.01)).length > 0.5]
            out.append({
                "road": name, "ways": sorted(ids), "floor": pts.tolist(),
                "floor_width_m": round(float(np.median(s["width"][idx])), 1),  # room for pavements? (#85)
                "why": (f"floor {np.median(s['width'][idx]):.1f} m wide between banks "
                        f"{np.median(s['bank_left'][idx]):.1f}/{np.median(s['bank_right'][idx]):.1f} m; drawn "
                        f"{np.median(np.abs(dd)):.1f} m off it (up to {np.abs(dd).max():.1f}), its far edge "
                        f"{np.median(far[idx]):.1f} m up the bank (up to {far[idx].max():.1f})"),
                "_from": [round(float(qx[0]), 1), round(float(qy[0]), 1)],
                "_to": [round(float(qx[-1]), 1), round(float(qy[-1]), 1)],
                "_length_m": round(float(cb - ca), 1), "_core_m": round(sp["core_m"], 1),
                "_owner": next((r.id for r in [region, *world.nearby_regions(region, 0.0)]
                                if r.min_e <= mid[0] <= r.max_e and r.min_n <= mid[1] <= r.max_n), None),
                "_ends_off_road": cut,
                "_overlap_m": round(sp["overlap_m"], 1),  # with the stretch before or after it, left apart
            })
    return out


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    out_path = argv[argv.index("--out") + 1] if "--out" in argv else None
    if out_path in args:
        args.remove(out_path)
    found = []
    for rid in args:
        region = Region.load(rid)
        field, _ = build.shift_field(region, build.region_alignment(region))
        ways = align.warp_ways(osm.read_ways(sources.fetch_osm(region)), field,
                               densify_if=lambda w: "highway" in w.tags or rail.is_line(w) or rail.is_platform(w))
        dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
        for p in propose(region, ways, dtm):
            p["_region"] = rid
            found.append(p)
            print(f"{rid}: {p['road']} {p['ways']} {p['_length_m']:.0f} m (core {p['_core_m']:.0f}) "
                  f"E{p['_from'][0]:.0f}/{p['_from'][1]:.0f} -> E{p['_to'][0]:.0f}/{p['_to'][1]:.0f}, "
                  f"kept by {p['_owner']}; {p['why']}"
                  + (f"; ENDS OFF THE ROAD: {p['_ends_off_road']}" if p["_ends_off_road"] else "")
                  + (f"; ITS LINE OVERLAPS A NEIGHBOUR'S BY {p['_overlap_m']:.0f} M: decide them together"
                     if p["_overlap_m"] > 0 else ""))
    if out_path:
        Path(out_path).write_text(json.dumps(found, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
