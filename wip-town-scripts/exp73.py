"""#73: the ground may rise against a building's wall (not under it). Old spare (corners of triangles holding a
building, water or a deck) against new (water and decks as before; buildings: only vertices inside a footprint).
Per region: street measures (street_ground.measure), front doors, the ground along walls, door burial, and spots.
Usage: python -I exp73.py <pipeline dir> <capture dir> <out.jsonl> <region> [...]"""
import json, pickle, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, str(Path(sys.argv[1]) / "tools"))
import numpy as np, shapely
from vuckfield import meshes, streets, water
import street_ground as sg
cap, outf = Path(sys.argv[2]), Path(sys.argv[3])
SPOTS = {"harlands": [(547890, 120506)], "new-town": [(547778, 120435)], "ridgewood": [(547292, 119447)],
         "nursery-lane": [(547539, 119639)]}

def under(grid, geom):
    E, N = np.meshgrid(grid.es, grid.ns)
    out = np.zeros(grid.Z.shape, bool)
    if geom is None or geom.is_empty:
        return out
    x0, y0, x1, y1 = geom.bounds
    m = (E >= x0) & (E <= x1) & (N >= y0) & (N <= y1)
    out[m] = shapely.contains_xy(geom, E[m], N[m])
    return out

def walls(w, step=0.5):
    p = shapely.geometry.polygon.orient(w.polygon(), 1.0)
    return np.asarray(p.exterior.segmentize(step).coords)

def per_building(bm, ground, new_floor=False):
    """{id: (lowest, highest along walls, floor_z, door burial or None)}"""
    out = {}
    for w in bm["ways"]:
        ring = walls(w)
        z = ground.sample(ring[:, 0], ring[:, 1])
        lowest = float(z.min())
        front = meshes.front_door(w, bm.get("roads"), bm.get("street"), bm.get("public")) if meshes.has_windows(w) else None
        floor = (max(lowest, meshes.door_ground(w, front, ground)) if new_floor else max(lowest, float(ground.sample(*front)))) if front else lowest
        step = (floor - float(ground.sample(*front))) if front else None
        bur = None
        if front:
            r2 = np.asarray(shapely.geometry.polygon.orient(w.polygon(), 1.0).exterior.coords)
            # the wall the door is on: nearest segment; door +-0.75 m along it
            a, b = r2[:-1], r2[1:]
            ab = b - a; L = np.hypot(*ab.T); fp = np.array(front)
            t = np.clip(np.einsum("ij,ij->i", fp - a, ab) / np.maximum(L ** 2, 1e-12), 0, 1)
            i = int(np.argmin(np.hypot(*(a + t[:, None] * ab - fp).T)))
            u = ab[i] / max(L[i], 1e-9)
            pts = fp + np.linspace(-0.75, 0.75, 7)[:, None] * u
            bur = float(meshes.door_ground(w, front, ground) - floor)  # the door's own span
        out[w.id] = (lowest, float(z.max()), floor, bur, step)
    return out

