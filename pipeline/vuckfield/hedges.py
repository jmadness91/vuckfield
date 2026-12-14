"""Hedges and shrubs (#158): the low vegetation the 2020 survey saw, drawn as volumes in hedges.glb.

Where. Per 0.5 m cell, the highest return the survey classed as vegetation (veg_tops_2020.tif from
tools/point_classes.py, in cm over the DTM), on a window WINDOW_M past the region's box. Each cell is read from the
raster of the region whose box holds it, so a seam's two regions read one value: each raster's points were measured
over its own region's DTM, and a gap in the DTM that runs past one raster's edge fills otherwise there (up to 1.07 m
apart, budletts | ringles-cross; nursery-lane's DTM reaches only 10 m past its box). Then:
- veg: the highest of each 2 x 2 cells (at ~2.3 points a square metre, cells inside a hedge stay empty);
- low vegetation: veg from LOW_M with no cell over HIGH_M within HALO_M (a tree crown's edge: trees.py draws the
  tree); or veg OSM_MIN_M..HIGH_M within OSM_REACH_M of an OSM barrier=hedge (a trimmed hedge OSM maps);
- traced on the grid of 2 x 2 blocks (each centred on a cell corner, so nothing shifts), closed by SMOOTH_M,
  shrunk by the maximum's growth (half a cell each side), opened by SMOOTH_M (a strip under about 0.6 m wide goes,
  a lone block too);
- less what is kept clear: within BUILDING_OFF_M of a building, within CLEAR_OFF_M of what trunks keep off (drawn
  roads, street surfaces, decks, water, the railway: the build's `clear`); opened by SLIVER_M (the cut's slivers);
  pieces under MIN_AREA_M2 dropped (the least reliable on the 2009 photo).
Each step reads cells a few metres round it; only the area test reads a whole piece, and a piece the window cuts runs
20 m past the box, far over MIN_AREA_M2. So two regions find the same pieces near their seam.

What is drawn. Each piece is cut at the region's box and only then simplified: Douglas-Peucker reads a whole line, so
the outline is simplified between the points where it meets the box, which stay, and both sides of a seam meet at
them (each cut also takes every corner the piece has on the box, which the neighbour's cut may have kept). The top lies at the drawn ground plus the piece's height (veg inside it, carried out to the nearest of its cells
past it, blurred by a cell), on the terrain's own triangles (streets.conform); walls run from the top's outline down
to SINK_M under the ground (streets' skirts), except along a seam, where the neighbour's hedge carries on; at the
world's edge they close the hedge. Material M_hedge (textures.SPECS["hedge"]): the top's UVs planar in metres in the
world's phase (as the tarmac's), the walls' in metres along the outline and up from their foot. One node per TILE_M
tile of the BNG grid (D158.3): Unreal makes each node its own asset, built and saved, about half a second each on top
of its triangles' time, so 100 m tiles (821 meshes over the world) took ~7 of the -Quick's minutes in that alone;
at 500 m a region holds 2 to 9 (69 in all), each still culled on its own.

What parked cars keep off (#157, D157.2): the pieces as found, grown by COVER_M (the most the drawn outline strays
from them), `build`'s third value. A drive is inferred from room, a hedge measured, so the drive gives way, as it does
to a trunk (cars.place(hedges=)); and the pieces are found whole over the window, so a drive near a seam keeps off the
neighbour's hedges too, which cutting the hedges by the drives could not do (only the house's region knows its drive).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import numpy as np
import rasterio
import rasterio.features
import shapely
import trimesh
from affine import Affine
from rasterio.windows import from_bounds
from scipy import ndimage

from . import meshes, sources, streets
from .osm import Way
from .region import Region

RES_M = 0.5            # the raster's cells (tools/point_classes.py RES_M)
WINDOW_M = 20.0        # cells read this far past the region's box
LOW_M, HIGH_M = 0.8, 3.5
HALO_M = 1.5           # vegetation over HIGH_M this close: a tree crown's edge
OSM_REACH_M, OSM_MIN_M = 1.5, 0.5
BUILDING_OFF_M, CLEAR_OFF_M = 0.5, 0.2
SMOOTH_M = 0.35
SLIVER_M = 0.15        # what the keep-out's cut leaves under twice this wide goes
MIN_AREA_M2 = 4.0
SIMPLIFY_M = 0.1       # Douglas-Peucker tolerance of the drawn outline (inside CLEAR_OFF_M)
COVER_M = SIMPLIFY_M + 1e-3  # the drawn outline lies within this of the piece found (and its corners snapped on the box)
SINK_M = 0.3           # walls reach this far under the drawn ground
TILE_M = 500.0         # one node per tile of the BNG grid this size (D158.3)
QUAD_SEGS = 2          # the smoothing's arcs: segments a quarter circle
MATERIAL = "hedge"
EDGE_TOL_M = 1e-6      # a vertex this close to the box's edge lies on it
ACROSS_M = 1e-3        # a rim edge on a seam: is the hedge there this far past it?


@dataclass
class Window:
    """Vegetation tops (m over the DTM) on RES_M cells, row 0 at the north; cell (r, c)'s west edge at
    west + c * RES_M, its north edge at north - r * RES_M."""
    west: float
    north: float
    veg: np.ndarray

    def transform(self, corners: bool = False) -> Affine:
        """The cells' transform; `corners`: of the grid of 2 x 2 blocks (low_cells' veg), block (r, c) centred on
        cell (r, c)'s north-west corner."""
        k = RES_M / 2 if corners else 0.0
        return Affine(RES_M, 0.0, self.west - k, 0.0, -RES_M, self.north + k)

    def burn(self, geom, corners: bool = False) -> np.ndarray:
        """The cells (or blocks) whose centre lies in `geom`."""
        if geom is None or geom.is_empty:
            return np.zeros(self.veg.shape, bool)
        return rasterio.features.rasterize([(geom, 1)], out_shape=self.veg.shape, transform=self.transform(corners),
                                           fill=0, dtype="uint8").astype(bool)


