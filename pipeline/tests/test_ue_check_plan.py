"""unreal/Scripts/check_plan.py (D47): what an Unreal check re-checks, carries over and reuses, on a fake repo."""
import importlib.util
import json
import os
import subprocess
import sys
import types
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
                        "RECORD": out / "verified.json",
                        "PRESTART": out / "prestart.json", "GO": out / "go.json", "READY": out / "ready",
                        "CAMERAS": out / "cameras", "CAMERAS_DONE": out / "cameras_done.json",
                        "REGISTRY": tmp_path / "world-builder" / "cameras"}.items():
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


# Two regions side by side, 1 km square each, a west of b; the world's origin is on their seam (BNG 1000, 1000), so in
# world cm a spans x -100000..0 and b 0..100000, both y -50000..50000 (D57's geometry).
ORIGINS = {"a": 500, "b": 1500}
# World walks: "w" crosses the seam; "b-only" stays 600 m east of a, far from it. Viewpoints: one in a looking east
# over the seam; two 950 m east of a, one looking away from it and one back at it.
ROUTES = {"w": [[-50000, 0, 0], [50000, 0, 0]], "b-only": [[60000, 0, 0], [90000, 0, 0]]}
VIEWS = [{"id": "a--seam", "location_cm": [-1000, 0, 200], "rotation_deg": {"pitch": 0, "yaw": 0, "roll": 0}},
         {"id": "b--east", "location_cm": [95000, 0, 200], "rotation_deg": {"pitch": 0, "yaw": 0, "roll": 0}},
         {"id": "b--west", "location_cm": [95000, 0, 200], "rotation_deg": {"pitch": 0, "yaw": 180, "roll": 0}}]


def region(root, rid, terrain, built_at="2026-12-07T10:00:00", bounds=None, trees=(), y_north=(-500, 500)):
    """bounds: the terrain's bounds_local_m, if it reaches past the region's box; trees: [x_cm, y_cm (south),
    crown_radius_m] rows."""
    d = root / "build" / "regions" / rid
    d.mkdir(parents=True, exist_ok=True)
    (d / "terrain.glb").write_bytes(terrain)
    (d / "tree_trunk.glb").write_bytes(b"trunk")
    (d / "trees.json").write_text(json.dumps({"fields": ["x_cm", "y_cm", "ground_z_cm", "height_m", "crown_radius_m",
                                                         "crown_variant", "yaw_deg"],
                                              "trees": [[x, y, 0, 10, r, 0, 0] for x, y, r in trees]}))
    (d / "stray.glb").write_bytes(terrain + b"not in the manifest, so not imported")
    terrain_entry = {"file": "terrain.glb",
                     "bounds_local_m": bounds or {"x_east": [-500, 500], "y_north": list(y_north), "z": [0, 1]}}
    (d / "manifest.json").write_text(json.dumps({
        "region": rid, "built_at": built_at, "files": {"terrain": terrain_entry},
        "trees": {"file": "trees.json", "prototypes": {"trunk": {"file": "tree_trunk.glb"}}},
        "coordinates": {"origin_bng": {"e": ORIGINS.get(rid, 5000), "n": 1000},
                        "extent_local_m": {"x_east": [-500, 500], "y_north": list(y_north)}},
        "walks": [{"id": f"{rid}-leg"}, {"id": f"{rid}-own"}]}))
    level(root, rid)


def world(root, walks=("w",), regions=("a", "b"), views=(), surround=b""):
    (root / "build" / "world").mkdir(parents=True, exist_ok=True)
    if surround:
        (root / "build" / "world" / "surround.glb").write_bytes(surround)
    (root / "build" / "world" / "manifest.json").write_text(json.dumps(
        {"world": "uckfield", "origin_bng": {"e": 1000, "n": 1000}, "regions": [{"id": r} for r in regions],
         "walks": [{"id": w, "points_cm": ROUTES.get(w, ROUTES["w"])} for w in walks], "viewpoints": list(views)}))


def plan(cp, full=False, pace="sprint", quick=False, afters=True):
    """afters: as a tier's run (build_headless.ps1 passes --afters when it ran prestart)."""
    assert cp.plan([], full, None, pace, quick, afters) == 0
    return json.loads(cp.PLAN.read_text())


def terrain_folder(p, r):
    """The import folder vuckfield_ue gives region r's terrain.glb: Regions/<id, _ for ->/terrain/<sha1[:10]>."""
    return f"/Game/Vuckfield/Regions/{r.replace('-', '_')}/terrain/{p['regions'][r]['files']['terrain.glb'][:10]}"


def run(cp, p, verdict="PASS", cameras=None, smoke=True, started=None):
    """begin, then the automation.json a run of plan `p` writes (the world walks and viewpoints it names; a quick
    plan's smoke walk), then record; returns record's exit code. cameras: automation's "cameras" (#103). started: a
    streamed run's start, before its plan was made (#103); it names the plan it read."""
    cp.begin()
    folders = {terrain_folder(p, r): [f"/Game/{r}.m"] for r in p["regions"]}
    folders["/Game/Vuckfield/World/surround/0000000000"] = ["/Game/surround.m"]
    regions = {r: {"verdict": verdict, "walks": [{"id": f"{r}-own", "reached_m": 9.5, "length_m": 10.0, "ok": True}],
                   "walked_in_world": [f"{r}-leg"]} for r in p["recheck"]}
    shots = cp.OUT / "screenshots" / "world"
    shots.mkdir(parents=True, exist_ok=True)
    for v in p["world_shots"]:
        (shots / f"{v}.png").write_bytes(f"{v} shot on {p['commit']}".encode())
    if p["mode"] == "quick":
        regions = {}
    walked = p["world_walks"] + ([p["smoke_walk"]] if p.get("smoke_walk") and smoke else [])
    (cp.OUT / "automation.json").write_text(json.dumps({
        "started": started or p["made"], "finished": p["made"], "verdict": verdict, "regions": regions,
        "import_folders": folders, **({"plan": {"made": p["made"], "mode": p["mode"]}} if started else {}),
        "screenshots": True, "walks": True, "cameras": cameras or {},
        "world": {"verdict": verdict,
                  "walks": [{"id": w, "reached_m": 19.0, "length_m": 20.0, "ok": True, "pace": p["pace"]}
                            for w in walked],
                  "screenshots": [{"id": v, "file": str(shots / f"{v}.png"), "ok": True} for v in p["world_shots"]]}}))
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


def test_pipeline_builds_the_regions_stale_by_their_records(cp, tmp_path):
    """#122: what to build is the pipeline's own per-region record (vuckfield.inputs.stale, D108.2), not one
    fingerprint of everything: a region whose inputs are as its build read them is kept."""
    stale = {"a": {"why": [], "seconds": 10}, "b": {"why": ["region"], "seconds": 5}}
    assert cp.to_build(["a", "b"], False, False, stale) == ["b"]
    assert cp.to_build(["a"], False, False, stale) == []                # asked for a alone
    assert cp.to_build(["a", "b"], True, False, stale) == ["a", "b"]    # -Rebuild
    assert cp.to_build(["a", "b"], False, True, stale) == []            # --missing: both built
    (tmp_path / "build" / "regions" / "b" / "manifest.json").unlink()
    assert cp.to_build(["a", "b"], False, True, stale) == ["b"]         # --missing: b not built
    stale["a"]["why"] = ["no inputs.json (built before D108.2)"]
    assert cp.to_build(["a", "b"], False, False, stale) == ["a", "b"]


