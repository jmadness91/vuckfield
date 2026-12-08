"""Railways (#10): track bed, rails and platforms (rail.py)."""
import json
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import LineString

from vuckfield import bridges, meshes, rail, streets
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

    class _Tilt:  # the DTM 0.2 m higher under the near rail than at the centreline, as at E 547426
        def sample(self, e, n):
            return 10.0 + 0.2 * (np.asarray(n, dtype=float) < 49.5) + 0 * np.asarray(e, dtype=float)
    z = rail.platform_top([TRACK], _Tilt(), [], np.array([60.0]), np.array([46.0]))
    assert z[0] - (10.2 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M) == pytest.approx(rail.PLATFORM_ABOVE_RAIL_M)  # D46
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
    assert {"M_track", "M_ballast", "M_rail", "M_rail_head", "M_tarmac", "M_platform_edge", "M_platform_wall",
            "M_render"} == set(by)  # render: the platform's underside
    bed = by["M_track"]
    assert np.allclose(bed[:, 2], 10.0 + rail.BED_LIFT_M) and np.ptp(bed[:, 1]) == pytest.approx(rail.BED_WIDTH_M)
    assert rail.BED_LIFT_M < meshes.LIFT_ROAD_M  # a road over a level crossing lies over the bed, not in it
    assert bed[:, 0].min() >= 0 - 1e-6 and bed[:, 0].max() <= 200 + 1e-6  # clipped to the region
    heads = by["M_rail_head"]  # the bright running heads, on rusty sides
    assert np.allclose(heads[:, 2], 10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)
    assert sorted(set(np.round(np.abs(heads[:, 1] - 50.0), 5))) == pytest.approx(
        [rail.RAIL_OFFSET_M - rail.RAIL_WIDTH_M / 2, rail.RAIL_OFFSET_M + rail.RAIL_WIDTH_M / 2], abs=1e-4)
    sides = by["M_rail"]
    assert sides[:, 2].max() == pytest.approx(heads[:, 2].max()) and sides[:, 2].min() < 10.0  # no slit under the head
    full = 10.0 + rail.PLATFORM_ABOVE_TRACK_M
    for name in ("M_tarmac", "M_platform_edge"):
        top = parts[[p.visual.material.name for p in parts].index(name)]
        assert (top.face_normals[:, 1] > 0.99).all()  # glTF y-up: faces up, the ramps are gentle
        v = by[name]
        mid = (v[:, 0] > 40 + 9) & (v[:, 0] < 120 - 9)  # past the 1:8 end ramps
        assert mid.any() and np.allclose(v[mid, 2], full)
        assert v[:, 2].min() >= 10.0 + rail.PLATFORM_ABOVE_GROUND_M - 1e-9
    assert counts["platform_ramps"] == {"access": 0, "end": 2}


def test_the_walls_follow_the_top_ramps_and_all():
    """Walls hang from the top's own outline, so no slit opens under the coping and no fin stands above a ramp
    (#10 review: wall tops drawn straight between outline corners up to 26 m apart missed the ramps by 0.23 m)."""
    region = _region()

    class _Cross:  # the ground falls 0.7 m across the platform towards the track, as at Uckfield's west end
        def sample(self, e, n):
            return 10.0 + 0.2 * (48.8 - np.asarray(n, dtype=float)) + 0 * np.asarray(e, dtype=float)
    footway = Way(9, {"highway": "footway"}, [(10.0, 46.8), (40.0, 46.8)])
    parts, _, _ = rail.build([TRACK, PLATFORM, footway], region, _Cross(), _Cross())
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    top = np.vstack([by["M_tarmac"], by["M_platform_edge"]])
    walls = by["M_platform_wall"]
    known = {tuple(v) for v in np.round(top, 5)}
    wall_mesh = parts[[p.visual.material.name for p in parts].index("M_platform_wall")]
    tops = walls[np.isclose(wall_mesh.visual.uv[:, 1], 0.0)]  # v = 0: a wall's top edge
    assert len(tops) and all(tuple(v) in known for v in np.round(tops, 5))
    assert (walls[:, 2] <= top[:, 2].max() + 1e-9).all()


def test_the_coping_strip_runs_along_the_track_edge():
    """White line, coping, tactile paving and the yellow line: the first COPING_BAND_M of the platform from its
    edge along the track, u in from the edge, v along the track; the tarmac top lies behind it."""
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
    # A platform whose edge stands further off (Uckfield's east end: 1.5-1.74 m) has its white line on that edge.
    wide = Way(13, {"railway": "platform"}, [(40.0, 45.4), (120.0, 45.4)])  # half width 2.5: edge 2.1 m off
    parts, _, _ = rail.build([TRACK, wide], region, _Flat(10.0), _Flat(10.0))
    edge = {p.visual.material.name: p for p in parts}["M_platform_edge"]
    dist = np.abs(_bng(edge, region)[:, 1] - 50.0)
    assert dist.min() == pytest.approx(2.1, abs=1e-6)
    assert np.allclose(edge.visual.uv[:, 0] * rail.COPING_BAND_M, dist - 2.1, atol=1e-6)


def test_a_footway_meets_the_platform_end_on_a_ramp_and_its_other_end_ramps_down():
    """Where a footway reaches a platform's end, the top starts just above the paving and rises at 1:12; a free end
    slopes to the ground at 1:8. Uckfield's west end met the High Street footway with a bare 1 m wall (#10)."""
    region = _region()
    footway = Way(9, {"highway": "footway"}, [(10.0, 30.0), (40.0, 46.8)])
    surface = _Flat(10.0)
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM, footway], region, surface, [])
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