def _cells(path, bounds: tuple[float, float, float, float]) -> np.ndarray:
    """The raster's cells over `bounds` (on its grid), in m; refused if it does not cover them."""
    w, s, e, n = bounds
    with rasterio.open(path) as ds:
        if ds.crs.to_epsg() != 27700 or abs(ds.res[0] - RES_M) > 1e-9 or abs(ds.res[1] - RES_M) > 1e-9:
            raise ValueError(f"{path}: expected EPSG:27700 at {RES_M} m, got {ds.crs} at {ds.res}")
        b = ds.bounds
        if b.left > w + 1e-6 or b.bottom > s + 1e-6 or b.right < e - 1e-6 or b.top < n - 1e-6:
            raise ValueError(f"{path} covers {tuple(b)}, not {bounds}: remake it (python tools/point_classes.py)")
        off = (w - b.left) / RES_M
        if abs(off - round(off)) > 1e-6:
            raise ValueError(f"{path}: its cells are not on the {RES_M} m grid of {bounds}")
        win = from_bounds(w, s, e, n, ds.transform).round_offsets().round_lengths()
        return ds.read(1, window=win).astype(np.float64) / 100.0


def read_window(region: Region, nearby: list[Region] = (), reach: float = WINDOW_M) -> Window | None:
    """The window's vegetation tops, each cell from the raster of the region whose box holds it (this region's past
    the world's edge); None if this region has none: said on stderr, an error under VUCKFIELD_OFFLINE=1 (CI's seed
    carries them). A neighbour without them: its cells are read from this region's, said on stderr."""
    w, s, e, n = region.min_e - reach, region.min_n - reach, region.max_e + reach, region.max_n + reach
    own = region.cache_dir / sources.VEG_TOPS_FILE
    how = (f"make them where laspy[lazrs] is installed (python tools/point_classes.py {region.id}) and refresh the "
           f"CI seed (python tools/publish_source_data.py)")
    if not own.exists():
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            raise FileNotFoundError(f"{own} is not in the source-data cache and VUCKFIELD_OFFLINE=1: {how}")
        print(f"WARNING: no vegetation tops for {region.id} ({own}): no hedges drawn (#158); {how}", file=sys.stderr)
        return None
    veg = _cells(own, (w, s, e, n))
    for r in nearby:
        b = (max(r.min_e, w), max(r.min_n, s), min(r.max_e, e), min(r.max_n, n))
        if b[0] >= b[2] - 1e-9 or b[1] >= b[3] - 1e-9:
            continue
        path = r.cache_dir / sources.VEG_TOPS_FILE
        if not path.exists():
            print(f"WARNING: no vegetation tops for {r.id}: {region.id}'s hedges read its own there ({how})",
                  file=sys.stderr)
            continue
        c0, r0 = int(round((b[0] - w) / RES_M)), int(round((n - b[3]) / RES_M))
        cells = _cells(path, b)
        veg[r0:r0 + cells.shape[0], c0:c0 + cells.shape[1]] = cells
    return Window(w, n, veg)


