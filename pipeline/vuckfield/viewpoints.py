"""Camera viewpoints for automated in-editor screenshots and checks.

A region lists viewpoints in its JSON; the build resolves each to an exact Unreal camera transform
(cm, degrees; east -> +X, north -> -Y) in the manifest, so the editor side does no geography.

    {"id": "high-street-mid", "from": [e, n], "look_at": [e, n], "eye_m": 1.7, "snap_to_road": true}

`from` / `look_at` are BNG metres in the built world's frame (OSM already shifted onto the LIDAR, D9).
`snap_to_road` moves `from` onto the nearest drawn road centreline, so a street-level camera is never
inside a building; those viewpoints are also where the editor checks there is walkable ground.
An `overview` aerial of the whole region is always added first.
"""
from __future__ import annotations

import math

from shapely.geometry import Point
from shapely.ops import nearest_points, unary_union

from .osm import Way
from .region import Region

EYE_M = 1.7            # standing eye height
MAX_SNAP_M = 25.0      # a viewpoint further than this from any road is a typo, not a snap


def _overview(region: Region) -> dict:
    w, h = region.max_e - region.min_e, region.max_n - region.min_n
    ce = (region.min_e + region.max_e) / 2
    return {"id": "overview", "from": [ce, region.min_n + 0.04 * h], "look_at": [ce, region.min_n + 0.55 * h],
            "eye_m": round(0.32 * max(w, h)), "snap_to_road": False}


def resolve(region: Region, surface, road_ways: list[Way]) -> list[dict]:
    """surface: anything with .sample(e, n) -> height of the drawn terrain (meshes.TerrainSurface)."""
    roads = unary_union([w.line() for w in road_ways]) if road_ways else None
    out = []
    for spec in [_overview(region), *region.viewpoints]:
        fe, fn = map(float, spec["from"])
        te, tn = map(float, spec["look_at"])
        eye = float(spec.get("eye_m", EYE_M))
        snapped = 0.0
        if spec.get("snap_to_road"):
            if roads is None:
                raise ValueError(f"{region.id}: viewpoint {spec['id']!r} snaps to roads but there are none")
            p = nearest_points(roads, Point(fe, fn))[0]
            snapped = math.hypot(p.x - fe, p.y - fn)
            if snapped > MAX_SNAP_M:
                raise ValueError(f"{region.id}: viewpoint {spec['id']!r} is {snapped:.0f} m from the nearest road")
            fe, fn = p.x, p.y
        ground = float(surface.sample(fe, fn))
        target = float(surface.sample(te, tn)) + EYE_M  # look at head height, so street views stay level
        z = ground + eye
        de, dn = te - fe, tn - fn
        yaw = math.degrees(math.atan2((-dn) or 0.0, de))  # Unreal: +X east, +Y south; no -0.0 (-> -180)
        pitch = math.degrees(math.atan2(target - z, math.hypot(de, dn)))
        x, y = region.to_local(fe, fn)
        out.append({
            "id": spec["id"],
            "from_bng": [round(fe, 2), round(fn, 2)],
            "look_at_bng": [round(te, 2), round(tn, 2)],
            "eye_m": eye,
            "ground_m": round(ground, 2),
            "street_level": bool(spec.get("snap_to_road")),
            "snapped_m": round(snapped, 2),
            "location_cm": [round(x * 100, 1), round(-y * 100, 1), round(z * 100, 1)],
            "rotation_deg": {"pitch": round(pitch, 2), "yaw": round(yaw, 2), "roll": 0.0},
        })
    return out
