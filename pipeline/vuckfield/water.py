"""Rivers, streams and ponds: a water surface where OSM maps water, at the level the LIDAR shows.

LIDAR does not see through water, so the DTM across a river channel is the water surface: flat, and
lowest across the channel. For each OSM waterway line, the level every STEP_M is a low percentile of the
drawn ground across the channel (the minimum is bank noise, 0.3-0.5 m too low); the best never-rising
curve through those (isotonic regression) is the level, so weirs become steps and no single low reading
drags the rest of the river down. Lines drawn against the slope are reversed. Ponds and reservoirs with no
waterway get one flat level.

The outline is the OSM water areas (natural=water, waterway=riverbank, reservoirs and basins) plus each
waterway line widened to its width (tag, or a default by kind), so streams without a mapped area still
show. The surface is meshed on the terrain's grid so it can follow the river's fall, sits LIFT_M above the
level (the drawn ground at the waterline is the level itself) and has no collision in Unreal.
"""
from __future__ import annotations

import math

import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Polygon, box
from scipy import ndimage
from shapely.ops import unary_union

from . import meshes
from .osm import Way
from .region import Region

STEP_M = 2.0
LIFT_M = 0.15            # above the level: the drawn 2 m ground is not perfectly flat across the channel
LEVEL_PERCENTILE = 25
MEDIAN_STATIONS = 5      # a one-off deep hole (a pool, a LIDAR void) must not set the level for the reach
REVERSE_M = 0.3          # a line whose end is this much higher than its start is drawn against the flow
SEARCH_M = 30.0  # outline pieces take the level of the nearest waterway within this distance
WIDTH_M = {"river": 6.0, "canal": 6.0, "stream": 2.0, "ditch": 1.0, "drain": 1.0}
AREA_TAGS = (("natural", "water"), ("waterway", "riverbank"), ("landuse", "reservoir"), ("landuse", "basin"))


def is_area(way: Way) -> bool:
    return way.closed and any(way.tags.get(k) == v for k, v in AREA_TAGS)


def width(way: Way) -> float | None:
    w = way.tags.get("width")
    if w:
        try:
            return float(w.split()[0])
        except ValueError:
            pass
    return WIDTH_M.get(way.tags.get("waterway", ""))


def _non_increasing(y: np.ndarray) -> np.ndarray:
    """Least-squares non-increasing fit (pool adjacent violators)."""
    blocks: list[list[float]] = []  # [mean, weight]
    for v in y:
        blocks.append([float(v), 1.0])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            m2, w2 = blocks.pop()
            m1, w1 = blocks.pop()
            blocks.append([(m1 * w1 + m2 * w2) / (w1 + w2), w1 + w2])
    return np.concatenate([np.full(int(w), m) for m, w in blocks])


class Profile:
    """Water level along one waterway, falling (never rising) in its direction of flow."""

    def __init__(self, line: LineString, half_width: float, surface):
        raw = self._raw(line, half_width, surface)
        if raw[-1] > raw[0] + REVERSE_M:  # drawn uphill: flow runs the other way
            line = LineString(list(line.coords)[::-1])
            raw = self._raw(line, half_width, surface)
        self.line = line
        self.c = np.arange(0.0, line.length + STEP_M / 2, STEP_M)
        self.z = _non_increasing(ndimage.median_filter(raw, size=MEDIAN_STATIONS, mode="nearest"))

    @staticmethod
    def _raw(line: LineString, half_width: float, surface) -> np.ndarray:
        levels = []
        for c in np.arange(0.0, line.length + STEP_M / 2, STEP_M):
            p = line.interpolate(min(c, line.length))
            a, b = line.interpolate(max(c - 0.5, 0)), line.interpolate(min(c + 0.5, line.length))
            t = np.array([b.x - a.x, b.y - a.y])
            t = t / (np.linalg.norm(t) or 1.0)
            offs = np.linspace(-1, 1, 9) * max(half_width, 1.0)
            levels.append(float(np.percentile(surface.sample(p.x - offs * t[1], p.y + offs * t[0]), LEVEL_PERCENTILE)))
        return np.array(levels)

    def at(self, e, n) -> np.ndarray:
        c = shapely.line_locate_point(self.line, shapely.points(np.asarray(e, float), np.asarray(n, float)))
        return np.interp(c, self.c, self.z)


