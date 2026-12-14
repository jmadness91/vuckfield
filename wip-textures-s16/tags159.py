"""Land-use tags over every region's OSM download that ground.py reads as neither a cover nor the town: their areas.
    python -I tags159.py"""
import sys
from collections import defaultdict

import shapely

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import ground, osm, sources  # noqa: E402
from vuckfield.region import REGIONS_DIR, Region  # noqa: E402

seen = {}
for p in sorted(REGIONS_DIR.glob("*.json")):
    r = Region.load(p.stem)
    box = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
    for a in osm.read_areas(sources.fetch_osm(r), lambda t: any(k in t for k in ("landuse", "leisure", "natural", "amenity"))):
        if ground.cover_of(a.tags) is not None:
            continue
        if any(a.tags.get(k) in v for k, v in ground.TOWN_TAGS.items()):
            continue
        g = shapely.make_valid(a.polygon())
        if not g.intersects(box):
            continue
        key = tuple(f"{k}={a.tags[k]}" for k in ("landuse", "leisure", "natural", "amenity") if k in a.tags)
        seen[(key, a.id)] = (g.intersection(box).area, a.tags.get("name", ""), r.id)
tot = defaultdict(float)
names = defaultdict(set)
for (key, _), (area, name, rid) in seen.items():
    tot[key] += area
    if name:
        names[key].add(name)
for key, area in sorted(tot.items(), key=lambda kv: -kv[1]):
    if area > 2000:
        print(f"{area / 1e4:7.2f} ha  {' '.join(key):60s} {sorted(names[key])[:4]}")
