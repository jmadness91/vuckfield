"""The ground batch: the grass texture (nothing in it wide enough to be seen repeating), the ground's vertex colours
(land cover and noise, ground.py), the surround meeting them, and UVs kept small in every glb (textures.compact_uv)."""
import json
import struct
from collections import Counter

import numpy as np
import pytest
import shapely
import trimesh

from vuckfield import build, ground, meshes, photos, streets, surround, textures, world
from vuckfield.osm import Way
from vuckfield.region import REGIONS_DIR, Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)


def _lin(rgb):
    return photos._srgb_to_linear(np.asarray(rgb, np.float64) / 255)


def _area(tags, *corners, wid=1):
    pts = [tuple(map(float, c)) for c in corners]
    return Way(wid, tags, pts + [pts[0]])


WOOD = _area({"natural": "wood"}, (1000, 1000), (1100, 1000), (1100, 1100), (1000, 1100), wid=1)
MEADOW = _area({"landuse": "meadow"}, (1050, 1000), (1200, 1000), (1200, 1100), (1050, 1100), wid=2)


def test_the_grass_textures_mean_lets_every_tint_be_reached():
    """A vertex colour can only darken (COLOR_0 is at most 1): the texture's mean is at least every land cover's
    colour, dried as far as the noise dries it and as bright as it makes it, in every channel."""
    mean = _lin(photos.GRASS_MEAN)
    for name, cover in textures.COVERS.items():
        for dry in (0.0, textures.DRY_MAX * ground.DRYING[name]):
            c = _lin(cover) * (1 - dry) + _lin(textures.DRY) * dry
            assert (c * (1 + textures.GROUND_VARY) <= mean + 1e-9).all(), (name, dry)


def test_the_procedural_grass_has_the_mean_and_nothing_wide_enough_to_repeat_from_the_air(monkeypatch):
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    try:
        a = np.asarray(textures.image("grass"), np.float64)
    finally:
        textures.clear_caches()
    assert np.allclose(a.reshape(-1, 3).mean(axis=0), photos.GRASS_MEAN, atol=1.0)
    from scipy.ndimage import gaussian_filter
    px_per_m = a.shape[0] / textures.GRASS_TILE_M
    wide = gaussian_filter(a.mean(axis=2), 0.25 * px_per_m, mode="wrap")  # blotches over about half a metre
    assert wide.std() < 2.0  # of 255: none to see repeat every GRASS_TILE_M


def test_a_flattened_photograph_keeps_its_detail_and_loses_its_blotches(tmp_path, monkeypatch):
    """A set with a big dark blotch and fine speckle: the tile keeps the speckle, not the blotch."""
    import hashlib

    from PIL import Image
    rng = np.random.default_rng(3)
    h = w = 256
    y, x = np.mgrid[0:h, 0:w]
    blotch = 1 - 0.5 * np.exp(-((x - 128) ** 2 + (y - 128) ** 2) / (2 * 50.0 ** 2))  # 0.27 m: 2 x flatten_m
    speckle = rng.uniform(0.7, 1.3, (h, w))
    maps = {"color": np.stack([90 * blotch * speckle, 120 * blotch * speckle, 50 * blotch * speckle], -1),
            "normal": np.zeros((h, w, 3)) + [128, 128, 255], "roughness": np.full((h, w), 230.0),
            "ao": 255 * blotch}
    d = tmp_path / "test-grass"
    d.mkdir()
    pins = {}
    for role, arr in maps.items():
        Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB" if arr.ndim == 3 else "L").save(d / f"{role}.png")
        pins[role] = hashlib.sha256((d / f"{role}.png").read_bytes()).hexdigest()
    s = photos.PhotoSet("test-grass", "test", "grass", "", "CC0 1.0", "",
                        tuple((r, f"{r}.png", pins[r]) for r in photos.ROLES))
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    monkeypatch.setattr(photos, "SETS", {s.id: s})
    monkeypatch.delenv("VUCKFIELD_PHOTOS", raising=False)
    tiles = {}
    for flatten in (0.0, 0.12):
        monkeypatch.setattr(photos, "KINDS", {"grass": photos.Kind(s.id, None, None, (1.4, 1.4), photos.GRASS_MEAN,
                                                                    0.92, False, flatten_m=flatten)})
        textures.clear_caches()
        try:
            assert textures.is_photo("grass") and textures.source("grass") == "test:grass"
            tiles[flatten] = photos.wall_tile("grass", 1.4, 1.4, 128, 128)
        finally:
            textures.clear_caches()
    from scipy.ndimage import gaussian_filter
    luma = {f: (t[0] * 255).mean(axis=2) for f, t in tiles.items()}
    wide = {f: gaussian_filter(lu, 12, mode="wrap").std() for f, lu in luma.items()}  # blotches over 0.25 m
    assert wide[0.12] < 0.25 * wide[0.0]
    base, nrm, rough, occ = tiles[0.12]
    assert luma[0.12].std() > 0.7 * luma[0.0].std() - wide[0.0]  # the speckle stays
    assert np.allclose((_lin(base.reshape(-1, 3) * 255)).mean(axis=0), _lin(photos.GRASS_MEAN), rtol=0.02)
    assert occ.std() < 0.5 * tiles[0.0][3].std()  # and most of its occlusion


TOWN = _area({"landuse": "residential"}, (900, 1000), (1000, 1000), (1000, 1100), (900, 1100), wid=4)
HOUSE = _area({"building": "house"}, (1240, 1140), (1250, 1140), (1250, 1150), (1240, 1150), wid=5)


def test_land_cover_colours_woods_meadows_town_and_country_and_blends_their_edges():
    g = ground.Ground([WOOD, MEADOW, TOWN, HOUSE], (900, 900, 1300, 1200))
    e = np.arange(960, 1300, 2.0)
    n = np.full(len(e), 1050.0)
    raw = g.raw_shares(e, n)
    names = ("town", *ground.PRIORITY, "country")
    at = lambda x: raw[np.searchsorted(e, x)]  # noqa: E731
    assert at(970)[names.index("town")] == pytest.approx(1.0, abs=1e-3)
    assert at(1030)[names.index("wood")] == pytest.approx(1.0, abs=1e-3)
    assert at(1080)[names.index("wood")] == pytest.approx(1.0, abs=1e-3)   # the wood wins where both are mapped
    assert at(1150)[names.index("meadow")] == pytest.approx(1.0, abs=1e-3)
    assert at(1250)[names.index("country")] == pytest.approx(1.0, abs=1e-3)  # nothing mapped, no house near
    assert g.raw_shares([1245.0], [1120.0])[0, names.index("town")] == pytest.approx(1.0, abs=1e-3)  # its garden
    assert np.allclose(raw[:, :5].sum(axis=1), 1.0) and (raw[:, 5] == 0).all()  # no LIDAR: no canopy
    # The countryside is the surround's: lawn-green pasture and meadow by its fields
    sh = g.cover_shares(e, n)
    assert np.allclose(sh.sum(axis=1), 1.0)
    t = ground.field(e, n)
    far = e >= 1250
    assert np.allclose(sh[far, 1 + ground.PRIORITY.index("meadow")], t[far], atol=1e-3)
    assert np.array_equal(g.colours(e[far], n[far]), ground.countryside(e[far], n[far]))
    # The wood's west edge (1000) blends over a few metres, not in one step
    w = raw[:, names.index("wood")]
    ramp = (w > 0.05) & (w < 0.95) & (e < 1050)
    assert 2 <= ramp.sum() <= 8
    c = g.colours(e, n).astype(float)
    assert c[e == 970, 1] > c[e == 1030, 1] + 30  # lawn far greener than woodland floor
    assert c.shape[1] == 4 and (c[:, 3] == 255).all()


def test_a_point_is_in_the_town_on_its_lawn_not_in_a_wood_a_meadow_or_the_country():
    """#127: where an untagged path runs out of the town it is unsealed (streets.paved_by reads Ground.in_town)."""
    import pickle
    g = ground.Ground([WOOD, MEADOW, TOWN, HOUSE], (900, 900, 1300, 1200))
    e = np.array([970.0, 1030.0, 1150.0, 1250.0, 1245.0])
    n = np.array([1050.0, 1050.0, 1050.0, 1050.0, 1120.0])
    assert g.in_town(e, n).tolist() == [True, False, False, False, True]  # a house's garden in the country too
    assert pickle.loads(pickle.dumps(g.in_town))(e, n).tolist() == g.in_town(e, n).tolist()  # captures pickle it


@pytest.mark.parametrize("tags", [{"landuse": "recreation_ground"}, {"leisure": "recreation_ground"},
                                  {"leisure": "pitch"}, {"leisure": "park"}, {"landuse": "grass"}])
