"""Runs vuckfield_ue.build_level end to end against a fake `unreal` module.

This proves the importer's own control flow, report writing and verification wiring. It does NOT
prove the Unreal API calls are right - only running in the editor does that.
"""
import importlib
import json
import shutil
import struct
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
UE_PY = ROOT / "unreal" / "Content" / "Python"
import regions  # noqa: E402 - tests/regions.py

MANIFEST = regions.fixture_manifest("nursery-lane")  # committed fixture: tests need its shape, not a build


class Vec:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z


class FakeHUD:
    """unreal.HUD, as far as the testing tools' overlay uses it (#168): it measures and draws text and rectangles."""

    def __init__(self):
        self.texts, self.rects = [], []

    @classmethod
    def static_class(cls):
        return cls

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: type(self).__name__)

    def get_text_size(self, text, font=None, scale=1.0):
        return 7.0 * len(text), 14.0

    def draw_rect(self, color, x, y, w, h):
        self.rects.append((x, y, w, h))

    def draw_text(self, text, color, x, y, font=None, scale=1.0, scale_position=False):
        self.texts.append((text, x, y))


class FakeComponent:
    """A static mesh component's properties, with Unreal's defaults for the ones the importer sets."""
    ignore = ()  # property names whose writes are lost (an injected bug)

    def __init__(self):
        # use_default_collision: AStaticMeshActor's component uses its mesh's collision profile (StaticMeshActor.cpp)
        self.props = {"affect_distance_field_lighting": True, "cast_shadow": True, "use_default_collision": True}
        self.register()  # a placed mesh's collision as Unreal spawns it: its mesh's, BlockAll

    def register(self):
        """What a register does, a level's load included (UStaticMeshComponent::OnRegister): while
        use_default_collision is set, the mesh's profile (BlockAll: WorldStatic, blocking every channel) comes back
        over whatever was set (#185)."""
        if self.props["use_default_collision"]:
            self.collision, self.object_type, self.responses = "query_and_physics", "world_static", {"*": "block"}

    def set_editor_property(self, name, value):
        if name not in self.ignore:
            self.props[name] = value

    def get_editor_property(self, name):
        return self.props[name]

    def set_collision_enabled(self, value):
        if "collision" not in self.ignore:
            self.collision = value

    def get_collision_enabled(self):
        return self.collision

    def set_collision_object_type(self, channel):
        if "object_type" not in self.ignore:
            self.object_type = channel

    def get_collision_object_type(self):
        return self.object_type

    def set_collision_response_to_all_channels(self, response):
        if "responses" not in self.ignore:
            self.responses = {"*": response}

    def set_collision_response_to_channel(self, channel, response):
        if "responses" not in self.ignore:
            self.responses[channel] = response

    def get_collision_response_to_channel(self, channel):
        return self.responses.get(channel, self.responses["*"])


class FakeName:
    """unreal.Name: no str itself (json.dump refuses it); str() gives its text."""

    def __init__(self, text):
        self.text = str(text)

    def __str__(self):
        return self.text


class FakeActor:
    def __init__(self, label_src, location=None):
        self.src = label_src
        self.folder = ""
        self.loc = location or Vec()
        self.static_mesh_component = FakeComponent()

    def set_actor_label(self, label):
        self.label = label

    def set_folder_path(self, path):
        self.folder = path

    def get_folder_path(self):
        return self.folder

    def get_actor_bounds(self, only_colliding):
        # Faithful import: east -> +X, north -> -Y, metres -> cm.
        b = MANIFEST["files"].get(getattr(self.src, "key", ""), MANIFEST["files"]["terrain"])["bounds_local_m"]
        e, n, z = b["x_east"], b["y_north"], b["z"]
        c = Vec((e[0] + e[1]) * 50 + self.loc.x, -(n[0] + n[1]) * 50 + self.loc.y, (z[0] + z[1]) * 50 + self.loc.z)
        x = Vec((e[1] - e[0]) * 50, (n[1] - n[0]) * 50, (z[1] - z[0]) * 50)
        return c, x


class FakeSettings:
    """A struct of editor properties (a mesh's Nanite settings, its body setup), as Interchange leaves them."""

    def __init__(self, **props):
        self.props = props

    def get_editor_property(self, name):
        return self.props[name]

    def set_editor_property(self, name, value):
        self.props[name] = value


def fake_unreal(saved_dir, fail_import=None):
    u = types.ModuleType("unreal")
    u.Vector, u.Rotator = Vec, lambda *a, **kw: (a, kw)
    u.LinearColor = lambda *a: a
    u.StaticMesh = type("StaticMesh", (), {})
    for cls in ("DirectionalLight", "SkyAtmosphere", "SkyLight", "ExponentialHeightFog", "PlayerStart", "PostProcessVolume",
                "Actor"):
        setattr(u, cls, type(cls, (), {}))
    u.ComponentMobility = types.SimpleNamespace(MOVABLE="movable")
    u.Paths = types.SimpleNamespace(project_dir=lambda: str(ROOT / "unreal") + "/",
                                    project_saved_dir=lambda: str(saved_dir),
                                    convert_relative_path_to_full=lambda p: p)
    u.CollisionTraceFlag = types.SimpleNamespace(CTF_USE_COMPLEX_AS_SIMPLE="complex_as_simple")
    u.traces = []

    def line_trace_single(world, start, end, *a):
        u.traces.append((start, end))
        drop_cm = 170.0  # ground exactly at eye height below a street viewpoint
        return types.SimpleNamespace(to_tuple=lambda: (True, False, drop_cm / (start.z - end.z), drop_cm)
                                     + (None,) * 5 + (types.SimpleNamespace(get_actor_label=lambda: "terrain_0"),))

    u.SystemLibrary = types.SimpleNamespace(get_engine_version=lambda: "5.x-fake", line_trace_single=line_trace_single)
    u.TraceTypeQuery = types.SimpleNamespace(TRACE_TYPE_QUERY1=0)
    u.DrawDebugTrace = types.SimpleNamespace(NONE=0)
    u.MaterialEditingLibrary = types.SimpleNamespace(get_material_used_textures=lambda mi: [] if "landmark" in mi.get_path_name() else [
        types.SimpleNamespace(get_path_name=lambda: "/Game/Vuckfield/Regions/x/T_brick", get_name=lambda: "T_brick")],
        get_material_instance_vector_parameter_value=lambda mi, p: types.SimpleNamespace(r=0.0, g=0.0, b=0.0, a=0.0),
        get_material_instance_texture_parameter_value=lambda mi, p: None)
    u.logs = []
    u.log = lambda m: u.logs.append(("info", m))
    u.log_error = lambda m: u.logs.append(("error", m))
    u.log_warning = lambda m: u.logs.append(("warning", m))

    imported = {}  # import folder -> the mesh imported there
    meshes_at = {}  # object path -> mesh
    u.saved = []  # meshes saved by save_loaded_asset
    u.rebuilds = []  # meshes rebuilt (a PostEditChange), once per call that rebuilds

    class MeshEditor:
        """StaticMeshEditorSubsystem: LOD build settings come out as a copy; only set_lod_build_settings stores them."""
        ignore = ()  # build-setting names whose writes are lost (an injected bug)

        def get_lod_build_settings(self, mesh, lod):
            assert lod == 0
            return FakeSettings(**mesh.build.props)

        def set_lod_build_settings(self, mesh, lod, settings):
            assert lod == 0
            mesh.build = FakeSettings(**{k: v for k, v in settings.props.items() if k not in self.ignore},
                                      **{k: v for k, v in mesh.build.props.items() if k in self.ignore})
            u.rebuilds.append(mesh)

        def set_nanite_settings(self, mesh, settings, apply_changes=True):
            mesh.nanite_settings = settings
            if apply_changes:
                u.rebuilds.append(mesh)

        def has_vertex_colors(self, mesh):
            return mesh.colours

        def get_num_uv_channels(self, mesh, lod):
            assert lod == 0
            return mesh.uv_channels

    u.mesh_editor = MeshEditor()
    u.CollisionEnabled = types.SimpleNamespace(NO_COLLISION="none", QUERY_ONLY="query",
                                               QUERY_AND_PHYSICS="query_and_physics")
    u.CollisionChannel = types.SimpleNamespace(ECC_WORLD_STATIC="world_static", ECC_VISIBILITY="visibility",
                                               ECC_PAWN="pawn")
    u.CollisionResponseType = types.SimpleNamespace(ECR_IGNORE="ignore", ECR_BLOCK="block", ECR_OVERLAP="overlap")

    class Task:
        objects = ()

        def set_editor_property(self, k, v):
            setattr(self, k, v)

        def get_objects(self):
            return list(self.objects)

    def import_asset_tasks(tasks):
        for t in tasks:
            key = t.destination_path.rsplit("/", 2)[-2]  # <content>/<key>/<content hash>
            if fail_import and fail_import in t.filename:
                raise RuntimeError("Interchange exploded")
            mesh = u.StaticMesh()
            mesh.key = key
            path = f"{t.destination_path}/StaticMeshes/{key}.{key}"
            mesh.get_path_name = lambda path=path: path
            mesh.body_setup = FakeSettings(collision_trace_flag="default")
            mi = types.SimpleNamespace(get_path_name=lambda key=key: f"/Game/Vuckfield/Regions/x/{key}/MI_0",
                                       get_name=lambda: "MI_0")
            mesh.static_materials = [types.SimpleNamespace(get_editor_property=lambda n, mi=mi: mi)]
            mesh.get_editor_property = lambda name, mesh=mesh: getattr(mesh, name)

            def set_prop(name, value, mesh=mesh):
                setattr(mesh, name, value)
                if name == "nanite_settings":  # set_editor_property notifies: PostEditChange rebuilds
                    u.rebuilds.append(mesh)

            mesh.set_editor_property = set_prop
            mesh.nanite_settings = FakeSettings(enabled=True)  # as UE 5.8 imports
            # as Interchange imports: float16 UVs, a distance field at the project's scale; vertex colours if any
            # as Interchange imports a glb: its own UV sets (the terrain's grass in TEXCOORD_1, D159.1), counted from
            # the mesh description; the lightmap UVs built into the first open channel, made only in the build's copy,
            # so not counted; the lightmap index one less, as the editor read the terrain: [2, 2, 1] (pcg-159b2)
            sets = 2 if MANIFEST["files"].get(key, {}).get("grass") else 1
            mesh.build = FakeSettings(use_full_precision_u_vs=False, distance_field_resolution_scale=1.0,
                                      dst_lightmap_index=sets)
            mesh.colours = True
            mesh.uv_channels, mesh.light_map_coordinate_index = sets, sets - 1
            mesh.get_name = lambda key=key: key  # a one-mesh glb is imported under its file's name
            mesh.get_num_triangles = lambda lod, key=key: MANIFEST["files"].get(key, {}).get("triangles", 0)
            imported[t.destination_path] = meshes_at[path] = mesh
            t.objects = (mesh, object())  # plus a non-mesh (material) the importer must ignore

    u.AssetImportTask = Task
    u.AssetToolsHelpers = types.SimpleNamespace(
        get_asset_tools=lambda: types.SimpleNamespace(import_asset_tasks=import_asset_tasks))
    u.EditorAssetLibrary = types.SimpleNamespace(
        does_asset_exist=lambda p: p in meshes_at,
        does_directory_exist=lambda p: p in imported,
        delete_asset=lambda p: True,
        delete_directory=lambda p: True,
        list_assets=lambda d, recursive=True, include_folder=False: [d] if d in imported else [],
        # import destinations are <content>/<key>/<hash>: the key is the parent folder
        load_asset=lambda p: meshes_at[p] if p in meshes_at else imported[p],
        save_loaded_asset=lambda a: u.saved.append(a) or True,
    )

    def spawn_obj(obj, loc, rot):
        return FakeActor(obj, loc)  # honours the location, so region offsets in the world are tested

    u.spawned = []

    def spawn_cls(cls, loc, rot):
        a = FakeActor(None)
        a.cls, a.props = cls, {}
        a.light_component = mock.MagicMock()
        # what was set reads back, tags as the engine gives them (Names, no str: the report's JSON needs their text);
        # anything else as a struct to set (the volume's settings)
        a.get_editor_property = lambda name: ([FakeName(t) for t in a.props[name]] if name == "tags" else a.props[name]) \
            if name in a.props else mock.MagicMock()
        a.set_editor_property = a.props.__setitem__
        u.spawned.append(a)
        return a

    actors = types.SimpleNamespace(spawn_actor_from_object=spawn_obj, spawn_actor_from_class=spawn_cls,
                                   get_all_level_actors=lambda: [], destroy_actor=lambda a: None)
    les = types.SimpleNamespace(new_level=lambda p: True, load_level=lambda p: True,
                                save_current_level=lambda: True)
    subsystems = {"LevelEditorSubsystem": les, "EditorActorSubsystem": actors,
                  "UnrealEditorSubsystem": mock.MagicMock(),  # get_editor_world() -> a MagicMock world
                  "StaticMeshEditorSubsystem": u.mesh_editor}
    for n in subsystems:
        setattr(u, n, n)
    u.get_editor_subsystem = lambda n: subsystems[n]

    class SlowTask:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def make_dialog(self, *a):
            pass

        def enter_progress_frame(self, *a):
            pass

    u.ScopedSlowTask = SlowTask
    # Python-generated classes (vuckfield_ue.devtools' HUD, #168): here the decorators leave a plain class
    u.uclass = lambda *a, **kw: (lambda cls: cls)
    u.ufunction = lambda *a, **kw: (lambda f: f)
    u.HUD = FakeHUD
    return u


def skip_unless_the_build_is_the_fixtures():
    """The repo's nursery-lane glbs stand behind the committed fixture (MANIFEST) only when they were built from
    the inputs as they are now: after a rebase that refreshed the fixture, a stale build holds other files (8 crown
    glbs named, 5 built: four tests failed, 2026-12-14), and a test that expects FAIL would pass for that reason.
    Such a build, or none (a mutate.py copy), skips the test, saying why, as the real-data tests skip (regions.py)."""
    from vuckfield import inputs
    why = inputs.stale("nursery-lane")
    if why:
        pytest.skip(f"nursery-lane's build is not the fixture's ({', '.join(why)}): python -m vuckfield build changed")


def cars_placed(manifest, gap_cm=0.0):
    """What parked.place reports for every car of the manifest drawn whole on its ground (#157)."""
    n = (manifest.get("cars") or {}).get("count", 0)
    parts = {"paint": 2 * n, "glass": n, "tyre": 4 * n}
    return {"expected": n, "placed": dict(parts), "want": dict(parts), "ground_gaps_cm": [gap_cm] * n,
            "stance": "ground"}


