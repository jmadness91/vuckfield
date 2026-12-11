"""#127 step 2 review note 8: a closed rim's start (textures.rim_starts) at its sharpest turn, so the shading crease
its split makes falls where the rim turns most (the tarmac's 19.6 degrees at the first vertex by x); equal turns
(to 1e-9) fall back to the first by x, then y. And test where u restarts on surface_mesh's rims (review note 2).
Exact text, once each.

usage: python -I patch127_rimstart.py <pipeline>"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
EDITS = {
    "vuckfield/textures.py": [
        ("    one out): one vertex on each closed rim that has none of those, its first by x then y, so u can run round it from\n"
         "    there. Elsewhere a chain of rim edges already starts at an end or a split. rim: (k, 2) directed rim edges, as\n"
         '    indices into xy (the surface\'s vertices; x, y first)."""\n',
         "    one out): one vertex on each closed rim that has none of those, so u can run round it from there: where the rim\n"
         "    turns most (its split's shading crease is least seen there; #127 review), among equal turns (to 1e-9) its first\n"
         "    by x then y. Elsewhere a chain of rim edges already starts at an end or a split. rim: (k, 2) directed rim edges,\n"
         '    as indices into xy (the surface\'s vertices; x, y first)."""\n'),
        ("    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0]))  # by x, then y, then index (the last key sorts first)\n",
         "    d = xy[rim[:, 1], :2] - xy[rim[:, 0], :2]\n"
         "    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]\n"
         "    d_in, d_out = np.zeros((n_vertices, 2)), np.zeros((n_vertices, 2))\n"
         "    d_in[rim[:, 1]], d_out[rim[:, 0]] = d, d  # on a ring each vertex has one edge in and one out\n"
         "    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 9)  # the cosine of its turn: least is sharpest\n"
         "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], turn))  # the last key sorts first\n"),
    ],
    "tests/test_textures.py": [
        ('    """A closed rim with no split vertex (and every vertex one rim edge in, one out) gets one start, its first by x\n'
         "    then y, whatever order its edges and vertices come in; a rim already split, an open chain, a vertex where two\n"
         '    rims touch (two in, two out: a split of its own in surface_mesh) get none."""\n',
         '    """A closed rim with no split vertex (and every vertex one rim edge in, one out) gets one start, where it turns\n'
         "    most, among equal turns its first by x then y, whatever order its edges and vertices come in; a rim already\n"
         "    split, an open chain, a vertex where two rims touch (two in, two out: a split of its own in surface_mesh) get\n"
         '    none."""\n'),
        ("    assert not textures.rim_starts(np.empty((0, 2), int), xy2).any()\n",
         "    assert not textures.rim_starts(np.empty((0, 2), int), xy2).any()\n"
         "    # A ring that turns most at one vertex starts there, wherever x puts it first.\n"
         "    e = np.array([[0.0, 0], [4, 0], [6, 1], [4, 2], [0, 2], [-0.3, 1]])  # sharpest at (6, 1); first by x (-0.3, 1)\n"
         "    ee = np.column_stack([np.arange(6), (np.arange(6) + 1) % 6])\n"
         "    assert np.nonzero(textures.rim_starts(ee, e))[0].tolist() == [2]\n"),
        ("        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, \"paving\")\n"
         "        _assert_skirt_uv_runs_along_its_top(mesh, \"paving\")\n",
         "        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, \"paving\")\n"
         "        _assert_skirt_uv_runs_along_its_top(mesh, \"paving\")\n"
         "        # Where u restarts (two skirt vertices at one place with different u): the ring's two circles once each,\n"
         "        # where it turns most; the spike only at its corners, which already split (none more); none on the edge's\n"
         "        # open chain but its corners.\n"
         "        v3, uv = np.asarray(mesh.vertices), np.asarray(mesh.visual.uv) * textures.FLAT[\"paving\"]\n"
         "        side = np.unique(mesh.faces[np.abs(mesh.face_normals[:, 1]) < 0.1].ravel())\n"
         "        top = side  # every skirt vertex, by place\n"
         "        _, place = np.unique(np.round(v3[top][:, [0, 2]], 4), axis=0, return_inverse=True)\n"
         "        place = place.ravel()\n"
         "        lo, hi = np.full(place.max() + 1, np.inf), np.full(place.max() + 1, -np.inf)\n"
         "        np.minimum.at(lo, place, uv[top, 0])\n"
         "        np.maximum.at(hi, place, uv[top, 0])\n"
         "        restarts = np.unique(np.round(v3[top][:, [0, 2]], 4), axis=0)[hi - lo > 1e-3]\n"
         "        if geom is ring:\n"
         "            assert len(restarts) == 2, restarts\n"
         "        elif geom is spike:  # its 7 corners (x, z local: z is minus local y), all already split\n"
         "            corners = np.array([(120, 60), (180, 60), (180, 80), (150.4, 80), (150.2, 95), (150.0, 80), (120, 80)])\n"
         "            want = np.column_stack([corners[:, 0] - r.origin_e, r.origin_n - corners[:, 1]])\n"
         "            near = np.hypot(*(restarts[:, None, :] - want[None]).transpose(2, 0, 1)).min(axis=1)\n"
         "            assert len(restarts) <= len(corners) and (near < 1e-3).all(), restarts\n"
         "        else:  # an open chain, cut by the region's edge, turning less than SKIRT_CREASE_DEG everywhere\n"
         "            assert len(restarts) == 0, restarts\n"),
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
