"""Controlled experiments: shoot the same views under several variants in ONE already-built level.

Lesson 2026-12-07: one full build per lighting guess costs 25 minutes; variants shot in one level cost minutes,
and before/after pairs from the same frame are what a fix is judged on. Started by unreal/Scripts/experiment.ps1,
which writes the spec; nothing is rebuilt or saved, only screenshots and a summary are written.

A variant is ops joined by '+', each undone before the next variant:
  base                   the level as built
  hide:<text>            hide every mesh component whose static mesh path contains <text> (crown_, /trunk/, /buildings/)
  noshadow:<text>        those components cast no shadow
  nodf:<text>            those components do not affect distance-field lighting (Lumen, sky occlusion, DFAO)
  df:<text>              those components do (D36 turned it off for region-wide meshes: df brings #29 back to study)
  cvar:<name>=<value>    a console variable, e.g. cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0, cvar:ShowFlag.X=0
  prop:<actor label>.<property>=<value>
                         a property of that actor's root component (Sun, SkyLight, SkyAtmosphere, HeightFog: the
                         environment's own labels), e.g. prop:HeightFog.start_distance=200000,
                         prop:SkyAtmosphere.transform_mode=PLANET_TOP_AT_COMPONENT_TRANSFORM (an enum by name),
                         prop:HeightFog.fog_inscattering_luminance=0.5,0.6,0.7 (a colour or vector: 3 or 4 numbers);
                         prop:<label>.z=<cm> moves the actor itself. Set with editor notification so the renderer
                         sees it (the level is marked changed; nothing saves it)

A settle sweep (spec "sweep": [[move_s, load_s], ...], #121) shoots no variants: at each view, the reference
(spec "reference", REFERENCE) first and last and each pair between, every shot after a cut from the view a check
shoots before it; frames waited, loading and PNG times go in the summary. unreal/Scripts/settle_report.py reads it.
"""
import json
import os
import re
import time
import traceback

import unreal

from . import _load_manifest, _world_manifest, world_level_path
from .automation import (SHOT_RES, SHOT_TIMEOUT_S, _after, _level, _out_dir, _written, pin_screen_percentage)

SETTLE_S = 8.0  # Lumen re-converges over a few seconds after lighting or visibility changes
# A settle sweep (#121): each shot comes after a cut from the view a check shoots before it, settled there PRE_S as a
# check is (its 2 + 4 s, before #121); REFERENCE (move, load) is shot first and last at each view.
PRE_S = 6.0
REFERENCE = (2.0, 10.0)


def parse_variant(text):
    """'hide:crown_+cvar:r.X=0' -> [('hide', 'crown_'), ('cvar', 'r.X=0')]; 'base' -> []."""
    ops = []
    for op in text.split("+"):
        kind, _, arg = op.partition(":")
        if kind == "base" and not arg:
            continue
        target, eq, _ = arg.partition("=")
        if (kind not in ("hide", "noshadow", "nodf", "df", "cvar", "prop") or not arg or (kind in ("cvar", "prop") and not eq)
                or (kind == "prop" and not re.fullmatch(r"[A-Za-z0-9_]+\.[a-z_]+", target))):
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


def _actor(label):
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        if a.get_actor_label() == label:
            return a
    raise RuntimeError(f"no actor labelled {label!r}")


def parse_value(text, old):
    """`text` as a value of the same kind as `old`: an enum member by name, a colour or vector from comma-separated
    numbers, a bool, else a number."""
    if isinstance(old, bool):
        return text.lower() in ("1", "true")
    if isinstance(old, unreal.EnumBase):
        return getattr(type(old), text.upper())
    nums = [float(x) for x in text.split(",")]
    if isinstance(old, unreal.Color):  # FColor's fields are declared B, G, R, A: keywords, never positions
        r, g, b, *a = (int(round(n)) for n in nums)
        return unreal.Color(r=r, g=g, b=b, a=a[0] if a else 255)
    if isinstance(old, unreal.LinearColor):
        r, g, b, *a = nums
        return unreal.LinearColor(r=r, g=g, b=b, a=a[0] if a else 1.0)
    if isinstance(old, unreal.Vector):
        x, y, z = nums
        return unreal.Vector(x=x, y=y, z=z)
    (n,) = nums
    return n


def _prop(arg):
    target, _, text = arg.partition("=")
    label, _, name = target.partition(".")
    actor = _actor(label)
    if name == "z":
        old = actor.get_actor_location()
        actor.set_actor_location(unreal.Vector(old.x, old.y, float(text)), False, True)
        return lambda: actor.set_actor_location(old, False, True)
    comp = actor.get_editor_property("root_component")
    old = comp.get_editor_property(name)
    if isinstance(old, unreal.StructBase):  # a struct (a colour, a vector) reads through to the property: setting it
        old = old.copy()                    # changed `old` too, and the undo restored nothing (#38, 2026-12-08)
    comp.set_editor_property(name, parse_value(text, old))
    unreal.log(f"VUCKFIELD EXPERIMENT {label}.{name}: {old} -> {comp.get_editor_property(name)}")
    return lambda: comp.set_editor_property(name, old)


