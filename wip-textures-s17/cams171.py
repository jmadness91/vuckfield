"""#171: candidate camera points tested against the recreation grounds (landuse=recreation_ground) and the world's
other tags: for each ground its bounds, a point 25 m in from its centroid towards its south-east (from) and the
centroid (look), whether from lies inside the ground, and whether the ground lies in another town tag already.
    python -I cams171.py"""
import os
import sys

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
import shapely  # noqa: E402

from vuckfield import ground, osm, sources, world  # noqa: E402
from vuckfield.region import Region  # noqa: E402

ids = world.load_definition()["regions"]
regions = [Region.load(r) for r in ids]
seen, town = {}, []


def is_town(t):
    return any(t.get(k) in v for k, v in ground.TOWN_TAGS.items())


for r in regions:
    for a in osm.read_areas(sources.fetch_osm(r), lambda t: t.get("landuse") == "recreation_ground"):
        seen.setdefault(a.id, a)
    town += [shapely.make_valid(a.polygon()) for a in osm.read_areas(sources.fetch_osm(r), is_town)]
town_u = shapely.union_all(town)
for a in seen.values():
    poly = shapely.make_valid(a.polygon())
    c = poly.centroid
    inner = poly.buffer(-15)
    pt = shapely.ops.nearest_points(inner, shapely.Point(c.x + 60, c.y - 60))[0] if not inner.is_empty else c
    covered = poly.intersection(town_u).area / poly.area
    home = [r.id for r in regions if r.min_e <= c.x < r.max_e and r.min_n <= c.y < r.max_n]
    b = poly.bounds
    print(f"{a.tags.get('name', '?')!r} {home} bounds {b[0]:.0f},{b[1]:.0f},{b[2]:.0f},{b[3]:.0f} centre "
          f"{c.x:.0f},{c.y:.0f} from {pt.x:.0f},{pt.y:.0f} in={poly.contains(pt)} town-covered {covered:.2f}")
