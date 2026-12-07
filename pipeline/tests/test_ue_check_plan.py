"""unreal/Scripts/check_plan.py (D47): what an Unreal check re-checks, carries over and reuses, on a fake repo."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def cp(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("check_plan", ROOT / "unreal" / "Scripts" / "check_plan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "unreal" / "Saved" / "Vuckfield"
    for name, value in {"REPO": tmp_path, "BUILD": tmp_path / "build", "OUT": out, "PLAN": out / "plan.json",
                        "RECORD": out / "verified.json", "INPUTS": out / "pipeline_inputs.json"}.items():
        monkeypatch.setattr(mod, name, value)
    mod.head, mod.status = ["c1"], [""]  # `git rev-parse` answers, `git status --porcelain` output
    monkeypatch.setattr(mod, "git", lambda *a: mod.head[0] if a[0] == "rev-parse" else mod.status[0])
    for rel in ("unreal/Config/DefaultEngine.ini", "unreal/Content/Python/vuckfield_ue/__init__.py",
                "unreal/Content/Python/vuckfield_ue/experiment.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("v1")
    (tmp_path / "unreal" / "Vuckfield.uproject").write_text("{}")
    (tmp_path / "world.json").write_text(json.dumps({"walks": [{"id": "w", "legs": [["a", "a-leg"], ["b", "b-leg"]]}]}))
    world(tmp_path)
    level(tmp_path, "uckfield")
    region(tmp_path, "a", b"terrain A1")
    region(tmp_path, "b", b"terrain B1")
    return mod


def level(root, name):
    maps = root / "unreal" / "Content" / "Vuckfield" / "Maps"
    maps.mkdir(parents=True, exist_ok=True)
    (maps / f"L_{name}.umap").write_bytes(b"level")


def region(root, rid, terrain, built_at="2026-12-07T10:00:00"):
    d = root / "build" / "regions" / rid
    d.mkdir(parents=True, exist_ok=True)
    (d / "terrain.glb").write_bytes(terrain)
    (d / "tree_trunk.glb").write_bytes(b"trunk")
    (d / "trees.json").write_text("[]")
    (d / "stray.glb").write_bytes(terrain + b"not in the manifest, so not imported")
    (d / "manifest.json").write_text(json.dumps({
        "region": rid, "built_at": built_at, "files": {"terrain": {"file": "terrain.glb"}},
        "trees": {"file": "trees.json", "prototypes": {"trunk": {"file": "tree_trunk.glb"}}},
        "walks": [{"id": f"{rid}-leg"}, {"id": f"{rid}-own"}]}))
    level(root, rid)


def world(root, walks=("w",), regions=("a", "b")):
    (root / "build" / "world").mkdir(parents=True, exist_ok=True)
    (root / "build" / "world" / "manifest.json").write_text(json.dumps(
        {"world": "uckfield", "regions": [{"id": r} for r in regions], "walks": [{"id": w} for w in walks]}))


def plan(cp, full=False):
    assert cp.plan([], full, None) == 0
    return json.loads(cp.PLAN.read_text())


def run(cp, p, verdict="PASS"):
    """begin, then the automation.json a run of plan `p` writes, then record; returns record's exit code."""
    cp.begin()
    folders = {f"/Game/Vuckfield/Regions/{r}/terrain/{p['regions'][r]['files']['terrain.glb'][:10]}": [f"/Game/{r}.m"]
               for r in p["regions"]}
    folders["/Game/Vuckfield/World/surround/0000000000"] = ["/Game/surround.m"]
    regions = {r: {"verdict": verdict, "walks": [{"id": f"{r}-own", "reached_m": 9.5, "length_m": 10.0, "ok": True}],
                   "walked_in_world": [f"{r}-leg"]} for r in p["recheck"]}
    cp.OUT.mkdir(parents=True, exist_ok=True)
    (cp.OUT / "automation.json").write_text(json.dumps({
        "started": p["made"], "finished": p["made"], "verdict": verdict, "regions": regions, "import_folders": folders,
        "world": {"verdict": verdict, "walks": [{"id": "w", "reached_m": 19.0, "length_m": 20.0, "ok": True}]}}))
    return cp.record()


def recorded(cp):
    return json.loads(cp.RECORD.read_text()) if cp.RECORD.exists() else None


def test_first_run_is_full_then_nothing_changed_is_nothing(cp, tmp_path):
    p = plan(cp)
    assert p["mode"] == "full" and p["why_full"] == "no passing run recorded"
    assert p["recheck"] == ["a", "b"] and p["reuse"] == {} and p["skip_walks"] == []  # a full run walks every walk
    assert run(cp, p) == 0
    region(tmp_path, "a", b"terrain A1", built_at="2026-12-08T09:00:00")  # rebuilt, same outputs
    p = plan(cp)
    assert p["mode"] == "nothing" and p["recheck"] == [] and not p["world_rebuilt"]
    assert p["carry"] == {r: {"commit": "c1", "date": p["carry"][r]["date"]} for r in ("a", "b")}


