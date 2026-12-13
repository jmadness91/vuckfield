import copy
import dataclasses
import inspect
import math

import numpy as np
import pytest
import shapely
from shapely.geometry import Point, box

from vuckfield import bridges, flags, meshes, streets
from vuckfield.osm import Way
from vuckfield.region import Region
from vuckfield.terrain import Terrain


def region():
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=200, max_n=200, origin_e=100, origin_n=100,
                  mesh_spacing_m=2.0)


def bumpy_surface(r=None):
    """The terrain mesh's own surface over ground that is nowhere flat."""
    e = -9.5 + np.arange(220)
    n = 209.5 - np.arange(220)
    ee, nn = np.meshgrid(e, n)
    dtm = Terrain(10 + 2 * np.sin(ee / 7) + 1.5 * np.cos(nn / 5), west=-10.0, north=210.0, res=1.0)
    return meshes.TerrainSurface(r or region(), dtm)


def road(i, coords, **tags):
    return Way(i, {"highway": "residential", **tags}, [tuple(map(float, c)) for c in coords])


@pytest.mark.parametrize("tags, sides", [
    ({}, (True, True)),
    ({"highway": "service"}, (False, False)),
    ({"highway": "trunk"}, (False, False)),          # the A22 bypass: no pavements
    ({"sidewalk": "left"}, (True, False)),
    ({"sidewalk": "separate"}, (False, False)),       # mapped as its own footway, drawn as that
    ({"highway": "service", "sidewalk": "both"}, (True, True)),
    ({"highway": "tertiary", "sidewalk:right": "no"}, (True, False)),
])
def test_sidewalks_follow_osm_tags_then_road_class(tags, sides):
    assert streets.sidewalks(road(1, [(0, 0), (1, 0)], **tags)) == sides


def test_a_junction_is_one_surface_with_rounded_kerb_corners():
    a, b = road(1, [(20, 100), (100, 100), (180, 100)]), road(2, [(100, 100), (100, 180)])  # OSM shares the node
    plan = streets.plan([a, b], [], [], region())
    half = meshes.road_width(a) / 2
    plain = shapely.union_all([a.line().buffer(half, quad_segs=4), b.line().buffer(half, quad_segs=4)])
    assert plan.carriageway.geom_type == "Polygon"  # one surface: nothing drawn twice at the junction
    fillets = 2 * (1 - math.pi / 4) * streets.FILLET_M ** 2  # two inside corners rounded to the kerb radius
    assert plan.carriageway.area - plain.area == pytest.approx(fillets, rel=0.15)
    assert plan.carriageway.contains(Point(100 - half - 0.5, 100 + half + 0.5))  # in the rounded corner


def test_pavements_run_both_sides_stop_at_buildings_and_take_in_paths():
    street = road(1, [(-50, 100), (250, 100)])
    house = Way(5, {"building": "house"}, [(60.0, 103.75), (80.0, 103.75), (80.0, 115.0), (60.0, 115.0), (60.0, 103.75)])
    path = Way(3, {"highway": "footway"}, [(150.0, 104.0), (150.0, 150.0)])
    plan = streets.plan([street, path], [house], [], region())
    half = meshes.road_width(street) / 2
    assert plan.paved.contains(Point(30, 100 + half + 1)) and plan.paved.contains(Point(30, 100 - half - 1))
    assert not plan.paved.contains(Point(30, 100 + half + streets.PAVEMENT_M + 0.2))  # 2 m, then grass
    assert not plan.paved.contains(Point(70, 104.5)) and plan.paved.contains(Point(70, 103.2))  # cut at the wall
    assert plan.paved.contains(Point(150, 130))  # the footpath is part of the paved surface
    assert plan.paved.intersection(plan.carriageway).area < 1e-6


def test_a_separately_mapped_sidewalk_takes_the_place_of_the_band_on_its_side():
    street = road(1, [(-50, 100), (250, 100)])
    sidewalk = Way(2, {"highway": "footway", "footway": "sidewalk"}, [(-50.0, 104.0), (250.0, 104.0)])
    plan = streets.plan([street, sidewalk], [], [], region())
    half = meshes.road_width(street) / 2
    assert not plan.paved.contains(Point(100, 100 + half + 0.15))  # verge between kerb and the mapped sidewalk
    assert plan.paved.contains(Point(100, 104.0)) and plan.paved.contains(Point(100, 100 - half - 1))


def test_a_roundabout_has_no_pavement_round_its_island():
    ring = [(100 + 15 * math.cos(t), 100 + 15 * math.sin(t)) for t in np.linspace(0, -2 * math.pi, 33)]  # clockwise
    rb = Way(1, {"highway": "tertiary", "junction": "roundabout"}, ring)
    plan = streets.plan([rb], [], [], region())
    half = meshes.road_width(rb) / 2
    assert not plan.paved.contains(Point(100 + 15 - half - 1, 100))  # island side
    assert plan.paved.contains(Point(100 + 15 + half + 1, 100))       # outside


def test_no_pavement_band_where_a_sunken_lanes_floor_leaves_no_room():
    """#85: a road moved onto a kept floor line (#19 step (a)) whose floor is narrower than the road and a pavement
    each side gets no band drawn along the line, a side road's band included; its bands run on past the line's ends,
    a path across the strip stays, and a floor with room for them keeps them. The ground is still shaped for the bands
    (paved_near), so the carriageway's edge stays cut out of the bank."""
    street = road(1, [(-50, 100), (250, 100)])
    side = road(2, [(100, 100), (100, 190)])  # joins mid-line, from the north
    half, sh = meshes.road_width(street) / 2, meshes.road_width(side) / 2
    floor = [[50.0, 100.0], [100.0, 100.0], [150.0, 100.0]]
    path = Way(3, {"highway": "footway"}, [(130.0, 90.0), (130.0, 100.0 - half)])  # up to the kerb from the south
    narrow = {"ways": [1], "floor": floor, "floor_width_m": 2 * half + 1.0}
    plan = streets.plan([street, side, path], [], [], region(), floor_lines=[narrow])
    for x in (55, 90, 120, 145):
        for y in (100 + half + 1, 100 - half - 1):
            assert not plan.paved.contains(Point(x, y)), (x, y)  # no band beside the line, either side
            assert plan.paved_near.contains(Point(x, y)), (x, y)  # but the ground is shaped for one
    assert plan.paved.contains(Point(130, 100 - half - 1))  # the path still reaches the road
    assert not plan.paved.contains(Point(100 + sh + 1, 100 + half + 1))  # nor the side road's, inside the strip
    assert plan.paved.contains(Point(100 + sh + 1, 100 + half + streets.PAVEMENT_M + 3))  # beyond it, as before
    for x in (47, 153):  # 3 m past the line's ends: the strip is cut square there, not rounded
        assert plan.paved.contains(Point(x, 100 + half + 1)) and plan.paved.contains(Point(x, 100 - half - 1))
    roomy = dict(narrow, floor_width_m=2 * half + 2 * streets.PAVEMENT_M)
    assert streets.plan([street, side], [], [], region(), floor_lines=[roomy]).paved.contains(Point(90, 100 + half + 1))
    unknown = dict(narrow, ways=[99])  # none of its ways in this map: too far away to matter
    assert streets.plan([street, side], [], [], region(), floor_lines=[unknown]).paved.contains(Point(90, 100 + half + 1))


def test_no_frontage_gap_is_paved_up_to_a_band_left_undrawn():
    """#85 (review): a house close to a main road's pavement gets the gap between them paved (the High Street); where
    the band is not drawn, the gap's paving would float 2 m off the road, so it is not drawn either (the ground is
    still shaped for it)."""
    street = road(1, [(-50, 100), (250, 100)], highway="tertiary")
    half = meshes.road_width(street) / 2
    y0 = 100 + half + streets.PAVEMENT_M + 3.0  # the house's front, 3 m behind the band
    house = Way(5, {"building": "house"}, [(80.0, y0), (100.0, y0), (100.0, y0 + 9), (80.0, y0 + 9), (80.0, y0)])
    gap = Point(90, y0 - 1.5)
    assert streets.plan([street], [house], [], region()).paved.contains(gap)  # as on the High Street
    narrow = {"ways": [1], "floor": [[50.0, 100.0], [150.0, 100.0]], "floor_width_m": 2 * half}
    plan = streets.plan([street], [house], [], region(), floor_lines=[narrow])
    assert not plan.paved.contains(gap) and plan.paved_near.contains(gap)
    assert plan.paved.intersection(box(50, 0, 150, 200)).area < 1e-6  # nothing drawn along the line


def test_neighbours_draw_no_band_alike_where_a_line_crosses_their_seam():
    """#85: both regions at a seam leave out the same paving along a kept line that crosses it (D22): on the seam
    line, what each draws is the same, and none in the strip."""
    a = region()
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    street = road(1, [(-50, 100), (450, 100)])
    side = road(2, [(205, 100), (185, 190)])  # joins just past the seam and crosses it at a slant
    half = meshes.road_width(street) / 2
    narrow = {"ways": [1], "floor": [[150.0, 100.0], [260.0, 100.0]], "floor_width_m": 2 * half}
    seam = shapely.LineString([(200, 0), (200, 200)])
    pa, pb = (streets.plan([street, side], [], [], r, floor_lines=[narrow]).paved for r in (a, b))
    on_a, on_b = pa.intersection(seam), pb.intersection(seam)
    assert on_a.length > 0 and abs(on_a.length - on_b.length) < 1e-6 and on_a.symmetric_difference(on_b).length < 1e-6
    assert on_a.intersection(shapely.LineString([(200, 100 - half - 2.5), (200, 100 + half + 2.5)])).length < 1e-6


def test_a_skirt_round_a_spike_has_no_normal_against_its_faces():
    """Normals check (#78's family): a spike in a street's outline turns its rim back on itself, and a skirt quad
    either side of the turn faces the opposite way. One vertex shared by both had a normal averaged from both,
    turned against each (46 skirt faces in the world). Now the quads keep their own vertices where the rim turns
    more than SKIRT_CREASE_DEG, and share them round a gentle bend, so a kerb still shades smoothly there."""
    r, surface = region(), bumpy_surface()
    spike = shapely.Polygon([(60, 60), (120, 60), (120, 80), (90.4, 80), (90.2, 95), (90.0, 80), (60, 80)])
    bend = Point(150, 150).buffer(12, quad_segs=16)  # a 5.6-degree turn at each corner
    for geom in (spike, bend):
        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, "paving")
        vn, fn = mesh.vertex_normals, mesh.face_normals
        big = mesh.area_faces > 1e-4
        dots = np.einsum("fij,fj->fi", vn[mesh.faces[big]], fn[big])
        assert (dots > 0).all(), dots.min()
    # Round the bend, a skirt vertex shared by two quads is in three of their triangles; one a quad keeps, in fewer.
    side = np.abs(mesh.face_normals[:, 1]) < 0.1
    per = np.bincount(mesh.faces[side].ravel(), minlength=len(mesh.vertices))[np.unique(mesh.faces[side])]
    assert (per == 3).mean() > 0.9


def _top_and_side(mesh):
    up = mesh.face_normals[:, 1] > 0.5   # glTF y-up
    side = np.abs(mesh.face_normals[:, 1]) < 0.1
    return up, side


def _bng(region, v):
    return v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n


def test_street_surfaces_lie_on_the_terrains_own_triangles_with_a_kerb_between_road_and_pavement():
    r, surface = region(), bumpy_surface()
    plan = streets.plan([road(1, [(10, 30), (190, 170)])], [], [], r)
    for geom, lift in ((plan.carriageway, streets.LIFT_CARRIAGEWAY_M), (plan.paved, streets.LIFT_PAVED_M)):
        mesh = streets.surface_mesh(geom, r, surface, lift, "tarmac")
        up, _ = _top_and_side(mesh)
        tris = mesh.vertices[mesh.faces[up]]
        for pts in (tris.mean(axis=1), (tris[:, 0] + tris[:, 1]) / 2, (tris[:, 1] + tris[:, 2]) / 2):
            e, n = _bng(r, pts)
            # A triangle that crossed a terrain edge would sag below or float above the ground inside it.
            assert pts[:, 1] - surface.sample(e, n) == pytest.approx(lift, abs=1e-4)
    assert streets.KERB_M == pytest.approx(0.12)


