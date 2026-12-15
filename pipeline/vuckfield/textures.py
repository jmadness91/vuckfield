"""Seamlessly tiling textures. Deterministic, so rebuilds are byte-stable.

Each texture covers `tile_m` metres of surface (or (u, v) metres); meshes write UVs in metres / tile_m.
Walls, roofs, the ground's grass and the roads' tarmac are photographic where their CC0 set is in data/cache/textures
(D76, D87, the ground batch, #127; photos.py): base colour, normal map and occlusion-roughness-metallic, made by `maps`.
Everything else, and all of these in a build without the sets (CI), is procedural: a 256 px base colour generated
here, no licence questions, no binary assets in git. Water is flat-coloured with a generated normal map (its ripples,
NORMAL_ONLY). The ground's colour and the tarmac's wear are per vertex
(ground.py); `compact_uv` keeps every glb's UVs near 0. A build keeps the photographic maps it makes in DISK_CACHE.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import io
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import photos

SIZE = 256
PHOTO_PX = 1024  # a photographic wall tile (one bay by one storey): about 3 mm a pixel


@dataclass(frozen=True)
class Spec:
    tile_m: float | tuple[float, float]  # metres per repeat, or (across, up)
    roughness: float


BAY_M, STOREY_M, SHOP_BAND_M = 3.0, 2.7, 3.3
# Wall kinds (D76). Tile-hanging and weatherboarding cover the upper storeys over a ground storey of brick: their
# facade texture is CLAD_STOREYS + 1 storeys tall (the ground storey's brick at the bottom, cladding above it), so a
# wall the geometry counts three storeys on (a taller wing, a slope) is clad up to its eaves; sampled mirrored in v
# (MIRROR_V), so the plinth below the floor shows the ground storey's brick, not the cladding at the texture's top.
WALLS = ("brick_red", "brick_buff", "render", "render_cream", "tile_hung", "weatherboard")
UPPER = {"tile_hung": "brick_red", "weatherboard": "brick_red"}  # cladding -> the ground storey under it
CLAD_STOREYS = 3  # storeys of cladding in a clad facade's texture, over its ground storey
GROUND_WALLS = tuple(w for w in WALLS if w not in UPPER)
WALL_ROUGHNESS = {"brick_red": 0.85, "brick_buff": 0.85, "render": 0.9, "render_cream": 0.9, "tile_hung": 0.8,
                  "weatherboard": 0.75}


# Roofs (#95): each covering's tile is a whole number of courses up the slope (photos.KINDS: clay 20 of 110 mm, slate
# 11 of 200 mm); felt and sheet at the photograph's own scale, the sheet one photograph exactly (its ribs then wrap).
# UVs are metres along the eaves and up the slope from where its courses start (roofs._roof_uv, _course_origin): its
# eaves, or its ridge on a gable houses share (D106.1).
ROOF_TILE = {"roof_clay": (2.2, 2.2), "roof_slate": (2.2, 2.2), "roof_felt": (8.0, 8.0), "roof_metal": (2.5, 2.5)}
ROOF_ROUGHNESS = {"roof_clay": 0.75, "roof_slate": 0.72, "roof_felt": 0.9, "roof_metal": 0.5}  # as photos.KINDS' roofs
# Ridge and hip caps (roofs._caps): half-round tiles RIDGE_TILE_M long, u along the crease, v across one slope's half
# of the cap, 0 at the apex and RIDGE_CAP_M at its foot (one tile across: it never wraps there). Red clay over clay;
# dark grey (blue-black clay) over slate (owner's question open: red on some Victorian slate roofs).
RIDGE_TILE_M, RIDGE_CAP_M, RIDGE_BED_M = 0.45, 0.16, 0.025
RIDGES = {"roof_ridge_clay": "roof_clay", "roof_ridge_slate": "roof_slate"}  # cap -> the covering it is drawn over
RIDGE_COLOURS = {"roof_ridge_clay": (128, 62, 46), "roof_ridge_slate": (62, 64, 70)}


# Ground (ground batch, ground.py). All open ground is one grass texture, GRASS_TILE_M a repeat with nothing in it wider
# than a tuft (photos.Kind.flatten_m), tinted per vertex (glTF COLOR_0, which multiplies the base colour) by its land
# cover and by noise from a few metres to a hundred, so it neither tiles from the air nor reads as one lawn. COVERS:
# each land cover's colour (sRGB, as the walls' and roofs' are given); DRY: the colour the noise dries grass towards,
# by up to DRY_MAX (linear blend); GROUND_VARY: the noise's brightness, +-. The texture's mean is photos.GRASS_MEAN.
# The woods' floor (#107): dead leaves, as light as a lawn (they reflect about as much as grass) and warm; it was a
# darker olive (104, 88, 62), near black in Unreal's shade under a canopy.
GRASS_TILE_M = 1.4
COVERS = {"lawn": (80, 112, 54), "meadow": (94, 112, 56), "scrub": (70, 86, 48), "wood": (140, 100, 56)}
DRY, DRY_MAX, GROUND_VARY = (112, 112, 62), 0.25, 0.10
# Roads (#127): the carriageway's tarmac is one photographed asphalt, TARMAC_TILE_M a repeat (its set's own), flattened
# like the grass; the merged carriageway's UVs are planar in local metres (asphalt has no direction; a bridge span's
# ribbon keeps its own). Its wear is its vertex colours' (ground.tarmac_colours), a function of place: patches up to
# 2 x TARMAC_VARY darker than the texture's mean.
TARMAC_TILE_M = 2.0
TARMAC_VARY = 0.2
# Paved surfaces (#127 step 2), by the piece of streets' paving they cover: a footway's asphalt (worn as the tarmac
# is, by FOOTWAY_VARY: ground.footway_colours), concrete flags (450 mm, 6 x 6 a tile), an unsealed path. Their UVs
# are planar in local metres, as the tarmac's.
FOOTWAY_TILE_M, PAVING_TILE_M, PATH_TILE_M = 1.0, 2.7, 3.0
FOOTWAY_VARY = 0.12
PAVED = ("footway", "paving", "path")
# A house's drive (#172; its shape streets.drive_mesh's, #157/#174, its UVs planar in the world's phase): red clay
# pavers in a herringbone, DRIVE_TILE_M a repeat (its set's own); without the set, the same pavers' colour in
# stretcher bond, DRIVE_COURSES rows of DRIVE_UNITS a tile (175 x 58 mm, as photographed).
DRIVE_TILE_M = 1.75
DRIVE_COURSES, DRIVE_UNITS = 30, 10
# Surfaces drawn as one photograph a tile, at the scale photos.KINDS gives it (flattened where its Kind says): metres a
# repeat.
FLAT = {"grass": GRASS_TILE_M, "tarmac": TARMAC_TILE_M, "footway": FOOTWAY_TILE_M, "paving": PAVING_TILE_M,
        "path": PATH_TILE_M, "drive": DRIVE_TILE_M,
        "car_park": TARMAC_TILE_M}  # a car park: the tarmac's photograph (photos.KINDS, #177)
# The kerb (#127 step 2): the skirt round the outside of a footway's or flags' top, drawn as precast concrete kerb
# units KERB_UNIT_M long (KERB_UNITS a tile, each its own tone), their joints, the rounded arris along the top and a
# darker foot where grit and water lie (the gutter D127.1 left to the kerb), KERB_FACE_M down. UVs: u metres along
# the rim, v metres down from the top (kerb_uv), up to KERB_V_M (one tile: it never wraps down).
KERB_UNIT_M, KERB_UNITS = 0.915, 4
KERB_V_M = 0.3
KERB_FACE_M = 0.12   # the face shown above the road: streets.KERB_M
KERB_COLOUR = (156, 153, 146)
DRAWN = {"kerb": "paving"}  # a drawn material -> the photographic kind it keeps company with (as RIDGES)
# Road markings (#127 step 4; markings.py draws them in streets.py's orbit): white thermoplastic, worn, MARKING_TILE_M a
# repeat, UVs planar in world phase like the tarmac under them (worn paint shows no direction at a few metres).
MARKING_TILE_M = 1.0
MARKING_COLOUR = (214, 214, 206)
# Water (#156, D156.4): flat-coloured (meshes.COLOURS) and rippled: its one map is a normal map, T_water_N (NORMAL_ONLY).
# M_Water (Unreal) pans it along each vertex's flow (COLOR_0) at world XY / its TileM, reading no UVs: WATER_TILE_M
# is that repeat (the manifest's files.water.flow.normal_tile_m), and water.py writes UVs in the same world phase for
# every other renderer. The map is a height field of ripples WATER_RIPPLE_M long (none longer than a third of the
# tile, so no one ripple is seen repeating), amplitude ~ wavenumber^-WATER_RIPPLE_POWER (the longer carry the slope),
# slopes WATER_SLOPE_RMS (rms tangent) at full strength; every wave whole over the tile, so it wraps exactly.
WATER_TILE_M = 4.0
WATER_PX = 512
WATER_RIPPLE_M = (0.1, WATER_TILE_M / 3)
WATER_RIPPLE_POWER = 2.5
WATER_SLOPE_RMS = 0.1
NORMAL_ONLY = frozenset({"water"})
# Foliage (#158): the crown cards' textures, RGBA (the alpha is the cut-out: ALPHA). With the leaf sets in the cache they
# are laid from photographed leaves (photos.cutouts), each at its own size, so a card's texture is made for the size of
# card it goes on:
# - a broadleaf card (trees.broadleaf_crown) is one spray of beech leaves on twigs, fanning out from the middle of the
#   card's foot and inside its circle (no leaf is cut by the card's edge); LEAVES gives each such texture's width in
#   metres, one per band of crown radius (trees.BROADLEAF_RADII: a card is a share of its crown's radius across);
# - a conifer card (trees.conifer_crown) is a stretch of branch from the trunk out, cypress sprays either side of its
#   stem, repeating along it: v is metres / NEEDLE_SEG_M along the card, u 0..1 across (the texture is NEEDLE_SEG_M
#   square, the sprays inside its width).
# Each is pulled to its kind's mean colour where opaque, in linear light (LEAVES_MEAN, NEEDLES_MEAN: the procedural
# cards' before #158, what the Unreal checks have judged since #0024); without the sets, the procedural cards (the
# needle card a strip repeating along v as well, pulled to NEEDLES_MEAN too). A leaf card's texture never wraps, a
# needle card's only along v (ONE_TILE).
LEAVES = {"leaves_s": 1.4, "leaves_m": 2.55, "leaves_l": 3.9}
LEAVES_MEAN = (0.036164, 0.104376, 0.015618)
NEEDLES_MEAN = (0.013687, 0.040613, 0.022266)
NEEDLE_COLOUR = (22.6, 58.6, 42.4)  # the procedural strip's needles (_needles), sRGB: its mean is NEEDLES_MEAN
NEEDLES = "needles"
NEEDLE_SEG_M = 0.9
FOLIAGE = {**{k: "beech" for k in LEAVES}, NEEDLES: "cypress"}  # material -> the leaf kind it is laid from
FOLIAGE_PX = 1024
BEECH_LEAF_M = (0.075, 0.105)    # a beech leaf's length, its stalk included (the photographed ones: about 0.12 m)
CYPRESS_SPRAY_M = (0.2, 0.32)    # a cypress spray's
TWIG_COLOUR = (66, 52, 38)
# A broadleaf card's spray is clumped (s13's preview: leaves filling the card's circle read at 10-40 m as one flat plate,
# since its mips, 64-256 px there, merge leaves of 2-10 px): limbs from the card's foot carry clumps of sprays, each
# CLUMP_R (in card widths) from its middle, with CLUMP_CLEAR of their reaches summed kept clear between two, so the sky
# shows between them in every mip. Overlapping more in the middle, a crown is as dense inside its outline as main's
# procedural crowns (s15's look-first renders: 0.82-0.90 of the outline opaque, main's 0.83-0.94; sparser clumps
# 0.74-0.80).
CLUMP_R = (0.05, 0.15)
CLUMP_CLEAR = (-0.6, 0.2)
CLUMP_TRIES = 1000
CLUMP_SPRAY_M = 0.25


def ridge_of(covering: str) -> str | None:
    """The cap material over a covering's ridges and hips, or None (felt and sheet have none)."""
    return next((r for r, c in RIDGES.items() if c == covering), None)


