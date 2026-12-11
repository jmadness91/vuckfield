"""Whole-town roof check: how well every building's roof fits the LIDAR, and whether complex roofs draw cleanly.
Run it before and after any change to roof fitting (lesson 2026-12-07: one building's fix moved hundreds of others).

Usage (from pipeline/):
  python tools/roof_report.py fit out.json [--osm] [--alone] [region ...]  # per building: shape, wings, rms vs LIDAR,
                                                            # ledges (default: all regions; --osm: OSM's outlines, D44;
                                                            # --alone: each roof as fitted alone, before #96 shares a
                                                            # semi's or a terrace's gable among its houses)
  python tools/roof_report.py compare before.json after.json # per region: complex count, rms, better / worse, ledges
  python tools/roof_report.py defects [region ...]           # roofs of 2+ wings: triangles drawn twice, cracks

rms: the drawn roof against the LIDAR samples the fit uses (DSM - DTM inside the footprint, roof samples only),
residuals capped at 1 m (trees, chimneys). Typical on 2026-12-07 (D30): 0.323 / 0.360 / 0.392 m, sample-weighted.
cover: the share of the footprint's samples that stand on raised LIDAR (roof); an outline over a garden has less.
ledges: pitched wing ends that stop wings.LEDGE_M short of the outline with no pitched wing over the gap, so the flat base
shows there as a step (D50). They lie in the rim the fit never samples, so rms does not see them.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # this checkout's pipeline, not the venv's install

from vuckfield import align, build, meshes, osm, outlines, roofs, sources, wings
from vuckfield.align import footprint_samples
from vuckfield.region import REGIONS_DIR, Region
from vuckfield.terrain import Terrain


UNSEEN: dict[str, set[int]] = {}  # per region: the outlines the 2020 point cloud does not see (region_buildings)
SHIFTS: dict[str, dict] = {}       # per region: offset outlines' recorded shifts, where their roofs are sampled (#52)
SHOPS: dict[str, frozenset] = {}   # per region: buildings with a shop point inside (as the build reads them: #63, #96)
TOPS: dict[str, object] = {}       # per region: the point cloud's see-through tops (outlines.PointTops or None, #59)
REPLACED: dict[str, set[int]] = {}  # per region: outlines standing in a larger building the point cloud saw (D59.2)
HIDDEN_SHARE = 0.1    # a roof hides a higher wing (hidden()) over more than this share of it
STEP_IN_M = 0.3       # a wing's end this far (or more) inside a higher wing's box stands on its roof (steps())
STEP_M = 0.3          # a face on a higher roof this tall is a step (compare)


def ledges(roof, poly) -> list[tuple[int, float]]:
    """The roof's ledges (D50, wings.ledges): pitched wing ends that stop wings.LEDGE_M short of the outline, no pitched
    wing over the gap. (pitched wing index, gap in m)."""
    return wings.ledges(roof.wings, poly)


def hidden(roof) -> float:
    """#61: the largest share of a pitched wing's box over which a lower wing (ridge 0.3 m lower or more) whose box
    holds it (95 % of it, within 0.5 m) stands more than 0.3 m above its roof: a lean-to or a flat roof run on under a
    hip, hiding its eaves (new-town 424502977 under D50)."""
    worst = 0.0
    for hi in roof.wings:
        if hi.shape == "flat":
            continue
        f = hi.frame
        u, v, c = np.array([f.ux, f.uy]), np.array([-f.uy, f.ux]), np.array([f.cx, f.cy])
        A, B = np.meshgrid(np.linspace(-f.hl, f.hl, 25), np.linspace(-f.hw, f.hw, 25))
        p = c + np.outer(A.ravel(), u) + np.outer(B.ravel(), v)
        zh = roofs._wing_z(hi, roof.ground, p[:, 0], p[:, 1])
        for lo in roof.wings:
            if lo is hi or hi.ridge < lo.ridge + 0.3:
                continue
            a2, b2 = lo.frame.to_ab(p[:, 0], p[:, 1])
            if ((np.abs(a2) <= lo.frame.hl + 0.5) & (np.abs(b2) <= lo.frame.hw + 0.5)).mean() < 0.95:
                continue  # the lower wing's box does not hold the higher one's: a cross wing, valleys
            worst = max(worst, float((roofs._wing_z(lo, roof.ground, p[:, 0], p[:, 1]) > zh + 0.3).mean()))
    return round(worst, 3)


def steps(roof, poly) -> tuple[float, str]:
    """#70: the highest face a wing's end draws standing on a higher pitched wing's roof. Where a wing's end lies
    STEP_IN_M or more inside the box of a pitched wing whose ridge is 0.3 m higher or more, inside the outline: how far
    the wing stands there above the roof drawn just past its end (the other wings' envelope). A cross gable run on to
    the main ridge draws none (valleys); a wing stopped at the other's eave line is not inside its box; a lean-to
    stopped part-way up a hip's end slope draws one (new-town 424502977 under D62: 1.4 m). (metres, the wing's shape);
    (0, "") for none."""
    ws = roof.wings
    worst, kind = 0.0, ""
    for lo in ws:
        f = lo.frame
        u, v, c = np.array([f.ux, f.uy]), np.array([-f.uy, f.ux]), np.array([f.cx, f.cy])
        his = [k for k in ws if k is not lo and k.shape != "flat" and k.ridge >= lo.ridge + 0.3]
        if not his:
            continue
        for d, half, along_half in ((u, f.hl, f.hw), (-u, f.hl, f.hw), (v, f.hw, f.hl), (-v, f.hw, f.hl)):
            perp = v if abs(d @ u) > 0.5 else u
            p = c + d * half + np.outer(np.linspace(-0.95, 0.95, 39) * along_half, perp)
            p_in, p_out = p - d * 0.02, p + d * 0.02
            on = shapely.contains_xy(poly, p_out[:, 0], p_out[:, 1])
            on &= np.any([(np.abs(a) <= k.frame.hl - STEP_IN_M + 1e-6) & (np.abs(b) <= k.frame.hw - STEP_IN_M + 1e-6)
                          for k in his for a, b in [k.frame.to_ab(p[:, 0], p[:, 1])]], axis=0)  # the end itself
            if not on.any():
                continue
            env = np.full(len(p), -np.inf)
            for k in ws:
                if k is lo:
                    continue
                a, b = k.frame.to_ab(p_out[:, 0], p_out[:, 1])
                m = (np.abs(a) <= k.frame.hl + 1e-6) & (np.abs(b) <= k.frame.hw + 1e-6)
                env[m] = np.maximum(env[m], roofs._wing_z(k, roof.ground, p_out[m, 0], p_out[m, 1]))
            z = roofs._wing_z(lo, roof.ground, p_in[:, 0], p_in[:, 1])
            if float((z - env)[on].max()) > worst:
                worst, kind = float((z - env)[on].max()), lo.shape
    return round(worst, 3), kind


def region_buildings(region_id: str, redraw: bool = True):
    """The region's buildings as the build sees them (OSM warped onto the LIDAR, outlines the point cloud shows are
    wrong redrawn from it unless `redraw` is false), with its DTM and DSM. With `redraw`, UNSEEN[region_id] then holds
    the outlines the point cloud does not see, for roofs.fit_roof's `seen` (as the build passes it), and SHIFTS[region_id]
    the offset outlines' shifts, for its `shift`, TOPS[region_id] the see-through tops, for its `tops`, and
    REPLACED[region_id] the outlines standing in a larger building (outlines.RUNS_ON), for its `replaced`; without,
    they are left as a call with `redraw` set them (fit --osm alone: none, so 2020 shells are fitted flat)."""
    region = Region.load(region_id)
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
    ways = osm.read_ways(sources.fetch_osm(region))
    owned = {w.id for w in osm.buildings(ways, region)}
    field, _ = build.shift_field(region, build.region_alignment(region, data=(ways, dtm, dsm)))
    ways = align.warp_ways(ways, field, densify_if=lambda w: "highway" in w.tags)
    raw = np.array(osm.read_shop_points(sources.fetch_osm(region)), dtype=float).reshape(-1, 2)
    sdx, sdy = field.at(raw[:, 0], raw[:, 1])
    shop_points = list(zip((raw[:, 0] + sdx).tolist(), (raw[:, 1] + sdy).tolist()))
    if redraw:  # outlines redrawn from the point cloud, as the build does (D44), refusing stale point classes as it does
        pc = outlines.load(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
        checks = outlines.check_all(ways, pc, meshes.road_width)
        ways = outlines.apply(ways, checks)
        UNSEEN[region_id] = {wid for wid, k in checks.items() if k.verdict == "not-seen"}
        SHIFTS[region_id] = outlines.offset_shifts(checks)
        TOPS[region_id] = outlines.load_tops(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
        REPLACED[region_id] = {wid for wid, k in checks.items() if (k.verdict, k.why) == ("rejected", outlines.RUNS_ON)}
    mine = [w for w in ways if w.id in owned]
    SHOPS[region_id] = build._buildings_containing(mine, shop_points)
    return region, dtm, dsm, mine


def region_roofs(region_id: str, ways, dtm, dsm, alone: bool = False) -> dict:
    """Every building's roof as the build fits it (roofs.fit_roof), by way id; then, unless `alone`, the houses of a
    semi or a terrace sharing their gable (#96, meshes.shared_roofs: this region's houses only; the build also matches
    the houses across a seam, #69)."""
    out, shifts = {}, SHIFTS.get(region_id, {})
    for w in ways:
        r = roofs.fit_roof(w, dtm, dsm, w.id not in UNSEEN.get(region_id, ()), shifts.get(w.id, (0.0, 0.0)),
                           TOPS.get(region_id), replaced=w.id in REPLACED.get(region_id, ()))
        if r is not None:
            out[w.id] = r
    if not alone:
        out.update(meshes.shared_roofs(ways, out, dtm, dsm, shifts, SHOPS.get(region_id, frozenset())))
    return out


def roof_rms(way, roof, dtm, dsm, shift=(0.0, 0.0)) -> tuple[float, int, float] | None:
    poly = way.polygon()
    dx, dy = roofs._local_offset(way, dtm, dsm, shift)
    pts = footprint_samples(way, inset=roofs.FIT_INSET_M)
    if len(pts) < 24:
        pts = footprint_samples(way, inset=0.5)
    if len(pts) < 6:
        return None
    h = dsm.sample(pts[:, 0] + dx, pts[:, 1] + dy) - dtm.sample(pts[:, 0] + dx, pts[:, 1] + dy)
    keep = h > roofs.ROOF_SAMPLE_MIN_M
    cover = float(keep.mean())
    if keep.sum() < 6:
        return None
    px, py, h = pts[keep, 0], pts[keep, 1], h[keep]
    wings = roof.wings or (roofs.Wing(roofs.Frame.of(poly), roof.shape, roof.eave, roof.rise),)
    z = np.full(len(px), -np.inf)
    for k in wings:
        m = np.ones(len(px), bool)
        if len(wings) > 1:
            a, b = k.frame.to_ab(px, py)
            m = (np.abs(a) <= k.frame.hl + 1e-6) & (np.abs(b) <= k.frame.hw + 1e-6)
        z[m] = np.maximum(z[m], roofs._wing_z(k, roof.ground, px[m], py[m]) - roof.ground)
    z[~np.isfinite(z)] = roof.eave
    return float(np.sqrt(np.mean(np.minimum((z - h) ** 2, 1.0)))), int(len(h)), cover


def fit(out_path: str, region_ids: list[str], redraw: bool = True, alone: bool = False) -> None:
    out = {}
    for rid in region_ids:
        _, dtm, dsm, ways = region_buildings(rid, redraw)
        t0 = time.time()
        fits = region_roofs(rid, ways, dtm, dsm, alone)
        for w in ways:
            shift = SHIFTS.get(rid, {}).get(w.id, (0.0, 0.0))
            r = fits.get(w.id)
            rms = r and roof_rms(w, r, dtm, dsm, shift)
            if rms:
                out[f"{rid}/{w.id}"] = dict(shape=r.shape, wings=len(r.wings), rms=rms[0], n=rms[1], cover=rms[2],
                                            area=w.polygon().area,
                                            kinds=[k.shape for k in r.wings], eaves=[k.eave for k in r.wings],
                                            ridges=[k.ridge for k in r.wings],
                                            ledges=ledges(r, w.polygon()) if r.wings else [],
                                            hidden=hidden(r), **dict(zip(("steps", "step_wing"), steps(r, w.polygon()))))
        print(f"{rid}: {sum(k.startswith(rid + '/') for k in out)} buildings fitted in {time.time() - t0:.0f} s")
    with open(out_path, "w") as f:
        json.dump(out, f)


def compare(a_path: str, b_path: str) -> None:
    A, B = json.load(open(a_path)), json.load(open(b_path))
    for rid in sorted({k.split("/")[0] for k in A} & {k.split("/")[0] for k in B}):
        ks = [k for k in A if k.startswith(rid + "/") and k in B]
        ra, rb = (np.array([X[k]["rms"] for k in ks]) for X in (A, B))
        n = np.array([A[k]["n"] for k in ks])
        weighted = lambda r: np.sqrt((n * r ** 2).sum() / n.sum())
        complex_ = [sum(X[k]["shape"] == "complex" for k in ks) for X in (A, B)]
        worse = sorted(ks, key=lambda k: A[k]["rms"] - B[k]["rms"])[:5]
        print(f"{rid}: complex {complex_[0]} -> {complex_[1]}; rms sample-weighted {weighted(ra):.3f} -> "
              f"{weighted(rb):.3f}; better by > 0.1 m: {(rb < ra - 0.1).sum()}, worse: {(rb > ra + 0.1).sum()}")
        moved = [k for k in ks if "area" in A[k] and "area" in B[k] and abs(A[k]["area"] - B[k]["area"]) > 1e-3]
        if moved:  # outlines that differ between the two runs (redrawn from the point cloud, D44)
            ca, cb = (np.mean([X[k]["cover"] for k in moved]) for X in (A, B))
            sa, sb = (np.array([X[k]["rms"] for k in moved]) for X in (A, B))
            print(f"   {len(moved)} outlines differ: roof cover {ca:.2f} -> {cb:.2f}; their rms mean {sa.mean():.3f} -> "
                  f"{sb.mean():.3f}, better by > 0.1 m {(sb < sa - 0.1).sum()}, worse by > 0.1 m {(sb > sa + 0.1).sum()}; "
                  f"complex {sum(A[k]['shape'] == 'complex' for k in moved)} -> {sum(B[k]['shape'] == 'complex' for k in moved)}")
        print("   most worse:", [(k.split("/")[1], round(A[k]["rms"], 2), round(B[k]["rms"], 2), B[k]["shape"])
                                  for k in worse if B[k]["rms"] > A[k]["rms"] + 0.05])
        if all("kinds" in X[k] for X in (A, B) for k in ks):
            print("   complex roofs that are two lean-tos (median eave difference, ridges > 0.3 m apart): "
                  + " -> ".join(_lean_to_pairs(X, ks) for X in (A, B)))
        if not all("ledges" in X[k] and "hidden" in X[k] for X in (A, B) for k in ks):
            print("   ledges and hidden wings: n/a (a fit from before they were recorded; refit both)")
        if all("ledges" in X[k] for X in (A, B) for k in ks):
            gained = [k.split("/")[1] for k in ks if len(B[k]["ledges"]) > len(A[k]["ledges"])]
            print(f"   roofs with a ledge (D50): {sum(bool(A[k]['ledges']) for k in ks)} -> "
                  f"{sum(bool(B[k]['ledges']) for k in ks)}; gaining one: {len(gained)} {gained[:8]}")
        if all("hidden" in X[k] for X in (A, B) for k in ks):
            hid = [[k for k in ks if X[k]["hidden"] > HIDDEN_SHARE] for X in (A, B)]
            new = [k.split("/")[1] for k in hid[1] if k not in hid[0]]
            print(f"   roofs hiding a higher wing (#61, over > {HIDDEN_SHARE:.0%} of it): {len(hid[0])} -> {len(hid[1])}; "
                  f"new: {len(new)} {new[:8]}")
        if all("steps" in X[k] for X in (A, B) for k in ks):
            st = [[k for k in ks if X[k]["steps"] > STEP_M] for X in (A, B)]
            new = [k.split("/")[1] for k in st[1] if k not in st[0]]
            sheds = [sum(X[k].get("step_wing", "").startswith("shed") for k in s) for X, s in zip((A, B), st)]
            print(f"   roofs with a wing's end standing more than {STEP_M} m on a higher roof (#70): {len(st[0])} -> "
                  f"{len(st[1])} (a lean-to's: {sheds[0]} -> {sheds[1]}); new: {len(new)} {new[:8]}")


def _lean_to_pairs(X: dict, ks: list[str]) -> str:
    """Complex roofs that are just two lean-tos (#31: often one gable whose ridge is off the middle)."""
    pairs = [X[k] for k in ks if X[k]["shape"] == "complex" and X[k]["kinds"] in (["shed"] * 2, ["shed_x"] * 2,
                                                                                    ["shed", "shed_x"], ["shed_x", "shed"])]
    if not pairs:
        return "0"
    de = np.median([abs(p["eaves"][0] - p["eaves"][1]) for p in pairs])
    steps = sum(abs(p["ridges"][0] - p["ridges"][1]) > 0.3 for p in pairs)
    return f"{len(pairs)} ({de:.2f} m, {steps})"


def defects(region_ids: list[str]) -> None:
    """Triangles over 0.01 m^2 drawn twice, and cracks: open edges no other open edge closes within 1 mm."""
    import trimesh
    for rid in region_ids:
        region, dtm, dsm, ways = region_buildings(rid)
        origin = (region.origin_e, region.origin_n)
        n = dup_total = crack_total = 0
        bad = []
        fits = region_roofs(rid, ways, dtm, dsm)
        for w in ways:
            r = fits.get(w.id)
            if r is None or len(r.wings) < 2:  # complex roofs, and gables drawn as two lean-tos (#31)
                continue
            n += 1
            poly = w.polygon()
            part = roofs.Part.join(list(roofs.building_part_groups(poly, r, r.ground - 0.5, origin,
                                                                   floor_z=r.ground).values()))
            tri = part.verts[part.faces]
            area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
            keep = area > 1e-8
            keys = [tuple(sorted(map(tuple, np.round(t, 3)))) for t in tri[keep]]
            seen = Counter(keys)
            dup = sum(a for k, a in zip(keys, area[keep]) if seen[k] > 1 and a > 0.01) / 2
            m = trimesh.Trimesh(part.verts, part.faces[keep], process=False)
            m.merge_vertices(digits_vertex=5)
            count = Counter(map(tuple, np.sort(m.edges, axis=1)))
            segs = [shapely.LineString(m.vertices[list(k)]) for k, c in count.items() if c == 1]
            crack = 0.0
            if segs:
                tree = shapely.STRtree(segs)
                for i, s in enumerate(segs):
                    others = [segs[j] for j in tree.query(s.buffer(1e-3)) if j != i]
                    covered = s.intersection(shapely.union_all(others).buffer(1e-3)).length if others else 0.0
                    crack += max(s.length - covered, 0.0)
            dup_total += dup
            crack_total += crack
            if dup > 0.01 or crack > 0.01:
                bad.append((w.id, round(dup, 3), round(crack, 3)))
        print(f"{rid}: {n} roofs of several wings; drawn twice {dup_total:.2f} m^2, cracks {crack_total:.2f} m; "
              f"{len(bad)} buildings with any: {bad[:6]}")


if __name__ == "__main__":
    cmd, rest = sys.argv[1], sys.argv[2:]
    every = [p.stem for p in sorted(REGIONS_DIR.glob("*.json"))]
    if cmd == "fit":
        osm_only, alone = "--osm" in rest, "--alone" in rest
        rest = [r for r in rest if r not in ("--osm", "--alone")]
        fit(rest[0], rest[1:] or every, redraw=not osm_only, alone=alone)
    elif cmd == "compare":
        compare(*rest)
    elif cmd == "defects":
        defects(rest or every)
    else:
        sys.exit(__doc__)
