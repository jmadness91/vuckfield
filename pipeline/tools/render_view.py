"""Render a perspective view of built regions with a numpy z-buffer: a quick look at what a viewpoint shows, before
the Unreal check (lessons.md, #10: render the view the owner complained about first).

Usage (from pipeline/):
  python tools/render_view.py <region> <viewpoint id> [out.png] [--regions a,b,...] [--size 960x540] [--hfov 90]
  python tools/render_view.py <region> --from E,N --at E,N [--eye 1.7] [out.png] ...

The camera stands where the region's manifest puts the viewpoint (from_bng, ground + eye) and looks at look_at_bng;
--from/--at place it anywhere (the eye is over the drawn ground there). --regions draws neighbours too (each at its
own origin, as in L_uckfield), so seams can be looked at. Colours are each material's mean texture colour, lit by a
fixed sun; trees are not drawn. A view is a check of geometry, not of how Unreal will light it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build" / "regions"
SUN = np.array([0.35, -0.45, 0.82])
SUN /= np.linalg.norm(SUN)
SKY = np.array([0.72, 0.82, 0.95])
TILE = 8          # triangles are split until they cover at most this many pixels a side
REACH_M = 600.0   # triangles further than this from the camera are not drawn


def region_triangles(rid: str, centre, reach: float, skip=("trees",)):
    """(triangles (k, 3, 3) BNG east/north/up, colours (k, 3)) of a built region's glbs near `centre`."""
    m = json.loads((BUILD / rid / "manifest.json").read_text())
    o = m["coordinates"]["origin_bng"]
    tris, cols = [], []
    for key, f in m["files"].items():
        if not isinstance(f, dict) or "file" not in f or not f["file"].endswith(".glb") or key in skip:
            continue
        scene = trimesh.load(BUILD / rid / f["file"], force="scene")
        for node in scene.graph.nodes_geometry:
            tf, gname = scene.graph[node]
            g = scene.geometry[gname].copy()
            g.apply_transform(tf)
            mat = getattr(g.visual, "material", None)
            tex = getattr(mat, "baseColorTexture", None)
            if tex is not None:
                c = np.asarray(tex.convert("RGB"), float).reshape(-1, 3).mean(axis=0) / 255
            elif mat is not None and getattr(mat, "baseColorFactor", None) is not None:
                c = np.asarray(mat.baseColorFactor[:3], float) / 255
            else:
                c = np.array([0.4, 0.55, 0.85]) if key == "water" else np.array([0.8, 0.8, 0.8])
            t = g.vertices[g.faces][:, :, [0, 2, 1]] * [1, -1, 1] + [o["e"], o["n"], 0]
            near = np.hypot(t[:, :, 0].mean(1) - centre[0], t[:, :, 1].mean(1) - centre[1]) < reach
            tris.append(t[near])
            cols.append(np.repeat(c[None], near.sum(), axis=0))
    return np.concatenate(tris), np.concatenate(cols)


def camera(eye, at, hfov_deg, size):
    f = np.asarray(at, float) - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    w, h = size
    focal = (w / 2) / np.tan(np.radians(hfov_deg) / 2)
    return f, r, u, focal


def project(p, eye, cam, size):
    f, r, u, focal = cam
    d = p - eye
    z = d @ f
    x = size[0] / 2 + focal * (d @ r) / np.maximum(z, 1e-6)
    y = size[1] / 2 - focal * (d @ u) / np.maximum(z, 1e-6)
    return x, y, z