def test_a_ramp_foot_follows_the_ground_and_stands_over_the_paving():
    """At Uckfield the ground falls 0.68 m across the platform's west end: the ramp's foot follows it, so it meets
    the footway at the lip all along, and the platform stays RAMP_LIP_M above any paving drawn under it."""
    region = _region()

    class _Cross:  # 0.2 m per metre lower towards the track
        def sample(self, e, n):
            return 10.0 + 0.2 * (48.8 - np.asarray(n, dtype=float)) + 0 * np.asarray(e, dtype=float)
    ground = _Cross()
    footway = Way(9, {"highway": "footway"}, [(10.0, 46.8), (40.0, 46.8)])
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM, footway], region, ground, [])
    n = np.array([45.1, 46.8, 48.5])
    z = rail.platform_top([TRACK], ground, [], np.full(3, 40.0), n, ends)
    lip = meshes.LIFT_FOOTWAY_M + rail.RAMP_LIP_M
    assert z == pytest.approx(ground.sample(40.0, n) + lip)  # the foot is the lip above the ground all across
    paved = rail.paving([footway], shapely.box(30, 40, 60, 50))
    assert paved.contains(shapely.Point(41.0, 46.8))
    flat = rail.platform_top([TRACK], ground, [], np.array([40.5]), np.array([45.1]), ends, paved)
    assert flat[0] >= ground.sample(40.5, 45.1) + lip - 1e-9


def test_ramps_where_a_platform_ends_and_nowhere_else():
    """No ramp where the end is in a building, where the platform carries on past it, or over a drop; an end past
    the region's edge ramps on the ground there, so both sides of a seam draw the same ramp."""
    region = _region()
    surface = _Flat(10.0)
    station = Way(11, {"building": "train_station"}, [(110.0, 40.0), (130.0, 40.0), (130.0, 48.4), (110.0, 48.4), (110.0, 40.0)])
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM, station], region, surface, [], buildings=[station])
    assert [r.e for r in ends] == [40.0]  # the east end is inside the station building
    beyond = Way(14, {"railway": "platform"}, [(121.0, 46.8), (150.0, 46.8)])  # a gap of 1 m, then more platform
    area = Way(15, {"railway": "platform"}, [(119.0, 45.0), (140.0, 45.0), (140.0, 48.5), (119.0, 48.5), (119.0, 45.0)])
    for more in (beyond, area):
        ends = rail.ramps([PLATFORM, more], [TRACK], [TRACK, PLATFORM, more], region, surface, [])
        assert not {120.0, 121.0} & {r.e for r in ends}  # no cliff where the platform carries on

    class _Drop:  # the ground falls 3 m west of E 45: a river under the platform's end, the track on a bridge
        def sample(self, e, n):
            return 10.0 - 3.0 * (np.asarray(e, dtype=float) < 45.0)
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 0.0, 300.0, 10.0, 10.0, rail.BED_WIDTH_M / 2)
    ends = rail.ramps([PLATFORM], [TRACK], [TRACK, PLATFORM], region, _Drop(), [deck])
    assert [r.e for r in ends] == [120.0]

    east = Region(id="r2", name="r2", min_e=200, min_n=0, max_e=400, max_n=100, origin_e=300, origin_n=50,
                  mesh_spacing_m=2.0)
    across = Way(10, {"railway": "platform"}, [(150.0, 46.8), (204.0, 46.8)])  # ends 4 m past the seam
    seam = np.array([200.0, 200.0]), np.array([45.5, 48.0])
    z = [rail.platform_top([TRACK], surface, [], *seam, rail.ramps([across], [TRACK], [TRACK, across], r, surface, []))
         for r in (region, east)]
    assert z[0] == pytest.approx(z[1]) and z[0] == pytest.approx(10.05 + 4 / 8)


