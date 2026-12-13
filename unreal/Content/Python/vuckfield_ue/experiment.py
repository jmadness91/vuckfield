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
  mat:<text>=<material>  every slot of those components drawn with <material>: a name in MATERIALS (built here, in
                         memory, never saved: #156's water candidates) or an asset path, e.g.
                         mat:/water/StaticMeshes/=slw, mat:/water/StaticMeshes/=/Engine/EngineMaterials/WorldGridMaterial
  plane:<x>,<y>,<z>,<size m>=<material>
                         a flat square of that size (/Engine/BasicShapes/Plane) centred at x, y, z (cm), in <material>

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
from .automation import (SHOT_RES, SHOT_TIMEOUT_S, _after, _level, _out_dir, _written)

SETTLE_S = 8.0  # Lumen re-converges over a few seconds after lighting or visibility changes
# A settle sweep (#121): each shot comes after a cut from the view a check shoots before it, settled there PRE_S as a
# check is (its 2 + 4 s, before #121); REFERENCE (move, load) is shot first and last at each view.
PRE_S = 6.0
REFERENCE = (2.0, 10.0)


_NUMBER = r"-?\d+(?:\.\d+)?"
_MATERIAL = r"[A-Za-z0-9_]+|/[A-Za-z0-9_/.]+"


def parse_variant(text):
    """'hide:crown_+cvar:r.X=0' -> [('hide', 'crown_'), ('cvar', 'r.X=0')]; 'base' -> []."""
    ops = []
    for op in text.split("+"):
        kind, _, arg = op.partition(":")
        if kind == "base" and not arg:
            continue
        target, eq, value = arg.partition("=")
        if (kind not in ("hide", "noshadow", "nodf", "df", "cvar", "prop", "mat", "plane") or not arg
                or (kind in ("cvar", "prop") and not eq)
                or (kind == "prop" and not re.fullmatch(r"[A-Za-z0-9_]+\.[a-z_]+", target))
                or (kind in ("mat", "plane") and not re.fullmatch(_MATERIAL, value))  # also wants the "="
                or (kind == "mat" and not target)
                or (kind == "plane" and not re.fullmatch(",".join([_NUMBER] * 4), target))):
            raise ValueError(f"bad variant op {op!r} (see vuckfield_ue/experiment.py)")
        ops.append((kind, arg))
    return ops


def materials_named(variants):
    """The MATERIALS a list of parsed variants draws with, in first use order (built once, before any view)."""
    out = []
    for ops in variants:
        for kind, arg in ops:
            name = arg.partition("=")[2]
            if kind in ("mat", "plane") and not name.startswith("/") and name not in out:
                if name not in MATERIALS:
                    raise ValueError(f"no experiment material {name!r} (has {sorted(MATERIALS)})")
                out.append(name)
    return out


# #156's spike: water candidates, built in memory under MATERIAL_ROOT and never saved. Coefficients are per metre
# here (Single Layer Water reads them per scene unit, cm: _water() divides by 100). A murky lowland river: a low
# albedo (scattering / extinction), brown-green, and blue absorbed fastest.
MATERIAL_ROOT = "/Game/VuckfieldExperiment"
WATER_N = "/Engine/Functions/Engine_MaterialFunctions02/ExampleContent/Textures/water_n"
MURKY_ALBEDO = (0.12, 0.11, 0.07)
MURKY_COLOUR = (0.035, 0.032, 0.02)  # the opaque and translucent candidates' base colour
MATERIALS = {
    # name: (blend, shading, {settings}); "extinction" per metre (Single Layer Water), "ripples" a flowing normal
    "slw": ("opaque", "water", {"extinction": (3.0, 3.0, 3.5), "ripples": True}),
    "slw_murky": ("opaque", "water", {"extinction": (20.0, 20.0, 24.0), "ripples": True}),
    "slw_flat": ("opaque", "water", {"extinction": (3.0, 3.0, 3.5), "ripples": False}),
    "translucent": ("translucent", "lit", {"opacity": 0.85, "ripples": True}),
    "opaque": ("opaque", "lit", {"ripples": True}),
}


def _new_material(name):
    lib = unreal.EditorAssetLibrary
    path = f"{MATERIAL_ROOT}/M_{name}"
    if lib.does_asset_exist(path):
        mat = lib.load_asset(path)
        unreal.MaterialEditingLibrary.delete_all_material_expressions(mat)
        return mat
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(f"M_{name}", MATERIAL_ROOT, unreal.Material,
                                                                   unreal.MaterialFactoryNew())


def _node(mat, cls, x, y, **props):
    n = unreal.MaterialEditingLibrary.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        n.set_editor_property(k, v)
    return n


def _link(a, a_out, b, b_in):
    if not unreal.MaterialEditingLibrary.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f"could not connect {a.get_name()} {a_out or '(out)'} to {b.get_name()} {b_in or '(in)'}")


