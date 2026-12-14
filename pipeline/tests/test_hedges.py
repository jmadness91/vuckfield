"""Hedges and shrubs (#158, hedges.py): where the 2020 survey's low vegetation is drawn, and how a seam's two regions
draw a hedge across it."""

import numpy as np
import pytest
import rasterio
import shapely
import trimesh
from rasterio.transform import from_origin

import regions  # tests/regions.py: real-data tests need locally built regions (D17)
from vuckfield import hedges, region as region_mod, sources, world
from vuckfield.osm import Way
from vuckfield.region import Region

R = hedges.RES_M


def _region(rid="a", e0=0.0, n0=0.0, e1=100.0, n1=100.0):
    return Region(id=rid, name=rid, min_e=e0, min_n=n0, max_e=e1, max_n=n1, origin_e=(e0 + e1) / 2,
                  origin_n=(n0 + n1) / 2, mesh_spacing_m=2.0)


def _world(e0, n0, e1, n1) -> hedges.Window:
    return hedges.Window(e0, n1, np.zeros((int(round((n1 - n0) / R)), int(round((e1 - e0) / R)))))


def _paint(win: hedges.Window, geom, h):
    """Cells whose centre lies in `geom` get vegetation `h` metres tall (a function of (e, n), or a number)."""
    cells = win.burn(geom)
    rows, cols = np.nonzero(cells)
    e, n = win.west + (cols + 0.5) * R, win.north - (rows + 0.5) * R
    win.veg[rows, cols] = h(e, n) if callable(h) else h


def _cut(win: hedges.Window, region: Region) -> hedges.Window:
    """The region's window (its box + WINDOW_M) out of a larger one on the same cells."""
    m = hedges.WINDOW_M
    c0, r0 = int(round((region.min_e - m - win.west) / R)), int(round((win.north - region.max_n - m) / R))
    cols, rows = int(round((region.max_e - region.min_e + 2 * m) / R)), int(round((region.max_n - region.min_n + 2 * m) / R))
    assert c0 >= 0 and r0 >= 0 and r0 + rows <= win.veg.shape[0] and c0 + cols <= win.veg.shape[1]
    return hedges.Window(region.min_e - m, region.max_n + m, win.veg[r0:r0 + rows, c0:c0 + cols].copy())


def _pieces(win, region, lines=(), buildings=(), roads=(), clear=None):
    low, veg = hedges.low_cells(win, list(lines))
    return hedges.pieces(win, low, hedges.keep_out(region, list(roads), list(buildings), clear)), low, veg


class _Slope:
    """A drawn ground that is a plane: z = 10 + 0.02 e + 0.01 n."""

    def sample(self, e, n):
        return 10.0 + 0.02 * np.asarray(e, float) + 0.01 * np.asarray(n, float)


def _bng(mesh: trimesh.Trimesh, region: Region) -> np.ndarray:
    v = np.asarray(mesh.vertices)  # glTF: x east, y up, z south
    return np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]])


def _upright(tri_xy: np.ndarray) -> np.ndarray:
    """Which triangles ((n, 3, 2) plan coordinates) are walls: each has a vertex straight over another (a skirt quad's
    halves). A top's facet can be steep (n_z 0.46 where it rises 0.26 m in 0.16 m), so not its normal."""
    d = [np.linalg.norm(tri_xy[:, i] - tri_xy[:, j], axis=1) < 1e-6 for i, j in ((0, 1), (1, 2), (2, 0))]
    return d[0] | d[1] | d[2]


def _walls(mesh: trimesh.Trimesh) -> np.ndarray:
    """The faces of a hedge mesh that are walls."""
    return _upright(np.asarray(mesh.vertices)[np.asarray(mesh.faces)][:, :, [0, 2]])


# --- where ---------------------------------------------------------------------------------------------------------

def test_low_vegetation_is_drawn_but_not_a_crowns_edge_nor_what_lies_outside_the_band():
    region = _region()
    win = _world(-20, -20, 120, 120)
    hedge = shapely.box(10, 10, 30, 11.5)          # 20 m x 1.5 m, 1.8 m tall: a hedge
    _paint(win, hedge, 1.8)
    _paint(win, shapely.Point(60, 60).buffer(4.5), 2.0)  # a crown's edge, 1.5 m round...
    _paint(win, shapely.Point(60, 60).buffer(3.0), 8.0)  # ...its tree
    _paint(win, shapely.box(10, 30, 30, 31.5), 0.6)  # too low (no OSM hedge here)
    _paint(win, shapely.box(10, 40, 30, 41.5), 3.9)  # too tall: a row of small trees
    _paint(win, shapely.box(10, 50, 30, 50.5), 2.0)  # one cell wide: under ~0.6 m, no hedge to draw
    _paint(win, shapely.box(10, 60, 30, 61.0), 2.0)  # two cells wide: drawn as wide
    _paint(win, shapely.box(10, 70, 11.5, 71.5), 2.0)  # 2.25 m^2: a shrub too small to trust
    _paint(win, shapely.box(10, 80, 12.5, 82.0), 2.0)  # 5 m^2: one big enough
    got, _, _ = _pieces(win, region)
    assert len(got) == 3
    a, thin, b = sorted(got, key=lambda p: p.centroid.y)
    # as wide and long as the survey saw it (the 2 x 2 maximum's growth taken off again), corners rounded
    assert a.symmetric_difference(hedge).area < 0.02 * hedge.area
    assert a.bounds == pytest.approx(hedge.bounds, abs=0.01)
    assert thin.bounds == pytest.approx((10, 60, 30, 61), abs=0.01)
    assert b.bounds == pytest.approx((10, 80, 12.5, 82), abs=0.01)
    assert all(p.distance(shapely.Point(60, 60)) > 4.0 for p in got)