def test_a_railway_crossing_a_seam_at_a_slant_is_drawn_up_to_the_line_from_both_sides():
    """#39: the bed and rails of a line crossing a seam at 35 degrees end exactly on the edge from both sides, so
    nothing is missing or drawn twice at the seam, and the rail heads meet there end to end."""
    west = Region(id="w", name="w", min_e=0, min_n=0, max_e=200, max_n=200, origin_e=100, origin_n=100,
                  mesh_spacing_m=2.0)
    east = Region(id="e", name="e", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
                  mesh_spacing_m=2.0)
    t = np.tan(np.radians(35))
    slant = Way(12, {"railway": "rail"}, [(100.0, 100.0 - 100 * t), (300.0, 100.0 + 100 * t)])
    beds, heads, sleepers = [], [], []

    def inside(v, region):
        return ((v[:, 0] >= region.min_e - 1e-6) & (v[:, 0] <= region.max_e + 1e-6)
                & (v[:, 1] >= region.min_n - 1e-6) & (v[:, 1] <= region.max_n + 1e-6)).all()
    for region in (west, east):
        parts = {p.visual.material.name: p for p in rail.track_meshes([slant], region, _Flat(10.0), [])}
        bed, head = _bng(parts["M_track"], region), _bng(parts["M_rail_head"], region)
        for v in (bed, head, _bng(parts["M_rail"], region), _bng(parts["M_ballast"], region)):
            assert inside(v, region)
        on = np.isclose(bed[:, 0], 200.0)  # the bed's cut: v (along the whole way) sets the sleepers' phase
        sleepers.append(dict(zip(np.round(bed[on, 1], 4), parts["M_track"].visual.uv[on, 1])))
        tri = bed[parts["M_track"].faces][:, :, :2]
        beds.append(shapely.union_all([shapely.Polygon(t) for t in tri]))
        heads.append(head[np.isclose(head[:, 0], 200.0)][:, 1:])
    near = slant.line().buffer(rail.BED_WIDTH_M / 2, cap_style="flat").intersection(shapely.box(190, 0, 210, 200))
    joined = shapely.union_all(beds).intersection(shapely.box(190, 0, 210, 200))
    shared = set(sleepers[0]) & set(sleepers[1])
    assert len(shared) >= 2 and all(sleepers[0][k] == pytest.approx(sleepers[1][k], abs=1e-6) for k in shared)
    assert beds[0].intersection(beds[1]).area < 1e-6  # nothing drawn twice
    assert joined.symmetric_difference(near).area < 1e-4  # nothing missing either side of the seam
    for rail_side in (lambda n: n < 100.0, lambda n: n > 100.0):  # the track crosses E 200 at N 100
        ends = [h[rail_side(h[:, 0])] for h in heads]  # each rail head's cut on E 200, from each side
        assert all(len(x) for x in ends)
        (a0, a1), (b0, b1) = ((x[:, 0].min(), x[:, 0].max()) for x in ends)
        assert a0 == pytest.approx(b0, abs=1e-4) and a1 == pytest.approx(b1, abs=1e-4)  # the same cut, end to end
        assert a1 - a0 == pytest.approx(rail.RAIL_WIDTH_M / np.cos(np.radians(35)), abs=1e-4)
        assert np.allclose(np.concatenate([x[:, 1] for x in ends]), 10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)
    cuts = []  # on falling ground the shoulders reach metres out, across the seam at a slant: both draw the same
    for region in (west, east):
        parts = {p.visual.material.name: p for p in rail.track_meshes([slant], region, _SideSlope(0.3), [])}
        v = _bng(parts["M_ballast"], region)
        cuts.append(sorted(map(tuple, np.round(v[np.isclose(v[:, 0], 200.0)][:, 1:], 4))))
    assert len(cuts[0]) > 4 and sorted(set(cuts[0])) == sorted(set(cuts[1]))
    # A bridge over the seam: its bed, slab and underside stop on the edge from both sides too, at deck level.
    span = Way(12, {"railway": "rail", "bridge": "yes"}, slant.coords)
    deck = bridges.Deck(1, frozenset({12}), span.line(), 0.0, span.line().length, 14.0, 14.0, rail.BED_WIDTH_M / 2)
    for region in (west, east):
        parts = {p.visual.material.name: p for p in rail.track_meshes([span], region, _Flat(10.0), [deck])}
        for p in parts.values():
            assert inside(_bng(p, region), region)
        assert np.allclose(_bng(parts["M_track"], region)[:, 2], 14.0 + rail.BED_LIFT_M)
        assert (parts["M_render"].face_normals[:, 1] < -0.99).any()  # closed underneath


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
    for lo, hi, tolerance in WELL_SEEN:
        k = (e > lo) & (e < hi)
        d = z[k] - np.asarray(dsm.sample(e[k], n[k]))
        order = np.argsort(d)
        median = d[order][np.searchsorted(np.cumsum(w[k][order]), w[k].sum() / 2)]
        assert abs(median) < tolerance, f"platform top {median:+.2f} m off the LIDAR at E {lo}-{hi}"
    # The High Street footway (w413710547) reaches the west end: the access ramp starts just above its paving.
    from vuckfield.meshes import TerrainSurface
    region = Region.load("town-centre")
    ground = TerrainSurface(region, Terrain.from_geotiff(sources.fetch_dtm(region)))
    near = np.hypot(e - 547288.79, n - 120900.0) < 0.5
    paving = ground.sample(e[near], n[near]) + meshes.LIFT_FOOTWAY_M
    above = z[near] - paving  # (the ramp rises 1:12 from there, so further in it stands higher)
    assert near.any() and above.min() >= rail.RAMP_LIP_M - 0.01 and above.min() < rail.RAMP_LIP_M + 0.04
    vp = next(x for x in json.loads((ROOT / "regions" / "town-centre.json").read_text())["viewpoints"] if x["id"] == "station")
    eye, look = np.array(vp["from"], float), np.array(vp["look_at"], float)
    to = np.column_stack([e, n]) - eye
    dist = np.linalg.norm(to, axis=1)
    cos = to @ ((look - eye) / np.linalg.norm(look - eye)) / np.maximum(dist, 1e-9)
    assert ((dist < 60) & (cos > np.cos(np.radians(35)))).sum() > 10, "no platform within the station view"


# Uckfield's platform from the High Street end (its access ramp included) over the River Uck, within 0.15 m; east of
# E 547430 it sits 0.16 m higher than the DSM shows (#35, 0.19 m before #64 took the hump out from under it), held
# there; east of E 547500 (+0.33 m) it is not held.
WELL_SEEN = [(547288, 547320, 0.15), (547320, 547345, 0.15), (547345, 547430, 0.15), (547430, 547500, 0.25)]


class _SideSlope:
    """Ground rising 0.4 m per metre north across the track (n = 50): a cutting side the 2 m grid smears into the bed."""

    def __init__(self, rise: float = 0.4):
        self.rise = rise

    def sample(self, e, n):
        return 10.0 + self.rise * (np.asarray(n, dtype=float) - 50.0) + 0 * np.asarray(e, dtype=float)


def _heads_across(heads):
    """(e, z north rail, z south rail) at the head vertices' common eastings (the track runs east along n = 50)."""
    north, south = heads[heads[:, 1] > 50], heads[heads[:, 1] < 50]
    zn = {round(e, 3): z for e, z in zip(north[:, 0], north[:, 2])}
    zs = {round(e, 3): z for e, z in zip(south[:, 0], south[:, 2])}
    common = sorted(set(zn) & set(zs))
    return np.array(common), np.array([zn[k] for k in common]), np.array([zs[k] for k in common])


class _Crown:
    """Ground 0.3 m higher on the track's centre (n = 50) than under its rails: a ballast crown in the DTM."""

    def sample(self, e, n):
        return 10.3 - 0.4 * np.abs(np.asarray(n, dtype=float) - 50.0) + 0 * np.asarray(e, dtype=float)


def _faces(mesh, region):
    """A mesh's triangles in BNG (t, 3, 3) and their unit normals, z up."""
    v = _bng(mesh, region)[mesh.faces]
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    return v, n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


