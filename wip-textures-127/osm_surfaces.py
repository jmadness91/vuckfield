"""Count OSM highway ways by class and by surface tags (surface, sidewalk:surface, lane_markings, lanes) over every
region's map.osm (ways deduplicated by id), with their lengths in metres.

usage: python -I osm_surfaces.py <pipeline dir> <data/cache dir>"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from vuckfield import osm  # noqa: E402

cache = Path(sys.argv[2])
ways = {}
for f in sorted(cache.glob("*/map.osm")):
    for w in osm.read_ways(f):
        if "highway" in w.tags:
            ways[w.id] = w
print("highway ways:", len(ways))
length = defaultdict(float)
for w in ways.values():
    try:
        length[w.id] = w.line().length
    except Exception:
        pass
by = defaultdict(Counter)
for w in ways.values():
    hw = w.tags["highway"]
    for key in ("surface", "sidewalk", "sidewalk:surface", "sidewalk:both:surface", "lane_markings", "lanes",
                "footway", "maxspeed", "oneway", "parking:both", "parking:left", "parking:right",
                "parking:lane:both", "parking:condition:both"):
        if key in w.tags:
            by[(hw, key)][w.tags[key]] += length[w.id]
classes = Counter()
for w in ways.values():
    classes[w.tags["highway"]] += length[w.id]
for hw, m in classes.most_common():
    print(f"\n{hw}: {m:.0f} m")
    for (h, key), c in sorted(by.items()):
        if h == hw:
            print(f"   {key:24s} " + ", ".join(f"{v}={m:.0f}" for v, m in c.most_common(8)))