def fake_pipeline(cp, tmp_path, monkeypatch, stale, codes=None):
    """The regions in `stale` defined; stale_regions answers `stale`; every subprocess is recorded, none run: a
    build's return code from `codes` (0 otherwise). Returns the calls."""
    (tmp_path / "regions").mkdir(exist_ok=True)
    for r in stale:
        (tmp_path / "regions" / f"{r}.json").write_text("{}")
    monkeypatch.setattr(cp, "stale_regions", lambda ids: {r: stale[r] for r in ids})
    calls, codes = [], codes or {}

    def run(args, **kw):
        if args[1] == "-c":
            what = "align" if args[2] == cp.ALIGN else "?"
        else:
            what = args[-1]
        calls.append(what)
        return types.SimpleNamespace(returncode=codes.get(what, 0))

    monkeypatch.setattr(cp.subprocess, "run", run)
    return calls


def test_the_pipeline_step_builds_the_stale_longest_first(cp, tmp_path, monkeypatch):
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": [], "seconds": 300},
                                                      "b": {"why": ["code"], "seconds": 20},
                                                      "c": {"why": ["data"], "seconds": 200}})
    assert cp.pipeline([], False, False, 1) == 0
    assert calls == ["align", "c", "b"]  # a, as built, is never built; c took longer last time
    assert sorted(f.name for f in cp.READY.iterdir()) == ["a", "b", "c"]


def test_nothing_stale_builds_nothing(cp, tmp_path, monkeypatch):
    """Every record current: nothing is built, every region is ready at once. (A world.json change alone, a walk or
    a viewpoint, leaves every record current: checked in #122's review; build_headless.ps1 rejoins the world.)"""
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": [], "seconds": 3}, "b": {"why": [], "seconds": 4}})
    assert cp.pipeline([], False, False, 1) == 0
    assert calls == []
    assert sorted(f.name for f in cp.READY.iterdir()) == ["a", "b"]


def test_a_failed_build_is_retried_alone_and_a_failure_fails_the_step(cp, tmp_path, monkeypatch):
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": ["code"], "seconds": 3},
                                                      "b": {"why": ["code"], "seconds": 4}}, codes={"a": 1})
    assert cp.pipeline([], False, False, 1) == 1
    assert calls == ["align", "b", "a", "a"]
    assert sorted(f.name for f in cp.READY.iterdir()) == ["b"]


def test_the_records_are_read_by_the_pipelines_own_stale(cp, monkeypatch):
    """The snippet check_plan runs in the venv: vuckfield.inputs on the real repo, one entry per region asked, and the
    time `build changed` expects (a region with no record is guessed from its area, never 0: the first check after
    D108.2 had no records, and town-centre, the longest, must still start in the first round)."""
    monkeypatch.setattr(cp, "REPO", ROOT)
    ids = sorted(p.stem for p in (ROOT / "regions").glob("*.json"))
    got = cp.stale_regions(ids)
    assert sorted(got) == ids
    from vuckfield import cli, inputs
    took = {r: (inputs.recorded(r) or {}).get("seconds", 0) for r in ids}
    for r in ids:
        assert got[r]["why"] == inputs.stale(r)
        assert got[r]["seconds"] == pytest.approx(cli.expected_seconds(r, took)) and got[r]["seconds"] > 0


def test_the_snippet_reads_each_regions_record_and_its_staleness(cp, monkeypatch, capsys):
    """Review of #122: on a repo where regions have records, the seconds come from them; a region without one is
    guessed from its area at the others' rate (cli.expected_seconds); `why` is inputs.stale's."""
    from vuckfield import cli, inputs
    records = {"a": {"seconds": 120}, "b": None, "c": {"seconds": 30}}
    monkeypatch.setattr(inputs, "recorded", lambda r: records[r])
    monkeypatch.setattr(inputs, "stale", lambda r: {"a": [], "b": ["no inputs.json (built before D108.2)"],
                                                     "c": ["data"]}[r])
    monkeypatch.setattr(cli, "_area", lambda r: {"a": 2.0, "b": 3.0, "c": 1.0}[r])
    monkeypatch.setattr(sys, "argv", ["-c", "a", "b", "c"])
    exec(compile(cp.STALE, "<check_plan.STALE>", "exec"), {})
    got = json.loads(capsys.readouterr().out)
    assert got["a"] == {"why": [], "seconds": 120} and got["c"] == {"why": ["data"], "seconds": 30}
    assert got["b"]["why"] == ["no inputs.json (built before D108.2)"]
    assert got["b"]["seconds"] == pytest.approx(3.0 * (120 + 30) / (2.0 + 1.0))  # its area at the others' rate


def test_an_unknown_region_is_refused(cp, tmp_path, monkeypatch, capsys):
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": ["code"], "seconds": 3}})
    assert cp.pipeline(["a", "zz"], False, False, 1) == 2
    assert calls == [] and "no such region: zz" in capsys.readouterr().out


def test_force_and_missing_build_without_the_records_if_they_cannot_be_read(cp, tmp_path, monkeypatch):
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": [], "seconds": 3}, "b": {"why": [], "seconds": 9}})

    def broken(ids):
        raise RuntimeError("reading the regions' build records failed: boom")

    monkeypatch.setattr(cp, "stale_regions", broken)
    assert cp.pipeline([], True, False, 1) == 0
    assert calls == ["align", "a", "b"]  # -Rebuild: every region, in name order
    with pytest.raises(RuntimeError):
        cp.pipeline([], False, False, 1)  # a check needs them: no silent full rebuild, no silent skip


def test_missing_keeps_a_built_region_and_says_it_is_stale(cp, tmp_path, monkeypatch, capsys):
    calls = fake_pipeline(cp, tmp_path, monkeypatch, {"a": {"why": ["code"], "seconds": 3},
                                                      "c": {"why": ["not built"], "seconds": 0}})
    assert cp.pipeline([], False, True, 1) == 0
    out = capsys.readouterr().out
    assert calls == ["align", "c"] and "kept (code)" in out and "rebuild (not built)" in out


def test_a_changed_region_rewalks_and_reshoots_only_the_world_near_it(cp, tmp_path):
    """D57: the world level is rebuilt, but a world walk or viewpoint far from every change keeps its verification."""
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    p = plan(cp)
    assert p["world_walks"] == ["w", "b-only"] and p["world_shots"] == ["a--seam", "b--east", "b--west"]
    assert run(cp, p) == 0
    cp.head[0] = "c2"
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    assert p["mode"] == "changed" and p["world_rebuilt"]
    assert p["world_walks"] == ["w"]  # crosses into a; b-only stays 600 m from it
    assert p["world_shots"] == ["a--seam", "b--west"]  # stands in a; looks back at a from 950 m
    assert [(w["id"], w["commit"]) for w in p["world_carry"]["walks"]] == [("b-only", "c1")]
    assert list(p["world_carry"]["shots"]) == ["b--east"] and p["world_carry"]["shots"]["b--east"]["commit"] == "c1"
    assert run(cp, p) == 0
    rec = recorded(cp)["world"]
    assert {w["id"]: w["commit"] for w in rec["walks"]} == {"w": "c2", "b-only": "c1"}
    assert {v: s["commit"] for v, s in rec["shots"].items()} == {"a--seam": "c2", "b--west": "c2", "b--east": "c1"}
    assert recorded(cp)["last_run"]["world_walks"] == ["w"]


