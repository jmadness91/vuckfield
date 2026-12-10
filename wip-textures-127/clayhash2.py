"""#135: does roof_clay's tile change within one process when memory is laid out differently? Recompute it 6 times,
caches cleared, with odd-sized allocations held between, and hash each (float tile and encoded JPEG).

usage: python -I clayhash2.py <pipeline dir>"""
import hashlib
import sys

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

hold = []
for i in range(6):
    hold.append(np.empty(1000 * i + 7, np.uint8))  # shift what the allocator hands out next
    hold.append(np.zeros((513 + i, 3), np.float32))
    textures.clear_caches()
    base = photos.wall_tile("roof_clay", *textures.ROOF_TILE["roof_clay"], textures.PHOTO_PX, textures.PHOTO_PX)[0]
    enc = textures.encoded("roof_clay", "base")
    print(i, hashlib.sha256(base.tobytes()).hexdigest()[:12], hashlib.sha256(enc).hexdigest()[:12], flush=True)
