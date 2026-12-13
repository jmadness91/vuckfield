"""Reviewer, #127 step 3: main's roads.glb against the change's, region by region, on what is drawn.

usage: python -I rev_glb.py <main regions root> <change regions root> [region ...]

Per region:
- every material's faces, up-facing faces, plan area of the up faces, 3D area (all geometries of that material);
- the paved tops (M_footway, M_paving, M_path, up faces), merged by position (0.1 mm): main's vertices all kept? the
  change's new ones each on an edge of main's tops (plan and height)? heights at common positions; the outline's
  length (edges one face uses) and its part not on main's outline (holes);
- skirts (M_kerb, and M_path's faces that are not up): faces, area, and their top line's length;
- paving UVs: distortion (singular values of d uv / d plan, area weighted), folds (least singular value < 0.05),
  mirrored share; the kerb: paving top edges on a kerb skirt's top, by |v mod flag| at both ends and by how far v
  changes along them (courses parallel to the kerb, the first whole at it); texture seams inside the paving (an edge
  two faces share by position with other UVs): their length, and how much of it keeps the joints (both u and v agree
  mod a flag);
- seams: every material's texture phase at the top vertices two regions share on their common edge.
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import shapely
import trimesh

FLAG = 0.45
TILE = {"M_footway": 1.0, "M_paving": 2.7, "M_path": 3.0, "M_kerb": None, "M_tarmac": 2.0}
TOPS = ("M_footway", "M_paving", "M_path")
REGIONS = Path(r"C:\source\vuckfield-textures\regions")


def load(root, rid):
    d = root / rid
    m = json.loads((d / "manifest.json").read_text())
    o = m["coordinates"]["origin_bng"]
    scene = trimesh.load(d / "roads.glb", force="scene", process=False)
    out = []
    for g in scene.geometry.values():
        name = getattr(g.visual.material, "name", "")
        v = np.asarray(g.vertices, float)
        p = np.column_stack([v[:, 0] + o["e"], o["n"] - v[:, 2], v[:, 1]])  # BNG e, n, height
        uv = None if g.visual.uv is None else np.asarray(g.visual.uv, float)
        out.append((name, p, np.asarray(g.faces), uv, g.face_normals[:, 1] > 0.5))
    return out


def plan_area(p, f):
    a, b = p[f[:, 1], :2] - p[f[:, 0], :2], p[f[:, 2], :2] - p[f[:, 0], :2]
    return np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2


def area3(p, f):
    return np.linalg.norm(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), axis=1) / 2


def keyed(p):
    return np.round(p[:, :2] * 1e4).astype(np.int64)


def merged_tops(geoms):
    """All paved tops as one mesh merged by plan position: (positions (k, 3), faces into them, material per face)."""
    P, F, M = [], [], []
    n = 0
    for name, p, f, uv, up in geoms:
        if name in TOPS and up.any():
            P.append(p)
            F.append(f[up] + n)
            M += [name] * int(up.sum())
            n += len(p)
    P = np.vstack(P)
    k = keyed(P)
    uk, first, inv = np.unique(k, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    return P[first], inv[np.vstack(F)], np.array(M), P, inv


def outline(F):
    e = np.sort(F[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    u, c = np.unique(e, axis=0, return_counts=True)
    return u[c == 1], u[c > 2]


def summary(geoms):
    out = {}
    for name, p, f, uv, up in geoms:
        r = out.setdefault(name, np.zeros(5))
        r += [len(f), up.sum(), plan_area(p, f[up]).sum(), area3(p, f).sum(), len(p)]
    return out


def skirt_line(geoms):
    """Skirts (M_kerb faces; M_path faces not up): count, area, and their top edges' plan length (each quad's edge
    between its two highest... approximated as the up-facing tops' outline it hangs from: measured separately)."""
    out = {}
    for name, p, f, uv, up in geoms:
        if name == "M_kerb" or (name == "M_path"):
            sel = ~up
            r = out.setdefault(name, np.zeros(2))
            r += [sel.sum(), area3(p, f[sel]).sum()]
    return out


