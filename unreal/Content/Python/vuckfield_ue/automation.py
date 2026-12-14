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
import math
import os
import shutil
import time
import traceback

import unreal

from . import _full, _load_manifest, _asset_name, _world_manifest, CONTENT_ROOT, available_regions, build_level
from . import build_world, world_level_path, IMPORTED, IMPORTS, REUSE, STALE_IMPORTS
from . import _import_glb, _open_or_create_level, _prepare_mesh, _region_content, _regions_build_dir, FROM_RECORD
from . import devtools, player, verify
from . import walk as walk_mod

SHOT_RES = (1920, 1080)
TIMEOUT_S = 110 * 60  # the editor now starts before the pipeline (#103): ~10 min more than the old 90
# A shot's settle, each as (seconds, frames), whichever comes later (#121, D121.1): after the move, so streaming sees the
# new camera before loads are forced; after the loads, for Lumen and temporal AA to accumulate. Measured on 351174a's
# world level only (experiments settle-121, passes-121): from 0.2 s on, a view's shot matched a 12 s one within 0.13 %
# of pixels, and a first visit at 0.5 + 0.5 s matched another session's 2 + 4 s shot within 0.04 %. A shot took 7.4 s
# at the old 2 + 4 s (with a fixed 1 s for the PNG), 1.4-1.5 s at these. The frame floors (50 each) hold the settle
# should a run render slower: the move's 0.5 s saw 40-42 frames (~80 a second), so it runs on its floor (~0.6 s).
SETTLE_AFTER_MOVE = (0.5, 50)
SETTLE_AFTER_LOAD = (0.5, 50)
# The region levels kept the old 2 + 4 s (D121.2) until each view's own noise was measured; now they take the world's
# (D136.1): a cold 0.5 + 0.5 s pass against two 2 + 4 s passes in one session, every view in a check's order, came within
# each view's own noise (by one pixel at most) on town-centre (max 0.022 % against 0.036 %, noise-128-town-centre) and
# on wooded forge-rise (max 0.005 % against 0.008 %, settle-136-forge-rise; one view's mean luma 0.8 brighter, under
# 24/255 everywhere): 22 of the 102 region views.
REGION_SETTLE = (SETTLE_AFTER_MOVE, SETTLE_AFTER_LOAD)  # (after the move, after the loads), each (seconds, frames)
SHOT_TIMEOUT_S = 60.0
SHOT_FILE_TIMEOUT_S = 10.0   # after the task reports done, how long the PNG may take to be written (#121)
MTIME_SLACK_S = 0.5          # a file's modified time may read this much before the clock that asked for it (#121)
WALK_DILATION = 3.0          # game time runs 3x so a 1 km walk at sprint (6 m/s) takes ~1 real minute
# A full check walks at 5x first (#103: 17 world walks took 15.8 min at 3x). A walk that fails at 5x is walked again at
# 3x, which stays the test (D47 rejected faster walks as a different test): both results are recorded.
FAST_DILATION = 5.0
SMOKE_WALK_M = 150.0         # a quick check plays the world and walks this far along its first walk
WALK_SPAWN_LIFT_CM = 120.0   # teleport the capsule centre this far above the route's first point
WALKER_CLASS = "BP_Walker_C"
GO_WAIT_S = 2.0              # how often the editor looks for go.json while it pre-imports (#103)
QUIET_LEVEL = f"{CONTENT_ROOT}/Maps/L_empty"  # where the editor waits for the pipeline: nothing loaded, nothing drawn
# #128: on the same bytes, some sessions draw the world's far wood sparse (its floor showing), others dense: a state of
# the whole session, which variants tried in a fresh session (dense) could not reach. So a check, after its world
# shots and afters, shoots this view again as it stands and then with every used texture forced to load in full,
# logging the texture streaming pool's state before and after each (DumpTextureStreamingStats). If forcing turns a
# sparse session dense, streaming is the cause. A diagnostic: it never fails a run, and the variable is set back.
STREAM_VIEW = "hempstead--aerial"
STREAM_CVAR = "r.Streaming.FullyLoadUsedTextures"
# D128.1: the two states are two screen percentages of the editor viewport the shots are taken through. The
# viewport reads the RealTime mode when it is realtime (mode 1, by display: 72.9 % at 1920x1080) and the NonRealTime
# mode when not (mode 2, by DPI: 100 %). On one session's hempstead--aerial (experiments\screenpct-128, 2026-12-13;
# Laplacian energy, the soft and sharp sessions 4.66 and 7.19), the default drew 4.56, realtime mode 1 4.56, manual
# 50 % (66.7 % in effect: r.Editor.Viewport.MinRenderingResolution 720 clamps it) 4.07, manual 100 % 7.99, realtime
# mode 2 7.99; r.ScreenPercentage (the game's) changed nothing. Every run pins manual 100 % in both modes before
# anything is shot, and records what each was (automation.json, the run log). Play-in-editor's walks read the
# realtime mode too (r.Editor.Viewport.OverridePIEScreenPercentage 1), so they now draw at 100 % as well.
SCREEN_PERCENTAGE = (("r.Editor.Viewport.ScreenPercentageMode.RealTime", 0),
                     ("r.Editor.Viewport.ScreenPercentageMode.NonRealTime", 0),
                     ("r.Editor.Viewport.ScreenPercentage", 100))