def _apply(kind, arg):
    """Apply one op, through runtime setters where there are any (prop: the editor's own); return its undo."""
    if kind == "prop":
        return _prop(arg)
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
        c.set_affect_distance_field_lighting(kind == "df")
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
    return path, views, shot_before(views, len(viewpoints), known)


def shot_before(views, n_viewpoints, known):
    """{view id: (location_cm, (pitch, yaw))}: the view a check shoots just before each one (#121). The first
    n_viewpoints of `views` are viewpoints of `known` (the level's manifest, in the order a check shoots them): a
    viewpoint's is the one before it there (the last one's, for the first); a camera's is the view before it in
    `views` (the last one's, for the first)."""
    order = [v["id"] for v in known]
    out = {}
    for k, (vid, _, _) in enumerate(views):
        if k < n_viewpoints:
            v = known[order.index(vid) - 1]
            r = v["rotation_deg"]
            out[vid] = (v["location_cm"], (r["pitch"], r["yaw"]))
        else:
            _, loc, rot = views[k - 1]
            out[vid] = (loc, rot)
    return out


def sweep_runs(configs, reference=REFERENCE):
    """A settle sweep's shots at one view, in order (#121): [(name, (move_s, load_s))], the reference first and last
    (their difference is the noise floor, as base first and last is for variants), each configuration between."""
    ref = ("ref", (float(reference[0]), float(reference[1])))
    runs = [(f"m{float(m):g}-l{float(l):g}", (float(m), float(l))) for m, l in configs]
    if not runs or any(m < 0 or l < 0 for _, (m, l) in runs):
        raise ValueError(f"a sweep wants one or more (move_s, load_s) pairs, none negative: {configs!r}")
    return [ref] + runs + [ref]


def _frames(seconds, rec, key):
    """_after(seconds), counting into rec[key] the frames it waited (its predicate is polled once a tick)."""
    t = time.time() + seconds
    rec[key] = 0

    def done():
        rec[key] += 1
        return time.time() >= t
    return done


def _shot(file, rec):
    """Screenshot the viewport to `file`; rec: task_s (until the task said done), png_s (then until the PNG was
    complete), file, ok."""
    if os.path.exists(file):
        os.remove(file)
    since = time.time()
    task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], file)
    deadline = time.time() + SHOT_TIMEOUT_S
    yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
    rec["task_s"] = round(time.time() - since, 3)
    t, found = time.time(), {}
    yield _written(file, since, found)
    rec["png_s"] = round(time.time() - t, 3)
    rec["file"], rec["ok"] = found["file"], found["file"] is not None


def _sweep(spec, summary, views, before, out_dir):
    """A settle sweep (#121): at each view, every run of sweep_runs(), each after a cut from the view a check shoots
    before it (settled there pre_s, and loaded, as a check would have): move there, wait move_s, finish loading, wait
    load_s, shoot. settle_report.py diffs each against the reference."""
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    runs = sweep_runs(spec["sweep"], spec.get("reference", REFERENCE))
    pre = float(spec.get("pre_s", PRE_S))
    summary["high_res_screenshot_delay"] = unreal.SystemLibrary.get_console_variable_int_value(
        "r.HighResScreenshotDelay")
    for vid, loc, (pitch, yaw) in views:
        (bloc, (bpitch, byaw)) = before[vid]
        for i, (name, (move_s, load_s)) in enumerate(runs):
            rec = {"view": vid, "index": i, "variant": name, "move_s": move_s, "load_s": load_s}
            ues.set_level_viewport_camera_info(unreal.Vector(*bloc), unreal.Rotator(roll=0, pitch=bpitch, yaw=byaw))
            yield _after(pre)
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            ues.set_level_viewport_camera_info(unreal.Vector(*loc), unreal.Rotator(roll=0, pitch=pitch, yaw=yaw))
            yield _frames(move_s, rec, "move_frames")
            t = time.time()
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            rec["loading_s"] = round(time.time() - t, 3)
            yield _frames(load_s, rec, "load_frames")
            yield from _shot(os.path.join(out_dir, f"{vid}--{i}-{slug(name)}.png"), rec)
            summary["shots"].append(rec)
            unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {rec['file'] or 'MISSING'} ({rec['move_frames']} + "
                       f"{rec['load_frames']} frames; loading {rec['loading_s']} s, task {rec['task_s']} s, "
                       f"png {rec['png_s']} s)")


