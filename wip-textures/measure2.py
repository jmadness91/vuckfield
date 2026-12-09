"""Measure walls batch 2 (#80 #83 #84c) per building on captured building_meshes inputs (capture.py).

usage: python -I measure2.py <capture.pkl> <out.json> [<pipeline dir to import vuckfield from>]
Run with VUCKFIELD_PHOTOS=0 (the geometry is the same; procedural textures are fast). Reads the parts each building is
drawn from (roofs.building_part_groups' last call that building_meshes keeps), so it measures what is drawn:
- door: its sill (where the door texture's v = 0), its centre (BNG), and the highest ground across its foot, sampled
  at 41 points on the surface the buildings stand on, over the sill (buried by that much);
- windows: whole and partial window cells of the facade texture, per wall the texture runs on unbroken (coplanar
  pieces whose UVs agree where they meet), cells under the door left out; partial below the floor counted apart;
- facade area below v = 0 (non-clad: the tile's top repeated under the floor, #83);
- clad plain area below the first floor (cladding where the brick ground storey should be, #84c);
- joints: every pair of wall pieces (plain, ground, facade, door) that meet, with each side's texture scale
  (metres per texture bay and per texture storey) and the texture's offset where they meet (v mod one storey; u mod
  one bay on coplanar pairs).
"""
import json
import math
import pickle
import sys
import time

if len(sys.argv) > 3:
    sys.path.insert(0, sys.argv[3])

import numpy as np  # noqa: E402
import shapely  # noqa: E402
from scipy.sparse import coo_matrix  # noqa: E402
from scipy.sparse.csgraph import connected_components  # noqa: E402
from shapely.geometry import Polygon, box  # noqa: E402

from vuckfield import meshes, roofs, textures  # noqa: E402

BAY, STOREY = textures.BAY_M, textures.STOREY_M
REACH = getattr(textures, "WINDOW_REACH", {"x": (0.8, 2.2), "y": (0.83, 2.41)})  # (main's: the same numbers)
WX = (REACH["x"][0] / BAY, REACH["x"][1] / BAY)
WY = (REACH["y"][0] / STOREY, REACH["y"][1] / STOREY)
UV_SCALE = {"facade": (1.0, 1.0), "door": (1.0, 1.0), "plain": (1 / BAY, 1 / STOREY), "ground": (1 / BAY, 1 / STOREY)}
KEY = 1e-4  # vertex positions this close are one
RUN_COS = math.cos(math.radians(5.0))  # pieces meeting at less of a turn are one wall (roofs.RUN_TURN_DEG)
DEBUG = None  # a list: partial windows are appended to it


def comps_of(part):
    """Component id per face (faces sharing vertices: one _wall_bands piece)."""
    f = np.asarray(part.faces)
    n = len(part.verts)
    if not len(f):
        return np.zeros(0, int)
    rows = np.concatenate([f[:, 0], f[:, 0]])
    cols = np.concatenate([f[:, 1], f[:, 2]])
    g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    return lab[f[:, 0]]


def tri_frames(part, role):
    """Per face: unit normal, in-plane horizontal direction, Jacobian of (u bays, v storeys) over (s, z), offset."""
    P = np.asarray(part.verts, float)[part.faces]
    su, sv = UV_SCALE[role]
    T = np.asarray(part.uv, float)[part.faces] * [su, sv]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    h = np.column_stack([-n[:, 1], n[:, 0], np.zeros(len(n))])
    hn = np.linalg.norm(h, axis=1)
    h = h / np.maximum(hn, 1e-12)[:, None]
    s = np.einsum("fij,fj->fi", P, h)
    z = P[:, :, 2]
    M = np.stack([np.stack([s[:, 1] - s[:, 0], z[:, 1] - z[:, 0]], 1), np.stack([s[:, 2] - s[:, 0], z[:, 2] - z[:, 0]], 1)], 1)
    D = np.stack([T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]], 1)  # (f, 2 edges, 2 uv)
    ok = (hn > 1e-6) & (np.abs(np.linalg.det(M)) > 1e-10)
    A = np.full((len(P), 2, 2), np.nan)
    A[ok] = np.transpose(np.linalg.solve(M[ok], D[ok]), (0, 2, 1))  # rows: u, v; cols: d/ds, d/dz
    c = T[:, 0] - np.einsum("fij,fj->fi", A, np.stack([s[:, 0], z[:, 0]], 1))
    vertical = np.abs(n[:, 2]) < 0.99
    return dict(P=P, T=T, n=n, h=h, A=A, c=c, area=area, ok=ok & vertical)


