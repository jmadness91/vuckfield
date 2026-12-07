"""Controlled experiments: shoot the same views under several variants in ONE already-built level.

Lesson 2026-12-07: one full build per lighting guess costs 25 minutes; variants shot in one level cost minutes,
and before/after pairs from the same frame are what a fix is judged on. Started by unreal/Scripts/experiment.ps1,
which writes the spec; nothing is rebuilt or saved, only screenshots and a summary are written.

A variant is ops joined by '+', each undone before the next variant:
  base                   the level as built
  hide:<text>            hide every mesh component whose static mesh path contains <text> (crown_, /trunk/, /buildings/)
  noshadow:<text>        those components cast no shadow
  nodf:<text>            those components do not affect distance-field lighting (Lumen, sky occlusion, DFAO)
  cvar:<name>=<value>    a console variable, e.g. cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0, cvar:ShowFlag.X=0
"""
import json
import os
import re
import time
import traceback

import unreal

from . import _load_manifest, _world_manifest, world_level_path
from .automation import (SHOT_RES, SHOT_TIMEOUT_S, _after, _find_shot, _level, _out_dir)

SETTLE_S = 8.0  # Lumen re-converges over a few seconds after lighting or visibility changes


def parse_variant(text):
    """'hide:crown_+cvar:r.X=0' -> [('hide', 'crown_'), ('cvar', 'r.X=0')]; 'base' -> []."""
    ops = []
    for op in text.split("+"):
        kind, _, arg = op.partition(":")
        if kind == "base" and not arg:
            continue
        if kind not in ("hide", "noshadow", "nodf", "cvar") or not arg or (kind == "cvar" and "=" not in arg):
            raise ValueError(f"bad variant op {op!r} (see vuckfield_ue/experiment.py)")
        ops.append((kind, arg))
    return ops


def slug(text):
    return re.sub(r"[^A-Za-z0-9.]+", "_", text).strip("_")[:80] or "base"


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def _cvar(name, value):
    unreal.SystemLibrary.execute_console_command(_world(), f"{name} {value}")


def _number(v):
    return str(int(v)) if float(v).is_integer() else repr(v)


def _components(text):
    out = []
    for actor in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = comp.get_editor_property("static_mesh")
            if mesh is not None and text in mesh.get_path_name():
                out.append(comp)
    if not out:
        raise RuntimeError(f"no mesh component's static mesh path contains {text!r}")
    return out


def _apply(kind, arg):
    """Apply one op through runtime setters (nothing marks the level dirty); return its undo."""
    if kind == "cvar":
        name, value = arg.split("=", 1)
        old = unreal.SystemLibrary.get_console_variable_float_value(name)
        _cvar(name, value)
        now = unreal.SystemLibrary.get_console_variable_float_value(name)
        if abs(now - float(value)) > 1e-6:  # unknown (reads 0), read-only, or clamped: the variant would be a no-op
            _cvar(name, _number(old))
            raise RuntimeError(f"{name} reads {now} after setting it to {value}: unknown or read-only")
        return lambda: _cvar(name, _number(old))
    comps = _components(arg)
    if kind == "hide":
        old = [c.is_visible() for c in comps]
        for c in comps:
            c.set_visibility(False, False)
        return lambda: [c.set_visibility(v, False) for c, v in zip(comps, old)]
    if kind == "noshadow":
        old = [c.get_editor_property("cast_shadow") for c in comps]
        for c in comps:
            c.set_cast_shadow(False)
        return lambda: [c.set_cast_shadow(v) for c, v in zip(comps, old)]
    old = [c.get_editor_property("affect_distance_field_lighting") for c in comps]
    for c in comps:
        c.set_affect_distance_field_lighting(False)
    return lambda: [c.set_affect_distance_field_lighting(v) for c, v in zip(comps, old)]


