"""Mutants of D183.1 (roofs._local_offset's reach) against the whole of tests/test_roofs.py (its real-data tests skip in
the copy: the Maltmead test is mutated separately on the cache, run_one.py)."""
TESTS = ["tests/test_roofs.py"]
R = "vuckfield/roofs.py"
GATE = "    if far < REACH_COVER or far < top + REACH_GAIN:"
MUTANTS = [
    ("A01 never reach", R, "    if top >= REACH_COVER or top < REACH_FROM or not (plateau & edge).any():\n        return near",
     "    if True:\n        return near"),
    ("A02 cover > not >=", R, "if top >= REACH_COVER or", "if top > REACH_COVER or"),
    ("A03 no edge condition", R, "if top >= REACH_COVER or top < REACH_FROM or not (plateau & edge).any():", "if top >= REACH_COVER or top < REACH_FROM:"),
    ("A04 edge in dx only", R, "edge = np.maximum(np.abs(dxs - around[0]), np.abs(dys - around[1])) >= LOCAL_SHIFT_M - 1e-9",
     "edge = np.abs(dxs - around[0]) >= LOCAL_SHIFT_M - 1e-9"),
    ("A05 edge of the best shift only", R, "not (plateau & edge).any()", "not edge[np.argmax(scores)]"),
    ("A06 edge measured from 0, not around", R,
     "edge = np.maximum(np.abs(dxs - around[0]), np.abs(dys - around[1]))",
     "edge = np.maximum(np.abs(dxs), np.abs(dys))"),
    ("A07 gain <= not <", R, GATE, "    if far < REACH_COVER or far <= top + REACH_GAIN:"),
    ("A08 no gain needed", R, GATE, "    if far < REACH_COVER or far < top:"),
    ("A09 reach searched round 0", R, "_raised_shares(pts, dtm, dsm, around, REACH_M)",
     "_raised_shares(pts, dtm, dsm, (0.0, 0.0), REACH_M)"),
    ("A10 the reach's best, not its plateau's centre", R,
     "    plateau = scores >= far - 0.02\n    return float(dxs[plateau].mean()), float(dys[plateau].mean())",
     "    k = int(np.argmax(scores))\n    return float(dxs[k]), float(dys[k])"),
    ("A11 REACH_M 2", R, "REACH_M = 3.0 ", "REACH_M = 2.0 "),
    ("A12 REACH_COVER 0.95", R, "REACH_COVER = 0.9 ", "REACH_COVER = 0.95 "),
    ("A13 reach searched at 1 m", R, "_raised_shares(pts, dtm, dsm, around, REACH_M)",
     "_raised_shares(pts, dtm, dsm, around, LOCAL_SHIFT_M)"),
    ("A15 no REACH_FROM", R, "if top >= REACH_COVER or top < REACH_FROM or", "if top >= REACH_COVER or"),
    ("A16 REACH_FROM <=", R, "top < REACH_FROM or", "top <= REACH_FROM or"),
    ("A17 REACH_FROM 0.3", R, "REACH_FROM = 0.5 ", "REACH_FROM = 0.3 "),
    ("A18 the reach need not find it whole", R, GATE, "    if far < top + REACH_GAIN:"),
    ("A19 whole: > not >=", R, GATE, "    if far <= REACH_COVER or far < top + REACH_GAIN:"),
    ("A20 whole at 0.8", R, GATE, "    if far < 0.8 or far < top + REACH_GAIN:"),
    ("A21 whole at 0.95", R, GATE, "    if far < 0.95 or far < top + REACH_GAIN:"),
    ("A14 always reach", R, "    if top >= REACH_COVER or top < REACH_FROM or not (plateau & edge).any():\n        return near",
     "    if False:\n        return near"),
]