def clip_area(poly2, lo=None, hi=None, axis=1):
    """Area of a polygon (list of 2D points) between lo and hi on an axis."""
    p = Polygon(poly2)
    if not p.is_valid or p.area <= 0:
        return 0.0
    b = [-1e9, -1e9, 1e9, 1e9]
    if lo is not None:
        b[axis] = lo
    if hi is not None:
        b[axis + 2] = hi
    return p.intersection(box(*b)).area


def wrap(x):
    return (x + 0.5) % 1.0 - 0.5


def measure_building(g, floor_z, clad, mirror, origin, surface):
    out = {}
    ox, oy = origin
    # --- door
    d = g["door"]
    if len(d.faces):
        V, UVd = np.asarray(d.verts, float), np.asarray(d.uv, float)
        a, b = np.polyfit(UVd[:, 1], V[:, 2], 1) if np.ptp(UVd[:, 1]) > 1e-9 else (0.0, V[:, 2].min())
        sill = float(b)  # z at v = 0
        lowest = np.argsort(V[:, 2])[:2]
        f0, f1 = V[lowest[0], :2] + (ox, oy), V[lowest[1], :2] + (ox, oy)
        q = f0 + np.linspace(0, 1, 41)[:, None] * (f1 - f0)
        ground = float(np.max(surface.sample(q[:, 0], q[:, 1])))
        out["door"] = {"x": float((f0[0] + f1[0]) / 2), "y": float((f0[1] + f1[1]) / 2), "sill": sill,
                       "foot": float(V[:, 2].min()), "buried": ground - sill, "width": float(np.linalg.norm(f1 - f0)),
                       "top": float(V[:, 2].max()), "storey": float(a)}
    else:
        out["door"] = None
    # --- frames per role
    fr, comp = {}, {}
    for role in ("plain", "ground", "facade", "door"):
        if role in g and len(g[role].faces):
            fr[role] = tri_frames(g[role], role)
            comp[role] = comps_of(g[role])
    # --- storey of the building (median facade storey)
    storey_m = None
    if "facade" in fr:
        t = fr["facade"]
        sm = 1 / np.abs(t["A"][t["ok"], 1, 1])
        if len(sm):
            storey_m = float(np.median(sm))
    out["storey"] = storey_m
    # --- facade area below v = 0 (non-clad)
    below = 0.0
    if not mirror:
        for role in ("facade", "door"):
            if role not in fr:
                continue
            t = fr[role]
            for i in np.nonzero(t["T"][:, :, 1].min(axis=1) < -1e-6)[0]:
                tot = clip_area(t["T"][i])
                if tot > 0:
                    below += t["area"][i] * clip_area(t["T"][i], hi=0.0) / tot
    out["below_v0"] = below
    # --- clad plain area below the first floor
    cb = 0.0
    if clad and "plain" in fr and storey_m:
        t = fr["plain"]
        top = floor_z + storey_m - 1e-3
        for i in np.nonzero((t["P"][:, :, 2].min(axis=1) < top) & t["ok"])[0]:
            sz = np.stack([np.einsum("ij,j->i", t["P"][i], t["h"][i]), t["P"][i][:, 2]], 1)
            tot = clip_area(sz)
            if tot > 0:
                cb += t["area"][i] * clip_area(sz, hi=top) / tot
    out["clad_below"] = cb
    # --- windows
    out.update(windows(fr, comp, mirror, surface, origin))
    # --- joints
    out["joints"] = joints(fr, comp, clad)
    return out


def comp_table(fr, comp, roles):
    """[(role, cid, face indices, normal, d, A, c)] for each component with vertical faces."""
    tab = []
    for role in roles:
        if role not in fr:
            continue
        t, lab = fr[role], comp[role]
        for cid in np.unique(lab):
            idx = np.nonzero((lab == cid) & t["ok"])[0]
            if not len(idx):
                continue
            w = t["area"][idx]
            n = (t["n"][idx] * w[:, None]).sum(0)
            n = n / max(np.linalg.norm(n), 1e-12)
            k = idx[np.argmax(w)]
            tab.append(dict(role=role, cid=int(cid), idx=idx, n=n, d=float(t["P"][k, 0] @ n), A=t["A"][k], c=t["c"][k],
                            h=t["h"][k]))
    return tab


def vkeys(t, idx):
    """{rounded position: (u, v)} over the faces idx."""
    out = {}
    for i in idx:
        for p, uv in zip(t["P"][i], t["T"][i]):
            out[tuple(np.round(p / KEY).astype(np.int64))] = uv
    return out