def test_a_crowns_halo_reaches_HALO_M_and_no_further():
    region = _region()
    win = _world(-20, -20, 120, 120)
    _paint(win, shapely.box(10, 6, 40, 12), 2.0)
    _paint(win, shapely.box(10, 12, 40, 16), 6.0)  # a tree's canopy along its north side
    got, _, _ = _pieces(win, region)
    assert len(got) == 1
    # blocks whose centre lies within 1.5 m of a block over HIGH_M (which reaches half a cell past the canopy)
    assert got[0].bounds[3] == pytest.approx(12 - 1.5 - R, abs=0.01)  # HALO_M
    assert got[0].bounds[1] == pytest.approx(6, abs=0.01)


def test_an_osm_hedge_brings_in_the_trimmed_vegetation_beside_it_only():
    region = _region()
    win = _world(-20, -20, 120, 120)
    _paint(win, shapely.box(10, 10, 40, 11.5), 0.6)    # trimmed low: under LOW_M
    line = shapely.LineString([(20, 10.75), (30, 10.75)])
    got, _, _ = _pieces(win, region, lines=[line])
    assert len(got) == 1
    # the blocks whose centre lies within 1.5 m of it (centres on whole half metres, the nearest a quarter off the
    # line: 18.5 is 1.52 m off its end), their outline drawn through their centres (the maximum's growth taken off)
    assert got[0].bounds == pytest.approx((19.0, 10, 31.0, 11.5), abs=0.01)
    _paint(win, shapely.box(50, 10, 80, 11.5), 0.4)    # under OSM_MIN_M: nothing there, OSM or not
    _paint(win, shapely.box(10, 30, 40, 31.5), 3.9)    # a row of small trees OSM calls a hedge: trees.py's
    got, _, _ = _pieces(win, region, lines=[line, shapely.LineString([(55, 10.75), (75, 10.75)]),
                                            shapely.LineString([(15, 30.75), (35, 30.75)])])
    assert len(got) == 1 and got[0].bounds[3] < 12


def test_hedges_keep_off_buildings_roads_and_the_clear():
    region = _region()
    win = _world(-20, -20, 120, 120)
    _paint(win, shapely.box(5, 20, 95, 22), 2.0)  # a long hedge, through a house, a road and a path
    house = Way(1, {"building": "house"}, [(20, 15), (30, 15), (30, 25), (20, 25), (20, 15)])
    road = Way(2, {"highway": "residential"}, [(50, 0), (50, 100)])
    path = shapely.box(70, 0, 72, 100)  # a street surface: in `clear`
    _paint(win, shapely.box(55, 40, 95, 42), 2.0)  # another, which a yard (in `clear`) covers but for 0.25 m...
    yard = shapely.box(60, 40.45, 90, 60)
    got, _, _ = _pieces(win, region, buildings=[house], roads=[road], clear=path.union(yard))
    assert len(got) == 6  # ...a sliver, gone
    assert not any(p.intersects(shapely.box(60, 39, 90, 43)) for p in got)
    width = hedges.meshes.road_width(road)
    # 0.5 m off a building; 0.2 m off what trunks keep off (a drawn road's width and 0.5 m each side, the clear)
    for p in got:
        assert p.distance(house.polygon()) >= 0.5 - 0.02
        assert p.distance(road.line()) >= width / 2 + 0.5 + 0.2 - 0.02
        assert p.distance(path.union(yard)) >= 0.2 - 0.02
    row = [p for p in got if p.bounds[3] < 30]  # and as close as that
    assert min(p.distance(house.polygon()) for p in row) == pytest.approx(0.5, abs=0.02)
    assert min(p.distance(road.line()) for p in row) == pytest.approx(width / 2 + 0.5 + 0.2, abs=0.02)
    assert min(p.distance(path) for p in row) == pytest.approx(0.2, abs=0.02)