def test_a_region_carried_over_but_newer_than_the_worlds_record_counts_as_changed(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    rec = recorded(cp)
    rec["world"]["regions"]["b"] = "an older b"  # e.g. b re-checked in a run without a world
    cp.RECORD.write_text(json.dumps(rec))
    p = plan(cp)
    assert p["recheck"] == [] and p["world_rebuilt"]
    assert p["world_walks"] == ["w", "b-only"] and p["world_shots"] == ["a--seam", "b--east", "b--west"]


def test_the_surround_or_world_json_changing_rechecks_every_world_walk_and_viewpoint(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    world(tmp_path, walks=("w", "b-only"), views=VIEWS, surround=b"a new surround")
    p = plan(cp)
    assert p["world_walks"] == ["w", "b-only"] and p["world_shots"] == ["a--seam", "b--east", "b--west"]
    run(cp, p)
    assert plan(cp)["mode"] == "nothing"
    (tmp_path / "world.json").write_text(json.dumps({"walks": [{"id": "w", "legs": [["a", "a-leg"]]}]}))
    region(tmp_path, "a", b"terrain A2")  # alone, it would carry b-only and b--east over (the test above)
    p = plan(cp)
    assert p["world_rebuilt"] and p["world_walks"] == ["w", "b-only"] and len(p["world_shots"]) == 3


def test_a_world_walk_whose_own_entry_changed_is_walked_again_far_from_any_change(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    ROUTES["b-only"] = [[60000, 0, 0], [90000, 1000, 0]]
    try:
        world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    finally:
        ROUTES["b-only"] = [[60000, 0, 0], [90000, 0, 0]]
    p = plan(cp)
    assert p["recheck"] == [] and p["world_walks"] == ["b-only"] and p["world_shots"] == []


def test_a_record_from_before_world_carry_over_rechecks_the_whole_world(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    rec = recorded(cp)
    for k in ("rest", "shots", "walk_prints", "view_prints"):
        del rec["world"][k]
    cp.RECORD.write_text(json.dumps(rec))
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    assert p["world_walks"] == ["w", "b-only"] and len(p["world_shots"]) == 3 and p["world_carry"]["walks"] == []


def test_record_refuses_a_world_walk_or_viewpoint_neither_checked_nor_carried(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    p = plan(cp)
    p["world_walks"] = ["w"]  # as if the editor had walked only one
    assert run(cp, p) == 1 and recorded(cp) is None
    p = plan(cp)
    p["world_shots"] = ["a--seam", "b--east"]
    assert run(cp, p) == 1 and recorded(cp) is None


def test_a_walk_is_near_a_box_it_passes_between_its_points(cp):
    box = (0, 0, 10000, 10000)  # 100 m square
    assert cp.walk_near([[-100000, 5000, 0], [100000, 5000, 0]], box)  # straight through, points 1 km off
    assert cp.walk_near([[-100000, 15500, 0], [100000, 15500, 0]], box)  # 55 m south of it: within 50 + LOST_M
    assert not cp.walk_near([[-100000, 16500, 0], [100000, 16500, 0]], box)  # 65 m south of it
    assert cp.walk_near([[5000, 5000, 0]], box) and cp.walk_near([[0, 0, 0]], None)


def test_the_walk_margin_allows_for_the_walker_straying_from_its_route():
    import re
    walk = (ROOT / "unreal" / "Content" / "Python" / "vuckfield_ue" / "walk.py").read_text()
    spec = importlib.util.spec_from_file_location("check_plan_consts", ROOT / "unreal" / "Scripts" / "check_plan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.LOST_M == float(re.search(r"^LOST_M = ([0-9.]+)", walk, re.M).group(1))


def test_a_view_sees_a_box_in_its_field_of_view_at_any_distance_or_right_beside_it(cp):
    box = (100000, -5000, 110000, 5000)  # 1 km east of the camera, 100 m square
    at = lambda yaw, x=0, y=0: {"location_cm": [x, y, 200], "rotation_deg": {"yaw": yaw}}
    assert cp.view_sees(at(0), box) and cp.view_sees(at(55), box) and cp.view_sees(at(-55), box)
    assert not cp.view_sees(at(90), box) and not cp.view_sees(at(180), box)
    assert cp.view_sees(at(0, x=-300000), box)  # 4 km away: an aerial sees that far
    assert cp.view_sees(at(180, x=125000), box)  # 150 m past it, looking away: beside it
    assert cp.view_sees(at(0), None)


def test_world_y_is_south_and_yaw_90_looks_south(cp):
    """Unreal's yaw 0 looks along +x (east), 90 along +y (south); BNG north is world -y."""
    south = (-5000, 100000, 5000, 110000)  # 1 km south of a camera at the origin
    at = lambda yaw: {"location_cm": [0, 0, 200], "rotation_deg": {"yaw": yaw}}
    assert cp.view_sees(at(90), south) and not cp.view_sees(at(-90), south)


def test_a_regions_extent_is_what_it_draws_with_north_up(cp, tmp_path):
    """a's box is x -100000..0 in world cm; its y_north -200..500 m puts it 500 m north (y -50000) to 200 m south."""
    region(tmp_path, "a", b"terrain A1", y_north=(-200, 500))
    assert cp.region_box_cm("a", {"e": 1000, "n": 1000}) == [-100000, -50000, 0, 20000]
    region(tmp_path, "a", b"terrain A1", y_north=(-200, 500),
           bounds={"x_east": [-500, 514], "y_north": [-200, 500], "z": [0, 1]},  # a terrain apron 14 m east
           trees=[[-49000, 21000, 5.0]])  # a crown 210 m south of the origin, 5 m across
    assert cp.region_box_cm("a", {"e": 1000, "n": 1000}) == [-100000, -50000, 1400, 21500]
    assert cp.region_box_cm("gone", {"e": 1000, "n": 1000}) is None
    m = json.loads((tmp_path / "build" / "regions" / "a" / "manifest.json").read_text())
    m["files"]["roads"] = {"file": "roads.glb"}  # a mesh that does not say how far it reaches
    (tmp_path / "build" / "regions" / "a" / "manifest.json").write_text(json.dumps(m))
    assert cp.region_box_cm("a", {"e": 1000, "n": 1000}) is None


def test_a_walk_near_what_a_changed_region_drew_before_is_walked_again(cp, tmp_path):
    """Its terrain reached 600 m into b (an apron, say) when the world was verified: that may have shrunk."""
    region(tmp_path, "a", b"terrain A1", bounds={"x_east": [-500, 1150], "y_north": [-500, 500], "z": [0, 1]})
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    assert plan(cp)["world_walks"] == ["w", "b-only"]


def test_a_walk_last_walked_at_another_pace_is_walked_again(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    p = plan(cp, pace="walk")  # nothing else changed: the world is still played at the new pace
    assert p["mode"] == "changed" and p["world_walks"] == ["w", "b-only"] and p["world_shots"] == []
    region(tmp_path, "a", b"terrain A2")
    assert plan(cp)["world_walks"] == ["w"] and plan(cp, pace="walk")["world_walks"] == ["w", "b-only"]


def test_a_check_is_full_once_the_last_full_one_is_a_day_old(cp, tmp_path):
    run(cp, plan(cp))
    assert plan(cp)["mode"] == "nothing"
    rec = recorded(cp)
    rec["full_date"] = "2026-12-01T09:00:00"
    cp.RECORD.write_text(json.dumps(rec))
    p = plan(cp)
    assert p["mode"] == "full" and "no full check" in p["why_full"] and p["world_carry"]["walks"] == []
    run(cp, p)
    assert plan(cp)["mode"] == "nothing" and recorded(cp)["full_date"] == p["made"]


def test_a_carried_shot_whose_file_is_gone_or_replaced_is_shot_again(cp, tmp_path):
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    assert plan(cp)["world_shots"] == ["a--seam", "b--west"]
    (cp.OUT / "screenshots" / "world" / "b--east.png").write_bytes(b"something else")
    assert plan(cp)["world_shots"] == ["a--seam", "b--east", "b--west"]
    (cp.OUT / "screenshots" / "world" / "b--east.png").unlink()
    assert plan(cp)["world_shots"] == ["a--seam", "b--east", "b--west"]


def test_a_region_rechecked_for_its_lost_level_has_its_world_walks_walked(cp, tmp_path):
    """Review 2026-12-08: its legs go to skip_walks, so the world walks through it must not be carried."""
    world(tmp_path, walks=("w", "b-only"), views=VIEWS)
    run(cp, plan(cp))
    (tmp_path / "unreal" / "Content" / "Vuckfield" / "Maps" / "L_a.umap").unlink()
    p = plan(cp)
    assert p["recheck"] == ["a"] and ["a", "a-leg"] in p["skip_walks"] and p["world_walks"] == ["w"]


def test_record_refuses_a_run_that_skipped_its_screenshots_or_walks(cp, tmp_path):
    p = plan(cp)
    cp.begin()
    (cp.OUT / "automation.json").write_text(json.dumps({"started": p["made"], "verdict": "PASS", "regions": {},
                                                        "screenshots": True, "walks": False}))
    assert cp.record() == 1 and recorded(cp) is None


# --- the tiers (#103) ------------------------------------------------------------------------------------------------

def test_a_quick_check_imports_what_the_world_level_lacks_and_leaves_the_region_levels_vouched(cp, tmp_path):
    world(tmp_path, views=VIEWS)
    assert run(cp, plan(cp)) == 0  # full: the record's first
    full = recorded(cp)
    cp.head[0] = "c2"
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp, quick=True)
    assert p["mode"] == "quick" and p["recheck"] == ["a"] and p["why_all"] is None and not p["full_due"]
    assert p["world_shots"] == ["a--seam", "b--west"] and p["world_walks"] == [] and p["smoke_walk"] == "w"
    assert {d.split("/")[4] for d in p["reuse"]} == {"a", "b", "surround"}
    cp.begin()
    assert recorded(cp)["regions"] == full["regions"]  # no region level is rebuilt
    assert recorded(cp)["level"] is None and recorded(cp)["world"] == full["world"]  # the world level is; D57's
    # record of what was walked and shot with which regions stays true
    assert run(cp, p) == 0
    rec = recorded(cp)
    assert rec["regions"] == full["regions"] and rec["world"] == full["world"]  # a quick run walked nothing
    assert rec["level"]["mode"] == "quick" and rec["level"]["commit"] == "c2" and rec["level"]["walks"] == []
    assert rec["level"]["regions"]["a"] == p["regions"]["a"]["fingerprint"]
    assert rec["quick"]["commit"] == "c2" and rec["last_run"]["mode"] == "quick"
    assert set(rec["level"]["shots"]) == {v["id"] for v in VIEWS}  # b--east carried from the full run
    assert rec["level"]["shots"]["b--east"]["commit"] == "c1" and rec["level"]["shots"]["a--seam"]["commit"] == "c2"
    assert plan(cp, quick=True)["mode"] == "nothing"
    region(tmp_path, "b", b"terrain B2")
    assert plan(cp, quick=True)["recheck"] == ["b"]  # against what the world level holds, not the full record
    p = plan(cp)  # a changed (D47) run after a quick one: near what changed since D57's record, as ever
    assert p["mode"] == "changed" and p["recheck"] == ["a", "b"] and set(p["world_walks"]) == {"w"}
    region(tmp_path, "b", b"terrain B1")  # b back as the full run had it: only a changed since D57's record
    p = plan(cp)
    assert p["recheck"] == ["a"] and p["world_shots"] == ["a--seam", "b--west"]  # b--east is carried, as D57 does


def test_a_quick_run_must_walk_its_smoke_walk(cp, tmp_path):
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    assert run(cp, plan(cp, quick=True), smoke=False) == 1


def test_a_quick_check_imports_everything_when_the_unreal_side_changed(cp, tmp_path):
    run(cp, plan(cp))
    (tmp_path / "unreal" / "Content" / "Python" / "vuckfield_ue" / "__init__.py").write_text("v2")
    p = plan(cp, quick=True)
    assert p["mode"] == "quick" and p["recheck"] == ["a", "b"] and p["reuse"] == {} and "Unreal side" in p["why_all"]


def test_a_record_from_before_the_tiers_says_what_the_world_level_holds(cp, tmp_path):
    run(cp, plan(cp))
    rec = recorded(cp)
    del rec["level"]
    cp.save(cp.RECORD, rec)
    assert cp.level_record(rec) == rec["world"]
    assert plan(cp, quick=True)["mode"] == "nothing"


def test_a_full_check_is_due_a_day_after_the_last(cp, tmp_path):
    run(cp, plan(cp))
    rec = recorded(cp)
    rec["full_date"] = "2026-01-01T00:00:00"
    cp.save(cp.RECORD, rec)
    region(tmp_path, "a", b"terrain A2")
    assert plan(cp, quick=True)["full_due"]


def test_a_change_to_a_regions_parked_cars_alone_changes_its_print(cp, tmp_path):
    """#157: the importer draws a stand-in for each row of cars.json, so its bytes are in the region's print; a
    manifest with no cars (count 0, every region but the first slice's) lists no cars.json."""
    d = tmp_path / "build" / "regions" / "a"
    m = json.loads((d / "manifest.json").read_text())
    (d / "cars.json").write_text('{"fields": [], "cars": [[1]]}')
    m["cars"] = {"file": "cars.json", "count": 0}
    (d / "manifest.json").write_text(json.dumps(m))
    assert "cars.json" not in cp.region_print("a")["files"]
    m["cars"]["count"] = 1
    (d / "manifest.json").write_text(json.dumps(m))
    first = cp.region_print("a")
    assert "cars.json" in first["files"]
    (d / "cars.json").write_text('{"fields": [], "cars": [[2]]}')  # the same size, other bytes: the manifest is as was
    assert cp.region_print("a")["fingerprint"] != first["fingerprint"]


def test_the_shots_of_a_passing_run_are_kept_with_the_prints_that_drew_them(cp, tmp_path):
    """#146's contract with shots_report.keep: after a passing run, full or quick, the record's level matches the run's
    plan, so the shots kept then (baseline-full after a full, previous before the next quick) carry its regions' and
    world's prints; a plan made since, or a run begun and not passed, leaves them none."""
    spec = importlib.util.spec_from_file_location("shots_report", ROOT / "unreal" / "Scripts" / "shots_report.py")
    sr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sr)
    world(tmp_path, views=VIEWS, surround=b"surround 1")
    p = plan(cp)
    assert run(cp, p) == 0
    assert sr.kept_drawn(cp.OUT) == {
        **{r: {"fingerprint": p["regions"][r]["fingerprint"], "files": p["regions"][r]["files"]} for r in ("a", "b")},
        "world": {"fingerprint": p["world"]["fingerprint"], "files": p["world"]["files"]}}
    assert set(p["regions"]["a"]["files"]) == {"terrain.glb", "tree_trunk.glb", "trees.json"}
    assert "surround.glb" in p["world"]["files"]
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp, quick=True)
    assert sr.kept_drawn(cp.OUT) is None  # planned, not run: the world level is still the full run's
    assert run(cp, p) == 0
    assert sr.kept_drawn(cp.OUT)["a"]["files"] == p["regions"]["a"]["files"]
    p = plan(cp, full=True)  # the same bytes as the level: only begin can void what the kept shots would carry
    assert sr.kept_drawn(cp.OUT) is not None
    assert run(cp, p, verdict="FAIL") == 1
    assert sr.kept_drawn(cp.OUT) is None  # begin voided the level


def camera_file(root, stem, cams=None):
    d = root / "world-builder" / "cameras"
    d.mkdir(parents=True, exist_ok=True)
    cams = cams or [{"id": "x", "camera": "100,200,5000,-10,45"}]
    (d / f"{stem}.json").write_text(json.dumps({"issue": 1, "lane": "town", "what": "w", "cameras": cams}))


def fake_placing(cp, monkeypatch):
    """cameras.py's placing (it reads build/'s glbs): a camera form placed as given."""
    class Cams:
        @staticmethod
        def origin(repo):
            return (1000.0, 1000.0)

        @staticmethod
        def prepare(paths, build, o):
            out = {}
            for p in paths:
                f = json.loads(p.read_text())
                out[p.stem] = {"sha1": cp.sha1(p), "issue": f["issue"], "lane": f["lane"], "what": f["what"],
                               "error": None, "cameras": [{"id": c["id"], "location_cm": [1, 2, 3], "pitch": 0,
                                                           "yaw": 0, "how": "as given", "moved": False}
                                                          for c in f["cameras"]]}
            return out
    monkeypatch.setattr(cp, "_cameras_module", lambda: Cams)


def prestart(cp, full=False):
    assert cp.prestart(full, None) == 0
    return json.loads(cp.PRESTART.read_text())


def after_shots(pre, ok=True):
    return {"after": {s: [{"id": c["id"], "ok": ok} for c in f["cameras"]] for s, f in pre["cameras"].items()}}


def test_camera_files_are_shot_before_and_after_until_a_passing_run_has_shot_them(cp, tmp_path, monkeypatch):
    fake_placing(cp, monkeypatch)
    camera_file(tmp_path, "7-x")
    pre = prestart(cp)
    assert not pre["level_ok"] and pre["cameras"]["7-x"]["befores"] == "none"  # no record: the level is not vouched
    run(cp, plan(cp), cameras=after_shots(pre))
    assert prestart(cp)["cameras"] == {}  # shot by a passing run (afters only): done in this form
    assert json.loads(cp.CAMERAS_DONE.read_text())["7-x"]["befores"] == "none"
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "100,200,5000,-10,45"}, {"id": "y", "camera": "1,2,3,4,5"}])
    camera_file(tmp_path, "8-y")
    pre = prestart(cp)
    assert pre["level_ok"] and pre["level_commit"] == "c1"
    assert {s: c["befores"] for s, c in pre["cameras"].items()} == {"7-x": "shoot", "8-y": "shoot"}
    spec = json.loads((cp.CAMERAS / "7-x" / "before" / "spec.json").read_text())
    assert [c["id"] for c in spec["cameras"]] == ["x", "y"] and spec["sha1"] == pre["cameras"]["7-x"]["sha1"]
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    pngs = cp.CAMERAS / "7-x" / "before"
    for c in ("x", "y"):
        (pngs / f"{c}.png").write_bytes(b"png")  # the editor shot 7-x's befores, then the run failed
    assert run(cp, p, verdict="FAIL", cameras=after_shots(pre)) == 1
    pre = prestart(cp)
    assert not pre["level_ok"]  # the failed run rebuilt the level
    assert pre["cameras"]["7-x"]["befores"] == "kept" and pre["cameras"]["8-y"]["befores"] == "none"
    shots = after_shots(pre)
    shots["after"]["8-y"][0]["ok"] = False
    assert run(cp, plan(cp), cameras=shots) == 0
    assert set(json.loads(cp.CAMERAS_DONE.read_text())) == {"7-x"}  # 8-y's after failed: due again
    assert list(prestart(cp)["cameras"]) == ["8-y"]


def test_a_bad_camera_file_is_reported_and_the_rest_go_on(cp, tmp_path):
    (tmp_path / "world-builder" / "cameras").mkdir(parents=True)
    (tmp_path / "world-builder" / "cameras" / "9-bad.json").write_text('{"cameras": [{"id": "Bad Id"}]}')
    pre = prestart(cp)
    assert pre["cameras"] == {} and "9-bad" in pre["errors"]


def test_prestart_clears_the_last_runs_handshake_and_reuses_only_for_the_same_unreal_side(cp, tmp_path):
    run(cp, plan(cp))
    cp.go(None)
    cp.ready("a")
    pre = prestart(cp)
    assert not cp.GO.exists() and not list(cp.READY.iterdir())
    assert {d.split("/")[4] for d in pre["reuse"]} == {"a", "b", "surround"}
    assert prestart(cp, full=True)["reuse"] == {}
    (tmp_path / "unreal" / "Config" / "DefaultEngine.ini").write_text("v2")
    assert prestart(cp)["reuse"] == {}




def test_a_streamed_run_started_before_its_plan_is_recorded_and_another_plans_run_is_not(cp, tmp_path):
    """Review of #103: the editor starts before the pipeline, so its automation.json starts before plan.json is made.
    record() matched runs to plans by time and refused every streamed run; it matches the plan the run read."""
    import datetime
    early = lambda p: (datetime.datetime.fromisoformat(p["made"]) - datetime.timedelta(minutes=10)).isoformat(  # noqa
        timespec="seconds")
    p = plan(cp)
    assert run(cp, p, started=early(p)) == 0  # ten minutes before its plan was made: but it ran this plan
    assert recorded(cp)["last_run"]["commit"] == "c1" and recorded(cp)["regions"]["a"]
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    older = dict(p, made=early(p))  # a run of another (older) plan...
    run(cp, older, started=early(older))
    assert cp.record() == 1  # ...is not this plan's run
    assert "a" not in recorded(cp)["regions"]


def ground_only_after(cp, monkeypatch, ids):
    """cameras.py's placing, where the cameras `ids` look at ground only the new build draws (the pipeline step writes
    build/new-ground): not placed on the build before it. On the new build every camera stands 10 m higher (its
    ground moved), so a placement shows which build it came from. Returns the calls' camera files."""
    fake_placing(cp, monkeypatch)
    real, calls = cp._cameras_module(), []

    class Partly:
        origin = staticmethod(real.origin)

        @staticmethod
        def prepare(paths, build, o):
            calls.append(sorted(p.stem for p in paths))
            out = real.prepare(paths, build, o)
            if (build / "new-ground").exists():
                for f in out.values():
                    for c in f["cameras"]:
                        c["location_cm"] = [1, 2, 1003]
            else:
                for f in out.values():
                    lost = [c["id"] for c in f["cameras"] if c["id"] in ids]
                    f["cameras"] = [c for c in f["cameras"] if c["id"] not in ids]
                    f["error"] = "; ".join(f"{i}: no drawn ground under the target E1 N2 in build/" for i in lost) or None
            return out
    monkeypatch.setattr(cp, "_cameras_module", lambda: Partly)
    return calls


def plan_afters(p, ok=True, but=()):
    """automation's "cameras": an after of every camera the plan names (#139), except those in `but`."""
    return {"after": {s: [{"id": c["id"], "ok": ok} for c in f["cameras"] if c["id"] not in but]
                      for s, f in p["cameras"].items()}}


def test_a_camera_that_could_not_be_placed_on_either_build_keeps_its_file_due(cp, tmp_path, monkeypatch):
    ground_only_after(cp, monkeypatch, {"y"})
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "100,200,5000,-10,45"}, {"id": "y", "camera": "1,2,3,4,5"}])
    pre = prestart(cp)
    assert pre["cameras"]["7-x"]["incomplete"] and "no drawn ground" in pre["errors"]["7-x"]
    p = plan(cp)  # the pipeline added no ground there
    assert [c["id"] for c in p["cameras"]["7-x"]["cameras"]] == ["x"] and p["cameras"]["7-x"]["missing"] == ["y"]
    assert run(cp, p, cameras=plan_afters(p)) == 0
    assert not cp.CAMERAS_DONE.exists() and list(prestart(cp)["cameras"]) == ["7-x"]  # due until fixed


