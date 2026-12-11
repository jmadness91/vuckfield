"""#127 step 2 review note 8, corrected: a closed rim's start at its GENTLEST turn. Each skirt quad at a split keeps its
own normal, so the shading breaks there by the rim's turn at that vertex: none where the rim runs straight on (it does
wherever the outline crosses a terrain triangle's edge); the sharpest turn would break it most. Exact text, once each.

usage: python -I patch127_gentlest.py <pipeline>"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
EDITS = {
    "vuckfield/textures.py": [
        ("    one out): one vertex on each closed rim that has none of those, so u can run round it from there: where the rim\n"
         "    turns most (its split's shading crease is least seen there; #127 review), among equal turns (to 1e-9) its first\n"
         "    by x then y. Elsewhere a chain of rim edges already starts at an end or a split. rim: (k, 2) directed rim edges,\n"
         '    as indices into xy (the surface\'s vertices; x, y first)."""\n',
         "    one out): one vertex on each closed rim that has none of those, so u can run round it from there: where the rim\n"
         "    turns least (each skirt quad at a split keeps its own normal, so the shading breaks there by that turn alone:\n"
         "    none where the rim runs straight on; #127 review), among equal turns (to 1e-9) its first by x then y. Elsewhere\n"
         "    a chain of rim edges already starts at an end or a split. rim: (k, 2) directed rim edges, as indices into xy\n"
         '    (the surface\'s vertices; x, y first)."""\n'),
        ("    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 9)  # the cosine of its turn: least is sharpest\n"
         "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], turn))  # the last key sorts first\n",
         "    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 9)  # the cosine of its turn: 1 runs straight on\n"
         "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], -turn))  # gentlest first (the last key sorts first)\n"),
    ],
    "tests/test_textures.py": [
        ('    """A closed rim with no split vertex (and every vertex one rim edge in, one out) gets one start, where it turns\n'
         "    most, among equal turns its first by x then y, whatever order its edges and vertices come in; a rim already\n",
         '    """A closed rim with no split vertex (and every vertex one rim edge in, one out) gets one start, where it turns\n'
         "    least, among equal turns its first by x then y, whatever order its edges and vertices come in; a rim already\n"),
        ("    # A ring that turns most at one vertex starts there, wherever x puts it first.\n"
         "    e = np.array([[0.0, 0], [4, 0], [6, 1], [4, 2], [0, 2], [-0.3, 1]])  # sharpest at (6, 1); first by x (-0.3, 1)\n"
         "    ee = np.column_stack([np.arange(6), (np.arange(6) + 1) % 6])\n"
         "    assert np.nonzero(textures.rim_starts(ee, e))[0].tolist() == [2]\n",
         "    # A ring that runs straight on at one vertex starts there (no shading break), wherever x puts it.\n"
         "    e = np.array([[0.0, 0], [2, 0], [4, 0], [6, 1], [4, 2], [0, 2], [-0.3, 1]])  # straight on at (2, 0)\n"
         "    ee = np.column_stack([np.arange(7), (np.arange(7) + 1) % 7])\n"
         "    assert np.nonzero(textures.rim_starts(ee, e))[0].tolist() == [1]\n"),
        ("        # Where u restarts (two skirt vertices at one place with different u): the ring's two circles once each,\n"
         "        # where it turns most; the spike only at its corners, which already split (none more); none on the edge's\n"
         "        # open chain but its corners.\n",
         "        # Where u restarts (two skirt vertices at one place with different u): the ring's two circles once each;\n"
         "        # the spike only at its corners, which already split (none more); none on the edge's open chain.\n"),
    ],
}
bad = 0
for rel, subs in EDITS.items():
    p = root / rel
    raw = p.read_bytes()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in subs:
        if t.count(old) != 1:
            print(f"{rel}: found {t.count(old)}: {old.splitlines()[0][:90]}")
            bad += 1
            continue
        t = t.replace(old, new)
    p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