def run(tmp_path, unreal_module=None, build_dir=None, setup=None, **kw):
    """build_dir: a build/regions stand-in holding nursery-lane's glbs (default: the repo's build/, skipped unless it
    was built from the inputs as they are). setup(ue): a last change to the freshly imported vuckfield_ue before it
    builds."""
    if build_dir is None:
        skip_unless_the_build_is_the_fixtures()
    u = unreal_module or fake_unreal(tmp_path, **kw)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            ue = importlib.import_module("vuckfield_ue")
            # player.py needs the real editor (Blueprint graph APIs); it is verified by the UE runs.
            ue.player.ensure_player = lambda: {"rebuilt": False, "recipe": "fake", "errors": []}
            ue._load_manifest = lambda region_id: MANIFEST  # the fixture, not build/ (local, D17)
            if build_dir:
                ue._regions_build_dir = lambda: str(build_dir)
            else:  # the repo's glbs name their own materials, never the fake's MI_0: their maps are not this test's
                ue._glb_maps = lambda path: {}
            n = MANIFEST.get("trees", {}).get("count", 0)  # instancing needs the real editor (verified in UE)
            ue._place_trees = lambda trees, *a: {"expected": n, "trunk": n, "crown_0": n}
            ue.parked.place = lambda cars, *a: cars_placed(MANIFEST)
            if setup:
                setup(ue)
            verdict = ue.build_level("nursery-lane")
        finally:
            sys.path.remove(str(UE_PY))
    report = json.loads((tmp_path / "Vuckfield" / "report_nursery-lane.json").read_text())
    return verdict, report, u.logs


def test_a_build_from_other_inputs_skips_the_tests_that_read_it(tmp_path, monkeypatch):
    """The guard: the repo's nursery-lane built from other inputs, or not built, skips each run() that reads it, with
    the reason and the command; a run on a build_dir of the test's own reads that and is never skipped."""
    from vuckfield import inputs
    for why in (["code", "data"], ["not built"]):
        monkeypatch.setattr(inputs, "stale", lambda region, why=why: why if region == "nursery-lane" else [])
        with pytest.raises(pytest.skip.Exception) as skipped:
            run(tmp_path)
        assert skipped.value.msg == (f"nursery-lane's build is not the fixture's ({', '.join(why)}): "
                                     "python -m vuckfield build changed")
    try:  # a skip here would skip this test, not fail it
        verdict, _, _ = run(tmp_path, build_dir=tmp_path / "nothing-built")  # its own glbs (none): read, so it fails
        monkeypatch.setattr(inputs, "stale", lambda region: [])
        skip_unless_the_build_is_the_fixtures()  # built from the inputs as they are: the tests run
    except pytest.skip.Exception as e:
        pytest.fail(f"skipped: {e.msg}")
    assert verdict == "FAIL"


def test_successful_build_passes_and_writes_report(tmp_path):
    verdict, report, logs = run(tmp_path)
    assert verdict == "PASS", report
    assert all(s["ok"] for s in report["steps"])
    assert report["fit"]["east_is"] == "+X" and report["fit"]["north_is"] == "-Y"
    assert any("VUCKFIELD BUILD nursery-lane: PASS" in m for _, m in logs)
    prepared = {s["step"] for s in report["steps"] if s["step"].endswith(" full detail and collision")}
    assert prepared == {f"{k} full detail and collision" for k in MANIFEST["files"]}  # every mesh, not just terrain
    assert any(c["name"].startswith("full detail") and c["ok"] for c in report["checks"])
    names = [c["name"] for c in report["checks"]]
    assert any(n.startswith("materials imported") for n in names)
    assert any(n.startswith("walkable ground") for n in names)
    street = [v for v in MANIFEST["viewpoints"] if v["street_level"]]
    assert len(report["ground"]) == len(street) >= 1


def test_wide_meshes_are_taken_out_of_distance_field_lighting(tmp_path):
    """#29: region-wide meshes get ~5 m distance-field voxels; lit through them, walls by tree shadows went black."""
    verdict, report, _ = run(tmp_path)
    assert verdict == "PASS"
    wide = [k for k, f in MANIFEST["files"].items()
            if max(f["bounds_local_m"]["x_east"][1] - f["bounds_local_m"]["x_east"][0],
                   f["bounds_local_m"]["y_north"][1] - f["bounds_local_m"]["y_north"][0]) > 100]
    assert {"terrain", "roads", "buildings"} <= set(wide)
    assert report["distance_fields"] == {k: 0 for k in wide}
    assert any(c["name"].startswith("wide meshes out of distance-field lighting") and c["ok"] for c in report["checks"])


def test_a_distance_field_setting_that_does_not_stick_fails_the_build(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeComponent, "ignore", ("affect_distance_field_lighting",))
    verdict, report, _ = run(tmp_path)
    assert verdict == "FAIL"
    assert any(c["name"].startswith("wide meshes out of distance-field lighting") and not c["ok"]
               for c in report["checks"])


def test_lost_texture_fails_the_build(tmp_path):
    u = fake_unreal(tmp_path)
    u.MaterialEditingLibrary.get_material_used_textures = lambda mi: []
    verdict, report, _ = run(tmp_path, unreal_module=u)
    assert verdict == "FAIL"
    assert any(c["name"].startswith("materials imported") and not c["ok"] for c in report["checks"])


FLOW = {"attribute": "COLOR_0", "speed_scale_mps": 1.0}  # town's manifest entry (D156.2)


def _with_water(monkeypatch, flow=FLOW):
    """The fixture plus a water file (the roads' glb and bounds stand in), flowing when flow is given."""
    entry = dict(MANIFEST["files"]["roads"])  # collision as the roads' (the fake has no CollisionEnabled)
    if flow:
        entry["flow"] = flow
    monkeypatch.setitem(MANIFEST["files"], "water", entry)


@pytest.mark.parametrize("result, ok", [({"slots": 2, "on_water": 2}, True), ({"slots": 2, "on_water": 1}, False),
                                        ({"slots": 0, "on_water": 0}, False)])
def test_flowing_water_is_drawn_with_m_water_and_checked(tmp_path, monkeypatch, result, ok):
    _with_water(monkeypatch)
    calls = []

    def setup(ue):
        ue.water.use_water = lambda meshes, flow: calls.append(([m.key for m in meshes], flow)) or result

    verdict, report, _ = run(tmp_path, setup=setup)
    assert calls == [(["water"], FLOW)]  # the water file's meshes, with its manifest flow; no other file
    assert report["water"] == {"water": result}
    (check,) = [c for c in report["checks"] if c["name"].startswith("flowing water drawn with M_Water")]
    assert check["ok"] is ok and (verdict == "PASS") is ok


@pytest.mark.parametrize("gap_cm, ok", [(0.0, True), (-6.0, True), (150.0, False)])
def test_parked_cars_are_drawn_after_the_ground_and_checked(tmp_path, gap_cm, ok):
    """#157: a region whose manifest gives cars draws them (parked.place, at the region's offset, through the
    importer's own spawn, instancing and ground trace), and the verifier judges what it reports: a car 1.5 m over its
    ground fails. On the world level (run_world: no build/ needed, so mutate.py's copy runs it too)."""
    assert MANIFEST["cars"]["count"] > 0  # the fixture has cars (nursery-lane, the first slice)
    calls, labels = [], []

    def setup(ue):
        spawn = ue._spawn

        def spawned(actors, obj, label, *a, **kw):
            labels.append(label)
            return spawn(actors, obj, label, *a, **kw)

        def place(cars, src, actors, offset, prefix, spawn, instanced, ground):
            calls.append((cars["count"], tuple(offset), prefix, spawn is ue._spawn, instanced is ue._instanced,
                          ground is ue._ground_z, list(labels)))
            return cars_placed(MANIFEST, gap_cm)
        ue._spawn = spawned
        ue.parked.place = place

    verdict, report, _ = run_world(tmp_path, [[155000.0, -40000.0, 0.0]], setup=setup)
    ((count, offset, prefix, *helpers, before),) = calls
    assert (count, offset, prefix, helpers) == (MANIFEST["cars"]["count"], (155000.0, -40000.0, 0.0), "r0/",
                                                [True, True, True])
    drawn = {label.split("/", 1)[1].rsplit("_", 1)[0] for label in before if label.startswith("r0/")}
    assert set(MANIFEST["files"]) <= drawn  # the ground (and all else) placed first: the trace meets what is drawn
    region = report["regions"]["r0"]
    (check,) = [c for c in region["checks"] if c["name"].startswith("every parked car")]
    assert check["ok"] is ok and (verdict == "PASS") is ok and (region["verdict"] == "PASS") is ok
    assert region["cars"]["ground_gaps_cm"] == [gap_cm] * MANIFEST["cars"]["count"]


def test_cars_the_importer_could_not_place_fail_the_region(tmp_path):
    def setup(ue):
        def place(*a):
            raise RuntimeError("no cube")
        ue.parked.place = place

    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]], setup=setup)
    assert verdict == "FAIL" and report["regions"]["r0"]["verdict"] == "FAIL"
    assert [s["step"] for s in report["steps"] if not s["ok"]] == ["r0/cars"]
    (check,) = [c for c in report["regions"]["r0"]["checks"] if c["name"].startswith("every parked car")]
    assert not check["ok"] and "not reported" in check["detail"]


def _hit(blocking, distance_cm=0.0):
    return types.SimpleNamespace(to_tuple=lambda: (blocking, False, 0.5, distance_cm) + (None,) * 14)


@pytest.mark.parametrize("hit, want", [(_hit(True, 170.0), 5000.0 - 170.0), (_hit(True, 0.0), 5000.0),
                                       (_hit(False, 0.0), None), (None, None)])
def test_the_ground_trace_reads_the_hit_height_off_the_line(tmp_path, hit, want):
    """_ground_z: the first blocking hit's z is the line's start less the hit's distance (HitResult.to_tuple: blocking
    first, distance fourth); a line that meets nothing blocking, or no result, is None. The line it traces is the one
    asked for."""
    u = fake_unreal(tmp_path)
    lines = []
    u.SystemLibrary.line_trace_single = lambda world, start, end, *a: lines.append((start, end)) or hit
    ue = _import_ue(u)
    assert ue._ground_z(10.0, 20.0, 5000.0, 4000.0) == want
    ((start, end),) = lines
    assert (start.x, start.y, start.z, end.x, end.y, end.z) == (10.0, 20.0, 5000.0, 10.0, 20.0, 4000.0)


def test_water_without_a_flow_is_left_on_its_glb_material(tmp_path, monkeypatch):
    _with_water(monkeypatch, flow=None)
    calls = []
    verdict, report, _ = run(tmp_path, setup=lambda ue: setattr(ue.water, "use_water", lambda *a: calls.append(a)))
    assert verdict == "PASS" and calls == [] and report["water"] == {}
    (check,) = [c for c in report["checks"] if c["name"].startswith("flowing water drawn with M_Water")]
    assert check["ok"] and check["detail"] == "0 files"


def test_a_flowing_file_the_importer_did_not_report_fails(tmp_path, monkeypatch):
    _with_water(monkeypatch)
    verdict, report, _ = run(tmp_path, setup=lambda ue: setattr(ue.water, "use_water", lambda *a: None))
    assert verdict == "FAIL"
    (check,) = [c for c in report["checks"] if c["name"].startswith("flowing water drawn with M_Water")]
    assert not check["ok"] and "water" in check["detail"]


class _MI:
    def __init__(self, path, parent=None):
        self.path, self.parent, self.scalars = path, parent, {}

    def get_path_name(self):
        return self.path

    def get_editor_property(self, name):
        return {"parent": self.parent}[name]


def _water_unreal(tmp_path):
    u = fake_unreal(tmp_path)
    u.MaterialInstanceConstant = _MI
    u.updated = []

    def parent(mi, master):
        mi.parent = master

    u.MaterialEditingLibrary.set_material_instance_parent = parent
    u.MaterialEditingLibrary.set_material_instance_scalar_parameter_value = lambda mi, p, v: mi.scalars.update({p: v})
    u.MaterialEditingLibrary.update_material_instance = lambda mi: u.updated.append(mi)
    u.MaterialEditingLibrary.get_material_instance_scalar_parameter_value = lambda mi, p: mi.scalars.get(p, 1.0)
    return u


def _water_module(u):
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            return importlib.import_module("vuckfield_ue.water")
        finally:
            sys.path.remove(str(UE_PY))


def _slots(*mis):
    mesh = types.SimpleNamespace(static_materials=[types.SimpleNamespace(get_editor_property=lambda n, mi=mi: mi)
                                                   for mi in mis])
    mesh.get_editor_property = lambda name, mesh=mesh: getattr(mesh, name)
    return mesh


def test_use_water_reparents_each_imported_instance_onto_m_water_once(tmp_path):
    u = _water_unreal(tmp_path)
    w = _water_module(u)
    master = types.SimpleNamespace(get_path_name=lambda: w.PATH + ".M_Water")
    shared, own = _MI("/Game/Vuckfield/Regions/x/water/h/M_water"), _MI("/Game/Vuckfield/Regions/x/water/h/M_pond")
    gltf = types.SimpleNamespace(get_path_name=lambda: "/InterchangeAssets/gltf/M_Default")
    plain = types.SimpleNamespace(get_path_name=lambda: "/Engine/EngineMaterials/WorldGridMaterial")
    shared.parent = own.parent = gltf
    with mock.patch.dict(sys.modules, {"unreal": u}):
        got = w.use_water([_slots(shared, own), _slots(shared, plain)], dict(FLOW, speed_scale_mps=1.5), master=master)
    assert got == {"slots": 4, "on_water": 3}  # the plain material is no instance: left alone, counted off it
    assert shared.parent is master and own.parent is master
    assert shared.scalars == own.scalars == {w.SPEED_SCALE: 1.5, w.TILE: w.DEFAULTS[w.TILE]}  # no tile: TileM's own
    assert u.updated == [shared, own] and u.saved == [shared, own]  # each instance once, however many slots
    with pytest.raises(RuntimeError, match="COLOR_0"):
        w.use_water([_slots(own)], {"attribute": "TEXCOORD_1"}, master=master)
    stuck = _MI("/Game/Vuckfield/Regions/x/water/h/M_stuck", parent=gltf)
    u.MaterialEditingLibrary.set_material_instance_parent = lambda mi, m: None  # a re-parent that did not take
    with mock.patch.dict(sys.modules, {"unreal": u}):
        assert w.use_water([_slots(stuck)], FLOW, master=master) == {"slots": 1, "on_water": 0}