@pytest.mark.parametrize("quick", [False, True])
def test_a_camera_on_ground_the_change_adds_is_placed_after_the_pipeline_and_shot_as_an_after(cp, tmp_path,
                                                                                              monkeypatch, quick):
    """#139: prestart places the due cameras on build/ before the pipeline rebuilds it; a camera looking at ground the
    change adds was dropped there, had no before and no after, and kept its file due for ever. In either tier."""
    world(tmp_path, views=VIEWS)
    run(cp, plan(cp))  # a passing run: the world level is as verified, so befores are shot
    calls = ground_only_after(cp, monkeypatch, {"edge", "z"})
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "100,200,5000,-10,45"},
                                  {"id": "edge", "camera": "1,2,3,4,5"}, {"id": "w", "camera": "5,6,7,8,9"}])
    camera_file(tmp_path, "8-z", [{"id": "z", "camera": "1,2,3,4,5"}])  # every camera on the new ground
    camera_file(tmp_path, "9-y")  # placed whole by prestart: not placed again
    pre = prestart(cp)
    assert [c["id"] for c in pre["cameras"]["7-x"]["cameras"]] == ["x", "w"] and "8-z" not in pre["cameras"]
    assert pre["cameras"]["7-x"]["befores"] == "shoot" and set(pre["errors"]) == {"7-x", "8-z"}
    for c in ("x", "w"):
        (cp.CAMERAS / "7-x" / "before" / f"{c}.png").write_bytes(b"png")  # the editor shoots the befores
    (tmp_path / "build" / "new-ground").write_text("the pipeline step")
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp, quick=quick)
    assert p["mode"] == ("quick" if quick else "changed")
    assert calls[-1] == ["7-x", "8-z"]  # only the files missing a camera are placed again
    x = p["cameras"]["7-x"]
    assert [c["id"] for c in x["cameras"]] == ["x", "edge", "w"]  # the file's order
    assert x["late"] == ["edge"] and x["missing"] == [] and x["befores"] == "shoot" and x["sha1"] == pre["cameras"][
        "7-x"]["sha1"]
    assert [c.get("late", False) for c in x["cameras"]] == [False, True, False]
    # a camera with a before keeps where it was shot (on the new build it would stand 10 m higher); a late one is new
    assert [c["location_cm"] for c in x["cameras"]] == [[1, 2, 3], [1, 2, 1003], [1, 2, 3]]
    assert x["cameras"][0] == pre["cameras"]["7-x"]["cameras"][0]
    # what the pairs' captions and before labels read (shots_report.camera_pairs reads the plan)
    for stem in ("7-x", "9-y"):
        assert {k: p["cameras"][stem][k] for k in ("issue", "lane", "what", "level_commit")} == {
            "issue": 1, "lane": "town", "what": "w", "level_commit": "c1"}
    z = p["cameras"]["8-z"]
    assert z["late"] == ["z"] and z["befores"] == "none" and z["level_commit"] is None
    assert {k: z[k] for k in ("issue", "lane", "what")} == {"issue": 1, "lane": "town", "what": "w"}
    assert p["cameras"]["9-y"]["late"] == [] and p["cameras"]["9-y"]["missing"] == []
    assert run(cp, p, cameras=plan_afters(p, but={"edge"})) == 0  # the editor did not shoot the late one
    done = json.loads(cp.CAMERAS_DONE.read_text())
    assert set(done) == {"8-z", "9-y"} and done["8-z"]["sha1"] == cp.sha1(cp.REGISTRY / "8-z.json")
    pre = prestart(cp)  # the next check: 7-x's befores are kept (the level they were shot on is gone)...
    assert pre["cameras"]["7-x"]["befores"] == "kept" and [c["id"] for c in pre["cameras"]["7-x"]["cameras"]] == [
        "x", "w"]
    region(tmp_path, "a", b"terrain A3")
    p = plan(cp, quick=quick)  # ...and its late camera is placed again after the pipeline, as b32-east-edge
    assert calls[-1] == ["7-x"] and p["cameras"]["7-x"]["late"] == ["edge"]
    assert run(cp, p, cameras=plan_afters(p)) == 0
    assert set(json.loads(cp.CAMERAS_DONE.read_text())) == {"7-x", "8-z", "9-y"}  # every camera has an after
    assert prestart(cp)["cameras"] == {}