def test_a_playing_field_is_the_towns_mown_lawn_in_either_tagging(tags):
    """#171 (D171.1): nine playing fields (22 ha: West Park's, Harlands Farm's and Ridgewood's recreation grounds,
    Hempstead Fields, Victoria Pleasure Ground, the rugby club, ...) are `landuse=recreation_ground`, which read as the
    countryside: pasture-to-meadow colours, long grass (#159) and unsealed paths (#127). Either tagging is the town's
    lawn: read from OSM (`wanted`, as the build reads it), its colour's cover, its mown grass, and in the town (its
    paths sealed) to just inside its edge, not just past it."""
    field = _area(tags, (1200, 1000), (1300, 1000), (1300, 1100), (1200, 1100), wid=6)
    assert ground.cover_of(tags) == "town" and ground.wanted(tags)
    g = ground.Ground([field], (1100, 900, 1400, 1200))
    e, n = np.array([1250.0]), np.array([1050.0])
    assert g.cover_shares(e, n)[0].tolist() == pytest.approx([1, 0, 0, 0])  # the lawn's tint
    assert np.allclose(g.grass(e, n), (1.0, 0.15), atol=0.02)  # mown
    assert g.cover_at(e, n)[0].tolist() == ["lawn"]
    # 2 m inside the west edge the softened lawn is 0.66 of the ground: in the town; 3 m past it 0.06
    assert g.in_town(np.array([1250.0, 1202.0, 1197.0]), np.full(3, 1050.0)).tolist() == [True, True, False]


def test_cover_at_names_each_points_largest_cover_and_gives_the_canopy_over_it():
    """#158: town's tree context reads this. The wood (1000-1100, the canopy's west half), the meadow, the town and its
    garden round a house in the country, the country; a lone crown in the town; and either side of the wood's edge,
    the larger share there (inside it, its edge's rough grass, #107)."""
    def canopy(e, n):
        e = np.asarray(e)
        return np.where(((e >= 1000) & (e < 1050)) | (np.abs(e - 950) < 3), 12.0, 0.3)
    g = ground.Ground([WOOD, MEADOW, TOWN, HOUSE], (900, 900, 1300, 1200), canopy)
    e = np.array([970.0, 1025.0, 1080.0, 1150.0, 1250.0, 1245.0, 950.0, 998.3, 1001.7])
    n = np.array([1050.0, 1050.0, 1050.0, 1050.0, 1050.0, 1120.0, 1050.0, 1050.0, 1050.0])
    names, canopy_share = g.cover_at(e, n)
    assert names.tolist() == ["lawn", "wood", "scrub", "meadow", "countryside", "lawn", "lawn", "lawn", "scrub"]
    raw = g.raw_shares(e, n)
    assert np.array_equal(canopy_share, raw[:, len(ground.COVER_NAMES)])
    assert canopy_share[1] > 0.9 and canopy_share[4] == 0 and canopy_share[6] > 0.3
    assert ground.COVER_NAMES == ("lawn", *ground.PRIORITY, "countryside")


def test_a_woods_floor_is_leaf_litter_under_its_canopy_and_rough_grass_in_its_clearings():
    """The LIDAR's canopy: the wood (1000-1100) has trees in its west half only; an unmapped copse stands at
    1200-1260 (in the meadow); a lone crown in the town at 950."""
    def canopy(e, n):
        e = np.asarray(e)
        trees_ = ((e >= 1000) & (e < 1050)) | ((e >= 1200) & (e < 1260)) | (np.abs(e - 950) < 3)
        return np.where(trees_, 12.0, 0.3)
    g = ground.Ground([WOOD, MEADOW, TOWN], (900, 900, 1300, 1200), canopy)
    raw = g.raw_shares(*np.array([[1025.0, 1080.0, 1230.0, 1150.0, 950.0, 970.0], [1050.0] * 6]))
    wood, scrub, meadow = (1 + ground.PRIORITY.index(c) for c in ("wood", "scrub", "meadow"))
    assert raw[0, wood] == pytest.approx(1.0, abs=0.02)    # under the wood's canopy: leaf litter
    assert raw[1, scrub] == pytest.approx(1.0, abs=0.02)   # the wood's clearing: rough grass
    assert raw[2, wood] > 0.9                               # the copse OSM does not map
    assert raw[3, meadow] == pytest.approx(1.0, abs=0.02)  # open meadow
    assert raw[4, 0] > 0.95 and raw[4, -2] > 0.3            # a lone crown in a garden: lawn, shaded
    c = g.colours([950.0, 970.0], [1050.0, 1050.0]).astype(int)
    assert (c[0, :3] < c[1, :3]).all()                      # darker under the crown


BELT = _area({"natural": "wood"}, (1000, 1150), (1300, 1150), (1300, 1162), (1000, 1162), wid=7)  # 12 m wide
WIDE = _area({"natural": "wood"}, (1000, 1190), (1300, 1190), (1300, 1210), (1000, 1210), wid=9)  # 20 m wide


def test_leaf_litter_is_deep_in_a_wood_and_a_tree_belts_floor_is_grass():
    """#107: a mapped belt of trees 12 m wide (a riverbank's row, a road's strip), its canopy whole, grows grass (light
    from the side): rough grass, not leaf litter, which by the Uck read as sand in sun. A wood 50 m deep is litter
    through, and its floor turns to grass over its last metres; a belt 20 m wide is mostly litter."""
    def canopy(e, n):
        e, n = np.asarray(e), np.asarray(n)
        inside = (((e >= 1000) & (e < 1050) & (n >= 1000) & (n < 1100)) | ((n >= 1150) & (n < 1162))
                  | ((n >= 1190) & (n < 1210)))
        return np.where(inside, 12.0, 0.3)
    g = ground.Ground([WOOD, BELT, WIDE], (900, 900, 1300, 1250), canopy)
    wood, scrub = (1 + ground.PRIORITY.index(c) for c in ("wood", "scrub"))
    raw = g.raw_shares(np.array([1025.0, 1150.0, 1044.0, 1150.0]), np.array([1050.0, 1156.0, 1050.0, 1200.0]))
    assert raw[0, wood] == pytest.approx(1.0, abs=0.02)   # deep in the wood
    assert raw[1, wood] < 0.05 and raw[1, scrub] > 0.8    # the belt (its edges softened): rough grass
    assert 0.1 < raw[2, wood] < 0.9                       # 6 m inside the canopy's edge: some of each
    assert raw[3, wood] > 0.75                            # a belt 20 m wide: mostly litter


def test_both_sides_of_a_seam_see_the_same_trees_past_their_own_lidar():
    """#107: the litter reads the canopy blurred over 8 m (DENSE): 32 m past a seam, where a region's own LIDAR may have
    ended (nursery-lane's DTM 10 m past its box) and its edge's value was carried on. Read the neighbour's there: the
    seam's two sides colour alike (harlands | nursery-lane differed by 2 on 3 of 326 vertices). Past every tile, as
    before: the region's own edge carried on."""
    from vuckfield.terrain import Terrain

    def tile(w, e, trees_=(1092, 1111)):  # a belt over the seam, ending just past A's LIDAR (B's starts clear)
        x = np.arange(w, e) + 0.5
        top = np.where((x >= trees_[0]) & (x < trees_[1]), 42.0, 30.3)
        return Terrain(np.full((300, len(x)), 30.0), w, 1200.0, 1.0), Terrain(np.tile(top, (300, 1)), w, 1200.0, 1.0)
    a, b = tile(890, 1110), tile(1090, 1310)
    wood = _area({"natural": "wood"}, (1040, 950), (1160, 950), (1160, 1150), (1040, 1150), wid=8)
    e, n = np.full(51, 1100.0), np.linspace(1000, 1100, 51)

    def seam(others):
        ga = ground.Ground([wood], (900, 900, 1100, 1200), ground.canopy_from(*a, [b] if others else []))
        gb = ground.Ground([wood], (1100, 900, 1300, 1200), ground.canopy_from(*b, [a] if others else []))
        return np.abs(ga.colours(e, n).astype(int) - gb.colours(e, n).astype(int)).max()
    assert seam(False) > 1    # each its own LIDAR alone: they differ (the case)
    assert seam(True) == 0
    far = np.array([1400.0, 1500.0]), np.array([1000.0, 1000.0])  # past both tiles: a's own edge (a tree) carried on
    assert np.array_equal(ground.canopy_from(*a, [b])(*far), ground.canopy_from(*a)(*far))
    assert (ground.canopy_from(*a, [b])(*far) > 11).all()


def test_leaf_litter_is_not_shaded_twice_and_is_as_light_as_a_lawn(monkeypatch):
    """#107: the engine shades the floor under its crowns already; CROWN_SHADE darkens grass under a crown (thinner
    there), not the litter. And dead leaves reflect about as much light as grass: the litter is at least as light as
    the lawn (it was 0.76 of it, then shaded 12 %: near black in Unreal's shade)."""
    def canopy(e, n):
        e = np.asarray(e)
        return np.where(((e >= 1000) & (e < 1050)) | (np.abs(e - 950) < 3), 12.0, 0.3)
    g = ground.Ground([WOOD, TOWN], (900, 900, 1300, 1200), canopy)
    pts = np.array([1025.0, 950.0]), np.array([1050.0, 1050.0])
    shaded = g.colours(*pts)
    monkeypatch.setattr(ground, "CROWN_SHADE", 0.0)
    bare = g.colours(*pts)
    assert g.raw_shares(*pts)[0, 1 + ground.PRIORITY.index("wood")] > 0.98 and g.raw_shares(*pts)[0, -2] > 0.98
    assert np.array_equal(shaded[0], bare[0])             # litter under a whole canopy: as it is
    assert (shaded[1, :3] < bare[1, :3]).all()            # lawn under a crown: shaded
    lum = np.array([0.2126, 0.7152, 0.0722])
    assert _lin(textures.COVERS["wood"]) @ lum >= _lin(textures.COVERS["lawn"]) @ lum