def _out(node, out, prop):
    if not unreal.MaterialEditingLibrary.connect_material_property(node, out, getattr(unreal.MaterialProperty, prop)):
        raise RuntimeError(f"could not connect {node.get_name()} to {prop}")


def _ripples(mat, tile_m=4.0, flow_m_s=(0.3, 0.0), cycle_s=2.0, strength=0.6):
    """A flowing world-space normal (the water mesh has no UVs, so no tangents): the water normal map at world XY /
    tile_m, in two phases half a cycle apart, each panned along flow_m_s and faded out as it jumps back (the flowmap
    technique #156 plans, with one flow for the whole surface); strength flattens it towards straight up."""
    m, X = unreal, -2400
    tex = unreal.load_asset(WATER_N)
    if tex is None:
        raise RuntimeError(f"no {WATER_N}")
    normal = tex.get_editor_property("compression_settings") == m.TextureCompressionSettings.TC_NORMALMAP
    wp = _node(mat, m.MaterialExpressionWorldPosition, X, 0)
    xy = _node(mat, m.MaterialExpressionComponentMask, X + 200, 0, r=True, g=True, b=False, a=False)
    uv = _node(mat, m.MaterialExpressionMultiply, X + 400, 0, const_b=1.0 / (tile_m * 100.0))
    t = _node(mat, m.MaterialExpressionTime, X, 300)
    tc = _node(mat, m.MaterialExpressionMultiply, X + 200, 300, const_b=1.0 / cycle_s)
    p0 = _node(mat, m.MaterialExpressionFrac, X + 400, 250)
    half = _node(mat, m.MaterialExpressionAdd, X + 400, 350, const_b=0.5)
    p1 = _node(mat, m.MaterialExpressionFrac, X + 600, 350)
    per_cycle = _node(mat, m.MaterialExpressionConstant2Vector, X + 400, 500,
                      r=flow_m_s[0] * cycle_s / tile_m, g=flow_m_s[1] * cycle_s / tile_m)
    _link(wp, "", xy, "")
    _link(xy, "", uv, "A")
    _link(t, "", tc, "A")
    _link(tc, "", p0, "")
    _link(tc, "", half, "A")
    _link(half, "", p1, "")
    samples = []
    for k, (phase, y) in enumerate(((p0, 0), (p1, 250))):
        off = _node(mat, m.MaterialExpressionMultiply, X + 800, y + 100)
        at = _node(mat, m.MaterialExpressionSubtract, X + 1000, y)
        _link(per_cycle, "", off, "A")
        _link(phase, "", off, "B")
        _link(uv, "", at, "A")
        _link(off, "", at, "B")
        if k:  # the second phase samples elsewhere in the map, so the two never line up
            shifted = _node(mat, m.MaterialExpressionAdd, X + 1100, y + 60, const_b=0.5)
            _link(at, "", shifted, "A")
            at = shifted
        s = _node(mat, m.MaterialExpressionTextureSample, X + 1250, y, texture=tex,
                  sampler_type=m.MaterialSamplerType.SAMPLERTYPE_NORMAL if normal else
                  m.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
        _link(at, "", s, "UVs")
        samples.append(s)
    twice = _node(mat, m.MaterialExpressionMultiply, X + 800, 600, const_b=2.0)
    centred = _node(mat, m.MaterialExpressionSubtract, X + 1000, 600, const_b=1.0)
    weight = _node(mat, m.MaterialExpressionAbs, X + 1200, 600)
    _link(p0, "", twice, "A")
    _link(twice, "", centred, "A")
    _link(centred, "", weight, "")
    mix = _node(mat, m.MaterialExpressionLinearInterpolate, X + 1500, 100)
    _link(samples[0], "RGB", mix, "A")
    _link(samples[1], "RGB", mix, "B")
    _link(weight, "", mix, "Alpha")
    if not normal:  # a colour-compressed map holds 0..1: unpack to -1..1
        unpacked = _node(mat, m.MaterialExpressionMultiply, X + 1650, 100, const_b=2.0)
        shifted = _node(mat, m.MaterialExpressionSubtract, X + 1800, 100, const_b=1.0)
        _link(mix, "", unpacked, "A")
        _link(unpacked, "", shifted, "A")
        mix = shifted
    up = _node(mat, m.MaterialExpressionConstant3Vector, X + 1800, 300, constant=m.LinearColor(0.0, 0.0, 1.0, 1.0))
    flat = _node(mat, m.MaterialExpressionLinearInterpolate, X + 2000, 100, const_alpha=strength)
    _link(up, "", flat, "A")
    _link(mix, "", flat, "B")
    mat.set_editor_property("tangent_space_normal", False)
    _out(flat, "", "MP_NORMAL")
    return {"normal_map": WATER_N, "normal_compressed": normal, "tile_m": tile_m, "flow_m_s": list(flow_m_s),
            "cycle_s": cycle_s, "strength": strength}


def water_coefficients(extinction_per_m, albedo=MURKY_ALBEDO):
    """Single Layer Water's (scattering, absorption) per cm from an extinction per metre and an albedo (the share of
    extinction that scatters): scattering + absorption = extinction."""
    scattering = [a * e / 100.0 for a, e in zip(albedo, extinction_per_m)]
    return scattering, [e / 100.0 - s for e, s in zip(extinction_per_m, scattering)]


def _constant(mat, value, x, y):
    if isinstance(value, (tuple, list)):
        return _node(mat, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*value, 1.0))
    return _node(mat, unreal.MaterialExpressionConstant, x, y, r=float(value))


