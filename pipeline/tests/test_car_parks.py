"""Car parks (#177): the hard standing roads.glb draws over each car park (streets.car_parks, streets.car_park_mesh), less
what else is drawn there, flush with its aisles; and the cars in its bays standing on it."""
import json
import math

import numpy as np
import pytest
import shapely
import trimesh

import regions  # tests/regions.py: real-data tests need locally built regions (D17)
from vuckfield import align, build, cars, meshes, osm, sources, streets, world
from vuckfield.osm import Way
from vuckfield.region import Region

E0, N0 = 547600.0, 119800.0  # a real origin: rounding and float noise as the town has them


def _region(min_e=E0 - 200, max_e=E0 + 200, max_n=N0 + 200):
    return Region(id="t", name="t", min_e=min_e, min_n=N0 - 200, max_e=max_e, max_n=max_n, origin_e=E0,
                  origin_n=N0, mesh_spacing_m=2.0)


class _Slope:
    """Ground that rises `east` to the east and `north` to the north: a top drawn at a constant height would miss it."""

    def __init__(self, east=0.05, north=0.1):
        self.east, self.north = east, north

    def sample(self, e, n):
        return 40.0 + self.east * (np.asarray(e, float) - E0) + self.north * (np.asarray(n, float) - N0)


def _bng(mesh: trimesh.Trimesh, region: Region) -> np.ndarray:
    v = np.asarray(mesh.vertices)  # glTF: x east, y up, z south
    return np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]])


def _upright(tri_xy: np.ndarray) -> np.ndarray:
    """Which triangles ((n, 3, 2) plan coordinates) are a skirt's: each has a vertex straight over another."""
    d = [np.linalg.norm(tri_xy[:, i] - tri_xy[:, j], axis=1) < 1e-6 for i, j in ((0, 1), (1, 2), (2, 0))]
    return d[0] | d[1] | d[2]


def _ring(pts):
    return list(pts) + [pts[0]]


def _park(wid=500, pts=None, **tags):
    pts = pts or [(E0 - 20, N0 + 2), (E0 + 20, N0 + 2), (E0 + 20, N0 + 40), (E0 - 20, N0 + 40)]
    return Way(wid, {"amenity": "parking", **tags}, _ring(pts))


# --- which car parks ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tags, drawn", [({}, True), ({"parking": "surface"}, True), ({"access": "private"}, True),
                                         ({"parking": "underground"}, False), ({"parking": "multi-storey"}, False),
                                         ({"parking": "rooftop"}, False), ({"building": "yes"}, False)])
def test_a_car_park_on_the_ground_is_drawn_and_one_under_it_over_it_or_a_building_is_not(tags, drawn):
    assert streets.is_car_park(_park(**tags)) is drawn


def test_a_car_park_mapped_as_an_open_line_or_another_amenity_is_not_a_car_park():
    park = _park()
    assert not streets.is_car_park(Way(1, park.tags, park.coords[:-1]))  # not closed
    assert not streets.is_car_park(Way(2, {"amenity": "parking_space"}, park.coords))
    assert not streets.is_car_park(Way(3, {"landuse": "retail"}, park.coords))


def test_a_car_parks_hard_standing_is_its_area_less_what_else_is_drawn_there():
    """The union of every car park (two overlapping: drawn once), less each thing kept off (an aisle, a kiosk, a hedge);
    a hole in a car park stays a hole; None and empty geometries are passed over; a car park under a building is not."""
    a = _park(500)
    b = _park(501, [(E0 + 10, N0 + 2), (E0 + 50, N0 + 2), (E0 + 50, N0 + 20), (E0 + 10, N0 + 20)])
    holed = Way(502, {"amenity": "parking"}, _ring([(E0 - 80, N0), (E0 - 40, N0), (E0 - 40, N0 + 30), (E0 - 80, N0 + 30)]),
                [_ring([(E0 - 70, N0 + 10), (E0 - 50, N0 + 10), (E0 - 50, N0 + 20), (E0 - 70, N0 + 20)])])
    store = _park(503, [(E0 + 100, N0), (E0 + 130, N0), (E0 + 130, N0 + 30), (E0 + 100, N0 + 30)],
                  parking="multi-storey")
    road = Way(9, {"highway": "service"}, [(E0, N0), (E0, N0 + 50)])
    aisle = shapely.box(E0 - 3, N0 + 2, E0 + 3, N0 + 40)
    kiosk = shapely.box(E0 + 30, N0 + 5, E0 + 34, N0 + 9)
    hedge = shapely.box(E0 - 18, N0 + 30, E0 - 10, N0 + 38)
    got = streets.car_parks([a, b, holed, store, road], [aisle, None, shapely.Polygon(), kiosk, hedge])
    want = shapely.union_all([a.polygon(), b.polygon(), holed.polygon()]).difference(
        shapely.union_all([aisle, kiosk, hedge]))
    assert got.geom_type == "MultiPolygon"
    assert got.symmetric_difference(want).area < 1e-6
    assert got.area == pytest.approx(40 * 38 + 30 * 18 - 6 * 38 - 16 - 64 + 40 * 30 - 20 * 10, abs=1e-6)
    assert streets.car_parks([a], []).symmetric_difference(a.polygon()).area < 1e-9
    assert streets.car_parks([road, store], [aisle]).is_empty
    assert streets.car_parks([], [aisle]).is_empty
    assert streets.car_parks([a], [shapely.box(E0 - 30, N0, E0 + 30, N0 + 50)]).is_empty


