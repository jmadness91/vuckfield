"""#121: a shot waits for its PNG to be complete, not a fixed second; the settle sweep (experiment.py) and its report
(settle_report.py). The editor side is verified by running experiment.ps1 -Sweep."""
import importlib
import importlib.util
import json
import sys
import types
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
from PIL import Image

from test_ue_importer_flow import ROOT, UE_PY, Vec, fake_unreal

PNG_END = b"IEND\xaeB`\x82"


@pytest.fixture
def ue(tmp_path):
    """(automation, experiment, the fake unreal) imported against a fake `unreal`."""
    u = fake_unreal(tmp_path)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            yield (importlib.import_module("vuckfield_ue.automation"), importlib.import_module("vuckfield_ue.experiment"),
                   u)
        finally:
            sys.path.remove(str(UE_PY))


def a_png(path, colour=100, size=(96, 56)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (colour,) * 3).save(path)


# --- the PNG wait (automation._written) ----------------------------------------------------------------------------

def test_a_png_counts_once_written_to_its_end(ue, tmp_path):
    automation, _, _ = ue
    whole = tmp_path / "whole.png"
    a_png(whole)
    assert whole.read_bytes().endswith(PNG_END) and automation.png_complete(str(whole))
    part = tmp_path / "part.png"
    part.write_bytes(whole.read_bytes()[:-20])  # the worker thread still writing
    assert not automation.png_complete(str(part))
    assert not automation.png_complete(str(tmp_path / "missing.png"))
    (tmp_path / "tiny.png").write_bytes(b"\x89PNG")
    assert not automation.png_complete(str(tmp_path / "tiny.png"))


def test_a_shot_waits_until_its_png_is_complete_and_no_longer(ue, tmp_path):
    automation, _, _ = ue
    path = tmp_path / "shot.png"
    a_png(tmp_path / "src.png")
    data = (tmp_path / "src.png").read_bytes()
    found = {}
    wait = automation._written(str(path), 0.0, found, timeout_s=30.0)
    assert not wait() and found["file"] is None  # not there yet
    path.write_bytes(data[:-8])
    assert not wait() and found["file"] is None  # there, but not to its end
    path.write_bytes(data)
    assert wait() and found["file"] == str(path)


def test_a_shot_whose_png_never_completes_gives_up_without_a_file(ue, tmp_path):
    automation, _, _ = ue
    found = {}
    wait = automation._written(str(tmp_path / "never.png"), 0.0, found, timeout_s=0.0)
    assert wait() and found["file"] is None


def test_an_old_png_at_the_path_is_not_the_new_shot(ue, tmp_path):
    automation, _, _ = ue
    path = tmp_path / "old.png"
    a_png(path)
    found = {}
    assert not automation._written(str(path), path.stat().st_mtime + 60, found, timeout_s=30.0)()
    assert found["file"] is None


def test_a_png_whose_time_reads_a_hair_before_the_shot_is_still_the_shot(ue, tmp_path):
    """The file system's clock is coarser than time.time(): a PNG written at once read ~10 ms before `since`."""
    automation, _, _ = ue
    path = tmp_path / "shot.png"
    a_png(path)
    found = {}
    assert automation._written(str(path), path.stat().st_mtime + 0.2, found, timeout_s=30.0)()
    assert found["file"] == str(path)


def test_a_png_written_under_saved_screenshots_moves_only_once_complete(ue, tmp_path):
    automation, _, _ = ue
    shots = tmp_path / "Screenshots" / "WindowsEditor"
    a_png(shots / "src.png")
    data = (shots / "src.png").read_bytes()
    (shots / "src.png").unlink()
    (shots / "view.png").write_bytes(data[:-8])
    want = tmp_path / "out" / "view.png"
    want.parent.mkdir()
    found = {}
    wait = automation._written(str(want), 0.0, found, timeout_s=30.0)
    assert not wait() and (shots / "view.png").exists() and not want.exists()  # left alone while incomplete
    (shots / "view.png").write_bytes(data)
    assert wait() and found["file"] == str(want) and want.read_bytes() == data


def test_a_settle_waits_for_both_its_frames_and_its_seconds(ue):
    automation, _, _ = ue
    wait = automation._settle(0.0, 3)
    assert [wait(), wait(), wait()] == [False, False, True]
    wait = automation._settle(30.0, 1)
    assert not wait() and not wait()


