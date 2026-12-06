"""LIDAR DTM -> 16-bit greyscale PNG heightmap for an Unreal Landscape, plus the exact import settings.

Unreal Landscape conventions (Landscape mode > Manage > Import from file):
- Vertex (col, row) sits at actor location + (col * scale_x, row * scale_y) cm. Our regions import with
  east -> +X and north -> -Y (measured in UE 5.8 by the importer's verifier), so column 0 is the west edge
  and row 0 the north edge, the natural way round for an image.
- A 16-bit value v gives height  actor_z_cm + (v - 32768) * scale_z / 128.  At scale_z = 100 the full
  range spans 512 m, so we pick the smallest whole-percent scale_z that covers the region's heights plus
  headroom for sculpting, which keeps one step well under a millimetre.
- Each axis must be (components * quads_per_component + 1) vertices to import without resampling.
"""
from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .region import Region
from .terrain import Terrain

SPACING_M = 1.0          # one vertex per DTM cell: the LIDAR's own resolution
SECTION_QUADS = (63, 31, 127)  # Unreal's section sizes, in order of preference on ties
MAX_COMPONENTS = 1024    # Epic's guideline for one landscape
HEADROOM_M = 20.0        # spare vertical range for sculpting (split above and below)


@dataclass(frozen=True)
class Layout:
    section_quads: int
    sections_per_component: int
    components: tuple[int, int]  # (x = east, y = south)

    @property
    def size(self) -> tuple[int, int]:
        """(width, height) in vertices = image pixels."""
        q = self.section_quads * self.sections_per_component
        return self.components[0] * q + 1, self.components[1] * q + 1


