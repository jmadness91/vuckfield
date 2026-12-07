"""Low-detail ground round the world, so the horizon is land and not the sky's empty lower half (#17).

Rings of coarse EA LIDAR DTM (the same OGL source as the regions, fetched resampled by the WCS) out to RINGS'
reach beyond the world's regions. Each ring is a full grid; under every finer layer (the regions, then the finer
rings) it is sunk by its `drop_m`, and on that layer's outline by `edge_drop_m`, so a crack between layers shows
ground underneath instead of sky and a coarse ring never pokes through a finer one. Boxes are snapped to the next
ring's cell, so every outline falls on grid lines.

    python -m vuckfield surround   ->  build/world/surround.glb + surround.json (local metres from the world origin)

The Unreal importer places it in the world level only. A separate command, not part of `world`: it downloads,
and CI (offline, seeded per region) has no surround data.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
import trimesh

from . import meshes, sources, world
from .build import _export
from .region import CACHE_DIR, Region
from .terrain import Terrain

SURROUND_VERSION = 1


@dataclass(frozen=True)
class Ring:
    cell_m: float       # grid spacing
    reach_m: float      # how far beyond the world's regions
    drop_m: float       # how far it is sunk under the finer layer
    edge_drop_m: float  # ... and on that layer's outline


# Reaches stop short of the coast (Seaford is ~21 km south of the town): the DTM has no data on the sea, and filled
# gaps would draw the Channel as land.
RINGS = (Ring(25.0, 1000.0, 5.0, 1.5), Ring(100.0, 5000.0, 15.0, 3.0), Ring(400.0, 15000.0, 40.0, 8.0))


def _snap_out(box, step):
    w, s, e, n = box
    return (math.floor(w / step) * step, math.floor(s / step) * step, math.ceil(e / step) * step, math.ceil(n / step) * step)


def ring_boxes(region_boxes: list[tuple[float, float, float, float]], rings=RINGS):
    """Each ring's (west, south, east, north): the regions' extent plus its reach, snapped out to its own cell and
    the next ring's, so the next ring's grid has vertices on this ring's outline."""
    w = min(b[0] for b in region_boxes)
    s = min(b[1] for b in region_boxes)
    e = max(b[2] for b in region_boxes)
    n = max(b[3] for b in region_boxes)
    out = []
    for i, ring in enumerate(rings):
        box = (w - ring.reach_m, s - ring.reach_m, e + ring.reach_m, n + ring.reach_m)
        step = rings[i + 1].cell_m if i + 1 < len(rings) else ring.cell_m
        out.append(_snap_out(box, math.lcm(int(ring.cell_m), int(step))))
    return out


def drops(e: np.ndarray, n: np.ndarray, finer: shapely.Geometry, ring: Ring) -> np.ndarray:
    """How far each vertex sinks: drop_m inside the finer layer, edge_drop_m on its outline, 0 outside."""
    inside = shapely.contains_xy(finer, e, n)
    touching = shapely.intersects_xy(finer, e, n)
    return np.where(inside, ring.drop_m, np.where(touching, ring.edge_drop_m, 0.0))


def ring_mesh(box, ring: Ring, terrain: Terrain, finer: shapely.Geometry, origin: tuple[float, float]) -> trimesh.Trimesh:
    """A grid over `box` at the ring's cell, heights from `terrain`, sunk under `finer`; local metres from origin."""
    west, south, east, north = box
    es = np.arange(west, east + ring.cell_m / 2, ring.cell_m)
    ns = np.arange(south, north + ring.cell_m / 2, ring.cell_m)
    E, N = np.meshgrid(es, ns)  # rows run south -> north
    Z = terrain.sample(E, N) - drops(E.ravel(), N.ravel(), finer, ring).reshape(E.shape)
    verts = np.column_stack([(E - origin[0]).ravel(), (N - origin[1]).ravel(), Z.ravel()])
    idx = np.arange(E.size).reshape(E.shape)
    a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
    c, d = idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    faces = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])  # counter-clockwise from above
    return meshes._finish(trimesh.Trimesh(verts, faces, process=False), "grass", uv_m=verts[:, :2])


def fetch(box, cell_m: float, refresh: bool = False) -> Path:
    """The EA DTM over `box`, resampled by the WCS to cell_m (SCALEFACTOR): tens of km at 400 m is ~100 KB."""
    west, south, east, north = box
    dest = CACHE_DIR / "surround" / f"dtm_{cell_m:g}m_{west:.0f}_{south:.0f}_{east:.0f}_{north:.0f}.tif"
    if dest.exists() and not refresh:
        return dest
    m = cell_m  # one cell beyond the box, so bilinear samples on the outline have data on both sides
    params = [
        ("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
        ("CoverageId", sources.EA_DTM_COVERAGE), ("format", "image/tiff"),
        ("subset", f"E({west - m:.0f},{east + m:.0f})"), ("subset", f"N({south - m:.0f},{north + m:.0f})"),
        ("SCALEFACTOR", f"{1.0 / cell_m:g}"),
    ]
    return sources._download(sources.EA_WCS_URL, params, dest)


def build(definition: dict | None = None, out_dir: Path = world.WORLD_BUILD, refresh: bool = False,
          terrain_for=None) -> dict:
    """terrain_for(box, cell_m) -> Terrain; default: fetch from the EA (tests pass synthetic terrain)."""
    definition = definition or world.load_definition()
    origin = (definition["origin_bng"]["e"], definition["origin_bng"]["n"])
    regions = [Region.load(rid) for rid in definition["regions"]]
    boxes = [(r.min_e, r.min_n, r.max_e, r.max_n) for r in regions]
    terrain_for = terrain_for or (lambda box, cell: Terrain.from_geotiff(fetch(box, cell, refresh)))
    finer = shapely.union_all([shapely.box(*b) for b in boxes])
    parts, rings = [], []
    for ring, box in zip(RINGS, ring_boxes(boxes)):
        parts.append(ring_mesh(box, ring, terrain_for(box, ring.cell_m), finer, origin))
        rings.append({"cell_m": ring.cell_m, "box_bng": list(box), "triangles": len(parts[-1].faces)})
        finer = shapely.box(*box)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = _export(parts, out_dir / "surround.glb", "Surround")
    manifest = {"surround_version": SURROUND_VERSION, "world": definition["id"], "origin_bng": definition["origin_bng"],
                "regions": list(definition["regions"]),  # the importer refuses a surround made for other regions
                **info, "rings": rings, "collision": True,
                "source": "Environment Agency LIDAR Composite DTM 1m, resampled by its WCS (OGL v3)"}
    (out_dir / "surround.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