def paving_uv(geoms, kerb_line):
    rows = []
    for name, p, f, uv, up in geoms:
        if name != "M_paving" or not up.any():
            continue
        f = f[up]
        q = uv * 2.7
        a = plan_area(p, f)
        ok = a > 1e-6
        X = np.stack([p[f[:, 1], :2] - p[f[:, 0], :2], p[f[:, 2], :2] - p[f[:, 0], :2]], axis=2)
        U = np.stack([q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]], axis=2)
        J = U[ok] @ np.linalg.inv(X[ok])
        s = np.linalg.svd(J, compute_uv=False)
        dist = np.abs(s - 1).max(axis=1)
        w = a[ok]
        rows.append(dict(area=w.sum(), d2=w[dist > 0.02].sum(), d5=w[dist > 0.05].sum(), d10=w[dist > 0.10].sum(),
                         d20=w[dist > 0.2].sum(), d50=w[dist > 0.5].sum(), fold=w[s[:, 1] < 0.05].sum(),
                         nfold=int((s[:, 1] < 0.05).sum()), mirror=w[np.linalg.det(J) < 0].sum()))
        # kerb edges: both ends on a kerb skirt's top
        k = keyed(p)
        onk = shapely.dwithin(kerb_line, shapely.points(p[:, :2]), 1e-3)
        e = f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
        ke = e[onk[e[:, 0]] & onk[e[:, 1]]]
        L = np.linalg.norm(p[ke[:, 1], :2] - p[ke[:, 0], :2], axis=1)
        va, vb = q[ke[:, 0], 1], q[ke[:, 1], 1]
        wrap = lambda x: np.abs((x / FLAG + 0.5) % 1 - 0.5) * FLAG  # noqa: E731
        whole = (wrap(va) < 0.01) & (wrap(vb) < 0.01)
        slope = np.abs(vb - va) / np.maximum(L, 1e-9)
        rows[-1].update(kerbL=L.sum(), kerb_whole=L[whole].sum(), kerb_par=L[slope < 0.02].sum(),
                        kerb_v0=L[(np.abs(va) < 0.01) & (np.abs(vb) < 0.01)].sum())
        # texture seams inside the paving: edges shared by position, different uv
        ek = np.sort(np.column_stack([k[e[:, 0]] @ [1, 1 << 31], k[e[:, 1]] @ [1, 1 << 31]]), axis=1)
        order = np.lexsort((ek[:, 1], ek[:, 0]))
        eks, es = ek[order], e[order]
        same = (eks[1:] == eks[:-1]).all(axis=1)
        i = np.flatnonzero(same)
        A, B = es[i], es[i + 1]
        # match ends by position
        swap = ~(k[A[:, 0]] == k[B[:, 0]]).all(axis=1)
        B = np.where(swap[:, None], B[:, ::-1], B)
        diff = np.maximum(np.abs(q[A[:, 0]] - q[B[:, 0]]).max(axis=1), np.abs(q[A[:, 1]] - q[B[:, 1]]).max(axis=1))
        seam = diff > 1e-4
        Ls = np.linalg.norm(p[A[seam, 1], :2] - p[A[seam, 0], :2], axis=1)
        dd = np.maximum(np.abs(((q[A[seam, 0]] - q[B[seam, 0]]) / FLAG + 0.5) % 1 - 0.5).max(axis=1),
                        np.abs(((q[A[seam, 1]] - q[B[seam, 1]]) / FLAG + 0.5) % 1 - 0.5).max(axis=1))
        rows[-1].update(seamL=Ls.sum(), seam_inphase=Ls[dd < 0.02].sum())
    return rows


