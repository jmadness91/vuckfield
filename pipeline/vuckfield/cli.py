"""Command line: python -m vuckfield <command> <region>"""
from __future__ import annotations

import argparse
import json

from . import surround, world
from .build import build
from .region import REGIONS_DIR, Region


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vuckfield")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="fetch data and generate meshes for a region")
    b.add_argument("region", help="region id, or 'all'")
    b.add_argument("--refresh", action="store_true", help="re-download source data")
    sub.add_parser("regions", help="list and validate region definitions")
    sub.add_parser("world", help="join the built regions into build/world/manifest.json (world.json)")
    s = sub.add_parser("surround", help="coarse LIDAR ground round the world: build/world/surround.glb (#17)")
    s.add_argument("--refresh", action="store_true", help="re-download the coarse DTM")
    args = p.parse_args(argv)

    if args.cmd == "regions":
        for path in sorted(REGIONS_DIR.glob("*.json")):
            r = Region.load(path.stem)
            print(f"{r.id:20} {r.max_e - r.min_e:.0f}m x {r.max_n - r.min_n:.0f}m  {r.name}")
        return 0
    if args.cmd == "world":
        w = world.build()
        print(json.dumps({"world": w["world"], "regions": w["regions"],
                          "walks": [{k: x[k] for k in ("id", "length_m", "seam_gaps_m")} for x in w["walks"]]}, indent=2))
        return 0
    if args.cmd == "surround":
        s = surround.build(refresh=args.refresh)
        print(json.dumps({k: s[k] for k in ("file", "triangles", "rings")}, indent=2))
        return 0
    ids = sorted(p.stem for p in REGIONS_DIR.glob("*.json")) if args.region == "all" else [args.region]
    for region_id in ids:
        manifest = build(region_id, refresh=args.refresh)
        print(json.dumps({k: manifest[k] for k in ("region", "counts")}, indent=2))
    if world.WORLD_FILE.exists():
        missing = [r for r in world.load_definition()["regions"] if not (Region.load(r).build_dir / "manifest.json").exists()]
        if missing:
            print(f"world not rejoined: {', '.join(missing)} not built")
        elif args.region == "all":
            world.build()  # keep build/world in step with its regions; every region is fresh, so it must join
        else:
            try:
                world.build()
            except ValueError as e:  # a neighbour built by older code or against an older shift
                print(f"world not rejoined: {e}")
    return 0