@pytest.mark.parametrize("ground", [_SideSlope(), _Crown()], ids=["side-slope", "crown"])
def test_the_track_is_level_across_its_rails_and_the_ground_never_shows_through_the_bed(ground):
    """#49: each rail was draped where it lay, so on a side slope one stood 0.6 m over the other; then both stood at
    the ground under the higher rail (D53), and the ground between them showed through the bed by up to 9 cm. Both
    now stand at the highest ground across the track out to their outer edges; the bed is level across there, and
    beyond the rails follows the ground up where it is higher, so the ground shows through it nowhere."""
    region = _region()
    parts, _, _ = rail.build([TRACK], region, ground, _Flat(0.0))
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    e, zn, zs = _heads_across(by["M_rail_head"])
    assert len(e) > 50 and np.abs(zn - zs).max() < 1e-6
    off = np.linspace(-rail.LEVEL_HALF_M, rail.LEVEL_HALF_M, 1001)
    level = ground.sample(np.zeros_like(off), 50 + off).max()
    assert zn == pytest.approx(level + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M, abs=1e-6)
    bed = by["M_track"]
    between = np.abs(bed[:, 1] - 50) <= rail.LEVEL_HALF_M + 1e-6
    assert bed[between, 2] == pytest.approx(level + rail.BED_LIFT_M, abs=1e-6)  # level across the rails
    assert (bed[:, 2] >= ground.sample(bed[:, 0], bed[:, 1]) + rail.BED_LIFT_M - 1e-6).all()  # and over the ground


class _Humps:
    """Ground with a 0.15 m hump 1.2 m long every 7 m along the track: a platform's edge the 2 m grid smears into it."""

    def sample(self, e, n):
        x = np.mod(np.asarray(e, dtype=float), 7.0) - 3.5
        return 10.0 + 0.15 * np.maximum(0.0, 1 - np.abs(x) / 0.6) + 0 * np.asarray(n, dtype=float)


@pytest.mark.parametrize("ground", [_SideSlope(), _Crown(), _Humps()], ids=["side-slope", "crown", "humps"])
def test_the_bed_stays_level_under_the_rails_between_its_vertices(ground):
    """Review of D56: the bed's vertices were level across the rails, but a triangle from a shoulder the ground lifts
    to a vertex inside drew ballast up over a rail between them (8 cm over a head by Uckfield's platform), and the
    level's short humps put the rails' close vertices up to 7 cm off the bed's sparse ones. Sampled under every head
    vertex and the middle of every head triangle, the bed is RAIL_HEIGHT_M under the head."""
    region = _region()
    parts, _, _ = rail.build([TRACK], region, ground, _Flat(0.0))
    by = {p.visual.material.name: p for p in parts}
    head, bed = by["M_rail_head"], by["M_track"]
    pts = np.vstack([_bng(head, region), _bng(head, region)[head.faces].mean(axis=1)])
    pts = pts[(pts[:, 0] > 1) & (pts[:, 0] < 199)]
    under = _height_at(_bng(bed, region), bed.faces, pts[:, :2])
    chords = 0.02 if isinstance(ground, _Humps) else 1e-6  # the bed's sparse vertices take chords of a bent level
    assert pts[:, 2] - under == pytest.approx(rail.RAIL_HEIGHT_M, abs=chords)
    v = _bng(bed, region)
    assert (v[:, 2] >= ground.sample(v[:, 0], v[:, 1]) + rail.BED_LIFT_M - 1e-9).all()  # never under the ground


def test_off_a_deck_the_bed_has_ballast_shoulders_down_into_the_ground_not_walls():
    """#49: a level bed over ground falling away across it stood on vertical ballast walls up to 1.14 m tall. Its
    sides now slope down at SHOULDER_SLOPE from the bed's edge to under the ground, or where the ground falls away
    too fast for that, more steeply from SHOULDER_MAX_M out."""
    region, ground = _region(), _SideSlope(0.2)
    parts, _, covered = rail.build([TRACK], region, ground, _Flat(0.0))
    by = {p.visual.material.name: p for p in parts}
    bed = _bng(by["M_track"], region)
    v, n = _faces(by["M_ballast"], region)
    south = v[:, :, 1].max(axis=1) < 50 - rail.BED_WIDTH_M / 2 + 1e-6
    assert south.sum() > 50
    assert np.abs(n[south, 2]).min() > 0.5  # no wall: every face slopes
    rise = n[south, 2] / np.hypot(n[south, 0], n[south, 1])
    assert rise == pytest.approx(1 / rail.SHOULDER_SLOPE, rel=1e-6)  # 1:1.5 down from the edge
    assert (n[south, 1] < 0).all() and (n[south, 2] > 0).all()  # facing out and up
    edge = bed[np.abs(bed[:, 1] - (50 - rail.BED_WIDTH_M / 2)) < 1e-6, 2]
    tops = v[south][v[south][:, :, 1] > 50 - rail.BED_WIDTH_M / 2 - 1e-6][:, 2]
    assert tops == pytest.approx(edge.max(), abs=1e-6)  # it meets the bed's edge
    foot = v[south].reshape(-1, 3)
    foot = foot[np.argmin(foot[:, 1])]
    assert foot[2] <= ground.sample(foot[0], foot[1]) - rail.FOOT_M + 1e-6  # and runs under the ground
    assert covered.contains(shapely.Point(100, foot[1] + 0.1))  # trees keep off it
    parts, _, _ = rail.build([TRACK], region, _SideSlope(0.45), _Flat(0.0))  # falling away faster than 1:3
    v, n = _faces({p.visual.material.name: p for p in parts}["M_ballast"], region)
    south = v[:, :, 1].max(axis=1) < 50 - rail.BED_WIDTH_M / 2 + 1e-6
    rise = n[south, 2] / np.hypot(n[south, 0], n[south, 1])
    assert (rise < 1 / rail.SHOULDER_SLOPE).all() and v[south][:, :, 1].min() == pytest.approx(
        50 - rail.BED_WIDTH_M / 2 - rail.SHOULDER_MAX_M)
    v, n = _faces(by["M_ballast"], region)  # the high side: a sliver into the bank, under the ground
    north = v[:, :, 1].min(axis=1) > 50 + rail.BED_WIDTH_M / 2 - 1e-6
    assert north.any() and v[north][:, :, 1].max() < 50 + rail.BED_WIDTH_M / 2 + 0.5


