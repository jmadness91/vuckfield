"""Railways (#10): track bed, rails and platforms (rail.py)."""
import json
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import LineString

from vuckfield import bridges, meshes, rail
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


class _Flat:
    def __init__(self, h=10.0):
        self.h = h

    def sample(self, e, n):
        return np.full(np.shape(e), self.h, dtype=float) if np.ndim(e) else self.h


def _region():
    return Region(id="r", name="r", min_e=0, min_n=0, max_e=200, max_n=100, origin_e=100, origin_n=50,
                  mesh_spacing_m=2.0)


TRACK = Way(1, {"railway": "rail"}, [(-50.0, 50.0), (250.0, 50.0)])
PLATFORM = Way(2, {"railway": "platform"}, [(40.0, 46.8), (120.0, 46.8)])  # 3.2 m south of the track, as at Uckfield


def _bng(mesh, region):
    v = mesh.vertices  # glTF: x east, y up, z south
    return np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]])


def test_only_running_lines_and_platforms_are_drawn():
    assert rail.is_line(TRACK) and rail.is_platform(PLATFORM)
    for gone in ("abandoned", "disused", "razed", "construction", "platform"):
        assert not rail.is_line(Way(3, {"railway": gone}, TRACK.coords))
    assert not rail.is_platform(Way(4, {"public_transport": "platform", "bus": "yes"}, PLATFORM.coords))


def test_a_platform_keeps_clear_of_the_track_and_inside_the_region():
    """The OSM line is the platform's centre: 3.2 m from the track, a near edge 1.45 m from it, 3.5 m wide."""
    region = _region()
    area = rail.platform_outline([PLATFORM, Way(5, {"railway": "platform"}, [(180.0, 46.8), (260.0, 46.8)])],
                                 [TRACK], region)
    assert TRACK.line().distance(area) == pytest.approx(1.45, abs=1e-6)
    assert area.bounds[2] <= 200 + 1e-6  # the second platform is cut at the region's edge
    near = area.intersection(shapely.box(40, 0, 120, 100))
    assert near.area == pytest.approx(80 * 3.5, rel=1e-6)
    station = Way(6, {"building": "train_station"}, [(30.0, 40.0), (50.0, 40.0), (50.0, 48.0), (30.0, 48.0), (30.0, 40.0)])
    canopy = Way(7, {"building": "roof"}, [(80.0, 40.0), (100.0, 40.0), (100.0, 48.0), (80.0, 40.0)])
    cut = rail.platform_outline([PLATFORM], [TRACK], region, [station, canopy])
    assert cut.intersection(station.polygon()).area < 1e-6  # stops at the station building's wall...
    assert cut.intersection(canopy.polygon()).area > 1.0    # ...but runs on under a canopy
    stub = Way(8, {"railway": "rail"}, [(-50.0, 50.0), (60.0, 50.0)])  # the line ends at a buffer stop
    assert stub.line().distance(rail.platform_outline([PLATFORM], [stub], region)) >= 1.44  # round cap: a polygon


def test_the_platform_top_stands_a_uk_height_above_the_rail_head_and_rides_its_bridge_deck():
    surface = _Flat(10.0)
    head = 10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M
    z = rail.platform_top([TRACK], surface, [], np.array([60.0]), np.array([46.0]))
    assert z[0] == pytest.approx(11.07)  # Uckfield's platform over the track, from the DSM (D34)
    assert 0.865 <= z[0] - head <= 0.915  # the UK standard over the rail head: 915 mm +0/-50 mm (D45)
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 0.0, 300.0, 14.0, 14.0, rail.BED_WIDTH_M / 2)
    z = rail.platform_top([TRACK], surface, [deck], np.array([60.0, 60.0]), np.array([46.0, 0.0]))
    assert z[0] == pytest.approx(14.0 + rail.PLATFORM_ABOVE_TRACK_M)  # beside the track: on the deck
    assert z[1] == pytest.approx(10.0 + rail.PLATFORM_ABOVE_TRACK_M)  # 50 m off: no track near, its own ground