class _Bank:
    """The survey: level at 40 m, then rising `grade` northward from N0 + 10 to N0 + 14 (on the 2 m grid), level again;
    `tilt` more to the east all over."""

    def __init__(self, grade, tilt=0.0):
        self.grade, self.tilt = grade, tilt

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        return 40.0 + self.tilt * (e - E0) + self.grade * np.clip(n - (N0 + 10.0), 0.0, 4.0)


@pytest.mark.parametrize("grade, tilt, cut", [(0.29, 0.0, False), (0.31, 0.0, True), (0.2, 0.25, True),
                                              (0.2, 0.2, False), (0.6, 0.0, True)])
def test_a_car_parks_outline_over_a_bank_the_survey_shows_leaves_the_bank_out(grade, tilt, cut):
    """Where the survey's terrain triangles rise faster than CAR_PARK_SLOPE_MAX (0.3: 30 %) the outline runs up a bank
    (Uckfield Station's south side, up to 105 %): those triangles are left out, wholly and no more; a car park laid on a
    gentler slope, either way across the grid's triangles, is drawn whole (0.2 north and 0.2 east: 28 %)."""
    assert streets.CAR_PARK_SLOPE_MAX == 0.3
    region, park = _region(), _park()
    got = streets.car_parks([park], [], region, _Bank(grade, tilt))
    band = shapely.box(E0 - 20, N0 + 10, E0 + 20, N0 + 14)
    want = park.polygon().difference(band) if cut else park.polygon()
    assert got.symmetric_difference(want).area < 1e-6
    assert streets.car_parks([park], [], region, None).symmetric_difference(park.polygon()).area < 1e-9
    assert streets.steep(region, _Bank(grade, tilt), shapely.Polygon(), 0.3).is_empty


def test_the_banks_read_are_the_regions_grids_triangles_as_far_past_its_edge_as_asked():
    """steep reads the terrain grid's triangles over the area's bounds inside the region's box, and with `reach` that
    far past its edge in whole cells (3 m: two), as the neighbour's grid lies there: what build's bare set (#159) holds
    past the seam is what the neighbour draws."""
    region = _region(min_e=E0 - 4.0, max_e=E0 + 6.0, max_n=N0 + 12.0)  # the bank runs on north past its edge
    area = shapely.box(E0 - 9.0, N0, E0 + 20.0, N0 + 30.0)
    got = streets.steep(region, _Bank(0.6), area, 0.3)
    assert got.symmetric_difference(shapely.box(E0 - 4.0, N0 + 10.0, E0 + 6.0, N0 + 12.0)).area < 1e-9
    wide = streets.steep(region, _Bank(0.6), area, 0.3, reach=3.0)
    assert wide.symmetric_difference(shapely.box(E0 - 8.0, N0 + 10.0, E0 + 10.0, N0 + 14.0)).area < 1e-9
    park = _park(500, [(E0 - 9, N0), (E0 + 20, N0), (E0 + 20, N0 + 30), (E0 - 9, N0 + 30)])
    assert streets.car_parks([park], [], region, _Bank(0.6), 3.0).symmetric_difference(
        area.difference(shapely.box(E0 - 8.0, N0 + 10.0, E0 + 10.0, N0 + 14.0))).area < 1e-9


@pytest.mark.parametrize("min_n, max_n", [(N0 + 14.0, N0 + 40.0), (N0 - 20.0, N0 + 10.0)])
def test_the_banks_read_past_the_south_and_north_edges_reach_as_far_as_asked(min_n, max_n):
    """The whole bank (N0 + 10 to N0 + 14) lies past the region's south edge, or past its north edge: none of it is
    read inside the box, all of it with reach 3 m (two cells, 4 m) on either side."""
    region = Region(id="t", name="t", min_e=E0 - 4.0, min_n=min_n, max_e=E0 + 6.0, max_n=max_n, origin_e=E0,
                    origin_n=N0, mesh_spacing_m=2.0)
    area = shapely.box(E0 - 9.0, N0 - 20.0, E0 + 20.0, N0 + 40.0)
    assert streets.steep(region, _Bank(0.6), area, 0.3).area < 1e-9
    wide = streets.steep(region, _Bank(0.6), area, 0.3, reach=3.0)
    assert wide.symmetric_difference(shapely.box(E0 - 8.0, N0 + 10.0, E0 + 10.0, N0 + 14.0)).area < 1e-9