def _views(level, viewpoints, cameras):
    if level == "world":
        wm = _world_manifest()
        path, known = world_level_path(wm["world"]), wm.get("viewpoints", [])
    else:
        path, known = _level(level), _load_manifest(level).get("viewpoints", [])
    by_id = {v["id"]: v for v in known}
    views = []
    for vid in viewpoints:
        if vid not in by_id:
            raise RuntimeError(f"{level} has no viewpoint {vid!r} (has {sorted(by_id)})")
        r = by_id[vid]["rotation_deg"]
        views.append((vid, by_id[vid]["location_cm"], (r["pitch"], r["yaw"])))
    for cam in cameras:  # {"id", "location_cm": [x, y, z], "pitch", "yaw"}: a closer look than any viewpoint
        views.append((cam["id"], cam["location_cm"], (cam["pitch"], cam["yaw"])))
    return path, views


def _steps(spec, summary):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    variants = [(v, parse_variant(v)) for v in spec["variants"]]  # fail on a typo before anything loads
    path, views = _views(spec["level"], spec.get("viewpoints", []), spec.get("cameras", []))
    out_dir = spec["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    yield lambda: not registry.is_loading_assets()
    if not les.load_level(path):
        raise RuntimeError(f"could not load {path}")
    les.editor_set_viewport_realtime(True)
    les.editor_set_game_view(True)
    yield _after(3.0)
    settle = float(spec.get("settle_s", SETTLE_S))
    for vid, loc, (pitch, yaw) in views:
        ues.set_level_viewport_camera_info(unreal.Vector(*loc), unreal.Rotator(roll=0, pitch=pitch, yaw=yaw))
        yield _after(2.0)
        unreal.AutomationLibrary.finish_loading_before_screenshot()
        for i, (name, ops) in enumerate(variants):
            undo = []
            try:
                for kind, arg in ops:
                    undo.append(_apply(kind, arg))
                yield _after(settle)
                file = os.path.join(out_dir, f"{vid}--{i}-{slug(name)}.png")
                since = time.time()
                task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], file)
                deadline = time.time() + SHOT_TIMEOUT_S
                yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
                yield _after(1.0)
                found = _find_shot(file, since)
                summary["shots"].append({"view": vid, "index": i, "variant": name, "file": found, "ok": found is not None})
                unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {found or 'MISSING'}")
            finally:
                for u in reversed(undo):
                    u()


def run(spec_path):
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    spec.setdefault("out_dir", os.path.join(_out_dir(), "experiments", spec.get("name", "experiment")))
    summary = {"spec": spec, "shots": [], "error": None}
    steps = _steps(spec, summary)
    state = {"wait": lambda: True, "t0": time.time(), "done": False, "busy": False, "handle": None}

    def finish():
        if state["done"]:
            return
        state["done"] = True
        unreal.unregister_slate_post_tick_callback(state["handle"])
        summary["verdict"] = "PASS" if summary["shots"] and all(s["ok"] for s in summary["shots"]) and not summary[
            "error"] else "FAIL"
        os.makedirs(spec["out_dir"], exist_ok=True)
        with open(os.path.join(spec["out_dir"], "summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        unreal.log(f"VUCKFIELD EXPERIMENT DONE: {summary['verdict']}")
        unreal.SystemLibrary.quit_editor()

    def tick(_dt):
        if state["done"] or state["busy"]:
            return
        state["busy"] = True
        try:
            if time.time() - state["t0"] > 20 * 60:
                summary["error"] = "timed out after 20 minutes"
                finish()
            elif state["wait"]():
                state["wait"] = next(steps)
        except StopIteration:
            finish()
        except Exception:  # noqa: BLE001 - never leave an unattended editor running
            summary["error"] = traceback.format_exc()
            unreal.log_error(f"VUCKFIELD EXPERIMENT: {summary['error']}")
            finish()
        finally:
            state["busy"] = False

    state["handle"] = unreal.register_slate_post_tick_callback(tick)
