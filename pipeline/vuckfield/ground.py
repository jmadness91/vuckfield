"""The ground's colour (ground batch): what tints the one grass texture over all open ground, per terrain vertex.

glTF's COLOR_0 multiplies the base colour (Unreal's glTF material and Blender's importer both do). The grass texture
(textures.py, "grass") has no variation wider than a tuft, so nothing in it can be seen repeating from the air; all
the ground's larger variation is here, a function of BNG position alone, so two regions colour a seam's vertices
alike, and the surround (surround.py) its own:
- land cover from OSM (the raw download, not shifted: both regions read the same polygons): woods (natural=wood,
  landuse=forest) a leaf-litter brown, scrub and heath a darker green, meadows, farmland and grassland a yellower
  green (textures.COVERS);
- the LIDAR's canopy (first return over MIN_CANOPY_M off the buildings, as trees.py finds crowns), so the ground
  agrees with the trees drawn: a wood's floor is leaf litter only deep in its canopy (#107: canopy dense over tens
  of metres, as a copse's), rough grass (scrub) in its clearings, at its edges and under a belt of
  trees (light comes in from the side: grass grows); canopy dense over tens of metres past the town is woodland floor
  too (copses OSM does not map); grass under any crown a little darker (CROWN_SHADE), not the litter (the engine
  shades the floor under its crowns: twice was near black);
- elsewhere, lawn in the town (urban land use, parks and playing fields, schools, churchyards; and within BUILT_M of
  any building: gardens), and countryside past it: pasture from lawn-green to meadow in field-sized patches
  (FIELD_OCTAVES), as the surround draws all the land round the world, so a region's rural edge meets it unseen;
- rasterised on a 2 m BNG grid and softened (SOFT_M), so an edge blends over a few metres;
- noise: brightness, +- textures.GROUND_VARY, over three scales (OCTAVES, 7 to 80 m), and patches of drier, yellower
  grass (DRY_OCTAVES) on lawns and meadows, less on scrub, none in woods;
- at the world's outer edge (not a seam), the last EDGE_FADE_M blend into the countryside as the surround's finest
  ring can draw it (no noise under EDGE_WL), so the two meet without a step: the ring's vertices are 25 m apart and
  could not follow a wood's edge or 7 m noise along the line. Trees stop at the edge too.
On the regions' outline the surround takes the regions' own colours (surround.py).
A seam's two regions read the same polygons: each reads its own OSM download and its neighbours' (a multipolygon
whose members one download lacks is whole in the other's: town-centre lacked two woods west-park has). And the same
trees: past its own LIDAR a region reads its neighbours' (#107: the dense canopy's blur reaches 32 m past a seam;
the LIDAR reaches 64 m past a region's box, but nursery-lane's cached DTM only 10 m).
The tarmac's wear (#127, tarmac_colours) is here too: its vertex colours, by place alone, as the ground's noise.
And the grass near the player (#159, Ground.grass): its density and length per terrain vertex, from the same covers.
"""
from __future__ import annotations

import math

import numpy as np
import shapely

from . import photos, textures, trees

CELL_M = 2.0      # the land-cover raster: a BNG grid whose points are the terrain's vertices (every region's is 2 m)
SOFT_M = 2.5      # its softening (Gaussian sigma): a wood's edge blends over about 2 x this either side
MARGIN_M = 96.0   # the raster reaches this far past the box asked for (a region's apron, its blur), so a seam's
                  # vertices read the same raster in both regions
# Land cover by OSM tag. Where covers overlap, the first in PRIORITY wins; then the town's lawn; the rest countryside.
COVER_TAGS = {("natural", "wood"): "wood", ("landuse", "forest"): "wood",
              ("natural", "scrub"): "scrub", ("natural", "heath"): "scrub",
              ("landuse", "meadow"): "meadow", ("landuse", "farmland"): "meadow", ("natural", "grassland"): "meadow",
              ("landuse", "orchard"): "meadow"}