class _Spike:
    """The survey level at 40 m but for one grid vertex `h` higher."""

    def __init__(self, e, n, h):
        self.e, self.n, self.h = e, n, h

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        return 40.0 + self.h * ((np.abs(e - self.e) < 1e-6) & (np.abs(n - self.n) < 1e-6))


def test_the_banks_are_read_on_the_terrains_own_triangles_split_south_west_to_north_east():
    """The terrain's cells split SW-NE (as conform draws on them): a raised vertex makes steep the six triangles that
    share it, a hexagon leaning that way (the cells to its SW and NE whole, half of those to its NW and SE), not the
    other diagonal's."""
    region, e, n = _region(), E0 + 10.0, N0 + 20.0
    got = streets.steep(region, _Spike(e, n, 2.0), shapely.box(E0, N0, E0 + 20, N0 + 40), 0.3)
    want = shapely.Polygon([(e - 2, n - 2), (e, n - 2), (e + 2, n), (e + 2, n + 2), (e, n + 2), (e - 2, n)])
    assert got.symmetric_difference(want).area < 1e-9


def test_a_car_park_mapped_crossing_itself_is_drawn_as_its_valid_parts():
    """An outline that crosses itself (a bow tie) is made valid before the union: its two triangles, not an error or
    nothing."""
    bow = _park(500, [(E0, N0), (E0 + 20, N0 + 20), (E0 + 20, N0), (E0, N0 + 20)])
    got = streets.car_parks([bow], [])
    assert got.is_valid and got.area == pytest.approx(200.0, abs=1e-6)


# --- how it is drawn ------------------------------------------------------------------------------------------------

