"""Sample a built glb at BNG points: the highest face over each point (barycentric, faces filtered to a box)."""
import json
import numpy as np, trimesh

def load(region_dir, name, node=None):
    m = json.load(open(f"{region_dir}/manifest.json"))
    o = m["coordinates"]["origin_bng"]
    sc = trimesh.load(f"{region_dir}/{name}", force="scene")
    out = []
    for nname in sc.graph.nodes_geometry:
        tf, geom = sc.graph[nname]
        if node and node not in nname: continue
        mm = sc.geometry[geom].copy(); mm.apply_transform(tf)
        out.append((nname, mm))
    return o, out

class Surf:
    def __init__(self, o, meshes, box):
        e0, n0, e1, n1 = box
        tris = []
        for mesh in (meshes if isinstance(meshes, list) else [meshes]):
            v = mesh.vertices
            T = v[mesh.faces]  # (F,3,3) x, y(up), z(-north)
            E = T[:, :, 0] + o["e"]; N = -T[:, :, 2] + o["n"]; Z = T[:, :, 1]
            keep = (E.max(1) > e0) & (E.min(1) < e1) & (N.max(1) > n0) & (N.min(1) < n1)
            tris.append(np.stack([E[keep], N[keep], Z[keep]], axis=2))
        self.T = np.concatenate(tris)  # (F,3,3): e, n, z
        self.bb = np.stack([self.T[:, :, 0].min(1), self.T[:, :, 0].max(1), self.T[:, :, 1].min(1), self.T[:, :, 1].max(1)], 1)
    def __call__(self, e, n):
        e = np.atleast_1d(np.asarray(e, float)).ravel(); n = np.atleast_1d(np.asarray(n, float)).ravel()
        out = np.full(len(e), np.nan)
        for i, (x, y) in enumerate(zip(e, n)):
            c = np.flatnonzero((self.bb[:, 0] <= x + 1e-9) & (self.bb[:, 1] >= x - 1e-9) & (self.bb[:, 2] <= y + 1e-9) & (self.bb[:, 3] >= y - 1e-9))
            if not len(c): continue
            T = self.T[c]
            a, b, cc = T[:, 0], T[:, 1], T[:, 2]
            v0 = b[:, :2] - a[:, :2]; v1 = cc[:, :2] - a[:, :2]; v2 = np.array([x, y]) - a[:, :2]
            den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
            ok = np.abs(den) > 1e-12
            den = np.where(ok, den, 1)
            l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
            l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
            l0 = 1 - l1 - l2
            ins = ok & (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
            if ins.any():
                z = l0 * a[:, 2] + l1 * b[:, 2] + l2 * cc[:, 2]
                out[i] = z[ins].max()
        return out