def ground_wall(wall: str) -> str:
    """The wall of the ground storey (where the front door is)."""
    return UPPER.get(wall, wall)


SPECS = {
    "grass": Spec(GRASS_TILE_M, 0.92),
    "tarmac": Spec(TARMAC_TILE_M, 0.9),
    "footway": Spec(FOOTWAY_TILE_M, 0.9),
    "paving": Spec(PAVING_TILE_M, 0.85),
    "path": Spec(PATH_TILE_M, 0.95),
    "kerb": Spec((KERB_UNITS * KERB_UNIT_M, KERB_V_M), 0.85),
    "marking": Spec(MARKING_TILE_M, 0.6),
    "water": Spec(WATER_TILE_M, 0.03),  # smooth: it shows the sky it reflects (its normal map alone: NORMAL_ONLY)
    # Plain walls (gables, walls without windows): one bay by one storey, the tile the facades are painted on.
    **{w: Spec((BAY_M, STOREY_M), WALL_ROUGHNESS[w]) for w in WALLS},
    **{r: Spec(t, ROOF_ROUGHNESS[r]) for r, t in ROOF_TILE.items()},
    **{r: Spec((4 * RIDGE_TILE_M, RIDGE_CAP_M), ROOF_ROUGHNESS[c]) for r, c in RIDGES.items()},
    # Foliage cards (#0024, #158): one texture per card (UVs written by trees.py), alpha cut out (ALPHA), both sides
    # drawn.
    **{k: Spec(1.0, 0.8) for k in LEAVES},
    NEEDLES: Spec(1.0, 0.85),
    "bark": Spec(1.0, 0.95),
    # Hedges and shrubs (#158, hedges.py): opaque (their volumes' walls and tops), u along a wall and v up it, the top
    # planar. Town's stand-in (_hedge) until a photographed set.
    "hedge": Spec(1.0, 0.9),
    # A house's drive (#157, D157.2: streets.drive_mesh, planar UVs in the world's phase): clay pavers (#172).
    "drive": Spec(DRIVE_TILE_M, 0.85),
    # A car park's hard standing (#177, D177.1: streets.car_park_mesh, planar UVs in the world's phase): the
    # carriageway's tarmac, as its aisles (the same photograph, photos.KINDS, and wear, ground.WORN; textures on #177),
    # until the textures lane parts them.
    "car_park": Spec(TARMAC_TILE_M, 0.9),
    # Railways (#10, rail.py): the track bed is one tile across (3.25 m) with 5 concrete sleepers along it.
    "track": Spec(3.25, 0.95),
    "ballast": Spec(1.0, 0.95),
    "rail": Spec(1.0, 0.5),
    "rail_head": Spec(1.0, 0.3),
    # Platforms (#10): the coping strip is one tile across (rail.COPING_BAND_M) with u in from the track edge, v
    # along it; a wall tile is 2.5 m deep (walls stop at 2 m) with the coping's face at its top (v = 0).
    "platform_edge": Spec(1.2, 0.8),
    "platform_wall": Spec(2.5, 0.85),
    # Facades: one tile is one window bay (BAY_M wide) by one storey (STOREY_M high); meshes write their UVs
    # in bays and storeys directly, so tile_m is 1. Shopfronts: one bay by the shop band (SHOP_BAND_M).
    **{f"facade_{w}": Spec((1.0, 1.0 + CLAD_STOREYS) if w in UPPER else 1.0, WALL_ROUGHNESS[w]) for w in WALLS},
    **{f"shopfront_{k}": Spec(1.0, 0.6) for k in range(4)},
    # Front doors: a facade bay x storey with a door in place of the window (#0026), in DOORS colours.
    **{f"door_{wall}_{k}": Spec(1.0, WALL_ROUGHNESS[wall]) for wall in GROUND_WALLS for k in range(4)},
}
MIRROR_V = frozenset(f"facade_{w}" for w in UPPER)  # glTF wrapT MIRRORED_REPEAT (glb.name_images)
ALPHA = frozenset(FOLIAGE)  # cut-out (glTF alphaMode MASK) and double-sided
# Textures whose UVs never leave one tile along an axis, so they need not wrap along it: the axes, "u" (across the
# coping strip, 0 at the track edge), "v" (down a platform wall, 0 at its top) or both ("uv": a leaf card, one spray;
# a needle card's u, across its strip, #158).
ONE_TILE = {"platform_edge": "u", "platform_wall": "v", **{r: "v" for r in RIDGES}, "kerb": "v",
            **{k: "uv" for k in LEAVES}, NEEDLES: "u"}
WINDOW = {"x": (0.9, 2.1), "y": (0.9, 2.25)}  # metres within a bay, from the floor
FASCIAS = [(32, 72, 52), (28, 42, 78), (98, 28, 38), (36, 36, 40)]  # green, navy, burgundy, black
DOORS = [(236, 236, 230), (30, 34, 40), (40, 52, 84), (122, 32, 36)]  # white uPVC, black, navy, red
DOOR = {"x": (1.0, 2.0), "y": (0.0, 2.1)}  # metres within a bay, from the floor
LINTEL_M = (0.1, 0.16)  # a lintel's overhang each side of its opening, and its height
SILL_M = 0.07           # a window sill's height, under the window
# How far a window or a door reaches in its bay, lintel and sill included (metres across the bay and up from its
# floor): a wall shows no more of a bay than the plain wall outside them at its ends (roofs._bays), the top storey of
# windows fits under the eaves, and a door's bay lies on wall that can hold it (#80; D105.1: across the joint of two
# straight pieces too).
WINDOW_REACH = {"x": (WINDOW["x"][0] - LINTEL_M[0], WINDOW["x"][1] + LINTEL_M[0]),
                "y": (WINDOW["y"][0] - SILL_M, WINDOW["y"][1] + LINTEL_M[1])}
DOOR_REACH = {"x": (DOOR["x"][0] - LINTEL_M[0], DOOR["x"][1] + LINTEL_M[0]),
              "y": (DOOR["y"][0], DOOR["y"][1] + LINTEL_M[1])}


def _tileable_noise(rng: np.random.Generator, scale: int) -> np.ndarray:
    """Smooth noise in [0, 1] that wraps at the edges (bilinear upsample of a periodic grid)."""
    g = rng.random((scale, scale))
    t = np.arange(SIZE) * scale / SIZE
    i0 = np.floor(t).astype(int)
    f = t - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % scale
    rows = g[i0][:, i0] * (1 - f)[None, :] + g[i0][:, i1] * f[None, :]
    rows1 = g[i1][:, i0] * (1 - f)[None, :] + g[i1][:, i1] * f[None, :]
    return rows * (1 - f)[:, None] + rows1 * f[:, None]


def _fbm(seed: int, octaves=(4, 8, 16, 32), gains=(0.5, 0.25, 0.15, 0.1)) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = sum(g * _tileable_noise(rng, o) for o, g in zip(octaves, gains))
    return (n - n.min()) / (np.ptp(n) + 1e-9)


def _colour(base, variation: np.ndarray, amount: float) -> np.ndarray:
    base = np.asarray(base, dtype=float)[None, None, :]
    return np.clip(base * (1 - amount / 2 + amount * variation[..., None]), 0, 255)


def _mean_to(a: np.ndarray, mean) -> np.ndarray:
    """a (an RGB image, 0..255) scaled so its mean is `mean`."""
    return np.clip(a * (np.asarray(mean, float) / a.reshape(-1, 3).mean(axis=0)), 0, 255)


