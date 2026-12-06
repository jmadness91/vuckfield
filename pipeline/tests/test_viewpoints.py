import pytest

from vuckfield import viewpoints
from vuckfield.osm import Way
from vuckfield.region import Region


class Ramp:
    """Ground at 10 m, rising 0.1 m per metre north."""

    def sample(self, e, n):
        return 10.0 + 0.1 * (n - 2000)


def make_region(views):
    return Region(id="t", name="t", min_e=1000, min_n=2000, max_e=1200, max_n=2200,
                  origin_e=1100, origin_n=2100, mesh_spacing_m=2.0, viewpoints=views)


ROAD = Way(1, {"highway": "residential"}, [(1000.0, 2050.0), (1200.0, 2050.0)])  # runs east-west at n = 2050


def view(**kw):
    base = {"id": "v", "from": [1100, 2060], "look_at": [1100, 2150]}
    base.update(kw)
    return base


def resolved(**kw):
    out = viewpoints.resolve(make_region([view(**kw)]), Ramp(), [ROAD])
    assert out[0]["id"] == "overview"
    return out[1]


@pytest.mark.parametrize("look_at, yaw", [([1100, 2150], -90.0), ([1150, 2060], 0.0),
                                          ([1100, 2010], 90.0), ([1050, 2060], 180.0)])
def test_yaw_follows_unreal_axes(look_at, yaw):
    # Unreal: east -> +X, north -> -Y, so north is yaw -90 and south +90
    assert resolved(look_at=look_at)["rotation_deg"]["yaw"] == pytest.approx(yaw)


def test_location_is_local_cm_with_y_flipped_and_eye_height():
    v = resolved(eye_m=2.0)
    assert v["location_cm"] == [0.0, 4000.0, pytest.approx((16.0 + 2.0) * 100)]  # 40 m south of origin
    assert v["ground_m"] == pytest.approx(16.0) and not v["street_level"]


def test_snap_moves_onto_the_road_and_marks_street_level():
    v = resolved(snap_to_road=True)
    assert v["from_bng"] == [1100.0, 2050.0] and v["snapped_m"] == pytest.approx(10.0)
    assert v["street_level"]


def test_snap_too_far_from_any_road_is_an_error():
    with pytest.raises(ValueError, match="from the nearest road"):
        resolved(**{"from": [1100, 2190], "snap_to_road": True})


def test_street_view_looks_at_head_height_and_aerial_looks_down():
    street = resolved(snap_to_road=True)
    # ground rises 10 m over the 100 m to the target; looking at head height there -> pitch up atan(10/100)
    assert street["rotation_deg"]["pitch"] == pytest.approx(5.71, abs=0.01)
    aerial = resolved(eye_m=120.0)
    assert aerial["rotation_deg"]["pitch"] < -40


def test_overview_is_always_first_and_inside_the_region():
    out = viewpoints.resolve(make_region([]), Ramp(), [])
    (ov,) = out
    assert ov["id"] == "overview" and ov["rotation_deg"]["pitch"] < 0
    e, n = ov["from_bng"]
    assert 1000 <= e <= 1200 and 2000 <= n <= 2200


def test_region_rejects_duplicate_or_outside_viewpoints():
    with pytest.raises(ValueError, match="unique"):
        make_region([view(), view()]).validate()
    with pytest.raises(ValueError, match="outside bbox"):
        make_region([view(**{"from": [5000, 2100]})]).validate()
    make_region([view(look_at=[5000, 2100])]).validate()  # looking across a seam is fine
