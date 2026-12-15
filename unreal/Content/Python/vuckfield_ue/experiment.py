"""Controlled experiments: shoot the same views under several variants in ONE already-built level.

Lesson 2026-12-07: one full build per lighting guess costs 25 minutes; variants shot in one level cost minutes,
and before/after pairs from the same frame are what a fix is judged on. Started by unreal/Scripts/experiment.ps1,
which writes the spec; nothing is rebuilt or saved, only screenshots and a summary are written (but for -Reload,
#185, which saves the region level it tests).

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
  glb:<region>/<key>     that file of the region's current build, imported afresh (never saved), drawn in place of
                         the level's meshes of it, e.g. glb:town-centre/water (#156: a flow built after the level)
  pcg:<text>=<preset>    #159's prototype: a PCG graph (PCG_PRESETS, built in memory) generated at runtime around the
                         editor camera on the owners of those components, e.g. pcg:/terrain/StaticMeshes/=grass; the
                         shot waits until the instances stop changing (summary: seconds, frames, instances)

Every shot records the frames its settle took (settle_frames): frames / settle_s is the variant's frame rate.

A settle sweep (spec "sweep": [[move_s, load_s], ...], #121) shoots no variants: at each view, the reference
(spec "reference", REFERENCE) first and last and each pair between, every shot after a cut from the view a check
shoots before it; frames waited, loading and PNG times go in the summary. unreal/Scripts/settle_report.py reads it.
"""
import json
import math
import os
import re
import shutil
import time
import traceback

import unreal

from . import (_asset_name, _load_manifest, _regions_build_dir, _world_manifest, materials, query_state,
               set_query_state, solid_to_queries, solid_to_queries_alone, water, world_level_path)
from . import devtools
from .automation import (QUIET_LEVEL, SHOT_RES, SHOT_TIMEOUT_S, _after, _level, _out_dir, _walk_level, _written,
                         pin_screen_percentage)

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
        if (kind not in ("hide", "noshadow", "nodf", "df", "cvar", "prop", "mat", "plane", "pcg", "glb") or not arg
                or (kind == "glb" and not re.fullmatch(r"[a-z0-9-]+/[a-z0-9_]+", arg))
                or (kind in ("cvar", "prop") and not eq)
                or (kind == "prop" and not re.fullmatch(r"[A-Za-z0-9_]+\.[a-z_]+", target))
                or (kind in ("mat", "plane") and not re.fullmatch(_MATERIAL, value))  # also wants the "="
                or (kind == "pcg" and not re.fullmatch(r"[A-Za-z0-9_]+", value))  # likewise
                or (kind in ("mat", "pcg") and not target)
                or (kind == "plane" and not re.fullmatch(",".join([_NUMBER] * 4), target))):
            raise ValueError(f"bad variant op {op!r} (see vuckfield_ue/experiment.py)")
        ops.append((kind, arg))
    return ops


def materials_named(variants):
    """The MATERIALS a list of parsed variants draws with (a PCG preset's too), in first use order (built once,
    before any view); an unknown material or preset is refused before anything loads."""
    out = []
    for ops in variants:
        for kind, arg in ops:
            name = arg.partition("=")[2]
            if kind == "pcg":
                if name not in PCG_PRESETS:
                    raise ValueError(f"no PCG preset {name!r} (has {sorted(PCG_PRESETS)})")
                name = PCG_PRESETS[name]["material"]
            elif kind not in ("mat", "plane") or name.startswith("/"):
                continue
            if name not in out:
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
    # #159: a stand-in tuft card (a flat green both sides) until textures' or a Fab pack's tuft mesh exists
    "grass_card": ("opaque", "lit", {"colour": (0.05, 0.11, 0.02), "roughness": 0.8, "two_sided": True}),
    # #156 step 4: the importer's own M_Water (vuckfield_ue.water), built here under MATERIAL_ROOT, never saved
    "m_water": ("opaque", "water", {"module": True, "extinction": water.EXTINCTION_PER_M}),
    # #156: how the material reads COLOR_0's blue, unlit: red above PROBE_CUTS[0], green above [1], blue below. A
    # river's 0.4 m/s is green if read as written, red if read as sRGB-encoded (0.665); still water's 0 is blue
    "vcolor_probe": ("opaque", "unlit", {"probe": True}),
}
PROBE_CUTS = (0.53, 0.2)


def _new_material(name):
    lib = unreal.EditorAssetLibrary
    path = f"{MATERIAL_ROOT}/M_{name}"
    if lib.does_asset_exist(path):
        mat = lib.load_asset(path)
        materials.clear(mat, unreal.MaterialEditingLibrary)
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


def probe_colour(blue, cuts=PROBE_CUTS):
    """What vcolor_probe draws for a vertex colour's blue as the material reads it."""
    return (1.0, 0.0, 0.0) if blue > cuts[0] else (0.0, 1.0, 0.0) if blue > cuts[1] else (0.0, 0.0, 1.0)


