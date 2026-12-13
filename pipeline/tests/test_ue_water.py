"""M_Water's graph (#156, D156.3), built by vuckfield_ue.water under a fake unreal that records the nodes and links,
then evaluated here: what the material computes from a vertex colour, a world position and a time, against
water.flow_m_s (the formula's Python copy) and the flowmap's two phases. The shots are stills, so no check can see
the flow's direction or speed (#156 review); this is where they are pinned."""
import importlib
import math
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

UE_PY = Path(__file__).resolve().parents[2] / "unreal" / "Content" / "Python"

# The engine's defaults for an unlinked input (MaterialExpression*.cpp constructors), so a lost link evaluates as UE
DEFAULTS = {"Multiply": {"const_a": 0.0, "const_b": 1.0}, "Add": {"const_a": 0.0, "const_b": 1.0},
            "Subtract": {"const_a": 1.0, "const_b": 1.0}, "Divide": {"const_a": 1.0, "const_b": 2.0},
            "LinearInterpolate": {"const_a": 0.0, "const_b": 1.0, "const_alpha": 0.5}}


class Node:
    def __init__(self, kind):
        self.kind, self.props, self.inputs = kind, dict(DEFAULTS.get(kind, {})), {}

    def set_editor_property(self, name, value):
        self.props[name] = value

    def get_name(self):
        return self.kind


class Material:
    def __init__(self):
        self.props, self.nodes, self.outputs = {}, [], {}

    def set_editor_property(self, name, value):
        self.props[name] = value

    def get_path_name(self):
        return "/Game/Vuckfield/Materials/M_Water.M_Water"


def fake_unreal():
    u = types.SimpleNamespace()
    for kind in ("VertexColor", "ComponentMask", "Multiply", "Subtract", "Add", "Divide", "ScalarParameter",
                 "Constant", "Constant2Vector", "Constant3Vector", "WorldPosition", "Time", "Frac", "Abs",
                 "TextureSampleParameter2D", "LinearInterpolate", "SingleLayerWaterMaterialOutput"):
        setattr(u, "MaterialExpression" + kind, kind)
    mat = Material()
    u.mat = mat

    def create(m, kind, x, y):
        n = Node(kind)
        m.nodes.append(n)
        return n

    def connect(a, a_out, b, b_in):
        b.inputs[b_in] = (a, a_out)
        return True

    def connect_property(node, out, prop):
        mat.outputs[prop] = (node, out)
        return True

    u.MaterialEditingLibrary = types.SimpleNamespace(
        create_material_expression=create, connect_material_expressions=connect,
        connect_material_property=connect_property, delete_all_material_expressions=lambda m: m.nodes.clear(),
        recompile_material=lambda m: [])
    u.EditorAssetLibrary = types.SimpleNamespace(does_asset_exist=lambda p: True, load_asset=lambda p: mat,
                                                 save_asset=lambda p: True)
    u.MaterialProperty = types.SimpleNamespace(**{p: p for p in (
        "MP_BASE_COLOR", "MP_SPECULAR", "MP_ROUGHNESS", "MP_OPACITY", "MP_NORMAL")})
    u.BlendMode = types.SimpleNamespace(BLEND_OPAQUE="opaque")
    u.MaterialShadingModel = types.SimpleNamespace(MSM_SINGLE_LAYER_WATER="slw")
    u.MaterialSamplerType = types.SimpleNamespace(SAMPLERTYPE_NORMAL="normal")
    u.LinearColor = lambda r, g, b, a: (r, g, b, a)
    u.load_asset = lambda p: ("texture", p)
    return u


@pytest.fixture
def built():
    u = fake_unreal()
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            w = importlib.import_module("vuckfield_ue.water")
            w.build()
        finally:
            sys.path.remove(str(UE_PY))
    return w, u.mat


def _op(a, b, f):
    if isinstance(a, tuple) or isinstance(b, tuple):
        n = len(a) if isinstance(a, tuple) else len(b)
        a = a if isinstance(a, tuple) else (a,) * n
        b = b if isinstance(b, tuple) else (b,) * n
        assert len(a) == len(b), (a, b)
        return tuple(f(x, y) for x, y in zip(a, b))
    return f(a, b)


def evaluate(node, at):
    """The node's default output at a pixel: at = {"colour": rgb, "world_cm": xyz, "time_s", "params": {name: v},
    "texture": f(uv) -> rgb}."""
    p, k = node.props, node.kind

    def inp(name, const=None):
        if name in node.inputs:
            src, out = node.inputs[name]
            assert out in ("", "RGB"), out
            return evaluate(src, at)
        assert const is not None, f"{k}: input {name!r} unlinked"
        return p[const]

    if k == "VertexColor":
        return tuple(at["colour"])
    if k == "WorldPosition":
        return tuple(at["world_cm"])
    if k == "Time":
        return at["time_s"]
    if k == "ComponentMask":
        v = inp("")
        got = tuple(x for x, c in zip(v, "rgba") if p.get(c))
        return got[0] if len(got) == 1 else got
    if k in ("Multiply", "Add", "Subtract", "Divide"):
        f = {"Multiply": lambda x, y: x * y, "Add": lambda x, y: x + y, "Subtract": lambda x, y: x - y,
             "Divide": lambda x, y: x / y}[k]
        return _op(inp("A", "const_a"), inp("B", "const_b"), f)
    if k == "Frac":
        v = inp("")
        return v - math.floor(v)
    if k == "Abs":
        return abs(inp(""))
    if k == "ScalarParameter":
        return at["params"].get(p["parameter_name"], p["default_value"])
    if k == "Constant":
        return p["r"]
    if k == "Constant2Vector":
        return (p["r"], p["g"])
    if k == "Constant3Vector":
        return tuple(p["constant"][:3])
    if k == "TextureSampleParameter2D":
        assert p["parameter_name"] == "NormalTexture" and p["sampler_type"] == "normal"
        return tuple(at["texture"](inp("UVs")))
    if k == "LinearInterpolate":
        a, b, t = inp("A", "const_a"), inp("B", "const_b"), inp("Alpha", "const_alpha")
        return _op(_op(a, 1.0 - t, lambda x, y: x * y), _op(b, t, lambda x, y: x * y), lambda x, y: x + y)
    raise AssertionError(f"no evaluator for {k}")