def _disk(k: int) -> np.ndarray:
    y, x = np.mgrid[-k:k + 1, -k:k + 1]
    return x * x + y * y <= k * k


def keep_out(region: Region, roads: list[Way], buildings: list[Way], clear, reach: float = WINDOW_M):
    """Where no hedge stands, over the window: within BUILDING_OFF_M of a building, within CLEAR_OFF_M of a drawn
    road (its width and 0.5 m each side, as trunks keep off it) or of `clear`."""
    window = shapely.box(region.min_e - reach - 5, region.min_n - reach - 5, region.max_e + reach + 5,
                         region.max_n + reach + 5)
    houses = [shapely.make_valid(w.polygon()) for w in buildings if w.closed]
    houses = [h for h in houses if h.intersects(window)]
    ways = [w.line().buffer(meshes.road_width(w) / 2 + 0.5) for w in roads if meshes.road_width(w) is not None]
    clear_all = shapely.union_all([g for g in [*ways, clear] if g is not None and not g.is_empty])
    near = clear_all.intersection(window) if not clear_all.is_empty else clear_all
    out = [near.buffer(CLEAR_OFF_M)] if not near.is_empty else []
    if houses:
        out.append(shapely.union_all(houses).buffer(BUILDING_OFF_M))
    return shapely.union_all(out) if out else shapely.Polygon()


def low_cells(win: Window, hedge_lines: list) -> tuple[np.ndarray, np.ndarray]:
    """(the blocks of low vegetation; veg, the highest of each 2 x 2 cells), both on the grid of blocks
    (Window.transform(corners=True))."""
    veg = ndimage.maximum_filter(win.veg, size=2, mode="nearest")  # block (r, c): cells r - 1..r, c - 1..c
    halo = ndimage.binary_dilation(veg > HIGH_M, structure=_disk(int(round(HALO_M / RES_M))))  # holds veg > HIGH_M
    low = (veg >= LOW_M) & ~halo
    if hedge_lines:
        osm = win.burn(shapely.union_all([shapely.buffer(g, OSM_REACH_M) for g in hedge_lines]), corners=True)
        low |= osm & (veg >= OSM_MIN_M) & (veg <= HIGH_M)
    return low, veg


def pieces(win: Window, low: np.ndarray, keep) -> list:
    """The low vegetation's pieces (BNG polygons, whole, as far as the window reaches): traced, closed by SMOOTH_M,
    shrunk by the 2 x 2 maximum's growth (half a cell each side), opened by SMOOTH_M; less `keep`, opened by SLIVER_M
    (what the cut leaves under 2 SLIVER_M wide goes); none under MIN_AREA_M2."""
    if not low.any():
        return []
    traced = np.array([shapely.geometry.shape(g) for g, v in rasterio.features.shapes(
        low.astype(np.uint8), mask=low, connectivity=4, transform=win.transform(corners=True)) if v == 1])
    r, grown = SMOOTH_M, RES_M / 2
    merged = shapely.union_all(shapely.buffer(traced, r, quad_segs=QUAD_SEGS))
    merged = shapely.buffer(shapely.buffer(merged, -(2 * r + grown), quad_segs=QUAD_SEGS), r, quad_segs=QUAD_SEGS)
    if keep is not None and not keep.is_empty:
        merged = merged.difference(keep)
        merged = shapely.buffer(shapely.buffer(merged, -SLIVER_M, quad_segs=QUAD_SEGS), SLIVER_M, quad_segs=QUAD_SEGS)
    return [p for p in streets._polygons(merged) if p.area >= MIN_AREA_M2]


@dataclass
class Heights:
    """Each piece's height over the ground (m) on the window's cells, bilinear between their centres."""
    west: float
    north: float
    h: np.ndarray

    def at(self, e, n) -> np.ndarray:
        e, n = np.asarray(e, np.float64), np.asarray(n, np.float64)
        rows, cols = self.h.shape
        c = np.clip((e - self.west) / RES_M - 0.5, 0, cols - 1.000001)
        r = np.clip((self.north - n) / RES_M - 0.5, 0, rows - 1.000001)
        c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
        fc, fr = c - c0, r - r0
        h = self.h
        top = h[r0, c0] * (1 - fc) + h[r0, c0 + 1] * fc
        bottom = h[r0 + 1, c0] * (1 - fc) + h[r0 + 1, c0 + 1] * fc
        return top * (1 - fr) + bottom * fr