def test_heights_follow_the_vegetation_inside_and_carry_on_past_its_edge():
    region = _region()
    win = _world(-20, -20, 120, 120)
    _paint(win, shapely.box(10, 10, 30, 12), lambda e, n: 1.0 + 0.1 * (e - 10))  # 1.05 m rising to 2.95 m
    _, low, veg = _pieces(win, region)
    hs = hedges.heights(win, low, veg)
    e = np.array([14.0, 17.3, 20.0, 22.75, 26.0])
    # a block holds the highest of its cells: the east one's, whose centre is a quarter of a block east of its own
    assert hs.at(e, np.full(5, 11.0)) == pytest.approx(1.0 + 0.1 * (e + R / 2 - 10), abs=0.005)
    assert hs.at(e, np.full(5, 13.5)) == pytest.approx(hs.at(e, np.full(5, 11.0)), abs=0.005)  # past its edge


# --- reading the rasters ----------------------------------------------------------------------------------------------

def _write(path, west, north, cols, rows, cm, res=R):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", width=cols, height=rows, count=1, dtype="uint16",
                       crs="EPSG:27700", transform=from_origin(west, north, res, res)) as ds:
        ds.write(np.full((rows, cols), cm, np.uint16), 1)


def test_each_cell_is_read_from_the_raster_of_the_region_whose_box_holds_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(region_mod, "CACHE_DIR", tmp_path)
    a, b = _region("a"), _region("b", 100, 0, 200, 100)
    c = _region("c", -45, -60, 35, 0)  # south, off the window's middle
    m = 64  # tools/point_classes.py's margin
    _write(tmp_path / "a" / sources.VEG_TOPS_FILE, -m, 100 + m, int((100 + 2 * m) / R), int((100 + 2 * m) / R), 100)
    _write(tmp_path / "b" / sources.VEG_TOPS_FILE, 100 - m, 100 + m, int((100 + 2 * m) / R), int((100 + 2 * m) / R), 200)
    _write(tmp_path / "c" / sources.VEG_TOPS_FILE, -45 - m, m, int((80 + 2 * m) / R), int((60 + 2 * m) / R), 300)
    win = hedges.read_window(a, [b, c])
    w = hedges.WINDOW_M
    assert win.west == -w and win.north == 100 + w and win.veg.shape == ((100 + 2 * w) / R, (100 + 2 * w) / R)
    e, n = np.meshgrid(win.west + (np.arange(win.veg.shape[1]) + 0.5) * R,
                       win.north - (np.arange(win.veg.shape[0]) + 0.5) * R)
    in_b = (e > 100) & (n > 0) & (n < 100)
    in_c = (e < 35) & (n < 0)
    assert (win.veg[in_b] == 2.0).all() and (win.veg[in_c] == 3.0).all()
    assert (win.veg[~in_b & ~in_c] == 1.0).all()  # past the world's edge: its own
    alone = hedges.read_window(a, [])  # past the world's edge: its own
    assert (alone.veg == 1.0).all()
    (tmp_path / "b" / sources.VEG_TOPS_FILE).unlink()
    assert (hedges.read_window(a, [b]).veg == 1.0).all()
    assert "no vegetation tops for b" in capsys.readouterr().err


def test_a_raster_that_does_not_cover_the_window_or_lies_off_its_grid_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(region_mod, "CACHE_DIR", tmp_path)
    a = _region("a")
    f = tmp_path / "a" / sources.VEG_TOPS_FILE
    _write(f, -10, 110, 240, 240, 100)  # 10 m past the box: short of the window
    with pytest.raises(ValueError, match="covers"):
        hedges.read_window(a)
    f.unlink()
    _write(f, -64.25, 164, 460, 460, 100)  # a quarter cell off
    with pytest.raises(ValueError, match="grid"):
        hedges.read_window(a)
    f.unlink()
    assert hedges.read_window(a) is None
    monkeypatch.setenv("VUCKFIELD_OFFLINE", "1")
    with pytest.raises(FileNotFoundError, match="VUCKFIELD_OFFLINE"):
        hedges.read_window(a)


# --- a seam ------------------------------------------------------------------------------------------------------------

def _joined(parts, region):
    """A region's hedge meshes as one (vertices BNG, faces)."""
    v = [_bng(m, region) for m in parts]
    offsets = np.cumsum([0] + [len(x) for x in v[:-1]])
    return np.vstack(v), np.vstack([np.asarray(m.faces) + o for m, o in zip(parts, offsets)])


