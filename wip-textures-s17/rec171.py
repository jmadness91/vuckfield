"""#171: every landuse=recreation_ground area in the world's OSM downloads: id, name, area, centroid (BNG), the region
whose box holds the centroid, and the paths (highway=footway/path/track/bridleway/cycleway) that cross it untagged
for surface.   python -I rec171.py"""
import os
import sys

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
import shapely  # noqa: E402

from vuckfield import osm, sources, world  # noqa: E402
from vuckfield.region import Region  # noqa: E402

ids = world.load_definition()["regions"]
regions = [Region.load(r) for r in ids]
seen, paths = {}, {}
for r in regions:
    for a in osm.read_areas(sources.fetch_osm(r), lambda t: t.get("landuse") == "recreation_ground"):
        seen.setdefault(a.id, a)
    for w in osm.read_ways(sources.fetch_osm(r)) if hasattr(osm, "read_ways") else []:
        if w.tags.get("highway") in {"footway", "path", "track", "bridleway", "cycleway"}:
            paths.setdefault(w.id, w)
for a in seen.values():
    poly = shapely.make_valid(a.polygon())
    c = poly.centroid
    home = [r.id for r in regions if r.min_e <= c.x < r.max_e and r.min_n <= c.y < r.max_n]
    crossing = [w for w in paths.values() if len(w.coords) > 1 and shapely.LineString(w.coords).intersects(poly)]
    untagged = [w.id for w in crossing if "surface" not in w.tags]
    print(f"{a.id} {a.tags.get('name', '?')!r} {poly.area / 1e4:.2f} ha centre {c.x:.0f},{c.y:.0f} in {home}; "
          f"paths crossing {len(crossing)}, no surface tag {len(untagged)} {untagged[:6]}")
