"""What Unreal's default 16-bit UVs (bUseFullPrecisionUVs false, as every Vuckfield import has) do to each material:
per material over the given glbs, the rounding error float16 puts on each vertex's UV, in metres on the surface
(tiles x the material's tile size), as p50 / p95 / max, and the share of vertices off by more than 1 cm and 5 cm.

usage: python -I f16_err.py <repo root> <glb> [<glb> ...]"""
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import trimesh

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "pipeline"))
from vuckfield import textures  # noqa: E402

FACADE_SPAN = (textures.BAY_M, textures.STOREY_M)
errs = defaultdict(list)
for path in sys.argv[2:]:
    scene = trimesh.load(path, force="scene", process=False)
    for name, geom in scene.geometry.items():
        uv = getattr(geom.visual, "uv", None)
        if uv is None or not len(uv):
            continue
        mat = geom.visual.material.name[2:]
        spec = textures.SPECS.get(mat)
        if spec is None:
            continue
        tile = spec.tile_m if isinstance(spec.tile_m, tuple) else (spec.tile_m, spec.tile_m)
        if mat.startswith(("facade_", "door_")):
            tile = FACADE_SPAN
        elif mat.startswith("shopfront_"):
            tile = (textures.BAY_M, textures.SHOP_BAND_M)
        uv = np.asarray(uv, np.float64)
        with np.errstate(over="ignore", invalid="ignore"):
            e = np.abs(uv.astype(np.float16).astype(np.float64) - uv)
        e[~np.isfinite(e)] = 1e9
        errs[mat].append(np.maximum(e[:, 0] * tile[0], e[:, 1] * tile[1]))
print(f"{'material':26s} {'verts':>8s} {'p50 cm':>7s} {'p95 cm':>7s} {'max cm':>8s} {'>1cm':>6s} {'>5cm':>6s}")
for mat in sorted(errs):
    e = np.concatenate(errs[mat]) * 100
    mx = "overflow" if e.max() > 1e8 else f"{e.max():8.1f}"
    print(f"{mat:26s} {len(e):8d} {np.percentile(e, 50):7.2f} {np.percentile(e, 95):7.2f} {mx:>8s} "
          f"{(e > 1).mean() * 100:5.1f}% {(e > 5).mean() * 100:5.1f}%")