def carriage_outline(root, rid, geoms):
    """The carriageway's outline in plan: the up faces of M_tarmac (roads.glb) and of each road landmark's glb (one
    mostly up-facing: not a building), merged by position, their edges one face uses."""
    parts = [(p, f[up]) for name, p, f, uv, up in geoms if name == "M_tarmac"]
    m = json.loads((root / rid / "manifest.json").read_text())
    o = m["coordinates"]["origin_bng"]
    for path in (root / rid).glob("landmark_*.glb"):
        sc = trimesh.load(path, force="scene", process=False)
        for g in sc.geometry.values():
            up = g.face_normals[:, 1] > 0.5
            if g.area_faces[up].sum() < 0.5 * g.area:
                continue
            v = np.asarray(g.vertices, float)
            parts.append((np.column_stack([v[:, 0] + o["e"], o["n"] - v[:, 2], v[:, 1]]), np.asarray(g.faces)[up]))
    P = np.vstack([p for p, _ in parts])
    off = np.cumsum([0] + [len(p) for p, _ in parts])
    F = np.vstack([f + off[i] for i, (_, f) in enumerate(parts)])
    _, first, inv = np.unique(keyed(P), axis=0, return_index=True, return_inverse=True)
    F = inv.ravel()[F]
    P = P[first]
    o1, _ = outline(F)
    return shapely.union_all(shapely.linestrings(np.stack([P[o1[:, 0], :2], P[o1[:, 1], :2]], axis=1)))


