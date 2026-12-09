import numpy as np
import pytest
import trimesh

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
    wall_faces = np.abs(gable.face_normals[:, 1]) < 0.5                    # not the floor
    assert gable.triangles[wall_faces][:, :, 1].min() >= GROUND + 5.6 - 1e-6  # gable walls only above it


def test_every_wall_has_whole_bays_and_storeys_count_from_the_ground():
    f = parts(house())["M_facade_brick_red"]
    u, v = f.visual.uv[:, 0], f.visual.uv[:, 1]
    assert np.allclose(u, np.round(u))                                    # whole bays: no cut-off windows
    # 12 m side walls: 4 bays; the 8 m gable ends are split at the ridge into 4 m halves of 1 bay each
    assert set(np.round(u).astype(int)) == {0, 1, 4}
    storey = 5.6 / 2  # eaves 5.6 m above the floor: two storeys of 2.8 m, so no window row is cut by the roof
    assert v.min() == pytest.approx(-meshes.BUILDING_SINK_M / storey)    # floor at v = 0
    assert v.max() == pytest.approx(2.0)


def test_shop_has_a_shopfront_band_with_upper_floor_windows_above_it():
    p = parts(house({"building": "retail"}))
    shop = next(m for n, m in p.items() if n.startswith("M_shopfront_"))
    up = shop.vertices[:, 1]
    assert up.max() == pytest.approx(GROUND + textures.SHOP_BAND_M)
    assert shop.visual.uv[:, 1].max() == pytest.approx(1.0)                # the band is one tile tall
    facade = p["M_facade_brick_red"]
    assert facade.vertices[:, 1].min() == pytest.approx(GROUND + textures.SHOP_BAND_M)
    assert facade.visual.uv[:, 1].min() == pytest.approx(0.0)              # first floor windows start there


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


@pytest.mark.parametrize("eave, storeys", [(2.5, 1), (5.6, 2), (6.9, 3), (8.0, 3), (1.0, 0)])
def test_facade_bands_hold_whole_storeys(eave, storeys):
    scale = roofs._storey_scale(GROUND, GROUND + eave)
    if storeys:
        assert eave * scale == pytest.approx(storeys)                    # the top of the band is a storey line
        assert 2.2 < 1 / scale < 3.5                                     # storeys stay storey-sized
    else:
        assert eave * scale <= 0.3 + 1e-9                                # too low for a storey: no window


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
    assert [e.min(), e.max()] == pytest.approx([43.6, 45.4])       # the middle of the 3 m bay a quarter along
    assert z.max() == pytest.approx(GROUND + 5.6 / 2)              # one storey of the two
    assert doors[0].visual.uv.min() == pytest.approx(-meshes.BUILDING_SINK_M / 2.8) and \
        doors[0].visual.uv.max() == pytest.approx(1.0)              # the door tile over that bay and storey
    plain = parts(house())["M_facade_brick_red"]
    assert p["M_facade_brick_red"].area + doors[0].area == pytest.approx(plain.area)  # no hole, no overlap


def test_the_door_adds_no_vertex_on_the_buildings_corners():
    f = parts(house(), street=STREET_SOUTH)["M_facade_brick_red"]
    e, n, z = _bng(f)
    corner = np.isclose(n, 40.0) & (np.isclose(e, 40.0) | np.isclose(e, 52.0))
    # Only floor and eaves: a vertex half way up a corner would be a T-junction against the side wall.
    assert set(np.round(z[corner], 6)) == {round(GROUND - meshes.BUILDING_SINK_M, 6), round(GROUND + 5.6, 6)}


def test_a_shop_has_shopfronts_only_on_walls_facing_the_street():
    p = parts(house({"building": "retail"}), street=STREET_SOUTH)
    shop = next(m for n, m in p.items() if n.startswith("M_shopfront_"))
    assert np.allclose(_bng(shop)[1], 40.0)                       # the south wall only
    assert not any(n.startswith("M_door_") for n in p)             # a shop's door is in its shopfront
    back = p["M_brick_red"]                                       # the other walls' ground floor: plain brick
    e, n, z = _bng(back)
    assert (np.isclose(n, 48.0) & np.isclose(z, GROUND + textures.SHOP_BAND_M)).any()  # its band top, in brick



def test_a_door_in_the_end_bay_leaves_the_corners_and_the_eaves_clean():
    """Reviewer: 82 % of doors put a vertex half way up a corner (T-junction against the side wall)."""
    p = parts(house(square=((40, 40), (49, 40), (49, 48), (40, 48), (40, 40))), street=STREET_SOUTH)  # bay 0 of 3
    door = next(m for n, m in p.items() if n.startswith("M_door_"))
    assert _bng(door)[0].min() == pytest.approx(40.6)              # inset from the corner
    e, n, z = _bng(p["M_facade_brick_red"])
    south = np.isclose(n, 40.0)
    for x in (40.0, 49.0):
        assert set(np.round(z[south & np.isclose(e, x)], 6)) == {round(GROUND - meshes.BUILDING_SINK_M, 6),
                                                                  round(GROUND + 5.6, 6)}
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
