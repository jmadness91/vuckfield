"""M_Water (#156; D156.1, D156.3): the water's material, Single Layer Water built here in Python (no hand-made asset).

Murky, the owner's choice (2026-12-13): an extinction of 20/m hides the river bed 0.15 m down (water.py's LIFT_M),
with a low, brown-green albedo; sky and trees show in the ripples. The ripples are a normal map in world space,
flowing along each vertex's COLOR_0 (D156.2): red and green = 0.5 + 0.5 x the flow's east and south, blue = its
speed / the manifest's `speed_scale_mps`. The material reads COLOR_0 as written (the glTF import undoes the mesh
build's sRGB encode: #156, comment 7680216211). Two phases half a cycle apart, each panned along the flow and faded
out as it jumps back: the flowmap technique.

The map's coordinates are world X and Y over the tile: east and south, the same phase as textures' world-phase UVs,
so the mesh needs no UVs and no tangents. The map is the parameter NormalTexture, Interchange's own name for a glTF
material's normalTexture. The importer re-parents the water glb's material instance onto M_Water (use_water), so a
normal map that water.glb carries replaces the default here, the engine's water_n, with no change on this side.
"""
import math

import unreal

from . import materials

PATH = "/Game/Vuckfield/Materials/M_Water"
STAND_IN_NORMAL = "/Engine/Functions/Engine_MaterialFunctions02/ExampleContent/Textures/water_n"
NORMAL = "NormalTexture"  # vuckfield_ue.GLTF_MAPS: where Interchange's glTF instances hold normalTexture
SPEED_SCALE = "FlowScaleMps"  # the manifest's files.<key>.flow.speed_scale_mps: m/s for a blue of 1
TILE = "TileM"  # metres of world one repeat of the normal map covers
STRENGTH = "Strength"  # 0 flat, 1 the map's full slope
EXTINCTION_PER_M = (20.0, 20.0, 24.0)  # murky: red and green fade over 5 cm, blue faster
ALBEDO = (0.12, 0.11, 0.07)  # the share of extinction that scatters: a dark brown-green
CYCLE_S = 2.0  # each phase's pan, before it fades and jumps back
WIND_M_S = (0.03, 0.01)  # a drift east-south-east on every surface, so still water is not frozen
DEFAULTS = {SPEED_SCALE: 1.0, TILE: 4.0, STRENGTH: 0.6}


def coefficients(extinction_per_m=EXTINCTION_PER_M, albedo=ALBEDO):
    """Single Layer Water's (scattering, absorption) per cm, its scene unit, from an extinction per metre and an
    albedo: scattering + absorption = extinction."""
    scattering = [a * e / 100.0 for a, e in zip(albedo, extinction_per_m)]
    return scattering, [e / 100.0 - s for e, s in zip(extinction_per_m, scattering)]


def flow_m_s(colour, speed_scale=DEFAULTS[SPEED_SCALE], wind=WIND_M_S):
    """What the graph computes from a vertex colour (r, g, b, 0-1): the velocity the ripples pan along, m/s, east and
    south. Still water (0.5, 0.5, 0) drifts with the wind only."""
    r, g, b = colour[:3]
    speed = b * speed_scale
    return ((2.0 * r - 1.0) * speed + wind[0], (2.0 * g - 1.0) * speed + wind[1])


def _node(mat, cls, x, y, **props):
    n = unreal.MaterialEditingLibrary.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        n.set_editor_property(k, v)
    return n


def _link(a, a_out, b, b_in):
    if not unreal.MaterialEditingLibrary.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f"M_Water: could not connect {a.get_name()} {a_out or '(out)'} to {b.get_name()} {b_in}")


def _out(node, out, prop):
    if not unreal.MaterialEditingLibrary.connect_material_property(node, out, getattr(unreal.MaterialProperty, prop)):
        raise RuntimeError(f"M_Water: could not connect {node.get_name()} to {prop}")