PRIORITY = ("wood", "scrub", "meadow")
COVER_NAMES = ("lawn", *PRIORITY, "countryside")  # Ground.raw_shares' covers, in its order (Ground.cover_at)
# The town: its open ground is lawn (gardens, verges, parks, playing fields, churchyards, building sites since built).
TOWN_TAGS = {"landuse": {"residential", "commercial", "retail", "industrial", "construction", "cemetery", "allotments",
                         "grass", "village_green", "religious", "education", "garages", "railway", "brownfield",
                         "recreation_ground"},  # #171: playing fields, as leisure's are
             "leisure": {"park", "recreation_ground", "pitch", "playground", "garden", "golf_course", "sports_centre",
                         "common", "track", "bowling_green"},
             "amenity": {"school", "college", "hospital", "grave_yard", "place_of_worship", "parking",
                         "community_centre", "university", "kindergarten"}}
BUILT_M = 30.0  # and as far as this from any building (gardens round a house in the country)
TOWN_SHARE = 0.5  # a point whose lawn has this share or more is in the town (Ground.in_town: its paths sealed, #127)
CANOPY_SOFT_M, CANOPY_DENSE_M = 3.0, 8.0  # the canopy's share round a point (Gaussian sigma), near and over a copse
DENSE_FROM, DENSE_TO = 0.6, 0.9  # canopy share over CANOPY_DENSE_M: woodland floor from this to all (an unmapped
                                 # copse's; a mapped wood's litter, #107: a belt of trees 12 m wide reaches 0.54, so
                                 # litter starts in belts about 14 m wide)
CROWN_SHADE = 0.12    # grass under a full canopy this much darker (not leaf litter)
DRYING = {"lawn": 1.0, "meadow": 1.0, "scrub": 0.5, "wood": 0.0}  # how far each cover's grass dries (DRY_MAX of it)
# (wavelength m, weight): brightness; dryness; the surround's fields (lawn-green pasture to meadow)
OCTAVES = ((7.0, 0.2), (22.0, 0.35), (80.0, 0.45))
DRY_OCTAVES = ((30.0, 0.5), (110.0, 0.5))
FIELD_OCTAVES = ((260.0, 0.6), (700.0, 0.4))
WEAR_OCTAVES = ((4.0, 0.25), (15.0, 0.4), (60.0, 0.35))  # the tarmac's wear (#127, tarmac_colours)
SEEDS = {"bright": 11, "dry": 23, "field": 37, "wear": 41, "footway": 43}
EDGE_FADE_M = 30.0  # the world's outer edge: blended into the countryside over this far in
EDGE_WL = 50.0      # with no noise shorter than this (two of surround.RINGS[0]'s 25 m cells; a test holds them alike)
# Grass near the player (#159): the terrain's TEXCOORD_1, which Unreal's PCG scatter reads where its rays hit the
# ground: u the grass's density (a share of the most the scatter draws a square metre), v its length (0 a mown lawn,
# 1 long meadow grass), each cover's (density, length); the countryside's from grazed pasture to meadow by its fields
GRASS = {"lawn": (1.0, 0.15), "wood": (0.1, 0.5), "scrub": (0.6, 0.8), "meadow": (1.0, 1.0)}
PASTURE = (1.0, 0.4)
CROWN_THIN = 0.5  # grass under a full canopy this much thinner (the leaf litter's, sparse already, not again)
# None under what is drawn over the ground (roads, paving, front steps, buildings, water, rail, parked cars): the
# terrain runs on under them, and the scatter's ray reads TEXCOORD_1 interpolated over the terrain triangle it hits,
# 2.83 m across, wider than a path. So every corner of a triangle that touches them has none: a vertex has none when
# they touch AROUND, the six triangles round it (in cells: the grid's cells split on the SW-NE diagonal, as
# meshes.TerrainSurface's), a test of the point alone, which both regions at a seam make alike.
AROUND = ((1, 0), (1, 1), (0, 1), (-1, 0), (-1, -1), (0, -1))


