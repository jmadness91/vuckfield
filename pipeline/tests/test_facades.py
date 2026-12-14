import math

import numpy as np
import pytest
import trimesh

from shapely.geometry import Polygon

from vuckfield import build, meshes, roofs, textures
from vuckfield.osm import Way
from vuckfield.region import REGIONS_DIR, Region
from vuckfield.terrain import Terrain

import regions  # tests/regions.py: real-data tests need locally built regions (D17)
from test_roofs import FOOTPRINTS  # simple, L-shaped, courtyard and square footprints

GROUND = 10.0


def region():
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=100, max_n=100, origin_e=50, origin_n=50,
                  mesh_spacing_m=2.0)


def surface():
    return meshes.TerrainSurface(region(), Terrain(np.full((120, 120), GROUND), west=-10, north=110, res=1.0))


def house(tags=None, square=((40, 40), (52, 40), (52, 48), (40, 48), (40, 40)), id_=1):
    return Way(id_, {"building": "house", "building:material": "brick", **(tags or {})}, list(square))


def parts(way, **kw):
    fitted = {way.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}  # two storeys, then a gable
    return {m.visual.material.name: m for m in meshes.building_meshes([way], region(), surface(), fitted, **kw)}


def test_house_walls_get_windows_below_the_eaves_and_plain_gables_above():
    p = parts(house())
    facade, gable = p["M_facade_brick_red"], p["M_brick_red"]
    up = lambda m: m.vertices[:, 1]  # glTF y-up
    assert up(facade).max() == pytest.approx(GROUND + 5.6)                 # facades stop at the eaves
    assert up(facade).min() == pytest.approx(GROUND)                       # and start at the floor (#83)
    wall_faces = np.abs(gable.face_normals[:, 1]) < 0.5                    # not the floor
    z = gable.triangles[wall_faces][:, :, 1]
    above, below = z.min(axis=1) >= GROUND + 5.6 - 1e-6, z.max(axis=1) <= GROUND + 1e-6
    assert (above | below).all()               # plain walls: the gables above the eaves, the plinth below the floor


def _jacobians(m):
    """(|u| per metre along the wall, v per metre up) for each wall triangle of a glTF mesh (y up)."""
    walls = np.abs(m.face_normals[:, 1]) < 0.5
    t, uv, nrm = m.triangles[walls], m.visual.uv[m.faces[walls]], m.face_normals[walls]
    along = np.column_stack([-nrm[:, 2], np.zeros(len(nrm)), nrm[:, 0]])  # horizontal, in the wall
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    a1, a2, z1, z2 = (e1 * along).sum(axis=1), (e2 * along).sum(axis=1), e1[:, 1], e2[:, 1]
    det = a1 * z2 - a2 * z1  # solve the uv differences in (along, up)
    ok = np.abs(det) > 1e-6
    du_da = (d1[:, 0] * z2 - d2[:, 0] * z1) / np.where(ok, det, 1)
    dv_dz = (a1 * d2[:, 1] - a2 * d1[:, 1]) / np.where(ok, det, 1)
    return np.abs(du_da[ok]), dv_dz[ok]


def test_every_wall_has_the_same_bays_and_storeys_and_windows_whole():
    """#80: bays of BAY_M on every wall and one storey height for the building, so brick keeps one size where wall
    pieces meet; the windows centred on each wall, none cut at its ends."""
    p = parts(house())
    f = p["M_facade_brick_red"]
    du, dv = _jacobians(f)
    assert np.allclose(du, 1 / textures.BAY_M)                            # 3 m bays everywhere
    storey = 5.6 / 2  # eaves 5.6 m above the floor: two storeys of 2.8 m, so no window row is cut by the roof
    assert np.allclose(dv, 1 / storey)
    v = f.visual.uv[:, 1]
    assert v.min() == pytest.approx(0.0) and v.max() == pytest.approx(2.0)  # from the floor (#83) to the eaves
    plain_du, plain_dv = _jacobians(p["M_brick_red"])                     # plain walls: the same scale
    assert np.allclose(plain_du, 1 / textures.BAY_M) and np.allclose(plain_dv, 1 / storey)
    # 12 m side walls: 4 whole bays; the 8 m gable ends, split at the ridge, laid out as one wall: 3 bays overhanging
    # each end by 0.5 m (two would leave 1 m margins showing part of a third window)
    e, n, _ = _bng(f)
    corner = (np.isclose(e, 40) | np.isclose(e, 52)) & (np.isclose(n, 40) | np.isclose(n, 48))
    u = f.visual.uv[corner, 0]
    reach = textures.WINDOW_REACH["x"][0] / textures.BAY_M
    frac = u - np.floor(u)
    edge = np.isclose(frac, 0) | np.isclose(frac, 1)
    assert (edge | (frac <= reach + 1e-9) | (frac >= 1 - reach - 1e-9)).all()  # a wall's ends show no window
    assert sorted(set(np.round(frac[~edge], 6))) == [round(0.5 / 3, 6), round(2.5 / 3, 6)]


def test_collinear_pieces_carry_one_layout():
    """#80: a wall whose outline has an extra node part way along is one wall to the texture: u runs on across the
    node."""
    square = ((40, 40), (44.5, 40), (52, 40), (52, 48), (40, 48), (40, 40))
    f = parts(house(square=square))["M_facade_brick_red"]
    e, n, z = _bng(f)
    south = np.unique(f.faces[np.isclose(n[f.faces], 40.0).all(axis=1)])  # the south wall's own vertices
    assert np.isclose(e[south], 44.5).any()                              # (the node is a vertex of the wall)
    assert np.allclose(f.visual.uv[south, 0], (e[south] - 40.0) / textures.BAY_M)  # as if the wall were one piece


def _wings(ea, eb, door=None):
    """A 16 x 8 m house of two wings side by side (x 40-48 and 48-56), their south fronts in line, eaves ea and eb."""
    import shapely
    a = roofs.Wing(roofs.Frame(44, 44, 1, 0, 4, 4), "gabled", ea, 3.0)
    b = roofs.Wing(roofs.Frame(52, 44, 1, 0, 4, 4), "gabled", eb, 3.0)
    roof = roofs.Roof("complex", GROUND, ea, 3.0, "lidar", wings=(a, b))
    return roofs.building_part_groups(shapely.box(40, 40, 56, 48), roof, GROUND - 0.5, (0.0, 0.0), floor_z=GROUND,
                                      facade=True, door=door)


def _layouts(part, scale=1.0, n=40.0):
    """How many layouts the wall at northing n draws: distinct offsets of u (in metres) against the easting."""
    on = np.isclose(part.verts[part.faces][:, :, 1], n).all(axis=1)
    i = np.unique(part.faces[on])
    x, u = part.verts[i, 0], part.uv[i, 0] * scale
    return min(len(set(np.round(u - x, 6))), len(set(np.round(u + x, 6))))


def _storey_heights(part):
    t, uv = part.verts[part.faces], part.uv[part.faces]
    dz, dv = t[:, 1:, 2] - t[:, :1, 2], uv[:, 1:, 1] - uv[:, :1, 1]
    ok = np.abs(dv) > 1e-6
    return sorted(set(np.round(dz[ok] / dv[ok], 4)))


def test_two_wings_fronts_in_line_with_the_same_windows_are_one_wall():
    """#80, batch 2's measure: two wings' fronts in line, eaves 0.3 m apart and each with two rows of windows, were
    laid out apart (their cut heights differed), so the bricks' perpends and the windows jumped at the join. They are
    one run now; a wing with a third row of windows starts its own (a window across the join would be cut by the
    lower wing's eaves)."""
    for ea, eb, layouts in ((5.4, 5.7, 1), (5.4, 8.1, 2)):
        g = _wings(ea, eb)
        assert _layouts(g["facade"], textures.BAY_M) == layouts, (ea, eb)
        assert _layouts(g["plain"]) == layouts, (ea, eb)  # the plinth below follows its facade


def test_a_low_wing_brings_the_buildings_storey_down_to_hold_its_windows():
    """#80, batch 2: a wing too low for a row of windows at the building's storey kept a storey of its own, so its
    bricks were another size (the owner: course height may differ between buildings, never within one). The building's
    storey comes down for it while that costs the house less than the wing's row; a porch too low for any keeps its
    own, and the house its storey."""
    g = _wings(5.4, 2.3)
    assert len(_storey_heights(g["facade"])) == 1                       # one storey: the low wing's row fits under it
    x = g["facade"].verts[g["facade"].faces][:, :, 0]
    assert (x.min(axis=1) >= 48 - 1e-6).any()                           # and the low wing keeps its windows
    assert len(_storey_heights(_wings(5.4, 1.6)["facade"])) == 2         # a 1.6 m porch: too low, its own storey
    assert roofs._building_storey([(5.4, 1.0), (1.6, 1.0)]) == pytest.approx(2.7)  # and the house keeps 2.7 m


@pytest.mark.parametrize("wings, rows", [
    ([(5.01, 1.0), (5.50, 1.0), (5.02, 1.0)], [2, 2, 2]),  # harlands w424502933: the main wing's 2.75 m cut a row
    ([(5.14, 1.0), (3.95, 2.0)], [2, 1]),                  # w431989795: a 3.95 m main wing's 3.4 m storey cut one
    ([(5.4, 1.0)], [2]), ([(8.1, 1.0)], [3]), ([(2.5, 1.0)], [1]),
])
def test_the_buildings_storey_keeps_every_wings_rows_of_windows(wings, rows):
    """Review of #80 batch 2: one storey per building from its main wing alone cost 1,020 wings in 901 buildings a
    row of windows, where a taller wing stood beside a lower main one. The storey is chosen over all the wings."""
    h = roofs._building_storey(wings)
    assert roofs.STOREY_RANGE_M[0] <= h <= roofs.STOREY_RANGE_M[1]
    assert [roofs._storeys(e, h) for e, _ in wings] == rows


def test_plain_walls_courses_start_where_the_facade_storeys_do():
    """#80, batch 2: a shop's walls away from the street draw its shop band as plain wall; their courses counted from
    the floor while the facade's storeys above start at the band's top, so courses jumped where they met (1,775
    joints in west-park). Plain walls count from the wing's storey origin: v is a whole storey at the band's top."""
    roof = roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")
    g = roofs.building_part_groups(house().polygon(), roof, GROUND - 0.5, (0.0, 0.0), floor_z=GROUND, facade=True,
                                   shop_band=textures.SHOP_BAND_M,
                                   street_wall=lambda p0, p1: abs(p0[1] - 40) < 1e-6 and abs(p1[1] - 40) < 1e-6)
    p = g["plain"]
    top = np.isclose(p.verts[:, 2], GROUND + textures.SHOP_BAND_M)
    assert top.sum() >= 4
    v = p.uv[top, 1] / textures.STOREY_M
    assert np.allclose(v, np.round(v), atol=1e-6)


def test_a_door_on_a_piece_too_short_for_it_goes_to_the_nearest_bay_of_its_wall():
    """#80, batch 2: a door whose wall piece (an outline node 2 m from the corner) holds no bay's door whole was laid
    out on that piece alone, cutting its neighbours' windows (all 75 partial windows left in the nine regions). It
    goes to the nearest bay of its wall that holds it; the wall stays one layout. Since #105 that is read along the
    whole wall: where the node lies on a straight wall, the door stands in the first bay, across it; where the wall
    turns there by more than roofs.DOOR_TURN_DEG (3 degrees: the outline's corner 0.1 m south), in the second, on
    the next piece."""
    roof = roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")
    for node, bay in (((42, 40), 40.0), ((42, 40 - 2 * math.tan(math.radians(3))), 43.0)):
        square = ((40, 40), node, (52, 40), (52, 48), (40, 48), (40, 40))
        g = roofs.building_part_groups(Polygon(square), roof, GROUND - 0.5, (0.0, 0.0), floor_z=GROUND, facade=True,
                                       door=(41.0, (40.0 + node[1]) / 2))
        x = g["door"].verts[:, 0]
        assert x.min() == pytest.approx(bay + textures.DOOR_REACH["x"][0], abs=0.01)  # bay 0 or 1 of 40-52
        assert x.max() == pytest.approx(bay + textures.DOOR_REACH["x"][1], abs=0.01)  # (along the bend)
        assert node[1] != 40 or _layouts(g["facade"], textures.BAY_M) == 1  # (reads the wall at n = 40)