def test_a_camera_file_changed_after_prestart_is_left_to_the_next_check(cp, tmp_path, monkeypatch):
    """Its afters would be of one form of the file and its befores of another; done as neither."""
    fake_placing(cp, monkeypatch)
    camera_file(tmp_path, "7-x")
    prestart(cp)
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "1,2,3,4,5"}, {"id": "y", "camera": "1,2,3,4,5"}])
    assert plan(cp)["cameras"] == {}


def test_only_a_tiers_plan_names_afters(cp, tmp_path, monkeypatch):
    """Review of #139: a run without prestart (-Regions, no tier) read the last tier run's prestart.json and placed
    and printed afters it would never shoot; nor does a plan with nothing to check."""
    ground_only_after(cp, monkeypatch, {"y"})
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "100,200,5000,-10,45"}, {"id": "y", "camera": "1,2,3,4,5"}])
    prestart(cp)
    (tmp_path / "build" / "new-ground").write_text("the pipeline step")
    assert plan(cp, afters=False)["cameras"] == {}
    assert plan(cp)["cameras"]["7-x"]["late"] == ["y"]
    run(cp, plan(cp))
    assert plan(cp)["mode"] == "nothing" and plan(cp)["cameras"] == {}


def test_a_placing_error_after_the_pipeline_leaves_the_cameras_missing_not_the_plan_unmade(cp, tmp_path,
                                                                                           monkeypatch, capsys):
    ground_only_after(cp, monkeypatch, {"y"})
    camera_file(tmp_path, "7-x", [{"id": "x", "camera": "100,200,5000,-10,45"}, {"id": "y", "camera": "1,2,3,4,5"}])
    prestart(cp)

    class Broken:
        origin = staticmethod(lambda repo: (1000.0, 1000.0))

        @staticmethod
        def prepare(paths, build, o):
            raise OSError("build/ half written")
    monkeypatch.setattr(cp, "_cameras_module", lambda: Broken)
    f = plan(cp)["cameras"]["7-x"]
    assert [c["id"] for c in f["cameras"]] == ["x"] and f["missing"] == ["y"]
    assert "not placed again after the pipeline: OSError" in capsys.readouterr().out


