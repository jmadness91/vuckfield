import json
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString

from vuckfield import textures, water, world
from vuckfield.meshes import TerrainSurface
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


def region():
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=200, max_n=100, origin_e=100, origin_n=50,
                  mesh_spacing_m=2.0)


class Valley:
    """Banks at 20 m. A river channel 6 m wide along n = 50 with a flat floor (the LIDAR water surface):
    18 m upstream (east, e > 100), 15 m downstream of a weir at e = 100, with one 3 m-deep noise hole
    at e = 150. A pond (e 20..40, n 75..90) whose floor is 12 m."""

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        z = np.full(e.shape, 20.0)
        channel = np.abs(n - 50) < 3
        z = np.where(channel, np.where(e > 100, 18.0, 15.0), z)
        z = np.where(channel & (np.abs(e - 150) < 1.0), 15.0, z)  # the noise hole
        pond = (e > 20) & (e < 40) & (n > 75) & (n < 90)
        z = np.where(pond, 12.0, z)
        return z if z.ndim else float(z)


RIVER = Way(1, {"waterway": "river"}, [(200.0, 50.0), (0.0, 50.0)])  # flows west
POND = Way(2, {"natural": "water"}, [(20.0, 75.0), (40.0, 75.0), (40.0, 90.0), (20.0, 90.0), (20.0, 75.0)])


def built():
    r, surf = region(), Valley()
    pieces, profiles, flats = water.build(r, [RIVER, POND], surf)
    return r, surf, pieces, profiles, flats, water.water_mesh(r, pieces, profiles, flats, surf)


def test_non_increasing_fit_is_monotone_and_least_squares():
    y = np.array([5.0, 6.0, 4.0, 4.0, 1.0, 2.0])
    f = water._non_increasing(y)
    assert (np.diff(f) <= 1e-12).all()
    assert f.tolist() == pytest.approx([5.5, 5.5, 4.0, 4.0, 1.5, 1.5])


def test_river_level_follows_the_channel_with_a_step_at_the_weir():
    _, _, _, (p,), _, _ = built()
    z = p.at(np.array([180.0, 120.0, 150.0, 60.0, 10.0]), np.full(5, 50.0))
    assert z[0] == pytest.approx(18.0, abs=0.05) and z[1] == pytest.approx(18.0, abs=0.05)
    assert z[2] == pytest.approx(18.0, abs=0.05)  # one deep reading does not drag the river down
    assert z[3] == pytest.approx(15.0, abs=0.05) and z[4] == pytest.approx(15.0, abs=0.05)


def test_line_drawn_against_the_flow_is_reversed():
    upstream_drawn = Way(3, {"waterway": "river"}, [(0.0, 50.0), (200.0, 50.0)])
    p = water.Profile(upstream_drawn.line(), 3.0, Valley())
    assert p.line.coords[0][0] == pytest.approx(200.0)
    assert p.at(np.array([180.0]), np.array([50.0]))[0] == pytest.approx(18.0, abs=0.05)


def test_pond_is_flat_at_its_floor():
    *_, flats, _ = built()
    ((poly, level),) = flats
    assert level == pytest.approx(12.0)


def test_mesh_sits_just_above_the_water_level_faces_up_and_stays_in_the_outline():
    r, surf, pieces, profiles, flats, m = built()
    v = m.vertices  # glTF y-up: x east, y up, z south (local)
    e, n = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n
    expect = water.level(e, n, profiles, flats, surf) + water.LIFT_M
    assert v[:, 1] == pytest.approx(expect)
    up = m.face_normals[:, 1]
    assert (up > 0).all()  # all face up
    sloped_e = m.triangles_center[up < 0.99][:, 0] + r.origin_e
    assert len(sloped_e) and (np.abs(sloped_e - 100) < 4).all()  # only the weir's step slopes
    outline = shapely.unary_union(pieces).buffer(1e-6)
    assert shapely.contains_xy(outline, e, n).all()
    river = (np.abs(n - 50) < 2.9) & (e > 102)
    assert v[river, 1] == pytest.approx(18.0 + water.LIFT_M, abs=0.06)