def test_shop_has_a_shopfront_band_with_upper_floor_windows_above_it():
    p = parts(house({"building": "retail"}))
    shop = next(m for n, m in p.items() if n.startswith("M_shopfront_"))
    up = shop.vertices[:, 1]
    assert up.max() == pytest.approx(GROUND + textures.SHOP_BAND_M)
    assert shop.visual.uv[:, 1].max() == pytest.approx(1.0)                # the band is one tile tall
    facade = p["M_facade_brick_red"]
    assert facade.vertices[:, 1].min() == pytest.approx(GROUND + textures.SHOP_BAND_M)
    assert facade.visual.uv[:, 1].min() == pytest.approx(0.0)              # first floor windows start there


def test_a_shopfront_lays_whole_bays_on_its_wall():
    """Review of #80 batch 2: shopfronts took the walls' centred 3 m bays, whose ends can stop up to 0.8 m into a bay,
    and a shop window's glass reaches to 0.16 m of its bay's ends: 321 of 432 shop wall ends cut a window. A
    shopfront fits whole bays to each wall piece, as before #80 (its own tile: its scale need not match the brick)."""
    ten = ((40, 40), (50, 40), (50, 48), (40, 48), (40, 40))  # 10 m: three bays centred would overhang 0.5 m
    p = parts(house({"building": "retail"}, square=ten))
    shop = next(m for n, m in p.items() if n.startswith("M_shopfront_"))
    e, n, _ = _bng(shop)
    corner = (np.isclose(e, 40) | np.isclose(e, 50)) & (np.isclose(n, 40) | np.isclose(n, 48))
    u = shop.visual.uv[corner, 0]
    assert corner.any() and np.allclose(u, np.round(u), atol=1e-6)    # every wall end on a bay's edge


def test_shop_point_inside_makes_a_shopfront():
    w = house()
    shops = build._buildings_containing([w, house(id_=2, square=((0, 0), (5, 0), (5, 5), (0, 5), (0, 0)))],
                                        [(45.0, 44.0), (90.0, 90.0)])
    assert shops == frozenset({1})
    assert any(n.startswith("M_shopfront_") for n in parts(w, shops=shops))


@pytest.mark.parametrize("tags", [{"building": "garage"}, {"building": "warehouse"}])
def test_garages_and_warehouses_have_no_windows(tags):
    assert not any("facade" in n or "shopfront" in n for n in parts(house(tags)))


def test_landmarks_stay_flat_red():
    fitted = {1: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}
    names = {m.visual.material.name for m in meshes.building_meshes([house()], region(), surface(), fitted,
                                                                     override="landmark")}
    assert names == {"M_landmark"}


@pytest.mark.parametrize("shop_band", [None, textures.SHOP_BAND_M])
@pytest.mark.parametrize("shape", ["flat", "gabled", "gabled_x", "hipped"])
@pytest.mark.parametrize("name", list(FOOTPRINTS))
def test_split_walls_still_close_the_building(name, shape, shop_band):
    roof = roofs.Roof(shape, GROUND, 6.0, 0.0 if shape == "flat" else 3.0, "lidar")
    g = roofs.building_part_groups(FOOTPRINTS[name], roof, GROUND - 0.5, (0.0, 0.0), floor_z=GROUND,
                                   facade=True, shop_band=shop_band)
    assert len(g["facade"].faces) and (shop_band is None) == (len(g["shopfront"].faces) == 0)
    m = trimesh.Trimesh(*_geometry(roofs.Part.join(list(g.values()))), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight, f"{name}/{shape} has holes"
    assert m.volume > 0


@pytest.mark.parametrize("clad", [False, True])
@pytest.mark.parametrize("shape", ["gabled", "hipped"])
@pytest.mark.parametrize("name", list(FOOTPRINTS) + ["stepped"])
def test_a_house_with_a_door_on_a_raised_floor_still_closes(name, shape, clad):
    """Review of #80 batch 2: the plinth cut (#83), the door's notch on it and a clad house's cut at its first floor
    (#84c) were closed by no test: removing the plinth's door corners opened 6,000 edges in two regions unnoticed."""
    # stepped: a 1.2 m step at a corner, two short walls without windows: plain, cut at the first floor on a clad
    # house where they meet facades that are not
    poly = FOOTPRINTS.get(name) or Polygon([(40, 40), (50, 40), (50, 46.8), (48.8, 46.8), (48.8, 48), (40, 48)])
    ring = np.asarray(poly.exterior.coords)
    i = int(np.argmax(np.linalg.norm(np.diff(ring, axis=0), axis=1)))
    door = tuple((ring[i] + ring[i + 1]) / 2)  # the middle of the longest wall
    roof = roofs.Roof(shape, GROUND, 5.6, 3.0, "lidar")
    g = roofs.building_part_groups(poly, roof, GROUND - 1.2, (0.0, 0.0), floor_z=GROUND, facade=True, door=door,
                                   clad=clad)
    assert len(g["door"].faces) and (len(g["ground"].faces) > 0) == clad
    m = trimesh.Trimesh(*_geometry(roofs.Part.join(list(g.values()))), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight, f"{name}/{shape}/clad={clad} has holes"


def test_short_walls_get_no_windows():
    # a 1 m step in the footprint at (51..52, 47..48): its two 1 m walls stay plain
    stepped = ((40, 40), (52, 40), (52, 47), (51, 47), (51, 48), (40, 48), (40, 40))
    f = parts(house(square=stepped))["M_facade_brick_red"]
    c = f.triangles_center
    e, n = c[:, 0] + 50, -c[:, 2] + 50  # glTF x east, z south -> BNG
    on_step = ((np.abs(n - 47) < 1e-6) & (e > 51) & (e < 52)) | ((np.abs(e - 51) < 1e-6) & (n > 47) & (n < 48))
    assert not on_step.any()


def test_facade_textures_put_the_window_where_the_uvs_expect_it():
    img = np.asarray(textures.image("facade_brick_red")).astype(float)
    rows, cols = img.shape[:2]  # 256 procedural, 1024 photographic (D76)
    def at(x_m, y_m):  # metres across the bay, metres up from the floor -> pixel (image row 0 = top)
        return img[rows - 1 - int(y_m / textures.STOREY_M * rows), int(x_m / textures.BAY_M * cols)]
    glass, brick = at(1.2, 1.4), at(0.3, 1.4)
    assert glass.sum() < brick.sum() and glass[2] > glass[0]              # dark, bluish glass in the window
    assert at(1.2, 0.5).sum() > glass.sum()                               # wall below the sill


def _geometry(part):
    return part.verts, part.faces


@pytest.mark.parametrize("eave, storeys", [(2.5, 1), (5.6, 2), (6.9, 3), (8.0, 3), (4.3, 2), (1.0, 0)])
def test_a_buildings_storeys_fill_its_main_eaves(eave, storeys):
    h = roofs._storey_height(eave)
    assert roofs.STOREY_RANGE_M[0] <= h <= roofs.STOREY_RANGE_M[1]      # storeys stay storey-sized
    assert roofs._storeys(eave, h) == storeys                           # every row of windows under the eaves
    if storeys:
        assert roofs._facade_top(GROUND, GROUND + eave, h) == pytest.approx(GROUND + eave)
    else:
        assert roofs._facade_top(GROUND, GROUND + eave, h) is None       # too low for a window: plain


def test_a_lower_wing_whose_eaves_cut_its_top_window_ends_its_facade_at_a_storey():
    """#80: a wing 4.6 m to its eaves in a building of 2.8 m storeys holds one row of windows (a second would be cut
    by its roof): its facade ends at the first floor, plain wall above."""
    assert roofs._storeys(4.6, 2.8) == 1
    assert roofs._facade_top(GROUND, GROUND + 4.6, 2.8) == pytest.approx(GROUND + 2.8)
    # eaves under the next storey's sill: the facade goes up to them
    assert roofs._facade_top(GROUND, GROUND + 3.4, 2.8) == pytest.approx(GROUND + 3.4)


@pytest.mark.parametrize("length, bays, margin", [(12.0, 4, 0.0), (8.0, 3, -0.5), (7.0, 2, 0.5), (4.0, 1, 0.5),
                                                  (4.7, 2, -0.65), (2.0, 1, -0.5), (1.5, 1, -0.75)])
def test_bays_centre_the_windows_and_show_no_part_of_one(length, bays, margin):
    assert roofs._bays(length) == (bays, pytest.approx(margin))
    assert abs(margin) <= textures.WINDOW_REACH["x"][0] + 1e-9


def test_no_facade_below_the_floor():
    """#83: the wall below a raised ground floor repeated the facade tile's top downwards (a window's head half in the
    ground). It is plain wall now: no facade, shopfront or door below the floor, and v = 0 at the floor."""
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 1.8, 5.6, 3.0, "lidar")}
    for tags in ({}, {"building": "retail"}):
        p = {m.visual.material.name: m for m in meshes.building_meshes([house(tags)], region(), _AlongSlope(), fitted,
                                                                        street=STREET_SOUTH)}
        for name, m in p.items():
            if name.startswith(("M_facade_", "M_shopfront_", "M_door_")):
                assert m.visual.uv[:, 1].min() >= -1e-9, name


# --- front doors and street-facing shopfronts (#0026) ---------------------------------------------
import shapely  # noqa: E402

STREET_SOUTH = shapely.box(-10, 28, 110, 34)  # a street 6 m south of the house's south wall (n = 40)


def _bng(m):
    v = m.vertices  # glTF: x east, y up, z south, local to origin (50, 50)
    return v[:, 0] + 50, -v[:, 2] + 50, v[:, 1]


def test_a_house_gets_one_front_door_in_the_ground_storey_of_the_wall_facing_the_street():
    p = parts(house(), street=STREET_SOUTH)
    doors = [m for n, m in p.items() if n.startswith("M_door_brick_red_")]
    assert len(doors) == 1
    e, n, z = _bng(doors[0])
    assert np.allclose(n, 40.0)                                    # on the south wall, facing the street
    (x0, x1), (_, y1) = textures.DOOR_REACH["x"], textures.DOOR_REACH["y"]
    assert [e.min(), e.max()] == pytest.approx([43.0 + x0, 43.0 + x1])  # the door and lintel of the 3 m bay a quarter
    assert z.max() == pytest.approx(GROUND + 5.6 / 2 * y1 / textures.STOREY_M)  # up to its lintel's top
    assert z.min() == pytest.approx(GROUND)                        # from the floor (#83)
    uv = doors[0].visual.uv
    assert [uv[:, 0].min(), uv[:, 0].max()] == pytest.approx([x0 / textures.BAY_M, x1 / textures.BAY_M])  # the tile's
    assert [uv[:, 1].min(), uv[:, 1].max()] == pytest.approx([0.0, y1 / textures.STOREY_M])             # door alone
    without = parts(house())
    cell = p["M_brick_red"].area - without["M_brick_red"].area  # plain wall round the door, over its bay's window
    assert cell > 0.5
    assert p["M_facade_brick_red"].area + doors[0].area + cell == pytest.approx(without["M_facade_brick_red"].area)
    # (review of #80 batch 2: a door narrower than its bay's ground-floor window left that window's sill and lintel
    # showing round it: the facade draws nothing of that window now)
    assert _window_area_under(p["M_facade_brick_red"], 40.0, [0]) == pytest.approx(
        _window_area_under(without["M_facade_brick_red"], 40.0, [0]) - (2.2 - 0.8) / 3 * (2.41 - 0.83) / 2.7, abs=1e-6)


def test_the_door_adds_no_vertex_on_the_buildings_corners():
    f = parts(house(), street=STREET_SOUTH)["M_facade_brick_red"]
    e, n, z = _bng(f)
    corner = np.isclose(n, 40.0) & (np.isclose(e, 40.0) | np.isclose(e, 52.0))
    # Only the floor (#83: below it the plinth, plain; the side wall is cut there too) and the eaves: a vertex half
    # way up a corner would be a T-junction against the side wall.
    assert set(np.round(z[corner], 6)) == {GROUND, round(GROUND + 5.6, 6)}


def test_a_shop_has_shopfronts_only_on_walls_facing_the_street():
    p = parts(house({"building": "retail"}), street=STREET_SOUTH)
    shop = next(m for n, m in p.items() if n.startswith("M_shopfront_"))
    assert np.allclose(_bng(shop)[1], 40.0)                       # the south wall only
    assert not any(n.startswith("M_door_") for n in p)             # a shop's door is in its shopfront
    back = p["M_brick_red"]                                       # the other walls' ground floor: plain brick
    e, n, z = _bng(back)
    assert (np.isclose(n, 48.0) & np.isclose(z, GROUND + textures.SHOP_BAND_M)).any()  # its band top, in brick