rows = []
for rid in sys.argv[4:]:
    d = pickle.loads((cap / f"{rid}.pkl").read_bytes()); d["region"] = d["beyond"].region
    region, beyond, plan, area, ways, near = d["region"], d["beyond"], d["plan"], d["world_area"], d["ways"], d["near"]
    grid = beyond.grid
    blds = shapely.union_all([shapely.make_valid(w.polygon()) for w in ways if "building" in w.tags and w.closed
                              and w.polygon().intersects(near)])
    decks = list({id(x): x for x in d["decks"]}.values())
    other = shapely.union_all([water.outline(ways, near)] + [streets.deck_footprint(x) for x in decks])
    spare_old = streets.spared(grid, shapely.union_all([blds, other]))
    assert (spare_old == d["spare"]).all(), "spare differs from the build's"
    spare_new = streets.spared(grid, other) | under(grid, blds)
    res = {}
    for name, sp in (("old", spare_old), ("new", spare_new)):
        dd = dict(d, spare=sp)
        r, Z = sg.measure(dd, False)
        dz = Z - grid.Z
        r["raised_inside_buildings"] = int(((dz > 1e-9) & under(grid, blds)).sum())
        r["raised_by_water_or_deck"] = int(((dz > 1e-9) & streets.spared(grid, other)).sum())
        surface, b2 = meshes.regraded(region, beyond, Z)
        st = {}
        bm = d["bm"]
        meshes.building_meshes(bm["ways"], region, b2, bm["fitted"], shops=bm.get("shops", frozenset()),
                               street=bm.get("street"), roads=bm.get("roads"), public=bm.get("public"), stats=st,
                               seen=bm.get("seen"), choices=bm.get("choices"))
        r["front_doors"] = st.get("front_doors", 0)
        if name == "new":
            lost = []
            for w in bm["ways"]:
                s1, s2 = {}, {}
                meshes.building_meshes([w], region, beyond, bm["fitted"], shops=bm.get("shops", frozenset()), street=bm.get("street"), roads=bm.get("roads"), public=bm.get("public"), stats=s1, seen=bm.get("seen"), choices=bm.get("choices"))
                meshes.building_meshes([w], region, b2, bm["fitted"], shops=bm.get("shops", frozenset()), street=bm.get("street"), roads=bm.get("roads"), public=bm.get("public"), stats=s2, seen=bm.get("seen"), choices=bm.get("choices"))
                if s1.get("front_doors", 0) != s2.get("front_doors", 0): lost.append((w.id, s1.get("front_doors", 0), s2.get("front_doors", 0)))
            r["doors_changed"] = lost
        res[name] = (r, Z, b2, per_building(bm, b2, name == "new"))
    (ro, Zo, bo, po), (rn, Zn, bn, pn) = res["old"], res["new"], 
    # buildings whose wall ground moved
    rise = {k: pn[k][1] - po[k][1] for k in po}
    lowrise = {k: pn[k][0] - po[k][0] for k in po}
    floor_up = {k: pn[k][2] - po[k][2] for k in po}
    bur_o = [v[3] for v in po.values() if v[3] is not None]; bur_n = [v[3] for v in pn.values() if v[3] is not None]
    # ground above the ground floor along the walls (window sills ~0.9 m up)
    above_o = np.array([v[1] - v[2] for v in po.values()]); above_n = np.array([v[1] - v[2] for v in pn.values()])
    # ground along each wall: max rise anywhere along it
    def ring_rise(w):
        ring = walls(w); return float((bn.sample(*ring.T) - bo.sample(*ring.T)).max())
    rr = np.array([ring_rise(w) for w in d["bm"]["ways"]])
    spots = []
    for (e, n) in SPOTS.get(rid, []):
        q = np.array([[e + dx, n + dy] for dx in np.linspace(-6, 6, 25) for dy in np.linspace(-6, 6, 25)])
        spots.append({"at": [e, n], "max_dz_new_minus_old": round(float((bn.sample(*q.T) - bo.sample(*q.T)).max()), 3)})
    row = {"region": rid, "old": ro, "new": rn,
           "buildings": len(po), "wall_ground_raised_over_0.05_0.3_0.6": [int((rr > x).sum()) for x in (0.05, 0.3, 0.6)],
           "wall_ground_max_rise": round(float(rr.max()), 3) if len(rr) else 0,
           "floor_raised_over_0.05_0.3": [int(sum(v > x for v in floor_up.values())) for x in (0.05, 0.3)],
           "floor_max_rise": round(max(floor_up.values()), 3) if floor_up else 0,
           "door_burial_over_0.05_0.15_old": [int(sum(b > x for b in bur_o)) for x in (0.05, 0.15)],
           "door_burial_over_0.05_0.15_new": [int(sum(b > x for b in bur_n)) for x in (0.05, 0.15)],
           "door_burial_max_old_new": [round(max(bur_o), 3) if bur_o else 0, round(max(bur_n), 3) if bur_n else 0],
           "ground_over_floor_0.5_0.9_old": [int((above_o > x).sum()) for x in (0.5, 0.9)],
           "ground_over_floor_0.5_0.9_new": [int((above_n > x).sum()) for x in (0.5, 0.9)],
           "door_step_over_0.05_0.15_0.3_new": [int(sum(v[4] > x for v in pn.values() if v[4] is not None)) for x in (0.05, 0.15, 0.3)],
           "door_step_max_new": round(max([v[4] for v in pn.values() if v[4] is not None] or [0]), 3),
           "front_doors_main_manifest": json.load(open(str(cap.parent / "main73" / rid / "manifest.json")))["counts"]["front_doors"],
           "spots": spots,
           "worst": sorted(((round(v, 3), k) for k, v in zip([w.id for w in d["bm"]["ways"]], rr)), reverse=True)[:8]}
    rows.append(row)
    print(json.dumps(row), flush=True)
    with open(outf, "a") as f:
        f.write(json.dumps(row) + "\n")