def test_the_noise_is_a_function_of_place_alone_and_breaks_up_large_areas():
    e, n = np.meshgrid(np.arange(546000, 546400, 2.0), np.arange(120000, 120400, 2.0))
    b = ground.brightness(e.ravel(), n.ravel())
    assert np.array_equal(b, ground.brightness(e.ravel().copy(), n.ravel().copy()))
    assert b.min() >= 1 - textures.GROUND_VARY - 1e-9 and b.max() <= 1 + textures.GROUND_VARY + 1e-9
    assert 0.03 < b.std() < 0.08
    d = ground.dryness(e.ravel(), n.ravel())
    assert 0.15 < (d > 0.5).mean() < 0.5  # dry patches cover some, not most, of a 400 m square
    # No lattice line: rows and columns of the noise (2 m apart) are as different as any 2 m step
    B = b.reshape(e.shape)
    steps = np.abs(np.diff(B, axis=0)).mean(axis=1)
    assert steps.max() < 3 * np.median(steps)


def _square(rid, e0, n0, size=200):
    return Region(rid, rid, e0, n0, e0 + size, n0 + size, e0 + size / 2, n0 + size / 2, 2.0)


class _Flat:
    def sample(self, e, n):
        return 30.0 + 0.01 * np.asarray(e) + 0.02 * np.asarray(n)


def test_two_regions_colour_their_seam_alike_and_their_uvs_agree_there():
    """Seams: the colour and texture position of each vertex on a shared edge, drawn by both regions."""
    a, b = _square("a", 1000, 1000), _square("b", 1200, 1000)
    areas = [WOOD, _area({"landuse": "meadow"}, (1150, 1020), (1290, 1020), (1290, 1150), (1150, 1150), wid=3)]
    out = {}
    for r in (a, b):
        g = ground.Ground(areas, (r.min_e, r.min_n, r.max_e, r.max_n))
        m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g)
        x, y = m.vertices[:, 0] + r.origin_e, -m.vertices[:, 2] + r.origin_n
        on = np.isclose(x, 1200.0)
        key = np.round(y[on], 3)
        order = np.argsort(key)
        out[r.id] = (key[order], m.visual.vertex_attributes["color"][on][order], m.visual.uv[on][order])
    assert np.array_equal(out["a"][0], out["b"][0]) and len(out["a"][0]) == 101
    assert np.array_equal(out["a"][1], out["b"][1])
    assert np.allclose(np.mod(out["a"][2] - out["b"][2] + 0.5, 1.0), 0.5, atol=1e-6)


def test_an_aprons_skirt_takes_the_colour_and_the_grass_of_its_top():
    r = _square("a", 1000, 1000)
    beyond = meshes.TerrainSurface(r, _Flat(), margin_m=20.0)
    cells = np.zeros((len(beyond.ns) - 1, len(beyond.es) - 1), bool)
    cells[30:40, :4] = True  # a patch past the west edge
    g = ground.Ground([WOOD], (r.min_e, r.min_n, r.max_e, r.max_n))
    road = shapely.LineString([(980, 1000), (980, 1200)]).buffer(2.0)  # across the apron: its grass varies
    m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), (beyond, cells), g, road)
    c = m.visual.vertex_attributes["color"]
    grass = m.vertex_attributes[meshes.GRASS_ATTRIBUTE]
    assert len(c) == len(grass) == len(m.vertices)
    v = np.round(m.vertices, 4)
    first = {}
    for p, col, gr in zip(map(tuple, v[:, [0, 2]]), c, grass):  # (x, z): a skirt vertex and its top share them
        first.setdefault(p, (col, gr))
        assert np.array_equal(first[p][0], col) and np.array_equal(first[p][1], gr)
    assert len({tuple(gr) for _, gr in first.values()}) > 2
    # the apron's own triangles (past the edge) follow the rule: the ray reads none on the road where it crosses them
    E, N = np.meshgrid(np.arange(980.013, 982, 0.1), np.arange(1040.017, 1060, 0.1))
    assert (_ray_reads(m, r, E.ravel(), N.ravel()) == 0).all()
    assert (_ray_reads(m, r, np.array([986.5]), np.array([1050.3]))[:, 0] > 0.5).all()  # 4.5 m off it: grass


def test_compact_uv_moves_each_piece_by_whole_repeats_only():
    faces = np.array([[0, 1, 2], [1, 3, 2], [4, 5, 6]])
    uv = np.array([[300.2, 5.1], [301.3, 5.4], [300.4, 7.0], [302.0, 6.0],
                   [-80.25, 41.7], [-79.0, 42.2], [-80.0, 43.9]])
    out = textures.compact_uv("brick_red", uv, faces)
    assert np.allclose(np.mod(out - uv, 1.0) * (1 - np.isclose(np.mod(out - uv, 1.0), 1.0)), 0, atol=1e-9)
    assert np.abs(out[:, 0]).max() < 2 and np.abs(out[4:, 1]).max() < 2  # each piece near 0 where it was far
    assert np.allclose(out[:4, 1], uv[:4, 1])  # v within SMALL_UV: left as it was
    assert np.allclose(out[:4] - uv[:4], out[0] - uv[0])  # one shift for a piece
    # a mirrored axis by twos; an axis that does not repeat, not at all; facades not at all
    mirrored = next(iter(textures.MIRROR_V))
    assert textures.compact_uv(mirrored, uv, faces) is uv
    one = next(r for r, a in textures.ONE_TILE.items() if a == "v" and r in textures.RIDGES)
    big_v = uv + [0, 100]
    o = textures.compact_uv(one, big_v, faces)
    assert np.allclose(o[:, 1], big_v[:, 1]) and np.abs(o[:, 0]).max() < 3
    o = textures.compact_uv("platform_wall", np.array([[1e5 + 0.3, 0.5], [1e5 + 1.3, 0.9], [1e5 + 0.8, 0.1]]),
                            faces[:1])
    assert np.abs(o[:, 0]).max() < 2 and np.allclose(o[:, 1], [0.5, 0.9, 0.1])


def test_a_mirrored_axis_moves_by_twos(monkeypatch):
    monkeypatch.setattr(textures, "MIRROR_V", frozenset({"brick_red"}))
    uv = np.array([[0.2, 41.3], [0.5, 42.9], [0.9, 40.7]])
    out = textures.compact_uv("brick_red", uv, np.array([[0, 1, 2]]))
    assert np.allclose(np.mod(out[:, 1] - uv[:, 1], 2.0), 0) or np.allclose(np.mod(out[:, 1] - uv[:, 1], 2.0), 2.0)
    assert np.abs(out[:, 1]).max() < 2


def _glb_uvs_and_colours(path, grass=False):
    """Each primitive's (material name, TEXCOORD_0 (k, 2), COLOR_0 or None) read from the glb itself; with `grass`,
    its TEXCOORD_1 (k, 2) or None too (#159)."""
    data = path.read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5121: np.uint8}[a["componentType"]]
        k = {"VEC2": 2, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    out = []
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            att = p["attributes"]
            name = doc["materials"][p["material"]]["name"] if "material" in p else ""
            got = (name, acc(att["TEXCOORD_0"]) if "TEXCOORD_0" in att else None,
                   acc(att["COLOR_0"]) if "COLOR_0" in att else None)
            out.append((*got, acc(att["TEXCOORD_1"]) if "TEXCOORD_1" in att else None) if grass else got)
    return out


def test_an_exported_glb_has_small_uvs_and_the_mesh_keeps_its_own(tmp_path):
    r = _square("a", 546000, 120000)
    g = ground.Ground([], (r.min_e, r.min_n, r.max_e, r.max_n))
    m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g)
    before = m.visual.uv.copy()
    assert np.abs(before).max() > 1e5  # BNG metres over GRASS_TILE_M
    build._export([m], tmp_path / "t.glb", "T")
    assert np.array_equal(m.visual.uv, before)
    (name, uv, colour), = _glb_uvs_and_colours(tmp_path / "t.glb")
    assert name == "M_grass" and colour is not None and len(colour) == len(before)
    assert np.abs(uv).max() <= 200 / 2 / textures.GRASS_TILE_M + 1.5
    stored = np.column_stack([uv[:, 0], 1 - uv[:, 1]])  # trimesh writes v flipped
    d = np.mod(stored - before + 0.5, 1.0) - 0.5
    assert np.abs(d).max() < 1e-3  # the same place in the texture (to float32's rounding of the old values)


# --- the grass near the player (#159) -----------------------------------------------------------------------------