def to_3d(T, P, uv):
    """Points uv (k, 2) on the faces with UVs T (f, 3, 2) and positions P (f, 3, 3) -> positions (k, 3), NaN where
    no face holds the point."""
    out = np.full((len(uv), 3), np.nan)
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    v0, v1 = b - a, c - a
    den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
    ok = np.abs(den) > 1e-12
    for i, q in enumerate(uv):
        w = q - a
        l1 = np.where(ok, (w[:, 0] * v1[:, 1] - w[:, 1] * v1[:, 0]) / np.where(ok, den, 1), -1)
        l2 = np.where(ok, (v0[:, 0] * w[:, 1] - v0[:, 1] * w[:, 0]) / np.where(ok, den, 1), -1)
        inside = (l1 >= -1e-7) & (l2 >= -1e-7) & (l1 + l2 <= 1 + 1e-7)
        if inside.any():
            f = int(np.argmax(inside))
            out[i] = P[f, 0] + l1[f] * (P[f, 1] - P[f, 0]) + l2[f] * (P[f, 2] - P[f, 0])
    return out


def windows(fr, comp, mirror, surface=None, origin=(0.0, 0.0)):
    """Window cells, and for each whole one how far the ground along its sill (the stone sill's foot, 9 points under
    its width, sampled on the buildings' surface) stands over it ("sills": the ones over 1 cm)."""
    res = {"win_whole": 0, "win_partial": 0, "win_partial_below": 0, "door_cells": 0, "sills": []}
    if "facade" not in fr:
        return res
    tab = comp_table(fr, comp, ["facade"])
    t = fr["facade"]
    keys = [vkeys(t, c["idx"]) for c in tab]
    parent = list(range(len(tab)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a in range(len(tab)):
        for b in range(a + 1, len(tab)):
            ca, cb = tab[a], tab[b]
            if ca["n"] @ cb["n"] < RUN_COS:
                continue
            shared = keys[a].keys() & keys[b].keys()
            if not shared or np.abs(np.abs(np.diag(ca["A"])) - np.abs(np.diag(cb["A"]))).max() > 1e-4:
                continue
            if all(np.abs(keys[a][k] - keys[b][k]).max() < 1e-4 for k in shared):
                parent[find(a)] = find(b)
    sets = {}
    for i in range(len(tab)):
        sets.setdefault(find(i), []).append(i)
    # the door in facade UV: through the component whose vertices it shares
    door_uv, door_set = [], None
    if "door" in fr:
        dt = fr["door"]
        dpos = np.asarray(dt["P"]).reshape(-1, 3)
        dk = {tuple(np.round(p / KEY).astype(np.int64)) for p in dpos}
        for i, c in enumerate(tab):
            if dk & keys[i].keys():
                s = dpos @ c["h"]
                uv = (c["A"] @ np.stack([s, dpos[:, 2]], 0)).T + c["c"]
                hull = shapely.MultiPoint(uv).convex_hull
                if hull.area > 0:
                    door_uv.append(hull)
                    door_set = find(i)
                break
    for root, members in sets.items():
        door_poly = shapely.union_all(door_uv) if door_uv and root == door_set else None
        polys = [Polygon(t["T"][i]) for m in members for i in tab[m]["idx"]]
        polys = [p for p in polys if p.is_valid and p.area > 1e-12]
        if not polys:
            continue
        u = shapely.union_all(polys).buffer(1e-7)
        x0, y0, x1, y1 = u.bounds
        for j in range(math.floor(x0) - 1, math.ceil(x1) + 1):
            for k in range(math.floor(y0) - 1, math.ceil(y1) + 1):
                if mirror and k < 0:
                    wy = (k + 1 - WY[1], k + 1 - WY[0])
                else:
                    wy = (k + WY[0], k + WY[1])
                W = box(j + WX[0], wy[0], j + WX[1], wy[1])
                a = u.intersection(W).area / W.area
                if a <= 0.005:
                    continue
                if door_poly is not None and door_poly.intersection(W).area > 0.005 * W.area:
                    res["door_cells"] += 1
                    continue
                if a > 0.995:
                    res["win_whole"] += 1
                    if surface is not None:
                        Ts = np.concatenate([t["T"][tab[m]["idx"]] for m in members])
                        Ps = np.concatenate([t["P"][tab[m]["idx"]] for m in members])
                        q = np.column_stack([j + WX[0] + np.linspace(0.02, 0.98, 9) * (WX[1] - WX[0]),
                                             np.full(9, wy[0] + 1e-4)])
                        xyz = to_3d(Ts, Ps, q)
                        okp = np.isfinite(xyz[:, 0])
                        if okp.any():
                            g = surface.sample(xyz[okp, 0] + origin[0], xyz[okp, 1] + origin[1])
                            over = float(np.max(g - xyz[okp, 2]))
                            if over > 0.01:
                                res["sills"].append((round(over, 3), k))
                else:
                    res["win_partial"] += 1
                    if k < 0:
                        res["win_partial_below"] += 1
                    if DEBUG is not None:
                        DEBUG.append((j, k, round(a, 3), [round(x, 3) for x in u.bounds],
                                      [tab[m]["n"].round(2).tolist() for m in members][:1], len(members)))
    return res


def joints(fr, comp, clad):
    tab = comp_table(fr, comp, ["plain", "ground", "facade", "door"])
    keys = [vkeys(fr[c["role"]], c["idx"]) for c in tab]
    where = {}
    for i, k in enumerate(keys):
        for p in k:
            where.setdefault(p, []).append(i)
    pairs = set()
    for p, cs in where.items():
        for a in range(len(cs)):
            for b in range(a + 1, len(cs)):
                pairs.add((min(cs[a], cs[b]), max(cs[a], cs[b])))
    out = []
    for a, b in pairs:
        ca, cb = tab[a], tab[b]
        bay_a, bay_b = 1 / abs(ca["A"][0, 0]), 1 / abs(cb["A"][0, 0])
        st_a, st_b = 1 / abs(ca["A"][1, 1]), 1 / abs(cb["A"][1, 1])
        coplanar = bool(ca["n"] @ cb["n"] > RUN_COS)  # one wall, or a slight bend in it
        shared = keys[a].keys() & keys[b].keys()
        st = (st_a + st_b) / 2
        dv = max(abs(wrap(keys[a][k][1] - keys[b][k][1])) for k in shared) * st
        du = max(abs(wrap(keys[a][k][0] - keys[b][k][0])) for k in shared) * BAY if coplanar else 0.0
        mixed = clad and {ca["role"], cb["role"]} == {"plain", "ground"}  # cladding over brick: phase is moot
        out.append({"roles": [ca["role"], cb["role"]], "coplanar": coplanar,
                    "bay": [bay_a, bay_b], "storey": [st_a, st_b],
                    "dv": 0.0 if mixed else dv, "du": 0.0 if mixed else du})
    return out


def main():
    cap = pickle.load(open(sys.argv[1], "rb"))
    args, kw = cap["args"], dict(cap["kwargs"])
    ways, region, surface = args[0], args[1], args[2]
    ids = {w.polygon().wkb: w.id for w in ways}
    calls = []
    real = roofs.building_part_groups

    def rec(footprint, roof, base, origin, **k):
        g = real(footprint, roof, base, origin, **k)
        calls.append((footprint.wkb, k, g))
        return g
    roofs.building_part_groups = rec
    stats = {}
    kw["stats"] = stats
    t0 = time.time()
    meshes.building_meshes(*args, **kw)
    took = time.time() - t0
    roofs.building_part_groups = real
    by = {}
    for wkb, k, g in calls:
        by.setdefault(wkb, []).append((k, g))
    walls = kw.get("walls") or {}
    origin = (region.origin_e, region.origin_n)
    recs = []
    t1 = time.time()
    for wkb, seq in by.items():
        k, g = seq[-1]
        if k.get("door") is not None and not len(g["door"].faces):  # a floor tried that left no door: the one before
            k, g = next(((kk, gg) for kk, gg in reversed(seq) if len(gg["door"].faces)), (k, g))
        elif len(seq) == 1 + getattr(meshes, "DOOR_TRIES", -9) and all(len(gg["door"].faces) for _, gg in seq):
            # every floor tried (the door went back and forth): building_meshes keeps the one whose door stands least
            # over its ground, unburied
            st = [(kk["floor_z"] - meshes.door_ground(gg["door"], origin, surface), kk, gg) for kk, gg in seq]
            st = [x for x in st if x[0] >= -1e-6]
            if st:
                _, k, g = min(st, key=lambda x: x[0])
        wid = ids.get(wkb)
        wall = walls.get(wid)
        clad = wall in textures.UPPER
        r = measure_building(g, k.get("floor_z"), clad, f"facade_{wall}" in textures.MIRROR_V, origin, surface)
        r.update(id=wid, wall=wall, floor=k.get("floor_z"), facade=bool(k.get("facade")))
        recs.append(r)
    print(f"building_meshes {took:.1f} s, measure {time.time() - t1:.1f} s, {len(recs)} buildings, stats {stats}",
          "roofs from", roofs.__file__)
    json.dump({"stats": stats, "took": took, "buildings": recs}, open(sys.argv[2], "w"))


if __name__ == "__main__":
    main()