def test_a_shot_settles_after_the_move_and_after_the_loads_then_waits_for_its_whole_png(ue, tmp_path, monkeypatch):
    """#121 (D121.1): move, settle, finish loading, settle, shoot; each settle at least its frames; then the shot is
    taken as soon as its PNG is whole (here three frames after the task), neither before nor a second later."""
    automation, _, u = ue
    events = []
    ues = types.SimpleNamespace(set_level_viewport_camera_info=lambda loc, rot: events.append("move"))
    u.Vector, u.Rotator = Vec, (lambda **kw: kw)
    path = tmp_path / "s.png"
    a_png(tmp_path / "whole.png")
    whole = (tmp_path / "whole.png").read_bytes()

    def screenshot(w, h, p):
        events.append("shot")
        Path(p).write_bytes(whole[:-8])  # the worker thread has not finished it
        return types.SimpleNamespace(is_valid_task=lambda: True, is_task_done=lambda: True)

    u.AutomationLibrary = types.SimpleNamespace(take_high_res_screenshot=screenshot,
                                                finish_loading_before_screenshot=lambda: events.append("load"))
    monkeypatch.setattr(automation, "SETTLE_AFTER_MOVE", (0.0, 5))
    monkeypatch.setattr(automation, "SETTLE_AFTER_LOAD", (0.0, 7))
    found = {}
    for wait in automation._take(ues, [0, 0, 0], (0, 0, 0), str(path), found):
        while not wait():
            events.append("frame")
            if "shot" in events and events[events.index("shot"):].count("frame") == 3:
                path.write_bytes(whole)  # written to its end three frames after the task said done
    assert events[:13] == ["move"] + ["frame"] * 4 + ["load"] + ["frame"] * 6 + ["shot"]
    assert events[13:] == ["frame"] * 3  # found on the next poll: not before it was whole, nor a second after
    assert found["file"] == str(path) and path.read_bytes() == whole


def test_region_levels_shoot_at_their_own_settle_and_the_world_at_the_default(ue, tmp_path, monkeypatch):
    """Region-level shots settle as REGION_SETTLE says (D121.2, D136.1); the world's and the cameras' take _take's
    default."""
    automation, _, u = ue
    les = u.get_editor_subsystem("LevelEditorSubsystem")
    les.editor_set_viewport_realtime = lambda on: None
    les.editor_set_game_view = lambda on: None
    monkeypatch.setattr(automation, "_after", lambda s: (lambda: True))
    seen = []

    def take(ues, loc, rot, path, found, settle=None):
        seen.append(settle)
        found["file"] = path
        yield lambda: True

    monkeypatch.setattr(automation, "_take", take)
    vp = {"id": "v", "location_cm": [0, 0, 0], "rotation_deg": {"pitch": 0, "yaw": 0, "roll": 0}}
    monkeypatch.setattr(automation, "_load_manifest", lambda r: {"viewpoints": [vp]})
    summary = {"regions": {"r": {}}}
    for wait in automation._screenshots(["r"], summary):
        assert wait()
    for wait in automation._shoot("/Game/L_world", "world", [vp], {}):
        assert wait()
    assert seen == [automation.REGION_SETTLE, None]
    assert summary["regions"]["r"]["screenshots"][0]["ok"]


def test_a_shot_takes_the_settle_it_is_given(ue, tmp_path, monkeypatch):
    automation, _, u = ue
    events = []
    ues = types.SimpleNamespace(set_level_viewport_camera_info=lambda loc, rot: events.append("move"))
    u.Vector, u.Rotator = Vec, (lambda **kw: kw)

    def screenshot(w, h, p):
        events.append("shot")
        a_png(Path(p))
        return types.SimpleNamespace(is_valid_task=lambda: True, is_task_done=lambda: True)

    u.AutomationLibrary = types.SimpleNamespace(take_high_res_screenshot=screenshot,
                                                finish_loading_before_screenshot=lambda: events.append("load"))
    found = {}
    for wait in automation._take(ues, [0, 0, 0], (0, 0, 0), str(tmp_path / "s.png"), found, ((0.0, 3), (0.0, 2))):
        while not wait():
            events.append("frame")
    assert events == ["move", "frame", "frame", "load", "frame", "shot"] and found["file"]


def test_the_settles_are_the_measured_ones(ue):
    """D121.1: 0.5 s after the move and after the loads, at least 50 frames each (settle-121, passes-121); D136.1: the
    region levels the same, once measured within each view's own noise on town-centre and forge-rise."""
    automation, _, _ = ue
    text = (UE_PY / "vuckfield_ue" / "automation.py").read_text(encoding="utf-8")
    assert "SETTLE_AFTER_MOVE = (0.5, 50)" in text and "SETTLE_AFTER_LOAD = (0.5, 50)" in text
    assert automation.REGION_SETTLE == ((0.5, 50), (0.5, 50))