def test_grass_is_dense_and_short_on_a_lawn_long_in_a_meadow_thinner_in_scrub_and_sparse_on_a_woods_floor():
    """#159: TEXCOORD_1 (u density, v length) by the covers the ground's colour reads, where each is whole: the
    town's lawn (mown); the wood's leaf litter under its canopy and its clearing's rough grass; the meadow; the
    countryside (grazed pasture to meadow, by its fields); a lone crown's shade in a garden (thinner)."""
    def canopy(e, n):
        e = np.asarray(e)
        return np.where(((e >= 1000) & (e < 1050)) | (np.abs(e - 950) < 3), 12.0, 0.3)
    g = ground.Ground([WOOD, MEADOW, TOWN, HOUSE], (900, 900, 1300, 1200), canopy)
    e = np.array([970.0, 1025.0, 1080.0, 1150.0, 1250.0, 1270.0, 950.0])
    n = np.full(len(e), 1050.0)
    got = g.grass(e, n)
    assert got.dtype == np.float32 and got.shape == (len(e), 2)
    # #159's values (density, length), as literals: the first review's mutants of GRASS and PASTURE survived checks
    # that read them back from the module
    lawn, wood, scrub, meadow, pasture = (1.0, 0.15), (0.1, 0.5), (0.6, 0.8), (1.0, 1.0), (1.0, 0.4)
    assert np.allclose(got[0], lawn, atol=0.02)
    assert np.allclose(got[1], wood, atol=0.02)
    assert np.allclose(got[2], scrub, atol=0.02)
    assert np.allclose(got[3], meadow, atol=1e-3)
    t = ground.field(e[4:6], n[4:6])
    assert np.allclose(got[4:6], np.array(pasture) * (1 - t[:, None]) + np.array(meadow) * t[:, None], atol=1e-3)
    shade = g.raw_shares(e[6:], n[6:])[0, -2]
    assert shade > 0.3 and got[6, 0] == pytest.approx(1 - 0.5 * shade, abs=0.02)  # CROWN_THIN
    assert got[6, 1] == pytest.approx(lawn[1], abs=0.02)
    assert ground.GRASS == {"lawn": lawn, "wood": wood, "scrub": scrub, "meadow": meadow}
    assert (ground.PASTURE, ground.CROWN_THIN) == (pasture, 0.5)


def _vertices_bng(m, r):
    return m.vertices[:, 0] + r.origin_e, -m.vertices[:, 2] + r.origin_n


def _triangles_bng(m, r):
    """The mesh's triangles seen from above, (f, 3, 2) BNG, and which have an area (the skirts' have none)."""
    t = m.vertices[m.faces][..., [0, 2]] * [1, -1] + [r.origin_e, r.origin_n]
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    return t, np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9


def _located(m, r, e, n, off=False):
    """Where BNG points lie on the mesh seen from above: (the points on it, each one's triangle's corners (k, 3) and
    their weights (k, 3)). Every point must be on the mesh, unless `off`."""
    t, flat = _triangles_bng(m, r)
    t, faces = t[flat], m.faces[flat]
    pi, ti = shapely.STRtree(shapely.polygons(np.concatenate([t, t[:, :1]], axis=1))).query(
        shapely.points(e, n), predicate="intersects")
    pi, first = np.unique(pi, return_index=True)  # a point on an edge: either triangle reads the same there
    assert off or len(pi) == len(e)
    ti = ti[first]
    p0, a, b = t[ti, 0], t[ti, 1] - t[ti, 0], t[ti, 2] - t[ti, 0]
    d = np.column_stack([e, n])[pi] - p0
    det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    w1, w2 = (d[:, 0] * b[:, 1] - d[:, 1] * b[:, 0]) / det, (a[:, 0] * d[:, 1] - a[:, 1] * d[:, 0]) / det
    return pi, faces[ti], np.column_stack([1 - w1 - w2, w1, w2])


def _interpolated(m, located, values, count):
    """Per-vertex `values` (v, k) at `count` located points (_located), interpolated over the triangle each lies in:
    as the engine's ImpactUVCoords reads TEXCOORD_1 where a ray hits. (count, k), NaN off the mesh."""
    pi, corners, w = located
    v = np.asarray(values, np.float64).reshape(len(m.vertices), -1)
    out = np.full((count, v.shape[1]), np.nan)
    out[pi] = np.einsum("kj,kjl->kl", w, v[corners])
    return out


def _ray_reads(m, r, e, n):
    """The terrain's grass as the scatter's ray reads it at BNG points (#159): (k, 2)."""
    return _interpolated(m, _located(m, r, e, n), m.vertex_attributes[meshes.GRASS_ATTRIBUTE], len(e))


def test_the_scatter_reads_no_grass_anywhere_on_what_is_drawn_and_the_covers_past_the_triangles_it_touches():
    """#159 (rv159's finding 1): the scatter's ray reads TEXCOORD_1 interpolated over the terrain triangle it hits,
    2.83 m across, so a path narrower than that took grass from corners on the grass either side. Every corner of a
    triangle (the mesh's own) that touches what is drawn has none, so the ray reads none anywhere on it; every other
    vertex keeps its cover's. Off the grid: a 1.2 m path at an angle, a car, a yard wider than a vertex's triangles
    (some lie wholly under it), and a post only the far corner of a vertex's triangles reaches (2.69 m from it, past a
    cell's side and 0.14 m short of that corner)."""
    r = _square("a", 1000, 1000)
    g = ground.Ground([MEADOW], (900, 900, 1300, 1200))
    path = shapely.LineString([(1080.3, 1020.7), (1170.9, 1061.3)]).buffer(0.6, cap_style="flat")
    car = shapely.box(1100.37, 1080.21, 1104.81, 1082.03)
    yard = shapely.box(1150.3, 1071.6, 1161.1, 1084.2)
    post = shapely.box(1131.9, 1071.9, 1131.98, 1071.98)  # in vertex (1130, 1070)'s cell, across its diagonal
    drawn = shapely.union_all([path, car, yard, post])
    m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g, drawn)
    grass = m.vertex_attributes[meshes.GRASS_ATTRIBUTE]
    x, y = _vertices_bng(m, r)
    t, _ = _triangles_bng(m, r)
    bare = np.zeros(len(x), bool)
    bare[m.faces[shapely.intersects(drawn, shapely.polygons(np.concatenate([t, t[:, :1]], axis=1)))].ravel()] = True
    assert (grass[bare] == 0).all() and (grass[~bare, 0] > 0.9).all()
    assert np.array_equal(grass[~bare], g.grass(x[~bare], y[~bare]))
    assert bare[np.isclose(x, 1130) & np.isclose(y, 1070)].all()  # the post's
    assert bare[np.isclose(x, 1156) & np.isclose(y, 1078)].all()  # the yard's middle
    assert 120 < bare.sum() < 400
    # the ray reads none anywhere on them (a 0.1 m raster, off the grid)...
    E, N = np.meshgrid(np.arange(1078.013, 1173, 0.1), np.arange(1018.017, 1084, 0.1))
    on = shapely.contains_xy(drawn, E, N)
    assert on.sum() > 10000 and (_ray_reads(m, r, E[on], N[on]) == 0).all()
    # ...and the meadow's where no corner of its triangle is bare: past two triangles' reach (5.66 m) of them
    past = ~shapely.dwithin(drawn, shapely.points(E, N), 5.7) & shapely.contains_xy(MEADOW.polygon(), E, N)
    m0 = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g)
    assert past.sum() > 10000
    assert np.allclose(_ray_reads(m, r, E[past], N[past]), _ray_reads(m0, r, E[past], N[past]), atol=1e-6)


def test_grass_by_what_is_drawn_needs_the_terrains_cell_and_nothing_drawn_takes_nothing():
    g = ground.Ground([MEADOW], (900, 900, 1300, 1200))
    e, n = np.array([1100.0, 1101.0]), np.array([1050.0, 1050.0])
    with pytest.raises(ValueError, match="cell"):
        g.grass(e, n, shapely.box(1099, 1049, 1102, 1051))
    assert np.array_equal(g.grass(e, n, shapely.Polygon(), 2.0), g.grass(e, n))
    assert (g.grass(e, n, shapely.box(1099, 1049, 1102, 1051), 2.0) == 0).all()


def test_no_grass_on_what_is_drawn_and_grass_on_a_band_the_ground_is_only_shaped_for():
    """#159 (D159.2): the bare set is what is drawn over the ground, as far as it is drawn past the region's box, so
    both sides of a seam read alike. The streets as drawn: the carriageways (roads_near, not the box's `carriageway`)
    and the paving drawn (Streets.drawn_near, not the box's `paved`). Not a pavement band the ground is shaped for that
    nothing covers (paved_near's #85 no-room and #97 kept strips): grass grows there. And each other thing given (a
    house, its step, a car on its drive), None skipped."""
    box = shapely.box(-10, -10, 50, 30)  # the region's box: its east edge at E 50
    road = shapely.box(0, 0, 100, 6)
    band = shapely.box(0, 6, 100, 8)  # paved_near: the band the ground is shaped for, along the whole road
    drawn = shapely.box(0, 6, 60, 8)  # drawn_near: its west 60 m, 10 m past the box; past that, no room for it (#85)
    plan = streets.Streets(carriageway=road.intersection(box), roads_near=road, paved=drawn.intersection(box),
                           paved_near=band, drawn_near=drawn)
    house, step, car = shapely.box(10, 12, 20, 20), shapely.box(14, 8, 16, 12), shapely.box(30, 9, 34.5, 10.8)
    bare = build._grass_bare(plan, [house, None, step, car])
    for g in (road, drawn, house, step, car):
        assert g.difference(bare).area < 1e-9
    assert bare.intersection(shapely.box(60, 6, 100, 8)).area < 1e-9  # the undrawn stretch grows grass
    assert abs(bare.area - shapely.union_all([road, drawn, house, step, car]).area) < 1e-6  # nothing else


