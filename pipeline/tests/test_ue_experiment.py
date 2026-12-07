"""vuckfield_ue.experiment's variant syntax (the editor side is verified by running experiment.ps1)."""
import importlib
import sys
from unittest import mock

import pytest

from test_ue_importer_flow import UE_PY, fake_unreal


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


@pytest.mark.parametrize("bad", ["hid:crown_", "hide:", "cvar:r.X", "base:x", ""])
def test_a_typo_in_a_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_variant_names_make_safe_file_names(experiment):
    assert experiment.slug("noshadow:crown_+cvar:r.Shadow.Virtual.Enable=0") == "noshadow_crown_cvar_r.Shadow.Virtual.Enable_0"
    assert experiment.slug("base") == "base"
