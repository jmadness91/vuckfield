import json
from pathlib import Path

import numpy as np
import pytest
import trimesh

from vuckfield import bridges, meshes
from vuckfield.osm import Way
from vuckfield.region import Region
from vuckfield.terrain import Terrain

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


def region():
    return Region(id="t", name="t", min_e=1000, min_n=2000, max_e=1200, max_n=2100,
                  origin_e=1100, origin_n=2050, mesh_spacing_m=2.0)


def grid(fn):
    """1 m raster over 990..1210 E, 1990..2110 N; fn(e, n) gives the height at cell centres."""
    e = 990.5 + np.arange(220)
    n = 2109.5 - np.arange(120)
    ee, nn = np.meshgrid(e, n)
    return Terrain(fn(ee, nn).astype(float), west=990.0, north=2110.0, res=1.0)


# A road runs north over a river. The ground model has the bridge cut out from n = 2042 to 2058, three
# metres past the bridge way's ends (2045..2055), as the EA DTM does at the River Uck.
def cut(ee, nn):
    return np.where((nn > 2042) & (nn < 2058), 15.0, 20.0)


DTM = grid(cut)
DSM = grid(lambda ee, nn: np.where(np.abs(ee - 1100) < 6, 20.0, cut(ee, nn)))  # the deck shows in the surface
SOUTH = Way(1, {"highway": "secondary"}, [(1100.0, 2000.0), (1100.0, 2045.0)])
BRIDGE = Way(2, {"highway": "secondary", "bridge": "yes"}, [(1100.0, 2045.0), (1100.0, 2055.0)])
NORTH = Way(3, {"highway": "secondary"}, [(1100.0, 2055.0), (1100.0, 2100.0)])
UNDER = Way(4, {"highway": "footway"}, [(1080.0, 2050.0), (1120.0, 2050.0)])  # riverside path under the deck
ROADS = [SOUTH, BRIDGE, NORTH, UNDER]


def decks(dtm=DTM, dsm=DSM, roads=ROADS):
    return bridges.find_decks(roads, dtm, dsm, meshes.road_width, region())


def top_heights(mesh_list, e, n_lo, n_hi, half=4.0):
    """Heights of every vertex on the road strip around easting e (ribbons only have edge vertices)."""
    v = np.vstack([m.vertices for m in mesh_list])  # glTF y-up: x east, y up, z south (local)
    E, N, Z = v[:, 0] + 1100, -v[:, 2] + 2050, v[:, 1]
    sel = (np.abs(E - e) < half) & (N > n_lo) & (N < n_hi)
    return Z[sel]


def test_deck_found_with_abutments_past_the_cut():
    (d,) = decks()
    assert d.bridge_id == 2 and d.way_ids == {1, 2, 3}
    assert d.z0 == pytest.approx(20.0) and d.z1 == pytest.approx(20.0)
    start, end = d.line.interpolate(d.c0).y, d.line.interpolate(d.c1).y
    assert start <= 2042 and end >= 2058  # covers the whole cut, not just the OSM bridge way


def test_road_rides_over_the_river_at_deck_level():
    parts = meshes.road_meshes([SOUTH, BRIDGE, NORTH], region(), DTM, decks=decks())
    z = top_heights(parts[:1], 1100, 2030, 2070)  # parts[0]: road surface; parts[1]: the slab
    assert z.min() >= 20.0 + meshes.LIFT_ROAD_M - 1e-6  # no dip anywhere along it
    assert z.max() <= 20.0 + meshes.LIFT_ROAD_M + 1e-6


def test_path_under_the_bridge_stays_on_the_ground():
    parts = meshes.road_meshes([UNDER], region(), DTM, decks=decks())
    v = np.vstack([m.vertices for m in parts])
    assert v[:, 1].max() == pytest.approx(15.0 + meshes.LIFT_FOOTWAY_M)


def test_without_decks_the_road_dips_which_is_the_bug_this_fixes():
    parts = meshes.road_meshes([BRIDGE], region(), DTM)
    assert top_heights(parts[:1], 1100, 2044, 2056).min() == pytest.approx(15.0 + meshes.LIFT_ROAD_M)


def test_trees_over_a_footbridge_do_not_lift_it():
    # Ground flat at 19 m (the DTM kept the little deck); the surface reads 25 m under tree canopy.
    dtm, dsm = grid(lambda ee, nn: np.full_like(ee, 19.0)), grid(lambda ee, nn: np.full_like(ee, 25.0))
    foot = Way(9, {"highway": "footway", "bridge": "yes"}, [(1050.0, 2048.0), (1050.0, 2052.0)])
    (d,) = bridges.find_decks([foot], dtm, dsm, meshes.road_width, region())
    parts = meshes.road_meshes([foot], region(), dtm, decks=[d])
    assert top_heights(parts, 1050, 2040, 2060).max() == pytest.approx(19.0 + meshes.LIFT_FOOTWAY_M)


def test_bridge_has_a_solid_slab_facing_outward():
    parts = meshes.road_meshes([BRIDGE], region(), DTM, decks=decks())
    assert len(parts) == 2  # road surface + structure
    slab = parts[1]
    up = slab.face_normals[:, 1]  # glTF y-up
    assert (up < -0.99).sum() >= 2  # an underside
    assert slab.vertices[:, 1].min() == pytest.approx(20.0 + meshes.LIFT_ROAD_M - 0.02 - meshes.DECK_THICKNESS_M)
    # every face points away from the slab's centre line
    c = slab.vertices.mean(axis=0)
    centres = slab.triangles.mean(axis=1)
    out = centres - c
    out[:, 2] = 0.0  # along the bridge (glTF z) only the end caps should point outward; ignore length
    sides = np.abs(slab.face_normals[:, 0]) > 0.99
    assert (np.einsum("ij,ij->i", slab.face_normals[sides], out[sides]) > 0).all()