def test_the_platform_never_dips_below_the_ground_under_it():
    class _Bank:  # the ground rises 1.5 m south of the track (a cutting side)
        def sample(self, e, n):
            return 10.0 + 1.5 * (np.asarray(n, dtype=float) < 48.0)
    z = rail.platform_top([TRACK], _Bank(), [], np.array([60.0]), np.array([46.0]))
    assert z[0] >= 11.5 + 0.05 - 1e-9


def test_the_bed_rides_a_bridge_deck_and_is_closed_underneath():
    region = _region()
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 0.0, 300.0, 14.0, 14.0, rail.BED_WIDTH_M / 2)
    parts = rail.track_meshes([TRACK], region, _Flat(10.0), [deck])
    by = {p.visual.material.name: (_bng(p, region), p) for p in parts}
    assert np.allclose(by["M_track"][0][:, 2], 14.0 + rail.BED_LIFT_M)
    under = by["M_ballast"][1]
    assert (under.face_normals[:, 1] < -0.99).any()  # an underside faces down (glTF y-up)
    assert by["M_ballast"][0][:, 2].min() == pytest.approx(14.0 + rail.BED_LIFT_M - meshes.DECK_THICKNESS_M)


def test_bed_rails_and_platform_meshes_lie_where_they_should():
    region = _region()
    parts, counts, covered = rail.build([TRACK, PLATFORM], region, _Flat(10.0), _Flat(10.0))
    assert covered.contains(shapely.Point(60, 46)) and covered.contains(shapely.Point(60, 50))  # trees keep off
    assert counts["rail_ways_drawn"] == 1 and counts["platform_area_m2"] > 0
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    assert {"M_track", "M_ballast", "M_rail", "M_rail_head", "M_tarmac", "M_platform_edge", "M_platform_wall"} == set(by)
    bed = by["M_track"]
    assert np.allclose(bed[:, 2], 10.0 + rail.BED_LIFT_M) and np.ptp(bed[:, 1]) == pytest.approx(rail.BED_WIDTH_M)
    assert bed[:, 0].min() >= 0 - 1e-6 and bed[:, 0].max() <= 200 + 1e-6  # clipped to the region
    heads = by["M_rail_head"]  # the bright running heads, on rusty sides
    assert np.allclose(heads[:, 2], 10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)
    assert sorted(set(np.round(np.abs(heads[:, 1] - 50.0), 5))) == pytest.approx(
        [rail.RAIL_OFFSET_M - rail.RAIL_WIDTH_M / 2, rail.RAIL_OFFSET_M + rail.RAIL_WIDTH_M / 2], abs=1e-4)
    assert by["M_rail"][:, 2].max() <= heads[:, 2].max() and by["M_rail"][:, 2].min() < 10.0
    full = 10.0 + rail.PLATFORM_ABOVE_TRACK_M
    for name in ("M_tarmac", "M_platform_edge"):
        top = parts[[p.visual.material.name for p in parts].index(name)]
        assert (top.face_normals[:, 1] > 0.99).all()  # glTF y-up: faces up, the ramps are gentle
        v = by[name]
        mid = (v[:, 0] > 40 + 9) & (v[:, 0] < 120 - 9)  # past the 1:8 end ramps
        assert mid.any() and np.allclose(v[mid, 2], full)
        assert v[:, 2].min() >= 10.0 + rail.PLATFORM_ABOVE_GROUND_M - 1e-9
    assert counts["platform_ramps"] == {"access": 0, "end": 2}


