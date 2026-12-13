"""Reviewer #127 step 3, town's question b: near a point, which chain the paving's faces are laid along (the change's
built roads.glb; chain by flags._Chains.nearest at each face's centroid, as flags.lay) and what ways make that chain.

usage: python -I probe_spot.py <tip pipeline> <cap dir> <change regions root> <region> <e> <n> [radius]"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

pipe, cap, root, rid = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
e0, n0 = float(sys.argv[5]), float(sys.argv[6])
rad = float(sys.argv[7]) if len(sys.argv) > 7 else 15.0
sys.path.insert(0, str(pipe))
import vuckfield  # noqa: E402
from vuckfield import flags, meshes, streets  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(pipe.resolve()), vuckfield.__file__
d = pickle.loads((cap / f"{rid}.pkl").read_bytes())
roads = d["plan_args"][0]
plan = streets.plan(*d["plan_args"], **d["plan_kwargs"])
chains = flags.chains(plan.guides)
ch = flags._Chains(chains)
o = json.loads((root / rid / "manifest.json").read_text())["coordinates"]["origin_bng"]
scene = trimesh.load(root / rid / "roads.glb", force="scene", process=False)
P, F, Q, n = [], [], [], 0
for g in scene.geometry.values():
    if getattr(g.visual.material, "name", "") != "M_paving":
        continue
    up = g.face_normals[:, 1] > 0.5
    v = np.asarray(g.vertices, float)
    P.append(np.column_stack([v[:, 0] + o["e"], o["n"] - v[:, 2]]))
    F.append(np.asarray(g.faces)[up] + n)
    Q.append(np.asarray(g.visual.uv) * 2.7)
    n += len(v)
P, F, Q = np.vstack(P), np.vstack(F), np.vstack(Q)
cen = P[F].mean(axis=1)
near = np.hypot(cen[:, 0] - e0, cen[:, 1] - n0) < rad
if not near.any():
    print("no paving within", rad, "m")
    sys.exit()
fc, sc = ch.nearest(cen[near])
u1, u2 = P[F[near, 1]] - P[F[near, 0]], P[F[near, 2]] - P[F[near, 0]]
area = np.abs(u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]) / 2
# each face's u direction in plan: the gradient of u
X = np.stack([u1, u2], axis=2)
U = np.stack([Q[F[near, 1]] - Q[F[near, 0]], Q[F[near, 2]] - Q[F[near, 0]]], axis=2)
ok = area > 1e-6
J = np.full((len(area), 2, 2), np.nan)
J[ok] = U[ok] @ np.linalg.inv(X[ok])
for c in np.unique(fc):
    p, half, kind = chains[c]
    line = shapely.LineString(p)
    ways = [w for w in roads if meshes.road_width(w) is not None
            and shapely.LineString(w.coords).buffer(0.05).intersection(line).length > 0.5]
    tags = sorted({(w.tags.get("highway"), w.tags.get("service"), w.tags.get("footway"), w.tags.get("name")) for w in ways},
                  key=str)
    k = fc == c
    gu = J[k & ok, 0]
    ang = np.degrees(np.arctan2(gu[:, 1], gu[:, 0])) % 180
    print(f"chain {c} {kind} half {half}: paving {area[k].sum():.1f} m2 here; courses run at {np.median(ang):.0f} deg "
          f"(E=0; spread {np.percentile(ang, 10):.0f}-{np.percentile(ang, 90):.0f}); ways {tags[:4]}")