def test_water_uvs_in_the_glb_run_east_and_south_from_the_worlds_origin(tmp_path, monkeypatch):
    """#156 (D156.4): M_Water samples its ripples at the world level's X and Y (east, south) over its tile and reads
    no UVs; the glb's are in the same phase for every other renderer: metres east and south of world.json's origin,
    over textures.WATER_TILE_M, as stored (trimesh's export stores 1 - v: the review found v running north). That
    origin and the regions' are off the 4 m grid (as the real world's north is: 120750 is 4 x 30187.5), so UVs in
    BNG's phase or a region's fail; compact_uv (the export) moves them by whole repeats only, and does move them."""
    from vuckfield import build
    (tmp_path / "world.json").write_text(json.dumps({"origin_bng": {"e": 1.3, "n": 2.9}, "regions": []}))
    monkeypatch.setattr(world, "WORLD_FILE", tmp_path / "world.json")
    tile = textures.WATER_TILE_M
    for origin in ((100.0, 50.0), (101.7, 49.1)):
        r = Region(id="t", name="t", min_e=0, min_n=0, max_e=200, max_n=100, origin_e=origin[0], origin_n=origin[1],
                   mesh_spacing_m=2.0)
        surf = Valley()
        pieces, profiles, flats = water.build(r, [RIVER, POND], surf)
        build._export([water.water_mesh(r, pieces, profiles, flats, surf)], tmp_path / "water.glb", "Water")
        pos, uv = _glb_positions_and_uvs(tmp_path / "water.glb")
        e, n = pos[:, 0] + r.origin_e, -pos[:, 2] + r.origin_n
        off = (uv - np.column_stack([e - 1.3, 2.9 - n]) / tile + 0.5) % 1.0 - 0.5  # whole repeats aside
        assert len(uv) > 100 and np.abs(off).max() < 1e-4
        assert np.abs(uv).max() < 0.6 * 200 / tile  # compacted: 200 m of river is 50 repeats


def _glb_positions_and_uvs(path):
    """POSITION and TEXCOORD_0 of a glb's primitives, as stored."""
    import struct
    data = path.read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc, blob = json.loads(data[20:20 + jl]), data[20 + jl + 8:]

    def acc(i, width):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        assert a["componentType"] == 5126 and v.get("byteStride", 4 * width) == 4 * width
        return np.frombuffer(blob, np.float32, a["count"] * width,
                             v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width).astype(float)
    prims = [p for m in doc["meshes"] for p in m["primitives"]]
    return (np.vstack([acc(p["attributes"]["POSITION"], 3) for p in prims]),
            np.vstack([acc(p["attributes"]["TEXCOORD_0"], 2) for p in prims]))


def test_waterway_widths_come_from_tags_or_kind():
    assert water.width(Way(4, {"waterway": "stream", "width": "3.5"}, [])) == 3.5
    assert water.width(Way(5, {"waterway": "stream"}, [])) == water.WIDTH_M["stream"]
    assert water.width(Way(6, {"highway": "residential"}, [])) is None


@regions.needs("town-centre", "nursery-lane")
def test_town_centre_has_the_river_and_nursery_lane_none():
    tc = json.loads((ROOT / "build" / "regions" / "town-centre" / "manifest.json").read_text())
    nl = json.loads((ROOT / "build" / "regions" / "nursery-lane" / "manifest.json").read_text())
    w = tc["files"]["water"]
    assert w["untextured"] and not w["collision"] and 13 < w["bounds_local_m"]["z"][0] < 17
    assert w["flow"] == {"attribute": "COLOR_0", "speed_scale_mps": water.SPEED_SCALE_MPS,  # #156: for M_Water
                         "normal_tile_m": textures.WATER_TILE_M}
    assert "water" not in nl["files"]


def test_a_river_level_is_fitted_on_the_lidar_past_the_edge_not_the_clamped_surface():
    """West-park's River Uck ran 2 km past the region; the drawn surface repeated its edge out there and the
    never-rising fit floated the river 1.5 m above its bed. With GroundBeyond the profile stops at the DTM's
    reach and reads the DTM, so the level at the edge is the channel's."""
    from shapely.geometry import LineString as L
    from vuckfield.meshes import GroundBeyond
    from vuckfield.osm import Way as W
    from vuckfield.region import Region as R
    region = R(id="r", name="r", min_e=0, min_n=0, max_e=100, max_n=100, origin_e=50, origin_n=50, mesh_spacing_m=2.0)

    class Channel:  # the bed falls 1 cm per metre eastward: 15 m at E 0, 14 m at E 100, on to 11 m at E 400
        def sample(self, e, n):
            return 15.0 - 0.01 * np.asarray(e, dtype=float) + 0 * np.asarray(n, dtype=float)

    class Clamped(Channel):
        def sample(self, e, n):
            return super().sample(np.clip(np.asarray(e, dtype=float), 0.0, 100.0), n)

    river = W(9, {"waterway": "river"}, [(-300.0, 50.0), (400.0, 50.0)])
    _, (p,), _ = water.build(region, [river], Clamped(), GroundBeyond(region, Clamped(), Channel()))
    assert p.line.bounds[0] >= -60.0 - 1e-6 and p.line.bounds[2] <= 160.0 + 1e-6
    assert float(p.at([100.0], [50.0])[0]) == pytest.approx(14.0, abs=0.1)