def main():
    a_root, b_root = Path(sys.argv[1]), Path(sys.argv[2])
    ids = sys.argv[3:] or sorted(p.name for p in b_root.iterdir() if (p / "roads.glb").exists())
    seam = {"main": {}, "pv": {}}
    for rid in ids:
        bb = json.loads((REGIONS / f"{rid}.json").read_text())["bbox_bng"]
        ga, gb = load(a_root, rid), load(b_root, rid)
        print(f"== {rid}")
        sa, sb = summary(ga), summary(gb)
        for name in sorted(set(sa) | set(sb)):
            x, y = sa.get(name, np.zeros(5)), sb.get(name, np.zeros(5))
            print(f"  {name:10} faces {int(x[0]):7}->{int(y[0]):7} up {int(x[1]):7}->{int(y[1]):7} "
                  f"plan(up) {x[2]:11.4f}->{y[2]:11.4f} ({y[2] - x[2]:+.4f}) area3 {x[3]:11.4f}->{y[3]:11.4f} "
                  f"({y[3] - x[3]:+.4f}) verts {int(x[4])}->{int(y[4])}")
        Pa, Fa, Ma, _, _ = merged_tops(ga)
        Pb, Fb, Mb, _, _ = merged_tops(gb)
        ka, kb = {tuple(x): i for i, x in enumerate(keyed(Pa))}, {tuple(x): i for i, x in enumerate(keyed(Pb))}
        lost = [k for k in ka if k not in kb]
        new = [k for k in kb if k not in ka]
        common = [(ka[k], kb[k]) for k in ka if k in kb]
        ia, ib = np.array([c[0] for c in common]), np.array([c[1] for c in common])
        dz = np.abs(Pa[ia, 2] - Pb[ib, 2]).max() if len(common) else 0
        # new vertices on main's top edges (plan) and at their height
        ea = np.unique(np.sort(Fa[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
        segs = shapely.linestrings(np.stack([Pa[ea[:, 0], :2], Pa[ea[:, 1], :2]], axis=1))
        tree = shapely.STRtree(segs)
        nb = np.array([kb[k] for k in new]) if new else np.zeros(0, int)
        off_plan, off_z = 0.0, 0.0
        if len(nb):
            pts = shapely.points(Pb[nb, :2])
            (src, j), dist = tree.query_nearest(pts, return_distance=True, all_matches=False)
            off_plan = dist.max()
            a0, a1 = Pa[ea[j, 0]], Pa[ea[j, 1]]
            t = np.einsum("ij,ij->i", Pb[nb[src], :2] - a0[:, :2], a1[:, :2] - a0[:, :2]) / np.maximum(
                np.einsum("ij,ij->i", a1[:, :2] - a0[:, :2], a1[:, :2] - a0[:, :2]), 1e-18)
            off_z = np.abs(a0[:, 2] + t * (a1[:, 2] - a0[:, 2]) - Pb[nb[src], 2]).max()
        oa, ma3 = outline(Fa)
        ob, mb3 = outline(Fb)
        la = np.linalg.norm(Pa[oa[:, 1], :2] - Pa[oa[:, 0], :2], axis=1).sum()
        lb = np.linalg.norm(Pb[ob[:, 1], :2] - Pb[ob[:, 0], :2], axis=1)
        # outline edges of the change not on main's outline
        ol = shapely.union_all(shapely.linestrings(np.stack([Pa[oa[:, 0], :2], Pa[oa[:, 1], :2]], axis=1)))
        mid = shapely.points((Pb[ob[:, 0], :2] + Pb[ob[:, 1], :2]) / 2)
        off = ~shapely.dwithin(ol, mid, 1e-4)
        print(f"  tops merged: verts {len(Pa)}->{len(Pb)} lost {len(lost)} new {len(new)}; new off main's edges: plan "
              f"{off_plan:.2e} m, height {off_z:.2e} m; common heights max |dz| {dz:.2e}")
        print(f"  outline {la:.4f} -> {lb.sum():.4f} m; change's outline edges off main's: {off.sum()} "
              f"({lb[off].sum():.4f} m); edges of 3+ faces {len(ma3)}->{len(mb3)}")
        if off.any():
            c = (Pb[ob[off, 0], :2] + Pb[ob[off, 1], :2]) / 2
            print("    e.g.", np.round(c[:5], 2).tolist(), "lengths", np.round(lb[off][:5], 5).tolist())
        ska, skb = skirt_line(ga), skirt_line(gb)
        for name in sorted(set(ska) | set(skb)):
            x, y = ska.get(name, np.zeros(2)), skb.get(name, np.zeros(2))
            print(f"  skirt {name:8} faces {int(x[0])}->{int(y[0])} area {x[1]:.4f}->{y[1]:.4f} ({y[1] - x[1]:+.4f})")
        for tag, g, root in (("main", ga, a_root), ("pv", gb, b_root)):
            for r in paving_uv(g, carriage_outline(root, rid, g)):
                print(f"  paving uv {tag}: " + " ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}"
                                                      for k, v in r.items()))
        # seams
        for tag, g in (("main", ga), ("pv", gb)):
            for name, p, f, uv, up in g:
                if name not in TOPS or not up.any() or uv is None:
                    continue
                used = np.unique(f[up])
                e, n = p[used, 0], p[used, 1]
                on = (np.minimum(np.abs(e - bb["min_e"]), np.abs(e - bb["max_e"])) < 1e-3) | \
                     (np.minimum(np.abs(n - bb["min_n"]), np.abs(n - bb["max_n"])) < 1e-3)
                tile = TILE[name]
                period = FLAG if name == "M_paving" else tile
                for i in used[on]:
                    key = (name, round(p[i, 0] * 100), round(p[i, 1] * 100))
                    seam[tag].setdefault(rid, {}).setdefault(key, []).append(uv[i] * tile / period)
    for tag in ("main", "pv"):
        tot = {}
        for a, b in itertools.combinations(sorted(seam[tag]), 2):
            common = set(seam[tag][a]) & set(seam[tag][b])
            by = {}
            for k in common:
                best = min(np.abs(((ua - ub) + 0.5) % 1 - 0.5).max() for ua in seam[tag][a][k] for ub in seam[tag][b][k])
                c = by.setdefault(k[0], [0, 0])
                c[0] += best < 0.01
                c[1] += 1
            for mat, (ok, n) in by.items():
                t = tot.setdefault(mat, [0, 0])
                t[0] += ok
                t[1] += n
            if by:
                print(f"  seam {tag} {a}|{b}: " + "  ".join(f"{m} {ok}/{n}" for m, (ok, n) in sorted(by.items())))
        print(f"seams {tag}: " + "  ".join(f"{m} {ok}/{n}" for m, (ok, n) in sorted(tot.items())))


main()
