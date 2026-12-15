"""#171: the given ways' tags and their length inside each landuse=recreation_ground of a region (raw OSM).
    python -I way171.py <region> <way id>..."""
import os
import sys

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
import shapely  # noqa: E402

from vuckfield import osm, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

r = Region.load(sys.argv[1])
p = sources.fetch_osm(r)
grounds = [shapely.make_valid(a.polygon()) for a in osm.read_areas(p, lambda t: t.get("landuse") == "recreation_ground")]
want = {int(x) for x in sys.argv[2:]}
for w in osm.read_ways(p):
    if w.id in want:
        line = shapely.LineString(w.coords)
        inside = sum(line.intersection(g).length for g in grounds)
        print(w.id, w.tags, f"length {line.length:.0f} m, inside grounds {inside:.0f} m")