def pin_screen_percentage():
    """Set SCREEN_PERCENTAGE: {name: [was, now]}, with "error" naming any variable that did not take it, or only
    {"error": ...} when the pin raised. The shots then come in the session's own state, which the run log says: a
    check is not failed for it. Each variable is first set to its value + 1 and read back: an unknown name reads 0,
    so a renamed mode variable (whose value is 0) would otherwise look pinned."""
    lib = unreal.SystemLibrary
    try:
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        out, missed = {}, []
        for name, value in SCREEN_PERCENTAGE:
            was = lib.get_console_variable_float_value(name)
            lib.execute_console_command(world, f"{name} {value + 1}")
            probed = lib.get_console_variable_float_value(name)
            lib.execute_console_command(world, f"{name} {value}")
            out[name] = [was, lib.get_console_variable_float_value(name)]
            if probed != value + 1 or out[name][1] != value:
                missed.append(name)
        if missed:
            out["error"] = "not pinned: " + ", ".join(missed)
    except Exception as exc:  # noqa: BLE001 - never stop a run (or leave the editor up) for the shots' setting
        out = {"error": f"{type(exc).__name__}: {exc}"}
    # Logged now, not only in automation.json at the end: a run the timeout kills still says what it shot at
    (unreal.log_warning if "error" in out else unreal.log)(f"VUCKFIELD SCREEN_PERCENTAGE {json.dumps(out)}")
    return out


def _out_dir():
    return os.path.join(_full(unreal.Paths.project_saved_dir()), "Vuckfield")


def _after(seconds):
    t = time.time() + seconds
    return lambda: time.time() >= t


def _settle(seconds, frames):
    """A step's wait: `seconds` have passed and the predicate has been polled `frames` times (once a frame)."""
    t, n = time.time() + seconds, [0]

    def done():
        n[0] += 1
        return n[0] >= frames and time.time() >= t
    return done


def _find_shot(requested, since, complete=lambda p: True):
    """take_high_res_screenshot may honour the absolute path or write under Saved/Screenshots;
    accept either, newest file whose name starts with the requested stem. complete(path): whether the file is
    whole yet (a file still being written is neither returned nor moved). A file's time may read a little before
    `since` (the file system's clock is coarser than time.time(): a PNG written at once read ~10 ms early, #121), so
    MTIME_SLACK_S is allowed; the callers delete the requested file before shooting."""
    since -= MTIME_SLACK_S
    if os.path.isfile(requested) and os.path.getmtime(requested) >= since:
        return requested if complete(requested) else None
    stem = os.path.splitext(os.path.basename(requested))[0]
    shots = os.path.join(_full(unreal.Paths.project_saved_dir()), "Screenshots")
    found = [p for p in glob.glob(os.path.join(shots, "**", stem + "*"), recursive=True)
             if os.path.getmtime(p) >= since]
    if not found:
        return None
    newest = max(found, key=os.path.getmtime)
    if not complete(newest):
        return None
    shutil.move(newest, requested)
    return requested


PNG_END = b"IEND\xaeB`\x82"  # a PNG's last 8 bytes: the IEND chunk and its CRC