def test_two_ways_joined_end_to_end_draw_no_wall_between_them():
    """A line's end has a wall into the ground (a terminus), but not where another way carries the track on: that
    wall was inside the bed, and at a deck's end it stood 1.3 m tall in the open under the slab (hempstead)."""
    region, ground = _region(), _SideSlope(0.2)
    a = Way(1, {"railway": "rail"}, [(-50.0, 50.0), (100.0, 50.0)])
    b = Way(3, {"railway": "rail"}, [(100.0, 50.0), (250.0, 50.0)])
    parts = rail.track_meshes([a, b], region, ground, [])
    v, n = _faces({p.visual.material.name: p for p in parts}["M_ballast"], region)
    assert not ((np.abs(n[:, 2]) < 0.2) & (np.abs(v[:, :, 0] - 100) < 1e-6).all(axis=1)).any()
    parts = rail.track_meshes([Way(1, {"railway": "rail"}, [(-50.0, 50.0), (100.0, 50.0)])], region, ground, [])
    v, n = _faces({p.visual.material.name: p for p in parts}["M_ballast"], region)
    assert ((np.abs(n[:, 2]) < 0.2) & (np.abs(v[:, :, 0] - 100) < 1e-6).all(axis=1)).any()  # the buffer stop's
    # Each way's level is smoothed along the track, across the joint: the two meet at one level (they stepped 0.16 m
    # where hempstead's bridge way met the next, each smoothing only its own ground).
    a = Way(1, {"railway": "rail"}, [(-50.0, 50.0), (100.3, 50.0)])
    b = Way(3, {"railway": "rail"}, [(100.3, 50.0), (250.0, 50.0)])
    parts = rail.track_meshes([a, b], region, _Humps(), [])
    heads = {p.visual.material.name: _bng(p, region) for p in parts}["M_rail_head"]
    at = np.abs(heads[:, 0] - 100.3) < 1e-6
    assert at.sum() >= 4 and np.ptp(heads[at, 2]) < 1e-3


def test_a_bed_spans_only_where_it_lies_on_a_deck():
    """#49: a way with a bridge on any part of it drew a slab along all of it, whose foot stopped 0.8 m under the top,
    so off the deck the bed's low edge hung 0.05-0.34 m over the grass. The slab and its underside now stop where
    the deck does, and the bed's sides beyond reach into the ground."""
    region = _region()
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 100.0, 200.0, 14.0, 14.0, rail.BED_WIDTH_M / 2)  # E 50-150
    parts = rail.track_meshes([TRACK], region, _Flat(10.0), [deck])
    by = {p.visual.material.name: p for p in parts}
    bed = _bng(by["M_track"], region)
    on = (bed[:, 0] > 50 + 1e-6) & (bed[:, 0] < 150 - 1e-6)
    assert bed[on, 2] == pytest.approx(14.0 + rail.BED_LIFT_M) and (bed[~on, 2] < 11).any()
    v, n = _faces(by["M_ballast"], region)
    under = n[:, 2] < -0.99
    assert under.any() and (v[under][:, :, 0] >= 50 - 1e-6).all() and (v[under][:, :, 0] <= 150 + 1e-6).all()
    off = (v[:, :, 0].max(axis=1) < 50 - 1e-6) | (v[:, :, 0].min(axis=1) > 150 + 1e-6)
    assert off.any() and (v[off][:, :, 2].min(axis=1) <= 10.0 - rail.FOOT_M + 1e-6).all()  # nothing hangs
    v, n = _faces(by["M_render"], region)  # the shoulders end against the slab closed by concrete wing walls
    for x, out in ((50.0, 1.0), (150.0, -1.0)):
        end = (np.abs(v[:, :, 0] - x) < 1e-6).all(axis=1) & (n[:, 0] * out > 0.99)
        assert end.sum() == 2 and v[end][:, :, 2].min() == pytest.approx(10.0 - rail.FOOT_M)


def test_at_a_level_crossing_the_road_lies_over_the_bed_and_the_rails_are_flush_with_it():
    """#51: the rail heads stood 0.15 m proud of the road at the Hempstead Lane crossing; then they dropped to it
    within one 2 m step at the road's edge, and a slanting road took one rail before the other. Where a carriageway
    crosses on the ground, the bed lies 1 cm under it and the heads stand RAIL_FLUSH_M over it, both rails together,
    sinking to it along a straight ramp of CROSSING_RAMP_M either side; elsewhere nothing moves."""
    region = _region()
    lane = Way(9, {"highway": "unclassified"}, [(100.0, 0.0), (100.0, 100.0)])
    parts, _, _ = rail.build([TRACK, lane], region, _Flat(10.0), _Flat(10.0))
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    heads, bed = by["M_rail_head"], by["M_track"]
    half = meshes.road_width(lane) / 2
    road = 10.0 + meshes.LIFT_ROAD_M
    on = np.abs(heads[:, 0] - 100) < half - 0.01
    assert on.sum() >= 4 and heads[on, 2] == pytest.approx(road + rail.RAIL_FLUSH_M)
    far = np.abs(heads[:, 0] - 100) > half + rail.CROSSING_RAMP_M + rail.CHAIN_STEP_M
    assert heads[far, 2] == pytest.approx(10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)
    e, zn, zs = _heads_across(heads)
    assert np.abs(zn - zs).max() < 1e-9
    steep = np.abs(np.diff(zn) / np.maximum(np.diff(e), 1e-9)).max()
    assert steep <= rail.RAIL_SINK_M / (rail.CROSSING_RAMP_M - rail.CHAIN_STEP_M) + 1e-6  # a ramp, not a step
    under = np.abs(bed[:, 0] - 100) < half - 0.01
    assert under.any() and (bed[under, 2] <= road - 0.01 + 1e-9).all()
    assert rail.level_crossings([Way(10, {"highway": "unclassified", "bridge": "yes"}, lane.coords)], [TRACK]) is None
    slant = Way(9, {"highway": "unclassified"}, [(50.0, 0.0), (150.0, 100.0)])  # 45 degrees: both rails together
    parts, _, _ = rail.build([TRACK, slant], region, _Flat(10.0), _Flat(10.0))
    heads = {p.visual.material.name: _bng(p, region) for p in parts}["M_rail_head"]
    e, zn, zs = _heads_across(heads)
    assert np.abs(zn - zs).max() < 1e-9 and zn.min() == pytest.approx(road + rail.RAIL_FLUSH_M)
    for fall in (0.02, 0.05):  # a road falling across the track: each rail flush where it lies, twisted at most
        ground = _SideSlope(fall)  # MAX_TWIST_M (3 cm here, 7.5 cm at 5 cm per metre: the low rail stands proud)
        parts, _, _ = rail.build([TRACK, lane], region, ground, _Flat(10.0))
        heads = {p.visual.material.name: _bng(p, region) for p in parts}["M_rail_head"]
        on = np.abs(heads[:, 0] - 100) < half - 0.01
        over = heads[on, 2] - (ground.sample(heads[on, 0], heads[on, 1]) + meshes.LIFT_ROAD_M + rail.RAIL_FLUSH_M)
        proud = max(fall * 2 * rail.RAIL_OFFSET_M - rail.MAX_TWIST_M, 0.0)
        half_head = fall * rail.RAIL_WIDTH_M / 2 + 1e-6  # across a 7 cm head
        assert over.min() >= -half_head and over.max() <= proud + half_head
        e, zn, zs = _heads_across(heads)
        far = np.abs(e - 100) > half + rail.CROSSING_RAMP_M + rail.CHAIN_STEP_M
        assert np.abs(zn - zs)[far].max() < 1e-9 and np.abs(zn - zs).max() <= rail.MAX_TWIST_M + 1e-6
    bed = {p.visual.material.name: p for p in parts}["M_track"]
    off = np.abs(heads[:, 0] - 100) > half + 0.5  # off the road, the low rail still shows over the level bed
    under = _height_at(_bng(bed, region), bed.faces, heads[off, :2])
    assert (heads[off, 2] - under >= rail.RAIL_SHOW_M - 1e-6).all()


