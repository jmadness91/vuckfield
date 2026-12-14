"""Which OSM land-cover areas hold image pixels of look159's west-park maps.   python -I which159.py <region> px,py ..."""
import json
import sys
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import ground, osm, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

rid = sys.argv[1]
r = Region.load(rid)
d = Path(r"c:\source\vuckfield-textures\build\regions") / rid
man = json.loads((d / "manifest.json").read_text())
sys.path.insert(0, str(Path(__file__).parent))
from look159 import read  # noqa: E402
pos, g, _ = read(d / "terrain.glb")
o = man["coordinates"]["origin_bng"]
x0, z0 = float(pos[:, 0].min()), float(pos[:, 2].min())
areas = osm.read_areas(sources.fetch_osm(r), lambda t: True)
for arg in sys.argv[2:]:
    px, py = map(float, arg.split(","))
    e, n = o["e"] + x0 + 2 * px, o["n"] - (z0 + 2 * py)
    p = shapely.Point(e, n)
    hits = [a.tags for a in areas if a.closed and shapely.make_valid(a.polygon()).contains(p)]
    print((px, py), (round(e), round(n)), [{k: v for k, v in t.items() if k in ("landuse", "leisure", "natural", "name", "amenity", "surface")} for t in hits])
