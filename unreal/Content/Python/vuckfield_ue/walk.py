"""Route following for the automated walk test. Pure Python (no `unreal`, no numpy: UE's Python has none),
so it is unit-tested in pipeline/tests.

Each frame the editor passes the walker's position (cm, Unreal axes) and game time; this returns the yaw
to face and whether the walk is done or has failed. Failure means a player would be stuck too:
  fell   - more than FALL_M below the route (through the ground, or off a bridge)
  stuck  - less than MIN_PROGRESS_M of progress along the route for STUCK_S game seconds
  lost   - more than LOST_M from the route (walked off it, e.g. pushed aside by a wall)
"""
import math

LOOKAHEAD_M = 4.0
FALL_M = 3.0
STUCK_S = 6.0
MIN_PROGRESS_M = 1.0
LOST_M = 10.0
DONE_M = 3.0
WINDOW = 12  # route points searched ahead of the last match (5 m apart)


class RouteFollower:
    def __init__(self, points_cm):
        if len(points_cm) < 2:
            raise ValueError("a route needs at least two points")
        self.p = [(x / 100.0, y / 100.0, z / 100.0) for x, y, z in points_cm]
        self.cum = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.cum.append(self.cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.idx = 0
        self.best = 0.0
        self.best_t = None
        self.max_off_m = 0.0

    @property
    def length_m(self):
        return self.cum[-1]

    def update(self, x_cm, y_cm, z_cm, t):
        x, y, z = x_cm / 100.0, y_cm / 100.0, z_cm / 100.0
        hi = min(len(self.p), self.idx + WINDOW + 1)
        self.idx = min(range(self.idx, hi), key=lambda i: math.hypot(self.p[i][0] - x, self.p[i][1] - y))
        px, py, pz = self.p[self.idx]
        off = min(_to_segment(x, y, self.p[i], self.p[i + 1])  # to the route line, not just its points
                  for i in range(max(self.idx - 1, 0), min(self.idx + 1, len(self.p) - 2) + 1))
        self.max_off_m = max(self.max_off_m, off)
        progress = self.cum[self.idx]
        if self.best_t is None or progress > self.best + MIN_PROGRESS_M:
            self.best, self.best_t = progress, t
        state = {"progress_m": round(progress, 1), "off_m": round(off, 2), "yaw": 0.0, "done": False, "fail": None}
        end = self.p[-1]
        if math.hypot(end[0] - x, end[1] - y) < DONE_M:
            state["done"] = True
        elif z < pz - FALL_M:
            state["fail"] = f"fell: {pz - z:.1f} m below the route at ({x:.0f}, {y:.0f}) m"
        elif off > LOST_M:
            state["fail"] = f"lost: {off:.1f} m off the route at ({x:.0f}, {y:.0f}) m"
        elif t - self.best_t > STUCK_S:
            state["fail"] = f"stuck at ({x:.0f}, {y:.0f}) m, {progress:.0f} of {self.length_m:.0f} m along"
        target = next((q for q in self.p[self.idx:] if math.hypot(q[0] - x, q[1] - y) > LOOKAHEAD_M), end)
        state["yaw"] = math.degrees(math.atan2(target[1] - y, target[0] - x))
        return state


def _to_segment(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((x - a[0]) * dx + (y - a[1]) * dy) / max(dx * dx + dy * dy, 1e-12)
    t = min(max(t, 0.0), 1.0)
    return math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
