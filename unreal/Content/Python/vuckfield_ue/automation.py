"""Unattended editor run: build and verify regions, screenshot every viewpoint, then quit.

Started by unreal/Scripts/build_headless.ps1 with -ExecCmds="py .../build_headless.py" - NOT
-ExecutePythonScript, which quits as soon as the script returns, before anything has rendered.
The steps are a generator advanced from a Slate tick callback, so the editor renders between them.

Outputs (Saved/Vuckfield/, not committed):
  report_<region>.json                 per-region build + verification report (as from the menu)
  screenshots/<region>/<viewpoint>.png  1920 x 1080, game view
  automation.json                      summary of the whole run
"""
import datetime
import glob
import json
import os
import shutil
import time
import traceback

import unreal

from . import _full, _load_manifest, _asset_name, CONTENT_ROOT, available_regions, build_level

SHOT_RES = (1920, 1080)
TIMEOUT_S = 30 * 60
SETTLE_AFTER_MOVE_S = 2.0   # let streaming see the new camera before forcing loads
SETTLE_AFTER_LOAD_S = 4.0   # Lumen and temporal AA accumulate over frames after the camera stops
SHOT_TIMEOUT_S = 60.0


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


def _steps(regions, screenshots, summary):
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    yield lambda: not registry.is_loading_assets()

    for region in regions:
        summary["regions"][region] = {"verdict": build_level(region)}
        yield _after(1.0)
    if not screenshots:
        return

    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    for region in regions:
        manifest = _load_manifest(region)
        shot_dir = os.path.join(_out_dir(), "screenshots", region)
        shutil.rmtree(shot_dir, ignore_errors=True)
        os.makedirs(shot_dir)
        if not les.load_level(f"{CONTENT_ROOT}/Maps/L_{_asset_name(region)}"):
            raise RuntimeError(f"could not load the level for {region}")
        les.editor_set_viewport_realtime(True)
        les.editor_set_game_view(True)
        yield _after(3.0)

        shots = summary["regions"][region]["screenshots"] = []
        for vp in manifest.get("viewpoints", []):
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


def run(regions=None, screenshots=True):
    regions = regions or available_regions()
    summary = {"started": datetime.datetime.now().isoformat(timespec="seconds"),
               "engine_version": unreal.SystemLibrary.get_engine_version(),
               "regions": {}, "error": None}
    steps = _steps(regions, screenshots, summary)
    # busy: build_level's progress dialog pumps Slate, which calls tick() again while a step is still
    # running inside the previous tick. Re-entering the generator raises; quitting mid-import deadlocks.
    state = {"wait": lambda: True, "t0": time.time(), "handle": None, "done": False, "busy": False}

    def finish():
        if state["done"]:
            return
        state["done"] = True
        unreal.unregister_slate_post_tick_callback(state["handle"])
        summary["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
        shots_ok = all(s["ok"] for r in summary["regions"].values() for s in r.get("screenshots", []))
        builds_ok = all(r["verdict"] == "PASS" for r in summary["regions"].values())
        summary["verdict"] = "PASS" if (builds_ok and shots_ok and not summary["error"]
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
    unreal.log(f"VUCKFIELD AUTOMATION: queued {regions} (screenshots: {screenshots})")