# --- the sweep (experiment.py) -------------------------------------------------------------------------------------

def test_a_sweep_shoots_the_reference_first_and_last(ue):
    _, experiment, _ = ue
    assert experiment.sweep_runs([[2, 4], [0.5, 1]], (2, 10)) == [
        ("ref", (2.0, 10.0)), ("m2-l4", (2.0, 4.0)), ("m0.5-l1", (0.5, 1.0)), ("ref", (2.0, 10.0))]
    for bad in ([], [[1, -1]], [[-0.5, 1]]):
        with pytest.raises(ValueError):
            experiment.sweep_runs(bad)


def vp(vid, x):
    return {"id": vid, "location_cm": [x, 0.0, 100.0], "rotation_deg": {"pitch": -x / 1000, "yaw": x / 100, "roll": 0}}


def test_each_view_is_shot_after_the_one_a_check_shoots_before_it(ue):
    _, experiment, _ = ue
    known = [vp("a", 1000), vp("b", 2000), vp("c", 3000)]
    views = [("c", [3000, 0, 100], (-3, 30)), ("a", [1000, 0, 100], (-1, 10)), ("cam", [5, 6, 7], (0, 90))]
    before = experiment.shot_before(views, 2, known)
    assert before["c"] == ([2000, 0.0, 100.0], (-2.0, 20.0))  # b: before c in the manifest, not in `views`
    assert before["a"] == ([3000, 0.0, 100.0], (-3.0, 30.0))  # the manifest's last, for its first
    assert before["cam"] == ([1000, 0, 100], (-1, 10))        # a camera: the view before it in `views`
    lone = [("cam", [5, 6, 7], (0, 90)), ("cam2", [8, 9, 10], (1, 2))]
    assert experiment.shot_before(lone, 0, known)["cam"] == ([8, 9, 10], (1, 2))


def test_a_sweep_cuts_from_the_view_before_then_settles_and_shoots(ue, tmp_path):
    _, experiment, u = ue
    moves, loads = [], []
    ues = types.SimpleNamespace(set_level_viewport_camera_info=lambda loc, rot: moves.append((loc.x, rot[1]["yaw"])))
    u.get_editor_subsystem = lambda cls: ues
    u.UnrealEditorSubsystem = "UnrealEditorSubsystem"
    u.Vector = Vec
    u.Rotator = lambda **kw: ((), kw)
    u.SystemLibrary.get_console_variable_int_value = lambda name: 4

    def screenshot(w, h, path):
        a_png(Path(path), colour=len(moves))
        return types.SimpleNamespace(is_valid_task=lambda: True, is_task_done=lambda: True)

    u.AutomationLibrary = types.SimpleNamespace(take_high_res_screenshot=screenshot,
                                                finish_loading_before_screenshot=lambda: loads.append(len(moves)))
    spec = {"sweep": [[0, 0.001]], "reference": [0, 0.002], "pre_s": 0.0}
    views = [("b", [2000, 0, 100], (-2, 20)), ("a", [1000, 0, 100], (-1, 10))]
    before = {"b": ([1000, 0, 100], (-1, 10)), "a": ([3000, 0, 100], (-3, 30))}
    summary = {"shots": []}
    steps = experiment._sweep(spec, summary, views, before, str(tmp_path))
    for wait in steps:
        while not wait():
            pass
    assert moves == [(1000, 10), (2000, 20)] * 3 + [(3000, 30), (1000, 10)] * 3  # before, view; three runs a view
    assert loads == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]  # settled at the view before, then at the view itself
    assert [(s["view"], s["index"], s["variant"]) for s in summary["shots"]] == [
        ("b", 0, "ref"), ("b", 1, "m0-l0.001"), ("b", 2, "ref"), ("a", 0, "ref"), ("a", 1, "m0-l0.001"), ("a", 2, "ref")]
    for s in summary["shots"]:
        assert s["ok"] and Path(s["file"]).name == f"{s['view']}--{s['index']}-{experiment.slug(s['variant'])}.png"
        assert s["move_frames"] >= 1 and s["load_frames"] >= 1 and s["png_s"] >= 0 and s["task_s"] >= 0
    assert summary["high_res_screenshot_delay"] == 4


