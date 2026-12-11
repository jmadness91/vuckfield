import sys
from pathlib import Path
p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
subs = [
    ('"""Roof coverings (#95): courses from each slope\'s eaves, no tiles on low slopes, ridge and hip caps."""',
     '"""Roof coverings (#95): courses at absolute heights (D106.1), no tiles on low slopes, ridge and hip caps."""'),
    ('        big = top.mesh_area() if hasattr(top, "mesh_area") else None\n', ''),
    ('''    assert houses[0].verts[:, 2].min() == pytest.approx(ground + 5.0) and houses[1].verts[:, 2].min() == pytest.approx(
        ground + 8.0 - 0.75 * 4.0, abs=1e-6)  # both drawn eaves at y = 0, the deeper house's back eave lower
''', '''    assert houses[0].verts[:, 2].min() == pytest.approx(ground + 5.0)  # its eaves, front and back
    assert houses[1].verts[:, 2].min() == pytest.approx(ground + 3.5)  # its back eaves, 1.5 m lower
'''),
    ('''            m = on & (np.sign(top.verts[:, 1] - 4.0) == side)''',
     '''            m = on & ((top.verts[:, 1] - 4.0) * side >= -1e-9)  # the ridge's vertex on both'''),
    ('''    uv = roofs._roof_uv(v3, f, 4.0, None, True)''', '''    uv = roofs._roof_uv(v3, f, None, True)'''),
]
for old, new in subs:
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("ok")
