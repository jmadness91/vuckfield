"""tools/render_glb.py (D71): Blender previews framed as Unreal frames the same camera.

The frame and camera maths run everywhere; the renders need Blender and skip without it (CI has none).
"""
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest
import trimesh

from regions import fixture_manifest

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rg = _load("render_glb")


def _args(*argv):
    return rg.parser().parse_args([*argv, "--out", "unused"])


# --- frames and cameras --------------------------------------------------------------------------------------------

def test_a_viewpoint_stands_at_its_bng_point_in_its_region_level():
    m = fixture_manifest("nursery-lane")
    o = m["coordinates"]["origin_bng"]
    for vp in m["viewpoints"]:
        e, n, h = rg.unreal_to_bng(vp["location_cm"], (o["e"], o["n"]))
        assert (e, n) == pytest.approx(vp["from_bng"], abs=0.01), vp["id"]
        assert h == pytest.approx(vp["ground_m"] + vp["eye_m"], abs=0.01), vp["id"]
        assert rg.bng_to_unreal(e, n, h, (o["e"], o["n"])) == pytest.approx(vp["location_cm"], abs=1e-6)


def test_a_viewpoint_looks_where_its_manifest_says():
    """Unreal's yaw (0 east, 90 south) turned into the scene's frame (y north) points at look_at_bng."""
    m = fixture_manifest("nursery-lane")
    for vp in m["viewpoints"]:
        r = vp["rotation_deg"]
        fx, fy, fz = rg.unreal_forward(r["pitch"], r["yaw"])
        de, dn = vp["look_at_bng"][0] - vp["from_bng"][0], vp["look_at_bng"][1] - vp["from_bng"][1]
        assert math.degrees(math.atan2(fy, fx)) == pytest.approx(math.degrees(math.atan2(dn, de)), abs=0.02), vp["id"]
        assert math.degrees(math.asin(fz)) == pytest.approx(r["pitch"], abs=1e-9)


@pytest.mark.parametrize("pitch,yaw,expect", [
    (0, 0, (1, 0, 0)), (0, 90, (0, -1, 0)), (0, -90, (0, 1, 0)), (0, 180, (-1, 0, 0)), (90, 0, (0, 0, 1)),
])
def test_unreal_east_is_x_and_its_south_is_minus_y(pitch, yaw, expect):
    assert rg.unreal_forward(pitch, yaw) == pytest.approx(expect, abs=1e-12)


def test_angles_and_forward_are_inverse():
    for pitch, yaw in ((-30.0, 45.0), (5.27, -68.01), (-89.0, 179.0), (10.0, -179.5)):
        fx, fy, fz = rg.unreal_forward(pitch, yaw)
        p, y = rg.unreal_angles((100.0, 200.0, 50.0), (100.0 + fx, 200.0 + fy, 50.0 + fz))
        assert (p, y) == pytest.approx((pitch, yaw), abs=1e-9)


def test_bng_lands_in_the_scene_as_in_the_world_level():
    """Scene metres from the world origin, y north; Unreal's world level is the same in cm with y south."""
    origin = (547400.0, 120750.0)
    e, n = 547612.5, 120321.25
    x, y = rg.to_scene(e, n, origin)
    ux, uy, _ = rg.bng_to_unreal(e, n, 0.0, origin)
    assert (x, y) == (212.5, -428.75)
    assert (ux / 100, -uy / 100) == pytest.approx((x, y))


def test_the_field_of_view_is_unreals_90_degrees_across():
    assert rg.lens_mm(90.0) == pytest.approx(18.0)
    assert rg.lens_mm(90.0, 24.0) == pytest.approx(12.0)
    assert rg.vertical_fov(90.0, 1920, 1080) == pytest.approx(58.7155, abs=1e-3)
    assert rg.vertical_fov(90.0, 960, 540) == rg.vertical_fov(90.0, 1920, 1080)
    assert rg.vertical_fov(90.0, 1000, 1000) == pytest.approx(90.0)


