"""#135: where do two decoded T_roof_clay images differ? Prints the differing pixels' count, their 8x8 JPEG blocks and
16x16 MCUs, and the largest difference (read only).

usage: python -I claydiff.py <a.png> <b.png>"""
import sys

import numpy as np
from PIL import Image

a = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.int16)
b = np.asarray(Image.open(sys.argv[2]).convert("RGB"), np.int16)
d = np.abs(a - b).max(axis=2)
ys, xs = np.nonzero(d)
print("size", a.shape, "pixels differing", len(ys), "max", int(d.max()))
blocks = sorted({(int(y) // 8, int(x) // 8) for y, x in zip(ys, xs)})
mcus = sorted({(int(y) // 16, int(x) // 16) for y, x in zip(ys, xs)})
print("8x8 blocks", len(blocks), blocks[:20])
print("16x16 MCUs", len(mcus), mcus[:20])
