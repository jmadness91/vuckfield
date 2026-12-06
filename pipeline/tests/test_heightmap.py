import numpy as np
import pytest
from PIL import Image

from vuckfield import heightmap
from vuckfield.heightmap import Layout, build_heightmap, choose_layout, write_png16
from vuckfield.region import Region
from vuckfield.terrain import Terrain


def make_region(**kw):
    base = dict(id="t", name="t", min_e=1000, min_n=2000, max_e=1100, max_n=2060, origin_e=1050, origin_n=2030,
                mesh_spacing_m=2.0)
    base.update(kw)
    return Region(**base)


def sloped(west=990.0, north=2070.0, size=(100, 150)):
    """Rises 0.5 m per metre north and 0.1 m per metre east, from 40 m at the south-west corner."""
    rows, cols = size
    e = west + 0.5 + np.arange(cols)
    n = north - 0.5 - np.arange(rows)
    ee, nn = np.meshgrid(e, n)
    return Terrain(40.0 + 0.1 * (ee - west) + 0.5 * (nn - (north - rows)), west=west, north=north, res=1.0)


@pytest.mark.parametrize("w, h, expected_size", [
    (1000, 1000, (1009, 1009)),   # Epic's recommended 1009 x 1009
    (400, 650, (404, 652)),       # region 1: 31-quad sections overhang 3 m, not 41 m as 63 would
    (100, 60, (125, 63)),
])
def test_layout_is_a_valid_unreal_size_covering_the_region(w, h, expected_size):
    lay = choose_layout(w, h)
    q = lay.section_quads * lay.sections_per_component
    assert lay.section_quads in (7, 15, 31, 63, 127, 255) and lay.sections_per_component in (1, 2)
    assert lay.size == (lay.components[0] * q + 1, lay.components[1] * q + 1) == expected_size
    assert (lay.size[0] - 1) >= w and (lay.size[1] - 1) >= h


def test_layout_prefers_two_sections_per_component_when_counts_are_even():
    assert choose_layout(1000, 1000) == Layout(63, 2, (8, 8))


def test_png_round_trips_through_an_independent_decoder(tmp_path):
    rng = np.random.default_rng(1)
    v = rng.integers(0, 65536, size=(37, 53), dtype=np.uint16)
    v[0, 0], v[-1, -1] = 0, 65535
    write_png16(v, tmp_path / "h.png")
    got = np.array(Image.open(tmp_path / "h.png")).astype(np.int64)
    assert got.shape == v.shape
    assert np.array_equal(got, v.astype(np.int64))


def test_heights_decode_to_the_dtm_within_half_a_step():
    region, terrain = make_region(), sloped()
    hm = build_heightmap(region, terrain)
    cols, rows = hm.layout.size
    e, n = np.meshgrid(region.min_e + np.arange(cols), region.max_n - np.arange(rows))
    err = np.abs(hm.heights_m() - terrain.sample(e, n))
    assert err.max() <= hm.metres_per_step / 2 + 1e-9
    assert hm.metres_per_step < 0.002  # ~1 mm steps for this 43 m height range


def test_row_zero_is_north_and_column_zero_is_west():
    hm = build_heightmap(make_region(), sloped())
    h = hm.heights_m()
    assert h[0, 0] > h[-1, 0]   # terrain rises north, so the top row is higher
    assert h[0, -1] > h[0, 0]   # and rises east, so the right column is higher


def test_refuses_to_invent_terrain_past_the_lidar():
    # Region 100 x 60 m -> 124 x 62 m landscape; this raster ends 2 m east of the region.
    short = sloped(west=995.0, north=2065.0, size=(80, 107))
    with pytest.raises(ValueError, match="past the downloaded LIDAR"):
        build_heightmap(make_region(), short)


def test_values_use_the_range_without_clipping():
    hm = build_heightmap(make_region(), sloped())
    assert 0 < hm.values.min() and hm.values.max() < 65535
    assert hm.scale_z == float(int(hm.scale_z)) and hm.scale_z >= 1


def test_export_places_the_actor_at_the_north_west_corner(tmp_path):
    region = make_region()
    entry = heightmap.export(region, sloped(), tmp_path)
    ui = entry["unreal_import"]
    # corner (1000, 2060) is 50 m west and 30 m north of the origin: east -> +X, north -> -Y
    assert ui["actor_location_cm"][:2] == [-5000.0, -3000.0]
    cols, rows = entry["size_px"]
    assert ui["new_landscape_location_cm"][:2] == [-5000.0 + (cols - 1) // 2 * 100, -3000.0 + (rows - 1) // 2 * 100]
    assert ui["scale"][:2] == [100.0, 100.0]
    assert (tmp_path / "heightmap.png").stat().st_size == entry["bytes"]
    # Z: value 32768 sits at the actor's Z, which is the mid height in whole cm
    lo, hi = entry["height_range_m"]
    assert abs(ui["actor_location_cm"][2] - (lo + hi) / 2 * 100) <= 0.5


def _ue_new_landscape_offset_quads(quads: int) -> int:
    """Unreal's New Landscape panel spawns the actor at Location + Scale * (-quads / 2) per axis,
    in int32 arithmetic (truncates toward zero). Written independently of heightmap.export."""
    return int(-quads / 2)


@pytest.mark.parametrize("height_m", [1300, 1000])  # town-centre's odd 1323 quads, and an even 1008
def test_new_landscape_location_lands_the_actor_on_the_corner(tmp_path, height_m):
    region = make_region(min_e=1000, max_e=2000, min_n=2000, max_n=2000 + height_m,
                         origin_e=1500, origin_n=2000 + height_m // 2)
    terrain = sloped(west=930.0, north=2000.0 + height_m + 70, size=(height_m + 140, 1140))
    entry = heightmap.export(region, terrain, tmp_path)
    ui = entry["unreal_import"]
    cols, rows = entry["size_px"]
    assert (rows - 1) % 2 == (1 if height_m == 1300 else 0)
    loc, scale = ui["new_landscape_location_cm"], ui["scale"]
    actor = [loc[0] + scale[0] * _ue_new_landscape_offset_quads(cols - 1),
             loc[1] + scale[1] * _ue_new_landscape_offset_quads(rows - 1)]
    assert actor == ui["actor_location_cm"][:2]
