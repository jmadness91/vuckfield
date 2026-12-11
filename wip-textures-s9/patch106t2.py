"""#106 tests: the flat piece's call back to (v3, f, ridge_z, frame, flat), and the module docstring. Exact text, once each.

usage: python -I patch106t2.py <tests/test_roof_covers.py>"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
subs = [
    ('"""Roof coverings (#95): courses at absolute heights (D106.1), no tiles on low slopes, ridge and hip caps."""',
     '"""Roof coverings (#95): courses counted down from each ridge (D106.1), no tiles on low slopes, ridge and hip '
     'caps."""'),
    ("    uv = roofs._roof_uv(v3, f, None, True)", "    uv = roofs._roof_uv(v3, f, 4.0, None, True)"),
]
for old, new in subs:
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("ok")
