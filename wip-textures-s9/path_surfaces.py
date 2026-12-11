"""Footway-class ways (meshes.FOOTWAY_CLASSES) inside the regions' boxes: length (m) and area (length x width, m^2) by
surface group, world-wide (each way counted once, clipped to the union of the boxes).

usage: python -I path_surfaces.py <pipeline dir> <repo root>"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import shapely  # noqa: E402

from vuckfield import meshes, osm  # noqa: E402
from vuckfield.region import Region  # noqa: E402

root = Path(sys.argv[2])
regions = [Region.load(p.stem) for p in sorted((root / "regions").glob("*.json"))]
world = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in regions])
UNSEALED = {"ground", "dirt", "grass", "gravel", "compacted", "fine_gravel", "mud", "earth", "unpaved", "sand",
            "woodchips", "pebblestone", "rock"}
SEALED = {"asphalt", "concrete", "tarmac"}
FLAGS = {"paving_stones", "paved", "sett", "concrete:plates", "bricks", "unhewn_cobblestone", "cobblestone"}
ways = {}
for r in regions:
    for w in osm.read_ways(r.cache_dir / "map.osm"):
        if w.tags.get("highway") in meshes.FOOTWAY_CLASSES:
            ways[w.id] = w
length, area = defaultdict(float), defaultdict(float)
for w in ways.values():
    s = w.tags.get("surface")
    hw = w.tags["highway"]
    group = ("asphalt" if s in SEALED else "unsealed" if s in UNSEALED else "flags" if s in FLAGS
             else f"other:{s}" if s else f"untagged {hw}{' (sidewalk)' if w.tags.get('footway') == 'sidewalk' else ''}")
    inside = w.line().intersection(world).length
    length[group] += inside
    area[group] += inside * (meshes.road_width(w) or 0)
total = sum(area.values())
for g in sorted(length, key=lambda g: -area[g]):
    print(f"  {g:34s} {length[g]:8.0f} m  {area[g]:8.0f} m^2  ({100 * area[g] / total:4.1f} %)")
print(f"  {'total':34s} {sum(length.values()):8.0f} m  {total:8.0f} m^2")