class Dip:
    """A stream along n = 50 flowing west on a 2 m bed at 18 m between banks at 19 m, except for e 60..80, where
    the drawn ground dips to 17 m across the whole valley: the 2 m grid does not resolve a narrow channel, so the
    ground along it undulates and the never-rising level runs over the dips (#44)."""

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        z = np.where(np.abs(n - 50) < 1.5, 18.0, 19.0)
        z = np.where((e > 60) & (e < 80), 17.0, z)
        return z if z.ndim else float(z)


def test_water_is_held_down_to_its_banks_where_the_level_runs_over_a_dip():
    """#44: no water stands more than LIFT_M + BANK_TOL_M above the drawn ground at its outline, along every
    edge; away from the dip (BANK_REACH_M and more) the level is untouched."""
    r = region()
    surf = TerrainSurface(r, Dip())  # the drawn TIN: water and ground are planar in each terrain triangle
    stream = Way(7, {"waterway": "stream"}, [(200.0, 50.0), (0.0, 50.0)])
    pieces, profiles, flats = water.build(r, [stream], surf)
    m = water.water_mesh(r, pieces, profiles, flats, surf)
    v = m.vertices
    e, n, z = v[:, 0] + r.origin_e, -v[:, 2] + r.origin_n, v[:, 1]
    level = water.level(e, n, profiles, flats, surf)
    dip = (e > 60) & (e < 80)
    assert (level[dip] > 17.5).all()  # the fit runs over the dip, as on the real streams
    bound = water.LIFT_M + water.BANK_TOL_M + 1e-9
    cut = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).exterior.buffer(1e-6)  # the region's edge is no bank
    outline = shapely.difference(shapely.unary_union(pieces).boundary, cut)
    on = shapely.distance(outline, shapely.points(e, n)) < 1e-6
    assert (z[on] - surf.sample(e[on], n[on]) <= bound).all()
    a, b = m.edges[:, 0], m.edges[:, 1]  # and between them: water and ground are both planar in a terrain triangle
    me, mn, mz = (e[a] + e[b]) / 2, (n[a] + n[b]) / 2, (z[a] + z[b]) / 2
    rim = on[a] & on[b] & (shapely.distance(outline, shapely.points(me, mn)) < 1e-6)
    assert rim.sum() > 100 and (mz[rim] - surf.sample(me[rim], mn[rim]) <= bound).all()
    far = (np.abs(e - 70) > 10 + water.BANK_REACH_M) & (e > 2) & (e < 198)
    assert z[far] == pytest.approx(level[far] + water.LIFT_M)


def test_banks_are_the_outline_vertices_and_its_lattice_crossings():
    """Every outline vertex of the conformed water mesh is a bank point (so it is held to its own ground), and a
    stretch cut on the reach box is not a bank."""
    r = region()
    surf = TerrainSurface(r, Dip())  # the drawn TIN: water and ground are planar in each terrain triangle
    stream = Way(7, {"waterway": "stream"}, [(230.0, 50.3), (-30.0, 51.1)])
    pieces, profiles, flats = water.build(r, [stream], surf)
    bank = water.banks(r, [stream], surf)
    m = water.water_mesh(r, pieces, profiles, flats, surf, bank)
    e, n = m.vertices[:, 0] + r.origin_e, -m.vertices[:, 2] + r.origin_n
    inside = (e > r.min_e + 1e-6) & (e < r.max_e - 1e-6)
    on = (shapely.distance(shapely.unary_union(pieces).boundary, shapely.points(e, n)) < 1e-6) & inside
    from scipy.spatial import cKDTree
    d, _ = cKDTree(bank[:, :2]).query(np.column_stack([e[on], n[on]]))
    assert on.sum() > 100 and d.max() < 1e-6
    assert bank[:, 0].min() >= r.min_e - water.BANK_REACH_M - 1e-6 and bank[:, 0].max() <= r.max_e + water.BANK_REACH_M + 1e-6
    across = np.abs(bank[:, 0] - (r.max_e + water.BANK_REACH_M)) < 1e-6
    assert across.sum() == 2  # where the two banks meet the reach box, not the water between them


