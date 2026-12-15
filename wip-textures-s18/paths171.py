"""#171: where roads.glb's material changed between main's build and the change's (top triangles, sampled at main's
triangle centres): the area by (main -> change) material, and the OSM ways (warped as built) within 3 m of each
changed piece, with their tags and the changed area nearest each.
    python -I paths171.py <main build/regions> <change build/regions> <region>..."""
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np  # noqa: E402
import shapely  # noqa: E402

from measure171 import road_tris  # noqa: E402
from vuckfield import align, build, osm, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

main_root, change_root = Path(sys.argv[1]), Path(sys.argv[2])
for rid in sys.argv[3:]:
    r = Region.load(rid)
    mn, mt, ma = road_tris(main_root / rid, r)
    cn, ct, ca = road_tris(change_root / rid, r)
    tree = shapely.STRtree(shapely.polygons(np.concatenate([ct, ct[:, :1]], axis=1)))
    c = mt.mean(axis=1)
    pi, ti = tree.query(shapely.points(c[:, 0], c[:, 1]), predicate="intersects")
    now = defaultdict(set)
    for p, t in zip(pi, ti):
        now[p].add(cn[t])
    moved = Counter()
    changed = []
    for i in range(len(mt)):
        if mn[i] in ("M_marking",):
            continue
        got = now.get(i, set())
        if mn[i] not in got:
            key = f"{mn[i]} -> {'+'.join(sorted(got)) or '(none)'}"
            moved[key] += ma[i]
            changed.append(i)
    print(f"== {rid}: {', '.join(f'{k} {v:.1f} m2' for k, v in moved.most_common())}")
    if not changed:
        continue
    field, _ = build.shift_field(r, build.region_alignment(r))
    ways = align.warp_ways([w for w in osm.read_ways(sources.fetch_osm(r)) if "highway" in w.tags and len(w.coords) > 1],
                           field, densify_if=lambda w: True)
    lines = np.array([shapely.LineString(w.coords) for w in ways])
    near = Counter()
    for i in changed:
        d = shapely.distance(lines, shapely.Point(c[i]))
        j = int(np.argmin(d))
        if d[j] < 3:
            near[j] += ma[i]
        else:
            near[-1] += ma[i]
    for j, area in near.most_common():
        if j < 0:
            print(f"   {area:.1f} m2 farther than 3 m from any way")
        else:
            w = ways[j]
            print(f"   way {w.id} {area:.1f} m2 {w.tags}")
