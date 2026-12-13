"""Reviewer #127 step 3: the faces streets._drawn's sliver_free drops from paved_meshes' meshes, by material, on the
captured inputs, from a given pipeline (run once with main's, once with the change's).

usage: python -I slivers.py <pipeline dir> <cap dir> <region> [...]
Per material mesh: faces dropped, their area, and how many have an edge under 2 mm (MIN_EDGE_M) vs only thin."""
import pickle
import sys
from pathlib import Path

import numpy as np

pipe, cap = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(pipe))
import vuckfield  # noqa: E402
from vuckfield import streets  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(pipe.resolve()), vuckfield.__file__
real_drawn = streets._drawn
log = []


def drawn(parts, material):
    import trimesh
    vs, fs, n = [], [], 0
    for v, f, uv in parts:
        if not len(f):
            continue
        vs.append(v)
        fs.append(f + n)
        n += len(v)
    if fs:
        m = trimesh.Trimesh(np.vstack(vs), np.vstack(fs), process=False)
        keep = streets.sliver_free(m.triangles, m.area_faces)
        up = m.face_normals[:, 2] > 0.5
        t = m.triangles[~keep]
        e = np.linalg.norm(np.roll(t, -1, axis=1) - t, axis=2)
        log.append((material, int((~keep & up).sum()), int((~keep & ~up).sum()), float(m.area_faces[~keep & up].sum()),
                    int((e.min(axis=1) < streets.MIN_EDGE_M)[up[~keep]].sum())))
    return real_drawn(parts, material)


streets._drawn = drawn
for rid in sys.argv[3:]:
    d = pickle.loads((cap / f"{rid}.pkl").read_bytes())
    plan = streets.plan(*d["plan_args"], **d["plan_kwargs"])
    log.clear()
    streets.paved_meshes(plan, d["sm_args"][1], d["sm_args"][2], kerb_ground=d["sm_kwargs"].get("kerb_ground"))
    print(rid, pipe.parent.name, "; ".join(f"{m}: dropped tops {a} (area {ar:.2e} m2, {short} with an edge < 2 mm), "
                                           f"skirts {b}" for m, a, b, ar, short in log))