def png_complete(path):
    """Whether the PNG at `path` has been written to its end (#121: the engine writes it on a worker thread after
    the screenshot task reports done; 1 s was waited for it, every shot)."""
    try:
        with open(path, "rb") as f:
            f.seek(-len(PNG_END), os.SEEK_END)
            return f.read() == PNG_END
    except OSError:  # missing, shorter than 8 bytes, or still held open
        return False


def _written(requested, since, found, timeout_s=SHOT_FILE_TIMEOUT_S):
    """A step's wait: until the shot's PNG is complete (found["file"]: its path) or timeout_s has passed (found["file"]:
    None). Polled once a frame."""
    deadline = time.time() + timeout_s

    def done():
        found["file"] = _find_shot(requested, since, png_complete)
        return found["file"] is not None or time.time() >= deadline
    return done


def _level(region):
    return f"{CONTENT_ROOT}/Maps/L_{_asset_name(region)}"


def _only(items, ids):
    """The manifest entries a plan names (D57), in manifest order; all of them without a plan."""
    return list(items) if ids is None else [i for i in items if i["id"] in set(ids)]


def _steps(regions, screenshots, walks, summary, pace="sprint", in_world=frozenset(), world_only=None, mode=None,
           cameras=None, smoke=None):
    """in_world: (region, walk id) pairs not walked in the region's own level, because they are legs of a world
    walk, which walks them in the world level (a check of changed regions only, D47). world_only: the world
    viewpoints and walks the plan says to shoot and walk, {"shots": [ids], "walks": [ids]}; the rest are carried over
    (D57). The world level is played even when no walk is due, so its walker's spawn is always checked.
    mode: the plan's ("quick": no region level is built or shot; the world's smoke walk only). cameras: the committed
    cameras to shoot again on the new world level, the afters (#103), {file stem: [camera]}. smoke: a quick run's
    smoke walk (a world walk id)."""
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
        if world and cameras:
            yield from _shoot_cameras(world_level_path(world["world"]), cameras, "after", summary)
        if vps:
            yield from _stream_diagnostic(vps, summary)
    if walks:
        fast = FAST_DILATION if mode == "full" else None
        for region in regions:
            manifest = _load_manifest(region)
            out = summary["regions"][region]
            mine = [w for w in manifest.get("walks", []) if (region, w["id"]) not in in_world]
            if len(mine) < len(manifest.get("walks", [])):
                out["walked_in_world"] = [w["id"] for w in manifest["walks"] if (region, w["id"]) in in_world]
            if mine:
                yield from _walk_level(_level(region), region, {**manifest, "walks": mine}, out, pace, fast)
        if world and smoke:
            route = next((w for w in world.get("walks", []) if w["id"] == smoke), None)
            mine = [_smoke_route(route)] if route else []
            yield from _walk_level(world_level_path(world["world"]), "world", {**world, "walks": mine}, summary["world"],
                                   pace)
        elif world and world.get("walks"):
            mine = _only(world["walks"], world_only.get("walks"))
            yield from _walk_level(world_level_path(world["world"]), "world", {**world, "walks": mine}, summary["world"],
                                   pace, fast)


def _smoke_route(route, metres=SMOKE_WALK_M):
    """The first `metres` of a walk (its id kept): a quick check's spawn-and-walk smoke test (#103)."""
    pts, out, done = route["points_cm"], [route["points_cm"][0]], 0.0
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a[:2], b[:2]) / 100.0
        if done + seg >= metres:
            f = (metres - done) / seg if seg else 0.0
            out.append([a[i] + f * (b[i] - a[i]) for i in range(3)])
            done = metres
            break
        out.append(b)
        done += seg
    return {**route, "points_cm": out, "length_m": round(done, 1), "smoke": True}


def _shoot_cameras(level_path, cameras, which, summary):
    """Shoot committed cameras (#103) on a level: {file stem: [{"id", "location_cm", "pitch", "yaw"}]} ->
    Saved/Vuckfield/cameras/<stem>/<which>/<id>.png; which is "before" (on the level as last verified, before
    anything is imported) or "after". summary["cameras"][which][stem]: [{"id", "file", "ok"}]."""
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    if not les.load_level(level_path):
        raise RuntimeError(f"could not load {level_path}")
    les.editor_set_viewport_realtime(True)
    les.editor_set_game_view(True)
    yield _after(3.0)
    out = summary.setdefault("cameras", {}).setdefault(which, {})
    for stem, cams in cameras.items():
        shot_dir = os.path.join(_out_dir(), "cameras", stem, which)
        os.makedirs(shot_dir, exist_ok=True)
        shots = out[stem] = []
        for cam in cams:
            path = os.path.join(shot_dir, f"{cam['id']}.png")
            found = {}
            yield from _take(ues, cam["location_cm"], (cam["pitch"], cam["yaw"], 0.0), path, found)
            shots.append({"id": cam["id"], "file": found.get("file"), "ok": found.get("file") is not None})
            unreal.log(f"VUCKFIELD CAMERA {which} {stem}/{cam['id']}: {found.get('file') or 'MISSING'}")