# --- arguments -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,expect", [
    ("547600,119700", (547600.0, 119700.0, 1.7, "ground")),
    ("547600, 119700, 25", (547600.0, 119700.0, 25.0, "ground")),
    ("547600.5,119700.25,120aod", (547600.5, 119700.25, 120.0, "aod")),
    ("547600,119700,62.5AOD", (547600.0, 119700.0, 62.5, "aod")),
])
def test_points_are_bng_and_a_height_over_the_ground_or_absolute(text, expect):
    assert rg.parse_point(text) == expect


@pytest.mark.parametrize("text", ["547600", "547600,119700,1,2", "a,b", "547600,119700,high"])
def test_a_bad_point_is_refused(text):
    with pytest.raises(rg.Problem):
        rg.parse_point(text)


def test_cameras_take_experiment_ps1s_syntax():
    assert rg.parse_camera("eaves=12000,-3400,5200,-5,130") == {
        "id": "eaves", "location_cm": [12000.0, -3400.0, 5200.0], "pitch": -5.0, "yaw": 130.0}
    for bad in ("eaves=1,2,3,4", "=1,2,3,4,5", "eaves"):
        with pytest.raises(rg.Problem):
            rg.parse_camera(bad)


def test_sizes():
    assert rg.parse_size("1920x1080") == (1920, 1080)
    with pytest.raises(rg.Problem):
        rg.parse_size("1920*1080")


def test_a_spec_json_written_by_powershell_reads(tmp_path):
    """experiment.ps1 writes spec.json through Set-Content -Encoding utf8: a BOM in Windows PowerShell."""
    spec = {"name": "before-x", "level": "world", "viewpoints": ["new-town--seam-north", None],
            "cameras": [{"id": "eaves", "location_cm": [12000, -3400, 5200], "pitch": -5, "yaw": 130}],
            "variants": ["base"], "settle_s": 8, "out_dir": "x"}
    p = tmp_path / "spec.json"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps(spec).encode())
    assert rg.read_spec(p) == {"level": "world", "viewpoints": ["new-town--seam-north"], "cameras": [
        {"id": "eaves", "location_cm": [12000.0, -3400.0, 5200.0], "pitch": -5.0, "yaw": 130.0}]}
    p.write_text(json.dumps({"cameras": []}))
    with pytest.raises(rg.Problem):
        rg.read_spec(p)


def test_a_missing_blender_says_where_it_looked(tmp_path):
    with pytest.raises(rg.Problem, match="--blender"):
        rg.blender_path(str(tmp_path / "nope.exe"), env={})
    with pytest.raises(rg.Problem, match="VUCKFIELD_BLENDER"):
        rg.blender_path(None, env={"VUCKFIELD_BLENDER": str(tmp_path / "nope.exe")})
    exe = tmp_path / "blender.exe"
    exe.write_bytes(b"")
    assert rg.blender_path(None, env={"VUCKFIELD_BLENDER": str(exe)}) == exe
    assert rg.blender_path(str(exe), env={"VUCKFIELD_BLENDER": str(tmp_path / "nope.exe")}) == exe


def test_no_render_while_an_unreal_editor_has_the_gpu(build, tmp_path, monkeypatch, capsys):
    exe = tmp_path / "blender.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(rg, "unreal_running", lambda: True)
    monkeypatch.setattr(rg, "run", lambda *a: pytest.fail("Blender started while Unreal runs"))
    argv = ["--build", str(build), "--region", "a", "--viewpoint", "street", "--blender", str(exe), "--out",
            str(tmp_path / "out")]
    assert rg.main(argv) == 2
    assert "Unreal editor is running" in capsys.readouterr().err
    monkeypatch.setattr(rg, "run", lambda *a: (_ for _ in ()).throw(rg.Problem("ran")))
    assert rg.main(argv + ["--while-unreal"]) == 2
    assert "ran" in capsys.readouterr().err


def test_a_before_is_the_same_name_or_an_experiments_first_shot(tmp_path):
    for name in ("a.png", "b--1-hide_crown_.png", "b--0-base.png", "b--10-base.png", "bb--0-base.png"):
        (tmp_path / name).write_bytes(b"")
    assert rg.before_image(tmp_path, "a") == tmp_path / "a.png"
    assert rg.before_image(tmp_path, "b") == tmp_path / "b--0-base.png"
    assert rg.before_image(tmp_path, "c") is None