def _scalar(mat, name, x, y):
    return _node(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=DEFAULTS[name])


def _constant(mat, value, x, y):
    if len(value) == 2:
        return _node(mat, unreal.MaterialExpressionConstant2Vector, x, y, r=value[0], g=value[1])
    return _node(mat, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*value, 1.0))


def _flow(mat, X):
    """Tile repeats a cycle along the flow: (COLOR_0.rg x 2 - 1) x COLOR_0.b x FlowScaleMps + wind, x cycle / tile."""
    m = unreal
    vc = _node(mat, m.MaterialExpressionVertexColor, X, 700)
    rg = _node(mat, m.MaterialExpressionComponentMask, X + 200, 650, r=True, g=True, b=False, a=False)
    blue = _node(mat, m.MaterialExpressionComponentMask, X + 200, 800, r=False, g=False, b=True, a=False)
    twice = _node(mat, m.MaterialExpressionMultiply, X + 400, 650, const_b=2.0)
    direction = _node(mat, m.MaterialExpressionSubtract, X + 600, 650, const_b=1.0)
    speed = _node(mat, m.MaterialExpressionMultiply, X + 400, 800)
    velocity = _node(mat, m.MaterialExpressionMultiply, X + 800, 700)
    windy = _node(mat, m.MaterialExpressionAdd, X + 1000, 700)
    per_cycle = _node(mat, m.MaterialExpressionMultiply, X + 1200, 700, const_b=CYCLE_S)
    in_tiles = _node(mat, m.MaterialExpressionDivide, X + 1400, 700)
    _link(vc, "", rg, "")
    _link(vc, "", blue, "")
    _link(rg, "", twice, "A")
    _link(twice, "", direction, "A")
    _link(blue, "", speed, "A")
    _link(_scalar(mat, SPEED_SCALE, X + 200, 900), "", speed, "B")
    _link(direction, "", velocity, "A")
    _link(speed, "", velocity, "B")
    _link(velocity, "", windy, "A")
    _link(_constant(mat, WIND_M_S, X + 800, 850), "", windy, "B")
    _link(windy, "", per_cycle, "A")
    _link(per_cycle, "", in_tiles, "A")
    return in_tiles


