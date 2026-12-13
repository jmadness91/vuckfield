TESTS = ["tests/test_roof_covers.py", "-k", "not built_roofs"]
R = "vuckfield/roofs.py"
_ADD = "                long_ |= {frozenset((_key(a), _key(b))) for a, b in zip(c[:-1], c[1:])}\n    out = []\n"
_ADD_DIRECTED = "                long_ |= {(_key(a), _key(b)) for a, b in zip(c[:-1], c[1:])}\n    out = []\n"
_CHK = "            if not any(frozenset((_key(a), _key(b))) in long_ for a, b in zip(c[:-1], c[1:])):\n"
_CHK_DIRECTED = "            if not any((_key(a), _key(b)) in long_ for a, b in zip(c[:-1], c[1:])):\n"
_MID = ("    for i, segs in creases.items():\n        poly, plane = slopes[i]\n        g = np.array([plane[1], plane[2]])\n"
        "        bands = []\n        for c in lines_of[i]:\n"
        "            # #100: a line is capped where it, or the other slope's line over any of its segments, is CAP_MIN_LINE_M\n"
        "            # long (each slope merges its own lines: a short hip went on one side only, where it ran on into a ridge)\n")
MUTANTS = [
    ("R1 beside last covering not highest", R, "np.maximum(z, _plane_z(pl, pts))", "_plane_z(pl, pts)"),
    ("R2 run end recomputed", R, "q1 = p1 if e == k else p0 + cut[e] * (p1 - p0)", "q1 = p0 + cut[e] * (p1 - p0)"),
    ("R3 probes at sub-step starts", R, "mids = p0 + ((cut[:-1] + cut[1:]) / 2)[:, None] * (p1 - p0)",
     "mids = p0 + cut[:-1][:, None] * (p1 - p0)"),
    ("R4 no 1 mm tolerance", R, "z = _plane_z(pi, mids) - 1e-3", "z = _plane_z(pi, mids)"),
    ("R5 right probe carries pi", R, "& (_beside(slopes, mids - CAP_SIDE_M * left, pj) < z))",
     "& (_beside(slopes, mids - CAP_SIDE_M * left, pi) < z))"),
    ("R6 left probe carries pj", R, "ok = ((_beside(slopes, mids + CAP_SIDE_M * left, pi) < z)",
     "ok = ((_beside(slopes, mids + CAP_SIDE_M * left, pj) < z)"),
    ("R7 directed keys", R, _ADD + _MID + _CHK, _ADD_DIRECTED + _MID + _CHK_DIRECTED),
    ("R8 any to all", R, "if not any(frozenset((_key(a), _key(b))) in long_", "if not all(frozenset((_key(a), _key(b))) in long_"),
    ("R9 line ending in a tiny segment takes its own normal", R, "s = q if p is None else p", "s = q if p is None else i"),
    ("R10 all-tiny line", R, "or list(range(len(c) - 1))", "or [0]"),
    ("R11 clamp bisector off the tiny segment", R, "bis = normals[p] + normals[q]", "bis = normals[i - 1] + normals[i]"),
    ("R12 tiny piece never skipped", R, "if d[s] < CAP_TINY_M:", "if d[s] < -1e9:"),
    ("R13 across every piece", R, "if j != k and q[0].boundary.distance(mid) < 1e-5]", "if j != k]"),
    ("R14 coarse steps", R, "CAP_STEP_M = 0.1 ", "CAP_STEP_M = 0.5 "),
    ("R15 wide side", R, "CAP_SIDE_M = 0.03 ", "CAP_SIDE_M = 0.1 "),
    ("R16 no tiny path in caps", R, "if np.hypot(*(c[s + 1] - c[s])) < CAP_TINY_M:", "if np.hypot(*(c[s + 1] - c[s])) < 0.0:"),
    ("R17 last long is first", R, "first, last = long_[0], long_[-1]", "first, last = long_[0], long_[0]"),
    ("R18 tiny threshold 1 mm", R, "CAP_TINY_M = 0.005 ", "CAP_TINY_M = 0.0009 "),
    ("R19 beside contains not covers", R, "z = np.where(shapely.covers(s, at)", "z = np.where(shapely.contains(s, at)"),
]