@pytest.mark.parametrize("tags, shop, drawn", [({"building": "yes", "amenity": "fast_food"}, True, True),  # Greggs
                                               ({"building": "house", "amenity": "pub"}, True, True),  # Ringles Cross
                                               ({"building": "yes", "amenity": "bank"}, True, True),   # Nationwide
                                               ({"building": "yes", "amenity": "school"}, False, False),
                                               ({"building": "yes", "office": "estate_agent"}, False, False),
                                               ({"building": "garage", "amenity": "cafe"}, True, False)])
def test_a_shops_trade_tagged_on_its_building_way_makes_it_a_shop(tags, shop, drawn):
    """#148: an amenity of osm.SHOP_AMENITIES on the building way itself is a shop, as a shop point inside it is (35
    town-centre businesses: Greggs, Domino's, Nationwide, The Grill): shopfronts on the walls facing the street, and
    no front door of its own. A school or an office is not; a building with no windows draws none (nor is it one of
    build's frontages, which take `has_windows` and `is_shop`)."""
    w = house(tags)
    assert meshes.is_shop(w) == shop
    p = parts(w, street=STREET_SOUTH)
    fronts = [m for n, m in p.items() if n.startswith("M_shopfront_") and len(m.faces)]
    assert bool(fronts) == drawn
    if drawn:
        assert np.allclose(_bng(fronts[0])[1], 40.0)              # on the wall facing the street
    doors = [m for n, m in p.items() if n.startswith("M_door_") and len(m.faces)]
    assert bool(doors) == (meshes.has_windows(w) and not shop)   # a shop's door is in its shopfront


STREET_FAR_SOUTH = shapely.box(-10, 16, 110, 22)  # 18 m south of the south wall: its front (FRONT_REACH_M), no shop's


def _shop_drawn(eave, street, roof=None, id_=1, ground=None, **kw):
    w = house({"building": "yes", "amenity": "cafe"}, id_=id_)
    roof = roof or roofs.Roof("gabled", GROUND, eave, 3.0, "lidar")
    return {m.visual.material.name: m for m in meshes.building_meshes([w], region(), ground or surface(), {w.id: roof},
                                                                      street=street, **kw)}


def _drawn(p, prefix):
    return [m for n, m in p.items() if n.startswith(prefix) and len(m.faces)]


def _two_wings(south, north=None):
    """The 12 x 8 m house as two wings: across it (`north` given: a south half, n 40-44, its eaves `south`, and a north
    half, n 44-48), or side by side along the street (a west half, e 40-46, its eaves `south`, and an east half at 3 m:
    one storey)."""
    if north is not None:
        a = roofs.Wing(roofs.Frame(46, 42, 1, 0, 6, 2), "gabled", south, 1.5)
        b = roofs.Wing(roofs.Frame(46, 46, 1, 0, 6, 2), "gabled", north, 1.5)
    else:
        a = roofs.Wing(roofs.Frame(43, 44, 0, 1, 4, 3), "gabled", south, 1.5)
        b = roofs.Wing(roofs.Frame(49, 44, 0, 1, 4, 3), "gabled", 3.0, 1.5)
    lo, hi = min(a.eave, b.eave), max(a.ridge, b.ridge)
    return roofs.Roof("complex", GROUND, lo, hi - lo, "lidar", wings=(a, b))


@pytest.mark.parametrize("eave", [3.0, 3.7])  # one storey; a band whose top would stand within 0.5 m of the eaves
@pytest.mark.parametrize("street", [STREET_SOUTH, STREET_FAR_SOUTH])  # 6 m off; 18 m off, past SHOP_REACH_M
def test_a_shop_too_low_for_the_shop_band_is_drawn_with_a_front_door(eave, street):
    """#148: a shop draws its shopfronts in a band 3.3 m high, only under eaves 0.5 m over its top, and no door of its
    own (its door is in its shopfront). A one-storey shop drew neither: no way in (Maximum Diner, Millets, McDonald's,
    Co-op Food; Relish Bar And Grill of those #148 makes shops; Bluauto and the Scout Hut, set back from their street).
    It is drawn as any building with windows: its front door at the floor facing the street, its windows from the
    floor."""
    p = _shop_drawn(eave, street)
    assert not _drawn(p, "M_shopfront_")
    doors = _drawn(p, "M_door_")
    assert len(doors) == 1
    e, n, z = _bng(doors[0])
    assert np.allclose(n, 40.0) and z.min() == pytest.approx(GROUND)  # on the wall facing the street, at the floor
    assert _bng(_drawn(p, "M_facade_")[0])[2].min() == pytest.approx(GROUND)  # windows from the floor
    tall = _shop_drawn(5.6, STREET_SOUTH)
    assert _drawn(tall, "M_shopfront_") and not _drawn(tall, "M_door_")  # the same shop with a band: its shopfront
    # with no street surfaces, only a carriageway, every wall may take a shopfront (building_part_groups' default)
    assert len(_drawn(_shop_drawn(eave, None, roads=street), "M_door_")) == 1


class _FrontSlope:
    """Ground falling 0.1 m per metre northwards, away from the street: the house's front (n = 40) 0.8 m over its
    back, so its floor (at the front) stands over its lowest ground."""

    def sample(self, e, n):
        return GROUND + 0.1 * (40.0 - np.asarray(n, dtype=float))


@pytest.mark.parametrize("eave, band", [(3.79, False), (3.81, True)])  # over the floor
@pytest.mark.parametrize("sloped", [False, True])
@pytest.mark.parametrize("near", [True, False])  # a street 6 m off its front; 18 m off, past SHOP_REACH_M
def test_a_shop_draws_its_shopfront_or_its_door_either_side_of_the_band_s_clearance(eave, band, sloped, near):
    """#148: the band needs eaves SHOP_CLEAR_M (0.5 m) over its 3.3 m top, read from the floor at the front (on a slope
    falling away from the street, over the lowest ground, where the roof's heights are read from). Just under that,
    the shop has its door; just over, its shopfront on a wall facing a street, or with none facing one its blank band
    (#154). Never neither but there."""
    ground = _FrontSlope() if sloped else surface()
    base = float(ground.sample(46.0, 48.0))  # the roof's heights over the back's ground: 0.8 m under the floor sloped
    roof = roofs.Roof("gabled", base, eave + GROUND - base, 3.0, "lidar")
    stats = {}
    p = _shop_drawn(eave, STREET_SOUTH if near else STREET_FAR_SOUTH, roof=roof, ground=ground, stats=stats)
    assert bool(_drawn(p, "M_shopfront_")) == (band and near)
    assert bool(_drawn(p, "M_door_")) == (not band)
    assert stats.get("shopfronts", 0) == (band and near)  # the manifest counts the shopfronts drawn, not the shops


def test_a_shop_whose_low_wing_alone_faces_the_street_is_drawn_with_a_front_door():
    """#148, review: a shop with its low wing on the street and a wing tall enough for the band behind it drew its
    band on the tall wing's walls (no shopfront: none faces the street), its low wing's windows from the floor, and no
    door (Amira's Kitchen, Fuller & Scott, Thorne). A shop that draws no shopfront though a wall of it faces a street is
    drawn as any building with windows, its front door included."""
    p = _shop_drawn(3.0, STREET_SOUTH, roof=_two_wings(3.0, 5.6))
    assert not _drawn(p, "M_shopfront_")
    doors = _drawn(p, "M_door_")
    assert len(doors) == 1 and np.allclose(_bng(doors[0])[1], 40.0)  # on the wall facing the street
    behind = _shop_drawn(3.0, STREET_FAR_SOUTH, roof=_two_wings(3.0, 5.6))  # no wall facing a street: its blank
    assert not _drawn(behind, "M_shopfront_") and not _drawn(behind, "M_door_")  # band on the tall wing, as before


@pytest.mark.parametrize("id_", [1, 2, 3])  # its door's point a quarter, three quarters and half way along the front
def test_a_shop_with_a_shopfront_draws_no_door_on_its_low_wing(id_):
    """#148: a shop with a tall wing and a one-storey wing side by side on the street draws its shopfront on the tall
    wing and the low wing's windows from the floor; its door is in its shopfront, wherever its front door's point."""
    p = _shop_drawn(5.6, STREET_SOUTH, roof=_two_wings(5.6), id_=id_)
    assert _drawn(p, "M_shopfront_")
    assert not _drawn(p, "M_door_")


def test_a_shop_with_no_wall_facing_a_street_keeps_its_blank_band():
    """#148 leaves this shop as it was: tall enough for the band but with no wall within SHOP_REACH_M of a street (11
    units on Bell Lane, west-park), it draws the band as plain wall all round, its windows above, and no door
    (a shopfront on a wall facing a car park or a yard is #154's)."""
    stats = {}
    p = _shop_drawn(5.6, STREET_FAR_SOUTH, stats=stats)
    assert not _drawn(p, "M_shopfront_") and not _drawn(p, "M_door_")
    assert _bng(_drawn(p, "M_facade_")[0])[2].min() == pytest.approx(GROUND + textures.SHOP_BAND_M)
    assert not stats.get("shopfronts")  # a shop, drawing none


def test_a_shop_faces_a_street_straight_out_from_a_wall_within_shop_reach():
    """#148: whether a shop that draws no shopfront takes its front door reads its walls outward, as street_wall reads
    them for a shopfront, however its outline runs; a street 18 m off is past SHOP_REACH_M."""
    from shapely.geometry.polygon import orient
    deep = shapely.box(40, 40, 52, 60)  # 20 m deep: from its back wall, inward, the street is out of reach
    assert meshes._faces_street(deep, STREET_SOUTH)
    assert meshes._faces_street(orient(deep, -1.0), STREET_SOUTH)
    assert meshes._faces_street(deep, shapely.box(-10, 24, 110, 28))  # 12 m off: within reach
    assert not meshes._faces_street(deep, STREET_FAR_SOUTH)


def test_a_door_in_the_end_bay_leaves_the_corners_and_the_eaves_clean():
    """Reviewer: 82 % of doors put a vertex half way up a corner (T-junction against the side wall)."""
    p = parts(house(square=((40, 40), (49, 40), (49, 48), (40, 48), (40, 40))), street=STREET_SOUTH)  # bay 0 of 3
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    assert _bng(door)[0].min() == pytest.approx(40.0 + textures.DOOR_REACH["x"][0])  # inset from the corner
    e, n, z = _bng(p["M_facade_brick_red"])
    south = np.isclose(n, 40.0)
    for x in (40.0, 49.0):
        assert set(np.round(z[south & np.isclose(e, x)], 6)) == {GROUND, round(GROUND + 5.6, 6)}
    assert sorted(np.round(e[south & np.isclose(z, GROUND + 5.6)], 6).tolist()) in ([40.0, 49.0], [40.0, 40.0, 49.0, 49.0])


class _Slope:
    """Ground falling 0.2 m per metre northwards: the street (south) side is 1.6 m above the back."""

    def sample(self, e, n):
        return GROUND + 0.2 * (50.0 - np.asarray(n, dtype=float))


def test_on_a_slope_the_storeys_count_from_the_ground_at_the_front_door():
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _Slope(), fitted, street=STREET_SOUTH)}
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    front = GROUND + 0.2 * (50 - 40)                                # the ground at the south wall
    e, n, z = _bng(door)
    v = door.visual.uv[:, 1]
    # v = 0 is the floor: the door's bottom edge is where v crosses 0, which must be the ground at the front.
    lo, hi = z.min(), z.max()
    v_lo, v_hi = v.min(), v.max()
    assert lo + (0 - v_lo) / (v_hi - v_lo) * (hi - lo) == pytest.approx(front)


class _AlongSlope:
    """Ground rising 0.15 m per metre eastwards, along the house's south (street) wall: 1.8 m over its 12 m."""

    def sample(self, e, n):
        return GROUND + 0.15 * (np.asarray(e, dtype=float) - 40.0)


