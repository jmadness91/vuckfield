"""Unattended editor run: build and verify regions, screenshot every viewpoint, walk every route, quit.

Started by unreal/Scripts/build_headless.ps1 with -ExecCmds="py .../build_headless.py" - NOT
-ExecutePythonScript, which quits as soon as the script returns, before anything has rendered.
The steps are a generator advanced from a Slate tick callback, so the editor renders between them.

Outputs (Saved/Vuckfield/, not committed):
  report_<region>.json                 per-region build + verification report (as from the menu)
  screenshots/<region>/<viewpoint>.png  1920 x 1080, game view
  automation.json                      summary of the whole run

Walks run in Play-in-Editor: the GameMode must spawn the generated walker (player.py) on the road at
player_start, then it walks each manifest route by calling VF_Move, the function its WASD keys call;
walk.RouteFollower steers and judges (fell / stuck / lost).
"""
import datetime
import glob
import json
import os
import shutil
import time
import traceback

import unreal

from . import _full, _load_manifest, _asset_name, _world_manifest, CONTENT_ROOT, available_regions, build_level
from . import build_world, world_level_path, IMPORTED, IMPORTS, REUSE
from . import player
from . import walk as walk_mod

SHOT_RES = (1920, 1080)
TIMEOUT_S = 90 * 60  # 5 regions took 29:59 of the old 30 min (2026-12-07); build_headless.ps1 waits longer
SETTLE_AFTER_MOVE_S = 2.0   # let streaming see the new camera before forcing loads
SETTLE_AFTER_LOAD_S = 4.0   # Lumen and temporal AA accumulate over frames after the camera stops
SHOT_TIMEOUT_S = 60.0
WALK_DILATION = 3.0          # game time runs 3x so a 1 km walk at sprint (6 m/s) takes ~1 real minute
WALK_SPAWN_LIFT_CM = 120.0   # teleport the capsule centre this far above the route's first point
WALKER_CLASS = "BP_Walker_C"


def _out_dir():
    return os.path.join(_full(unreal.Paths.project_saved_dir()), "Vuckfield")


def _after(seconds):
    t = time.time() + seconds
    return lambda: time.time() >= t


def _find_shot(requested, since):
    """take_high_res_screenshot may honour the absolute path or write under Saved/Screenshots;
    accept either, newest file whose name starts with the requested stem."""
    if os.path.isfile(requested) and os.path.getmtime(requested) >= since:
        return requested
    stem = os.path.splitext(os.path.basename(requested))[0]
    shots = os.path.join(_full(unreal.Paths.project_saved_dir()), "Screenshots")
    found = [p for p in glob.glob(os.path.join(shots, "**", stem + "*"), recursive=True)
             if os.path.getmtime(p) >= since]
    if not found:
        return None
    newest = max(found, key=os.path.getmtime)
    shutil.move(newest, requested)
    return requested


def _level(region):
    return f"{CONTENT_ROOT}/Maps/L_{_asset_name(region)}"


def _only(items, ids):
    """The manifest entries a plan names (D57), in manifest order; all of them without a plan."""
    return list(items) if ids is None else [i for i in items if i["id"] in set(ids)]