def test_passes_shoot_every_view_once_a_pass_in_order(ue, tmp_path):
    _, experiment, u = ue
    assert experiment.pass_runs([[0.5, 0.5], [2, 4]]) == [("p0-m0.5-l0.5", (0.5, 0.5)), ("p1-m2-l4", (2.0, 4.0))]
    with pytest.raises(ValueError):
        experiment.pass_runs([])
    events = []
    ues = types.SimpleNamespace(set_level_viewport_camera_info=lambda loc, rot: events.append(("move", loc.x)))
    u.get_editor_subsystem = lambda cls: ues
    u.UnrealEditorSubsystem = "UnrealEditorSubsystem"
    u.Vector = Vec
    u.Rotator = lambda **kw: ((), kw)
    u.SystemLibrary.get_console_variable_int_value = lambda name: 4

    def screenshot(w, h, path):
        events.append(("shot",))
        a_png(Path(path))
        return types.SimpleNamespace(is_valid_task=lambda: True, is_task_done=lambda: True)

    u.AutomationLibrary = types.SimpleNamespace(take_high_res_screenshot=screenshot,
                                                finish_loading_before_screenshot=lambda: events.append(("load",)))
    views = [("a", [1000, 0, 100], (-1, 10)), ("b", [2000, 0, 100], (-2, 20))]
    summary = {"shots": []}
    # no settle after the move, a short one after the loads: the move's wait passes at its first poll
    for wait in experiment._passes({"passes": [[0, 0.02], [0, 0.03]]}, summary, views, str(tmp_path)):
        while not wait():
            pass
    # a pass is every view in order, once, each moved to, loaded and shot; no cut back between
    assert events == [("move", 1000), ("load",), ("shot",), ("move", 2000), ("load",), ("shot",)] * 2
    assert [(s["view"], s["index"]) for s in summary["shots"]] == [("a", 0), ("b", 0), ("a", 1), ("b", 1)]
    assert all(s["ok"] and s["move_frames"] == 1 and s["load_frames"] > 1 for s in summary["shots"])


# --- settle_report.py ----------------------------------------------------------------------------------------------

