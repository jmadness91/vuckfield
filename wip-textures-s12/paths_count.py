"""Reviewer #100: over a captured region's capped buildings, through the change's code, how often the paths the tests do
not drive are taken by real roofs: lines starting / ending with a tiny segment, lines of tiny segments only, tiny
segments at a clamped (sharp) turn, tiny pieces skipped (d < CAP_TINY_M); and the both-or-neither rule's leftovers:
crease segments capped on one slope's line and not on the other's (plan metres).
usage: python -I paths_count.py <code root> <capture.pkl>"""
import ctypes
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from vuckfield import meshes, roofs, textures  # noqa: E402

assert Path(roofs.__file__).resolve().is_relative_to(code.resolve()), roofs.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = d["args"], d["kwargs"]
ways, region, surface = args[0], args[1], args[2]
fitted = (args[3] if len(args) > 3 else kw.get("fitted")) or {}
choices = kw.get("choices") or {}
seen = kw.get("seen") or {}
O = (region.origin_e, region.origin_n)
T = roofs.CAP_TINY_M
n = Counter()
ex = {}
for way in ways:
    roof = meshes.building_roof(way, surface, fitted)
    material = choices[way.id][0] if way.id in choices else meshes.roof_material(way, roof, seen.get(way.id))
    if textures.ridge_of(material) is None:
        continue
    _, _, faces = roofs._local_roof(way.polygon(), roof, O)
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    creases = roofs._creases(slopes)
    lines_of, long_ = {}, set()
    for i, segs in creases.items():
        lines = shapely.line_merge(shapely.MultiLineString([[p0, p1] for p0, p1 in segs]), directed=True)
        lines_of[i] = [np.asarray(line.coords)[:, :2] for line in shapely.get_parts(lines)]
        for c in lines_of[i]:
            if np.linalg.norm(np.diff(c, axis=0), axis=1).sum() >= roofs.CAP_MIN_LINE_M:
                long_ |= {frozenset((roofs._key(a), roofs._key(b))) for a, b in zip(c[:-1], c[1:])}
    capped = {}  # directed segment key -> slope
    for i, ls in lines_of.items():
        plane = slopes[i][1]
        g = np.array([plane[1], plane[2]])
        for c in ls:
            if not any(frozenset((roofs._key(a), roofs._key(b))) in long_ for a, b in zip(c[:-1], c[1:])):
                continue
            L = np.linalg.norm(np.diff(c, axis=0), axis=1)
            tiny = L < T
            for a, b in zip(c[:-1], c[1:]):
                capped[(roofs._key(a), roofs._key(b))] = i
            if tiny.all():
                n["line_all_tiny"] += 1
                ex.setdefault("line_all_tiny", (way.id, float(L.sum())))
                continue
            if tiny[0]:
                n["line_starts_tiny"] += 1
            if tiny[-1]:
                n["line_ends_tiny"] += 1
                ex.setdefault("line_ends_tiny", way.id)
            n["tiny_segments"] += int(tiny.sum())
            if tiny.any():
                t = np.diff(c, axis=0) / L[:, None]
                nrm = np.column_stack([-t[:, 1], t[:, 0]])
                dd = textures.RIDGE_CAP_M / np.sqrt(1 + (nrm @ g) ** 2)
                o = roofs._mitred(c, nrm, dd.copy())
                for s in np.flatnonzero(tiny):
                    if not np.array_equal(o[s], o[s + 1]):
                        n["tiny_ends_apart"] += 1
                        ex.setdefault("tiny_ends_apart", (way.id, float(np.linalg.norm(o[s] - o[s + 1]))))
                    ds = float((o[s] - c[s]) @ nrm[s])
                    if ds < T:
                        n["tiny_skipped"] += 1
                        n["tiny_skipped_neg"] += ds < 0
                        ex.setdefault("tiny_skipped", (way.id, ds))
    one = 0.0
    for (a, b), i in capped.items():
        if (b, a) not in capped:
            one += float(np.hypot(b[0] - a[0], b[1] - a[1]))
    if one > 1e-3:
        n["one_sided_bldgs"] += 1
        n["one_sided_mm"] += round(one * 1000)
        ex.setdefault("one_sided", []).append((way.id, round(one, 3)))
print(region.id, json.dumps(dict(n)), json.dumps(ex)[:600])