def test_use_water_leaves_an_instance_already_on_m_water_at_its_scale(tmp_path):
    """A reused import (D47) or the world level after the region levels: no second switch, recache or save."""
    u = _water_unreal(tmp_path)
    w = _water_module(u)
    master = types.SimpleNamespace(get_path_name=lambda: w.PATH + ".M_Water")
    done, rescaled = _MI("/Game/V/water/h/M_water", parent=master), _MI("/Game/V/water/h/M_pond", parent=master)
    retiled = _MI("/Game/V/water/h/M_lake", parent=master)
    done.scalars.update({w.SPEED_SCALE: 1.5, w.TILE: 2.5})
    rescaled.scalars.update({w.SPEED_SCALE: 1.0, w.TILE: 2.5})
    retiled.scalars.update({w.SPEED_SCALE: 1.5, w.TILE: 4.0})
    with mock.patch.dict(sys.modules, {"unreal": u}):
        got = w.use_water([_slots(done, rescaled, done, retiled)], dict(FLOW, speed_scale_mps=1.5, normal_tile_m=2.5),
                          master=master)
    assert got == {"slots": 4, "on_water": 4}
    assert u.updated == [rescaled, retiled] and u.saved == [rescaled, retiled]
    assert rescaled.scalars == retiled.scalars == {w.SPEED_SCALE: 1.5, w.TILE: 2.5}
    # Unreal holds each scalar as float32: an instance set to 3.3 m reads back 3.2999999523..., and is still done
    f32 = lambda x: struct.unpack("<f", struct.pack("<f", x))[0]  # noqa: E731
    held = _MI("/Game/V/water/h/M_mere", parent=master)
    held.scalars.update({w.SPEED_SCALE: f32(1.3), w.TILE: f32(3.3)})
    assert f32(3.3) != 3.3
    u.updated.clear()
    u.saved.clear()
    with mock.patch.dict(sys.modules, {"unreal": u}):
        got = w.use_water([_slots(held)], dict(FLOW, speed_scale_mps=1.3, normal_tile_m=3.3), master=master)
    assert got == {"slots": 1, "on_water": 1} and u.updated == [] and u.saved == []


def test_use_water_repeats_the_normal_map_over_the_manifests_tile(tmp_path):
    """textures' T_water_N (D156.4) covers files.water.flow.normal_tile_m metres a repeat: M_Water's TileM is that."""
    u = _water_unreal(tmp_path)
    w = _water_module(u)
    master = types.SimpleNamespace(get_path_name=lambda: w.PATH + ".M_Water")
    mi = _MI("/Game/V/water/h/M_water")
    with mock.patch.dict(sys.modules, {"unreal": u}):
        w.use_water([_slots(mi)], dict(FLOW, normal_tile_m=3.0), master=master)
        assert mi.parent is master and mi.scalars == {w.SPEED_SCALE: 1.0, w.TILE: 3.0}
        for bad in (0, -4.0):
            with pytest.raises(RuntimeError, match="normal_tile_m"):
                w.use_water([_slots(_MI("/Game/V/water/h/M_x"))], dict(FLOW, normal_tile_m=bad), master=master)


def test_use_water_builds_m_water_once_a_session(tmp_path):
    u = _water_unreal(tmp_path)
    w = _water_module(u)
    built = []
    master = types.SimpleNamespace(get_path_name=lambda: w.PATH + ".M_Water")
    w.build = lambda: built.append(1) or (master, {})
    a, b = _MI("/Game/V/r1/water/M_water"), _MI("/Game/V/r2/water/M_water")
    with mock.patch.dict(sys.modules, {"unreal": u}):
        assert w.use_water([_slots(a)], FLOW) == w.use_water([_slots(b)], FLOW) == {"slots": 1, "on_water": 1}
    assert built == [1] and a.parent is master and b.parent is master


def _glb(path, doc):
    body = json.dumps(doc).encode()
    body += b" " * (-len(body) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(body)) + struct.pack("<II", len(body), 0x4E4F534A) + body)
    return str(path)


def _texture(name):
    return types.SimpleNamespace(get_path_name=lambda: f"/Game/Vuckfield/Regions/x/{name}", get_name=lambda: name)


def test_the_glb_says_which_pbr_maps_each_material_must_use_and_how_it_tiles(tmp_path):
    """Textures lane (D70): each wall material carries T_x, T_x_N and T_x_ORM (one image in both the
    occlusion and metallic-roughness slots), and the two-storey facades mirror v (wrapT MIRRORED_REPEAT)."""
    path = _glb(tmp_path / "buildings.glb", {
        "asset": {"version": "2.0"},
        "materials": [{"name": "M_brick", "normalTexture": {"index": 1}, "occlusionTexture": {"index": 4},
                       "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                                "metallicRoughnessTexture": {"index": 4}}},
                      {"name": "M_render", "pbrMetallicRoughness": {"baseColorTexture": {"index": 2}}},
                      {"name": "M_tile", "normalTexture": {"index": 3}},
                      {"normalTexture": {"index": 1}}],  # unnamed: no Unreal material can be matched to it
        "textures": [{"source": 0, "sampler": 1}, {"source": 1, "sampler": 1},
                     {"source": 2, "sampler": 0, "name": "T_render"},  # Interchange names the asset after this
                     {"source": 3}, {"source": 4, "sampler": 1}],
        "samplers": [{"wrapS": 10497, "wrapT": 10497}, {"wrapS": 10497, "wrapT": 33648}],
        "images": [{"name": "T_brick"}, {"name": "T_brick_N"}, {"name": "render"}, {}, {"name": "T_brick_ORM"}]})
    u = fake_unreal(tmp_path)
    used = {"M_brick": ["T_brick", "T_brick_N"], "M_render": ["T_render"], "M_tile": ["T_tile"]}
    params = {("M_brick", "NormalTexture"): "T_brick_N"}  # (material, texture parameter) -> the texture it holds
    tiling = {}  # (material, parameter) -> (u, v) as Interchange set it; default (0, 0), as M_Default's
    u.MaterialEditingLibrary.get_material_used_textures = lambda mi: [_texture(n) for n in used[mi.get_name()]]
    u.MaterialEditingLibrary.get_material_instance_texture_parameter_value = lambda mi, p: (
        _texture(params[(mi.get_name(), p)]) if (mi.get_name(), p) in params else None)
    u.MaterialEditingLibrary.get_material_instance_vector_parameter_value = lambda mi, p: types.SimpleNamespace(
        r=float(tiling.get((mi.get_name(), p), (0, 0))[0]), g=float(tiling.get((mi.get_name(), p), (0, 0))[1]),
        b=0.0, a=0.0)
    mesh = types.SimpleNamespace(get_editor_property=lambda name: [
        types.SimpleNamespace(get_editor_property=lambda n, mi=_texture(m): mi) for m in used])
    ue = _import_ue(u)
    maps = ue._glb_maps(path)
    assert maps == {"M_brick": {"BaseColorTexture": ("T_brick", (0, 2)), "NormalTexture": ("T_brick_N", (0, 2)),
                                "MetallicRoughnessTexture": ("T_brick_ORM", (0, 2)),
                                "OcclusionTexture": ("T_brick_ORM", (0, 2))},
                    "M_render": {"BaseColorTexture": ("T_render", (0, 0))},
                    "M_tile": {"NormalTexture": ("", (0, 0))},  # an unnamed image can never be confirmed
                    "#3": {"NormalTexture": ("T_brick_N", (0, 2))}}
    assert ue._glb_maps(str(tmp_path / "missing.glb")) == {}
    got = ue._measure_materials([mesh], maps)
    # unmapped: M_brick's ORM, M_tile's unnamed image, the unnamed material; untiled: M_brick (not mirrored),
    # the unnamed material (nothing to mirror)
    assert (got["slots"], got["textured"], got["mismatched"], got["unmapped"], got["untiled"]) == (3, 3, 0, 3, 2)
    assert any("M_brick does not use T_brick_ORM" in p for p in got["problems"]), got["problems"]
    used["M_brick"].append("T_brick_ORM")
    params[("M_brick", "MetallicRoughnessTexture")] = "T_brick_ORM"
    # sampled through the metallic-roughness slot only: the occlusion slot dropped it
    assert ue._measure_materials([mesh], {"M_brick": maps["M_brick"]})["unmapped"] == 1
    params[("M_brick", "OcclusionTexture")] = "T_brick_ORM"
    for p in ("BaseColorTexture", "NormalTexture", "MetallicRoughnessTexture", "OcclusionTexture"):
        tiling[("M_brick", f"{p}_TilingMethod")] = (0, 2)  # the parameter UE 5.8's M_Default has
    assert (ue._measure_materials([mesh], maps)["unmapped"], ue._measure_materials([mesh], maps)["untiled"]) == (2, 1)
    tiling[("M_brick", "NormalTexture_TilingMethod")] = (0, 0)  # one map left repeating: a seam every two storeys
    assert ue._measure_materials([mesh], {"M_brick": maps["M_brick"]})["untiled"] == 1
    tiling[("M_brick", "NormalTexture_TilingMethod")] = (0, 2)
    assert ue._measure_materials([mesh], {"M_brick": maps["M_brick"]}) | {"problems": []} == {
        "slots": 3, "textured": 3, "default": 0, "mismatched": 0, "unmapped": 0, "untiled": 0, "problems": []}
    # a material Interchange renamed (it truncates long names) is not followed, so it is not vouched for
    assert ue._measure_materials([mesh], {"M_brick_and_more": maps["M_brick"]})["unmapped"] == 1
    assert ue._measure_materials([mesh])["unmapped"] == 0  # no maps in the glb: nothing to miss


def test_a_material_with_only_a_normal_map_is_not_asked_for_a_base_colour(tmp_path):
    """Textures' T_water_N (#156, D156.4): water.glb's M_water has a normal map and no base colour. It counts as
    textured and is held to its normal map ("unmapped"), never asked for a T_water it does not have ("mismatched").
    A material whose glb gives it a base colour map, or that the glb does not name, must still show its T_x."""
    path = _glb(tmp_path / "water.glb", {
        "asset": {"version": "2.0"},
        "materials": [{"name": "M_water", "normalTexture": {"index": 0}},
                      {"name": "M_render", "pbrMetallicRoughness": {"baseColorTexture": {"index": 1}}}],
        "textures": [{"source": 0}, {"source": 1}],
        "images": [{"name": "T_water_N"}, {"name": "T_render"}]})
    u = fake_unreal(tmp_path)
    used = {"M_water": ["T_water_N"], "M_render": ["T_render_N"], "M_pond": ["T_water_N"]}
    params = {("M_water", "NormalTexture"): "T_water_N"}
    u.MaterialEditingLibrary.get_material_used_textures = lambda mi: [_texture(n) for n in used[mi.get_name()]]
    u.MaterialEditingLibrary.get_material_instance_texture_parameter_value = lambda mi, p: (
        _texture(params[(mi.get_name(), p)]) if (mi.get_name(), p) in params else None)
    u.MaterialEditingLibrary.get_material_instance_vector_parameter_value = lambda mi, p: types.SimpleNamespace(
        r=0.0, g=0.0, b=0.0, a=0.0)

    def mesh(*names):
        return types.SimpleNamespace(get_editor_property=lambda name: [
            types.SimpleNamespace(get_editor_property=lambda n, mi=_texture(m): mi) for m in names])

    ue = _import_ue(u)
    maps = ue._glb_maps(path)
    assert maps == {"M_water": {"NormalTexture": ("T_water_N", (0, 0))},
                    "M_render": {"BaseColorTexture": ("T_render", (0, 0))}}
    water = {"M_water": maps["M_water"]}
    got = ue._measure_materials([mesh("M_water")], water)
    assert (got["slots"], got["textured"], got["default"], got["mismatched"], got["unmapped"], got["untiled"]) == (
        1, 1, 0, 0, 0, 0), got["problems"]
    used["M_water"] = ["T_other_N"]  # a material that does not sample its normal map: unmapped, still not mismatched
    got = ue._measure_materials([mesh("M_water")], water)
    assert (got["mismatched"], got["unmapped"]) == (0, 1) and "M_water does not use T_water_N" in got["problems"][0]
    # a base colour map in the glb: M_render must show T_render, not only some texture of ours
    assert ue._measure_materials([mesh("M_render")], {"M_render": maps["M_render"]})["mismatched"] == 1
    # a facade (textures' T_x, T_x_N): a base colour and a normal map, showing another material's colour
    used["M_brick"] = ["T_render", "T_brick_N"]
    params[("M_brick", "NormalTexture")] = "T_brick_N"
    brick = {"M_brick": {"BaseColorTexture": ("T_brick", (0, 0)), "NormalTexture": ("T_brick_N", (0, 0))}}
    got = ue._measure_materials([mesh("M_brick")], brick)
    assert (got["mismatched"], got["unmapped"]) == (1, 0)
    # a material the glb does not name is not vouched for: it is still asked for T_pond
    assert ue._measure_materials([mesh("M_pond")], water)["mismatched"] == 1


@pytest.mark.skipif(not list((ROOT / "build" / "regions").glob("*/*.glb")), reason="needs build/ (local, D17)")
def test_the_pipelines_glbs_name_every_map_the_material_check_follows(tmp_path):
    """The contract between the pipeline's glbs (glb.py; the textures lane's maps) and the check: every textured
    material and every map named, and M_x's base colour T_x. Otherwise the check fails a good import."""
    ue = _import_ue(fake_unreal(tmp_path))
    files = sorted(f for f in (ROOT / "build" / "regions").glob("*/*.glb") if regions.built(f.parent.name))
    if not files:
        pytest.skip("no region built from the present inputs (python -m vuckfield build changed)")
    for f in files:
        for name, maps in ue._glb_maps(str(f)).items():
            assert not name.startswith("#"), (f.name, name)
            assert all(image for image, _ in maps.values()), (f.name, name, maps)
            if "BaseColorTexture" in maps and name.startswith("M_"):
                assert maps["BaseColorTexture"][0] == "T_" + name[2:], (f.name, name, maps)


def _import_ue(u):
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            return importlib.import_module("vuckfield_ue")
        finally:
            sys.path.remove(str(UE_PY))


@pytest.mark.parametrize("normal_map", [False, True])
def test_the_build_reads_each_glb_for_the_maps_its_materials_must_use(tmp_path, normal_map):
    """The call site: each file's glb, from the region's build folder, says which maps to look for (the fake
    imports every file with material MI_0 showing T_brick only). Needs no build/: the glbs are made here."""
    build = tmp_path / "build"
    for key, info in MANIFEST["files"].items():
        doc = {"asset": {"version": "2.0"}, "materials": [{"name": "MI_0"}]}
        if normal_map and key == "buildings":
            doc["materials"][0]["normalTexture"] = {"index": 0}
            doc.update(textures=[{"source": 0}], images=[{"name": "T_brick_N"}])
        (build / "nursery-lane" / info["file"]).parent.mkdir(parents=True, exist_ok=True)
        _glb(build / "nursery-lane" / info["file"], doc)
    for info in MANIFEST.get("trees", {}).get("prototypes", {}).values():  # read only to name their import folders
        _glb(build / "nursery-lane" / info["file"], {"asset": {"version": "2.0"}})
    verdict, report, _ = run(tmp_path, build_dir=build)
    assert report["materials"]["buildings"]["unmapped"] == int(normal_map)
    assert verdict == ("FAIL" if normal_map else "PASS"), report
    assert any(c["name"].startswith("materials imported") and c["ok"] is not normal_map for c in report["checks"])


def test_save_failure_is_reported(tmp_path):
    u = fake_unreal(tmp_path)
    u.get_editor_subsystem("LevelEditorSubsystem").save_current_level = lambda: False
    verdict, report, _ = run(tmp_path, unreal_module=u)
    assert verdict == "FAIL"
    assert any(s["step"] == "save level" and not s["ok"] for s in report["steps"])


def test_failed_import_still_writes_report_with_error(tmp_path):
    verdict, report, logs = run(tmp_path, fail_import="roads.glb")
    assert verdict == "FAIL"
    failed = [s for s in report["steps"] if not s["ok"]]
    assert failed and "Interchange exploded" in failed[0]["error"]
    assert any(level == "error" and "FAIL" in m for level, m in logs)


def test_automation_survives_reentrant_ticks(tmp_path):
    """build_level's progress dialog pumps Slate, which re-enters the tick callback mid-step. In UE 5.8
    that raised 'generator already executing' and quit the editor mid-import, which hung it."""
    u = fake_unreal(tmp_path)
    callbacks = []
    u.register_slate_post_tick_callback = lambda cb: callbacks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    u.SystemLibrary.quit_editor = lambda: u.logs.append(("info", "QUIT"))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")

            def build_level(region):  # like the real one: the slow-task dialog ticks Slate mid-build
                for _ in range(3):
                    callbacks[0](0.0)
                return "PASS"

            automation.build_level = build_level
            automation.build_world = lambda: "PASS"  # build/world exists once regions are built
            automation._world_manifest = lambda: {"world": "uckfield", "walks": [], "viewpoints": []}
            automation._after = lambda seconds: (lambda: True)  # no real waiting in a unit test
            automation.run(["nursery-lane"], screenshots=False, walks=False)
            for _ in range(50):
                callbacks[0](0.0)
                if any(m == "QUIT" for _, m in u.logs):
                    break
            deferred = sys.modules["vuckfield_ue"].STALE_IMPORTS["defer"]
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((tmp_path / "Vuckfield" / "automation.json").read_text())
    assert deferred is False  # #149: no plan, so no check_plan.py prune after it: earlier imports go in the editor
    assert summary["error"] is None, summary["error"]
    # D128.1: this fake has no console variables, so the pin failed: said, and the run went on
    assert summary["screen_percentage"] == {"error": "AttributeError: 'types.SimpleNamespace' object has no attribute "
                                                     "'get_console_variable_float_value'"}
    assert summary["verdict"] == "PASS" and summary["regions"]["nursery-lane"]["verdict"] == "PASS"
    assert [m for _, m in u.logs].count("QUIT") == 1


def test_walk_waits_for_play_to_end_even_without_a_walker(tmp_path):
    """2026-12-07: the game mode spawned a DefaultPawn, _walk_level returned early without waiting for Play to end,
    and the next level would not load ('The Editor is currently in a play mode'): the whole check failed."""
    u = fake_unreal(tmp_path)
    playing = {"on": False}
    les = u.get_editor_subsystem("LevelEditorSubsystem")
    les.editor_request_begin_play = lambda: playing.update(on=True)
    les.editor_request_end_play = lambda: None  # Play ends a few frames later, not at once
    les.is_in_play_in_editor = lambda: playing["on"]
    pawn = types.SimpleNamespace(get_actor_location=lambda: Vec(0, 0, 100),
                                 get_class=lambda: types.SimpleNamespace(get_name=lambda: "DefaultPawn"))
    u.GameplayStatics = types.SimpleNamespace(get_player_pawn=lambda w, i: pawn, get_game_mode=lambda w: None,
                                              set_global_time_dilation=lambda w, d: None)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            automation._after = lambda seconds: (lambda: True)
            out = {}
            steps = automation._walk_level("/Game/L_x", "x", {"walks": []}, out)
            waits = []
            for wait in steps:
                waits.append(wait)
                if not wait():
                    break
        finally:
            sys.path.remove(str(UE_PY))
    assert out["spawn"]["ok"] is False and out["spawn"]["class"] == "DefaultPawn"
    assert playing["on"] and not waits[-1]()  # still waiting for Play to end, not loading the next level
    playing["on"] = False
    assert waits[-1]()


def run_world(tmp_path, offsets, ignore_spawn_location=False, surround=None, defer=False, lib=None, setup=None):
    """defer: vuckfield_ue.STALE_IMPORTS's, as a check's run sets it (#149); lib: EditorAssetLibrary fakes to use;
    setup(ue): a last change to the freshly imported vuckfield_ue before it builds. Needs no build/ (no glbs read)."""
    u = fake_unreal(tmp_path)
    for name, fake in (lib or {}).items():
        setattr(u.EditorAssetLibrary, name, fake)
    if ignore_spawn_location:  # an injected bug: every actor lands at the level origin
        u.get_editor_subsystem("EditorActorSubsystem").spawn_actor_from_object = lambda obj, loc, rot: FakeActor(obj)
    world = {"world": "uckfield", "name": "Uckfield", "origin_bng": {"e": 547400, "n": 120750},
             "player_start": {"location_cm": [0.0, 0.0, 5000.0], "yaw_deg": 0.0},
             "regions": [{"id": f"r{i}", "name": f"R{i}", "offset_cm": o} for i, o in enumerate(offsets)], "walks": []}
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            ue = importlib.import_module("vuckfield_ue")
            ue.STALE_IMPORTS["defer"] = defer
            ue.player.ensure_player = lambda: {"rebuilt": False, "recipe": "fake", "errors": []}
            ue._load_manifest = lambda region_id: MANIFEST
            ue._world_manifest = lambda: world
            ue._repo_root = lambda: str(tmp_path)  # build/world/surround.json from `surround`, not this machine's
            if surround is not None:
                (tmp_path / "build" / "world").mkdir(parents=True)
                (tmp_path / "build" / "world" / "surround.json").write_text(json.dumps(surround))
            ue._import_folder = lambda path, dest: f"{dest}/fakehash"  # no glb files for fake regions
            n = MANIFEST.get("trees", {}).get("count", 0)
            ue._place_trees = lambda trees, *a: {"expected": n, "trunk": n, "crown_0": n}
            ue.parked.place = lambda cars, *a: cars_placed(MANIFEST)
            if setup:
                setup(ue)
            verdict = ue.build_world()
        finally:
            sys.path.remove(str(UE_PY))
    return verdict, json.loads((tmp_path / "Vuckfield" / "report_world.json").read_text()), u.traces


def test_world_places_every_region_at_its_offset_and_verifies_each(tmp_path):
    verdict, report, traces = run_world(tmp_path, [[0.0, 0.0, 0.0], [155000.0, -40000.0, 0.0]])
    assert verdict == "PASS", report.get("summary")
    assert set(report["regions"]) == {"r0", "r1"} and all(r["verdict"] == "PASS" for r in report["regions"].values())
    assert report["level"].endswith("L_uckfield")
    # Ground under each street viewpoint is traced where the region actually sits in the world.
    street = [vp["location_cm"] for vp in MANIFEST["viewpoints"] if vp.get("street_level")]
    assert street and all(len(r["ground"]) == len(street) for r in report["regions"].values())
    starts = sorted((t[0].x, t[0].y) for t in traces)
    want = sorted((x + ox, y + oy) for ox, oy in ((0.0, 0.0), (155000.0, -40000.0)) for x, y, _ in street)
    assert starts == want


def surround_manifest(regions, triangles, version=3, origin=None):
    return {"file": "surround.glb", "surround_version": version, "regions": regions, "triangles": triangles,
            "origin_bng": origin or {"e": 547400, "n": 120750}, "rings": [{"cell_m": 25.0}]}


def test_the_importer_knows_the_pipelines_surround_version():
    import re
    from vuckfield import surround
    src = (UE_PY / "vuckfield_ue" / "__init__.py").read_text(encoding="utf-8")
    assert int(re.search(r"^SURROUND_VERSION = (\d+)", src, re.M).group(1)) == surround.SURROUND_VERSION


def test_world_refuses_a_surround_of_another_version_or_origin(tmp_path):
    for bad in (surround_manifest(["r0"], 0, version=1), surround_manifest(["r0"], 0, origin={"e": 0, "n": 0})):
        verdict, report, _ = run_world(tmp_path / str(len(bad)) / str(id(bad)), [[0.0, 0.0, 0.0]], surround=bad)
        assert verdict == "FAIL"


def test_world_places_the_surround_when_it_was_made_for_its_regions(tmp_path):
    # the fake import returns one mesh whose triangle count is the manifest's for its key ("surround": none, so 0)
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]], surround=surround_manifest(["r0"], 0))
    assert verdict == "PASS", report.get("summary")
    assert report["surround"]["actors"] == 1 and report["surround"]["rings"] == [25.0]