def load_report():
    spec = importlib.util.spec_from_file_location("settle_report", ROOT / "unreal" / "Scripts" / "settle_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def shot(folder, view, i, variant, img, move=1.0, load=1.0):
    path = folder / f"{view}--{i}-{variant}.png"
    Image.fromarray(img).save(path)
    return {"view": view, "index": i, "variant": variant, "file": str(path), "ok": True, "move_s": move,
            "load_s": load, "move_frames": 100, "load_frames": 100, "png_s": 0.1, "task_s": 0.05}


def test_the_report_finds_the_shortest_settle_within_the_noise(tmp_path):
    report = load_report()
    rng = np.random.default_rng(1)
    base = rng.integers(60, 200, (56, 96, 3)).astype(np.uint8)
    noisy = base.copy()
    noisy[:2, :4] = 255  # the noise floor: a corner that shimmers, one pixel at a quarter size
    patch = base.copy()
    patch[:28, :48] = 0  # a quarter of the frame not yet converged
    dim = np.clip(base.astype(int) - 3, 0, 255).astype(np.uint8)  # exposure still adapting: every pixel, a little
    shots = [shot(tmp_path, "v", 0, "ref", base, 2, 10), shot(tmp_path, "v", 1, "m2-l4", noisy, 2, 4),
             shot(tmp_path, "v", 2, "m0.5-l1", base, 0.5, 1), shot(tmp_path, "v", 3, "m0.25-l0.25", patch, 0.25, 0.25),
             shot(tmp_path, "v", 4, "m0.1-l0.1", dim, 0.1, 0.1), shot(tmp_path, "v", 5, "ref", noisy, 2, 10)]
    views = report.measure({"shots": shots}, tmp_path)
    v = views["v"]
    assert v["noise"] == pytest.approx(100 / (14 * 24))
    by = {r["variant"]: r for r in v["runs"]}
    assert report.enough(by["m2-l4"], v["noise"]) and report.enough(by["m0.5-l1"], v["noise"])
    assert by["m0.25-l0.25"]["diff"] == pytest.approx(25.0) and not report.enough(by["m0.25-l0.25"], v["noise"])
    assert by["m0.1-l0.1"]["diff"] == 0.0 and not report.enough(by["m0.1-l0.1"], v["noise"])  # the luma catches it
    lines = report.report(views)
    assert lines[-1] == "shortest enough: m0.5-l1 (1.5 s)"


def test_a_shot_is_judged_against_the_nearer_reference_when_the_light_drifts(tmp_path):
    """settle-121: at two views the mean luma drifted 1.3-1.8 over the minute between the references, every settle
    alike; a shot between them that matches the later one is as settled as the reference itself."""
    report = load_report()
    base = np.full((56, 96, 3), 120, np.uint8)
    later = base + 2  # the place a little lighter a minute on, settle or none
    shots = [shot(tmp_path, "v", 0, "ref", base, 2, 10), shot(tmp_path, "v", 1, "m0.1-l0.1", later, 0.1, 0.1),
             shot(tmp_path, "v", 2, "m0.5-l0.5", base + 5, 0.5, 0.5), shot(tmp_path, "v", 3, "ref", later, 2, 10)]
    v = report.measure({"shots": shots}, tmp_path)["v"]
    by = {r["variant"]: r for r in v["runs"]}
    assert by["m0.1-l0.1"]["dluma"] == pytest.approx(0.0) and report.enough(by["m0.1-l0.1"], v["noise"])
    assert by["m0.5-l0.5"]["dluma"] == pytest.approx(3.0) and not report.enough(by["m0.5-l0.5"], v["noise"])


def test_a_darkening_drift_and_a_drift_in_pixels_are_judged_against_the_nearer_reference_too(tmp_path):
    report = load_report()
    rng = np.random.default_rng(2)
    base = rng.integers(60, 200, (56, 96, 3)).astype(np.uint8)
    darker = base - 2  # the light falling over the minute
    moved = base.copy()
    moved[:8, :8] = 255  # four pixels at a quarter size changed by the minute's end: 1.2 % of the frame
    shots = [shot(tmp_path, "d", 0, "ref", base), shot(tmp_path, "d", 1, "m0.1-l0.1", darker),
             shot(tmp_path, "d", 2, "ref", darker),
             shot(tmp_path, "p", 0, "ref", base), shot(tmp_path, "p", 1, "m0.1-l0.1", moved),
             shot(tmp_path, "p", 2, "ref", moved)]
    views = report.measure({"shots": shots}, tmp_path)
    d, p = views["d"], views["p"]
    assert d["runs"][0]["dluma"] == pytest.approx(0.0) and report.enough(d["runs"][0], d["noise"])
    assert p["noise"] == pytest.approx(100 * 4 / (14 * 24)) and p["runs"][0]["diff"] == 0.0
    assert report.enough(p["runs"][0], p["noise"])  # 1.2 % from the first reference: over SHORT_OF_PCT, if judged so


def test_a_settle_is_enough_within_the_noise_and_well_under_the_checks_threshold():
    report = load_report()
    assert report.enough({"diff": 0.4, "dluma": 0.5}, 0.3)
    assert not report.enough({"diff": 0.6, "dluma": 0.0}, 0.3)   # past the noise's margin
    assert not report.enough({"diff": 0.7, "dluma": 0.0}, 0.6)   # within it, but half the diff report's threshold gone
    assert not report.enough({"diff": 0.1, "dluma": -1.5}, 0.3)  # exposure still adapting


def test_the_report_names_a_view_with_missing_shots(tmp_path):
    report = load_report()
    img = np.full((56, 96, 3), 120, np.uint8)
    shots = [shot(tmp_path, "v", 0, "ref", img), {**shot(tmp_path, "v", 1, "m1-l1", img), "ok": False, "file": None},
             shot(tmp_path, "v", 2, "ref", img), shot(tmp_path, "w", 0, "ref", img), shot(tmp_path, "w", 1, "m1-l1", img),
             shot(tmp_path, "w", 2, "ref", img)]
    views = report.measure({"shots": shots}, tmp_path)
    assert views["v"] == {"error": "missing shots: m1-l1"}
    lines = report.report(views)
    assert "1 incomplete: v: missing shots: m1-l1" in lines[0] and lines[-1] == "shortest enough: m1-l1 (2 s)"


def test_the_report_reads_a_sweeps_folder(tmp_path):
    report = load_report()
    img = np.full((56, 96, 3), 120, np.uint8)
    shots = [shot(tmp_path, "v", 0, "ref", img), shot(tmp_path, "v", 1, "m1-l1", img), shot(tmp_path, "v", 2, "ref", img)]
    (tmp_path / "summary.json").write_text(json.dumps({"spec": {"sweep": [[1, 1]]}, "shots": shots}))
    assert report.main([str(tmp_path)]) == 0
    assert (tmp_path / "settle_report.txt").read_text().splitlines()[-1] == "shortest enough: m1-l1 (2 s)"
    (tmp_path / "summary.json").write_text(json.dumps({"spec": {"variants": ["base"]}, "shots": shots}))
    assert report.main([str(tmp_path)]) == 2