def _steps(regions, screenshots, walks, summary, pace="sprint", in_world=frozenset(), world_only=None):
    """in_world: (region, walk id) pairs not walked in the region's own level, because they are legs of a world
    walk, which walks them in the world level (a check of changed regions only, D47). world_only: the world
    viewpoints and walks the plan says to shoot and walk, {"shots": [ids], "walks": [ids]}; the rest are carried over
    (D57). The world level is played even when no walk is due, so its walker's spawn is always checked."""
    world_only = world_only or {}
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    yield lambda: not registry.is_loading_assets()

    for region in regions:
        summary["regions"][region] = {"verdict": build_level(region)}
        yield _after(1.0)
    world = None
    if os.path.exists(os.path.join(_full(unreal.Paths.project_dir()), os.pardir, "build", "world", "manifest.json")):
        world = _world_manifest()
        summary["world"] = {"verdict": build_world()}
        yield _after(1.0)
    if screenshots:
        yield from _screenshots(regions, summary)
        vps = _only(world.get("viewpoints", []), world_only.get("shots")) if world else []
        if vps:  # the seams, judged where both sides exist; carried-over shots stay in the folder
            yield from _shoot(world_level_path(world["world"]), "world", vps, summary["world"],
                              fresh=len(vps) == len(world["viewpoints"]), keep={v["id"] for v in world["viewpoints"]})
    if walks:
        for region in regions:
            manifest = _load_manifest(region)
            out = summary["regions"][region]
            mine = [w for w in manifest.get("walks", []) if (region, w["id"]) not in in_world]
            if len(mine) < len(manifest.get("walks", [])):
                out["walked_in_world"] = [w["id"] for w in manifest["walks"] if (region, w["id"]) in in_world]
            if mine:
                yield from _walk_level(_level(region), region, {**manifest, "walks": mine}, out, pace)
        if world and world.get("walks"):
            mine = _only(world["walks"], world_only.get("walks"))
            yield from _walk_level(world_level_path(world["world"]), "world", {**world, "walks": mine}, summary["world"],
                                   pace)


def _screenshots(regions, summary):
    for region in regions:
        yield from _shoot(_level(region), region, _load_manifest(region).get("viewpoints", []), summary["regions"][region])


def _shoot(level_path, name, viewpoints, out, fresh=True, keep=frozenset()):
    """fresh: empty the level's screenshot folder first. Otherwise (D57) only these viewpoints' shots are replaced,
    and the carried-over ones in `keep` stay; a shot of a viewpoint no longer in `keep` goes."""
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    if True:
        shot_dir = os.path.join(_out_dir(), "screenshots", name)
        if fresh:
            shutil.rmtree(shot_dir, ignore_errors=True)
        os.makedirs(shot_dir, exist_ok=True)
        again = {vp["id"] for vp in viewpoints}  # a shot that then fails must not leave the old one looking new
        for f in os.listdir(shot_dir):
            stem, ext = os.path.splitext(f)
            if ext.lower() == ".png" and (stem in again or stem not in keep):
                os.remove(os.path.join(shot_dir, f))
        if not les.load_level(level_path):
            raise RuntimeError(f"could not load {level_path}")
        les.editor_set_viewport_realtime(True)
        les.editor_set_game_view(True)
        yield _after(3.0)

        shots = out["screenshots"] = []
        region = name
        for vp in viewpoints:
            loc = unreal.Vector(*vp["location_cm"])
            r = vp["rotation_deg"]
            ues.set_level_viewport_camera_info(loc, unreal.Rotator(roll=r["roll"], pitch=r["pitch"], yaw=r["yaw"]))
            yield _after(SETTLE_AFTER_MOVE_S)
            unreal.AutomationLibrary.finish_loading_before_screenshot()  # shaders, textures, async loads
            yield _after(SETTLE_AFTER_LOAD_S)

            path = os.path.join(shot_dir, f"{vp['id']}.png")
            since = time.time()
            task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], path)
            deadline = time.time() + SHOT_TIMEOUT_S
            yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
            yield _after(1.0)  # the PNG is written on a worker thread after the task reports done
            found = _find_shot(path, since)
            shots.append({"id": vp["id"], "file": found, "ok": found is not None})
            unreal.log(f"VUCKFIELD SHOT {region}/{vp['id']}: {found or 'MISSING'}")


