"""#158 look-first without a GPU: a CPU ray-caster of single tree crowns, as a GPU draws alpha-tested cards.

Each crown prototype of a checkout (trees.crown_mesh, textures.maps with the scratch leaf sets) is instanced at a
tree size (scale radius, radius, height, as the importer does) and seen from eye-level cameras at 10-40 m and from
under a crown, with the pixel size of a 1920 px wide, 90 degree view (so the mip levels match), trilinear mips, the
glTF cutoff (alpha > 0.5), both sides lit (a back face takes the flipped normal), a sun with alpha-tested shadows
through the crown, and a sky ambient. Not Blender or Unreal: a quick look at shape, gaps and mottling.

    python -I crownview.py <pipeline dir> <out dir> [scene ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

pipeline, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
only = set(sys.argv[3:])
sys.path.insert(0, str(pipeline))
from vuckfield import meshes, photos, textures, trees  # noqa: E402

assert Path(trees.__file__).resolve().is_relative_to(pipeline.resolve()), trees.__file__
photos.TEXTURES_DIR = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s13\sets")
textures.DISK_CACHE = None
out_dir.mkdir(parents=True, exist_ok=True)
import os  # noqa: E402
for _kv in filter(None, os.environ.get("VARIANT", "").split(";")):  # e.g. "trees.BROADLEAF_CARDS=104;textures.X=(1,2)"
    _k, _v = _kv.split("=", 1)
    _m, _n = _k.strip().split(".")
    assert hasattr({"trees": trees, "textures": textures}[_m], _n), _k
    setattr({"trees": trees, "textures": textures}[_m], _n, eval(_v))
    print("variant", _k, "=", _v)

THETA = (np.pi / 2) / 1920          # one pixel of a 1920 px, 90 degree view
SUN = np.array([0.45, -0.55, 0.70]); SUN /= np.linalg.norm(SUN)
SHADOW_M = 0.03                      # a shadow texel in metres
K = 40                               # card layers a ray may pass before giving up


class _Protos(dict):
    """Crown prototypes by index, made when first asked for: (kind, material, mesh arrays) in z-up, 1 m radius, 1 m
    tall."""
    def __missing__(self, k):
        inv = np.linalg.inv(meshes.Z_UP_TO_Y_UP)[:3, :3]
        m = trees.crown_mesh(k)
        name = m.visual.material.name[2:]
        tex = np.asarray(textures.maps(name)[0].convert("RGBA"), np.float32) / 255
        self[k] = dict(kind=trees.CROWN_KINDS[k], name=name, v=m.vertices @ inv.T, f=np.asarray(m.faces),
                       n=np.asarray(m.vertex_normals) @ inv.T, uv=np.asarray(m.visual.uv), tex=tex,
                       wrap_v=name.startswith("needles"))
        return self[k]


def protos():
    inv = np.linalg.inv(meshes.Z_UP_TO_Y_UP)[:3, :3]
    t = trees.trunk_mesh()
    return _Protos(), dict(v=t.vertices @ inv.T, f=np.asarray(t.faces))


def pyramid(tex):
    lv = [tex]
    while lv[-1].shape[0] > 1:
        a = lv[-1]
        lv.append(0.25 * (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]))
    return lv


def bilinear(img, u, v, wrap_v):
    h, w = img.shape[:2]
    x = u * w - 0.5
    y = (1 - v) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]

    def at(yy, xx):
        xx = np.clip(xx, 0, w - 1)
        yy = np.mod(yy, h) if wrap_v else np.clip(yy, 0, h - 1)
        return img[yy, xx]
    return ((1 - fx) * (1 - fy) * at(y0, x0) + fx * (1 - fy) * at(y0, x0 + 1) + (1 - fx) * fy * at(y0 + 1, x0)
            + fx * fy * at(y0 + 1, x0 + 1))


def trilinear(pyr, u, v, lam, wrap_v):
    lam = np.clip(lam, 0, len(pyr) - 1)
    l0 = np.floor(lam).astype(int)
    f = (lam - l0)[:, None]
    out = np.zeros((len(u), 4), np.float32)
    for l in np.unique(l0):
        m = l0 == l
        a = bilinear(pyr[l], u[m], v[m], wrap_v)
        b = bilinear(pyr[min(l + 1, len(pyr) - 1)], u[m], v[m], wrap_v)
        out[m] = (1 - f[m]) * a + f[m] * b
    return out


class Scene:
    def __init__(self, items, trunk_colour=(0.22, 0.16, 0.11)):
        """items: (proto dict or 'trunk', centre xyz, radius, height, yaw)."""
        P, UV, N, tid, texel = [], [], [], [], []
        self.tex, self.wrap = [], []
        for p, at, r, h, yaw in items:
            c, s = np.cos(yaw), np.sin(yaw)
            R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
            S = np.array([r, r, h])
            v = (p["v"] * S) @ R.T + at
            tri = v[p["f"]]
            P.append(tri)
            if "tex" in p:
                self.tex.append(pyramid(p["tex"]))
                self.wrap.append(p["wrap_v"])
                ti = len(self.tex) - 1
                uv = p["uv"][p["f"]]
                n = ((p["n"] / S) @ R.T)[p["f"]]
                e = np.stack([tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]], axis=2)          # T,3,2
                d = np.stack([uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]], axis=2)              # T,2,2
                J = e @ np.linalg.inv(d)                                                         # T,3,2
                hgt, wid = p["tex"].shape[:2]
                texel.append(np.sqrt(wid / np.linalg.norm(J[:, :, 0], axis=1) * hgt / np.linalg.norm(J[:, :, 1], axis=1)))
            else:
                ti = -1
                uv = np.zeros((len(tri), 3, 2))
                n = np.zeros_like(tri)
                texel.append(np.zeros(len(tri)))
            UV.append(uv)
            N.append(n)
            tid.append(np.full(len(tri), ti))
        self.P, self.UV, self.N = np.concatenate(P), np.concatenate(UV), np.concatenate(N)
        self.tid, self.texel = np.concatenate(tid), np.concatenate(texel)
        self.E1, self.E2 = self.P[:, 1] - self.P[:, 0], self.P[:, 2] - self.P[:, 0]
        fn = np.cross(self.E1, self.E2)
        self.fn = fn / np.maximum(np.linalg.norm(fn, axis=1), 1e-12)[:, None]
        self.trunk_colour = np.array(trunk_colour)
        lo, hi = self.P.reshape(-1, 3).min(0), self.P.reshape(-1, 3).max(0)
        self.centre, self.radius = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2

    def intersect(self, O, D):
        pvec = np.cross(D[:, None, :], self.E2[None])
        det = np.einsum("ntk,tk->nt", pvec, self.E1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tvec = O[:, None, :] - self.P[None, :, 0]
        b1 = np.einsum("ntk,ntk->nt", tvec, pvec) * inv
        qvec = np.cross(tvec, self.E1[None])
        b2 = np.einsum("nk,ntk->nt", D, qvec) * inv
        t = np.einsum("ntk,tk->nt", qvec, self.E2) * inv
        hit = ok & (b1 >= 0) & (b2 >= 0) & (b1 + b2 <= 1) & (t > 1e-4)
        return np.where(hit, t, np.inf), b1, b2

    def first(self, O, D, lam_of):
        """The first hit each ray stops at (alpha-tested): (tri, t, b1, b2), tri -1 for none."""
        t, b1, b2 = self.intersect(O, D)
        n = len(D)
        order = np.argsort(t, axis=1)[:, :K]
        tri = np.full(n, -1)
        th, u1, u2 = np.full(n, np.inf), np.zeros(n), np.zeros(n)
        rows = np.arange(n)
        for k in range(order.shape[1]):
            ti = order[:, k]
            tk = t[rows, ti]
            live = (tri < 0) & np.isfinite(tk)
            if not live.any():
                break
            idx = np.nonzero(live)[0]
            tt, bb1, bb2, tr = tk[idx], b1[idx, ti[idx]], b2[idx, ti[idx]], ti[idx]
            stop = self.tid[tr] < 0
            for x in np.unique(self.tid[tr]):
                if x < 0:
                    continue
                m = self.tid[tr] == x
                uv = self.UV[tr[m]]
                w0 = 1 - bb1[m] - bb2[m]
                u = w0 * uv[:, 0, 0] + bb1[m] * uv[:, 1, 0] + bb2[m] * uv[:, 2, 0]
                v = w0 * uv[:, 0, 1] + bb1[m] * uv[:, 1, 1] + bb2[m] * uv[:, 2, 1]
                lam = lam_of(tr[m], tt[m], D[idx[m]] if D.ndim == 2 else D)
                a = trilinear(self.tex[x], u, v, lam, self.wrap[x])
                stop[np.nonzero(m)[0]] = a[:, 3] > 0.5
            hit = idx[stop]
            tri[hit], th[hit], u1[hit], u2[hit] = tr[stop], tt[stop], bb1[stop], bb2[stop]
        return tri, th, u1, u2

    def render(self, eye, look, w, h):
        eye, look = np.asarray(eye, float), np.asarray(look, float)
        fwd = look - eye; fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, [0, 0, 1.0]); right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        xs = (np.arange(w) - w / 2 + 0.5) * THETA
        ys = (h / 2 - np.arange(h) - 0.5) * THETA
        X, Y = np.meshgrid(np.tan(xs), np.tan(ys))
        D = fwd + X[..., None] * right + Y[..., None] * up
        D = (D / np.linalg.norm(D, axis=-1, keepdims=True)).reshape(-1, 3)
        # sky and ground
        z = D[:, 2]
        sky = np.stack([0.32 + 0.25 * (1 - z), 0.52 + 0.2 * (1 - z), 0.82 + 0.05 * (1 - z)], 1).clip(0, 1) ** 2.2
        img = sky.copy()
        g = z < 0
        tg = -eye[2] / np.where(g, z, -1)
        img[g] = np.array([0.30, 0.42, 0.20]) ** 2.2 * 1.6
        # rays near the tree
        oc = self.centre - eye
        along = D @ oc
        miss = np.linalg.norm(oc) ** 2 - along ** 2 > self.radius ** 2
        cand = np.nonzero(~miss)[0]
        for s in range(0, len(cand), 4096):
            idx = cand[s:s + 4096]
            d = D[idx]
            O = np.broadcast_to(eye, d.shape)

            def lam_primary(tr, tt, dd):
                cosi = np.abs(np.einsum("nk,nk->n", self.fn[tr], dd))
                return np.log2(np.maximum(self.texel[tr] * tt * THETA / np.sqrt(np.maximum(cosi, 0.05)), 1e-9))
            tri, th, b1, b2 = self.first(np.ascontiguousarray(O), d, lam_primary)
            hit = tri >= 0
            if not hit.any():
                continue
            hi = np.nonzero(hit)[0]
            tr = tri[hi]
            P = eye + d[hi] * th[hi, None]
            w0 = 1 - b1[hi] - b2[hi]
            colour = np.zeros((len(hi), 3))
            nrm = np.zeros((len(hi), 3))
            for x in np.unique(self.tid[tr]):
                m = self.tid[tr] == x
                if x < 0:
                    colour[m] = self.trunk_colour ** 2.2
                    nrm[m] = self.fn[tr[m]] * np.sign(-np.einsum("nk,nk->n", self.fn[tr[m]], d[hi[m]]))[:, None]
                    continue
                uv = self.UV[tr[m]]
                u = w0[m] * uv[:, 0, 0] + b1[hi[m]] * uv[:, 1, 0] + b2[hi[m]] * uv[:, 2, 0]
                v = w0[m] * uv[:, 0, 1] + b1[hi[m]] * uv[:, 1, 1] + b2[hi[m]] * uv[:, 2, 1]
                lam = lam_primary(tr[m], th[hi[m]], d[hi[m]])
                colour[m] = trilinear(self.tex[x], u, v, lam, self.wrap[x])[:, :3] ** 2.2
                nv = self.N[tr[m]]
                nn = w0[m, None] * nv[:, 0] + b1[hi[m], None] * nv[:, 1] + b2[hi[m], None] * nv[:, 2]
                back = np.einsum("nk,nk->n", self.fn[tr[m]], d[hi[m]]) > 0
                nn[back] *= -1
                nrm[m] = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-9)[:, None]
            # sun shadows through the crown
            so = P + SUN * 0.02
            sd = np.broadcast_to(SUN, so.shape).copy()

            def lam_shadow(tr2, tt2, dd):
                return np.log2(np.maximum(self.texel[tr2] * SHADOW_M, 1e-9))
            stri, *_ = self.first(np.ascontiguousarray(so), sd, lam_shadow)
            lit = (stri < 0).astype(float)
            diff = np.maximum(nrm @ SUN, 0) * lit
            amb = 0.35 + 0.25 * nrm[:, 2]
            light = 2.6 * diff[:, None] * np.array([1.0, 0.96, 0.88]) + amb[:, None] * np.array([0.55, 0.65, 0.85])
            img[idx[hi]] = colour * light
        img = 1 - np.exp(-1.3 * img)
        img = img.clip(0, 1) ** (1 / 2.2)
        return (img.reshape(h, w, 3) * 255).round().astype(np.uint8)


def main():
    ps, trunk = protos()
    broad = [k for k, kind in enumerate(trees.CROWN_KINDS) if kind == "broadleaf"]
    new = trees.CROWN_VARIANTS == 8

    def pick(band, tall):  # this checkout's prototype for a (band, tall) tree
        if new:
            return trees.crown_variant(False, (1.8, 3.4, 5.5)[band], (1.8, 3.4, 5.5)[band] * (5 if tall else 2.3))
        return broad[0]

    def tree(k, r, h, yaw=0.3, at=(0, 0, 0)):
        return [(ps[k], np.array(at, float), r, h, yaw), (trunk, np.array(at, float), r, h, yaw)]

    scenes = {
        # name: (items, eye, look, w, h)
        "under-large-tall": (tree(pick(2, True), 5.5, 20.0), (3.0, -2.0, 1.7), (0, 0, 13.0), 1280, 720),
        "medium-squat-10m": (tree(pick(1, False), 3.4, 7.8), (0, -10, 1.7), (0, 0, 4.6), 900, 900),
        "medium-squat-20m": (tree(pick(1, False), 3.4, 7.8), (0, -20, 1.7), (0, 0, 4.6), 450, 450),
        "medium-squat-40m": (tree(pick(1, False), 3.4, 7.8), (0, -40, 1.7), (0, 0, 4.6), 225, 225),
        "small-tall-10m": (tree(pick(0, True), 1.9, 9.5), (0, -10, 1.7), (0, 0, 5.5), 700, 1000),
        "large-squat-30m": (tree(pick(2, False), 5.5, 12.5), (0, -30, 1.7), (0, 0, 7.0), 700, 520),
    }
    for name, (items, eye, look, w, h) in scenes.items():
        if only and name not in only:
            continue
        img = Scene(items).render(eye, look, w, h)
        Image.fromarray(img).save(out_dir / f"{name}.png")
        print("wrote", out_dir / f"{name}.png", flush=True)


main()
