"""Lengths of the bright runs (blocks between dark joints) along rows and columns of an occlusion map: a histogram of
run lengths in px, to read a paving set's block length and width.   python -I runs.py <ao.jpg> [threshold]"""
import sys

import numpy as np
from PIL import Image

a = np.asarray(Image.open(sys.argv[1]).convert("L"), float)
thr = float(sys.argv[2]) if len(sys.argv) > 2 else np.percentile(a, 20)
print("threshold", thr, "size", a.shape)
for axis, name in ((1, "along rows (x)"), (0, "along columns (y)")):
    runs = []
    lines = a if axis == 1 else a.T
    for line in lines[::7]:
        bright = line > thr
        edges = np.flatnonzero(np.diff(bright.astype(int)))
        for s, e in zip(edges[:-1], edges[1:]):
            if bright[s + 1]:
                runs.append(e - s)
    runs = np.array(runs)
    runs = runs[runs > 20]
    hist, bins = np.histogram(runs, bins=np.arange(20, 400, 10))
    top = np.argsort(hist)[::-1][:6]
    print(name, "n", len(runs), "peaks (px, count):", [(int(bins[i]), int(hist[i])) for i in sorted(top)])
