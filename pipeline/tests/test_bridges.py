import json
import math
from pathlib import Path

import numpy as np
import pytest
import shapely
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


def _seam_decks(trees_to=None):
    """test_bridges' river cut and bridge on a raster tall enough for regions round it: (find(region, reach), the
    bridge's region). trees_to: the surface stands 3 m over the north approach from the bridge's end (N 2055) to here,
    so its abutment lies there, not 3 m past the cut."""
    from vuckfield.meshes import GroundBeyond, TerrainSurface
    ee, nn = np.meshgrid(990.5 + np.arange(220), 2179.5 - np.arange(190))  # 990..1210 E, 1990..2180 N
    dtm = Terrain(cut(ee, nn).astype(float), west=990.0, north=2180.0, res=1.0)
    top = np.where(np.abs(ee - 1100) < 6, 20.0, cut(ee, nn))
    if trees_to is not None:
        top = np.where((np.abs(ee - 1100) < 6) & (nn > 2055) & (nn < trees_to), 23.0, top)
    dsm = Terrain(top.astype(float), west=990.0, north=2180.0, res=1.0)

    def found(r, reach):
        surface = TerrainSurface(r, dtm)
        return bridges.find_decks(ROADS, surface, dsm, meshes.road_width, r, GroundBeyond(r, surface, dtm), reach=reach)

    return found, _box_region(1000, 2000, 1200, 2070)  # the bridge (N 2045-2055) lies in it


def _box_region(w, s, e, n):  # on the 2 m lattice every region shares (their edges are on the 25 m grid)
    return Region(id="r", name="r", min_e=w, min_n=s, max_e=e, max_n=n, origin_e=(w + e) / 2, origin_n=(s + n) / 2,
                  mesh_spacing_m=2.0)


# A region past each side of the deck, and past its north-east corner (the reach box is mitred, as streets.plan's is)
SEAM_SIDES = {"north": (1000, 2084, 1200, 2160), "south": (1000, 1992, 1200, 2016), "east": (1130, 2000, 1200, 2100),
              "west": (1000, 2000, 1070, 2100), "north-east": (1124, 2080, 1200, 2160)}


@pytest.mark.parametrize("side", list(SEAM_SIDES))
def test_a_bridge_just_past_a_seam_is_the_same_deck_to_both_regions(side):
    """#32: ringles-cross's track bridge 10 m south of budletts' edge was a deck only to ringles-cross, so budletts
    shaped the ground round it as round a road on the ground and the seam's terrain stepped 0.010 m. A region past the
    seam finds the very same deck when its footprint (the span to the abutments, past the bridge way's own ends) lies
    within `reach` of it (build.py: streets.REACH_M), measured as streets.plan's mitred box measures; not when it lies
    further."""
    found, home = _seam_decks()
    (own,) = found(home, 0.0)
    assert own.bridge_id == 2 and own.line.interpolate(own.c0).y <= 2042 and own.line.interpolate(own.c1).y >= 2058
    r = _box_region(*SEAM_SIDES[side])
    fx0, fy0, fx1, fy1 = own.footprint().bounds
    gap = max(r.min_e - fx1, fx0 - r.max_e, 0.0), max(r.min_n - fy1, fy0 - r.max_n, 0.0)
    reach = max(gap)  # the mitred box's distance; the corner's is 28.6 m round, 20.5 m mitred
    assert 20 < reach < 27 and (side != "north-east" or np.hypot(*gap) > reach + 5)
    (seen,) = found(r, reach + 0.1)
    assert (seen.bridge_id, seen.way_ids) == (own.bridge_id, own.way_ids)
    assert (seen.c0, seen.c1, seen.z0, seen.z1, seen.half_width) == pytest.approx(
        (own.c0, own.c1, own.z0, own.z1, own.half_width))
    assert seen.line.equals(own.line)
    assert found(r, reach - 0.1) == []
    assert found(r, 0.0) == []  # the bug: with no reach, no deck past the edge
    if side in ("north", "south"):  # the footprint, not the bridge way: its ends lie 5 m further off
        from shapely.geometry import LineString, box
        assert LineString(BRIDGE.coords).distance(box(r.min_e, r.min_n, r.max_e, r.max_n)) > reach + 4.9


def test_a_deck_whose_abutment_lies_far_past_its_bridge_is_found_by_its_footprint():
    """The footprint, not the bridge way, decides (#32 review): trees over the north approach put the abutment 23 m
    past the bridge's end, so a region whose box lies within `reach` of the footprint's end sees the deck though the
    bridge way itself lies more than reach + 20 m off (candidates are taken within reach + EXTEND_M). The footprint is
    the span between the abutments, the road's width across, cut square (as streets.deck_footprint reads it)."""
    from shapely.geometry import box
    from vuckfield import streets
    found, home = _seam_decks(trees_to=2078)
    (own,) = found(home, 0.0)
    y0, y1 = own.line.interpolate(own.c0).y, own.line.interpolate(own.c1).y
    hw = own.half_width
    assert y0 <= 2042 and 2077 <= y1 <= 2080
    assert own.footprint().symmetric_difference(box(1100 - hw, y0, 1100 + hw, y1)).area < 1e-6
    assert streets.deck_footprint(own).equals(own.footprint())
    r = _box_region(1000, 2098, 1200, 2178)  # its ground past the edge reaches 60 m: the far abutment (N 2040-2039)
    gap = r.min_n - y1
    assert 15 < gap < 26 and r.min_n - 2055 > gap + 20  # the bridge way ends 2055
    (seen,) = found(r, gap + 0.1)
    assert (seen.bridge_id, seen.c0, seen.c1, seen.z0, seen.z1) == pytest.approx(
        (own.bridge_id, own.c0, own.c1, own.z0, own.z1))
    assert found(r, gap - 0.1) == []


