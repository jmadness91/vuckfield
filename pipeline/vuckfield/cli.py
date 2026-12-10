"""Command line: python -m vuckfield <command> <region>"""
from __future__ import annotations

import argparse
import json

from . import region, surround, textures, world
from .build import build
from .region import REGIONS_DIR, Region


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vuckfield")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="fetch data and generate meshes for a region")
    b.add_argument("region", help="region id; 'all'; or 'changed': only regions whose inputs changed since built")
    b.add_argument("--refresh", action="store_true", help="re-download source data")
    b.add_argument("--jobs", type=int, default=3, help="changed: regions built at once (each its own process)")
    b.add_argument("--dry-run", action="store_true", help="changed: list what would be rebuilt, and why")
    sub.add_parser("regions", help="list and validate region definitions")
    sub.add_parser("world", help="join the built regions into build/world/manifest.json (world.json)")
    s = sub.add_parser("surround", help="coarse LIDAR ground round the world: build/world/surround.glb (#17)")
    s.add_argument("--refresh", action="store_true", help="re-download the coarse DTM")
    args = p.parse_args(argv)
    textures.DISK_CACHE = region.BUILD_DIR.parent / "textures"  # the maps made once and kept (#125)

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
    if args.region == "changed":
        return build_changed(args.jobs, args.dry_run)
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


ALIGN = ("import sys\nfrom vuckfield.build import region_alignment\nfrom vuckfield.region import Region\n"
         "for r in sys.argv[1:]:\n    region_alignment(Region.load(r))\n")


def build_changed(jobs: int, dry_run: bool) -> int:
    """Rebuild only the regions whose inputs (inputs.py) differ from what their build recorded, several at once, each
    in its own process; then rejoin the world (D108.2). Every region's OSM shift is settled first, alone, as
    unreal/Scripts/check_plan.py does: a build writes a stale neighbour's shift, and two builds must not race on it."""
    import subprocess
    import sys
    import time
    from concurrent.futures import ThreadPoolExecutor

    from . import inputs

    ids = sorted(p.stem for p in REGIONS_DIR.glob("*.json"))
    why = {r: inputs.stale(r) for r in ids}
    todo = [r for r in ids if why[r]]
    for r in ids:
        print(f"  {r:16} {'rebuild: ' + ', '.join(why[r]) if why[r] else 'as built'}")
    if dry_run:
        print("nothing to rebuild" if not todo else f"would rebuild {len(todo)} of {len(ids)}")
        return 0
    if not todo:
        print("nothing to rebuild")
        return rejoin()  # world.json's walks or viewpoints may have changed: the join is cheap
    logs = Region.load(ids[0]).build_dir.parent.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    py, cwd = sys.executable, inputs.PIPELINE
    if subprocess.run([py, "-c", ALIGN, *ids], cwd=cwd).returncode:
        print("settling the regions' OSM shifts failed")
        return 1
    took = {r: (inputs.recorded(r) or {}).get("seconds", 0) for r in ids}

    def one(rid: str, log: str = "log") -> tuple[str, int]:
        t = time.time()
        with open(logs / f"{rid}.{log}", "w", encoding="utf-8") as f:
            code = subprocess.run([py, "-m", "vuckfield", "build", rid], cwd=cwd, stdout=f,
                                  stderr=subprocess.STDOUT).returncode
        print(f"  built {rid}: {'ok' if code == 0 else 'FAILED'} in {time.time() - t:.0f} s", flush=True)
        return rid, code

    order = sorted(todo, key=lambda r: -expected_seconds(r, took))  # longest first, so the last to finish starts early
    print(f"building {', '.join(order)} ({jobs} at a time; logs in {logs}) ...", flush=True)
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        failed = [r for r, code in ex.map(one, order) if code]
    for rid in list(failed):  # e.g. two builds fetching one file: once more, alone (its first log kept)
        if one(rid, "retry.log")[1] == 0:
            failed.remove(rid)
    print(f"{len(todo) - len(failed)} of {len(todo)} built in {(time.time() - t0) / 60:.1f} min"
          + (f"; FAILED: {', '.join(failed)} (see {logs})" if failed else ""))
    return 1 if failed else rejoin()


def _area(rid: str) -> float:
    g = Region.load(rid)
    return (g.max_e - g.min_e) * (g.max_n - g.min_n)


def expected_seconds(rid: str, took: dict[str, float]) -> float:
    """A region's last build time; one never built is guessed from its area at the others' mean seconds per m^2."""
    if took.get(rid):
        return took[rid]
    known = [(s, _area(r)) for r, s in took.items() if s]
    rate = sum(s for s, _ in known) / sum(a for _, a in known) if known else 1.0
    return _area(rid) * rate


def rejoin() -> int:
    if not world.WORLD_FILE.exists():
        return 0
    try:
        world.build()
    except ValueError as e:
        print(f"world not rejoined: {e}")
        return 1
    return 0