@pytest.mark.parametrize("deferred", [False, True])
def test_the_world_removes_earlier_surround_imports_itself_even_in_a_checks_run(tmp_path, deferred):
    """#149: check_plan.py prune deletes only regions' import folders; the surround's earlier ones (one a run) still go
    here, after the world level is saved, deferred or not."""
    deleted = []
    lib = {"list_assets": lambda d, recursive=True, include_folder=False:
           [f"{d}/0123456789/", f"{d}/fakehash/"] if d.endswith("/World/surround") else [],
           "does_directory_exist": lambda p: p.rsplit("/", 1)[-1] in ("0123456789", "fakehash"),
           "delete_directory": lambda p: deleted.append(p) or True}
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]], surround=surround_manifest(["r0"], 0),
                                   defer=deferred, lib=lib)
    assert verdict == "PASS", report.get("summary")
    assert deleted == ["/Game/Vuckfield/World/surround/0123456789"]


def test_world_refuses_a_surround_made_for_other_regions(tmp_path):
    """A region added since the surround was made would be covered by it at full height."""
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0], [1000.0, 0.0, 0.0]], surround=surround_manifest(["r0"], 0))
    assert verdict == "FAIL"
    assert any(s["step"] == "surround" and not s["ok"] and "python -m vuckfield surround" in s["error"]
               for s in report["steps"])


def test_world_catches_a_region_that_lands_in_the_wrong_place(tmp_path):
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0], [155000.0, -40000.0, 0.0]], ignore_spawn_location=True)
    assert verdict == "FAIL"
    assert report["regions"]["r0"]["verdict"] == "PASS"   # at the origin anyway
    assert report["regions"]["r1"]["verdict"] == "FAIL"   # 1.6 km out



def counting_imports(u):
    """Wrap the fake's import so a test sees every destination it was asked to fill."""
    calls = []
    real = u.AssetToolsHelpers.get_asset_tools().import_asset_tasks

    def import_asset_tasks(tasks):
        calls.extend(t.destination_path for t in tasks)
        real(tasks)

    u.AssetToolsHelpers = types.SimpleNamespace(
        get_asset_tools=lambda: types.SimpleNamespace(import_asset_tasks=import_asset_tasks))
    return calls


def session(tmp_path, u, world_regions=("nursery-lane",)):
    """vuckfield_ue loaded once against `u`, as in one editor session; the caller must remove UE_PY from sys.path."""
    for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
        del sys.modules[m]
    sys.path.insert(0, str(UE_PY))
    ue = importlib.import_module("vuckfield_ue")
    ue.player.ensure_player = lambda: {"rebuilt": False, "recipe": "fake", "errors": []}
    ue._load_manifest = lambda region_id: MANIFEST
    ue._world_manifest = lambda: {"world": "uckfield", "name": "Uckfield", "origin_bng": {"e": 547400, "n": 120750},
                                  "player_start": {"location_cm": [0.0, 0.0, 5000.0], "yaw_deg": 0.0}, "walks": [],
                                  "regions": [{"id": r, "name": r, "offset_cm": [0.0, 0.0, 0.0]} for r in world_regions]}
    ue._repo_root = lambda: str(tmp_path)
    ue._import_folder = lambda path, dest: f"{dest}/fakehash"
    n = MANIFEST.get("trees", {}).get("count", 0)
    ue._place_trees = lambda trees, *a: {"expected": n, "trunk": n, "crown_0": n}
    ue.parked.place = lambda cars, *a: cars_placed(MANIFEST)
    return ue


def test_a_fresh_import_is_prepared_and_saved(tmp_path):
    u = fake_unreal(tmp_path)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            assert session(tmp_path, u).build_level("nursery-lane") == "PASS"
        finally:
            sys.path.remove(str(UE_PY))
    assert len(u.saved) == len(MANIFEST["files"])
    assert all(m.nanite_settings.get_editor_property("enabled") is False for m in u.saved)
    assert all(m.body_setup.get_editor_property("collision_trace_flag") == "complex_as_simple" for m in u.saved)
    # #102: full-precision UVs on every mesh; wide meshes (out of distance-field lighting, D36) build no distance field
    assert all(m.build.get_editor_property("use_full_precision_u_vs") is True for m in u.saved)
    wide = {k for k, f in MANIFEST["files"].items()
            if max(f["bounds_local_m"]["x_east"][1] - f["bounds_local_m"]["x_east"][0],
                   f["bounds_local_m"]["y_north"][1] - f["bounds_local_m"]["y_north"][0]) > 100}
    assert {"terrain", "roads", "buildings"} <= wide < set(MANIFEST["files"])
    assert {m.key for m in u.saved if m.build.get_editor_property("distance_field_resolution_scale") == 0.0} == wide
    # Nanite off and the build settings in ONE rebuild per mesh (each rebuild of a region's terrain takes seconds)
    assert sorted(id(m) for m in u.rebuilds) == sorted(id(m) for m in u.saved)


def test_a_reused_import_is_not_rebuilt_or_saved_again(tmp_path):
    u = fake_unreal(tmp_path)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            ue = session(tmp_path, u)
            assert ue.build_level("nursery-lane") == "PASS"
            saved, rebuilds = len(u.saved), len(u.rebuilds)
            assert ue.build_level("nursery-lane") == "PASS"  # the same session: every file reused, prepared already
        finally:
            sys.path.remove(str(UE_PY))
    assert (len(u.saved), len(u.rebuilds)) == (saved, rebuilds)


def test_uvs_left_in_float16_fail_the_map_check(tmp_path, monkeypatch):
    """#102: the editor kept dropping the setting would leave paving joints up to 45 cm off; the check reads it back."""
    u = fake_unreal(tmp_path)
    u.mesh_editor.ignore = ("use_full_precision_u_vs",)
    verdict, report, _ = run(tmp_path, unreal_module=u)
    assert verdict == "FAIL"
    assert any(c["name"].startswith("full-precision UVs") and not c["ok"] for c in report["checks"])
    assert set(report["half_uvs"]) == set(MANIFEST["files"]) and all(n == 1 for n in report["half_uvs"].values())


@pytest.mark.parametrize("glb_colours,mesh_colours,ok", [("all", False, False), ("all", True, True),
                                                          (None, False, True), ("some", False, False),
                                                          ("some", True, True)])