def test_a_hedge_across_a_seam_is_drawn_once_and_meets_itself_and_the_worlds_edge_closes_one():
    a, b = _region("a"), _region("b", 100, 0, 200, 100)
    world_win = _world(-40, -40, 240, 140)
    across = shapely.MultiLineString([[(70, 30), (100, 46), (130, 52)],             # crosses the seam slantwise
                                      [(97, 55), (103, 95)]]).buffer(0.9)           # nearly along it
    past = shapely.box(20, 92, 23, 115)                                             # runs out of the world's north edge
    _paint(world_win, across, lambda e, n: 1.5 + 0.02 * (e - 70) + 0.3 * np.sin(n))
    _paint(world_win, past, 2.2)
    surface = _Slope()
    drawn, meshes_ = {}, {}
    for r in (a, b):
        win = _cut(world_win, r)
        got, low, veg = _pieces(win, r)
        drawn[r.id] = hedges.drawn(got, r)
        meshes_[r.id] = hedges.hedge_meshes(drawn[r.id], r, surface, hedges.heights(win, low, veg),
                                            hedges.beyond(got, [b if r is a else a]))
    whole = shapely.union_all([*drawn["a"], *drawn["b"]])
    union = {rid: shapely.union_all(drawn[rid]) for rid in drawn}
    assert union["a"].intersection(union["b"]).area < 1e-6
    for r in (a, b):
        assert all(shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).buffer(1e-6).contains(p) for p in drawn[r.id])
    assert whole.symmetric_difference(across.union(past).intersection(shapely.box(0, 0, 200, 100))).area < 0.12 * whole.area

    def seam_points(rid, region, other):
        pts = np.vstack([_bng(m, region) for m in meshes_[rid]])
        pts = pts[(np.abs(pts[:, 0] - 100) < 1e-4) & shapely.dwithin(union[other], shapely.points(pts[:, :2]), 1e-6)]
        return np.unique(np.round(pts, 4), axis=0)
    on_a, on_b = seam_points("a", a, "b"), seam_points("b", b, "a")
    assert len(on_a) >= 10 and on_a.shape == on_b.shape and np.abs(on_a - on_b).max() < 2e-4  # one outline, one height
    line = shapely.LineString([(100, 0), (100, 100)])
    glbs = [_joined(meshes_["a"], a), _joined(meshes_["b"], b)]
    _seam_meets(glbs, line, ("a", "b"))  # the hedge nearly along the seam: each side walls its own edge on it
    assert len(_on_seam(glbs[0], line)[1]) and len(_on_seam(glbs[1], line)[1])
    edge = [m for m in meshes_["a"] if len(m.faces)]
    v = np.vstack([_bng(m, a) for m in edge])
    north_walls = sum(int((np.abs(_bng(m, a)[np.asarray(m.faces)[_walls(m)]][:, :, 1] - 100) < 1e-4).all(axis=1).sum())
                      for m in edge)
    assert north_walls >= 2 and v[:, 1].max() <= 100 + 1e-4  # closed at the world's edge, and not past it


@pytest.mark.parametrize("along", ["north", "east"])
def test_where_a_pieces_own_edge_lies_on_the_seam_that_side_walls_it_and_no_more(along):
    a, b = _region("a"), _region("b", 100, 0, 200, 100)
    line = shapely.LineString([(100, 0), (100, 100)])
    flip = (lambda g: g)
    if along == "east":  # the same turned a quarter: a north of b, the seam N 100 (b's north edge, a's south)
        flip = (lambda g: shapely.transform(g, lambda xy: np.column_stack([xy[:, 1], 200 - xy[:, 0]])))
        a, b, line = _region("a", 0, 100, 100, 200), _region("b", 0, 0, 100, 100), flip(line)
    # crosses the seam at N 10-12.7, then its edge runs up the seam to N 15.3 with the hedge on b's side (the grid of
    # blocks puts edges on whole half metres), the corners off the 2 m terrain triangles'; b's copy of the piece
    # 1e-7 m off a's (each region's unions and buffers differ so: the pieces' corner on the seam was lost in b's cut)
    ring = [(90, 10), (110, 10), (110, 15.3), (100, 15.3), (100, 12.7), (90, 12.7)]
    piece = {"a": flip(shapely.Polygon(ring)), "b": flip(shapely.Polygon(ring[:4] + [(100 - 1e-7, 12.7)] + ring[5:]))}
    reach = flip(shapely.box(90, 30, 100.05, 33.3))  # 5 cm past the seam: too little for b to draw (simplified away)
    hs = hedges.Heights(-50, 150, np.full((400, 600), 1.5))
    glbs = []
    for r, other in ((a, b), (b, a)):
        found = [piece[r.id], reach]
        parts = hedges.hedge_meshes(hedges.drawn(found, r), r, _Slope(), hs, hedges.beyond(found, [other]))
        glbs.append(_joined(parts, r))
    _seam_meets(glbs, line, ("a", "b"))
    walls = [_on_seam(g, line)[1] for g in glbs]
    assert ((walls[0][:, 0] > 29.9) & (walls[0][:, 1] < 33.4)).all() and len(walls[0])  # a walls only its reach
    assert ((walls[1][:, 0] > 12.6) & (walls[1][:, 1] < 15.4)).all() and len(walls[1])  # b its edge on the seam


