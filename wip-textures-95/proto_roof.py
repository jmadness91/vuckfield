"""Prototype: a roof tile rebuilt course by course from a roof photograph whose courses are found (luma minima, the
shadow under each course's butt) below its ridge rows, not assumed periodic. Writes a sheet of tiles, each repeated
2 x 2, at a few u stretches. usage: python -I proto_roof.py <out png>"""
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

from vuckfield import photos

T = photos.TEXTURES_DIR


def ph(asset):
    return photos._ph(asset, {})


def load(asset, role):
    names = {"color": "diff", "normal": "nor_gl", "roughness": "rough", "ao": "ao"}
    with Image.open(T / f"polyhaven-{asset}" / f"{asset}_{names[role]}_2k.jpg") as im:
        im = im.convert("RGB" if role in ("color", "normal") else "L")
        return np.asarray(im, np.float32) / 255


def courses_of(colour, top_frac, spacing):
    """Bed joints (rows) below top_frac of the image: luma minima at least 0.7 course apart."""
    h = colour.shape[0]
    p = gaussian_filter1d(colour.mean(axis=2).mean(axis=1), 2, mode="wrap")
    pk, _ = find_peaks(-p, prominence=0.01, distance=int(0.7 * spacing))
    pk = pk[pk >= top_frac * h]
    return pk.astype(float)


def roof_tile(asset, course_m, width_m, n, px, stretch=1.0, top_frac=0.0, spacing=100):
    colour, normal, rough, ao = (load(asset, r) for r in ("color", "normal", "roughness", "ao"))
    h, w = rough.shape
    jc = courses_of(colour, top_frac, spacing)  # K+1 joints -> K courses
    K = len(jc) - 1
    hs = float(np.median(np.diff(jc)))
    src_per_m = hs / course_m
    src_u = src_per_m / stretch  # source columns per metre along u
    lt = width_m * src_u
    ho, wo = 2 * px, 2 * px
    maps = [photos._blur_wrap(m, 0.5 * max(lt / wo, hs * n / ho) - 0.25) for m in (colour, normal, rough, ao)]
    rows = np.arange(ho) + 0.5
    jt = np.floor(rows * n / ho).astype(int)
    ft = rows * n / ho - jt
    src = jt % K
    ys = jc[src] + ft * (jc[src + 1] - jc[src])
    u = (np.arange(wo) + 0.5) * lt / wo
    # each course cut between two perpend joints about lt apart (dark in AO, in the course's lower half)
    aoj = photos._blur_wrap(ao, 1.0)
    a_c, b_c = np.zeros(K), np.zeros(K)
    half = 0.6 * hs / stretch
    for c in range(K):
        r0 = int(jc[c] + 0.45 * (jc[c + 1] - jc[c]))
        r1 = int(jc[c] + 0.85 * (jc[c + 1] - jc[c]))
        prof = aoj[np.arange(r0, r1) % h].mean(axis=0)
        start = (c * 0.381966 % 1.0) * w  # each course from its own place in the photograph
        for i, at in enumerate((start, start + lt)):
            xs = np.arange(int(np.floor(at - half)), int(np.ceil(at + half)) + 1)
            (a_c if i == 0 else b_c)[c] = xs[int(np.argmin(prof[xs % w]))]
    d_c = (np.arange(K) * 0.6180339887 % 1.0) * lt
    a, b, d = a_c[src][:, None], b_c[src][:, None], d_c[src][:, None]
    rel = (u[None, :] - d) % lt
    xg = a + rel * (b - a) / lt
    yg = np.broadcast_to(ys[:, None], xg.shape)
    out = [photos._sample(m, yg, xg) for m in maps]
    out = [o.reshape(px, 2, px, 2, *o.shape[2:]).mean(axis=(1, 3)) for o in out]
    return out, K, hs


if __name__ == "__main__":
    tiles = []
    for asset, course, width, n, stretch, top, sp in [
        ("ceramic_roof_01", 0.11, 2.2, 20, 1.0, 0.1, 150),
        ("ceramic_roof_01", 0.11, 2.2, 20, 1.5, 0.1, 150),
        ("roof_3", 0.11, 2.2, 20, 1.0, 0.0, 150),
        ("roof_3", 0.11, 2.2, 20, 1.5, 0.0, 150),
        ("roof_slates_03", 0.2, 2.2, 11, 1.0, 0.06, 60),
    ]:
        (base, nrm, rgh, occ), K, hs = roof_tile(asset, course, width, n, 512, stretch, top, sp)
        print(asset, "courses", K, "course px", hs, "stretch", stretch)
        im = Image.fromarray(np.clip(base * 255, 0, 255).astype(np.uint8))
        rep = Image.new("RGB", (1024, 1024))
        for i in range(2):
            for j in range(2):
                rep.paste(im, (i * 512, j * 512))
        tiles.append((f"{asset} course {course} stretch {stretch}", rep))
    sheet = Image.new("RGB", (1024 * len(tiles), 1040), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (lab, im) in enumerate(tiles):
        sheet.paste(im, (i * 1024, 16))
        dr.text((i * 1024 + 4, 2), lab, fill="black")
    sheet.resize((sheet.width // 2, sheet.height // 2)).save(sys.argv[1])