@pytest.mark.parametrize("width", [None, "10"])
def test_a_deck_whose_footprint_corner_lies_past_a_bend_in_its_approach_is_found(width):
    """#137: candidates were the bridges within reach + EXTEND_M of the region's box, but a footprint runs on up to
    EXTEND_M along the approaches past the bridge way, and its end is cut square across the road, half its width each
    side. Where the approach bends near the abutment, that end's corner lies further out than EXTEND_M: here the
    north approach turns 60 deg east 23 m past the bridge's end, trees stand over it to there, the abutment is 24 m
    along, and the end's north-west corner 26.5 m north of the bridge way (27.8 m on a 10 m road). A region whose box
    lies within `reach` of that corner alone, and 29 m from the bridge way (more than reach + EXTEND_M; on the wide
    road 31 m, more than reach + EXTEND_M + half the half width), sees the deck. With no reach, it does not: only a
    bridge crossing the region is a deck (rail.py reads it so), though this footprint reaches into its box."""
    from shapely.geometry import LineString
    from vuckfield.meshes import GroundBeyond, TerrainSurface
    bend = math.radians(60)
    wide = {"width": width} if width else {}
    north = Way(3, {"highway": "secondary", **wide}, [(1100.0, 2055.0), (1100.0, 2078.0),
                                                      (1100.0 + 30 * math.sin(bend), 2078.0 + 30 * math.cos(bend))])
    roads = [Way(1, {**SOUTH.tags, **wide}, SOUTH.coords), Way(2, {**BRIDGE.tags, **wide}, BRIDGE.coords), north]
    ee, nn = np.meshgrid(990.5 + np.arange(220), 2179.5 - np.arange(190))  # 990..1210 E, 1990..2180 N
    dtm = Terrain(cut(ee, nn).astype(float), west=990.0, north=2180.0, res=1.0)
    approach = LineString(north.coords)
    cells = shapely.points(ee.ravel(), nn.ravel())
    along = shapely.line_locate_point(approach, cells).reshape(ee.shape)
    trees = (along > 0) & (along < 23.0) & (shapely.distance(approach, cells).reshape(ee.shape) < 8)
    top = np.where(trees, 23.0, np.where(np.abs(ee - 1100) < 6, 20.0, cut(ee, nn)))
    dsm = Terrain(top.astype(float), west=990.0, north=2180.0, res=1.0)

    def found(r, reach):
        surface = TerrainSurface(r, dtm)
        return bridges.find_decks(roads, surface, dsm, meshes.road_width, r, GroundBeyond(r, surface, dtm), reach=reach)

    (own,) = found(_box_region(1000, 2000, 1200, 2070), 0.0)
    assert own.c1 - own.line.project(shapely.Point(1100, 2055)) == pytest.approx(24.0)  # the abutment, past the bend
    top_n = own.footprint().bounds[3]
    assert top_n - 2055 == pytest.approx(23.0 + math.cos(bend) + own.half_width * math.sin(bend))  # 26.5 m
    r = _box_region(1000, 2086 if width else 2084, 1200, 2160)
    gap = r.min_n - top_n
    assert 1 < gap < 4 and r.min_n - 2055 > gap + bridges.EXTEND_M + 1  # the bridge way: 29 m off (31 m)
    if width:  # past even half the half width more
        assert r.min_n - 2055 > gap + 0.1 + bridges.EXTEND_M + own.half_width / 2
    (seen,) = found(r, gap + 0.1)
    assert (seen.bridge_id, seen.c0, seen.c1) == pytest.approx((own.bridge_id, own.c0, own.c1))
    assert found(r, gap - 0.1) == []
    inside = _box_region(1000, 2070, 1200, 2160)
    assert own.footprint().intersects(shapely.box(1000, 2070, 1200, 2160)) and found(inside, 0.0) == []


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


@pytest.mark.parametrize("turn", [30, -30])
def test_a_bend_at_a_bridges_end_is_paved_round_off_the_deck(turn):
    """#101: the pavement carried round the outside of a bend where two ways meet (streets.bend_fills) is cut off the
    decks of the ways it joins, as their bands are: where the road bends at the bridge's end, inside the deck's
    footprint (its abutment lies past the cut), none of it lies on the span. Past the span's width it stays, as the
    bands' outer parts do."""
    from vuckfield import streets
    a = math.radians(turn)
    north = Way(3, {"highway": "secondary"}, [(1100.0, 2055.0), (1100.0 + 45 * math.sin(a), 2055.0 + 45 * math.cos(a))])
    roads = [SOUTH, BRIDGE, north]
    (d,) = decks(roads=roads)
    assert d.way_ids == {1, 2, 3}
    span = streets.deck_footprint(d)
    assert span.contains(shapely.Point(1100.0, 2055.0))  # the node the two ways meet at
    plan = streets.plan(roads, [], [d], region())
    assert len(streets.bend_fills({2: {1.0, -1.0}, 3: {1.0, -1.0}}, {2: d.half_width, 3: d.half_width}, roads,
                                  shapely.box(1000, 2000, 1200, 2100))) == 1
    assert plan.paved.intersection(span).area < 1e-6
    side = -1.0 if turn > 0 else 1.0  # the outside of the bend: west of a turn east
    assert plan.paved.contains(shapely.Point(1100.0 + side * (d.half_width + 1.0), 2055.5))  # beside the span, as before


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