def _car_park_scene(deg):
    """A residential street (pavements both sides) along the x axis turned `deg` from east about (E0, N0); a car park
    north of it from its carriageway's middle out, with an aisle in from the street and one across it; the plan, and
    the car park's hard standing as build.py draws it (less the plan's drawn surfaces)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    rot = lambda x, y: (E0 + x * c - y * s, N0 + x * s + y * c)  # noqa: E731
    main = Way(1, {"highway": "residential", "name": "Main Street"}, [rot(-100, 0), rot(100, 0)])
    aisle = Way(2, {"highway": "service", "service": "parking_aisle"}, [rot(0, 0), rot(0, 36)])
    across = Way(3, {"highway": "service", "service": "parking_aisle"}, [rot(-16, 20), rot(16, 20)])
    park = _park(500, [rot(-20, 0), rot(20, 0), rot(20, 40), rot(-20, 40)])
    region = _region()
    plan = streets.plan([main, aisle, across], [], [], region)
    geom = streets.car_parks([park], [plan.roads_near, plan.drawn_near])
    return region, plan, park, geom, rot


@pytest.mark.parametrize("deg", [0.0, 23.0])
def test_a_car_park_is_drawn_on_the_ground_flush_with_its_aisles_under_its_pavements_kerb(deg):
    """Its top covers its hard standing exactly (the ground's own triangles, nothing past it), each vertex
    CAR_PARK_LIFT_M (0.03 m, the tarmac's) over the sloping ground, so flush with the aisles' tarmac where they meet;
    the pavement along the street stands over it by its kerb; one skirt down into the ground along its whole outline,
    an edging course in the kerb's material, its top in its own (M_car_park, the textures lane's to dress). On ground
    gentle enough (2 % and 1 %) that the pavement's crossfall cap (_kerb_cap) does not bind, as the streets grade it."""
    from vuckfield import steps
    region, plan, park, geom, _ = _car_park_scene(deg)
    ground = _Slope(0.02, 0.01)
    assert streets.CAR_PARK_LIFT_M == streets.LIFT_CARRIAGEWAY_M == 0.03
    assert geom.area > 0.6 * park.polygon().area and geom.intersection(plan.roads_near).area < 1e-6
    top_mesh, skirt_mesh = streets.car_park_mesh(geom, region, ground)
    assert top_mesh.visual.material.name == f"M_{streets.CAR_PARK_MATERIAL}" == "M_car_park"
    assert skirt_mesh.visual.material.name == f"M_{streets.CAR_PARK_EDGE_MATERIAL}" == "M_kerb"
    v = _bng(top_mesh, region)
    tri = v[np.asarray(top_mesh.faces)]
    assert not _upright(tri[:, :, :2]).any()
    plan_top = shapely.union_all(shapely.polygons(tri[:, :, :2]))
    assert plan_top.symmetric_difference(geom).area < 1e-3
    assert np.abs(v[:, 2] - ground.sample(v[:, 0], v[:, 1]) - 0.03).max() < 1e-6
    # the aisles' tarmac meets it at one height: its own top is the ground + 0.03 too, on the same triangles
    tarmac = streets.surface_mesh(plan.carriageway, region, ground, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    tv = _bng(tarmac, region)
    tf = np.asarray(tarmac.faces)
    tv = tv[np.unique(tf[~_upright(tv[tf][:, :, :2])])]  # its top's, not its skirt's
    assert np.abs(tv[:, 2] - ground.sample(tv[:, 0], tv[:, 1]) - 0.03).max() < 1e-6
    meet = shapely.dwithin(plan.roads_near.boundary, shapely.points(v[:, :2]), 1e-3)
    assert meet.sum() >= 20
    z = steps.DrawnGround(None, [tarmac], (region.origin_e, region.origin_n)).streets(v[meet, 0], v[meet, 1])
    on = np.isfinite(z)
    assert on.sum() >= 10 and np.abs(z[on] - v[meet, 2][on]).max() < 1e-4
    # the pavement's own kerb stands over it where they meet
    paving = streets.paved_meshes(plan, region, ground)
    pav = steps.DrawnGround(None, paving, (region.origin_e, region.origin_n))
    edge = shapely.dwithin(plan.drawn_near.boundary, shapely.points(v[:, :2]), 1e-3) & ~meet
    assert edge.sum() >= 10
    zp = pav.streets(v[edge, 0], v[edge, 1])
    ok = np.isfinite(zp)
    assert ok.sum() >= 10 and (zp[ok] - v[edge, 2][ok]).min() > 0.1
    # the skirt: on the outline, its foot SKIRT_BELOW_M under the ground, its head on the top; all the way round
    sv = _bng(skirt_mesh, region)
    stri = sv[np.asarray(skirt_mesh.faces)]
    assert _upright(stri[:, :, :2]).all()
    assert shapely.distance(shapely.points(sv[:, :2]), geom.boundary).max() < 1e-3
    under = sv[:, 2] - ground.sample(sv[:, 0], sv[:, 1])
    assert ((np.abs(under + streets.SKIRT_BELOW_M) < 1e-6) | (np.abs(under - 0.03) < 1e-6)).all()
    head = [t[np.abs(t[:, 2] - ground.sample(t[:, 0], t[:, 1]) - 0.03) < 1e-6][:, :2] for t in stri]
    run = shapely.union_all([shapely.LineString(h) for h in head if len(h) == 2])
    # all round its outline (at 23 deg the plan leaves two hairline spikes, 1.1 and 1.4 m long and under 1e-5 m^2,
    # between the aisle's fillet and the footway's back, which its top's welded vertices close: no outline to skirt)
    clean = geom.buffer(-1e-3, join_style="mitre").buffer(1e-3, join_style="mitre")
    rings = [r for p in shapely.get_parts(clean) for r in shapely.get_rings(p)]
    assert len(rings) == 1 and clean.symmetric_difference(geom).area < 1e-3
    assert rings[0].difference(run.buffer(2e-3)).length < 1e-6 * rings[0].length


def test_a_car_park_wears_its_aisles_tarmac_running_on_across_the_join():
    """What it wears is the textures lane's (#177): for now its aisles' tarmac, the same photograph at the same tile and
    the same wear, so neither steps where a bay meets its aisle. `ground.wear` colours the car park's top as it colours
    the tarmac at the same place (the wear a function of place alone), its edging in the kerb's material not at all."""
    from scipy.spatial import cKDTree

    from vuckfield import ground, photos, textures
    region, plan, _, geom, _ = _car_park_scene(0.0)
    land = _Slope(0.02, 0.01)
    top, skirt = streets.car_park_mesh(geom, region, land)
    tarmac = streets.surface_mesh(plan.carriageway, region, land, streets.LIFT_CARRIAGEWAY_M, "tarmac")
    ground.wear([top, skirt, tarmac], region)
    v, tv = _bng(top, region), _bng(tarmac, region)
    c = np.asarray(top.visual.vertex_attributes["color"])
    assert len(c) == len(v) and (c[:, :3] < 255).mean() > 0.2  # worn: darker than the photograph in places
    assert (c == ground.tarmac_colours(v[:, 0], v[:, 1])).all()
    assert "color" not in getattr(skirt.visual, "vertex_attributes", {})
    # where the bays meet the aisles, the car park's vertices and the tarmac's at the same place wear alike
    tc = np.asarray(tarmac.visual.vertex_attributes["color"])
    d, k = cKDTree(tv[:, :2]).query(v[:, :2])
    same = d < 1e-4
    assert same.sum() >= 20 and (c[same] == tc[k[same]]).all()
    # and the same photograph (or, without the set, the same procedural asphalt), at the same tile
    assert photos.KINDS["car_park"] is photos.KINDS["tarmac"]
    assert textures.FLAT["car_park"] == textures.FLAT["tarmac"] and textures.SPECS["car_park"] == textures.SPECS["tarmac"]
    assert textures._wall_kinds("car_park") == ("car_park",) and textures.source("car_park") == textures.source("tarmac")
    assert np.array_equal(textures._make("car_park"), textures._make("tarmac"))  # without the set: the same asphalt


def test_a_car_park_across_a_seam_is_drawn_by_both_regions_each_to_the_line_meeting_there():
    """Two regions side by side each draw their side of a car park across their seam (as every street surface, D22):
    together exactly the car park, nothing twice, no skirt along the seam, one height on it; and its UVs in the world's
    phase, so its texture runs on across the line."""
    ground = _Slope()
    west, east = _region(max_e=E0 + 10.0), _region(min_e=E0 + 10.0, max_e=E0 + 400)
    park = shapely.box(E0 - 7.3, N0 + 3.1, E0 + 26.9, N0 + 30.7)
    tops, heads = [], []
    for region in (west, east):
        top, skirt = streets.car_park_mesh(park, region, ground)
        v = _bng(top, region)
        tops.append(shapely.union_all(shapely.polygons(v[np.asarray(top.faces)][:, :, :2])))
        sv = _bng(skirt, region)
        assert not (np.abs(sv[np.asarray(skirt.faces)][:, :, 0] - (E0 + 10.0)) < 1e-6).all(axis=1).any()
        on = np.abs(v[:, 0] - (E0 + 10.0)) < 1e-6
        heads.append({round(float(n), 4): float(z) for n, z in zip(v[on, 1], v[on, 2])})
        tile = meshes._tile(streets.CAR_PARK_MATERIAL)
        off = np.mod(np.asarray(top.visual.uv) * tile - v[:, :2] + tile / 2, tile) - tile / 2  # off whole tiles
        assert np.abs(off).max() < 1e-6
    assert tops[0].intersection(tops[1]).area < 1e-9
    assert shapely.union_all(tops).symmetric_difference(park).area < 1e-6
    shared = set(heads[0]) & set(heads[1])
    assert len(shared) >= 10 and all(abs(heads[0][k] - heads[1][k]) < 1e-6 for k in shared)


def test_no_car_park_draws_nothing():
    region = _region()
    assert streets.car_park_mesh(shapely.Polygon(), region, _Slope()) == []
    assert streets.car_park_mesh(None, region, _Slope()) == []
    assert streets.car_park_mesh(shapely.box(E0 + 300, N0, E0 + 330, N0 + 20), region, _Slope()) == []


def test_neighbours_warp_a_car_park_across_their_seam_alike():
    """A car park's outline is densified before the warp, as a road's (D22): a long edge across the seam whose far end
    lies where a third region weighs in on one side's field and not the other's (it is no neighbour of the first) is
    warped alike by both near the seam. Undensified, the two sides' edges part there."""
    a = Region(id="a", name="a", min_e=E0 - 400, min_n=N0, max_e=E0, max_n=N0 + 400, origin_e=E0 - 200, origin_n=N0,
               mesh_spacing_m=2.0)
    b = Region(id="b", name="b", min_e=E0, min_n=N0, max_e=E0 + 400, max_n=N0 + 400, origin_e=E0 + 200, origin_n=N0,
               mesh_spacing_m=2.0)
    c = Region(id="c", name="c", min_e=E0 + 400, min_n=N0, max_e=E0 + 800, max_n=N0 + 400, origin_e=E0 + 600,
               origin_n=N0, mesh_spacing_m=2.0)
    shifts = {"a": (0.5, -0.3), "b": (-0.4, 0.6), "c": (1.5, 1.2)}
    field_a = align.ShiftField([(a, shifts["a"]), (b, shifts["b"])])  # c lies 400 m off: not a's neighbour
    field_b = align.ShiftField([(b, shifts["b"]), (a, shifts["a"]), (c, shifts["c"])])
    park = _park(500, [(E0 - 30, N0 + 100), (E0 + 390, N0 + 100), (E0 + 390, N0 + 160), (E0 - 30, N0 + 160)])
    near = shapely.box(E0 - 1, N0, E0 + 1, N0 + 400)
    assert build.densified(park)
    # as every line that may cross a seam: roads, railways and platforms; not a house
    assert build.densified(Way(7, {"highway": "service"}, [(E0, N0), (E0, N0 + 50)]))
    assert build.densified(Way(8, {"railway": "rail"}, [(E0, N0), (E0, N0 + 50)]))
    assert build.densified(Way(9, {"railway": "platform"}, _ring([(E0, N0), (E0 + 5, N0), (E0 + 5, N0 + 50)])))
    assert not build.densified(Way(10, {"building": "house"}, _ring([(E0, N0), (E0 + 5, N0), (E0 + 5, N0 + 5)])))
    for densify, parted in ((build.densified, False), (lambda w: False, True)):
        (pa,), (pb,) = (align.warp_ways([park], f, densify_if=densify) for f in (field_a, field_b))
        gap = pa.polygon().intersection(near).symmetric_difference(pb.polygon().intersection(near)).area
        assert (gap > 1e-3) is parted, gap


# --- as built -------------------------------------------------------------------------------------------------------

def _glb(rid: str, key: str, material=None, but=None):
    """(vertices BNG (k, 3), faces (f, 3)) of a built region's glb (only its meshes in `material`, or all but those in
    `but`), or None."""
    m = regions.manifest(rid)
    if key not in m["files"]:
        return None
    scene = trimesh.load(regions.path(rid) / m["files"][key]["file"], force="scene")
    o = m["coordinates"]["origin_bng"]
    vs, fs, n = [], [], 0
    for g in scene.dump():
        if (material is not None and g.visual.material.name != material) or g.visual.material.name == but:
            continue
        v = np.asarray(g.vertices)
        vs.append(np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]]))
        fs.append(np.asarray(g.faces) + n)
        n += len(v)
    return (np.vstack(vs), np.vstack(fs)) if vs else None


