"""Mean sRGB of each map named, and its 5/50/95 percentiles of luminance.   python -I stats.py <image>..."""
import sys

import numpy as np
from PIL import Image

for p in sys.argv[1:]:
    a = np.asarray(Image.open(p).convert("RGB"), float)
    lum = a @ [0.2126, 0.7152, 0.0722]
    print(p.rsplit("/", 1)[-1], a.shape, np.round(a.reshape(-1, 3).mean(axis=0), 1),
          np.round(np.percentile(lum, [5, 50, 95]), 1))