def test_vertex_colours_the_glb_gives_must_arrive(tmp_path, glb_colours, mesh_colours, ok):
    u = fake_unreal(tmp_path)
    real_import = u.AssetToolsHelpers.get_asset_tools().import_asset_tasks

    def import_asset_tasks(tasks):
        real_import(tasks)
        for t in tasks:
            t.objects[0].colours = mesh_colours

    u.AssetToolsHelpers = types.SimpleNamespace(
        get_asset_tools=lambda: types.SimpleNamespace(import_asset_tasks=import_asset_tasks))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            ue = session(tmp_path, u)
            # each glTF mesh: (name, primitives coloured, primitives); "some" as roads.glb since D127.1 (#138)
            ue._glb_mesh_colours = lambda path: {"all": [("Terrain_0", 1, 1)], None: [("Terrain_0", 0, 1)],
                                                 "some": [("Roads_0", 1, 1), ("Roads_1", 0, 1)]}[glb_colours]
            verdict = ue.build_level("nursery-lane")
        finally:
            sys.path.remove(str(UE_PY))
    report = json.loads((tmp_path / "Vuckfield" / "report_nursery-lane.json").read_text())
    assert (verdict == "PASS") is ok
    assert any(c["name"].startswith("vertex colours") and c["ok"] is ok for c in report["checks"])


def test_the_glb_says_whether_its_primitives_carry_vertex_colours(tmp_path):
    ue = _import_ue(fake_unreal(tmp_path))
    prim = lambda *attrs: {"attributes": {a: 0 for a in ("POSITION", *attrs)}}  # noqa: E731
    cases = {"all": [prim("COLOR_0"), prim("COLOR_0")], "some": [prim("COLOR_0"), prim()], None: [prim(), prim()]}
    for want, prims in cases.items():
        path = _glb(tmp_path / f"{want}.glb", {"asset": {"version": "2.0"}, "meshes": [{"primitives": prims}]})
        assert ue._glb_has_colours(path) == want
    assert ue._glb_has_colours(str(tmp_path / "missing.glb")) is None
    # #138: mesh by mesh, by the glTF mesh's name (Interchange names each imported mesh after it)
    path = _glb(tmp_path / "roads.glb", {"asset": {"version": "2.0"}, "meshes": [
        {"name": "Roads_0", "primitives": [prim("COLOR_0")]}, {"name": "Roads_1", "primitives": [prim()]},
        {"primitives": [prim("COLOR_0"), prim()]}]})
    assert ue._glb_mesh_colours(path) == [("Roads_0", 1, 1), ("Roads_1", 0, 1), (None, 1, 2)]
    assert ue._glb_has_colours(path) == "some" and ue._glb_mesh_colours(str(tmp_path / "missing.glb")) == []


TARMAC, PAVING, SPAN = ("Roads_0", 1, 1), ("Roads_1", 0, 1), ("Roads_2", 1, 1)  # one primitive each, as built


@pytest.mark.parametrize("rows,meshes,lost", [
    # roads.glb since D127.1: tarmac coloured, paving not (Unreal reports it without colours); each imported mesh is
    # named after its glTF mesh. The issue's own case: the carriageway lost beside a bridge span that kept them
    ([TARMAC, PAVING, SPAN], {"Roads_0": False, "Roads_1": False, "Roads_2": True}, 1),
    ([TARMAC, PAVING, SPAN], {"Roads_0": True, "Roads_1": False, "Roads_2": True}, 0),
    ([TARMAC, PAVING, SPAN], {"Roads_0": False, "Roads_1": False, "Roads_2": False}, 2),
    ([TARMAC, PAVING], {"Roads_0": False, "Roads_1": False}, 1),
    # the same with paving of two primitives: the count could not tell, the names must
    ([TARMAC, ("Roads_1", 0, 2), SPAN], {"Roads_0": False, "Roads_1": False, "Roads_2": True}, 1),
    # a glTF mesh coloured in part is a coloured mesh: its import must have them
    ([("Roads_0", 1, 2), PAVING], {"Roads_0": False, "Roads_1": False}, 1),
    # names that do not match (a one-mesh glb imported under its file's name, Interchange merging or splitting): by
    # count, the meshes lacking colours no more than the plain primitives, and not every mesh
    ([TARMAC, ("Roads_1", 0, 2)], {"roads": False}, 1),
    ([TARMAC, ("Roads_1", 0, 2)], {"a": True, "b": False, "c": False}, 0),
    ([TARMAC, PAVING], {"a": True, "b": False, "c": False}, 1),
    ([("Roads_0", 1, 2), PAVING], {"a": True, "b": False, "c": False}, 0),  # split per primitive
    # one coloured mesh imported under another name: not by name (it would go unchecked), by count
    ([TARMAC, PAVING, SPAN], {"Roads_0": True, "Roads_1": False, "x": False}, 1),
    ([(None, 1, 1), PAVING], {"Roads_1": False, "x": True}, 0),  # an unnamed glTF mesh: by count
    ([(None, 1, 1), PAVING], {"Roads_1": False, "x": False}, 1),
    # every primitive coloured: every mesh must be
    ([("Terrain_0", 1, 1)], {"terrain": False}, 1),
    ([("A", 2, 2), ("B", 1, 1)], {"A": True, "B": True}, 0),
    ([("A", 2, 2), ("B", 1, 1)], {"A": True, "B": False}, 1),
])
def test_a_mesh_that_should_be_coloured_and_is_not_is_lost(tmp_path, rows, meshes, lost):
    """#138: since D127.1 roads.glb colours its tarmac and not its paving; the check passed unless every imported mesh
    lacked colours, so a lost carriageway beside a coloured bridge span went unseen."""
    u = fake_unreal(tmp_path)
    ue = _import_ue(u)
    ue._glb_mesh_colours = lambda path: rows
    fakes = [types.SimpleNamespace(get_name=lambda n=n: n, colours=c) for n, c in meshes.items()]
    assert ue._colours_lost(fakes, "x.glb") == lost


def test_each_level_carries_the_commit_it_was_built_at(tmp_path):
    """#168 follow-up: the overlay of 2026-12-13 22:23 read "build unknown", its level built before the reports named a
    commit. Each level now carries its own build (an actor tagged vuckfield_build, commit= and built=, in the folder
    a rebuild clears), stamped before it is saved: every Play names it, whatever happens to Saved/'s reports."""
    u = fake_unreal(tmp_path)
    at_save, seen = [], [0]

    def save():  # the stamps among the actors spawned since the last save
        new, seen[0] = u.spawned[seen[0]:], len(u.spawned)
        at_save.append([(a.label, a.folder, a.props.get("tags")) for a in new if a.cls is u.Actor])
        return True

    u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level = save
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            ue = session(tmp_path, u)
            ue._commit = lambda: "abc1234+"
            assert ue.build_level("nursery-lane") == "PASS" and ue.build_world() == "PASS"
        finally:
            sys.path.remove(str(UE_PY))
    assert len(at_save) == 2
    for name, stamps in zip(("nursery-lane", "world"), at_save):
        report = json.loads((tmp_path / "Vuckfield" / f"report_{name}.json").read_text())
        want = ["vuckfield_build", "commit=abc1234+", f"built={report['started']}"]
        assert stamps == [("VuckfieldBuild", f"{ue.ACTOR_FOLDER}/Environment", want)], name
        assert report["commit"] == "abc1234+" and report["build_stamp"] == want
        assert ue.place.build_from_tags(want) == {"commit": "abc1234+", "from": "level",
                                                  "built": report["started"].replace("T", " ")[:16]}


@pytest.mark.skipif(shutil.which("git") is None, reason="no git")
def test_the_commit_is_named_even_where_git_cannot_run(tmp_path):
    """An editor started without git on its PATH reads HEAD from the repository's files: a checkout, a worktree (its
    branch in the common folder; its .git absolute or relative), packed refs, a symbolic ref, a detached HEAD; never
    what is no commit. With git, "+" says tracked files have changed."""
    def git(cwd, *a):
        return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                              capture_output=True, text=True, check=True).stdout.strip()

    repo, wt = tmp_path / "repo", tmp_path / "wt"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "f.txt").write_text("a")
    git(repo, "add", "f.txt")
    git(repo, "commit", "-q", "-m", "one")
    git(repo, "worktree", "add", "-q", "-b", "lane/x", str(wt))
    (wt / "f.txt").write_text("b")
    git(wt, "commit", "-q", "-am", "two")
    sha, wsha = git(repo, "rev-parse", "HEAD"), git(wt, "rev-parse", "HEAD")
    assert sha != wsha
    ue = _import_ue(fake_unreal(tmp_path))

    def commit(root, can_run_git=True):
        ue._repo_root = lambda: str(root)
        if can_run_git:
            return ue._commit()
        with mock.patch.object(ue.subprocess, "run", side_effect=FileNotFoundError("git")):
            return ue._commit()

    for root, full in ((repo, sha), (wt, wsha)):
        assert commit(root) == git(root, "rev-parse", "--short", "HEAD")
        assert commit(root, can_run_git=False) == full[:7]
    (repo / "f.txt").write_text("changed")
    assert commit(repo) == git(repo, "rev-parse", "--short", "HEAD") + "+"
    assert commit(repo, can_run_git=False) == sha[:7]  # git alone can tell a changed file
    git(repo, "checkout", "-q", "--", "f.txt")
    branch = git(repo, "symbolic-ref", "HEAD")
    git(repo, "tag", "-a", "v1", "-m", "v1", wsha)  # an annotated tag: a peeled "^<sha>" line in packed-refs
    git(repo, "pack-refs", "--all")  # the branches move into packed-refs
    assert not (repo / ".git" / "refs" / "heads" / "lane" / "x").exists()
    assert "^" + wsha in (repo / ".git" / "packed-refs").read_text()
    assert commit(repo, can_run_git=False) == sha[:7] and commit(wt, can_run_git=False) == wsha[:7]
    (wt / ".git").unlink()  # git for Windows hides it, and a hidden file cannot be opened for writing
    (wt / ".git").write_text("gitdir: ../repo/.git/worktrees/wt\n")  # git 2.48's relative paths
    assert commit(wt) == wsha[:7] and commit(wt, can_run_git=False) == wsha[:7]
    git(repo, "symbolic-ref", "refs/heads/alias", branch)  # HEAD -> alias -> the branch
    git(repo, "symbolic-ref", "HEAD", "refs/heads/alias")
    assert commit(repo) == sha[:7] and commit(repo, can_run_git=False) == sha[:7]
    git(repo, "checkout", "-q", "--detach")
    assert commit(repo, can_run_git=False) == sha[:7]
    assert commit(tmp_path / "no-repo", can_run_git=False) is None
    with mock.patch.object(ue.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 20)):
        ue._repo_root = lambda: str(wt)
        assert ue._commit() == wsha[:7]  # a git that hangs: the files
    for head in ("ref: refs/heads/unborn", "not a commit"):  # what the files hold is no commit: none named
        (repo / ".git" / "HEAD").write_text(head + "\n")
        assert commit(repo, can_run_git=False) is None


def test_the_world_reuses_what_the_region_levels_imported_in_the_same_session(tmp_path):
    """D47: the world level used to import every region's files a second time, minutes of a full check."""
    u = fake_unreal(tmp_path)
    calls = counting_imports(u)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            ue = session(tmp_path, u)
            assert ue.build_level("nursery-lane") == "PASS"
            first, saved = len(calls), len(u.saved)
            assert ue.build_world() == "PASS"
        finally:
            sys.path.remove(str(UE_PY))
    assert first == len(MANIFEST["files"]) and len(calls) == first  # the world imported nothing again
    assert len(u.saved) == saved  # and saved none of them again: they were prepared when imported
    assert ue.IMPORTS == {"imported": first, "reused": first}
    assert set(ue.IMPORTED) == set(calls)


def test_reuse_is_by_the_meshes_a_passing_run_recorded_and_anything_else_is_imported(tmp_path):
    u = fake_unreal(tmp_path)
    calls = counting_imports(u)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            first = session(tmp_path, u)
            assert first.build_level("nursery-lane") == "PASS"
            made = dict(first.IMPORTED)  # what a passing run records, folder -> meshes
            n = len(calls)
            ue = session(tmp_path, u)  # a new editor session with no plan: imports again
            assert ue.build_level("nursery-lane") == "PASS" and len(calls) == 2 * n
            ue = session(tmp_path, u)
            ue.REUSE.update(made)  # the plan: a passing run made these folders
            assert ue.build_level("nursery-lane") == "PASS" and len(calls) == 2 * n
            assert ue.IMPORTS == {"imported": 0, "reused": n}
            ue = session(tmp_path, u)
            gone = next(iter(made))
            ue.REUSE.update({**made, gone: [made[gone][0] + "_deleted"]})  # one mesh no longer there
            assert ue.build_level("nursery-lane") == "PASS" and calls[2 * n:] == [gone]
        finally:
            sys.path.remove(str(UE_PY))


@pytest.mark.parametrize("deferred", [False, True])
def test_a_checks_build_leaves_earlier_import_folders_to_check_plan_prune(tmp_path, deferred):
    """#149: deleting one buildings folder in the editor took 25-33 s, 12.3 of 18ef948's 17.8 min of levels + world.
    A check's run (automation's plan) leaves them, and check_plan.py prune deletes them on disk once it is recorded;
    any other build (the menu's) still deletes them here."""
    u = fake_unreal(tmp_path)
    deleted = []
    lib = u.EditorAssetLibrary
    lib.list_assets = lambda d, recursive=True, include_folder=False: [f"{d}/0123456789/", f"{d}/fakehash/"]
    lib.does_directory_exist = lambda p: p.rsplit("/", 1)[-1] in ("0123456789", "fakehash")
    lib.delete_directory = lambda p: deleted.append(p) or True
    with mock.patch.dict(sys.modules, {"unreal": u}):
        try:
            ue = session(tmp_path, u)
            assert ue.STALE_IMPORTS["defer"] is False  # by default: deleted in the editor, as before
            ue.STALE_IMPORTS["defer"] = deferred
            assert ue.build_level("nursery-lane") == "PASS"
        finally:
            sys.path.remove(str(UE_PY))
    stale = json.loads((tmp_path / "Vuckfield" / "report_nursery-lane.json").read_text())["stale_imports"]
    keys = len(MANIFEST["files"]) + len(MANIFEST.get("trees", {}).get("prototypes", {}))
    if deferred:
        assert deleted == [] and stale == {"removed": 0, "deferred": True}
    else:  # each file's and tree prototype's earlier folder, never the one it placed
        assert len(deleted) == keys == stale["removed"] and all(d.endswith("/0123456789") for d in deleted)


