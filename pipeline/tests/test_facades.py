import numpy as np
import pytest
import trimesh

from vuckfield import build, meshes, roofs, textures
from vuckfield.osm import Way
from vuckfield.region import Region
from vuckfield.terrain import Terrain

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
    size = textures.SIZE
    def at(x_m, y_m):  # metres across the bay, metres up from the floor -> pixel (image row 0 = top)
        return img[size - 1 - int(y_m / textures.STOREY_M * size), int(x_m / textures.BAY_M * size)]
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
