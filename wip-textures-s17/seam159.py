"""#159: the grass on a seam of two built regions, vertex by vertex.   python -I seam159.py <region a> <region b>"""
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, str(Path(__file__).parent))
from vuckfield.region import Region  # noqa: E402
from look159 import read  # noqa: E402

B = Path(r"c:\source\vuckfield-textures\build\regions")
a, b = (Region.load(x) for x in sys.argv[1:3])
line = shapely.box(a.min_e, a.min_n, a.max_e, a.max_n).intersection(shapely.box(b.min_e, b.min_n, b.max_e, b.max_n))
got = {}
for r in (a, b):
    pos, g, c = read(B / r.id / "terrain.glb")
    e, n = pos[:, 0] + r.origin_e, -pos[:, 2] + r.origin_n
    on = shapely.contains_xy(line.buffer(1e-3), e, n)
    got[r.id] = {(round(float(x), 2), round(float(y), 2)): (gg, cc) for x, y, gg, cc in zip(e[on], n[on], g[on], c[on])}
common = sorted(set(got[a.id]) & set(got[b.id]))
diff = [k for k in common if not np.array_equal(got[a.id][k][0], got[b.id][k][0])]
bare = [k for k in common if got[a.id][k][0][0] == 0]
cdiff = [k for k in common if np.abs(got[a.id][k][1].astype(int) - got[b.id][k][1].astype(int)).max() > 1]
print(f"{len(common)} seam vertices; bare {len(bare)}; grass differs at {len(diff)}; colour at {len(cdiff)}")
for k in diff[:10]:
    print(k, got[a.id][k][0], got[b.id][k][0])