def test_go_is_written_whole(cp):
    cp.go("why")
    assert json.loads(cp.GO.read_text())["abort"] == "why" and not list(cp.OUT.glob("*.tmp"))


@pytest.mark.parametrize("quick_verdict", ["PASS", "FAIL"])
def test_a_changed_run_after_a_quick_one_rebuilds_the_world_even_if_the_change_was_reverted(cp, tmp_path, quick_verdict):
    """Re-review of #103: the quick run rebuilt L_uckfield with a's change; reverted, every fingerprint matched D57's
    record again and a -Changed run said nothing changed while the level held the change (or a failed half-build)."""
    world(tmp_path, views=VIEWS)
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    run(cp, plan(cp, quick=True), verdict=quick_verdict)
    region(tmp_path, "a", b"terrain A1")
    p = plan(cp)
    assert p["mode"] == "changed" and p["world_rebuilt"] and p["recheck"] == []
    assert p["world_walks"] == []  # nothing near a changed region since D57's record: walks carried, as D57 does
    assert run(cp, p) == 0 and recorded(cp)["level"]["mode"] == "changed"
    assert plan(cp)["mode"] == "nothing"


# --- prune (#149): the earlier import folders a run left, deleted on disk once it is recorded and its editor gone ---

def on_disk(root, *folders):
    """Import folders as Unreal leaves them: <content path>/<asset folder>/<file>.uasset."""
    for f in folders:
        d = root / "unreal" / "Content" / f.removeprefix("/Game/") / "StaticMeshes"
        d.mkdir(parents=True, exist_ok=True)
        (d / "mesh.uasset").write_bytes(b"0123456789")
    return [root / "unreal" / "Content" / f.removeprefix("/Game/") for f in folders]


