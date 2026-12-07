"""Roof materials seen from the air (D33): the Environment Agency's 2009 vertical aerial photos, cropped to each
region by tools/aerial_photos.py (data/cache/<region>/aerial_rgb_2009.tif, RGB at 25 cm with a coverage mask).

Flown 2009-01-23: winter, so deciduous trees are bare, but the sun is low (north slopes in shade) and a blue haze
lies over everything. Per roof: the pixels inside its footprint (inset, so eaves, gutters and walls leaning in
the photo stay out), haze removed (dark-object subtraction), vegetation (evergreens over the roof, or a garden
where a building stood only after 2009) and shade dropped, then the sunlit half's colour decides: warm (red,
orange, brown) is clay tile, anything else slate (grey slate, grey concrete tiles; also dark roofs, which in this
photo are dark grey tiles or roofs in a shadow, and pale ones: membranes, glass). Felt stays the flat roofs' (by
shape, meshes.roof_material). Where the photo does not cover the footprint, or too little roof is visible, there is
no answer and the building keeps its OSM tag or default material.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from scipy.stats import trim_mean

from .sources import AERIAL_FILE

INSET_M = 0.75          # sample this far inside the footprint
MIN_COVERED = 0.95      # share of those pixels the photo must cover
HAZE_PCT = 0.1          # each band's darkest 0.1 % is the haze (the deepest shadows are near black)
VEG_G_R, VEG_G_B = 1.04, 1.3  # vegetation: green over red and well over blue (grass, evergreens; roofs are not)
SHADE_V = 20.0          # below this (0-255, haze removed) a pixel is in shade: its colour is the sky's
MIN_VISIBLE_PX = 16     # 1 m^2 at 25 cm
MIN_VISIBLE = 0.5       # share of the footprint that must be visible roof (not vegetation, not shade)
WARM = 0.008            # (R - B) / (R + G + B) of the sunlit half: clay at or above (the photo's modes: -0.055
                        # grey, +0.025 brown; roofs at -0.01..0.005 look grey at 10 cm)
PALE_V = 140.0          # a sunlit half brighter than this is no tile, however warm: white membranes, glass
TRIM = 0.2              # the colour of the sunlit half: each band's mean without its top and bottom 20 %


@dataclass(frozen=True)
class Seen:
    material: str       # roof_clay | roof_slate
    warmth: float       # (R - B) / (R + G + B) of the sunlit half's colour (haze removed)
    brightness: float   # (R + G + B) / 3 of the sunlit half's colour (haze removed)
    visible: float      # share of the footprint's pixels that are visible roof


class Photo:
    """An RGB photo in BNG with a coverage mask, haze removed on read."""

    def __init__(self, rgb: np.ndarray, covered: np.ndarray, west: float, north: float, res: float):
        self.rgb = rgb                  # (3, rows, cols) uint8
        self.covered = covered          # (rows, cols) bool
        self.west, self.north, self.res = west, north, res
        self.haze = (np.percentile(rgb[:, covered], HAZE_PCT, axis=1) if covered.any()
                     else np.zeros(3))

    @classmethod
    def from_geotiff(cls, path: Path) -> "Photo":
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 27700:
                raise ValueError(f"{path}: expected EPSG:27700, got {ds.crs}")
            rgb, covered = ds.read([1, 2, 3]), ds.dataset_mask() > 0
            west, north, res = ds.bounds.left, ds.bounds.top, ds.res[0]
        return cls(rgb, covered, west, north, res)

    def pixels(self, poly) -> np.ndarray | None:
        """Haze-removed (n, 3) float colours of the pixel centres inside `poly` (BNG), or None if the photo does
        not cover them all (MIN_COVERED) or none fall inside."""
        x0, y0, x1, y1 = poly.bounds
        c0, c1 = int(np.floor((x0 - self.west) / self.res)), int(np.ceil((x1 - self.west) / self.res))
        r0, r1 = int(np.floor((self.north - y1) / self.res)), int(np.ceil((self.north - y0) / self.res))
        rows, cols = self.covered.shape
        if c0 < 0 or r0 < 0 or c1 > cols or r1 > rows:
            return None
        cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
        inside = shapely.contains_xy(poly, self.west + (cc + 0.5) * self.res, self.north - (rr + 0.5) * self.res)
        if not inside.any():
            return None
        rr, cc = rr[inside], cc[inside]
        if self.covered[rr, cc].mean() < MIN_COVERED:
            return None
        return np.maximum(self.rgb[:, rr, cc].T.astype(float) - self.haze, 1.0)


def classify(px: np.ndarray) -> Seen | None:
    """A roof's material from its haze-removed pixel colours (n, 3), or None if too little of it is visible."""
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    veg = (g >= VEG_G_R * r) & (g >= VEG_G_B * b)
    v = px.mean(axis=1)
    visible = ~veg & (v >= SHADE_V)
    if visible.sum() < MIN_VISIBLE_PX or visible.mean() < MIN_VISIBLE:
        return None
    lit = visible & (v >= np.median(v[visible]))  # the sunlit half: a roof's colour, not its shade
    mr, mg, mb = (float(trim_mean(c[lit], TRIM)) for c in (r, g, b))  # pixel medians are too coarse (integers)
    warmth, brightness = (mr - mb) / (mr + mg + mb), (mr + mg + mb) / 3
    material = "roof_clay" if warmth >= WARM and brightness <= PALE_V else "roof_slate"
    return Seen(material, warmth, brightness, float(visible.mean()))


def roof_seen(photo: Photo | None, poly) -> Seen | None:
    """What the photo shows of the roof over footprint `poly` (BNG), or None (no photo, not covered, unseen)."""
    if photo is None:
        return None
    inner = poly.buffer(-INSET_M)
    if inner.is_empty:
        return None
    px = photo.pixels(inner)
    return None if px is None else classify(px)


def load(cache_dir: Path) -> Photo | None:
    """The region's photo, if tools/aerial_photos.py made one (D33); the build never downloads it."""
    path = cache_dir / AERIAL_FILE
    return Photo.from_geotiff(path) if path.exists() else None