def _courses(rows: int, cols: int, mortar_px: int, base, mortar, seed: int, stagger=True) -> np.ndarray:
    """Running-bond units (bricks, tiles, slabs) with per-unit colour variation."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    row_h, col_w = SIZE / rows, SIZE / cols
    r = (y // row_h).astype(int)
    shift = np.where((r % 2 == 1) & stagger, col_w / 2, 0)
    c = (((x + shift) % SIZE) // col_w).astype(int)
    unit_var = rng.random((rows, cols + 1))[r, c]
    img = _colour(base, 0.6 * unit_var + 0.4 * _fbm(seed + 1), 0.35)
    in_mortar = ((y % row_h) < mortar_px) | ((((x + shift) % SIZE) % col_w) < mortar_px)
    img[in_mortar] = _colour(mortar, _fbm(seed + 2), 0.2)[in_mortar]
    return img


def _span_px(a: np.ndarray, x: tuple[float, float], y: tuple[float, float], span: tuple[float, float]):
    """Pixel bounds of a rectangle in metres on an image of any size (row 0 at the bottom)."""
    x0, x1 = (int(round(v / span[0] * a.shape[1])) for v in x)
    y0, y1 = (int(round(v / span[1] * a.shape[0])) for v in y)
    return x0, x1, y0, y1


def _paint(a: np.ndarray, x: tuple[float, float], y: tuple[float, float], colour, span: tuple[float, float]):
    """Fill a rectangle given in metres (x across, y UP from the bottom edge) on an image whose row 0 is the
    bottom (callers flip it at the end: glTF images have row 0 at the top, and v = 0 is the bottom)."""
    x0, x1, y0, y1 = _span_px(a, x, y, span)
    a[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = colour


def _glass(a: np.ndarray, x: tuple[float, float], y: tuple[float, float], span: tuple[float, float]):
    """Dark glass, lighter towards the top (sky reflection) with a faint diagonal sheen."""
    x0, x1, y0, y1 = _span_px(a, x, y, span)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    t = (yy - y0) / max(y1 - y0, 1)
    k = a.shape[1] / SIZE  # the sheen's stripes are the same width in metres at any size
    sheen = (np.abs(((xx - x0) - (yy - y0) * 0.6) % (40 * k) - 20 * k) < 3 * k) * 18
    lo, hi = np.array([38, 50, 60]), np.array([84, 100, 112])
    a[y0:y1, x0:x1] = np.clip(lo + (hi - lo) * t[..., None] + sheen[..., None], 0, 255)


LINTELS = {"brick_red": (118, 56, 44), "brick_buff": (170, 140, 98)}  # soldier courses over brick openings
FRAME, SILL, STEP, HANDLE = (236, 236, 230), (205, 200, 190), (180, 176, 168), (196, 170, 90)


def _window_parts(wall: str) -> list[tuple]:
    """(part, x, y, colour) in metres within a bay and up from the floor, painted in this order."""
    (wx0, wx1), (wy0, wy1) = WINDOW["x"], WINDOW["y"]
    mid = (wx0 + wx1) / 2
    (lx0, lx1), (_, ly1) = WINDOW_REACH["x"], WINDOW_REACH["y"]
    parts = [("lintel", (lx0, lx1), (wy1, ly1), LINTELS[wall])] if wall in LINTELS else []
    return parts + [
        ("sill", (wx0 - 0.06, wx1 + 0.06), (wy0 - SILL_M, wy0), SILL),          # stone sill
        ("frame", (wx0, wx1), (wy0, wy1), FRAME),                                # white frame
        ("glass", (wx0 + 0.06, wx1 - 0.06), (wy0 + 0.06, wy1 - 0.06), None),
        ("frame", (mid - 0.03, mid + 0.03), (wy0, wy1), FRAME),                  # mullion
        ("frame", (wx0, wx1), (wy1 - 0.42, wy1 - 0.37), FRAME),                  # transom
    ]


def _door_parts(wall: str, k: int) -> list[tuple]:
    """A front door in the bay: frame, panel in DOORS[k], glazed fanlight, step and handle."""
    (dx0, dx1), (dy0, dy1) = DOOR["x"], DOOR["y"]
    panel = np.array(DOORS[k])
    parts = ([("lintel", DOOR_REACH["x"], (dy1, DOOR_REACH["y"][1]), LINTELS[wall])] if wall in LINTELS else [])
    return parts + [
        ("step", (dx0 - 0.08, dx1 + 0.08), (0.0, 0.06), STEP),
        ("frame", (dx0, dx1), (dy0, dy1), FRAME),
        ("leaf", (dx0 + 0.07, dx1 - 0.07), (0.06, dy1 - 0.42), panel),            # door leaf
        ("glass", (dx0 + 0.07, dx1 - 0.07), (dy1 - 0.36, dy1 - 0.07), None),      # fanlight
        *[("moulding", (dx0 + 0.2, dx1 - 0.2), (y, y + 0.03), panel * 0.8) for y in (0.35, 1.05)],
        ("handle", (dx1 - 0.2, dx1 - 0.14), (0.95, 1.05), HANDLE),
    ]


def _wall_base(wall: str) -> np.ndarray:
    """A bay x storey of bare wall, row 0 at the bottom."""
    if wall in ("render", "render_cream"):
        colour = (228, 224, 214) if wall == "render" else (226, 212, 180)
        base = _colour(colour, _fbm(61, octaves=(8, 32, 128), gains=(0.4, 0.3, 0.3)), 0.12)
    elif wall == "tile_hung":  # plain tiles: 24 courses of 112 mm, 18 tiles of 167 mm per bay
        base = _courses(24, 18, 2, (156, 84, 58), (84, 50, 38), 141)
    elif wall == "weatherboard":  # 18 boards of 150 mm a storey, the shadow under each one's edge
        y = np.mgrid[0:SIZE, 0:SIZE][0]
        base = _colour((230, 228, 220), _fbm(151, octaves=(4, 64), gains=(0.6, 0.4)), 0.08)
        base[(y % (SIZE / 18)) > SIZE / 18 - 2] *= 0.62  # image rows run down: the bottom of each board
    else:  # 75 mm courses, 215 mm bricks: 36 x 14 per bay
        colour = (150, 70, 52) if wall == "brick_red" else (196, 168, 120)
        base = _courses(36, 14, 1, colour, (190, 182, 168), 41 if wall == "brick_red" else 51)
    return np.flipud(base).copy()


def _painted(wall: str, parts: list[tuple]) -> np.ndarray:
    span = (BAY_M, STOREY_M)
    a = _wall_base(wall)
    for part, x, y, colour in parts:
        if part == "glass":
            _glass(a, x, y, span)
        else:
            _paint(a, x, y, colour, span)
    return np.flipud(a)


KICK_M = 0.03  # the shadowed lower edge of the bottom course of tile-hanging or the lowest board


def _stack(upper: np.ndarray, ground: np.ndarray, kick: int) -> np.ndarray:
    """A clad facade, row 0 at the top: CLAD_STOREYS of cladding over the ground storey, the bottom `kick` rows of
    the lowest clad storey in shadow (above the first floor's line: a door tile covers only the ground storey, so
    the shadow never stops at a door)."""
    lowest = upper.copy()
    lowest[-kick:] = lowest[-kick:] * 0.55
    return np.concatenate([upper] * (CLAD_STOREYS - 1) + [lowest, ground], axis=0)


def _door(wall: str, k: int) -> np.ndarray:
    return _painted(wall, _door_parts(wall, k))


def _facade(wall: str) -> np.ndarray:
    if wall in UPPER:
        ground = UPPER[wall]
        return _stack(_painted(wall, _window_parts(wall)), _painted(ground, _window_parts(ground)),
                      max(1, round(KICK_M / STOREY_M * SIZE)))
    return _painted(wall, _window_parts(wall))


def _shopfront(k: int) -> np.ndarray:
    span = (BAY_M, SHOP_BAND_M)
    fascia = np.array(FASCIAS[k])
    a = np.flipud(_colour((226, 218, 198), _fbm(131, octaves=(8, 32), gains=(0.5, 0.5)), 0.08)).copy()
    _paint(a, (0.12, 2.88), (0.0, 0.45), fascia * 0.7, span)                              # stall riser
    _glass(a, (0.16, 2.84), (0.45, 2.5), span)
    for x in (1.0, 2.0):
        _paint(a, (x - 0.025, x + 0.025), (0.45, 2.5), fascia, span)                       # mullions
    _paint(a, (0.16, 2.84), (2.08, 2.12), fascia, span)                                    # transom
    _paint(a, (0.0, BAY_M), (2.58, 3.05), fascia, span)                                    # fascia (sign band)
    _paint(a, (0.0, BAY_M), (3.05, 3.12), (190, 182, 160), span)                           # cornice line
    return np.flipud(a)


def _make(name: str) -> np.ndarray:
    if name == "grass":  # GRASS_TILE_M: tufts and blades only, nothing wide enough to be seen repeating from the air
        n = _fbm(11, octaves=(32, 64, 128), gains=(0.3, 0.4, 0.3))
        a = _colour(photos.GRASS_MEAN, n, 0.5)
        return a * (np.array(photos.GRASS_MEAN, float) / a.reshape(-1, 3).mean(axis=0))
    if name in ("tarmac", "car_park"):  # its photograph's mean, so its wear (vertex colours) draws the same without it
        return _colour(photos.TARMAC_MEAN, _fbm(21, octaves=(8, 64, 128), gains=(0.3, 0.4, 0.3)), 0.35)
    if name == "footway":  # as the tarmac: its photograph's mean, so its wear draws the same without the set
        return _mean_to(_colour(photos.FOOTWAY_MEAN, _fbm(23, octaves=(16, 64, 128), gains=(0.3, 0.4, 0.3)), 0.3),
                        photos.FOOTWAY_MEAN)
    if name == "drive":  # pavers in stretcher bond, 1 px joints (7 mm), at the photographed pavers' mean
        return _mean_to(_courses(DRIVE_COURSES, DRIVE_UNITS, 1, photos.DRIVE_MEAN, (96, 90, 80), 181),
                        photos.DRIVE_MEAN)
    if name == "paving":   # 450 mm flags, 6 x 6 per tile
        return _courses(6, 6, 2, photos.PAVING_MEAN, (110, 106, 100), 31, stagger=False)
    if name == "path":
        return _mean_to(_colour(photos.PATH_MEAN, _fbm(27, octaves=(8, 32, 128), gains=(0.3, 0.3, 0.4)), 0.4),
                        photos.PATH_MEAN)
    if name == "marking":  # worn white paint: the tarmac's grey through it in specks and scuffs
        worn = (_fbm(41, octaves=(16, 64, 128), gains=(0.4, 0.3, 0.3)) > 0.72)[..., None]
        paint = _colour(MARKING_COLOUR, _fbm(43, octaves=(32, 128), gains=(0.5, 0.5)), 0.1)
        return np.where(worn, 0.5 * paint + 0.5 * np.array(photos.TARMAC_MEAN, float), paint)
    if name == "kerb":  # no normal map here: the arris and the joints are shaded into the colour
        return np.clip(_kerb(4 * SIZE, SIZE // 4, shaded=True)[0], 0, 255)
    if name in WALLS:  # one bay by one storey: the tile the facades are painted on
        return np.flipud(_wall_base(name))
    if name == "roof_clay":   # 20 courses of 110 mm x 13 tiles of 170 mm per 2.2 m (ROOF_TILE)
        return _courses(20, 13, 2, (140, 66, 44), (90, 44, 30), 71)
    if name == "roof_slate":  # 11 courses of 200 mm x 8 slates of 275 mm
        return _courses(11, 8, 2, (70, 74, 82), (40, 42, 48), 81)
    if name == "roof_felt":
        return _colour((58, 58, 60), _fbm(91), 0.25)
    if name == "roof_metal":  # ten ribs across, lit from one side
        x = np.mgrid[0:SIZE, 0:SIZE][1]
        rib = 0.5 + 0.5 * np.sin(2 * np.pi * 10 * (x + 0.5) / SIZE)
        return _colour((146, 151, 150), 0.7 * rib + 0.3 * _fbm(97), 0.2)
    if name in RIDGES:  # no normal map here: the round is shaded into the colour
        return np.clip(_ridge(name, SIZE, SIZE // 4, shaded=True)[0], 0, 255)
    if name in LEAVES:
        return _leaves()
    if name == NEEDLES:
        return _needles()
    if name == "hedge":
        return _hedge()
    if name.startswith("facade_"):
        return _facade(name[len("facade_"):])
    if name.startswith("shopfront_"):
        return _shopfront(int(name.split("_")[1]))
    if name.startswith("door_"):
        wall, k = name[len("door_"):].rsplit("_", 1)
        return _door(wall, int(k))
    if name == "bark":
        return _colour((86, 70, 56), _fbm(111, octaves=(4, 16, 64), gains=(0.4, 0.35, 0.25)), 0.5)
    if name == "ballast":
        return _colour((116, 110, 102), _fbm(121, octaves=(16, 32, 64, 128), gains=(0.2, 0.3, 0.3, 0.2)), 0.6)
    if name == "track":   # u across the bed, v along it: sleepers 2.6 x 0.25 m every 0.65 m on ballast
        img = _make("ballast")
        y, x = np.mgrid[0:SIZE, 0:SIZE]
        u = (x + 0.5) * 3.25 / SIZE - 3.25 / 2  # metres from the track centre
        img[np.abs(u) < 0.75] *= 0.82  # ballast between the rails, stained by the trains
        sleeper = ((y % (SIZE / 5)) < SIZE * 0.25 / 3.25) & (np.abs(u) < 1.3)
        img[sleeper] = _colour((150, 146, 140), _fbm(131), 0.2)[sleeper]  # weathered concrete, not white
        clip = sleeper & (np.abs(np.abs(u) - 0.7525) < 0.06)  # rail seats and clips under each rail
        img[clip] = (58, 50, 46)
        return img
    if name == "rail":  # the web and foot: dark steel, a little rust (#49: brown read as timber)
        return _colour((78, 74, 72), _fbm(141), 0.25)
    if name == "rail_head":  # the running surface, polished by the wheels
        return _colour((196, 198, 204), _fbm(151, octaves=(8, 32), gains=(0.6, 0.4)), 0.12)
    if name == "platform_edge":
        return _platform_edge()
    if name == "platform_wall":
        return _platform_wall()
    raise KeyError(name)


def _platform_edge() -> np.ndarray:
    """Across (columns, from the track edge): a white line, concrete coping with joints every 0.6 m, buff tactile
    paving with blisters at 75 mm, the yellow line, then tarmac to meet the platform's top."""
    tile = SPECS["platform_edge"].tile_m
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    u = (x + 0.5) * tile / SIZE  # metres in from the edge
    img = _make("tarmac").copy()
    coping = _colour((182, 179, 170), _fbm(161, octaves=(8, 32, 64), gains=(0.4, 0.3, 0.3)), 0.12)
    img[u < 0.62] = coping[u < 0.62]
    img[(u < 0.62) & (y % (SIZE // 2) < 2)] = (118, 116, 110)  # joints between coping stones
    img[u < 0.10] = _colour((236, 234, 226), _fbm(162), 0.06)[u < 0.10]
    tactile = (u >= 0.62) & (u < 1.02)
    img[tactile] = _colour((198, 172, 108), _fbm(163), 0.1)[tactile]
    pitch = SIZE // 16
    blister = tactile & (np.hypot((y % pitch) - pitch / 2, ((x - 0.62 * SIZE / tile) % pitch) - pitch / 2) < pitch * 0.28)
    img[blister] = (222, 198, 136)
    line = (u >= 1.02) & (u < 1.10)
    img[line] = _colour((222, 186, 44), _fbm(164), 0.08)[line]
    return img


def _platform_wall() -> np.ndarray:
    """Engineering brick under the coping's 0.12 m face. Row 0 is the bottom of the image, which is the top of the
    wall (v = 0 there, flipped on export like the facades)."""
    tile = SPECS["platform_wall"].tile_m
    a = np.flipud(_courses(int(round(tile / 0.075)), 11, 2, (104, 66, 56), (92, 88, 82), 171)).copy()
    _paint(a, (0.0, tile), (0.0, 0.12), (184, 181, 172), (tile, tile))
    return np.flipud(a)


def _ripples() -> np.ndarray:
    """Water's normal map (NORMAL_ONLY): (WATER_PX, WATER_PX, 3) unit normals of a ripple height field one tile
    (WATER_TILE_M) across, in glTF's convention: x east (along u), y up the image (north: rows run south, along v), z
    out of the water. Waves WATER_RIPPLE_M long, each a whole number of cycles over the tile (so the map wraps
    exactly), amplitude ~ wavenumber^-WATER_RIPPLE_POWER, random phases (seeded: the same map every build), slopes
    differentiated exactly (spectrally) and scaled to WATER_SLOPE_RMS."""
    px = WATER_PX
    k = np.fft.fftfreq(px, d=WATER_TILE_M / px)  # cycles per metre
    kx, ks = np.meshgrid(k, k)  # along the columns (east), along the rows (south)
    kk = np.hypot(kx, ks)
    band = (kk >= 1 / WATER_RIPPLE_M[1] - 1e-9) & (kk <= 1 / WATER_RIPPLE_M[0] + 1e-9)
    spec = np.where(band, np.maximum(kk, 1e-9) ** -WATER_RIPPLE_POWER, 0.0) * np.exp(
        2j * np.pi * np.random.default_rng(1564).random((px, px)))
    ge = np.fft.ifft2(2j * np.pi * kx * spec).real  # the height's slope east
    gs = np.fft.ifft2(2j * np.pi * ks * spec).real  # and south
    scale = WATER_SLOPE_RMS / np.sqrt((ge ** 2 + gs ** 2).mean())
    n = np.stack([-ge * scale, gs * scale, np.ones_like(ge)], axis=-1)  # its north part is -dh/dN = +dh/dS
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _wave_noise(u: np.ndarray, v: np.ndarray, period_u: float, seed: int, scales=(0.3, 0.1, 0.03)) -> np.ndarray:
    """Smooth noise about 0 (roughly -1..1) in metres, periodic in u over period_u: a sum of waves of about each
    scale's wavelength, so it tiles along u exactly."""
    rng = np.random.default_rng(seed)
    out = np.zeros(np.broadcast(u, v).shape)
    for s in scales:
        for _ in range(6):
            ku = max(1, round(period_u / s * rng.uniform(0.6, 1.4))) * rng.choice([-1, 1])
            kv = rng.uniform(-1, 1) / s
            out += np.sin(2 * np.pi * (ku * u / period_u + kv * v) + rng.uniform(0, 2 * np.pi)) / len(scales) / 3
    return out


def _ridge(name: str, px_u: int, px_v: int, shaded: bool = False) -> list[np.ndarray]:
    """[base 0..255 RGB, normal (encoded 0..1, OpenGL), roughness, occlusion, metallic] of a cap's texture (#95), row 0
    at the top: four half-round ridge tiles along u, each RIDGE_TILE_M with a mortar joint at its start and its
    socket's lip after it, and v across one slope's half of the cap: the round from the apex (the image's bottom row,
    v = 0) to its foot, then its mortar bedding (the top rows, up to RIDGE_CAP_M). The round is in the normal map;
    `shaded` paints it into the colour as well (the procedural texture has no normal map)."""
    length = 4 * RIDGE_TILE_M
    u = (np.arange(px_u) + 0.5) / px_u * length
    v = (px_v - np.arange(px_v) - 0.5) / px_v * RIDGE_CAP_M  # row 0 at the top: the bedding
    U, V = np.meshgrid(u, v)
    k = np.floor(U / RIDGE_TILE_M).astype(int) % 4
    at = U - k * RIDGE_TILE_M  # metres into its tile
    round_m = RIDGE_CAP_M - RIDGE_BED_M
    phi = np.radians(-30 + 75 * np.clip(V / round_m, 0, 1))  # the surface's tilt across the round
    joint = at < 0.012
    lip = (at >= 0.012) & (at < 0.03)  # the next tile's socket stands proud of this one's end
    bed = V > round_m
    colour = np.array(RIDGE_COLOURS[name], float)
    tone = np.array([1.0, 0.94, 1.05, 0.97])[k] * (1 + 0.12 * _wave_noise(U, V, length, 3 + len(name)))
    base = colour * tone[..., None]
    grain = (1 + 0.06 * _wave_noise(U, V, length, 17))[..., None]
    # the joints' mortar, and the bedding darker (weathered, in the tiles' shadow): pale, the bedding and the closing
    # face under it read as two light lines along every ridge from afar (buildings' review)
    base = np.where(joint[..., None], np.array([150, 144, 134], float) * grain, base)
    base = np.where(bed[..., None], np.array([112, 107, 99], float) * grain, base)
    n = np.stack([np.zeros_like(phi), np.sin(phi), np.cos(phi)], axis=-1)
    n[lip] = [-0.45, 0.0, 0.89]
    n[joint] = [0.0, 0.0, 1.0]
    n[bed] = [0.0, 0.25, 0.97]
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    rough = np.where(joint | bed, 0.92, ROOF_ROUGHNESS[RIDGES[name]] - 0.05)
    occ = np.where(joint, 0.6, 1.0) * np.where(bed, 0.85, 1.0) * np.where(lip, 0.8, 1.0)
    if shaded:
        sun = np.array([0.0, -0.35, 0.94])
        base = base * (0.55 + 0.45 * np.clip(n @ sun, 0, 1))[..., None] * occ[..., None]
    return [base, (n + 1) / 2, rough, occ, np.zeros_like(rough)]


def _speckle(rows: int, cols: int, seed: int, sigma_px: tuple[float, float]) -> np.ndarray:
    """(rows, cols) noise of mean 0 and sd 1: white noise blurred by sigma_px (across the columns, down the rows),
    wrapping across the columns (a tile that repeats along u), not down the rows (one tile down)."""
    from scipy.ndimage import gaussian_filter
    n = gaussian_filter(np.random.default_rng(seed).standard_normal((rows, cols)),
                        (sigma_px[1], sigma_px[0]), mode=("nearest", "wrap"))
    return (n - n.mean()) / (n.std() + 1e-12)


KERB_JOINT_M = 0.008  # the gap between two kerb units, at the start of each
KERB_ARRIS_M = 0.015  # the radius of the rounded edge along a kerb's top
KERB_PX = (2 * PHOTO_PX, PHOTO_PX // 8)  # 3.66 m along by 0.3 m down: about 1.8 mm by 2.3 mm a pixel


def _kerb(px_u: int, px_v: int, shaded: bool = False) -> list[np.ndarray]:
    """[base 0..255 RGB, normal (encoded 0..1, OpenGL), roughness, occlusion, metallic] of the kerb's texture (#127),
    row 0 at the top of the image: KERB_UNITS precast concrete units along u, each KERB_UNIT_M with its joint at its
    start (so the tile's seam is a joint), each its own tone; v metres down the face from the kerb's top (the image's
    bottom row, v = 0) to KERB_V_M (its top row): the rounded arris, the face, a darker foot from KERB_FACE_M less a few
    cm (grit and wet where the road meets it), darker still below (in the road's shadow, or the ground's). The arris
    and the joints are in the normal map; `shaded` paints them into the colour as well (the procedural texture)."""
    length = KERB_UNITS * KERB_UNIT_M
    u = (np.arange(px_u) + 0.5) / px_u * length
    d = (px_v - np.arange(px_v) - 0.5) / px_v * KERB_V_M  # metres down from the top; row 0 is the deepest
    U, D = np.meshgrid(u, d)
    k = np.floor(U / KERB_UNIT_M).astype(int) % KERB_UNITS
    at = U - k * KERB_UNIT_M  # metres into its unit
    joint = at < KERB_JOINT_M
    du, dd = length / px_u, KERB_V_M / px_v
    tone = np.array([1.0, 0.95, 1.04, 0.97])[k] * (1 + 0.04 * _speckle(px_v, px_u, 5, (0.15 / du, 0.05 / dd)))
    grain = 1 + 0.06 * _speckle(px_v, px_u, 19, (0.002 / du, 0.002 / dd)) \
        + 0.04 * _speckle(px_v, px_u, 23, (0.006 / du, 0.006 / dd))
    r = KERB_ARRIS_M
    foot = np.clip((D - (KERB_FACE_M - 0.04)) / 0.04, 0, 1)  # 0 on the face, 1 at the road's level and below
    dirt = 1 - 0.2 * foot ** 1.5 - 0.1 * np.clip((D - KERB_FACE_M) / 0.05, 0, 1) + 0.06 * (D < r)  # the arris worn pale
    base = np.array(KERB_COLOUR, float) * (tone * grain * dirt)[..., None]
    base = np.where(joint[..., None], np.array([92, 90, 86], float) * grain[..., None], base)
    # Height over the face, metres: the joint's gap, the arris falling away round its radius, a fine pitting.
    h = np.where(D < r, -(r - np.sqrt(np.clip(r * r - (r - D) ** 2, 0, None))), 0.0)
    h = h - np.where(joint, 0.004, 0.0) + 0.0003 * _speckle(px_v, px_u, 29, (0.003 / du, 0.003 / dd))
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * du)  # wraps along u: the tile repeats
    hr = np.concatenate([h[:1], h, h[-1:]])  # rows: no wrap (one tile down)
    g_row = (hr[2:] - hr[:-2]) / (2 * dd)  # rows run down the image, towards the kerb's top
    n = np.stack([-gx, np.clip(g_row, -4, 4), np.ones_like(gx)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    rough = np.where(joint, 0.95, SPECS["kerb"].roughness) - 0.05 * foot
    occ = np.where(joint, 0.6, 1.0) * (1 - 0.1 * foot)
    if shaded:
        sun = np.array([0.0, -0.5, 0.87])  # from above the kerb (image down, towards its top), in front
        base = base * (0.6 + 0.4 * np.clip(n @ sun, 0, 1) / sun[2])[..., None] * occ[..., None]
    return [base, (n + 1) / 2, rough, occ, np.zeros_like(rough)]


def rim_starts(rim: np.ndarray, xy: np.ndarray, split: np.ndarray | None = None) -> np.ndarray:
    """(len(xy),) bool: where a kerb's u (kerb_uv) starts again, besides `split` (the rim vertices whose skirt quads
    keep their own vertices: streets.surface_mesh's sharp ones; and every vertex with other than one rim edge in and
    one out): one vertex on each closed rim that has none of those, so u can run round it from there: where the rim
    turns least (each skirt quad at a split keeps its own normal, so the shading breaks there by that turn alone:
    none where the rim runs straight on; #127 review), among equal turns (to 1e-9) its first by x then y. Elsewhere
    a chain of rim edges already starts at an end or a split. rim: (k, 2) directed rim edges, as indices into xy
    (the surface's vertices; x, y first)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    rim = np.asarray(rim, np.int64).reshape(-1, 2)
    xy = np.asarray(xy, float)
    n_vertices = len(xy)
    out = np.zeros(n_vertices, bool)
    if not len(rim):
        return out
    deg_in = np.bincount(rim[:, 1], minlength=n_vertices)
    deg_out = np.bincount(rim[:, 0], minlength=n_vertices)
    on = (deg_in + deg_out) > 0
    broken = on & ((deg_in != 1) | (deg_out != 1))
    if split is not None:
        broken |= on & np.asarray(split, bool)
    _, label = connected_components(coo_matrix((np.ones(len(rim)), (rim[:, 0], rim[:, 1])),
                                               shape=(n_vertices, n_vertices)), directed=False)
    open_ = np.zeros(label.max() + 1, bool)
    open_[label[broken]] = True
    ring = on & ~open_[label]
    idx = np.nonzero(ring)[0]
    if not len(idx):
        return out
    d = xy[rim[:, 1], :2] - xy[rim[:, 0], :2]
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    d_in, d_out = np.zeros((n_vertices, 2)), np.zeros((n_vertices, 2))
    d_in[rim[:, 1]], d_out[rim[:, 0]] = d, d  # on a ring each vertex has one edge in and one out
    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 9)  # the cosine of its turn: 1 runs straight on
    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], -turn))  # gentlest first (the last key sorts first)
    first = np.unique(label[idx[order]], return_index=True)[1]
    out[idx[order][first]] = True
    return out


def kerb_uv(rim: np.ndarray, upper: np.ndarray, lower: np.ndarray) -> np.ndarray:
    """(2k, 2) uv in metres for a skirt's vertices, `upper` (k, 3) then `lower` (k, 3) as streets.surface_mesh stacks
    them (local, z up; lower[i] under upper[i]): u metres along the kerb's top from the start of its chain of rim
    edges, v metres down from the top (to KERB_V_M at most: a deeper skirt's foot is the tile's last row stretched).
    rim: (m, 2) each rim edge's (a, b) as indices into `upper`, directed, a chain running a -> b; a vertex shared by
    two edges is the end of one and the start of the next. A chain starts where no edge ends; a closed one must be
    split (rim_starts) first, or u could not run round it."""
    rim = np.asarray(rim, np.int64).reshape(-1, 2)
    upper, lower = np.asarray(upper, float), np.asarray(lower, float)
    k = len(upper)
    u = np.full(k, np.nan)
    if len(rim):
        if np.bincount(rim[:, 0], minlength=k).max() > 1 or np.bincount(rim[:, 1], minlength=k).max() > 1:
            raise ValueError("a skirt vertex starts or ends two rim edges: split it first")
        loop = rim[:, 0] == rim[:, 1]  # an edge of a face whose two corners merged: its quad is a sliver, dropped
        nxt = np.full(k, -1)
        nxt[rim[~loop, 0]] = np.nonzero(~loop)[0]  # the edge leaving each vertex
        length = np.linalg.norm(upper[rim[:, 1]] - upper[rim[:, 0]], axis=1)
        ends = np.zeros(k, bool)
        ends[rim[~loop, 1]] = True
        done = loop.copy()
        for start in np.nonzero(~loop & ~ends[rim[:, 0]])[0]:  # edges no edge leads into: each chain's first
            s, e = 0.0, start
            while e >= 0 and not done[e]:
                done[e] = True
                u[rim[e, 0]] = s
                s += length[e]
                u[rim[e, 1]] = s
                e = nxt[rim[e, 1]]
        if not done.all():
            raise ValueError(f"{int((~done).sum())} rim edges lie on closed rims with no start: split them "
                             "(rim_starts) first")
    u = np.where(np.isnan(u), 0.0, u)
    v = np.minimum(np.maximum(upper[:, 2] - lower[:, 2], 0.0), KERB_V_M * (1 - 1e-3))
    return np.concatenate([np.column_stack([u, np.zeros(k)]), np.column_stack([u, v])])


def _leaves() -> np.ndarray:
    """A spray of broad leaves on twigs, RGBA: dense in the middle, ragged at the edges so a card's outline
    never shows. Darker and more saturated than the grass, so canopy reads against lawns in sun."""
    rng = np.random.default_rng(201)
    a = np.zeros((SIZE, SIZE, 4))
    yy, xx = np.mgrid[0:SIZE, 0:SIZE] + 0.5
    for _ in range(9):  # twigs
        x0, y0 = rng.normal(SIZE / 2, SIZE / 7, 2)
        ang, length = rng.uniform(0, 2 * np.pi), rng.uniform(40, 90)
        t = np.linspace(0, 1, 60)[:, None]
        pts = np.column_stack([x0 + np.cos(ang) * length * t[:, 0], y0 + np.sin(ang) * length * t[:, 0]])
        for px, py in pts:
            m = (xx - px) ** 2 + (yy - py) ** 2 < 2.0
            a[m] = [70, 54, 38, 255]
    for _ in range(320):  # leaves: ellipses with a darker midrib and a lit side
        cx, cy = np.clip(rng.normal(SIZE / 2, SIZE / 5.0, 2), 12, SIZE - 12)
        ang = rng.uniform(0, np.pi)
        L, W = rng.uniform(9, 15), rng.uniform(4, 7)
        u = (xx - cx) * np.cos(ang) + (yy - cy) * np.sin(ang)
        v = -(xx - cx) * np.sin(ang) + (yy - cy) * np.cos(ang)
        inside = (u / L) ** 2 + (v / W) ** 2 < 1
        shade = rng.uniform(0.75, 1.15)
        base = np.array([54, 92, 34]) * shade
        colour = np.where((v > 0)[..., None], base * 1.18, base)
        colour = np.where((np.abs(v) < 0.8)[..., None] & inside[..., None], base * 0.7, colour)
        a[inside, :3] = np.clip(colour[inside], 0, 255)
        a[inside, 3] = 255
    return a


def _hedge() -> np.ndarray:
    """A hedge's foliage, opaque (#158; town's stand-in until a photographed set): _leaves' sprays laid five times,
    each turned and moved round the tile, over a dark leaf-shadow green. np.roll wraps, and every spray is moved off
    the tile's corner, so its own image's edges lie inside the tile and the tile still repeats seamlessly."""
    out = _colour((30, 44, 22), _fbm(161, octaves=(8, 32, 64), gains=(0.4, 0.35, 0.25)), 0.5)
    leaves = _leaves()
    for k, (dy, dx) in enumerate(((0.5, 0.5), (0.25, 0.75), (0.75, 0.25), (0.125, 0.375), (0.625, 0.875))):
        spray = np.roll(np.rot90(leaves, k), (int(dy * SIZE), int(dx * SIZE)), axis=(0, 1))
        out = np.where(spray[..., 3:] > 0, spray[..., :3], out)
    return out


def _needles() -> np.ndarray:
    """Conifer sprays, RGBA: a stem up the middle (v along it, the tip upwards) with branchlets either side leaning
    towards the tip, dense dark blue-green needles along them; it repeats along v, as a conifer card's v runs in
    metres (trees.conifer_crown), and keeps inside the card's long sides. NEEDLE_COLOUR keeps its mean at NEEDLES_MEAN
    (the strip has more stem to its needles than the fan it replaced)."""
    rng = np.random.default_rng(211)
    a = np.zeros((SIZE, SIZE, 4))

    def line(x0, y0, x1, y1, width, colour):  # drawn again a tile up and down where it crosses an end: it wraps in v
        for dy in (-SIZE, 0, SIZE):
            r0, r1 = int(max(min(y0, y1) + dy - width, 0)), int(min(max(y0, y1) + dy + width + 1, SIZE))
            c0, c1 = int(max(min(x0, x1) - width, 0)), int(min(max(x0, x1) + width + 1, SIZE))
            if r1 <= r0 or c1 <= c0:
                continue
            yy, xx = np.mgrid[r0:r1, c0:c1] + 0.5
            dx, dy_ = x1 - x0, y1 - y0
            t = np.clip(((xx - x0) * dx + (yy - dy - y0) * dy_) / max(dx * dx + dy_ * dy_, 1e-9), 0, 1)
            m = (xx - (x0 + t * dx)) ** 2 + (yy - dy - (y0 + t * dy_)) ** 2 < width ** 2
            a[r0:r1, c0:c1][m] = [*colour, 255]

    line(SIZE / 2, 0, SIZE / 2, SIZE, 1.8, (66, 50, 36))
    y, side = 0.0, 1
    while y < SIZE:  # branchlets off the stem, alternating, out to near the card's sides
        lean = rng.uniform(0.9, 1.25)
        ang = -np.pi / 2 + side * lean
        length = (SIZE / 2 - 18) / np.sin(lean) * rng.uniform(0.75, 1.0)  # its needles end 4 px in from the side
        x0, y0 = SIZE / 2, y
        x1, y1 = x0 + np.cos(ang) * length, y0 + np.sin(ang) * length
        line(x0, y0, x1, y1, 1.2, (66, 50, 36))
        for t in np.linspace(0.04, 1, 24):
            bx, by = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for s in (-1, 1):
                na = ang + s * rng.uniform(0.5, 1.1)
                nl = rng.uniform(8, 12) * (1.1 - 0.4 * t)
                shade = rng.uniform(0.8, 1.15)
                line(bx, by, bx + np.cos(na) * nl, by + np.sin(na) * nl, 1.1,
                     np.clip(np.array(NEEDLE_COLOUR) * shade, 0, 255))
        side = -side
        y += rng.uniform(9, 14)
    return a


# --- photographic foliage (#158) ----------------------------------------------------------------------------------

def _pieces(kind: str, length_px: float) -> list[Image.Image]:
    """The leaf kind's photographed pieces (photos.cutouts), RGBA, scaled so each is length_px from stalk to tip."""
    out = []
    for rgb, a in photos.cutouts(kind):
        im = Image.fromarray(np.dstack([rgb * 255, a * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")
        h = max(2, int(round(length_px)))
        out.append(im.resize((max(2, int(round(im.width * h / im.height))), h), Image.Resampling.LANCZOS))
    return out


def _lay(canvas: Image.Image, piece: Image.Image, at, ang: float, length_px: float, flip: bool, shade: float):
    """Draw a piece (stalk at its bottom middle, tip at its top) with its stalk at `at` (x, y in pixels) and its tip
    `length_px` away along `ang` (radians, image axes: y down), darkened by `shade`."""
    h = max(2, int(round(length_px)))
    im = piece.resize((max(2, int(round(piece.width * h / piece.height))), h), Image.Resampling.BILINEAR)
    if flip:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    im = im.rotate(-np.degrees(ang) - 90, resample=Image.Resampling.BICUBIC, expand=True)
    if shade != 1.0:
        arr = np.asarray(im, np.float32).copy()
        arr[..., :3] *= shade
        im = Image.fromarray(arr.round().clip(0, 255).astype(np.uint8), "RGBA")
    cx, cy = at[0] + np.cos(ang) * h / 2, at[1] + np.sin(ang) * h / 2
    x0, y0 = int(round(cx - im.width / 2)), int(round(cy - im.height / 2))
    # PIL draws only wholly inside: crop what lies past the canvas (the callers keep pieces inside it)
    cx0, cy0 = max(0, -x0), max(0, -y0)
    cx1, cy1 = min(im.width, canvas.width - x0), min(im.height, canvas.height - y0)
    if cx1 > cx0 and cy1 > cy0:
        canvas.alpha_composite(im.crop((cx0, cy0, cx1, cy1)), (x0 + cx0, y0 + cy0))


def _finish_foliage(canvas: Image.Image, mean) -> np.ndarray:
    """RGBA 0..255: the leaves' mean colour in linear light (where opaque) pulled to `mean` (LEAVES_MEAN or
    NEEDLES_MEAN), and every transparent pixel given its nearest leaf's colour, so a mip level or a filtered edge takes
    in no black."""
    from scipy.ndimage import distance_transform_edt
    a = np.asarray(canvas, np.float64)
    alpha = a[..., 3]
    solid = alpha > 127
    lin = photos._srgb_to_linear(a[..., :3] / 255)
    rgb = photos._linear_to_srgb(lin * np.asarray(mean) / np.maximum(lin[solid].mean(axis=0), 1e-6))
    _, (ri, ci) = distance_transform_edt(~solid, return_indices=True)
    return np.dstack([rgb[ri, ci] * 255, alpha])


def _opaque_mean(a: np.ndarray) -> np.ndarray:
    """RGBA 0..255 -> the mean colour, in linear light (0..1), where it is opaque (its alpha over half)."""
    a = np.asarray(a, np.float64)
    return photos._srgb_to_linear(a[a[..., 3] > 127, :3] / 255).mean(axis=0)


def _spray(card_m: float, seed: int) -> np.ndarray:
    """A broadleaf card (LEAVES): limbs fanning up from the middle of the card's foot, each carrying clumps (CLUMP_R
    across, CLUMP_CLEAR of sky between any two), each clump a twig's sprays of beech leaves (photos.cutouts)
    alternating along them, fanning out from where it leaves its limb; all inside the card's circle. Each clump has its
    own shade, darker towards its foot. RGBA, FOLIAGE_PX square, card_m across."""
    rng = np.random.default_rng(seed)
    px = FOLIAGE_PX
    mpp = card_m / px
    pieces = _pieces("beech", float(np.mean(BEECH_LEAF_M)) / mpp)
    canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    centre = np.array([px / 2, px / 2])
    rim = 0.5 * px - 2  # no leaf reaches past this: none is cut by the card's edge
    foot = np.array([px / 2, 0.93 * px])

    def path(p, ang: float, length: float, wobble: float, inside):
        """A twig's points from p, `length` px along `ang`, bending a little, while inside(point) holds."""
        steps = max(2, int(length * mpp / 0.02))
        pts, a = [np.asarray(p, float)], ang
        for _ in range(steps):
            a += rng.normal(0, wobble)
            nxt = pts[-1] + np.array([np.cos(a), np.sin(a)]) * length / steps
            if not inside(nxt):
                break
            pts.append(nxt)
        return pts

    # The clumps: thrown at random over the card's circle, each kept where it fits inside it and keeps its distance
    # from every clump kept before it: in the middle they may overlap (CLUMP_CLEAR[0] < 0), towards the rim the sky
    # between them grows to CLUMP_CLEAR[1] of their reaches summed, so the outline is ragged.
    mids, reach = np.zeros((0, 2)), np.zeros(0)
    for _ in range(CLUMP_TRIES):
        mid = centre + 0.5 * px * np.sqrt(rng.random()) * _unit2(rng.normal(size=2))
        r = rng.uniform(*CLUMP_R) * px
        if np.hypot(*(mid - centre)) + r > rim:
            continue
        out = (np.hypot(*(mid - centre)) + np.hypot(*(mids - centre).T)) / px  # their mean distance out, in halves
        clear = CLUMP_CLEAR[0] + (CLUMP_CLEAR[1] - CLUMP_CLEAR[0]) * out
        if np.any(np.hypot(*(mids - mid).T) < (r + reach) * (1 + clear)):
            continue
        mids, reach = np.vstack([mids, mid]), np.append(reach, r)
    # Limbs: from the card's foot, each clump in turn outwards joined by a limb to the nearest point already joined
    # that is nearer the foot than it is (so they branch outwards, never back).
    order = np.argsort(np.hypot(*(mids - foot).T))
    joined = [foot]
    clumps = []  # (its foot, its middle, its reach, its shade)
    for k in order:
        mid, r = mids[k], reach[k]
        base = mid + _unit2(foot - mid) * 0.85 * r
        nodes = np.array(joined)
        near = np.hypot(*(nodes - foot).T) < np.hypot(*(base - foot)) - 1e-6
        at = nodes[near][np.argmin(np.hypot(*(nodes[near] - base).T))] if near.any() else foot
        bend = (at + base) / 2 + rng.normal(0, 0.04) * np.hypot(*(base - at)) * _unit2([at[1] - base[1], base[0] - at[0]])
        limb = [at + (bend - at) * t * 2 if t < 0.5 else bend + (base - bend) * (t - 0.5) * 2
                for t in np.linspace(0, 1, max(2, int(np.hypot(*(base - at)) * mpp / 0.05)) + 1)]
        draw.line([tuple(q) for q in limb], fill=(*TWIG_COLOUR, 255), width=max(1, int(round(0.008 / mpp))))
        joined += limb[1:]
        clumps.append((base, mid, r, rng.uniform(0.8, 1.15)))

    leaves = []  # (stalk point, direction, shade)

    def spray(pts, inside, shade, side_sprays: bool):
        """Leaves alternating along a twig's points (and its side sprays'), one on its end; shade(point) each's."""
        if len(pts) < 2:
            return
        draw.line([tuple(q) for q in pts], fill=(*TWIG_COLOUR, 255),
                  width=max(1, int(round((0.005 if side_sprays else 0.004) / mpp))))
        n, step = len(pts) - 1, float(np.hypot(*(pts[1] - pts[0])))
        s, side = rng.uniform(0.01, 0.03) / mpp / step, 1 if rng.random() < 0.5 else -1
        while s < n:
            i = int(s)
            ta = float(np.arctan2(*(pts[i + 1] - pts[i])[::-1]))
            if side_sprays and s < 0.8 * n and rng.random() < 0.5:
                spray(path(pts[i], ta + side * rng.uniform(0.6, 1.1), rng.uniform(0.4, 0.8) * (n - s) * step, 0.06,
                           inside), inside, shade, False)
            leaves.append((pts[i], ta + side * rng.uniform(0.55, 1.05), shade(pts[i])))
            side = -side
            s += 0.032 / mpp / step * rng.uniform(0.8, 1.2)
        leaves.append((pts[-1], float(np.arctan2(*(pts[-1] - pts[-2])[::-1])) + rng.normal(0, 0.2), shade(pts[-1])))

    for base, mid, r, tone in clumps:
        toward = float(np.arctan2(*(mid - base)[::-1]))
        sprays = 1 + int(r * mpp / CLUMP_SPRAY_M)
        for t in range(sprays):
            ang = toward + (t - (sprays - 1) / 2) * 0.45 + rng.normal(0, 0.12)
            spray(path(base, ang, 1.8 * r * rng.uniform(0.8, 1.0), 0.06, lambda q, m=mid, r=r: np.hypot(*(q - m)) < r),
                  lambda q, m=mid, r=r: np.hypot(*(q - m)) < r,
                  lambda q, b=base, r=r, tone=tone: tone * (0.78 + 0.3 * min(1.0, np.hypot(*(q - b)) / (1.7 * r))),
                  True)
    for k in rng.permutation(len(leaves)):
        at, ang, shade = leaves[k]
        length = rng.uniform(*BEECH_LEAF_M) / mpp
        tip = np.asarray(at) + np.array([np.cos(ang), np.sin(ang)]) * length
        if max(np.hypot(*(np.asarray(at) - centre)), np.hypot(*(tip - centre))) + 0.4 * length > rim:
            continue  # it would reach past the card's circle
        _lay(canvas, pieces[int(rng.integers(len(pieces)))], at, ang, length, bool(rng.random() < 0.5),
             shade * rng.uniform(0.85, 1.12))
    return _finish_foliage(canvas, LEAVES_MEAN)


def _unit2(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / max(float(np.hypot(*v)), 1e-9)


def _branch(seed: int) -> np.ndarray:
    """A conifer card's stretch of branch (NEEDLES): a stem up the middle (v along it, the tip upwards) with cypress
    sprays (photos.cutouts) either side, leaning towards the tip; it repeats along v (a spray across the seam is drawn
    at both ends) and lies inside the card's width. RGBA, FOLIAGE_PX square, NEEDLE_SEG_M each way."""
    rng = np.random.default_rng(seed)
    px = FOLIAGE_PX
    mpp = NEEDLE_SEG_M / px
    canvas = Image.new("RGBA", (px, 3 * px), (0, 0, 0, 0))  # three repeats: the middle one is kept
    draw = ImageDraw.Draw(canvas)
    draw.line([(px / 2, 0), (px / 2, 3 * px)], fill=(*TWIG_COLOUR, 255), width=max(1, int(round(0.012 / mpp))))
    pieces = _pieces("cypress", float(np.mean(CYPRESS_SPRAY_M)) / mpp)
    side_reach = 0.5 * px - 0.03 / mpp  # a spray's far edge stops this far out from the stem

    def spray_at(p, ang):  # (stalk point, direction): a spray, shorter if it would reach past the card's side
        length = rng.uniform(*CYPRESS_SPRAY_M) / mpp
        out = abs(np.cos(ang)) + 0.2 * abs(np.sin(ang))  # its width, about 0.4 of its length, included
        room = (side_reach - abs(p[0] - px / 2)) / max(out, 1e-6)
        return (p, ang, min(length, room), int(rng.integers(len(pieces))), bool(rng.random() < 0.5),
                rng.uniform(0.85, 1.12))

    sprays, twigs = [], []
    y, side = 0.0, 1
    while y < px:  # side branchlets off the stem, alternating, leaning towards the tip, out to near the card's side
        lean = rng.uniform(0.9, 1.25)  # from the stem
        ang = -np.pi / 2 + side * lean
        length = (side_reach - 0.1 / mpp) / np.sin(lean) * rng.uniform(0.75, 1.0)
        start = np.array([px / 2, y])
        end = start + np.array([np.cos(ang), np.sin(ang)]) * length
        twigs.append((start, end))
        t, s2 = rng.uniform(0.15, 0.3), 1
        while t < 1.0:  # sprays along it, either side, towards its end; one on its end
            sprays.append(spray_at(start + (end - start) * t, ang + s2 * rng.uniform(0.4, 0.8)))
            s2 = -s2
            t += 0.07 / mpp / length * rng.uniform(0.8, 1.2)
        sprays.append(spray_at(end, ang + rng.normal(0, 0.15)))
        sprays.append(spray_at(start, -np.pi / 2 + side * rng.uniform(0.2, 0.5)))  # and one on the stem
        side = -side
        y += 0.09 / mpp * rng.uniform(0.8, 1.2)
    for rep in (0, 1, 2):
        for a, b in twigs:
            draw.line([(a[0], a[1] + rep * px), (b[0], b[1] + rep * px)], fill=(*TWIG_COLOUR, 255),
                      width=max(1, int(round(0.005 / mpp))))
    for (x, y), ang, length, k, flip, shade in rng.permutation(np.array(sprays, dtype=object)):
        for rep in (0, 1, 2):
            _lay(canvas, pieces[k], (x, y + rep * px), ang, length, flip, shade)
    mid = canvas.crop((0, px, px, 2 * px))
    return _finish_foliage(mid, NEEDLES_MEAN)


def _foliage(name: str) -> np.ndarray:
    """A photographic foliage card's RGBA (FOLIAGE)."""
    if name in LEAVES:
        return _spray(LEAVES[name], 301 + sorted(LEAVES).index(name))
    return _branch(311)


# --- photographic walls (D76) -----------------------------------------------------------------------------------

# Painted parts on a photographic wall: (roughness, height in metres proud of the wall, metallic, occlusion).
# None keeps the wall's own. Glass sits back behind its frame and is smooth, so it reflects.
PARTS = {"sill": (0.7, 0.04, 0.0, 1.0), "frame": (0.35, 0.012, 0.0, 1.0), "glass": (0.06, -0.04, 0.0, 0.8),
         "step": (0.8, 0.03, 0.0, 1.0), "leaf": (0.4, 0.0, 0.0, 1.0), "moulding": (0.4, -0.006, 0.0, 1.0),
         "handle": (0.3, 0.025, 1.0, 1.0), "lintel": (None, 0.0, 0.0, None)}
JOINT_M = 0.075  # a soldier course's bricks stand 65 mm wide with a 10 mm joint


def _wall_kinds(name: str) -> tuple[str, ...]:
    """The photographic kinds (photos.KINDS) a material is made from (both storeys of a clad facade, a roof's covering
    under its caps); () if none: it is procedural."""
    if name in ROOF_TILE or name in FLAT:
        return (name,)
    if name in FOLIAGE:  # laid from its leaf kind's photographed pieces (#158)
        return (FOLIAGE[name],)
    if name in RIDGES:  # drawn, in its covering's photographic company: with it, or procedural with it
        return (RIDGES[name],)
    if name in DRAWN:  # the kerb: drawn, photographic with the flags beside it
        return (DRAWN[name],)
    if name in WALLS:
        return (name,)
    if name.startswith("facade_") and name[len("facade_"):] in WALLS:
        w = name[len("facade_"):]
        return (w, UPPER[w]) if w in UPPER else (w,)
    if name.startswith("door_") and name[len("door_"):].rsplit("_", 1)[0] in GROUND_WALLS:
        return (name[len("door_"):].rsplit("_", 1)[0],)
    return ()


# A glb's UVs are shifted by whole repeats, piece by piece (compact_uv): a texture that repeats looks the same, and
# every UV is within about half its piece's size of 0. Unreal stored UVs as 16-bit floats until #102 (D90 imports them
# at full precision): a UV of 300 repeats was off by up to 1/8 of one, and past 65,504 (the surround's, in BNG metres)
# gone. Small UVs still keep float32 fine and every glb within test_unreal_contract.UV_MAX, and hold if an import
# ever falls back to 16 bits.
SMALL_UV = 8.0  # repeats: a piece whose UVs all lie this close to 0 is left as it is (float16 keeps them to 1/256
                # of a repeat; a roof's v, up the slope from where its courses start, stays as drawn)


def compact_uv(name: str, uv: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """uv shifted, for each connected piece of the mesh (vertices joined by faces) and each axis, by the whole number
    of repeats nearest its centre, where any of it lies past SMALL_UV: what the glb stores. Untouched: an axis whose
    texture does not repeat (ONE_TILE), facades, shopfronts and doors (laid out from 0 in bays and storeys), foliage
    cards; a mirrored axis (MIRROR_V) moves by an even number."""
    if name not in SPECS or name in ALPHA or name.startswith(("facade_", "shopfront_", "door_")) or not len(uv):
        return uv
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    f = np.asarray(faces, np.int64).reshape(-1, 3)
    k = len(uv)
    if len(f):
        a = np.concatenate([f[:, 0], f[:, 1], f[:, 2]])
        b = np.concatenate([f[:, 1], f[:, 2], f[:, 0]])
        _, label = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(k, k)), directed=False)
    else:
        label = np.arange(k)
    out = np.array(uv, np.float64, copy=True)
    for axis, which in ((0, "u"), (1, "v")):
        if which in ONE_TILE.get(name, ""):
            continue
        period = 2.0 if (axis == 1 and name in MIRROR_V) else 1.0
        lo = np.full(label.max() + 1, np.inf)
        hi = np.full(label.max() + 1, -np.inf)
        np.minimum.at(lo, label, out[:, axis])
        np.maximum.at(hi, label, out[:, axis])
        centre = (lo + hi) / 2
        shift = np.where(np.maximum(np.abs(lo), np.abs(hi)) > SMALL_UV, period * np.round(centre / period), 0.0)
        out[:, axis] -= shift[label]
    return out


def is_photo(name: str) -> bool:
    kinds = _wall_kinds(name)
    return bool(kinds) and all(photos.kind_available(k) for k in kinds)


def source(name: str) -> str:
    """Where a material's texture comes from: the CC0 sets it is made from, "drawn" (ridge caps, with their covering
    photographic), or "procedural"."""
    if not is_photo(name):
        return "procedural"
    if name in RIDGES or name in DRAWN:
        return "drawn"
    return "+".join(dict.fromkeys(photos.SETS[photos.KINDS[k].set_id].label() for k in _wall_kinds(name)))


def sources() -> dict[str, str]:
    """source() of every material that can be photographic (walls, roofs, grass, tarmac), for the manifest."""
    return {name: source(name) for name in sorted(SPECS) if _wall_kinds(name)}


def _photo_storey(wall: str, parts: list[tuple]) -> list[np.ndarray]:
    """[base 0..255 RGB, normal (encoded 0..1), roughness, occlusion, metallic], row 0 at the top: the wall's
    photographic tile with the parts painted on, their relief in the normal map and their finish in the rest."""
    from scipy.ndimage import binary_dilation, gaussian_filter
    base, nrm, rough, occ = photos.wall_tile(wall, BAY_M, STOREY_M, PHOTO_PX, PHOTO_PX)
    span = (BAY_M, STOREY_M)
    # Painted row 0 at the bottom, like the procedural facades; flipped back at the end.
    b, r, o = np.flipud(base * 255).copy(), np.flipud(rough).copy(), np.flipud(occ).copy()
    m, h = np.zeros_like(r), np.zeros_like(r)
    mask = np.zeros(r.shape, bool)
    for part, x, y, colour in parts:
        x0, x1, y0, y1 = _span_px(b, x, y, span)
        rs, cs = slice(max(y0, 0), max(y1, 0)), slice(max(x0, 0), max(x1, 0))
        rough_p, height, metal, ao = PARTS[part]
        if part == "glass":
            _glass(b, x, y, span)
        elif part == "lintel":  # a soldier course: the wall's own bricks, deeper, stood on end with their joints
            b[rs, cs] = b[rs, cs] * np.array([0.86, 0.8, 0.8])
            xs = (np.arange(b.shape[1]) + 0.5) * BAY_M / b.shape[1]
            joint = ((xs - x[0]) % JOINT_M) < 0.01
            b[rs, cs][:, joint[cs]] = (190, 182, 168)
            h[rs, cs][:, joint[cs]] = -0.006
            b[rs.start:rs.start + 2, cs] = (190, 182, 168)  # its bed joint
        else:
            b[rs, cs] = colour
        if rough_p is not None:
            r[rs, cs] = rough_p
            o[rs, cs] = ao
        m[rs, cs] = metal
        if part != "lintel":
            h[rs, cs] = height
        mask[rs, cs] = True
    b, r, o, m, h, mask = (np.flipud(a) for a in (b, r, o, m, h, mask))
    # The parts' relief: normals from their height field (OpenGL: +y is up the image), where they are painted
    # and a couple of pixels round them (the bevel at their edge); the photograph's own normals everywhere else.
    hb = gaussian_filter(h, 1.0, mode="wrap")
    dx, dy = BAY_M / h.shape[1], STOREY_M / h.shape[0]
    gx = (np.roll(hb, -1, axis=1) - np.roll(hb, 1, axis=1)) / (2 * dx)
    g_row = (np.roll(hb, -1, axis=0) - np.roll(hb, 1, axis=0)) / (2 * dy)  # rows run down the wall
    v = np.stack([-gx, g_row, np.ones_like(gx)], axis=-1)
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    near = binary_dilation(mask, iterations=2)
    nrm = np.where(near[..., None], (v + 1) / 2, nrm)
    return [b, nrm, r, o, m]


RIDGE_PX = (PHOTO_PX, PHOTO_PX // 8)  # 1.8 m along by 0.16 m across: about 1.8 mm by 1.3 mm a pixel


def _photo_arrays(name: str) -> list[np.ndarray]:
    if name in FLAT:  # grass, tarmac, the paved surfaces: one photograph a tile (flattened as photos.Kind.flatten_m says)
        base, nrm, rough, occ = photos.wall_tile(name, FLAT[name], FLAT[name], PHOTO_PX, PHOTO_PX)
        return [base * 255, nrm, rough, occ, np.zeros_like(rough)]
    if name == "kerb":
        return _kerb(*KERB_PX)
    if name in ROOF_TILE:  # a roof's covering (#95): its tile, ROOF_TILE metres, from its photograph
        base, nrm, rough, occ = photos.wall_tile(name, *ROOF_TILE[name], PHOTO_PX, PHOTO_PX)
        return [base * 255, nrm, rough, occ, np.zeros_like(rough)]
    if name in RIDGES:
        return _ridge(name, *RIDGE_PX)
    if name in WALLS:
        base, nrm, rough, occ = photos.wall_tile(name, BAY_M, STOREY_M, PHOTO_PX, PHOTO_PX)
        return [base * 255, nrm, rough, occ, np.zeros_like(rough)]
    if name.startswith("door_"):
        wall, k = name[len("door_"):].rsplit("_", 1)
        return _photo_storey(wall, _door_parts(wall, int(k)))
    wall = name[len("facade_"):]
    if wall not in UPPER:
        return _photo_storey(wall, _window_parts(wall))
    upper, ground = _photo_storey(wall, _window_parts(wall)), _photo_storey(UPPER[wall], _window_parts(UPPER[wall]))
    kick = max(1, round(KICK_M / STOREY_M * PHOTO_PX))
    lowest = [a.copy() for a in upper]
    lowest[0][-kick:] *= 0.55  # the cladding's shadowed lower edge, above the first floor's line (see _stack)
    lowest[3][-kick:] *= 0.5
    return [np.concatenate([u] * (CLAD_STOREYS - 1) + [lw, g], axis=0) for u, lw, g in zip(upper, lowest, ground)]


@lru_cache(maxsize=None)
def maps(name: str) -> tuple[Image.Image | None, Image.Image | None, Image.Image | None]:
    """(base colour, normal map or None, occlusion-roughness-metallic or None) for a material: photographic for a
    wall whose sets are in the cache, else the procedural base colour alone; water's normal map alone (NORMAL_ONLY,
    base colour None). With DISK_CACHE, a photographic
    material's maps are read back from the JPEGs kept there (as the glb stores them: glb.name_images puts `encoded`'s
    bytes in place of what trimesh writes from these); a foliage card's one map from its PNG."""
    if DISK_CACHE is not None and is_photo(name):
        return tuple(_decoded(encoded(name, role)) if role in roles(name) else None for role in MAP_ROLES)
    return _made(name)


def roles(name: str) -> tuple[str, ...]:
    """The maps a photographic material has (MAP_ROLES'): a foliage card's base colour alone (its alpha the cut-out;
    M_Foliage reads nothing else), every other's all three."""
    return ("base",) if name in ALPHA else MAP_ROLES


def _decoded(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))  # trimesh writes it as a JPEG (its format), which glb.name_images replaces
    im.load()
    return im


@lru_cache(maxsize=None)
def _made(name: str) -> tuple[Image.Image | None, Image.Image | None, Image.Image | None]:
    """maps(name), made here."""
    if name in NORMAL_ONLY:  # water: no base colour map (its colour is a factor) nor ORM, the normal map alone
        return None, Image.fromarray(np.round((_ripples() + 1) / 2 * 255).astype(np.uint8), "RGB"), None
    if not is_photo(name):
        a = _make(name).astype(np.uint8)
        return Image.fromarray(a, "RGBA" if a.shape[-1] == 4 else "RGB"), None, None
    to8 = lambda a: np.clip(np.round(a), 0, 255).astype(np.uint8)  # noqa: E731
    if name in ALPHA:  # a foliage card: its base colour alone, the cut-out in its alpha (roles)
        im = Image.fromarray(to8(_foliage(name)), "RGBA")
        im.encoderinfo = {"compress_level": 0}
        return im, None, None
    base, nrm, rough, occ, metal = _photo_arrays(name)
    orm = Image.fromarray(to8(np.stack([occ, rough, metal], axis=-1) * 255), "RGB")
    out = (Image.fromarray(to8(base), "RGB"), Image.fromarray(to8(nrm * 255), "RGB"),
           orm.resize((orm.width // 2, orm.height // 2), Image.Resampling.BOX))  # half size: finish, not detail
    for im in out:  # trimesh writes a PNG that glb.name_images replaces with `encoded`: make it cheap
        im.encoderinfo = {"compress_level": 0}
    return out


# Normal and ORM maps keep full chroma: their channels are not colour, and subsampling would blur them.
JPEG = {"base": {"quality": 88}, "normal": {"quality": 90, "subsampling": 0}, "orm": {"quality": 88, "subsampling": 0}}
MAP_ROLES = tuple(JPEG)  # in maps' order

# Made maps kept on disk between builds (#125). Every region builds in its own process, and each made the same
# photographic maps again (67-74 s a region); and a map made twice can come out a level apart where a float32 value
# lies one step from a rounding edge (#135). The command line points this at build/textures (never committed; each
# checkout has its own); None, for callers in a process of their own (the tests, which swap sets and parameters the
# key cannot see): made in memory. An entry is named for the material, the key of what made it, and the role.
DISK_CACHE: Path | None = None
KEY_CODE = ("textures.py", "photos.py")  # the code a map is made by (a test holds their imports to these)
KEY_PACKAGES = ("numpy", "scipy", "pillow")  # and the packages it calls (the same test)


def _code_key(folder: Path) -> bytes:
    h = hashlib.sha256()
    for f in KEY_CODE:
        h.update(f.encode() + b"\0" + (folder / f).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    for p in KEY_PACKAGES:
        h.update(f"{p}={importlib.metadata.version(p)}\0".encode())
    return h.digest()


# Read as the module is imported: a build reaches its first map minutes later, and an edit or a rebase in between
# must not file the imported code's maps under the edited code's key.
CODE_KEY = _code_key(Path(__file__).parent)


def key(name: str) -> str:
    """What a photographic material's maps are made from, hashed: the code that makes them (as imported) and its
    packages, the material, and each kind it is made of with its set's pinned files. A change to any makes a new
    entry."""
    h = hashlib.sha256(CODE_KEY + name.encode() + b"\0")
    for k in _wall_kinds(name):
        kind = photos.KINDS[k]
        h.update(repr((k, kind, photos.SETS[kind.set_id])).encode() + b"\0")
    return h.hexdigest()[:16]


def _entry(name: str, role: str) -> Path:
    return DISK_CACHE / f"{name}-{key(name)}.{role}.{'png' if name in ALPHA else 'jpg'}"


def _keep(name: str, role: str, data: bytes) -> Path:
    """Put a map in the disk cache unless a build running beside this one has (`build changed` runs several): the
    first written stays and every build reads that one, so all agree on its bytes. Then remove the material's
    entries of that role made from other inputs."""
    path = _entry(name, role)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    try:
        os.link(tmp, path)  # all at once, and never over an entry already there
    except FileExistsError:
        pass
    finally:
        tmp.unlink()
    for old in path.parent.glob(f"{name}-*.{role}{path.suffix}"):
        if old != path:
            try:
                old.unlink()
            except OSError:  # being read (Windows): the next build of this material removes it
                pass
    return path


def _jpeg(im: Image.Image, role: str) -> bytes:
    out = io.BytesIO()
    try:
        im.save(out, format="JPEG", optimize=True, **JPEG[role])
    except OSError:  # Pillow optimises in a buffer of one byte a pixel: the grass's fine detail takes more
        out = io.BytesIO()
        im.save(out, format="JPEG", **JPEG[role])
    return out.getvalue()


def _png(im: Image.Image) -> bytes:
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _encode(name: str, role: str) -> bytes:
    im = _made(name)[MAP_ROLES.index(role)]
    return _png(im) if name in ALPHA else _jpeg(im, role)


@lru_cache(maxsize=None)
def encoded(name: str, role: str) -> bytes | None:
    """A photographic material's map ("base", "normal" or "orm") as stored in the glb (JPEG: a PNG of a 1K photo is
    several times larger; a foliage card's base colour a PNG, which keeps its alpha), or None for a procedural one
    (glb keeps trimesh's PNG) and for a map the material has not (roles). With DISK_CACHE: the entry there, made first
    if it is not."""
    if not is_photo(name) or role not in roles(name):
        return None
    if DISK_CACHE is None:
        return _encode(name, role)
    path = _entry(name, role)
    if not path.exists():
        path = _keep(name, role, _encode(name, role))
    return path.read_bytes()


def image(name: str) -> Image.Image | None:
    """A material's base colour (None for NORMAL_ONLY's: their colour is a factor)."""
    return maps(name)[0]


def clear_caches() -> None:
    """Forget every texture made (tests swap the photographic sets in and out); DISK_CACHE keeps its entries."""
    photos.clear_caches()
    maps.cache_clear()
    _made.cache_clear()
    encoded.cache_clear()