def pass_runs(passes):
    """Passes (#121): [(name, (move_s, load_s))], one a pass: every view shot once in order, as a check shoots them."""
    runs = sweep_runs(passes)[1:-1]
    return [(f"p{i}-{name}", settle) for i, (name, settle) in enumerate(runs)]


def _passes(spec, summary, views, out_dir):
    """Passes (#121): the views in order, once a pass, each pass at its own (move, load) settle, every shot after a cut
    from the view before it, as a check shoots them; the first pass sees each place cold, as a check does. Compared
    with an earlier check's shots of the same level (another session, cold, a check's settle) by settle_report.py."""
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    summary["high_res_screenshot_delay"] = unreal.SystemLibrary.get_console_variable_int_value(
        "r.HighResScreenshotDelay")
    for i, (name, (move_s, load_s)) in enumerate(pass_runs(spec["passes"])):
        for vid, loc, (pitch, yaw) in views:
            rec = {"view": vid, "index": i, "variant": name, "move_s": move_s, "load_s": load_s}
            ues.set_level_viewport_camera_info(unreal.Vector(*loc), unreal.Rotator(roll=0, pitch=pitch, yaw=yaw))
            yield _frames(move_s, rec, "move_frames")
            t = time.time()
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            rec["loading_s"] = round(time.time() - t, 3)
            yield _frames(load_s, rec, "load_frames")
            yield from _shot(os.path.join(out_dir, f"{vid}--{i}-{slug(name)}.png"), rec)
            summary["shots"].append(rec)
            unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {rec['file'] or 'MISSING'} ({rec['move_frames']} + "
                       f"{rec['load_frames']} frames; loading {rec['loading_s']} s, task {rec['task_s']} s, "
                       f"png {rec['png_s']} s)")


def _steps(spec, summary):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    variants = [(v, parse_variant(v)) for v in spec["variants"]]  # fail on a typo before anything loads
    if spec.get("sweep"):
        sweep_runs(spec["sweep"], spec.get("reference", REFERENCE))  # likewise
    if spec.get("passes"):
        pass_runs(spec["passes"])
    path, views, before = _views(spec["level"], spec.get("viewpoints", []), spec.get("cameras", []))
    out_dir = spec["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    yield lambda: not registry.is_loading_assets()
    if not les.load_level(path):
        raise RuntimeError(f"could not load {path}")
    les.editor_set_viewport_realtime(True)
    les.editor_set_game_view(True)
    yield _after(3.0)
    if spec.get("sweep"):
        yield from _sweep(spec, summary, views, before, out_dir)
        return
    if spec.get("passes"):
        yield from _passes(spec, summary, views, out_dir)
        return
    settle = float(spec.get("settle_s", SETTLE_S))
    for vid, loc, (pitch, yaw) in views:
        ues.set_level_viewport_camera_info(unreal.Vector(*loc), unreal.Rotator(roll=0, pitch=pitch, yaw=yaw))
        yield _after(2.0)
        unreal.AutomationLibrary.finish_loading_before_screenshot()
        for i, (name, ops) in enumerate(variants):
            undo = []
            try:
                try:
                    for kind, arg in ops:
                        undo.append(_apply(kind, arg))
                except Exception as exc:  # noqa: BLE001 - e.g. a misspelt property: this variant only, not the rest
                    summary["shots"].append({"view": vid, "index": i, "variant": name, "file": None, "ok": False,
                                             "error": f"{type(exc).__name__}: {exc}"})
                    unreal.log_error(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {exc}")
                    continue
                yield _after(settle)
                file = os.path.join(out_dir, f"{vid}--{i}-{slug(name)}.png")
                since = time.time()
                task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], file)
                deadline = time.time() + SHOT_TIMEOUT_S
                yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
                got = {}
                yield _written(file, since, got)
                found = got["file"]
                summary["shots"].append({"view": vid, "index": i, "variant": name, "file": found, "ok": found is not None})
                unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {found or 'MISSING'}")
            finally:
                for u in reversed(undo):
                    u()


def run(spec_path):
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    spec.setdefault("out_dir", os.path.join(_out_dir(), "experiments", spec.get("name", "experiment")))
    summary = {"spec": spec, "shots": [], "error": None,
               "screen_percentage": pin_screen_percentage()}  # D128.1: as a check shoots; a cvar: variant overrides
    # experiment.ps1 stops the editor timeout_min after starting it; the editor's own limit leaves it 2 for starting up
    limit_s = max(5.0, float(spec.get("timeout_min", 20)) - 2.0) * 60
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
            if time.time() - state["t0"] > limit_s:
                summary["error"] = f"timed out after {limit_s / 60:.0f} minutes"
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
