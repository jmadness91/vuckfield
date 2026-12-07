"""The joined world: every region at its offset from one world origin, and walks that cross region seams.

`world.json` (repo root) names the regions, the world origin (BNG) and the cross-region walks. A world walk
is a list of legs, each an ordinary walk in one region's JSON (`walks`), so each leg is routed on that
region's own road graph and drawn surface; a leg that starts or ends on its region's edge does so exactly
where its road crosses the edge, so consecutive legs must meet there in 3D (MAX_SEAM_GAP_M): the neighbours'
OSM shifts blend to the same value on the seam (D22) and they share the terrain grid. The result, build/world/manifest.json, is what the
Unreal importer turns into one level with all regions in place (D2: offsets are BNG deltas in cm).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .region import BUILD_DIR, REPO_ROOT, Region

WORLD_FILE = REPO_ROOT / "world.json"
WORLD_BUILD = BUILD_DIR.parent / "world"
MAX_SEAM_GAP_M = 0.05


def nearby_regions(region: Region, reach_m: float, path: Path = WORLD_FILE) -> list[Region]:
    """The other regions of the world within reach_m of `region`'s bbox: they shape its OSM shift near
    the seams (D22). None if the region is not part of a world."""
    if not path.exists():
        return []
    ids = load_definition(path)["regions"]
    if region.id not in ids:
        return []
    out = []
    for rid in ids:
        if rid == region.id:
            continue
        r = Region.load(rid)
        gap_e = max(r.min_e - region.max_e, region.min_e - r.max_e, 0.0)
        gap_n = max(r.min_n - region.max_n, region.min_n - r.max_n, 0.0)
        if math.hypot(gap_e, gap_n) <= reach_m:
            out.append(r)
    return out


def seams(region: Region, path: Path = WORLD_FILE):
    """The parts of `region`'s outline it shares with the world's other regions (a MultiLineString, maybe empty):
    where a neighbour's drawing must meet its own."""
    import shapely
    mine = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n).boundary
    shared = [mine.intersection(shapely.box(r.min_e, r.min_n, r.max_e, r.max_n).boundary)
              for r in nearby_regions(region, 0.0, path)]
    lines = [g for part in shared for g in getattr(part, "geoms", [part]) if g.geom_type == "LineString" and g.length > 0]
    return shapely.MultiLineString(lines) if lines else shapely.MultiLineString()


def load_definition(path: Path = WORLD_FILE) -> dict:
    return json.loads(path.read_text())


def offset_cm(region_origin: dict, world_origin: dict) -> list[float]:
    """Where a region's local origin sits in the world level: east -> +X, north -> -Y, cm."""
    return [round((region_origin["e"] - world_origin["e"]) * 100, 1),
            round(-(region_origin["n"] - world_origin["n"]) * 100, 1), 0.0]


def build(definition: dict | None = None, build_dir: Path = BUILD_DIR, out_dir: Path = WORLD_BUILD) -> dict:
    definition = definition or load_definition()
    origin = definition["origin_bng"]
    manifests, offsets = {}, {}
    for rid in definition["regions"]:
        path = build_dir / rid / "manifest.json"
        if not path.exists():
            raise FileNotFoundError(f"region {rid} is not built: python -m vuckfield build {rid}")
        manifests[rid] = json.loads(path.read_text())
        offsets[rid] = offset_cm(manifests[rid]["coordinates"]["origin_bng"], origin)

    for rid, m in manifests.items():  # the shift field near a seam is only right if both sides agree on it (D22)
        for other, seen in m.get("osm_alignment", {}).get("nearby", {}).items():
            now = manifests.get(other, {}).get("osm_alignment", {})
            if other in manifests and (seen["dx_east_m"], seen["dy_north_m"]) != (now.get("dx_east_m"), now.get("dy_north_m")):
                raise ValueError(f"region {rid} was built with an older OSM shift for {other}: "
                                 f"python -m vuckfield build {rid}")

    def bbox(m):  # a region's BNG box from its manifest, if it says
        c = m.get("coordinates", {})
        ext, o = c.get("extent_local_m"), c.get("origin_bng")
        return None if ext is None or o is None else (o["e"] + ext["x_east"][0], o["n"] + ext["y_north"][0],
                                                     o["e"] + ext["x_east"][1], o["n"] + ext["y_north"][1])

    for rid, m in manifests.items():  # ground a region drew past its edge (#20) must not lie in a region added since
        for w, s, e, n in m.get("terrain_apron", {}).get("boxes_bng", []):
            for other, om in manifests.items():
                b = bbox(om) if other != rid else None
                if b and min(e, b[2]) - max(w, b[0]) > 1e-6 and min(n, b[3]) - max(s, b[1]) > 1e-6:
                    raise ValueError(f"region {rid} draws ground past its edge where {other} now is: "
                                     f"python -m vuckfield build {rid}")

    def shifted(points, rid):
        dx, dy, dz = offsets[rid]
        return [[round(x + dx, 1), round(y + dy, 1), round(z + dz, 1)] for x, y, z in points]

    walks = []
    for spec in definition.get("walks", []):
        points, gaps, length = [], [], 0.0
        for rid, walk_id in spec["legs"]:
            leg = next((w for w in manifests[rid].get("walks", []) if w["id"] == walk_id), None)
            if leg is None:
                raise ValueError(f"world walk {spec['id']!r}: region {rid} has no walk {walk_id!r}")
            pts = shifted(leg["points_cm"], rid)
            if points:
                gap = math.dist(points[-1], pts[0]) / 100  # 3D: a step counts as much as a jog
                if gap > MAX_SEAM_GAP_M:
                    raise ValueError(f"world walk {spec['id']!r}: legs do not meet at the {rid} seam "
                                     f"({gap:.2f} m apart; max {MAX_SEAM_GAP_M} m)")
                gaps.append(round(gap, 3))
                pts = pts[1:]
            points += pts
            length += leg["length_m"]
        walks.append({"id": spec["id"], "length_m": round(length, 1), "seam_gaps_m": gaps, "points_cm": points})

    viewpoints = []
    for rid, vid in definition.get("viewpoints", []):
        vp = next((v for v in manifests[rid].get("viewpoints", []) if v["id"] == vid), None)
        if vp is None:
            raise ValueError(f"world viewpoint: region {rid} has no viewpoint {vid!r}")
        viewpoints.append({"id": f"{rid}--{vid}", "location_cm": shifted([vp["location_cm"]], rid)[0],
                           "rotation_deg": vp["rotation_deg"]})

    start_rid = definition["start_region"]
    ps = manifests[start_rid].get("player_start")
    manifest = {
        "world": definition["id"],
        "name": definition["name"],
        "origin_bng": origin,
        "regions": [{"id": rid, "name": manifests[rid]["name"], "offset_cm": offsets[rid]} for rid in definition["regions"]],
        "player_start": ({"location_cm": shifted([ps["location_cm"]], start_rid)[0], "yaw_deg": ps["yaw_deg"]}
                         if ps else None),
        "walks": walks,
        "viewpoints": viewpoints,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