def heights(win: Window, low: np.ndarray, veg: np.ndarray) -> Heights:
    """veg where `low` is, elsewhere that of the nearest low block, blurred by one cell (on the grid of blocks)."""
    west, north = win.west - RES_M / 2, win.north + RES_M / 2
    if not low.any():
        return Heights(west, north, np.zeros(veg.shape))
    idx = ndimage.distance_transform_edt(~low, return_distances=False, return_indices=True)
    return Heights(west, north, ndimage.gaussian_filter(veg[idx[0], idx[1]], 1.0, mode="nearest"))


def _on_box(xy: np.ndarray, region: Region) -> np.ndarray:
    x, y = xy[:, 0], xy[:, 1]
    return ((np.abs(x - region.min_e) < EDGE_TOL_M) | (np.abs(x - region.max_e) < EDGE_TOL_M)
            | (np.abs(y - region.min_n) < EDGE_TOL_M) | (np.abs(y - region.max_n) < EDGE_TOL_M))


def _simplified(ring, region: Region) -> np.ndarray:
    """A ring's coordinates (closed) simplified by SIMPLIFY_M between its vertices on the region's box, which stay."""
    xy = np.asarray(ring.coords)[:-1]
    pinned = np.flatnonzero(_on_box(xy, region))
    if not len(pinned):
        return np.asarray(shapely.simplify(shapely.LineString(np.vstack([xy, xy[:1]])), SIMPLIFY_M,
                                           preserve_topology=False).coords)
    xy = np.roll(xy, -pinned[0], axis=0)
    cuts = list(np.sort((pinned - pinned[0]) % len(xy))) + [len(xy)]
    xy = np.vstack([xy, xy[:1]])
    out = [xy[:1]]
    for a, b in zip(cuts[:-1], cuts[1:]):
        chain = xy[a:b + 1]
        if len(chain) > 2:
            chain = np.asarray(shapely.simplify(shapely.LineString(chain), SIMPLIFY_M, preserve_topology=False).coords)
        out.append(chain[1:])
    return np.vstack(out)


def _onto_box(xy: np.ndarray, region: Region) -> np.ndarray:
    """Points within EDGE_TOL_M of the box's edges' lines, moved onto them."""
    xy = xy.copy()
    for axis, value in ((0, region.min_e), (0, region.max_e), (1, region.min_n), (1, region.max_n)):
        near = np.abs(xy[:, axis] - value) < EDGE_TOL_M
        xy[near, axis] = value
    return xy


def drawn(pieces_: list, region: Region) -> list:
    """The pieces as this region draws them: cut at its box, with every corner a piece has on the box (the neighbour's
    cut keeps them), then simplified (_simplified)."""
    box = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n)
    out = []
    for p in pieces_:
        # Two neighbours' pieces differ by rounding (their windows' unions and buffers): a corner one cut keeps on the
        # seam, the other's can lose, and a rim edge there would then be half shared, half the piece's own (_rim).
        xy = shapely.get_coordinates(p)
        corners = shapely.multipoints(_onto_box(xy[_on_box(xy, region)], region))
        for q in streets._polygons(p.intersection(box)):
            if not corners.is_empty:
                q = shapely.snap(q, corners, 2 * EDGE_TOL_M)
            rings = [_simplified(r, region) for r in (q.exterior, *q.interiors)]
            if len(rings[0]) < 4:
                continue
            g = shapely.Polygon(rings[0], [r for r in rings[1:] if len(r) >= 4])
            if not g.is_valid:
                g = shapely.make_valid(g)
            out += [x for x in streets._polygons(g) if x.area > 1e-6]
    return out


def beyond(found: list, nearby: list[Region]):
    """The pieces as the regions nearby draw them (drawn: each region cuts the same pieces at its own box, so this one
    knows where its neighbour's hedge carries on past their seam, and where its sliver of a piece came to nothing)."""
    out = []
    for r in nearby:
        box = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
        out += drawn([p for p in found if p.intersects(box)], r)
    return shapely.union_all(out) if out else shapely.Polygon()


