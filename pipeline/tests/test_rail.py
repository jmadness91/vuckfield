"""Railways (#10): track bed, rails and platforms (rail.py)."""
import json
from pathlib import Path

import numpy as np
import pytest
import shapely
import trimesh
from shapely.geometry import LineString

from vuckfield import bridges, rail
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
    region = _region()
    area = rail.platform_outline([PLATFORM, Way(5, {"railway": "platform"}, [(180.0, 46.8), (260.0, 46.8)])],
                                 [TRACK], region)
    assert TRACK.line().distance(area) >= rail.PLATFORM_EDGE_M - 1e-6
    assert area.bounds[2] <= 200 + 1e-6  # the second platform is cut at the region's edge
    near = area.intersection(shapely.box(40, 0, 120, 100))
    assert near.area == pytest.approx(80 * (3.2 + rail.PLATFORM_WIDTH_M / 2 - rail.PLATFORM_EDGE_M), rel=1e-6)
    station = Way(6, {"building": "train_station"}, [(30.0, 40.0), (50.0, 40.0), (50.0, 48.0), (30.0, 48.0), (30.0, 40.0)])
    canopy = Way(7, {"building": "roof"}, [(80.0, 40.0), (100.0, 40.0), (100.0, 48.0), (80.0, 40.0)])
    cut = rail.platform_outline([PLATFORM], [TRACK], region, [station, canopy])
    assert cut.intersection(station.polygon()).area < 1e-6  # stops at the station building's wall...
    assert cut.intersection(canopy.polygon()).area > 1.0    # ...but runs on under a canopy


def test_the_platform_top_stands_above_the_track_and_rides_its_bridge_deck():
    surface = _Flat(10.0)
    z = rail.platform_top([TRACK], surface, [], np.array([60.0]), np.array([46.0]))
    assert z[0] == pytest.approx(10.0 + rail.PLATFORM_ABOVE_TRACK_M)
    deck = bridges.Deck(1, frozenset({1}), TRACK.line(), 0.0, 300.0, 14.0, 14.0, rail.BED_WIDTH_M / 2)
    z = rail.platform_top([TRACK], surface, [deck], np.array([60.0, 60.0]), np.array([46.0, 0.0]))
    assert z[0] == pytest.approx(14.0 + rail.PLATFORM_ABOVE_TRACK_M)  # beside the track: on the deck
    assert z[1] == pytest.approx(10.0 + rail.PLATFORM_ABOVE_TRACK_M)  # 50 m off: no track near, its own ground


def test_bed_rails_and_platform_meshes_lie_where_they_should():
    region = _region()
    parts, counts = rail.build([TRACK, PLATFORM], region, _Flat(10.0), _Flat(10.0))
    assert counts["rail_ways_drawn"] == 1 and counts["platform_area_m2"] > 0
    by = {p.visual.material.name: _bng(p, region) for p in parts}
    assert {"M_track", "M_ballast", "M_rail", "M_paving", "M_render"} <= set(by)
    bed = by["M_track"]
    assert np.allclose(bed[:, 2], 10.0 + rail.BED_LIFT_M) and np.ptp(bed[:, 1]) == pytest.approx(rail.BED_WIDTH_M)
    assert bed[:, 0].min() >= 0 - 1e-6 and bed[:, 0].max() <= 200 + 1e-6  # clipped to the region
    rails = by["M_rail"]
    top = rails[np.isclose(rails[:, 2], 10.0 + rail.BED_LIFT_M + rail.RAIL_HEIGHT_M)]
    assert sorted(set(np.round(np.abs(top[:, 1] - 50.0), 5))) == pytest.approx(
        [rail.RAIL_OFFSET_M - rail.RAIL_WIDTH_M / 2, rail.RAIL_OFFSET_M + rail.RAIL_WIDTH_M / 2], abs=1e-4)
    plat = parts[[p.visual.material.name for p in parts].index("M_paving")]
    up = plat.face_normals[:, 1] > 0.99  # glTF y-up
    assert up.all() and np.allclose(by["M_paving"][:, 2], 10.0 + rail.PLATFORM_ABOVE_TRACK_M)


@regions.needs("town-centre")
def test_uckfield_station_has_its_track_and_platform_at_the_lidar_height_in_the_station_view():
    """#10's "done when": track bed and platform drawn and in the `station` viewpoint. The platform top is
    checked against the last-return DSM, which (unlike the DTM) sees Uckfield's platform."""
    from vuckfield import sources
    from vuckfield.terrain import Terrain
    m = regions.manifest("town-centre")
    assert m["counts"]["rail_ways_drawn"] >= 5 and m["counts"]["rail_bridges"] >= 2
    assert m["counts"]["platform_area_m2"] > 800
    o = m["coordinates"]["origin_bng"]
    scene = trimesh.load(regions.path("town-centre") / m["files"]["rail"]["file"], force="scene")
    tops = [g for g in scene.geometry.values() if g.visual.material.name == "M_paving"]
    c = np.vstack([g.triangles_center for g in tops])  # the platform's middle: its edges see track and fences
    e, n, z = c[:, 0] + o["e"], -c[:, 2] + o["n"], c[:, 1]
    dsm = Terrain.from_geotiff(sources.fetch_dsm(Region.load("town-centre")))
    on_land = (e > 547430) & (e < 547540)  # away from the river span and the shelters at the west end
    lidar = np.asarray(dsm.sample(e[on_land], n[on_land]))
    # Signed: near the edges the DSM sees the track (lower) on one side and shelters (higher) on the other.
    assert abs(np.median(z[on_land] - lidar)) < 0.15, "platform top is not where the LIDAR sees it"
    vp = next(x for x in json.loads((ROOT / "regions" / "town-centre.json").read_text())["viewpoints"] if x["id"] == "station")
    eye, look = np.array(vp["from"], float), np.array(vp["look_at"], float)
    ahead = (np.column_stack([e, n]) - eye) @ ((look - eye) / np.linalg.norm(look - eye))
    assert ((ahead > 2) & (ahead < 60)).sum() > 10, "no platform in front of the station viewpoint"