def test_two_regions_grow_the_same_grass_on_their_seam_and_none_by_a_road_across_it():
    """Seams (#159): the grass of each vertex on a shared edge, drawn by both regions, a road crossing it; and a stone
    wholly on b's side that touches a seam vertex's triangles: a counts b's triangles too, so both have none there."""
    a, b = _square("a", 1000, 1000), _square("b", 1200, 1000)
    areas = [WOOD, _area({"landuse": "meadow"}, (1150, 1020), (1290, 1020), (1290, 1150), (1150, 1150), wid=3)]
    stone = shapely.box(1201.2, 1170.2, 1201.5, 1170.5)  # in seam vertex (1200, 1170)'s north-east cell
    road = shapely.union_all([shapely.LineString([(1100, 1080), (1300, 1120)]).buffer(2.5), stone])
    out = {}
    for r in (a, b):
        g = ground.Ground(areas, (r.min_e, r.min_n, r.max_e, r.max_n))
        m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g, road)
        x, y = _vertices_bng(m, r)
        grass = m.vertex_attributes[meshes.GRASS_ATTRIBUTE]
        assert len(grass) == len(m.vertices)
        assert np.array_equal(grass, g.grass(x, y, road, 2.0))
        on = np.isclose(x, 1200.0)
        order = np.argsort(y[on])
        out[r.id] = (np.round(y[on][order], 3), grass[on][order])
    assert np.array_equal(out["a"][0], out["b"][0]) and len(out["a"][0]) == 101
    assert np.array_equal(out["a"][1], out["b"][1])
    assert (out["a"][1][:, 0] == 0).sum() >= 3 and (out["a"][1][:, 0] > 0.5).sum() > 80
    stone_at = out["a"][0] == 1170.0
    assert (out["a"][1][stone_at] == 0).all() and (out["a"][1][out["a"][0] == 1180.0][:, 0] > 0.5).all()


def test_the_terrain_glb_carries_its_grass_as_texcoord_1(tmp_path):
    r = _square("a", 546000, 120000)
    g = ground.Ground([WOOD], (r.min_e, r.min_n, r.max_e, r.max_n))
    road = shapely.LineString([(546000, 120100), (546200, 120100)]).buffer(3.0)
    m = meshes.terrain_mesh(r, meshes.TerrainSurface(r, _Flat()), None, g, road)
    build._export([m], tmp_path / "t.glb", "T")
    (name, _, _, grass), = _glb_uvs_and_colours(tmp_path / "t.glb", grass=True)
    assert name == "M_grass" and np.array_equal(grass, m.vertex_attributes[meshes.GRASS_ATTRIBUTE])
    assert (grass[:, 0] == 0).any() and (grass[:, 0] > 0).any()


REGIONS = [Region("west", "w", 547400.0, 119500.0, 547600.0, 119700.0, 547500.0, 119600.0, 2.0),
           Region("east", "e", 547600.0, 119500.0, 547800.0, 119700.0, 547700.0, 119600.0, 2.0)]


def test_the_surround_meets_the_regions_colours_on_their_outline():
    """The finest ring's outline vertices carry the regions' edge colours (averaged as its triangles spread them), its
    skirts the regions' own at each point, and each coarser ring the finer ring's on its outline."""
    from vuckfield.terrain import Terrain

    def terrain_for(box, cell):
        w, s, e, n = box
        return Terrain(np.full((int((n - s) / cell) + 3, int((e - w) / cell) + 3), 40.0), w - cell, n + cell, cell)

    grounds = {r.id: ground.Ground([_area({"natural": "wood"}, (547380, 119520), (547500, 119520), (547500, 119640),
                                          (547380, 119640))], (r.min_e, r.min_n, r.max_e, r.max_n)) for r in REGIONS}
    surfaces = {r.id: meshes.TerrainSurface(r, _Flat()) for r in REGIONS}
    layers = surround.layers(REGIONS, terrain_for, lambda r: surfaces[r.id], colour_for=lambda r: grounds[r.id])
    edge = surround.regions_colour(REGIONS, lambda r: grounds[r.id])
    first = layers[0]
    for (pts, _, _), sc in zip(first.skirts, first.skirt_colours):
        assert np.array_equal(sc, edge(pts[:, 0], pts[:, 1]))
    # a ring vertex on the regions' west edge in the wood is woodland-dark, one far out is not
    g = first.grid
    j = int(round((547400 - g.es[0]) / g.spacing))
    i = int(round((119600 - g.ns[0]) / g.spacing))
    wood = first.colours[i, j, :3].astype(int)
    far = first.colours[i, j - 8, :3].astype(int)
    assert wood[1] + 30 < far[1]
    # coarser rings: along their outline, the finer ring's colour on average (each carries what its cells can)
    for finer, coarser in zip(layers, layers[1:]):
        w, s, e, n = finer.box
        x = np.arange(w, e, 5.0)
        y = np.full(len(x), float(s))
        got = surround.ring_colour(coarser)(x, y)[:, :3].astype(float)
        want = surround.ring_colour(finer)(x, y)[:, :3].astype(float)
        assert np.abs(got.mean(axis=0) - want.mean(axis=0)).max() < 3
        assert np.abs(got - want).mean() < 8


def test_the_surround_glb_has_colours_and_small_uvs(tmp_path):
    from vuckfield.terrain import Terrain

    def terrain_for(box, cell):
        w, s, e, n = box
        return Terrain(np.full((int((n - s) / cell) + 3, int((e - w) / cell) + 3), 40.0), w - cell, n + cell, cell)
    surfaces = {r.id: meshes.TerrainSurface(r, _Flat()) for r in REGIONS}
    wd = {"id": "w", "origin_bng": {"e": 547600, "n": 119600}, "regions": ["west", "east"]}
    import vuckfield.surround as s
    orig = s.Region.load
    try:
        s.Region.load = staticmethod(lambda rid: next(r for r in REGIONS if r.id == rid))
        s.build(wd, out_dir=tmp_path, terrain_for=terrain_for, surface_for=lambda r: surfaces[r.id], aprons={},
                colour_for=lambda r: ground.Ground([], (r.min_e, r.min_n, r.max_e, r.max_n)))
    finally:
        s.Region.load = orig
    prims = _glb_uvs_and_colours(tmp_path / "surround.glb")
    assert len(prims) == len(surround.RINGS)
    for ring, (name, uv, colour) in zip(surround.RINGS, prims):  # one primitive per ring, finest first
        assert name == "M_grass" and colour is not None
        # float16 keeps each vertex's place in the texture to a few per cent of its cell (BNG overflowed it)
        err = np.abs(uv.astype(np.float16).astype(np.float64) - uv) * textures.GRASS_TILE_M
        assert err.max() < 0.05 * ring.cell_m


# --- the real build -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_terrain_is_tinted_and_its_uvs_small(region_id):
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    prims = _glb_uvs_and_colours(regions.path(region_id) / "terrain.glb")
    if not any(c is not None for _, _, c in prims):
        pytest.skip(f"{region_id}: built before the ground batch: rebuild")
    (name, uv, colour), = prims
    assert name == "M_grass" and len(colour) == len(uv)
    r = Region.load(region_id)
    half = max(r.max_e - r.min_e, r.max_n - r.min_n) / 2 + 100
    assert np.abs(uv[:, 0]).max() < half / textures.GRASS_TILE_M + 1
    assert colour[:, :3].std(axis=0).min() > 3  # it varies


def test_built_buildings_uvs_survive_16_bit_floats():
    """Were an import to fall back to 16-bit UVs (Interchange's default until #102): roofs, caps and plain walls each
    within 2.5 cm (up to 40 cm on e72882f, UVs in metres from the region's origin). What is left is single pieces up
    to 100 m (a flat buff-brick slab in harlands, a sheet roof)."""
    built = [p.stem for p in REGIONS_DIR.glob("*.json") if regions.built(p.stem)]
    if not built:
        pytest.skip("nothing built")
    worst = {}
    for rid in built:
        for name, uv, _ in _glb_uvs_and_colours(regions.path(rid) / "buildings.glb"):
            x = name.removeprefix("M_")
            spec = textures.SPECS.get(x)
            if uv is None or spec is None or x.startswith(("facade_", "door_", "shopfront_")):
                continue
            tile = np.array(spec.tile_m if isinstance(spec.tile_m, tuple) else (spec.tile_m, spec.tile_m))
            err = np.abs(uv.astype(np.float16).astype(np.float64) - uv) * tile
            worst[x] = max(worst.get(x, 0.0), float(err.max()))
    if not worst:
        pytest.skip("no textured building material built")
    assert max(worst.values()) < 0.025, worst


INSIDE = ((0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7), (1 / 3, 1 / 3, 1 / 3))  # a triangle's sample points