WORLD = json.loads((ROOT / "world.json").read_text())["regions"]


@pytest.mark.parametrize("region_id", WORLD)
def test_no_water_stands_above_its_bank(region_id):
    """#44: water outline vertices stood up to 2.13 m above the drawn ground (harlands; 13 % of the outline over
    0.3 m in harlands and hempstead), the never-rising level running over dips the 2 m grid makes along narrow
    streams. Now no point of the outline (the edge of the water's triangles, less the region's own edge and the
    pinholes and millimetre cracks of the cut) stands more than 0.3 m above the ground terrain.glb draws there."""
    import trimesh
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    if "water" not in m["files"]:
        return
    r = Region.load(region_id)
    o = m["coordinates"]["origin_bng"]
    w = trimesh.load(regions.path(region_id) / m["files"]["water"]["file"], force="mesh")
    e, n, z = w.vertices[:, 0] + o["e"], -w.vertices[:, 2] + o["n"], w.vertices[:, 1]
    t = trimesh.load(regions.path(region_id) / m["files"]["terrain"]["file"], force="mesh").vertices
    te, tn = t[:, 0] + o["e"], -t[:, 2] + o["n"]
    s = r.mesh_spacing_m
    ground = TerrainSurface.__new__(TerrainSurface)  # its grid, read back from the drawn mesh
    ground.es, ground.ns, ground.spacing = np.arange(r.min_e, r.max_e + s / 2, s), np.arange(r.min_n, r.max_n + s / 2, s), s
    ground.Z = np.full((len(ground.ns), len(ground.es)), np.nan)
    j, i = np.round((te - r.min_e) / s), np.round((tn - r.min_n) / s)
    grid = (np.abs(te - (r.min_e + j * s)) < 1e-3) & (np.abs(tn - (r.min_n + i * s)) < 1e-3) & \
           (j >= 0) & (j < len(ground.es)) & (i >= 0) & (i < len(ground.ns))
    ground.Z[i[grid].astype(int), j[grid].astype(int)] = t[grid, 1]  # skirts share no grid point inside
    assert not np.isnan(ground.Z).any()
    tri = np.stack([e[w.faces], n[w.faces]], axis=2)
    water_area = shapely.union_all(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))
    water_area = water_area.buffer(0.01, join_style="mitre").buffer(-0.01, join_style="mitre")  # mm cracks
    rings = [g for p in getattr(water_area, "geoms", [water_area]) for g in [p.exterior, *p.interiors]
             if shapely.Polygon(g).area > 0.05]  # the pinholes where sliver_free dropped a triangle are not banks
    cut = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).exterior.buffer(1e-3)
    outline = shapely.difference(shapely.MultiLineString(rings), cut)
    on = shapely.distance(outline, shapely.points(e, n)) < 2e-3
    above = z[on] - ground.sample(e[on], n[on])
    worst = np.argmax(above)
    assert above[worst] <= 0.3, (f"{(above > 0.3).sum()} water outline vertices stand over 0.3 m above the ground, "
                                 f"{above[worst]:.2f} m at {e[on][worst]:.1f}, {n[on][worst]:.1f}")


def test_water_is_lit_as_level():
    """Normals check (#78's family): every vertex normal of the water mesh points straight up (glTF +y). Averaged
    from its faces, a fold where an edge is held down to its bank turned normals against their faces (43 in the
    world, up to 6.2 m^2; 16 more than 120 deg off)."""
    *_, m = built()
    assert len(m.vertices) > 100
    assert np.allclose(m.vertex_normals, [0.0, 1.0, 0.0])
    up = m.face_normals[:, 1] >= 0  # and every face still faces up
    assert up.all()