# --- the plan (a fake build) ---------------------------------------------------------------------------------------

def _region(build: Path, rid: str, origin, viewpoints, files=("terrain", "roads")):
    d = build / "regions" / rid
    d.mkdir(parents=True)
    for f in files:
        (d / f"{f}.glb").write_bytes(b"")
    (d / "manifest.json").write_text(json.dumps({
        "coordinates": {"origin_bng": {"e": origin[0], "n": origin[1]}},
        "files": {f: {"file": f"{f}.glb"} for f in files}, "viewpoints": viewpoints, "built_at": "now"}))


def _vp(vid, x, y, z, pitch=0.0, yaw=0.0):
    return {"id": vid, "location_cm": [x, y, z], "rotation_deg": {"pitch": pitch, "yaw": yaw, "roll": 0.0}}


@pytest.fixture
def build(tmp_path):
    b = tmp_path / "build"
    _region(b, "a", (547600, 119800), [_vp("overview", 0, 0, 10000, -30, -90), _vp("street", 1000, -2000, 5000)])
    _region(b, "b", (547400, 120400), [_vp("overview", 0, 0, 9000), _vp("seam", -500, 300, 4000, 2, 45)])
    (b / "world").mkdir()
    (b / "world" / "manifest.json").write_text(json.dumps({
        "world": "w", "origin_bng": {"e": 547400, "n": 120750},
        "regions": [{"id": "a", "offset_cm": [20000.0, 95000.0, 0.0]}, {"id": "b", "offset_cm": [0.0, 35000.0, 0.0]}],
        "viewpoints": [{"id": "b--seam", "location_cm": [-500, 35300, 4000],
                        "rotation_deg": {"pitch": 2, "yaw": 45, "roll": 0}}]}))
    return b


def test_regions_stand_at_their_offsets_from_the_world_origin(build):
    job = rg.plan(_args("--build", str(build), "--region", "a,b", "--viewpoint", "street"))
    assert job["origin_bng"] == [547400.0, 120750.0]
    assert [(p["id"], p["offset_m"]) for p in job["parts"]] == [("a", [200.0, -950.0, 0.0]), ("b", [0.0, -350.0, 0.0])]
    assert job["parts"][0]["files"] == [["terrain", "terrain.glb"], ["roads", "roads.glb"]]
    (cam,) = job["cameras"]
    # 10 m east and 20 m north of a's origin (Unreal y is south), 50 m AOD; looking east
    assert cam["location"] == pytest.approx([210.0, -930.0, 50.0])
    assert cam["bng"] == [547610.0, 119820.0, 50.0]
    assert cam["forward"] == pytest.approx([1.0, 0.0, 0.0])


def test_a_region_viewpoint_and_its_world_copy_are_one_camera(build):
    alone = rg.plan(_args("--build", str(build), "--region", "b", "--viewpoint", "seam"))["cameras"][0]
    world = rg.plan(_args("--build", str(build), "--world", "--viewpoint", "b--seam"))["cameras"][0]
    assert alone["location"] == pytest.approx(world["location"])
    assert alone["forward"] == pytest.approx(world["forward"])


def test_the_first_region_listed_owns_a_shared_viewpoint_id(build):
    job = rg.plan(_args("--build", str(build), "--region", "b", "--region", "a", "--viewpoint", "overview"))
    assert job["level"] == "b" and job["cameras"][0]["location"] == pytest.approx([0.0, -350.0, 90.0])
    every = rg.plan(_args("--build", str(build), "--region", "a", "--viewpoint", "all"))
    assert [c["id"] for c in every["cameras"]] == ["overview", "street"]