def _drawn_over_the_ground(d, r):
    """BNG points (k, 2) on what a built region draws over its ground, from its glbs (#159), what each is, and the
    lowest height of a wall's triangle (NaN for the rest): every triangle (seen from above, 1 cm across at least) of
    the streets, water, railway and road landmarks; the front steps (M_paving in buildings.glb and the building
    landmarks); the walls' feet (their vertical triangles, a point 5 cm inside each: those that reach the ground are
    the caller's to pick); and the parked cars (cars.json, as the manifest gives their bodies)."""
    roads = {f"landmark_{lm['id']}.glb" for lm in r.landmarks if lm["osm"].startswith("highway=")}
    points, kinds, lows = [], [], []
    for f in sorted(d.glob("*.glb")):
        surface = f.name in {"roads.glb", "water.glb", "rail.glb"} | roads
        if not surface and f.name != "buildings.glb" and not f.name.startswith("landmark_"):
            continue
        for m in trimesh.load(f, force="scene", process=False).dump():
            v = m.vertices[m.faces]  # (k, 3, 3), y up
            t = v[..., [0, 2]] * [1, -1] + [r.origin_e, r.origin_n]
            a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
            twice = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
            longest = np.linalg.norm(t - t[:, [1, 2, 0]], axis=2).max(axis=1)
            fat = twice / np.maximum(longest, 1e-9) > 0.01  # its least height over 1 cm: points well inside it
            material = m.visual.material.name if hasattr(m.visual, "material") else ""
            if surface or material == "M_paving":
                p = np.einsum("ij,kjl->kil", np.array(INSIDE), t[fat]).reshape(-1, 2)
                points.append(p)
                kinds += [f"{f.name}:{material}"] * len(p)
                lows.append(np.full(len(p), np.nan))
            if not surface:  # the walls' feet: vertical triangles, a point 5 cm in from each
                normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
                length = np.linalg.norm(normal, axis=1)
                upright = (length > 1e-6) & (np.abs(normal[:, 1]) < 1e-3 * np.maximum(length, 1e-9))
                plan = normal[upright][:, [0, 2]] * [1, -1]
                plan /= np.linalg.norm(plan, axis=1)[:, None]
                points.append(t[upright].mean(axis=1) - 0.05 * plan)
                kinds += [f"{f.name}:{material} wall foot"] * int(upright.sum())
                lows.append(v[upright][:, :, 1].min(axis=1))
    for corners in _car_corners(d, r, 0.45):  # its centre and four points just inside its corners
        points.append(np.vstack([corners.mean(axis=0), corners]))
        kinds += ["cars.json"] * 5
        lows.append(np.full(5, np.nan))
    return np.concatenate(points), np.array(kinds), np.concatenate(lows)


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_terrain_grows_grass_and_the_scatter_reads_none_on_what_is_drawn_over_it(region_id):
    """#159: terrain.glb's TEXCOORD_1 (the manifest names it), 0 .. 1; and the grass the scatter's ray reads (it
    interpolated over the terrain triangle it hits) is 0 at every point of what is drawn over the ground, as built:
    the streets, water, railway, front steps, walls and parked cars (_drawn_over_the_ground)."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    d = regions.path(region_id)
    files = json.loads((d / "manifest.json").read_text())["files"]
    assert files["terrain"]["grass"] == {"attribute": "TEXCOORD_1", "density": "u", "length": "v"}
    (name, uv, _, grass), = _glb_uvs_and_colours(d / "terrain.glb", grass=True)
    assert name == "M_grass" and grass is not None and len(grass) == len(uv)
    assert grass.min() >= 0 and grass.max() <= 1
    assert 0.02 < (grass[:, 0] == 0).mean() < 0.9 and grass[:, 0].std() > 0.1 and grass[grass[:, 0] > 0, 1].std() > 0.05
    r = Region.load(region_id)
    points, kinds, lows = _drawn_over_the_ground(d, r)
    terrain = trimesh.load(d / "terrain.glb", force="mesh", process=False)
    located = _located(terrain, r, points[:, 0], points[:, 1], off=True)
    reads = _interpolated(terrain, located, grass, len(points))[:, 0]
    ground = _interpolated(terrain, located, terrain.vertices[:, 1], len(points))[:, 0]
    walls = ~np.isnan(lows)
    on = ~np.isnan(reads)  # past the region's terrain (a seam's or the world's edge): its neighbour's to judge
    on[walls] &= lows[walls] < ground[walls] + 0.05  # a wall's foot: its triangles that reach the ground
    assert on.sum() > 10000 and {k.split(":")[0] for k in kinds[on]} >= {"roads.glb", "buildings.glb"}
    assert on[walls].sum() > 1000
    green = on & (reads > 0)
    where = [(k, round(float(e), 2), round(float(n), 2)) for k, (e, n) in zip(kinds[green], points[green])]
    assert not where, (int(green.sum()), Counter(k for k, _, _ in where).most_common(), where[:5])


def _one_sided_triangles(d, r):
    """What only the region drawing it knows of, over the ground, as (k, 3, 2) BNG triangles seen from above: its
    front steps (M_paving in buildings.glb and its building landmarks), its households' drives (M_drive in roads.glb,
    #157) and its parked cars (cars.json, two triangles each)."""
    tris = [np.zeros((0, 3, 2))]
    roads = {f"landmark_{lm['id']}.glb" for lm in r.landmarks if lm["osm"].startswith("highway=")}
    for f, material in [(d / "buildings.glb", "M_paving"), (d / "roads.glb", "M_drive"),
                        *((x, "M_paving") for x in sorted(set(d.glob("landmark_*.glb")) - {d / x for x in roads}))]:
        for m in trimesh.load(f, force="scene", process=False).dump():
            if getattr(m.visual, "material", None) is not None and m.visual.material.name == material:
                t, flat = _triangles_bng(m, r)
                tris.append(t[flat])
    tris += [np.array([c[[0, 1, 2]], c[[0, 2, 3]]]) for c in _car_corners(d, r)]
    return np.concatenate(tris)


def _one_sided(d, r):
    t = _one_sided_triangles(d, r)
    return shapely.union_all(shapely.polygons(np.concatenate([t, t[:, :1]], axis=1))) if len(t) else shapely.Polygon()


def _car_corners(d, r, share=0.5):
    """Each parked car's footprint (cars.json, as the manifest gives its body), BNG: (4, 2) corners, `share` of its
    length and width from its centre (0.5: the car's own)."""
    if not (d / "cars.json").exists():
        return []
    bodies = json.loads((d / "manifest.json").read_text())["cars"]["bodies"]
    rows = json.loads((d / "cars.json").read_text())
    out = []
    for row in rows["cars"]:
        car = dict(zip(rows["fields"], row))
        body = bodies[car["body"]]
        bearing = np.radians(car["yaw_deg"] + 90.0)  # Unreal's yaw: 0 east, 90 south
        along = np.array([np.sin(bearing), np.cos(bearing)]) * body["length_m"] * share
        across = np.array([np.cos(bearing), -np.sin(bearing)]) * body["width_m"] * share
        centre = np.array([r.origin_e + car["x_cm"] / 100, r.origin_n - car["y_cm"] / 100])
        out.append(np.array([centre + along + across, centre + along - across, centre - along - across,
                             centre - along + across]))
    return out


def _built_seams():
    """(region a, region b, their shared edge) for every two built regions of the world that meet."""
    built = {rid for rid in world.load_definition()["regions"] if regions.built(rid)}
    rs = {rid: Region.load(rid) for rid in built}
    pairs = []
    for a in rs.values():
        for b in rs.values():
            if a.id < b.id:
                inter = shapely.box(a.min_e, a.min_n, a.max_e, a.max_n).intersection(
                    shapely.box(b.min_e, b.min_n, b.max_e, b.max_n))
                if inter.length > 10 and inter.area < 1e-6:
                    pairs.append((a, b, inter))
    if not pairs:
        pytest.skip("no two neighbouring regions built")
    return pairs


def test_seams_share_their_ground_colour_and_grass():
    """Every seam of the world: the two regions' terrain vertices on the line carry one colour (the raw OSM both
    read, the same noise) and one grass (#159: the covers', none by what either draws over the ground). A polygon one
    region's download lacks shows as a mismatch here. But a front step, a drive or a parked car is known only to the
    region that draws it (_one_sided): a seam vertex whose six triangles (ground.AROUND) it touches has none on that
    region's side alone (a step in the scattered density along a few metres of seam, which no ray reads on what is
    drawn). Only such a vertex is excused, and only where the bare side is the one that draws it."""
    checked, excused = 0, []
    pairs = _built_seams()
    bad = []
    for a, b, line in pairs:
        cols, grown = {}, {}
        for r in (a, b):
            prims = _glb_uvs_and_colours(regions.path(r.id) / "terrain.glb", grass=True)
            if prims[0][2] is None:
                pytest.skip(f"{r.id} built before the ground batch")
            assert prims[0][3] is not None, f"{r.id}: no grass (TEXCOORD_1): rebuild"
            v = trimesh.load(regions.path(r.id) / "terrain.glb", force="mesh", process=False).vertices
            e, n = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n
            on = shapely.contains_xy(line.buffer(1e-3), e, n)
            keys = [(round(x, 2), round(y, 2)) for x, y in zip(e[on], n[on])]
            cols[r.id] = dict(zip(keys, prims[0][2][on]))
            grown[r.id] = dict(zip(keys, prims[0][3][on]))
        common = set(cols[a.id]) & set(cols[b.id])
        checked += len(common)
        diff = [k for k in common if np.abs(cols[a.id][k].astype(int) - cols[b.id][k].astype(int)).max() > 1]
        if diff:
            bad.append((a.id, b.id, "colour", len(diff), len(common)))
        diff = [k for k in common if not np.array_equal(grown[a.id][k], grown[b.id][k])]
        if diff:
            own = {r.id: _one_sided(regions.path(r.id), r) for r in (a, b)}
            one = []
            for k in diff:
                bare = [r.id for r in (a, b) if grown[r.id][k][0] == 0]
                around = shapely.Polygon(np.array(k) + np.array(ground.AROUND) * a.mesh_spacing_m)
                if len(bare) == 1 and own[bare[0]].intersects(around):  # its own step or car, on its side alone
                    one.append(k)
            excused += [(a.id, b.id, k) for k in one]
            diff = sorted(set(diff) - set(one))
        if diff:
            bad.append((a.id, b.id, "grass", len(diff), len(common), sorted(diff)[:3]))
    assert checked > 0
    assert not bad, bad
    assert len(excused) < 0.01 * checked, excused