def normal(mat, **at):
    node, out = mat.outputs["MP_NORMAL"]
    assert out == ""
    return evaluate(node, dict({"params": {}, "texture": lambda uv: (uv[0], uv[1], 0.0)}, **at))


@pytest.mark.parametrize("colour", [(0.0, 0.5, 0.4), (0.5, 0.5, 0.0), (0.9, 0.2, 0.3), (0.75, 1.0, 1.0)])
@pytest.mark.parametrize("time_s, scale", [(0.2, 1.0), (1.3, 1.5), (7.9, 0.5)])
def test_m_water_samples_the_map_where_the_flow_has_carried_it(built, colour, time_s, scale):
    """Each phase samples at uv - v x phase x cycle / tile (the pattern moves downstream at v, flow_m_s's), the
    second half a cycle on and half a map aside; their mix's weight is |2 p0 - 1|, so each is unseen at its jump;
    Strength lerps from world up. The map stand-in returns its uv, so the normal tells where each phase sampled."""
    w, mat = built
    world = (12345.0, -6789.0, 30.0)  # cm: x east, y south
    tile, strength, cycle = w.DEFAULTS[w.TILE], w.DEFAULTS[w.STRENGTH], w.CYCLE_S
    got = normal(mat, colour=colour, world_cm=world, time_s=time_s, params={w.SPEED_SCALE: scale})
    v = w.flow_m_s(colour, speed_scale=scale)
    uv = (world[0] / (tile * 100.0), world[1] / (tile * 100.0))
    p0, p1 = (time_s / cycle) % 1.0, (time_s / cycle + 0.5) % 1.0
    s0 = [uv[i] - v[i] * cycle / tile * p0 for i in (0, 1)]
    s1 = [uv[i] - v[i] * cycle / tile * p1 + 0.5 for i in (0, 1)]
    weight = abs(2.0 * p0 - 1.0)
    mix = [s0[i] * (1.0 - weight) + s1[i] * weight for i in (0, 1)] + [0.0]
    want = [up * (1.0 - strength) + m * strength for up, m in zip((0.0, 0.0, 1.0), mix)]
    assert got == pytest.approx(want, abs=1e-9)


@pytest.mark.parametrize("colour, flow_m_s", [
    ((0.0, 0.5, 0.4), (-0.4 + 0.03, 0.0 + 0.01)),  # the Uck: west at 0.4 m/s (town's encoding, D156.2), plus wind
    ((0.5, 1.0, 0.2), (0.0 + 0.03, 0.2 + 0.01)),  # south at 0.2 m/s
    ((0.5, 0.5, 0.0), (0.03, 0.01)),  # still: the wind only
])
def test_the_ripples_move_downstream_at_the_written_speed(built, colour, flow_m_s):
    """By hand, not through flow_m_s: at 1 s phase 0 is half way (weight 1 on it, phase 1 at its jump), so the map
    is read at uv - v x 1 s / TileM: to sample upstream is to carry the pattern downstream."""
    w, mat = built
    got = normal(mat, colour=colour, world_cm=(800.0, -400.0, 0.0), time_s=1.0, params={w.STRENGTH: 1.0})
    assert w.CYCLE_S == 2.0 and w.DEFAULTS[w.TILE] == 4.0
    assert got == pytest.approx((2.0 - flow_m_s[0] / 4.0, -1.0 - flow_m_s[1] / 4.0, 0.0), abs=1e-9)


def test_m_water_is_murky_single_layer_water_with_a_world_space_normal(built):
    w, mat = built
    assert mat.props["shading_model"] == "slw" and mat.props["blend_mode"] == "opaque"
    assert mat.props["tangent_space_normal"] is False  # the map is laid in world XY: its normal is a world one
    (out,) = [n for n in mat.nodes if n.kind == "SingleLayerWaterMaterialOutput"]
    scattering, absorption = w.coefficients()
    at = {"params": {}}
    assert evaluate(out.inputs["ScatteringCoefficients"][0], at) == pytest.approx(tuple(scattering))
    assert evaluate(out.inputs["AbsorptionCoefficients"][0], at) == pytest.approx(tuple(absorption))
    assert [s + a for s, a in zip(scattering, absorption)] == pytest.approx([e / 100.0 for e in w.EXTINCTION_PER_M])
    assert normal(mat, colour=(0.0, 0.5, 0.4), world_cm=(1.0, 2.0, 3.0), time_s=0.7,
                  params={w.STRENGTH: 0.0}) == pytest.approx((0.0, 0.0, 1.0))  # Strength 0: flat
    samplers = [n for n in mat.nodes if n.kind == "TextureSampleParameter2D"]
    assert len(samplers) == 2 and all(n.props["texture"] == ("texture", w.STAND_IN_NORMAL) for n in samplers)
