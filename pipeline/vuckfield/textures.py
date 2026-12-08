"""Procedural, seamlessly tiling textures. Deterministic (fixed seeds), so rebuilds are byte-stable.

Each texture covers `tile_m` metres of surface; meshes write UVs in metres / tile_m.
Generated in code rather than downloaded: no licence questions, no binary assets in git.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

SIZE = 256


@dataclass(frozen=True)
class Spec:
    tile_m: float
    roughness: float


SPECS = {
    "grass": Spec(6.0, 0.95),
    "tarmac": Spec(4.0, 0.9),
    "paving": Spec(1.8, 0.85),
    "brick_red": Spec(2.0, 0.85),
    "brick_buff": Spec(2.0, 0.85),
    "render": Spec(2.0, 0.9),
    "roof_clay": Spec(2.0, 0.8),
    "roof_slate": Spec(2.0, 0.7),
    "roof_felt": Spec(2.0, 0.95),
    # Foliage cards (#0024): one texture per card, alpha cut out (ALPHA), both sides drawn.
    "leaves": Spec(1.0, 0.8),
    "needles": Spec(1.0, 0.85),
    "bark": Spec(1.0, 0.95),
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
    "facade_brick_red": Spec(1.0, 0.85),
    "facade_brick_buff": Spec(1.0, 0.85),
    "facade_render": Spec(1.0, 0.9),
    **{f"shopfront_{k}": Spec(1.0, 0.6) for k in range(4)},
    # Front doors: a facade bay x storey with a door in place of the window (#0026), in DOORS colours.
    **{f"door_{wall}_{k}": Spec(1.0, 0.85) for wall in ("brick_red", "brick_buff", "render") for k in range(4)},
}
ALPHA = {"leaves", "needles"}  # cut-out (glTF alphaMode MASK) and double-sided
# Textures whose UVs never leave one tile along an axis, so they need not wrap along it: "u" (across the coping
# strip, 0 at the track edge) or "v" (down a platform wall, 0 at its top).
ONE_TILE = {"platform_edge": "u", "platform_wall": "v"}
BAY_M, STOREY_M, SHOP_BAND_M = 3.0, 2.7, 3.3
WINDOW = {"x": (0.9, 2.1), "y": (0.9, 2.25)}  # metres within a bay, from the floor
FASCIAS = [(32, 72, 52), (28, 42, 78), (98, 28, 38), (36, 36, 40)]  # green, navy, burgundy, black
DOORS = [(236, 236, 230), (30, 34, 40), (40, 52, 84), (122, 32, 36)]  # white uPVC, black, navy, red
DOOR = {"x": (1.0, 2.0), "y": (0.0, 2.1)}  # metres within a bay, from the floor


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


def _paint(a: np.ndarray, x: tuple[float, float], y: tuple[float, float], colour, span: tuple[float, float]):
    """Fill a rectangle given in metres (x across, y UP from the bottom edge) on an image whose row 0 is the
    bottom (callers flip it at the end: glTF images have row 0 at the top, and v = 0 is the bottom)."""
    x0, x1 = (int(round(v / span[0] * SIZE)) for v in x)
    y0, y1 = (int(round(v / span[1] * SIZE)) for v in y)
    a[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = colour


def _glass(a: np.ndarray, x: tuple[float, float], y: tuple[float, float], span: tuple[float, float]):
    """Dark glass, lighter towards the top (sky reflection) with a faint diagonal sheen."""
    x0, x1 = (int(round(v / span[0] * SIZE)) for v in x)
    y0, y1 = (int(round(v / span[1] * SIZE)) for v in y)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    t = (yy - y0) / max(y1 - y0, 1)
    sheen = (np.abs(((xx - x0) - (yy - y0) * 0.6) % 40 - 20) < 3) * 18
    lo, hi = np.array([38, 50, 60]), np.array([84, 100, 112])
    a[y0:y1, x0:x1] = np.clip(lo + (hi - lo) * t[..., None] + sheen[..., None], 0, 255)


def _wall_base(wall: str) -> np.ndarray:
    """A bay x storey of bare wall, row 0 at the bottom."""
    if wall == "render":
        base = _colour((228, 224, 214), _fbm(61, octaves=(8, 32, 128), gains=(0.4, 0.3, 0.3)), 0.12)
    else:  # 75 mm courses, 215 mm bricks: 36 x 14 per bay
        colour = (150, 70, 52) if wall == "brick_red" else (196, 168, 120)
        base = _courses(36, 14, 1, colour, (190, 182, 168), 41 if wall == "brick_red" else 51)
    return np.flipud(base).copy()


def _door(wall: str, k: int) -> np.ndarray:
    """A front door in the bay: frame, panel in DOORS[k], glazed fanlight, step and handle."""
    span = (BAY_M, STOREY_M)
    a = _wall_base(wall)
    (dx0, dx1), (dy0, dy1) = DOOR["x"], DOOR["y"]
    if wall != "render":  # soldier-course lintel
        _paint(a, (dx0 - 0.1, dx1 + 0.1), (dy1, dy1 + 0.16), (118, 56, 44) if wall == "brick_red" else (170, 140, 98), span)
    _paint(a, (dx0 - 0.08, dx1 + 0.08), (0.0, 0.06), (180, 176, 168), span)               # step
    _paint(a, (dx0, dx1), (dy0, dy1), (236, 236, 230), span)                              # frame
    panel = np.array(DOORS[k])
    _paint(a, (dx0 + 0.07, dx1 - 0.07), (0.06, dy1 - 0.42), panel, span)                  # door leaf
    _glass(a, (dx0 + 0.07, dx1 - 0.07), (dy1 - 0.36, dy1 - 0.07), span)                   # fanlight
    for y in (0.35, 1.05):                                                                # panel mouldings
        _paint(a, (dx0 + 0.2, dx1 - 0.2), (y, y + 0.03), panel * 0.8, span)
    _paint(a, (dx1 - 0.2, dx1 - 0.14), (0.95, 1.05), (196, 170, 90), span)                # handle
    return np.flipud(a)


def _facade(wall: str) -> np.ndarray:
    span = (BAY_M, STOREY_M)
    a = _wall_base(wall)
    (wx0, wx1), (wy0, wy1) = WINDOW["x"], WINDOW["y"]
    if wall != "render":  # soldier-course lintel
        _paint(a, (wx0 - 0.1, wx1 + 0.1), (wy1, wy1 + 0.16), (118, 56, 44) if wall == "brick_red" else (170, 140, 98), span)
    _paint(a, (wx0 - 0.06, wx1 + 0.06), (wy0 - 0.07, wy0), (205, 200, 190), span)        # stone sill
    _paint(a, (wx0, wx1), (wy0, wy1), (236, 236, 230), span)                              # white frame
    _glass(a, (wx0 + 0.06, wx1 - 0.06), (wy0 + 0.06, wy1 - 0.06), span)
    mid = (wx0 + wx1) / 2
    _paint(a, (mid - 0.03, mid + 0.03), (wy0, wy1), (236, 236, 230), span)               # mullion
    _paint(a, (wx0, wx1), (wy1 - 0.42, wy1 - 0.37), (236, 236, 230), span)               # transom
    return np.flipud(a)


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
    if name == "grass":
        n = _fbm(11, octaves=(4, 16, 64), gains=(0.4, 0.35, 0.25))
        return _colour((86, 112, 60), n, 0.45)
    if name == "tarmac":
        n = _fbm(21, octaves=(8, 64, 128), gains=(0.3, 0.4, 0.3))
        return _colour((62, 62, 66), n, 0.35)
    if name == "paving":   # 600 mm slabs, 3 x 3 per tile
        return _courses(3, 3, 3, (150, 146, 138), (110, 106, 100), 31, stagger=False)
    if name == "brick_red":   # 26 courses x 9 bricks per 2 m (~75 x 220 mm)
        return _courses(26, 9, 2, (150, 70, 52), (190, 182, 168), 41)
    if name == "brick_buff":
        return _courses(26, 9, 2, (196, 168, 120), (205, 198, 185), 51)
    if name == "render":
        return _colour((228, 224, 214), _fbm(61, octaves=(8, 32, 128), gains=(0.4, 0.3, 0.3)), 0.12)
    if name == "roof_clay":   # 8 rows x 7 tiles per 2 m
        return _courses(8, 7, 3, (140, 66, 44), (90, 44, 30), 71)
    if name == "roof_slate":
        return _courses(10, 8, 2, (70, 74, 82), (40, 42, 48), 81)
    if name == "roof_felt":
        return _colour((58, 58, 60), _fbm(91), 0.25)
    if name == "leaves":
        return _leaves()
    if name == "needles":
        return _needles()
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


def _needles() -> np.ndarray:
    """Conifer sprays, RGBA: a branch with dense dark blue-green needles either side."""
    rng = np.random.default_rng(211)
    a = np.zeros((SIZE, SIZE, 4))
    yy, xx = np.mgrid[0:SIZE, 0:SIZE] + 0.5
    def line(x0, y0, x1, y1, width, colour):
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
        m = (xx - (x0 + t * dx)) ** 2 + (yy - (y0 + t * dy)) ** 2 < width ** 2
        a[m] = [*colour, 255]
    for _ in range(13):  # branches fanning out from the bottom centre of the image (the trunk end of a card)
        x0, y0 = SIZE / 2 + rng.normal(0, 12), SIZE * 0.95
        ang = rng.uniform(-2.5, -0.65)
        length = rng.uniform(150, 235)
        x1, y1 = x0 + np.cos(ang) * length, y0 + np.sin(ang) * length
        line(x0, y0, x1, y1, 1.8, (66, 50, 36))
        for t in np.linspace(0.04, 1, 60):
            bx, by = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for side in (-1, 1):
                na = ang + side * rng.uniform(0.5, 1.1)
                nl = rng.uniform(10, 17) * (1.1 - 0.4 * t)
                shade = rng.uniform(0.8, 1.15)
                line(bx, by, bx + np.cos(na) * nl, by + np.sin(na) * nl, 1.1,
                     np.clip(np.array([30, 58, 42]) * shade, 0, 255))
    return a


@lru_cache(maxsize=None)
def image(name: str) -> Image.Image:
    a = _make(name).astype(np.uint8)
    return Image.fromarray(a, "RGBA" if a.shape[-1] == 4 else "RGB")
