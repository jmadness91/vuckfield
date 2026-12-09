"""#95 measures on captured building_meshes inputs, with the pipeline on sys.path (the lane's, or a copy's first).
usage: python -I measure_roofs.py <cap dir> <out json> [regions...]
- roof area by material as building_meshes assigns it (low slopes: felt / sheet), by kind;
- UVs: v at each slope's lowest corners on its wing's eave (0), v never below 0; course offsets at party walls;
- caps: buildings and creases capped, crease length, cap area; caps of two buildings overlapping in plan; caps over
  catslides and run-ons (#79, D73 examples); caps standing under their own roof (none by construction: checked)."""
import json
import math
import pickle
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely

from vuckfield import meshes, roofs, textures

cap, out = Path(sys.argv[1]), Path(sys.argv[2])
regions = sys.argv[3:] or sorted(p.stem for p in cap.glob("*.pkl"))
EXAMPLES = {"nursery-lane": [430027308, 430027303, 545931907], "new-town": [424502950],
            "harlands": [442957853, 442957842], "town-centre": [460204931], "ringles-cross": [874824086],
            "west-park": [424326289]}
COURSE = {"roof_clay": 0.11, "roof_slate": 0.2}


def kind_of(w, shops):
    if not meshes.has_windows(w):
        return "outbuilding"
    if meshes.is_shop(w, shops) or any(k in w.tags for k in meshes.COMMERCIAL):
        return "shop/business"
    return "house" if meshes._house_kind(w, shops) else "other"


