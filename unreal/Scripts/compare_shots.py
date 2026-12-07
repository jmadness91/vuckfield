"""Measure screenshots in fixed boxes and pair them into one labelled jpg (before/after for the owner).

    pipeline\\.venv\\Scripts\\python.exe unreal\\Scripts\\compare_shots.py A.png B.png [...] \\
        --label "as built" --label "fixed" --box wall=1240,380,1300,440 --box grass=200,900,400,1000 \\
        [--crop x0,y0,x1,y1] [--side] [--width 1600] --out unreal\\Saved\\Vuckfield\\pairs\\name.jpg

Prints, per image and box, the mean and median luma (0-255, Rec. 709 weights on the sRGB values) and the share of
pixels darker than 25. Boxes are in full-screenshot pixels and are outlined on the pair. Lesson 2026-12-07: numbers
from fixed boxes, not impressions, decide a lighting fix.
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DARK = 25


def box(text):
    name, _, nums = text.partition("=")
    x0, y0, x1, y1 = (int(v) for v in nums.split(","))
    return name, (x0, y0, x1, y1)


def luma(img):
    a = np.asarray(img.convert("RGB"), dtype=np.float64)
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def measure(path, boxes):
    y = luma(Image.open(path))
    out = {}
    for name, (x0, y0, x1, y1) in boxes:
        v = y[y0:y1, x0:x1]
        out[name] = (float(v.mean()), float(np.median(v)), float((v < DARK).mean()))
    return out


def pair(paths, labels, boxes, crop, side, width, out):
    font = ImageFont.load_default(size=28)
    tiles = []
    for path, label in zip(paths, labels):
        img = Image.open(path).convert("RGB")
        draw = ImageDraw.Draw(img)
        for name, b in boxes:
            draw.rectangle(b, outline=(255, 0, 255), width=3)
            draw.text((b[0], b[1] - 30), name, fill=(255, 0, 255), font=font)
        if crop:
            img = img.crop(crop)
        tile_w = width // len(paths) if side else width
        img = img.resize((tile_w, round(img.height * tile_w / img.width)), Image.LANCZOS)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, tile_w, 40), fill=(0, 0, 0))
        draw.text((10, 5), label, fill=(255, 255, 255), font=font)
        tiles.append(img)
    w = sum(t.width for t in tiles) if side else width
    h = max(t.height for t in tiles) if side else sum(t.height for t in tiles)
    sheet = Image.new("RGB", (w, h), (0, 0, 0))
    x = y = 0
    for t in tiles:
        sheet.paste(t, (x, y))
        x, y = (x + t.width, y) if side else (x, y + t.height)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out, quality=90)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--label", action="append", default=[])
    ap.add_argument("--box", action="append", type=box, default=[])
    ap.add_argument("--crop", type=lambda s: tuple(int(v) for v in s.split(",")))
    ap.add_argument("--side", action="store_true", help="side by side (default: stacked)")
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    labels = a.label + [os.path.basename(p) for p in a.images[len(a.label):]]
    for path, label in zip(a.images, labels):
        m = measure(path, a.box)
        print(f"{label:40s} " + "  ".join(f"{n}: mean {v[0]:5.1f} median {v[1]:5.1f} dark {v[2]:4.0%}"
                                          for n, v in m.items()))
    if a.out:
        pair(a.images, labels, a.box, a.crop, a.side, a.width, a.out)
        print(f"pair: {os.path.abspath(a.out)}")


if __name__ == "__main__":
    main()
