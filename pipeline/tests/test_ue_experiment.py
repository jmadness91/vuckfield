"""vuckfield_ue.experiment's variant syntax (the editor side is verified by running experiment.ps1)."""
import importlib
import json
import sys
from types import SimpleNamespace
from unittest import mock

import pytest

from test_ue_importer_flow import PIN_COMMANDS, UE_PY, fake_cvars, fake_unreal


@pytest.fixture
def experiment(tmp_path):
    with mock.patch.dict(sys.modules, {"unreal": fake_unreal(tmp_path)}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            yield importlib.import_module("vuckfield_ue.experiment")
        finally:
            sys.path.remove(str(UE_PY))


def test_variants_parse_into_ops(experiment):
    assert experiment.parse_variant("base") == []
    assert experiment.parse_variant("hide:crown_+cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0") == [
        ("hide", "crown_"), ("cvar", "r.Lumen.ScreenProbeGather.ScreenTraces=0")]
    assert experiment.parse_variant("noshadow:/trees/+nodf:/buildings/") == [("noshadow", "/trees/"), ("nodf", "/buildings/")]
    assert experiment.parse_variant("df:/buildings/+cvar:r.DistanceFieldAO=0") == [
        ("df", "/buildings/"), ("cvar", "r.DistanceFieldAO=0")]


def test_a_property_variant_names_an_actor_and_its_property(experiment):
    assert experiment.parse_variant("prop:SkyAtmosphere.transform_mode=PLANET_TOP_AT_COMPONENT_TRANSFORM+prop:SkyAtmosphere.z=-100000") == [
        ("prop", "SkyAtmosphere.transform_mode=PLANET_TOP_AT_COMPONENT_TRANSFORM"), ("prop", "SkyAtmosphere.z=-100000")]
    assert experiment.parse_variant("prop:HeightFog.fog_inscattering_luminance=0.5,0.6,0.7") == [
        ("prop", "HeightFog.fog_inscattering_luminance=0.5,0.6,0.7")]


def test_a_material_variant_names_meshes_and_a_material(experiment):
    assert experiment.parse_variant("mat:/water/StaticMeshes/=slw") == [("mat", "/water/StaticMeshes/=slw")]
    assert experiment.parse_variant("mat:/water/=/Engine/EngineMaterials/WorldGridMaterial") == [
        ("mat", "/water/=/Engine/EngineMaterials/WorldGridMaterial")]
    assert experiment.parse_variant("hide:/water/StaticMeshes/+plane:-14600,44600.5,1648,20=slw_murky") == [
        ("hide", "/water/StaticMeshes/"), ("plane", "-14600,44600.5,1648,20=slw_murky")]
    assert experiment.parse_variant("mat:/water/=translucent+cvar:r.Lumen.TranslucencyReflections.FrontLayer.Enable=1") == [
        ("mat", "/water/=translucent"), ("cvar", "r.Lumen.TranslucencyReflections.FrontLayer.Enable=1")]


@pytest.mark.parametrize("bad", ["mat:/water/", "mat:=slw", "mat:/water/=", "mat:/water/=sl w", "mat:/water/=slw!",
                                 "plane:1,2,3=slw", "plane:1,2,3,x=slw", "plane:1,2,3,4,5=slw", "plane:1,2,3,4=",
                                 "plane:1,2,3,4"])
def test_a_typo_in_a_material_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_the_materials_a_run_draws_with_are_named_once_in_first_use_order(experiment):
    ops = [experiment.parse_variant(v) for v in (
        "base", "mat:/water/=/Engine/EngineMaterials/WorldGridMaterial", "mat:/water/=slw_murky",
        "hide:/water/+plane:1,2,3,4=slw", "mat:/water/=slw_murky", "mat:/water/=opaque")]
    assert experiment.materials_named(ops) == ["slw_murky", "slw", "opaque"]
    assert experiment.materials_named([experiment.parse_variant("hide:crown_")]) == []
    with pytest.raises(ValueError, match="no experiment material 'slw_typo'"):
        experiment.materials_named([experiment.parse_variant("mat:/water/=slw_typo")])


def test_a_pcg_variant_names_meshes_and_a_preset_and_draws_with_its_material(experiment):
    assert experiment.parse_variant("pcg:/terrain/StaticMeshes/=grass") == [("pcg", "/terrain/StaticMeshes/=grass")]
    ops = [experiment.parse_variant(v) for v in (
        "base", "pcg:/terrain/=grass", "mat:/water/=slw+pcg:/terrain/=grass_dense", "mat:/water/=grass_card")]
    assert experiment.materials_named(ops) == ["grass_card", "slw"]
    assert all(p["material"] in experiment.MATERIALS for p in experiment.PCG_PRESETS.values())
    with pytest.raises(ValueError, match="no PCG preset 'grss'"):
        experiment.materials_named([experiment.parse_variant("pcg:/terrain/=grss")])


@pytest.mark.parametrize("bad", ["pcg:/terrain/", "pcg:=grass", "pcg:/terrain/=", "pcg:/terrain/=gr ass",
                                 "pcg:/terrain/=/Game/PCG_grass", "pcg:/terrain/=grass!"])
def test_a_typo_in_a_pcg_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


@pytest.mark.parametrize("card_m", [(0.15, 0.3), (0.1, 0.6)])
def test_a_card_stands_up_at_any_yaw_and_none_floats(experiment, card_m):
    r = experiment.card_ranges(card_m, jitter=0.25)
    w, h = card_m
    assert r["rotation_min"] == {"roll": 90.0, "pitch": 0.0, "yaw": 0.0}  # the plane's Y (its height) turned into Z
    assert r["rotation_max"] == {"roll": 90.0, "pitch": 0.0, "yaw": 360.0}
    assert r["scale_min"] == pytest.approx((0.75 * w, 0.75 * h, 1.0))
    assert r["scale_max"] == pytest.approx((1.25 * w, 1.25 * h, 1.0))
    assert r["offset_min"] == r["offset_max"]
    lift = r["offset_min"][2]
    assert r["offset_min"][:2] == (0.0, 0.0)
    assert lift == pytest.approx(r["scale_min"][1] * 50)  # the shortest card's foot at the ground (centred, 100 cm)
    assert lift - r["scale_max"][1] * 50 < 0  # the tallest's sinks in


def _sampler_cell(per_m2, extent_cm):
    """UE 5.8's Surface Sampler (PCGSurfaceSampler.cpp, square extents, looseness 1): (cell side, jitter) in cm."""
    cell = max(100.0 / per_m2 ** 0.5, 2 * extent_cm)
    return cell, cell - 2 * extent_cm


@pytest.mark.parametrize("per_m2", [0.25, 1.0, 4.0, 16.0, 64.0])  # a sparse wood floor to a dense meadow
def test_the_sampler_draws_the_density_asked_for_scattered(experiment, per_m2):
    assert _sampler_cell(4.0, 50.0) == (100.0, 0.0)  # the engine's default extent: 1 a square metre, in rows
    cell, jitter = _sampler_cell(per_m2, experiment.sampler_extent_cm(per_m2))
    assert 1e4 / cell ** 2 == pytest.approx(per_m2)
    assert jitter >= 0.75 * cell


def test_every_preset_draws_its_own_density(experiment):
    for p in experiment.PCG_PRESETS.values():
        cell, jitter = _sampler_cell(p["per_m2"], experiment.sampler_extent_cm(p["per_m2"]))
        assert 1e4 / cell ** 2 == pytest.approx(p["per_m2"]) and jitter > 0


def test_generation_is_done_once_the_instances_stop_changing(experiment):
    now = [100.0]
    counts = iter([0, 0, 500, 1200, 1200, 1200, 1200, 1200, 1200])
    rec = {}
    done = experiment.settled(lambda: next(counts), rec, timeout_s=60, stable_s=1.0, poll_s=0.5, clock=lambda: now[0])
    ticks = 0
    while not done():
        ticks += 1
        now[0] += 0.25  # four ticks a second: every other one polls
        assert ticks < 100, "never done"
    assert rec["pcg_instances"] == 1200
    assert rec["pcg_s"] == 1.5  # the count last changed at the poll 1.5 s in
    assert now[0] - 100.0 == 2.5  # ... and held for stable_s
    assert rec["pcg_frames"] == ticks + 1 and not rec["pcg_timed_out"]


def test_generation_that_never_starts_or_never_settles_times_out(experiment):
    for series in (lambda k: 0, lambda k: k):  # nothing spawned; a count that keeps changing
        now, k, rec = [0.0], [0], {}

        def count():
            k[0] += 1
            return series(k[0])
        done = experiment.settled(count, rec, timeout_s=5, stable_s=1.0, poll_s=0.5, clock=lambda: now[0])
        while not done():
            now[0] += 0.5
            assert now[0] < 50, "never timed out"
        assert rec["pcg_timed_out"] and now[0] == 5.0


def test_m_water_is_murky_and_its_coefficients_sum_to_its_extinction(experiment):
    w = experiment.water
    s, a = w.coefficients()
    assert [x + y for x, y in zip(s, a)] == pytest.approx([e / 100 for e in w.EXTINCTION_PER_M])
    assert min(w.EXTINCTION_PER_M) >= 20.0  # the owner's murky river: the 0.15 m bed hidden (D156.1)
    assert w.EXTINCTION_PER_M[2] > w.EXTINCTION_PER_M[0]  # blue absorbed fastest: brown-green
    assert all(x > 0 for x in s + a) and all(x < y for x, y in zip(s, a))  # a dark river: absorption leads
    assert s == pytest.approx([x * e / 100 for x, e in zip(w.ALBEDO, w.EXTINCTION_PER_M)])


@pytest.mark.parametrize("colour, flow", [
    ((0.5, 0.5, 0.0), (0.0, 0.0)),  # still water: the wind only
    ((0.0, 0.5, 0.4), (-0.4, 0.0)),  # a river flowing west at 0.4 m/s (town's D156.2)
    ((0.5, 1.0, 0.3), (0.0, 0.3)),  # a stream flowing south
    ((1.0, 0.5, 0.15), (0.15, 0.0)),  # a ditch flowing east
])
def test_the_flow_decodes_town_s_colour_east_and_south_in_metres_a_second(experiment, colour, flow):
    w = experiment.water
    assert w.flow_m_s(colour, speed_scale=1.0, wind=(0.0, 0.0)) == pytest.approx(flow)
    windy = w.flow_m_s(colour)
    assert windy == pytest.approx((flow[0] + w.WIND_M_S[0], flow[1] + w.WIND_M_S[1]))
    assert w.flow_m_s(colour, speed_scale=2.0, wind=(0.0, 0.0)) == pytest.approx((2 * flow[0], 2 * flow[1]))


def test_still_water_drifts_slower_than_any_flowing_water(experiment):
    w = experiment.water
    drift = sum(v * v for v in w.flow_m_s((0.5, 0.5, 0.0))) ** 0.5
    assert 0 < drift < 0.1 < 0.15  # moving, yet slower than a ditch's 0.15 m/s
    assert w.DEFAULTS[w.SPEED_SCALE] == 1.0
    # the parameter Interchange fills from a glTF normalTexture: textures' map in water.glb then drops straight in
    assert w.NORMAL == sys.modules["vuckfield_ue"].GLTF_MAPS["normalTexture"]


@pytest.mark.parametrize("blue, colour", [(0.4, (0.0, 1.0, 0.0)), (0.665, (1.0, 0.0, 0.0)), (0.0, (0.0, 0.0, 1.0)),
                                          (0.15, (0.0, 0.0, 1.0)), (0.3, (0.0, 1.0, 0.0))])
def test_the_probe_tells_a_river_read_as_written_from_one_read_as_srgb(experiment, blue, colour):
    # a river's 0.4 m/s: 0.4 as written, 0.665 if the material read the sRGB-encoded byte; a pond's 0 stays 0
    assert experiment.probe_colour(blue) == colour


@pytest.mark.parametrize("good", ["glb:town-centre/water", "glb:west-park/terrain", "glb:town-centre/landmark_0"])
def test_a_glb_variant_names_a_region_and_a_file(experiment, good):
    assert experiment.parse_variant(good) == [("glb", good[4:])]


@pytest.mark.parametrize("bad", ["glb:", "glb:town-centre", "glb:/water", "glb:town-centre/", "glb:Town/water",
                                 "glb:town-centre/water/x", "glb:town-centre/water=1"])
def test_a_typo_in_a_glb_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_water_coefficients_split_the_extinction_by_the_albedo_per_cm(experiment):
    scattering, absorption = experiment.water_coefficients((3.0, 3.0, 3.5), albedo=(0.2, 0.1, 0.0))
    assert scattering == pytest.approx([0.006, 0.003, 0.0])
    assert absorption == pytest.approx([0.024, 0.027, 0.035])
    for name, (_, shading, settings) in experiment.MATERIALS.items():  # every water candidate: a murky river
        if shading == "water":
            s, a = experiment.water_coefficients(settings["extinction"])
            assert all(x > 0 for x in s + a), name
            assert [x + y for x, y in zip(s, a)] == pytest.approx([e / 100 for e in settings["extinction"]])


def test_a_material_variant_draws_every_slot_and_its_undo_puts_each_back(experiment, monkeypatch):
    class Comp:
        def __init__(self, *slots):
            self.slots = list(slots)

        def get_num_materials(self):
            return len(self.slots)

        def get_material(self, i):
            return self.slots[i]

        def set_material(self, i, m):
            self.slots[i] = m

    a, b = Comp("M_water"), Comp("M_a", "M_b")
    monkeypatch.setattr(experiment, "_components", lambda text: [a, b] if text == "/water/" else [])
    monkeypatch.setattr(experiment, "_BUILT", {"slw": "M_slw"})
    undo = experiment._apply("mat", "/water/=slw")
    assert (a.slots, b.slots) == (["M_slw"], ["M_slw", "M_slw"])
    undo()
    assert (a.slots, b.slots) == (["M_water"], ["M_a", "M_b"])


@pytest.mark.parametrize("bad", ["hid:crown_", "hide:", "cvar:r.X", "base:x", "", "prop:HeightFog=1",
                                 "prop:HeightFog.fog_density", "prop:.fog_density=1"])
def test_a_typo_in_a_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_a_property_undo_restores_a_struct_that_reads_through_to_the_property(experiment, monkeypatch):
    u = experiment.unreal

    class Struct:  # like unreal.StructBase as get_editor_property hands it out: a view of the component's own value
        def __init__(self, **fields):
            self.__dict__.update(fields)

        def copy(self):
            return type(self)(**self.__dict__)

    class LinearColor(Struct):
        pass

    monkeypatch.setattr(u, "StructBase", Struct, raising=False)
    monkeypatch.setattr(u, "LinearColor", LinearColor)
    monkeypatch.setattr(u, "EnumBase", type("EnumBase", (), {}), raising=False)
    monkeypatch.setattr(u, "Color", type("Color", (), {}), raising=False)
    fog = LinearColor(r=0.447, g=0.638, b=1.0, a=1.0)
    comp = SimpleNamespace(get_editor_property=lambda name: fog,
                           set_editor_property=lambda name, value: fog.__dict__.update(value.__dict__))  # in place
    monkeypatch.setattr(experiment, "_actor", lambda label: SimpleNamespace(get_editor_property=lambda n: comp))
    undo = experiment._prop("HeightFog.fog_inscattering_luminance=3,0.1,0.1")
    assert (fog.r, fog.g, fog.b) == (3, 0.1, 0.1)
    undo()
    assert (fog.r, fog.g, fog.b, fog.a) == (0.447, 0.638, 1.0, 1.0)


def test_variant_names_make_safe_file_names(experiment):
    assert experiment.slug("noshadow:crown_+cvar:r.Shadow.Virtual.Enable=0") == "noshadow_crown_cvar_r.Shadow.Virtual.Enable_0"
    assert experiment.slug("base") == "base"


def test_an_experiment_pins_the_screen_percentage_as_a_check_does(experiment, tmp_path):
    u, ran = sys.modules["unreal"], []
    fake_cvars(u, ran)
    ticks = []
    u.register_slate_post_tick_callback = lambda cb: ticks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.SystemLibrary.quit_editor = lambda: None
    experiment._steps = lambda spec, summary: iter(())
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"name": "t", "level": "world", "variants": ["base"], "viewpoints": [],
                                "out_dir": str(tmp_path / "exp")}))
    experiment.run(str(spec))
    assert ran == PIN_COMMANDS  # D128.1: before its first step (the steps start on the first tick)
    ticks[0](0.0)  # no steps: the experiment finishes and writes its summary
    summary = json.loads((tmp_path / "exp" / "summary.json").read_text())
    assert summary["screen_percentage"]["r.Editor.Viewport.ScreenPercentage"] == [100.0, 100.0]