def _rim(top: trimesh.Trimesh, region: Region, past_box) -> tuple[np.ndarray, np.ndarray]:
    """(the top's outline as directed edges, the top on the left of each; the top face each bounds), but where it runs along the box and the
    hedge carries on past it (`past_box`: beyond()). A piece's own edge can lie on a seam (the grid of blocks, shrunk,
    puts edges on whole half metres), and a piece can reach past the box by too little for the neighbour to draw: walled, as
    at the world's edge."""
    tv = np.asarray(top.vertices)
    edges = np.asarray(top.edges)
    _, inverse, counts = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True, return_counts=True)
    once = counts[inverse.ravel()] == 1
    rim, face = edges[once], np.asarray(top.edges_face)[once]
    if not len(rim) or past_box is None or past_box.is_empty:
        return rim, face
    origin = np.array([region.origin_e, region.origin_n])
    a, b = tv[rim[:, 0], :2] + origin, tv[rim[:, 1], :2] + origin
    along = np.zeros(len(rim), bool)
    for axis, value in ((0, region.min_e), (0, region.max_e), (1, region.min_n), (1, region.max_n)):
        along |= (np.abs(a[:, axis] - value) < EDGE_TOL_M) & (np.abs(b[:, axis] - value) < EDGE_TOL_M)
    d = b - a
    out = np.column_stack([d[:, 1], -d[:, 0]]) / np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    past = shapely.points((a + b) / 2 + ACROSS_M * out)  # just over the box's edge, on the neighbour's side
    walled = ~(along & shapely.contains(past_box, past))
    return rim[walled], face[walled]


def hedge_meshes(polys: list, region: Region, surface, hs: Heights, past_box=None) -> list[trimesh.Trimesh]:
    """The drawn pieces' tops and walls in M_hedge, one mesh per TILE_M tile (by each top face's middle; a wall goes
    with the top face it bounds). past_box:
    beyond() (_rim)."""
    if not polys:
        return []
    verts, faces = streets.conform(shapely.MultiPolygon(polys), region, cdt=True)
    if not len(faces):
        return []
    ground = np.asarray(surface.sample(verts[:, 0], verts[:, 1]), dtype=float)
    x, y = region.to_local(verts[:, 0], verts[:, 1])
    top = streets._merged(trimesh.Trimesh(np.column_stack([x, y, ground + hs.at(verts[:, 0], verts[:, 1])]),
                                          faces, process=False))[0]
    tf = streets._welded(top, region)
    top = trimesh.Trimesh(top.vertices, tf[streets._whole(tf)], process=False)
    tv, tf = np.asarray(top.vertices), np.asarray(top.faces)
    rim, rim_face = _rim(top, region, past_box)
    origin = np.array([region.origin_e, region.origin_n])

    def tile(xy):
        return np.floor((xy + origin) / TILE_M).astype(np.int64)
    top_tile = tile(tv[tf, :2].mean(axis=1))
    top_uv = streets._planar_uv(tv[:, :2], region, MATERIAL)
    walls = None
    wall_tile = np.empty((0, 2), np.int64)
    if len(rim):
        sv, sf, suv = streets._skirt(tv, rim, region, surface, below=SINK_M)
        k = len(sv) // 2  # upper then lower; v: metres up from the wall's foot
        suv = suv.copy()
        suv[:k, 1], suv[k:, 1] = sv[:k, 2] - sv[k:, 2], 0.0
        walls = (sv, sf, suv)
        wall_tile = np.vstack([top_tile[rim_face], top_tile[rim_face]])  # faces j, j + len(rim): rim edge j's quad
    out = []
    for t in np.unique(np.vstack([top_tile, wall_tile]), axis=0):
        parts = [(tv, tf[(top_tile == t).all(axis=1)], top_uv)]
        if walls is not None:
            parts.append((walls[0], walls[1][(wall_tile == t).all(axis=1)], walls[2]))
        mesh = streets._drawn(streets._compact(parts), MATERIAL)
        if mesh is not None:
            out.append(mesh)
    return out


def build(region: Region, ways: list[Way], roads: list[Way], buildings: list[Way], clear, surface,
          nearby: list[Region] = ()) -> tuple[list[trimesh.Trimesh], dict, list]:
    """(hedges.glb's meshes, the manifest's counts: pieces drawn and their area, what parked cars keep off: each piece
    as found over the window, grown by COVER_M); nothing without vegetation tops.
    ways: the region's OSM (their barrier=hedge lines); roads: the drawn roads; buildings: every building near;
    clear: what trunks keep off, decks too; surface: the drawn ground; nearby: the regions within WINDOW_M (their
    rasters and how they draw the pieces)."""
    win = read_window(region, nearby)
    if win is None:
        return [], {}, []
    low, veg = low_cells(win, [w.line() for w in ways if w.tags.get("barrier") == "hedge"])
    found = pieces(win, low, keep_out(region, roads, buildings, clear))
    polys = drawn(found, region)
    counts = {"pieces": len(polys), "area_m2": round(float(sum(p.area for p in polys)), 1)}
    cover = [p.buffer(COVER_M) for p in found]  # 8 segments a quarter circle: its chords fall 0.5 mm short of COVER_M
    return hedge_meshes(polys, region, surface, heights(win, low, veg), beyond(found, nearby)), counts, cover
