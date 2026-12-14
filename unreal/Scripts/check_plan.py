"""What an Unreal check must re-check, and afterwards what it verified (D47). Run by build_headless.ps1 with the
pipeline's venv; stdlib only.

    check_plan.py pipeline [--force | --missing] [--jobs 3] [REGION ...]
        Build the regions with the pipeline, several at once, each in its own process (every region's OSM shift is
        settled first, so no two builds write the same file; a build that fails is retried alone). --force: all of
        them; --missing: those not built; neither: those whose build is stale by the pipeline's own record of what it
        read (vuckfield.inputs.stale, D108.2: code, packages, env, the region, its neighbours, its data), as
        `python -m vuckfield build changed` decides (#122). build_headless.ps1 then joins the world again.
    check_plan.py plan [--full] [--afters] [--engine DIR] [--pace sprint|walk] [REGION ...]  -> .../plan.json
        Fingerprint what Unreal would import: per region its manifest (less built_at) and every file the importer
        loads; the world's manifest and surround; the Unreal side (UNREAL_SIDE) and the engine. Against the record
        of passing runs: a region whose fingerprint matches (and whose level exists) is carried over; one that
        differs is re-checked in its own level (import, verify, screenshots, the walks that are not legs of a world
        walk: the world walks cover those); the world level is rebuilt whenever anything changed. In it (D57) a
        world walk is walked again if its route comes within WALK_NEAR_M + LOST_M of what a region the world was
        last verified without (re-checked, or newer than the world's record) draws now or drew then, or its own
        manifest entry changed, or it was last walked at another pace; a viewpoint is shot again if such a region
        lies in its view (VIEW_HALF_ANGLE_DEG either side, any distance) or beside it, or its entry changed, or its
        PNG is not the one recorded. The rest are carried over with the commit they were verified on. Anything else
        in the world manifest, the surround or world.json changing: every viewpoint and walk. Import folders a
        passing run made are placed from, not imported again. --full, or no record, or a different Unreal side or
        engine, or no full check in the last FULL_EVERY_H hours: every region re-checked, every world viewpoint and
        walk, nothing reused from earlier runs. With --afters (a tier, whose prestart.json is its own), the due
        camera files' afters (#139): prestart's placements, and
        each camera prestart could not place (on ground the change adds) placed again on the new build, an after
        with no before.
    check_plan.py plan --quick ...
        The quick tier (#103): the world level only. A region is imported again if it differs from what the world
        level was last built with; the world is rebuilt; its viewpoints near those regions are shot (D57's
        selection); no region level, no region shot, one short smoke walk. Recorded as quick-verified: the region
        levels and D57's world record (walks) keep vouching only for what a full or changed run checked.
    check_plan.py prestart [--full] [--engine DIR]   -> unreal/Saved/Vuckfield/prestart.json, BEFORE the pipeline
        What the editor does while the pipeline builds (#103): the committed camera files due (world-builder/cameras,
        not yet shot by a passing check in their present form), placed and sight-tested on build/ as it stands (the
        build before the change), whose befores it shoots on the world level as last verified; and the imports it
        may reuse. Clears the ready markers and the go file.
    check_plan.py go [--abort WHY]  -> go.json: the plan is made (or the run is off); the editor goes on
    check_plan.py begin           before the editor starts: the record forgets what this run will rebuild, so a
                                  run that then fails (or is killed, or skips walks) leaves it unverified
    check_plan.py record          -> unreal/Saved/Vuckfield/verified.json, after a complete run that PASSed;
                                  camera files with an after of every camera -> cameras_done.json
    check_plan.py prune           after record, with no editor open (D149.1): every import folder of a region the
                                  recorded run built a level for, other than those the run placed or a level names,
                                  deleted on disk (the run's editor left them: there it took 25-33 s a folder)
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "build"
OUT = REPO / "unreal" / "Saved" / "Vuckfield"
PLAN = OUT / "plan.json"
RECORD = OUT / "verified.json"
PRESTART = OUT / "prestart.json"
GO = OUT / "go.json"
READY = OUT / "ready"  # a marker per region whose build/ is final for this run (the editor may import it)
CAMERAS = OUT / "cameras"  # <file stem>/before|after/<id>.png and before/spec.json
CAMERAS_DONE = OUT / "cameras_done.json"
REGISTRY = REPO / "world-builder" / "cameras"
PIPELINE_INPUTS = ["pipeline/vuckfield", "pipeline/pyproject.toml", "regions", "world.json"]
# What turns build/ into levels and decides what counts as verified: a change here re-checks every region afresh.
UNREAL_SIDE = ["unreal/Vuckfield.uproject", "unreal/Config", "unreal/Content/Python", "unreal/Scripts/build_headless.ps1",
               "unreal/Scripts/build_headless.py", "unreal/Scripts/check_plan.py"]
NOT_UNREAL_SIDE = {"unreal/Content/Python/vuckfield_ue/experiment.py"}  # experiment.ps1 only; never in a check
CONTENT = "/Game/Vuckfield"  # vuckfield_ue.CONTENT_ROOT: a region's imports are under Regions/<id, _ for ->
# Each region's OSM shift, computed (and cached in build/regions/<id>/alignment.json) before the parallel builds.
ALIGN = ("import sys\nfrom vuckfield.build import region_alignment\nfrom vuckfield.region import Region\n"
         "for r in sys.argv[1:]:\n    region_alignment(Region.load(r))\n")
# Why each region's build is stale ([] when it is not) and how long it should take (its last build's, else guessed
# from its area, as `build changed` orders them: the first run after D108.2 has no record), from the pipeline's records
# (D108.2): asked of the venv this runs with, so this script stays stdlib-only and agrees with `build changed`.
STALE = ("import json, sys\nfrom vuckfield import inputs\nfrom vuckfield.cli import expected_seconds\n"
         "ids = sys.argv[1:]\ntook = {r: (inputs.recorded(r) or {}).get('seconds', 0) for r in ids}\n"
         "print(json.dumps({r: {'why': inputs.stale(r), 'seconds': expected_seconds(r, took)} for r in ids}))\n")
# The world level's carry-over (D57). A region's extent is what it draws: its box, every mesh's bounds (a terrain
# apron, a landmark or building drawn by the region holding most of it) and every crown. A world walk passing within
# WALK_NEAR_M of a changed region's extent is walked again; the walker may stray LOST_M (walk.py) off its route.
WALK_NEAR_M = 50.0
LOST_M = 10.0  # vuckfield_ue.walk.LOST_M (a test holds them equal)
# A viewpoint sees a changed region if part of its extent (grown by WALK_NEAR_M) lies within VIEW_HALF_ANGLE_DEG of
# where it looks, at any distance, or within VIEW_NEAR_M in any direction (under or behind the camera). The shots'
# horizontal field of view is 90 degrees; looking down, a frame's bottom corners reach wider: 49 degrees at a pitch
# of -11 (the steepest viewpoint now), 60 at -30.
VIEW_HALF_ANGLE_DEG = 60.0
VIEW_NEAR_M = 150.0
FULL_EVERY_H = 24  # a -Changed check is full when the last full one is older than this: nothing is carried over


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def _combine(items: dict) -> str:
    h = hashlib.sha256()
    for k, v in sorted(items.items()):
        h.update(f"{k}\0{v}\n".encode())
    return h.hexdigest()


def defined_regions() -> list[str]:
    return sorted(p.stem for p in (REPO / "regions").glob("*.json"))


def built_regions() -> list[str]:
    return sorted(p.parent.name for p in (BUILD / "regions").glob("*/manifest.json"))


def region_content(rid: str) -> str:
    return f"{CONTENT}/Regions/{rid.replace('-', '_')}/"


def region_print(rid: str) -> dict:
    """The region's manifest, less its build time, and every file the importer loads from it."""
    d = BUILD / "regions" / rid
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m.pop("built_at", None)
    names = {info["file"] for info in m["files"].values()}
    if m.get("trees"):
        names |= {m["trees"]["file"], *(p["file"] for p in m["trees"]["prototypes"].values())}
    if (m.get("cars") or {}).get("count"):  # #157: the importer draws a stand-in for each row
        names.add(m["cars"]["file"])
    files = {name: sha1(d / name) for name in sorted(names)}
    return {"fingerprint": _combine({"manifest": hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest(),
                                     **files}), "files": files}


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def world_manifest() -> dict:
    return json.loads((BUILD / "world" / "manifest.json").read_text(encoding="utf-8"))


