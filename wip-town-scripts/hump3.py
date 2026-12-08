import sys, json
sys.path.insert(0, r"C:/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/1965774a-332c-4802-989b-d025841a437e/scratchpad/s32/scripts")
sys.path.insert(0, r"c:\source\vuckfield-town\pipeline")
import numpy as np, shapely
from glbsurf import load, Surf
from vuckfield.region import Region
from vuckfield import sources, osm, rail, align, build as B
from vuckfield.terrain import Terrain
from vuckfield.rail import _frame
r = Region.load('town-centre')
dtm = Terrain.from_geotiff(sources.fetch_dtm(r)); dsm = Terrain.from_geotiff(sources.fetch_dsm(r))
D = r"c:\source\vuckfield-town\build\regions\town-centre"
man = json.load(open(D + "/manifest.json")); print(man["osm_alignment"])
a = B.region_alignment(r); field, _ = B.shift_field(r, a)
ways = osm.read_ways(sources.fetch_osm(r))
ways = align.warp_ways(ways, field, densify_if=lambda w: "highway" in w.tags or rail.is_line(w) or rail.is_platform(w))
w = [w for w in ways if w.id == 798097483][0]; l = w.line()
area = rail.platform_outline([x for x in ways if rail.is_platform(x)], [x for x in ways if rail.is_line(x)], r,
                             [x for x in ways if "building" in x.tags and x.closed and len(x.coords) >= 4])
box = (547380, 120880, 547600, 121020)
o, ms = load(D, "terrain.glb"); ter = Surf(o, [m for _, m in ms], box)
o, rs = load(D, "rail.glb")
import trimesh
# rail meshes by material: find the head mesh(es) by name of material
heads = [m for n, m in rs if getattr(m.visual, "material", None) is not None and "head" in str(getattr(m.visual.material, "name", ""))]
print("materials", [str(getattr(m.visual.material, "name", "")) for n, m in rs])
hs = Surf(o, heads, box) if heads else None
offs = np.array([-3, -2, -1.45, -0.95, 0, 0.95, 1.45, 2, 3])
for c in np.arange(60, 115, 1.5):
    qx, qy, nx, ny = _frame(l, np.array([c]))
    e = qx[0] + offs * nx[0]; n = qy[0] + offs * ny[0]
    onp = shapely.contains_xy(area, e, n) if area is not None else np.zeros(len(e), bool)
    re = qx[0] + np.array([-0.7525, 0.7525]) * nx[0]; rn = qy[0] + np.array([-0.7525, 0.7525]) * ny[0]
    hz = hs(re, rn) if hs else [np.nan, np.nan]
    print(f"c={c:5.1f} E={qx[0]:.1f} N={qy[0]:.1f} dtm", np.round(dtm.sample(e, n), 2), "grid", np.round(ter(e, n), 2), "plat", ''.join('P' if p else '.' for p in onp), "heads", np.round(hz, 2))
