"""#51: rail heads against the road surface along each rail through the Hempstead Lane crossing (built glbs)."""
import sys, json
sys.path.insert(0, r"C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/1965774a-332c-4802-989b-d025841a437e/scratchpad/s32/scripts")
sys.path.insert(0, r"c:\source\vuckfield-town\pipeline")
import numpy as np, shapely
from glbsurf import load, Surf
from vuckfield.region import Region
from vuckfield import sources, osm, rail, align, build as B, meshes
from vuckfield.rail import _frame
rid = sys.argv[1] if len(sys.argv) > 1 else 'hempstead'
D = sys.argv[2] if len(sys.argv) > 2 else rf"c:\source\vuckfield-town\build\regions\{rid}"
r = Region.load(rid)
a = B.region_alignment(r); field, _ = B.shift_field(r, a)
ways = osm.read_ways(sources.fetch_osm(r))
ways = align.warp_ways(ways, field, densify_if=lambda w: "highway" in w.tags or rail.is_line(w) or rail.is_platform(w))
lines = [w for w in ways if rail.is_line(w)]
drawn = [w for w in lines if meshes._clip_lines(w, r)]
X = rail.level_crossings(ways, drawn)
print("crossing", X.bounds if X is not None else None, round(X.area, 1) if X is not None else 0)
cx, cy = X.centroid.x, X.centroid.y
box = (cx - 25, cy - 25, cx + 25, cy + 25)
o, rs = load(D, "rail.glb")
heads = [m for n, m in rs if "head" in str(getattr(m.visual.material, "name", ""))]
H = Surf(o, heads, box)
o, rd = load(D, "roads.glb")
R = Surf(o, [m for _, m in rd], box)
o, tm = load(D, "terrain.glb")
T = Surf(o, [m for _, m in tm], box)
for w in drawn:
    l = w.line()
    if l.distance(X) > 1: continue
    c0 = l.project(X.centroid)
    for side, nm in ((rail.RAIL_OFFSET_M, 'L'), (-rail.RAIL_OFFSET_M, 'R')):
        print(f"way {w.id} rail {nm}")
        for c in np.arange(c0 - 12, c0 + 12.01, 0.5):
            qx, qy, nx, ny = _frame(l, np.array([c]))
            e, n = qx[0] + side * nx[0], qy[0] + side * ny[0]
            h = H([e], [n])[0]; rr = R([e], [n])[0]; t = T([e], [n])[0]
            on = shapely.contains_xy(X, e, n)
            print(f"  c={c - c0:+5.1f} {'X' if on else ' '} head {h:7.3f} road {rr:7.3f} terr {t:7.3f} head-road {h - rr:+.3f}")