def test_a_front_door_stands_on_the_highest_ground_across_it():
    """#73: the ground floor was at the ground at the door's point, so ground rising along the front wall, or raised
    against it by a levelled street, buried the sill (1,286 doors by more than 5 cm, up to 0.945 m). Now the floor, and
    the door's bottom with it, is at the highest ground across the door as the wall draws it: read from the drawn door
    itself, since on a wall of an even number of bays the door's point lies on a bay boundary, and a span worked out
    apart from the wall's own drawing took the other bay for 353 of harlands' 914 doors (review of #73)."""
    way = house()  # its 12 m street wall has four bays: the door's point is on a boundary, wherever DOOR_AT puts it
    fitted = {way.id: roofs.Roof("gabled", GROUND + 1.8, 5.6, 3.0, "lidar")}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _AlongSlope(), fitted,
                                                                    street=STREET_SOUTH)}
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    e, n, z = _bng(door)
    v = door.visual.uv[:, 1]
    bottom = z.min() + (0 - v.min()) / (v.max() - v.min()) * (z.max() - z.min())  # where v = 0: the floor
    span = np.linspace(e.min(), e.max(), 9)  # the door's own width along the wall
    assert bottom == pytest.approx(_AlongSlope().sample(span, np.full(9, 40.0)).max())
    front = meshes.front_door(way, None, STREET_SOUTH)
    assert bottom > _AlongSlope().sample(*front) + 0.05  # over the ground at its point, where the floor stood before


class _DownSlope:
    """Ground falling 0.15 m per metre eastwards along the house's south wall."""

    def sample(self, e, n):
        return GROUND + 1.8 - 0.15 * (np.asarray(e, dtype=float) - 40.0)


@pytest.mark.parametrize("ground", [_AlongSlope(), _DownSlope()])
def test_a_door_drawn_away_from_its_point_stands_on_the_ground_across_it(ground):
    """Review of #80 batch 2: the door is drawn in its wall's bay nearest its point, up to a bay or more from it, and
    the floor, read at the point, was only ever raised to the ground across the drawn door: 50 sills stood more than
    0.1 m over it (up to 0.55 m). The floor follows the drawn door down as well as up."""
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 1.8, 5.6, 3.0, "lidar")}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), ground, fitted,
                                                                    street=STREET_SOUTH)}
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    e, n, z = _bng(door)
    v = door.visual.uv[:, 1]
    bottom = z.min() + (0 - v.min()) / (v.max() - v.min()) * (z.max() - z.min())
    span = np.linspace(e.min(), e.max(), 9)
    assert bottom == pytest.approx(ground.sample(span, np.full(9, 40.0)).max())


def test_a_door_keeps_a_persons_height_on_low_storeys():
    """Review of #80 batch 2: one storey per building drew the door at it, so a house of two 2.1 m storeys had a
    1.63 m door (707 doors under 1.71 m, against 474 on main). The door is drawn at a storey of DOOR_STOREY_M at
    least, its notch rising into the storey above, under that row's window sills."""
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND, 4.2, 3.0, "lidar")}  # eaves 4.2 m: two storeys of 2.1 m
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), surface(), fitted,
                                                                    street=STREET_SOUTH)}
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    _, _, z = _bng(door)
    v = door.visual.uv[:, 1]
    storey = (z.max() - z.min()) / (v.max() - v.min())
    assert storey == pytest.approx(roofs.DOOR_STOREY_M)                    # a 1.94 m leaf, not 1.63 m
    assert v.min() == pytest.approx(0.0) and v.max() == pytest.approx(textures.DOOR_REACH["y"][1] / textures.STOREY_M)
    first_sill = GROUND + 2.1 * (1 + textures.WINDOW_REACH["y"][0] / textures.STOREY_M)
    assert z.max() < first_sill                                            # under the first floor's window sills
    assert np.allclose(_jacobians(p["M_facade_brick_red"])[1], 1 / 2.1)    # the walls keep the building's storey


class _Bank:
    """Level ground at the street (south) rising behind the house to 1.5 m over it at its north wall (n = 48): a house
    cut into a slope."""

    def sample(self, e, n):
        return GROUND + 1.5 * np.clip((np.asarray(n, dtype=float) - 44.0) / 4.0, 0.0, 1.0) + 0 * np.asarray(e, float)


def _window_area_under(f, n_wall, rows, bays=None):
    """UV area of a facade mesh's triangles on the wall at northing n_wall that falls in the windows of `rows` (and of
    `bays`, counted along the wall's run, if given)."""
    from shapely.geometry import Polygon as P, box
    e, n, _ = _bng(f)
    on = np.isclose(n[f.faces], n_wall).all(axis=1)
    (x0, x1), (y0, y1) = textures.WINDOW_REACH["x"], textures.WINDOW_REACH["y"]
    tile = textures.SPECS[f.visual.material.name[2:]].tile_m
    tile = tile if isinstance(tile, tuple) else (tile, tile)
    area = 0.0
    for tri in f.visual.uv[f.faces[on]] * tile:  # (a clad facade's texture is four storeys tall)
        t = P(tri)
        for j in range(int(np.floor(tri[:, 0].min())) - 1, int(np.ceil(tri[:, 0].max())) + 1):
            if bays is not None and j not in bays:
                continue
            for k in rows:
                area += t.intersection(box(j + x0 / textures.BAY_M, k + y0 / textures.STOREY_M,
                                           j + x1 / textures.BAY_M, k + y1 / textures.STOREY_M)).area
    return area


@pytest.mark.parametrize("wall", ["brick_red", "tile_hung"])
def test_no_window_is_drawn_under_the_ground(wall):
    """#88: on a wall cut into a slope, ground-floor windows sat in the bank (1,601 sills more than 5 cm under the
    ground on batch 2's build). A window cell whose sill the ground along the wall stands over is plain wall: the
    north wall keeps its first floor's windows, none on the ground floor; the south (street) wall keeps both."""
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _Bank(), fitted,
                                                                    street=STREET_SOUTH, walls={way.id: wall})}
    f = p[f"M_facade_{wall}"]
    assert _window_area_under(f, 48.0, [0]) == 0.0                      # no ground-floor window in the bank
    assert _window_area_under(f, 48.0, [1]) > 0.1                        # the first floor's are there
    assert _window_area_under(f, 40.0, [0]) > 0.1                        # and the street's ground floor
    brick = p["M_brick_red"]
    e, n, z = _bng(brick)
    north = np.isclose(n[brick.faces], 48.0).all(axis=1)
    assert z[brick.faces[north]].max() > GROUND + 2.0                    # the cells are brick, up past the windows


class _BankEast:
    """Ground rising behind the house to `rise` over it at its north wall, but only east of e = 48.5: the north wall's
    east bay is in the bank, its next bay west is not."""

    def __init__(self, rise):
        self.rise = rise

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        return GROUND + self.rise * np.clip((n - 44.0) / 4.0, 0.0, 1.0) * (e > 48.5)


@pytest.mark.parametrize("wall", ["brick_red", "tile_hung"])
@pytest.mark.parametrize("rise, rows", [(0.97, [0]), (1.5, [0]), (4.0, [0, 1])])
def test_a_buried_window_across_a_joint_is_plain_on_both_pieces(rise, rows, wall):
    """Review of #88: the north wall has a node 3 cm inside its east bay's window (a joint of two pieces of one wall);
    the window was judged on the run but its 8 cm share of the next piece dropped, so a strip of it stayed in the bank.
    Its share is drawn plain too; the bank's east end only (each window's ground read where it stands along the run);
    and from just over the sill (0.97 m: the sill is 0.86 m up) to two rows deep (4 m: a clad house's cell is then cut
    at its first floor, the cladding above it)."""
    square = ((40, 40), (52, 40), (52, 48), (49.83, 48), (40, 48), (40, 40))
    way = house(square=square)
    fitted = {way.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _BankEast(rise), fitted,
                                                                    street=STREET_SOUTH, walls={way.id: wall})}
    f = p[f"M_facade_{wall}"]
    assert _window_area_under(f, 48.0, rows, bays=[0]) == 0.0           # the east bay's buried windows: none
    assert _window_area_under(f, 48.0, [0], bays=[1]) > 0.1             # the next bay's, out of the bank: drawn
    assert _window_area_under(f, 48.0, [2], bays=[0]) == 0.0 or rows != [0, 1]  # (no third row: eaves at 5.6 m)
    if wall == "tile_hung":
        clad = p["M_tile_hung"]
        e, n, z = _bng(clad)
        north = np.isclose(n[clad.faces], 48.0).all(axis=1)
        assert not north.any() or z[clad.faces[north]].min() >= GROUND + 2.8 - 1e-6  # brick below the first floor
    g = roofs.building_part_groups(Polygon(square), fitted[way.id], GROUND - 1.2, (0.0, 0.0), floor_z=GROUND,
                                   facade=True, door=(46.0, 40.0), clad=wall == "tile_hung",
                                   wall_ground=lambda x, y: _BankEast(rise).sample(np.asarray(x), np.asarray(y)))
    m = trimesh.Trimesh(*_geometry(roofs.Part.join(list(g.values()))), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("clad", [False, True])
@pytest.mark.parametrize("name", list(FOOTPRINTS))
def test_a_house_cut_into_a_bank_still_closes(name, clad, axis):
    """#88: the buried windows' cells are notches in the facade like the door's: the band under them takes their
    corners, a clad house's cells are cut at its first floor with the facade's sides taking the cut, and a cell across
    a joint of two pieces of one wall (a gable end split at its ridge) is cut at the same height on both."""
    poly = FOOTPRINTS[name]
    ring = np.asarray(poly.exterior.coords)
    i = int(np.argmax(np.linalg.norm(np.diff(ring, axis=0), axis=1)))
    door = tuple((ring[i] + ring[i + 1]) / 2)
    lo, hi = ring[:, axis].min(), ring[:, axis].max()
    bank = lambda *xy: GROUND + 4.0 * np.clip((np.asarray(xy[axis], float) - lo) / max(hi - lo, 1e-9), 0, 1)  # noqa
    roof = roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")
    g = roofs.building_part_groups(poly, roof, GROUND - 1.2, (0.0, 0.0), floor_z=GROUND, facade=True, door=door,
                                   clad=clad, wall_ground=bank)
    m = trimesh.Trimesh(*_geometry(roofs.Part.join(list(g.values()))), process=False)
    m.merge_vertices(digits_vertex=5)
    assert m.is_watertight, f"{name}/clad={clad} has holes"


def test_a_door_is_not_lost_to_its_sill():
    """#73: where the ground across the door stands so high over the ground at its point that a floor raised to it
    leaves no storey under the eaves, the door stays, on the floor at its point (new-town w454072647 lost its door
    when the ground against its wall rose 0.95 m)."""
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 1.8, 5.6, 3.0, "lidar")}

    class _Steep:  # 1.2 m per metre along the front wall: the sill's ground is metres over the point's
        def sample(self, e, n):
            return GROUND + 1.2 * (np.asarray(e, dtype=float) - 40.0)
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _Steep(), fitted,
                                                                    street=STREET_SOUTH, stats=stats)}
    assert stats.get("front_doors") == 1 and stats.get("doors_kept_low") == 1
    assert any(n.startswith("M_door_") for n in p)


def test_the_front_door_faces_a_road_rather_than_a_path_at_the_back():
    path_north = shapely.box(-10, 50, 110, 51.5)                     # a footpath 2 m behind the house
    roads = STREET_SOUTH                                              # the road 6 m in front
    p = parts(house(), street=shapely.union_all([path_north, roads]), roads=roads)
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    assert np.allclose(_bng(door)[1], 40.0)


def test_a_house_out_of_reach_of_every_street_still_gets_a_door_facing_the_nearest_road():
    far_east = shapely.box(95, 0, 100, 100)                         # 43 m east of the house
    door = next(m for n, m in parts(house(), street=far_east, roads=far_east).items() if n.startswith("M_door_"))
    assert np.allclose(_bng(door)[0], 52.0)                          # on the east wall


def test_the_front_door_faces_the_public_road_not_the_driveway_beside_the_house():
    driveway = shapely.box(52.5, 30, 55.5, 60)                     # 0.5 m east of the house
    road_south = STREET_SOUTH
    p = parts(house(), street=shapely.union_all([driveway, road_south]),
              roads=shapely.union_all([driveway, road_south]), public=road_south)
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    assert np.allclose(_bng(door)[1], 40.0)                        # the south wall, facing the road