def world_print() -> dict | None:
    """The world's manifest and surround as a whole, and in parts (D57): each walk's and each viewpoint's own entry,
    and the rest (everything else in the manifest, the surround, world.json)."""
    d = BUILD / "world"
    if not (d / "manifest.json").exists():
        return None
    files = {n: sha1(d / n) for n in ("manifest.json", "surround.json", "surround.glb") if (d / n).exists()}
    m = world_manifest()
    spec = REPO / "world.json"
    rest = {**{n: h for n, h in files.items() if n != "manifest.json"}, "world.json": sha1(spec) if spec.exists() else "",
            "manifest": _digest({k: v for k, v in m.items() if k not in ("walks", "viewpoints")})}
    return {"fingerprint": _combine(files), "files": files, "id": m["world"], "regions": [r["id"] for r in m["regions"]],
            "rest": _combine(rest), "walk_prints": {w["id"]: _digest(w) for w in m.get("walks", [])},
            "view_prints": {v["id"]: _digest(v) for v in m.get("viewpoints", [])}}


def region_box_cm(rid: str, origin: dict | None) -> list[float] | None:
    """What the region draws, as a box in world-level cm (x east, y south of the world origin): [x0, y0, x1, y1].
    The union of its own box, every mesh's bounds and every crown. None if its build or manifest does not say (no
    build, no coordinates, a mesh without bounds): then every world walk and viewpoint counts as near it."""
    path = BUILD / "regions" / rid / "manifest.json"
    if not path.exists() or not origin:
        return None
    m = json.loads(path.read_text(encoding="utf-8"))
    c = m.get("coordinates")
    if not c or any("bounds_local_m" not in f for f in m.get("files", {}).values()):
        return None
    ox, oy = (c["origin_bng"]["e"] - origin["e"]) * 100, (origin["n"] - c["origin_bng"]["n"]) * 100
    boxes = [(b["x_east"], b["y_north"]) for b in [c["extent_local_m"]]
             + [f["bounds_local_m"] for f in m.get("files", {}).values()]]
    xs = [ox + x * 100 for (x0x1, _) in boxes for x in x0x1]
    ys = [oy - y * 100 for (_, y0y1) in boxes for y in y0y1]  # local y is north; world y is south
    trees = m.get("trees") and BUILD / "regions" / rid / m["trees"]["file"]
    if trees and trees.exists():  # trees.json rows: x_cm east, y_cm south of the region's origin, crown radius
        t = json.loads(trees.read_text(encoding="utf-8"))
        i = {f: t["fields"].index(f) for f in ("x_cm", "y_cm", "crown_radius_m")}
        for row in t["trees"]:
            r = row[i["crown_radius_m"]] * 100
            xs += [ox + row[i["x_cm"]] - r, ox + row[i["x_cm"]] + r]
            ys += [oy + row[i["y_cm"]] - r, oy + row[i["y_cm"]] + r]
    return [min(xs), min(ys), max(xs), max(ys)]