def choose_layout(width_m: float, height_m: float) -> Layout:
    """Smallest overhang past the region, then the larger section size (fewer components)."""
    best = None
    for rank, s in enumerate(SECTION_QUADS):
        nx, ny = math.ceil(width_m / SPACING_M / s), math.ceil(height_m / SPACING_M / s)
        spc = 2 if nx % 2 == 0 and ny % 2 == 0 else 1
        if (nx // spc) * (ny // spc) > MAX_COMPONENTS:
            continue
        overhang = max(nx * s * SPACING_M - width_m, ny * s * SPACING_M - height_m)
        key = (overhang, -s, rank)
        if best is None or key < best[0]:
            best = (key, Layout(s, spc, (nx // spc, ny // spc)))
    if best is None:
        raise ValueError(f"{width_m} x {height_m} m needs more than {MAX_COMPONENTS} landscape components")
    return best[1]


@dataclass(frozen=True)
class Heightmap:
    values: np.ndarray       # uint16, shape (rows, cols); row 0 = north
    layout: Layout
    scale_z: float           # Unreal Z scale (100 = 1:1)
    z_location_cm: float     # height of value 32768
    corner_bng: tuple[float, float]  # (e, n) of vertex (0, 0): the north-west corner
    height_range_m: tuple[float, float]

    @property
    def metres_per_step(self) -> float:
        return self.scale_z / 100.0 / 128.0

    def heights_m(self) -> np.ndarray:
        """Decode back to metres above Ordnance Datum, as Unreal will."""
        return self.z_location_cm / 100.0 + (self.values.astype(np.float64) - 32768) * self.metres_per_step


def build_heightmap(region: Region, terrain: Terrain) -> Heightmap:
    width_m, height_m = region.max_e - region.min_e, region.max_n - region.min_n
    layout = choose_layout(width_m, height_m)
    cols, rows = layout.size
    west, north = float(region.min_e), float(region.max_n)
    e, n = np.meshgrid(west + np.arange(cols) * SPACING_M, north - np.arange(rows) * SPACING_M)
    h = terrain.sample(e, n)

    _require_coverage(region, terrain, west + (cols - 1) * SPACING_M, north - (rows - 1) * SPACING_M)

    lo, hi = float(h.min()), float(h.max())
    scale_z = float(math.ceil((hi - lo + HEADROOM_M) / 512.0 * 100.0))
    step = scale_z / 100.0 / 128.0
    mid_cm = round((lo + hi) / 2.0 * 100.0)  # whole cm, so the import dialog value is exact
    v = np.rint((h - mid_cm / 100.0) / step + 32768)
    if v.min() < 0 or v.max() > 65535:  # cannot happen with the headroom above; guards future edits
        raise ValueError(f"{region.id}: heights {lo:.1f}..{hi:.1f} m overflow scale_z {scale_z}")
    return Heightmap(v.astype(np.uint16), layout, scale_z, float(mid_cm), (west, north),
                     (round(lo, 2), round(hi, 2)))


def _require_coverage(region: Region, terrain: Terrain, east: float, south: float) -> None:
    """Terrain.sample clamps past the raster, which would silently flatten the overhang strip."""
    rows, cols = terrain.h.shape
    half = terrain.res / 2.0  # samples are cell centres; bilinear needs a cell either side
    have_e, have_s = terrain.west + cols * terrain.res - half, terrain.north - rows * terrain.res + half
    short = max(east - have_e, have_s - south, terrain.west + half - region.min_e, region.max_n - (terrain.north - half))
    if short > 1e-6:
        raise ValueError(f"{region.id}: landscape extends {short:.1f} m past the downloaded LIDAR; "
                         f"rebuild with --refresh to fetch the wider margin")


def write_png16(values: np.ndarray, path: Path) -> None:
    """Minimal greyscale 16-bit PNG writer (big-endian samples, 'Up' filter for compression)."""
    rows, cols = values.shape
    raw = values.astype(">u2").view(np.uint8).reshape(rows, cols * 2)
    up = raw.copy()
    up[1:] = (raw[1:].astype(np.int16) - raw[:-1].astype(np.int16)).astype(np.uint8)
    body = np.hstack([np.full((rows, 1), 2, dtype=np.uint8), up]).tobytes()

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", cols, rows, 16, 0, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                     + chunk(b"IDAT", zlib.compress(body, 9)) + chunk(b"IEND", b""))


def export(region: Region, terrain: Terrain, out_dir: Path) -> dict:
    """Write heightmap.png; return the manifest's `landscape` entry (everything the import dialog asks)."""
    hm = build_heightmap(region, terrain)
    path = out_dir / "heightmap.png"
    write_png16(hm.values, path)
    x_east, y_north = region.to_local(*hm.corner_bng)
    cols, rows = hm.layout.size
    # east -> +X, north -> -Y (see module docstring); metres -> cm
    corner = [round(x_east * 100.0, 1), round(-y_north * 100.0, 1), hm.z_location_cm]
    # The New Landscape panel's Location is the landscape's centre: Unreal offsets the actor by
    # -(quads / 2) per axis, with C++ integer division.
    step_cm = SPACING_M * 100.0
    centre = [corner[0] + ((cols - 1) // 2) * step_cm, corner[1] + ((rows - 1) // 2) * step_cm, corner[2]]
    return {
        "heightmap": path.name,
        "bytes": path.stat().st_size,
        "size_px": [cols, rows],
        "spacing_m": SPACING_M,
        "image_orientation": "column 0 = west edge, row 0 = north edge",
        "corner_bng_nw": {"e": hm.corner_bng[0], "n": hm.corner_bng[1]},
        "covers_bng": {"min_e": hm.corner_bng[0], "max_e": hm.corner_bng[0] + (cols - 1) * SPACING_M,
                       "min_n": hm.corner_bng[1] - (rows - 1) * SPACING_M, "max_n": hm.corner_bng[1]},
        "height_range_m": list(hm.height_range_m),
        "metres_per_step": hm.metres_per_step,
        "unreal_import": {
            "section_size_quads": hm.layout.section_quads,
            "sections_per_component": hm.layout.sections_per_component,
            "number_of_components": list(hm.layout.components),
            "scale": [step_cm, step_cm, hm.scale_z],
            "new_landscape_location_cm": centre,  # what to type in the New Landscape panel
            "actor_location_cm": corner,          # where the Landscape actor must end up (vertex 0, 0)
        },
    }