def test_simplifying_keeps_where_an_outline_meets_the_box():
    region = _region()
    ring = shapely.Polygon([(90, 10)] + [(90 + 0.5 * k, 10 + 0.013 * (-1) ** k) for k in range(1, 41)]
                           + [(110, 12), (90, 12)])
    got = hedges.drawn([ring], region)
    assert len(got) == 1
    xy = np.asarray(got[0].exterior.coords)
    on = np.unique(xy[np.abs(xy[:, 0] - 100) < 1e-9], axis=0)
    assert len(on) == 2 and len(xy) < 12  # the 0.013 m zigzag simplified away, the two points on the box kept


def test_heights_and_walls_stand_on_the_drawn_ground_one_mesh_a_tile(monkeypatch):
    monkeypatch.setattr(hedges, "TILE_M", 100.0)  # the tiling at 100 m, to keep the window small (D158.3: 500 m)
    region = Region(id="a", name="a", min_e=0, min_n=0, max_e=200, max_n=100, origin_e=100.3, origin_n=50.6,
                    mesh_spacing_m=2.0)  # an origin off the whole metre: the texture's phase is the world's
    win = _world(-20, -20, 220, 120)
    _paint(win, shapely.box(80, 10, 120, 12), 2.0)  # across E 100, a TILE_M tile's edge
    got, low, veg = _pieces(win, region)
    surface = _Slope()
    polys = hedges.drawn(got, region)
    parts = hedges.hedge_meshes(polys, region, surface, hedges.heights(win, low, veg))
    assert len(parts) == 2
    for m in parts:
        assert m.visual.material.name == "M_hedge"
        v = _bng(m, region)
        over = v[:, 2] - surface.sample(v[:, 0], v[:, 1])
        wall = _walls(m)
        middle = v[np.asarray(m.faces)].mean(axis=1)[:, 0]  # the walls too: each with the top face it bounds
        assert wall.any() and (~wall).any() and ((middle < 100).all() or (middle > 100).all())
        # faces point out: the top up (M_hedge is one-sided), each wall away from its piece
        normals = np.asarray(m.face_normals)  # glTF: y up, z south
        assert (normals[~wall, 1] > 0.5).all()
        centre = v[np.asarray(m.faces)[wall]].mean(axis=1)[:, :2]
        outward = centre + 0.05 * np.column_stack([normals[wall, 0], -normals[wall, 2]])
        assert not shapely.contains(shapely.union_all(polys), shapely.points(outward)).any()
        assert np.isclose(over, -0.3, atol=1e-4).sum() > 10  # the walls' feet, 0.3 m down
        top = over[np.unique(np.asarray(m.faces)[~wall])]
        assert top.min() == pytest.approx(2.0, abs=0.15) and top.max() == pytest.approx(2.0, abs=0.05)
        uv = np.asarray(m.visual.uv)  # metres (M_hedge's tile is 1 m)
        on_top = np.unique(np.asarray(m.faces)[~wall])
        phase = np.mod(uv[on_top] - v[on_top, :2] + 0.5, 1.0) - 0.5
        assert np.abs(phase).max() < 1e-4  # in the world's phase, as the neighbour's
        on_wall = np.unique(np.asarray(m.faces)[wall])
        assert uv[on_wall, 1] == pytest.approx(over[on_wall] + 0.3, abs=1e-4)  # metres up from the foot
    # one surface: each edge of the top is two faces' (top or wall), across the tiles too (no slit, no flap)
    v, faces = _joined(parts, region)
    _, key = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    f = key.ravel()[faces]
    top = ~_upright(v[faces][:, :, :2])
    edges = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, inverse, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    assert (counts[inverse.ravel()][np.tile(top, 3)] == 2).all()


def test_what_parked_cars_keep_off_covers_every_hedge_drawn_and_its_neighbours(monkeypatch):
    """build's third value (#157, D157.2): each piece as found over the window, grown by COVER_M. The drawn outline is
    simplified (Douglas-Peucker, SIMPLIFY_M) and strays past the piece found at a concave bend: the cover still holds
    it, and no more than COVER_M past the piece. A piece past the region's box (its neighbour's hedge) is in it too."""
    region = _region()
    win = _world(-20, -20, 120, 120)
    # an L of vegetation with a ragged inner edge (concave bends, which the simplified outline cuts across), and a
    # piece 6 m past the east edge
    ell = shapely.union_all([shapely.box(10, 10, 40, 14), shapely.box(10, 10, 14, 40),
                             *[shapely.box(14, 14 + 3 * k, 14 + 0.5 * (k % 3 + 1), 15.5 + 3 * k) for k in range(8)]])
    _paint(win, ell, 2.0)
    _paint(win, shapely.box(104, 50, 110, 56), 2.0)
    monkeypatch.setattr(hedges, "read_window", lambda r, nearby=(), reach=hedges.WINDOW_M: _cut(win, r))
    parts, counts, cover = hedges.build(region, [], [], [], None, _Slope())
    found, _, _ = _pieces(_cut(win, region), region)
    drawn = shapely.union_all(hedges.drawn(found, region))
    whole = shapely.union_all(cover)
    assert len(cover) == len(found) == 2 and counts["pieces"] == 1
    assert drawn.difference(shapely.union_all(found)).area > 1e-3  # the simplified outline strays past the piece...
    assert drawn.difference(whole).area < 1e-9                     # ...but not past the cover
    assert whole.difference(shapely.union_all(found).buffer(hedges.COVER_M + 1e-6)).area < 1e-9
    assert whole.intersects(shapely.box(104, 50, 110, 56))         # the neighbour's piece, past the box
    assert hedges.COVER_M == pytest.approx(hedges.SIMPLIFY_M + 1e-3)


