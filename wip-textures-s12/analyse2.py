"""Per building (branch code): caps vs the roof's planar faces. Height over the highest face not above each cap vertex,
burial 5 mm inside a higher face, open edges (vs own slope), side normals, cap over low/flat, overlaps, crossings."""
import sys, pickle, json, math
from collections import Counter
import numpy as np
sys.path.insert(0, r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\rv95")
import common
common.use(sys.argv[1])
import shapely, shapely.affinity
from shapely.geometry import Polygon, Point
from vuckfield import meshes, sources, roofs
from vuckfield.region import Region
from vuckfield.terrain import Terrain
rid, pkl, out = sys.argv[2], sys.argv[3], sys.argv[4]
d = pickle.load(open(pkl, "rb"))
region = Region.load(rid)
surface = meshes.TerrainSurface(region, Terrain.from_geotiff(sources.fetch_dtm(region, False)))
O = (region.origin_e, region.origin_n)

def heights(faces, pts):
    polys = [f for f, _, _ in faces]; planes = [p for _, p, _ in faces]
    tree = shapely.STRtree(polys)
    res = []
    for p in pts:
        P = Point(p[:2]); best = None; bur = 0.0; cov = False
        for j in tree.query(P.buffer(2e-3)):
            if polys[j].distance(P) > 2e-3: continue
            cov = True
            z = roofs._plane_z(planes[j], p[:2])
            if z <= p[2] + 3e-3 and (best is None or z > best[0]): best = (z, j)
            if z > p[2] + 5e-3 and polys[j].buffer(-5e-3).contains(P): bur = max(bur, z - p[2])
        low = best is not None and math.hypot(planes[best[1]][1], planes[best[1]][2]) < roofs.LOW_PITCH
        res.append((p[2] - best[0] if best else np.nan, bur, low, cov))
    return np.array(res, float)

rows, cap_plans, footprints = [], {}, {}
tot_crease = 0.0
for way in d["buildings"]:
    roof = meshes.building_roof(way, surface, d["fitted"])
    poly = way.polygon()
    footprints[way.id] = shapely.affinity.translate(shapely.make_valid(poly), -O[0], -O[1])
    material = meshes.roof_material(way, roof, None)
    caps = roofs.ridge_caps(poly, roof, O)
    _, wings, faces = roofs._local_roof(poly, roof, O)
    slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [k for _, _, k in faces])
    cr = roofs._creases(slopes)
    crease_m = sum(float(np.hypot(*(b - a))) for s in cr.values() for a, b in s) / 2
    tiled = [i for i, (_, pl) in enumerate(slopes) if math.hypot(pl[1], pl[2]) >= roofs.LOW_PITCH]
    lowf = sum(1 for _, pl, _ in faces if 0 < math.hypot(pl[1], pl[2]) < roofs.LOW_PITCH)
    row = dict(id=way.id, shape=roof.shape, wings=len(roof.wings), material=material, area=poly.area,
               tiled_slopes=len(tiled), crease_m=crease_m, cap_tris=len(caps.faces), low_faces=lowf,
               house=meshes._house_kind(way), c=list(poly.centroid.coords[0]), tags={k: way.tags[k] for k in ("building", "name") if k in way.tags})
    if len(caps.faces):
        tot_crease += crease_m
        v = caps.verts
        H = heights(faces, v)
        h, bur, lowv, cov = H[:, 0], H[:, 1], H[:, 2].astype(bool), H[:, 3].astype(bool)
        t = v[caps.faces]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        nn = n / np.linalg.norm(n, axis=1, keepdims=True)
        top = nn[:, 2] > 0.2
        topplan = shapely.union_all([Polygon(x[:, :2]) for x in t[top]]).buffer(0)
        cap_plans[way.id] = topplan
        inward = []
        for k in np.flatnonzero(~top):
            pn = nn[k, :2]; L = np.linalg.norm(pn)
            if L < 1e-6 or topplan.buffer(-1e-4).contains(Point(t[k].mean(0)[:2] + 0.02 * pn / L)):
                inward.append(k)
        inward_area = float(sum(np.linalg.norm(n[k]) / 2 for k in inward))
        key = {}
        idx = np.array([key.setdefault(tuple(np.round(p, 5)), i) for i, p in enumerate(v)])
        F = idx[caps.faces]
        edges = Counter()
        for f in F:
            for a_, b_ in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                edges[(min(a_, b_), max(a_, b_))] += 1
        open_all = [(i, j) for (i, j), c in edges.items() if c == 1]
        A = np.array([v[i] for i, j in open_all]).reshape(-1, 3); B = np.array([v[j] for i, j in open_all]).reshape(-1, 3)
        def segdist(P, k):  # distance of points P to open edges other than k
            AB = B - A; L2 = np.maximum((AB ** 2).sum(1), 1e-18)
            dmin = np.full(len(P), np.inf)
            for q, pt in enumerate(P):
                tt = np.clip(((pt - A) * AB).sum(1) / L2, 0, 1)
                dd = np.linalg.norm(A + tt[:, None] * AB - pt, axis=1); dd[k] = np.inf
                dmin[q] = dd.min()
            return dmin
        open_edges = []
        for k, (i, j) in enumerate(open_all):
            if max(h[i], h[j]) <= 3e-3: continue
            P = v[i] + np.array([0.25, 0.5, 0.75])[:, None] * (v[j] - v[i])
            if (segdist(P, k) < 5e-4).all(): continue  # matched by another band's edge (a T-junction)
            open_edges.append((i, j))
        open_len = sum(float(np.linalg.norm(v[i] - v[j])) for i, j in open_edges)
        # an open edge's gap: height over the roof of its higher end (how tall the slot is)
        open_gap = max([max(h[i], h[j]) for i, j in open_edges], default=0.0)
        row.update(h_min=float(np.nanmin(h)), h_max=float(np.nanmax(h)), off_roof=int((~cov).sum()),
                   buried5=int((bur >= 0.05).sum()), buried1=int((bur >= 0.01).sum()), bur_max=float(bur.max()),
                   bur_xy=(v[np.argmax(bur), :2] + O).tolist(), float_=int((h > roofs.CAP_RISE_M + 0.01).sum()),
                   under_own=int((h < -3e-3).sum()), over_low=int(lowv.sum()), inward_sides=len(inward),
                   inward_area=inward_area, top_down=int((nn[:, 2] < -0.2).sum()), open_edges=len(open_edges),
                   open_len=open_len, open_gap=open_gap, nonmanifold=sum(1 for c in edges.values() if c > 2),
                   open_xy=[(v[i, :2] + O).tolist() for i, j in sorted(open_edges, key=lambda e: -np.linalg.norm(v[e[0]] - v[e[1]]))[:3]])
    rows.append(row)
ids = list(cap_plans); tree = shapely.STRtree([cap_plans[i] for i in ids])
overlaps = [(i, ids[b], cap_plans[i].intersection(cap_plans[ids[b]]).area) for i in ids for b in tree.query(cap_plans[i]) if ids[b] > i]
overlaps = [o for o in overlaps if o[2] > 1e-6]
fids = list(footprints); ftree = shapely.STRtree([footprints[i] for i in fids])
cross = [(i, fids[b], cap_plans[i].intersection(footprints[fids[b]]).area) for i in ids for b in ftree.query(cap_plans[i]) if fids[b] != i]
cross = [c for c in cross if c[2] > 1e-5]
json.dump({"rows": rows, "overlaps": overlaps, "cross": cross, "crease_km": tot_crease / 1000}, open(out, "w"))
print(rid, "buildings", len(rows), "capped", len(cap_plans), "overlaps", len(overlaps), "max", max([o[2] for o in overlaps], default=0),
      "cross", len(cross), "max", max([c[2] for c in cross], default=0), "crease km", round(tot_crease / 1000, 2))
