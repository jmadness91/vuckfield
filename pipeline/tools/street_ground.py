"""What shaping the ground does to the streets and what stands on them (D58 grading, D61, D66 levelling), measured on
every region at once. The build up to `streets.shape` costs minutes; levelling, grading and banking cost seconds, so
the inputs are captured once and any variant is measured from them (lesson 2026-12-08, #65).

Usage (from pipeline/, with this lane's own venv and -I: .venv\\Scripts\\python -I tools\\street_ground.py ...):
  capture [region ...]                      run each build up to streets.shape; keep its inputs in OUT
  measure out.jsonl [--set NAME=VALUE ...] [--only-graded] [region ...]
        level, grade and bank as build.py does (--only-graded: D61's grading alone on the ground as it was, as before
        D66), with any `streets` constant set, and write one line per region; and the heights, for `seams`
  summary out.jsonl ...                     the totals of each, side by side
  seams out.jsonl                           both regions' heights at every vertex on each seam they share

Measured against the ground as it was (the 2 m grid sampled from the DTM, before any shaping), on the surfaces as
build.py cuts them (streets.conform, cdt as _top, without its weld, which moves a vertex at most a few mm; each face
lies in one terrain triangle, so it is planar):
- carriageway (landmark roads included) steeper than 15 / 25 deg, and newly so;
- paving under the ground drawn, sampled on 16 points a face; paving newly steeper than 1:3 / 1:2 / 1:1, paths (not
  beside a kerb, streets.pavements) apart;
- kerbs: every 0.5 m along each carriageway edge with paving beside it, the pavement's top 0.5 m out less the road's
  top 0.5 m in (KERB_M, 0.12 m, on level ground), and its swing: the range of that over 2 m along the kerb (#75);
- terrain (inside the region) newly steeper than 45 / 60 deg; vertices raised and lowered; any moved off the world,
  and any raised under a building or water (`streets.spared`).
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # this checkout's pipeline, not the venv's install

from vuckfield import build, meshes, streets, world  # noqa: E402
from vuckfield.region import REGIONS_DIR, Region  # noqa: E402

OUT = REGIONS_DIR.parent / "build" / "street_ground"
T15, T25 = np.tan(np.radians(15)), np.tan(np.radians(25))


def _lattice(k: int = 4) -> np.ndarray:
    pts = []
    for i in range(k):
        for j in range(k - i):
            pts.append(((i + 1 / 3) / k, (j + 1 / 3) / k))
            if i + j < k - 1:
                pts.append(((i + 2 / 3) / k, (j + 2 / 3) / k))
    return np.array([(1 - a - b, a, b) for a, b in pts])


BARY = _lattice()  # 16 points inside a face


class _Stop(Exception):
    pass


def capture(rid: str) -> None:
    """The build's inputs to streets.shape: the region, its ground beyond (as it was), the street plan, the world, and
    the vertices no shaping may raise; and the plan's own inputs (`plan_args`, `plan_kwargs`), to plan it again."""
    seen = {}
    init, level, planner = meshes.GroundBeyond.__init__, streets.shape, streets.plan

    def remember(self, *a, **k):
        init(self, *a, **k)
        seen["beyond"] = self

    def plan(*a, **k):
        seen["plan_args"], seen["plan_kwargs"] = a, k
        return planner(*a, **k)

    def grab(grid, plan, world_area=None, spare=None, walls=None):
        b = seen["beyond"]
        assert b.grid is grid
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{rid}.pkl").write_bytes(pickle.dumps({"region": b.region, "beyond": b, "plan": plan,
                                                        "world_area": world_area, "spare": spare, "walls": walls,
                                                        "plan_args": seen["plan_args"],
                                                        "plan_kwargs": seen["plan_kwargs"]}))
        raise _Stop

    meshes.GroundBeyond.__init__, streets.shape, streets.plan = remember, grab, plan
    try:
        build.build(rid, out_dir=OUT / "tmp" / rid)
    except _Stop:
        pass
    finally:
        meshes.GroundBeyond.__init__, streets.shape, streets.plan = init, level, planner


def shape(d: dict, only_graded: bool) -> tuple[np.ndarray, object]:
    """(the heights as build.py makes them, the ground the kerbs read)."""
    region, beyond, plan, area = d["region"], d["beyond"], d["plan"], d["world_area"]
    if only_graded:
        return streets.graded(beyond.grid, plan, beyond, area), beyond
    level, Z = streets.shape(beyond.grid, plan, area, d.get("spare"), d.get("walls"))
    return Z, meshes.regraded(region, beyond, level)[1]


def _surface(beyond, Z, region) -> meshes.TerrainSurface:
    return meshes.regraded(region, beyond, Z)[0]