def _walk_level(level_path, region, manifest, out, pace="sprint"):
    """Play the level, check the walker spawned on the road, then walk every route at `pace`
    ("walk": the player's normal speed; "sprint": Left Shift, quicker to test and harder on collision).
    `manifest` is a region's, or the world's (whose walks cross region seams)."""
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    gs = unreal.GameplayStatics
    if not les.load_level(level_path):
        raise RuntimeError(f"could not load {level_path}")
    yield _after(2.0)
    les.editor_request_begin_play()
    deadline = time.time() + 90
    state = {}

    def pawn_ready():
        world = ues.get_game_world() if les.is_in_play_in_editor() else None
        state["world"] = world
        state["pawn"] = gs.get_player_pawn(world, 0) if world else None
        return state["pawn"] is not None or time.time() > deadline

    yield pawn_ready
    world, pawn = state["world"], state["pawn"]
    try:
        yield from _walk_routes(world, pawn, region, manifest, out, pace)
    finally:
        if world is not None:
            gs.set_global_time_dilation(world, 1.0)
        les.editor_request_end_play()
    # Also after an early return (no walker): loading the next level while still in Play fails (seen 2026-12-07).
    yield lambda: not les.is_in_play_in_editor()
    yield _after(1.0)


def _walk_routes(world, pawn, region, manifest, out, pace):
    """In Play: record where the pawn spawned, then walk every route; returns early if there is no walker."""
    gs = unreal.GameplayStatics
    results = out["walks"] = []
    if pawn is None:
        out["spawn"] = {"ok": False, "reason": "no player pawn in Play-in-Editor after 90 s"}
        return
    yield _after(2.0)  # land on the road
    loc = pawn.get_actor_location()
    cls = pawn.get_class().get_name()
    spawn = {"class": cls, "location_cm": [round(loc.x), round(loc.y), round(loc.z)]}
    gm = gs.get_game_mode(world)
    if gm is not None:  # which game mode ran, and which pawn it was told to spawn (DefaultPawn on 2026-12-07)
        pawn_cls = gm.get_editor_property("default_pawn_class")
        spawn["game_mode"] = [gm.get_class().get_name(), pawn_cls.get_name() if pawn_cls else None]
    ps = manifest.get("player_start")
    if ps:
        x, y, z = ps["location_cm"]
        spawn["from_player_start_cm"] = round(((loc.x - x) ** 2 + (loc.y - y) ** 2) ** 0.5)
        spawn["above_road_cm"] = round(loc.z - z)
    spawn["ok"] = (cls == WALKER_CLASS and (not ps or (spawn["from_player_start_cm"] < 200
                                                        and 50 < spawn["above_road_cm"] < 200)))
    out["spawn"] = spawn
    unreal.log(f"VUCKFIELD SPAWN {region}: {spawn}")
    if cls != WALKER_CLASS:
        return

    pc = gs.get_player_controller(world, 0)
    gs.set_global_time_dilation(world, WALK_DILATION)
    pawn.call_method("VF_SetSprint", (pace == "sprint",))
    speed_m_s = (player.SPRINT_CM_S if pace == "sprint" else player.WALK_CM_S) / 100.0
    for route in manifest["walks"]:
        pts = route["points_cm"]
        pawn.set_actor_location(unreal.Vector(pts[0][0], pts[0][1], pts[0][2] + WALK_SPAWN_LIFT_CM), False, True)
        yield _after(0.5)
        follower = walk_mod.RouteFollower(pts)
        t0, real_deadline = time.time(), time.time() + route["length_m"] / (speed_m_s * WALK_DILATION) * 4 + 30
        st = None
        while True:
            p = pawn.get_actor_location()
            st = follower.update(p.x, p.y, p.z, gs.get_time_seconds(world))
            if st["done"] or st["fail"]:
                break
            if time.time() > real_deadline:
                st["fail"] = f"timed out at {st['progress_m']:.0f} of {follower.length_m:.0f} m"
                break
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=st["yaw"]))
            pawn.call_method("VF_Move", (unreal.Vector2D(0.0, 1.0),))
            yield lambda: True  # next frame
        res = {"id": route["id"], "pace": pace, "ok": bool(st["done"]), "reason": st["fail"], "length_m": route["length_m"],
               "reached_m": st["progress_m"], "max_off_route_m": round(follower.max_off_m, 2),
               "real_s": round(time.time() - t0, 1)}
        results.append(res)
        unreal.log(f"VUCKFIELD WALK {region}/{route['id']}: {'PASS' if res['ok'] else 'FAIL - ' + str(res['reason'])}"
                   f" ({res['reached_m']} of {res['length_m']} m, max {res['max_off_route_m']} m off route)")


