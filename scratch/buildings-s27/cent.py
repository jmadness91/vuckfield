"""Outlines' centroids (BNG), size, tags, and the nearest road's nearest point and its bearing, for camera aiming.

usage: python -I cent.py <checkout> <region> id [id ...]
"""
import math
import sys
from pathlib import Path

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tools"))
import roof_report as rr  # noqa: E402
import shapely  # noqa: E402
from shapely.ops import nearest_points  # noqa: E402
from vuckfield import osm, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

rid = sys.argv[2]
region, _, _, ways = rr.region_buildings(rid)
by_id = {w.id: w for w in ways}
skip = ("footway", "path", "track", "steps", "cycleway", "bridleway")
roads = [w.line() for w in osm.roads(osm.read_ways(sources.fetch_osm(Region.load(rid))))
         if w.tags["highway"] not in skip and len(w.coords) > 1]
street = shapely.union_all(roads)
for a in sys.argv[3:]:
    w = by_id[int(a)]
    p = w.polygon()
    c = p.centroid
    q = nearest_points(street, c)[0]
    print(a, f"{c.x:.1f},{c.y:.1f}", f"area {p.area:.0f}", dict(w.tags),
          f"street {q.x:.1f},{q.y:.1f} ({c.distance(q):.1f} m, bearing {math.degrees(math.atan2(q.x - c.x, q.y - c.y)):.0f})")
