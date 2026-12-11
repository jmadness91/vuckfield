"""#127 step 2: the tests that read roads.glb's "M_paving" as the pavement's top read every paved piece's top material
(streets.PAVED_MATERIALS: footway, flags, path). Exact text, once each.

usage: python -I patch127_tests.py <pipeline/tests>"""
import sys
from pathlib import Path

TOPS = '{f"M_{m}" for m in streets.PAVED_MATERIALS.values()}'
EDITS = {
    "test_pipeline.py": [
        ('    kerbs = cKDTree(np.vstack([np.column_stack([e, n]) for _, mat, _, e, n in surfaces if mat != "M_paving"]))\n',
         f'    paved = {TOPS}  # the pavement\'s tops (#127: footway, flags, path)\n'
         '    kerbs = cKDTree(np.vstack([np.column_stack([e, n]) for _, mat, _, e, n in surfaces if mat not in paved]))\n'),
        ('        if mat == "M_paving":  # a pavement beside its kerb',
         '        if mat in paved:  # a pavement beside its kerb'),
    ],
    "test_floors.py": [
        ('            if getattr(g.visual.material, "name", "") == "M_paving":\n',
         f'            if getattr(g.visual.material, "name", "") in {TOPS}:  # the pavement\'s tops (#127)\n'),
    ],
    "test_trees.py": [
        ('    streets_ = plan({"M_tarmac", "M_paving", "M_landmark"}, [m["files"]["roads"]["file"]], 0.5)\n',
         '    streets_ = plan({"M_tarmac", "M_landmark", *(f"M_{p}" for p in streets.PAVED_MATERIALS.values())},\n'
         '                    [m["files"]["roads"]["file"]], 0.5)\n'),
    ],
    "test_world.py": [
        ('        if getattr(g.visual.material, "name", "") != "M_paving":\n            continue\n',
         f'        if getattr(g.visual.material, "name", "") not in {TOPS}:  # the pavement\'s tops (#127)\n'
         '            continue\n'),
    ],
    "test_streets.py": [
        ('    paving = [m for m in parts if "paving" in m.visual.material.name.lower()]\n'
         '    assert len(paving) == 1\n'
         '    up, _ = _top_and_side(paving[0])\n'
         '    pts = paving[0].vertices[paving[0].faces[up]].reshape(-1, 3)\n',
         '    tops = {f"M_{m}" for m in streets.PAVED_MATERIALS.values()}  # the pavement\'s tops (#127)\n'
         '    paving = [m for m in parts if m.visual.material.name in tops]\n'
         '    assert paving\n'
         '    pts = np.concatenate([m.vertices[m.faces[_top_and_side(m)[0]]].reshape(-1, 3) for m in paving])\n'),
    ],
}
root = Path(sys.argv[1])
bad = 0
for rel, subs in EDITS.items():
    p = root / rel
    raw = p.read_bytes()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in subs:
        if t.count(old) != 1:
            print(f"{rel}: NOT FOUND ONCE ({t.count(old)}): {old.splitlines()[0][:80]}")
            bad += 1
            continue
        t = t.replace(old, new)
    p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