def test_one_mesh_a_500_m_tile_of_the_bng_grid():
    """D158.3 (#158): Unreal makes each mesh its own asset, so a region's hedges come in a few meshes, one a TILE_M
    (500 m) tile of the BNG grid, by each top face's middle: not 100 m (821 meshes over the world), nor one a
    region. The tiles are the grid's, whatever the region's origin (here 250.3 m east of the box's corner)."""
    a = Region(id="a", name="a", min_e=0, min_n=0, max_e=1000, max_n=100, origin_e=250.3, origin_n=50.6,
               mesh_spacing_m=2.0)
    found = [shapely.box(e - 10, 40, e + 10, 42.5) for e in (100, 300, 500, 750)]  # across 100 m lines, the origin's
    hs = hedges.Heights(-50, 150, np.full((4, 4), 1.5))                              # 250.3 and 750.3, and E 500
    parts = hedges.hedge_meshes(hedges.drawn(found, a), a, _Slope(), hs)
    assert hedges.TILE_M == 500.0 and len(parts) == 2
    west = []
    for m in parts:
        v, f = _bng(m, a), np.asarray(m.faces)
        middle = v[f[~_walls(m)]].mean(axis=1)[:, 0]
        assert (middle < 500).all() or (middle > 500).all()
        west.append((middle < 500).all())
    m = parts[west.index(True)]
    middle = _bng(m, a)[np.asarray(m.faces)[~_walls(m)]].mean(axis=1)[:, 0]
    assert middle.min() < 100 < 300 < middle.max() < 500  # the pieces at E 100 and 300, and half the one at 500
    # turned a quarter: the tiles' north lines as well
    b = Region(id="b", name="b", min_e=0, min_n=0, max_e=100, max_n=1000, origin_e=50.6, origin_n=250.3,
               mesh_spacing_m=2.0)
    found = [shapely.box(40, n - 10, 42.5, n + 10) for n in (100, 300, 500, 750)]
    parts = hedges.hedge_meshes(hedges.drawn(found, b), b, _Slope(), hs)
    assert len(parts) == 2
    for m in parts:
        middle = _bng(m, b)[np.asarray(m.faces)[~_walls(m)]].mean(axis=1)[:, 1]
        assert (middle < 500).all() or (middle > 500).all()


def test_each_wall_goes_in_the_mesh_of_the_top_it_bounds(monkeypatch):
    """Also a wall standing on a tile's edge (E 100, the edge of a top in the west tile), and where a seam drops some
    of the walls (the west neighbour draws on past E 0)."""
    monkeypatch.setattr(hedges, "TILE_M", 100.0)  # the tiling at 100 m (D158.3: 500 m)
    a, west = _region("a", 0, 0, 200, 100), _region("w", -100, 0, 0, 100)
    found = [shapely.box(-10, 50, 120, 52.5),  # out of the west seam and across E 100
             shapely.box(90, 70, 100, 72.5),   # its east edge on E 100
             shapely.box(100, 20, 110, 22.5)]  # its west edge on E 100
    hs = hedges.Heights(-50, 150, np.full((400, 600), 1.5))
    parts = hedges.hedge_meshes(hedges.drawn(found, a), a, _Slope(), hs, hedges.beyond(found, [west]))
    assert len(parts) == 2
    on_seam = 0
    for m in parts:
        v, f = np.round(_bng(m, a), 4), np.asarray(m.faces)
        wall = _walls(m)
        tops = set(map(tuple, v[np.unique(f[~wall])]))
        assert wall.any() and tops
        # each wall quad's half has a corner of its top edge, a corner of this mesh's top
        assert all(any(tuple(p) in tops for p in v[t]) for t in f[wall])
        on_seam += int((np.abs(v[f[wall]][:, :, 0]) < 1e-4).all(axis=1).sum())
    assert on_seam == 0  # the neighbour draws on: no wall on E 0


# --- built regions -----------------------------------------------------------------------------------------------------