def build(region: Region, ways: list[Way], surface, beyond=None) -> tuple[list[Polygon], list[Profile], list]:
    """Water outline pieces clipped to the region, the waterway profiles, and flat-level areas. beyond
    (meshes.GroundBeyond): profiles are fitted on the LIDAR up to its reach past the region and no further; the
    drawn surface only repeats its edge out there, which once floated west-park's River Uck 1.5 m and stepped it
    1.4 m at the seam."""
    bbox = box(region.min_e, region.min_n, region.max_e, region.max_n)
    lines = [w for w in ways if width(w) is not None and "waterway" in w.tags and not w.closed
             and w.line().intersects(bbox)]
    areas = [w for w in ways if is_area(w) and w.polygon().is_valid and w.polygon().intersects(bbox)]
    profiles = []
    for w in lines:
        line = w.line() if beyond is None else w.line().intersection(beyond.extent())
        for part in getattr(line, "geoms", [line]):
            if isinstance(part, LineString) and part.length > 2 * STEP_M:
                profiles.append(Profile(part, width(w) / 2, beyond if beyond is not None else surface))
    flats = []  # (polygon, level): water areas no waterway runs through (ponds, reservoirs)
    for a in areas:
        poly = a.polygon()
        if not any(p.line.intersects(poly) for p in profiles):
            inside = _grid_points(poly.intersection(bbox), 1.0)
            if len(inside):
                flats.append((poly, float(np.percentile(surface.sample(inside[:, 0], inside[:, 1]), 10))))
    outline = unary_union([a.polygon() for a in areas] + [w.line().buffer(width(w) / 2) for w in lines])
    pieces = [g for g in _polygons(outline.intersection(bbox)) if g.area > 0.5]
    return pieces, profiles, flats


def level(e: np.ndarray, n: np.ndarray, profiles: list[Profile], flats: list, surface) -> np.ndarray:
    e, n = np.asarray(e, float), np.asarray(n, float)
    z = np.asarray(surface.sample(e, n), float).copy()
    best = np.full(e.shape, np.inf)
    pts = shapely.points(e, n)
    for p in profiles:  # nearest waterway within SEARCH_M sets the level
        d = shapely.distance(p.line, pts)
        use = (d < best) & (d < SEARCH_M)
        if use.any():
            z[use] = p.at(e[use], n[use])
            best[use] = d[use]
    for poly, flat in flats:  # a pond keeps its own level even beside a river
        z[shapely.intersects_xy(poly, e, n)] = flat  # includes its outline: no lip of river level round the edge
    return z


def water_mesh(region: Region, pieces: list[Polygon], profiles: list[Profile], flats: list, surface,
               spacing: float) -> trimesh.Trimesh | None:
    """Triangulate the outline cut into grid cells, so the surface can bend with the river's fall."""
    verts, faces, off = [], [], 0
    for piece in pieces:
        minx, miny, maxx, maxy = piece.bounds
        x0 = math.floor((minx - region.min_e) / spacing) * spacing + region.min_e
        y0 = math.floor((miny - region.min_n) / spacing) * spacing + region.min_n
        for gx in np.arange(x0, maxx, spacing):
            for gy in np.arange(y0, maxy, spacing):
                for cell in _polygons(piece.intersection(box(gx, gy, gx + spacing, gy + spacing))):
                    v2, f = trimesh.creation.triangulate_polygon(cell, engine="earcut")
                    v2 = np.asarray(v2, float)
                    verts.append(v2)
                    faces.append(np.asarray(f, int) + off)
                    off += len(v2)
    if not verts:
        return None
    v2 = np.vstack(verts)
    z = level(v2[:, 0], v2[:, 1], profiles, flats, surface) + LIFT_M
    x, y = region.to_local(v2[:, 0], v2[:, 1])
    f = np.vstack(faces)
    v3 = np.column_stack([x, y, z])
    n = np.cross(v3[f[:, 1]] - v3[f[:, 0]], v3[f[:, 2]] - v3[f[:, 0]])
    f[n[:, 2] < 0] = f[n[:, 2] < 0][:, ::-1]  # face up
    return meshes._finish(trimesh.Trimesh(v3, f, process=False), "water", uv_m=np.column_stack([x, y]))


def _grid_points(poly, step: float) -> np.ndarray:
    if poly.is_empty:
        return np.empty((0, 2))
    minx, miny, maxx, maxy = poly.bounds
    xs, ys = np.meshgrid(np.arange(minx + step / 2, maxx, step), np.arange(miny + step / 2, maxy, step))
    xs, ys = xs.ravel(), ys.ravel()
    inside = shapely.contains_xy(poly, xs, ys)
    return np.column_stack([xs[inside], ys[inside]])


def _polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