def area(part):
    if not len(part.faces):
        return 0.0, 0.0
    t = part.verts[part.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return float(0.5 * np.linalg.norm(n, axis=1).sum()), float(0.5 * np.abs(n[:, 2]).sum())


R = {"area": defaultdict(float), "area_by_kind": defaultdict(lambda: defaultdict(float)),
     "low_buildings": Counter(), "uv": Counter(), "caps": defaultdict(float), "examples": {}, "party": [],
     "party_old": [], "party_group": [], "party_dz": [], "seconds": {}}
for reg in regions:
    t0 = time.time()
    d = pickle.load(open(cap / f"{reg}.pkl", "rb"))
    ways, region, surface, fitted = d["args"][:4]
    kw = d["kwargs"]
    shops, choices, seen = kw.get("shops") or frozenset(), kw.get("choices") or {}, kw.get("seen") or {}
    o = (region.origin_e, region.origin_n)
    cap_shapes = []
    info = {}
    for w in ways:
        roof = meshes.building_roof(w, surface, fitted)
        mat = choices[w.id][0] if w.id in choices else meshes.roof_material(w, roof, seen.get(w.id))
        k = kind_of(w, shops)
        g = roofs.building_part_groups(w.polygon(), roof, roof.ground - 0.5, o)
        low = "roof_metal" if (w.polygon().area > meshes.METAL_MIN_M2 and not meshes._house_kind(w, shops)) else "roof_felt"
        for name, part in ((mat, g["roof"]), ("roof_felt", g["roof_flat"]), (low, g["roof_low"])):
            a, _ = area(part)
            R["area"][name] += a
            R["area_by_kind"][k][name] += a
        if len(g["roof_low"].faces):
            R["low_buildings"][low] += 1
        # UVs of the tiled slopes: v >= 0, and 0 at each slope's eave line
        local, wings, faces = roofs._local_roof(w.polygon(), roof, o)
        for face, plane, wk in faces:
            gr = math.hypot(plane[1], plane[2])
            if gr < roofs.LOW_PITCH:
                continue
            ring = np.asarray(face.exterior.coords)[:-1]
            z = plane[0] + ring @ plane[1:]
            v = (z - (roof.ground + wings[wk].eave)) / (gr / math.sqrt(1 + gr * gr))
            R["uv"]["slopes"] += 1
            R["uv"]["v_below_0"] += int(v.min() < -1e-4)
            at_eave = np.abs(z - (roof.ground + wings[wk].eave)) < 1e-3
            R["uv"]["slopes_reaching_their_eave"] += int(at_eave.any())
            R["uv"]["eave_corners_off_0"] += int((np.abs(v[at_eave]) > 0.01).sum())
        caps = roofs.ridge_caps(w.polygon(), roof, o) if textures.ridge_of(mat) else roofs._caps([], [])
        slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [kk for _, _, kk in faces])
        cr = roofs._creases(slopes)
        crease_m = sum(float(np.hypot(*(p1 - p0))) for s in cr.values() for p0, p1 in s) / 2
        cap_m2, _ = area(caps)
        if textures.ridge_of(mat):
            R["caps"]["tiled_buildings"] += 1
            R["caps"]["with_caps"] += int(len(caps.faces) > 0)
            R["caps"]["with_creases"] += int(crease_m > 0)
            R["caps"]["crease_m"] += crease_m
            R["caps"]["cap_m2"] += cap_m2
        if len(caps.faces):
            # each cap vertex over its own roof: at least CAP_FOOT_M above the slope it stands on
            t = caps.verts[caps.faces]
            nz = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]
            tops = caps.faces[nz > 1e-9]
            if len(tops):
                pts = caps.verts[np.unique(tops)]
                z_roof = np.full(len(pts), -np.inf)
                for face, plane, _ in faces:
                    inside = shapely.covers(face.buffer(1e-4), shapely.points(pts[:, :2]))
                    z_roof[inside] = np.maximum(z_roof[inside], plane[0] + pts[inside, :2] @ plane[1:])
                ok = np.isfinite(z_roof)
                R["caps"]["top_vertices"] += int(ok.sum())
                R["caps"]["top_vertices_low"] += int((pts[ok, 2] < z_roof[ok] + roofs.CAP_FOOT_M - 2e-3).sum())
                R["caps"]["top_vertices_inside_a_higher_slope"] += int((pts[ok, 2] < z_roof[ok] - 1e-3).sum())
                if (pts[ok, 2] < z_roof[ok] - 0.05).any():
                    R["caps"]["buildings_with_a_cap_5cm_inside_a_slope"] += 1
                    R.setdefault("buried_ids", []).append(f"{reg} {w.id}")
                cap_shapes.append((w.id, shapely.union_all([shapely.Polygon(tt[:, :2]) for tt in caps.verts[tops]
                                                            if abs(shapely.Polygon(tt[:, :2]).area) > 1e-9])))
        if w.id in EXAMPLES.get(reg, []):
            R["examples"][f"{reg} {w.id}"] = {"shape": roof.shape, "wings": len(roof.wings),
                                               "crease_m": round(crease_m, 2), "cap_m2": round(cap_m2, 2),
                                               "material": mat}
        info[w.id] = (w, roof, mat, faces, wings)
    # caps of two buildings overlapping in plan
    if cap_shapes:
        tree = shapely.STRtree([s for _, s in cap_shapes])
        for i, (wid, s) in enumerate(cap_shapes):
            for j in tree.query(s):
                if j > i and s.intersection(cap_shapes[j][1]).area > 1e-4:
                    R["caps"]["overlapping_pairs"] += 1
    # courses at party walls: houses sharing one roof (D60 groups), at points along their shared outline, where both
    # slopes there fall the same way: the offset of their courses (new: v from each eave; old: from the origin line)
    roof_of = lambda w: info[w.id][1]  # noqa: E731
    for group in meshes.roof_pairs(ways, roof_of, shops):
        for a_i in range(len(group)):
            for b_i in range(a_i + 1, len(group)):
                A, B = info[group[a_i].id], info[group[b_i].id]
                shared = A[0].polygon().buffer(0.05).intersection(B[0].polygon().buffer(0.05))
                if shared.is_empty or A[2] not in COURSE:
                    continue
                c = np.asarray(shared.centroid.coords[0]) - np.asarray(o)
                vals = []
                for (wobj, roof, mat, faces, wings) in (A, B):
                    best = None
                    for face, plane, wk in faces:
                        if face.buffer(0.2).covers(shapely.Point(c)):
                            gr = math.hypot(plane[1], plane[2])
                            if gr < roofs.LOW_PITCH:
                                continue
                            z = plane[0] + c @ plane[1:]
                            down = -np.array(plane[1:]) / gr
                            sin = gr / math.sqrt(1 + gr * gr)
                            best = ((z - (roof.ground + wings[wk].eave)) / sin, -(c @ down) * math.sqrt(1 + gr * gr),
                                    down, z, sin)
                            break
                    vals.append(best)
                if None in vals or vals[0][2] @ vals[1][2] < math.cos(math.radians(5)):
                    continue
                course = COURSE[A[2]]
                e_ref = min(info[m.id][1].ground + info[m.id][1].eave for m in group)
                group_v = [(vv[3] - e_ref) / vv[4] for vv in vals]
                dv = (group_v[0] - group_v[1]) % course
                R["party_group"].append(min(dv, course - dv) / course)
                R["party_dz"].append(abs(vals[0][3] - vals[1][3]))
                for key, idx in (("party", 0), ("party_old", 1)):
                    dv = (vals[0][idx] - vals[1][idx]) % course
                    R[key].append(min(dv, course - dv) / course)
    R["seconds"][reg] = round(time.time() - t0, 1)
    print(reg, "done", R["seconds"][reg], flush=True)


def q(x):
    x = np.asarray(x)
    return {"n": len(x), "share_within_0.1_course": round(float((x < 0.1).mean()), 3) if len(x) else None,
            "median": round(float(np.median(x)), 3) if len(x) else None}


res = {"area_m2": {k: round(v) for k, v in R["area"].items()},
       "area_by_kind": {k: {m: round(a) for m, a in v.items()} for k, v in R["area_by_kind"].items()},
       "low_buildings": dict(R["low_buildings"]), "uv": dict(R["uv"]),
       "caps": {k: round(v, 1) for k, v in R["caps"].items()}, "examples": R["examples"],
       "buried_ids": R.get("buried_ids", [])[:30],
       "party_course_offset_new": q(R["party"]), "party_course_offset_old": q(R["party_old"]),
       "party_course_offset_group_eave": q(R["party_group"]),
       "party_height_step_m": {"median": round(float(np.median(R["party_dz"])), 3) if R["party_dz"] else None,
                               "share_under_1cm": round(float((np.asarray(R["party_dz"]) < 0.01).mean()), 3)
                               if R["party_dz"] else None},
       "seconds": R["seconds"]}
out.write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