LEFTOVER_U = 0.1  # the most grass a neighbour's step or car may read over a region's ground (#159, rv159b finding 2)


def test_built_steps_and_cars_over_a_neighbours_ground_read_almost_no_grass():
    """#159 (rv159b finding 2): a building one region owns may stand across a seam, its front step (or a drive, a car)
    on the neighbour's ground. The neighbour knows the building but not the step, so its terrain there keeps a
    little grass: 3 steps over west-park's and ringles-cross's ground, read up to 0.084 (0.26 m^2, about 0.04 cards).
    Known until unreal's ray filter (#159, option b) drops points under anything drawn: here it may not grow."""
    worst, sided = [], {}
    for a, b, _ in _built_seams():
        for owner, ground_of in ((a, b), (b, a)):
            if owner.id not in sided:
                sided[owner.id] = _one_sided_triangles(regions.path(owner.id), owner)
            t = sided[owner.id]
            if not len(t):
                continue
            p = np.einsum("ij,kjl->kil", np.array(INSIDE), t).reshape(-1, 2)
            box = shapely.box(ground_of.min_e, ground_of.min_n, ground_of.max_e, ground_of.max_n)
            p = p[shapely.contains_xy(box.buffer(1e-3), p[:, 0], p[:, 1])]  # on the neighbour's ground
            if not len(p):
                continue
            d = regions.path(ground_of.id)
            terrain = trimesh.load(d / "terrain.glb", force="mesh", process=False)
            (_, _, _, grass), = _glb_uvs_and_colours(d / "terrain.glb", grass=True)
            u = _interpolated(terrain, _located(terrain, ground_of, p[:, 0], p[:, 1], off=True), grass, len(p))[:, 0]
            worst += [(owner.id, ground_of.id, round(float(x), 1), round(float(y), 1), round(float(v), 3))
                      for (x, y), v in zip(p, u) if v > 0]
    assert all(v <= LEFTOVER_U for *_, v in worst), sorted(worst, key=lambda w: -w[-1])[:5]
    assert len(worst) <= 40, (len(worst), worst[:5])


def test_the_world_edge_blends_into_the_surrounds_countryside():
    """Past the world's outer edge the surround's finest ring draws countryside without noise under EDGE_WL; a region
    blends into exactly that over EDGE_FADE_M, so they meet without a step. A seam (inside the world) is untouched."""
    world_area = shapely.union_all([shapely.box(900, 900, 1100, 1300), shapely.box(1100, 900, 1300, 1300)])
    g = ground.Ground([WOOD, MEADOW], (900, 900, 1100, 1300), world=world_area)
    plain = ground.Ground([WOOD, MEADOW], (900, 900, 1100, 1300))
    n = np.arange(1000.0, 1100.0, 2.0)
    edge_w = np.full(len(n), 900.0)  # the west edge: outer, through the wood
    assert np.array_equal(g.colours(edge_w, n), ground.countryside(edge_w, n, ground.EDGE_WL))
    inside = np.full(len(n), 900.0 + ground.EDGE_FADE_M + 2)
    assert np.array_equal(g.colours(inside, n), plain.colours(inside, n))
    seam = np.full(len(n), 1100.0)  # shared with the east region: not an edge
    assert np.array_equal(g.colours(seam, n), plain.colours(seam, n))
    assert ground.EDGE_WL == 2 * surround.RINGS[0].cell_m  # the finest ring's noise: what it can draw


def test_the_outer_rings_grass_is_drawn_larger_and_its_uvs_stay_in_the_contract():
    from vuckfield.terrain import Terrain
    rings = surround.RINGS
    assert rings[0].uv_scale == 1.0 and rings[-1].uv_scale > 1.0
    reach = sum(r.reach_m for r in rings[-1:]) + 3000  # the outer ring's corner from a world 3 km across
    assert reach * 1.414 / (textures.GRASS_TILE_M * rings[-1].uv_scale) < 8192


def test_read_areas_takes_multipolygon_buildings_and_land_cover(tmp_path):
    from vuckfield import osm
    from vuckfield.region import bng_to_lonlat
    pts = {i: bng_to_lonlat(547000 + x, 120000 + y) for i, (x, y) in enumerate(
        [(0, 0), (40, 0), (40, 40), (0, 40), (100, 0), (160, 0), (160, 60), (100, 60)], start=1)}
    nodes = "".join(f'<node id="{i}" lon="{lon}" lat="{lat}"/>' for i, (lon, lat) in pts.items())
    xml = (f'<osm>{nodes}'
           '<way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>'
           '<way id="11"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="5"/></way>'
           '<relation id="20"><member type="way" ref="10" role="outer"/><tag k="type" v="multipolygon"/>'
           '<tag k="building" v="yes"/></relation>'
           '<relation id="21"><member type="way" ref="11" role="outer"/><tag k="type" v="multipolygon"/>'
           '<tag k="natural" v="wood"/></relation>'
           '<relation id="22"><member type="way" ref="99" role="outer"/><tag k="type" v="multipolygon"/>'
           '<tag k="natural" v="wood"/></relation></osm>')
    (tmp_path / "map.osm").write_text(xml)
    got = osm.read_areas(tmp_path / "map.osm", ground.wanted)
    assert sorted(("building" in a.tags, a.tags.get("natural")) for a in got) == [(False, "wood"), (True, None)]
    assert [w.id for w in osm.read_ways(tmp_path / "map.osm") if w.id < 0] == [-20]  # read_ways: buildings only


# --- the tarmac's wear (#127) ----------------------------------------------------------------------------------------

def test_tarmac_wear_only_darkens_stays_grey_and_is_a_function_of_place():
    rng = np.random.default_rng(7)
    e, n = rng.uniform(546000, 549000, 20000), rng.uniform(119000, 122500, 20000)
    c = ground.tarmac_colours(e, n)
    assert c.dtype == np.uint8 and c.shape == (len(e), 4) and (c[:, 3] == 255).all()
    assert (c[:, 0] == c[:, 1]).all() and (c[:, 1] == c[:, 2]).all()  # grey: the photograph's own hue, darkened
    lo = 255 * (1 - 2 * textures.TARMAC_VARY)
    assert c[:, 0].min() >= np.floor(lo)
    assert np.percentile(c[:, 0], 95) - np.percentile(c[:, 0], 5) > 0.6 * (255 - lo)  # it uses its range
    assert abs(np.median(c[:, 0]) - 255 * (1 - textures.TARMAC_VARY)) < 255 * textures.TARMAC_VARY / 3  # its middle
    assert (ground.tarmac_colours(e[::-1], n[::-1]) == c[::-1]).all()  # place alone: a seam's two sides agree


def test_tarmac_wear_comes_in_patches_of_metres_and_of_a_streets_length():
    t = np.arange(0.0, 6000.0, 0.5)
    steps, near, far = [], [], []
    for a in (0.3, 1.1, 2.0):  # three long lines across the town
        v = ground.tarmac_colours(547000 + np.cos(a) * t, 120000 + np.sin(a) * t)[:, 0].astype(float)
        steps.append(np.median(np.abs(v[8:] - v[:-8])))  # 4 m apart
        d = v - v.mean()
        near.append((d[:-4] * d[4:]).mean() / d.var())  # alike 2 m apart
        far.append((d[:-60] * d[60:]).mean() / d.var())  # alike 30 m apart
    assert min(steps) >= 2  # it changes within a few metres...
    assert np.mean(near) < 0.94  # ...in patches of about 4 m (0.92; 0.95 with them at 6 m, 0.97 at 8 m)...
    assert np.mean(far) > 0.1  # ...and still alike 30 m on: patches a street long (about 0 without them)


def test_wear_colours_the_tarmac_by_its_bng_and_nothing_else():
    r = _square("w", 547000, 120000)
    local = np.array([[-37.0, 41.0, 0.1], [22.0, -63.0, 0.1], [58.0, 17.0, 0.2]])  # z-up, local to r
    tri = trimesh.Trimesh(local, [[0, 1, 2]], process=False)
    tarmac = meshes._finish(tri.copy(), "tarmac", uv_m=local[:, :2])
    paving = meshes._finish(tri.copy(), "paving", uv_m=local[:, :2])
    span = meshes._finish(tri.copy(), "tarmac", uv_m=local[:, :2])  # a bridge span's ribbon, after the paving
    ground.wear([tarmac, paving, span], r)
    want = ground.tarmac_colours(local[:, 0] + r.origin_e, local[:, 1] + r.origin_n)
    for m in (tarmac, span):
        assert (np.asarray(m.visual.vertex_attributes["color"]) == want).all()
    assert "color" not in paving.visual.vertex_attributes