def render(tris, cols, eye, at, size=(960, 540), hfov=90.0, near=0.2):
    cam = camera(eye, at, hfov, size)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    shade = cols * (0.45 + 0.55 * np.abs(n @ SUN))[:, None]
    w, h = size
    zbuf = np.full(w * h, np.inf)
    img = np.tile(SKY, (w * h, 1))
    for _ in range(12):  # split triangles too big on screen (or crossing the near plane) four ways
        x, y, z = project(tris.reshape(-1, 3), eye, cam, size)
        x, y, z = x.reshape(-1, 3), y.reshape(-1, 3), z.reshape(-1, 3)
        visible = (z.max(1) > near) & (x.max(1) >= 0) & (x.min(1) < w) & (y.max(1) >= 0) & (y.min(1) < h)
        visible |= (z.min(1) <= near) & (z.max(1) > near)
        tris, shade, x, y, z = tris[visible], shade[visible], x[visible], y[visible], z[visible]
        big = ((x.max(1) - x.min(1) > TILE) | (y.max(1) - y.min(1) > TILE) | (z.min(1) <= near)) & (z.max(1) > near)
        small = ~big & (z.min(1) > near)
        _raster(x[small], y[small], z[small], shade[small], zbuf, img, size)
        if not big.any():
            break
        t = tris[big]
        if len(t) > 4_000_000:
            break
        m01, m12, m20 = (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2, (t[:, 2] + t[:, 0]) / 2
        tris = np.concatenate([np.stack([t[:, 0], m01, m20], 1), np.stack([m01, t[:, 1], m12], 1),
                               np.stack([m20, m12, t[:, 2]], 1), np.stack([m01, m12, m20], 1)])
        shade = np.tile(shade[big], (4, 1))
    return (img.reshape(h, w, 3).clip(0, 1) * 255).astype(np.uint8)


def _raster(x, y, z, shade, zbuf, img, size):
    w, h = size
    if not len(x):
        return
    x0, y0 = np.floor(x.min(1)).astype(int), np.floor(y.min(1)).astype(int)
    iz = 1 / z
    det = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ok = np.abs(det) > 1e-12
    pix, depth, idx = [], [], []
    for dx in range(TILE + 1):
        for dy in range(TILE + 1):
            px, py = x0 + dx, y0 + dy
            cx, cy = px + 0.5, py + 0.5
            l1 = ((cx - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (cy - y[:, 0])) / np.where(ok, det, 1)
            l2 = ((x[:, 1] - x[:, 0]) * (cy - y[:, 0]) - (cx - x[:, 0]) * (y[:, 1] - y[:, 0])) / np.where(ok, det, 1)
            l0 = 1 - l1 - l2
            inside = ok & (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9) & (px >= 0) & (px < w) & (py >= 0) & (py < h)
            k = np.nonzero(inside)[0]
            pix.append(py[k] * w + px[k])
            depth.append(l0[k] * iz[k, 0] + l1[k] * iz[k, 1] + l2[k] * iz[k, 2])
            idx.append(k)
    pix, depth, idx = np.concatenate(pix), np.concatenate(depth), np.concatenate(idx)
    order = np.lexsort((-depth, pix))  # per pixel, nearest (largest 1/z) first
    pix, depth, idx = pix[order], depth[order], idx[order]
    first = np.ones(len(pix), bool)
    first[1:] = pix[1:] != pix[:-1]
    pix, d, idx = pix[first], 1 / depth[first], idx[first]
    win = d < zbuf[pix]
    zbuf[pix[win]] = d[win]
    img[pix[win]] = shade[idx[win]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("region")
    ap.add_argument("viewpoint", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--from", dest="frm")
    ap.add_argument("--at")
    ap.add_argument("--eye", type=float, default=1.7)
    ap.add_argument("--regions", default="")
    ap.add_argument("--size", default="960x540")
    ap.add_argument("--hfov", type=float, default=90.0)
    a = ap.parse_args(argv)
    size = tuple(int(v) for v in a.size.split("x"))
    m = json.loads((BUILD / a.region / "manifest.json").read_text())
    if a.frm:
        frm, at = [float(v) for v in a.frm.split(",")], [float(v) for v in a.at.split(",")]
        name = a.viewpoint or f"{a.region}_{int(frm[0])}_{int(frm[1])}"
    else:
        vp = next(v for v in m["viewpoints"] if v["id"] == a.viewpoint)
        frm, at, name = vp["from_bng"], vp["look_at_bng"], f"{a.region}_{a.viewpoint}"
    rids = [a.region] + [r for r in a.regions.split(",") if r]
    tris, cols = zip(*(region_triangles(r, frm, REACH_M) for r in rids))
    tris, cols = np.concatenate(tris), np.concatenate(cols)
    # the eye over the highest drawn surface under it (the road, not the terrain beneath it)
    below = _height_at(tris, frm)
    eye = np.array([frm[0], frm[1], below + a.eye])
    if a.frm is None:
        eye[2] = vp["ground_m"] + vp["eye_m"] if not vp.get("street_level") else below + vp["eye_m"]
        target = np.array([at[0], at[1], eye[2] + np.tan(np.radians(vp["rotation_deg"]["pitch"])) * np.hypot(at[0] - frm[0], at[1] - frm[1])])
    else:
        target = np.array([at[0], at[1], eye[2]])
    out = Path(a.out or f"{name}.png")
    Image.fromarray(render(tris, cols, eye, target, size, a.hfov)).save(out)
    print(out)
    return 0


def _height_at(tris, p) -> float:
    """The highest triangle surface over point p (east, north)."""
    t = tris[(np.abs(tris[:, :, 0].mean(1) - p[0]) < 5) & (np.abs(tris[:, :, 1].mean(1) - p[1]) < 5)]
    best = -np.inf
    for a, b, c in t:
        d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((p[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (p[1] - a[1])) / d
        l2 = ((b[0] - a[0]) * (p[1] - a[1]) - (p[0] - a[0]) * (b[1] - a[1])) / d
        if l1 >= 0 and l2 >= 0 and l1 + l2 <= 1:
            best = max(best, a[2] + l1 * (b[2] - a[2]) + l2 * (c[2] - a[2]))
    return float(best) if np.isfinite(best) else 0.0


if __name__ == "__main__":
    sys.exit(main())