def _guarded(steps):
    """The waits of the generator `steps`, each wrapped so it cannot raise: run's tick calls a wait outside the
    generator that yielded it, where an exception would fail the run. A wait that raises reads as done; its exception
    is raised here at the next resume, inside the caller's generator, where the caller's `except` meets it."""
    failed = []
    for wait in steps:
        def safe(wait=wait):
            try:
                return wait()
            except Exception as exc:  # noqa: BLE001 - re-raised below, in the generator
                failed.append(exc)
                return True
        yield safe
        if failed:
            raise failed[0]


def _stream_diagnostic(viewpoints, summary):
    """#128 (STREAM_VIEW): on the world level as the shots and afters left it, shoot STREAM_VIEW again ("again"),
    then with STREAM_CVAR at 1 ("fully-loaded"), to Saved/Vuckfield/diagnostics/stream-128/<view>--<name>.png, the
    streaming pool's state logged before and after each; set STREAM_CVAR back. summary["stream_128"]: {"view",
    "cvar_was", "cvar_forced" and "cvar_after" (the variable read back once set, and once set back), "shots": {name:
    file or None}, "error"}. Never raises, nor do its waits (_guarded): a failure is its "error" and a warning."""
    vp = next((v for v in viewpoints if v["id"] == STREAM_VIEW), None)
    if vp is None:
        return
    out = summary["stream_128"] = {"view": vp["id"], "cvar_was": None, "cvar_forced": None, "cvar_after": None,
                                   "shots": {}, "error": None}
    lib = unreal.SystemLibrary
    world, old = None, None
    try:
        ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        world = ues.get_editor_world()
        old = out["cvar_was"] = lib.get_console_variable_int_value(STREAM_CVAR)
        shot_dir = os.path.join(_out_dir(), "diagnostics", "stream-128")
        os.makedirs(shot_dir, exist_ok=True)
        r = vp["rotation_deg"]
        for name, value in (("again", None), ("fully-loaded", 1)):
            if value is not None:
                lib.execute_console_command(world, f"{STREAM_CVAR} {value}")
                out["cvar_forced"] = lib.get_console_variable_int_value(STREAM_CVAR)  # did it take?
            lib.execute_console_command(world, "DumpTextureStreamingStats")  # to the log, before the move
            unreal.log(f"VUCKFIELD STREAM-128 {name}: {STREAM_CVAR} = {lib.get_console_variable_int_value(STREAM_CVAR)}")
            got = {}
            yield from _guarded(_take(ues, vp["location_cm"], (r["pitch"], r["yaw"], r["roll"]),
                                      os.path.join(shot_dir, f"{vp['id']}--{name}.png"), got))
            out["shots"][name] = got.get("file")
            lib.execute_console_command(world, "DumpTextureStreamingStats")  # as the shot saw it
            unreal.log(f"VUCKFIELD STREAM-128 {name}: {got.get('file') or 'MISSING'}")
    except Exception as exc:  # noqa: BLE001 - a diagnostic never fails the check
        out["error"] = f"{type(exc).__name__}: {exc}"
        unreal.log_warning(f"VUCKFIELD STREAM-128: {out['error']}")
    finally:
        if old is not None:
            try:
                lib.execute_console_command(world, f"{STREAM_CVAR} {old}")
                out["cvar_after"] = lib.get_console_variable_int_value(STREAM_CVAR)
            except Exception as exc:  # noqa: BLE001
                out["error"] = out["error"] or f"could not set {STREAM_CVAR} back to {old}: {exc}"
                unreal.log_warning(f"VUCKFIELD STREAM-128: could not set {STREAM_CVAR} back to {old}: {exc}")