def test_the_coping_strip_runs_along_the_track_edge():
    """White line, coping, tactile paving and the yellow line: the first COPING_BAND_M of the platform from the
    track edge, u in from the edge, v along the track; the tarmac top lies behind it."""
    region = _region()
    parts, _, _ = rail.build([TRACK, PLATFORM], region, _Flat(10.0), _Flat(10.0))
    by = {p.visual.material.name: p for p in parts}
    edge, top = by["M_platform_edge"], by["M_tarmac"]
    d = lambda m: np.abs(_bng(m, region)[:, 1] - 50.0)  # noqa: E731  distance from the track
    assert d(edge).min() == pytest.approx(rail.PLATFORM_EDGE_M, abs=1e-6)
    assert d(edge).max() == pytest.approx(rail.PLATFORM_EDGE_M + rail.COPING_BAND_M, abs=1e-6)
    assert d(top).min() == pytest.approx(rail.PLATFORM_EDGE_M + rail.COPING_BAND_M, abs=1e-6)
    uv = edge.visual.uv * rail.COPING_BAND_M  # back to metres
    assert np.allclose(uv[:, 0], d(edge) - rail.PLATFORM_EDGE_M, atol=1e-6)  # u: metres in from the edge
    assert np.allclose(uv[:, 1], _bng(edge, region)[:, 0] + 50.0, atol=1e-6)  # v: metres along the track
    plan = _bng(edge, region)[edge.faces][:, :, :2]  # its area seen from above (the end ramps tilt it)
    a, b, c = plan[:, 0], plan[:, 1], plan[:, 2]
    area = np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]).sum() / 2
    assert area == pytest.approx(80 * rail.COPING_BAND_M, rel=1e-6)


def test_a_footway_meets_the_platform_end_on_a_ramp_and_its_other_end_ramps_down():
    """Where a footway reaches a platform's end, the top starts just above the paving and rises at 1:12; a free end
    slopes to the ground at 1:8. Uckfield's west end met the High Street footway with a bare 1 m wall (#10)."""
    region = _region()
    footway = Way(9, {"highway": "footway"}, [(10.0, 30.0), (40.0, 46.8)])
    surface = _Flat(10.0)
    area = rail.platform_outline([PLATFORM], [TRACK], region)
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM, footway], region, surface, [], area)
    assert sorted(r.gradient for r in ends) == [rail.RAMP_ACCESS, rail.RAMP_END]
    e = np.array([40.0, 46.0, 52.0, 80.0, 116.0, 120.0])
    n = np.full(len(e), 46.8)
    z = rail.platform_top([TRACK], surface, [], e, n, ends)
    foot = 10.0 + meshes.LIFT_FOOTWAY_M + rail.RAMP_LIP_M
    full = 10.0 + rail.PLATFORM_ABOVE_TRACK_M
    assert z == pytest.approx([foot, foot + 6 / 12, full, full, 10.05 + 4 / 8, 10.05])
    across = rail.platform_top([TRACK], surface, [], np.array([44.0, 44.0]), np.array([45.2, 48.3]), ends)
    assert across == pytest.approx(foot + 4 / 12)  # level across the platform, beside the track too
    other = rail.platform_top([TRACK], surface, [], np.array([44.0]), np.array([20.0]), ends)
    assert other[0] == pytest.approx(10.0 + rail.PLATFORM_ABOVE_TRACK_M)  # a ramp lowers only its own platform
    parts, counts, _ = rail.build([TRACK, PLATFORM, footway], region, surface, surface)
    assert counts["platform_ramps"] == {"access": 1, "end": 1}
    walls = _bng(parts[[p.visual.material.name for p in parts].index("M_platform_wall")], region)
    at_foot = np.isclose(walls[:, 0], 40.0)
    assert walls[at_foot, 2].max() == pytest.approx(foot)  # the end wall is only the lip and the kerb high