def test_from_and_look_cameras_are_in_the_scene_frame_and_named(build):
    job = rg.plan(_args("--build", str(build), "--region", "a", "--from", "547610,119820", "--look",
                        "547650,119900,60aod", "--from", "547500,119700,30", "--look", "547500,119800",
                        "--name", "one", "--name", "two"))
    one, two = job["cameras"]
    assert one == {"id": "one", "from": [210.0, -930.0, 1.7, "ground"], "look": [250.0, -850.0, 60.0, "aod"],
                   "source": "--from/--look"}
    assert two["id"] == "two" and two["from"] == [100.0, -1050.0, 30.0, "ground"]
    anon = rg.plan(_args("--build", str(build), "--region", "a", "--from", "547610,119820", "--look", "547650,119900"))
    assert anon["cameras"][0]["id"] == "from-547610-119820"


def test_a_spec_json_brings_its_level_viewpoints_and_cameras(build, tmp_path):
    p = tmp_path / "spec.json"
    p.write_text(json.dumps({"level": "a", "viewpoints": ["street"],
                             "cameras": [{"id": "up", "location_cm": [0, 0, 20000], "pitch": -90, "yaw": 0}]}))
    job = rg.plan(_args("--build", str(build), "--cameras-from", str(p)))
    assert [p["id"] for p in job["parts"]] == ["a"]
    assert [c["id"] for c in job["cameras"]] == ["street", "up"]
    assert job["cameras"][1]["location"] == pytest.approx([200.0, -950.0, 200.0])
    p.write_text(json.dumps({"level": "world", "viewpoints": ["b--seam"], "cameras": []}))
    job = rg.plan(_args("--build", str(build), "--cameras-from", str(p)))
    assert [p["id"] for p in job["parts"]] == ["a", "b"] and job["level"] == "world"
    assert rg.plan(_args("--build", str(build), "--cameras-from", str(p), "--camera-level", "world"))["level"] == "world"
    with pytest.raises(rg.Problem, match="drop --camera-level"):  # its cameras are in its own level's frame
        rg.plan(_args("--build", str(build), "--cameras-from", str(p), "--camera-level", "a"))


def test_an_experiment_camera_string_round_trips(build):
    job = rg.plan(_args("--build", str(build), "--world", "--camera", "eaves=12000,-3400,5200,-5,130"))
    (cam,) = job["cameras"]
    assert rg.experiment_camera("eaves", cam["location"], cam["forward"], job["origin_bng"],
                                job["level_origin_bng"]) == "eaves=12000,-3400,5200,-5.0,130.0"
    alone = rg.plan(_args("--build", str(build), "--region", "a", "--camera", "c=100,200,5000,0,-90"))
    (cam,) = alone["cameras"]
    assert cam["bng"] == [547601.0, 119798.0, 50.0]
    assert rg.experiment_camera("c", cam["location"], cam["forward"], alone["origin_bng"],
                                alone["level_origin_bng"]) == "c=100,200,5000,0.0,-90.0"


def test_a_viewpoint_of_a_region_listed_later_is_read_in_its_own_level(build):
    """b's seam with a loaded first is where the world's b--seam is, not 632 m off in a's frame."""
    both = rg.plan(_args("--build", str(build), "--region", "a,b", "--viewpoint", "seam"))
    world = rg.plan(_args("--build", str(build), "--world", "--viewpoint", "b--seam"))
    assert both["level"] == "a" and both["cameras"][0]["location"] == pytest.approx(world["cameras"][0]["location"])
    assert both["cameras"][0]["source"] == "viewpoint of b"