def test_only_a_changed_region_is_rechecked_and_the_rest_reused(cp, tmp_path):
    run(cp, plan(cp))
    cp.head[0] = "c2"
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    assert p["mode"] == "changed" and p["recheck"] == ["a"] and list(p["carry"]) == ["b"]
    assert p["carry"]["b"]["commit"] == "c1"
    assert p["world_rebuilt"]  # a region in it changed
    assert p["skip_walks"] == [["a", "a-leg"]]  # its world-walk leg is walked in the world
    assert {d.split("/")[4] for d in p["reuse"]} == {"a", "b", "surround"}  # what the record vouches for
    assert run(cp, p) == 0
    rec = recorded(cp)
    assert rec["regions"]["a"]["commit"] == "c2" and rec["regions"]["b"]["commit"] == "c1"  # carried, not re-dated
    assert rec["regions"]["a"]["walked_in_world"] == ["a-leg"] and rec["world"]["commit"] == "c2"
    assert list(rec["regions"]["a"]["folders"]) == [d for d in json.loads((cp.OUT / "automation.json").read_text())
                                                     ["import_folders"] if "/Regions/a/" in d]


def test_a_failed_run_is_forgotten_even_if_the_change_is_then_reverted(cp, tmp_path):
    """Review 2026-12-07: a failed run leaves its own build in the levels; reverting must not make it 'as verified'."""
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    assert run(cp, plan(cp), verdict="FAIL") == 1
    rec = recorded(cp)
    assert "a" not in rec["regions"] and rec["world"] is None and "b" in rec["regions"]
    region(tmp_path, "a", b"terrain A1")  # reverted: as last verified, but L_a holds the failed build
    p = plan(cp)
    assert p["recheck"] == ["a"] and p["world_rebuilt"]
    assert not any("/Regions/a/" in d for d in p["reuse"])


def test_a_full_run_forgets_everything_when_it_starts(cp, tmp_path):
    run(cp, plan(cp))
    (tmp_path / "unreal" / "Content" / "Python" / "vuckfield_ue" / "__init__.py").write_text("v2")
    p = plan(cp)
    assert p["mode"] == "full" and "Unreal side" in p["why_full"] and p["reuse"] == {}
    cp.begin()
    assert recorded(cp) is None


def test_a_file_the_importer_does_not_load_changes_nothing(cp, tmp_path):
    run(cp, plan(cp))
    (tmp_path / "build" / "regions" / "a" / "stray.glb").write_bytes(b"other")
    (tmp_path / "unreal" / "Content" / "Python" / "vuckfield_ue" / "experiment.py").write_text("v2")
    assert plan(cp)["mode"] == "nothing"


def test_a_world_change_alone_rebuilds_the_world_only(cp, tmp_path):
    run(cp, plan(cp))
    world(tmp_path, walks=("w", "a new walk"))
    p = plan(cp)
    assert p["mode"] == "changed" and p["recheck"] == [] and p["world_rebuilt"] and p["skip_walks"] == []


def test_the_world_is_rebuilt_if_its_level_is_gone_or_was_not_built_with_these_regions(cp, tmp_path):
    run(cp, plan(cp))
    (tmp_path / "unreal" / "Content" / "Vuckfield" / "Maps" / "L_uckfield.umap").unlink()
    assert plan(cp)["world_rebuilt"]
    level(tmp_path, "uckfield")
    rec = recorded(cp)
    rec["world"]["regions"]["b"] = "an older b"  # e.g. a run without a world in between
    cp.RECORD.write_text(json.dumps(rec))
    assert plan(cp)["world_rebuilt"]


