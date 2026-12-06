"""The walk test's route follower (unreal/Content/Python/vuckfield_ue/walk.py), simulated in plain Python."""
import importlib.util
import math
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "walk", Path(__file__).resolve().parents[2] / "unreal" / "Content" / "Python" / "vuckfield_ue" / "walk.py")
walk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(walk)

# An L-shaped route in cm: 100 m east along y = 0, then 100 m toward +Y (south in Unreal), 5 m spacing.
ROUTE = [(x * 500.0, 0.0, 1000.0) for x in range(21)] + [(10000.0, y * 500.0, 1000.0) for y in range(1, 21)]


def simulate(route, speed_m_s=6.0, dt=0.1, block=None, sink_at=None, shove_at=None, steps=2000):
    """A walker that moves at `speed` toward the yaw it is given. block(x, y) -> True stops it;
    sink_at: progress (m) after which it drops 5 m; shove_at: progress (m) where it is knocked 15 m aside."""
    f = walk.RouteFollower(route)
    x, y, z = route[0][0] / 100, route[0][1] / 100, route[0][2] / 100
    for i in range(steps):
        s = f.update(x * 100, y * 100, z * 100, i * dt)
        if s["done"] or s["fail"]:
            return s, f
        nx = x + speed_m_s * dt * math.cos(math.radians(s["yaw"]))
        ny = y + speed_m_s * dt * math.sin(math.radians(s["yaw"]))
        if not (block and block(nx, ny)):
            x, y = nx, ny
        if shove_at is not None and s["progress_m"] >= shove_at:
            y, shove_at = y - 15.0, None
        if sink_at is not None and s["progress_m"] >= sink_at:
            z = route[0][2] / 100 - 5.0
    return s, f


def test_walker_follows_the_route_round_the_corner_to_the_end():
    s, f = simulate(ROUTE)
    assert s["done"] and s["fail"] is None
    assert f.max_off_m < 2.0  # cuts the corner a little, by the look-ahead


def test_wall_across_the_route_is_stuck():
    s, _ = simulate(ROUTE, block=lambda x, y: x > 60)
    assert s["fail"] and s["fail"].startswith("stuck")


def test_falling_through_the_ground_is_caught():
    s, _ = simulate(ROUTE, sink_at=40)
    assert s["fail"] and s["fail"].startswith("fell")


def test_being_pushed_off_the_route_is_lost():
    s, _ = simulate(ROUTE, shove_at=30)
    assert s["fail"] and s["fail"].startswith("lost")


def test_yaw_uses_unreal_axes():
    f = walk.RouteFollower([(0, 0, 0), (0, 1000, 0), (0, 2000, 0)])  # straight along +Y
    assert f.update(0, 0, 0, 0.0)["yaw"] == pytest.approx(90.0)


def test_route_needs_two_points():
    with pytest.raises(ValueError):
        walk.RouteFollower([(0, 0, 0)])