def _glb_bng(region_id: str, key: str):
    """(vertices BNG (k, 3), faces (f, 3)) of a built region's glb, or None."""
    m = regions.manifest(region_id)
    if key not in m["files"]:
        return None
    scene = trimesh.load(regions.path(region_id) / m["files"][key]["file"], force="scene")
    o = m["coordinates"]["origin_bng"]
    vs, fs, n = [], [], 0
    for g in scene.dump():
        v = np.asarray(g.vertices)
        vs.append(np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]]))
        fs.append(np.asarray(g.faces) + n)
        n += len(v)
    return np.vstack(vs), np.vstack(fs)




@regions.needs("nursery-lane")
def test_nursery_lanes_hedges_are_drawn_off_its_streets():
    m = regions.manifest("nursery-lane")
    entry = m["files"]["hedges"]
    assert entry["material"] == "M_hedge" and entry["pieces"] > 100 and entry["area_m2"] > 5000
    hv, _ = _glb_bng("nursery-lane", "hedges")
    rv, rf = _glb_bng("nursery-lane", "roads")
    tri = rv[rf]
    up = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flat = np.abs(up[:, 2]) > 0.5 * np.linalg.norm(up, axis=1)  # the street surfaces' tops, not kerbs' faces
    polys = shapely.polygons(tri[flat][:, :, :2])
    tree = shapely.STRtree(polys)
    hits = tree.query(shapely.points(hv[:, :2]), predicate="within")
    assert len(hits[0]) == 0, f"{len(np.unique(hits[0]))} hedge vertices on a street surface"


def test_built_hedges_face_out_each_tile_holding_a_top():
    """Over every built region: each wall faces away from its hedge's top (no top just past it: not inward, not inside
    the hedge along a slit the top's welding should have closed), the top faces up, and each tile's mesh holds a top
    (a wall goes with the top face it bounds)."""
    ids = [rid for rid in world.load_definition()["regions"]
           if regions.built(rid) and "hedges" in regions.manifest(rid)["files"]]
    if not ids:
        pytest.skip("no built region draws hedges")
    for rid in ids:
        scene = trimesh.load(regions.path(rid) / regions.manifest(rid)["files"]["hedges"]["file"], force="scene")
        assert all((~_walls(g)).any() for g in scene.geometry.values()), rid
        v, f = _glb_bng(rid, "hedges")
        tri = v[f]
        wall = _upright(tri[:, :, :2])
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        # no face without area (so each wall, standing on a vertical edge, has a horizontal normal to test)
        assert (np.linalg.norm(n, axis=1) > 1e-9).all(), f"{rid}: faces without area"
        assert (n[~wall, 2] > -1e-6).all(), rid  # up; a fin closing a crack along a grid line stands in no plan area
        out = n[wall, :2] / np.linalg.norm(n[wall, :2], axis=1)[:, None]
        past = shapely.points(tri[wall][:, :, :2].mean(axis=1) + 0.005 * out)
        hits = shapely.STRtree(shapely.polygons(tri[~wall][:, :, :2])).query(past, predicate="within")
        assert len(np.unique(hits[0])) == 0, f"{rid}: {len(np.unique(hits[0]))} walls with the hedge's top past them"


def test_built_hedges_hold_one_mesh_a_tile_of_the_500_m_grid():
    """D158.3 (#158, unreal's ask): Unreal makes each mesh of hedges.glb its own asset, ~0.5 s each on top of its
    triangles' time; 100 m tiles made 821 over the world. Over every built region: each mesh's tops lie in one TILE_M
    tile of the BNG grid (a top face's middle, within a millimetre of its edge for float32), no two meshes in one."""
    assert hedges.TILE_M == 500.0
    ids = [rid for rid in world.load_definition()["regions"]
           if regions.built(rid) and "hedges" in regions.manifest(rid)["files"]]
    if not ids:
        pytest.skip("no built region draws hedges")
    counts = {}
    for rid in ids:
        m = regions.manifest(rid)
        o = m["coordinates"]["origin_bng"]
        scene = trimesh.load(regions.path(rid) / m["files"]["hedges"]["file"], force="scene")
        seen = set()
        for g in scene.dump():
            assert (~_walls(g)).any(), f"{rid}: a mesh with walls and no top"  # each wall with the top it bounds
            v = np.asarray(g.vertices, dtype=np.float64)
            bng = np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"]])
            mid = bng[np.asarray(g.faces)[~_walls(g)]].mean(axis=1)
            cell = np.floor(mid / hedges.TILE_M)
            first = tuple(np.median(cell, axis=0))
            off = np.abs(mid - (np.array(first) + 0.5) * hedges.TILE_M).max(axis=1) - hedges.TILE_M / 2
            assert (off < 1e-3).all(), f"{rid}: a mesh's tops in {len(np.unique(cell, axis=0))} tiles"
            assert first not in seen, f"{rid}: two meshes in tile {first}"
            seen.add(first)
        counts[rid] = len(seen)
    print("hedges.glb meshes:", counts)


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


