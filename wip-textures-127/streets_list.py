"""Named carriageways per region (inside its box): name, class, length, and the BNG midpoint of the longest way.

usage: python -I streets_list.py <pipeline dir> <region> [...]"""
import sys
from collections import defaultdict

sys.path.insert(0, sys.argv[1])
import shapely  # noqa: E402

from vuckfield import meshes, osm  # noqa: E402
from vuckfield.region import Region  # noqa: E402

for rid in sys.argv[2:]:
    r = Region.load(rid)
    bbox = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
    named = defaultdict(list)
    for w in osm.read_ways(r.cache_dir / "map.osm"):
        hw = w.tags.get("highway")
        if hw in meshes.FOOTWAY_CLASSES or meshes.road_width(w) is None:
            continue
        g = w.line().intersection(bbox)
        if g.length > 0:
            named[(w.tags.get("name", "?"), hw)].append((g.length, w.id, g))
    print("==", rid)
    for (name, hw), ws in sorted(named.items(), key=lambda kv: -sum(x[0] for x in kv[1]))[:14]:
        length, wid, g = max(ws, key=lambda x: x[0])
        p = g.interpolate(0.5, normalized=True) if g.geom_type == "LineString" else g.centroid
        print(f"  {name:28s} {hw:13s} {sum(x[0] for x in ws):6.0f} m  way {wid} mid {p.x:.0f},{p.y:.0f} "
              f"lanes={osm and ''}")