def test_wear_colours_a_footway_in_patches_of_its_own():
    """#127 step 2: a footway's asphalt is worn as the tarmac is, by place alone, from its mean down to 1 - 2 x
    FOOTWAY_VARY, in patches of its own (another seed: a road's repair stops at its kerb); flags, paths and kerbs
    are not worn."""
    r = _square("w", 547000, 120000)
    local = np.array([[-37.0, 41.0, 0.1], [22.0, -63.0, 0.1], [58.0, 17.0, 0.2]])  # z-up, local to r
    tri = trimesh.Trimesh(local, [[0, 1, 2]], process=False)
    parts = {n: meshes._finish(tri.copy(), n, uv_m=local[:, :2]) for n in ("footway", "paving", "path", "tarmac")}
    parts["kerb"] = meshes._finish(tri.copy(), "kerb", uv_m=np.zeros((3, 2)))
    ground.wear(list(parts.values()), r)
    e, n = local[:, 0] + r.origin_e, local[:, 1] + r.origin_n
    assert (np.asarray(parts["footway"].visual.vertex_attributes["color"]) == ground.footway_colours(e, n)).all()
    assert (np.asarray(parts["tarmac"].visual.vertex_attributes["color"]) == ground.tarmac_colours(e, n)).all()
    for name in ("paving", "path", "kerb"):
        assert "color" not in parts[name].visual.vertex_attributes, name
    rng = np.random.default_rng(9)
    e, n = rng.uniform(546000, 549000, 20000), rng.uniform(119000, 122500, 20000)
    c = ground.footway_colours(e, n)
    assert c.dtype == np.uint8 and (c[:, 3] == 255).all() and (c[:, 0] == c[:, 1]).all() and (c[:, 1] == c[:, 2]).all()
    lo = 255 * (1 - 2 * textures.FOOTWAY_VARY)
    assert c[:, 0].min() >= np.floor(lo) and c[:, 0].max() == 255
    assert np.percentile(c[:, 0], 95) - np.percentile(c[:, 0], 5) > 0.6 * (255 - lo)
    assert abs(np.median(c[:, 0]) - 255 * (1 - textures.FOOTWAY_VARY)) < 255 * textures.FOOTWAY_VARY / 3
    road = ground.tarmac_colours(e, n)[:, 0].astype(float)
    assert abs(np.corrcoef(c[:, 0].astype(float), road)[0, 1]) < 0.3  # its own patches


@pytest.mark.parametrize("name", ["tarmac", "footway", "paving", "path", "drive"])
def test_the_tarmac_is_its_photograph_at_the_photographs_own_scale_flattened(name, tmp_path, monkeypatch):
    """The tarmac drawn from its set (as photos.KINDS has it, on a synthetic photograph): stripes 0.25 m apart across
    and 0.4 m apart up the photograph are as far apart on the road (the tile, its UVs and the set's size agree), a
    blotch wider than the flattening is gone and the stripes are not, and the mean is TARMAC_MEAN. And so are the
    paved surfaces (#127 step 2) and the drive's pavers (#172, rv172), each at its own mean; the kerb is drawn in the
    flags' company."""
    import dataclasses
    import hashlib

    from PIL import Image
    from scipy.ndimage import gaussian_filter
    kind = photos.KINDS[name]
    assert meshes._tile(name) == textures.FLAT[name] == kind.size_m[0] == kind.size_m[1]
    assert kind.flatten_m > 0 and kind.colour is not None
    h = w = 256
    tile = textures.FLAT[name]
    px_m = w / kind.size_m[0]
    n_across, n_up = round(tile / 0.25), round(tile / 0.4)  # whole stripes a tile: the photograph tiles
    y, x = np.mgrid[0:h, 0:w]
    stripes = (1 + 0.3 * np.sin(2 * np.pi * x * n_across / w)) * (1 + 0.2 * np.sin(2 * np.pi * y * n_up / h))
    blotch = 1 - 0.5 * np.exp(-((x - 128) ** 2 + (y - 128) ** 2) / (2 * (0.4 * px_m) ** 2))
    grey = 110 * stripes * blotch
    maps = {"color": np.stack([grey] * 3, -1), "normal": np.zeros((h, w, 3)) + [128, 128, 255],
            "roughness": np.full((h, w), 230.0), "ao": np.full((h, w), 255.0)}
    d = tmp_path / "test-asphalt"
    d.mkdir()
    pins = {}
    for role, arr in maps.items():
        Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB" if arr.ndim == 3 else "L").save(d / f"{role}.png")
        pins[role] = hashlib.sha256((d / f"{role}.png").read_bytes()).hexdigest()
    s = photos.PhotoSet("test-asphalt", "test", "asphalt", "", "CC0 1.0", "",
                        tuple((r, f"{r}.png", pins[r]) for r in photos.ROLES))
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    monkeypatch.setattr(photos, "SETS", {s.id: s})
    monkeypatch.setattr(photos, "KINDS", {name: dataclasses.replace(kind, set_id=s.id),
                                          "raw": dataclasses.replace(kind, set_id=s.id, flatten_m=0.0)})
    monkeypatch.delenv("VUCKFIELD_PHOTOS", raising=False)
    textures.clear_caches()
    try:
        assert textures.is_photo(name) and textures.source(name) == "test:asphalt"
        base, normal, orm = textures.maps(name)
        assert normal is not None and orm is not None
        a = np.asarray(base, np.float64) / 255
        raw = photos.wall_tile("raw", tile, tile, a.shape[1], a.shape[0])[0].mean(axis=2)  # the same, not flattened
        if name == "paving":  # the kerb keeps the flags' company
            assert textures.source("kerb") == "drawn" and textures.maps("kerb")[1] is not None
    finally:
        textures.clear_caches()
    luma = a.mean(axis=2)
    across = np.abs(np.fft.rfft(luma - luma.mean(), axis=1)).mean(axis=0)
    up = np.abs(np.fft.rfft(luma - luma.mean(), axis=0)).mean(axis=1)
    assert int(np.argmax(across[1:])) + 1 == n_across  # stripes per tile, across...
    assert int(np.argmax(up[1:])) + 1 == n_up          # ...and up
    raw_across = np.abs(np.fft.rfft(raw - raw.mean(), axis=1)).mean(axis=0)
    k = n_across
    assert across[k] / luma.mean() > 0.8 * raw_across[k] / raw.mean()  # the flattening keeps detail of 0.25 m
    per_m = a.shape[0] / tile
    wide = gaussian_filter(luma, 0.25 * per_m, mode="wrap")  # what is left wider than half a metre
    assert wide.std() / luma.mean() < 0.03  # the blotch (0.5 deep) is gone
    assert np.allclose(_lin(a.reshape(-1, 3) * 255).mean(axis=0), _lin(kind.colour), rtol=0.02)
    assert kind.colour == {"tarmac": photos.TARMAC_MEAN, "footway": photos.FOOTWAY_MEAN, "paving": photos.PAVING_MEAN,
                           "path": photos.PATH_MEAN, "drive": photos.DRIVE_MEAN}[name]


def test_the_procedural_tarmac_has_the_photographs_mean(monkeypatch):
    """Without the set (CI) the tarmac draws the same grey: its wear is relative to that mean."""
    monkeypatch.setenv("VUCKFIELD_PHOTOS", "0")
    textures.clear_caches()
    try:
        a = np.asarray(textures.image("tarmac"), np.float64)
        assert textures.source("tarmac") == "procedural"
    finally:
        textures.clear_caches()
    assert np.allclose(a.reshape(-1, 3).mean(axis=0), photos.TARMAC_MEAN, atol=1.0)


def test_built_tarmac_is_worn_and_its_seams_match():
    """Every region built since #127 (its manifest lists the tarmac's texture source) has every tarmac mesh of its
    roads.glb worn, and where two regions' carriageways meet on their seam, their vertices there carry one colour."""
    rs = {p.stem: Region.load(p.stem) for p in sorted(REGIONS_DIR.glob("*.json")) if regions.built(p.stem)}
    cols, worn = {}, 0
    for r in rs.values():
        if "tarmac" not in regions.manifest(r.id).get("textures", {}):
            continue  # built before #127
        scene = trimesh.load(regions.path(r.id) / "roads.glb", force="scene", process=False)
        tarmac = [g for g in scene.geometry.values() if g.visual.material.name == "M_tarmac"]
        got = [g.visual.vertex_attributes.get("color") for g in tarmac]
        assert tarmac and all(c is not None and len(c) == len(g.vertices) for c, g in zip(got, tarmac)), r.id
        v = np.vstack([g.vertices for g in tarmac])
        c = np.vstack(got)
        assert c[:, 0].std() > 3, r.id  # it varies
        worn += 1
        cols[r.id] = (v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n, c[:, 0].astype(int))
    if not worn:
        pytest.skip("no region built with the tarmac's wear")
    seams, checked, bad = 0, 0, []
    for a in rs.values():
        for b in rs.values():
            if a.id < b.id and a.id in cols and b.id in cols:
                line = shapely.box(a.min_e, a.min_n, a.max_e, a.max_n).intersection(
                    shapely.box(b.min_e, b.min_n, b.max_e, b.max_n))
                if line.length < 10 or line.area > 1e-6:
                    continue
                seams += 1
                x0, y0, x1, y1 = line.bounds
                on = {}
                for rid in (a.id, b.id):
                    e, n, k = cols[rid]
                    m = (e > x0 - 1e-3) & (e < x1 + 1e-3) & (n > y0 - 1e-3) & (n < y1 + 1e-3)
                    on[rid] = {(round(x, 2), round(y, 2)): q for x, y, q in zip(e[m], n[m], k[m])}
                keys = set(on[a.id]) & set(on[b.id])
                checked += len(keys)
                bad += [(a.id, b.id, k) for k in keys if abs(on[a.id][k] - on[b.id][k]) > 1]
    assert not bad, bad[:10]
    assert checked > 0 or not seams
