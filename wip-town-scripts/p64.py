import pickle, sys, copy
sys.path.insert(0, r"c:\source\vuckfield-town\pipeline")
import numpy as np, shapely
from scipy import ndimage
from vuckfield import rail, meshes, bridges, streets
d = pickle.loads(open(sys.argv[1], "rb").read())
region, beyond, ways, dsm, Z0 = d["region"], d["beyond"], d["ways"], d["dsm"], d["shaped"]
lines = [w for w in ways if rail.is_line(w)]; drawn = [w for w in lines if meshes._clip_lines(w, region)]
blds = [w for w in ways if "building" in w.tags and w.closed and len(w.coords) >= 4]
area = rail.platform_outline([w for w in ways if rail.is_platform(w)], lines, region, blds, clip=False)
s = beyond.grid.spacing
REACH = rail.LEVEL_HALF_M + 2 * np.sqrt(2) * s
dtm = beyond.terrain

def lowered(Z):
    Z = Z.copy()
    E, N = np.meshgrid(beyond.grid.es, beyond.grid.ns)
    for w in drawn:
        if bridges.is_bridge(w):
            continue
        whole = w.line()
        gap = area.buffer(rail.PLATFORM_EDGE_M + 0.05).intersection(whole.buffer(rail.PLATFORM_EDGE_M + 0.05))
        zone = shapely.union_all([area, gap]).intersection(whole.buffer(REACH, cap_style="flat"))
        if zone.is_empty:
            continue
        x0, y0, x1, y1 = zone.bounds
        m = (E >= x0) & (E <= x1) & (N >= y0) & (N <= y1)
        m[m] = shapely.contains_xy(zone, E[m], N[m])
        # the track's own ground: the DTM along its centreline, median over TRACK_SMOOTH_M
        n = max(int(round(whole.length / rail.CHAIN_STEP_M)), 1)
        c = np.linspace(0, whole.length, n + 1)
        p = shapely.line_interpolate_point(whole, c)
        g = ndimage.median_filter(np.asarray(dtm.sample(shapely.get_x(p), shapely.get_y(p)), float),
                                  size=int(round(rail.TRACK_SMOOTH_M / (whole.length / n))) | 1, mode="nearest")
        cv = shapely.line_locate_point(whole, shapely.points(E[m], N[m]))
        G = np.interp(cv, c, g)
        Z[m] = np.minimum(Z[m], G)
        print(w.id, "zone vertices", int(m.sum()), "lowered", int((Z0[m] - Z[m] > 0.01).sum()), "max", round(float((Z0[m] - Z[m]).max()), 3))
    return Z

def levels(Z, wid=798097483):
    g = copy.copy(beyond.grid); g.Z = Z
    surface, b2 = meshes.regraded(region, beyond, Z)
    decks = bridges.find_decks(lines, surface, dsm, lambda w: rail.BED_WIDTH_M, region, b2)
    w = [x for x in drawn if x.id == wid][0]
    paths = rail._paths(drawn)
    crossing = rail.level_crossings(ways, drawn)
    t = rail.TrackLevel(w.line(), rail._ground(w, b2, decks), crossing, b2, *paths[w.id])
    c = np.arange(0, 140, 0.5)
    p = shapely.line_interpolate_point(w.line(), c)
    return c, t.level(shapely.get_x(p), shapely.get_y(p))

Z1 = lowered(Z0)
c, a = levels(Z0); _, b = levels(Z1)
def swing(z, c, L=10.0):
    k = int(L / 0.5); return max(float(z[i:i + k + 1].max() - z[i:i + k + 1].min()) for i in range(len(z) - k))
on = shapely.contains_xy(area.buffer(rail.PLATFORM_EDGE_M + 0.5), *np.array([[shapely.get_x(q), shapely.get_y(q)] for q in shapely.line_interpolate_point([x for x in drawn if x.id == 798097483][0].line(), c)]).T)
print("max swing over 10 m along the platform: before", round(swing(a[on], c[on]), 3), "after", round(swing(b[on], c[on]), 3))
for ci, x, y in zip(c[::6], a[::6], b[::6]):
    print(f"c={ci:6.1f} level {x:.3f} -> {y:.3f}")
