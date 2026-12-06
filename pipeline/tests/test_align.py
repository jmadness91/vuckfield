import numpy as np
import pytest

from vuckfield import align
from vuckfield.osm import Way
from vuckfield.terrain import Terrain


def scene(true_dx, true_dy, n=12):
    """Flat ground at 10 m with n 8x6 m houses (7 m tall) in the DSM; OSM footprints drawn
    offset by (-true_dx, -true_dy), i.e. OSM needs shifting by (true_dx, true_dy)."""
    dtm = Terrain(np.full((200, 200), 10.0), west=0, north=200, res=1.0)
    h = np.full((200, 200), 10.0)
    ways = []
    for i in range(n):
        x0, y0 = 20 + (i % 4) * 40, 30 + (i // 4) * 50
        # DSM raster rows run north -> south
        h[200 - (y0 + 6):200 - y0, x0:x0 + 8] = 17.0
        fx, fy = x0 - true_dx, y0 - true_dy
        ways.append(Way(i, {"building": "house"},
                        [(fx, fy), (fx + 8, fy), (fx + 8, fy + 6), (fx, fy + 6), (fx, fy)]))
    return ways, dtm, Terrain(h, west=0, north=200, res=1.0)


def test_recovers_known_offset():
    ways, dtm, dsm = scene(2.0, -1.5)
    a = align.estimate_offset(ways, dtm, dsm)
    assert a.applied
    assert a.dx == pytest.approx(2.0, abs=0.26) and a.dy == pytest.approx(-1.5, abs=0.26)
    assert a.coverage_after > 0.95 > a.coverage_before


def test_aligned_data_is_left_alone():
    ways, dtm, dsm = scene(0.0, 0.0)
    a = align.estimate_offset(ways, dtm, dsm)
    assert not a.applied and (a.dx, a.dy) == (0.0, 0.0)


def test_too_few_buildings_is_not_guessed():
    ways, dtm, dsm = scene(2.0, 0.0, n=3)
    assert not align.estimate_offset(ways, dtm, dsm).applied


def test_shift_moves_every_coordinate():
    w = Way(1, {}, [(0.0, 0.0), (1.0, 1.0)])
    [s] = align.shift_ways([w], 2.0, -1.0)
    assert s.coords == [(2.0, -1.0), (3.0, 0.0)]


# --- the world's shift field (D22) ---------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

A = SimpleNamespace(min_e=0.0, min_n=0.0, max_e=200.0, max_n=200.0)
B = SimpleNamespace(min_e=200.0, min_n=0.0, max_e=400.0, max_n=200.0)  # east of A, sharing e = 200
S_A, S_B = (-1.8, 1.5), (-1.8, 1.0)
FROM_A = align.ShiftField([(A, S_A), (B, S_B)])  # as region A's build sees the world
FROM_B = align.ShiftField([(B, S_B), (A, S_A)])  # as region B's build sees it


def test_field_is_each_regions_own_shift_inside_and_the_mean_on_the_seam():
    dx, dy = FROM_A.at([20.0, 200.0 - align.BLEND_M, 200.0, 380.0], [100.0] * 4)
    assert dy == pytest.approx([1.5, 1.5, 1.25, 1.0]) and dx == pytest.approx([-1.8] * 4)


def test_neighbours_compute_the_same_field_so_seam_geometry_matches():
    e = np.linspace(100.0, 300.0, 401)
    a, b = FROM_A.at(e, np.full_like(e, 50.0)), FROM_B.at(e, np.full_like(e, 50.0))
    assert a[0] == pytest.approx(b[0]) and a[1] == pytest.approx(b[1])
    assert np.abs(np.diff(a[1])).max() < 0.01  # smooth: no jump anywhere, the seam included


def test_far_from_every_region_the_field_is_the_builders_own_shift():
    assert FROM_B.at([5000.0], [5000.0])[1] == pytest.approx([1.0])


def test_densify_keeps_every_vertex_and_adds_them_by_the_raw_way_alone():
    pts = align.densify([(0.0, 0.0), (25.0, 0.0), (25.0, 3.0)])
    assert pts[0] == (0.0, 0.0) and (25.0, 0.0) in pts and pts[-1] == (25.0, 3.0)
    assert max(np.hypot(*np.diff(np.array(pts), axis=0).T)) <= align.DENSIFY_M


def test_warp_keeps_shared_walls_shared_and_densifies_only_roads():
    left = Way(1, {"building": "house"}, [(190.0, 0.0), (200.0, 0.0), (200.0, 8.0), (190.0, 8.0), (190.0, 0.0)])
    right = Way(2, {"building": "house"}, [(200.0, 0.0), (210.0, 0.0), (210.0, 8.0), (200.0, 8.0), (200.0, 0.0)])
    road = Way(3, {"highway": "residential"}, [(150.0, 20.0), (250.0, 20.0)])
    l2, r2, road2 = align.warp_ways([left, right, road], FROM_A, densify_if=lambda w: "highway" in w.tags)
    assert l2.coords[1] == r2.coords[0] and l2.coords[2] == r2.coords[3]  # the party wall did not open
    assert len(l2.coords) == 5 and len(road2.coords) == 11  # 100 m of road at 10 m steps