@pytest.mark.parametrize("pair", _neighbours(), ids=lambda p: f"{p[0]}|{p[1]}")
def test_built_neighbours_draw_their_hedges_to_meet_on_their_seam(pair):
    x, y = pair
    if not (regions.built(x) and regions.built(y)):
        pytest.skip(f"{x} and {y} not both built")
    from vuckfield import inputs  # a pair built from other inputs (one region rebuilt alone) need not meet (unreal, #158)
    stale = {rid: why for rid in pair if (why := inputs.stale(rid))}
    if stale:
        pytest.skip("built from other inputs: " + "; ".join(f"{r} ({', '.join(w)})" for r, w in stale.items())
                    + ": python -m vuckfield build changed")
    rx, ry = Region.load(x), Region.load(y)
    seam = shapely.box(rx.min_e, rx.min_n, rx.max_e, rx.max_n).boundary.intersection(
        shapely.box(ry.min_e, ry.min_n, ry.max_e, ry.max_n).boundary)
    glbs = [_glb_bng(rid, "hedges") for rid in pair]
    for line in getattr(seam, "geoms", [seam]):
        if line.geom_type == "LineString" and line.length > 0:
            _seam_meets(glbs, line, pair)


def _seam_meets(glbs, line, names):
    """Two neighbours' hedges ((vertices BNG, faces) or None each) meet on their seam `line`: where both draw the hedge,
    one height (to the 2 m terrain triangles' interpolation between vertices); where one alone does (a piece's own
    edge lies on the seam), it walls it; nowhere else a wall on the seam."""
    (tops_x, walls_x), (tops_y, walls_y) = (_on_seam(g, line) for g in glbs)
    ends = np.unique(np.concatenate([tops_x[:, :2].ravel(), tops_y[:, :2].ravel(), walls_x.ravel(), walls_y.ravel()]))
    for t in ends:
        zx, zy = _z_at(tops_x, t), _z_at(tops_y, t)
        if zx is not None and zy is not None:
            assert abs(zx - zy) <= 0.05, (*names, t, zx, zy)
    gaps = np.diff(ends) > 2e-3
    for t in ((ends[:-1] + ends[1:]) / 2)[gaps]:  # each stretch between two ends is drawn alike along its length
        zx, zy = _z_at(tops_x, t, 0.0), _z_at(tops_y, t, 0.0)
        wx, wy = _inside(walls_x, t, 0.0), _inside(walls_y, t, 0.0)
        if zx is not None and zy is not None:
            assert not (wx or wy), (*names, "a wall inside the hedge on the seam at", t)
        elif zx is not None or zy is not None:
            assert (wx if zx is not None else wy), (*names, "an open edge on the seam at", t)


def _on_seam(glb, line):
    """(the top's edges on the seam line: rows t0 < t1, z0, z1; its walls on it: rows t0, t1), t along the line."""
    if glb is None:
        return np.empty((0, 4)), np.empty((0, 2))
    v, f = glb
    (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
    axis = 0 if abs(x1 - x0) > abs(y1 - y0) else 1  # t: E along a seam running east, N along one running north
    lo, hi = sorted((line.coords[0][axis], line.coords[-1][axis]))
    on = (np.abs(v[:, 1 - axis] - (y0 if axis == 0 else x0)) < 1e-3) & (v[:, axis] > lo - 1e-3) & (v[:, axis] < hi + 1e-3)
    tri = v[f]
    flat = ~_upright(tri[:, :, :2])
    rows = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = f[flat][:, i], f[flat][:, j]
        k = on[a] & on[b]
        rows.append(np.column_stack([v[a[k], axis], v[b[k], axis], v[a[k], 2], v[b[k], 2]]))
    tops = np.vstack(rows)
    swap = tops[:, 0] > tops[:, 1]
    tops[swap] = tops[swap][:, [1, 0, 3, 2]]
    wall = tri[~flat & on[f].all(axis=1)][:, :, axis]
    return tops, np.column_stack([wall.min(axis=1), wall.max(axis=1)])


def _z_at(tops, t, margin=1e-3):
    """The top's height at t on the seam, None where it has no edge there."""
    k = np.flatnonzero((tops[:, 0] - margin <= t) & (t <= tops[:, 1] + margin) & (tops[:, 1] - tops[:, 0] > margin))
    if not len(k):
        return None
    t0, t1, z0, z1 = tops[k[0]]
    return z0 + (z1 - z0) * np.clip((t - t0) / (t1 - t0), 0, 1)


def _inside(intervals, t, margin=1e-3):
    return bool(((intervals[:, 0] - margin <= t) & (t <= intervals[:, 1] + margin)).any())