def _tops(glb):
    """The plan of a glb's faces that look up (not skirts or walls)."""
    if glb is None:
        return shapely.Polygon()
    v, f = glb
    tri = v[f]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    up = nrm[:, 2] > 0.2 * np.linalg.norm(nrm, axis=1)
    return shapely.union_all(shapely.polygons(tri[up][:, :, :2]))


def _plan(glb):
    """The plan of every face of a glb with area (a building's roof covers its walls')."""
    if glb is None:
        return shapely.Polygon()
    v, f = glb
    tri = v[f][:, :, :2]
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2  # numpy 2 crosses only 3-vectors
    return shapely.union_all(shapely.polygons(tri[area > 1e-6]))


def _built():
    """(built regions, as built from the inputs as they are now; those built from other inputs)."""
    from vuckfield import inputs
    ids = [rid for rid in world.load_definition()["regions"] if regions.built(rid)]
    stale = {rid: why for rid in ids if (why := inputs.stale(rid))}
    return [rid for rid in ids if rid not in stale], stale


def _osm_parks(rid: str):
    """The region's car parks (is_car_park) from its OSM, warped as the build warps them: densified, then moved by the
    world's shift field round the region (its own shift, blended to each neighbour's across a seam: west-park's and
    town-centre's lie 2.2 m apart)."""
    region = Region.load(rid)
    ways = [w for w in osm.read_ways(sources.fetch_osm(region)) if streets.is_car_park(w)]
    field, _ = build.shift_field(region, build.region_alignment(region))
    ways = align.warp_ways(ways, field, densify_if=build.densified)
    return [shapely.make_valid(w.polygon()) for w in ways], [w.id for w in ways]