def test_skirts_close_every_edge_into_the_ground_facing_outward_but_not_on_the_region_edge():
    r, surface = region(), bumpy_surface()
    plan = streets.plan([road(1, [(-50, 100), (250, 100)])], [], [], r)
    mesh = streets.surface_mesh(plan.carriageway, r, surface, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    _, side = _top_and_side(mesh)
    assert side.sum() > 50
    c = mesh.triangles_center[side]
    normal = mesh.face_normals[side]
    e, n = _bng(r, c + 0.2 * normal)
    assert not shapely.contains_xy(plan.carriageway, e, n).any()  # every skirt faces away from the road
    e, n = _bng(r, c)
    assert (np.minimum(np.abs(e - r.min_e), np.abs(e - r.max_e)) > 1e-3).all()  # none along the seam
    low = mesh.vertices[np.unique(mesh.faces[side])]
    le, ln = _bng(r, low)
    assert (low[:, 1] - surface.sample(le, ln)).min() == pytest.approx(-streets.SKIRT_BELOW_M, abs=1e-4)


def test_street_meshes_have_no_slivers_for_unreal_to_drop():
    """Unreal drops degenerate triangles on import; 0.9 % of the High Street went, failing the full-detail check."""
    import regions
    import trimesh
    if not regions.built("town-centre"):
        pytest.skip("town-centre must be built")
    for f in ("roads.glb", "landmark_high-street.glb"):
        for g in trimesh.load(regions.path("town-centre") / f).geometry.values():
            tri = g.triangles
            edges = np.linalg.norm(np.roll(tri, -1, axis=1) - tri, axis=2)
            assert edges.min() >= streets.MIN_EDGE_M * 0.9, f                       # 0.9: float32 in the glb
            assert (2 * g.area_faces / edges.max(axis=1)).min() >= streets.MIN_WIDTH_M * 0.9, f


def test_the_pavement_runs_up_to_a_shop_front_but_not_to_a_house_across_a_wide_gap_or_into_yards():
    street = road(1, [(-50, 100), (250, 100)])
    edge = 100 + meshes.road_width(street) / 2 + streets.PAVEMENT_M  # back of the north pavement
    def block(i, x0, gap, kind, depth=10):
        return Way(i, {"building": kind}, [(x0, edge + gap), (x0 + 15, edge + gap), (x0 + 15, edge + gap + depth),
                                           (x0, edge + gap + depth), (x0, edge + gap)])
    near_shop, far_shop, house = block(5, 20, 5.0, "retail"), block(6, 80, 8.0, "retail"), block(7, 140, 3.0, "house")
    behind = block(8, 20, 5.0 + 10 + 3.0, "retail")  # another shop behind the first, across a 3 m yard
    shops = [near_shop, far_shop, behind]
    plan = streets.plan([street], [near_shop, far_shop, house, behind], [], region(), frontages=shops)
    assert plan.paved.contains(Point(27, edge + 4.9))                                 # up to the shop front
    assert not plan.paved.contains(Point(87, edge + 4.0))                             # 8 m: the verge stays
    assert not plan.paved.contains(Point(87, edge + 6.5))                             # and no paved island in it
    assert not plan.paved.contains(Point(147, edge + 1.5))                            # a house keeps its garden
    assert not plan.paved.contains(Point(27, edge + 5.0 + 10 + 1.5))                  # the yard behind stays


def test_on_a_main_road_the_pavement_runs_up_to_any_building_close_to_it():
    street = road(1, [(-50, 100), (250, 100)], highway="tertiary")
    edge = 100 + meshes.road_width(street) / 2 + streets.PAVEMENT_M
    office = Way(5, {"building": "yes"}, [(20, edge + 2), (35, edge + 2), (35, edge + 12), (20, edge + 12), (20, edge + 2)])
    plan = streets.plan([street], [office], [], region())
    assert plan.paved.contains(Point(27, edge + 1.9))


def _ends(plan):
    return sorted((round(g.centroid.x), round(g.centroid.y)) for g in shapely.get_parts(plan.band_ends)
                  if not g.is_empty)


def test_where_a_pavement_ends_with_nothing_past_it():
    """#89: a pavement band that ends with nothing carried on past it (at a no-room strip's ends, #85, or its road's
    dead end) is found there, both sides; not where two ways of one road meet at a bend, nor at a side road's mouth."""
    street = road(1, [(-50, 100), (250, 100)])
    half = meshes.road_width(street) / 2
    narrow = {"ways": [1], "floor": [[50.0, 100.0], [150.0, 100.0]], "floor_width_m": 2 * half + 1.0}
    ends = _ends(streets.plan([street], [], [], region(), floor_lines=[narrow]))
    assert ends == [(50, 96), (50, 104), (150, 96), (150, 104)], ends
    assert all(g.length == pytest.approx(streets.PAVEMENT_M, abs=0.05)
               for g in shapely.get_parts(streets.plan([street], [], [], region(), floor_lines=[narrow]).band_ends))
    assert _ends(streets.plan([road(2, [(20, 20), (100, 20)])], [], [], region())) == [(20, 16), (20, 24), (100, 16),
                                                                                       (100, 24)]
    bend = [road(3, [(-50, 100), (100, 100)]), road(4, [(100, 100), (250, 130)])]
    assert _ends(streets.plan(bend, [], [], region())) == []
    tee = [street, road(5, [(100, 100), (100, 250)])]
    assert _ends(streets.plan(tee, [], [], region())) == []


def test_a_pavement_that_ends_ramps_down_to_the_road():
    """#89: where a band ends with nothing past it, it stopped as a block a kerb (0.12 m) over the road, its kerb face
    showing across the end (Rocks Road at #85's strips, 546745/121647). Over the last RAMP_M its top falls to the
    road's (LIFT_CARRIAGEWAY_M over the ground): no kerb face across the end, and the full kerb RAMP_M back."""
    r = region()
    street = road(1, [(-50, 100), (250, 100)])
    half = meshes.road_width(street) / 2
    narrow = {"ways": [1], "floor": [[50.0, 100.0], [150.0, 100.0]], "floor_width_m": 2 * half + 1.0}
    plan = streets.plan([street], [], [], r, floor_lines=[narrow])
    flat = meshes.TerrainSurface(r, _Cutting())  # level south of n = 103.5; the north band climbs a little
    m = streets.surface_mesh(plan.paved, r, flat, streets.LIFT_PAVED_M, "paving", ends=plan.band_ends)
    v = np.asarray(m.vertices)
    e, n = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n  # glTF y-up: north = -z
    over = v[:, 1] - flat.sample(e, n)
    top = over > -1e-6  # the top's vertices and the skirts' upper ones
    south = (n < 100) & (n > 100 - half - streets.PAVEMENT_M) & top
    at_end = south & (np.abs(e - 50) < 1e-3)
    # (the end's corner at the kerb, 2 cm past the chord's end, reads as on it)
    assert at_end.sum() >= 2 and over[at_end].max() == pytest.approx(streets.LIFT_CARRIAGEWAY_M, abs=2e-3)
    back = south & (e < 50 - streets.RAMP_M - 0.01) & (e > 20)
    assert over[back].min() == pytest.approx(streets.LIFT_PAVED_M, abs=1e-4)
    ramp = south & (e > 50 - streets.RAMP_M) & (e < 50)
    want = streets.LIFT_CARRIAGEWAY_M + streets.KERB_M * (50 - e[ramp]) / streets.RAMP_M
    assert over[ramp] == pytest.approx(want, abs=1e-4)


def test_a_pavement_carries_on_where_its_road_narrows():
    """#89: where two ways of one road meet and the road narrows (North Row, town-centre 547446/121746: 4 m, then
    2 m), the wider band's cap stands out past the narrower band's back edge. Nothing lies past that piece's middle,
    but the pavement carries on beside it: not an end, so no dip in a pavement that goes on."""
    for angle in (0, 23, 61):
        def rot(x, y, a=math.radians(angle)):
            return 100 + (x - 100) * math.cos(a) - (y - 100) * math.sin(a), 100 + (x - 100) * math.sin(a) + (y - 100) * math.cos(a)
        ways = [road(1, [rot(-50, 100), rot(100, 100)], width="4"), road(2, [rot(100, 100), rot(250, 100)], width="2")]
        assert _ends(streets.plan(ways, [], [], region())) == [], angle


@pytest.mark.parametrize("turn", [25, 45, 80])
def test_a_sharp_bend_leaves_a_notch_not_two_ends(turn, monkeypatch):
    """#89's review: two ways of one road meeting at a bend leave a notch on its outer side. Past about 20 degrees it is
    wider than END_PROBE_M, and both its sides were ramped (nursery-lane 547665/119922, 25 deg; harlands
    547958/119789, 82 deg): the pavement dipped to the road on both sides of the gap. Two ends facing each other
    within NOTCH_M are a notch, not ends. (#101 now fills such a notch, `bend_fills`; one left, where a bend turns
    past BEND_MAX_DEG, is still a notch: checked here with the fills off, and with them on.)"""
    a = math.radians(turn)
    bend = [road(3, [(-50, 100), (100, 100)]), road(4, [(100, 100), (100 + 150 * math.cos(a), 100 + 150 * math.sin(a))])]
    assert _ends(streets.plan(bend, [], [], region())) == []
    monkeypatch.setattr(streets, "bend_fills", lambda *a, **k: [])
    assert _ends(streets.plan(bend, [], [], region())) == []


NODE = (100.0, 100.0)


def _bend(turn, rev=(False, False), widths=(None, None), tags=({}, {})):
    """Two ways of one road meeting at NODE: way 1 from the west, way 2 on at `turn` degrees (left if positive), each
    drawn forwards or (rev) backwards."""
    a = math.radians(turn)
    ca, cb = [(-50.0, 100.0), NODE], [NODE, (100 + 150 * math.cos(a), 100 + 150 * math.sin(a))]
    return [road(i, c[::-1] if r else c, **({"width": str(w)} if w else {}), **t)
            for i, c, r, w, t in ((1, ca, rev[0], widths[0], tags[0]), (2, cb, rev[1], widths[1], tags[1]))]


def _round(turn, f):
    """Unit vectors from NODE round the outside of the bend `_bend` makes, `f` of the way from way 1's end cap (square
    to it at NODE) to way 2's: from the right of a left turn, the left of a right one."""
    th = np.radians((-90.0 if turn > 0 else 90.0) + turn * np.asarray(f, float))
    return np.column_stack([np.cos(th), np.sin(th)])


def _outside(turn, radius, upto=None):
    """The outside of the bend between the two bands' end caps, from NODE out to `radius` (a function of the share of
    the way round from way 1's cap to way 2's), or between `radius` and `upto`, traced in steps of 1/4 deg."""
    f = np.linspace(0.0, 1.0, int(abs(turn) * 4) + 2)
    u = _round(turn, f)
    near = np.asarray(NODE) + u * radius(f)[:, None]
    if upto is None:
        return shapely.Polygon(np.vstack([[NODE], near]))
    return shapely.Polygon(np.vstack([np.asarray(NODE) + u * upto(f)[:, None], near[::-1]]))


@pytest.mark.parametrize("rev", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("turn", [5, -20, 45, -80, 100, -130])
def test_two_ways_meeting_at_a_bend_carry_their_pavement_round_its_outside(turn, rev):
    """#101: where two ways of one road meet at a bend, each band was cut square at the node, and on the outside of the
    bend a wedge of grass lay between them from the kerb to the back edge, each side a block end with its kerb face
    (Mallard Drive, harlands 548188/120157). The band is now carried round the node: between the two caps, everything
    out to its back edge (PAVEMENT_M past the kerb; less the sag of an arc drawn in BEND_SEG_DEG steps) is carriageway
    or paving, from the kerb with no sliver of grass, and no paving lies past that back edge. Both ways' directions,
    either hand of bend: as one way bending there draws it, within the steps' sag."""
    plan = streets.plan(_bend(turn, rev), [], [], region())
    half = meshes.road_width(_bend(turn)[0]) / 2
    back = half + streets.PAVEMENT_M
    sag = math.cos(math.radians(streets.BEND_SEG_DEG / 2))
    within = _outside(turn, lambda f: back * sag - 1e-3 + 0 * f)
    assert within.difference(shapely.union_all([plan.paved, plan.carriageway])).area < 1e-6
    assert plan.paved.intersection(_outside(turn, lambda f: back + 1e-3 + 0 * f, upto=lambda f: 30 + 0 * f)).area < 1e-6
    a = math.radians(turn)
    one = streets.plan([road(1, [(-50.0, 100.0), NODE, (100 + 150 * math.cos(a), 100 + 150 * math.sin(a))])], [], [],
                       region())
    assert one.paved.symmetric_difference(plan.paved).area < 1.0
    assert _ends(plan) == []


@pytest.mark.parametrize("turn", [2, 40])
@pytest.mark.parametrize("widths", [(2, 5.5), (5.5, 2), (4, 7), (7, 4)])
def test_a_bend_where_the_road_widens_goes_round_at_the_narrower_width(widths, turn):
    """#101: where a road also widens at a bend (two ways, two widths), the pavement goes round the outside as the
    narrower band, from its kerb (or inside the wider carriageway) to its back edge, with no grass between; the wider
    band's cap stands out past it, as where a road widens on the straight (#89, North Row): not an end, no ramp. A ring
    from one width to the other drew a sliver along the wider cap at a slight turn, and a piece of that cap became an
    end (Millwood Lane, budletts 547302/123776: 2 deg, 2 m to 5.5 m)."""
    plan = streets.plan(_bend(turn, widths=widths), [], [], region())
    back = min(widths) / 2 + streets.PAVEMENT_M
    sag = math.cos(math.radians(streets.BEND_SEG_DEG / 2))
    within = _outside(turn, lambda f: back * sag - 1e-3 + 0 * f)
    assert within.difference(shapely.union_all([plan.paved, plan.carriageway])).area < 1e-6
    assert plan.paved.intersection(_outside(turn, lambda f: back + 1e-3 + 0 * f, upto=lambda f: 30 + 0 * f)).area < 1e-6
    if turn > 10:
        assert within.intersection(plan.paved).area > 0.3  # paving is there, not only carriageway (2 m to 5.5: 0.45)
    assert _ends(plan) == []


@pytest.mark.parametrize("rev", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("turn", [30, -30])
def test_a_bend_is_paved_round_only_where_both_ways_have_a_band_on_its_outside(turn, rev):
    """#101: the pavement goes round the outside of a bend only where both ways carry one on that side (`sidewalks`:
    by their tags, on each way's own left or right, whichever way round it is drawn). Where the pavement is on the
    outside along one way and on the inside along the other, it changes sides at the node: both bands end there (#89's
    ends, ramped), and nothing is paved round the outside."""
    out_is_left = turn < 0  # the outside of a right turn is on the left of the road's run

    def own(r):  # the tag that names the outside, for a way drawn forwards (r False) or backwards
        return "left" if out_is_left != r else "right"

    def inside(r):
        return "right" if own(r) == "left" else "left"

    half = meshes.road_width(_bend(turn)[0]) / 2
    notch = shapely.Point(*(np.asarray(NODE) + (half + 1.0) * _round(turn, [0.5])[0]))  # midway round, in the band
    both = streets.plan(_bend(turn, rev, tags=({"sidewalk": own(rev[0])}, {"sidewalk": own(rev[1])})), [], [], region())
    assert both.paved.contains(notch)
    for tags in (({"sidewalk": own(rev[0])}, {"sidewalk": inside(rev[1])}),
                 ({"sidewalk": inside(rev[0])}, {"sidewalk": own(rev[1])})):
        plan = streets.plan(_bend(turn, rev, tags=tags), [], [], region())
        assert not plan.paved.contains(notch), tags
        assert len(_ends(plan)) == 2, tags  # each band ends at the node: the pavement changes sides there


def _fills(ways, reach=None):
    return {(wa.id, wb.id) for _, wa, wb in streets.bend_fills(
        {w.id: {1.0, -1.0} for w in ways}, {w.id: meshes.road_width(w) / 2 for w in ways}, ways,
        reach if reach is not None else box(0, 0, 200, 200))}


def _toward(deg, d=150.0):
    return 100 + d * math.cos(math.radians(deg)), 100 + d * math.sin(math.radians(deg))


@pytest.mark.parametrize("how", ["ends", "through", "through, drawn backwards"])
@pytest.mark.parametrize("where", [200, 250, 10, None])
def test_a_side_road_on_the_outside_of_a_bend_has_its_mouth_there_not_paving(where, how):
    """#101: a third carriageway leaving the node on the outside of the bend (anywhere between the two ways' runs on
    that side, close to either, not only through the notch) is a side road whose mouth lies there: the two ways make
    no bend (River Way, town-centre 547319/120944, a service road out of the outside of a 36-degree bend). One leaving
    on the inside (`where` None) leaves the outside to the bend. Round a node only the two ways either side of a gap
    over 180 deg make one, on that gap: where the side road leaves 20 deg off way 1 (200) or way 2 (10), it and the
    other way do, round the far side. A way running through the node (OSM's side road joining at a vertex of its own)
    counts by both its directions, and makes no bend of its own (its band bends with it)."""
    ways = _bend(30)  # way 1 runs in from the west (180 deg away from NODE), way 2 out at 30: the inside is north
    if how == "ends":
        side = road(3, [NODE, _toward(where if where is not None else 100)])
        want = {200: {(2, 3)}, 250: set(), 10: {(1, 3)}, None: {(1, 2)}}[where]
    else:  # one direction inside, at 100 deg; the other outside at `where`, or (inside) at 160; NODE its 4th vertex
        out = where if where is not None else 160
        c = [_toward(100, 150), _toward(100, 90), _toward(100, 40), NODE, _toward(out, 40), _toward(out, 150)]
        side = road(3, c[::-1] if "backwards" in how else c)
        want = set() if where is not None else {(1, 2)}
    assert _fills(ways + [side]) == want
    assert _fills(ways) == {(1, 2)}


def test_a_side_road_without_a_pavement_on_the_outside_of_a_bend_still_has_its_mouth_there():
    """#101, as at River Way (town-centre 547319/120944): the side road out of the outside of the bend is a service
    road, with no band of its own (`sidewalks`). It is a way leaving the node all the same: the bend's notch is left
    to its mouth, through `plan` as built (not only `bend_fills` with every side given). Where it leaves on the inside,
    the outside is paved round."""
    for where, paved in ((230, False), (100, True)):
        side = road(3, [NODE, _toward(where)], highway="service")
        plan = streets.plan(_bend(30) + [side], [], [], region())
        half = meshes.road_width(_bend(30)[0]) / 2
        notch = shapely.Point(*(np.asarray(NODE) + (half + 1.0) * _round(30, [0.75])[0]))  # off the side road's mouth
        assert plan.paved.contains(notch) == paved, where


def test_a_bend_past_the_regions_edge_within_the_reach_is_paved_round_for_the_ground_there():
    """#101 and D22: a bend at a node past the region's edge but within the street plan's reach (REACH_M) is paved
    round in `paved_near`, which the ground is shaped for on both sides of a seam (Madisson Court, nursery-lane
    547781/119994, is past harlands' edge, and harlands' shaped ground reads it); `paved`, cut on the region's box,
    draws none of it."""
    a = math.radians(30)
    node = (210.0, 100.0)  # 10 m past the region's east edge
    ways = [road(1, [(150.0, 100.0), node]), road(2, [node, (210 + 50 * math.cos(a), 100 + 50 * math.sin(a))])]
    plan = streets.plan(ways, [], [], region())
    half = meshes.road_width(ways[0]) / 2
    notch = shapely.Point(*(np.asarray(node) + (half + 1.0) * _round(30, [0.5])[0]))
    assert plan.paved_near.contains(notch)
    assert not plan.paved.intersects(notch.buffer(1.0))


def test_a_way_running_through_a_node_bends_with_its_own_band():
    """#101: only two ways' ends make a bend; a way OSM runs through the node (a vertex of its own) bends there with
    its own band (`band`'s offset rounds it), so no fill is made for it, even with a side road ending there inside its
    bend and nothing on the outside."""
    main = road(1, [(-50.0, 100.0), NODE, _toward(30)])  # turns 30 deg left at NODE: the inside is north
    side = road(3, [NODE, _toward(100)])
    assert _fills([main, side]) == set()


def test_a_bend_turning_past_its_limit_or_straight_on_or_past_the_reach_is_not_filled():
    """#101: two ways that turn by BEND_MAX_DEG or more at a node are left as they are (none in the town turns more
    than 89 deg, 2026-12-10); two ways straight on leave no notch (and no empty polygon is made); nor is one made
    where the node lies past the street plan's reach, where `band`'s lines no longer end at it."""
    lim = streets.BEND_MAX_DEG
    assert _fills(_bend(lim - 1)) == {(1, 2)} and _fills(_bend(-(lim - 1))) == {(1, 2)}
    assert _fills(_bend(lim + 1)) == set() and _fills(_bend(-(lim + 1))) == set()
    assert _fills(_bend(0)) == set()
    assert _fills(_bend(30), reach=box(0, 0, 99.9, 200)) == set()
    assert _fills(_bend(30), reach=box(0, 0, 100.1, 200)) == {(1, 2)}


def test_two_dead_ends_facing_each_other_across_a_gap_are_ends():
    """Teal Lane (harlands 548024/120508) and Red Clover Road / Wheatsheaf Avenue (ridgewood 547313/119480): two roads
    end nose to nose a few metres apart. Their four pavement ends face each other in pairs within NOTCH_M, as a notch's
    sides do, but they are ends: their caps are parallel, with no node between them."""
    for gap in (4.0, 6.0):
        ways = [road(1, [(-50, 100), (100, 100)]), road(2, [(100 + gap, 100), (250, 100)])]
        assert len(_ends(streets.plan(ways, [], [], region()))) == 4, gap


def test_a_side_road_that_stops_short_of_a_road_has_no_end_there():
    """A side road OSM stops 0.8 m short of a road with no pavements: past its bands' ends lies that road's
    carriageway (a mouth, END_PROBE_M past the middle), not grass. Not an end."""
    main = road(1, [(-50, 100), (250, 100)], sidewalk="no")
    half = meshes.road_width(main) / 2
    side = road(2, [(100, 100 + half + 0.8), (100, 250)])
    plan = streets.plan([main, side], [], [], region())
    assert [e for e in _ends(plan) if e[1] < 110] == []


def test_a_ramps_sides_rise_back_without_a_step():
    """#89's review: the ramp stopped dead END_SIDE_M past its chord's ends, so paving touching its side (a footway
    crossing the corner, town-centre 547083/121949; an end cut at a slant) rose 0.12 m within 0.1-0.2 m. Its sides now
    rise back to the full lift over END_TAPER_M: never faster than that, and full past it."""
    chord = shapely.MultiLineString([[(50.0, 100.0), (50.0, 102.0)]])  # the band on its left: west of e = 50
    behind = 0.3  # m into the band
    side = np.linspace(0.0, 0.8, 81)
    xy = np.column_stack([np.full(len(side), 50.0 - behind), 102.0 + side])  # past the chord's north end
    share = streets._ramp_share(xy, chord)
    on = side <= streets.END_SIDE_M  # the rim's corners, within 2 cm: on the chord
    assert share[on] == pytest.approx(behind / streets.RAMP_M)
    assert (np.diff(share) <= 0.01 / streets.END_TAPER_M + 1e-9).all()  # no faster than over END_TAPER_M
    assert share[side >= streets.END_SIDE_M + streets.END_TAPER_M].min() == pytest.approx(1.0)
    assert share[side < streets.END_SIDE_M + 0.9 * streets.END_TAPER_M].max() < 1.0


def test_no_bank_or_verge_stands_over_a_ramped_end():
    """#89's review: grading took the ground behind a pavement's back edge to VERGE_M over the pavement's ground, and
    kept it SHOW_M under a top at the full lift; at a ramped end the top is LIFT_CARRIAGEWAY_M over that ground, so
    the grass stood up to 7 cm over it (town-centre 547306/121770). Grading now takes the ramp's share of both: the
    ground stands no higher than the ramp's top less LIFT_CARRIAGEWAY_M at the end, and nowhere over its top."""
    r = region()
    street = road(1, [(20, 100), (120, 100)])  # a dead end at e = 120, its north band up the bank (_Bank, from 103.5)
    plan, surface, graded, Z0, Z = _graded(r, _Bank(), [street])
    assert any(abs(e - 120) <= 1 and n > 100 for e, n in _ends(plan))
    mesh = streets.surface_mesh(plan.paved, r, graded, streets.LIFT_PAVED_M, "paving", kerb=plan.roads_near,
                                kerb_ground=surface, ends=plan.band_ends)
    up, _ = _top_and_side(mesh)
    v = mesh.triangles[up].reshape(-1, 3)
    e, n = _bng(r, v)
    near = (e > 120 - streets.RAMP_M - 0.5) & (n > 100)
    over = v[near, 1] - graded.sample(e[near], n[near])
    assert near.sum() > 10 and over.min() >= streets.LIFT_CARRIAGEWAY_M - 0.005
    half = meshes.road_width(street) / 2
    m = np.linspace(100 + half + 0.05, 100 + half + streets.PAVEMENT_M - 0.05, 9)
    end_top = np.minimum(graded.sample(np.full(9, 119.98), m),
                         streets._kerb_cap(np.column_stack([np.full(9, 119.98), m]), plan.roads_near, surface))
    # the grass just past the end (the bank rises on beyond it, as beside a road's edge): not over the ramp's top
    assert (graded.sample(np.full(9, 120.05), m) <= end_top + streets.LIFT_CARRIAGEWAY_M + 0.005).all()


def test_a_ramp_lowers_only_its_own_band():
    """#89: a path passing beside a pavement's end (Lashbrooks Road, west-park 546611/121479) keeps its level; the
    ramp lowers the band's own last RAMP_M, not everything within RAMP_M of the end."""
    r = region()
    street = road(1, [(20, 100), (120, 100)])  # a dead end at e = 120
    half = meshes.road_width(street) / 2
    out = 100 + half + streets.PAVEMENT_M
    path = Way(3, {"highway": "footway"}, [(110.0, out + 1.6), (140.0, out + 1.6)])  # 0.6 m off the band's back
    plan = streets.plan([street, path], [], [], r)
    assert (120, round(100 + half + streets.PAVEMENT_M / 2)) in _ends(plan)
    flat = meshes.TerrainSurface(r, _Level())
    m = streets.surface_mesh(plan.paved, r, flat, streets.LIFT_PAVED_M, "paving", ends=plan.band_ends)
    v = np.asarray(m.vertices)
    e, n = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n
    top = v[:, 1] - 10.0 > -1e-6
    on_path = top & (n > out + 0.5) & (e > 118) & (e < 124)
    assert on_path.sum() >= 4 and v[on_path, 1].min() == pytest.approx(10.0 + streets.LIFT_PAVED_M, abs=1e-6)
    at_end = top & (np.abs(e - 120) < 1e-3) & (n > 100 + half) & (n < out)
    assert at_end.sum() >= 2 and v[at_end, 1].max() == pytest.approx(10.0 + streets.LIFT_CARRIAGEWAY_M, abs=1e-6)


def test_what_a_building_faces_is_not_cut_at_the_region_edge():
    """A road just across the seam must still count as the street a house faces (doors near seams)."""
    across = road(1, [(-50, 205), (250, 205)])                     # 5 m north of the region's north edge
    drive = Way(2, {"highway": "service"}, [(50.0, 150.0), (50.0, 190.0)])
    plan = streets.plan([across, drive], [], [], region())
    assert plan.carriageway.intersection(shapely.box(0, 201, 200, 210)).is_empty    # drawn by the neighbour
    assert plan.roads_near.contains(Point(100, 205))                                 # but faced from here
    assert plan.public_near.contains(Point(100, 205)) and not plan.public_near.contains(Point(50, 170))


class _Level:
    def sample(self, e, n):
        return 10.0 + 0 * np.asarray(e, float) + 0 * np.asarray(n, float)


class _Cutting:
    """A road cut into a hillside: level ground to n = 103.5, then a bank climbing 1 m per metre north, which the 2 m
    grid draws inside the road's north pavement band (Rocks Road, #40)."""

    def sample(self, e, n):
        return 10.0 + np.clip(np.asarray(n, float) - 103.5, 0, None) + 0 * np.asarray(e, float)


def _kerb_heights(plan, surface, e, n):
    """(distance to the carriageway, drawn ground at its nearest point) for points (e, n)."""
    lines = shapely.shortest_line(plan.roads_near.boundary, shapely.points(e, n))
    k = shapely.get_coordinates(shapely.get_point(lines, 0))
    return shapely.length(lines), surface.sample(k[:, 0], k[:, 1])


def test_a_pavement_does_not_climb_the_bank_of_a_cutting():
    """#40: draped on the drawn ground, the north pavement climbed the bank in a sawtooth of paving up to a metre
    high. Now it rises from its kerb no faster than PAVEMENT_CROSSFALL (plus PAVEMENT_RISE_M), the bank covering its
    back edge; the south pavement, on level ground, is draped as before, and no skirt hangs upward into the bank."""
    r = region()
    surface = meshes.TerrainSurface(r, _Cutting())
    plan = streets.plan([road(1, [(-50, 99.3), (250, 100.9)])], [], [], r)  # askew to the grid, as Rocks Road
    draped = streets.surface_mesh(plan.paved, r, surface, streets.LIFT_PAVED_M, "paving")
    held = streets.surface_mesh(plan.paved, r, surface, streets.LIFT_PAVED_M, "paving", kerb=plan.roads_near)
    for mesh, climbs in ((draped, True), (held, False)):
        up, _ = _top_and_side(mesh)
        v = mesh.vertices[np.unique(mesh.faces[up])]
        e, n = _bng(r, v)
        d, kz = _kerb_heights(plan, surface, e, n)
        over = v[:, 1] - streets.LIFT_PAVED_M - (kz + streets.PAVEMENT_RISE_M + streets.PAVEMENT_CROSSFALL * d)
        assert (over.max() > 0.5) if climbs else (over.max() < 1e-6)
    up, side = _top_and_side(held)
    v = held.vertices[np.unique(held.faces[up])]
    e, n = _bng(r, v)
    south = n < 98
    assert south.sum() > 50 and v[south, 1] == pytest.approx(surface.sample(e[south], n[south]) + streets.LIFT_PAVED_M)
    assert (held.face_normals[:, 1] > -0.1).all()  # nothing faces down: no skirt from a covered edge up into the bank


class _Bank(_Cutting):
    """The cutting's bank at 1:3, which grading can draw back from the pavement within GRADE_MAX_M."""

    def sample(self, e, n):
        return 10.0 + np.clip(np.asarray(n, float) - 103.5, 0, None) / 3 + 0 * np.asarray(e, float)


def _graded(r, ground, roads, world=None):
    """(plan, the ungraded and the graded surface, and their grids carried 20 m past the edge) over `ground`."""
    plan = streets.plan(roads, [], [], r)
    surface = meshes.TerrainSurface(r, ground)
    grid = meshes.TerrainSurface(r, ground, margin_m=20.0)
    Z = streets.graded(grid, plan, surface, world)
    graded = meshes.TerrainSurface(r, ground)
    i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
    graded.Z = Z[i0:i0 + surface.Z.shape[0], j0:j0 + surface.Z.shape[1]]
    return plan, surface, graded, grid.Z, Z


def test_the_ground_is_graded_down_to_a_pavement_so_no_bank_covers_it():
    """#40 (D58): with the bank of a cutting drawn inside the pavement's band, D52 let it cover the pavement's back
    edge, which then zigzagged across the paving along the terrain's triangles at Rocks Road. Now the ground under
    and just behind the pavement is lowered to it (at most GRADE_MAX_M): the whole pavement shows, its kerb heights
    unchanged, and the carriageway's own ground stays where it was."""
    r = region()
    _, _, _, Z0, Z = _graded(r, _Cutting(), [road(1, [(-50, 99.3), (250, 100.9)])])  # 1:1, too steep to grade all
    assert (Z <= Z0 + 1e-12).all() and (Z0 - Z).max() == pytest.approx(streets.GRADE_MAX_M)
    plan, surface, graded, Z0, Z = _graded(r, _Bank(), [road(1, [(-50, 99.3), (250, 100.9)])])
    assert (Z <= Z0 + 1e-12).all() and 0.3 < (Z0 - Z).max() < streets.GRADE_MAX_M
    E, N = np.meshgrid(np.arange(-20, 221, 2.0), np.arange(-20, 221, 2.0))
    on_road = shapely.contains_xy(plan.roads_near, E, N)
    assert (Z[on_road] == Z0[on_road]).all()
    mesh = streets.surface_mesh(plan.paved, r, graded, streets.LIFT_PAVED_M, "paving", kerb=plan.roads_near,
                                kerb_ground=surface)
    up, _ = _top_and_side(mesh)
    tri = mesh.triangles[up]
    pts = np.vstack([tri.mean(axis=1), tri.reshape(-1, 3)])
    e, n = _bng(r, pts)
    inside = (e > 1) & (e < 199)
    assert (pts[inside, 1] - graded.sample(e[inside], n[inside]) >= streets.SHOW_M - 0.01).all()
    # Behind its back edge the ground goes only as far down as the pavement needs (D61), not all the way to VERGE_M
    # over the pavement's ground at its nearest point.
    walk = streets.pavements(plan)
    behind = ~shapely.contains_xy(walk, E, N) & (Z < Z0 - 1e-3) & (E > 0) & (E < 200)
    edge = shapely.get_coordinates(shapely.get_point(shapely.shortest_line(walk, shapely.points(E[behind],
                                                                                                N[behind])), 0))
    verge = streets._kerb_cap(edge, plan.roads_near, surface) + streets.VERGE_M
    assert behind.sum() > 50 and (Z[behind] > verge + 0.1).sum() > 50


class _Terrace:
    """Two streets on two levels (#65): the upper at 12 m up to n = 103, a grass bank down to 10 m at n = 104.5, the
    lower street and its pavement beyond."""

    def sample(self, e, n):
        return 12.0 - 2.0 * np.clip((np.asarray(n, float) - 103.0) / 1.5, 0, 1) + 0 * np.asarray(e, float)


def test_grading_lowers_no_road_below_where_it_was():
    """#65 (D61): D58 lowered the grass between two streets on two levels towards the lower one's pavement, and the
    upper street's edge sagged with it (0.84 m in the town centre). A corner of a terrain triangle that holds a
    carriageway now goes no lower than that carriageway's lowest point in the triangle was."""
    r = region()
    upper = road(1, [(-50, 100), (250, 100)], sidewalk="no")
    lower = road(2, [(-50, 109.5), (250, 109.5)], sidewalk="right")  # its pavement faces the upper street
    plan, surface, graded, Z0, Z = _graded(r, _Terrace(), [upper, lower])
    # The corners at n = 104 stand behind the lower street's pavement (back edge n = 104.75, ground 10 m) more than
    # GRADE_MAX_M / 2 over it, in triangles that hold the upper street's carriageway (to n = 102.75): D58 lowered
    # them, and that edge with them.
    row = np.arange(-20, 221, 2.0) == 104
    assert (Z0[row] > 10.5).all() and (Z[row] == Z0[row]).all()
    v, _ = streets.conform(plan.carriageway, r)
    assert (graded.sample(v[:, 0], v[:, 1]) >= surface.sample(v[:, 0], v[:, 1]) - 1e-9).all()


def test_grading_leaves_no_path_steeper_than_it_was_or_than_the_limit():
    """#65 (D61): D58 lowered a corner a path shares with a graded pavement by up to GRADE_MAX_M and left the next one
    as it was, tilting paths by up to 59 deg. Now no terrain triangle that holds a path (paving further than
    KERB_REACH_M from a carriageway) is graded steeper than PATH_SLOPE_MAX or than it was."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 100.9)])
    path = Way(2, {"highway": "footway"}, [(101.0, 103.0), (99.0, 140.0)])  # off the pavement, up the 1:1 bank
    plan, surface, graded, Z0, Z = _graded(r, _Cutting(), [lane, path])
    beyond = plan.paved.difference(plan.roads_near.buffer(streets.KERB_REACH_M))
    v, f = streets.conform(beyond, r)
    assert len(f) > 20

    def slope(ground):
        t = np.dstack([v[f], ground.sample(v[:, 0], v[:, 1])[f]])
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return np.hypot(nrm[:, 0], nrm[:, 1]) / np.abs(nrm[:, 2])

    assert (slope(graded) <= np.maximum(slope(surface), streets.PATH_SLOPE_MAX) + 1e-6).all()
    assert (Z0 - Z).max() > 0.5  # the pavement beside it is still graded


def test_both_sides_of_a_seam_grade_a_path_climbing_across_it_alike(monkeypatch):
    """D61: a path's slope limit works round by round (_no_steeper), at most PATH_ROUNDS triangles from where it
    starts, so where a path climbs the bank across a seam both regions still grade the seam's vertices alike."""
    west, east = region(), Region(id="e", name="e", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300,
                                  origin_n=100, mesh_spacing_m=2.0)
    roads = [road(1, [(-50, 99.3), (450, 102.9)]), Way(2, {"highway": "footway"}, [(199.0, 104.0), (201.0, 140.0)])]
    _, _, gw, _, _ = _graded(west, _Cutting(), roads)
    _, _, ge, _, _ = _graded(east, _Cutting(), roads)
    assert np.abs(gw.Z[:, -1] - ge.Z[:, 0]).max() < 1e-9
    monkeypatch.setattr(streets, "PATH_SLOPE_MAX", 10.0)
    _, _, loose, _, _ = _graded(west, _Cutting(), roads)
    assert np.abs(loose.Z[:, -1] - gw.Z[:, -1]).max() > 0.5  # the limit holds the seam's own vertices


def test_grading_leaves_the_worlds_edge_and_the_ground_past_it_as_they_were():
    """#65 (D61): the surround meets the world's outer edge at the ungraded heights (D41), so grading stops inside it."""
    r = region()
    lane = [road(1, [(-50, 99.3), (250, 100.9)])]
    world = shapely.box(0, 0, 200, 200)  # this region alone
    _, _, _, Z0, Z = _graded(r, _Cutting(), lane, world)
    _, _, _, _, Zall = _graded(r, _Cutting(), lane)
    E, N = np.meshgrid(np.arange(-20, 221, 2.0), np.arange(-20, 221, 2.0))
    inside = shapely.contains_xy(world, E, N)
    assert (Z[~inside] == Z0[~inside]).all() and (Zall[~inside] < Z0[~inside] - 0.1).any()
    assert (Z[inside] == Zall[inside]).all()


def test_both_sides_of_a_seam_grade_its_ground_alike():
    """D58: each region grades its grid carried past its edge from the streets it sees there and the ungraded ground,
    so the two grade the vertices on their seam to the same heights."""
    west, east = region(), Region(id="e", name="e", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300,
                                  origin_n=100, mesh_spacing_m=2.0)
    lane = [road(1, [(-50, 99.3), (450, 102.9)])]
    _, _, gw, _, _ = _graded(west, _Cutting(), lane)
    _, _, ge, _, _ = _graded(east, _Cutting(), lane)
    assert np.abs(gw.Z[:, -1] - ge.Z[:, 0]).max() < 1e-9 and (gw.Z[:, -1] < _Cutting().sample(200, gw.ns) - 0.1).any()


class _Hillside:
    """Ground climbing north at `rise` per metre everywhere: a road along it slopes across, as Belmont Road does
    (#19)."""

    def __init__(self, rise):
        self.rise = rise

    def sample(self, e, n):
        return 10.0 + self.rise * (np.asarray(n, float) - 100.0) + 0.02 * np.asarray(e, float)


def _levelled(r, ground, roads, world=None):
    """(plan, the grid carried 20 m past the edge, its heights levelled, and the region's surface on them)."""
    plan = streets.plan(roads, [], [], r)
    grid = meshes.TerrainSurface(r, ground, margin_m=20.0)
    Z = streets.levelled(grid, plan, world)
    level = meshes.TerrainSurface(r, ground)
    i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
    level.Z = Z[i0:i0 + level.Z.shape[0], j0:j0 + level.Z.shape[1]]
    return plan, grid, Z, level


def _across_along(plan, r, surface, way):
    """Each conformed carriageway face's slope across and along `way` (a straight road), and its area."""
    v, f = streets.conform(plan.carriageway, r)
    t = np.dstack([v[f], surface.sample(v[:, 0], v[:, 1])[f]])
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    g = -nrm[:, :2] / nrm[:, 2:3]
    d = np.diff(np.asarray(way.coords), axis=0)[0]
    d /= np.linalg.norm(d)
    area = 0.5 * np.abs(nrm[:, 2])
    return np.abs(g @ np.array([-d[1], d[0]])), np.abs(g @ d), area


def test_a_carriageway_on_a_hillside_is_levelled_across_but_still_climbs_along():
    """#19: a road's edge lay on the 2 m grid's bank wherever OSM draws it off the LIDAR's flat strip, or wider than it
    is: 7,420 m^2 of carriageway steeper than 15 deg, 92 % of it across the road. Each corner of a terrain triangle
    that holds carriageway now goes to the ground at the nearest point of the road's centreline: level across, and
    along it as steep as the ground is there."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])  # askew to the grid
    ground = _Hillside(0.2)
    plan = streets.plan([lane], [], [], r)
    across0, _, area = _across_along(plan, r, meshes.TerrainSurface(r, ground), lane)
    assert (across0 > 0.15).all()
    plan, grid, Z, level = _levelled(r, ground, [lane])
    across, along, area = _across_along(plan, r, level, lane)
    assert area.sum() > 1000 and across.max() < 1e-6
    d = np.array([300.0, 4.8]) / np.hypot(300.0, 4.8)
    assert along == pytest.approx(np.full(len(along), abs(0.02 * d[0] + 0.2 * d[1])), abs=1e-6)
    assert (Z - grid.Z <= streets.LEVEL_MAX_M + 1e-12).all() and (grid.Z - Z <= streets.LEVEL_CUT_MAX_M + 1e-12).all()
    assert (Z > grid.Z + 0.3).any() and (Z < grid.Z - 0.3).any()  # a cut on the high side, a fill on the low one


def test_levelling_moves_the_ground_at_most_its_limit_and_leaves_the_worlds_edge():
    """#19: on a hillside steeper than the limit allows, a carriageway's ground is raised by at most LEVEL_MAX_M and
    cut by at most LEVEL_CUT_MAX_M (#75); outside the world (the surround meets its edge at the ungraded heights, D41)
    it stays as it was."""
    r = region()
    lane = [road(1, [(-50, 99.3), (250, 104.1)])]
    _, grid, Z, _ = _levelled(r, _Hillside(1.0), lane)
    assert (Z - grid.Z).max() == pytest.approx(streets.LEVEL_MAX_M)
    assert (grid.Z - Z).max() == pytest.approx(streets.LEVEL_CUT_MAX_M)
    world = shapely.box(0, 0, 200, 200)
    _, grid, Zw, _ = _levelled(r, _Hillside(1.0), lane, world)
    E, N = np.meshgrid(grid.es, grid.ns)
    inside = shapely.contains_xy(world, E, N)
    assert (Zw[~inside] == grid.Z[~inside]).all() and (Z[~inside] != grid.Z[~inside]).any()
    assert (Zw[inside] == Z[inside]).all()


def test_a_pavement_beside_a_levelled_carriageway_keeps_its_kerb():
    """#19: the pavements' kerb heights are read from the levelled ground, so on both sides the pavement stands KERB_M
    over the road at the kerb and rises from it no faster than PAVEMENT_CROSSFALL: the high side's ground is graded
    down to it (D58, D61), the low side's lies level with the road as far as the levelling reaches."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    plan, grid, Z, level = _levelled(r, _Hillside(0.2), [lane])
    kerb_ground = copy.copy(grid)
    kerb_ground.Z = Z
    graded = streets.graded(kerb_ground, plan, kerb_ground)
    surface = meshes.TerrainSurface(r, _Hillside(0.2))
    i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
    surface.Z = graded[i0:i0 + surface.Z.shape[0], j0:j0 + surface.Z.shape[1]]
    kerb = plan.roads_near.boundary
    pts = np.asarray(shapely.segmentize(kerb, 0.5).coords) if kerb.geom_type == "LineString" else np.vstack(
        [np.asarray(shapely.segmentize(g, 0.5).coords) for g in kerb.geoms])
    pts = pts[(pts[:, 0] > 10) & (pts[:, 0] < 190)]
    mid = (99.3 + 104.1) / 2 + 4.8 / 300 * (pts[:, 0] - 100)  # the centreline's northing at each point
    out = np.sign(pts[:, 1] - mid)[:, None] * np.array([0.0, 0.5])  # 0.5 m out, near enough square to the road
    q_in, q_out = pts - out, pts + out
    road_top = surface.sample(q_in[:, 0], q_in[:, 1]) + streets.LIFT_CARRIAGEWAY_M
    cap = streets._kerb_cap(q_out, plan.roads_near, kerb_ground)
    pave_top = np.minimum(surface.sample(q_out[:, 0], q_out[:, 1]), cap) + streets.LIFT_PAVED_M
    assert len(pts) > 500
    assert (pave_top - road_top == pytest.approx(np.full(len(pts), streets.KERB_M), abs=0.04))


def _kerb_steps(r, ground, lane, floor_lines=(), spare=None, walls=None):
    """The kerb's height every 0.5 m along the north (left) kerb of straight `lane`, 10 m in from the region's edge:
    the pavement's top 0.5 m out less the road's top 0.5 m in, as build.py draws them on the shaped ground, the
    pavement capped from the levelled kerb."""
    plan = streets.plan([lane], [], [], r, floor_lines=floor_lines)
    grid = meshes.TerrainSurface(r, ground, margin_m=20.0)
    level, shaped = streets.shape(grid, plan, spare=spare, walls=walls)
    kerb_ground, surface = copy.copy(grid), meshes.TerrainSurface(r, ground)
    kerb_ground.Z = level
    i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
    surface.Z = shaped[i0:i0 + surface.Z.shape[0], j0:j0 + surface.Z.shape[1]]
    a, b = np.asarray(lane.coords, float)[[0, -1]]
    t = (b - a) / np.linalg.norm(b - a)
    nrm = np.array([-t[1], t[0]])
    pts = a + np.arange(0.0, np.linalg.norm(b - a), 0.5)[:, None] * t + meshes.road_width(lane) / 2 * nrm
    pts = pts[(pts[:, 0] > r.min_e + 10) & (pts[:, 0] < r.max_e - 10)]
    q_in, q_out = pts - 0.5 * nrm, pts + 0.5 * nrm
    road_top = surface.sample(*q_in.T) + streets.LIFT_CARRIAGEWAY_M
    pave_top = np.minimum(surface.sample(*q_out.T), streets._kerb_cap(q_out, plan.roads_near, kerb_ground))
    return pave_top + streets.LIFT_PAVED_M - road_top


def _swing(step):
    """The kerb's largest swing within any 2 m (5 points 0.5 m apart)."""
    windows = np.lib.stride_tricks.sliding_window_view(step, 5)
    return float((windows.max(axis=1) - windows.min(axis=1)).max())


class _BankBeside:
    """Ground climbing 0.02 per metre east, and from `inside` m inside `lane`'s north kerb a bank climbing `rise` per
    metre away from it: a road cut into a hillside askew to the grid, and drawn a little into its bank (Eastbourne Road
    N, #75)."""

    def __init__(self, lane, rise, inside):
        (a, b), self.rise = np.asarray(lane.coords, float)[[0, -1]], rise
        self.a, self.t = a, (b - a) / np.linalg.norm(b - a)
        self.kerb = meshes.road_width(lane) / 2 - inside

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        out = -(e - self.a[0]) * self.t[1] + (n - self.a[1]) * self.t[0]  # north of the centreline
        return 10.0 + 0.02 * e + self.rise * np.clip(out - self.kerb, 0, None)


def test_a_bank_over_the_street_is_cut_down_to_it_and_its_kerb_runs_straight(monkeypatch):
    """#75: where a bank climbed more than LEVEL_MAX_M over the street within the triangles that hold its carriageway
    and pavements, those corners stayed up: the road's edge, its kerb and the pavement tilted up to them on the 2 m grid
    (Eastbourne Road N 547994/119807: the kerb's height swung from 0.05 to 0.48 m within a few metres). On open ground
    they are now cut down to the street's level by up to LEVEL_CUT_MAX_M: the kerb on the bank's side stands KERB_M
    over the road all along."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])  # askew to the grid
    ground = _BankBeside(lane, 0.6, 1.0)
    step = _kerb_steps(r, ground, lane)
    assert len(step) > 300
    assert step == pytest.approx(np.full(len(step), streets.KERB_M), abs=0.02)
    assert _swing(step) < 0.02
    monkeypatch.setattr(streets, "LEVEL_CUT_MAX_M", streets.LEVEL_MAX_M)  # as before #75: held up by the bank
    assert np.abs(_kerb_steps(r, ground, lane) - streets.KERB_M).max() > 0.07


def _limit(d, hold):
    """The deeper cut's limit at distance `d` (m) from what holds it, as streets._cut_limit sets it."""
    share = np.clip((d - hold) / streets.TAPER_M, 0, 1)
    return streets.LEVEL_MAX_M + (streets.LEVEL_CUT_MAX_M - streets.LEVEL_MAX_M) * share


def test_the_deeper_cut_spares_buildings_water_and_sunken_lanes():
    """#75: the cut past LEVEL_MAX_M is for open ground only. Against a building's wall (`walls`), under it or by water
    (`spare`), within HOLD_M of those, and within a cell of a sunken lane with no room for its pavements
    (Streets.no_room, #85), the ground is cut by at most LEVEL_MAX_M, as before: a deeper cut there would lower a
    house's floor, or notch a bank no pavement runs along (D58). Past that the limit grows to LEVEL_CUT_MAX_M over
    TAPER_M."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    ground = _Hillside(0.3)
    plan = streets.plan([lane], [], [], r)
    grid = meshes.TerrainSurface(r, ground, margin_m=20.0)
    free = streets.levelled(grid, plan)
    assert (grid.Z - free).max() > streets.LEVEL_MAX_M + 0.5
    for flags in ("walls", "spare"):
        held = streets.levelled(grid, plan, **{flags: np.ones(grid.Z.shape, bool)})
        assert (grid.Z - held).max() == pytest.approx(streets.LEVEL_MAX_M)
    # a house front (columns e = 90-100): held within HOLD_M, then the limit grows over TAPER_M
    E, N = np.meshgrid(grid.es, grid.ns)
    house = (E >= 90) & (E <= 100)
    held = streets.levelled(grid, plan, walls=house)
    d = np.maximum(90 - E, E - 100).clip(0)
    assert ((grid.Z - held) <= _limit(d, streets.HOLD_M) + 1e-9).all()
    assert (grid.Z - held)[d <= streets.HOLD_M].max() == pytest.approx(streets.LEVEL_MAX_M)
    far = (d > streets.HOLD_M + streets.TAPER_M) & (E > 20) & (E < 180)
    assert (grid.Z - held)[far].max() > streets.LEVEL_MAX_M + 0.5
    assert (held[far] == free[far]).all()
    # a sunken lane's no-room strip (e = 60 to 140): held within a cell of it
    half = meshes.road_width(lane) / 2
    floor = [[60.0, 99.3 + 4.8 * 110 / 300], [140.0, 99.3 + 4.8 * 190 / 300]]
    narrow = {"ways": [1], "floor": floor, "floor_width_m": 2 * half + 1.0}
    plan = streets.plan([lane], [], [], r, floor_lines=[narrow])
    assert not plan.no_room.is_empty
    sunk = streets.levelled(grid, plan)
    d = shapely.distance(plan.no_room, shapely.points(E, N))
    assert ((grid.Z - sunk) <= _limit(d, 2 * np.sqrt(2)) + 1e-9).all()
    assert (grid.Z - sunk)[d <= 2 * np.sqrt(2)].max() == pytest.approx(streets.LEVEL_MAX_M)
    far = (d > 2 * np.sqrt(2) + streets.TAPER_M) & (E > 20) & (E < 180)
    assert (grid.Z - sunk)[far].max() > streets.LEVEL_MAX_M + 0.5  # the rest is cut deeper
    assert (sunk[far] == free[far]).all()


def test_the_deeper_cut_moves_no_ground_a_building_or_water_stands_on(monkeypatch):
    """#75: the corners of a building's, water's or a deck's triangles (`walls`, `spare`) stand where levelling with
    the cut held to LEVEL_MAX_M puts them: a deeper cut nearby moved them through the kerbs' caps, the paths' slopes and
    the banks (hempstead, before HOLD_M: a house's ground by 0.61 m, a door's by 0.12 m). The rest takes the deeper
    cut."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    plan = streets.plan([lane], [], [], r)
    grid = meshes.TerrainSurface(r, _BankBeside(lane, 0.6, 1.0), margin_m=20.0)
    E, _ = np.meshgrid(grid.es, grid.ns)
    walls, spare = (E > 60) & (E < 90), (E > 120) & (E < 140)
    _, deep = streets.shape(grid, plan, spare=spare, walls=walls)
    monkeypatch.setattr(streets, "LEVEL_CUT_MAX_M", streets.LEVEL_MAX_M)
    _, held = streets.shape(grid, plan, spare=spare, walls=walls)
    assert (deep[walls | spare] == held[walls | spare]).all()
    assert (deep[~(walls | spare)] < held[~(walls | spare)] - 0.3).any()


def test_the_deeper_cut_tapers_in_where_a_hold_ends(monkeypatch):
    """#75 (review): the cut's limit jumped from LEVEL_MAX_M to LEVEL_CUT_MAX_M within a cell where a hold ended, and
    the kerb swung there (Snatts Road 546795/121658, past a no-room strip's end: 0.04 -> 0.34 m). The limit now grows
    over TAPER_M: past the end of a sunken lane's strip, the kerb passes from the held stretch's height to KERB_M with
    a third less swing. (It still swings: the held stretch is as main's, off KERB_M by up to 0.16 m here.)"""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    ground = _BankBeside(lane, 0.8, 1.0)
    half = meshes.road_width(lane) / 2
    floor = [[60.0, 99.3 + 4.8 * 110 / 300], [100.0, 99.3 + 4.8 * 150 / 300]]  # along the lane, e = 60 to 100
    narrow = {"ways": [1], "floor": floor, "floor_width_m": 2 * half + 1.0}
    tapered = _swing(_kerb_steps(r, ground, lane, floor_lines=[narrow]))
    monkeypatch.setattr(streets, "TAPER_M", 1e-6)  # the limit jumping, as the first version
    jumped = _swing(_kerb_steps(r, ground, lane, floor_lines=[narrow]))
    assert jumped > 0.15 and tapered < 0.75 * jumped


def test_both_sides_of_a_seam_level_its_ground_alike():
    """#19: each region levels its grid carried past its edge from the centrelines it sees there and the ungraded
    ground, so the two level the vertices on their seam to the same heights."""
    west, east = region(), Region(id="e", name="e", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300,
                                  origin_n=100, mesh_spacing_m=2.0)
    lane = [road(1, [(-50, 99.3), (450, 112.9)]), road(2, [(150, 20), (260, 190)], highway="tertiary")]
    _, _, _, lw = _levelled(west, _Hillside(0.3), lane)
    _, _, _, le = _levelled(east, _Hillside(0.3), lane)
    assert np.abs(lw.Z[:, -1] - le.Z[:, 0]).max() < 1e-9
    assert np.abs(lw.Z[:, -1] - _Hillside(0.3).sample(200, lw.ns)).max() > 0.3


class _Slope:
    """Ground climbing 0.1 per metre east and 0.2 per metre north: a T-junction on a hillside."""

    def sample(self, e, n):
        return 10.0 + 0.1 * np.asarray(e, float) + 0.2 * (np.asarray(n, float) - 100.0)


def test_where_two_streets_meet_their_level_passes_smoothly_from_one_to_the_other(monkeypatch):
    """#19: each street is levelled to its own centreline's height, and two that meet differ a few metres from where
    they do. Taking the nearest centreline's alone stepped the ground wherever the nearest changed (299 m^2 of
    carriageway newly steeper than 15 deg in the eight regions, mostly at junctions); a blend of the centrelines within
    LEVEL_BLEND_M of the nearest passes from one to the other with no step (119 m^2)."""
    r = region()
    plan = streets.plan([road(1, [(-50, 100), (250, 100)]), road(2, [(100, 100), (100, 250)])], [], [], r)
    grid = meshes.TerrainSurface(r, _Slope(), margin_m=20.0)
    segs, ids = streets._segments(plan.centrelines)
    across = np.linspace([108.0, 102.0], [102.0, 108.0], 601)  # 1 cm steps across where the nearest one changes
    level = streets._street_level(grid, across, segs, ids)
    assert np.abs(np.diff(level)).max() < 0.01
    monkeypatch.setattr(streets, "LEVEL_BLEND_M", 1e-6)
    assert np.abs(np.diff(streets._street_level(grid, across, segs, ids))).max() > 0.2


def test_levelling_leaves_no_path_steeper_than_it_was_or_than_the_limit():
    """#19, as D61 for grading: a path off a levelled street's pavement keeps its slope, or SHAPE_PATH_SLOPE."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    path = Way(2, {"highway": "footway"}, [(101.0, 108.0), (99.0, 140.0)])  # off the north pavement, up the hill
    plan, grid, Z, level = _levelled(r, _Hillside(0.9), [lane, path])
    beyond = plan.paved.difference(plan.roads_near.buffer(streets.KERB_REACH_M))
    v, f = streets.conform(beyond, r)
    assert len(f) > 20

    def slope(ground):
        t = np.dstack([v[f], ground.sample(v[:, 0], v[:, 1])[f]])
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return np.hypot(nrm[:, 0], nrm[:, 1]) / np.abs(nrm[:, 2])

    assert (slope(level) <= np.maximum(slope(meshes.TerrainSurface(r, _Hillside(0.9))), streets.SHAPE_PATH_SLOPE)
            + 1e-6).all()
    assert np.abs(Z - grid.Z).max() > 0.5


def _driveway_and_footway(side=-1.0, gap=2.75, **drive_tags):
    """A driveway askew to the grid and a footway along it `gap` m off its edge, downhill (side -1) or up (+1) on a
    _Hillside, as footpath 440496148 runs beside driveway 714065396 (harlands 548109/119788: 5.4 m between them)."""
    drive = road(1, [(-50, 99.3), (250, 104.1)], highway="service", service="driveway", **drive_tags)
    off = side * (meshes.ROAD_WIDTH_M["service"] / 2 + gap + meshes.ROAD_WIDTH_M["footway"] / 2)
    foot = Way(2, {"highway": "footway"}, [(-50, 99.3 + off), (250, 104.1 + off)])
    return drive, foot


def test_paving_beside_a_driveway_alone_is_a_path_not_its_pavement():
    """#90: a driveway has no pavement of its own unless OSM tags one, so paving beside it alone is a path (`pavements`
    leaves it out: not levelled with it, graded or capped at its kerb); beside a road, another service way, or a
    driveway tagged with a sidewalk, it is a pavement as before."""
    r = region()
    drive, foot = _driveway_and_footway()
    plan = streets.plan([drive, foot], [], [], r)
    assert plan.paved.area > 200 and streets.pavements(plan).is_empty
    assert not streets.kerbed(drive) and streets.kerbed(road(3, drive.coords))
    assert streets.kerbed(road(3, drive.coords, highway="service")) and streets.kerbed(
        road(3, drive.coords, highway="service", service="parking_aisle"))
    assert streets.kerbed(road(3, drive.coords, service="driveway"))  # a residential road so tagged: its bands
    assert streets.kerbed(road(3, drive.coords, highway="service", service="driveway", sidewalk="left"))
    assert not streets.kerbed(road(3, drive.coords, highway="service", service="driveway", sidewalk="no"))

    def within_reach(plan):  # all paving within KERB_REACH_M of any carriageway, as before #90
        return plan.paved_near.intersection(plan.roads_near.buffer(streets.KERB_REACH_M - 0.01, quad_segs=4)).area

    plan = streets.plan([road(1, drive.coords), foot], [], [], r)  # a residential road: its bands and the footway
    assert streets.pavements(plan).area == pytest.approx(within_reach(plan), rel=1e-9)
    plan = streets.plan([road(1, drive.coords, highway="service"), foot], [], [], r)  # an estate's service road
    assert streets.pavements(plan).area == pytest.approx(within_reach(plan), rel=1e-9) and within_reach(plan) > 50
    drive, foot = _driveway_and_footway(gap=1.0, sidewalk="separate")  # its sidewalk is mapped as its own way
    assert streets.kerbed(drive)
    plan = streets.plan([drive, foot], [], [], r)
    assert streets.pavements(plan).area == pytest.approx(within_reach(plan), rel=1e-9) and within_reach(plan) > 100
    # where a driveway leaves a public road, the road's pavement round the driveway's mouth stays a pavement
    lane = road(3, [(-50, 60.0), (100.0, 60.0), (250, 60.0)])  # a node at the mouth: its corners are rounded
    mouth = road(4, [(100.0, 60.0), (100.0, 150.0)], highway="service", service="driveway")
    path = Way(5, {"highway": "footway"}, [(103.5, 60.0), (103.5, 150.0)])  # along the driveway, off the pavement
    plan = streets.plan([lane, mouth, path], [], [], r)
    walk = streets.pavements(plan)
    bands = plan.paved_near.intersection(box(-50, 0, 250, 60 + 2.75 + streets.PAVEMENT_M))
    assert walk.intersection(bands).area == pytest.approx(bands.area, rel=1e-9)
    assert walk.intersection(box(90, 72, 110, 150)).is_empty  # the path beside the driveway, past the road's reach
    # a driveway mapped along a road, over its edge: the road's own carriageway stays a kerb, its pavement a pavement
    lane = road(3, [(-50, 100.0), (250, 100.0)])
    along = road(4, [(-50, 101.5), (250, 101.5)], highway="service", service="driveway")
    plan = streets.plan([lane, along], [], [], r)
    bands = plan.paved_near.intersection(box(-50, 103.25, 250, 106))  # the north band, past the driveway's edge
    assert bands.area > 100 and streets.pavements(plan).intersection(bands).area == pytest.approx(bands.area, rel=1e-9)


@pytest.mark.parametrize("side", [-1.0, 1.0])
def test_a_footway_beside_a_driveway_keeps_its_own_ground(monkeypatch, side):
    """#90: footpath 440496148 runs 2.75 m from driveway 714065396's edge (harlands 548109/119788). Its edge within
    KERB_REACH_M made it the driveway's pavement: levelled with it, it was raised 0.55 m, and footway 417724171, leaving
    it, fell 0.98 m in its first 5 m, at up to 1:2. As a path it keeps its ground; and it is drawn on its ground, not
    capped at the driveway's kerb (uphill, the cap would have hidden it under the grass)."""
    r = region()
    drive, foot = _driveway_and_footway(side)
    ground = _Hillside(0.2)
    on = np.asarray(shapely.segmentize(foot.line().intersection(box(10, 0, 190, 200)), 0.5).coords)
    was = np.asarray(meshes.TerrainSurface(r, ground).sample(on[:, 0], on[:, 1]), float)

    def moved(level):
        return np.abs(np.asarray(level.sample(on[:, 0], on[:, 1]), float) - was).max()

    plan, grid, Z, level = _levelled(r, ground, [drive, foot])
    with monkeypatch.context() as m:
        m.setattr(streets, "kerbed", lambda way: True)  # as before #90: levelled with the driveway, as its pavement
        old = moved(_levelled(r, ground, [drive, foot])[3])
    assert np.abs(Z - grid.Z).max() > 0.3  # the driveway is levelled
    # the driveway's triangles reach under the footway's near edge, but no further (at 548109/119788: not at all)
    assert old > 0.9 and moved(level) < 0.1
    v, _ = streets.conform(plan.paved, r)
    assert np.isinf(streets.kerbside_cap(v, plan.roads_near, level, plan.kerbed_near)).all()
    assert np.isfinite(streets._kerb_cap(v, plan.roads_near, level)).any()  # which the cap alone would have capped
    parts, _ = streets.street_meshes(plan, r, level, [drive, foot], kerb_ground=level)  # as build.py draws it
    tops = {f"M_{m}" for m in streets.PAVED_MATERIALS.values()}  # the pavement's tops (#127)
    paving = [m for m in parts if m.visual.material.name in tops]
    assert paving
    pts = np.concatenate([m.vertices[m.faces[_top_and_side(m)[0]]].reshape(-1, 3) for m in paving])
    e, n = _bng(r, pts)
    assert pts[:, 1] - level.sample(e, n) == pytest.approx(streets.LIFT_PAVED_M, abs=1e-4)


def test_the_kerb_cap_is_as_before_wherever_every_carriageway_is_kerbed():
    """#90: kerbside_cap caps exactly as _kerb_cap does near a kerbed carriageway, its whole reach included (a vertex
    2.995 m from the kerb, inside _kerb_cap's KERB_REACH_M, is capped as before)."""
    r = region()
    plan = streets.plan([road(1, [(-50, 99.3), (250, 104.1)])], [], [], r)
    ground = meshes.TerrainSurface(r, _Hillside(0.2))
    v, _ = streets.conform(plan.paved, r)
    edge = np.array([[100.0, 101.7 + 2.75 + 2.995]])  # 2.995 m north of the kerb, near enough square to it
    for pts in (v, edge):
        assert streets.kerbside_cap(pts, plan.roads_near, ground, plan.kerbed_near) == pytest.approx(
            streets._kerb_cap(pts, plan.roads_near, ground))
    assert np.isfinite(streets.kerbside_cap(edge, plan.roads_near, ground, plan.kerbed_near)).all()


def test_the_open_ground_round_a_levelled_street_follows_it():
    """#19 (D66): levelling a street on a slope cuts its high side and fills its low one, and grading cuts behind the
    pavement, each within one 2 m cell: banks steeper than 45 deg along the street. The open ground round them now
    follows, BANK_ROUNDS cells out, no steeper than BANK_SLOPE along any edge (or than it was), no vertex further than
    the one it follows; the street's own surfaces keep their ground, and the world's edge its height."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    path = Way(2, {"highway": "footway"}, [(60.0, 115.0), (60.0, 160.0)])  # well off the street, up the hill
    world = shapely.box(-10, 0, 200, 200)
    plan, grid, Z, _ = _levelled(r, _Hillside(0.45), [lane, path], world)
    kerb_ground = copy.copy(grid)
    kerb_ground.Z = Z
    graded = streets.graded(kerb_ground, plan, kerb_ground, world)
    banked = streets.banked(graded, grid, plan, world)

    def steep(H):  # terrain triangles inside the region newly steeper than 45 deg
        za, zb, zc, zd = H[:-1, :-1], H[:-1, 1:], H[1:, :-1], H[1:, 1:]
        lower, upper = np.hypot((zb - za) / 2, (zd - zb) / 2), np.hypot((zd - zc) / 2, (zc - za) / 2)
        za, zb, zc, zd = grid.Z[:-1, :-1], grid.Z[:-1, 1:], grid.Z[1:, :-1], grid.Z[1:, 1:]
        lower0, upper0 = np.hypot((zb - za) / 2, (zd - zb) / 2), np.hypot((zd - zc) / 2, (zc - za) / 2)
        return int(((lower > 1) & (lower0 <= 1)).sum() + ((upper > 1) & (upper0 <= 1)).sum())

    assert steep(graded) > 100 and steep(banked) < steep(graded) / 5
    E, N = np.meshgrid(grid.es, grid.ns)
    street = shapely.contains_xy(shapely.union_all([plan.roads_near, streets.pavements(plan)]), E, N)
    assert street.sum() > 300 and (banked[street] == graded[street]).all()
    v, f = streets.conform(plan.paved.difference(plan.roads_near.buffer(streets.KERB_REACH_M)), r)

    def slope(H):
        ground = meshes.TerrainSurface(r, _Hillside(0.45))
        i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
        ground.Z = H[i0:i0 + ground.Z.shape[0], j0:j0 + ground.Z.shape[1]]
        t = np.dstack([v[f], ground.sample(v[:, 0], v[:, 1])[f]])
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return np.hypot(nrm[:, 0], nrm[:, 1]) / np.abs(nrm[:, 2])

    assert len(f) > 20 and (slope(banked) <= np.maximum(slope(graded), streets.PATH_SLOPE_MAX) + 1e-6).all()
    assert (banked[~shapely.contains_xy(world, E, N)] == grid.Z[~shapely.contains_xy(world, E, N)]).all()
    assert np.abs(banked - grid.Z).max() <= np.abs(graded - grid.Z).max() + 1e-9
    assert ((banked != graded) & ~street).sum() > 200  # it does move the open ground


def test_levelling_raises_no_ground_under_a_building_or_water():
    """#19 (D66), review: the fill on a street's low side rose against house fronts within a cell of the pavement, by
    up to LEVEL_MAX_M (166 buildings by more than 0.3 m; three front doors lost), and beside a stream. No corner of a
    terrain triangle that holds a building or water (`spared`) is raised now, by levelling or by the banks; the high
    side still cuts."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    edge = 99.3 + 2.4 - 2.75 - streets.PAVEMENT_M  # the south pavement's back edge, near e = 100
    house = Way(9, {"building": "house"}, [(90, edge - 9), (110, edge - 9), (110, edge - 0.3), (90, edge - 0.3),
                                           (90, edge - 9)])
    plan = streets.plan([lane], [house], [], r)
    grid = meshes.TerrainSurface(r, _Hillside(0.3), margin_m=20.0)
    spare = streets.spared(grid, house.polygon())
    assert spare.sum() > 20
    free, level = streets.shape(grid, plan)[1], streets.shape(grid, plan, spare=spare)
    assert (free[spare] > grid.Z[spare] + 0.3).any()  # without it, the fill rises against the house
    assert (level[0][spare] <= grid.Z[spare] + 1e-12).all() and (level[1][spare] <= grid.Z[spare] + 1e-12).all()
    assert (level[1] > grid.Z + 0.3).any() and (level[1] < grid.Z - 0.3).any()  # elsewhere it still fills and cuts
    # The ground along the house's walls, as a building reads it (meshes.building_meshes), does not rise either.
    walls = np.asarray(house.polygon().exterior.segmentize(0.5).coords)
    shaped, ground = copy.copy(grid), copy.copy(grid)
    shaped.Z = level[1]
    assert (shaped.sample(*walls.T) <= ground.sample(*walls.T) + 1e-9).all()
    # ...and `shape` ends with the banks: the open ground round the street follows it.
    kerb = copy.copy(grid)
    kerb.Z = level[0]
    unbanked = streets.graded(kerb, plan, kerb)
    assert (np.abs(level[1] - unbanked) > 0.1).sum() > 50


def test_levelling_raises_the_ground_against_a_house_front_but_never_under_it():
    """#73 (owner, 2026-12-08): where a house front stood within a cell of the pavement, the corners of the triangles
    holding its wall were spared, so the pavement fell to the house (harlands 547890/120506: 0.81 m under the road).
    Now only the vertices inside a footprint (`under`) are spared: the fill rises against the wall, the pavement stays
    level with the road, and nothing under the house rises. Against the wall (the corners of the triangles holding it,
    outside it: `walls`) the ground rises by at most WALL_RISE_M: raised 0.95 m against new-town w454072647, its
    floor (at the ground across its door) came too close to the eaves for a storey, and its door went."""
    r = region()
    lane = road(1, [(-50, 99.3), (250, 104.1)])
    edge = 99.3 + 2.4 - 2.75 - streets.PAVEMENT_M  # the south pavement's back edge, near e = 100
    house = Way(9, {"building": "house"}, [(90, edge - 9), (110, edge - 9), (110, edge - 0.3), (90, edge - 0.3),
                                           (90, edge - 9)])
    plan = streets.plan([lane], [house], [], r)
    grid = meshes.TerrainSurface(r, _Hillside(0.3), margin_m=20.0)
    inside, held = streets.under(grid, house.polygon()), streets.spared(grid, house.polygon())
    assert 0 < inside.sum() < held.sum()  # the wall's outer corners are no longer spared
    front = held & ~inside
    old = streets.shape(grid, plan, spare=held)[1]
    level, new = streets.shape(grid, plan, spare=inside, walls=front)
    assert (new[inside] <= grid.Z[inside] + 1e-12).all()  # nothing under the house rises
    assert (new[front] > old[front] + 0.1).any()  # the ground against the wall does
    # ...by at most WALL_RISE_M, in levelling and in the banks; without the cap it rose further here.
    assert (level[front] <= grid.Z[front] + streets.WALL_RISE_M + 1e-9).all()
    assert (new[front] <= grid.Z[front] + streets.WALL_RISE_M + 1e-9).all()
    assert (new[front] > grid.Z[front] + streets.WALL_RISE_M - 1e-6).any()  # the cap is reached
    uncapped = streets.shape(grid, plan, spare=inside)[1]
    assert (uncapped[front] > grid.Z[front] + streets.WALL_RISE_M + 0.1).any()
    # The south pavement in front of the house: no lower than the road beside it (it fell to the house before).
    pave = streets.pavements(plan).intersection(shapely.box(92, edge - 0.5, 108, edge + 3))
    pts = np.asarray(shapely.segmentize(pave.exterior if pave.geom_type == "Polygon" else pave.convex_hull.exterior,
                                        0.5).coords)
    road_z = _Hillside(0.3).sample(pts[:, 0], np.full(len(pts), 99.3 + 0.016 * (pts[:, 0] + 50)))
    surf_old, surf_new = copy.copy(grid), copy.copy(grid)
    surf_old.Z, surf_new.Z = old, new
    drop_old = (road_z - surf_old.sample(*pts.T)).max()
    drop_new = (road_z - surf_new.sample(*pts.T)).max()
    assert drop_new < drop_old - 0.1


def _flat_street():
    """A street on level ground (10 m) and its plan: a cut 2 m deep just past the north pavement's back edge, as
    grading cuts behind a pavement under a bank, and a path off that pavement across it."""
    r = region()
    lane = road(1, [(-50, 100.0), (250, 100.0)])
    path = Way(2, {"highway": "footway"}, [(150.0, 104.75), (150.0, 140.0)])
    plan = streets.plan([lane, path], [], [], r)
    grid = meshes.TerrainSurface(r, _Hillside(0.0), margin_m=20.0)
    grid.Z = np.full(grid.Z.shape, 10.0)
    Z = grid.Z.copy()
    cut = (np.abs(grid.ns - 108.0) < 0.1)[:, None] & np.ones(len(grid.es), bool)
    Z[cut] -= 2.0
    return r, plan, grid, Z, cut


def test_the_banks_keep_the_street_and_hold_a_path_to_its_slope():
    """#19 (D66), review: no corner of a carriageway's or a pavement's triangle moves with the banks, and a path that
    follows them ends up no steeper than SHAPE_PATH_SLOPE, or than it was."""
    r, plan, grid, Z, cut = _flat_street()
    banked = streets.banked(Z, grid, plan)
    keep = streets.spared(grid, shapely.union_all([plan.roads_near, streets.pavements(plan)]))
    assert keep.sum() > 300 and (banked[keep] == Z[keep]).all()
    E, N = np.meshgrid(grid.es, grid.ns)
    open_ground = ~keep & (N > 109) & (N < 111) & ~shapely.contains_xy(plan.paved_near.buffer(3), E, N)
    assert open_ground.sum() > 50 and (banked[open_ground] < Z[open_ground] - 0.5).all()  # the next row follows
    v, f = streets.conform(plan.paved.difference(plan.roads_near.buffer(streets.KERB_REACH_M)), r)

    def slope(H):
        ground = meshes.TerrainSurface(r, _Hillside(0.0))
        i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
        ground.Z = H[i0:i0 + ground.Z.shape[0], j0:j0 + ground.Z.shape[1]]
        t = np.dstack([v[f], ground.sample(v[:, 0], v[:, 1])[f]])
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return np.hypot(nrm[:, 0], nrm[:, 1]) / np.abs(nrm[:, 2])

    assert len(f) > 20 and slope(Z).max() > 0.9  # the cut already tilts the path where it crosses it
    assert (slope(banked) <= np.maximum(slope(Z), streets.SHAPE_PATH_SLOPE) + 1e-6).all()
    # Ground moved round the path as levelling and grading may leave it: here the banks alone would tilt it to 1.44.
    Z = grid.Z.copy()
    Z[[73, 64, 71, 71, 63, 68], [88, 89, 86, 90, 85, 80]] += [0.848, 2.116, 0.558, -1.439, 2.039, 0.057]
    assert (slope(streets.banked(Z, grid, plan)) <= np.maximum(slope(Z), streets.SHAPE_PATH_SLOPE) + 1e-6).all()


def _open_ground(Z0=10.0):
    """No streets, and a flat grid at Z0 (2 m cells, 20 m past the region's edge): the banks' own rules alone."""
    r = region()
    grid = meshes.TerrainSurface(r, _Hillside(0.0), margin_m=20.0)
    grid.Z = np.full(grid.Z.shape, Z0)
    return streets.plan([], [], [], r), grid


def test_the_banks_raise_no_spared_vertex():
    """#73 (test gap): a vertex in `spare` (under a building, or held by water or a deck) does not rise with the banks
    above where levelling and grading left it, though its neighbour was filled; without `spare` it would follow."""
    plan, grid = _open_ground()
    Z = grid.Z.copy()
    Z[60, :] += 2.0  # a row filled 2 m, as levelling fills a street's low side
    spare = np.zeros(Z.shape, bool)
    spare[61, 40:60] = True  # the next row, under a house for 40 m
    free, held = streets.banked(Z, grid, plan), streets.banked(Z, grid, plan, spare=spare)
    assert (free[61, 40:60] > Z[61, 40:60] + 0.5).all()  # it would follow the fill
    assert (held[spare] <= Z[spare] + 1e-12).all()
    assert (held[61, 70:90] > Z[61, 70:90] + 0.5).all()  # beside the house it still does


def test_the_banks_keep_a_natural_bank_as_steep_as_it_was():
    """#73 (test gap): the open ground follows a moved vertex no steeper than BANK_SLOPE along an edge, "or than it
    was": a vertex above a natural bank steeper than that moves only as far as the vertex below it (and keeps the
    bank), instead of being cut back to BANK_SLOPE."""
    plan, grid = _open_ground()
    grid.Z[61:, :] += 3.0  # a natural bank 3 m high across one 2 m cell: 1.5, steeper than BANK_SLOPE
    Z = grid.Z.copy()
    Z[60, :] -= 0.5  # the row below it cut 0.5 m
    banked = streets.banked(Z, grid, plan)
    assert np.allclose(banked[61, 20:100], grid.Z[61, 20:100] - 0.5)  # follows by as much, the bank kept
    assert 3.0 > streets.BANK_SLOPE * grid.spacing


def test_a_vertex_two_neighbours_pull_apart_goes_halfway(monkeypatch):
    """#73 (test gap): where a filled neighbour and a cut one each allow a vertex a range the other does not reach
    (lo > hi), it goes halfway between the two limits, not to either (np.clip would take the cut's)."""
    monkeypatch.setattr(streets, "BANK_ROUNDS", 1)  # one round: the limits as the vertex first meets them
    plan, grid = _open_ground()
    Z = grid.Z.copy()
    Z[:, 49] += 4.0  # a column filled 4 m
    Z[:, 51] -= 3.0  # and the next but one cut 3 m
    banked = streets.banked(Z, grid, plan)
    rise = streets.BANK_SLOPE * grid.spacing
    lo, hi = 14.0 - rise, 7.0 + rise  # from its west and east neighbours along the row (the diagonals allow more)
    assert lo > hi and np.allclose(banked[5:-5, 50], (lo + hi) / 2)


def test_the_banks_keep_a_path_as_grading_left_it():
    """#73 (test gap): the path rule's reference is the ground levelling and grading left (`banked`'s input), not the
    ground as it was: a path grading tilted across a cut may stay as tilted after the banks, and no more, rather than
    being flattened back to SHAPE_PATH_SLOPE against the untouched ground."""
    r, plan, grid, Z, cut = _flat_street()
    banked = streets.banked(Z, grid, plan)
    v, f = streets.conform(plan.paved.difference(plan.roads_near.buffer(streets.KERB_REACH_M)), r)

    def slope(H):
        ground = meshes.TerrainSurface(r, _Hillside(0.0))
        i0, j0 = int(round((r.min_n - grid.ns[0]) / 2)), int(round((r.min_e - grid.es[0]) / 2))
        ground.Z = H[i0:i0 + ground.Z.shape[0], j0:j0 + ground.Z.shape[1]]
        t = np.dstack([v[f], ground.sample(v[:, 0], v[:, 1])[f]])
        nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        return np.hypot(nrm[:, 0], nrm[:, 1]) / np.abs(nrm[:, 2])

    assert slope(grid.Z).max() < 1e-9 and slope(Z).max() > 0.9  # flat as it was; grading tilted it
    assert slope(banked).max() > streets.SHAPE_PATH_SLOPE + 0.3  # kept as grading left it...
    assert (slope(banked) <= np.maximum(slope(Z), streets.SHAPE_PATH_SLOPE) + 1e-6).all()  # ...and no steeper


def test_both_sides_of_a_seam_shape_its_ground_alike():
    """#19 (D66): levelling, grading and the banks each read what both regions at a seam see, so the two shape the
    vertices on their seam to the same heights."""
    west, east = region(), Region(id="e", name="e", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300,
                                  origin_n=100, mesh_spacing_m=2.0)
    roads = [road(1, [(-50, 99.3), (450, 112.9)]), road(2, [(150, 20), (260, 190)], highway="tertiary"),
             Way(3, {"highway": "footway"}, [(199.0, 115.0), (201.0, 160.0)])]
    house = Way(9, {"building": "house"}, [(195, 92), (205, 92), (205, 99), (195, 99), (195, 92)])
    heights = []
    for r in (west, east):
        plan = streets.plan(roads, [house], [], r)
        grid = meshes.TerrainSurface(r, _Hillside(0.3), margin_m=40.0)
        _, Z = streets.shape(grid, plan, spare=streets.spared(grid, house.polygon()))
        column = int(round((200 - grid.es[0]) / 2))
        heights.append(Z[:, column])
    assert np.abs(heights[0] - heights[1]).max() < 1e-9
    assert np.abs(heights[0] - _Hillside(0.3).sample(200, west.min_n - 40 + 2 * np.arange(len(heights[0])))).max() > 0.3
# --- #127 step 2: the paved surface by what it is made of ---------------------------------------------------------

STREET = road(1, [(-50, 100), (250, 100)])
HALF = meshes.road_width(STREET) / 2
BACK = 100 + HALF + streets.PAVEMENT_M          # the north pavement's back edge
def _west_town(e, n):
    return np.asarray(e) < 100  # the town west of E 100, the country east of it


def foot(i, coords, **tags):
    return Way(i, {"highway": "footway", **tags}, [tuple(map(float, c)) for c in coords])


def _shop(i, x0, x1, gap=1.0, depth=10.0):
    return Way(i, {"building": "retail"}, [(x0, BACK + gap), (x1, BACK + gap), (x1, BACK + gap + depth),
                                           (x0, BACK + gap + depth), (x0, BACK + gap)])


def _piece(plan, e, n):
    hits = [k for k, g in plan.paved_by.items() if g.contains(Point(e, n))]
    assert len(hits) <= 1, hits
    return hits[0] if hits else None


def _every_kind(town=None):
    """A street with a shop, a flagged footway, a gravel path and an untagged path off it, and one in the country."""
    shop = _shop(5, 40, 60)
    ways = [STREET,
            foot(2, [(120, 30), (120, 100)], surface="paving_stones"),   # crosses the south pavement
            foot(3, [(150, 100), (150, 160)], surface="gravel"),         # from the road north, across the pavement
            Way(4, {"highway": "path"}, [(20, 180), (180, 180)]),       # untagged, east-west
            foot(6, [(80, 104), (80, 140)], surface="asphalt"),
            foot(8, [(64, BACK + 2), (64, BACK + 40)])]                # untagged, up the shop's side
    back = _shop(9, 170, 190, gap=streets.SHOP_GAP_M - 0.5)            # set back almost as far as the gap is paved
    return streets.plan(ways, [shop, back], [], region(), frontages=[shop, back], town=town)


@pytest.mark.parametrize("town", [None, _west_town])
def test_paved_by_is_a_partition_of_paved(town):
    plan = _every_kind(town)
    by = plan.paved_by
    assert set(by) == set(streets.SURFACES)
    for i, a in enumerate(streets.SURFACES):
        for b in streets.SURFACES[i + 1:]:
            assert by[a].intersection(by[b]).area < 1e-9, (a, b)
    union = shapely.union_all(list(by.values()))
    assert union.symmetric_difference(plan.paved).area < 1e-6
    assert streets.partition_error(plan) < 1e-6
    assert all(by[k].area > 1.0 for k in ("footway", "paving", "path"))


def test_partition_error_counts_what_the_pieces_miss_and_what_two_share():
    paved = box(0, 0, 10, 10)
    whole = streets.Streets(carriageway=None, paved=paved, paved_by={"footway": box(0, 0, 6, 10),
                                                                     "paving": box(6, 0, 10, 10)})
    assert streets.partition_error(whole) < 1e-12
    whole.paved_by["paving"] = box(6, 0, 10, 9)                            # misses 4 m^2
    assert streets.partition_error(whole) == pytest.approx(4.0)
    whole.paved_by["paving"] = box(5, 0, 10, 10)                           # shares 10 m^2 with the footway
    assert streets.partition_error(whole) == pytest.approx(10.0)


def _flags(i, body):
    """A footway tagged with flags (paving_stones), as `plan` hands it to paved_by: (way, body, width)."""
    return (foot(i, [(0, 0), (1, 0)], surface="paving_stones"), body, 1.0)


def _whole(paved, by):
    """paved_by's pieces are a partition of `paved`."""
    union = shapely.union_all(list(by.values()))
    assert union.symmetric_difference(paved).area < 1e-6
    for i, a in enumerate(streets.SURFACES):
        for b in streets.SURFACES[i + 1:]:
            assert by[a].intersection(by[b]).area < 1e-9, (a, b)


@pytest.mark.parametrize("edge, joins", [(10.05, True), (10.2, False)])
def test_a_piece_too_thin_to_see_joins_the_piece_beside_it(edge, joins):
    """A whole part of the sealed band 5 cm wide, between flags (a tagged footway's body, LABEL_GROW_M on) and the
    paved edge, is flags; 20 cm stays."""
    paved = box(0, 0, edge, 10)
    by = streets.paved_by(paved, [_flags(2, box(0, 0, 9.95, 10))], [paved])
    _whole(paved, by)
    assert by["footway"].is_empty == joins
    assert by["paving"].area == pytest.approx(paved.area if joins else 100.0, abs=1e-6)


def _piece_at(by):
    return lambda e, n: next((k for k, g in by.items() if g.contains(Point(e, n))), None)


def test_a_small_island_of_one_piece_joins_the_one_round_it():
    """A whole part of 2 x area / outline under SLIVER_M joins the piece round it though a disc SLIVER_M across fits in
    it: a 15 cm island of gravel (a 5 cm square, LABEL_GROW_M on) in sealed paving."""
    paved = box(0, 0, 10, 2)
    by = streets.paved_by(paved, [(foot(2, [(0, 0), (1, 0)], surface="gravel"), box(5, 1, 5.05, 1.05), 1.0)], [])
    _whole(paved, by)
    assert by["path"].is_empty and by["footway"].area == pytest.approx(20.0, abs=1e-6)


@pytest.mark.parametrize("surface, shop, body, fin", [("paving_stones", False, "paving", "footway"),
                                                      ("asphalt", True, "footway", "paving")])
@pytest.mark.parametrize("top, joins", [(1.9104, True), (1.8004, False)])
def test_a_strip_of_a_larger_piece_along_another_joins_it(surface, shop, body, fin, top, joins):
    """#142: a fin 4 cm wide, 20 m along a tagged footway's body (LABEL_GROW_M on) that ends 4 cm short of the band's
    back edge, and part of the band past it, joins the body's piece; 15 cm stays. Flags in sealed (the band) or sealed
    in flags (a shop's reach over the band). _absorb_slivers moved only whole parts."""
    band = box(0, 0, 30, 2.0004)                                 # its back edge off the grid, as `paved`'s outline is
    shops = [box(5, 3, 25, 8)] if shop else []                   # whose reach covers the band
    way = (foot(2, [(0, 0), (1, 0)], surface=surface), box(0, 0, 20, top), 1.0)
    by = streets.paved_by(band, [way], [band], shops=shops)
    _whole(band, by)
    piece = _piece_at(by)
    assert piece(10, 1.995) == (body if joins else fin)
    assert piece(10, 1.0) == body and piece(25, 1.995) == fin and piece(25, 1.0) == fin
    if joins:                                                    # all of it, though its edge is off the grid
        assert by[fin].intersection(box(0, 1.9, 19, 3)).area < 1e-6


@pytest.mark.parametrize("surface, piece_", [("paving_stones", "paving"), ("gravel", "path")])
def test_a_tapering_tip_of_a_piece_along_another_joins_it(surface, piece_):
    """#142: where a tagged footway's edge meets the paved edge at 1.4 deg the sealed tip narrower than SLIVER_M joins
    it; past it, the strip widening to 0.5 m stays."""
    paved = box(0, 0, 20, 2)
    body = shapely.Polygon([(0, 0), (20, 0), (20, 1.45), (0, 1.95)])  # its edge 2.0 -> 1.5 m, LABEL_GROW_M on
    by = streets.paved_by(paved, [(foot(2, [(0, 0), (1, 0)], surface=surface), body, 1.0)], [])
    _whole(paved, by)
    piece = _piece_at(by)
    assert piece(1.0, 1.995) == piece_                           # 2.5 cm wide here
    assert piece(10.0, 1.95) == "footway" and piece(19.0, 1.8) == "footway"
    tip = streets.SLIVER_M / (0.5 / 20)                          # where the strip is SLIVER_M wide: 4 m in
    assert by[piece_].intersection(box(0, 1.7, 20, 2)).difference(body.buffer(streets.LABEL_GROW_M)).area \
        == pytest.approx(0.5 * tip * streets.SLIVER_M, rel=0.25)


def test_a_short_tapering_tip_joins_it_all():
    """#142: a tip widening at 17 deg to SLIVER_M in 0.33 m (ringles-cross 548349/122052: a footway's tip round a
    path's end, between its grown body and the paved edge) joins the piece it runs along, all of it: an opening by a
    mitred square put most of it back (its mitre reaches 5 x SLIVER_M / 2 past the eroded tip)."""
    paved = box(0, 0, 20, 2)
    body = shapely.Polygon([(0, 0), (20, 0), (20, 1.65), (1, 1.65), (0, 1.95)])  # its edge 2.0 -> 1.7 m in 1 m
    by = streets.paved_by(paved, [(foot(2, [(0, 0), (1, 0)], surface="gravel"), body, 1.0)], [])
    _whole(paved, by)
    piece = _piece_at(by)
    assert piece(0.05, 1.99) == "path" and piece(0.2, 1.975) == "path"  # 1.5 and 6 cm wide
    assert piece(10.0, 1.85) == "footway"                        # the 30 cm strip past it stays


def test_how_far_a_strip_runs_along_a_body_counts_only_where_they_touch():
    strip = box(0, 0, 10, 0.04)
    along = streets._along(strip, {"under": box(0, -1, 4.13, 0), "near": box(0, 0.09, 10, 1), "end": box(10, 0, 11, 1)})
    assert along["under"] == pytest.approx(4.13, abs=0.006) and along["end"] == pytest.approx(0.04, abs=0.006)
    assert along["near"] == 0.0                                  # 5 cm off: not along it


def test_a_thin_part_beside_no_other_piece_keeps_its_own():
    """An isolated 5 cm strip of gravel (budletts 547216/123578 had one of 0.09 m^2) stays gravel: it runs along no
    other piece, nothing to give it to."""
    paved = shapely.union_all([box(0, 0, 10, 2), box(0, 5, 10, 5.05)])
    by = streets.paved_by(paved, [(foot(2, [(0, 0), (1, 0)], surface="gravel"), box(0, 5, 10, 5.05), 1.0)], [])
    _whole(paved, by)
    assert by["path"].area == pytest.approx(0.5, abs=1e-6) and by["footway"].area == pytest.approx(20.0, abs=1e-6)


def test_a_sliver_beside_another_pieces_strip_only_joins_that_piece():
    """A spike of the paved surface, 20 cm wide at its root and 10 m long, sealed, ends in gravel (a tagged path's
    grown body over its last 3 m): the gravel there is a whole part under SLIVER_M, beside the sealed spike only where
    that is a strip (no body), so it joins the piece it shares the most outline with, as D127.2 had it (ridgewood
    548126/119399)."""
    paved = shapely.union_all([box(0, 0, 10, 2), shapely.Polygon([(10, 0.9), (20, 1.0), (10, 1.1)])])
    by = streets.paved_by(paved, [(foot(2, [(0, 0), (1, 0)], surface="gravel"), box(17, 0.9, 21, 1.1), 1.0)], [])
    _whole(paved, by)
    assert by["path"].is_empty and _piece_at(by)(19.0, 1.0) == "footway"


def test_a_strip_given_away_can_leave_a_strip_the_next_pass_gives_away():
    """Flags' body, then a fin of the sealed band 8 cm wide, then a gravel path 3 cm wide along it. The first pass gives
    the fin to the flags and the path (a whole part, along the band's body past the flags) to the band: what was path
    beside the flags is now a fin of the band along them, which only the next pass sees (STRIP_PASSES)."""
    band, gravel = box(0, 0, 30, 2), box(0, 0, 30, 2.08)
    paved = shapely.union_all([band, gravel])
    ways = [_flags(2, box(0, 0, 20, 1.92)), (foot(3, [(0, 0), (1, 0)], surface="gravel"), gravel, 1.0)]
    by = streets.paved_by(paved, ways, [band])
    _whole(paved, by)
    piece = _piece_at(by)
    assert by["path"].is_empty
    assert piece(10, 2.07) == "paving" and piece(10, 2.0) == "paving" and piece(25, 2.07) == "footway"
    assert by["footway"].intersection(box(0, 1.9, 19, 3)).area < 1e-6


def test_a_square_corner_of_one_piece_in_another_stays_square():
    """The flags a shop's reach makes (mitred) end square in a wide paved area: no corner of theirs, poking into the
    sealed piece, is rounded off and given to it (STRIP_SHARE)."""
    paved = box(0, 0, 60, 30)
    shop = box(25, 20 + streets.SHOP_REACH_M, 35, 26 + streets.SHOP_REACH_M)
    by = streets.paved_by(paved, [], [paved], shops=[shop])
    _whole(paved, by)
    reach = shop.buffer(streets.SHOP_REACH_M, join_style="mitre", mitre_limit=streets.SHOP_MITRE)
    assert reach.bounds[1] > 10                                  # its two lower corners lie inside the paved area
    assert by["paving"].area == pytest.approx(reach.intersection(paved).area, abs=1e-6)
    assert by["paving"].contains(Point(reach.bounds[0] + 0.02, reach.bounds[1] + 0.02))


def test_neighbours_give_a_strip_at_their_seam_to_the_piece_one_region_across_both_would():
    """#142 (D22): flags (a tagged footway across the north pavement) whose edge crosses the seam at 7 deg leave, in
    each region alone, a sliver of one piece between it and the seam: each region cuts and tidies its pieces
    PIECES_REACH_M past its edge, then clips them, so both draw at the seam what one region over both would."""
    a = region()
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    both = Region(id="v", name="v", min_e=0, min_n=0, max_e=400, max_n=200, origin_e=200, origin_n=100,
                  mesh_spacing_m=2.0)
    street = road(1, [(-50, 100), (450, 100)])
    s, half = 0.12, 2.0 + streets.LABEL_GROW_M                 # its slant (dx/dy); its body's half width, grown
    mid = 100 + HALF + streets.PAVEMENT_M / 2                   # the band's middle: its west edge crosses E 200 here
    d = np.array([s, 1.0]) / math.hypot(s, 1.0)
    p = np.array([200.0, mid]) + half * np.array([1.0, -s]) / math.hypot(s, 1.0)
    flags = foot(2, [p - 30 * d, p + 30 * d], surface="paving_stones", width="4")
    whole = streets.plan([street, flags], [], [], both)
    assert _piece(whole, 199.97, mid - 0.5) == "paving" and _piece(whole, 200.03, mid + 0.5) == "footway"
    for r in (a, b):
        mine = streets.plan([street, flags], [], [], r).paved_by
        for k in streets.SURFACES:
            there = whole.paved_by[k].intersection(box(r.min_e, r.min_n, r.max_e, r.max_n))
            assert mine[k].symmetric_difference(there).area < 1e-6, (r.id, k)


@pytest.mark.parametrize("surface, piece", [*[(s, "paving") for s in ("paving_stones", "paved", "sett", "concrete",
                                                                       "concrete:plates", "bricks", "cobblestone")],
                                            *[(s, "path") for s in ("ground", "dirt", "earth", "gravel", "compacted",
                                                                     "fine_gravel", "grass", "mud", "unpaved")],
                                            ("asphalt", "footway"), ("wood", "footway"), (None, None)])
def test_a_footways_surface_tag_names_its_piece(surface, piece):
    assert streets.surface_of(foot(1, [(0, 0), (1, 0)], **({"surface": surface} if surface else {}))) == piece


def test_a_footways_tagged_surface_decides_its_piece_and_wins_over_the_band():
    plan = _every_kind()
    assert _piece(plan, 120, 60) == "paving"                    # paving_stones
    assert _piece(plan, 120, 100 - HALF - 1.0) == "paving"     # where it crosses the band: the mapped surface
    assert _piece(plan, 150, 140) == "path"                    # gravel
    assert _piece(plan, 80, 120) == "footway"                  # asphalt
    assert _piece(plan, 100, 180) == "footway"                 # untagged, no land cover given: the town's


def test_an_unsealed_path_stops_at_the_pavements_back_edge():
    plan = _every_kind()
    assert _piece(plan, 150, 100 + HALF + 1.0) == "footway"    # the pavement carries on across its mouth
    assert _piece(plan, 150, BACK + 0.2) == "path"


def test_the_pavement_in_front_of_shops_is_flags_ending_square_past_the_last_one():
    plan = _every_kind()
    for x in (40, 50, 60):
        assert _piece(plan, x, 100 + HALF + 1.0) == "paving"
    assert _piece(plan, 50, BACK + 0.5) == "paving"            # the frontage gap paved up to it
    r = streets.SHOP_REACH_M
    for y in (100 + HALF + 0.2, 100 + HALF + 1.0, BACK - 0.2):  # a straight cut across the band, r past the wall
        assert _piece(plan, 60 + r - 0.1, y) == "paving"
        assert _piece(plan, 60 + r + 0.1, y) == "footway"
    assert _piece(plan, 50, 100 - HALF - 1.0) == "footway"      # across the road, out of reach
    for y in (100 + HALF + 0.2, BACK - 0.2):                     # a shop set back: its whole pavement still
        assert _piece(plan, 180, y) == "paving"
    assert _piece(plan, 64, BACK + 5) == "paving"               # an untagged footway beside a shop
    assert _piece(plan, 64, BACK + 35) == "footway"             # and past its reach


def test_a_shops_sharp_corner_reaches_no_further_than_a_square_one():
    apex = BACK + 13.0                                          # a wedge of a shop pointing at the pavement, 13 m off
    wedge = Way(5, {"building": "retail"}, [(100, apex), (107.2, apex + 27), (92.8, apex + 27), (100, apex)])
    plan = streets.plan([STREET], [wedge], [], region(), frontages=[wedge])
    assert _piece(plan, 100, BACK - 0.5) == "footway"           # a mitre unlimited reached 31 m out


# --- #147: flags between two shops; a shop's trade tagged on its building way ---------------------------------------

@pytest.mark.parametrize("between, flags", [(32.8, True), (33.2, False)])
def test_a_short_stretch_of_pavement_between_two_shops_flags_is_flags_too(between, flags):
    """#147: two shops on the north side, their reaches `between` m apart along the 2 m pavement: the sealed stretch
    between them is flags while half its outline (between + 2 m) is under FLAGS_GAP_M, and sealed past it (High Street
    190-196, untagged between The Grill and Balcombe Flooring). The pavement across the road, out of reach, stays."""
    r = streets.SHOP_REACH_M
    a = _shop(5, 20, 40)
    x0 = 40 + r                                                 # where a's reach ends, square across the pavement
    b = _shop(6, x0 + between + r, x0 + between + r + 20)       # b's starts `between` m on
    plan = streets.plan([STREET], [a, b], [], region(), frontages=[a, b])
    for x in (x0 + 0.2, x0 + between / 2, x0 + between - 0.2):
        for y in (100 + HALF + 0.2, BACK - 0.2):
            assert _piece(plan, x, y) == ("paving" if flags else "footway"), (x, y)
    assert _piece(plan, x0 - 0.2, 100 + HALF + 1.0) == "paving"
    assert _piece(plan, x0 + between / 2, 100 - HALF - 1.0) == "footway"


def _turned(pts, deg, c=(100.123, 100.457)):
    a = math.radians(deg)
    return [(c[0] + (x - c[0]) * math.cos(a) - (y - c[1]) * math.sin(a),
             c[1] + (x - c[0]) * math.sin(a) + (y - c[1]) * math.cos(a)) for x, y in pts]


@pytest.mark.parametrize("deg", [17, 30, 45])
def test_a_stretch_between_two_shops_flags_is_flags_at_any_angle_off_the_grid(deg):
    """#147 (review rv147): the same 20 m stretch between two shops' flags, the street turned `deg` about a point off
    the whole metre, so the pieces' edges fall between the 1 mm grid's lines: read on that grid, the stretch meets the
    flags at both ends and is flags (read off it, or against the shops' reach, it met them nowhere)."""
    y0, r = 100.457, streets.SHOP_REACH_M
    street = Way(1, {"highway": "residential"}, _turned([(-60.3, y0), (260.3, y0)], deg))
    half = meshes.road_width(street) / 2
    back = y0 + half + streets.PAVEMENT_M

    def shop(i, x0, x1):
        return Way(i, {"building": "retail"}, _turned([(x0, back + 1), (x1, back + 1), (x1, back + 11),
                                                       (x0, back + 11), (x0, back + 1)], deg))
    x0 = 70.3 + r
    a, b = shop(5, 50.3, 70.3), shop(6, x0 + 20 + r, x0 + 40 + r)
    plan = streets.plan([street], [a, b], [], region(), frontages=[a, b])
    for x in (x0 + 0.3, x0 + 10, x0 + 19.7):
        (e, n), = _turned([(x, y0 + half + 1.0)], deg)
        assert _piece(plan, e, n) == "paving", (x, e, n)


def test_a_path_between_two_shops_reach_is_no_stretch_of_pavement():
    """#147 (review rv147): an untagged footpath behind two shops, in their reach (rule 5) at both ends and sealed for
    20 m between: only the bands and fills are laid in flags between shops, so the path stays sealed there. The
    pavement in front, 20 m between the same two shops' flags, is flags."""
    r = streets.SHOP_REACH_M
    x0 = 40 + r
    a, b = _shop(5, 20, 40), _shop(6, x0 + 20 + r, x0 + 40 + r)
    path = foot(7, [(10, BACK + 15), (120, BACK + 15)])
    plan = streets.plan([STREET, path], [a, b], [], region(), frontages=[a, b])
    assert _piece(plan, 30, BACK + 15) == "paving"
    assert _piece(plan, x0 + 10, BACK + 15) == "footway"
    assert _piece(plan, x0 + 10, 100 + HALF + 1.0) == "paving"


def test_a_footways_tagged_surface_wins_inside_a_stretch_between_shops():
    """#147 (review rv147): a footway tagged asphalt across the pavement in the middle of a 20 m stretch between two
    shops' flags keeps its own surface (rule 1); the rest of the stretch is flags."""
    r = streets.SHOP_REACH_M
    x0 = 40 + r
    a, b = _shop(5, 20, 40), _shop(6, x0 + 20 + r, x0 + 40 + r)
    cross = foot(7, [(x0 + 10, 100 + HALF - 0.5), (x0 + 10, BACK + 3)], surface="asphalt")
    plan = streets.plan([STREET, cross], [a, b], [], region(), frontages=[a, b])
    assert _piece(plan, x0 + 10, 100 + HALF + 1.0) == "footway"
    for x in (x0 + 2, x0 + 18):
        assert _piece(plan, x, 100 + HALF + 1.0) == "paving"


def test_a_trade_beyond_the_seam_lays_its_flags_on_both_sides_of_it():
    """#147 (D22, review rv147): a takeaway (its amenity on its way) owned by the east region, 2 m past the seam at
    E 200: its reach crosses into the west region, which lays the pavement there in flags as the east one does."""
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    street = road(1, [(-50, 100), (450, 100)])
    takeaway = Way(5, {"building": "yes", "amenity": "fast_food"},
                   [(202, BACK + 1), (215, BACK + 1), (215, BACK + 11), (202, BACK + 11), (202, BACK + 1)])
    pa, pb = (streets.plan([street], [takeaway], [], reg) for reg in (region(), b))
    for x in (195.0, 199.9):
        assert _piece(pa, x, 100 + HALF + 1.0) == "paving"
    assert _piece(pb, 200.1, 100 + HALF + 1.0) == "paving"


def test_a_stretch_of_pavement_that_meets_flags_at_one_end_only_stays_sealed():
    """#147: a short street's north pavement from a shop's flags to where the street ends: 22 m, but it meets the flags
    at one end only (the other is the band's own end), so it stays sealed."""
    street = road(1, [(20, 100), (80, 100)])
    shop = _shop(5, 20, 50)
    plan = streets.plan([street], [shop], [], region(), frontages=[shop])
    x = 50 + streets.SHOP_REACH_M
    assert _piece(plan, x - 0.5, 100 + HALF + 1.0) == "paving"
    for e in (x + 0.5, 70, 79):
        assert _piece(plan, e, 100 + HALF + 1.0) == "footway"


@pytest.mark.parametrize("graze, flags", [(0.2, False), (0.3, True)])
def test_a_stretch_whose_far_end_only_grazes_the_flags_meets_them_there_if_along_enough(graze, flags):
    """#147: a 20 x 2 m pavement, flags across its west end (a shop's reach); at its east end a second shop's reach
    takes only a `graze` m square from a corner, which meets the stretch along 2 x graze of its outline. 0.4 m is under
    FLAGS_MEET_M: one meeting place, and the stretch stays sealed; 0.6 m is a second, and it is flags."""
    paved = box(0, 0, 20, 2)
    r = streets.SHOP_REACH_M
    west = box(-10, -5, 6 - r, 10)                              # its reach ends at E 6, square across
    east = box(20 - graze + r, 2 - graze + r, 40, 30)           # its reach's corner at (20 - graze, 2 - graze)
    by = streets.paved_by(paved, [], [paved], shops=[west, east])
    _whole(paved, by)
    piece = _piece_at(by)
    assert piece(3, 1) == "paving"
    assert piece(12, 1) == ("paving" if flags else "footway")


def test_a_stretch_meeting_flags_round_a_corner_at_one_end_meets_them_once():
    """#147: a 20 x 2 m pavement with a frontage fill on its back at its west end; one shop's reach takes the
    pavement's west 6 m, another's the whole fill. The stretch left meets the flags along an L round the fill's corner,
    at its west end only: one meeting place, however the ring of its outline happens to start (GEOS starts it at the L's
    corner and hands the L back in two lines, which west-park's Bell Lane read as two), so it stays sealed."""
    band, fill = box(0, 0, 20, 2), box(0, 2, 8, 3)
    paved = shapely.union_all([band, fill])
    r = streets.SHOP_REACH_M
    west, back = box(-20, -10, 6 - r, 10), box(0, 2 + r, 8, 20)   # reaches: E < 6; N > 2 over E -8..16
    by = streets.paved_by(paved, [], [band], fill, shops=[west, back])
    _whole(paved, by)
    piece = _piece_at(by)
    assert piece(3, 1) == "paving" and piece(7, 2.5) == "paving"
    assert piece(15, 1) == "footway"


def test_a_stretch_touching_flags_at_a_point_meets_them_nowhere_there():
    """#147: a 20 x 2 m pavement with flags across its west end, and a second paved piece in flags touching its north-east
    corner at a point (a meet of no length, which GEOS hands back as a point): one meeting place, so it stays sealed."""
    band, corner = box(0, 0, 20, 2), box(20, 2, 30, 4)
    paved = shapely.union_all([band, corner])
    r = streets.SHOP_REACH_M
    west, east = box(-20, -10, 6 - r, 10), box(20 + r, 2 + r, 40, 30)  # reaches: E < 6; E > 20 and N > 2
    by = streets.paved_by(paved, [], [band, corner], shops=[west, east])
    _whole(paved, by)
    piece = _piece_at(by)
    assert piece(3, 1) == "paving" and piece(25, 3) == "paving"
    assert piece(15, 1) == "footway"


def test_a_stretch_between_flags_is_measured_as_drawn_not_with_fill_spilled_past_the_paved_surface():
    """#147: a frontage gap's fill can spill into the carriageway (`plan`'s closing), which `paved` then cuts away. The
    18 m stretch between two shops' flags is judged as drawn (20 m, half its outline), not with the 20 m deep spill
    beside it (40 m), so it is flags."""
    paved = box(0, 0, 30, 2)
    spill = box(0, -20, 30, 0)                                  # in the fills, not paved
    r = streets.SHOP_REACH_M
    west, east = box(-10, -30, 6 - r, 10), box(24 + r, -30, 40, 10)  # reaches across both, ending at E 6 and E 24
    by = streets.paved_by(paved, [], [paved], spill, shops=[west, east])
    _whole(paved, by)
    assert _piece_at(by)(15, 1) == "paving"


def test_neighbours_decide_a_stretch_between_flags_across_their_seam_alike():
    """#147 (D22): flags either side of the seam at E 200 with an 18 m sealed stretch between them, 5 m into the west
    region and 13 m into the east. The west region sees it cut PIECES_REACH_M past its edge, the east one whole: each
    alone would decide it differently. A stretch crossing the region's edge stays sealed, in both."""
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    street = road(1, [(-50, 100), (450, 100)])
    r = streets.SHOP_REACH_M
    west, east = _shop(5, 160, 195 - r), _shop(6, 213 + r, 260)
    pa, pb = (streets.plan([street], [west, east], [], reg, frontages=[west, east]) for reg in (region(), b))
    for y in (100 + HALF + 0.2, BACK - 0.2):
        assert _piece(pa, 199.9, y) == _piece(pb, 200.1, y) == "footway"
        assert _piece(pa, 194.8, y) == _piece(pb, 213.2, y) == "paving"


@pytest.mark.parametrize("tags, flags", [({"building": "yes", "amenity": "fast_food"}, True),
                                         ({"building": "house", "amenity": "pub"}, True),
                                         ({"building": "yes", "office": "estate_agent"}, False),
                                         ({"building": "yes", "amenity": "school"}, False),
                                         ({"building": "garage", "amenity": "cafe"}, False)])
def test_a_shops_trade_tagged_on_its_building_way_makes_its_pavement_flags(tags, flags):
    """#147: an amenity of SHOP_AMENITIES on the building way itself is a shop to the flags, as a shop point inside it
    is: Greggs, The Grill. An office, a school and a building with no windows are not. Given here without frontages
    (build gives them as frontages: `meshes.is_shop` reads `shop` and `amenity` in osm.SHOP_AMENITIES, #148), the gap
    to it is paved only as for any other."""
    b = Way(5, tags, [(40, BACK + 1), (60, BACK + 1), (60, BACK + 11), (40, BACK + 11), (40, BACK + 1)])
    plan = streets.plan([STREET], [b], [], region())
    assert _piece(plan, 50, 100 + HALF + 1.0) == ("paving" if flags else "footway")
    assert _piece(plan, 50, BACK + 0.5) is None                 # the 1 m gap to it is not paved


def test_what_beats_what_near_a_shop_and_in_the_country():
    shop = _shop(5, 140, 160)
    ways = [STREET, foot(3, [(150, BACK + 12), (150, BACK + 60)], surface="gravel"),  # tagged, up past the shop
            Way(4, {"highway": "path"}, [(135, BACK + 12), (135, BACK + 60)]),        # untagged, likewise
            foot(6, [(110, BACK + 40), (190, BACK + 40)], surface="asphalt"),        # tagged sealed, in the country
            foot(7, [(110, BACK + 70), (190, BACK + 70)]),                           # an untagged footway there
            foot(8, [(110, BACK + 90), (190, BACK + 90)], footway="crossing")]       # and an untagged crossing
    plan = streets.plan(ways, [shop], [], region(), frontages=[shop], town=_west_town)
    assert _piece(plan, 150, BACK + 14) == "path"               # a tagged gravel path near a shop stays gravel
    assert _piece(plan, 135, BACK + 14) == "paving"             # an untagged one near a shop is flags, country or not
    assert _piece(plan, 135, BACK + 50) == "path"               # ...and unsealed past its reach
    assert _piece(plan, 120, BACK + 40) == "footway"            # a tagged sealed footway stays sealed in the country
    assert _piece(plan, 120, BACK + 70) == "path"               # an untagged footway in the country is unsealed
    assert _piece(plan, 120, BACK + 90) == "footway"            # a crossing is not


def test_an_untagged_path_is_unsealed_in_the_country_in_equal_pieces_of_each_segment():
    step, edge = 10.0, 93.0  # RURAL_STEP_M; the town edge between a piece's start and middle, off any 20 m cut
    for first, last in (((20, 180), (180, 180)), ((180, 180), (25, 180))):
        path = Way(4, {"highway": "path"}, [first, last])
        plan = streets.plan([path], [], [], region(), town=lambda e, n: np.asarray(e) < edge)
        x0, x1 = first[0], last[0]
        n = int(np.ceil(abs(x1 - x0) / step))
        cuts = np.sort(x0 + (x1 - x0) * np.arange(n + 1) / n)    # the segment in n equal pieces
        k = np.searchsorted(cuts, edge) - 1                       # the piece holding the edge: its middle decides
        cut = cuts[k] if (cuts[k] + cuts[k + 1]) / 2 >= edge else cuts[k + 1]  # the rural pieces start here, going east
        assert _piece(plan, cut + 0.2, 180) == "path"
        assert _piece(plan, cut - 0.2, 180) == "footway"
        assert _piece(plan, 170, 180) == "path" and _piece(plan, 30, 180) == "footway"
        half = meshes.road_width(path) / 2
        assert _piece(plan, 180 + 0.6 * half, 180) == "path"      # its end's round cap, first node or last
    bend = Way(4, {"highway": "path"}, [(120, 120), (160, 120), (160, 160)])  # unsealed both sides of the bend
    half = meshes.road_width(bend) / 2
    assert _piece(streets.plan([bend], [], [], region(), town=_west_town),
                  160 + 0.6 * half, 120 - 0.6 * half) == "path"   # its outside, round the node
    sidewalk = foot(7, [(120, 30), (180, 30)], footway="sidewalk")
    assert _piece(streets.plan([sidewalk], [], [], region(), town=lambda e, n: np.zeros(len(e), bool)),
                  150, 30) == "footway"                         # a sidewalk is sealed wherever it runs


def test_neighbours_cut_an_untagged_path_into_the_pieces_one_region_across_both_would():
    """D22: what each region of a seam draws of a path's pieces is what one region over both would draw there, though
    each sees the way only as far as its reach."""
    a = region()
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    both = Region(id="v", name="v", min_e=0, min_n=0, max_e=400, max_n=200, origin_e=200, origin_n=100,
                  mesh_spacing_m=2.0)
    path = Way(4, {"highway": "path"}, [(37.0, 120.0), (150.0, 128.0), (300.0, 145.0), (363.0, 150.0)])  # its
    # middle segment runs from one region's reach, across the seam, past the other's
    town = lambda e, n: (np.floor(np.asarray(e) / 13.0) % 2) == 0  # noqa: E731
    whole = streets.plan([path], [], [], both, town=town).paved_by["path"]
    for r in (a, b):
        mine = streets.plan([path], [], [], r, town=town).paved_by["path"]
        assert mine.area > 50
        assert mine.symmetric_difference(whole.intersection(box(r.min_e, r.min_n, r.max_e, r.max_n))).area < 1e-6
    # Each region warps the way's far nodes its own way (D22 moves them alike only near the seam): the pieces near the
    # seam are the same, for a node far off moved by up to 0.9 m either way
    near = box(160, 0, 200, 200)                                  # 10 m past the node the far node moves
    here = streets.plan([path], [], [], a, town=town).paved_by["path"].intersection(near)
    for d in np.arange(-0.9, 0.95, 0.1):
        warped = Way(4, path.tags, [(37.0 + d, 120.0 - d)] + path.coords[1:])
        there = streets.plan([warped], [], [], a, town=town).paved_by["path"].intersection(near)
        assert there.symmetric_difference(here).area < 1e-6, d


def _paved_mesh(plan, r, surface, materials, skirts=None):
    return {m.visual.material.name[2:]: m for m in streets.paved_meshes(plan, r, surface, materials=materials,
                                                                        skirts=skirts)}


def _plan_area(m, sel):
    """The faces' area seen from above (glTF y-up: x and z)."""
    t = m.triangles[sel][:, :, [0, 2]]
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    return float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2)


# One material for every piece and skirt (as before #127 step 2 set the textures): one mesh, as `paved` drew whole
ONE = {k: "paving" for k in streets.SURFACES}
ONE_SKIRT = {(side, k): "paving" for side in ("kerb", "edge") for k in streets.SURFACES}
DISTINCT = {"footway": "paving", "paving": "tarmac", "path": "grass"}
SKIRTS = {("kerb", "footway"): "render", ("kerb", "paving"): "render", ("kerb", "path"): "render",
          ("edge", "footway"): "brick_red", ("edge", "paving"): "brick_buff", ("edge", "path"): "weatherboard"}


def test_paved_meshes_draw_each_piece_on_its_own_with_skirts_only_on_paveds_outline():
    r, surface = region(), bumpy_surface()
    plan = _every_kind(_west_town)
    ms = _paved_mesh(plan, r, surface, DISTINCT, SKIRTS)
    for k in ("footway", "paving", "path"):
        m = ms[DISTINCT[k]]
        up = m.face_normals[:, 1] > 0.5
        assert _plan_area(m, up) == pytest.approx(plan.paved_by[k].area, abs=1e-3), k
    paved = shapely.union_all(list(plan.paved_by.values()))
    for (side, k), mat in SKIRTS.items():
        if mat not in ms or (side == "kerb" and k != "footway"):
            continue
        m = ms[mat]
        assert (np.abs(m.face_normals[:, 1]) < 0.5).all()
        c = m.triangles_center
        e, n = c[:, 0] + r.origin_e, r.origin_n - c[:, 2]
        assert shapely.distance(paved.boundary, shapely.points(e, n)).max() < 1e-3, mat  # none where two pieces meet
        on_road = shapely.distance(plan.roads_near.boundary, shapely.points(e, n)) < 1e-3
        assert on_road.all() if side == "kerb" else not on_road.any(), mat
        if side == "edge":                                       # hung from its own piece
            assert (shapely.distance(plan.paved_by[k], shapely.points(e, n)) < 1e-3).all(), mat
    assert {"brick_red", "weatherboard", "render"} <= set(ms)


def test_paved_meshes_tops_meet_where_two_pieces_do_sharing_their_vertices():
    import trimesh
    r, surface = region(), bumpy_surface()
    plan = _every_kind(_west_town)
    # Laid along no guide (#127 step 3 gives a laid face vertices of its own where it meets a face laid along another)
    (one,) = streets.paved_meshes(dataclasses.replace(plan, guides=[]), r, surface, materials=ONE, skirts=ONE_SKIRT)
    up = one.face_normals[:, 1] > 0.5
    used = np.unique(one.faces[up])
    assert len(np.unique(np.round(one.vertices[used], 4), axis=0)) == len(used)  # one vertex where pieces meet
    ms = _paved_mesh(plan, r, surface, DISTINCT)
    tops = []
    for k in ("footway", "paving", "path"):
        m = ms[DISTINCT[k]]
        tops.append(trimesh.Trimesh(m.vertices, m.faces[m.face_normals[:, 1] > 0.5], process=False))
    top = trimesh.util.concatenate(tops)
    top.merge_vertices(digits_vertex=4)                          # one vertex where xyz agree within 0.1 mm
    e = np.sort(np.asarray(top.edges), axis=1)
    u, c = np.unique(e, axis=0, return_counts=True)
    rim = u[c == 1]
    v = np.asarray(top.vertices)
    mid = (v[rim[:, 0]] + v[rim[:, 1]]) / 2
    E, N = mid[:, 0] + r.origin_e, r.origin_n - mid[:, 2]
    paved = shapely.union_all(list(plan.paved_by.values()))
    inside = shapely.distance(paved.boundary, shapely.points(E, N)) > 1e-4
    box_edge = (np.minimum(np.abs(E - r.min_e), np.abs(E - r.max_e)) < 1e-6) | (
        np.minimum(np.abs(N - r.min_n), np.abs(N - r.max_n)) < 1e-6)
    assert not (inside & ~box_edge).any()                         # every edge between two pieces is shared


def test_street_meshes_draw_the_paving_in_one_material_as_one_surface_did(monkeypatch):
    """With ends that ramp (#89) and the kerb's own ground (D58): what street_meshes draws of `paved` in pieces is
    what surface_mesh drew of it whole."""
    r, surface = region(), bumpy_surface()
    ways = [road(1, [(-50, 100), (130, 100)]), foot(3, [(150, 60), (150, 160)], surface="gravel"),
            Way(4, {"highway": "path"}, [(20, 180), (180, 180)])]  # the street ends at E 130: its bands ramp down
    plan = streets.plan(ways, [], [], r, town=_west_town)
    assert not plan.band_ends.is_empty
    kerb_ground = bumpy_surface()
    kerb_ground.Z = kerb_ground.Z - 0.3                           # the street's ground levelled: its kerb caps them
    monkeypatch.setattr(streets, "PAVED_MATERIALS", ONE)          # in one material, as surface_mesh draws it
    monkeypatch.setattr(streets, "SKIRT_MATERIALS", ONE_SKIRT)
    new = [m for m in streets.street_meshes(plan, r, surface, ways, kerb_ground=kerb_ground)[0]
           if m.visual.material.name == "M_paving"]
    old = streets.surface_mesh(plan.paved, r, surface, streets.LIFT_PAVED_M, "paving", kerb=plan.roads_near,
                               kerb_ground=kerb_ground, ends=plan.band_ends, kerbs=plan.kerbed_near)
    assert len(new) == 1
    new = new[0]
    up = lambda m: m.face_normals[:, 1] > 0.5  # noqa: E731
    assert _plan_area(new, up(new)) == pytest.approx(_plan_area(old, up(old)), abs=1e-2)
    assert new.area_faces[~up(new)].sum() == pytest.approx(old.area_faces[~up(old)].sum(), abs=1e-3)
    assert new.bounds == pytest.approx(old.bounds, abs=1e-6)
    # every top vertex at the height the whole surface had there
    ov = {tuple(np.round(p[[0, 2]], 3)): p[1] for p in old.vertices[np.unique(old.faces[up(old)])]}
    nv = new.vertices[np.unique(new.faces[up(new)])]
    common = [(ov[k], p[1]) for p in nv if (k := tuple(np.round(p[[0, 2]], 3))) in ov]
    assert len(common) > 100 and max(abs(a - b) for a, b in common) < 1e-4


def test_paved_meshes_draw_no_skirt_where_two_pieces_meet_vertex_to_edge():
    """Two pieces whose shared edge one has an extra vertex on (as GEOS can leave one, #127) leave that edge in
    neither top's outline: no skirt is drawn along it, only on `paved`'s own."""
    r, surface = region(), bumpy_surface()
    west = shapely.Polygon([(50, 50), (100, 50), (100 + 1e-6, 101.3), (100, 150), (50, 150)])  # a hair over
    east = box(100, 50, 150, 150)
    plan = streets.Streets(carriageway=box(0, 0, 1, 1), paved=box(50, 50, 150, 150), roads_near=box(0, 0, 1, 1),
                           paved_by={"footway": west, "paving": east, "path": shapely.Polygon()})
    for m in streets.paved_meshes(plan, r, surface, materials=DISTINCT):
        side = np.abs(m.face_normals[:, 1]) < 0.5
        c = m.triangles_center[side]
        e = c[:, 0] + r.origin_e
        assert (np.abs(e - 100) > 0.5).all(), m.visual.material.name


def test_every_built_regions_paving_is_cut_into_pieces_that_make_it_whole():
    """#127: each build records Streets.paved_by's areas and how far its pieces are from a partition of `paved`."""
    import regions
    from vuckfield.region import REGIONS_DIR
    unbuilt = []
    for p in sorted(REGIONS_DIR.glob("*.json")):
        if not regions.built(p.stem):
            unbuilt.append(p.stem)
            continue
        c = regions.manifest(p.stem)["counts"]
        assert set(c["paved_m2"]) == set(streets.SURFACES), p.stem
        assert c["paved_by_error_m2"] < 1e-6, p.stem
    if unbuilt:
        pytest.skip(f"not built: {', '.join(unbuilt)}")


@pytest.mark.parametrize("gap", [5e-5, 2e-5, 4e-5])
def test_paved_meshes_skirt_all_of_paveds_outline_where_a_pieces_ring_has_two_vertices_a_hair_apart(gap):
    """A cut landing on one of the outline's own vertices leaves a piece two vertices under 0.1 mm apart on it, either
    side of a corner: merged, the face between them has no area, and the outline edge it lay along (counted three
    times) lost its skirt (ridgewood, review rv127)."""
    r, surface = region(), bumpy_surface()
    lo, hi = 50.3, 149.7
    west = box(lo, lo, 100.3, hi)
    east = shapely.Polygon([(100.3, lo), (hi, lo), (hi, lo + gap), (hi, hi), (100.3, hi)])  # a hair up the corner
    plan = streets.Streets(carriageway=box(0, 0, 1, 1), paved=box(lo, lo, hi, hi), roads_near=box(0, 0, 1, 1),
                           paved_by={"footway": west, "paving": east, "path": shapely.Polygon()})
    (m,) = streets.paved_meshes(plan, r, surface, materials=ONE, skirts=ONE_SKIRT)
    t = m.triangles[np.abs(m.face_normals[:, 1]) < 0.5]
    south = np.abs((r.origin_n - t[:, :, 2]) - lo).max(axis=1) < 1e-3
    xs = t[south][:, :, 0] + r.origin_e
    covered = shapely.union_all([shapely.box(x.min(), 0, x.max(), 1) for x in xs])
    assert covered.area == pytest.approx(hi - lo, abs=1e-3)  # the skirt runs the whole south edge


# --- #127 step 3: the flags laid along the street -------------------------------------------------------------------

class _Bumps:
    """Ground that is nowhere flat, the same function of place in every region."""

    def sample(self, e, n):
        return 10 + 2 * np.sin(np.asarray(e, float) / 7) + 1.5 * np.cos(np.asarray(n, float) / 5)


def _along(a, t, n, s, d):
    return tuple(np.asarray(a) + s * t + d * n)


def _diagonal(a=(-50.0, 40.0), b=(250.0, 160.0), shops=((60.0, 120.0),), path=None):
    """A street at an angle to the grid, shops along its north side (s from its start, so its pavement there is flags),
    and a gravel path if given: (road, its unit t and n, its half width, ways, shops)."""
    a, b = np.asarray(a), np.asarray(b)
    t = (b - a) / np.linalg.norm(b - a)
    n = np.array([-t[1], t[0]])
    street = road(1, [tuple(a), tuple(b)])
    half = meshes.road_width(street) / 2
    back = half + streets.PAVEMENT_M + 1.0
    out = []
    for i, (s0, s1) in enumerate(shops):
        out.append(Way(50 + i, {"building": "retail"}, [_along(a, t, n, s0, back), _along(a, t, n, s1, back),
                                                         _along(a, t, n, s1, back + 12), _along(a, t, n, s0, back + 12),
                                                         _along(a, t, n, s0, back)]))
    ways = [street] + ([foot(7, path, surface="gravel")] if path else [])
    return street, t, n, half, ways, out


def _local_xy(m):
    v = np.asarray(m.vertices)
    return np.column_stack([v[:, 0], -v[:, 2]])  # glTF y-up back to x east, y north (local)


def _tops(m):
    return np.asarray(m.faces)[m.face_normals[:, 1] > 0.5]


def test_paved_meshes_lay_the_flags_along_their_street_and_draw_the_same_surface():
    r = region()
    street, t, n, half, ways, shops = _diagonal()
    plan = streets.plan(ways, shops, [], r, frontages=shops)
    assert plan.paved_by["paving"].area > 100 and plan.guides
    ms = {m.visual.material.name: m for m in streets.paved_meshes(plan, r, bumpy_surface())}
    m = ms["M_paving"]
    xy, uv, f = _local_xy(m), m.visual.uv * meshes._tile("paving"), _tops(m)
    a, b, c = f[:, 0], f[:, 1], f[:, 2]
    X = np.stack([xy[b] - xy[a], xy[c] - xy[a]], axis=2)
    keep = np.abs(np.linalg.det(X)) > 1e-4
    J = np.stack([uv[b] - uv[a], uv[c] - uv[a]], axis=2)[keep] @ np.linalg.inv(X[keep])
    assert np.abs(np.abs(J[:, 1] @ n) - 1).max() < 1e-6 and np.abs(J[:, 1] @ t).max() < 1e-6  # v out from the kerb
    assert np.abs(J[:, 0] @ n).max() < 1e-6                                                     # u along the street
    stretch = np.abs(J[:, 0] @ t)
    assert np.abs(stretch - 1).max() <= flags.FLAG_M / 2 / flags.ANCHOR_GAP_M + 1e-6
    # v is 0 on the kerb: the first course is whole against it
    e, nn = xy[:, 0] + r.origin_e, xy[:, 1] + r.origin_n
    kerb = shapely.distance(plan.roads_near.boundary, shapely.points(e, nn)) < 1e-6
    used = np.unique(f)
    assert kerb[used].sum() > 20 and np.abs(uv[used][kerb[used], 1]).max() < 1e-6
    # the same surface as drawn along no guide: its plan area, and every vertex both draw at one height
    plain = {m.visual.material.name: m for m in
             streets.paved_meshes(dataclasses.replace(plan, guides=[]), r, bumpy_surface())}["M_paving"]
    every = np.ones(len(m.faces), bool)
    assert _plan_area(m, every) == pytest.approx(_plan_area(plain, np.ones(len(plain.faces), bool)), abs=1e-6)
    assert m.area == pytest.approx(plain.area, abs=1e-6)
    pv = {tuple(np.round(p[[0, 2]], 4)): p[1] for p in plain.vertices[np.unique(_tops(plain))]}
    common = [(pv[k], p[1]) for p in m.vertices[used] if (k := tuple(np.round(p[[0, 2]], 4))) in pv]
    assert len(common) > 50 and max(abs(x - y) for x, y in common) < 1e-9


def test_plan_gives_each_carriageway_and_footway_as_a_guide_with_half_its_width():
    r = region()
    lane, path = road(1, [(-50, 100.0), (250, 100.0)]), foot(2, [(150.0, 110.0), (150.0, 160.0)], surface="paving_stones")
    deck = bridges.Deck(9, frozenset({2}), shapely.LineString(path.coords), 20.0, 30.0, 12.0, 12.0, 1.5)  # a footbridge
    plan = streets.plan([lane, path], [], [deck], r)
    got = sorted((kind, half) for _, half, kind in plan.guides)
    assert got == [("foot", meshes.road_width(path) / 2), ("road", meshes.road_width(lane) / 2)]
    for line, _, kind in plan.guides:
        way = shapely.LineString((lane if kind == "road" else path).coords)
        assert shapely.distance(shapely.points(shapely.get_coordinates(line)), way).max() < 1e-9
        assert line.length == pytest.approx(260.0 if kind == "road" else 40.0)  # to REACH_M past the edge; off the deck
    foot_line = next(g for g, _, kind in plan.guides if kind == "foot")
    assert foot_line.intersection(deck.footprint()).length < 1e-9


def _corner(shift=0.0):
    """A T-junction at an angle to the grid: a side street from a vertex of the main one, a shop on the corner (the
    pavements along both its fronts are flags), all moved `shift` m across the corner's mitre. (plan, the kerbs'
    corner, the main street's t and n) in BNG."""
    ang = np.radians(20)
    t, n = np.array([np.cos(ang), np.sin(ang)]), np.array([-np.sin(ang), np.cos(ang)])
    a = np.array([-50.0, 40.0]) + shift * (t - n) / np.sqrt(2)
    p = a + 150 * t
    main, side = road(1, [tuple(a), tuple(p), tuple(a + 300 * t)]), road(2, [tuple(p), tuple(p + 100 * n)])
    ha, hb = meshes.road_width(main) / 2, meshes.road_width(side) / 2
    base = p + (hb + streets.PAVEMENT_M + 1) * t + (ha + streets.PAVEMENT_M + 1) * n
    shop = Way(50, {"building": "retail"}, [tuple(base), tuple(base + 15 * t), tuple(base + 15 * t + 15 * n),
                                             tuple(base + 15 * n), tuple(base)])
    return streets.plan([main, side], [shop], [], region(), frontages=[shop]), p + hb * t + ha * n, t, n


def test_paved_meshes_cut_the_flags_on_the_mitre_where_two_streets_meet_on_the_surface_drawn():
    r = region()
    plan, corner, t, n = _corner()
    ms = {m.visual.material.name: m for m in streets.paved_meshes(plan, r, bumpy_surface())}
    m = ms["M_paving"]
    plain = {m.visual.material.name: m for m in
             streets.paved_meshes(dataclasses.replace(plan, guides=[]), r, bumpy_surface())}["M_paving"]
    f, pf = _tops(m), _tops(plain)
    # the cut's vertices are new, each on an edge of the triangles drawn along no guide (so on their surface)
    known = {tuple(np.round(q[[0, 2]], 5)) for q in plain.vertices[np.unique(pf)]}
    new = m.vertices[[i for i in np.unique(f) if tuple(np.round(m.vertices[i, [0, 2]], 5)) not in known]]
    assert len(new) >= 4 and len(f) > len(pf)
    e = np.unique(np.sort(pf[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
    a, d = plain.vertices[e[:, 0]], plain.vertices[e[:, 1]] - plain.vertices[e[:, 0]]
    for q in new:
        k = np.clip(np.einsum("ij,ij->i", q - a, d) / np.einsum("ij,ij->i", d, d), 0, 1)
        assert np.linalg.norm(a + k[:, None] * d - q, axis=1).min() < 1e-9
    assert _plan_area(m, np.ones(len(m.faces), bool)) == pytest.approx(
        _plan_area(plain, np.ones(len(plain.faces), bool)), abs=1e-6)
    # in the corner, each face's courses run along the street whose kerb is nearer: the mitre from the kerbs' corner
    xy, uv = _local_xy(m), m.visual.uv * meshes._tile("paving")
    q = xy[f].mean(axis=1) + [r.origin_e, r.origin_n] - corner
    x, y = q @ t, q @ n                                   # from the corner: along the main street, out from its kerb
    J = np.stack([uv[f[:, 1]] - uv[f[:, 0]], uv[f[:, 2]] - uv[f[:, 0]]], axis=2) @ np.linalg.inv(
        np.stack([xy[f[:, 1]] - xy[f[:, 0]], xy[f[:, 2]] - xy[f[:, 0]]], axis=2))
    near = (x > 0) & (y > 0) & (np.hypot(x, y) < 8)
    main = near & (y < x)
    side = near & (y > x)
    assert main.sum() > 10 and side.sum() > 10
    assert np.abs(np.abs(J[main, 1] @ n) - 1).max() < 1e-6     # v out from the main street's kerb
    assert np.abs(np.abs(J[side, 1] @ t) - 1).max() < 1e-6     # v out from the side street's


def _outline_m(m):
    """The length of a mesh's top's outline, its faces joined where their vertices lie together (to 0.1 mm)."""
    f = _tops(m)
    key = np.unique(np.round(np.asarray(m.vertices)[:, [0, 2]], 4), axis=0, return_inverse=True)[1].ravel()
    e = np.sort(key[f][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    e, count = np.unique(e, axis=0, return_counts=True)
    first = np.zeros(key.max() + 1, np.int64)
    first[key] = np.arange(len(key))
    v = np.asarray(m.vertices)[first]
    return float(np.linalg.norm(v[e[count == 1, 0]] - v[e[count == 1, 1]], axis=1).sum())


def test_paved_meshes_cut_no_triangle_the_drawn_top_would_drop_as_a_sliver():
    """The scene moved so the corner's mitre passes a top vertex 1.5 mm off: a cut there with no limit but 1 mm would
    leave triangles sliver_free drops (a slit to the ground). The top keeps the plain draw's area and outline."""
    r = region()
    plan, corner, t, n = _corner(shift=-0.068055)
    plain = {m.visual.material.name: m for m in
             streets.paved_meshes(dataclasses.replace(plan, guides=[]), r, bumpy_surface())}["M_paving"]
    f = _tops(plain)
    xy = _local_xy(plain) + [r.origin_e, r.origin_n]
    off, along = (xy - corner) @ ((t - n) / np.sqrt(2)), (xy - corner) @ ((t + n) / np.sqrt(2))
    assert ((np.abs(off) > 1e-3) & (np.abs(off) < 2e-3) & (along > 0)).any()  # the case is there
    cuts, out, _, _ = flags.lay(xy, f, np.ones(len(f), bool), flags.chains(plan.guides))  # 1 mm, no width limit
    every = np.vstack([xy, xy[cuts[:, 0].astype(int)] + cuts[:, 2:3] * (xy[cuts[:, 1].astype(int)]
                                                                         - xy[cuts[:, 0].astype(int)])])
    tri = every[out]
    p, q = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    assert not streets.sliver_free(tri, np.abs(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]) / 2).all()
    m = {m.visual.material.name: m for m in streets.paved_meshes(plan, r, bumpy_surface())}["M_paving"]
    assert len(_tops(m)) > len(f)                                                      # cut, but...
    assert _plan_area(m, np.ones(len(m.faces), bool)) == pytest.approx(
        _plan_area(plain, np.ones(len(plain.faces), bool)), abs=1e-9)                 # ...no triangle lost
    assert _outline_m(m) == pytest.approx(_outline_m(plain), abs=1e-6)


def test_paved_meshes_lay_the_flags_under_the_limits_sliver_free_drops_by(monkeypatch):
    """lay leaves no triangle that sliver_free drops only when it judges by the same limits, both of them (the scene
    above has a vertex where either limit alone is enough): paved_meshes passes sliver_free's own."""
    real, seen = flags.lay, []

    def spy(*args, **kw):
        bound = inspect.signature(real).bind(*args, **kw)
        bound.apply_defaults()
        seen.append((bound.arguments["min_edge"], bound.arguments["min_width"]))
        return real(*args, **kw)

    monkeypatch.setattr(flags, "lay", spy)
    plan, _, _, _ = _corner()
    streets.paved_meshes(plan, region(), bumpy_surface())
    assert seen and set(seen) == {(streets.MIN_EDGE_M, streets.MIN_WIDTH_M)}


def _bumpy_region(r):
    return meshes.TerrainSurface(r, _Bumps())


def test_neighbours_lay_a_seams_flags_and_planar_textures_in_phase():
    """Two regions draw the faces either side of their seam: on it, the flags' joints and every planar texture's
    tiles meet in phase (the gravel's 3 m tile; the regions' origins 200 m apart, not a whole number of tiles)."""
    a = region()
    b = Region(id="u", name="u", min_e=200, min_n=0, max_e=400, max_n=200, origin_e=300, origin_n=100,
               mesh_spacing_m=2.0)
    _, _, _, _, ways, shops = _diagonal(a=(60.0, 40.0), b=(340.0, 150.0), shops=((100.0, 200.0),),
                                         path=[(20.0, 180.0), (380.0, 186.0)])
    seen = []
    for r in (a, b):
        plan = streets.plan(ways, shops, [], r, frontages=shops)
        ms = {m.visual.material.name: m for m in streets.paved_meshes(plan, r, _bumpy_region(r))}
        on = {}
        for name in ("M_paving", "M_path"):
            m = ms[name]
            xy, used = _local_xy(m), np.unique(_tops(m))
            e = xy[used, 0] + r.origin_e
            at = used[np.abs(e - 200.0) < 1e-6]
            tile = meshes._tile(name[2:])
            on[name] = {(round(float(xy[i, 1] + r.origin_n), 4), round(float(m.vertices[i, 1]), 4)):
                        m.visual.uv[i] * tile for i in at}
        seen.append(on)
    for name, period in (("M_paving", flags.FLAG_M), ("M_path", meshes._tile("path"))):
        common = set(seen[0][name]) & set(seen[1][name])
        assert len(common) >= 2, name
        d = np.array([seen[0][name][k] - seen[1][name][k] for k in common]) / period
        assert np.abs(d - np.round(d)).max() < 1e-6, name


@pytest.mark.parametrize("face, whole", [
    ((3, 3, 7), False), ((3, 7, 7), False), ((3, 7, 3), False), ((3, 3, 3), False), ((3, 7, 9), True)])
def test_a_face_is_whole_only_with_three_different_vertices(face, whole):
    """#143: merged, a face can hold one vertex twice in any two of its places (real data has both of the last two:
    the review's mutant reading only places 0 and 2 survived #127's test)."""
    faces = np.array([(0, 1, 2), face, (4, 5, 6)])
    assert streets._whole(faces).tolist() == [True, whole, True]


def _skirt_along(m, r, edge) -> float:
    """How much of an outline edge ((e0, n0), (e1, n1), axis-aligned) the mesh's skirt runs along, in metres."""
    (e0, n0), (e1, n1) = edge
    t = m.triangles[np.abs(m.face_normals[:, 1]) < 0.5]
    e, n = t[:, :, 0] + r.origin_e, r.origin_n - t[:, :, 2]
    if n0 == n1:
        on, along = np.abs(n - n0).max(axis=1) < 1e-3, e
    else:
        on, along = np.abs(e - e0).max(axis=1) < 1e-3, n
    covered = shapely.union_all([shapely.box(a.min(), 0, a.max(), 1) for a in along[on]])
    return covered.area


LO, HI, HAIR = 50.3, 149.7, 5e-5


@pytest.mark.parametrize("ring", [
    [(LO, LO), (HI, LO), (HI, LO + HAIR), (HI, HI), (LO, HI)],   # a hair up the east edge from the corner: places 0, 2
    [(LO, LO), (HI - HAIR, LO), (HI, LO), (HI, HI), (LO, HI)],   # a hair along the south edge to it: places 1, 2
])
def test_surface_mesh_skirts_all_of_an_outline_with_two_points_a_hair_apart(ring):
    """#143: an outline (the carriageway, a landmark road) with two points under 0.1 mm apart at a corner: merged, the
    face between them has no area, and the outline edge it lay along, counted three times, lost its skirt (main lost
    1.4 m of the south or the east edge). _top drops such a face, as paved_meshes did since #127's review: the skirt
    runs every edge whole."""
    r, surface = region(), bumpy_surface()
    lo, hi = LO, HI
    geom = shapely.Polygon(ring)
    m = streets.surface_mesh(geom, r, surface, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    corners = [(lo, lo), (hi, lo), (hi, hi), (lo, hi), (lo, lo)]
    for edge in zip(corners, corners[1:]):
        assert _skirt_along(m, r, edge) == pytest.approx(hi - lo, abs=1e-3), edge


# --- #145: no slits in the drawn tops ---------------------------------------------------------------------------------

def _widths(v, f):
    t = v[f]
    area = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0])) / 2
    return 2 * area / np.linalg.norm(np.roll(t, -1, axis=1) - t, axis=2).max(axis=1)


def test_conform_by_cdt_lays_no_thin_triangle_across_a_vertex_nearly_in_line_and_keeps_every_vertex():
    """#145: cut on the terrain's cells, an outline with a vertex 0.3 mm off its neighbours' line makes earcut clip the
    ear across it, a triangle sliver_free drops (a slit in the top). Constrained Delaunay joins that vertex across the
    cell instead: the same vertices, the same area, no triangle under a millimetre wide."""
    r = region()
    geom = shapely.Polygon([(50.3, 50.3), (149.7, 50.3), (149.7, 149.7), (101.0, 149.7003), (50.3, 149.7)])
    v0, f0 = streets.conform(geom, r)
    assert _widths(v0, f0).min() < streets.MIN_WIDTH_M                     # the case bites
    v, f = streets.conform(geom, r, cdt=True)
    assert _widths(v, f).min() > 0.1
    assert len(f) == len(f0)
    assert set(map(tuple, np.round(v, 9))) == set(map(tuple, np.round(v0, 9)))
    assert sum(shapely.Polygon(t).area for t in v[f]) == pytest.approx(geom.area, abs=1e-6)


def _welded_faces(vertices, faces):
    import trimesh
    return streets._welded(trimesh.Trimesh(np.asarray(vertices, float), np.asarray(faces), process=False), region())


def test_a_weld_keeps_the_vertex_on_a_cell_corner_and_drops_the_faces_left_with_none():
    """Region t's local (0, 0) is the cell corner at BNG 100/100; q, 0.8 mm south-west of it, is on no line (and
    would win a tie, being west): q joins the corner, and the two faces along their short edge are left with two of
    one vertex."""
    k, q, a, b, c = (0, 0, 0), (-0.0007, -0.0004, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)
    faces = [(0, 1, 2), (1, 2, 3), (1, 3, 4), (0, 4, 1)]
    g = _welded_faces([k, q, a, b, c], faces)
    assert g.tolist() == [[0, 0, 2], [0, 2, 3], [0, 3, 4], [0, 4, 0]]
    assert streets._whole(g).tolist() == [False, True, True, False]


def test_a_weld_keeps_the_vertex_on_a_cells_diagonal_over_one_on_no_line():
    """Local (0.5, 0.5) lies on a cell's SW-NE diagonal (the terrain's triangles' shared edge); p, 0.8 mm west of it,
    on no line, joins it."""
    dg, p, far = (0.5, 0.5, 0), (0.4993, 0.4996, 0), (1.3, 0.2, 0)
    g = _welded_faces([dg, p, far], [(0, 1, 2)])
    assert g.tolist() == [[0, 0, 2]]


@pytest.mark.parametrize("side", ["east", "west", "north", "south"])
def test_a_weld_never_moves_the_regions_edge_and_brings_the_rest_onto_it(side):
    """The region's east edge is local x 100 (BNG 200): E on it, D 0.7 mm in on a cell's diagonal (less x, so it would
    win a tie), E2 on the edge 0.9 mm up. D joins an edge vertex (the edge outranks a line), and neither E nor E2
    moves (the neighbour meets the edge there, D22). The same turned onto each of the other three edges (a turn
    takes D off the diagonal, so it may join either)."""
    v = np.array([(100, 1.999, 0), (99.9995, 1.9995, 0), (100, 1.9999, 0), (99, 1.5, 0), (99, 2.5, 0)], float)
    faces = np.array([(1, 0, 3), (0, 2, 4), (1, 4, 3)])
    x, y = v[:, 0].copy(), v[:, 1].copy()
    if side == "west":  # mirrored: the faces turned round to stay counter-clockwise
        v[:, 0], faces = -x, faces[:, ::-1]
    elif side == "north":
        v[:, 0], v[:, 1] = -y, x
    elif side == "south":
        v[:, 0], v[:, 1] = y, -x
    g = _welded_faces(v, faces)
    to = {i: int(j) for i, j in zip(faces.ravel(), g.ravel())}
    assert to[0] == 0 and to[2] == 2 and to[1] in ((0,) if side == "east" else (0, 2))


def test_a_weld_between_two_points_on_no_line_keeps_the_one_west_then_south():
    a, b, far = (10.3, 10.7, 0), (10.3012, 10.6987, 0), (11.1, 11.3, 0)   # 1.8 mm, b east of a: a stays
    g = _welded_faces([a, b, far], [(0, 1, 2)])
    assert g.tolist() == [[0, 0, 2]]
    g = _welded_faces([b, a, far], [(1, 0, 2)])                          # whatever their order
    assert g.tolist() == [[1, 1, 2]]


def test_a_weld_that_would_turn_a_face_over_is_not_made():
    """Ringles-cross 548346/122054 (#145's measure): q is 1.8 mm from w and joins it, but that turns the 1 mm wide face
    (c, p, q) beside it over; q stays, and so its short edge stays as it was."""
    c, p, q, w, z = (0, 0, 0), (-0.007, -1.427, 0), (-0.006, -1.430, 0), (-0.00764, -1.42928, 0), (-0.5, -2.5, 0)
    faces = [(0, 1, 2), (2, 1, 4), (2, 3, 4)]
    v = np.array([c, p, q, w, z], float)
    assert (streets._plan_area(v, np.array(faces)) > 0).all()
    g = _welded_faces(v, faces)
    assert (streets._plan_area(v, g[streets._whole(g)]) > 0).all()
    assert g.tolist() == [list(f) for f in faces]


def _unhung(meshes, r):
    """(the drawn tops' outline edges with no skirt hung from them, skirt edges with no top beside them), counted in
    plan, less the region's own edge: a face sliver_free drops leaves both."""
    tops, skirts = {}, set()
    for m in meshes:
        up, side = m.face_normals[:, 1] > 0.5, np.abs(m.face_normals[:, 1]) < 0.5
        p = [tuple(x) for x in np.round(m.vertices[:, [0, 2]], 6)]
        for f in m.faces[up]:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                k = frozenset((p[a], p[b]))
                tops[k] = tops.get(k, 0) + 1
        for f in m.faces[side]:
            if len(s := {p[i] for i in f}) == 2:
                skirts.add(frozenset(s))
    x0, y0 = r.to_local(r.min_e, r.min_n)
    x1, y1 = r.to_local(r.max_e, r.max_n)

    def on_box(k):
        (ax, az), (bx, bz) = tuple(k)
        return any(abs(ax - x) < 1e-6 and abs(bx - x) < 1e-6 for x in (x0, x1)) or any(
            abs(az + y) < 1e-6 and abs(bz + y) < 1e-6 for y in (y0, y1))
    outline = {k for k, c in tops.items() if c == 1 and len(k) == 2 and not on_box(k)}
    return len(outline - skirts), len(skirts - outline)


@pytest.mark.parametrize("geom", [
    box(50.3, 50.3, 100.0005, 149.7),                                   # an edge 0.5 mm off a cell line, along it
    box(50.3, 50.3, 149.7, 150.0003),
    shapely.Polygon([(50.3, 50.3), (149.7, 50.3), (149.7, 149.7), (101.0, 149.7003), (50.3, 149.7)]),  # nearly in line
    shapely.Polygon([(50.3, 50.3), (149.7, 50.3), (149.7, 149.7), (101.3007, 149.7), (101.3, 149.7), (50.3, 149.7)]),
    shapely.Polygon([(50.3, 50.3), (149.7, 50.3), (149.7, 151.0), (50.3, 148.9995)]),  # 0.5 mm past grid points
], ids=["grazing-x", "grazing-y", "in-line", "two-points", "past-corners"])
def test_surface_mesh_draws_no_slit_where_two_vertices_lie_close_or_three_nearly_in_line(geom):
    """#145: each outline here made earcut, or any triangulation of the cut, lay a triangle sliver_free drops: a slit
    through the top, its edges an outline with no skirt and a skirt with no top. Constrained Delaunay and the weld
    leave none, and the top still covers the outline to within the weld's few mm."""
    r, surface = region(), bumpy_surface()
    m = streets.surface_mesh(geom, r, surface, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    assert _unhung([m], r) == (0, 0)
    up = m.face_normals[:, 1] > 0.5
    assert _plan_area(m, up) == pytest.approx(geom.area, abs=geom.length * 5e-4)


def test_paved_meshes_weld_the_pieces_as_one_so_no_slit_opens_between_them():
    """Two pieces meet 0.5 mm east of a cell line: the west one's strip beyond the line is under 1 mm wide. Welded as
    one, both pieces' vertices there join the line's; welded apart, the east piece would keep them and a slit would
    open between the two."""
    r, surface = region(), bumpy_surface()
    plan = streets.Streets(carriageway=box(0, 0, 1, 1), paved=box(50.3, 50.3, 149.7, 149.7), roads_near=box(0, 0, 1, 1),
                           paved_by={"footway": box(50.3, 50.3, 100.0005, 149.7),
                                     "paving": box(100.0005, 50.3, 149.7, 149.7), "path": shapely.Polygon()})
    ms = streets.paved_meshes(plan, r, surface, materials=ONE, skirts=ONE_SKIRT)
    assert _unhung(ms, r) == (0, 0)


def test_a_weld_leaves_a_surface_cut_on_the_regions_edge_as_conform_cut_it():
    """A surface across the region's east edge, its north side 0.5 mm under a cell line: the weld brings the vertices
    beside the edge onto it and moves none of those on it, so the neighbour's surface meets it as before (D22)."""
    r, surface = region(), bumpy_surface()
    geom = box(150.3, 50.3, 230.0, 99.9995)
    m = streets.surface_mesh(geom, r, surface, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    assert _unhung([m], r) == (0, 0)
    up = m.face_normals[:, 1] > 0.5
    e, n = _bng(r, m.vertices[np.unique(m.faces[up])])
    v, _ = streets.conform(geom, r, cdt=True)
    on = np.abs(v[:, 0] - r.max_e) < 1e-9
    assert set(np.round(n[np.abs(e - r.max_e) < 1e-9], 6)) == set(np.round(v[on, 1], 6))
    assert ((np.abs(e - r.max_e) < 1e-9) | (r.max_e - e > 2e-3)).all()  # none left a hair inside the edge


def test_paved_meshes_hang_the_kerb_on_an_outline_edge_the_weld_moved():
    """The pavement's outline, along the carriageway, bends 1 mm east of a cell line: the weld brings the bend onto
    the line's cut, and the outline edge east of it now runs as a chord, 0.2 mm off `paved`'s outline at its middle.
    It keeps its skirt, a kerb: the rim is judged on the outline (and on the road's edge) as far as the weld reached.
    Judged at 0.1 mm, the kerb had a gap there (#145's first build: a black slot at town-centre 547612/121824)."""
    r, surface = region(), bumpy_surface()
    paved = shapely.Polygon([(50.3, 50.3), (149.7, 50.3), (149.7, 110.0), (100.001, 120.5), (50.3, 110.0)])
    road = shapely.Polygon([(50.3, 110.0), (100.001, 120.5), (149.7, 110.0), (149.7, 140.0), (50.3, 140.0)])
    plan = streets.Streets(carriageway=road, paved=paved, roads_near=road,
                           paved_by={"footway": paved, "paving": shapely.Polygon(), "path": shapely.Polygon()})
    ms = _paved_mesh(plan, r, surface, DISTINCT, SKIRTS)
    assert _unhung(list(ms.values()), r) == (0, 0)
    kerb = ms["render"]
    side = np.abs(kerb.face_normals[:, 1]) < 0.5
    edges = set()
    for f in kerb.faces[side]:
        p = {tuple(np.round(kerb.vertices[i, [0, 2]], 6)) for i in f}
        if len(p) == 2:
            edges.add(frozenset(p))
    length = sum(np.hypot(*np.subtract(*tuple(k))) for k in edges)
    assert length == pytest.approx(np.hypot(49.701, 10.5) + np.hypot(49.699, 10.5), abs=1e-3)


@pytest.mark.parametrize("laid", [False, True], ids=["plain", "laid"])
def test_paved_meshes_skirt_a_corner_whose_short_side_the_weld_closed(laid):
    """The outline's north-east corner Q (149.3, 149.7) has P 1 mm west of it: the triangle P, Q and the east side's
    cut at the cell's diagonal is welded to two of P, and the east side's edge now runs from P. That face is dropped
    before the rim is read, or the edge would be counted three times and lose its skirt. Laid (flags along two
    guides whose boundary, y 149.5, cuts that edge), the cut's piece of it keeps the reach of its ends: it lies
    0.25 mm off the outline at its middle."""
    r, surface = region(), bumpy_surface()
    paved = shapely.Polygon([(50.3, 50.3), (149.3, 50.3), (149.3, 149.7), (149.299, 149.7), (50.3, 149.7)])
    guides = [(shapely.LineString([(0, 0), (200, 0)]), 3.0, "footway"),
              (shapely.LineString([(0, 299), (200, 299)]), 3.0, "footway")] if laid else []
    plan = streets.Streets(carriageway=box(0, 0, 1, 1), paved=paved, roads_near=box(0, 0, 1, 1),
                           paved_by={"footway": paved, "paving": shapely.Polygon(), "path": shapely.Polygon()},
                           guides=guides)
    ms = streets.paved_meshes(plan, r, surface, materials=ONE, skirts=ONE_SKIRT)
    assert _unhung(ms, r) == (0, 0)
    if laid:  # the flags were cut along y 149.5 (BNG): a top vertex on the east side there
        (top,) = [m for m in ms if (m.face_normals[:, 1] > 0.5).any()]
        e, n = _bng(r, np.asarray(top.vertices))
        assert (np.isclose(n, 149.5, atol=1e-6) & np.isclose(e, 149.2995, atol=1e-4)).any()