def test_a_wall_clipped_at_its_eave_stays_on_the_wall():
    """#78: a gable wall's corner kept within EPS_M above the eave cut put the clip's crossing on the rake past the
    wall's end (t > 1), folding a sliver back over the wall's face: its normal pointed into the house (3 Shepherds
    Way's west wall, 53.1383927 against the cut 53.1383921)."""
    length, eave = 1.866, 53.1383921
    wall = [(0.0, 46.657), (length, 46.657), (length, 54.196), (0.0, eave + 6e-7)]
    pts = roofs._clip_band(wall, None, eave)
    assert all(-1e-12 <= s <= length + 1e-12 for s, _ in pts)
    assert all(z <= eave + roofs.EPS_M for _, z in pts)
    above = roofs._clip_band(wall, eave, None)                      # the gable over it, likewise
    assert all(-1e-12 <= s <= length + 1e-12 for s, _ in above)


def test_slivers_are_dropped_with_the_vertices_only_they_use():
    """#78: a zero-area triangle's normal is noise, and trimesh weighs it by its 180-degree corner, turning the
    shared vertex's normal into the building."""
    v = np.array([[0, 0, 0], [2, 0, 0], [2, 0, 3], [0, 0, 3], [0, 0, 3 + 1e-9], [5, 5, 5]], float)
    f = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4]])                 # a wall, and a sliver up its corner
    part = roofs.Part(v, f, v[:, :2].copy()).without_slivers()
    assert part.faces.tolist() == [[0, 1, 2], [0, 2, 3]] and len(part.verts) == 4
    m = trimesh.Trimesh(part.verts, part.faces, process=False)
    assert np.allclose(m.vertex_normals, [0, -1, 0])
    flat_on_end = roofs.Part(np.array([[0, 0, 0], [1, 0, 0], [0.5, 0, 0.01]]), np.array([[0, 1, 2]]), np.zeros((3, 2)))
    assert len(flat_on_end.without_slivers().faces) == 1             # a wall's triangle: area, though none in plan
    assert len(flat_on_end.without_slivers(plan=True).faces) == 0     # a roof's: on end, so dropped


def test_a_needle_does_not_tilt_its_neighbours_normals():
    """#78: a roof face's triangle 0.1 mm wide (two corners a hair apart, their heights unified with a neighbouring
    face's) has a normal far off the face's; weighted by its 90-degree corner it tilted the shared vertex's normal by up
    to 30 degrees. Weighted by area, it cannot."""
    v = np.array([[0, 0, 0], [4, 0, 2], [0, 4, 0], [1e-4, 0, 3e-5]], float)  # a 2-in-4 roof plane, and a needle
    part = roofs.Part(v, np.array([[0, 1, 2], [0, 3, 1]]), v[:, :2].copy())
    m = meshes._from_part(part, "roof_slate")
    plane = m.face_normals[0]
    assert np.degrees(np.arccos(np.clip(m.face_normals[1] @ plane, -1, 1))) > 45  # the needle's own: far off
    assert np.degrees(np.arccos(np.clip(m.vertex_normals[m.faces[0]] @ plane, -1, 1))).max() < 0.1


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_no_built_facade_shopfront_or_door_reaches_below_its_floor(region_id):
    """#83 on the real build: the wall below a raised floor drew the facade tile's top (a window head half in the
    ground; 145,399 m2 over the nine regions on d01a57c). No facade, shopfront or door vertex is below its floor
    (v < 0), clad facades too: the plinth is plain wall."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    scene = trimesh.load(regions.path(region_id) / "buildings.glb", force="scene", process=False)
    for name, g in scene.geometry.items():
        if g.visual.material.name.startswith(("M_facade_", "M_shopfront_", "M_door_")):
            assert g.visual.uv[:, 1].min() >= -1e-6, f"{region_id} {g.visual.material.name}"


# #148: businesses on the High Street whose own way names their trade (no shop point inside): Greggs, Domino's,
# Nationwide, Star of Bengal, The Grill; each fronts the street
TRADES_ON_THE_WAY = {416513580: "fast_food", 420010942: "fast_food", 420010945: "bank", 420010946: "restaurant",
                     424171392: "fast_food"}
# #148: shops that can draw no shopfront on a wall facing their street (one storey, or only a low wing on the street)
SHOPS_WITH_A_DOOR = {421838016: "Millets", 274789603: "McDonald's", 460094861: "Amira’s Kirchen",
                     468507870: "Fuller & Scott"}


@regions.needs("town-centre")
def test_the_high_streets_businesses_tagged_on_their_own_way_draw_shopfronts():
    """#148 on the real build: 35 town-centre businesses carry their amenity on the building way, not as a point
    inside it, and drew no shopfront. Each of these draws shopfront glass on its own walls and no front door there.
    And shops that can draw no shopfront on a wall facing their street, which drew neither, draw their front door. A
    wall's triangles are a building's where, 0.25 m in from the wall, they stand inside its outline as drawn (OSM
    shifted by the built region's alignment): the next shop's shopfront can stand within 0.3 m of this one's outline
    (Wildfire Vape's, 15.7 m^2 along Millets', review). The manifest counts the buildings that draw a shopfront."""
    from vuckfield import align, osm
    r = Region.load("town-centre")
    a = regions.manifest("town-centre")["osm_alignment"]
    field = align.ShiftField([(r, (a["dx_east_m"], a["dy_north_m"]))] + [
        (Region.load(o), (v["dx_east_m"], v["dy_north_m"])) for o, v in a.get("nearby", {}).items()])
    raw = osm.read_ways(r.cache_dir / "map.osm")
    owned = align.warp_ways(osm.buildings(raw, r), field)
    ways = {w.id: w for w in owned if w.id in TRADES_ON_THE_WAY or w.id in SHOPS_WITH_A_DOOR}
    assert {i: w.tags.get("amenity") for i, w in ways.items() if i in TRADES_ON_THE_WAY} == TRADES_ON_THE_WAY
    assert {i: w.tags.get("name") for i, w in ways.items() if i in SHOPS_WITH_A_DOOR} == SHOPS_WITH_A_DOOR
    scene = trimesh.load(regions.path("town-centre") / "buildings.glb", force="scene", process=False)
    tree = shapely.STRtree([w.polygon() for w in owned])

    def owned_area(prefix):  # way id -> m^2 of this material's wall triangles on its own walls
        out = {}
        for g in scene.geometry.values():
            if not g.visual.material.name.startswith(prefix):
                continue
            c, nrm = g.triangles_center, g.face_normals
            h = np.c_[nrm[:, 0], -nrm[:, 2]]  # the wall's outward normal in plan (east, north)
            wall = np.linalg.norm(h, axis=1) > 0.3
            h = h[wall] / np.linalg.norm(h[wall], axis=1)[:, None]
            pts = shapely.points(c[wall, 0] + r.origin_e - 0.25 * h[:, 0], r.origin_n - c[wall, 2] - 0.25 * h[:, 1])
            for p, k in zip(*tree.query(pts, predicate="within")):
                out[owned[k].id] = out.get(owned[k].id, 0.0) + float(g.area_faces[wall][p])
        return out
    shopfront, door = owned_area("M_shopfront_"), owned_area("M_door_")
    for i, w in ways.items():
        if i in TRADES_ON_THE_WAY:
            assert shopfront.get(i, 0.0) > 5.0, f"{i} {w.tags.get('name')}: no shopfront"
            assert door.get(i, 0.0) == 0.0, f"{i} {w.tags.get('name')}: a front door of its own"
        else:
            assert shopfront.get(i, 0.0) == 0.0, f"{i} {w.tags.get('name')}: a shopfront"
            assert door.get(i, 0.0) > 1.0, f"{i} {w.tags.get('name')}: no way in"
    assert regions.manifest("town-centre")["counts"]["shopfronts"] == len(shopfront)


def _ground_under(terrain, xz):
    """Heights of a terrain mesh (glTF: y up) under points (x, z): the triangle holding each, NaN where none."""
    from scipy.spatial import cKDTree
    P = terrain.vertices[terrain.faces]
    a, b, c = P[:, 0][:, [0, 2]], P[:, 1][:, [0, 2]], P[:, 2][:, [0, 2]]
    near = cKDTree((a + b + c) / 3).query(xz, k=8)[1]
    out = np.full(len(xz), np.nan)
    for col in range(near.shape[1]):
        f = near[:, col]
        v0, v1, w = b[f] - a[f], c[f] - a[f], xz - a[f]
        den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        ok = np.abs(den) > 1e-12
        l1 = np.where(ok, (w[:, 0] * v1[:, 1] - w[:, 1] * v1[:, 0]) / np.where(ok, den, 1), -1)
        l2 = np.where(ok, (v0[:, 0] * w[:, 1] - v0[:, 1] * w[:, 0]) / np.where(ok, den, 1), -1)
        hit = np.isnan(out) & (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
        y = P[f, 0, 1] + l1 * (P[f, 1, 1] - P[f, 0, 1]) + l2 * (P[f, 2, 1] - P[f, 0, 1])
        out[hit] = y[hit]
    return out


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_no_built_window_has_its_sill_under_the_ground(region_id):
    """#88 on the real build: on walls cut into a slope, ground-floor windows were drawn in the bank (1,417 sills more
    than 5 cm under the ground on main d01a57c, 1,601 on walls batch 2 before #88). Every window a facade draws (its
    sill's foot, at 5 points across it) stands no more than 5 cm under the terrain drawn there."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    scene = trimesh.load(regions.path(region_id) / "buildings.glb", force="scene", process=False)
    terrain = next(iter(trimesh.load(regions.path(region_id) / "terrain.glb", force="scene",
                                     process=False).geometry.values()))
    (x0, x1), (y0, _) = textures.WINDOW_REACH["x"], textures.WINDOW_REACH["y"]
    xs = np.linspace(x0, x1, 5) / textures.BAY_M
    sills = []
    for g in scene.geometry.values():
        name = g.visual.material.name[2:]
        if not name.startswith("facade_"):
            continue
        tile = textures.SPECS[name].tile_m
        tile = np.array(tile if isinstance(tile, tuple) else (tile, tile))
        T, P = g.visual.uv[g.faces] * tile, g.vertices[g.faces]
        for t, p in zip(T, P):
            for j in range(int(np.floor(t[:, 0].min())), int(np.ceil(t[:, 0].max())) + 1):
                for k in range(max(0, int(np.floor(t[:, 1].min()))), int(np.ceil(t[:, 1].max())) + 1):
                    q = np.column_stack([j + xs, np.full(len(xs), k + y0 / textures.STOREY_M + 1e-4)])
                    v0, v1, w = t[1] - t[0], t[2] - t[0], q - t[0]
                    den = v0[0] * v1[1] - v0[1] * v1[0]
                    if abs(den) < 1e-12:
                        continue
                    l1 = (w[:, 0] * v1[1] - w[:, 1] * v1[0]) / den
                    l2 = (v0[0] * w[:, 1] - v0[1] * w[:, 0]) / den
                    inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
                    if inside.any():
                        sills.append(p[0] + l1[inside, None] * (p[1] - p[0]) + l2[inside, None] * (p[2] - p[0]))
    if not sills:
        return
    s = np.concatenate(sills)
    ground = _ground_under(terrain, s[:, [0, 2]])
    under = ground - s[:, 1]
    bad = np.nan_to_num(under, nan=-1.0) > 0.05
    assert not bad.any(), f"{region_id}: {bad.sum()} sill points under the ground, worst {np.nanmax(under):.2f} m"


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_buildings_have_no_slivers_and_their_normals_face_out(region_id):
    """#78: in every built region's buildings.glb, no triangle has under roofs.SLIVER_M2 of area (as stored), and every
    vertex normal of a triangle over 0.01 m^2 agrees with the triangle's own (within 8 degrees). On bfc138a's build 351
    triangles had a vertex normal facing into the building, and 1,133 were zero-area."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    scene = trimesh.load(regions.path(region_id) / "buildings.glb", force="scene", process=False)
    for name, g in scene.geometry.items():
        P = g.vertices[g.faces]
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        area = np.linalg.norm(n, axis=1) / 2
        assert area.min() >= roofs.SLIVER_M2 * (1 - 1e-6), f"{region_id} {name}: {(area < roofs.SLIVER_M2).sum()} slivers"
        big = area > 0.01
        if not big.any():  # a material whose only triangles are specks (#95), and a speck in all, not hidden slivers
            assert area.sum() < 1e-3, f"{region_id} {name}: {len(area)} triangles, none over 0.01 m^2"
            continue
        unit = n[big] / (2 * area[big])[:, None]
        dots = np.einsum("fij,fj->fi", g.vertex_normals[g.faces[big]], unit)
        assert dots.min() > np.cos(np.radians(8)), f"{region_id} {name}: {(dots.min(1) <= np.cos(np.radians(8))).sum()} triangles"


def test_a_sliver_closing_a_face_is_flipped_not_dropped():
    """Review of #78: earcut laid across a point on the face's side (b, between a and c) leaves a zero-area filler
    (a, b, c); it is what closes the side's two edges a-b and b-c, which the neighbouring pieces share. The triangle
    across its long side is split at b instead: the face stays closed through b, with no sliver."""
    a, b, c, d, e = (0, 0, 0), (2, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0)
    v = np.array([a, b, c, d, e], float)
    part = roofs.Part(v, np.array([[0, 2, 3], [0, 3, 4], [0, 1, 2]]), v[:, :2].copy()).without_slivers()
    assert len(part.faces) == 3 and len(part.verts) == 5
    t = part.verts[part.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    assert (n[:, 2] > 1e-6).all()                                        # all facing up, none a sliver
    edges = {tuple(sorted((int(f[i]), int(f[(i + 1) % 3])))) for f in part.faces for i in range(3)}
    assert {(0, 1), (1, 2)} <= edges and (0, 2) not in edges            # the side passes through b, as its neighbours'


def _door_feet(meshes_by_name):
    """The middle of each drawn door's foot (BNG), one per door quad."""
    out = []
    for name, m in meshes_by_name.items():
        if not name.startswith("M_door_"):
            continue
        for c in trimesh.graph.connected_components(m.face_adjacency, min_len=1, nodes=np.arange(len(m.faces))):
            e, n, z = _bng(trimesh.Trimesh(m.vertices[np.unique(m.faces[c])], process=False))
            low = np.argsort(z, kind="stable")[:2]  # (#105: the ends, listed first)
            out.append((float(e[low].mean()), float(n[low].mean())))
    return out


def test_front_door_skips_the_walls_it_is_given():
    way = house()
    front = meshes.front_door(way, None, STREET_SOUTH)
    assert front[1] == pytest.approx(40.0)  # the south wall, facing the street
    other = meshes.front_door(way, None, STREET_SOUTH, skip=[front])
    assert other is not None and other[1] != pytest.approx(40.0)
    ring = list(way.coords)
    mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(ring, ring[1:])]
    assert meshes.front_door(way, None, STREET_SOUTH, skip=mids) is None


