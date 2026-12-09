"""Debug the region-1 crack test for one way."""
import sys
from collections import Counter

import numpy as np
import shapely
import trimesh

from vuckfield import align, osm, roofs, sources, textures
from vuckfield.region import Region
from vuckfield.terrain import Terrain

WID = int(sys.argv[1])
region = Region.load("nursery-lane")
dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
ways = osm.read_ways(sources.fetch_osm(region))
a = align.estimate_offset(osm.buildings(ways, region), dtm, dsm)
n = 0
for w in osm.buildings(align.shift_ways(ways, a.dx, a.dy), region):
    r = roofs.fit_roof(w, dtm, dsm)
    if r is None or len(r.wings) < 2:
        continue
    n += 1
    if w.id != WID:
        continue
    ring = np.asarray(w.polygon().exterior.coords)
    i = int(np.argmax(np.hypot(*(ring[1:] - ring[:-1]).T)))
    door = None if n % 2 else tuple((ring[i] + ring[i + 1]) / 2)
    print("n", n, "door", door, "ground", r.ground, "wings", [(x.shape, x.eave, x.rise) for x in r.wings])
    calls = []
    real = roofs._wall_bands

    def spy(*args, **kw):
        out = real(*args, **kw)
        calls.append((args, kw, out))
        return out
    roofs._wall_bands = spy
    g = roofs.building_part_groups(w.polygon(), r, r.ground - 0.5, (region.origin_e, region.origin_n),
                                   floor_z=r.ground, facade=True, shop_band=textures.SHOP_BAND_M if n % 2 else None,
                                   door=door)
    roofs._wall_bands = real
    for args, kw, out in calls:
        p0, p1, length, base, z0, z1, cuts, floor_z, shop_top, street, door_s, bottom, ends, frame, gt = args
        print(f"wall {np.round(p0, 2)}->{np.round(p1, 2)} L={length:.2f} z0={z0:.2f} z1={z1:.2f} cuts={[(round(c, 2), r_) for c, r_ in cuts]} "
              f"door_s={door_s} frame={frame} bottom={bottom} roles={[ro for ro, _ in out]}")
        for ro, part in out:
            if ro in ("door",):
                print("   door verts", np.round(part.verts, 2).tolist())
