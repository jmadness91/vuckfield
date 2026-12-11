"""#127 step 2: town's paved_meshes tests that drew with the default tables (every piece and skirt `paving`, one mesh)
draw with that one-material table named, now that the defaults are the textures (footway, flags, path, kerb).

usage: python -I patch127_town_tests.py <pipeline/tests/test_streets.py>"""
import sys
from pathlib import Path

SUBS = [
    ('DISTINCT = {"footway": "paving", "paving": "tarmac", "path": "grass"}\n',
     '# One material for every piece and skirt (as before #127 step 2 set the textures): one mesh, as `paved` drew whole\n'
     'ONE = {k: "paving" for k in streets.SURFACES}\n'
     'ONE_SKIRT = {(side, k): "paving" for side in ("kerb", "edge") for k in streets.SURFACES}\n'
     'DISTINCT = {"footway": "paving", "paving": "tarmac", "path": "grass"}\n', 1),
    ("    (one,) = streets.paved_meshes(plan, r, surface)\n",
     "    (one,) = streets.paved_meshes(plan, r, surface, materials=ONE, skirts=ONE_SKIRT)\n", 1),
    ("    (m,) = streets.paved_meshes(plan, r, surface)\n",
     "    (m,) = streets.paved_meshes(plan, r, surface, materials=ONE, skirts=ONE_SKIRT)\n", 1),
    ("def test_street_meshes_draw_the_paving_in_one_material_as_one_surface_did():\n",
     "def test_street_meshes_draw_the_paving_in_one_material_as_one_surface_did(monkeypatch):\n", 1),
    ("    kerb_ground.Z = kerb_ground.Z - 0.3                           # the street's ground levelled: its kerb caps them\n",
     "    kerb_ground.Z = kerb_ground.Z - 0.3                           # the street's ground levelled: its kerb caps them\n"
     "    monkeypatch.setattr(streets, \"PAVED_MATERIALS\", ONE)          # in one material, as surface_mesh draws it\n"
     "    monkeypatch.setattr(streets, \"SKIRT_MATERIALS\", ONE_SKIRT)\n", 1),
]
p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
bad = 0
for old, new, count in SUBS:
    if t.count(old) != count:
        print(f"found {t.count(old)}, not {count}: {old.splitlines()[0][:90]}")
        bad += 1
        continue
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
