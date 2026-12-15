"""Mutants of D157.6 r2 (the exact floor, 3569cbc) against the whole of tests/test_cars.py: the review's survivors
(M04/M05 grids, M19, M22, M24, M29) and the new reading's parts."""
TESTS = ["tests/test_cars.py"]
C = "vuckfield/cars.py"
S = "vuckfield/steps.py"
MUTANTS = [
    ("R01 no corners read", C, 'if hasattr(drawn, "corners"):', "if False:"),
    ("R02 grid 0.3 m", C, "FLOOR_STEP_M = 0.1 ", "FLOOR_STEP_M = 0.3 "),
    ("R03 grid along only", C, "np.linspace(-width / 2, width / 2, math.ceil(width / FLOOR_STEP_M - 1e-9) + 1)",
     "np.linspace(-width / 2, width / 2, 3)"),
    ("R04 ahead not normalised (M19)", C, "ahead /= np.linalg.norm(ahead)", "ahead = ahead"),
    ("R05 place reads body 0 (M22)", C, "if floor_clear(drawn, c, nose, _body(h.way.id, k)) < 0.0",
     "if floor_clear(drawn, c, nose, 0) < 0.0"),
    ("R06 supermini wheelbase 1.32 (M24)", C, '("supermini", 4.05, 1.75, 1.47, 27.0, 1.26, 0.775)',
     '("supermini", 4.05, 1.75, 1.47, 27.0, 1.32, 0.775)'),
    ("R07 mpv wheelbase 1.31 (M29)", C, '("mpv", 4.50, 1.82, 1.68, 6.0, 1.40, 0.81)',
     '("mpv", 4.50, 1.82, 1.68, 6.0, 1.31, 0.81)'),
    ("R08 floor plane straight up from the middle", C, "floor = mid[2] - (xy - mid[:2]) @ up[:2] / up[2]",
     "floor = mid[2] + 0.0 * xy[:, 0]"),
    ("R09 footprint half as wide", C, "ends = np.array([[1, 1], [1, -1], [-1, -1], [-1, 1]]) * [length / 2, width / 2]",
     "ends = np.array([[1, 1], [1, -1], [-1, -1], [-1, 1]]) * [length / 2, width / 4]"),
    ("R10 corners only of faces inside", S,
     "return shapely.get_coordinates(shapely.intersection(self._polys[near], poly)) if len(near) else np.empty((0, 2))",
     "return shapely.get_coordinates(self._polys[near][shapely.within(self._polys[near], poly)])"),
    ("R11 FLOOR_M dropped", C, "mid = np.array([c[0], c[1], z]) + FLOOR_M * up", "mid = np.array([c[0], c[1], z])"),
]
