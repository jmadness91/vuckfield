"""What an Unreal check must re-check, and afterwards what it verified (D47). Run by build_headless.ps1 with the
pipeline's venv; stdlib only.

    check_plan.py pipeline [--force | --missing] [--jobs 3] [REGION ...]
        Build the regions with the pipeline, several at once, each in its own process (every region's OSM shift is
        settled first, so no two builds write the same file; a build that fails is retried alone). --force: all of
        them; --missing: those not built; neither: all of them, unless the pipeline's inputs (the git trees of
        pipeline/vuckfield, pipeline/pyproject.toml, regions/ and world.json; the files in data/cache; the venv's
        packages) are those build/ was made from: then only a region missing or changed since.
    check_plan.py plan [--full] [--engine DIR] [REGION ...]      -> unreal/Saved/Vuckfield/plan.json
        Fingerprint what Unreal would import: per region its manifest (less built_at) and every file the importer
        loads; the world's manifest and surround; the Unreal side (UNREAL_SIDE) and the engine. Against the record
        of passing runs: a region whose fingerprint matches (and whose level exists) is carried over; one that
        differs is re-checked in its own level (import, verify, screenshots, the walks that are not legs of a world
        walk: the world walks cover those); the world level is rebuilt whenever anything changed, with every
        viewpoint and walk. Import folders a passing run made are placed from, not imported again. --full, or no
        record, or a different Unreal side or engine: every region re-checked, nothing reused from earlier runs.
    check_plan.py begin           before the editor starts: the record forgets what this run will rebuild, so a
                                  run that then fails (or is killed, or skips walks) leaves it unverified
    check_plan.py record          -> unreal/Saved/Vuckfield/verified.json, after a complete run that PASSed
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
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
INPUTS = OUT / "pipeline_inputs.json"
PIPELINE_INPUTS = ["pipeline/vuckfield", "pipeline/pyproject.toml", "regions", "world.json"]
# What turns build/ into levels and decides what counts as verified: a change here re-checks every region afresh.
UNREAL_SIDE = ["unreal/Vuckfield.uproject", "unreal/Config", "unreal/Content/Python", "unreal/Scripts/build_headless.ps1",
               "unreal/Scripts/build_headless.py", "unreal/Scripts/check_plan.py"]
NOT_UNREAL_SIDE = {"unreal/Content/Python/vuckfield_ue/experiment.py"}  # experiment.ps1 only; never in a check
CONTENT = "/Game/Vuckfield"  # vuckfield_ue.CONTENT_ROOT: a region's imports are under Regions/<id, _ for ->
# Each region's OSM shift, computed (and cached in build/regions/<id>/alignment.json) before the parallel builds.
ALIGN = ("import sys\nfrom vuckfield.build import region_alignment\nfrom vuckfield.region import Region\n"
         "for r in sys.argv[1:]:\n    region_alignment(Region.load(r))\n")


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
    files = {name: sha1(d / name) for name in sorted(names)}
    return {"fingerprint": _combine({"manifest": hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest(),
                                     **files}), "files": files}


def world_print() -> dict | None:
    d = BUILD / "world"
    if not (d / "manifest.json").exists():
        return None
    files = {n: sha1(d / n) for n in ("manifest.json", "surround.json", "surround.glb") if (d / n).exists()}
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    return {"fingerprint": _combine(files), "files": files, "id": m["world"], "regions": [r["id"] for r in m["regions"]]}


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

def pipeline_inputs() -> tuple[dict, bool]:
    """What a build reads besides build/ (committed trees; the shared download cache, by name, size and time; the
    venv's packages), and whether the committed trees have uncommitted changes."""
    inputs = {rel: git("rev-parse", f"HEAD:{rel}") for rel in PIPELINE_INPUTS if (REPO / rel).exists()}
    cache = REPO / "data" / "cache"
    listing = {}
    for root, dirs, names in os.walk(cache):  # a junction to the shared cache; files only appear or are replaced
        dirs[:] = [d for d in dirs if not (root == str(cache) and d == "surround")]  # read by `surround` alone
        for n in names:
            if not n.endswith(".part"):
                st = os.stat(os.path.join(root, n))
                listing[os.path.relpath(os.path.join(root, n), cache)] = f"{st.st_size}:{st.st_mtime_ns}"
    inputs["data/cache"] = _combine(listing)
    packages = REPO / "pipeline" / ".venv" / "Lib" / "site-packages"
    inputs["packages"] = _combine({p.name: "" for p in packages.glob("*.dist-info")})
    return inputs, bool(git("status", "--porcelain", "--", *PIPELINE_INPUTS))


def to_build(ids: list[str], force: bool, missing: bool, inputs: dict, dirty: bool, last: dict | None) -> list[str]:
    """The regions the pipeline must build. --missing: those not built. Otherwise all of them, unless the inputs
    are the committed ones build/ was last made from: then only a region missing or changed since that build."""
    built = [r for r in ids if (BUILD / "regions" / r / "manifest.json").exists()]
    if missing:
        return [r for r in ids if r not in built]
    if force or dirty or not last or last["inputs"] != inputs:
        return list(ids)
    return [r for r in ids if r not in built or last["outputs"].get(r) != region_print(r)["fingerprint"]]


def outputs_from(inputs: dict, last: dict | None, built_now: list[str]) -> dict:
    """The regions build/ holds as these inputs made them: those built now, and those an earlier build from the same
    inputs made that are still as it left them. Anything else is rebuilt by the next pipeline run."""
    kept = {}
    if last and last["inputs"] == inputs:
        kept = {r: fp for r, fp in last["outputs"].items() if r not in built_now
                and (BUILD / "regions" / r / "manifest.json").exists() and region_print(r)["fingerprint"] == fp}
    return {**kept, **{r: region_print(r)["fingerprint"] for r in built_now}}


def pipeline(ids: list[str], force: bool, missing: bool, jobs: int) -> int:
    py = sys.executable
    ids = ids or defined_regions()
    commit = git("rev-parse", "--short", "HEAD")
    inputs, dirty = pipeline_inputs()
    last = load(INPUTS)
    todo = to_build(ids, force, missing, inputs, dirty, last)
    if not todo:
        print("pipeline: every region is built" if missing else
              f"pipeline: inputs as on {last['commit']} and build/ as that build left it; not rebuilt")
        return 0
    logs = OUT / "pipeline"
    logs.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    # A build reads its neighbours' OSM shifts (D22) and writes any that are stale: settle them all first, alone.
    with open(logs / "_alignments.log", "w", encoding="utf-8") as f:
        if subprocess.run([py, "-c", ALIGN, *defined_regions()], cwd=REPO / "pipeline", stdout=f,
                          stderr=subprocess.STDOUT).returncode:
            print(f"pipeline: settling the regions' OSM shifts failed (see {logs / '_alignments.log'})")
            return 1
    took = (last or {}).get("seconds", {})

    def build(rid: str) -> tuple[str, int, float]:
        t = time.time()
        with open(logs / f"{rid}.log", "w", encoding="utf-8") as f:
            code = subprocess.run([py, "-m", "vuckfield", "build", rid], cwd=REPO / "pipeline", stdout=f,
                                  stderr=subprocess.STDOUT).returncode
        print(f"  built {rid}: {'ok' if code == 0 else 'FAILED'} in {time.time() - t:.0f} s", flush=True)
        return rid, code, time.time() - t

    order = sorted(todo, key=lambda r: -took.get(r, 0))  # longest first, so the last one to finish starts early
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
    if dirty:
        INPUTS.unlink(missing_ok=True)  # made from uncommitted code: never skip a build on its account
    else:
        after = pipeline_inputs()[0]  # the builds may have downloaded what they lacked: that is what they read
        save(INPUTS, {"commit": commit, "made": now(), "inputs": after, "jobs": jobs,
                      "outputs": outputs_from(after, last, [r for r in todo if r not in failed]),
                      "seconds": {**took, **{r: round(s) for r, (_, s) in results.items()}}})
    return 1 if failed else 0


# --- plan ----------------------------------------------------------------------------------------------------------

def plan(ids: list[str], full: bool, engine: str | None) -> int:
    regions = ids or built_regions()
    side, eng = unreal_print(), engine_version(engine)
    prints = {rid: region_print(rid) for rid in regions}
    world = world_print()
    rec = load(RECORD)
    why = ("asked for" if full or ids else "no passing run recorded" if rec is None
           else f"the Unreal side changed since {rec['unreal_commit']}" if rec["unreal"] != side
           else f"the engine changed ({rec['engine']} -> {eng})" if eng and rec["engine"] != eng else None)
    old = {} if why else rec["regions"]
    recheck = [r for r in regions if not (r in old and old[r]["fingerprint"] == prints[r]["fingerprint"]
                                          and level_exists(r))]
    carry = {r: {k: old[r][k] for k in ("commit", "date")} for r in regions if r not in recheck}
    was = None if why else rec.get("world")
    world_changed = world is not None and (
        bool(recheck) or was is None or was["fingerprint"] != world["fingerprint"] or not level_exists(world["id"])
        or was["regions"] != {r: prints[r]["fingerprint"] for r in world["regions"] if r in prints})
    mode = "full" if why else "changed" if recheck or world_changed else "nothing"
    # Import folders (content path -> its meshes) that passing runs made and the record still vouches for.
    reuse = {d: paths for part in (*old.values(), *([was] if was else [])) for d, paths in part["folders"].items()}
    p = {"made": now(), "mode": mode, "why_full": why, "commit": git("rev-parse", "--short", "HEAD"),
         "dirty": bool(git("status", "--porcelain", "--", *PIPELINE_INPUTS, *UNREAL_SIDE)),
         "engine": eng, "unreal": side, "regions": prints, "world": world, "recheck": recheck, "carry": carry,
         "world_rebuilt": world_changed, "reuse": reuse,
         # in a changed-only run a region's world-walk legs are walked in the world, not again in its own level
         "skip_walks": [] if why or world is None else [leg for leg in world_legs() if leg[0] in recheck]}
    save(PLAN, p)
    print(f"plan ({mode}{': ' + why if why else ''}) on {p['commit']}{' (uncommitted changes)' if p['dirty'] else ''}")
    print(f"  re-check in Unreal: {', '.join(recheck) or 'no region'}"
          + ("; the world level, every world viewpoint and walk" if world_changed else ""))
    for r, c in carry.items():
        print(f"  carried over: {r} (outputs as verified on {c['commit']}, {c['date'][:16]})")
    if p["skip_walks"]:
        print(f"  walked in the world only: {', '.join('/'.join(leg) for leg in p['skip_walks'])}")
    return 0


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
    rec["regions"] = {r: v for r, v in rec["regions"].items() if r not in p["recheck"]}
    rec["world"] = None
    save(RECORD, rec)
    return 0


def record() -> int:
    p, a = load(PLAN), load(OUT / "automation.json")
    if not p or not a or a.get("verdict") != "PASS" or a["started"] < p["made"]:
        print("not recorded: no passing automation.json from the run this plan was made for")
        return 1
    changed = [r for r in p["recheck"] if region_print(r)["fingerprint"] != p["regions"][r]["fingerprint"]]
    if changed or (p["world"] or {}).get("fingerprint") != (world_print() or {}).get("fingerprint"):
        print(f"not recorded: build/ changed during the run ({', '.join(changed) or 'world'})")
        return 1
    rec = load(RECORD)
    if p["why_full"] or not rec or rec["unreal"] != p["unreal"]:
        rec = {"unreal": p["unreal"], "unreal_commit": p["commit"], "engine": p["engine"], "regions": {}, "world": None}
    rec["regions"] = {r: v for r, v in rec["regions"].items() if r in p["regions"]}  # regions no longer built go
    date = a["started"]
    commit = p["commit"] + ("+uncommitted" if p["dirty"] else "")  # what ran was not quite that commit
    folders = a.get("import_folders", {})  # content folder -> the meshes the run imported or reused there

    def walks(part):
        return [{"id": w["id"], "reached_m": w["reached_m"], "length_m": w["length_m"]} for w in part.get("walks", [])]

    for r in p["recheck"]:
        got = a["regions"][r]
        rec["regions"][r] = {**p["regions"][r], "commit": commit, "date": date, "walks": walks(got),
                             "walked_in_world": got.get("walked_in_world", []),
                             "folders": {d: m for d, m in folders.items() if d.startswith(region_content(r))}}
    if p["world"] and a.get("world"):
        rec["world"] = {**{k: p["world"][k] for k in ("fingerprint", "files")}, "commit": commit, "date": date,
                        "walks": walks(a["world"]), "folders": {d: m for d, m in folders.items()
                                                                if d.startswith(f"{CONTENT}/World/")},
                        "regions": {r: p["regions"][r]["fingerprint"] for r in p["world"]["regions"]
                                    if r in p["regions"]}}
    rec["last_run"] = {"commit": commit, "mode": p["mode"], "started": a["started"],
                       "finished": a.get("finished"), "recheck": p["recheck"], "carry": p["carry"]}
    save(RECORD, rec)
    print(f"recorded ({p['mode']}) on {commit}: re-checked {', '.join(p['recheck']) or 'no region'}"
          + (f"; carried over {', '.join(f'{r} ({c['commit']})' for r, c in p['carry'].items())}" if p["carry"] else ""))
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
    sub.add_parser("begin")
    sub.add_parser("record")
    a = ap.parse_args(argv)
    if a.cmd == "pipeline":
        return pipeline(a.regions, a.force, a.missing, a.jobs)
    if a.cmd == "plan":
        return plan(a.regions, a.full, a.engine)
    return begin() if a.cmd == "begin" else record()


if __name__ == "__main__":
    sys.exit(main())