def cover_of(tags: dict) -> str | None:
    """The land cover an OSM area's tags give: one of PRIORITY, "town" (lawn), or None."""
    for (k, v), cover in COVER_TAGS.items():
        if tags.get(k) == v:
            return cover
    if any(tags.get(k) in vs for k, vs in TOWN_TAGS.items()):
        return "town"
    return None


def _hash(ix: np.ndarray, iy: np.ndarray, seed: int) -> np.ndarray:
    """A lattice point's value in [0, 1): integer hashing (splitmix64's finaliser), the same on every machine."""
    with np.errstate(over="ignore"):
        h = (ix.astype(np.int64).view(np.uint64) * np.uint64(0x9E3779B97F4A7C15)
             ^ iy.astype(np.int64).view(np.uint64) * np.uint64(0xC2B2AE3D27D4EB4F)
             ^ np.uint64(seed) * np.uint64(0x165667B19E3779F9))
        h = (h ^ (h >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        h = h ^ (h >> np.uint64(31))
    return (h >> np.uint64(11)).astype(np.float64) / float(2 ** 53)


def _value(e: np.ndarray, n: np.ndarray, wavelength: float, seed: int) -> np.ndarray:
    """Value noise in [0, 1): random values on a square lattice `wavelength` apart in BNG, smoothly interpolated."""
    x, y = np.asarray(e, np.float64) / wavelength, np.asarray(n, np.float64) / wavelength
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(e, n, octaves, seed: int, min_wl: float = 0.0) -> np.ndarray:
    """Octaves of value noise, each its own seed and its lattice turned by its own angle (a lattice's rows and
    columns show in value noise; turned, no two octaves' line up), weighted: about 0 (-1 .. 1), deterministic in BNG.
    min_wl: octaves shorter than this are left out (not reweighted): what a mesh with vertices min_wl / 2 apart can
    carry without aliasing (the surround's rings)."""
    e, n = np.asarray(e, np.float64), np.asarray(n, np.float64)
    total = sum(w for _, w in octaves)
    out = np.zeros(np.broadcast(e, n).shape)
    for k, (wl, w) in enumerate(octaves):
        if wl < min_wl:
            continue
        t = np.radians(23.0 + 41.0 * k + 7.0 * seed)
        c, s = np.cos(t), np.sin(t)
        out = out + w * (2 * _value(c * e - s * n, s * e + c * n, wl, seed * 101 + k) - 1)
    return out / total


def brightness(e, n, min_wl: float = 0.0) -> np.ndarray:
    """1 +- textures.GROUND_VARY: the octaves' sum, its spread (about 0.3) stretched to the full range."""
    return 1 + textures.GROUND_VARY * np.clip(2.5 * fbm(e, n, OCTAVES, SEEDS["bright"], min_wl), -1, 1)


def dryness(e, n, min_wl: float = 0.0) -> np.ndarray:
    """0 .. 1: patches where grass has dried, about a third of the ground."""
    return np.clip(fbm(e, n, DRY_OCTAVES, SEEDS["dry"], min_wl) / 0.3, 0, 1)


def _lin(rgb) -> np.ndarray:
    return photos._srgb_to_linear(np.asarray(rgb, np.float64) / 255)


def to_colour0(tint_linear: np.ndarray) -> np.ndarray:
    """(k, 3) linear colours -> (k, 4) uint8 COLOR_0 (linear, as glTF's is): each over the grass texture's mean."""
    c = np.clip(tint_linear / _lin(photos.GRASS_MEAN), 0, 1)
    return np.column_stack([np.round(c * 255).astype(np.uint8), np.full(len(c), 255, np.uint8)])


def _tint(shares: np.ndarray, e, n, min_wl: float = 0.0) -> np.ndarray:
    """(k, 3) linear colours of ground whose cover shares are `shares` (k, 4: lawn, wood, scrub, meadow)."""
    names = ("lawn", *PRIORITY)
    base = shares @ np.stack([_lin(textures.COVERS[c]) for c in names])
    dry = dryness(e, n, min_wl) * textures.DRY_MAX * (shares @ np.array([DRYING[c] for c in names]))
    base = base * (1 - dry[:, None]) + _lin(textures.DRY)[None, :] * dry[:, None]
    return base * brightness(e, n, min_wl)[:, None]


def field(e, n, min_wl: float = 0.0) -> np.ndarray:
    """0 (lawn-green pasture) .. 1 (meadow): the countryside's fields, in patches a few hundred metres across."""
    return np.clip(0.5 + 0.9 * fbm(e, n, FIELD_OCTAVES, SEEDS["field"], min_wl), 0, 1)


class Ground:
    """Land cover over a BNG box (and MARGIN_M round it) from OSM areas (osm.read_areas(..., wanted): covers, the
    town's land use and buildings), as softened shares on CELL_M grid points at whole multiples of CELL_M: each of
    PRIORITY, the town (lawn), and the countryside (the rest)."""

    def __init__(self, areas: list, box: tuple[float, float, float, float], canopy=None, world=None):
        """canopy(E, N) -> heights of vegetation over the ground at 1 m points (canopy_from), or None: no LIDAR.
        world: the world's regions round the box (a BNG geometry, their boxes' union), or None: no outer edge."""
        w, s, e, n = box
        self.e0 = np.floor((w - MARGIN_M) / CELL_M) * CELL_M
        self.n0 = np.floor((s - MARGIN_M) / CELL_M) * CELL_M
        cols = int(np.ceil((e + MARGIN_M - self.e0) / CELL_M)) + 1
        rows = int(np.ceil((n + MARGIN_M - self.n0) / CELL_M)) + 1
        E, N = np.meshgrid(self.e0 + CELL_M * np.arange(cols), self.n0 + CELL_M * np.arange(rows))
        reach = shapely.box(self.e0, self.n0, E[0, -1], N[-1, 0])
        taken = np.zeros(E.shape, bool)
        shares = []
        from scipy.ndimage import gaussian_filter
        for cover in (*PRIORITY, "town"):
            geoms = [shapely.make_valid(a.polygon()) for a in areas if cover_of(a.tags) == cover]
            if cover == "town":
                geoms += [shapely.make_valid(a.polygon()).buffer(BUILT_M, 4) for a in areas if "building" in a.tags]
            geom = shapely.union_all([g for g in geoms if g.intersects(reach)]) if geoms else shapely.Polygon()
            inside = np.zeros(E.shape, bool) if geom.is_empty else shapely.contains_xy(geom, E, N)
            mask = inside & ~taken
            taken |= inside
            shares.append(gaussian_filter(mask.astype(np.float64), SOFT_M / CELL_M, mode="nearest"))
        # lawn (the town's), PRIORITY's, then the countryside's: the rest
        S = np.stack([shares[-1], *shares[:-1], 1 - np.sum(shares, axis=0)], axis=-1)
        cover = np.zeros(E.shape)
        if canopy is not None:
            # each 2 m point's share of canopy, from the 1 m cells round it, then softened
            q = (-0.5, 0.5)
            veg = np.mean([canopy(E + dx, N + dy) >= trees.MIN_CANOPY_M for dx in q for dy in q], axis=0)
            built = [shapely.make_valid(a.polygon()).buffer(trees.BUILDING_BUFFER_M, 4) for a in areas
                     if "building" in a.tags]
            if built:
                veg = np.where(shapely.contains_xy(shapely.union_all(built), E, N), 0.0, veg)
            cover = gaussian_filter(veg, CANOPY_SOFT_M / CELL_M, mode="nearest")
            dense = np.clip((gaussian_filter(veg, CANOPY_DENSE_M / CELL_M, mode="nearest") - DENSE_FROM)
                            / (DENSE_TO - DENSE_FROM), 0, 1)
            w, sc = 1, 1 + PRIORITY.index("scrub")
            # leaf litter only where the canopy is dense over tens of metres (#107): a belt of trees' floor, a wood's
            # edge or a clearing has light from the side and grows grass (by the Uck, sunlit litter under a tree row
            # read as sand). The canopy right overhead (WOOD_FLOOR_AT, D92) added little past this: the litter moved
            # by 0.14 at most on real data (a few points a region), 0.09 in a 6-8 m gap
            S[..., sc] += S[..., w] * (1 - dense)   # a mapped wood's clearings and edges: rough grass
            S[..., w] *= dense
            dense = dense * (1 - S[..., 0])         # a copse past the town: woodland floor, whatever is mapped
            S = S * (1 - dense[..., None])          # (in the town, a garden's trees and its sheds' roofs alike)
            S[..., w] += dense
        edge = np.zeros(E.shape)
        if world is not None:  # how far into the edge's blend: 1 on the world's outer edge, 0 from EDGE_FADE_M in
            d = shapely.distance(world.boundary, shapely.points(E, N))
            t = np.clip(1 - d / EDGE_FADE_M, 0, 1)
            edge = t * t * (3 - 2 * t)
        self.shares = np.concatenate([S, cover[..., None], edge[..., None]], axis=-1)  # and the canopy, the edge

    def cover_shares(self, e, n) -> np.ndarray:
        """(k, 4) shares of lawn, wood, scrub, meadow at points (bilinear; exact at the grid's points), the
        countryside's share split between lawn and meadow by its fields."""
        raw = self.raw_shares(e, n)[:, :-2]
        t = field(np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel())
        out = raw[:, :-1].copy()
        out[:, 0] += raw[:, -1] * (1 - t)
        out[:, 1 + PRIORITY.index("meadow")] += raw[:, -1] * t
        return out

    def raw_shares(self, e, n) -> np.ndarray:
        """(k, 7) shares of the town's lawn, wood, scrub, meadow and the countryside at points, then the canopy's
        share there and the world edge's blend (0 .. 1 each, not part of the sum)."""
        e, n = np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel()
        rows, cols = self.shares.shape[:2]
        fx = np.clip((e - self.e0) / CELL_M, 0, cols - 1.000001)
        fy = np.clip((n - self.n0) / CELL_M, 0, rows - 1.000001)
        j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
        fx, fy = (fx - j)[:, None], (fy - i)[:, None]
        S = self.shares
        return ((S[i, j] * (1 - fx) + S[i, j + 1] * fx) * (1 - fy)
                + (S[i + 1, j] * (1 - fx) + S[i + 1, j + 1] * fx) * fy)

    def cover_at(self, e, n) -> tuple[np.ndarray, np.ndarray]:
        """Each point's land cover and the canopy's share over it (0 .. 1), for the trees' context (#158, town's
        trees.json field): the cover with the largest share there (raw_shares, softened; COVER_NAMES: lawn is the
        town's, countryside the fields past it), as a name."""
        raw = self.raw_shares(e, n)
        return np.array(COVER_NAMES)[raw[:, :len(COVER_NAMES)].argmax(axis=1)], raw[:, len(COVER_NAMES)]

    def in_town(self, e, n) -> np.ndarray:
        """Whether points are in the town: its lawn's share (raw_shares, softened; a mapped wood, scrub or meadow in
        it is not) at least TOWN_SHARE. Where an untagged path runs out of it, it is unsealed (streets.paved_by,
        #127). A method, so a street plan that holds it can be pickled (tools/street_ground.py)."""
        return self.raw_shares(e, n)[:, 0] >= TOWN_SHARE

    def colours(self, e, n) -> np.ndarray:
        """(k, 4) uint8 COLOR_0 at BNG points."""
        e, n = np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel()
        raw = self.raw_shares(e, n)
        shares = self.cover_shares(e, n)
        # grass under a crown (thinner); not the leaf litter, which the engine shades under its crowns (#107)
        shade = 1 - CROWN_SHADE * raw[:, -2] * (1 - shares[:, 1 + PRIORITY.index("wood")])
        tint = _tint(shares, e, n) * shade[:, None]
        edge = raw[:, -1:]
        if edge.any():
            tint = tint * (1 - edge) + _countryside_tint(e, n, EDGE_WL) * edge
        return to_colour0(tint)

    def grass(self, e, n, drawn=None, cell_m: float = 0.0) -> np.ndarray:
        """(k, 2) float32 TEXCOORD_1 at BNG points (#159): the grass's density and length (GRASS), 0 .. 1 each, by the
        covers' shares (raw_shares: the town's lawn mown, the countryside's pasture to meadow by its fields), thinner
        under a crown (CROWN_THIN); none at a vertex of the terrain's grid (cells cell_m a side) whose triangles
        (AROUND) touch `drawn` (a BNG geometry: what is drawn over the ground)."""
        e, n = np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel()
        raw = self.raw_shares(e, n)
        t = field(e, n)[:, None]
        country = np.array(PASTURE) * (1 - t) + np.array(GRASS["meadow"]) * t
        out = raw[:, :4] @ np.array([GRASS[c] for c in COVER_NAMES[:4]]) + raw[:, 4:5] * country
        out[:, 0] *= 1 - CROWN_THIN * raw[:, -2] * (1 - raw[:, 1 + PRIORITY.index("wood")])
        if drawn is not None and not drawn.is_empty:
            if cell_m <= 0:
                raise ValueError("what is drawn over the ground needs the terrain's cell size")
            shapely.prepare(drawn)
            # only a vertex within the farthest corner of its triangles can have one touch it
            k = np.flatnonzero(shapely.dwithin(drawn, shapely.points(e, n), cell_m * math.sqrt(2) * (1 + 1e-9)))
            hexes = shapely.polygons(np.column_stack([e[k], n[k]])[:, None, :] + np.array(AROUND) * cell_m)
            out[k[shapely.intersects(drawn, hexes)]] = 0.0
        return np.clip(out, 0, 1).astype(np.float32)


def _countryside_tint(e, n, min_wl: float = 0.0) -> np.ndarray:
    e, n = np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel()
    t = field(e, n, min_wl)
    shares = np.zeros((len(e), 1 + len(PRIORITY)))
    shares[:, 0], shares[:, 1 + PRIORITY.index("meadow")] = 1 - t, t
    return _tint(shares, e, n, min_wl)


def countryside(e, n, min_wl: float = 0.0) -> np.ndarray:
    """(k, 4) uint8 COLOR_0 past the regions (the surround): pasture from lawn-green to meadow in field-sized patches,
    with the regions' noise; min_wl as fbm's (a ring's vertices are its cell apart)."""
    return to_colour0(_countryside_tint(e, n, min_wl))


def tarmac_colours(e, n) -> np.ndarray:
    """(k, 4) uint8 COLOR_0 of tarmac at BNG points (#127): its wear, in patches from a few metres to a street's length
    (WEAR_OCTAVES), from 1 (the texture's mean, photos.TARMAC_MEAN: dusty, aged) down to 1 - 2 x textures.TARMAC_VARY
    (newer, darker surface); a function of place alone, so a seam's two sides match."""
    return _worn(e, n, textures.TARMAC_VARY, SEEDS["wear"])


def footway_colours(e, n) -> np.ndarray:
    """(k, 4) uint8 COLOR_0 of a footway's asphalt at BNG points (#127 step 2): worn as the tarmac is, in patches of
    its own (another seed: a road's patch stops at its kerb), from 1 down to 1 - 2 x textures.FOOTWAY_VARY."""
    return _worn(e, n, textures.FOOTWAY_VARY, SEEDS["footway"])


def _worn(e, n, vary: float, seed: int) -> np.ndarray:
    e, n = np.asarray(e, np.float64).ravel(), np.asarray(n, np.float64).ravel()
    w = np.clip(2.5 * fbm(e, n, WEAR_OCTAVES, seed), -1, 1)
    c = 1 - vary * (1 - w)
    return np.column_stack([np.repeat(np.round(c * 255).astype(np.uint8)[:, None], 3, axis=1),
                            np.full(len(c), 255, np.uint8)])


WORN = {"M_tarmac": tarmac_colours, "M_footway": footway_colours,
        "M_car_park": tarmac_colours}  # material -> its wear (`wear`); a car park's is its aisles' (#177)


def wear(parts: list, region) -> None:
    """Give every tarmac, car park and footway mesh of `parts` (glTF y-up, local to `region`) its wear's vertex colours
    (WORN)."""
    for m in parts:
        worn = WORN.get(getattr(getattr(m.visual, "material", None), "name", ""))
        if worn is not None and len(m.vertices):
            v = np.asarray(m.vertices)
            m.visual.vertex_attributes["color"] = worn(v[:, 0] + region.origin_e, region.origin_n - v[:, 2])


def wanted(tags: dict) -> bool:
    """The OSM areas Ground reads (osm.read_areas): covers, the town's land use, buildings."""
    return cover_of(tags) is not None or "building" in tags


def _inside(t, e, n) -> np.ndarray:
    """Whether a Terrain's cells reach round each point (not its edge's value carried on)."""
    rows, cols = t.h.shape
    return ((e >= t.west + t.res / 2) & (e <= t.west + (cols - 0.5) * t.res)
            & (n <= t.north - t.res / 2) & (n >= t.north - (rows - 0.5) * t.res))


def canopy_from(dtm, dsm_first, others=()):
    """canopy(E, N) for Ground: the first return's height over the ground (trees.py's canopy height model). others:
    neighbours' (dtm, dsm_first), read where this region's LIDAR does not reach (#107: the dense canopy's blur reaches
    32 m past a seam, nursery-lane's cached DTM 10 m; both sides of a seam must see the same trees). Past every tile,
    this region's edge value carried on, as before (the world's outer edge, inside its blend)."""
    tiles = [(dtm, dsm_first), *others]

    def canopy(e, n):
        e, n = np.broadcast_arrays(np.asarray(e, np.float64), np.asarray(n, np.float64))
        out = dsm_first.sample(e, n) - dtm.sample(e, n)  # past every tile: as before, its edge carried on
        todo = np.ones(e.shape, bool)
        for d, s in tiles:
            k = todo & _inside(d, e, n) & _inside(s, e, n)
            if k.any():
                out[k] = s.sample(e[k], n[k]) - d.sample(e[k], n[k])
                todo &= ~k
        return out
    return canopy


def for_region(region, path=None, dtm=None, dsm_first=None) -> Ground:
    """A region's Ground from its OSM download (`path`, default sources.fetch_osm's) and its neighbours' (within
    MARGIN_M: what reaches its raster), the world's regions round it (its outer edge) and, given them, its LIDAR
    (Terrains; default: from the cache, as its build reads them) and its neighbours' past it."""
    from . import osm, sources, world
    from .terrain import Terrain
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region)) if dtm is None else dtm
    dsm_first = Terrain.from_geotiff(sources.fetch_dsm_first(region)) if dsm_first is None else dsm_first
    near = world.nearby_regions(region, MARGIN_M)
    areas = osm.read_areas(path or sources.fetch_osm(region), wanted)
    for r in near:
        areas += osm.read_areas(sources.fetch_osm(r), wanted)
    others = [(Terrain.from_geotiff(sources.fetch_dtm(r)), Terrain.from_geotiff(sources.fetch_dsm_first(r)))
              for r in near]
    in_world = world.WORLD_FILE.exists() and region.id in world.load_definition()["regions"]
    boxes = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in [region, *near]])
    return Ground(areas, (region.min_e, region.min_n, region.max_e, region.max_n),
                  canopy_from(dtm, dsm_first, others), world=boxes if in_world else None)  # alone: no surround
