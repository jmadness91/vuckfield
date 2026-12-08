import math

import numpy as np
import pytest
import shapely
from shapely.geometry import Point

from vuckfield import meshes, streets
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


def test_what_a_building_faces_is_not_cut_at_the_region_edge():
    """A road just across the seam must still count as the street a house faces (doors near seams)."""
    across = road(1, [(-50, 205), (250, 205)])                     # 5 m north of the region's north edge
    drive = Way(2, {"highway": "service"}, [(50.0, 150.0), (50.0, 190.0)])
    plan = streets.plan([across, drive], [], [], region())
    assert plan.carriageway.intersection(shapely.box(0, 201, 200, 210)).is_empty    # drawn by the neighbour
    assert plan.roads_near.contains(Point(100, 205))                                 # but faced from here
    assert plan.public_near.contains(Point(100, 205)) and not plan.public_near.contains(Point(50, 170))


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
