"""Town's optional note on #127 step 3: how much paving is laid along a footway=crossing chain (a dropped kerb's
flags across the street), on the built roads.glb.

usage: python -I crossings.py <pipeline> <cap dir> <regions root> <region> [region ...]"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

pipe, cap, root = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(pipe))
import vuckfield  # noqa: E402
from vuckfield import flags, meshes, streets  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(pipe.resolve()), vuckfield.__file__
for rid in sys.argv[4:]:
    f = cap / f"{rid}.pkl"
    if not f.exists():
        print(rid, "no capture")
        continue
    d = pickle.loads(f.read_bytes())
    roads = d["plan_args"][0]
    plan = streets.plan(*d["plan_args"], **d["plan_kwargs"])
    chains = flags.chains(plan.guides)
    ch = flags._Chains(chains)
    xw = [shapely.LineString(w.coords) for w in roads
          if w.tags.get("footway") == "crossing" and meshes.road_width(w) is not None and len(w.coords) > 1]
    xs = shapely.union_all(xw) if xw else shapely.GeometryCollection()
    lines = [shapely.LineString(p) for p, _, _ in chains]
    print(f"{rid}: {len(xw)} crossing ways")
    o = json.loads((root / rid / "manifest.json").read_text())["coordinates"]["origin_bng"]
    scene = trimesh.load(root / rid / "roads.glb", force="scene", process=False)
    P, F, n = [], [], 0
    for g in scene.geometry.values():
        if getattr(g.visual.material, "name", "") != "M_paving":
            continue
        up = g.face_normals[:, 1] > 0.5
        v = np.asarray(g.vertices, float)
        P.append(np.column_stack([v[:, 0] + o["e"], o["n"] - v[:, 2]]))
        F.append(np.asarray(g.faces)[up] + n)
        n += len(v)
    if not P:
        print(rid, "no paving")
        continue
    P, F = np.vstack(P), np.vstack(F)
    cen = P[F].mean(axis=1)
    u1, u2 = P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]
    area = np.abs(u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]) / 2
    fc, _ = ch.nearest(cen)
    on = np.zeros(len(fc), bool)
    if not xs.is_empty:
        pts = shapely.points(cen)
        foot = np.array([chains[c][2] == "foot" for c in fc])
        for i in np.flatnonzero(foot):
            q = shapely.line_interpolate_point(lines[fc[i]], shapely.line_locate_point(lines[fc[i]], pts[i]))
            on[i] = shapely.distance(q, xs) < 0.05
    print(f"{rid}: paving {area.sum():.0f} m2; laid along a crossing {area[on].sum():.1f} m2")
    for c in np.unique(fc[on]):
        k = on & (fc == c)
        e, nn = (cen[k] * area[k, None]).sum(axis=0) / area[k].sum()
        print(f"   {e:.1f},{nn:.1f}: {area[k].sum():.2f} m2")