def test_a_planned_run_rechecks_only_its_regions_and_walks_world_legs_in_the_world(tmp_path):
    u = fake_unreal(tmp_path)
    u.Paths.project_dir = lambda: str(tmp_path / "unreal") + "/"  # its ../build/world, not this checkout's
    (tmp_path / "unreal").mkdir()  # Linux (CI) resolves unreal/.. only through a folder that exists
    (tmp_path / "build" / "world").mkdir(parents=True)
    (tmp_path / "build" / "world" / "manifest.json").write_text("{}")
    callbacks = []
    u.register_slate_post_tick_callback = lambda cb: callbacks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    u.SystemLibrary.quit_editor = lambda: u.logs.append(("info", "QUIT"))
    built, walked, ran = [], [], []
    # D128.1: a soft session's viewport (realtime mode 1); the run pins manual 100 % before building or shooting
    cvars = {"r.Editor.Viewport.ScreenPercentageMode.RealTime": 1.0,
             "r.Editor.Viewport.ScreenPercentageMode.NonRealTime": 2.0, "r.Editor.Viewport.ScreenPercentage": 66.0}

    def execute(world, cmd):
        name, value = cmd.split(" ")
        cvars[name] = float(value)
        ran.append(cmd)

    u.SystemLibrary.execute_console_command = execute
    u.SystemLibrary.get_console_variable_float_value = lambda name: cvars.get(name, 0.0)
    manifest = {"walks": [{"id": "leg"}, {"id": "own"}], "viewpoints": []}
    reuse = {"/Game/Vuckfield/Regions/a/terrain/0123456789": ["/Game/x.x"]}
    plan = {"mode": "changed", "why_full": None, "commit": "c2", "recheck": ["b"], "carry": {"a": {"commit": "c1"}},
            "reuse": reuse, "skip_walks": [["b", "leg"], ["a", "leg"]]}
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            automation.build_level = lambda region: built.append(region) or ran.append(f"build {region}") or "PASS"
            automation.build_world = lambda: built.append("world") or "PASS"
            automation._world_manifest = lambda: {"world": "uckfield", "walks": [{"id": "w"}], "viewpoints": []}
            automation._load_manifest = lambda region: manifest
            automation._after = lambda seconds: (lambda: True)

            def walk_level(level, region, m, out, pace="sprint", fast=None):
                walked.append((region, [w["id"] for w in m["walks"]]))
                out["walks"] = [{"id": w["id"], "ok": True} for w in m["walks"]]
                yield lambda: True

            automation._walk_level = walk_level
            automation.run(["a", "b"], screenshots=False, walks=True, plan=plan)
            for _ in range(50):
                callbacks[0](0.0)
                if any(m == "QUIT" for _, m in u.logs):
                    break
            reused = dict(sys.modules["vuckfield_ue"].REUSE)
            deferred = sys.modules["vuckfield_ue"].STALE_IMPORTS["defer"]
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((tmp_path / "Vuckfield" / "automation.json").read_text())
    assert summary["error"] is None and summary["verdict"] == "PASS", summary
    assert deferred is True  # #149: a check's earlier import folders are check_plan.py prune's, after the run
    assert ran[:7] == PIN_COMMANDS + ["build b"]  # D128.1: pinned before anything is built or shot
    assert summary["screen_percentage"] == {"r.Editor.Viewport.ScreenPercentageMode.RealTime": [1.0, 0.0],
                                            "r.Editor.Viewport.ScreenPercentageMode.NonRealTime": [2.0, 0.0],
                                            "r.Editor.Viewport.ScreenPercentage": [66.0, 100.0]}
    assert built == ["b", "world"]  # the plan's regions, not the ones asked for on the command line
    assert walked == [("b", ["own"]), ("world", ["w"])]
    assert summary["regions"]["b"]["walked_in_world"] == ["leg"]
    assert summary["plan"]["carry"] == {"a": {"commit": "c1"}} and reused == reuse
    assert summary["import_folders"] == {} and summary["imports"] == {"imported": 0, "reused": 0}


@pytest.mark.parametrize("world_walks", [["w2"], []])
def test_a_planned_run_shoots_and_walks_only_the_world_parts_its_plan_names(tmp_path, world_walks):
    """D57: the rest are carried over; the world is still played with no walk due, so its spawn is checked."""
    u = fake_unreal(tmp_path)
    u.Paths.project_dir = lambda: str(tmp_path / "unreal") + "/"
    (tmp_path / "unreal").mkdir()
    (tmp_path / "build" / "world").mkdir(parents=True)
    (tmp_path / "build" / "world" / "manifest.json").write_text("{}")
    callbacks = []
    u.register_slate_post_tick_callback = lambda cb: callbacks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    u.SystemLibrary.quit_editor = lambda: u.logs.append(("info", "QUIT"))
    shot, walked = [], []
    world = {"world": "uckfield", "walks": [{"id": "w1"}, {"id": "w2"}],
             "viewpoints": [{"id": "v1"}, {"id": "v2"}, {"id": "v3"}]}
    plan = {"mode": "changed", "why_full": None, "commit": "c2", "recheck": ["b"], "carry": {"a": {"commit": "c1"}},
            "reuse": {}, "skip_walks": [], "world_shots": ["v3", "v1"], "world_walks": world_walks}
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            automation.build_level = lambda region: "PASS"
            automation.build_world = lambda: "PASS"
            automation._world_manifest = lambda: world
            automation._load_manifest = lambda region: {"walks": [], "viewpoints": [{"id": "bv"}]}
            automation._after = lambda seconds: (lambda: True)

            def shoot(level, name, vps, out, fresh=True, keep=frozenset(), settle=None):
                shot.append((name, [v["id"] for v in vps], fresh, sorted(keep)))
                out["screenshots"] = [{"id": v["id"], "ok": True} for v in vps]
                yield lambda: True

            def walk_level(level, region, m, out, pace="sprint", fast=None):
                walked.append((region, [w["id"] for w in m["walks"]]))
                out["walks"] = [{"id": w["id"], "ok": True} for w in m["walks"]]
                yield lambda: True

            automation._shoot, automation._walk_level = shoot, walk_level
            automation.run(["a", "b"], screenshots=True, walks=True, plan=plan)
            for _ in range(50):
                callbacks[0](0.0)
                if any(m == "QUIT" for _, m in u.logs):
                    break
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((tmp_path / "Vuckfield" / "automation.json").read_text())
    assert summary["error"] is None and summary["verdict"] == "PASS", summary
    # manifest order; v2's carried shot stays, and only a viewpoint no longer in the manifest loses its old one
    assert shot == [("b", ["bv"], True, []), ("world", ["v1", "v3"], False, ["v1", "v2", "v3"])]
    assert walked == [("world", world_walks)]
    assert summary["plan"]["world_walks"] == world_walks
    assert summary["screenshots"] is True and summary["walks"] is True  # check_plan.py records only such a run


def test_shooting_part_of_a_level_keeps_the_carried_shots_and_drops_stale_ones(tmp_path):
    """D57: _shoot(fresh=False) replaces its viewpoints' PNGs, keeps the carried ones, removes any other."""
    u = fake_unreal(tmp_path)
    u.get_editor_subsystem = lambda cls: types.SimpleNamespace(load_level=lambda path: False)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            shots = Path(automation._out_dir()) / "screenshots" / "world"
            shots.mkdir(parents=True)
            for name in ("v1", "v2", "renamed"):
                (shots / f"{name}.png").write_bytes(b"old")
            steps = automation._shoot("/Game/L_w", "world", [{"id": "v1"}], {}, fresh=False, keep={"v1", "v2"})
            with pytest.raises(RuntimeError, match="could not load"):  # the fake level does not load: files only
                next(steps)
        finally:
            sys.path.remove(str(UE_PY))
    assert sorted(p.name for p in shots.iterdir()) == ["v2.png"]


def test_the_environment_has_no_height_fog(tmp_path):
    """D55 (#38): the height fog's default colour drew a band below the horizon; the owner chose no fog."""
    u = fake_unreal(tmp_path)
    fog_props = {}

    def spawn_cls(cls, loc, rot):
        a = FakeActor(None)
        a.light_component = mock.MagicMock()
        root = types.SimpleNamespace(set_editor_property=fog_props.__setitem__) if cls is u.ExponentialHeightFog \
            else mock.MagicMock()
        a.get_editor_property = lambda name: root if name == "root_component" else mock.MagicMock()
        a.set_editor_property = lambda name, value: None
        return a

    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            ue = importlib.import_module("vuckfield_ue")
            ue._spawn_environment(types.SimpleNamespace(spawn_actor_from_class=spawn_cls))
        finally:
            sys.path.remove(str(UE_PY))
    assert fog_props == {"fog_density": 0.0}


# --- the tiers (#103): befores, pre-imports and go, quick runs, fast walks -------------------------------------------

def streamed_env(tmp_path):
    """A fake editor session for automation.run(stream=...): its steps are recorded in `events`."""
    u = fake_unreal(tmp_path)
    u.Paths.project_dir = lambda: str(tmp_path / "unreal") + "/"
    (tmp_path / "unreal").mkdir()
    (tmp_path / "build" / "world").mkdir(parents=True)
    (tmp_path / "build" / "world" / "manifest.json").write_text("{}")
    callbacks = []
    u.register_slate_post_tick_callback = lambda cb: callbacks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    u.SystemLibrary.quit_editor = lambda: u.logs.append(("info", "QUIT"))
    return u, callbacks


def drive(u, callbacks, automation, between=None, ticks=200):
    for i in range(ticks):
        callbacks[0](0.0)
        if between:
            between(i)
        if any(m == "QUIT" for _, m in u.logs):
            return
    raise AssertionError("the run never finished")


def load_automation(u):
    for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
        del sys.modules[m]
    return importlib.import_module("vuckfield_ue.automation")


@pytest.mark.parametrize("mode", ["quick", "full"])
def test_a_streamed_run_shoots_befores_first_preimports_then_waits_for_go(tmp_path, mode):
    u, callbacks = streamed_env(tmp_path)
    out = tmp_path / "Vuckfield"
    events = []
    cams = [{"id": "c1", "location_cm": [1, 2, 3], "pitch": -5, "yaw": 10}]
    prestart = {"world_level": "uckfield", "reuse": {"/Game/x/0000000000": ["/Game/x.m"]},
                "cameras": {"7-x": {"befores": "shoot", "cameras": cams}, "8-y": {"befores": "kept", "cameras": cams},
                            "9-z": {"befores": "none", "cameras": cams}}}
    world = {"world": "uckfield", "viewpoints": [{"id": "v1"}],
             "walks": [{"id": "w", "length_m": 500.0, "points_cm": [[0, 0, 0], [50000, 0, 0]]}]}
    plan = {"made": "2026-12-09T23:00:00", "mode": mode, "why_full": "asked for" if mode == "full" else None,
            "commit": "c2", "recheck": ["b"],
            "carry": {}, "reuse": {}, "skip_walks": [], "world_shots": ["v1"],
            "world_walks": [] if mode == "quick" else ["w"], "smoke_walk": "w"}
    if mode == "full":  # #139: the plan's afters, with a camera placed only on the new build (a plan without: prestart's)
        late = [{"id": "edge", "location_cm": [4, 5, 6], "pitch": 0, "yaw": 0, "late": True}]
        plan["cameras"] = {**prestart["cameras"], "6-w": {"befores": "none", "cameras": late},
                           "8-y": {"befores": "kept", "cameras": cams + late}}
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation.build_level = lambda region: events.append(("build", region)) or "PASS"
            automation.build_world = lambda: events.append(("build", "world")) or "PASS"
            automation._world_manifest = lambda: world
            automation._load_manifest = lambda region: {"walks": [], "viewpoints": []}

            def preimport(region, stop=lambda: False):
                events.append(("preimport", region))
                yield lambda: True

            def shoot_cameras(level, cameras, which, summary):
                events.append((which, level, sorted(cameras)))
                summary.setdefault("cameras", {})[which] = {s: [{"id": c["id"], "ok": True} for c in cs]
                                                            for s, cs in cameras.items()}
                yield lambda: True

            def shoot(level, name, vps, out_, fresh=True, keep=frozenset(), settle=None):
                events.append(("shoot", name, [v["id"] for v in vps]))
                out_["screenshots"] = [{"id": v["id"], "ok": True} for v in vps]
                yield lambda: True

            def walk_level(level, region, m, out_, pace="sprint", fast=None):
                events.append(("walk", region, [(w["id"], w["length_m"]) for w in m["walks"]], fast))
                out_["walks"] = [{"id": w["id"], "ok": True} for w in m["walks"]]
                yield lambda: True

            def stream_diagnostic(vps, summary):
                events.append(("stream-128", [v["id"] for v in vps]))
                yield lambda: True

            automation._preimport, automation._shoot_cameras = preimport, shoot_cameras
            automation._quiet = lambda: events.append(("quiet",))
            automation._shoot, automation._walk_level = shoot, walk_level
            automation._stream_diagnostic = stream_diagnostic
            automation.run(screenshots=True, walks=True, stream=prestart)

            def pipeline(i):  # the pipeline finishes a, then b; then the plan is made and go.json written
                if i == 5:
                    (out / "ready").mkdir(parents=True, exist_ok=True)
                    (out / "ready" / "a").write_text("t")
                if i == 10:
                    (out / "ready" / "b").write_text("t")
                if i == 15:
                    (out / "plan.json").write_text(json.dumps(plan))
                    (out / "go.json").write_text(json.dumps({"abort": None}))

            drive(u, callbacks, automation, pipeline)
            reused = dict(sys.modules["vuckfield_ue"].REUSE)
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((out / "automation.json").read_text())
    assert summary["error"] is None and summary["verdict"] == "PASS", summary
    assert events[0] == ("before", "/Game/Vuckfield/Maps/L_uckfield", ["7-x"])  # on the old level, before anything
    assert events[1:4] == [("quiet",), ("preimport", "a"), ("preimport", "b")]  # off the world level to wait
    built = [e[1] for e in events if e[0] == "build"]
    assert built == (["world"] if mode == "quick" else ["b", "world"])  # a quick run builds no region level
    files = ["7-x", "8-y", "9-z"] if mode == "quick" else ["6-w", "7-x", "8-y", "9-z"]
    after = events.index(("after", "/Game/Vuckfield/Maps/L_uckfield", files))  # every file's afters
    assert after > events.index(("shoot", "world", ["v1"]))
    # #128's diagnostic: on the world level as its shots and afters left it, before anything is walked
    stream = events.index(("stream-128", ["v1"]))
    assert after < stream < min(i for i, e in enumerate(events) if e[0] == "walk")
    if mode == "full":
        assert [c["id"] for c in summary["cameras"]["after"]["8-y"]] == ["c1", "edge"]
    walks = [e for e in events if e[0] == "walk"]
    if mode == "quick":
        assert walks == [("walk", "world", [("w", 150.0)], None)]  # the smoke walk: 150 m, at the test's own pace
    else:
        assert walks[-1] == ("walk", "world", [("w", 500.0)], automation.FAST_DILATION)
    assert summary["preimported"] == ["a", "b"]
    assert reused == ({} if mode == "full" else prestart["reuse"])  # a full plan imports afresh
    assert summary["plan"]["made"] == plan.get("made")  # record() matches the run to its plan by this
    assert summary["cameras"]["after"]["9-z"] == [{"id": "c1", "ok": True}]


def test_a_run_called_off_before_its_plan_fails_after_its_befores(tmp_path):
    u, callbacks = streamed_env(tmp_path)
    out = tmp_path / "Vuckfield"
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation.build_world = lambda: pytest.fail("built after being called off")
            automation.run(screenshots=True, walks=True, stream={"cameras": {}, "world_level": "uckfield"})
            out.mkdir(parents=True, exist_ok=True)
            (out / "go.json").write_text(json.dumps({"abort": "pipeline failed"}))
            drive(u, callbacks, automation)
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((out / "automation.json").read_text())
    assert summary["verdict"] == "FAIL" and "pipeline failed" in summary["error"]


