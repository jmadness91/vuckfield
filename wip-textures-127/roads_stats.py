"""Stats of a built roads.glb: per geometry, its material, vertices, faces, area, UV ranges, edge lengths, pieces.

usage: python -I roads_stats.py <roads.glb> [...]"""
import sys

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

for path in sys.argv[1:]:
    scene = trimesh.load(path, force="scene")
    print("==", path)
    for name, g in scene.geometry.items():
        mat = getattr(getattr(g.visual, "material", None), "name", "?")
        uv = getattr(g.visual, "uv", None)
        f = np.asarray(g.faces)
        v = np.asarray(g.vertices)
        e = g.edges_unique_length
        up = g.face_normals[:, 1] > 0.7  # glTF y up
        k = len(v)
        a = np.concatenate([f[:, 0], f[:, 1], f[:, 2]])
        b = np.concatenate([f[:, 1], f[:, 2], f[:, 0]])
        n, lab = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(k, k)), directed=False)
        sizes = np.bincount(lab)
        print(f"  {name:12s} {mat:14s} verts {k:8d} faces {len(f):8d} area {g.area:10.0f} m2 "
              f"(up {g.area_faces[up].sum():10.0f}) pieces {n:6d} (largest {sizes.max()} verts)")
        print(f"     edges: median {np.median(e):.2f} m, p90 {np.percentile(e, 90):.2f}, max {e.max():.2f}")
        if uv is not None and len(uv):
            print(f"     uv: u {uv[:, 0].min():.1f}..{uv[:, 0].max():.1f}  v {uv[:, 1].min():.1f}..{uv[:, 1].max():.1f}")
        cols = g.visual.vertex_attributes.get("color") if hasattr(g.visual, "vertex_attributes") else None
        print(f"     COLOR_0: {None if cols is None else np.asarray(cols).shape}")