def run(regions=None, screenshots=True, walks=True, pace="sprint", plan=None):
    """plan: unreal/Scripts/check_plan.py's plan.json (D47): it names the regions to re-check (maybe none: the world
    only), the import folders a passing run made (folder -> its meshes), the world-walk legs it skips, and the world
    viewpoints and walks to shoot and walk (D57; a plan without them: all)."""
    in_world, world_only = frozenset(), None
    if plan is not None:
        regions = list(plan["recheck"])
        REUSE.update(plan["reuse"])
        in_world = frozenset(tuple(leg) for leg in plan["skip_walks"])
        world_only = {"shots": plan.get("world_shots"), "walks": plan.get("world_walks")}
    elif not regions:
        regions = available_regions()
    summary = {"started": datetime.datetime.now().isoformat(timespec="seconds"),
               "engine_version": unreal.SystemLibrary.get_engine_version(),
               "regions": {}, "error": None, "imports": IMPORTS, "import_folders": IMPORTED,
               "screenshots": screenshots, "walks": walks}  # check_plan.py records only a run that did both
    if plan is not None:
        summary["plan"] = {k: plan.get(k) for k in ("mode", "why_full", "commit", "recheck", "carry", "world_shots",
                                                    "world_walks")}
    steps = _steps(regions, screenshots, walks, summary, pace, in_world, world_only)
    # busy: build_level's progress dialog pumps Slate, which calls tick() again while a step is still
    # running inside the previous tick. Re-entering the generator raises; quitting mid-import deadlocks.
    state = {"wait": lambda: True, "t0": time.time(), "handle": None, "done": False, "busy": False}

    def finish():
        if state["done"]:
            return
        state["done"] = True
        unreal.unregister_slate_post_tick_callback(state["handle"])
        summary["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
        parts = list(summary["regions"].values()) + ([summary["world"]] if "world" in summary else [])
        shots_ok = all(s["ok"] for r in parts for s in r.get("screenshots", []))
        builds_ok = all(r["verdict"] == "PASS" for r in parts)
        walks_ok = all(w["ok"] for r in parts for w in r.get("walks", []))
        spawn_ok = all(r["spawn"]["ok"] for r in parts if "spawn" in r)
        summary["verdict"] = "PASS" if (builds_ok and shots_ok and walks_ok and spawn_ok and not summary["error"]
                                        and len(summary["regions"]) == len(regions)) else "FAIL"
        os.makedirs(_out_dir(), exist_ok=True)
        with open(os.path.join(_out_dir(), "automation.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        unreal.log(f"VUCKFIELD AUTOMATION DONE: {summary['verdict']}"
                   + (f" - {summary['error'].splitlines()[-1]}" if summary["error"] else ""))
        unreal.SystemLibrary.quit_editor()

    def tick(_dt):
        if state["done"] or state["busy"]:
            return
        state["busy"] = True
        try:
            if time.time() - state["t0"] > TIMEOUT_S:
                summary["error"] = f"timed out after {TIMEOUT_S} s"
                finish()
            elif state["wait"]():
                state["wait"] = next(steps)
        except StopIteration:
            finish()
        except Exception:  # noqa: BLE001 - never leave an unattended editor running
            summary["error"] = traceback.format_exc()
            unreal.log_error(f"VUCKFIELD AUTOMATION: {summary['error']}")
            finish()
        finally:
            state["busy"] = False

    state["handle"] = unreal.register_slate_post_tick_callback(tick)
    unreal.log(f"VUCKFIELD AUTOMATION: queued {regions} (screenshots: {screenshots}, walks: {walks})")
