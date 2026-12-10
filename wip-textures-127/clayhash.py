"""#135: the hash of textures.encoded("roof_clay", "base") (and of the raw float tile) in this process.

usage: python -I clayhash.py <pipeline dir>"""
import hashlib
import os
import sys

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

b = textures.encoded("roof_clay", "base")
base = photos.wall_tile("roof_clay", *textures.ROOF_TILE["roof_clay"], textures.PHOTO_PX, textures.PHOTO_PX)[0]
near = np.abs((base * 255) % 1 - 0.5) < 1e-4  # pixels within 1e-4 of a rounding edge
print(os.environ.get("OPENBLAS_NUM_THREADS", "-"), hashlib.sha256(b).hexdigest()[:12],
      hashlib.sha256(base.tobytes()).hexdigest()[:12], "near-half", int(near.sum()))
