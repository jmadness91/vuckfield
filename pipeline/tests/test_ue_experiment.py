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