def test_built_car_parks_are_hard_standing_not_grass():
    """Over every built region with car parks inside its box: read 1 m in from each car park's outline as the build
    warps it, on a 1 m grid, less what the rule leaves out on purpose (D177.1): the survey's banks over 30 % (`steep`,
    as the build reads them) and a hedge's own ground (hedges.glb's tops grown by 0.25 m: the bays keep off each piece
    of the survey's low vegetation grown by COVER_M). Every point stands on something drawn: one of roads.glb's tops
    (the car park's own, its aisles, its footways), a building, a hedge, water, the railway or a landmark: at most 5
    points a region are grass (2 of 36,108 in town-centre; main before #177: about 80 %, 5.85 of 7.33 ha). None of its
    top lies on the survey's banks over 30 %. The car park is drawn once: its top overlaps no other top of roads.glb (the aisles' tarmac, a drive, a footway), no building and no hedge (coplanar with the tarmac, it
    would flicker). And the manifest's car_parks_m2 is the area of roads.glb's M_car_park tops."""
    from vuckfield.terrain import Terrain
    ids, stale = _built()
    read = 0
    material = f"M_{streets.CAR_PARK_MATERIAL}"
    for rid in ids:
        region = Region.load(rid)
        box = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n)
        parks, _ = _osm_parks(rid)
        inner = shapely.union_all([p.buffer(-1.0, join_style="mitre") for p in parks]).intersection(
            box.buffer(-1.0, join_style="mitre")) if parks else shapely.Polygon()
        counts = regions.manifest(rid)["counts"]
        park_tops = _tops(_glb(rid, "roads", material))
        assert counts.get("car_parks_m2", 0.0) == pytest.approx(park_tops.area, rel=2e-3, abs=0.5), rid
        hedge_tops = _tops(_glb(rid, "hedges"))
        others = shapely.union_all([_tops(_glb(rid, "roads", but=material)), _plan(_glb(rid, "buildings")), hedge_tops])
        assert park_tops.intersection(others).area < 0.05, (rid, park_tops.intersection(others).area)
        if inner.is_empty and park_tops.is_empty:
            continue
        survey = meshes.TerrainSurface(region, Terrain.from_geotiff(sources.fetch_dtm(region)))
        if not park_tops.is_empty:  # and never up a bank: none of it on the survey's triangles over 30 %
            up = park_tops.intersection(streets.steep(region, survey, park_tops, streets.CAR_PARK_SLOPE_MAX)).area
            assert up < 0.01, (rid, up)
        if inner.is_empty:
            continue
        inner = inner.difference(streets.steep(region, survey, inner, streets.CAR_PARK_SLOPE_MAX))
        drawn = shapely.union_all([_tops(_glb(rid, "roads")), _plan(_glb(rid, "buildings")), hedge_tops.buffer(0.25),
                                   _plan(_glb(rid, "water")), _plan(_glb(rid, "rail"))]
                                  + [_plan(_glb(rid, k)) for k in regions.manifest(rid)["files"]
                                     if k.startswith("landmark_")])
        shapely.prepare(drawn)
        x0, y0, x1, y1 = inner.bounds
        xy = np.stack(np.meshgrid(np.arange(x0 + 0.5, x1, 1.0), np.arange(y0 + 0.5, y1, 1.0)), axis=-1).reshape(-1, 2)
        xy = xy[shapely.contains_xy(inner, xy[:, 0], xy[:, 1])]
        grass = ~shapely.contains_xy(drawn, xy[:, 0], xy[:, 1])
        assert grass.sum() <= 5, (rid, len(xy), int(grass.sum()), xy[grass][:5].round(1).tolist())
        read += len(xy)
    if not ids:
        pytest.skip("no built region built from the inputs as they are" + (f" (stale: {sorted(stale)})" if stale else ""))
    assert read > 0 or not any(r in ids for r in ("town-centre", "west-park", "nursery-lane"))
    for rid in ids:  # it wears its aisles' tarmac (#177): their photograph, or neither
        tex = regions.manifest(rid)["textures"]
        assert tex.get("car_park") == tex["tarmac"], (rid, tex.get("car_park"), tex["tarmac"])
    if stale:
        pytest.skip(f"checked {ids}; not {sorted(stale)}, built from other inputs: python -m vuckfield build changed")