def test_no_ramp_where_the_end_is_outside_the_region_in_a_building_or_over_a_drop():
    region = _region()
    surface = _Flat(10.0)
    across = Way(10, {"railway": "platform"}, [(150.0, 46.8), (250.0, 46.8)])  # carries on past the east edge
    area = rail.platform_outline([across], [TRACK], region)
    ends = rail.ramps([across], [TRACK], [TRACK, across], region, surface, [], area)
    assert [(r.e, r.gradient) for r in ends] == [(150.0, rail.RAMP_END)]
    station = Way(11, {"building": "train_station"}, [(110.0, 40.0), (130.0, 40.0), (130.0, 48.4), (110.0, 48.4), (110.0, 40.0)])
    area = rail.platform_outline([PLATFORM], [TRACK], region, [station])
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM, station], region, surface, [], area)
    assert [r.e for r in ends] == [40.0]  # the east end is inside the station building

    class _Drop:  # the ground falls 3 m west of E 45: a river under the platform's end, the track on a bridge
        def sample(self, e, n):
            return 10.0 - 3.0 * (np.asarray(e, dtype=float) < 45.0)
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 0.0, 300.0, 10.0, 10.0, rail.BED_WIDTH_M / 2)
    area = rail.platform_outline([PLATFORM], [TRACK], region)
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM], region, _Drop(), [deck], area)
    assert [r.e for r in ends] == [120.0]


@regions.needs("town-centre")
def test_uckfield_station_has_its_track_and_platform_at_the_lidar_height_in_the_station_view():
    """#10's "done when": track bed and platform drawn and in the `station` viewpoint. The platform top is
    checked against the last-return DSM, which (unlike the DTM) sees Uckfield's platform."""
    from vuckfield import sources
    from vuckfield.terrain import Terrain
    m = regions.manifest("town-centre")
    assert m["counts"]["rail_ways_drawn"] >= 5 and m["counts"]["rail_bridges"] >= 2
    assert m["counts"]["platform_area_m2"] > 800
    # The High Street footway reaches the west end (an access ramp); the east end ramps down to the ground.
    assert m["counts"]["platform_ramps"] == {"access": 1, "end": 1}
    o = m["coordinates"]["origin_bng"]
    scene = trimesh.load(regions.path("town-centre") / m["files"]["rail"]["file"], force="scene")
    tops = [g for g in scene.geometry.values() if g.visual.material.name in ("M_tarmac", "M_platform_edge")]
    # Ten points spread over each terrain-conformed triangle (<= 2 m), weighted by area: one point per triangle
    # read the 1 m DSM at places set by the triangulation, which moved the median by up to 0.1 m (#35).
    k = 4
    bary = np.array([[(i + 1 / 3) / k, (j + 1 / 3) / k, 1 - (i + j + 2 / 3) / k] for i in range(k) for j in range(k - i)])
    c = np.vstack([np.einsum("bk,tkd->tbd", bary, g.triangles).reshape(-1, 3) for g in tops])
    w = np.concatenate([np.repeat(g.area_faces / len(bary), len(bary)) for g in tops])
    e, n, z = c[:, 0] + o["e"], -c[:, 2] + o["n"], c[:, 1]
    dsm = Terrain.from_geotiff(sources.fetch_dsm(Region.load("town-centre")))
    for lo, hi in WELL_SEEN:
        k = (e > lo) & (e < hi)
        d = z[k] - np.asarray(dsm.sample(e[k], n[k]))
        order = np.argsort(d)
        median = d[order][np.searchsorted(np.cumsum(w[k][order]), w[k].sum() / 2)]
        assert abs(median) < 0.15, f"platform top {median:+.2f} m off the LIDAR at E {lo}-{hi}"
    vp = next(x for x in json.loads((ROOT / "regions" / "town-centre.json").read_text())["viewpoints"] if x["id"] == "station")
    eye, look = np.array(vp["from"], float), np.array(vp["look_at"], float)
    to = np.column_stack([e, n]) - eye
    dist = np.linalg.norm(to, axis=1)
    cos = to @ ((look - eye) / np.linalg.norm(look - eye)) / np.maximum(dist, 1e-9)
    assert ((dist < 60) & (cos > np.cos(np.radians(35)))).sum() > 10, "no platform within the station view"


# Uckfield's platform from the High Street end (its access ramp included) over the River Uck; east of E 547430 it
# sits 0.17-0.3 m higher than the DSM shows (#35).
WELL_SEEN = [(547288, 547320), (547320, 547345), (547345, 547430)]