def _take(ues, location_cm, rotation, path, found, settle=None):
    """Move the level viewport, let it settle and load, screenshot it to `path`; found["file"]: the file or None.
    settle: (after the move, after the loads), each (seconds, frames); SETTLE_AFTER_MOVE and _LOAD if None."""
    after_move, after_load = settle or (SETTLE_AFTER_MOVE, SETTLE_AFTER_LOAD)
    pitch, yaw, roll = rotation
    ues.set_level_viewport_camera_info(unreal.Vector(*location_cm), unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw))
    yield _settle(*after_move)
    unreal.AutomationLibrary.finish_loading_before_screenshot()  # shaders, textures, async loads
    yield _settle(*after_load)
    if os.path.exists(path):
        os.remove(path)  # a shot that then fails must not leave an old file looking new
    since = time.time()
    task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], path)
    deadline = time.time() + SHOT_TIMEOUT_S
    yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
    yield _written(path, since, found)  # the PNG is written on a worker thread after the task reports done


def _preimport(region, stop=lambda: False):
    """While the pipeline still builds other regions (#103): import a finished region's files and prepare them, so
    its level and the world place them without importing (they reuse this session's imports, D47). The folder is
    named by the file's content, so a file changed after this is simply imported again later. Never fatal: a failure
    here is met again, and reported, where the file is placed. stop(): go.json is there; the rest can wait (an abort
    must not wait for ten regions' imports)."""
    try:
        manifest = _load_manifest(region)
    except Exception as exc:  # noqa: BLE001
        unreal.log_warning(f"VUCKFIELD PREIMPORT {region}: {exc}")
        return
    wide = verify.wide_files(manifest)
    src, content = os.path.join(_regions_build_dir(), region), _region_content(region)
    for key, info in manifest["files"].items():
        if stop():
            return
        try:
            for m in _import_glb(os.path.join(src, info["file"]), f"{content}/{key}"):
                _prepare_mesh(m, key in wide)
        except Exception as exc:  # noqa: BLE001
            unreal.log_warning(f"VUCKFIELD PREIMPORT {region}/{key}: {exc}")
        yield _after(0.1)
    unreal.log(f"VUCKFIELD PREIMPORT {region}: done")


def _screenshots(regions, summary):
    for region in regions:
        yield from _shoot(_level(region), region, _load_manifest(region).get("viewpoints", []), summary["regions"][region],
                          settle=REGION_SETTLE)


def _shoot(level_path, name, viewpoints, out, fresh=True, keep=frozenset(), settle=None):
    """fresh: empty the level's screenshot folder first. Otherwise (D57) only these viewpoints' shots are replaced,
    and the carried-over ones in `keep` stay; a shot of a viewpoint no longer in `keep` goes. settle: _take's."""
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
            r = vp["rotation_deg"]
            got = {}
            yield from _take(ues, vp["location_cm"], (r["pitch"], r["yaw"], r["roll"]),
                             os.path.join(shot_dir, f"{vp['id']}.png"), got, settle)
            found = got.get("file")
            shots.append({"id": vp["id"], "file": found, "ok": found is not None})
            unreal.log(f"VUCKFIELD SHOT {region}/{vp['id']}: {found or 'MISSING'}")


def _walk_level(level_path, region, manifest, out, pace="sprint", fast=None, live=False):
    """Play the level, check the walker spawned on the road, then walk every route at `pace`
    ("walk": the player's normal speed; "sprint": Left Shift, quicker to test and harder on collision).
    `manifest` is a region's, or the world's (whose walks cross region seams). fast: a time dilation to try each
    walk at first; one that fails is walked again at WALK_DILATION, whose result stands (#103).
    In the world level the testing tools are tested after the walks (#168, devtools.selftest: out["devtools"], its
    shots in Saved/Vuckfield/devtools); live: with the real clipboard and real key presses (an experiment, never a
    check)."""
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
        yield from _walk_routes(world, pawn, region, manifest, out, pace, fast)
        if region == "world" and pawn is not None:  # #168: attached on purpose, after the walks walked without it
            yield from devtools.selftest(world, out, os.path.join(_out_dir(), "devtools"), live=live)
    finally:
        if world is not None:
            gs.set_global_time_dilation(world, 1.0)
        les.editor_request_end_play()
    # Also after an early return (no walker): loading the next level while still in Play fails (seen 2026-12-07).
    yield lambda: not les.is_in_play_in_editor()
    yield _after(1.0)