def test_a_door_on_a_party_wall_goes_to_the_next_best_wall():
    # #91: front_door chose the wall with a road straight out in front, through the next house: A's east wall, shared
    # with B. The door was drawn against B's wall; it goes to A's next best wall, B's stays on its own east wall
    a = house(id_=1)
    b = house(square=((52, 40), (64, 40), (64, 48), (52, 48), (52, 40)), id_=2)
    road = shapely.box(70, -10, 76, 110)
    fitted = {w.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar") for w in (a, b)}
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes([a, b], region(), surface(), fitted, street=road,
                                                                    roads=road, stats=stats)}
    feet = _door_feet(p)
    assert len(feet) == 2 and stats["front_doors"] == 2
    assert stats.get("front_doors_moved") == 1 and "front_doors_walled" not in stats
    assert not [f for f in feet if abs(f[0] - 52.0) < 0.01]  # none on the party wall
    assert [f for f in feet if abs(f[0] - 64.0) < 0.01]       # B's on its east wall, facing the road


def test_a_door_with_no_free_wall_stays_counted():
    # every wall of A has a building (garages: no door of their own) within 0.2 m in front of it: its door stays where
    # front_door put it, counted
    a = house(id_=1)
    around = [house({"building": "garage"}, square=s, id_=i) for i, s in enumerate((
        ((52.1, 38), (60, 38), (60, 50), (52.1, 50), (52.1, 38)), ((32, 38), (39.9, 38), (39.9, 50), (32, 50), (32, 38)),
        ((39.9, 48.1), (52.1, 48.1), (52.1, 56), (39.9, 56), (39.9, 48.1)),
        ((39.9, 30), (52.1, 30), (52.1, 39.9), (39.9, 39.9), (39.9, 30))), start=2)]
    fitted = {w.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar") for w in [a, *around]}
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes([a, *around], region(), surface(), fitted,
                                                                    street=STREET_SOUTH, stats=stats)}
    assert stats["front_doors"] == 1 and stats.get("front_doors_walled") == 1 and "front_doors_moved" not in stats
    feet = _door_feet(p)
    assert len(feet) == 1 and feet[0][1] == pytest.approx(40.0)  # on the south wall, as front_door put it


def test_a_door_moved_off_a_party_wall_goes_where_its_wall_faces_a_street():
    # #91: picking again, a wall faces a street if one lies straight out from a quarter, the middle or three quarters
    # along it: here a path in front of only the west end of A's north wall (from its middle the ray misses it, and the
    # door went to the wall's middle bays, facing a garden)
    a = house(id_=1)
    b = house(square=((52, 40), (64, 40), (64, 48), (52, 48), (52, 40)), id_=2)
    road, path = shapely.box(70, -10, 76, 110), shapely.box(38, 60, 44, 62)
    fitted = {w.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar") for w in (a, b)}
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes([a, b], region(), surface(), fitted,
                                                                    street=shapely.union_all([road, path]),
                                                                    roads=road, stats=stats)}
    feet = [f for f in _door_feet(p) if f[0] < 52.0]
    assert stats.get("front_doors_moved") == 1 and len(feet) == 1
    assert feet[0][1] == pytest.approx(48.0) and 38.0 < feet[0][0] < 44.0