# --- D128.1: the viewport's screen percentage, pinned before anything is shot ----------------------------------------

SP_CVARS = {"r.Editor.Viewport.ScreenPercentageMode.RealTime": 1.0,
            "r.Editor.Viewport.ScreenPercentageMode.NonRealTime": 2.0, "r.Editor.Viewport.ScreenPercentage": 100.0}
# Each variable is probed at its value + 1 and read back, then set to its value
PIN_COMMANDS = ["r.Editor.Viewport.ScreenPercentageMode.RealTime 1", "r.Editor.Viewport.ScreenPercentageMode.RealTime 0",
                "r.Editor.Viewport.ScreenPercentageMode.NonRealTime 1",
                "r.Editor.Viewport.ScreenPercentageMode.NonRealTime 0",
                "r.Editor.Viewport.ScreenPercentage 101", "r.Editor.Viewport.ScreenPercentage 100"]


def fake_cvars(u, ran, refuse=(), start=None, floor=None):
    """Console variables on the fake editor. Commands go into `ran`; a name in `refuse` keeps its value; a name in
    `floor` is clamped up to it; a name the editor does not have reads 0, as unreal.SystemLibrary's does."""
    cvars = dict(SP_CVARS if start is None else start)

    def execute(world, cmd):
        name, value = cmd.split(" ")
        ran.append(cmd)
        if name in cvars and name not in refuse:
            cvars[name] = max(float(value), (floor or {}).get(name, float("-inf")))

    u.SystemLibrary.execute_console_command = execute
    u.SystemLibrary.get_console_variable_float_value = lambda name: cvars.get(name, 0.0)


def pin_with(u):
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            return load_automation(u).pin_screen_percentage()
        finally:
            sys.path.remove(str(UE_PY))


def test_the_pin_sets_both_modes_to_manual_100_and_logs_what_they_were(tmp_path):
    u, ran = fake_unreal(tmp_path), []
    fake_cvars(u, ran)
    out = pin_with(u)
    assert ran == PIN_COMMANDS
    assert out == {"r.Editor.Viewport.ScreenPercentageMode.RealTime": [1.0, 0.0],
                   "r.Editor.Viewport.ScreenPercentageMode.NonRealTime": [2.0, 0.0],
                   "r.Editor.Viewport.ScreenPercentage": [100.0, 100.0]}
    # logged when pinned, not only in automation.json at the end: a run the timeout kills still says
    assert ("info", f"VUCKFIELD SCREEN_PERCENTAGE {json.dumps(out)}") in u.logs


@pytest.mark.parametrize("name, refuse, start, floor", [
    ("r.Editor.Viewport.ScreenPercentage", ("r.Editor.Viewport.ScreenPercentage",), None, None),  # 100: the probe
    ("r.Editor.Viewport.ScreenPercentageMode.NonRealTime", ("r.Editor.Viewport.ScreenPercentageMode.NonRealTime",),
     {**SP_CVARS, "r.Editor.Viewport.ScreenPercentageMode.NonRealTime": 0.0}, None),  # already manual, but refusing
    ("r.Editor.Viewport.ScreenPercentageMode.RealTime", (),  # renamed in an engine upgrade: reads 0, the value pinned
     {k: v for k, v in SP_CVARS.items() if k != "r.Editor.Viewport.ScreenPercentageMode.RealTime"}, None),
    ("r.Editor.Viewport.ScreenPercentageMode.RealTime", (), None,  # takes the probe, but clamps manual away: read back
     {"r.Editor.Viewport.ScreenPercentageMode.RealTime": 1.0}),
])
def test_a_variable_that_does_not_take_the_pin_is_named_and_the_run_goes_on(tmp_path, name, refuse, start, floor):
    u, ran = fake_unreal(tmp_path), []
    fake_cvars(u, ran, refuse, start, floor)
    out = pin_with(u)
    assert ran == PIN_COMMANDS  # the others are still pinned
    assert out["error"] == f"not pinned: {name}"
    assert ("warning", f"VUCKFIELD SCREEN_PERCENTAGE {json.dumps(out)}") in u.logs


def test_a_pin_that_raises_is_recorded_not_raised(tmp_path):
    u = fake_unreal(tmp_path)
    u.SystemLibrary.get_console_variable_float_value = lambda name: 1.0

    def execute(world, cmd):
        raise RuntimeError("no console")

    u.SystemLibrary.execute_console_command = execute
    assert pin_with(u) == {"error": "RuntimeError: no console"}
    assert ("warning", 'VUCKFIELD SCREEN_PERCENTAGE {"error": "RuntimeError: no console"}') in u.logs


def test_every_variable_that_did_not_take_the_pin_is_named(tmp_path):
    u, ran = fake_unreal(tmp_path), []
    fake_cvars(u, ran, refuse=("r.Editor.Viewport.ScreenPercentageMode.RealTime", "r.Editor.Viewport.ScreenPercentage"))
    assert pin_with(u)["error"] == ("not pinned: r.Editor.Viewport.ScreenPercentageMode.RealTime, "
                                    "r.Editor.Viewport.ScreenPercentage")


# build_headless.ps1's own baseline-keep block (#103, D128.1), read from the file and run with stubbed reporters: a
# full whose pin failed must not become baseline-full (the reviewer's harness, 2026-12-13)
PS_KEEP = r'''param([string]$Ps1, [string]$JsonPath, [int]$Diff)
$lines = Get-Content $Ps1
$start = ($lines | Select-String -SimpleMatch 'if ($plan.mode -eq "full" -and $tier -eq "full")').LineNumber
$end = ($lines | Select-String -SimpleMatch '} elseif ($plan.mode -eq "quick")').LineNumber
$block = ($lines[($start - 1)..($end - 2)] -join "`n") + "`n}"
$s = Get-Content $JsonPath -Raw | ConvertFrom-Json
$plan = [pscustomobject]@{ mode = "full"; commit = "abc1234" }
$tier = "full"; $vf = "C:\nowhere\Vuckfield"; $reporter = "shots_report.py"
$script:calls = @()
$py = { param([Parameter(ValueFromRemainingArguments = $true)] $a)
        $script:calls += ($a[1]); $global:LASTEXITCODE = $(if ($a[1] -eq "diff") { $Diff } else { 0 }) }
Invoke-Expression $block
Write-Host ("calls: {0}" -f ($script:calls -join ", "))
Invoke-Expression ($lines | Select-String -SimpleMatch 'screen percentage (was, pinned)').Line  # the run log's line
'''


@pytest.mark.skipif(shutil.which("powershell") is None and shutil.which("pwsh") is None, reason="no PowerShell")
@pytest.mark.parametrize("record, diff, calls, says", [
    ({"screen_percentage": {"r.Editor.Viewport.ScreenPercentage": [72.9, 100.0]}}, 0, "diff, keep", None),
    ({"screen_percentage": {"error": "not pinned: r.Editor.Viewport.ScreenPercentage"}}, 0, "diff",
     "baseline-full kept as it was: the screen percentage was not pinned (not pinned: r.Editor.Viewport.ScreenPercentage)"),
    ({"screen_percentage": {"error": "RuntimeError: no console"}}, 0, "diff", "was not pinned (RuntimeError: no console)"),
    ({"verdict": "PASS"}, 0, "diff, keep", None),  # a summary from before D128.1
    ({"screen_percentage": {"error": "x"}}, 1, "diff", "no diff report"),
])
def test_a_full_whose_pin_failed_keeps_the_baseline(tmp_path, record, diff, calls, says):
    harness, summary = tmp_path / "keep.ps1", tmp_path / "automation.json"
    harness.write_text(PS_KEEP, encoding="utf-8")
    summary.write_text(json.dumps(record), encoding="utf-8")
    shell = shutil.which("powershell") or shutil.which("pwsh")
    r = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness), "-Ps1",
                        str(ROOT / "unreal" / "Scripts" / "build_headless.ps1"), "-JsonPath", str(summary),
                        "-Diff", str(diff)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert f"calls: {calls}" in r.stdout
    assert (says is None and "WARNING" not in r.stdout) or (says is not None and says in r.stdout), r.stdout
    # the run log says what the shots were taken at, whenever the summary has it
    assert ('screen percentage (was, pinned): {"' in r.stdout) == ("screen_percentage" in record), r.stdout


def test_a_streamed_run_pins_before_its_befores(tmp_path):
    """Every tier (-Quick, -Full, -Changed) runs streamed: the pin comes before prestart's befores (reviewer, #128)."""
    u, callbacks = streamed_env(tmp_path)
    out = tmp_path / "Vuckfield"
    ran = []
    fake_cvars(u, ran)
    cams = [{"id": "c1", "location_cm": [1, 2, 3], "pitch": -5, "yaw": 10}]
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation._quiet = lambda: ran.append("quiet")

            def shoot_cameras(level, cameras, which, summary):
                ran.append(f"{which} {sorted(cameras)}")
                yield lambda: True

            automation._shoot_cameras = shoot_cameras
            automation.run(screenshots=True, walks=True,
                           stream={"cameras": {"7-x": {"befores": "shoot", "cameras": cams}}, "world_level": "uckfield"})
            out.mkdir(parents=True, exist_ok=True)
            (out / "go.json").write_text(json.dumps({"abort": "test"}))
            drive(u, callbacks, automation)
        finally:
            sys.path.remove(str(UE_PY))
    assert ran[:7] == PIN_COMMANDS + ["before ['7-x']"]
    summary = json.loads((out / "automation.json").read_text())
    assert summary["screen_percentage"]["r.Editor.Viewport.ScreenPercentageMode.RealTime"] == [1.0, 0.0]


def test_the_smoke_walk_is_the_first_stretch_of_a_walk(tmp_path):
    with mock.patch.dict(sys.modules, {"unreal": fake_unreal(tmp_path)}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(None)
        finally:
            sys.path.remove(str(UE_PY))
    route = {"id": "w", "length_m": 300.0, "points_cm": [[0, 0, 0], [10000, 0, 100], [10000, 20000, 300]]}
    smoke = automation._smoke_route(route, 150.0)
    assert smoke["id"] == "w" and smoke["length_m"] == 150.0 and smoke["smoke"]
    assert smoke["points_cm"] == [[0, 0, 0], [10000, 0, 100], [10000, 5000, 150.0]]
    assert automation._smoke_route(route, 1000.0)["points_cm"] == route["points_cm"]


def test_a_walk_failing_at_the_fast_pace_is_walked_again_at_the_tests_own(tmp_path):
    """#103: a full check walks at 5x first; at 3x (D47's test) a walk that failed fast is judged again."""
    u = fake_unreal(tmp_path)
    u.GameplayStatics = types.SimpleNamespace(
        get_player_controller=lambda w, i: types.SimpleNamespace(set_control_rotation=lambda r: None),
        set_global_time_dilation=lambda w, d: None, get_game_mode=lambda w: None)
    u.Vector2D = lambda *a: a
    pawn = types.SimpleNamespace(get_actor_location=lambda: Vec(0, 0, 0), call_method=lambda *a: None,
                                 get_class=lambda: types.SimpleNamespace(get_name=lambda: "BP_Walker_C"))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            tried = []

            def walk_once(world, pawn_, pc, route, speed, dilation, out):
                tried.append((route["id"], dilation))
                out.update({"id": route["id"], "ok": not (route["id"] == "snag" and dilation > 3), "reason": None,
                            "length_m": 1.0, "reached_m": 1.0, "max_off_route_m": 0.1, "real_s": 1, "dilation": dilation})
                yield lambda: True

            automation._walk_once = walk_once
            out = {}
            manifest = {"walks": [{"id": "fine"}, {"id": "snag"}]}
            for wait in automation._walk_routes("world", pawn, "world", manifest, out, "sprint", fast=5.0):
                assert wait()
        finally:
            sys.path.remove(str(UE_PY))
    assert tried == [("fine", 5.0), ("snag", 5.0), ("snag", 3.0)]
    fine, snag = out["walks"]
    assert fine["ok"] and fine["dilation"] == 5.0 and "fast_try" not in fine
    assert snag["ok"] and snag["dilation"] == 3.0 and snag["fast_try"]["ok"] is False


def test_a_streamed_run_whose_script_is_gone_calls_itself_off(tmp_path):
    """Review of #103: a script killed before go.json left the editor waiting 110 minutes."""
    u, callbacks = streamed_env(tmp_path)
    out = tmp_path / "Vuckfield"
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation._quiet = lambda: None
            alive = {"script": True}
            automation._alive = lambda pid: pid == 4242 and alive["script"]
            automation.run(screenshots=True, walks=True, stream={"cameras": {}}, parent=4242)
            drive(u, callbacks, automation, between=lambda i: alive.update(script=i < 5))
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((out / "automation.json").read_text())
    assert summary["verdict"] == "FAIL" and "process 4242" in summary["error"]


def test_preimporting_stops_between_files_once_go_is_there(tmp_path):
    u = fake_unreal(tmp_path)
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation._load_manifest = lambda region: MANIFEST
            imported = []
            automation._import_glb = lambda path, dest: imported.append(dest) or []
            go = {"there": False}
            for _ in automation._preimport("nursery-lane", stop=lambda: go["there"]):
                go["there"] = len(imported) >= 2
        finally:
            sys.path.remove(str(UE_PY))
    assert len(imported) == 2 < len(MANIFEST["files"])


def test_all_white_vertex_colours_are_not_colours_unreal_keeps(tmp_path):
    """Unreal reports a mesh whose colours are all white as having none; such a glb has nothing to lose."""
    ue = _import_ue(fake_unreal(tmp_path))

    def glb_colours(name, values):
        body = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(values)}],
                           "bufferViews": [{"buffer": 0, "byteLength": len(values)}],
                           "accessors": [{"bufferView": 0, "componentType": 5121, "normalized": True,
                                          "count": len(values) // 4, "type": "VEC4"}],
                           "meshes": [{"primitives": [{"attributes": {"COLOR_0": 0}}]}]}).encode()
        body += b" " * (-len(body) % 4)
        binary = bytes(values) + bytes(1) * (-len(values) % 4)
        path = tmp_path / name
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(body) + len(binary))
                         + struct.pack("<II", len(body), 0x4E4F534A) + body
                         + struct.pack("<II", len(binary), 0x004E4942) + binary)
        return str(path)

    assert ue._glb_has_colours(glb_colours("white.glb", [255] * 8)) is None
    assert ue._glb_has_colours(glb_colours("tinted.glb", [255, 200, 255, 255, 255, 255, 255, 255])) == "all"


# --- #128: the streaming diagnostic after the world shots ------------------------------------------------------------