def _probe(mat, name):
    """vcolor_probe: unlit, emissive probe_colour(VertexColor.b) (two If nodes)."""
    m, mel = unreal, unreal.MaterialEditingLibrary
    mat.set_editor_property("blend_mode", m.BlendMode.BLEND_OPAQUE)
    vc = _node(mat, m.MaterialExpressionVertexColor, -1200, 0)
    low = _node(mat, m.MaterialExpressionIf, -600, 200)
    high = _node(mat, m.MaterialExpressionIf, -300, 0)
    for node, cut, above, below in ((low, PROBE_CUTS[1], (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                    (high, PROBE_CUTS[0], (1.0, 0.0, 0.0), None)):
        _link(vc, "B", node, "A")
        _link(_node(mat, m.MaterialExpressionConstant, -900, 300, r=cut), "", node, "B")
        # the If's pins go by their short names (UE 5.8 MaterialGraphNode.cpp GetShortenPinName), not the properties'
        _link(_constant(mat, above, -900, 400), "", node, "A > B")
        _link(low if below is None else _constant(mat, below, -900, 500), "", node, "A < B")
    _out(high, "", "MP_EMISSIVE_COLOR")
    mat.set_editor_property("shading_model", m.MaterialShadingModel.MSM_UNLIT)
    return {"name": name, "path": mat.get_path_name(), "blend": "opaque", "shading": "unlit", "cuts": list(PROBE_CUTS),
            "compile_errors": [str(e) for e in mel.recompile_material(mat)]}


def build_material(name):
    """MATERIALS[name], built in memory (never saved), compiled; returns (material, what it is, for the summary)."""
    blend, shading, settings = MATERIALS[name]
    m, mel = unreal, unreal.MaterialEditingLibrary
    if settings.get("module"):
        mat, info = water.build(f"{MATERIAL_ROOT}/M_{name}", save=False)
        return mat, {"name": name, "blend": blend, "shading": shading, "compile_errors": [], **info}
    mat = _new_material(name)
    if settings.get("probe"):
        return mat, _probe(mat, name)
    info = {"name": name, "path": mat.get_path_name(), "blend": blend, "shading": shading}
    mat.set_editor_property("blend_mode", m.BlendMode.BLEND_TRANSLUCENT if blend == "translucent" else
                            m.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", m.MaterialShadingModel.MSM_SINGLE_LAYER_WATER if shading == "water" else
                            m.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", bool(settings.get("two_sided")))
    mat.set_editor_property("used_with_instanced_static_meshes", True)  # PCG's spawner draws instances
    _out(_constant(mat, 0.255, -300, 100), "", "MP_SPECULAR")  # F0 0.02, water's
    _out(_constant(mat, settings.get("roughness", 0.05), -300, 200), "", "MP_ROUGHNESS")
    if shading == "water":
        scattering, absorption = water_coefficients(settings["extinction"])
        _out(_constant(mat, (0.0, 0.0, 0.0), -300, 0), "", "MP_BASE_COLOR")
        _out(_constant(mat, 0.0, -300, 300), "", "MP_OPACITY")  # no top layer (foam): the water is all visible
        slw = _node(mat, m.MaterialExpressionSingleLayerWaterMaterialOutput, 300, 600)
        _link(_constant(mat, tuple(scattering), 0, 500), "", slw, "ScatteringCoefficients")
        _link(_constant(mat, tuple(absorption), 0, 650), "", slw, "AbsorptionCoefficients")
        _link(_constant(mat, 0.1, 0, 800), "", slw, "PhaseG")
        info.update(scattering_per_cm=scattering, absorption_per_cm=absorption)
    else:
        _out(_constant(mat, settings.get("colour", MURKY_COLOUR), -300, 0), "", "MP_BASE_COLOR")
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


# #159's prototype: grass generated at runtime near the viewer. The graph (World Ray Hit Query -> Surface Sampler ->
# [Filter Attribute Elements] -> Transform Points -> Static Mesh Spawner) is built in memory under MATERIAL_ROOT and
# never saved; its first rays hit only actors tagged GROUND_TAG (the terrain the op names), so roofs and bridges catch
# none. D159.3 (option b): a second ray over each point, with no tag filter, keeps the point only when its first hit is
# the ground it was sampled on, so nothing drawn with collision over the ground (a path, a step, a car, a wall, a hedge)
# grows grass. Not yet: the density from the terrain's TEXCOORD_1 (D159.1), so the cards are even over the open ground.
GROUND_TAG = "VuckfieldGround"
CARD_MESH = "/Engine/BasicShapes/Plane"  # 1 m square, facing up, centred: a stand-in tuft card
PCG_PRESETS = {
    # name: points per square metre, card (width, height) m, instances culled past cull_m, material (MATERIALS),
    # drop_drawn: the second ray (D159.3) on
    "grass": {"per_m2": 4.0, "card_m": (0.15, 0.3), "cull_m": 60.0, "material": "grass_card", "drop_drawn": True},
    "grass_dense": {"per_m2": 16.0, "card_m": (0.15, 0.3), "cull_m": 60.0, "material": "grass_card",
                    "drop_drawn": True},
    # the prototype's graph, without the second ray: what (b) drops, counted against "grass"
    "grass_any": {"per_m2": 4.0, "card_m": (0.15, 0.3), "cull_m": 60.0, "material": "grass_card", "drop_drawn": False},
}
# The graph's rays: straight down over each point from RAY_TOP_CM, RAY_LENGTH_CM long, in level cm (z is metres above
# Ordnance Datum x 100, D2; the town lies at about 20-100 m OD). Not the default (the owner's bounds, top to bottom):
# its top is the terrain's own highest point, below a roof or a crown on the town's highest ground.
RAY_TOP_CM = 50000.0
RAY_LENGTH_CM = 60000.0
# Both rays name the actor each hit (the hit's ActorReference attribute, PCGWorldQueryHelpers): a point is kept when
# its unfiltered ray's first hit is the actor its ground ray hit. A filter, not a comparison of heights: the two rays
# run through points a float's width apart, so on a slope their heights differ in the last bits.
HIT_ACTOR = "ActorReference"
FILTER_PINS = {"in": "In", "filter": "Filter", "kept": "InsideFilter"}  # PCGAttributeFilter.h, PCGCommon.cpp


def ray_query(tag=None):
    """One of the graph's two rays as {query property: value} (PCGWorldRayHitQueryParams): down from RAY_TOP_CM, never
    stopped by the graph's own cards, each hit naming its actor; tag: only actors carrying it are hit (the ground)."""
    q = {"override_default_params": True, "ray_origin": (0.0, 0.0, RAY_TOP_CM), "ray_direction": (0.0, 0.0, -1.0),
         "ray_length": RAY_LENGTH_CM, "ignore_pcg_hits": True, "get_reference_to_actor_hit": True,
         "actor_tag_filter": "REQUIRE" if tag else "NONE"}
    if tag:
        q["actor_tags_list"] = tag
    return q


def graph_edges(drop_drawn):
    """The graph's edges, (from node, its pin, to node, its pin), by node name: ground (the tagged ray), sample, drawn
    (the untagged ray), keep (the filter), cards, spawn."""
    if not drop_drawn:
        return [("ground", "Out", "sample", "Surface"), ("sample", "Out", "cards", "In"), ("cards", "Out", "spawn", "In")]
    return [("ground", "Out", "sample", "Surface"), ("sample", "Out", "keep", FILTER_PINS["in"]),
            ("drawn", "Out", "keep", FILTER_PINS["filter"]), ("keep", FILTER_PINS["kept"], "cards", "In"),
            ("cards", "Out", "spawn", "In")]
PCG_STABLE_S = 2.0  # generation is done when the instance count has not changed for this long...
PCG_TIMEOUT_S = 90.0  # ...or after this (recorded as timed out)


FEET_MAX = 100000  # cards whose foot a shot checks, spread evenly over all of them (16 a m² spawns ~370,000)
FOOT_CM = 5.0  # a card stands on the ground when the first hit straight down over it is the ground within this
UNDER_CM = 30.0  # ...and over what is drawn when that lies within this under its foot (the ground through the paving)


def foot_on(hit, foot_z):
    """What a card stands on. hit: the first thing straight down over its foot, (is the ground, z cm, its file key,
    ...), or None. "ground" when it is the ground within FOOT_CM of the foot; else the file key (roads, buildings,
    hedges, water, ...), "ground-off" for the ground at another height, "nothing" for no hit."""
    if hit is None:
        return "nothing"
    ground, z, key = hit[:3]
    if ground:
        return "ground" if abs(z - foot_z) <= FOOT_CM else "ground-off"
    return key


def file_key(mesh_path):
    """The region file a mesh was imported from, by its asset path (`/Game/Vuckfield/Regions/<region>/<key>/<hash>/
    ...`: roads, buildings, hedges, ...), "surround" for the world's surround, else the path's last part."""
    found = re.search(r"/Regions/[^/]+/([^/]+)/", mesh_path or "")
    if found:
        return found.group(1)
    if "/World/surround" in (mesh_path or ""):
        return "surround"
    return (mesh_path or "?").rsplit("/", 1)[-1].split(".")[0]


def card_ranges(card_m, jitter=0.25):
    """Transform Points' ranges for a stand-in card on CARD_MESH: stood up (roll 90 turns its Y into Z), any yaw,
    width x height card_m, each scaled within +-jitter, raised so even the shortest card's foot is at the ground (a
    taller one's sinks in: none floats). Absolute rotation, scale and offset (world space)."""
    w, h = card_m
    lo, hi = 1.0 - jitter, 1.0 + jitter
    lift = h * lo * 50.0  # half the shortest card's height, in cm
    return {"rotation_min": {"roll": 90.0, "pitch": 0.0, "yaw": 0.0},
            "rotation_max": {"roll": 90.0, "pitch": 0.0, "yaw": 360.0},
            "scale_min": (w * lo, h * lo, 1.0), "scale_max": (w * hi, h * hi, 1.0),
            "offset_min": (0.0, 0.0, lift), "offset_max": (0.0, 0.0, lift)}


def sampler_extent_cm(per_m2, share=0.1):
    """The Surface Sampler's point extents (cm, each axis) for per_m2 points a square metre, jittered. The sampler
    (UE 5.8, PCGSurfaceSampler.cpp) lays a grid whose cell side is max(100 / sqrt(per_m2), 2 x extent) cm and puts one
    point in each cell, anywhere within cell - 2 x extent when looseness is 1. Its default extent, 50 cm, caps every
    density at 1 a square metre on an exact 1 m grid (#159's first run: 4 and 16 drew the same 22,528 cards in rows).
    A tenth of the cell keeps the density asked for and lets each point wander over 80 % of its cell."""
    return share * 100.0 / math.sqrt(per_m2)


def settled(count, rec, timeout_s=PCG_TIMEOUT_S, stable_s=PCG_STABLE_S, poll_s=0.5, clock=time.time):
    """A wait polled once a tick: done when count() is above 0 and has not changed for stable_s, or after
    timeout_s. Python gets no 'generated' signal from runtime PCG, so the instances it spawned are counted every
    poll_s. rec gets pcg_frames (ticks waited), pcg_instances (the last count), pcg_s (when the count last changed:
    how long generation took), pcg_timed_out."""
    start = clock()
    state = {"next": start, "n": None, "since": start}
    rec.update(pcg_frames=0, pcg_instances=0, pcg_s=0.0, pcg_timed_out=False)

    def done():
        now = clock()
        rec["pcg_frames"] += 1
        if now < state["next"]:
            return False
        state["next"] = now + poll_s
        n = count()
        if n != state["n"]:
            state["n"], state["since"] = n, now
        rec["pcg_instances"], rec["pcg_s"] = n, round(state["since"] - start, 3)
        if n > 0 and now - state["since"] >= stable_s:
            return True
        if now - start >= timeout_s:
            rec["pcg_timed_out"] = True
            return True
        return False
    return done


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


def _glb(arg):
    """glb:<region>/<file key>: that file of the region's current build, imported afresh under MATERIAL_ROOT (never
    saved), drawn by the level's components of that region's file in place of their meshes, matched by mesh name
    (#156: water.glb's COLOR_0 flow, built after the level was). Undo puts the level's own meshes back."""
    region, key = arg.split("/")
    info = _load_manifest(region)["files"].get(key)
    if info is None:
        raise RuntimeError(f"{region}'s manifest has no file {key!r}")
    task = unreal.AssetImportTask()
    for k, v in {"filename": os.path.join(_regions_build_dir(), region, info["file"]), "automated": True,
                 "destination_path": f"{MATERIAL_ROOT}/glb/{_asset_name(region)}/{key}", "replace_existing": True,
                 "save": False}.items():
        task.set_editor_property(k, v)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    new = {o.get_name(): o for o in task.get_objects() if isinstance(o, unreal.StaticMesh)}
    comps = [c for c in _components(f"/Regions/{_asset_name(region)}/{key}/")]
    old = [c.get_editor_property("static_mesh") for c in comps]
    missing = sorted({m.get_name() for m in old} - set(new))
    if missing:
        raise RuntimeError(f"glb:{arg}: the new import has no mesh {missing[:3]} (has {sorted(new)[:3]})")
    for c, m in zip(comps, old):
        c.set_static_mesh(new[m.get_name()])
    unreal.log(f"VUCKFIELD EXPERIMENT glb: {len(comps)} components of {region}'s {key} on {len(new)} new meshes")
    return lambda: [c.set_static_mesh(m) for c, m in zip(comps, old)]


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


_PCG = {}  # preset -> (graph, info), built once a session
_PCG_LAST = {}  # what the pcg op applied last set up, for its shot's record


def _set(obj, **props):
    for k, v in props.items():
        obj.set_editor_property(k, v)


def _ray(node_settings, tag=None):
    """Set a World Ray Hit Query node's query to ray_query(tag)."""
    m = unreal
    q = node_settings.get_editor_property("query_params")  # a copy: edit it, then set it back
    for k, v in ray_query(tag).items():
        if k == "actor_tag_filter":
            v = getattr(m.PCGWorldQueryFilter, v)
        elif isinstance(v, tuple):
            v = m.Vector(*v)
        q.set_editor_property(k, v)
    node_settings.set_editor_property("query_params", q)


def _selector(name):
    s = unreal.PCGAttributePropertyInputSelector()
    s.set_attribute_name(name)
    return s


def _pcg_graph(name):
    """PCG_PRESETS[name] as a graph in memory (never saved): ray hits on GROUND_TAG -> surface points -> (with
    drop_drawn) only those whose unfiltered ray first hits that ground -> stood-up cards -> instances that nothing
    collides with. Hierarchical, on the 32 m grid, so it generates per cell within the graph's default runtime radius
    (twice the grid: 64 m) of a generation source. Returns (graph, info)."""
    if name in _PCG:
        return _PCG[name]
    p, m = PCG_PRESETS[name], unreal
    path = f"{MATERIAL_ROOT}/PCG_{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):  # an earlier run's, if one was ever saved: start it afresh
        g = unreal.EditorAssetLibrary.load_asset(path)
        keep = (g.get_input_node(), g.get_output_node())
        for n in list(g.get_editor_property("nodes")):
            if n not in keep:
                g.remove_node(n)
    else:
        g = unreal.AssetToolsHelpers.get_asset_tools().create_asset(f"PCG_{name}", MATERIAL_ROOT, m.PCGGraph,
                                                                    m.PCGGraphFactory())
    _set(g, use_hierarchical_generation=True, hi_gen_grid_size=m.PCGHiGenGrid.GRID32)
    nodes = {}
    nodes["ground"], ground = g.add_node_of_type(m.PCGWorldRayHitSettings)
    _ray(ground, GROUND_TAG)
    nodes["sample"], sample = g.add_node_of_type(m.PCGSurfaceSamplerSettings)
    extent = sampler_extent_cm(p["per_m2"])
    _set(sample, points_per_squared_meter=p["per_m2"], point_extents=m.Vector(extent, extent, extent), looseness=1.0)
    if p["drop_drawn"]:
        nodes["drawn"], drawn = g.add_node_of_type(m.PCGWorldRayHitSettings)
        _ray(drawn)
        nodes["keep"], keep = g.add_node_of_type(m.PCGAttributeFilteringSettings)
        _set(keep, operator=m.PCGAttributeFilterOperator.EQUAL, target_attribute=_selector(HIT_ACTOR),
             use_constant_threshold=False, threshold_attribute=_selector(HIT_ACTOR), use_spatial_query=True)
    nodes["cards"], cards = g.add_node_of_type(m.PCGTransformPointsSettings)
    r = card_ranges(p["card_m"])
    _set(cards, absolute_rotation=True, absolute_scale=True, absolute_offset=True, uniform_scale=False,
         rotation_min=m.Rotator(**r["rotation_min"]), rotation_max=m.Rotator(**r["rotation_max"]),
         scale_min=m.Vector(*r["scale_min"]), scale_max=m.Vector(*r["scale_max"]),
         offset_min=m.Vector(*r["offset_min"]), offset_max=m.Vector(*r["offset_max"]))
    nodes["spawn"], spawn = g.add_node_of_type(m.PCGStaticMeshSpawnerSettings)
    mesh = unreal.load_asset(CARD_MESH)
    d = m.PCGSoftISMComponentDescriptor()
    body = d.get_editor_property("body_instance")  # the walker and every trace pass through grass
    _set(body, collision_profile_name="NoCollision", collision_enabled=m.CollisionEnabled.NO_COLLISION)
    _set(d, static_mesh=mesh, override_materials=[_material(p["material"])], cast_shadow=False,
         instance_end_cull_distance=int(p["cull_m"] * 100), use_default_collision=False, body_instance=body)
    entry = m.PCGMeshSelectorWeightedEntry(weight=1)
    entry.set_editor_property("descriptor", d)
    spawn.get_editor_property("mesh_selector_parameters").set_editor_property("mesh_entries", [entry])
    want = graph_edges(p["drop_drawn"])
    for a, out_pin, b, in_pin in want:
        g.add_edge(nodes[a], out_pin, nodes[b], in_pin)
    edges = len(g.get_all_edges())  # add_edge returns its target even when a pin name is wrong (it only logs)
    if edges != len(want):
        raise RuntimeError(f"PCG_{name}: {edges} of {len(want)} edges connected")
    g.force_notification_for_editor()
    info = {"preset": name, **p, "graph": g.get_path_name(), "edges": edges, "card": r, "extent_cm": extent,
            "grid": str(g.get_editor_property("hi_gen_grid_size"))}
    _PCG[name] = (g, info)
    return _PCG[name]


def _card_components():
    """[(holder actor, instanced component)] of the stand-in card in the level (the spawner's, on the runtime partition
    actors)."""
    out = []
    for a in unreal.GameplayStatics.get_all_actors_of_class(_world(), unreal.Actor):
        for c in a.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh = c.get_editor_property("static_mesh")
            if mesh is not None and mesh.get_path_name().startswith(CARD_MESH):
                out.append((a, c))
    return out


def _pcg_instances():
    """Instances of the stand-in card in the level, and how many partition actors hold them."""
    comps = _card_components()
    return sum(c.get_instance_count() for _, c in comps), len({a.get_path_name() for a, _ in comps})


def _water_components():
    """The level's water (the files the manifest draws without collision for the walker: their meshes' paths hold
    /water/), [] if it has none."""
    try:
        return _components("/water/")
    except RuntimeError:
        return []


def _collision_read(comp):
    """What a component's collision reads: its owner's label, query_state, use_default_collision, the profile."""
    return {"actor": comp.get_owner().get_actor_label(), "state": str(query_state(comp)),
            "use_default_collision": comp.get_editor_property("use_default_collision"),
            "profile": str(comp.get_collision_profile_name()), "solid_to_queries_alone": solid_to_queries_alone(comp)}


def _reload(path, control, summary):
    """#185: does a collision the importer sets survive the level's save and load? Reads the water as the level loads,
    sets it as the importer does (solid_to_queries) and a control mesh (the first whose path holds `control`) as the
    importer did before (NO_COLLISION alone, its mesh's profile kept), saves the level, loads the quiet level, then the
    level again, and reads both again: in the editor's world, and in Play's (what the walker meets). PASS: the water
    solid to queries alone after the load and in Play; the control is evidence either way (summary "reload").
    The level is saved: a region level, which a -Quick or -Full builds again (a -Changed carries over an unchanged
    region's level, check_plan.py: so run it on a level the next check rebuilds, or know it carries this save)."""
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    rec = summary["reload"] = {}

    def load(level):
        if not les.load_level(level):
            raise RuntimeError(f"could not load {level}")

    def read(tag, comps):
        rec[tag] = [_collision_read(c) for c in comps]
        unreal.log(f"VUCKFIELD EXPERIMENT reload {tag}: {rec[tag]}")

    load(path)
    yield _after(3.0)
    label = _components(control)[0].get_owner().get_actor_label()
    read("water loaded", _water_components())
    read("control loaded", [_actor(label).static_mesh_component])
    for c in _water_components():
        solid_to_queries(c)
    _actor(label).static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    read("water set", _water_components())
    read("control set", [_actor(label).static_mesh_component])
    if not les.save_current_level():
        raise RuntimeError(f"could not save {path}")
    load(QUIET_LEVEL)
    yield _after(2.0)
    unreal.SystemLibrary.collect_garbage()
    yield _after(1.0)
    load(path)
    yield _after(3.0)
    read("water reloaded", _water_components())
    read("control reloaded", [_actor(label).static_mesh_component])
    les.editor_request_begin_play()
    deadline = time.time() + 60
    yield lambda: (les.is_in_play_in_editor() and ues.get_game_world() is not None) or time.time() > deadline
    world = ues.get_game_world() if les.is_in_play_in_editor() else None
    try:
        if world is None:
            rec["play"] = "no Play world after 60 s"
        else:
            yield _after(2.0)
            comps = [a.static_mesh_component for a in unreal.GameplayStatics.get_all_actors_of_class(
                world, unreal.StaticMeshActor)]
            played = [c for c in comps if c.get_editor_property("static_mesh") is not None
                      and "/water/" in c.get_editor_property("static_mesh").get_path_name()]
            read("water in Play", played)
            read("control in Play", [c for c in comps if c.get_owner().get_actor_label() == label])
    finally:
        les.editor_request_end_play()
    yield lambda: not les.is_in_play_in_editor()
    yield _after(1.0)
    waters = [rec.get(t) for t in ("water reloaded", "water in Play")]
    rec["ok"] = all(isinstance(w, list) and w and all(r["solid_to_queries_alone"] for r in w) for w in waters)
    summary["shots"].append({"view": "reload", "index": 0, "variant": "reload", "file": None, "ok": rec["ok"]})


def _first_hit_down(world, x, y, z_to, ignore, z_from=RAY_TOP_CM):
    """(is the ground, z cm, file key, actor) of the first thing straight down at (x, y), from z_from to z_to, by an
    object query as the graph's rays make (WorldStatic, any actor; the actors in `ignore` skipped), or None."""
    hit = unreal.SystemLibrary.line_trace_single_for_objects(
        world, unreal.Vector(x, y, z_from), unreal.Vector(x, y, z_to), [unreal.ObjectTypeQuery.ECC_WORLD_STATIC],
        True, ignore, unreal.DrawDebugTrace.NONE, True)
    t = hit.to_tuple() if hit is not None else None
    if not t or not t[0]:
        return None
    actor, comp = t[9], t[10]
    mesh = comp.get_editor_property("static_mesh") if isinstance(comp, unreal.StaticMeshComponent) else None
    ground = actor is not None and GROUND_TAG in [str(tag) for tag in actor.get_editor_property("tags")]
    return ground, t[5].z, file_key(mesh.get_path_name() if mesh else None), actor


def _pcg_feet(lift_cm):
    """Every card's foot (its instance's location less the cards' lift) against the first thing straight down over it
    (_first_hit_down; the level's water solid to it meanwhile, as the importer leaves it, D159.3): {"cards", "checked"
    (every stride-th, at most FEET_MAX), "on": {foot_on(): cards}, "over": {file key: cards on the ground with that
    drawn within UNDER_CM under the foot (the ground through the paving: what the second ray cannot drop)},
    "card_collision": the cards' components' collision, "seconds"}."""
    world, t0 = _world(), time.time()
    comps = _card_components()
    total = sum(c.get_instance_count() for _, c in comps)
    stride = max(1, -(-total // FEET_MAX))
    holders = list({a.get_path_name(): a for a, _ in comps}.values())
    out = {"cards": total, "stride": stride, "checked": 0, "on": {}, "over": {},
           "card_collision": sorted({str(c.get_collision_enabled()) for _, c in comps})}
    restore = _solid_water()
    try:
        k = 0
        for _, c in comps:
            for i in range(c.get_instance_count()):
                k += 1
                if k % stride:
                    continue
                t = c.get_instance_transform(i, True)
                if t is None:
                    continue
                loc = t.translation
                foot = loc.z - lift_cm
                hit = _first_hit_down(world, loc.x, loc.y, foot - 100.0, holders)
                what = foot_on(hit, foot)
                out["on"][what] = out["on"].get(what, 0) + 1
                out["checked"] += 1
                if what == "ground":
                    under = _first_hit_down(world, loc.x, loc.y, foot - UNDER_CM, holders + [hit[3]], z_from=foot)
                    if under is not None and not under[0]:  # another ground (a neighbour's terrain) is not drawn
                        out["over"][under[2]] = out["over"].get(under[2], 0) + 1
    finally:
        restore()
    out["seconds"] = round(time.time() - t0, 1)
    return out


def _solid_water():
    """The level's water solid to object queries alone, as the importer leaves it since D159.3 (a level built before
    loads it BlockAll, its mesh's profile, #185); returns the undo, which puts back what query_state reads (collision,
    object type, the visibility and pawn responses). Other channels stay ignored: harmless in an experiment, which
    saves nothing, and exactly as found on a level built since. The mesh's own profile (use_default_collision) is put
    back last, as found."""
    old = [(c, query_state(c), c.get_editor_property("use_default_collision")) for c in _water_components()]
    for c, _, _ in old:
        solid_to_queries(c)
    return lambda: [(set_query_state(c, s), c.set_editor_property("use_default_collision", d)) for c, s, d in old]


def _pcg(arg):
    """A runtime PCG component with the preset's graph on each owner of the components `text` names (tagged
    GROUND_TAG), and the level's PCG world actor told to treat the editor camera as a generation source."""
    text, _, name = arg.partition("=")
    graph, info = _pcg_graph(name)
    owners = {}
    for c in _components(text):
        owners.setdefault(c.get_owner().get_path_name(), c.get_owner())
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    added, tags = [], []
    undo_flag = []
    water_found = [str(query_state(c)) for c in _water_components()][:3]  # as the level's build left it
    unwater = _solid_water() if info["drop_drawn"] else (lambda: None)  # the second ray stops at water (D159.3)

    def undo():
        for comp in added:
            comp.cleanup(True)
            comp.destroy_component(comp)
        for actor, old in tags:
            actor.set_editor_property("tags", old)
        for wa, old in undo_flag:
            wa.set_editor_property("treat_editor_viewport_as_generation_source", old)
        unwater()
        unreal.log(f"VUCKFIELD EXPERIMENT pcg undone, water: {[str(query_state(c)) for c in _water_components()][:3]}")
    try:
        for actor in owners.values():
            old = list(actor.get_editor_property("tags"))
            actor.set_editor_property("tags", old + [unreal.Name(GROUND_TAG)])
            tags.append((actor, old))
            root = sds.k2_gather_subobject_data_for_instance(actor)[0]
            handle, fail = sds.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=root,
                                                                               new_class=unreal.PCGComponent))
            comp = lib.get_object(lib.get_data(handle))
            if comp is None:
                raise RuntimeError(f"could not add a PCG component to {actor.get_actor_label()}: {fail}")
            added.append(comp)
            comp.set_editor_property("generation_trigger", unreal.PCGComponentGenerationTrigger.GENERATE_AT_RUNTIME)
            comp.set_editor_property("is_component_partitioned", True)
            comp.set_graph(graph)
        world_actors = list(unreal.GameplayStatics.get_all_actors_of_class(_world(), unreal.PCGWorldActor))
        if len(world_actors) != 1:  # the subsystem makes one (editor only) when a partitioned component registers
            raise RuntimeError(f"{len(world_actors)} PCG world actors in the level, not 1")
        wa = world_actors[0]
        undo_flag.append((wa, wa.get_editor_property("treat_editor_viewport_as_generation_source")))
        wa.set_editor_property("treat_editor_viewport_as_generation_source", True)
    except Exception:
        undo()
        raise
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    ground_meshes = {c.get_editor_property("static_mesh").get_path_name(): c.get_editor_property("static_mesh")
                     for c in _components(text)}
    _PCG_LAST.clear()
    _PCG_LAST.update(info, owners=len(owners), components=len(added),
                     partitioned=sum(bool(c.get_editor_property("is_component_partitioned")) for c in added),
                     # what the importer asserts since D159.3 (TEXCOORD_0, the grass's TEXCOORD_1, lightmap UVs past it):
                     # (channels, lightmap UVs built into, lightmap coordinate index)
                     ground_uvs=sorted({(sms.get_num_uv_channels(mesh, 0),
                                         sms.get_lod_build_settings(mesh, 0).get_editor_property("dst_lightmap_index"),
                                         mesh.get_editor_property("light_map_coordinate_index"))
                                        for mesh in ground_meshes.values()}),
                     water_found=water_found, water=[str(query_state(c)) for c in _water_components()][:3])
    unreal.log(f"VUCKFIELD EXPERIMENT pcg: {_PCG_LAST}")
    return undo


def _apply(kind, arg):
    """Apply one op, through runtime setters where there are any (prop: the editor's own); return its undo."""
    if kind == "prop":
        return _prop(arg)
    if kind == "mat":
        return _mat(arg)
    if kind == "plane":
        return _plane(arg)
    if kind == "glb":
        return _glb(arg)
    if kind == "pcg":
        return _pcg(arg)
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
    if spec.get("reload"):  # #185: a collision the importer sets, through the level's save and load, and in Play
        yield from _reload(path, spec["reload"], summary)
        return
    if spec.get("play"):  # #168: Play the world level and run the checks' test of the testing tools, its shots kept here
        devtools.suppress("experiment")
        rec = summary["play"] = {}
        yield from _walk_level(path, "world", {**_world_manifest(), "walks": []}, rec, live=True)
        for s in rec.get("devtools", {}).get("shots", []):
            dest = os.path.join(out_dir, os.path.basename(s["file"]))
            if s["ok"]:
                shutil.copyfile(s["file"], dest)
            summary["shots"].append({"view": "play", "index": len(summary["shots"]), "variant": "devtools",
                                     "file": dest if s["ok"] else None, "ok": s["ok"]})
        if not rec.get("devtools", {}).get("ok"):
            summary["error"] = f"devtools selftest failed: {json.dumps(rec.get('devtools'), default=str)[:2000]}"
        return
    if not les.load_level(path):
        raise RuntimeError(f"could not load {path}")
    les.editor_set_viewport_realtime(True)
    les.editor_set_game_view(True)
    yield _after(3.0)
    if needed:  # after the level load: its garbage collection would take materials nothing saved or references
        summary["materials"] = []
        summary["cvars"] = {n: unreal.SystemLibrary.get_console_variable_int_value(n) for n in (
            "r.Water.SingleLayer", "r.Water.SingleLayer.Reflection",
            "r.Lumen.TranslucencyReflections.FrontLayer.Enable", "pcg.RuntimeGeneration.Enable")}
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
            rec = {"view": vid, "index": i, "variant": name}
            try:
                try:
                    for kind, arg in ops:
                        undo.append(_apply(kind, arg))
                except Exception as exc:  # noqa: BLE001 - e.g. a misspelt property: this variant only, not the rest
                    summary["shots"].append({**rec, "file": None, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
                    unreal.log_error(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {exc}")
                    continue
                if any(kind == "pcg" for kind, _ in ops):  # runtime generation: wait until its instances stop changing
                    rec["pcg"] = dict(_PCG_LAST)
                    yield settled(lambda: _pcg_instances()[0], rec)
                    rec["pcg_holders"] = _pcg_instances()[1]
                if any(kind in ("mat", "plane", "pcg") for kind, _ in ops):  # a new mesh and material pair: shaders
                    unreal.AutomationLibrary.finish_loading_before_screenshot()
                yield _frames(settle, rec, "settle_frames")
                file = os.path.join(out_dir, f"{vid}--{i}-{slug(name)}.png")
                since = time.time()
                task = unreal.AutomationLibrary.take_high_res_screenshot(SHOT_RES[0], SHOT_RES[1], file)
                deadline = time.time() + SHOT_TIMEOUT_S
                yield lambda: time.time() > deadline or task is None or not task.is_valid_task() or task.is_task_done()
                got = {}
                yield _written(file, since, got)
                found = got["file"]
                if "pcg" in rec:  # after the shot, so its frames are not this count's
                    try:
                        rec["feet"] = _pcg_feet(rec["pcg"]["card"]["offset_min"][2])
                    except Exception as exc:  # noqa: BLE001 - the shot still answers; the count says why it is missing
                        rec["feet"] = {"error": f"{type(exc).__name__}: {exc}"}
                    unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name} feet: {rec['feet']}")
                summary["shots"].append({**rec, "file": found, "ok": found is not None})
                unreal.log(f"VUCKFIELD EXPERIMENT {vid} [{i}] {name}: {found or 'MISSING'} ({rec['settle_frames']} "
                           f"frames in {settle} s{'; ' + str(rec['pcg_instances']) + ' instances' if 'pcg' in rec else ''})")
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