def _turned(points, deg, about=(46.0, 44.0), to=(0.0, 0.0)):
    """Points (n, 2) turned by deg about `about`, then moved by `to`."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    d = np.asarray(points, float) - about
    return np.column_stack([c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1]]) + about + to


def _walled_house(a, *garages, street=STREET_SOUTH, roads=None, deg=0.0):
    """building_meshes on house `a` and garages (no doors of their own) round it, all turned by deg about (46, 44):
    (the doors' feet, stats)."""
    if deg:
        a = Way(a.id, a.tags, [tuple(p) for p in _turned(a.coords, deg)])
        garages = [_turned(g, deg) for g in garages]
        street = shapely.affinity.rotate(street, deg, origin=(46.0, 44.0))
    ways = [a, *(house({"building": "garage"}, square=[*map(tuple, s), tuple(s[0])], id_=i)
                 for i, s in enumerate(garages, start=2))]
    fitted = {w.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar") for w in ways}
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes(ways, region(), surface(), fitted, street=street,
                                                                    roads=roads, stats=stats)}
    return _door_feet(p), stats


@pytest.mark.parametrize("deg", [0.0, 23.0, 151.0])
def test_a_walled_door_takes_a_free_bay_of_its_own_wall(deg):
    # #131: front_door's point is a quarter along A's south wall (x 43), between its first two bays (middles 41.5 and
    # 44.5): the door went to the later, and a garage stands 0.1 m in front of it. The door stays on the south wall, in
    # the free bay nearest its point (41.5; 47.5 is as near the walled bay, but further from the point), not on
    # another wall: not on the east wall either, though a street lies as far (6 m) in front of it (a tie: its own
    # wall); the same with it all turned
    east = shapely.box(58, 30, 59, 60)
    feet, stats = _walled_house(house(id_=1), ((43.6, 36), (45.4, 36), (45.4, 39.9), (43.6, 39.9)),
                                street=shapely.union_all([STREET_SOUTH, east]), deg=deg)
    assert stats["front_doors"] == 1 and stats.get("front_doors_rebayed") == 1
    assert "front_doors_moved" not in stats and "front_doors_walled" not in stats
    assert len(feet) == 1 and feet[0] == pytest.approx(tuple(_turned([(41.5, 40.0)], deg)[0]), abs=0.01)


@pytest.mark.parametrize("kind", ["nearer", "a road"])
def test_a_walled_door_goes_to_the_next_wall_where_that_faces_its_street_better(kind):
    # #131: front_door reads A's south wall from its middle: a path 3 m in front of it there. Its door is in the bay
    # right of the middle (a tie: the later), walled by a garage; the free bay left of the middle has no path in front
    # of it (the path is in front of the middle only). The east wall faces its street better, as front_door ranks them:
    # "nearer", a street 5 m in front of it (the free bay: none); "a road", a road 8 m in front of it (the free bay: a
    # street 6 m, and the path is a road too). The door goes to the east wall, as #91 had it, not to the free bay (a
    # terrace house's door front_door read through its neighbour: town-centre 437671717)
    path = shapely.box(45.5, 36.5, 46.5, 37.0)
    if kind == "nearer":
        street, roads = shapely.union_all([path, shapely.box(57, 30, 58, 60)]), None
    else:
        roads = shapely.union_all([path, shapely.box(60, 30, 61, 60)])
        street = shapely.union_all([roads, STREET_SOUTH])
    feet, stats = _walled_house(house(id_=3), ((46.6, 36), (48.4, 36), (48.4, 39.9), (46.6, 39.9)), street=street,
                                roads=roads)
    assert stats.get("front_doors_moved") == 1 and "front_doors_rebayed" not in stats and len(feet) == 1
    assert feet[0][0] == pytest.approx(52.0)


OTHER_BAYS_RINGS = {
    "plain": [(40, 40), (52, 40), (52, 48), (40, 48)],
    "starting mid-wall": [(46, 40), (52, 40), (52, 48), (40, 48), (40, 40)],  # the walk crosses the ring's start
    "a 1 um jog": [(40, 40), (43, 40), (43, 40 + 1e-6), (52, 40 + 1e-6), (52, 48), (40, 48)],  # under roofs.GRID_M
}


@pytest.mark.parametrize("ring_of", sorted(OTHER_BAYS_RINGS))
@pytest.mark.parametrize("deg, to", [(0.0, (0.0, 0.0)), (23.0, (547900.0, 120700.0)), (151.0, (547900.0, 120700.0))])
def test_other_bays_go_nearest_the_point_first_and_a_near_tie_to_the_later(deg, to, ring_of):
    # #131: a door in the second bay (middle 44.5) of a 12 m wall; its point 3 mm west of that. The bays either side
    # are 2.997 and 3.003 m from the point: within roofs.TIE_M, so the later along the outline (east, 47.5) comes
    # first; the walk stops at the wall's corners (x 40 and 52). Each comes with the door's foot moved as far. The same
    # turned, at a real origin (BNG metres), with the outline starting mid-wall, and with a jog in the wall roofs snaps
    # away (as 8 real outlines have)
    poly = Polygon(_turned(OTHER_BAYS_RINGS[ring_of], deg, to=to))
    for ring in (poly, poly.reverse()):  # either way round, as OSM draws them
        got = meshes._other_bays(ring, tuple(_turned([(44.497, 40.0)], deg, to=to)[0]),
                                 _turned([(44.0, 40.0), (45.0, 40.0)], deg, to=to))
        assert np.allclose([p for p, _ in got], _turned([(47.5, 40), (41.5, 40), (50.5, 40)], deg, to=to),
                           rtol=0, atol=1e-5)
        assert np.allclose([f for _, f in got], [_turned(f, deg, to=to) for f in
                                                 ([(47, 40), (48, 40)], [(41, 40), (42, 40)], [(50, 40), (51, 40)])],
                           rtol=0, atol=1e-5)


def test_a_walled_door_takes_a_free_bay_of_its_own_wall_when_no_other_wall_is_free():
    # #131: garages stand along A's north, east and west walls, and one in front of its south door's bay (44.5). No
    # other wall is free (#91 would leave the door walled, counted); the south wall's first bay is
    s = [((43.6, 36), (45.4, 36), (45.4, 39.9), (43.6, 39.9)), ((52.1, 38), (60, 38), (60, 50), (52.1, 50)),
         ((32, 38), (39.9, 38), (39.9, 50), (32, 50)), ((39.9, 48.1), (52.1, 48.1), (52.1, 56), (39.9, 56))]
    feet, stats = _walled_house(house(id_=1), *s)
    assert stats.get("front_doors_rebayed") == 1 and "front_doors_walled" not in stats and len(feet) == 1
    assert feet[0] == pytest.approx((41.5, 40.0), abs=0.01)


def test_a_walled_door_goes_on_past_a_node_of_its_wall():
    # #131: A's south wall has a node at x 43, turning by 3 degrees (under roofs.RUN_TURN_DEG: one run, its bays laid
    # out along both pieces). front_door's point is a quarter along its first piece (x 40.75), so the door is in the
    # run's first bay, walled by a garage; the next bay, past the node, is free
    bend = math.tan(math.radians(3.0))
    a = house(square=((40, 40), (43, 40), (52, 40 + 9 * bend), (52, 48), (40, 48), (40, 40)), id_=1)
    feet, stats = _walled_house(a, ((40.6, 36), (42.4, 36), (42.4, 39.9), (40.6, 39.9)))
    assert stats.get("front_doors_rebayed") == 1 and len(feet) == 1
    s = 4.5 + 0.006 - 3.0  # (the run is 12.01 m long: four bays, 6 mm over at each end) along the second piece
    c = math.cos(math.radians(3.0))
    assert feet[0] == pytest.approx((43 + s * c, 40 + s * c * bend), abs=0.01)


def test_a_walled_door_stops_at_a_corner_of_its_wall():
    # #131: the same wall turning by 7 degrees at x 43 (over roofs.RUN_TURN_DEG): its first piece is a wall of its own,
    # with one bay, walled. The door does not walk round the corner: front_door picks the second piece (it faces the
    # street too) and the door moves there
    bend = math.tan(math.radians(7.0))
    a = house(square=((40, 40), (43, 40), (52, 40 + 9 * bend), (52, 48), (40, 48), (40, 40)), id_=1)
    feet, stats = _walled_house(a, ((40.6, 36), (42.4, 36), (42.4, 39.9), (40.6, 39.9)))
    assert stats.get("front_doors_moved") == 1 and "front_doors_rebayed" not in stats and len(feet) == 1
    assert feet[0][0] > 43.5


def test_a_walled_door_does_not_turn_a_corner_to_a_free_bay(monkeypatch):
    # #131: a garage runs along A's whole south wall, so none of its bays is free. The door goes to the wall front_door
    # picks next (the north wall, a path in front of its west end), not round the corner to the east wall's first bay,
    # which is free but faces no street. And none of the south wall's other bays is drawn to find that out (tested where
    # its door would be: a party wall's bays cost a terrace a building drawn each)
    drawn, real = [], roofs.building_part_groups
    monkeypatch.setattr(roofs, "building_part_groups", lambda *a, **kw: drawn.append(kw.get("door")) or real(*a, **kw))
    path = shapely.box(38, 60, 44, 62)
    feet, stats = _walled_house(house(id_=1), ((39, 36), (53, 36), (53, 39.9), (39, 39.9)),
                                street=shapely.union_all([STREET_SOUTH, path]))
    assert stats.get("front_doors_moved") == 1 and "front_doors_rebayed" not in stats and len(feet) == 1
    assert feet[0][1] == pytest.approx(48.0) and 38.0 < feet[0][0] < 44.0
    assert len([d for d in drawn if d is not None and abs(d[1] - 40.0) < 1e-6]) == 1  # the first door only


def test_a_walled_door_is_tested_where_it_is_drawn():
    # #131: A's south wall turns by 3 degrees at x 44.5, in its second bay's middle: one run, but no door can stand
    # across that node (roofs.DOOR_TURN_DEG), so a door given that bay's point is drawn in the bay nearest it that can
    # hold one (a tie between the first and third: the later, the third). The first bay (the door's) and the third
    # have a garage in front; the second is free where its door would stand, but the door drawn for it is the third's:
    # walled. The door goes to the fourth bay
    bend = math.tan(math.radians(3.0))
    a = house(square=((40, 40), (44.5, 40), (52, 40 + 7.5 * bend), (52, 48), (40, 48), (40, 40)), id_=1)
    on_wall = lambda x: 40 + (x - 44.5) * bend - 0.1  # noqa: E731 (0.1 m in front of the second piece)
    feet, stats = _walled_house(a, ((40.6, 36), (42.4, 36), (42.4, 39.9), (40.6, 39.9)),
                                ((46.6, 36), (48.4, 36), (48.4, on_wall(48.4)), (46.6, on_wall(46.6))))
    assert stats.get("front_doors_rebayed") == 1 and len(feet) == 1
    s, c = 10.5 + 0.005 - 4.5, math.cos(math.radians(3.0))  # (the run is 12.01 m: four bays, 5 mm over at each end)
    assert feet[0] == pytest.approx((44.5 + s * c, 40 + s * c * bend), abs=0.01)


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_doors_are_not_drawn_against_a_building(region_id):
    """#91 on the built regions, read from buildings.glb alone: the buildings' footprints are its floors (faces looking
    down) joined, so a party wall lies inside them. A door whose step's width (1.3 m on its middle) has footprint on
    both sides of its wall, or within 0.2 m in front of it, is drawn against a building: no more of them than the build
    counts as having no free wall (front_doors_walled)."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    counts = regions.manifest(region_id)["counts"]
    if "front_doors_walled" not in counts:  # a build from before #91: it draws doors against buildings
        pytest.skip(f"{region_id} built before #91 (no front_doors_walled): rebuild")
    walled = drawn_against(regions.path(region_id))
    assert walled <= counts["front_doors_walled"]


def drawn_against(directory) -> int:
    """The doors in a built region's buildings.glb drawn against a building (see the test above)."""
    scene = trimesh.load(directory / "buildings.glb", force="scene", process=False)
    floors, doors = [], []
    for g in scene.geometry.values():
        name = g.visual.material.name
        if name.startswith("M_door_"):
            doors.append(g)
        elif not name.startswith("M_roof") and name != "M_paving":
            down = g.face_normals[:, 1] < -0.99
            floors += [shapely.Polygon(t[:, [0, 2]] * [1, -1]) for t in g.triangles[down]]
    footprints = shapely.union_all(shapely.make_valid(np.array(floors, dtype=object)), grid_size=1e-4)
    shapely.prepare(footprints)
    walled = 0
    for g in doors:
        for c in trimesh.graph.connected_components(g.face_adjacency, min_len=1, nodes=np.arange(len(g.faces))):
            v = g.vertices[np.unique(g.faces[c])]
            foot = v[np.argsort(v[:, 1], kind="stable")[:2]][:, [0, 2]] * [1, -1]  # (#105)
            t = (foot[1] - foot[0]) / np.hypot(*(foot[1] - foot[0]))
            n = np.array([t[1], -t[0]])
            q = foot.mean(axis=0) + np.linspace(-0.65, 0.65, 9)[:, None] * t
            sides = [shapely.contains_xy(footprints, *(q + s * 0.1 * n).T) for s in (1.0, -1.0)]
            if sides[0].any() and sides[1].any():
                walled += 1  # footprint on both sides: a party wall
                continue
            out = n if not sides[0].any() else -n
            pts = (q[None] + np.arange(0.05, 0.201, 0.05)[:, None, None] * out).reshape(-1, 2)
            walled += bool(shapely.contains_xy(footprints, pts[:, 0], pts[:, 1]).any())
    return walled



def _paved(e0, n0, e1, n1, z):
    """A level paved rectangle (BNG) at height z, as roads.glb holds it: glTF y-up, local to region()'s origin."""
    v = np.array([[e0 - 50, z, 50 - n0], [e1 - 50, z, 50 - n0], [e1 - 50, z, 50 - n1], [e0 - 50, z, 50 - n1]], float)
    mesh = trimesh.Trimesh(v, [[0, 1, 2], [0, 2, 3]], process=False)
    if mesh.face_normals[0, 1] < 0:
        mesh.invert()
    return mesh


def _door_sill(p):
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    return float(door.vertices[:, 1].min())  # D81: the door is drawn from the floor


def test_a_door_onto_paving_stands_on_the_paving():
    # #94: the sill stood on the terrain while the paving in front of the door is drawn a kerb's height over it, so the
    # paving buried the door's foot (424 doors by more than 5 cm). On the ground as drawn, the sill stands on the
    # paving, by D83's clearance over it (a landing under it would lie flush on the paving)
    from vuckfield import steps
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND, 5.6, 3.0, "lidar")}
    paving = _paved(30.0, 34.0, 62.0, 40.0, GROUND + 0.15)  # from the street up to the south wall
    plain = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), surface(), fitted,
                                                                        street=STREET_SOUTH)}
    assert _door_sill(plain) == pytest.approx(GROUND)
    drawn = steps.DrawnGround(surface(), [paving], (50.0, 50.0))
    stats = {}
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), surface(), fitted,
                                                                    street=STREET_SOUTH, drawn=drawn, stats=stats)}
    assert _door_sill(p) == pytest.approx(GROUND + 0.15 + 0.03)
    assert stats["front_doors"] == 1 and not stats.get("front_doors_over_ground")  # on the paving: no step


def _window_rows(p):
    """The rows of windows a facade draws: its v counts storeys from the floor (#83), and a row is drawn where its
    lintel fits."""
    f = next(m for n, m in p.items() if n.startswith("M_facade_"))
    lintel = textures.WINDOW_REACH["y"][1] / textures.STOREY_M
    return int(math.floor(f.visual.uv[:, 1].max() - lintel + 1 + 1e-6))


@pytest.mark.parametrize("eave, rows", [(6.85, 3), (6.65, 2), (4.1, 2), (3.95, 1)])  # 2.54, 2.46, 1.52, 1.46 storeys
def test_a_house_counts_its_storeys_over_the_ground_not_over_the_paving_at_its_door(eave, rows):
    """#153: the floor stands on the ground as drawn, paving included (#94), and the storeys were counted over that
    floor, so the paving under a door moved a row of windows wherever the eaves stand near half a storey: 171
    Framfield Road's 6.88 m front wing had two rows on the paving (6.73 m over its sill, round(2.49) storeys) and three
    when #97 took that paving away. They are counted over the sill the door would have on the ground alone now: the
    floor, and the rows drawn from it, stay on the paving, as many as the ground reads."""
    from vuckfield import steps
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND, eave, 3.0, "lidar")}

    def drawn_on(paving):
        stats = {}
        p = {m.visual.material.name: m for m in meshes.building_meshes(
            [way], region(), surface(), fitted, street=STREET_SOUTH, stats=stats,
            drawn=steps.DrawnGround(surface(), paving, (50.0, 50.0)))}
        return _door_sill(p), _window_rows(p), {k: v for k, v in stats.items() if k.startswith("storeys_")}
    assert drawn_on([]) == (pytest.approx(GROUND), rows, {})
    paved = drawn_on([_paved(30.0, 34.0, 62.0, 40.0, GROUND + 0.15)])
    # on the paving (D83's clearance), the same rows; its door stays, so the recount is kept (the manifest counts it)
    assert paved == (pytest.approx(GROUND + 0.15 + 0.03), rows, {"storeys_recounted": 1})


def test_the_storeys_are_read_over_the_ground_they_are_counted_from_and_fitted_over_the_floor():
    """#153 at the storey's choice: eaves 6.67 m over a floor that stands 0.18 m over the ground they are counted from
    are 2.54 storeys there (three rows, fitted under the eaves: three storeys of 2.22 m); over the floor alone, 2.47
    (two)."""
    h = roofs._building_storey([(6.67, 1.0)], 0.18)
    assert roofs._storeys(6.67, h) == 3 and h == pytest.approx(6.67 / 3)
    assert roofs._storeys(6.67, roofs._building_storey([(6.67, 1.0)])) == 2
    assert roofs._storey_height(6.67, 0.18) == pytest.approx(6.67 / 3)
    assert roofs._storey_height(6.67) == pytest.approx(6.67 / 2)
    lintel = textures.WINDOW_REACH["y"][1] / textures.STOREY_M
    footprint = Polygon([(40, 40), (52, 40), (52, 48), (40, 48)])
    roof = roofs.Roof("gabled", GROUND, 6.85, 3.0, "lidar")

    def rows(**kw):
        g = roofs.building_part_groups(footprint, roof, GROUND - 0.5, (50.0, 50.0), facade=True, **kw)
        v = g["facade"].uv[:, 1]
        return int(math.floor(v.max() - lintel + 1 + 1e-6)), float(g["facade"].verts[:, 2].min())
    assert rows(floor_z=GROUND + 0.18) == (2, pytest.approx(GROUND + 0.18))                     # over the floor
    assert rows(floor_z=GROUND + 0.18, count_from=GROUND) == (3, pytest.approx(GROUND + 0.18))  # over the ground
    assert rows(floor_z=GROUND, count_from=GROUND) == rows(floor_z=GROUND)                      # the default: the floor