def _cars(rid: str):
    """Each car's (where, footprint BNG, ground under its middle AOD m) as cars.json gives it."""
    m = regions.manifest(rid)
    data = json.loads((regions.path(rid) / m["cars"]["file"]).read_text())
    f = data["fields"]
    o = m["coordinates"]["origin_bng"]
    out = []
    for row in data["cars"]:
        r = dict(zip(f, row))
        b = m["cars"]["bodies"][r["body"]]
        yaw = math.radians(r["yaw_deg"])
        nose = np.array([math.cos(yaw), -math.sin(yaw)])  # Unreal's yaw: 0 east, 90 south
        c = np.array([o["e"] + r["x_cm"] / 100, o["n"] - r["y_cm"] / 100])
        out.append((m["cars"]["where"][r["where"]], cars.rectangle(c, nose, b["length_m"], b["width_m"]),
                    r["ground_z_cm"] / 100))
    return out


def test_built_cars_in_a_car_park_stand_on_its_hard_standing():
    """Every car parked in a bay (Highlands Car Park's 22 on nursery-lane: on lawn before #177) stands wholly on the car
    park's top or its aisle's tarmac: every point of its footprint 0.1 m in on one of them, and its ground_z_cm the top
    under its middle (the car stands on it, 3 cm over the ground)."""
    from vuckfield import steps
    ids, stale = _built()
    ids = [rid for rid in ids if regions.manifest(rid).get("cars", {}).get("count")]
    if not ids:
        pytest.skip("no built region with parked cars" + (f" (stale: {sorted(stale)})" if stale else ""))
    seen = 0
    for rid in ids:
        m = regions.manifest(rid)
        o = m["coordinates"]["origin_bng"]
        parts = [g for g in trimesh.load(regions.path(rid) / m["files"]["roads"]["file"], force="scene").dump()
                 if g.visual.material.name in (f"M_{streets.CAR_PARK_MATERIAL}", "M_tarmac")]
        stand = shapely.union_all([_tops((np.column_stack([g.vertices[:, 0] + o["e"], -g.vertices[:, 2] + o["n"],
                                                           g.vertices[:, 1]]), np.asarray(g.faces))) for g in parts])
        shapely.prepare(stand)
        top = steps.DrawnGround(None, parts, (o["e"], o["n"]))
        for where, fp, z in _cars(rid):
            if where != "park":
                continue
            seen += 1
            inner = fp.buffer(-0.1, join_style="mitre")
            xy = np.stack(np.meshgrid(np.linspace(inner.bounds[0], inner.bounds[2], 12),
                                      np.linspace(inner.bounds[1], inner.bounds[3], 12)), axis=-1).reshape(-1, 2)
            xy = xy[shapely.contains_xy(inner, xy[:, 0], xy[:, 1])]
            off = ~shapely.contains_xy(stand, xy[:, 0], xy[:, 1])
            assert not off.any(), (rid, fp.centroid.wkt, int(off.sum()))
            c = fp.centroid
            assert abs(z - top.streets(np.array([c.x]), np.array([c.y]))[0]) < 0.005, (rid, c.wkt, z)
    assert seen >= 22 or "nursery-lane" not in ids, seen
    if stale:
        pytest.skip(f"checked {ids}; not {sorted(stale)}, built from other inputs: python -m vuckfield build changed")