def test_no_bridges_no_decks():
    assert bridges.find_decks([SOUTH, NORTH, UNDER], DTM, DSM, meshes.road_width, region()) == []


@regions.needs("town-centre")
def test_town_centre_high_street_crosses_the_uck_at_deck_level():
    # Region 2 acceptance: the High Street bridge (way 403865125) sits at the ~20.1 m deck the DSM shows,
    # not dipping toward the 15.7 m river bed in the DTM (it dipped 4.3 m before bridges were handled).
    d = ROOT / "build" / "regions" / "town-centre"
    v = trimesh.load(d / "landmark_high-street-south.glb", force="mesh").vertices
    x, y = -130.4, -439.6  # the crossing, local metres
    near = np.hypot(v[:, 0] - x, -v[:, 2] - y) < 6.0
    tops = {}
    for (vx, vz), h in zip(np.round(v[near][:, [0, 2]], 1), v[near][:, 1]):
        tops[(vx, vz)] = max(h, tops.get((vx, vz), -1e9))
    deck = next(b for b in json.loads((d / "manifest.json").read_text())["bridges"] if 403865125 in b["ways"])
    lowest = min(deck["deck_ends_m"]) + meshes.LIFT_ROAD_M - 0.01  # the deck runs 19.9 -> 20.0 m
    assert lowest > 19.8 and tops and min(tops.values()) > lowest,         f"road surface down to {min(tops.values()):.2f} m at the bridge"


def test_bridge_outside_the_region_gets_no_deck():
    # town-centre: Bird in Eye Hill's bridge lies 60 m east of the box; its approach runs into it.
    outside = Way(7, {"highway": "secondary", "bridge": "yes"}, [(1250.0, 2050.0), (1260.0, 2050.0)])
    approach = Way(8, {"highway": "secondary"}, [(1150.0, 2050.0), (1250.0, 2050.0)])
    assert bridges.find_decks([outside, approach], DTM, DSM, meshes.road_width, region()) == []


def test_abutment_search_stops_25_m_past_the_bridge():
    # Long approach ways; ground and surface only agree 35 m out (e.g. trees along the approaches). The deck
    # must stay at the bridge's own ends, not wander down the approach to wherever they agree (it went 262 m).
    dsm = grid(lambda ee, nn: np.where(np.abs(nn - 2050) > 35, cut(ee, nn), 40.0))
    long_s = Way(1, {"highway": "secondary"}, [(1100.0, 1700.0), (1100.0, 2045.0)])
    long_n = Way(3, {"highway": "secondary"}, [(1100.0, 2055.0), (1100.0, 2400.0)])
    (d,) = bridges.find_decks([long_s, BRIDGE, long_n], DTM, dsm, meshes.road_width, region())
    assert d.c1 - d.c0 == pytest.approx(10.0)


def test_merged_streets_leave_the_span_to_the_deck_and_keep_the_path_under_it():
    from shapely.geometry import Point
    from vuckfield import streets
    r, ds = region(), decks()
    plan = streets.plan(ROADS, [], ds, r)
    span = streets.deck_footprint(ds[0])
    assert plan.carriageway.intersection(span).area < 1e-6  # not draped down into the river cut
    assert plan.paved.contains(Point(1090.0, 2050.0))         # the riverside path under the deck stays
    roads, _ = streets.street_meshes(plan, r, DTM, ROADS)
    assert top_heights(roads, 1100, 2046, 2054).max() == pytest.approx(20.0 + meshes.LIFT_ROAD_M)  # on the deck
    assert top_heights(roads, 1090, 2049, 2051, half=1.0).max() == pytest.approx(15.0 + meshes.LIFT_FOOTWAY_M)


def test_a_bridge_running_out_of_the_region_finds_its_abutment_on_the_dtm_beyond():
    """Rocks Road over the A22 at west-park's west edge: the drawn surface repeats its edge (here the cutting's
    floor) past the region, so the deck's far end sat 3.4 m low. Past the edge the raw DTM decides."""
    from vuckfield.meshes import GroundBeyond
    from vuckfield.region import Region
    region = Region(id="r", name="r", min_e=0, min_n=0, max_e=100, max_n=100, origin_e=50, origin_n=50,
                    mesh_spacing_m=2.0)

    class Ground:  # a 6 m cutting under the bridge from E 90 to 120; 10 m either side
        def sample(self, e, n):
            e = np.asarray(e, dtype=float)
            return np.where((e > 90) & (e < 120), 4.0, 10.0) + 0 * np.asarray(n, dtype=float)

    class Clamped(Ground):  # the drawn surface: inside the region only, its edge repeated beyond
        def sample(self, e, n):
            return super().sample(np.minimum(np.asarray(e, dtype=float), 99.0), n)

    road = [Way(1, {"highway": "tertiary"}, [(40.0, 50.0), (85.0, 50.0)]),
            Way(2, {"highway": "tertiary", "bridge": "yes"}, [(85.0, 50.0), (125.0, 50.0)]),
            Way(3, {"highway": "tertiary"}, [(125.0, 50.0), (160.0, 50.0)])]
    dsm = Ground()
    dsm.sample = lambda e, n: np.full(np.shape(e), 10.0)  # the deck and the ground either side, level
    width = lambda w: 6.5  # noqa: E731
    (old,) = bridges.find_decks(road, Clamped(), dsm, width, region)
    (new,) = bridges.find_decks(road, Clamped(), dsm, width, region, GroundBeyond(region, Clamped(), Ground()))
    assert old.z1 == pytest.approx(4.0)                      # the bug: the far end on the cutting's floor
    assert (new.z0, new.z1) == pytest.approx((10.0, 10.0))   # abutments on the ground either side
