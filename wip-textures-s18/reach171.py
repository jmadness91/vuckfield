"""#171: which regions' boxes each landuse=recreation_ground (60 m out) reaches.   python -I reach171.py"""
import os
import sys

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
import shapely  # noqa: E402

from vuckfield import osm, sources, world  # noqa: E402
from vuckfield.region import Region  # noqa: E402

regions = [Region.load(r) for r in world.load_definition()["regions"]]
seen = {}
for r in regions:
    for a in osm.read_areas(sources.fetch_osm(r), lambda t: t.get("landuse") == "recreation_ground"):
        seen.setdefault(a.id, a)
for a in seen.values():
    poly = shapely.make_valid(a.polygon()).buffer(60)
    reach = [r.id for r in regions if poly.intersects(shapely.box(r.min_e, r.min_n, r.max_e, r.max_n))]
    print(a.id, a.tags.get("name", "?"), reach)