def _walk_routes(world, pawn, region, manifest, out, pace, fast=None):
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
    pawn.call_method("VF_SetSprint", (pace == "sprint",))
    speed_m_s = (player.SPRINT_CM_S if pace == "sprint" else player.WALK_CM_S) / 100.0
    for route in manifest["walks"]:
        tries = []
        for dilation in ([fast] if fast and fast != WALK_DILATION else []) + [WALK_DILATION]:
            got = {}
            yield from _walk_once(world, pawn, pc, route, speed_m_s, dilation, got)
            tries.append(got)
            if got["ok"]:
                break
        res = {**tries[-1], "pace": pace}
        if len(tries) > 1:  # failed fast, walked again at the test's own pace (#103)
            res["fast_try"] = tries[0]
        results.append(res)
        unreal.log(f"VUCKFIELD WALK {region}/{route['id']}: {'PASS' if res['ok'] else 'FAIL - ' + str(res['reason'])}"
                   f" ({res['reached_m']} of {res['length_m']} m, max {res['max_off_route_m']} m off route, "
                   f"x{res['dilation']:g}" + (f"; FAILED at x{fast:g} first" if "fast_try" in res else "") + ")")


def _walk_once(world, pawn, pc, route, speed_m_s, dilation, out):
    """Walk one route from its start at a time dilation; out: the result."""
    gs = unreal.GameplayStatics
    gs.set_global_time_dilation(world, dilation)
    pts = route["points_cm"]
    pawn.set_actor_location(unreal.Vector(pts[0][0], pts[0][1], pts[0][2] + WALK_SPAWN_LIFT_CM), False, True)
    yield _after(0.5)
    follower = walk_mod.RouteFollower(pts)
    t0, real_deadline = time.time(), time.time() + route["length_m"] / (speed_m_s * dilation) * 4 + 30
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
    out.update({"id": route["id"], "ok": bool(st["done"]), "reason": st["fail"], "length_m": route["length_m"],
                "reached_m": st["progress_m"], "max_off_route_m": round(follower.max_off_m, 2),
                "real_s": round(time.time() - t0, 1), "dilation": dilation})
    if route.get("smoke"):
        out["smoke"] = True


def _planned(plan, summary, ctx, screenshots, walks, pace, cameras=None):
    """The steps a check_plan.py plan asks for (D47, D57; #103's quick mode and afters)."""
    if not plan.get("why_full"):
        REUSE.update(plan["reuse"])
    STALE_IMPORTS["defer"] = True  # D149.1: check_plan.py prune deletes earlier imports on disk once the run is recorded
    quick = plan.get("mode") == "quick"
    regions = ctx["regions"] = [] if quick else list(plan["recheck"])  # a quick run builds no region level
    in_world = frozenset(tuple(leg) for leg in plan["skip_walks"])
    world_only = {"shots": plan.get("world_shots"), "walks": plan.get("world_walks")}
    summary["plan"] = {k: plan.get(k) for k in ("made", "mode", "why_full", "commit", "recheck", "carry",
                                                "world_shots", "world_walks", "smoke_walk")}  # made: record() matches it
    if plan.get("why_full"):  # a full check imports afresh: nothing an earlier run made, even if pre-imported from it
        for d in FROM_RECORD:
            IMPORTED.pop(d, None)
        FROM_RECORD.clear()
        REUSE.clear()
    yield from _steps(regions, screenshots, walks, summary, pace, in_world, world_only, plan.get("mode"), cameras,
                      plan.get("smoke_walk") if quick else None)


def _ready():
    d = os.path.join(_out_dir(), "ready")
    return set(os.listdir(d)) if os.path.isdir(d) else set()


def _alive(pid):
    """Is process `pid` still running? (Windows: never os.kill, which TERMINATES a process for any signal but two.)"""
    if not pid:
        return True
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return not ok or code.value == 259  # STILL_ACTIVE
    except (AttributeError, OSError, ValueError):  # not Windows: assume so
        return True


def _quiet():
    """Leave the world level for an empty one and stop drawing: the editor waits beside the pipeline's builds, and
    imports while it waits; the world's actors would otherwise hold meshes being re-imported and keep rendering."""
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try:
        les.editor_set_viewport_realtime(False)
        _open_or_create_level(QUIET_LEVEL)
        les.save_current_level()  # empty; saved, so leaving it for the next level asks nothing
    except Exception as exc:  # noqa: BLE001 - a comfort, not a step: the run goes on in whatever level is open
        unreal.log_warning(f"VUCKFIELD: could not open {QUIET_LEVEL} ({exc}); waiting in the current level")