def _union(a, b):
    return None if a is None or b is None else [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _box_dist_cm(x: float, y: float, box) -> float:
    x0, y0, x1, y1 = box
    return math.hypot(max(x0 - x, 0.0, x - x1), max(y0 - y, 0.0, y - y1))


def walk_near(points_cm: list, box) -> bool:
    """Does the route (sampled every 5 m along its segments) come within WALK_NEAR_M + LOST_M of the box?"""
    if box is None:
        return True
    near = (WALK_NEAR_M + LOST_M) * 100
    if len(points_cm) == 1:
        return _box_dist_cm(points_cm[0][0], points_cm[0][1], box) <= near
    for (ax, ay, *_), (bx, by, *_) in zip(points_cm, points_cm[1:]):
        steps = max(1, math.ceil(math.hypot(bx - ax, by - ay) / 500))
        if any(_box_dist_cm(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps, box) <= near
               for i in range(steps + 1)):
            return True
    return False


def view_sees(vp: dict, box) -> bool:
    """Could the viewpoint's shot show part of the box (grown by WALK_NEAR_M)? Its outline is sampled every 10 m: a
    box the view's wedge reaches without crossing its outline holds the camera, which the near test catches."""
    if box is None:
        return True
    x, y = vp["location_cm"][0], vp["location_cm"][1]
    if _box_dist_cm(x, y, box) <= (VIEW_NEAR_M + WALK_NEAR_M) * 100:
        return True
    g = WALK_NEAR_M * 100
    x0, y0, x1, y1 = box[0] - g, box[1] - g, box[2] + g, box[3] + g
    yaw = vp["rotation_deg"]["yaw"]
    for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        steps = max(1, math.ceil(math.hypot(bx - ax, by - ay) / 1000))
        for i in range(steps + 1):
            px, py = ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps
            off = (math.degrees(math.atan2(py - y, px - x)) - yaw + 180) % 360 - 180
            if abs(off) <= VIEW_HALF_ANGLE_DEG:
                return True
    return False


def unreal_print() -> str:
    files = []
    for rel in UNREAL_SIDE:
        p = REPO / rel
        files += (sorted(f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
                  if p.is_dir() else [p] if p.exists() else [])
    return _combine({f.relative_to(REPO).as_posix(): sha1(f) for f in files
                     if f.relative_to(REPO).as_posix() not in NOT_UNREAL_SIDE})


def engine_version(engine: str | None) -> str | None:
    path = Path(engine or "") / "Engine" / "Build" / "Build.version"
    if not engine or not path.exists():
        return None
    v = json.loads(path.read_text())
    return f"{v['MajorVersion']}.{v['MinorVersion']}.{v['PatchVersion']}-{v['Changelist']}"


def level_exists(name: str) -> bool:
    return (REPO / "unreal" / "Content" / "Vuckfield" / "Maps" / f"L_{name.replace('-', '_')}.umap").exists()


def world_legs() -> list[list[str]]:
    """Every (region, walk) that is a leg of a world walk: the world level walks it, across the seams too."""
    path = REPO / "world.json"
    if not path.exists():
        return []
    spec = json.loads(path.read_text())
    return sorted({(rid, wid) for w in spec.get("walks", []) for rid, wid in w["legs"]})


def load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# --- pipeline ------------------------------------------------------------------------------------------------------

def ready(rid: str) -> None:
    """The region's build/ is final for this run: the editor, already started (#103), may import its files now. Only
    a region whose own build is done; every region's OSM shift is settled before any build starts."""
    READY.mkdir(parents=True, exist_ok=True)
    (READY / rid).write_text(now(), encoding="utf-8")


def stale_regions(ids: list[str]) -> dict[str, dict]:
    """{region: {"why": [the parts of its inputs that changed since its build; [] when it is current], "seconds": its
    expected build time}}: the pipeline's own records (vuckfield.inputs, D108.2), read in the venv this runs with."""
    out = subprocess.run([sys.executable, "-c", STALE, *ids], cwd=REPO / "pipeline", capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"reading the regions' build records failed: {out.stderr.strip()[-400:]}")
    return json.loads(out.stdout.strip().splitlines()[-1])


def to_build(ids: list[str], force: bool, missing: bool, stale: dict[str, dict]) -> list[str]:
    """The regions the pipeline must build: --force all; --missing those not built; otherwise those stale by their
    record (a region not built, or built before D108.2, is stale too)."""
    if force:
        return list(ids)
    if missing:
        return [r for r in ids if not (BUILD / "regions" / r / "manifest.json").exists()]
    return [r for r in ids if stale[r]["why"]]


def pipeline(ids: list[str], force: bool, missing: bool, jobs: int) -> int:
    py = sys.executable
    unknown = sorted(set(ids) - set(defined_regions()))
    if unknown:
        print(f"pipeline: no such region: {', '.join(unknown)} (regions/*.json)")
        return 2
    ids = ids or defined_regions()
    try:
        stale = stale_regions(defined_regions())
    except RuntimeError as exc:  # --force and --missing need no record: build, in name order
        if not (force or missing):
            raise
        print(f"pipeline: {exc}; building in name order")
        stale = {r: {"why": [], "seconds": 0} for r in defined_regions()}
    todo = to_build(ids, force, missing, stale)
    for rid in defined_regions():  # not built now: final already (the editor may import it while the rest build)
        if rid not in todo:
            ready(rid)
    for rid in ids:
        why = stale[rid]["why"]
        state = "rebuild" if rid in todo else "kept" if why else "as built"
        print(f"  {rid:16} {state}" + (f" ({', '.join(why)})" if why else ""))
    logs = OUT / "pipeline"
    logs.mkdir(parents=True, exist_ok=True)
    if not todo:
        print("pipeline: every region is built" if missing else "pipeline: every region as its inputs make it; not rebuilt")
        return 0
    t0 = time.time()
    # A build reads its neighbours' OSM shifts (D22) and writes any that are stale: settle them all first, alone.
    with open(logs / "_alignments.log", "w", encoding="utf-8") as f:
        if subprocess.run([py, "-c", ALIGN, *defined_regions()], cwd=REPO / "pipeline", stdout=f,
                          stderr=subprocess.STDOUT).returncode:
            print(f"pipeline: settling the regions' OSM shifts failed (see {logs / '_alignments.log'})")
            return 1

    def build(rid: str) -> tuple[str, int, float]:
        t = time.time()
        with open(logs / f"{rid}.log", "w", encoding="utf-8") as f:
            code = subprocess.run([py, "-m", "vuckfield", "build", rid], cwd=REPO / "pipeline", stdout=f,
                                  stderr=subprocess.STDOUT).returncode
        print(f"  built {rid}: {'ok' if code == 0 else 'FAILED'} in {time.time() - t:.0f} s", flush=True)
        if code == 0:
            ready(rid)
        return rid, code, time.time() - t

    order = sorted(todo, key=lambda r: -stale[r]["seconds"])  # longest first, so the last one to finish starts early
    print(f"pipeline: building {', '.join(order)} ({jobs} at a time) ...", flush=True)
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        results = {rid: (code, s) for rid, code, s in ex.map(build, order)}
    for rid in [r for r, (code, _) in results.items() if code]:  # e.g. two builds fetching one file: retry alone
        print(f"  retrying {rid} alone ...", flush=True)
        _, code, s = build(rid)
        results[rid] = (code, s)
    failed = [r for r, (code, _) in results.items() if code]
    print(f"pipeline: {len(todo) - len(failed)} of {len(todo)} built in {(time.time() - t0) / 60:.1f} min"
          + (f"; FAILED: {', '.join(failed)} (see {logs})" if failed else ""))
    return 1 if failed else 0



# --- plan ----------------------------------------------------------------------------------------------------------

def shot_file(vid: str) -> Path:
    return OUT / "screenshots" / "world" / f"{vid}.png"


def world_selection(world: dict, was: dict | None, prints: dict, recheck: list[str], boxes: dict,
                    pace: str) -> tuple[list[str], list[str], dict]:
    """The world viewpoints to shoot and walks to walk in a run that rebuilds the world level, and what it carries
    over from the world's record (D57). Every one of them unless the world was verified before with the same rest
    (manifest less its walks and viewpoints, surround, world.json) and its level is still there. Otherwise those
    near a region the world was not verified with (re-checked now, or newer than the world's record), by what it
    draws now and drew then; those whose entry changed; a walk last walked at another pace; a shot whose file is
    gone or was replaced since."""
    m = world_manifest()
    vps, routes = m.get("viewpoints", []), m.get("walks", [])
    if not was or was.get("rest") != world["rest"] or "shots" not in was or not level_exists(world["id"]):
        return [v["id"] for v in vps], [w["id"] for w in routes], {"walks": [], "shots": {}}
    stale = [r for r in world["regions"]
             if r in recheck or was["regions"].get(r) != (prints.get(r) or {}).get("fingerprint")]
    near = [_union(boxes.get(r), was.get("boxes", {}).get(r, boxes.get(r))) for r in stale]
    done = {w["id"]: w for w in was["walks"]}
    walks = [w["id"] for w in routes if w["id"] not in done or done[w["id"]].get("pace") != pace
             or was["walk_prints"].get(w["id"]) != world["walk_prints"][w["id"]]
             or any(walk_near(w["points_cm"], b) for b in near)]
    shots = [v["id"] for v in vps if v["id"] not in was["shots"]
             or was["view_prints"].get(v["id"]) != world["view_prints"][v["id"]]
             or not shot_file(v["id"]).exists() or sha1(shot_file(v["id"])) != was["shots"][v["id"]].get("sha1")
             or any(view_sees(v, b) for b in near)]
    carried = {"walks": [done[w["id"]] for w in routes if w["id"] not in walks],
               "shots": {v["id"]: was["shots"][v["id"]] for v in vps if v["id"] not in shots}}
    return shots, walks, carried


def stale_full(rec: dict) -> bool:
    """Is the record's last full check older than FULL_EVERY_H (or unknown)? Carried walks are re-walked only when
    something near them changes, so a margin too small would never show; a full check now and then walks them all."""
    try:
        last = datetime.datetime.fromisoformat(rec["full_date"])
    except (KeyError, TypeError, ValueError):
        return True
    return datetime.datetime.now() - last > datetime.timedelta(hours=FULL_EVERY_H)


def level_record(rec: dict | None) -> dict | None:
    """What the world level holds as a passing run left it (#103): the world record of the run that last rebuilt it,
    quick or not; before #103 the world record alone said so."""
    if not rec:
        return None
    return rec["level"] if "level" in rec else rec.get("world")


def vouched_folders(rec: dict | None) -> dict:
    """Import folders (content path -> meshes) that passing runs made and the record still vouches for."""
    if not rec:
        return {}
    parts = [*rec.get("regions", {}).values(), *([rec["world"]] if rec.get("world") else []),
             *([rec["quick"]] if rec.get("quick") else [])]
    return {d: paths for part in parts for d, paths in part.get("folders", {}).items()}


def plan_quick(regions: list[str], engine: str | None, pace: str) -> dict:
    """The quick tier (#103): the world level only, from what it was last built with."""
    side, eng = unreal_print(), engine_version(engine)
    prints = {rid: region_print(rid) for rid in regions}
    world = world_print()
    rec = load(RECORD)
    why = ("no passing run recorded" if rec is None
           else f"the Unreal side changed since {rec['unreal_commit']}" if rec["unreal"] != side
           else f"the engine changed ({rec['engine']} -> {eng})" if eng and rec["engine"] != eng else None)
    lvl = None if why else level_record(rec)
    recheck = [r for r in regions if not lvl or lvl.get("regions", {}).get(r) != prints[r]["fingerprint"]]
    world_changed = world is not None and (bool(recheck) or lvl is None or lvl["fingerprint"] != world["fingerprint"]
                                           or not level_exists(world["id"]))
    origin = world_manifest().get("origin_bng") if world else None
    boxes = {r: region_box_cm(r, origin) for r in world["regions"]} if world else {}
    shots, _, world_carry = (world_selection(world, lvl, prints, recheck, boxes, pace) if world_changed
                             else ([], [], {"walks": [], "shots": {}}))
    walks = world_manifest().get("walks", []) if world else []
    return {"made": now(), "mode": "quick" if world_changed else "nothing", "why_full": None,
            "why_all": why or (None if lvl else "the world level has no passing record"),
            "full_due": rec is None or stale_full(rec), "commit": git("rev-parse", "--short", "HEAD"),
            "dirty": bool(git("status", "--porcelain", "--", *PIPELINE_INPUTS, *UNREAL_SIDE)),
            "engine": eng, "unreal": side, "regions": prints, "world": world, "recheck": recheck, "carry": {},
            "world_rebuilt": world_changed, "reuse": {} if why else vouched_folders(rec), "pace": pace,
            "world_boxes": boxes, "world_shots": shots, "world_walks": [], "world_carry": world_carry,
            "smoke_walk": walks[0]["id"] if walks else None, "skip_walks": []}


def cameras_after() -> dict:
    """The afters of the due camera files (#139): {stem: {issue, lane, what, sha1, befores, level_commit, "cameras":
    [placed, in the file's order], "late": [ids], "missing": [ids]}}. Prestart placed the cameras on build/ as it
    stood before the pipeline; a camera on ground the change adds could not be placed there, so it has no before. It
    is placed again here, on the build the pipeline made, and shot as an after ("late"); one still not placed is
    "missing", and its file is not done. A camera prestart placed keeps that placement: its after must match its
    before."""
    pre = load(PRESTART) or {}
    files = pre.get("cameras") or {}
    errors = {s for s in (pre.get("errors") or {}) if s != "*"} - set(files)
    out, again = {}, []
    for stem in sorted(set(files) | errors):
        path = REGISTRY / f"{stem}.json"
        try:
            ids = [c["id"] for c in json.loads(path.read_text(encoding="utf-8"))["cameras"]]
        except (OSError, ValueError, KeyError, TypeError):  # gone or unreadable: prestart said why
            continue
        f = files.get(stem)
        if f is not None and f["sha1"] != sha1(path):  # changed since prestart: not the file whose befores were shot
            continue
        have = {c["id"] for c in f["cameras"]} if f else set()
        out[stem] = {"sha1": sha1(path), "ids": ids,
                     **({k: f.get(k) for k in ("issue", "lane", "what", "befores", "level_commit")} if f
                        else {"befores": "none", "level_commit": None}), "placed": f["cameras"] if f else []}
        if set(ids) - have:
            again.append(path)
    placed = {}
    if again:
        cm = _cameras_module()
        try:
            placed = cm.prepare(again, BUILD, cm.origin(REPO))
        except Exception as exc:  # noqa: BLE001 - nothing placed again: those cameras stay missing
            print(f"  cameras not placed again after the pipeline: {type(exc).__name__}: {exc}")
    for stem, f in out.items():
        before = {c["id"]: c for c in f.pop("placed")}
        now = {c["id"]: c for c in (placed.get(stem) or {}).get("cameras", [])}
        for k in ("issue", "lane", "what"):
            if f.get(k) is None and placed.get(stem):
                f[k] = placed[stem].get(k)
        ids = f.pop("ids")
        f["late"] = [i for i in ids if i not in before and i in now]
        f["missing"] = [i for i in ids if i not in before and i not in now]
        f["cameras"] = [before.get(i) or {**now[i], "late": True} for i in ids if i in before or i in now]
    return out


def plan(ids: list[str], full: bool, engine: str | None, pace: str = "sprint", quick: bool = False,
         afters: bool = False) -> int:
    """afters: the run started the editor before the pipeline (a tier: prestart.json is this run's), so it shoots the
    due camera files' afters; another run would read an older run's prestart."""
    regions = ids or built_regions()
    if quick:
        p = plan_quick(regions, engine, pace)
        p["cameras"] = cameras_after() if afters and p["mode"] != "nothing" else {}
        save(PLAN, p)
        print(f"plan ({p['mode']}{', quick' if p['mode'] == 'nothing' else ''}"
              f"{': everything, ' + p['why_all'] if p['why_all'] else ''}) on {p['commit']}"
              f"{' (uncommitted changes)' if p['dirty'] else ''}")
        print(f"  import again: {', '.join(p['recheck']) or 'no region'}; the world level: {len(p['world_shots'])} of "
              f"{len(p['world']['view_prints']) if p['world'] else 0} viewpoints, smoke walk {p['smoke_walk']}")
        if p["full_due"]:
            print(f"  A FULL CHECK IS DUE: none recorded in the last {FULL_EVERY_H} h")
        print_cameras(p["cameras"])
        return 0
    side, eng = unreal_print(), engine_version(engine)
    prints = {rid: region_print(rid) for rid in regions}
    world = world_print()
    rec = load(RECORD)
    why = ("asked for" if full or ids else "no passing run recorded" if rec is None
           else f"the Unreal side changed since {rec['unreal_commit']}" if rec["unreal"] != side
           else f"the engine changed ({rec['engine']} -> {eng})" if eng and rec["engine"] != eng
           else f"no full check in the last {FULL_EVERY_H} h (D57)" if stale_full(rec) else None)
    old = {} if why else rec["regions"]
    recheck = [r for r in regions if not (r in old and old[r]["fingerprint"] == prints[r]["fingerprint"]
                                          and level_exists(r))]
    carry = {r: {k: old[r][k] for k in ("commit", "date")} for r in regions if r not in recheck}
    was = None if why else rec.get("world")
    world_changed = world is not None and (
        bool(recheck) or was is None or was["fingerprint"] != world["fingerprint"] or not level_exists(world["id"])
        or was["regions"] != {r: prints[r]["fingerprint"] for r in world["regions"] if r in prints}
        or any(w.get("pace") != pace for w in was["walks"])  # walked at another pace: walk again (D57)
        # a quick run (#103) rebuilt the level since D57's record, or a run voided it: it holds something else
        or ("level" in rec and (rec["level"] is None or rec["level"].get("mode") == "quick")))
    mode = "full" if why else "changed" if recheck or world_changed else "nothing"
    # Import folders (content path -> its meshes) that passing runs made and the record still vouches for.
    reuse = {} if why else vouched_folders(rec)
    origin = world_manifest().get("origin_bng") if world else None
    boxes = {r: region_box_cm(r, origin) for r in world["regions"]} if world else {}
    shots, walks, world_carry = (world_selection(world, was, prints, recheck, boxes, pace) if world_changed
                                 else ([], [], {"walks": [], "shots": {}}))
    p = {"made": now(), "mode": mode, "why_full": why, "commit": git("rev-parse", "--short", "HEAD"),
         "dirty": bool(git("status", "--porcelain", "--", *PIPELINE_INPUTS, *UNREAL_SIDE)),
         "engine": eng, "unreal": side, "regions": prints, "world": world, "recheck": recheck, "carry": carry,
         "world_rebuilt": world_changed, "reuse": reuse, "pace": pace, "world_boxes": boxes,
         "world_shots": shots, "world_walks": walks, "world_carry": world_carry,
         # in a changed-only run a region's world-walk legs are walked in the world, not again in its own level
         "skip_walks": [] if why or world is None else [leg for leg in world_legs() if leg[0] in recheck],
         "cameras": cameras_after() if afters and mode != "nothing" else {}}
    save(PLAN, p)
    print(f"plan ({mode}{': ' + why if why else ''}) on {p['commit']}{' (uncommitted changes)' if p['dirty'] else ''}")
    n_vps, n_walks = len(world["view_prints"]) if world else 0, len(world["walk_prints"]) if world else 0
    print(f"  re-check in Unreal: {', '.join(recheck) or 'no region'}"
          + (f"; the world level: {len(shots)} of {n_vps} viewpoints, {len(walks)} of {n_walks} walks"
             if world_changed else ""))
    for r, c in carry.items():
        print(f"  carried over: {r} (outputs as verified on {c['commit']}, {c['date'][:16]})")
    for w in world_carry["walks"]:
        print(f"  carried over: world walk {w['id']} (as verified on {w['commit']})")
    if world_carry["shots"]:
        print(f"  carried over: world viewpoints {', '.join(world_carry['shots'])}")
    if p["skip_walks"]:
        print(f"  walked in the world only: {', '.join('/'.join(leg) for leg in p['skip_walks'])}")
    print_cameras(p["cameras"])
    return 0


def print_cameras(files: dict) -> None:
    for stem, f in files.items():
        for cam in f["cameras"]:
            if cam.get("late"):
                print(f"  {stem}/{cam['id']}: placed after the pipeline, an after only (no before): {cam['how']}")
        if f["missing"]:
            print(f"  {stem}: not placed on the new build either: {', '.join(f['missing'])} (the file stays due)")


# --- begin, record -------------------------------------------------------------------------------------------------

def begin() -> int:
    """The editor is about to rebuild the plan's regions and the world: until a run records them again, they are
    not verified (a failed run leaves its own build in those levels, and its imports in their folders)."""
    p, rec = load(PLAN), load(RECORD)
    if not p or p["mode"] == "nothing" or not rec:
        return 0
    if p["why_full"]:
        RECORD.unlink()
        return 0
    if p["mode"] == "quick":  # no region level is built, and D57's world record (what was walked and shot with
        rec["level"] = None    # which regions) stays true of its regions: a later -Changed run re-checks near them
    else:
        rec["regions"] = {r: v for r, v in rec["regions"].items() if r not in p["recheck"]}
        rec["world"] = rec["level"] = None
    save(RECORD, rec)
    return 0


def record() -> int:
    p, a = load(PLAN), load(OUT / "automation.json")
    # The run of this plan: it names the plan it read (a streamed run, #103, starts before the plan is made); an older
    # run started after the plan was made.
    ran = (a or {}).get("plan", {}).get("made")
    if not p or not a or a.get("verdict") != "PASS" or (ran != p["made"] if ran else a["started"] < p["made"]):
        print("not recorded: no passing automation.json from the run this plan was made for")
        return 1
    if not (a.get("screenshots") and a.get("walks")):
        print("not recorded: the run skipped its screenshots or walks")
        return 1
    quick = p["mode"] == "quick"
    if quick and p.get("smoke_walk") and not any(w["id"] == p["smoke_walk"] for w in (a.get("world") or {}).get(
            "walks", [])):
        print("not recorded: the quick run did not walk its smoke walk")
        return 1
    # Every region, carried ones too: the world level placed whatever build/ held when it ran.
    changed = [r for r in p["regions"] if not (BUILD / "regions" / r / "manifest.json").exists()
               or region_print(r)["fingerprint"] != p["regions"][r]["fingerprint"]]
    if changed or (p["world"] or {}).get("fingerprint") != (world_print() or {}).get("fingerprint"):
        print(f"not recorded: build/ changed during the run ({', '.join(changed) or 'world'})")
        return 1
    rec = load(RECORD)
    date = a["started"]
    if p["why_full"] or not rec or rec["unreal"] != p["unreal"]:
        rec = {"unreal": p["unreal"], "unreal_commit": p["commit"], "engine": p["engine"], "regions": {}, "world": None,
               "full_date": date if p["why_full"] else None}
    rec["regions"] = {r: v for r, v in rec["regions"].items() if r in p["regions"]}  # regions no longer built go
    commit = p["commit"] + ("+uncommitted" if p["dirty"] else "")  # what ran was not quite that commit
    folders = a.get("import_folders", {})  # content folder -> the meshes the run imported or reused there

    def walks(part):
        return [{"id": w["id"], "reached_m": w["reached_m"], "length_m": w["length_m"], "pace": w.get("pace")}
                for w in part.get("walks", [])]

    if not quick:  # a quick run builds no region level
        for r in p["recheck"]:
            got = a["regions"][r]
            rec["regions"][r] = {**p["regions"][r], "commit": commit, "date": date, "walks": walks(got),
                                 "walked_in_world": got.get("walked_in_world", []),
                                 "folders": {d: m for d, m in folders.items() if d.startswith(region_content(r))}}
    if p["world"] and a.get("world"):
        carried = p.get("world_carry") or {"walks": [], "shots": {}}
        walked = [{**w, "commit": commit, "date": date} for w in walks(a["world"])]
        shot = {s["id"]: {"commit": commit, "date": date, "sha1": sha1(shot_file(s["id"]))}
                for s in a["world"].get("screenshots", []) if s["ok"] and shot_file(s["id"]).exists()}
        missing = set(p["world"].get("view_prints", {})) - set(shot) - set(carried["shots"])
        if not quick:  # a quick run walks one smoke walk, not the world's walks
            missing |= set(p["world"].get("walk_prints", {})) - {w["id"] for w in walked + carried["walks"]}
        if missing:  # the plan said to walk or shoot them, or carried them: neither happened
            print(f"not recorded: world walks or viewpoints neither checked nor carried over: {', '.join(sorted(missing))}")
            return 1
        world = {**{k: p["world"][k] for k in ("fingerprint", "files", "rest", "walk_prints", "view_prints")
                    if k in p["world"]},
                 "commit": commit, "date": date, "walks": [] if quick else walked + carried["walks"],
                 "shots": {**carried["shots"], **shot}, "boxes": p.get("world_boxes", {}),
                 "folders": {d: m for d, m in folders.items() if d.startswith(f"{CONTENT}/World/")},
                 "regions": {r: p["regions"][r]["fingerprint"] for r in p["world"]["regions"] if r in p["regions"]}}
        rec["level"] = {**world, "mode": p["mode"]}  # what L_<world> holds now (#103)
        if quick:
            rec["quick"] = {"commit": commit, "date": date,
                            "folders": {d: m for d, m in folders.items()  # what the world placed: every region's
                                        if d.startswith((f"{CONTENT}/Regions/", f"{CONTENT}/World/"))},
                            "regions": {r: p["regions"][r]["fingerprint"] for r in p["regions"]}}
        else:
            rec["world"] = world
    rec["last_run"] = {"commit": commit, "mode": p["mode"], "started": a["started"], "plan_made": p["made"],
                       "finished": a.get("finished"), "recheck": p["recheck"], "carry": p["carry"],
                       "world_walks": p.get("world_walks", []), "world_shots": p.get("world_shots", [])}
    save(RECORD, rec)
    done = record_cameras(a, commit, date, p)
    print(f"recorded ({p['mode']}{'-verified' if quick else ''}) on {commit}: "
          + (f"imported again {', '.join(p['recheck']) or 'no region'}" if quick
             else f"re-checked {', '.join(p['recheck']) or 'no region'}")
          + ("; carried over " + ", ".join(f"{r} ({c['commit']})" for r, c in p["carry"].items()) if p["carry"] else "")
          + (f"; camera files shot: {', '.join(done)}" if done else ""))
    return 0


def record_cameras(a: dict, commit: str, date: str, p: dict) -> list[str]:
    """Camera files whose every camera this passing run shot an after of: done in their present form
    (cameras_done.json). The plan's afters (#139) count the cameras placed only after the pipeline; a plan made
    before them names none, and its files are shot again."""
    shot = (a.get("cameras") or {}).get("after", {})
    done = load(CAMERAS_DONE) or {}
    out = []
    for stem, f in (p.get("cameras") or {}).items():
        got = shot.get(stem, [])
        if (f.get("cameras") and not f["missing"] and {s["id"] for s in got} == {c["id"] for c in f["cameras"]}
                and all(s["ok"] for s in got)):
            done[stem] = {"sha1": f["sha1"], "commit": commit, "date": date, "befores": f.get("befores")}
            out.append(stem)
    if out:
        save(CAMERAS_DONE, done)
    return out


# --- prune (#149, D149.1) ------------------------------------------------------------------------------------------

EDITOR_IMAGE = "UnrealEditor.exe"


def editor_running() -> bool:
    """Is an Unreal editor open on this PC (the owner's walking the world, or a run's not yet exited)? Unknown counts
    as open: prune never deletes under an editor that may have these assets loaded."""
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EDITOR_IMAGE}", "/NH"], capture_output=True,
                             text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return True
    return EDITOR_IMAGE.lower() in out.lower()


def _is_import_folder(name: str) -> bool:
    """vuckfield_ue._import_folder's name: the file's SHA-1, 10 hex digits."""
    return len(name) == 10 and all(c in "0123456789abcdef" for c in name)


def _long(path) -> str:
    """Windows' extended-length form: Unreal's own paths under a deep folder pass 260 characters, and this PC has no
    long-path support. Absolute, not resolved: resolving follows a junction to what it points at."""
    p = os.path.abspath(path)
    return "\\\\?\\" + p if os.name == "nt" and not p.startswith("\\\\?\\") else p


def _plain_dir(entry: os.DirEntry) -> bool:
    """A folder of its own: never a link or a junction (rmtree must not reach through one into what it points at)."""
    if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
        return False
    return not getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400  # a reparse point


def _import_folders_on_disk(root: str, rel: str = "", depth: int = 3):
    """(path under root with /, long path) of each import folder under a region's content folder (long path): <key>/<sha>
    and trees/<key>/<sha>; never inside one."""
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except FileNotFoundError:
        return
    for e in entries:
        if not _plain_dir(e):
            continue
        if _is_import_folder(e.name):
            yield rel + e.name, e.path
        elif depth > 1:
            yield from _import_folders_on_disk(e.path, f"{rel}{e.name}/", depth - 1)


def _raise(exc: OSError):
    raise exc


def _levels_bytes(content: str) -> list[bytes]:
    """Every level under the project's Content folder (long path), as bytes: what a level places it names by package
    path, the import folder's name in it. A folder or level that cannot be read raises: prune then deletes nothing."""
    return [Path(os.path.join(d, n)).read_bytes() for d, _, names in os.walk(content, onerror=_raise) for n in names
            if n.lower().endswith(".umap")]


def _named_by_a_level(name: str, levels: list[bytes]) -> bool:
    keys = (name.encode("ascii"), name.encode("utf-16-le"))  # a package name is stored in one or the other
    return any(k in lvl for lvl in levels for k in keys)


def prune() -> int:
    """#149: after the run of this plan is recorded and its editor has exited, delete on disk every import folder of
    each region it built a level for, but those the run placed (automation.json's import_folders): that region's level
    and the world level place only those now. The run's editor left them (vuckfield_ue.STALE_IMPORTS): deleting them
    there took 25-33 s a buildings folder, 12.3 of 18ef948's 17.8 min of levels + world; here 0.6 s for every
    region's imports. A quick run builds no region level, and the levels it did not rebuild may still place older
    folders: nothing is pruned; nor the folders of a region the run did not re-check. Never with an editor open, and
    never a folder any level on disk names (one saved since the run: the menu's Build level, a hand-saved level)."""
    p, a, rec = load(PLAN), load(OUT / "automation.json"), load(RECORD)
    last = (rec or {}).get("last_run") or {}
    if not (p and a and last.get("plan_made") == p["made"] and last.get("started") == a.get("started")):
        print("not pruned: verified.json does not record this plan's run (check_plan.py record first)")
        return 1
    if p["mode"] not in ("full", "changed"):
        print(f"pruned nothing: a {p['mode']} run builds no region level")
        return 0
    if p["world"] and not p.get("world_rebuilt"):  # never with a region re-checked; but if: L_<world> still places
        print("pruned nothing: the run did not rebuild the world level, which may place earlier folders")  # them
        return 0
    if editor_running():
        print("not pruned: an Unreal editor is open (it may have these assets loaded); run "
              "`check_plan.py prune` once it has closed")
        return 1
    placed = set(a.get("import_folders") or {})
    t0 = time.perf_counter()
    project = _long(REPO / "unreal" / "Content")
    try:
        levels = _levels_bytes(project)
    except OSError as exc:
        print(f"not pruned: a level could not be read ({exc})")
        return 1
    gone, files, size, failed, named = {}, 0, 0, [], []
    for r in p["recheck"]:
        content = region_content(r)  # /Game/Vuckfield/Regions/<id>/
        if not any(d.startswith(content) for d in placed):
            print(f"  {r}: kept (the run recorded no import folder of it)")
            continue
        root = os.path.join(project, *[part for part in content.split("/")[2:] if part])  # Content\Vuckfield\Regions\<id>
        for rel, folder in list(_import_folders_on_disk(root)):
            if content + rel in placed:
                continue
            if _named_by_a_level(rel.rsplit("/", 1)[-1], levels):
                named.append(content + rel)
                continue
            n = b = 0
            try:
                for d, _, names in os.walk(folder):
                    n, b = n + len(names), b + sum(os.stat(os.path.join(d, f)).st_size for f in names)
                shutil.rmtree(folder)
            except OSError as exc:
                failed.append(f"{content + rel}: {exc}")
                continue
            gone[r] = gone.get(r, 0) + 1
            files, size = files + n, size + b
    secs = time.perf_counter() - t0
    if gone:
        print(f"pruned {sum(gone.values())} earlier import folders ({files} files, {size / 1e6:.0f} MB) in {secs:.1f} s: "
              + ", ".join(f"{r} {n}" for r, n in gone.items()))
    else:
        print("pruned: no earlier import folder")
    if named:  # the run did not place them, yet a level saved since does
        print(f"  kept {len(named)} the run did not place that a level names: {', '.join(named[:5])}"
              + (" ..." if len(named) > 5 else ""))
    for f in failed:
        print(f"  NOT DELETED: {f}")
    return 1 if failed else 0


# --- prestart, go --------------------------------------------------------------------------------------------------

def _cameras_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cameras", Path(__file__).resolve().parent / "cameras.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def befores_kept(stem: str, sha: str) -> dict | None:
    """The befores an earlier run shot of this form of the file, if every one is there (a run that failed after
    shooting them rebuilt the level they were shot on: they cannot be shot again)."""
    spec = load(CAMERAS / stem / "before" / "spec.json")
    if not spec or spec.get("sha1") != sha:
        return None
    if all((CAMERAS / stem / "before" / f"{c['id']}.png").exists() for c in spec["cameras"]):
        return spec
    return None


def prestart(full: bool, engine: str | None, quick: bool = False) -> int:
    """Before the pipeline (#103): which camera files are due and their befores, and which imports the editor may
    reuse while the pipeline builds (none if the plan will be full: a full check imports afresh). Writes
    prestart.json; clears the ready markers and the go file."""
    for stale in (GO, OUT / "automation.json"):
        stale.unlink(missing_ok=True)
    if READY.exists():
        for f in READY.iterdir():
            f.unlink()
    rec = load(RECORD)
    side, eng = unreal_print(), engine_version(engine)
    same = (bool(rec) and rec["unreal"] == side and (not eng or rec["engine"] == eng)
            and (quick or not stale_full(rec)))  # the plan's own reasons for a full check (and --full)
    lvl = level_record(rec)
    world_id = world_manifest()["world"] if (BUILD / "world" / "manifest.json").exists() else None
    level_ok = bool(lvl) and world_id is not None and level_exists(world_id)
    done = load(CAMERAS_DONE) or {}
    due = []
    for path in sorted(REGISTRY.glob("*.json")):
        if done.get(path.stem, {}).get("sha1") != sha1(path):
            due.append(path)
    cams, errors = {}, {}
    placed = {}
    to_place = [p for p in due if not befores_kept(p.stem, sha1(p))]
    if to_place:
        cm = _cameras_module()
        try:
            placed = cm.prepare(to_place, BUILD, cm.origin(REPO))
        except Exception as exc:  # noqa: BLE001 - no build/ to place them on: the run goes on without them
            errors["*"] = f"{type(exc).__name__}: {exc}"
    for path in due:
        stem, sha = path.stem, sha1(path)
        kept = befores_kept(stem, sha)
        if kept:
            cams[stem] = {**{k: kept.get(k) for k in ("issue", "lane", "what")}, "sha1": sha, "befores": "kept",
                          "level_commit": kept.get("level_commit"), "cameras": kept["cameras"],
                          "incomplete": bool(kept.get("incomplete"))}
            continue
        f = placed.get(stem)
        if not f or f.get("error") and not f.get("cameras"):
            errors[stem] = (f or {}).get("error") or errors.get("*", "not placed")
            continue
        if f.get("error"):  # some could not be placed on the old build: the plan places them again (#139)
            errors[stem] = f["error"]
        cams[stem] = {**{k: f[k] for k in ("issue", "lane", "what")}, "sha1": sha, "cameras": f["cameras"],
                      "incomplete": bool(f.get("error")),
                      "befores": "shoot" if level_ok else "none",
                      "level_commit": lvl.get("commit") if level_ok else None}
        before = CAMERAS / stem / "before"
        if before.exists():
            for old in before.iterdir():
                old.unlink()
        if level_ok:
            save(before / "spec.json", {**cams[stem], "befores": "shot"})
    out = {"made": now(), "full": full, "level_ok": level_ok, "level_commit": lvl.get("commit") if lvl else None,
           "cameras": cams, "errors": errors, "reuse": vouched_folders(rec) if same and not full else {},
           "world_level": world_id}
    save(PRESTART, out)
    due_list = ", ".join(f"{s} ({c['befores']})" for s, c in cams.items()) or "none"
    print(f"prestart: world level {'as verified on ' + str(out['level_commit']) if level_ok else 'NOT as verified'}; "
          f"camera files due: {due_list}")
    for stem, err in errors.items():
        print(f"  camera file {stem}: {err}")
    for stem, c in cams.items():
        for cam in c["cameras"]:
            if cam.get("moved") or "NOT CLEAR" in cam.get("how", "") or "CHECK" in cam.get("how", ""):
                print(f"  {stem}/{cam['id']}: {cam['how']}")
    return 0


def go(abort: str | None) -> int:
    """go.json, whole or not at all: the editor reads it as soon as it exists."""
    tmp = GO.with_suffix(".tmp")
    save(tmp, {"made": now(), "abort": abort})
    os.replace(tmp, GO)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("pipeline")
    b.add_argument("regions", nargs="*")
    b.add_argument("--force", action="store_true")
    b.add_argument("--missing", action="store_true")
    b.add_argument("--jobs", type=int, default=3)
    pl = sub.add_parser("plan")
    pl.add_argument("regions", nargs="*")
    pl.add_argument("--full", action="store_true")
    pl.add_argument("--engine")
    pl.add_argument("--pace", default="sprint", choices=("sprint", "walk"))
    pl.add_argument("--quick", action="store_true")
    pl.add_argument("--afters", action="store_true")
    ps = sub.add_parser("prestart")
    ps.add_argument("--full", action="store_true")
    ps.add_argument("--quick", action="store_true")
    ps.add_argument("--engine")
    g = sub.add_parser("go")
    g.add_argument("--abort")
    sub.add_parser("begin")
    sub.add_parser("record")
    sub.add_parser("prune")
    a = ap.parse_args(argv)
    if a.cmd == "pipeline":
        return pipeline(a.regions, a.force, a.missing, a.jobs)
    if a.cmd == "plan":
        return plan(a.regions, a.full, a.engine, a.pace, a.quick, a.afters)
    if a.cmd == "prestart":
        return prestart(a.full, a.engine, a.quick)
    if a.cmd == "go":
        return go(a.abort)
    if a.cmd == "prune":
        return prune()
    return begin() if a.cmd == "begin" else record()


if __name__ == "__main__":
    sys.exit(main())
