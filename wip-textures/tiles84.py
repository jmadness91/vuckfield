"""#84a/b: the tile-hanging and weatherboard tiles as photos.wall_tile makes them, with measures, as PNGs.

usage: python -I tiles84.py <out_dir> [<pipeline dir to import vuckfield from>]
Writes <kind>.png (one bay x one storey, 1024 px) and <kind>_15m.png (as seen from 15 m: blurred to a 16 mm pixel,
about Unreal's 90-degree camera at 1920 px) and prints, per kind:
- mean colour (sRGB), CIELAB L* a* b* and hue angle, over the tile and over its darkest 30 % (grain, shadows);
- course contrast at 15 m: the spread of the row means (the courses' lap lines) over the mean, against the spread
  within rows (noise along a course).
"""
import sys
from pathlib import Path

if len(sys.argv) > 2:
    sys.path.insert(0, sys.argv[2])

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402

from vuckfield import photos, textures  # noqa: E402


def lab(rgb):
    """sRGB 0..1 (..., 3) -> CIELAB (D65)."""
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def describe(name, base, target=None):
    L = lab(base)
    luma = L[..., 0]
    dark = luma <= np.quantile(luma, 0.3)
    out = []
    for label, sel in (("all", np.ones_like(dark)), ("dark30", dark)):
        m = L[sel].mean(0)
        out.append(f"{label}: L*{m[0]:.1f} a*{m[1]:+.1f} b*{m[2]:+.1f} hue {np.degrees(np.arctan2(m[2], m[1])):.0f}")
    if target is not None:
        t = lab(np.array(target, float) / 255)
        out.append(f"target L*{t[0]:.1f} a*{t[1]:+.1f} b*{t[2]:+.1f} hue {np.degrees(np.arctan2(t[2], t[1])):.0f}")
    srgb = (base.reshape(-1, 3).mean(0) * 255).round().astype(int)
    print(f"{name}: mean sRGB {tuple(srgb)}; " + "; ".join(out))


def at_distance(base, metres=15.0):
    px_m = textures.STOREY_M / base.shape[0]
    foot = 2 * metres * np.tan(np.radians(45)) / 1920  # one screen pixel at that distance
    sigma = 0.5 * foot / px_m
    return gaussian_filter(base, sigma=(sigma, sigma, 0), mode="wrap"), foot / px_m


def course_contrast(img, n_courses):
    luma = lab(img)[..., 0]
    rows = luma.mean(1)
    within = luma.std(1).mean()
    # the course signal: the row means folded over one course
    per = len(rows) / n_courses
    phase = (np.arange(len(rows)) % per).astype(int)
    folded = np.array([rows[phase == p].mean() for p in range(int(per))])
    return folded.max() - folded.min(), rows.std(), within, luma.mean()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for kind in ("tile_hung", "weatherboard", "brick_red"):
        k = photos.KINDS[kind]
        base, nrm, rgh, occ = photos.wall_tile(kind, textures.BAY_M, textures.STOREY_M, 1024, 1024)
        lit = np.clip(base * occ[..., None], 0, 1)  # as the ORM's occlusion darkens it in the engine
        describe(kind, base, k.colour)
        describe(kind + " x occlusion", lit)
        far, step = at_distance(lit)
        n = round(textures.STOREY_M / k.course_m) if k.course_m else 1
        amp, rstd, within, mean = course_contrast(far, n)
        print(f"  at 15 m (one screen pixel ~{step:.1f} tile px): course amplitude {amp:.1f} L*, row-mean spread "
              f"{rstd:.1f}, noise along rows {within:.1f}, ratio {rstd / max(within, 1e-6):.2f}; mean L* {mean:.1f}")
        Image.fromarray((base * 255).round().astype(np.uint8)).save(out / f"{kind}.png")
        Image.fromarray((far * 255).round().astype(np.uint8)).resize((256, 256), Image.LANCZOS).save(
            out / f"{kind}_15m.png")


if __name__ == "__main__":
    main()