def place(cp, *folders):
    """More folders the recorded run placed (automation.json's import_folders), e.g. a tree prototype's."""
    a = json.loads((cp.OUT / "automation.json").read_text())
    a["import_folders"].update({f: [f + "/m.m"] for f in folders})
    (cp.OUT / "automation.json").write_text(json.dumps(a))


@pytest.fixture
def no_editor(cp, monkeypatch):
    monkeypatch.setattr(cp, "editor_running", lambda: False)
    return cp


def test_prune_deletes_every_earlier_import_folder_of_the_regions_a_full_run_rebuilt(no_editor, tmp_path, capsys):
    cp = no_editor
    region(tmp_path, "new-town", b"terrain N1")  # an id with a hyphen: its content folder is Regions/new_town
    p = plan(cp)
    regions = "/Game/Vuckfield/Regions"
    trunk = f"{regions}/new_town/trees/trunk/2222222222"  # a tree prototype's, placed in every level
    placed = on_disk(tmp_path, terrain_folder(p, "a"), terrain_folder(p, "b"), terrain_folder(p, "new-town"), trunk)
    stale = on_disk(tmp_path, f"{regions}/a/terrain/0123456789",  # an earlier build of a file it placed again
                    f"{regions}/a/trees/crown_0/abcdef0123",  # a tree prototype's, two folders down
                    f"{regions}/a/landmark_gone/fedcba9876",  # of a file the manifest no longer names
                    f"{regions}/b/terrain/9999999999",
                    f"{regions}/new_town/terrain/0123456789", f"{regions}/new_town/trees/trunk/3333333333")
    kept = on_disk(tmp_path, f"{regions}/a/terrain/not-a-hash",  # not an import folder: Unreal's or someone's own
                   f"{regions}/a/terrain/ABCDEF0123",  # nor this: _import_folder writes lowercase hex
                   f"{regions}/a/terrain/0123456789a",
                   terrain_folder(p, "a") + "/0123456789",  # inside a placed import folder: never looked into
                   "/Game/Vuckfield/World/surround/1111111111")  # the surround's: build_world removes those
    assert run(cp, p) == 0 and recorded(cp)["last_run"]["plan_made"] == p["made"]
    place(cp, trunk)
    capsys.readouterr()
    assert cp.prune() == 0
    assert [f.exists() for f in stale] == [False] * 6 and all(f.exists() for f in placed + kept)
    assert "pruned 6 earlier import folders (6 files, 0 MB)" in capsys.readouterr().out
    assert cp.prune() == 0 and "pruned: no earlier import folder" in capsys.readouterr().out  # again: nothing left


@pytest.mark.parametrize("encoding,level", [("ascii", "Vuckfield/Maps/L_a.umap"), ("utf-16-le", "Vuckfield/Maps/L_a.umap"),
                                            ("ascii", "L_mywalk.umap"), ("ascii", "Developers/x/L_try.umap")])
def test_prune_keeps_a_folder_a_level_saved_since_the_run_places(no_editor, tmp_path, encoding, level, capsys):
    """The reviewer's case (#149): the menu's Build level saved L_a placing a folder the recorded run did not; or a
    level saved by hand anywhere under Content."""
    cp = no_editor
    p = plan(cp)
    regions = "/Game/Vuckfield/Regions"
    since, stale = on_disk(tmp_path, f"{regions}/a/terrain/bbbbbbbbbb", f"{regions}/a/terrain/0123456789")
    assert run(cp, p) == 0
    umap = tmp_path / "unreal" / "Content" / level
    umap.parent.mkdir(parents=True, exist_ok=True)
    umap.write_bytes(b"\x00level\x00" + f"{regions}/a/terrain/bbbbbbbbbb/terrain".encode(encoding))
    capsys.readouterr()
    assert cp.prune() == 0 and since.exists() and not stale.exists()
    assert "kept 1 the run did not place that a level names: /Game/Vuckfield/Regions/a/terrain/bbbbbbbbbb" in (
        capsys.readouterr().out)


@pytest.mark.parametrize("unreadable", ["level", "folder"])
def test_prune_deletes_nothing_when_it_cannot_read_every_level(no_editor, tmp_path, monkeypatch, unreadable, capsys):
    cp = no_editor
    p = plan(cp)
    stale = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789")[0]
    assert run(cp, p) == 0
    if unreadable == "level":
        def read_bytes(self):
            raise PermissionError(13, "in use", str(self))

        monkeypatch.setattr(cp.Path, "read_bytes", read_bytes)
    else:  # a folder that cannot be listed may hold a level
        real = os.scandir

        def scandir(path="."):
            if str(path).endswith("Maps"):
                raise PermissionError(13, "denied", str(path))
            return real(path)

        monkeypatch.setattr(cp.os, "scandir", scandir)
    capsys.readouterr()
    assert cp.prune() == 1 and stale.exists() and "not pruned: a level could not be read" in capsys.readouterr().out


def test_check_plan_prune_on_the_command_line_prunes(no_editor, tmp_path):
    cp = no_editor
    p = plan(cp)
    then = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789")[0]
    assert run(cp, p) == 0
    assert cp.main(["prune"]) == 0 and not then.exists()