def build_material(name):
    """MATERIALS[name], built in memory (never saved), compiled; returns (material, what it is, for the summary)."""
    blend, shading, settings = MATERIALS[name]
    m, mel = unreal, unreal.MaterialEditingLibrary
    mat = _new_material(name)
    info = {"name": name, "path": mat.get_path_name(), "blend": blend, "shading": shading}
    mat.set_editor_property("blend_mode", m.BlendMode.BLEND_TRANSLUCENT if blend == "translucent" else
                            m.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", m.MaterialShadingModel.MSM_SINGLE_LAYER_WATER if shading == "water" else
                            m.MaterialShadingModel.MSM_DEFAULT_LIT)
    _out(_constant(mat, 0.255, -300, 100), "", "MP_SPECULAR")  # F0 0.02, water's
    _out(_constant(mat, 0.05, -300, 200), "", "MP_ROUGHNESS")
    if shading == "water":
        scattering, absorption = water_coefficients(settings["extinction"])
        _out(_constant(mat, (0.0, 0.0, 0.0), -300, 0), "", "MP_BASE_COLOR")
        _out(_constant(mat, 0.0, -300, 300), "", "MP_OPACITY")  # no top layer (foam): the water is all visible
        water = _node(mat, m.MaterialExpressionSingleLayerWaterMaterialOutput, 300, 600)
        _link(_constant(mat, tuple(scattering), 0, 500), "", water, "ScatteringCoefficients")
        _link(_constant(mat, tuple(absorption), 0, 650), "", water, "AbsorptionCoefficients")
        _link(_constant(mat, 0.1, 0, 800), "", water, "PhaseG")
        info.update(scattering_per_cm=scattering, absorption_per_cm=absorption)
    else:
        _out(_constant(mat, MURKY_COLOUR, -300, 0), "", "MP_BASE_COLOR")
        if blend == "translucent":
            mat.set_editor_property("translucency_lighting_mode",
                                    m.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
            mat.set_editor_property("allow_front_layer_translucency", True)
            _out(_constant(mat, settings["opacity"], -300, 300), "", "MP_OPACITY")
            info["opacity"] = settings["opacity"]
    if settings.get("ripples"):
        info["ripples"] = _ripples(mat)
    info["compile_errors"] = [str(e) for e in mel.recompile_material(mat)]  # on the editor's shader platform
    return mat, info


def material_stats(mat):
    """What the compiled material costs (0 instructions: it did not compile) and the shader types it holds (a water
    material's base pass is its own), for the summary."""
    mel = unreal.MaterialEditingLibrary
    s = mel.get_statistics(mat)
    out = {k: s.get_editor_property(k) for k in ("num_pixel_shader_instructions", "num_vertex_shader_instructions",
                                                 "num_pixel_texture_samples")}
    types = sorted({str(d.get_editor_property("shader_type_name")) for d in mel.list_shaders(mat)})
    out["shaders"] = len(types)
    out["water_shader_types"] = [t for t in types if "water" in t.lower()]
    out["base_pass_types"] = [t for t in types if "basepass" in t.lower()][:12]
    return out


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


_BUILT = {}  # MATERIALS name -> material, built once a session (the level load's garbage collection is behind us)


def _material(name):
    if name.startswith("/"):
        mat = unreal.load_asset(name)
        if mat is None:
            raise RuntimeError(f"no material {name}")
        return mat
    return _BUILT[name]


def _mat(arg):
    text, _, name = arg.partition("=")
    mat = _material(name)
    comps = _components(text)
    old = [[c.get_material(i) for i in range(c.get_num_materials())] for c in comps]
    for c, slots in zip(comps, old):
        for i in range(len(slots)):
            c.set_material(i, mat)
    unreal.log(f"VUCKFIELD EXPERIMENT mat: {sum(map(len, old))} slots of {len(comps)} components on {name}")
    return lambda: [c.set_material(i, m) for c, slots in zip(comps, old) for i, m in enumerate(slots)]


def _plane(arg):
    where, _, name = arg.partition("=")
    x, y, z, size_m = (float(v) for v in where.split(","))
    mesh = unreal.load_asset("/Engine/BasicShapes/Plane")  # 100 cm square, facing up
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, z), unreal.Rotator(0, 0, 0))
    comp = actor.get_editor_property("static_mesh_component")
    comp.set_mobility(unreal.ComponentMobility.MOVABLE)
    comp.set_static_mesh(mesh)
    comp.set_material(0, _material(name))
    actor.set_actor_scale3d(unreal.Vector(size_m, size_m, 1.0))
    unreal.log(f"VUCKFIELD EXPERIMENT plane: {size_m} m at {x}, {y}, {z} in {name}")
    return lambda: eas.destroy_actor(actor)