def test_the_unreal_side_the_planner_or_the_engine_changing_rechecks_everything(cp, tmp_path):
    run(cp, plan(cp))
    rec = recorded(cp)
    (tmp_path / "unreal" / "Scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "unreal" / "Scripts" / "check_plan.py").write_text("other rules")
    assert plan(cp)["mode"] == "full"
    (tmp_path / "unreal" / "Scripts" / "check_plan.py").unlink()
    rec["engine"] = "5.7.0-1"
    cp.RECORD.write_text(json.dumps(rec))
    engine = tmp_path / "UE" / "Engine" / "Build"
    engine.mkdir(parents=True)
    (engine / "Build.version").write_text(json.dumps(
        {"MajorVersion": 5, "MinorVersion": 8, "PatchVersion": 4, "Changelist": 1}))
    cp.plan([], False, str(tmp_path / "UE"))
    assert json.loads(cp.PLAN.read_text())["why_full"] == "the engine changed (5.7.0-1 -> 5.8.4-1)"
    assert plan(cp, full=True)["why_full"] == "asked for"


def test_a_region_whose_level_is_gone_is_rechecked(cp, tmp_path):
    run(cp, plan(cp))
    (tmp_path / "unreal" / "Content" / "Vuckfield" / "Maps" / "L_b.umap").unlink()
    assert plan(cp)["recheck"] == ["b"]


def test_record_refuses_a_failed_run_or_outputs_changed_during_it(cp, tmp_path):
    p = plan(cp)
    assert run(cp, p, verdict="FAIL") == 1 and recorded(cp) is None
    p = plan(cp)
    cp.begin()
    region(tmp_path, "b", b"terrain B2")  # rebuilt under the run
    (cp.OUT / "automation.json").write_text(json.dumps({"started": p["made"], "verdict": "PASS", "regions": {}}))
    assert cp.record() == 1 and recorded(cp) is None


def test_a_run_with_uncommitted_changes_is_recorded_as_such(cp):
    cp.status[0] = " M unreal/Content/Python/vuckfield_ue/__init__.py"
    run(cp, plan(cp))
    assert recorded(cp)["regions"]["a"]["commit"] == "c1+uncommitted"


def test_pipeline_builds_everything_unless_its_inputs_are_those_build_was_made_from(cp, tmp_path):
    ids, inputs = ["a", "b"], {"pipeline/vuckfield": "tree1"}
    last = {"inputs": inputs, "outputs": {r: cp.region_print(r)["fingerprint"] for r in ids}}
    assert cp.to_build(ids, False, False, inputs, False, last) == []
    assert cp.to_build(ids, False, False, {"pipeline/vuckfield": "tree2"}, False, last) == ids
    assert cp.to_build(ids, False, False, inputs, True, last) == ids   # uncommitted pipeline changes
    assert cp.to_build(ids, True, False, inputs, False, last) == ids   # -Rebuild
    region(tmp_path, "b", b"terrain B2")  # build/ touched since: that region again
    assert cp.to_build(ids, False, False, inputs, False, last) == ["b"]
    assert cp.to_build(ids + ["c"], False, True, inputs, False, last) == ["c"]  # --missing: not built yet


def test_only_regions_built_from_the_inputs_are_recorded_as_built_from_them(cp, tmp_path):
    """Review 2026-12-07: `-Rebuild -Regions a` after a code change recorded b, still the old code's, as current."""
    old, new = {"pipeline/vuckfield": "tree1"}, {"pipeline/vuckfield": "tree2"}
    last = {"inputs": old, "outputs": {r: cp.region_print(r)["fingerprint"] for r in ("a", "b")}}
    assert set(cp.outputs_from(new, last, ["a"])) == {"a"}
    assert set(cp.outputs_from(old, last, ["a"])) == {"a", "b"}
    region(tmp_path, "b", b"terrain B by hand")
    assert set(cp.outputs_from(old, last, ["a"])) == {"a"}


def test_pipeline_inputs_see_the_download_cache_and_the_packages(cp, tmp_path):
    (tmp_path / "data" / "cache" / "a").mkdir(parents=True)
    (tmp_path / "data" / "cache" / "a" / "dtm.tif").write_bytes(b"dtm")
    first, dirty = cp.pipeline_inputs()
    assert not dirty
    (tmp_path / "data" / "cache" / "a" / "aerial.tif.part").write_bytes(b"half a download")
    assert cp.pipeline_inputs()[0] == first
    (tmp_path / "data" / "cache" / "a" / "aerial.tif").write_bytes(b"photo")
    assert cp.pipeline_inputs()[0]["data/cache"] != first["data/cache"]
    site = tmp_path / "pipeline" / ".venv" / "Lib" / "site-packages"
    site.mkdir(parents=True)
    (site / "numpy-2.1.0.dist-info").mkdir()
    assert cp.pipeline_inputs()[0]["packages"] != first["packages"]


def test_the_surrounds_own_downloads_are_not_a_pipeline_input(cp, tmp_path):
    """`python -m vuckfield surround` runs after the region builds every time; its DTM must not force a rebuild."""
    (tmp_path / "data" / "cache" / "surround").mkdir(parents=True)
    first = cp.pipeline_inputs()[0]
    (tmp_path / "data" / "cache" / "surround" / "ring_400.tif").write_bytes(b"coarse dtm")
    assert cp.pipeline_inputs()[0] == first