class Slope:
    """A channel 6 m wide along n = 50 whose floor falls 1 m per km westward (20 m at e = 200) between banks at 25 m,
    and a pond (e 20..40, n 75..90) whose floor is 12 m."""

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        z = np.where(np.abs(n - 50) < 3, 20.0 - 0.001 * (200.0 - e), 25.0)
        z = np.where((e > 20) & (e < 40) & (n > 75) & (n < 90), 12.0, z)
        return z if z.ndim else float(z)


def test_water_flows_down_its_line_at_its_kinds_speed():
    """#156: every vertex of the river carries its flow in COLOR_0: west (downstream along its line, here drawn that
    way), at a river's speed; the pond beside it, within SEARCH_M of the river, stands still."""
    r, surf = region(), Slope()
    pieces, profiles, flats = water.build(r, [RIVER, POND], surf)
    (p,) = profiles
    v = water.SPEED_MPS["river"]
    assert v == 0.4 and p.speed == v
    m = water.water_mesh(r, pieces, profiles, flats, surf)
    colour = m.visual.vertex_attributes["color"]
    assert colour.shape == (len(m.vertices), 4) and colour.dtype == np.uint8
    e, n = m.vertices[:, 0] + r.origin_e, -m.vertices[:, 2] + r.origin_n
    river = np.abs(n - 50) < 3.01
    pond = (e >= 20) & (e <= 40) & (n >= 75) & (n <= 90)
    assert river.sum() > 100 and pond.sum() > 50 and (river | pond).all()
    f = water.flow(e, n, profiles, flats)
    assert f[river] == pytest.approx(np.tile([-1.0, 0.0, v], (river.sum(), 1)))
    assert (colour[river] == [0, 128, 102, 255]).all()  # 0.4 m/s of SPEED_SCALE_MPS 1: 102 / 255
    near = pond & (np.abs(n - 50) < water.SEARCH_M)  # the river's nearest-waterway rule reaches it; the pond wins
    assert near.sum() > 10 and (f[pond] == 0).all() and (colour[pond] == [128, 128, 0, 255]).all()


def test_a_line_drawn_against_the_flow_flows_downhill_at_its_kinds_speed():
    """A stream OSM draws uphill (east, against the channel's fall) flows west, as its level falls; a stream runs at
    a stream's speed, a kind with none of its own at DEFAULT_SPEED_MPS."""
    stream = Way(8, {"waterway": "stream"}, [(0.0, 50.0), (200.0, 50.0)])
    assert water.SPEED_MPS == {"river": 0.4, "canal": 0.1, "stream": 0.3, "ditch": 0.15, "drain": 0.15}  # D156.2
    assert water.speed(stream) == water.SPEED_MPS["stream"]
    assert water.speed(Way(9, {"waterway": "drain"}, [])) == 0.15
    assert water.speed(Way(9, {"waterway": "weir"}, [])) == water.DEFAULT_SPEED_MPS == 0.2
    r, surf = region(), Valley()  # 18 m east of the weir at e = 100, 15 m west of it
    pieces, (p,), flats = water.build(r, [stream], surf)
    assert p.speed == 0.3
    e, n = np.array([20.0, 100.0, 180.0]), np.full(3, 50.0)
    assert water.flow(e, n, [p], flats) == pytest.approx(np.tile([-1.0, 0.0, 0.3], (3, 1)))
    still = water.flow(np.array([100.0]), np.array([50.0 + water.SEARCH_M + 1]), [p], flats)
    assert (still == 0).all()  # past SEARCH_M no waterway sets its level or its flow


def test_each_point_flows_with_the_waterway_nearest_it():
    """Where a stream (south along e = 150, on level ground) joins the river (west along n = 50), each point flows
    as the nearer of the two: the one that sets its level."""
    stream = Way(10, {"waterway": "stream"}, [(150.0, 100.0), (150.0, 56.0)])
    r = region()
    _, profiles, flats = water.build(r, [RIVER, stream], Valley())
    assert [p.speed for p in profiles] == [0.4, 0.3]
    e, n = np.array([60.0, 150.0, 140.0, 120.0, 144.0]), np.array([50.0, 85.0, 70.0, 56.0, 56.0])
    assert water.flow(e, n, profiles, flats) == pytest.approx(  # the last: 6 m from both, so the first (the river)
        np.array([[-1.0, 0.0, 0.4], [0.0, -1.0, 0.3], [0.0, -1.0, 0.3], [-1.0, 0.0, 0.4], [-1.0, 0.0, 0.4]]))


