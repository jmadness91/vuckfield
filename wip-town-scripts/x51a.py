import pickle, sys
sys.path.insert(0, r"c:\source\vuckfield-town\pipeline")
import numpy as np, shapely, copy
from vuckfield import rail, meshes, streets
d = pickle.loads(open(sys.argv[1], "rb").read())
region, beyond, ways = d["region"], d["beyond"], d["ways"]
Z = d["shaped"]
lines = [w for w in ways if rail.is_line(w)]; drawn = [w for w in lines if meshes._clip_lines(w, region)]
X = rail.level_crossings(ways, drawn)
g = copy.copy(beyond.grid); g.Z = Z
sp = streets.spared(g, X)
rc = np.argwhere(sp)
print("crossing corners", len(rc), "X area", round(X.area, 1))
w = [w for w in drawn if w.line().distance(X) < 1][0]; l = w.line()
for r, c in rc:
    e, n = g.es[c], g.ns[r]
    ch = l.project(shapely.Point(e, n)); off = l.distance(shapely.Point(e, n))
    qx, qy, nx, ny = rail._frame(l, np.array([ch]))
    side = np.sign((e - qx[0]) * nx[0] + (n - qy[0]) * ny[0])
    zl = g.sample(qx + rail.RAIL_OFFSET_M * nx, qy + rail.RAIL_OFFSET_M * ny)[0]
    zr = g.sample(qx - rail.RAIL_OFFSET_M * nx, qy - rail.RAIL_OFFSET_M * ny)[0]
    print(f"  ({e:.0f},{n:.0f}) ch={ch:7.2f} off={side*off:+5.2f} z={Z[r,c]:.3f} railL={zl:.3f} railR={zr:.3f}")
road = [x for x in ways if "highway" in x.tags and x.line().intersects(X)]
for x in road: print("road", x.id, x.tags.get("highway"), x.tags.get("name"), meshes.road_width(x))