def _streamed(prestart, summary, ctx, screenshots, walks, pace, parent=None):
    """#103: started before the pipeline. Shoot the due camera files' befores on the world level as it stands (as
    last verified: nothing is imported yet), pre-import each region the pipeline has finished, and wait for go.json;
    then run as plan.json says, with the cameras' afters (the plan's, #139). parent: the script's process id; if it
    dies before go.json, nobody will write it: the run is called off."""
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    yield lambda: not registry.is_loading_assets()
    REUSE.update(prestart.get("reuse") or {})
    files = prestart.get("cameras") or {}
    befores = {s: f["cameras"] for s, f in files.items() if f.get("befores") == "shoot" and f.get("cameras")}
    if befores and screenshots and prestart.get("world_level"):
        yield from _shoot_cameras(world_level_path(prestart["world_level"]), befores, "before", summary)
    _quiet()
    yield _after(1.0)
    go, done = os.path.join(_out_dir(), "go.json"), []
    while not os.path.exists(go):
        if not _alive(parent):
            summary["error"] = f"the script that started this run (process {parent}) is gone; no plan will come"
            return
        for region in sorted(_ready() - set(done)):
            if os.path.exists(go):
                break
            done.append(region)
            yield from _preimport(region, stop=lambda: os.path.exists(go))
        yield _after(GO_WAIT_S)
    summary["preimported"] = done
    with open(go, encoding="utf-8") as f:
        called = json.load(f)
    if called.get("abort"):
        summary["error"] = f"called off before the plan: {called['abort']}"
        return
    with open(os.path.join(_out_dir(), "plan.json"), encoding="utf-8") as f:
        plan = json.load(f)
    # the afters: the plan's (#139: with the cameras placed only on the new build), else prestart's placements
    afters = plan["cameras"] if "cameras" in plan else files
    yield from _planned(plan, summary, ctx, screenshots, walks, pace,
                        {s: f["cameras"] for s, f in afters.items() if f.get("cameras")})


def run(regions=None, screenshots=True, walks=True, pace="sprint", plan=None, stream=None, parent=None):
    """plan: unreal/Scripts/check_plan.py's plan.json (D47): it names the regions to re-check (maybe none: the world
    only), the import folders a passing run made (folder -> its meshes), the world-walk legs it skips, and the world
    viewpoints and walks to shoot and walk (D57; a plan without them: all). stream: check_plan.py's prestart.json
    instead (#103): the editor starts before the pipeline and reads the plan when go.json appears."""
    ctx = {"regions": regions}
    devtools.suppress("automation")  # #168: never on in a check's own Play (their walks); selftest attaches on purpose
    if plan is None and stream is None and not regions:
        ctx["regions"] = available_regions()
    summary = {"started": datetime.datetime.now().isoformat(timespec="seconds"),
               "engine_version": unreal.SystemLibrary.get_engine_version(),
               "regions": {}, "error": None, "imports": IMPORTS, "import_folders": IMPORTED,
               "screenshots": screenshots, "walks": walks}  # check_plan.py records only a run that did both
    summary["screen_percentage"] = pin_screen_percentage()  # D128.1: before prestart's befores, every shot after
    if stream is not None:
        steps = _streamed(stream, summary, ctx, screenshots, walks, pace, parent)
    elif plan is not None:
        steps = _planned(plan, summary, ctx, screenshots, walks, pace)
    else:
        steps = _steps(ctx["regions"], screenshots, walks, summary, pace)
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
        tools_ok = all(r["devtools"]["ok"] for r in parts if "devtools" in r)  # #168
        summary["verdict"] = "PASS" if (builds_ok and shots_ok and walks_ok and spawn_ok and tools_ok and not summary["error"]
                                        and len(summary["regions"]) == len(ctx["regions"] or [])) else "FAIL"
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
    unreal.log(f"VUCKFIELD AUTOMATION: queued {'the plan' if plan else 'the prestart, then the plan' if stream else ctx['regions']}"
               f" (screenshots: {screenshots}, walks: {walks})")