def _ripples(mat):
    """The flowing world-space normal into MP_NORMAL."""
    m, X = unreal, -2600
    tex = unreal.load_asset(STAND_IN_NORMAL)
    if tex is None:
        raise RuntimeError(f"M_Water: no {STAND_IN_NORMAL}")
    tile = _scalar(mat, TILE, X, 150)
    tile_cm = _node(mat, m.MaterialExpressionMultiply, X + 200, 150, const_b=100.0)
    wp = _node(mat, m.MaterialExpressionWorldPosition, X, 0)
    xy = _node(mat, m.MaterialExpressionComponentMask, X + 200, 0, r=True, g=True, b=False, a=False)
    uv = _node(mat, m.MaterialExpressionDivide, X + 400, 0)
    _link(tile, "", tile_cm, "A")
    _link(wp, "", xy, "")
    _link(xy, "", uv, "A")
    _link(tile_cm, "", uv, "B")
    in_tiles = _flow(mat, X)
    _link(tile, "", in_tiles, "B")
    t = _node(mat, m.MaterialExpressionTime, X, 300)
    tc = _node(mat, m.MaterialExpressionMultiply, X + 200, 300, const_b=1.0 / CYCLE_S)
    p0 = _node(mat, m.MaterialExpressionFrac, X + 400, 250)
    half = _node(mat, m.MaterialExpressionAdd, X + 400, 350, const_b=0.5)
    p1 = _node(mat, m.MaterialExpressionFrac, X + 600, 350)
    _link(t, "", tc, "A")
    _link(tc, "", p0, "")
    _link(tc, "", half, "A")
    _link(half, "", p1, "")
    samples = []
    for k, (phase, y) in enumerate(((p0, 0), (p1, 250))):
        off = _node(mat, m.MaterialExpressionMultiply, X + 1800, y + 100)
        at = _node(mat, m.MaterialExpressionSubtract, X + 2000, y)
        _link(in_tiles, "", off, "A")
        _link(phase, "", off, "B")
        _link(uv, "", at, "A")
        _link(off, "", at, "B")
        if k:  # the second phase samples elsewhere in the map, so the two never line up
            shifted = _node(mat, m.MaterialExpressionAdd, X + 2100, y + 60, const_b=0.5)
            _link(at, "", shifted, "A")
            at = shifted
        s = _node(mat, m.MaterialExpressionTextureSampleParameter2D, X + 2250, y, parameter_name=NORMAL, texture=tex,
                  sampler_type=m.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        _link(at, "", s, "UVs")
        samples.append(s)
    twice = _node(mat, m.MaterialExpressionMultiply, X + 1800, 600, const_b=2.0)
    centred = _node(mat, m.MaterialExpressionSubtract, X + 2000, 600, const_b=1.0)
    weight = _node(mat, m.MaterialExpressionAbs, X + 2200, 600)
    _link(p0, "", twice, "A")
    _link(twice, "", centred, "A")
    _link(centred, "", weight, "")
    mix = _node(mat, m.MaterialExpressionLinearInterpolate, X + 2500, 100)
    _link(samples[0], "RGB", mix, "A")
    _link(samples[1], "RGB", mix, "B")
    _link(weight, "", mix, "Alpha")
    flat = _node(mat, m.MaterialExpressionLinearInterpolate, X + 2700, 100)
    _link(_constant(mat, (0.0, 0.0, 1.0), X + 2500, 300), "", flat, "A")
    _link(mix, "", flat, "B")
    _link(_scalar(mat, STRENGTH, X + 2500, 400), "", flat, "Alpha")
    _out(flat, "", "MP_NORMAL")


_MASTER = []  # M_Water, built once a session (like M_Foliage, rebuilt every run so a change here always lands)


def on_water(mi):
    """Whether a slot's material is an instance of M_Water."""
    parent = mi.get_editor_property("parent") if isinstance(mi, unreal.MaterialInstanceConstant) else None
    return parent is not None and parent.get_path_name().split(".")[0] == PATH


def use_water(meshes, flow, master=None):
    """Every material slot of a flowing-water file's meshes drawn with M_Water: the instance its glb material
    imported as is re-parented onto it (keeping its name and parameters: textures' normal map, once water.glb has
    one, is its NormalTexture) and given the manifest's flow scale and the metres one repeat of that map covers
    (`normal_tile_m`, textures' D156.4; TileM's default without it). A slot that is no material instance is left as
    it is and counted off M_Water. An instance already on M_Water at this scale and tile (a reused import, D47, or the
    world level after the region levels) is left as it is: each switch recaches its shaders and saves it again (#156
    review). Returns {"slots", "on_water"} for the verifier."""
    if flow.get("attribute") != "COLOR_0":
        raise RuntimeError(f"M_Water reads its flow from COLOR_0, not {flow.get('attribute')!r}")
    mel, lib = unreal.MaterialEditingLibrary, unreal.EditorAssetLibrary
    if master is None:
        if not _MASTER:
            _MASTER.append(build()[0])
        master = _MASTER[0]
    want = {SPEED_SCALE: float(flow.get("speed_scale_mps", DEFAULTS[SPEED_SCALE])),
            TILE: float(flow.get("normal_tile_m", DEFAULTS[TILE]))}
    if not want[TILE] > 0:
        raise RuntimeError(f"M_Water's normal map cannot repeat every {want[TILE]} m (files.water.flow.normal_tile_m)")
    slots = on = 0
    done = set()
    for mesh in meshes:
        for slot in mesh.get_editor_property("static_materials"):
            mi = slot.get_editor_property("material_interface")
            slots += 1
            if not isinstance(mi, unreal.MaterialInstanceConstant):
                continue
            if mi.get_path_name() not in done:
                done.add(mi.get_path_name())
                # Unreal holds a scalar as float32: 3.3 m would never equal its double and be set again every run
                if on_water(mi) and all(math.isclose(mel.get_material_instance_scalar_parameter_value(mi, k), v,
                                                     rel_tol=1e-6) for k, v in want.items()):
                    on += 1
                    continue
                mel.set_material_instance_parent(mi, master)
                for k, v in want.items():
                    mel.set_material_instance_scalar_parameter_value(mi, k, v)
                mel.update_material_instance(mi)
                lib.save_loaded_asset(mi)
            on += int(on_water(mi))
    return {"slots": slots, "on_water": on}


def build(path=PATH, save=True):
    """M_Water at path, rebuilt from nothing and compiled (raises on a compile error); saved unless save is False
    (an experiment's). Returns (material, what it is)."""
    lib, mel, m = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary, unreal
    if lib.does_asset_exist(path):
        mat = lib.load_asset(path)
        # Default Lit first: each delete recompiles the material, and Single Layer Water without its output logged
        # "Failed to compile Material" 4 times a rebuild (cosmetic, every check since #175)
        mat.set_editor_property("shading_model", m.MaterialShadingModel.MSM_DEFAULT_LIT)
        materials.clear(mat, mel)  # one delete_all leaves about half: two water outputs never compile (#175)
    else:
        folder, name = path.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material,
                                                                       unreal.MaterialFactoryNew())
    mat.set_editor_property("blend_mode", m.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("tangent_space_normal", False)
    scattering, absorption = coefficients()
    _out(_constant(mat, (0.0, 0.0, 0.0), -300, 0), "", "MP_BASE_COLOR")
    _out(_node(mat, m.MaterialExpressionConstant, -300, 100, r=0.255), "", "MP_SPECULAR")  # F0 0.02, water's
    _out(_node(mat, m.MaterialExpressionConstant, -300, 200, r=0.05), "", "MP_ROUGHNESS")
    _out(_node(mat, m.MaterialExpressionConstant, -300, 300, r=0.0), "", "MP_OPACITY")  # no top layer (foam)
    water = _node(mat, m.MaterialExpressionSingleLayerWaterMaterialOutput, 300, 600)
    _link(_constant(mat, tuple(scattering), 0, 500), "", water, "ScatteringCoefficients")
    _link(_constant(mat, tuple(absorption), 0, 650), "", water, "AbsorptionCoefficients")
    _link(_node(mat, m.MaterialExpressionConstant, 0, 800, r=0.1), "", water, "PhaseG")
    _ripples(mat)
    # last: once the shading model is set, every link recompiles the material (lessons, unreal, #156)
    mat.set_editor_property("shading_model", m.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    errors = [str(e) for e in mel.recompile_material(mat)]
    if errors:
        raise RuntimeError(f"M_Water does not compile: {errors[:3]}")
    # Its shaders compile after that, off the game thread, and until they are in its instances read no textures
    # (UMaterialInterface::GetTextureExpressionValues reads the shader map): wait, so the map check that follows
    # use_water reads them. A guard: no check has failed this way yet (#175's forge-rise was budletts' broken build).
    unreal.AutomationUtilsBlueprintLibrary.finish_all_asset_compilation()
    if save:
        lib.save_asset(path)
    return mat, {"path": mat.get_path_name(), "extinction_per_m": list(EXTINCTION_PER_M), "albedo": list(ALBEDO),
                 "scattering_per_cm": scattering, "absorption_per_cm": absorption, "cycle_s": CYCLE_S,
                 "wind_m_s": list(WIND_M_S), "defaults": dict(DEFAULTS), "normal": STAND_IN_NORMAL}
