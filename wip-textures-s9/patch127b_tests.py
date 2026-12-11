"""#127 step 2: the built-glb tests that read roads.glb's "M_paving" as the pavement read every paved piece's material
(footway, flags, path). Exact text, once each; prints what it could not find (re-read the files after the rebase).

usage: python -I patch127b_tests.py <pipeline dir>"""
import sys
from pathlib import Path

PAVED = '{f"M_{m}" for k, m in streets.PAVED_MATERIALS.items() if k in streets.PAVED_PIECES}'
EDITS = {
    "tests/test_pipeline.py": [
        ('    kerbs = cKDTree(np.vstack([np.column_stack([e, n]) for _, mat, _, e, n in surfaces if mat != "M_paving"]))\n',
         f'    paved = {PAVED}  # #127: footway, flags, path\n'
         '    kerbs = cKDTree(np.vstack([np.column_stack([e, n]) for _, mat, _, e, n in surfaces if mat not in paved]))\n'),
        ('        if mat == "M_paving":  # a pavement beside its kerb',
         '        if mat in paved:  # a pavement beside its kerb'),
    ],
    "tests/test_floors.py": [
        ('            if getattr(g.visual.material, "name", "") == "M_paving":\n',
         f'            if getattr(g.visual.material, "name", "") in {PAVED}:\n'),
    ],
    "tests/test_trees.py": [
        ('    streets_ = plan({"M_tarmac", "M_paving", "M_landmark"}, [m["files"]["roads"]["file"]], 0.5)\n',
         f'    streets_ = plan({{"M_tarmac", "M_landmark"}} | {PAVED}, [m["files"]["roads"]["file"]], 0.5)\n'),
    ],
    "tests/test_world.py": [
        ('        if getattr(g.visual.material, "name", "") != "M_paving":\n            continue\n',
         f'        if getattr(g.visual.material, "name", "") not in {PAVED}:\n            continue\n'),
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
print("done" if not bad else f"{bad} not applied: check `from vuckfield import streets` in each file too")
raise SystemExit(1 if bad else 0)