def _apply(kind, arg):
    """Apply one op, through runtime setters where there are any (prop: the editor's own); return its undo."""
    if kind == "prop":
        return _prop(arg)
    if kind == "mat":
        return _mat(arg)
    if kind == "plane":
        return _plane(arg)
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
    needed = materials_named([ops for _, ops in variants])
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
    if needed:  # after the level load: its garbage collection would take materials nothing saved or references
        summary["materials"] = []
        summary["cvars"] = {n: unreal.SystemLibrary.get_console_variable_int_value(n) for n in (
            "r.Water.SingleLayer", "r.Water.SingleLayer.Reflection",
            "r.Lumen.TranslucencyReflections.FrontLayer.Enable")}
        for name in needed:
            try:
                _BUILT[name], info = build_material(name)
            except Exception as exc:  # noqa: BLE001 - this material's variants are not shot (no _BUILT entry); the rest are
                info = {"name": name, "error": f"{type(exc).__name__}: {exc}"}
                unreal.log_error(f"VUCKFIELD EXPERIMENT material {name}: {traceback.format_exc()}")
            summary["materials"].append(info)
        unreal.AutomationLibrary.finish_loading_before_screenshot()  # compiles their shaders before any shot
        for info in summary["materials"]:
            if info["name"] in _BUILT:
                try:
                    info["stats"] = material_stats(_BUILT[info["name"]])
                except Exception as exc:  # noqa: BLE001 - a statistic we could not read; the shots still answer
                    info["stats_error"] = f"{type(exc).__name__}: {exc}"
            unreal.log(f"VUCKFIELD EXPERIMENT material {info['name']}: {info}")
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
                if any(kind in ("mat", "plane") for kind, _ in ops):  # a new mesh and material pair: its shaders
                    unreal.AutomationLibrary.finish_loading_before_screenshot()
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
    summary = {"spec": spec, "shots": [], "error": None}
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