def test_a_building_of_several_wings_chooses_its_storey_over_the_ground_its_rows_are_counted_from():
    """#153 with two wings (town-centre 580932596, 15 North Row, as built: eaves 3.81 and 3.89 m over its floor, which
    stands 0.18 m over its bare sill; roof areas 34 and 15 m^2). Over the bare ground the low wing's eaves are 1.51
    storeys of STOREY_M (two rows) and the main wing's 1.48 (one), and the building's one storey (2.055 m, near
    STOREY_RANGE_M's floor) draws them so. Over the floor alone both are one row, at the 3.4 m ceiling, as before
    #153. (Each wing's rows, the lintel fits and the cost all read the lift: the review's V1, V3 and V4.)"""
    wings = [(3.81, 34.0), (3.89, 15.0)]
    h = roofs._building_storey(wings, 0.18)
    assert h == pytest.approx(2.0554, abs=1e-4) and [roofs._storeys(e, h) for e, _ in wings] == [1, 2]
    h = roofs._building_storey(wings)
    assert h == pytest.approx(roofs.STOREY_RANGE_M[1]) and [roofs._storeys(e, h) for e, _ in wings] == [1, 1]


def test_a_door_kept_under_its_ground_counts_its_storeys_over_its_floor():
    """#153 recounts only where the door's sill on the ground alone is under the floor (the paving lifted it). A door
    kept under its ground (#73: raised to it, it would have no storey under the eaves) keeps its storeys counted over
    its floor, as before #153: counted over the ground 4.2 m above it, its wall would lose a row."""
    from vuckfield import steps
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 3.0, 7.5, 3.0, "lidar")}

    class _Steep:  # 2 m per metre along the front wall, as test_a_door_is_not_lost_to_its_sill's (1.2 m there)
        def sample(self, e, n):
            return GROUND + 2.0 * (np.asarray(e, dtype=float) - 40.0)

    def drawn(d):
        stats = {}
        p = {m.visual.material.name: m for m in meshes.building_meshes(
            [way], region(), _Steep(), fitted, street=STREET_SOUTH, stats=stats,
            drawn=None if d is None else steps.DrawnGround(_Steep(), [], (50.0, 50.0)))}
        return stats.get("doors_kept_low"), _door_sill(p), _window_rows(p)
    before = drawn(None)
    assert before[0] == 1 and before[2] >= 2
    assert drawn(True) == before


# nursery-lane 452763465 (School Cottage, Lewes Road) as built: its outline, and the two gabled wings its LIDAR roof
# was fitted with, 547497 E / 119644 N taken off (so it stands by region()'s origin, turned as it is)
SCHOOL_COTTAGE = [(55.06, 54.85), (52.08, 43.58), (45.3, 45.36), (48.27, 56.64), (55.06, 54.85)]
_ALONG = (0.2550410946664899, 0.9669302146645943)
SCHOOL_COTTAGE_WINGS = (
    roofs.Wing(roofs.Frame(49.7304227352, 48.4099189249, *_ALONG, 4.083493356171685, 3.5078), "gabled",
               3.737252061731075, 3.237048007002248, False),
    roofs.Wing(roofs.Frame(50.9418696293, 53.00284386867, *_ALONG, 2.8335, 3.5078), "gabled",
               3.3599856301089375, 3.4689225861220585, False))


@pytest.mark.parametrize("turn", [0.0, 90.0])  # as built, and turned a quarter about region()'s origin
def test_a_recount_that_would_move_the_door_is_refused(monkeypatch, turn):
    """#153 recounts a building's storeys only where its door stays put. The new storey height moves the door's head,
    and with it which of its wall's pieces are alike enough to hold a bay across (roofs._door_on_run): School
    Cottage's door, on 0.395 m of paving (its floor 0.425 m over the bare ground), went 2.6 m along its wall, off the
    ground its floor and flight were found on (its 2 m flight was lost). Refused, the building is drawn as it was, its
    storeys counted over its floor."""
    from shapely import affinity
    from vuckfield import steps
    floor = GROUND + 0.425  # the paving and D83's clearance

    def drawn():  # School Cottage turned by `turn` degrees about region()'s origin, its door's street to its west
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

        def turned(x, y):
            return 50.0 + (x - 50.0) * c - (y - 50.0) * s, 50.0 + (x - 50.0) * s + (y - 50.0) * c
        wings = tuple(roofs.Wing(roofs.Frame(*turned(w.frame.cx, w.frame.cy), w.frame.ux * c - w.frame.uy * s,
                                             w.frame.ux * s + w.frame.uy * c, w.frame.hl, w.frame.hw),
                                 w.shape, w.eave, w.rise, w.shared) for w in SCHOOL_COTTAGE_WINGS)
        roof = roofs.Roof("complex", floor + 0.268, 3.3599856301089375, 3.614314438624385, "lidar", wings)
        way = Way(1, {"building": "yes", "building:material": "brick"}, [turned(*p) for p in SCHOOL_COTTAGE])
        stats, doors = {}, {}
        p = {m.visual.material.name: m for m in meshes.building_meshes(
            [way], region(), surface(), {1: roof}, street=affinity.rotate(shapely.box(20, 0, 38, 100), turn,
                                                                         origin=(50.0, 50.0)),
            stats=stats, doors=doors,
            drawn=steps.DrawnGround(surface(), [_paved(30.0, 40.0, 47.0, 62.0, GROUND + 0.395)], (50.0, 50.0)))}
        return p, stats, doors[1][0]

    real, calls = roofs.building_part_groups, []

    def spy(*a, **kw):
        calls.append((a, kw))
        return real(*a, **kw)
    monkeypatch.setattr(roofs, "building_part_groups", spy)
    p, stats, foot = drawn()
    assert stats.get("storeys_recount_refused") == 1 and "storeys_recounted" not in stats
    assert _door_sill(p) == pytest.approx(floor)
    a, kw = calls[-1]  # the recount: counted over the bare ground, the door would have gone 2.6 m along its wall
    assert kw["floor_z"] == pytest.approx(floor) and kw["count_from"] == pytest.approx(GROUND)
    assert np.hypot(*(real(*a, **kw)["door"].verts[0, :2] + (50.0, 50.0) - foot[0])) > 2.0
    # refused: every part as drawn with its storeys counted over its floor (before #153)
    monkeypatch.setattr(roofs, "building_part_groups", lambda *a, count_from=None, **kw: real(*a, **kw))
    before, _, before_foot = drawn()
    np.testing.assert_array_equal(foot, before_foot)
    assert sorted(before) == sorted(p)
    for name, mesh in p.items():
        np.testing.assert_array_equal(mesh.vertices, before[name].vertices)


class _DoorstepBank:
    """Ground climbing 0.4 m over the 0.6 m south of the house's south wall (n = 40), level beyond and under it."""

    def sample(self, e, n):
        return GROUND + 0.4 * np.clip((40.0 - np.asarray(n, dtype=float)) / 0.6, 0.0, 1.0)


def test_a_door_stands_on_ground_climbing_within_a_doorstep():
    # #94, town's Q2: ground raised against a wall (D74) and spread over the 2 m grid climbs within a doorstep of the
    # door; the sill stands on the highest ground drawn over that doorstep (0.6 m), and a landing fills under it
    from vuckfield import steps
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 0.4, 5.6, 3.0, "lidar")}
    stats = {}
    drawn = steps.DrawnGround(_DoorstepBank(), [], (50.0, 50.0))
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _DoorstepBank(), fitted,
                                                                    street=STREET_SOUTH, drawn=drawn, stats=stats)}
    assert _door_sill(p) == pytest.approx(GROUND + 0.4)
    assert stats.get("front_steps") == 1  # 0.4 m over the ground on the wall: a landing under it


def test_a_door_on_ground_climbing_within_a_doorstep_counts_its_storeys_from_its_sill():
    """#153: the ground the storeys are counted over is the sill's on the ground alone, and ground raised against a
    wall (D74) is ground, not paving: eaves 6.5 m over a sill on the doorstep's climb are 2.41 storeys there, two rows;
    over the terrain at the wall, 0.4 m lower, they would be 2.56, three."""
    from vuckfield import steps
    way = house()
    fitted = {way.id: roofs.Roof("gabled", GROUND + 0.4, 6.5, 3.0, "lidar")}
    drawn = steps.DrawnGround(_DoorstepBank(), [], (50.0, 50.0))
    p = {m.visual.material.name: m for m in meshes.building_meshes([way], region(), _DoorstepBank(), fitted,
                                                                    street=STREET_SOUTH, drawn=drawn)}
    assert _door_sill(p) == pytest.approx(GROUND + 0.4)
    assert _window_rows(p) == 2



def buried_doors(directory, over=0.05) -> int:
    """The doors in a built region's buildings.glb (D81: each drawn from its floor) with a street surface drawn in
    roads.glb standing more than `over` over their sill, 0.05 m out from the wall at 9 points across the door (#94).
    A door's outside is the side its building's floors (buildings.glb's faces looking down) are not on."""
    from test_steps import _street_tops
    scene = trimesh.load(directory / "buildings.glb", force="scene", process=False)
    floors, doors = [], []
    for g in scene.geometry.values():
        name = g.visual.material.name
        if name.startswith("M_door_"):
            doors.append(g)
        elif not name.startswith("M_roof") and name != "M_paving":
            down = g.face_normals[:, 1] < -0.99
            floors += [shapely.Polygon(t[:, [0, 2]] * [1, -1]) for t in g.triangles[down]]
    footprints = shapely.union_all(shapely.make_valid(np.array(floors, dtype=object)), grid_size=1e-4)
    plan, top, _ = _street_tops(directory / "roads.glb")
    tree = shapely.STRtree(shapely.polygons(np.concatenate([plan, plan[:, :1]], axis=1)))
    buried = 0
    for g in doors:
        for c in trimesh.graph.connected_components(g.face_adjacency, min_len=1, nodes=np.arange(len(g.faces))):
            v = g.vertices[np.unique(g.faces[c])]
            sill = float(v[:, 1].min())
            foot = v[np.argsort(v[:, 1], kind="stable")[:2]][:, [0, 2]] * [1, -1]  # (#105)
            t = (foot[1] - foot[0]) / np.hypot(*(foot[1] - foot[0]))
            n = np.array([t[1], -t[0]])
            q = foot[0] + np.linspace(0.0, 1.0, 9)[:, None] * (foot[1] - foot[0])
            if shapely.contains_xy(footprints, *(q + 0.1 * n).T).sum() > shapely.contains_xy(footprints, *(q - 0.1 * n).T).sum():
                n = -n
            p = q + 0.05 * n
            pi, ti = tree.query(shapely.points(p), predicate="intersects")
            if not len(pi):
                continue
            a, b, cc = plan[ti, 0], plan[ti, 1], plan[ti, 2]
            u, w, x = b - a, cc - a, p[pi] - a
            den = u[:, 0] * w[:, 1] - w[:, 0] * u[:, 1]
            ok = np.abs(den) > 1e-12
            den = np.where(ok, den, 1.0)
            l1 = (x[:, 0] * w[:, 1] - w[:, 0] * x[:, 1]) / den
            l2 = (u[:, 0] * x[:, 1] - x[:, 0] * u[:, 1]) / den
            h = top[ti, 0] + l1 * (top[ti, 1] - top[ti, 0]) + l2 * (top[ti, 2] - top[ti, 0])
            inside = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
            buried += bool((h[inside] > sill + over).any())
    return buried


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_doors_are_not_buried_by_the_drawn_paving(region_id):
    """#94 on the built regions, read from the glbs alone: no street surface drawn in front of a front door stands more
    than 5 cm over its sill (424 doors did, D81's floors on D74's terrain sill), but at the doors the build counts as
    left on the terrain's sill, the ground as drawn leaving them no storey (doors_on_terrain)."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    counts = regions.manifest(region_id)["counts"]
    if "doors_on_terrain" not in counts:  # a build from before #94: its sills read the terrain alone
        pytest.skip(f"{region_id} built before #94 (no doors_on_terrain): rebuild")
    buried = buried_doors(regions.path(region_id))
    assert buried <= counts["doors_on_terrain"]
