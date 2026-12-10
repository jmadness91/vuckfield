"""#135: does roof_clay's tile depend on where in memory its photograph's maps lie? photos.load is wrapped to hand out
copies at byte offsets 0, 4, ..., 60 from a 64-byte boundary; the tile (float) and its 8-bit base are hashed for each.
Also: does a float32 reduction itself depend on alignment (np.mean of the same values at each offset)?

usage: python -I clayalign.py <pipeline dir>"""
import hashlib
import sys

sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402

from vuckfield import photos, textures  # noqa: E402

orig_load = photos.load.__wrapped__


def at(a: np.ndarray, off: int) -> np.ndarray:
    buf = np.empty(a.nbytes + 128, np.uint8)
    base = (-buf.ctypes.data) % 64
    view = buf[base + off: base + off + a.nbytes].view(a.dtype).reshape(a.shape)
    view[...] = a
    return view


x = orig_load("polyhaven-ceramic_roof_01", "color")
lin = photos._srgb_to_linear(x)
print("mean bits by offset:", {off: at(lin, off).reshape(-1, 3).mean(axis=0).tobytes().hex()[:16]
                               for off in (0, 4, 8, 16, 32)})
print("sum bits by offset:", {off: float(at(x, off).sum()) for off in (0, 4, 8, 12, 16, 32, 48)})

hashes = {}
for off in (0, 4, 8, 16, 32, 48):
    cache = {}

    def load(set_id, role, off=off):
        if (set_id, role) not in cache:
            cache[set_id, role] = at(orig_load(set_id, role), off)
        return cache[set_id, role]
    photos.load = load
    photos.wall_tile.cache_clear()
    textures.maps.cache_clear()
    textures.encoded.cache_clear()
    base = photos.wall_tile("roof_clay", *textures.ROOF_TILE["roof_clay"], textures.PHOTO_PX, textures.PHOTO_PX)[0]
    b8 = np.clip(np.round(base * 255), 0, 255).astype(np.uint8)
    hashes[off] = (hashlib.sha256(base.tobytes()).hexdigest()[:10], hashlib.sha256(b8.tobytes()).hexdigest()[:10])
    print(off, hashes[off], flush=True)
print("distinct float tiles:", len({h[0] for h in hashes.values()}), "distinct 8-bit:", len({h[1] for h in hashes.values()}))