class Flat:
    def sample(self, e, n):
        return np.zeros(np.shape(e)) if np.ndim(e) else 0.0


def test_flow_runs_along_the_lines_chord_so_a_kink_does_not_crease_it():
    """A line east 10 m, then north 10 m: at its corner the flow runs between the two (the chord CHORD_M either
    side), and on each leg past CHORD_M along that leg; at the ends, the chord is cut to the line."""
    p = water.Profile(LineString([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]), 1.0, Flat())
    d = p.direction(np.array([0.0, 2.0, 10.0, 12.0, 15.0, 20.0]))
    h = 0.5 ** 0.5
    # c = 12: from (8, 0) to (10, 6)
    assert d == pytest.approx(np.array([[1, 0], [1, 0], [h, h], [2 / 40 ** 0.5, 6 / 40 ** 0.5], [0, 1], [0, 1]]),
                              abs=1e-9)
    assert water.CHORD_M == 4.0


@pytest.mark.parametrize("region_id", WORLD)
def test_every_water_vertex_carries_a_flow_m_water_can_read(region_id):
    """#156 on the built glbs: every vertex of water.glb has COLOR_0 with alpha 1. Moving water (blue over 0) runs at
    one of the kinds' speeds, its red and green a unit direction (to 8 bits' rounding); still water is (0.5, 0.5).
    And the flow is not turned upstream: over the faces whose vertices all move, the area-weighted mean of the water's
    gradient along the flow is negative (-0.003 to -0.03 in the town; reversed, all 8 regions fail). A flow turned
    90 degrees can still pass here (west-park reads -0.014 across its flow): the unit tests pin the direction."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    got = regions.water_vertices(region_id)
    if got is None:
        return
    e, n, z, c, f = got
    assert (c[:, 3] == 255).all()
    moving = c[:, 2] > 0
    speeds = {round(255 * s / water.SPEED_SCALE_MPS) for s in [*water.SPEED_MPS.values(), water.DEFAULT_SPEED_MPS]}
    assert moving.any() and set(np.unique(c[moving, 2]).tolist()) <= speeds
    d = np.column_stack([c[:, 0] / 255 * 2 - 1, -(c[:, 1] / 255 * 2 - 1)])  # east, north
    assert np.abs(np.linalg.norm(d[moving], axis=1) - 1).max() < 0.01
    assert (c[~moving, :2] == 128).all()
    p = np.stack([e[f], n[f], z[f]], axis=2)
    normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    ok = moving[f].all(axis=1) & (np.abs(normal[:, 2]) > 1e-9)
    grad = -normal[ok, :2] / normal[ok, 2:3]
    along = d[f[ok]].mean(axis=1)
    along /= np.linalg.norm(along, axis=1)[:, None]
    assert np.average((grad * along).sum(axis=1), weights=np.abs(normal[ok, 2])) < 0


@regions.needs("town-centre", "west-park")
def test_the_river_uck_flows_west_through_the_town():
    """#156: the Uck runs west through town-centre and west-park, towards Isfield: every vertex at a river's speed
    flows west (100 % of them; hempstead's, where the Uck comes south from Buxted, 76 %)."""
    for rid in ("town-centre", "west-park"):
        e, n, z, c, _ = regions.water_vertices(rid)
        river = c[:, 2] == round(255 * water.SPEED_MPS["river"] / water.SPEED_SCALE_MPS)
        assert river.sum() > 10000 and (c[river, 0] < 128).all(), rid


def test_flow_colours_are_direction_east_south_and_speed_over_its_maximum():
    """COLOR_0's encoding, which M_Water decodes (#156): red 0.5 + 0.5 east, green 0.5 + 0.5 south (Unreal's +X,
    +Y), blue speed / SPEED_SCALE_MPS (held to 1), alpha 1; still water (0.5, 0.5, 0)."""
    assert water.SPEED_SCALE_MPS == 1.0
    f = np.array([[1.0, 0.0, 0.5], [0.0, 1.0, 1.0], [0.0, -1.0, 2.0], [0.28, 0.96, 0.25], [0.0, 0.0, 0.0]])
    assert water.flow_colours(f).tolist() == [[255, 128, 128, 255], [128, 0, 255, 255], [128, 255, 255, 255],
                                              [163, 5, 64, 255], [128, 128, 0, 255]]
