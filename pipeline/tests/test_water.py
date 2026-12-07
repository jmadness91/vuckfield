import json
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString

from vuckfield import water
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


def region():
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=200, max_n=100, origin_e=100, origin_n=50,
                  mesh_spacing_m=2.0)


class Valley:
    """Banks at 20 m. A river channel 6 m wide along n = 50 with a flat floor (the LIDAR water surface):
    18 m upstream (east, e > 100), 15 m downstream of a weir at e = 100, with one 3 m-deep noise hole
    at e = 150. A pond (e 20..40, n 75..90) whose floor is 12 m."""

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        z = np.full(e.shape, 20.0)
        channel = np.abs(n - 50) < 3
        z = np.where(channel, np.where(e > 100, 18.0, 15.0), z)
        z = np.where(channel & (np.abs(e - 150) < 1.0), 15.0, z)  # the noise hole
        pond = (e > 20) & (e < 40) & (n > 75) & (n < 90)
        z = np.where(pond, 12.0, z)
        return z if z.ndim else float(z)


RIVER = Way(1, {"waterway": "river"}, [(200.0, 50.0), (0.0, 50.0)])  # flows west
POND = Way(2, {"natural": "water"}, [(20.0, 75.0), (40.0, 75.0), (40.0, 90.0), (20.0, 90.0), (20.0, 75.0)])


def built():
    r, surf = region(), Valley()
    pieces, profiles, flats = water.build(r, [RIVER, POND], surf)
    return r, surf, pieces, profiles, flats, water.water_mesh(r, pieces, profiles, flats, surf, 2.0)


def test_non_increasing_fit_is_monotone_and_least_squares():
    y = np.array([5.0, 6.0, 4.0, 4.0, 1.0, 2.0])
    f = water._non_increasing(y)
    assert (np.diff(f) <= 1e-12).all()
    assert f.tolist() == pytest.approx([5.5, 5.5, 4.0, 4.0, 1.5, 1.5])


def test_river_level_follows_the_channel_with_a_step_at_the_weir():
    _, _, _, (p,), _, _ = built()
    z = p.at(np.array([180.0, 120.0, 150.0, 60.0, 10.0]), np.full(5, 50.0))
    assert z[0] == pytest.approx(18.0, abs=0.05) and z[1] == pytest.approx(18.0, abs=0.05)
    assert z[2] == pytest.approx(18.0, abs=0.05)  # one deep reading does not drag the river down
    assert z[3] == pytest.approx(15.0, abs=0.05) and z[4] == pytest.approx(15.0, abs=0.05)


def test_line_drawn_against_the_flow_is_reversed():
    upstream_drawn = Way(3, {"waterway": "river"}, [(0.0, 50.0), (200.0, 50.0)])
    p = water.Profile(upstream_drawn.line(), 3.0, Valley())
    assert p.line.coords[0][0] == pytest.approx(200.0)
    assert p.at(np.array([180.0]), np.array([50.0]))[0] == pytest.approx(18.0, abs=0.05)


def test_pond_is_flat_at_its_floor():
    *_, flats, _ = built()
    ((poly, level),) = flats
    assert level == pytest.approx(12.0)


def test_mesh_sits_just_above_the_water_level_faces_up_and_stays_in_the_outline():
    r, surf, pieces, profiles, flats, m = built()
    v = m.vertices  # glTF y-up: x east, y up, z south (local)
    e, n = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n
    expect = water.level(e, n, profiles, flats, surf) + water.LIFT_M
    assert v[:, 1] == pytest.approx(expect)
    up = m.face_normals[:, 1]
    assert (up > 0).all()  # all face up
    sloped_e = m.triangles_center[up < 0.99][:, 0] + r.origin_e
    assert len(sloped_e) and (np.abs(sloped_e - 100) < 4).all()  # only the weir's step slopes
    outline = shapely.unary_union(pieces).buffer(1e-6)
    assert shapely.contains_xy(outline, e, n).all()
    river = (np.abs(n - 50) < 2.9) & (e > 102)
    assert v[river, 1] == pytest.approx(18.0 + water.LIFT_M, abs=0.06)


def test_waterway_widths_come_from_tags_or_kind():
    assert water.width(Way(4, {"waterway": "stream", "width": "3.5"}, [])) == 3.5
    assert water.width(Way(5, {"waterway": "stream"}, [])) == water.WIDTH_M["stream"]
    assert water.width(Way(6, {"highway": "residential"}, [])) is None


@regions.needs("town-centre", "nursery-lane")
def test_town_centre_has_the_river_and_nursery_lane_none():
    tc = json.loads((ROOT / "build" / "regions" / "town-centre" / "manifest.json").read_text())
    nl = json.loads((ROOT / "build" / "regions" / "nursery-lane" / "manifest.json").read_text())
    w = tc["files"]["water"]
    assert w["untextured"] and not w["collision"] and 13 < w["bounds_local_m"]["z"][0] < 17
    assert "water" not in nl["files"]


def test_a_river_level_is_fitted_on_the_lidar_past_the_edge_not_the_clamped_surface():
    """West-park's River Uck ran 2 km past the region; the drawn surface repeated its edge out there and the
    never-rising fit floated the river 1.5 m above its bed. With GroundBeyond the profile stops at the DTM's
    reach and reads the DTM, so the level at the edge is the channel's."""
    from shapely.geometry import LineString as L
    from vuckfield.meshes import GroundBeyond
    from vuckfield.osm import Way as W
    from vuckfield.region import Region as R
    region = R(id="r", name="r", min_e=0, min_n=0, max_e=100, max_n=100, origin_e=50, origin_n=50, mesh_spacing_m=2.0)

    class Channel:  # the bed falls 1 cm per metre eastward: 15 m at E 0, 14 m at E 100, on to 11 m at E 400
        def sample(self, e, n):
            return 15.0 - 0.01 * np.asarray(e, dtype=float) + 0 * np.asarray(n, dtype=float)

    class Clamped(Channel):
        def sample(self, e, n):
            return super().sample(np.clip(np.asarray(e, dtype=float), 0.0, 100.0), n)

    river = W(9, {"waterway": "river"}, [(-300.0, 50.0), (400.0, 50.0)])
    _, (p,), _ = water.build(region, [river], Clamped(), GroundBeyond(region, Clamped(), Channel()))
    assert p.line.bounds[0] >= -60.0 - 1e-6 and p.line.bounds[2] <= 160.0 + 1e-6
    assert float(p.at([100.0], [50.0])[0]) == pytest.approx(14.0, abs=0.1)