def test_prune_reaches_folders_past_260_characters(no_editor, tmp_path, capsys):
    """Unreal's paths under a deep checkout pass Windows' 260 characters, and this PC has no long-path support."""
    cp = no_editor
    p = plan(cp)
    assert run(cp, p) == 0
    folder = tmp_path / "unreal" / "Content" / "Vuckfield" / "Regions" / "a" / ("landmark_" + "x" * 150) / "0123456789"
    mesh = folder / ("y" * 60) / ("z" * 60 + ".uasset")
    assert len(str(mesh)) > 300
    os.makedirs(cp._long(mesh.parent))
    with open(cp._long(mesh), "wb") as f:
        f.write(b"mesh")
    capsys.readouterr()
    assert cp.prune() == 0 and not os.path.exists(cp._long(folder))
    assert "pruned 1 earlier import folders (1 files, 0 MB)" in capsys.readouterr().out


def link(target, at):
    """A junction on Windows (what mklink /J makes, no rights needed), a symlink elsewhere."""
    at.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, at, target_is_directory=True)


def test_prune_never_reaches_through_a_link(no_editor, tmp_path):
    cp = no_editor
    p = plan(cp)
    assert run(cp, p) == 0
    elsewhere = tmp_path / "elsewhere"
    keep = on_disk(elsewhere, "/Game/x/0123456789")[0]  # elsewhere/unreal/Content/x/0123456789
    regions = tmp_path / "unreal" / "Content" / "Vuckfield" / "Regions" / "a"
    link(keep, regions / "terrain" / "fedcba9876")  # a link named as an import folder
    link(keep.parent, regions / "linked")  # a key folder that is a link to one holding an import folder
    assert cp.prune() == 0
    assert (keep / "StaticMeshes" / "mesh.uasset").exists() and (regions / "terrain" / "fedcba9876").exists()


def test_prune_after_a_changed_run_deletes_only_the_re_checked_regions_folders(no_editor, tmp_path):
    cp = no_editor
    run(cp, plan(cp))
    cp.head[0] = "c2"
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp)
    assert p["mode"] == "changed" and p["recheck"] == ["a"] and p["world_rebuilt"]
    regions = "/Game/Vuckfield/Regions"
    a_then, b_then = on_disk(tmp_path, f"{regions}/a/terrain/0123456789", f"{regions}/b/terrain/0123456789")
    placed = on_disk(tmp_path, terrain_folder(p, "a"), terrain_folder(p, "b"))
    assert run(cp, p) == 0 and cp.prune() == 0
    assert not a_then.exists() and b_then.exists() and all(f.exists() for f in placed)  # b's level was not rebuilt


def test_prune_leaves_what_a_quick_run_or_one_that_kept_the_world_level_left(no_editor, tmp_path, capsys):
    cp = no_editor
    world(tmp_path, views=VIEWS)
    run(cp, plan(cp))
    region(tmp_path, "a", b"terrain A2")
    p = plan(cp, quick=True)
    assert p["mode"] == "quick"
    then = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789")[0]
    assert run(cp, p) == 0
    assert cp.prune() == 0 and then.exists()  # L_a still places a's earlier file: a quick run builds no region level
    assert "a quick run builds no region level" in capsys.readouterr().out
    p = plan(cp)
    assert p["mode"] == "changed" and p["recheck"] == ["a"] and run(cp, p) == 0
    p["world_rebuilt"] = False  # no plan re-checks a region and keeps the world level; should one, L_uckfield
    cp.save(cp.PLAN, p)  # may place the region's earlier folders
    assert cp.prune() == 0 and then.exists()
    assert "did not rebuild the world level" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["failed", "plan-not-run", "another-run", "no-run"])
def test_prune_deletes_nothing_unless_the_record_is_of_this_plans_run(no_editor, tmp_path, monkeypatch, case, capsys):
    cp = no_editor
    p = plan(cp)
    then = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789")[0]
    if case == "failed":
        assert run(cp, p, verdict="FAIL") == 1
    elif case == "plan-not-run":  # a later plan, its run not recorded (yet, or ever)
        assert run(cp, p) == 0
        monkeypatch.setattr(cp, "now", lambda: "2026-12-13T15:00:00")  # plans are made to the second
        plan(cp, full=True)
    elif case == "another-run":  # an automation.json that is not the recorded run's
        assert run(cp, p) == 0
        a = json.loads((cp.OUT / "automation.json").read_text())
        (cp.OUT / "automation.json").write_text(json.dumps({**a, "started": "2026-12-13T15:00:00"}))
    else:
        (cp.OUT / "automation.json").unlink(missing_ok=True)
    assert cp.prune() == 1 and then.exists()
    assert "not pruned: verified.json does not record this plan's run" in capsys.readouterr().out


def test_prune_deletes_nothing_under_an_open_editor(cp, tmp_path, monkeypatch, capsys):
    p = plan(cp)
    then = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789")[0]
    assert run(cp, p) == 0
    monkeypatch.setattr(cp, "editor_running", lambda: True)
    assert cp.prune() == 1 and then.exists() and "an Unreal editor is open" in capsys.readouterr().out


@pytest.mark.parametrize("tasklist,running", [
    ("UnrealEditor.exe              12345 Console    1  2,000,000 K", True),
    ("INFO: No tasks are running which match the specified criteria.", False),
    (OSError("tasklist not found"), True),  # unknown counts as open
    (subprocess.CalledProcessError(1, "tasklist"), True)])
def test_the_editor_counts_as_open_unless_tasklist_says_it_is_not(cp, monkeypatch, tasklist, running):
    def fake(cmd, **kw):
        assert cmd[0] == "tasklist" and "IMAGENAME eq UnrealEditor.exe" in cmd
        if isinstance(tasklist, Exception):
            raise tasklist
        return types.SimpleNamespace(stdout=tasklist)

    monkeypatch.setattr(cp.subprocess, "run", fake)
    assert cp.editor_running() is running


def test_prune_keeps_a_region_the_run_recorded_no_folder_of(no_editor, tmp_path, capsys):
    cp = no_editor
    p = plan(cp)
    then = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789", terrain_folder(p, "a"))
    assert run(cp, p) == 0
    a = json.loads((cp.OUT / "automation.json").read_text())
    a["import_folders"] = {d: m for d, m in a["import_folders"].items() if "/Regions/a/" not in d}
    (cp.OUT / "automation.json").write_text(json.dumps(a))
    assert cp.prune() == 0 and all(f.exists() for f in then)  # not "everything of a is stale"
    assert "a: kept (the run recorded no import folder of it)" in capsys.readouterr().out


def test_a_folder_prune_could_not_delete_is_named_and_fails_it(no_editor, tmp_path, monkeypatch, capsys):
    cp = no_editor
    p = plan(cp)
    locked, gone = on_disk(tmp_path, "/Game/Vuckfield/Regions/a/terrain/0123456789",
                           "/Game/Vuckfield/Regions/b/terrain/0123456789")
    assert run(cp, p) == 0
    real = cp.shutil.rmtree

    def rmtree(path):
        if path.endswith(str(Path("a", "terrain", "0123456789"))):
            raise PermissionError("in use")
        real(path)

    monkeypatch.setattr(cp.shutil, "rmtree", rmtree)
    assert cp.prune() == 1 and locked.exists() and not gone.exists()
    out = capsys.readouterr().out
    assert "pruned 1 earlier import folders" in out and "NOT DELETED" in out and "in use" in out