def _height_at(v, faces, pts):
    """The highest of a mesh's triangles (BNG vertices v) over each point (e, n); NaN where none is."""
    t = v[faces]
    keep = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
                  - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) > 1e-12  # not edge-on from above
    t = t[keep]
    tree = shapely.STRtree(shapely.polygons(np.concatenate([t[:, :, :2], t[:, :1, :2]], axis=1)))
    pi, ti = tree.query(shapely.points(pts), predicate="dwithin", distance=1e-9)
    a, b, c, p = t[ti, 0], t[ti, 1], t[ti, 2], pts[pi]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    l1 = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1])) / d
    l2 = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1]) - (p[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
    l0 = 1 - l1 - l2
    z = l0 * a[:, 2] + l1 * b[:, 2] + l2 * c[:, 2]
    out = np.full(len(pts), -np.inf)
    np.maximum.at(out, pi, z)
    return np.where(np.isfinite(out), out, np.nan)


RAILED = [r for r in json.loads((ROOT / "world.json").read_text())["regions"]]


@pytest.mark.parametrize("region_id", RAILED)
def test_every_track_is_level_across(region_id):
    """#49: across hempstead the two rail heads differed by up to 0.59 m (median 0.085 m). Now every head vertex is
    within 0.05 m of the other rail's head across the track, at a level crossing too (MAX_TWIST_M); and the bed under
    every head, sampled at its vertices and the middle of its triangles, stands RAIL_HEIGHT_M under it (the review
    of D56 found ballast up to 8 cm over a head between the bed's vertices), less a crossing's sink near one."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    if "rail" not in m["files"]:
        return
    o = m["coordinates"]["origin_bng"]
    scene = trimesh.load(regions.path(region_id) / m["files"]["rail"]["file"], force="scene")
    heads = [g for g in scene.geometry.values() if g.visual.material.name == "M_rail_head"]
    v = np.vstack([g.vertices for g in heads])
    p = np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]])
    from scipy.spatial import cKDTree
    assert len(p)
    roads = trimesh.load(regions.path(region_id) / m["files"]["roads"]["file"], force="scene")
    tarmac = np.vstack([g.vertices for g in roads.geometry.values() if g.visual.material.name == "M_tarmac"])
    tree = cKDTree(p[:, :2])
    gauge = 2 * rail.RAIL_OFFSET_M
    pairs = tree.query_ball_point(p[:, :2], gauge + rail.RAIL_WIDTH_M + 0.05)
    worst = 0.0
    for i, js in enumerate(pairs):
        js = [j for j in js if gauge - rail.RAIL_WIDTH_M - 0.05 <= np.hypot(*(p[j, :2] - p[i, :2])) and
              abs(np.dot(p[j, :2] - p[i, :2], p[j, :2] - p[i, :2]) ** 0.5 - gauge) < rail.RAIL_WIDTH_M + 0.05]
        if js:
            worst = max(worst, float(np.min(np.abs(p[js, 2] - p[i, 2]))))
    assert worst < 0.05, f"rail heads differ by {worst:.3f} m across the track"
    region = Region.load(region_id)
    sample, bed = [], []
    for g in scene.geometry.values():
        name = g.visual.material.name
        if name == "M_rail_head":
            v = _bng(g, region)
            sample += [v, v[g.faces].mean(axis=1)]
        elif name == "M_track":
            bed.append((_bng(g, region), g.faces))
    pts = np.vstack(sample)
    under = _height_at(np.vstack([v for v, _ in bed]),
                       np.vstack([f + k for (_, f), k in zip(bed, np.cumsum([0] + [len(v) for v, _ in bed[:-1]]))]),
                       pts[:, :2])
    over = pts[:, 2] - under
    ok = ~np.isnan(over)
    assert ok.sum() > len(pts) / 2 and over[ok].min() >= rail.RAIL_SHOW_M / 4  # (in a road: 1 cm each side of it)
    near, _ = cKDTree(np.column_stack([tarmac[:, 0] + o["e"], -tarmac[:, 2] + o["n"]])).query(pts[:, :2])
    far = ok & (near > rail.CROSSING_RAMP_M + 3.0)
    assert np.abs(over[far] - rail.RAIL_HEIGHT_M).max() < 0.025  # (the bed takes chords of the bent level)


def _drawn_ground(region_id: str):
    """The region's drawn terrain surface, read back from its terrain.glb (the grid's vertices come first, row-major
    south -> north, then any apron's)."""
    region = Region.load(region_id)
    m = regions.manifest(region_id)
    tv = trimesh.load(regions.path(region_id) / m["files"]["terrain"]["file"], force="mesh").vertices
    s = region.mesh_spacing_m
    cols, rows = round((region.max_e - region.min_e) / s) + 1, round((region.max_n - region.min_n) / s) + 1
    tv = tv[:rows * cols]
    surface = meshes.TerrainSurface.__new__(meshes.TerrainSurface)
    surface.spacing = s
    surface.es = np.arange(cols) * s + region.min_e
    surface.ns = np.arange(rows) * s + region.min_n
    surface.Z = tv[:, 1].reshape(rows, cols)
    return region, surface


@pytest.mark.parametrize("region_id", RAILED)
def test_every_bed_lies_over_the_ground_on_shoulders_that_reach_into_it(region_id):
    """#49 on the built regions: the ground showed through the bed over 200 m^2 of hempstead (up to 0.35 m on the
    shoulders), ballast walls stood up to 1.14 m tall, and off a deck the bed of a way with a bridge on it hung up to
    0.34 m over the grass. Now no bed vertex lies under the ground plus BED_LIFT_M, no ballast wall into the ground
    stands more than 0.5 m over it, and every shoulder's foot is in the ground."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    if "rail" not in m["files"]:
        return
    region, ground = _drawn_ground(region_id)
    scene = trimesh.load(regions.path(region_id) / m["files"]["rail"]["file"], force="scene")
    by = {}
    for g in scene.geometry.values():
        by.setdefault(g.visual.material.name, []).append(g)
    bed = np.vstack([_bng(g, region) for g in by["M_track"]])
    assert (bed[:, 2] >= ground.sample(bed[:, 0], bed[:, 1]) + rail.BED_LIFT_M - 1e-3).all()
    for g in by["M_ballast"]:
        v, n = _faces(g, region)
        z = ground.sample(v[:, :, 0], v[:, :, 1])
        wall = v[np.abs(n[:, 2]) < 0.2].reshape(-1, 3)  # a wall's foot into the ground, not a slab's over a drop
        under = ground.sample(wall[:, 0], wall[:, 1])
        foot = np.abs(wall[:, 2] - (under - rail.FOOT_M)) < 1e-3
        key = [tuple(k) for k in np.round(wall[:, :2], 5)]
        top = {}
        for k, h in zip(key, wall[:, 2] - under):
            top[k] = max(top.get(k, -np.inf), h)
        assert max((top[k] for k, f in zip(key, foot) if f), default=0.0) < 0.5
        edge = ((np.abs(v[:, :, 0] - region.min_e) < 1e-4) | (np.abs(v[:, :, 0] - region.max_e) < 1e-4)
                | (np.abs(v[:, :, 1] - region.min_n) < 1e-4) | (np.abs(v[:, :, 1] - region.max_n) < 1e-4)).any(axis=1)
        shoulder = (n[:, 2] > 0.2) & (n[:, 2] < 0.95) & ~edge  # (cut on a seam, the neighbour draws its foot)
        assert (v[shoulder][:, :, 2] - z[shoulder]).min(axis=1).max(initial=-1.0) <= 1e-3


def _seams_with_rail():
    """(west or south region, the other, axis, value): pairs of built regions with rail that share an edge."""
    out = []
    for a in RAILED:
        for b in RAILED:
            if a >= b:
                continue
            ra, rb = Region.load(a), Region.load(b)
            for axis, (lo_a, hi_a, lo_b, hi_b), across in (
                    (0, (ra.min_e, ra.max_e, rb.min_e, rb.max_e), (ra.min_n, ra.max_n, rb.min_n, rb.max_n)),
                    (1, (ra.min_n, ra.max_n, rb.min_n, rb.max_n), (ra.min_e, ra.max_e, rb.min_e, rb.max_e))):
                if min(across[1], across[3]) <= max(across[0], across[2]):
                    continue
                if hi_a == lo_b:
                    out.append((a, b, axis, hi_a))
                elif hi_b == lo_a:
                    out.append((b, a, axis, hi_b))
    return out


@pytest.mark.parametrize("seam", _seams_with_rail(), ids=lambda s: f"{s[0]}|{s[1]}")
def test_a_track_meets_itself_across_every_seam(seam):
    """#49: the ballast shoulders reach metres out from the bed, across a seam where a line crosses it at a slant;
    each side draws the part on its side of the same shoulders, so every rail mesh's vertices on the seam match."""
    a, b, axis, value = seam
    if not (regions.built(a) and regions.built(b)):
        pytest.skip("not built")
    cut = {}
    for rid in (a, b):
        m = regions.manifest(rid)
        if "rail" not in m["files"]:
            return
        region = Region.load(rid)
        scene = trimesh.load(regions.path(rid) / m["files"]["rail"]["file"], force="scene")
        for g in scene.geometry.values():
            v = _bng(g, region)
            on = np.abs(v[:, axis] - value) < 1e-4
            cut.setdefault(g.visual.material.name, {}).setdefault(rid, []).append(v[on][:, [1 - axis, 2]])
    from scipy.spatial import cKDTree
    for material, sides in cut.items():
        mine, theirs = (np.vstack(sides.get(r, [np.zeros((0, 2))])) for r in (a, b))
        for x, y in ((mine, theirs), (theirs, mine)):
            if len(x):
                assert len(y), f"{material}: drawn up to the seam on one side only"
                d, _ = cKDTree(y).query(x)
                assert d.max() < 2e-3, f"{material}: {(d >= 2e-3).sum()} vertices on the seam drawn by one side only"


def _beyond(region, ground):
    """The region's ground carried 20 m past its edge, as build.py shapes it (meshes.GroundBeyond)."""
    return meshes.GroundBeyond(region, meshes.TerrainSurface(region, ground), ground, reach=20.0)


def test_at_a_level_crossing_the_road_is_raised_to_lie_level_across_the_track():
    """#51 (owner, 2026-12-08): Hempstead Lane fell 7 cm across the track, so with the rails twisted at most
    MAX_TWIST_M its lower rail stood 3-5 cm proud of the road. `shape_ground` raises every corner of the terrain
    triangles that hold the road within LEVEL_HALF_M of the track's centre to the highest road across that width,
    and the ground round them by a raise that runs out over CROSSING_TAPER_M: both rails flush with the road, nothing
    lowered, nothing raised far from the crossing or where spared."""
    region = _region()
    lane = Way(9, {"highway": "unclassified"}, [(100.0, 0.0), (100.0, 100.0)])
    ground = _SideSlope(0.05)  # the road rises 5 cm per metre across the track (north): 7.5 cm between the rails
    beyond = _beyond(region, ground)
    Z0 = beyond.grid.Z.copy()
    Z = rail.shape_ground([TRACK, lane], region, beyond, Z0, _Flat(10.0))
    assert (Z >= Z0 - 1e-12).all() and (Z > Z0 + 0.05).any()  # only raised
    half = meshes.road_width(lane) / 2
    strip = shapely.box(100 - half, 50 - rail.LEVEL_HALF_M, 100 + half, 50 + rail.LEVEL_HALF_M)
    E, N = np.meshgrid(beyond.grid.es, beyond.grid.ns)
    far = shapely.distance(strip, shapely.points(E, N)) > 2 * np.sqrt(2) * 2.0 + rail.CROSSING_TAPER_M + 1e-6
    assert (Z[far] == Z0[far]).all()
    surface, b2 = meshes.regraded(region, beyond, Z)
    # across the track's width the road is nowhere under its highest point there, between the vertices too (the
    # corners on the high side keep their ground: the rails twist by less than MAX_TWIST_M)
    e, n = np.meshgrid(np.linspace(100 - half + 0.05, 100 + half - 0.05, 9), np.linspace(49.05, 50.95, 9))
    road = b2.sample(e.ravel(), n.ravel())
    assert (road >= ground.sample(e.ravel(), 50 + rail.LEVEL_HALF_M) - 1e-9).all()
    across = b2.sample(e[0], np.full(9, 50 + rail.RAIL_OFFSET_M)) - b2.sample(e[0], np.full(9, 50 - rail.RAIL_OFFSET_M))
    assert np.abs(across).max() < rail.MAX_TWIST_M
    parts, _, _ = rail.build([TRACK, lane], region, surface, _Flat(10.0), b2)
    heads = {p.visual.material.name: _bng(p, region) for p in parts}["M_rail_head"]
    on = np.abs(heads[:, 0] - 100) < half - 0.01
    over = heads[on, 2] - (b2.sample(heads[on, 0], heads[on, 1]) + meshes.LIFT_ROAD_M)
    # both rails, edge to edge (across a 7 cm head the road on the high side still climbs a little)
    assert on.sum() >= 4 and over == pytest.approx(rail.RAIL_FLUSH_M, abs=0.05 * rail.RAIL_WIDTH_M / 2 + 1e-6)
    # a vertex spared (under a building, by water) is not raised
    spare = shapely.contains_xy(strip.buffer(3.0), E, N)
    assert (rail.shape_ground([TRACK, lane], region, beyond, Z0, _Flat(10.0), spare)[spare] == Z0[spare]).all()


def test_by_a_platform_the_ground_goes_down_to_the_tracks_own():
    """#64 (owner, 2026-12-08): the 2 m grid smeared Uckfield's platform edge into the track, so the rails rode a
    0.5 m hump at E 547504 (the track's level is the highest ground across it) and the platform's top with them.
    `shape_ground` lowers the ground under the platform and between it and the track to the track's own ground (the
    DTM along its centreline), within reach of the track's level; no other vertex moves, and nothing rises."""
    region = _region()
    beyond = _beyond(region, _SideSlope(0.0))  # level at 10 m (not _Flat: its `h` reads as a raster)
    Z0 = beyond.grid.Z.copy()
    E, N = np.meshgrid(beyond.grid.es, beyond.grid.ns)
    # the smear: the grid holds the platform's top (1 m up) under it (N 45.05-48.55) and on into the track
    smear = (E > 60) & (E < 100) & (N < 49.5) & (N > 45.0)
    Z0[smear] += 1.0
    Z = rail.shape_ground([TRACK, PLATFORM], region, beyond, Z0, _Flat(10.0))
    assert (Z <= Z0 + 1e-12).all()
    assert (Z[~smear] == Z0[~smear]).all()
    # down to the track's own ground (N 48), except where a vertex's triangles also hold open ground past the
    # platform's back edge (N 46, whose triangles reach N 44): lowered, it dug a ditch behind the platform
    assert Z[smear & (N == 48)] == pytest.approx(10.0)
    assert (Z[smear & (N == 46)] == Z0[smear & (N == 46)]).all()
    surface, b2 = meshes.regraded(region, beyond, Z)
    level = rail.TrackLevel(TRACK.line(), b2)
    e = np.arange(40.0, 120.0, 0.5)
    assert np.abs(level.level(e, np.full(len(e), 50.0)) - 10.0).max() < 1e-9  # no hump
    before = rail.TrackLevel(TRACK.line(), meshes.regraded(region, beyond, Z0)[1])
    assert before.level(e, np.full(len(e), 50.0)).max() > 10.4  # there was one
    # a footway reaching the platform's end keeps its ground; so does anything spared
    path = Way(5, {"highway": "footway"}, [(80.0, 0.0), (80.0, 46.0)])
    kept = rail.shape_ground([TRACK, PLATFORM, path], region, beyond, Z0, _Flat(10.0))
    held = streets.spared(beyond.grid, rail.paving([path], rail.platform_outline([PLATFORM], [TRACK], region)))
    assert (held & smear).any() and (kept[held] == Z0[held]).all()
