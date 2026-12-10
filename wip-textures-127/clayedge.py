"""#135: in the two 8x8 blocks where hempstead's T_roof_clay differed (rows 464-471 and 976-983, columns 448-455), how
close does the float tile come to a rounding edge (x.5 of 255), against the whole tile?

usage: python -I clayedge.py <pipeline dir>"""
import sys

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

base = photos.wall_tile("roof_clay", *textures.ROOF_TILE["roof_clay"], textures.PHOTO_PX, textures.PHOTO_PX)[0]
v = base.astype(np.float64) * 255
dist = np.abs(v % 1 - 0.5)
print("dtype", base.dtype, "whole tile: values within 1e-5 / 1e-6 of an edge:", int((dist < 1e-5).sum()),
      int((dist < 1e-6).sum()))
for y0 in (464, 976):
    blk = dist[y0:y0 + 8, 448:456]
    i = np.unravel_index(np.argmin(blk), blk.shape)
    print(f"block rows {y0}-{y0 + 7}: closest {blk.min():.2e} at row {y0 + i[0]}, col {448 + i[1]}, channel {i[2]},"
          f" value {v[y0 + i[0], 448 + i[1], i[2]]:.7f}")
print("same values in both blocks:", bool(np.array_equal(base[464:472, 448:456], base[976:984, 448:456])))
