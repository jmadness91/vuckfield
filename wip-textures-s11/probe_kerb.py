"""Reviewer #127 step 3: the paving's first course at the carriageway's kerb, on the change's built roads.glb, explained
by the chain each face is laid along (tip's flags on the captured plan inputs).

usage: python -I probe_kerb.py <tip pipeline> <cap dir> <change regions root> <region> [--where]

- kerb: an up-facing M_paving edge whose ends and middle lie within 1 mm of Streets.roads_near's outline;
- whole: v (metres) within 10 mm of a whole flag at both ends; parallel: |dv| / length < 0.02;
- per face: its chain (flags._Chains.nearest at its centroid, as flags.lay takes it), its kind and half width, and
  the kerb's distance from that chain less the half width (0: v is 0 at this kerb).
Also the paving's plan area by the kind of chain it is laid along."""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

pipe, cap, root, rid = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
sys.path.insert(0, str(pipe))
import vuckfield  # noqa: E402
from vuckfield import flags, streets  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(pipe.resolve()), vuckfield.__file__
d = pickle.loads((cap / f"{rid}.pkl").read_bytes())
plan = streets.plan(*d["plan_args"], **d["plan_kwargs"])
chains = flags.chains(plan.guides)
ch = flags._Chains(chains)
m = json.loads((root / rid / "manifest.json").read_text())
o = m["coordinates"]["origin_bng"]
scene = trimesh.load(root / rid / "roads.glb", force="scene", process=False)
P, F, Q = [], [], []
n = 0
for g in scene.geometry.values():
    if getattr(g.visual.material, "name", "") != "M_paving":
        continue
    up = g.face_normals[:, 1] > 0.5
    if not up.any():
        continue
    v = np.asarray(g.vertices, float)
    P.append(np.column_stack([v[:, 0] + o["e"], o["n"] - v[:, 2]]))
    F.append(np.asarray(g.faces)[up] + n)
    Q.append(np.asarray(g.visual.uv, float) * 2.7)
    n += len(v)
P, F, Q = np.vstack(P), np.vstack(F), np.vstack(Q)
cen = P[F].mean(axis=1)
fchain, _ = ch.nearest(cen)
kinds = np.array([k for _, _, k in chains])
halves = np.array([h for _, h, _ in chains])
u1, u2 = P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]
a = np.abs(u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]) / 2
print(f"{rid}: paving {a.sum():.1f} m2; laid along road chains {a[kinds[fchain] == 'road'].sum():.1f} m2, "
      f"foot chains {a[kinds[fchain] == 'foot'].sum():.1f} m2; chains {len(chains)} "
      f"(road {int((kinds == 'road').sum())}, foot {int((kinds == 'foot').sum())})")
kerb = plan.roads_near.boundary
E = np.column_stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).reshape(-1, 2)
face = np.repeat(np.arange(len(F)), 3)
on = (shapely.dwithin(kerb, shapely.points(P[E[:, 0]]), 1e-3) & shapely.dwithin(kerb, shapely.points(P[E[:, 1]]), 1e-3)
      & shapely.dwithin(kerb, shapely.points((P[E[:, 0]] + P[E[:, 1]]) / 2), 1e-3))
E, face = E[on], face[on]
L = np.linalg.norm(P[E[:, 1]] - P[E[:, 0]], axis=1)
va, vb = Q[E[:, 0], 1], Q[E[:, 1], 1]
wrap = lambda x: np.abs((x / flags.FLAG_M + 0.5) % 1 - 0.5) * flags.FLAG_M  # noqa: E731
whole = (wrap(va) < 0.01) & (wrap(vb) < 0.01)
par = np.abs(vb - va) / np.maximum(L, 1e-9) < 0.02
c = fchain[face]
mid = shapely.points((P[E[:, 0]] + P[E[:, 1]]) / 2)
resid = shapely.distance(ch.lines[c], mid) - halves[c]
print(f"  kerb {L.sum():.2f} m: first course whole {L[whole].sum():.2f} m ({L[whole].sum() / max(L.sum(), 1e-9):.1%}), "
      f"courses parallel {L[par].sum():.2f} m")
for kind in ("road", "foot"):
    k = kinds[c] == kind
    print(f"   laid along {kind}: {L[k].sum():.2f} m, whole {L[k & whole].sum():.2f} m")
k = kinds[c] == "road"
for lo, hi in ((0, 0.01), (0.01, 0.1), (0.1, 0.5), (0.5, 2), (2, 1e9)):
    s = k & (np.abs(resid) >= lo) & (np.abs(resid) < hi)
    print(f"   road chain, |kerb distance - half| in [{lo}, {hi}): {L[s].sum():.2f} m (whole {L[s & whole].sum():.2f})")
if "--where" in sys.argv:
    bad = ~whole
    order = np.argsort(-L * bad)
    for i in order[:15]:
        if not bad[i]:
            break
        q = (P[E[i, 0]] + P[E[i, 1]]) / 2
        print(f"   not whole at {q.round(2)} len {L[i]:.2f} v {va[i]:.3f},{vb[i]:.3f} chain {c[i]} {kinds[c[i]]} "
              f"half {halves[c[i]]} resid {resid[i]:+.3f}")
