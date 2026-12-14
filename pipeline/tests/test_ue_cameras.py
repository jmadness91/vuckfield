"""unreal/Scripts/cameras.py (#103): committed camera files, placed on build/ and sight-tested on its meshes; and
shots_report.py's pairs and diffs. A small built region is made here: ground, one house, one tree."""
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "unreal" / "Scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cameras = load("cameras")
ORIGIN = (547400.0, 120750.0)  # world.json's; the region's origin is 100 m east of it


def glb(path, meshes):
    """meshes: [(material, vertices east/north/up local metres, faces)] -> a glb in the pipeline's frame (y up,
    z south)."""
    scene = trimesh.Scene()
    for i, (mat, v, f) in enumerate(meshes):
        v = np.asarray(v, float)
        m = trimesh.Trimesh(np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]), f, process=False)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(name=mat))
        scene.add_geometry(m, geom_name=f"g{i}")
    path.write_bytes(scene.export(file_type="glb"))


def box(x0, y0, x1, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    f = [[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6],
         [1, 3, 5], [3, 7, 5]]
    return v, f


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    """A region 200 m square at E 547500, N 120750: ground 30 m AOD (rising 0.1 m per m east), a house 10 m square and
    8 m tall centred 20 m east of the origin, a tree (12 m, crown radius 4 m) 20 m north of it."""
    b = tmp_path_factory.mktemp("build")
    d = b / "regions" / "r"
    d.mkdir(parents=True)
    g = [(x, y, 30 + 0.1 * (x + 100)) for y in (-100, 100) for x in (-100, 100)]
    glb(d / "terrain.glb", [("M_grass", g, [[0, 1, 2], [1, 3, 2]])])
    gz = lambda x: 30 + 0.1 * (x + 100)  # noqa: E731
    hv, hf = box(15, -5, 25, 5, gz(15) - 1, gz(25) + 8)
    glb(d / "buildings.glb", [("M_brick_red", hv, hf)])
    cv, cf = box(-1.1, -1.1, 1.1, 1.1, 0.24, 1.0)  # a unit crown prototype: 0.24-1.0 of the height, 1.1 radii wide
    glb(d / "tree_crown_0.glb", [("M_leaves", cv, cf)])
    (d / "trees.json").write_text(json.dumps({
        "fields": ["x_cm", "y_cm", "ground_z_cm", "height_m", "crown_radius_m", "crown_variant", "yaw_deg"],
        "trees": [[2000, -2000, gz(20) * 100, 12.0, 4.0, 0, 0]]}))  # y_cm is south: 20 m north
    (d / "manifest.json").write_text(json.dumps({
        "region": "r", "coordinates": {"origin_bng": {"e": 547500, "n": 120750},
                                       "extent_local_m": {"x_east": [-100, 100], "y_north": [-100, 100]}},
        "trees": {"file": "trees.json"}}))
    return b


@pytest.fixture(scope="module")
def scene(build):
    return cameras.Scene(build)


def write(tmp_path, doc, name="7-x.json"):
    p = tmp_path / name
    p.write_text(json.dumps(doc))
    return p


def test_a_file_gives_each_camera_one_way(tmp_path):
    f = cameras.parse_file(write(tmp_path, {"issue": 7, "lane": "town", "what": "w", "cameras": [
        {"id": "a", "camera": "1,2,3,-4,5", "note": "n"},
        {"id": "b", "from": "547500,120750", "look": "547520,120750,54.5aod"},
        {"id": "c", "from": "547500,120750,20aod", "bearing": 90, "pitch": -10}]}))
    a, b, c = f["cameras"]
    assert f["stem"] == "7-x" and len(f["sha1"]) == 40 and f["issue"] == 7
    assert a == {"id": "a", "note": "n", "camera": [1.0, 2.0, 3.0, -4.0, 5.0]}
    assert b["from"] == (547500.0, 120750.0, 1.7, "ground") and b["look"] == (547520.0, 120750.0, 54.5, "aod")
    assert c["bearing"] == 90.0 and c["pitch"] == -10.0 and c["from"][3] == "aod"


@pytest.mark.parametrize("cam", [
    {"id": "Upper", "camera": "1,2,3,4,5"}, {"id": "a", "camera": "1,2,3,4"}, {"id": "a", "from": "1,2"},
    {"id": "a", "from": "1,2", "look": "3,4", "bearing": 5}, {"id": "a", "from": "1,2", "look": "3,4", "pitch": 1},
    {"id": "a", "camera": "1,2,3,4,5", "from": "1,2"}, {"id": "a", "from": "1,2,x", "bearing": 1},
    {"id": "a", "camera": "1,2,3,4,5", "target": "x"}])
def test_a_camera_given_wrong_is_refused_with_why(tmp_path, cam):
    with pytest.raises(cameras.CameraError):
        cameras.parse_file(write(tmp_path, {"cameras": [cam]}))


def test_ids_are_unique_and_a_file_has_cameras(tmp_path):
    for doc in ({"cameras": []}, {"cameras": [{"id": "a", "camera": "1,2,3,4,5"}] * 2}, {"x": 1, "cameras": [{}]}):
        with pytest.raises(cameras.CameraError):
            cameras.parse_file(write(tmp_path, doc))


def test_bearings_and_angles_are_in_the_world_levels_frame():
    assert [cameras.bearing_yaw(b) for b in (0, 90, 180, 270)] == [-90.0, 0.0, 90.0, -180.0]
    pitch, yaw = cameras.angles((0, 0, 0), (0, -10, -10))  # 10 m south and down: yaw 90 (south), pitch -45
    assert pitch == pytest.approx(-45) and yaw == pytest.approx(90)
    d = cameras.direction(-45, 90)
    assert d == pytest.approx([0, -math.sqrt(0.5), -math.sqrt(0.5)], abs=1e-9)
    p = (547401.5, 120748.0, 33.25)
    assert cameras.from_world_cm(cameras.to_world_cm(p, ORIGIN), ORIGIN) == pytest.approx(p)
    assert cameras.to_world_cm(p, ORIGIN) == [150.0, 200.0, 3325.0]


def test_heights_over_the_ground_read_the_drawn_ground(scene):
    assert scene.ground(547500, 120750) == pytest.approx(40.0)
    assert scene.ground(547450, 120700) == pytest.approx(35.0)
    assert scene.ground(548500, 120750) is None


def test_a_clear_camera_is_kept_and_says_what_it_sees(scene):
    cam = {"id": "house", "from": (547480.0, 120750.0, 1.7, "ground"), "look": (547515.0, 120750.0, 3.0, "ground")}
    out = cameras.place(scene, cam, ORIGIN)
    assert not out["moved"] and "r/buildings M_brick_red" in out["how"]
    assert out["location_cm"] == [8000.0, 0.0, pytest.approx(3970.0)] and out["yaw"] == pytest.approx(0.0)


def test_an_eye_in_a_crown_or_under_a_roof_is_moved_round_its_target(scene):
    tree = (547520.0, 120770.0)  # the crown spans 0.24-1.0 of 12 m over the ground: 2.9-12 m up, 4.4 m wide
    cam = {"id": "in-tree", "from": (*tree, 7.0, "ground"), "look": (547490.0, 120770.0, 1.0, "ground")}
    out = cameras.place(scene, cam, ORIGIN)
    assert out["moved"] and "MOVED (the eye is in a tree crown): swung" in out["how"]
    eye = cameras.from_world_cm(out["location_cm"], ORIGIN)
    w = scene.window(eye[:2], eye[:2])
    assert not cameras.in_crown(w["crowns"], eye)
    assert math.dist(eye[:2], (547490.0, 120770.0)) == pytest.approx(30.0, abs=0.01)  # same range from the target
    assert eye[2] - scene.ground(eye[0], eye[1]) == pytest.approx(7.0, abs=0.01)  # same height over the ground
    roofed = {"id": "in-house", "from": (547520.0, 120750.0, 2.0, "ground"), "look": (547560.0, 120750.0, 1.0, "ground")}
    assert "MOVED (the eye is under a roof)" in cameras.place(scene, roofed, ORIGIN)["how"]
    above = {"id": "over-tree", "from": (*tree, 13.0, "ground"), "look": (547490.0, 120770.0, 1.0, "ground")}
    assert not cameras.place(scene, above, ORIGIN)["moved"]  # over the crown's top: clear (a cylinder would say not)


def test_a_line_through_the_house_to_its_target_is_blocked(scene):
    behind = (547540.0, 120750.0, 42.0)  # east of the house, 2 m over the ground there
    why, _ = cameras.judge(scene, (547490.0, 120750.0, 41.0), behind)
    assert why and "short of the target" in why
    assert cameras.judge(scene, (547490.0, 120780.0, 41.0), (547540.0, 120780.0, 46.0))[0] is None


def test_a_hedge_is_solid_to_the_sight_test(tmp_path):
    """Town's hedges.glb (#158): a line through a hedge is blocked, and an eye inside one is moved out of it."""
    d = tmp_path / "regions" / "h"
    d.mkdir(parents=True)
    g = [(x, y, 30.0) for y in (-100, 100) for x in (-100, 100)]
    glb(d / "terrain.glb", [("M_grass", g, [[0, 1, 2], [1, 3, 2]])])
    hv, hf = box(0, -5, 1.5, 5, 30.0, 32.5)  # 1.5 m thick, 10 m long (north-south), 2.5 m tall, 0-1.5 m east
    glb(d / "hedges.glb", [("M_hedge", hv, hf)])
    (d / "manifest.json").write_text(json.dumps({
        "region": "h", "coordinates": {"origin_bng": {"e": 547500, "n": 120750},
                                       "extent_local_m": {"x_east": [-100, 100], "y_north": [-100, 100]}}}))
    scene = cameras.Scene(tmp_path)
    over = {"id": "over", "from": (547480.0, 120750.0, 1.7, "ground"), "look": (547510.0, 120750.0, 1.0, "ground")}
    out = cameras.place(scene, over, ORIGIN)  # 20 m west of the hedge, looking at the grass 9.5 m past it
    assert out["moved"] and "the line meets h/hedges M_hedge at 20.0 m" in out["how"]
    face = {"id": "face", "from": (547480.0, 120750.0, 1.7, "ground"), "look": (547500.0, 120750.0, 1.5, "ground")}
    out = cameras.place(scene, face, ORIGIN)  # the hedge's own face: what the camera is for
    assert not out["moved"] and out["how"] == "as given: meets h/hedges M_hedge at 20.0 m"
    inside = {"id": "inside", "from": (547500.75, 120750.0, 1.7, "ground"), "look": (547530.0, 120750.0, 1.0, "ground")}
    assert "MOVED (the eye is in a hedge)" in cameras.place(scene, inside, ORIGIN)["how"]


def test_a_camera_with_no_target_aims_at_the_first_surface_on_its_axis(scene):
    cam = {"id": "b", "from": (547480.0, 120750.0, 1.7, "ground"), "bearing": 90.0, "pitch": 10.0}
    out = cameras.place(scene, cam, ORIGIN)  # level, it would meet the ground rising 0.1 m per m first
    assert out["target_bng"][0] == pytest.approx(547515.0) and "M_brick_red" in out["how"]
    raw = {"id": "c", "camera": [8000.0, 0.0, 3970.0, 10.0, 0.0]}  # the same camera, in world cm
    assert cameras.place(scene, raw, ORIGIN)["target_bng"] == out["target_bng"]


def test_prepare_reports_a_bad_file_and_places_the_rest(build, tmp_path):
    good = write(tmp_path, {"cameras": [{"id": "a", "from": "547480,120750", "bearing": 90}]}, "1-good.json")
    off = write(tmp_path, {"cameras": [{"id": "far", "from": "550000,120750", "bearing": 90}]}, "2-off.json")
    bad = write(tmp_path, {"cameras": [{"id": "B"}]}, "3-bad.json")
    out = cameras.prepare([good, off, bad], build, ORIGIN)
    assert out["1-good"]["error"] is None and out["1-good"]["cameras"][0]["id"] == "a"
    assert "no drawn ground" in out["2-off"]["error"] and out["2-off"]["cameras"] == []
    assert out["3-bad"]["cameras"] == [] and "camera id" in out["3-bad"]["error"]


def test_every_committed_camera_file_reads():
    """A camera file the next check could not read would be skipped there; catch it at the push."""
    for path in cameras.registry(ROOT / "world-builder" / "cameras"):
        f = cameras.parse_file(path)
        assert f["cameras"], path.name


# --- shots_report.py ---------------------------------------------------------------------------------------------

def png(path, colour, patch=None):
    a = np.full((56, 96, 3), colour, np.uint8)  # divisible by shots_report.DOWNSAMPLE
    if patch:
        (y0, y1, x0, x1), c = patch
        a[y0:y1, x0:x1] = c
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(path)


def test_diff_counts_pixels_a_channel_moves_past_the_noise(tmp_path):
    report = load("shots_report")
    png(tmp_path / "a.png", 100)
    png(tmp_path / "b.png", 110)  # +10 everywhere: noise
    png(tmp_path / "c.png", 100, ((0, 28, 0, 96), 200))  # half the frame changed
    assert report.diff_pct(tmp_path / "a.png", tmp_path / "b.png") == 0.0
    assert report.diff_pct(tmp_path / "a.png", tmp_path / "c.png") == pytest.approx(50.0)


def test_camera_pairs_with_a_diff_and_a_caption_stub(tmp_path):
    report = load("shots_report")
    out = tmp_path / "Vuckfield"
    cams = [{"id": "a", "note": "the kerb", "how": "as given"}, {"id": "b", "how": "MOVED (x)", "moved": True}]
    (out / "prestart.json").parent.mkdir(parents=True)
    (out / "prestart.json").write_text(json.dumps({"cameras": {
        "7-x": {"what": "w", "issue": 7, "lane": "town", "befores": "shoot", "level_commit": "c1", "cameras": cams},
        "8-y": {"befores": "none", "cameras": [{"id": "a"}]}, "9-z": {"befores": "shoot", "cameras": [{"id": "a"}]}}}))
    (out / "automation.json").write_text(json.dumps({"verdict": "PASS", "cameras": {"after": {
        "7-x": [{"id": "a", "ok": True}, {"id": "b", "ok": True}], "8-y": [{"id": "a", "ok": True}]}}}))
    for cid, after in (("a", ((0, 56, 0, 48), 200)), ("b", None)):
        png(out / "cameras" / "7-x" / "before" / f"{cid}.png", 100)
        png(out / "cameras" / "7-x" / "after" / f"{cid}.png", 100, after)
    png(out / "cameras" / "8-y" / "after" / "a.png", 100)
    made = report.camera_pairs("c2", out)
    assert set(made) == {"7-x", "8-y"}  # 9-z's afters were not shot
    folder = Path(made["7-x"])
    assert sorted(p.name for p in folder.iterdir()) == ["01_a.jpg", "02_b.jpg", "captions.txt"]
    captions = (folder / "captions.txt").read_text()
    assert "01_a.jpg: the kerb [50.0 % of pixels changed; diff 50.00 %]" in captions
    assert "02_b.jpg: (caption) [no visible change; diff 0.00 %] [MOVED (x)]" in captions
    assert "after only" in (Path(made["8-y"]) / "captions.txt").read_text()


def test_a_camera_placed_after_the_pipeline_is_an_after_alone_beside_the_pairs(tmp_path):
    """#139: the plan's afters add a camera prestart could not place (on ground the change adds); it has no before,
    even if a before of that id lies about from an earlier form of the file."""
    report = load("shots_report")
    out = tmp_path / "Vuckfield"
    early = {"id": "a", "how": "as given"}
    late = {"id": "edge", "how": "NOT CLEAR anywhere tried, kept as given: the line meets x", "late": True}
    (out / "prestart.json").parent.mkdir(parents=True)
    (out / "prestart.json").write_text(json.dumps({"cameras": {
        "7-x": {"what": "w", "issue": 7, "lane": "town", "befores": "kept", "level_commit": "c1", "cameras": [early]}}}))
    (out / "plan.json").write_text(json.dumps({"cameras": {
        "7-x": {"what": "w", "issue": 7, "lane": "town", "befores": "kept", "level_commit": "c1",
                "cameras": [early, late], "late": ["edge"], "missing": ["gone"]}}}))
    (out / "automation.json").write_text(json.dumps({"verdict": "PASS", "cameras": {"after": {
        "7-x": [{"id": "a", "ok": True}, {"id": "edge", "ok": True}]}}}))
    for cid in ("a", "edge"):
        png(out / "cameras" / "7-x" / "before" / f"{cid}.png", 100)
        png(out / "cameras" / "7-x" / "after" / f"{cid}.png", 100, ((0, 56, 0, 48), 200))
    folder = Path(report.camera_pairs("c2", out)["7-x"])
    assert sorted(p.name for p in folder.iterdir()) == ["01_a.jpg", "02_edge.jpg", "captions.txt"]
    captions = (folder / "captions.txt").read_text()
    assert "01_a.jpg: (caption) [50.0 % of pixels changed" in captions
    assert "02_edge.jpg: (caption) [after only: placed after the pipeline" in captions
    assert "[NOT CLEAR anywhere tried, kept as given: the line meets x]" in captions  # said even when not moved
    assert "gone: NOT PLACED on the build before the change or after it" in captions
    assert captions.startswith("7-x: w (issue 7, town); befores kept")


def test_the_diff_report_pairs_only_views_that_changed(tmp_path):
    report = load("shots_report")
    out = tmp_path / "Vuckfield"
    for name, new in (("same", None), ("moved", ((0, 56, 0, 96), 250))):
        png(out / "baseline-full" / "world" / f"{name}.png", 100)
        png(out / "screenshots" / "world" / f"{name}.png", 100, new)
    png(out / "screenshots" / "r" / "new.png", 100)
    (out / "baseline-full" / "meta.json").write_text(json.dumps({"commit": "c1"}))
    folder = report.diff_report(out / "baseline-full", "c2", "full-c2", out=out)
    assert sorted(p.name for p in folder.iterdir()) == ["01_world__moved.jpg", "report.txt"]
    text = (folder / "report.txt").read_text()
    assert text.startswith("1 of 2 views changed") and "no reference for: r" in text.replace("\\", "/")
    report.keep(out / "baseline-full", None, {"commit": "c2"}, out=out)
    assert json.loads((out / "baseline-full" / "meta.json").read_text()) == {"commit": "c2"}
    assert (out / "baseline-full" / "r" / "new.png").exists()


def plan_prints(out, regions, world_files, record=True, fingerprints=None):
    """plan.json with check_plan's prints of regions {id: {file: SHA-1}} and a world placing them all; with record,
    verified.json's "level" as check_plan.record leaves it after that plan's run. A fingerprint follows its files
    unless given (a manifest's own change)."""
    fps = {r: "+".join(f"{n}={h}" for n, h in sorted(f.items())) for r, f in regions.items()} | (fingerprints or {})
    world = {"fingerprint": "+".join(sorted(world_files.values())), "files": world_files, "regions": sorted(regions)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps({"regions": {r: {"fingerprint": fps[r], "files": f}
                                                           for r, f in regions.items()}, "world": world}))
    if record:
        (out / "verified.json").write_text(json.dumps({"level": {"fingerprint": world["fingerprint"], "regions": fps,
                                                                 "mode": "full"}}))


def lines_of(folder):
    return (folder / "report.txt").read_text().splitlines()


@pytest.mark.parametrize("into, only", [("baseline-full", None), ("previous", "world")])  # a full's keep, a quick's
def test_the_diff_report_says_which_files_bytes_changed_since_the_reference(tmp_path, capsys, into, only):
    """#146: a full imports every file afresh, so `imports: N imported, M reused` cannot say what changed; keep stores
    what drew the shots it keeps, and the next diff names the files whose bytes differ, region by region."""
    report = load("shots_report")
    out = tmp_path / "Vuckfield"
    png(out / "screenshots" / "world" / "v.png", 100)
    was_a = {"terrain.glb": "t1", "roads.glb": "r1", "water.glb": "w1", "rail.glb": "l1"}
    plan_prints(out, {"a": was_a, "b": {"terrain.glb": "u1"}, "gone": {"terrain.glb": "g1"}}, {"surround.glb": "s1"})
    report.keep(out / into, only, {"commit": "c1"}, out=out)
    kept = json.loads((out / into / "meta.json").read_text())
    assert kept["commit"] == "c1" and kept["drawn"]["a"]["files"] == was_a
    plan_prints(out, {"a": {"terrain.glb": "t1", "roads.glb": "r2", "buildings.glb": "b2"}, "b": {"terrain.glb": "u1"},
                      "c": {"terrain.glb": "c1"}}, {"surround.glb": "s2"})
    folder = report.diff_report(out / into, "c2", "x-c2", only, out=out)
    line = ("new bytes since c1: a: buildings.glb, roads.glb, rail.glb (gone), water.glb (gone); c (new); gone (gone); "
            "world: surround.glb (2 files as then)")
    assert lines_of(folder)[1] == line and line in capsys.readouterr().out
    report.keep(out / into, only, {"commit": "c2"}, out=out)  # the same plan: nothing new since
    assert lines_of(report.diff_report(out / into, "c3", "x-c3", only, out=out))[1] == (
        "new bytes since c2: none (6 files as then)")
    plan_prints(out, {"a": {"terrain.glb": "t1", "roads.glb": "r2", "buildings.glb": "b2"}, "b": {"terrain.glb": "u1"},
                      "c": {"terrain.glb": "c1"}}, {"surround.glb": "s2"}, fingerprints={"b": "a collision change"})
    assert lines_of(report.diff_report(out / into, "c4", "x-c4", only, out=out))[1] == (
        "new bytes since c2: b: its manifest only (6 files as then)")


@pytest.mark.parametrize("case", ["voided", "planned since", "world planned since", "regions run", "no prints",
                                  "now a regions run", "now without files"])
def test_shots_kept_without_their_own_prints_say_the_bytes_are_not_known(tmp_path, monkeypatch, case):
    """Review of #146: previous is kept before a quick run plans, so plan.json may not be what drew the shots: a run
    since voided the level (check_plan.begin), planned other bytes and stopped, or planned only some regions (-Regions);
    those keeps store no prints. On the diff's side, a -Regions plan cannot speak for the regions it left out, and a
    plan whose prints lack their files (check_plan renamed them) says so rather than fail the report."""
    report = load("shots_report")
    out = tmp_path / "Vuckfield"
    png(out / "screenshots" / "world" / "v.png", 100)
    both = {"a": {"terrain.glb": "t1"}, "b": {"terrain.glb": "u1"}}
    plan_prints(out, both, {"surround.glb": "s1"})
    if case == "voided":
        (out / "verified.json").write_text(json.dumps({"level": None}))
    elif case == "planned since":  # the level is still the first plan's
        plan_prints(out, {"a": {"terrain.glb": "t2"}, "b": {"terrain.glb": "u1"}}, {"surround.glb": "s1"}, record=False)
    elif case == "world planned since":
        plan_prints(out, both, {"surround.glb": "s2"}, record=False)
    elif case == "regions run":
        p = json.loads((out / "plan.json").read_text())
        (out / "plan.json").write_text(json.dumps({**p, "regions": {"a": p["regions"]["a"]}}))
    elif case == "no prints":
        (out / "plan.json").write_text(json.dumps({"cameras": {}}))
    commit = "" if case == "voided" else "c1"  # build_headless passes prestart's level_commit: null once voided
    report.keep(out / "previous", "world", {"commit": commit}, out=out)
    assert ("drawn" in json.loads((out / "previous" / "meta.json").read_text())) == case.startswith("now")
    plan_prints(out, both, {"surround.glb": "s1"})  # the quick run's own plan
    p = json.loads((out / "plan.json").read_text())
    if case == "now a regions run":
        (out / "plan.json").write_text(json.dumps({**p, "regions": {"b": p["regions"]["b"]}}))
    elif case == "now without files":
        (out / "plan.json").write_text(json.dumps({**p, "world": {k: v for k, v in p["world"].items() if k != "files"}}))
    png(out / "screenshots" / "world" / "v.png", 100, ((0, 56, 0, 96), 250))  # the view changed: a pair is drawn
    labels = []
    monkeypatch.setattr(report.compare_shots, "pair", lambda shots, captions, *a: labels.append(captions))
    lines = lines_of(report.diff_report(out / "previous", "c2", "quick-c2", "world", out=out))
    label = "previous (kept with no commit)" if case == "voided" else "c1"
    where = "in plan.json" if case.startswith("now") else "kept with the reference"
    assert lines[0].endswith(f"c2 against {label}:") and labels == [[f"{label} (world)", "c2: 100.0 % changed"]]
    assert lines[1] == f"new bytes since {label}: not known (no file prints {where})"


@pytest.mark.parametrize("material, found", [("M_tarmac", True), ("M_paving", True), ("M_footway", True),
                                             ("M_path", True), ("M_kerb", False), ("M_marking", False),
                                             ("M_grass", False)])
def test_a_ground_spot_is_aimed_along_the_walkable_surfaces_of_its_roads(tmp_path, material, found):
    """pick_cameras' bng: spot takes its axis from roads.glb's carriageway and paved tops round it: #127 step 2 names
    the footway's asphalt and the unsealed paths apart from the flags (M_paving); a kerb is a skirt and a marking paint
    on the tarmac, not tops of their own."""
    pick = load("pick_cameras")
    d = tmp_path / "r"
    d.mkdir()
    g = [(x, y, 30.0) for y in (-100, 100) for x in (-100, 100)]
    glb(d / "terrain.glb", [("M_grass", g, [[0, 1, 2], [1, 3, 2]])])
    # a strip 24 m long and 2 m wide through the spot, north-east to south-west (a mirror image runs north-west), in
    # 2 m quads
    ax = np.array([1.0, 1.0]) / math.sqrt(2)
    across = np.array([-ax[1], ax[0]])
    strip = [(*(t * ax + s * across), 30.1) for t in np.arange(-12, 13, 2) for s in (-1, 1)]
    quads = [[[2 * i, 2 * i + 2, 2 * i + 1], [2 * i + 1, 2 * i + 2, 2 * i + 3]] for i in range(len(strip) // 2 - 1)]
    glb(d / "roads.glb", [(material, strip, [t for q in quads for t in q])])
    cams = pick.spot_cams([(str(d), 547500.0, 120750.0)], "s", 547500.0, 120750.0)
    assert [c.split("=")[0] for c in cams] == (["s-along", "s-side"] if found else [])
    if found:  # the along camera looks along the strip (within the picker's 15 degrees), the side across it
        for cam, along in zip(cams, (True, False)):
            x, y = (float(v) for v in cam.split("=")[1].split(",")[:2])
            de, dn = x / 100 - 100.0, -y / 100  # metres from the spot, east and north
            on, off = de * ax[0] + dn * ax[1], de * across[0] + dn * across[1]
            assert (abs(off) <= math.tan(math.radians(16)) * abs(on)) == along, cam