def _slopes(T: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(horizontal area, tan of the slope) of faces T (k, 3, 3)."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    return 0.5 * np.abs(n[:, 2]), np.hypot(n[:, 0], n[:, 1]) / np.maximum(np.abs(n[:, 2]), 1e-12)


def _kerbs(plan, region):
    """(a point 0.5 m into the road, one 0.5 m out on the paving, length m, (k, 2) which ring and how far along it)
    every 0.5 m along carriageway edges with paving drawn beside them (`paved`, not a band left undrawn, #85), inside
    the region, in order along each ring."""
    rings = [r for p in streets._polygons(plan.roads_near) for r in [p.exterior, *p.interiors]]
    segs, where = [], []
    for i, r in enumerate(rings):
        c = np.asarray(shapely.segmentize(r, 0.5).coords)
        s = np.stack([c[:-1], c[1:]], axis=1)
        d = np.linalg.norm(s[:, 1] - s[:, 0], axis=1)
        segs.append(s)
        where.append(np.column_stack([np.full(len(s), i), np.cumsum(d) - d / 2]))
    segs, where = np.concatenate(segs), np.concatenate(where)
    m, t = segs.mean(axis=1), segs[:, 1] - segs[:, 0]
    length = np.linalg.norm(t, axis=1)
    ok = (length > 1e-6) & (m[:, 0] > region.min_e + 1) & (m[:, 0] < region.max_e - 1) & (
        m[:, 1] > region.min_n + 1) & (m[:, 1] < region.max_n - 1)
    m, t, length, where = m[ok], t[ok] / length[ok, None], length[ok], where[ok]
    a, b = m + 0.5 * np.column_stack([-t[:, 1], t[:, 0]]), m - 0.5 * np.column_stack([-t[:, 1], t[:, 0]])
    pa, pb = shapely.contains_xy(plan.paved, *a.T), shapely.contains_xy(plan.paved, *b.T)
    ra, rb = shapely.contains_xy(plan.roads_near, *a.T), shapely.contains_xy(plan.roads_near, *b.T)
    one, two = pa & rb & ~pb & ~ra, pb & ra & ~pa & ~rb
    sel = one | two
    return (np.where(one[:, None], b, a)[sel], np.where(one[:, None], a, b)[sel], length[sel], where[sel])


SWING_M, SWING_WINDOW_M = 0.05, 2.0  # #75's done-when: no kerb's height swings by more than 5 cm within any 2 m


def kerb_swing(step: np.ndarray, where: np.ndarray) -> np.ndarray:
    """Each kerb point's swing: the range of the kerb's height (`step`) over the points of its ring within
    SWING_WINDOW_M / 2 of it along the ring (`where`: ring, metres along, as _kerbs). Deck crossings (a kerb over 1 m
    high or under -1 m) are left out (nan), and so are points no neighbour reaches. A closed ring's window does not
    wrap past its start, so the first and last metre of each ring count a little less."""
    key = where[:, 0] * 1e7 + where[:, 1]
    order = np.argsort(key, kind="stable")
    k, s = key[order], np.where(np.abs(step[order]) > 1.0, np.nan, step[order])
    lo, hi = np.searchsorted(k, k - SWING_WINDOW_M / 2), np.searchsorted(k, k + SWING_WINDOW_M / 2, side="right")
    out = np.full(len(k), np.nan)
    for i in range(len(k)):
        w = s[lo[i]:hi[i]]
        if not np.isnan(s[i]) and np.isfinite(w).sum() > 1:
            out[i] = np.nanmax(w) - np.nanmin(w)
    res = np.empty_like(out)
    res[order] = out
    return res


def measure(d: dict, only_graded: bool) -> tuple[dict, np.ndarray]:
    region, beyond, plan, area = d["region"], d["beyond"], d["plan"], d["world_area"]
    Z, kerb = shape(d, only_graded)
    Z0 = beyond.grid.Z
    U, G = _surface(beyond, Z0, region), _surface(beyond, Z, region)
    dz = Z - Z0
    E, N = np.meshgrid(beyond.grid.es, beyond.grid.ns)
    r = {"region": region.id, "moved_off_world": int(((np.abs(dz) > 1e-9) & ~shapely.contains_xy(area, E, N)).sum()),
         "raised_over_0.05": int((dz > 0.05).sum()), "lowered_over_0.05": int((dz < -0.05).sum()),
         "lowered_over_1.5": int((dz < -1.5).sum()),
         "raised_under_buildings_or_water": int(((dz > 1e-9) & d["spare"]).sum()) if d.get("spare") is not None else -1}
    # carriageway, landmark roads included
    v, f = streets.conform(shapely.union_all([plan.carriageway, *plan.landmarks.values()]), region, cdt=True)
    a, su = _slopes(np.dstack([v[f], U.sample(*v.T)[f]]))
    _, sg = _slopes(np.dstack([v[f], G.sample(*v.T)[f]]))
    big = a > 0.01  # slivers left out of the steepest
    r |= {"carriageway_m2": round(float(a.sum())),
          "carriageway_over_15_25": [round(float(a[sg > T15].sum()), 1), round(float(a[sg > T25].sum()), 1)],
          "carriageway_was_over_15_25": [round(float(a[su > T15].sum()), 1), round(float(a[su > T25].sum()), 1)],
          "carriageway_newly_over_15": round(float(a[(sg > T15) & (su <= T15)].sum()), 1),
          "carriageway_steepest_deg": round(float(np.degrees(np.arctan(sg[big].max()))), 1)}
    # paving: kerb heights from the ground as it was (U) and from the kerbs' ground as shaped
    v, f = streets.conform(plan.paved, region, cdt=True)
    lift = streets._ramped(v, streets.LIFT_PAVED_M, plan.band_ends)  # #89: lower at a band's end (none: older capture)
    kerbs = getattr(plan, "kerbed_near", None)  # #90: capped at a kerb only near those, as street_meshes draws it
    zu = np.minimum(U.sample(*v.T), streets.kerbside_cap(v, plan.roads_near, beyond, kerbs)) + lift
    zg = np.minimum(G.sample(*v.T), streets.kerbside_cap(v, plan.roads_near, kerb, kerbs)) + lift
    Tu, Tg = np.dstack([v[f], zu[f]]), np.dstack([v[f], zg[f]])
    a, su = _slopes(Tu)
    _, sg = _slopes(Tg)
    P = np.einsum("sk,tkd->tsd", BARY, Tg)
    depth = G.sample(P[..., 0], P[..., 1]) - P[..., 2]
    w = a[:, None] / len(BARY)
    c = Tg.mean(axis=1)
    path = ~shapely.contains_xy(streets.pavements(plan), c[:, 0], c[:, 1])
    k = np.unravel_index(np.argmax(depth), depth.shape)
    r |= {"paving_m2": round(float(a.sum())),
          "paving_under_0_0.3_1": [round(float((w * (depth > x)).sum()), 1) for x in (0.0, 0.3, 1.0)],
          "paving_deepest": [round(float(depth[k]), 2), round(float(P[k][0]), 1), round(float(P[k][1]), 1)],
          "paving_newly_over_1:3_1:2_1:1": [round(float(a[(sg > x) & (su <= x)].sum()), 1) for x in (1 / 3, 0.5, 1.0)],
          "paths_newly_over_1:3_1:2_1:1": [round(float(a[path & (sg > x) & (su <= x)].sum()), 1)
                                           for x in (1 / 3, 0.5, 1.0)],
          "paths_newly_over_30_35_40_deg": [round(float(a[path & (sg > x) & (su <= x)].sum()), 1)
                                            for x in np.tan(np.radians([30, 35, 40]))],
          "paths_10_deg_steeper": round(float(a[path & (np.degrees(np.arctan(sg)) > np.degrees(np.arctan(su)) + 10)]
                                              .sum()), 1)}
    # kerbs
    q_in, q_out, length, where = _kerbs(plan, region)
    road = G.sample(*q_in.T) + streets.LIFT_CARRIAGEWAY_M
    walk = (np.minimum(G.sample(*q_out.T), streets.kerbside_cap(q_out, plan.roads_near, kerb, kerbs))
            + streets._ramped(q_out, streets.LIFT_PAVED_M, plan.band_ends))
    step = walk - road
    swing = kerb_swing(step, where)
    worst = int(np.nanargmax(swing)) if np.isfinite(swing).any() else None
    r |= {"kerb_m": round(float(length.sum())),
          "kerb_off_0.1_below_road_over_0.4_m": [round(float(length[np.abs(step - streets.KERB_M) > 0.1].sum())),
                                                 round(float(length[step < 0].sum())),
                                                 round(float(length[step > 0.4].sum()))],
          "kerb_swing_over_0.05_0.1_m": [round(float(length[swing > x].sum())) for x in (SWING_M, 0.1)],
          "kerb_swing_worst": ([round(float(swing[worst]), 3), round(float(q_out[worst, 0]), 1),
                                round(float(q_out[worst, 1]), 1)] if worst is not None else [0.0, 0.0, 0.0])}

    # terrain inside the region
    def tri(Zr, s=region.mesh_spacing_m):
        za, zb, zc, zd = Zr[:-1, :-1], Zr[:-1, 1:], Zr[1:, :-1], Zr[1:, 1:]
        return np.concatenate([np.hypot(zb - za, zd - zb).ravel(), np.hypot(zd - zc, zc - za).ravel()]) / s
    tu, tg = tri(U.Z), tri(G.Z)
    cell = region.mesh_spacing_m ** 2 / 2
    r["terrain_newly_over_45_60_m2"] = [cell * int(((tg > x) & (tu <= x)).sum()) for x in (1.0, np.tan(np.radians(60)))]
    return r, Z


def summary(files: list[str]) -> None:
    for name in files:
        rows = [json.loads(line) for line in open(name) if line.startswith("{")]
        tot = {}
        for r in rows:
            for k, v in r.items():
                if k == "region":
                    continue
                if isinstance(v, list) and ("deepest" in k or "worst" in k):
                    tot[k] = max(tot.get(k, v), v)
                elif isinstance(v, list):
                    tot[k] = [x + y for x, y in zip(tot.get(k, [0] * len(v)), v)]
                elif "steepest" in k:
                    tot[k] = max(tot.get(k, 0), v)
                else:
                    tot[k] = tot.get(k, 0) + v
        print(f"== {name} ({len(rows)} regions)")
        for k, v in tot.items():
            print(f"  {k}: {[round(x, 1) for x in v] if isinstance(v, list) else round(v, 1)}")
        print("  paving under the ground, the most in one region (%):",
              max((round(100 * r["paving_under_0_0.3_1"][0] / r["paving_m2"], 3), r["region"]) for r in rows))


def seams(name: str) -> None:
    """Every pair of world regions that share an edge: their heights at each shared vertex on it."""
    heights = {}
    for rid in world.load_definition()["regions"]:
        z = Path(name).with_suffix(f".{rid}.npy")
        if z.exists():
            g = pickle.loads((OUT / f"{rid}.pkl").read_bytes())["beyond"].grid
            heights[rid] = (Region.load(rid), np.round(g.es, 3), np.round(g.ns, 3), np.load(z))
    worst = 0.0
    ids = sorted(heights)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            (ra, ea, na, za), (rb, eb, nb, zb) = heights[a], heights[b]
            for axis, va, vb in (("e", ra.max_e, rb.min_e), ("e", ra.min_e, rb.max_e), ("n", ra.max_n, rb.min_n),
                                 ("n", ra.min_n, rb.max_n)):
                if va != vb:
                    continue
                if axis == "e":
                    on = np.intersect1d(na[(na >= max(ra.min_n, rb.min_n)) & (na <= min(ra.max_n, rb.max_n))], nb)
                    if not len(on):
                        continue
                    d = np.abs(za[np.searchsorted(na, on), np.searchsorted(ea, va)]
                               - zb[np.searchsorted(nb, on), np.searchsorted(eb, va)])
                else:
                    on = np.intersect1d(ea[(ea >= max(ra.min_e, rb.min_e)) & (ea <= min(ra.max_e, rb.max_e))], eb)
                    if not len(on):
                        continue
                    d = np.abs(za[np.searchsorted(na, va), np.searchsorted(ea, on)]
                               - zb[np.searchsorted(nb, va), np.searchsorted(eb, on)])
                worst = max(worst, float(d.max()))
                print(f"  {a}|{b} {axis}={va}: {len(on)} vertices, largest |dz| {d.max():.2e} m")
    print("  largest |dz| on any seam:", f"{worst:.2e} m")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("regions", nargs="*")
    m = sub.add_parser("measure")
    m.add_argument("out")
    m.add_argument("regions", nargs="*")
    m.add_argument("--set", action="append", default=[], help="a streets constant, NAME=VALUE")
    m.add_argument("--only-graded", action="store_true")
    s = sub.add_parser("summary")
    s.add_argument("files", nargs="+")
    k = sub.add_parser("seams")
    k.add_argument("out")
    args = ap.parse_args(argv)
    every = world.load_definition()["regions"]
    if args.cmd == "capture":
        for rid in args.regions or every:
            capture(rid)
            print("captured", rid, flush=True)
    elif args.cmd == "measure":
        for kv in args.set:
            name, _, value = kv.partition("=")
            setattr(streets, name, type(getattr(streets, name))(float(value)))
        with open(args.out, "a") as out:
            for rid in args.regions or every:
                r, Z = measure(pickle.loads((OUT / f"{rid}.pkl").read_bytes()), args.only_graded)
                np.save(Path(args.out).with_suffix(f".{rid}.npy"), Z)
                out.write(json.dumps(r) + "\n")
                print(json.dumps(r), flush=True)
    elif args.cmd == "summary":
        summary(args.files)
    else:
        seams(args.out)


if __name__ == "__main__":
    main()