def test_several_regions_take_a_camera_only_in_a_named_level(build):
    """--camera with several --region is refused unless --camera-level names its frame (D108.12): world (L_uckfield,
    world.json's origin) or a loaded region; one region, or --world, keeps its own level."""
    cam = "c=100,200,5000,0,-90"
    with pytest.raises(rg.Problem, match="--camera-level world"):
        rg.plan(_args("--build", str(build), "--region", "a,b", "--camera", cam))
    world = rg.plan(_args("--build", str(build), "--region", "b,a", "--camera-level", "world", "--camera", cam))
    assert world["level"] == "world" and world["level_origin_bng"] == [547400.0, 120750.0]
    assert world["cameras"][0]["bng"] == [547401.0, 120748.0, 50.0]
    assert world["cameras"][0]["location"] == pytest.approx([1.0, -2.0, 50.0])
    in_b = rg.plan(_args("--build", str(build), "--region", "a,b", "--camera-level", "b", "--camera", cam))
    assert in_b["level"] == "b" and in_b["cameras"][0]["bng"] == [547401.0, 120398.0, 50.0]
    assert rg.experiment_camera("c", in_b["cameras"][0]["location"], in_b["cameras"][0]["forward"],
                                in_b["origin_bng"], in_b["level_origin_bng"]) == "c=100,200,5000,0.0,-90.0"
    one = rg.plan(_args("--build", str(build), "--region", "a", "--camera", cam))
    assert one["level"] == "a" and one["cameras"][0]["bng"] == [547601.0, 119798.0, 50.0]
    in_a = rg.plan(_args("--build", str(build), "--world", "--camera-level", "a", "--camera", cam,
                         "--viewpoint", "b--seam"))  # the world's viewpoints stay in the world's frame
    seam = rg.plan(_args("--build", str(build), "--world", "--viewpoint", "b--seam"))["cameras"][0]
    assert in_a["level"] == "a" and in_a["cameras"][1]["bng"] == [547601.0, 119798.0, 50.0]
    assert in_a["cameras"][0]["bng"] == seam["bng"]
    alone = rg.plan(_args("--build", str(build), "--region", "a,b", "--viewpoint", "street"))
    assert alone["level"] == "a"  # no --camera: nothing to name


@pytest.mark.parametrize("argv,match", [
    (("--viewpoint", "x"), "say what to load"),
    (("--region", "a", "--camera-level", "b", "--camera", "c=1,2,3,4,5"), "a region loaded"),
    (("--region", "zzz", "--viewpoint", "x"), "not built"),
    (("--region", "a", "--viewpoint", "nope"), "no viewpoint 'nope'"),
    (("--region", "a"), "no cameras"),
    (("--region", "a", "--from", "1,2"), "one --look for each --from"),
    (("--region", "a", "--viewpoint", "street", "--viewpoint", "street"), "named twice"),
    (("--region", "a", "--world", "--viewpoint", "street"), "drop --region"),
    (("--region", "a", "--camera", "a/b=1,2,3,4,5"), "file names"),
])
def test_bad_requests_are_refused_clearly(build, argv, match):
    with pytest.raises(rg.Problem, match=match):
        rg.plan(_args("--build", str(build), *argv))


def test_fast_and_size(build):
    job = rg.plan(_args("--build", str(build), "--region", "a", "--viewpoint", "street", "--fast"))
    assert (job["render"]["width"], job["render"]["height"]) == rg.FAST_SIZE
    job = rg.plan(_args("--build", str(build), "--region", "a", "--viewpoint", "street", "--size", "640x480"))
    assert (job["render"]["width"], job["render"]["height"]) == (640, 480)
    assert job["render"]["lens_mm"] == pytest.approx(18.0)


# --- in Blender ----------------------------------------------------------------------------------------------------

def _blender():
    try:
        return rg.blender_path(None)
    except rg.Problem:
        return None


needs_blender = pytest.mark.skipif(_blender() is None or rg.unreal_running(),
                                   reason="Blender is not installed (VUCKFIELD_BLENDER), or an Unreal editor has the GPU")
Z_UP_TO_Y_UP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)


def _coloured(mesh, rgba, name, **maps):
    mesh.visual = trimesh.visual.TextureVisuals(
        uv=np.zeros((len(mesh.vertices), 2)) if maps else None,
        material=trimesh.visual.material.PBRMaterial(name=name, baseColorFactor=rgba, metallicFactor=0.0,
                                                    roughnessFactor=0.9, **maps))
    return mesh.apply_transform(Z_UP_TO_Y_UP)


