"""Generalise test_ground's tarmac photograph test over the paved kinds (#127 step 2): exact text replacements,
each must match once.

usage: python -I patch_ground_test.py <tests/test_ground.py>"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
subs = [
    ("""    h = w = 256
    px_m = w / kind.size_m[0]
    y, x = np.mgrid[0:h, 0:w]
    stripes = (1 + 0.3 * np.sin(2 * np.pi * x / (0.25 * px_m))) * (1 + 0.2 * np.sin(2 * np.pi * y / (0.4 * px_m)))
""", """    h = w = 256
    tile = textures.FLAT[name]
    px_m = w / kind.size_m[0]
    n_across, n_up = round(tile / 0.25), round(tile / 0.4)  # whole stripes a tile: the photograph tiles
    y, x = np.mgrid[0:h, 0:w]
    stripes = (1 + 0.3 * np.sin(2 * np.pi * x * n_across / w)) * (1 + 0.2 * np.sin(2 * np.pi * y * n_up / h))
"""),
    ("""    monkeypatch.setattr(photos, "KINDS", {"tarmac": dataclasses.replace(kind, set_id=s.id),
""", """    monkeypatch.setattr(photos, "KINDS", {name: dataclasses.replace(kind, set_id=s.id),
"""),
    ("""        assert textures.is_photo("tarmac") and textures.source("tarmac") == "test:asphalt"
        base, normal, orm = textures.maps("tarmac")
        assert normal is not None and orm is not None
        a = np.asarray(base, np.float64) / 255
        tile = textures.FLAT["tarmac"]
        raw = photos.wall_tile("raw", tile, tile, a.shape[1], a.shape[0])[0].mean(axis=2)  # the same, not flattened
""", """        assert textures.is_photo(name) and textures.source(name) == "test:asphalt"
        base, normal, orm = textures.maps(name)
        assert normal is not None and orm is not None
        a = np.asarray(base, np.float64) / 255
        raw = photos.wall_tile("raw", tile, tile, a.shape[1], a.shape[0])[0].mean(axis=2)  # the same, not flattened
        if name == "paving":  # the kerb keeps the flags' company
            assert textures.source("kerb") == "drawn" and textures.maps("kerb")[1] is not None
"""),
    ("""    assert int(np.argmax(across[1:])) + 1 == round(tile / 0.25)  # stripes per tile, across...
    assert int(np.argmax(up[1:])) + 1 == round(tile / 0.4)       # ...and up
    raw_across = np.abs(np.fft.rfft(raw - raw.mean(), axis=1)).mean(axis=0)
    k = round(tile / 0.25)
""", """    assert int(np.argmax(across[1:])) + 1 == n_across  # stripes per tile, across...
    assert int(np.argmax(up[1:])) + 1 == n_up          # ...and up
    raw_across = np.abs(np.fft.rfft(raw - raw.mean(), axis=1)).mean(axis=0)
    k = n_across
"""),
    ("""    assert np.allclose(_lin(a.reshape(-1, 3) * 255).mean(axis=0), _lin(photos.TARMAC_MEAN), rtol=0.02)
""", """    assert np.allclose(_lin(a.reshape(-1, 3) * 255).mean(axis=0), _lin(kind.colour), rtol=0.02)
    assert kind.colour == {"tarmac": photos.TARMAC_MEAN, "footway": photos.FOOTWAY_MEAN, "paving": photos.PAVING_MEAN,
                           "path": photos.PATH_MEAN}[name]
"""),
]
for old, new in subs:
    assert t.count(old) == 1, old[:80]
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode("utf-8") if crlf else t.encode("utf-8"))
print("patched", p)