# (case, the exception its failure reports): a shot that raises (two kinds), a shot's wait that raises (two kinds: run's
# tick calls waits outside the generator, where it would fail the run; Unreal's own errors are plain Exceptions, not
# OSErrors), the stats after the variable was set, setting it back, and a shot failing before setting back fails too
# (the first failure is the one reported)
STREAM_FAILS = [(None, None), ("again", "RuntimeError"), ("fully-loaded", "KeyError"),
                ("wait:again", "RuntimeError"), ("wait:fully-loaded", "PermissionError"), ("dump", "AttributeError"),
                ("restore", "could not set"), ("again+restore", "RuntimeError")]


@pytest.mark.parametrize("was", [0, 2])  # 0: the engine's default; 2: neither 0 nor 1, so a fixed reset would show
@pytest.mark.parametrize("fail, reported", STREAM_FAILS)
def test_the_stream_diagnostic_shoots_its_view_again_then_fully_loaded_and_sets_the_variable_back(
        tmp_path, fail, reported, was):
    """Shot as it stands, then with every used texture loaded in full, the pool's state logged around each; whatever
    fails, nothing escapes (not even from a wait, driven as run's tick drives it), the failure is reported, and the
    variable is as it was by the time the diagnostic ends."""
    u = fake_unreal(tmp_path)
    cvars, commands, taken = {}, [], []

    def execute(world, cmd):
        commands.append(cmd)
        if cmd == "DumpTextureStreamingStats" and fail == "dump" and len(commands) > 2:
            raise AttributeError("no streaming manager")
        name, _, value = cmd.partition(" ")
        if value and int(value) == was and fail and fail.endswith("restore"):
            raise RuntimeError("could not set")
        if value:
            cvars[name] = int(value)

    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            cvar = automation.STREAM_CVAR
            cvars[cvar] = was
            u.SystemLibrary.execute_console_command = execute
            u.SystemLibrary.get_console_variable_int_value = lambda name: cvars[name]

            def take(ues, location_cm, rotation, path, found, settle=None):
                name = Path(path).stem.split("--")[-1]
                taken.append((name, location_cm, rotation, settle, cvars[cvar], Path(path).parent.name))
                if fail in (name, f"{name}+restore"):
                    raise {"again": RuntimeError, "fully-loaded": KeyError}[name]("no screenshot")
                if fail == f"wait:{name}":
                    def held(kind={"again": RuntimeError, "fully-loaded": PermissionError}[name]):
                        raise kind("the screenshot task or its PNG failed")
                    yield held
                found["file"] = path
                yield lambda: True

            automation._take = take
            view = {"id": automation.STREAM_VIEW, "location_cm": [1, 2, 3],
                    "rotation_deg": {"pitch": -30, "yaw": 90, "roll": 0}}
            summary = {}
            steps = automation._stream_diagnostic([{"id": "v1"}, view], summary)
            for wait in steps:  # as run's tick does: each wait called until it is done
                if not any(wait() for _ in range(100)):
                    pytest.fail("a wait never done")
        finally:
            sys.path.remove(str(UE_PY))
    out = summary["stream_128"]
    assert commands[-1] == f"{cvar} {was}"  # set back last, whatever happened, before the diagnostic ended
    assert out["view"] == automation.STREAM_VIEW and out["cvar_was"] == was
    forced = fail not in ("again", "wait:again", "again+restore")
    assert out["cvar_forced"] == (1 if forced else None)
    if fail and fail.endswith("restore"):
        assert out["cvar_after"] is None and cvars[cvar] == (1 if forced else was)
    else:
        assert out["cvar_after"] == was and cvars[cvar] == was
    expect = [("again", [1, 2, 3], (-30, 90, 0), None, was, "stream-128"),  # the world's own settle (_take's default)
              ("fully-loaded", [1, 2, 3], (-30, 90, 0), None, 1, "stream-128")]
    if fail is None:
        assert out["error"] is None
        assert taken == expect
        assert sorted(out["shots"]) == ["again", "fully-loaded"] and all(out["shots"].values())
        # the pool's state before each shot's move and as each shot saw it
        dump = "DumpTextureStreamingStats"
        assert commands == [dump, dump, f"{cvar} 1", dump, dump, f"{cvar} {was}"]
        return
    assert out["error"] and reported in out["error"]
    assert any(level == "warning" and "STREAM-128" in m for level, m in u.logs)
    if fail in ("again", "wait:again", "again+restore"):
        assert taken == expect[:1] and out["shots"] == {}
    elif fail in ("fully-loaded", "wait:fully-loaded"):
        assert taken == expect and list(out["shots"]) == ["again"]
    elif fail == "dump":  # the stats after the variable was set: never shot fully loaded, and still set back
        assert taken == expect[:1] and list(out["shots"]) == ["again"]
    else:  # restore: both shots taken, only setting back failed
        assert taken == expect and sorted(out["shots"]) == ["again", "fully-loaded"]


def test_the_stream_diagnostic_comes_after_the_world_shots_and_before_any_walk_with_no_cameras_due(tmp_path):
    """A full run with no camera file due and a region walk: the diagnostic still runs, on the world level its shots
    left, before the region's walk and the world's."""
    u, _ = streamed_env(tmp_path)
    events = []
    world = {"world": "uckfield", "viewpoints": [{"id": "v1"}], "walks": [{"id": "w"}]}
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            automation._after = lambda seconds: (lambda: True)
            automation.build_level = lambda region: "PASS"
            automation.build_world = lambda: "PASS"
            automation._world_manifest = lambda: world
            automation._load_manifest = lambda region: {"walks": [{"id": "rw"}], "viewpoints": [{"id": "rv"}]}

            def shoot(level, name, vps, out_, fresh=True, keep=frozenset(), settle=None):
                events.append(("shoot", name))
                out_["screenshots"] = []
                yield lambda: True

            def walk_level(level, region, m, out_, pace="sprint", fast=None):
                events.append(("walk", region))
                out_["walks"] = []
                yield lambda: True

            def stream_diagnostic(vps, summary):
                events.append(("stream-128", [v["id"] for v in vps]))
                yield lambda: True

            def no_cameras(*a):
                pytest.fail("no camera file is due")

            automation._shoot, automation._walk_level = shoot, walk_level
            automation._stream_diagnostic, automation._shoot_cameras = stream_diagnostic, no_cameras
            for wait in automation._steps(["b"], True, True, {"regions": {}}, mode="full"):
                assert wait()
        finally:
            sys.path.remove(str(UE_PY))
    assert events == [("shoot", "b"), ("shoot", "world"), ("stream-128", ["v1"]), ("walk", "b"), ("walk", "world")]


def test_the_stream_diagnostic_does_nothing_where_its_view_is_not_shot(tmp_path):
    u = fake_unreal(tmp_path)
    u.SystemLibrary.execute_console_command = lambda world, cmd: pytest.fail(f"ran {cmd}")
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            automation = load_automation(u)
            summary = {}
            assert list(automation._stream_diagnostic([{"id": "v1"}], summary)) == []
        finally:
            sys.path.remove(str(UE_PY))
    assert summary == {}


# --- D159.3: water solid to the grass's rays alone; the terrain's lightmap UVs past its grass channel ---------------------

def _wading_water(manifest):
    """The fixture with a water file as the pipeline exports one (no collision for the walker), lying where the
    terrain lies (the fake measures a file by its key's bounds, the terrain's for one the fixture has not)."""
    m = json.loads(json.dumps(manifest))
    water = {**m["files"]["terrain"], "file": "water.glb", "collision": False, "untextured": True,
             "triangles": 0}  # the fake imports a file by the module fixture's count: none for water
    water.pop("grass", None)
    m["files"]["water"] = water
    return m


def _placing(ue, manifest, fault=None):
    """setup for run_world: the regions' manifest, and every placed actor kept by label; fault(label, actor) may
    break one as it is placed."""
    ue._load_manifest = lambda region_id: manifest
    placed, spawn = {}, ue._spawn

    def spawned(actors, cls_or_mesh, label, folder, location=None, rotation=None):
        a = spawn(actors, cls_or_mesh, label, folder, location, rotation)
        placed[label] = a
        if fault:
            fault(label, a)
        return a
    ue._spawn = spawned
    return placed


def test_water_stops_the_grass_rays_and_not_the_walker_or_any_trace(tmp_path):
    got = {}
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0], [155000.0, -40000.0, 0.0]],
                                   setup=lambda ue: got.setdefault("placed", _placing(ue, _wading_water(MANIFEST))))
    assert verdict == "PASS", report.get("summary")
    placed = got["placed"]
    for rid in ("r0", "r1"):
        assert report["regions"][rid]["queries_alone"] == {"water": 0}
        water = placed[f"{rid}/water_0"].static_mesh_component
        # an object query for WorldStatic meets it (the graph's rays); no trace channel does, the walker's included
        assert (water.collision, water.object_type) == ("query", "world_static")
        assert water.responses == {"*": "ignore"}
        terrain = placed[f"{rid}/terrain_0"].static_mesh_component
        assert (terrain.collision, terrain.responses) == ("query_and_physics", {"*": "block"})  # untouched
        # #185: the saved level loaded again registers each component; the water keeps what was set, not its mesh's
        for a in placed.values():
            if hasattr(a, "static_mesh_component"):
                a.static_mesh_component.register()
        assert (water.collision, water.object_type, water.responses) == ("query", "world_static", {"*": "ignore"})
        assert (terrain.collision, terrain.responses) == ("query_and_physics", {"*": "block"})


def test_a_water_left_on_its_mesh_profile_blocks_the_walker_once_loaded_again():
    """The fake models #185 as the engine does: without the importer's let-go, a set state is lost at a register."""
    comp = FakeComponent()
    comp.set_collision_enabled("none")
    assert comp.collision == "none"
    comp.register()
    assert comp.collision == "query_and_physics"


@pytest.mark.parametrize("broken", ["collision", "object_type", "responses", "pawn", "visibility",
                                    "use_default_collision"])  # the mesh's profile kept: lost at the next load (#185)
def test_water_left_blocking_or_unqueried_fails_the_build(tmp_path, broken):
    def fault(label, actor):
        if "/water_" in label:
            comp = actor.static_mesh_component
            comp.ignore = ("responses" if broken in ("pawn", "visibility") else broken,)  # the engine refused it
            if broken == "object_type":
                comp.object_type = "world_dynamic"  # a type the graph's rays do not ask for
            if broken == "collision":
                comp.collision = "none"  # as built before D159.3: the rays pass through
            if broken in ("pawn", "visibility"):  # one channel left blocking: the walker stopped, or traces
                comp.responses = {"*": "ignore", broken: "block"}
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]],
                                   setup=lambda ue: _placing(ue, _wading_water(MANIFEST), fault))
    assert verdict == "FAIL"
    assert report["regions"]["r0"]["queries_alone"] == {"water": 1}


def test_the_terrain_reports_its_uv_channels_and_keeps_the_grass_past_the_lightmap(tmp_path):
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]])
    assert verdict == "PASS", report.get("summary")
    # only the file with a grass channel; the lightmap index as the editor reads it, reported (D159.3)
    assert report["regions"]["r0"]["uv_sets"] == {"terrain": [[2, 2, 1]]}


@pytest.mark.parametrize("prop, want", [
    ("dst_lightmap_index", [[2, 1, 1]]),  # lightmap UVs built over the grass
    ("uv_channels", [[1, 2, 1]]),         # the grass channel dropped on import
])
def test_a_terrain_whose_lightmap_uvs_take_its_grass_channel_fails_the_build(tmp_path, prop, want):
    def setup(ue):
        imp = ue._import_glb

        def reimported(path, dest):  # a reimport keeps the old settings (InterchangeStaticMeshFactory.cpp)
            meshes = imp(path, dest)
            if dest.endswith("/terrain"):
                for mesh in meshes:
                    if prop == "dst_lightmap_index":
                        mesh.build.props[prop] = 1
                    else:
                        setattr(mesh, prop, 1)
            return meshes
        ue._import_glb = reimported
    verdict, report, _ = run_world(tmp_path, [[0.0, 0.0, 0.0]], setup=setup)
    assert verdict == "FAIL"
    assert report["regions"]["r0"]["uv_sets"] == {"terrain": want}


def _instancing(tmp_path, fail=None):
    """vuckfield_ue under a fake unreal whose actors take an instanced mesh component as the editor adds one
    (SubobjectDataSubsystem); returns (ue, the components made)."""
    u = fake_unreal(tmp_path)
    made = []

    class Ism:
        def __init__(self):  # as the editor adds one: BlockAll, in the distance fields
            self.props, self.collision, self.mesh = {"affect_distance_field_lighting": True}, "query_and_physics", None

        def set_static_mesh(self, mesh):
            self.mesh = mesh

        def set_collision_enabled(self, value):
            self.collision = value

        def set_editor_property(self, name, value):
            self.props[name] = value

        def get_editor_property(self, name):
            return self.props[name]

    def add(params):
        assert (params.parent_handle, params.new_class) == ("root", "ism")
        if fail:
            return "handle", fail
        made.append(Ism())
        return "handle", ""
    u.SubobjectDataSubsystem, u.InstancedStaticMeshComponent = "sds", "ism"
    u.get_engine_subsystem = lambda cls: types.SimpleNamespace(
        k2_gather_subobject_data_for_instance=lambda holder: ["root"], add_new_subobject=add)
    u.SubobjectDataBlueprintFunctionLibrary = types.SimpleNamespace(
        get_data=lambda handle: handle, get_object=lambda data: made[-1] if made else None)
    u.AddNewSubobjectParams = lambda **kw: types.SimpleNamespace(**kw)
    return _import_ue(u), made


@pytest.mark.parametrize("collide, collision, in_distance_fields", [
    (True, "query_and_physics", True),  # a trunk, a car's body: blocks like everything else
    (False, "none", False),             # a crown of cards, a tyre: the walker passes; no opaque blob for Lumen
])
def test_an_instanced_mesh_collides_and_stands_in_the_distance_fields_only_when_asked(
        tmp_path, collide, collision, in_distance_fields):
    ue, made = _instancing(tmp_path)
    comp = ue._instanced("holder", "mesh", collide)
    assert made == [comp] and comp.mesh == "mesh"
    assert comp.collision == collision
    assert comp.get_editor_property("affect_distance_field_lighting") is in_distance_fields


def test_an_instanced_mesh_the_editor_will_not_add_is_an_error(tmp_path):
    ue, _ = _instancing(tmp_path, fail="no such class")
    with pytest.raises(RuntimeError, match="no such class"):
        ue._instanced("holder", "mesh", True)


@pytest.mark.parametrize("state", [
    ("query", "world_static", "block", "ignore"),   # as devtools' traces leave the water: visibility only
    ("none", "world_dynamic", "ignore", "block"),
    ("query_and_physics", "world_static", "overlap", "ignore"),
])
def test_a_collision_state_put_back_reads_back_the_same(tmp_path, state):
    """query_state and set_query_state: what the tools save and put back (devtools, the experiment's water), each part
    to its own channel, visibility and the walker's pawn apart."""
    ue = _import_ue(fake_unreal(tmp_path))
    comp = FakeComponent()
    ue.set_query_state(comp, state)
    assert ue.query_state(comp) == state