def _scene_region(build: Path, origin):
    """Ground at 50 m AOD; a green plate 20 m north of the region's origin, a red one 10 m east of that, both facing
    south with their centres 2 m over the ground; the ground carries normal and metallic-roughness maps."""
    from PIL import Image
    d = build / "regions" / "t"
    d.mkdir(parents=True)
    ground = trimesh.Trimesh([[-60, -60, 50], [60, -60, 50], [60, 60, 50], [-60, 60, 50]], [[0, 1, 2], [0, 2, 3]])
    img = Image.new("RGB", (8, 8), (128, 128, 255))
    mr = Image.new("RGB", (8, 8), (0, 200, 0))
    _coloured(ground, (100, 100, 100, 255), "M_ground", baseColorTexture=Image.new("RGB", (8, 8), (100, 100, 100)),
              normalTexture=img, metallicRoughnessTexture=mr)
    green = trimesh.creation.box((4, 0.1, 4)).apply_translation((0, 20, 52))
    red = trimesh.creation.box((4, 0.1, 4)).apply_translation((10, 20, 52))
    trimesh.Scene([ground]).export(d / "terrain.glb")
    trimesh.Scene([_coloured(green, (0, 255, 0, 255), "M_green"), _coloured(red, (255, 0, 0, 255), "M_red")]).export(
        d / "buildings.glb")
    vp = {"id": "north", "location_cm": [0.0, 0.0, 5200.0], "rotation_deg": {"pitch": 0.0, "yaw": -90.0, "roll": 0}}
    (d / "manifest.json").write_text(json.dumps({
        "coordinates": {"origin_bng": {"e": origin[0], "n": origin[1]}}, "viewpoints": [vp],
        "files": {"terrain": {"file": "terrain.glb"}, "buildings": {"file": "buildings.glb"}}}))


def _centre(img, channel):
    a = np.asarray(img.convert("RGB")).astype(int)
    o1, o2 = (c for c in range(3) if c != channel)
    mask = (a[..., channel] > a[..., o1] + 60) & (a[..., channel] > a[..., o2] + 60)
    ys, xs = np.nonzero(mask)
    assert len(xs) > 20, f"no {'rgb'[channel]} plate in the render"
    return xs.mean(), ys.mean()


@needs_blender
def test_blender_puts_east_on_the_right_and_frames_as_unreal(tmp_path):
    """Looking north from 20 m south of a plate, a plate 10 m east of it shows half-way to the right edge (90 degrees
    across: tan 45 = 1), level with the eye: the scene is not mirrored, and the field of view is Unreal's."""
    from PIL import Image
    build = tmp_path / "build"
    _scene_region(build, (547500.0, 120800.0))
    out = tmp_path / "out"
    code = rg.main(["--build", str(build), "--region", "t", "--viewpoint", "north",
                    "--from", "547500,120800,2", "--look", "547500,120820,2", "--name", "from-look",
                    "--size", "160x90", "--samples", "1", "--out", str(out)])
    assert code == 0
    for name in ("north", "from-look"):
        img = Image.open(out / f"{name}.png")
        assert img.size == (160, 90)
        gx, gy = _centre(img, 1)
        rx, ry = _centre(img, 0)
        assert abs(gx - 80) < 2 and abs(gy - 45) < 2, (name, gx, gy)
        assert abs(rx - 120) < 2 and abs(ry - 45) < 2, (name, rx, ry)
    report = json.loads((out / "render.json").read_text())
    shots = {s["id"]: s for s in report["blender"]["shots"]}
    assert shots["from-look"]["bng"] == pytest.approx([547500.0, 120800.0, 52.0], abs=1e-3)  # 2 m over the ground
    assert shots["north"]["experiment_camera"] == "north=0,0,5200,0.0,-90.0"
    maps = report["blender"]["materials"]["M_ground"]
    assert maps["base_colour"] and maps["normal"] and maps["roughness"] and maps["metallic"], maps


@needs_blender
def test_the_same_job_renders_the_same_image(tmp_path):
    from PIL import Image
    build = tmp_path / "build"
    _scene_region(build, (547500.0, 120800.0))
    imgs = []
    for run in ("1", "2"):
        assert rg.main(["--build", str(build), "--region", "t", "--viewpoint", "north", "--size", "160x90",
                        "--samples", "4", "--out", str(tmp_path / run)]) == 0
        imgs.append(np.asarray(Image.open(tmp_path / run / "north.png")).astype(int))
    assert np.abs(imgs[0] - imgs[1]).max() <= 2
