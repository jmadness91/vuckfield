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
# E 547430 it sits 0.19 m higher than the DSM shows (#35), held there.
WELL_SEEN = [(547288, 547320, 0.15), (547320, 547345, 0.15), (547345, 547430, 0.15), (547430, 547500, 0.25)]


class _SideSlope:
    """Ground rising 0.4 m per metre north across the track (n = 50): a cutting side the 2 m grid smears into the bed."""

    def sample(self, e, n):
        return 10.0 + 0.4 * (np.asarray(n, dtype=float) - 50.0) + 0 * np.asarray(e, dtype=float)


def _heads_across(heads):
    """(e, z north rail, z south rail) at the head vertices' common eastings (the track runs east along n = 50)."""
    north, south = heads[heads[:, 1] > 50], heads[heads[:, 1] < 50]
    zn = {round(e, 3): z for e, z in zip(north[:, 0], north[:, 2])}
    zs = {round(e, 3): z for e, z in zip(south[:, 0], south[:, 2])}
    common = sorted(set(zn) & set(zs))
    return np.array(common), np.array([zn[k] for k in common]), np.array([zs[k] for k in common])


def test_the_track_is_level_across_at_the_higher_rail_with_ballast_down_to_the_ground():
    """#49: each rail was draped where it lay, so on a side slope one stood 0.6 m over the other. Both now stand at
    the ground under the higher rail; the bed is level across at that height, the ground shows nowhere between the
    rails, and the bed's low side has its ballast down into the ground."""
    region, ground = _region(), _SideSlope()
    parts, _, _ = rail.build([TRACK], region, ground, _Flat(0.0))
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    e, zn, zs = _heads_across(by["M_rail_head"])
    assert len(e) > 50 and np.abs(zn - zs).max() < 1e-6
    high = ground.sample(0, 50 + rail.RAIL_OFFSET_M)
    assert zn == pytest.approx(high + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M, abs=0.02)  # 2 cm: a head is 7 cm wide
    bed = by["M_track"]
    assert np.ptp(bed[:, 2]) < 1e-6  # level across and along
    between = np.abs(bed[:, 1] - 50) <= rail.RAIL_OFFSET_M
    assert (bed[between, 2] >= ground.sample(bed[between, 0], bed[between, 1])).all()
    low = by["M_ballast"]
    south = low[low[:, 1] < 50 - rail.BED_WIDTH_M / 2 + 1e-6]
    assert south[:, 2].min() <= ground.sample(0, 50 - rail.BED_WIDTH_M / 2) - rail.FOOT_M + 1e-6


def test_at_a_level_crossing_the_road_lies_over_the_bed_and_the_rails_are_flush_with_it():
    """#51: the rail heads stood 0.15 m proud of the road at the Hempstead Lane crossing. Where a carriageway crosses
    on the ground, the heads stand RAIL_FLUSH_M over its surface and the bed 1 cm under it; elsewhere nothing moves."""
    region = _region()
    lane = Way(9, {"highway": "unclassified"}, [(100.0, 0.0), (100.0, 100.0)])
    parts, _, _ = rail.build([TRACK, lane], region, _Flat(10.0), _Flat(10.0))
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    heads, bed = by["M_rail_head"], by["M_track"]
    half = meshes.road_width(lane) / 2
    road = 10.0 + meshes.LIFT_ROAD_M
    on = np.abs(heads[:, 0] - 100) < half - 0.01
    assert on.sum() >= 4 and heads[on, 2] == pytest.approx(road + rail.RAIL_FLUSH_M)
    far = np.abs(heads[:, 0] - 100) > half + 2.1  # past the ribbon step's ramp
    assert heads[far, 2] == pytest.approx(10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)
    under = np.abs(bed[:, 0] - 100) < half - 0.01
    assert under.any() and (bed[under, 2] <= road - 0.01 + 1e-9).all()
    assert rail.level_crossings([Way(10, {"highway": "unclassified", "bridge": "yes"}, lane.coords)], [TRACK]) is None


RAILED = [r for r in json.loads((ROOT / "world.json").read_text())["regions"]]


@pytest.mark.parametrize("region_id", RAILED)
def test_every_track_is_level_across(region_id):
    """#49: across hempstead the two rail heads differed by up to 0.59 m (median 0.085 m). Now every head vertex is
    within 0.05 m of the other rail's head across the track."""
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
    near_road, _ = cKDTree(np.column_stack([tarmac[:, 0] + o["e"], -tarmac[:, 2] + o["n"]])).query(p[:, :2])
    p = p[near_road > 3.0]  # at a level crossing a slanting road takes one rail flush before the other (#51)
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