def _neighbours():
    pairs = []
    ids = world.load_definition()["regions"] if world.WORLD_FILE.exists() else []
    for i, x in enumerate(ids):
        for y in ids[i + 1:]:
            rx, ry = Region.load(x), Region.load(y)
            line = shapely.box(rx.min_e, rx.min_n, rx.max_e, rx.max_n).boundary.intersection(
                shapely.box(ry.min_e, ry.min_n, ry.max_e, ry.max_n).boundary)
            if line.length > 0:
                pairs.append((x, y))
    return pairs


def _on_line(glb, line, axis, at):
    """The car park top's edges lying on the seam line: rows (t0, t1, z0, z1), t0 < t1, t along it."""
    if glb is None:
        return np.empty((0, 4))
    v, f = glb
    lo, hi = sorted((line.coords[0][axis], line.coords[-1][axis]))
    on = (np.abs(v[:, 1 - axis] - at) < 1e-3) & (v[:, axis] > lo - 1e-3) & (v[:, axis] < hi + 1e-3)
    tri = v[f]
    flat = ~_upright(tri[:, :, :2])
    rows = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = f[flat][:, i], f[flat][:, j]
        k = on[a] & on[b]
        rows.append(np.column_stack([v[a[k], axis], v[b[k], axis], v[a[k], 2], v[b[k], 2]]))
    out = np.vstack(rows)
    swap = out[:, 0] > out[:, 1]
    out[swap] = out[swap][:, [1, 0, 3, 2]]
    return out[out[:, 1] - out[:, 0] > 1e-4]


def _covered(rows):
    """The t intervals the rows cover, merged."""
    if not len(rows):
        return shapely.LineString()
    return shapely.union_all([shapely.LineString([(t0, 0), (t1, 0)]) for t0, t1, _, _ in rows])


@pytest.mark.parametrize("pair", _neighbours(), ids=lambda p: f"{p[0]}|{p[1]}")
def test_built_neighbours_draw_a_car_park_across_their_seam_once_meeting_on_the_line(pair):
    """Where a car park crosses a seam (as the OSM has it: the guard comes from the data, not the build), both regions
    draw it up to the line: their M_car_park tops cover the same stretches of the seam (to 5 cm all told) at one height
    (2 cm), and no top of one lies in the other's box."""
    x, y = pair
    if not (regions.built(x) and regions.built(y)):
        pytest.skip(f"{x} and {y} not both built")
    from vuckfield import inputs
    stale = {rid: why for rid in pair if (why := inputs.stale(rid))}
    if stale:
        pytest.skip("built from other inputs: " + "; ".join(f"{r} ({', '.join(w)})" for r, w in stale.items())
                    + ": python -m vuckfield build changed")
    rx, ry = Region.load(x), Region.load(y)
    bx, by_ = (shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in (rx, ry))
    seam = bx.boundary.intersection(by_.boundary)
    parks, ids = _osm_parks(x)
    material = f"M_{streets.CAR_PARK_MATERIAL}"
    glbs = [_glb(rid, "roads", material) for rid in pair]
    for g, other in zip(glbs, (by_, bx)):  # nothing drawn twice: each draws inside its own box
        assert _tops(g).intersection(other).area < 1e-3, pair
    crossing = 0
    for line in getattr(seam, "geoms", [seam]):
        if line.geom_type != "LineString" or line.length == 0:
            continue
        (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
        axis = 0 if abs(x1 - x0) > abs(y1 - y0) else 1
        at = y0 if axis == 0 else x0
        across = [p for p in parks if p.buffer(-1.0).intersects(line)]
        if not across:
            continue
        crossing += len(across)
        rows = [_on_line(g, line, axis, at) for g in glbs]
        cx, cy = _covered(rows[0]), _covered(rows[1])
        assert cx.length > 1.0 and cy.length > 1.0, (pair, cx.length, cy.length)
        assert cx.symmetric_difference(cy).length < 0.05, (pair, cx.length, cy.length)
        for t in np.unique(np.concatenate([rows[0][:, :2].ravel(), rows[1][:, :2].ravel()])):
            zs = []
            for r in rows:
                k = np.flatnonzero((r[:, 0] - 1e-3 <= t) & (t <= r[:, 1] + 1e-3))
                if len(k):
                    t0, t1, z0, z1 = r[k[0]]
                    zs.append(z0 + (z1 - z0) * np.clip((t - t0) / (t1 - t0), 0, 1))
            if len(zs) == 2:
                assert abs(zs[0] - zs[1]) < 0.02, (pair, t, zs)
    if not crossing:
        pytest.skip(f"no car park crosses {x}|{y}")
