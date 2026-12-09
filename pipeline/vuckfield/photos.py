"""Photographic CC0 texture sets (D76): where each comes from and the maps it gives.

`tools/fetch_textures.py` downloads each set into its own directory, data/cache/textures/<set id>/ (shared,
never committed, D17). Each map is pinned by its sha256, so a build either reads exactly these pixels or, when a
set is absent (CI, a fresh checkout), leaves its materials procedural (textures.py). A map present but not as
pinned is an error, never a silent fallback. Downloads are untrusted: the fetch tool keeps only the pinned maps.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from .region import CACHE_DIR

TEXTURES_DIR = CACHE_DIR / "textures"
ROLES = ("color", "normal", "roughness", "ao")  # normal: OpenGL convention (+Y up), as glTF expects


@dataclass(frozen=True)
class PhotoSet:
    id: str                 # its directory under data/cache/textures
    source: str             # "ambientcg" | "polyhaven"
    asset: str              # the library's own id
    page: str               # where a person can see it and its licence
    licence: str
    download: str | tuple[str, ...]  # a zip of maps (ambientCG), or one URL per role (Poly Haven)
    files: tuple[tuple[str, str, str], ...]  # (role, file name in the set's directory, sha256)

    def path(self, role: str) -> Path:
        return TEXTURES_DIR / self.id / dict((r, f) for r, f, _ in self.files)[role]

    def has(self, role: str) -> bool:
        return any(r == role for r, _, _ in self.files)

    def present(self) -> bool:
        return all((TEXTURES_DIR / self.id / f).exists() for _, f, _ in self.files)

    def label(self) -> str:
        return f"{self.source}:{self.asset}"


def _acg(asset: str, pins: dict[str, str], ao: bool = True) -> PhotoSet:
    """ao: the set ships an ambient occlusion map (not all do; without one, occlusion is 1)."""
    names = {"color": "Color", "normal": "NormalGL", "roughness": "Roughness", "ao": "AmbientOcclusion"}
    return PhotoSet(f"ambientcg-{asset}", "ambientcg", asset, f"https://ambientcg.com/view?id={asset}", "CC0 1.0",
                    f"https://ambientcg.com/get?file={asset}_2K-JPG.zip",
                    tuple((r, f"{asset}_2K-JPG_{names[r]}.jpg", pins.get(r, "")) for r in ROLES if ao or r != "ao"))


def _ph(asset: str, pins: dict[str, str]) -> PhotoSet:
    names = {"color": "diff", "normal": "nor_gl", "roughness": "rough", "ao": "ao"}
    files = tuple((r, f"{asset}_{names[r]}_2k.jpg", pins.get(r, "")) for r in ROLES)
    return PhotoSet(f"polyhaven-{asset}", "polyhaven", asset, f"https://polyhaven.com/a/{asset}", "CC0 1.0",
                    tuple(f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/{asset}/{f}" for _, f, _ in files),
                    files)


SETS: dict[str, PhotoSet] = {s.id: s for s in (
    # Red-brown facing brick, stretcher bond (ambientCG: 2.4 x 1.2 m).
    _acg("Bricks085", {"color": "b309bab11b16d75e067b532f2fa0b2a46f376f55fbcbd6940689f43d1960cd5e",
                       "normal": "45ba710ee2a5cc0de9dd5e5a9b1241b77ca790022c15fb3e193ed27416d3e72f",
                       "roughness": "0930068ad9f8a85d790b504e0946498827fc2087957cae70fd1d2b9d4d5d0307",
                       "ao": "55ded87a6bae3143fc2b483a7dcfe3cac2adba0e860dc14df60f645d760e6d38"}),
    # Buff stock brick (2.4 x 1.2 m).
    _acg("Bricks105", {"color": "5012466e278ae7972aa59ae1b0dc7cfe2c40c476ecc66da8db8d79ac473ee8ba",
                       "normal": "c3e23095bbc22a2d418559ac480863ef819d42fb1670b591ebf90d1b1f238cee",
                       "roughness": "5541c9c6de96f9639432f086996d3e26ebfbf8aa2db6117d755844d55b186797",
                       "ao": "0fe4e6148ba2bc80bdcaf9c8b99d2e30c163ee69305908bdacb00ded7870685f"}),
    # White painted render.
    _acg("PaintedPlaster017", {"color": "1690e0a8839a1db6ac7e339929ddfad885b5c34145ea206f2aa03d7669f73f44",
                               "normal": "8cacf9983fedd60bf28faa231d841ada117298ed4daa8675d3bf771069144470",
                               "roughness": "c22b06fa7c7ad48fd1218575899627a68d0340af1133330881bc04587689179e"},
         ao=False),
    # Painted overlapping boards: weatherboarding.
    _acg("WoodSiding009", {"color": "a54c4735df8cf6effc0cc2b85dab50f1d228493cc98090970bbb8d11b4844bc3",
                           "normal": "d1dc5fb165bc915a5345f70b64339f5378b19ef9558198ee1e9cdde5f9519984",
                           "roughness": "983c17c21a05e95c0127e6ba02bab4a70d25d6578535452356eac3ef07cf8c69"},
         ao=False),
    # Plain clay tiles, weathered (Poly Haven: 2 x 2 m): tile-hanging.
    _ph("roof_3", {"color": "421c31130dd10820c057833dadcadcb1d048d788ba2ed1f22f42a9e02df265c3",
                   "normal": "e6b3e971d7164427c8be45be35493cbfcbf838c44d9441a6aa8d169e0a862764",
                   "roughness": "c7243054082081e48922ba2e4bb7ac8b46469f6a0c8f6951dba79c57fbeb74b0",
                   "ao": "d76c4106bc78a0fbd0044900bb69600aeff7479f4c4bd6ef99c0db3541552a6d"}),
)}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def available(set_id: str) -> bool:
    """Whether the set's maps are all in the cache, checked against their pins (an error if one differs).
    VUCKFIELD_PHOTOS=0 says no for every set: the build as CI makes it, without the sets."""
    s = SETS[set_id]
    if os.environ.get("VUCKFIELD_PHOTOS", "1") == "0":
        return False
    if not s.present():
        if (TEXTURES_DIR / s.id).exists():  # half a set would mix photographic and procedural walls of one kind
            raise RuntimeError(f"{TEXTURES_DIR / s.id} lacks some of its maps; re-fetch with "
                               "`python -I tools/fetch_textures.py`, or delete the directory")
        return False
    for role, name, pin in s.files:
        got = _sha256(TEXTURES_DIR / s.id / name)
        if got != pin:
            raise RuntimeError(f"{s.id}/{name}: sha256 {got} is not the pinned {pin or '(none)'}; re-fetch with "
                               "`python -I tools/fetch_textures.py` or update the pin in photos.py deliberately")
    return True


@lru_cache(maxsize=None)
def load(set_id: str, role: str) -> np.ndarray:
    """A map as float32 in [0, 1]: RGB for color and normal, one channel for roughness and ao."""
    if not available(set_id):
        raise FileNotFoundError(f"texture set {set_id} is not in {TEXTURES_DIR}")
    with Image.open(SETS[set_id].path(role)) as im:
        im = im.convert("RGB" if role in ("color", "normal") else "L")
        return np.asarray(im, dtype=np.float32) / 255.0


# --- wall tiles ----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Kind:
    """How a wall kind is made from its set. courses: rows of units (brick courses, boards, tile courses) in the set's
    image height, which tiles with exactly that many; None for a surface without courses (render), drawn at the set's
    own scale (size_m, the image's extent as published). course_m: the course drawn (UK brick 75 mm with its joint).
    joints: a course is cut at perpend joints (dark in the AO map), so the tile's seam falls in a joint; otherwise
    (boards, render) the seam is crossfaded. colour: the base colour's mean pulled to this sRGB (None: as photographed).
    roughness: the roughness map's mean pulled to this. ao: how much of the set's occlusion to keep (roof_3's is
    deep: a roof's tile gaps, too dark on a wall lit from the side)."""
    set_id: str
    courses: int | None
    course_m: float | None
    size_m: tuple[float, float]
    colour: tuple[int, int, int] | None
    roughness: float
    joints: bool
    ao: float = 1.0
    laps: float = 0.0  # boards: how much darker the shadow under each lap is drawn (the photograph's is faint)
    lap_m: float = 0.006  # and how far down it reaches (a board's lap; a clay tile's is deeper)
    paint: float = 0.0  # how much of the colour is the target's own hue (1: painted, the photograph's light and shade
                        # only; its grain's tints, yellow-green in WoodSiding009 and roof_3's lichen, go)
    mortar: tuple[int, int, int] | None = None  # bricks and mortar pulled apart: colour for the bricks, this for the
                                                # mortar (told apart by saturation), so neither tints the other


KINDS = {
    # Bricks a warm red-orange like Uckfield's stock brick, the photograph's wide lime joints a little darker (its
    # bricks average (139, 96, 79), a greyed brown-red, and its joints, 32 % of the wall, read pale pink from afar).
    "brick_red": Kind("ambientcg-Bricks085", 14, 0.075, (2.4, 1.2), (152, 70, 46), 0.85, True,
                      mortar=(150, 143, 130)),
    "brick_buff": Kind("ambientcg-Bricks105", 16, 0.075, (2.4, 1.2), (194, 164, 116), 0.85, True),
    "render": Kind("ambientcg-PaintedPlaster017", None, None, (2.4, 1.2), (226, 224, 216), 0.9, False),
    "render_cream": Kind("ambientcg-PaintedPlaster017", None, None, (2.4, 1.2), (226, 212, 178), 0.9, False),
    # Long boards: the photograph's one vertical joint is cut out and the rest stretched over the bay (D76 review:
    # its joint, repeated in every board, read as short planks).
    "weatherboard": Kind("ambientcg-WoodSiding009", 8, 0.15, (2.4, 1.2), (226, 224, 214), 0.75, False, laps=0.45,
                         paint=1.0),
    # 22 courses a storey (123 mm gauge): twice the photograph's 11, so the storey's seam joins two courses that
    # are neighbours in the photograph (25 at 110 mm left a step there no crossfade hides: tiles are not mortar).
    # #84: a brighter orange-red clay than roof_3's weathered brown, most of its lichen's green taken to the clay's
    # hue, its occlusion lighter and a shadow under each course, so the courses read at 10-20 m, not brown noise.
    "tile_hung": Kind("polyhaven-roof_3", 11, 2.7 / 22, (2.0, 2.0), (182, 98, 66), 0.8, True, ao=0.25, laps=0.35,
                      lap_m=0.012, paint=0.6),
}
FADE_M = 0.12  # crossfade at the seam of a kind without joints


def kind_available(kind: str) -> bool:
    return kind in KINDS and available(KINDS[kind].set_id)


def _srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _sample(img: np.ndarray, y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Bilinear sample with wrap-around at (row y, column x) arrays of the same shape."""
    h, w = img.shape[:2]
    y0, x0 = np.floor(y).astype(np.int64), np.floor(x).astype(np.int64)
    fy, fx = (y - y0)[..., None], (x - x0)[..., None]
    im = img if img.ndim == 3 else img[..., None]
    y0, x0 = y0 % h, x0 % w
    y1, x1 = (y0 + 1) % h, (x0 + 1) % w
    out = (im[y0, x0] * (1 - fx) * (1 - fy) + im[y0, x1] * fx * (1 - fy)
           + im[y1, x0] * (1 - fx) * fy + im[y1, x1] * fx * fy)
    return out if img.ndim == 3 else out[..., 0]


def _blur_wrap(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur that wraps at the edges (the sets tile), so a downsample does not alias."""
    if sigma < 0.3:
        return img
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(img, sigma=(sigma, sigma) + (0,) * (img.ndim - 2), mode="wrap")


def _phase(profile: np.ndarray, n: int) -> float:
    """The row offset (0 .. one course) at which n evenly spaced rows are darkest: the bed joints, or the shadow
    line under each board."""
    h = len(profile)
    best = None
    for phi in np.arange(0, h / n, 0.5):
        rows = np.round(phi + np.arange(n) * h / n).astype(int) % h
        score = profile[rows].mean()
        if best is None or score < best[0]:
            best = (score, phi)
    return float(best[1])


def _joints(luma: np.ndarray, phi: float, hs: float, courses: int) -> np.ndarray:
    """Each course's bed joint (the one above it) in source rows, found course by course near phi + c * hs as _joint
    finds their mean, increasing, with the first again one photograph further on at the end (courses + 1). The
    photograph's courses are not evenly spaced (a few rows either way): cut on an even grid, the storey's seam, where
    two courses that are not neighbours in the photograph meet, showed one joint's half and most of another's, a joint
    twice as wide that read as a lighter course every storey from afar (#84)."""
    h = len(luma)
    reach = max(2, int(hs / 4))
    t = np.arange(-reach, reach + 1)
    q = np.abs(luma - np.median(luma))
    q = np.convolve(np.concatenate([q[-2:], q, q[:2]]), np.ones(5) / 5, mode="valid")
    out = []
    for c in range(courses):
        at = phi + c * hs
        qc = q[np.round(at + t).astype(int) % h]
        peak = int(np.argmax(qc))
        inside = qc >= qc[peak] / 2
        lo = hi = peak
        while lo > 0 and inside[lo - 1]:
            lo -= 1
        while hi < len(qc) - 1 and inside[hi + 1]:
            hi += 1
        out.append(at + (t[lo] + t[hi]) / 2)
    return np.array(out + [out[0] + h])


def _joint(luma: np.ndarray, phi: float, hs: float) -> tuple[float, float]:
    """(centre, half width) of the bed joints, in source rows, near row phi: where the rows, averaged over every
    course, differ most from the courses' median (mortar lighter or darker than the bricks), and how far either
    side that difference stays above half its peak."""
    h = len(luma)
    n = int(round(h / hs))
    t = np.arange(-int(hs / 2), int(hs / 2))
    q = np.abs(np.mean([luma[np.round(phi + c * hs + t).astype(int) % h] for c in range(n)], axis=0)
               - np.median(luma))
    q = np.convolve(q, np.ones(5) / 5, mode="same")
    peak = int(np.argmax(q))
    inside = q >= q[peak] / 2
    lo = peak
    while lo > 0 and inside[lo - 1]:
        lo -= 1
    hi = peak
    while hi < len(q) - 1 and inside[hi + 1]:
        hi += 1
    return phi + (t[lo] + t[hi]) / 2, (hi - lo + 1) / 2


@lru_cache(maxsize=None)
def wall_tile(kind: str, width_m: float, height_m: float, px_w: int, px_h: int):
    """One tile of the wall kind, exactly width_m x height_m (one bay by one storey), so it repeats seamlessly bay to
    bay and storey to storey: (base colour RGB, normal RGB encoded 0..1 in the OpenGL convention, roughness,
    occlusion), float32 arrays with row 0 at the top of the tile. Deterministic: the same set gives the same pixels.

    Courses are taken whole from the photograph, scaled so a course is course_m high (a whole number of them per
    storey, starting at a bed joint, so the storey's seam lies in a joint). Each course is cut between two perpend
    joints about width_m apart and stretched to fit (a few per cent), so the seam between bays is a joint too."""
    k = KINDS[kind]
    s = SETS[k.set_id]
    colour, normal, rough = load(k.set_id, "color"), load(k.set_id, "normal"), load(k.set_id, "roughness")
    ao = load(k.set_id, "ao") if s.has("ao") else np.ones(rough.shape, np.float32)
    h, w = rough.shape
    ov = 2 if k.courses else 1  # courses are built at twice the size, then averaged 2 x 2 (render: smooth)
    wo, ho = ov * px_w, ov * px_h
    if k.courses:
        hs = h / k.courses                                   # a course in source pixels
        n = max(1, round(height_m / k.course_m))             # courses per tile
        src_per_m = hs / (height_m / n)                      # source pixels per metre drawn
        prof = (ao if s.has("ao") else colour.mean(axis=2)).mean(axis=1)
        phi = _phase(prof, k.courses)
        band = 0.0
        jc = phi + np.arange(k.courses + 1) * hs  # each course's top (its bed joint), in source rows
        if k.joints:  # courses are split at the middle of a bed joint, and crossfaded across it (below)
            luma = colour.mean(axis=2).mean(axis=1)
            phi, half = _joint(luma, phi, hs)
            band = float(np.clip(half / hs, 0.05, 0.25))
            jc = _joints(luma, phi, hs, k.courses)
    else:
        n, hs = None, None
        src_per_m = h / k.size_m[1]
        phi = 0.0
    lt, ht = width_m * src_per_m, height_m * src_per_m       # the tile's extent in source pixels
    maps = [colour, normal, rough, ao]
    maps = [_blur_wrap(m, 0.5 * max(lt / wo, ht / ho) - 0.25) for m in maps]  # pre-filter for the resampling

    rows = np.arange(ho) + 0.5
    cols = np.arange(wo) + 0.5
    if n:  # source rows: course j of the tile is the photograph's course j % courses, from its bed joint to the next
        jt = np.floor(rows * n / ho).astype(int)  # the tile's course (0 .. n-1)
        ft = rows * n / ho - jt                    # and how far down it
        src_course = jt % k.courses
        ys = jc[src_course] + ft * (jc[src_course + 1] - jc[src_course])
    else:
        ys = phi + rows * ht / ho
        src_course = np.zeros(ho, int)
    u = cols * lt / wo  # the tile's columns in source pixels, 0 .. lt
    fw = FADE_M * src_per_m

    def fade(a, b, t):  # a * (1 - t) + b * t
        t = t if a.ndim == 2 else t[..., None]
        return a * (1 - t) + b * t

    if n:
        # Each source course c becomes one periodic strip lt long, from a to b in the photograph, starting at
        # column d of the tile: joints: a and b are perpend joints near 0 and lt and d = a, so every course keeps
        # its place and the half-brick stagger between courses survives (cutting all at 0 lined the joints up into
        # one vertical seam); boards: a = 0, b = lt, the last FADE_M crossfaded, and d staggered by the golden ratio
        # so each board's seam lies elsewhere, like the butt joints of real weatherboarding.
        a_c, b_c, d_c = np.zeros(k.courses), np.full(k.courses, lt), np.zeros(k.courses)
        if k.joints:
            half = 1.5 * hs  # half a brick: a stretcher is about three courses long
            aoj = _blur_wrap(ao, 1.0)
            for c in range(k.courses):
                p = aoj[(np.arange(max(1, int(0.4 * hs))) + int(jc[c] + 0.3 * hs)) % h].mean(axis=0)
                for i, at in enumerate((0.0, lt)):
                    xs = np.arange(int(np.floor(at - half)), int(np.ceil(at + half)) + 1)
                    (a_c if i == 0 else b_c)[c] = xs[int(np.argmin(p[xs % w]))]
            d_c = a_c.copy()
        else:  # boards: one strip per board from the photograph without its vertical joint, stretched over lt
            edges = np.abs(np.diff(colour.mean(axis=2), axis=1, append=colour.mean(axis=2)[:, :1])).mean(axis=0)
            joint_x = int(np.argmax(np.convolve(np.concatenate([edges[-2:], edges, edges[:2]]), np.ones(5) / 5,
                                                mode="valid")))
            margin = fw + 24
            a_c[:] = joint_x + margin
            b_c[:] = joint_x + w - margin
            d_c = (np.arange(k.courses) * 0.6180339887 % 1.0) * lt
        def columns(course):  # source columns for each row, cut as its course is
            a, b, d = a_c[course][:, None], b_c[course][:, None], d_c[course][:, None]
            rel = (u[None, :] - d) % lt
            return a + rel * (b - a) / lt, rel, b - a

        xg, rel, span = columns(src_course)
        yg = np.broadcast_to(ys[:, None], xg.shape)
        out = [_sample(m, yg, xg) for m in maps]
        if band:  # within a bed joint, crossfade to the neighbouring course's columns: half and half at its middle
            f, j = ft, jt
            nb = np.where(f < 0.5, j - 1, j + 1) % n
            wgt = np.clip(0.5 - np.minimum(f, 1 - f) / (2 * band), 0, 0.5)
            rows_b = np.nonzero(wgt > 0)[0]
            xb, _, _ = columns(nb[rows_b] % k.courses)
            yb = np.broadcast_to(ys[rows_b, None], xb.shape)
            for i, m in enumerate(maps):
                other = _sample(m, yb, xb)
                ww = wgt[rows_b][:, None] if other.ndim == 2 else wgt[rows_b][:, None, None]
                out[i] = out[i].copy()
                out[i][rows_b] = out[i][rows_b] * (1 - ww) + other * ww
        if not k.joints:
            t = np.clip((rel - (lt - fw)) / fw, 0, 1)
            out = [fade(o, bf, t) for o, bf in zip(out, [_sample(m, yg, xg - span) for m in maps])]
    else:  # render: no courses; crossfade the last FADE_M of each row, then of the tile's height
        xg = np.broadcast_to(u[None, :], (ho, wo))
        yg = np.broadcast_to(ys[:, None], xg.shape)
        tu = np.broadcast_to(np.clip((u - (lt - fw)) / fw, 0, 1)[None, :], xg.shape)

        def across(yy):
            return [fade(g, bf, tu) for g, bf in zip([_sample(m, yy, xg) for m in maps],
                                                     [_sample(m, yy, xg - lt) for m in maps])]
        out = across(yg)
        tv = np.broadcast_to(np.clip((rows * ht / ho - (ht - fw)) / fw, 0, 1)[:, None], xg.shape)
        out = [fade(o, bl, tv) for o, bl in zip(out, across(yg - ht))]
    out = [o.reshape(px_h, ov, px_w, ov, *o.shape[2:]).mean(axis=(1, 3)) for o in out]
    base, nrm, rgh, occ = out
    if k.laps and n:  # the shadow under each lap: from each board's lower edge (a course boundary) down a few mm
        r = (np.arange(px_h) + 0.5) % (px_h / n)
        shade = k.laps * np.exp(-r / (k.lap_m * px_h / height_m))[:, None]
        base = base * (1 - shade[..., None])
        occ = occ * (1 - shade)
    if k.colour is not None:  # pull the mean colour to the target in linear light, keeping the variation
        lin = _srgb_to_linear(base)
        sat = (base.max(axis=2) - base.min(axis=2)) / np.maximum(base.max(axis=2), 1e-6)
        wb = np.clip((sat - 0.15) / 0.15, 0, 1)[..., None]
        if k.mortar is None or wb.sum() < 1 or (1 - wb).sum() < 1:  # (all brick or all joint: one pull)
            gain = _srgb_to_linear(np.array(k.colour, np.float32) / 255) / lin.reshape(-1, 3).mean(axis=0)
        else:  # bricks (saturated) and mortar (grey) each to their own target, blended by saturation
            gb = (_srgb_to_linear(np.array(k.colour, np.float32) / 255)
                  / ((lin * wb).reshape(-1, 3).sum(axis=0) / wb.sum()))
            gm = (_srgb_to_linear(np.array(k.mortar, np.float32) / 255)
                  / ((lin * (1 - wb)).reshape(-1, 3).sum(axis=0) / (1 - wb).sum()))
            gain = wb * gb + (1 - wb) * gm
        base = _linear_to_srgb(lin * gain)
        if k.paint:  # the target's hue with the photograph's light and shade (its mean is the target's already)
            lin = _srgb_to_linear(base)
            tgt = _srgb_to_linear(np.array(k.colour, np.float32) / 255)
            lum = np.array([0.2126, 0.7152, 0.0722], np.float32)
            painted = (lin @ lum)[..., None] * (tgt / float(tgt @ lum))
            base = _linear_to_srgb(lin * (1 - k.paint) + painted * k.paint)
    rgh = np.clip(rgh + (k.roughness - rgh.mean()), 0.02, 1.0)
    occ = 1 - (1 - occ) * k.ao
    v = nrm * 2 - 1
    v /= np.linalg.norm(v, axis=2, keepdims=True) + 1e-9
    nrm = (v + 1) / 2
    return tuple(np.ascontiguousarray(a, dtype=np.float32) for a in (base, nrm, rgh, occ))


def clear_caches() -> None:
    """Forget what was read and made (tests swap TEXTURES_DIR and SETS)."""
    available.cache_clear()
    load.cache_clear()
    wall_tile.cache_clear()
