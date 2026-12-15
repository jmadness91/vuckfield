"""Editor-side import: build/regions/<id> -> /Game/Vuckfield level.

Run from the Vuckfield menu, or in the Output Log (Python):
    import vuckfield_ue; vuckfield_ue.build_level("nursery-lane")

Idempotent: re-running replaces the region's assets and actors.
"""
import datetime
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import traceback

import unreal

from . import materials, parked, place, player, verify, water

MANIFEST_VERSION = 2
CONTENT_ROOT = "/Game/Vuckfield"
ACTOR_FOLDER = "Vuckfield"
CAMERA_HEIGHT_CM = 2500.0  # editor viewport starts 25 m above the region's start_view landmark
PLAYER_START_LIFT_CM = 100.0  # PlayerStart above the road surface: the walker's capsule half-height plus a bit
# Auto-exposure range (EV100; DefaultEngine.ini extends the luminance range). Unclamped, standing under a
# tree's dark crown pushed exposure so far up that sunlit grass rendered white (seen by the river).
EXPOSURE_EV100 = (1.0, 3.0)
GROUND_BOUNCE = (0.16, 0.18, 0.12)  # linear: sunlit grass and paving bouncing light back up
# Sky light: measured on river-uck, shaded crowns median luminance 15 at 1.0, 31 at 2.0 (sunlit grass 141 -> 149).
SKY_INTENSITY = 2.0
FOLIAGE_MATERIAL = f"{CONTENT_ROOT}/Materials/M_Foliage"
SURROUND_CONTENT = f"{CONTENT_ROOT}/World/surround"
SURROUND_VERSION = 3  # pipeline/vuckfield/surround.py: rings with holes and skirts, under the regions' aprons
SUBSURFACE_TINT = (0.7, 1.0, 0.45)  # sunlight through a leaf comes out a yellower green than the leaf
SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")  # a commit id, SHA-1 or SHA-256, as git's files hold it


def _full(path):
    # FPaths can return paths relative to the engine Binaries dir; make them absolute in UE terms.
    return os.path.abspath(unreal.Paths.convert_relative_path_to_full(path))


def _repo_root():
    return os.path.abspath(os.path.join(_full(unreal.Paths.project_dir()), os.pardir))


def _regions_build_dir():
    return os.path.join(_repo_root(), "build", "regions")


def _commit():
    """The commit the repository is at (short), "+" when files git tracks have changed: what a level was built from
    (its stamp and report, which the dev tools' overlay reads, #168). An editor that cannot run git (none on its
    PATH) reads HEAD from the repository's files instead, with no "+": only git can tell. None if neither can."""
    try:
        def git(*args):
            # --no-optional-locks: `status` never takes the index lock from a git command running beside it
            return subprocess.run(["git", "--no-optional-locks", "-C", _repo_root(), *args], capture_output=True,
                                  text=True, timeout=20,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        head = git("rev-parse", "--short", "HEAD")
        if not head.returncode:
            dirty = git("status", "--porcelain", "--untracked-files=no").stdout.strip()
            return head.stdout.strip() + ("+" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        pass
    sha = _git_head(_repo_root())
    return sha[:7] if sha else None


def _git_head(root):
    """HEAD's commit read from the repository's own files: a checkout's .git folder, or a worktree's .git file naming
    its folder (absolute or relative), whose branches live in the common one (a loose ref, else packed-refs; a
    symbolic ref followed). None if it cannot be read, or what it reads is no commit (an unborn branch, a reftable)."""
    try:
        dot = os.path.join(root, ".git")
        if os.path.isfile(dot):
            with open(dot, encoding="utf-8") as f:
                gitdir = os.path.normpath(os.path.join(root, f.read().split("gitdir:", 1)[1].strip()))
        else:
            gitdir = dot
        common = gitdir
        if os.path.isfile(os.path.join(gitdir, "commondir")):
            with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as f:
                common = os.path.normpath(os.path.join(gitdir, f.read().strip()))
        with open(os.path.join(gitdir, "HEAD"), encoding="utf-8") as f:
            value = f.read().strip()
        for _ in range(5):  # HEAD -> a branch -> (a symbolic ref's) branch ...
            if not value.startswith("ref:"):
                break
            ref, value = value[4:].strip(), ""
            for d in (gitdir, common):
                p = os.path.join(d, *ref.split("/"))
                if os.path.isfile(p):
                    with open(p, encoding="utf-8") as f:
                        value = f.read().strip()
                    break
            else:
                with open(os.path.join(common, "packed-refs"), encoding="utf-8") as f:
                    value = next((parts[0] for parts in map(str.split, f) if len(parts) == 2 and parts[1] == ref), "")
        if SHA.match(value):
            return value
    except (OSError, IndexError):
        pass
    return None


def _stamp_build(actors, data):
    """The level's own record of its build, for the dev tools' overlay (#168, D168.2): an actor tagged place.BUILD_TAG,
    `commit=` and `built=` (the report's). The level carries it into every Play, so a screenshot names its build
    whatever has happened to Saved/'s reports since. Returns the tags read back."""
    a = _spawn(actors, unreal.Actor, "VuckfieldBuild", "Environment")
    a.set_editor_property("tags", place.build_tags(data.get("commit"), data["started"]))
    return [str(t) for t in a.get_editor_property("tags")]


def available_regions():
    d = _regions_build_dir()
    if not os.path.isdir(d):
        return []
    return sorted(r for r in os.listdir(d) if os.path.isfile(os.path.join(d, r, "manifest.json")))


def _asset_name(region_id):
    return region_id.replace("-", "_")


def _load_manifest(region_id):
    path = os.path.join(_regions_build_dir(), region_id, "manifest.json")
    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)
    if manifest.get("manifest_version") != MANIFEST_VERSION:
        raise RuntimeError(f"{path}: manifest_version {manifest.get('manifest_version')} != {MANIFEST_VERSION}; "
                           "update vuckfield_ue or rebuild the region")
    return manifest


def _import_folder(path, dest):
    """Import each distinct file into its own folder (dest/<content hash>): re-importing over the previous
    build's assets left materials pointing at stale textures. Old folders are removed by _remove_stale."""
    with open(path, "rb") as f:
        digest = hashlib.sha1(f.read()).hexdigest()[:10]
    return f"{dest}/{digest}"


def _remove_stale(dest_root, keep):
    """Best effort: delete what earlier builds imported under dest_root - other hash folders, and assets
    the old in-place imports left directly in it. Unreal refuses while something still references them."""
    lib = unreal.EditorAssetLibrary
    removed = []
    for item in lib.list_assets(dest_root, recursive=False, include_folder=True):
        path = item.rstrip("/")
        if path.split("/")[-1].split(".")[0] == keep:
            continue
        if lib.does_directory_exist(path):
            ok = lib.delete_directory(path)
        else:
            ok = lib.delete_asset(path)
        if ok:
            removed.append(path)
    return removed


# D149.1: a check's run leaves earlier import folders where they are, and check_plan.py prune deletes them on disk once
# the run is recorded and the editor has exited (0.6 s for every region's imports; in the editor 25-33 s a buildings
# folder, 12.3 of 18ef948's 17.8 min of levels + world). Set by automation for a check_plan.py plan; the menu's builds
# (and anything else) still delete them here, and the surround's (build_world) are deleted here always.
STALE_IMPORTS = {"defer": False}


def _cleanup_imports(manifest, src, content):
    if STALE_IMPORTS["defer"]:
        return {"removed": 0, "deferred": True}
    removed = []
    for key, info in manifest["files"].items():
        root = f"{content}/{key}"
        removed += _remove_stale(root, _import_folder(os.path.join(src, info["file"]), root).split("/")[-1])
    for key, info in manifest.get("trees", {}).get("prototypes", {}).items():
        root = f"{content}/trees/{key}"
        removed += _remove_stale(root, _import_folder(os.path.join(src, info["file"]), root).split("/")[-1])
    return {"removed": len(removed)}


# A file's import folder is named by its content (_import_folder). The meshes an import put there are kept by folder:
# those this editor session imported (the world level reuses what the region levels just imported), and REUSE, those a
# passing check made with the same Unreal side (check_plan.py's plan, D47). Such a file is placed from its meshes, not
# imported again. Never by listing the folder: an older import of the same file may have left other meshes there.
IMPORTED = {}  # content folder -> object paths of its meshes, this session
REUSE = {}
FROM_RECORD = set()  # folders this session placed from REUSE (a passing run's), not imported (#103: a full plan drops them)
IMPORTS = {"imported": 0, "reused": 0}


def _load_meshes(paths):
    """The meshes at `paths`, or [] if any is gone or is not a static mesh."""
    lib = unreal.EditorAssetLibrary
    if not paths or not all(lib.does_asset_exist(p) for p in paths):
        return []
    meshes = [lib.load_asset(p) for p in paths]
    return meshes if all(isinstance(m, unreal.StaticMesh) for m in meshes) else []


def _import_glb(path, dest):
    dest = _import_folder(path, dest)
    meshes = _load_meshes(IMPORTED.get(dest) or REUSE.get(dest))
    if meshes:
        if dest not in IMPORTED:
            FROM_RECORD.add(dest)
        IMPORTED[dest] = [m.get_path_name() for m in meshes]
        IMPORTS["reused"] += 1
        return meshes
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", path)
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    # Only what THIS import produced; listing the folder would also pick up stale meshes from
    # earlier builds and spawn them again.
    meshes = [o for o in task.get_objects() if isinstance(o, unreal.StaticMesh)]
    if not meshes:
        raise RuntimeError(f"importing {path} produced no static meshes (check the Output Log)")
    IMPORTED[dest] = [m.get_path_name() for m in meshes]
    FROM_RECORD.discard(dest)
    IMPORTS["imported"] += 1
    return meshes


def _open_or_create_level(level_path):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist(level_path):
        if not les.load_level(level_path):
            raise RuntimeError(f"could not load level {level_path}")
        for a in actors.get_all_level_actors():
            if str(a.get_folder_path()).startswith(ACTOR_FOLDER):
                actors.destroy_actor(a)
    elif not les.new_level(level_path):
        raise RuntimeError(f"could not create level {level_path}")
    return les, actors


def _prepare_mesh(mesh, wide=False):
    """Draw and collide with exactly the triangles the pipeline made, textured as the pipeline mapped them.

    Nanite off: UE 5.8 enables it on import, and this project renders at SM5, where Nanite meshes draw
    their fallback - town-centre's 650,000-triangle terrain became 1,046 triangles, burying roads and
    walls. Collision is cooked from that same LOD0, so it was wrong too.
    Full-precision UVs (#102): Interchange stores UVs as float16 by default. Region UVs run to ~800 tiles, where
    float16 steps by 0.5 of a tile (paving joints up to 45 cm off), and the surround's ran past float16's range.
    wide (verify.wide_files, the surround): no distance field at all (resolution scale 0). Such meshes are kept
    out of distance-field lighting (#29, D36), so theirs was never used, and each build of it took seconds.
    Complex-as-simple: the default simple collision is one hull around the whole file - for terrain it
    fills the valleys, and all of a region's buildings import as one mesh, so their hull is an invisible
    lid over the town (both found by the in-editor checks)."""
    changed = False
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    build = sms.get_lod_build_settings(mesh, 0)  # a copy: set back below
    rebuild = False
    if not build.get_editor_property("use_full_precision_u_vs"):
        build.set_editor_property("use_full_precision_u_vs", True)
        rebuild = True
    if wide and build.get_editor_property("distance_field_resolution_scale") != 0.0:
        build.set_editor_property("distance_field_resolution_scale", 0.0)
        rebuild = True
    nanite = mesh.get_editor_property("nanite_settings")
    if nanite.get_editor_property("enabled"):
        nanite.set_editor_property("enabled", False)
        if rebuild:  # set without a rebuild: set_lod_build_settings below rebuilds once for both
            sms.set_nanite_settings(mesh, nanite, apply_changes=False)
        else:
            mesh.set_editor_property("nanite_settings", nanite)  # PostEditChange rebuilds the mesh at full detail
        changed = True
    if rebuild:
        sms.set_lod_build_settings(mesh, 0, build)  # PostEditChange: one rebuild
        changed = True
    body = mesh.get_editor_property("body_setup")
    complex_as_simple = unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE
    if body.get_editor_property("collision_trace_flag") != complex_as_simple:
        body.set_editor_property("collision_trace_flag", complex_as_simple)
        changed = True
    if changed:  # a reused import (D47) was prepared when it was made: not saved again
        unreal.EditorAssetLibrary.save_loaded_asset(mesh)


def _half_precision_uvs(meshes):
    """How many of the meshes still store UVs as float16 (read back from LOD0's build settings: 0 expected, #102)."""
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    return sum(1 for m in meshes if not sms.get_lod_build_settings(m, 0).get_editor_property("use_full_precision_u_vs"))


def _colours_lost(meshes, path):
    """How many of the meshes lack the vertex colours (COLOR_0) their glb gives (the textures lane tints ground with
    them; M_Default multiplies base colour by them): 0 expected. A glb without COLOR_0 has nothing to lose; one with
    them on every primitive, every mesh must have them. One coloured in part (roads.glb since D127.1: the tarmac, not
    the paving) is checked mesh by mesh (#138): Interchange names each imported mesh after its glTF mesh / node (the
    pipeline names both `<Prefix>_<i>`, build.py), so each coloured glTF mesh's own import must have them. If the
    names do not match (a one-mesh glb is imported under its file's name), by count: the meshes lacking colours may
    not outnumber the glb's primitives without them, nor be all."""
    rows = _glb_mesh_colours(path)  # the glb read once (west-park's roads.glb is 15 MB)
    coloured_prims, prims = sum(n for _, n, _ in rows), sum(total for _, _, total in rows)
    if not coloured_prims:
        return 0
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    lacking = [m for m in meshes if not sms.has_vertex_colors(m)]
    if coloured_prims == prims:  # every primitive coloured: every mesh must be
        return len(lacking)
    coloured = {name for name, n, total in rows if n}
    if None not in coloured and coloured <= {m.get_name() for m in meshes}:
        lost = {m.get_name() for m in lacking}
        return sum(1 for name in coloured if name in lost)
    return max(int(len(lacking) == len(meshes) > 0), len(lacking) - sum(total - n for _, n, total in rows))


def _save_level(les):
    if not les.save_current_level():
        raise RuntimeError("save_current_level returned False")


def _spawn(actors, cls_or_mesh, label, folder, location=None, rotation=None):
    location = location or unreal.Vector(0, 0, 0)
    rotation = rotation or unreal.Rotator(0, 0, 0)
    if isinstance(cls_or_mesh, unreal.StaticMesh):
        a = actors.spawn_actor_from_object(cls_or_mesh, location, rotation)
    else:
        a = actors.spawn_actor_from_class(cls_or_mesh, location, rotation)
    a.set_actor_label(label)
    a.set_folder_path(f"{ACTOR_FOLDER}/{folder}")
    return a


def _spawn_environment(actors):
    sun = _spawn(actors, unreal.DirectionalLight, "Sun", "Environment",
                 rotation=unreal.Rotator(roll=0, pitch=-35, yaw=-140))
    sun.light_component.set_editor_property("atmosphere_sun_light", True)
    # Fully dynamic (Lumen; shadow maps, not virtual ones: those need SM6, D176.1). The default, Stationary,
    # expects baked lighting and stamps "Preview" across every shadow until it is built (seen in the first
    # automated screenshots).
    sun.light_component.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    sun.light_component.set_editor_property("intensity", 10.0)
    _spawn(actors, unreal.SkyAtmosphere, "SkyAtmosphere", "Environment")
    sky = _spawn(actors, unreal.SkyLight, "SkyLight", "Environment")
    sky.light_component.set_editor_property("real_time_capture", True)
    sky.light_component.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    sky.light_component.set_editor_property("intensity", SKY_INTENSITY)
    # Light from below is the ground's bounce, not black: without it every downward face (leaves under a crown,
    # eaves, bridge undersides) gets neither sun nor sky and renders near-black (#0024).
    sky.light_component.set_editor_property("lower_hemisphere_is_black", True)
    sky.light_component.set_editor_property("lower_hemisphere_color", unreal.LinearColor(*GROUND_BOUNCE, 1.0))
    # No height fog (D55, #38): its default colour drew a dark band below the horizon from the air. The sky
    # atmosphere's own haze stays. The actor stays too, at density 0, so experiment.ps1's prop:HeightFog still works.
    fog = _spawn(actors, unreal.ExponentialHeightFog, "HeightFog", "Environment")
    fog.get_editor_property("root_component").set_editor_property("fog_density", 0.0)
    ppv = _spawn(actors, unreal.PostProcessVolume, "Exposure", "Environment")
    ppv.set_editor_property("unbound", True)
    settings = ppv.get_editor_property("settings")
    for which, value in zip(("min", "max"), EXPOSURE_EV100):
        settings.set_editor_property(f"override_auto_exposure_{which}_brightness", True)
        settings.set_editor_property(f"auto_exposure_{which}_brightness", value)
    ppv.set_editor_property("settings", settings)


class _Report:
    """Records every step so a failed or odd build can be diagnosed from one file."""

    def __init__(self, region_id):
        self.data = {
            "region": region_id,
            "engine_version": unreal.SystemLibrary.get_engine_version(),
            "started": datetime.datetime.now().isoformat(timespec="seconds"),
            "commit": _commit(),
            "steps": [],
            "verdict": "FAIL",
        }

    def step(self, name, fn, fatal=False):
        try:
            result = fn()
            self.data["steps"].append({"step": name, "ok": True})
            return result
        except Exception as exc:  # noqa: BLE001 - every failure must land in the report
            self.data["steps"].append({"step": name, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                                       "traceback": traceback.format_exc()})
            unreal.log_error(f"Vuckfield: step '{name}' failed: {exc}")
            if fatal:
                raise
            return None

    def write(self):
        out_dir = os.path.join(_full(unreal.Paths.project_saved_dir()), "Vuckfield")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"report_{self.data['region']}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        return path


def build_level(region_id):
    """Import a region, build its level, verify the result and write Saved/Vuckfield/report_<id>.json."""
    report = _Report(region_id)
    try:
        _build(region_id, report)
    except Exception:  # noqa: BLE001 - fatal step already recorded; still write the report
        pass
    finally:
        path = report.write()
        line = report.data.get("summary", f"VUCKFIELD BUILD {region_id}: FAIL - see report")
        (unreal.log if report.data["verdict"] == "PASS" else unreal.log_error)(line)
        unreal.log(f"Vuckfield: report written to {path}")
    return report.data["verdict"]


def _build(region_id, report):
    manifest = report.step("load manifest", lambda: _load_manifest(region_id), fatal=True)
    report.data["player"] = report.step("walking player assets", player.ensure_player)
    src = os.path.join(_regions_build_dir(), region_id)
    content = _region_content(region_id)
    level_path = f"{CONTENT_ROOT}/Maps/L_{_asset_name(region_id)}"
    report.data["level"] = level_path

    with unreal.ScopedSlowTask(len(manifest["files"]) + 4, f"Building {manifest['name']}") as task:
        task.make_dialog(False)  # no Cancel: a half-built level is worse than waiting
        les, actors = report.step("open or create level", lambda: _open_or_create_level(level_path), fatal=True)
        placed = _place_region(manifest, src, content, actors, report, task=task)

        task.enter_progress_frame(1, "Lighting")
        report.step("lighting", lambda: _spawn_environment(actors))
        report.data["build_stamp"] = report.step("build stamp", lambda: _stamp_build(actors, report.data))

        task.enter_progress_frame(1, "Camera")
        report.step("camera and player start",
                    lambda: _place_start(actors, placed["spawned"], manifest.get("start_view"), manifest.get("player_start")))

        task.enter_progress_frame(1, "Verifying")
        ground = report.step("ground under street viewpoints", lambda: _ground_checks(manifest))
        report.data["ground"] = ground
        result = report.step("verify", lambda: _verify_region(manifest, placed, ground, [0.0, 0.0, 0.0], report.data))
        if result:
            report.data.update(result)
            report.data["summary"] = verify.summary_line(region_id, result)

        task.enter_progress_frame(1, "Saving")
        report.step("save level", lambda: _save_level(les))
        report.data["stale_imports"] = report.step("remove earlier imports", lambda: _cleanup_imports(manifest, src, content))

    # Decided last, so a failure in any step (including the save) overrides a passing geometry check.
    _decide(report, region_id)
    unreal.log(f"Vuckfield: built {level_path} from {src}")


def _region_content(region_id):
    return f"{CONTENT_ROOT}/Regions/{_asset_name(region_id)}"


def _decide(report, name):
    failed_steps = [s["step"] for s in report.data["steps"] if not s["ok"]]
    if failed_steps:
        report.data["verdict"] = "FAIL"
        report.data["summary"] = f"VUCKFIELD BUILD {name}: FAIL - steps failed: {'; '.join(failed_steps)}"


def _place_region(manifest, src, content, actors, report, offset=(0.0, 0.0, 0.0), prefix="", task=None):
    """Import a region's files and place them `offset` cm from the level origin (0 in its own level;
    its BNG delta from the world origin in the joined world). Returns what the verifier needs."""
    location = unreal.Vector(*offset)
    spawned, imported, materials, triangles, distance_fields = {}, {}, {}, {}, {}
    uvs, colours, waters, queries_alone, uv_sets = {}, {}, {}, {}, {}
    wide = verify.wide_files(manifest)
    for key, info in manifest["files"].items():
        if task:
            task.enter_progress_frame(1, f"Importing {info['file']}")
        path = os.path.join(src, info["file"])
        meshes = report.step(f"{prefix}import {info['file']}", lambda: _import_glb(path, f"{content}/{key}"))
        if not meshes:
            continue
        imported[key] = [m.get_path_name() for m in meshes]
        materials[key] = report.step(f"{prefix}materials {key}", lambda: _measure_materials(meshes, _glb_maps(path)))
        report.step(f"{prefix}{key} full detail and collision", lambda: [_prepare_mesh(m, key in wide) for m in meshes])
        triangles[key] = report.step(f"{prefix}count {key} triangles", lambda: sum(m.get_num_triangles(0) for m in meshes))
        uvs[key] = report.step(f"{prefix}{key} UV precision", lambda: _half_precision_uvs(meshes))
        colours[key] = report.step(f"{prefix}{key} vertex colours", lambda: _colours_lost(meshes, path))
        if info.get("flow"):  # water flowing along its vertex colours (D156.2): drawn with M_Water (D156.3)
            waters[key] = report.step(f"{prefix}{key} on M_Water", lambda: water.use_water(meshes, info["flow"]))
        folder = prefix + ("Landmarks" if key.startswith("landmark_") else key.capitalize())
        placed = report.step(f"{prefix}place {key}", lambda: [
            _spawn(actors, m, f"{prefix}{key}_{i}", folder, location=location) for i, m in enumerate(meshes)])
        if placed and not info.get("collision", True):  # e.g. water: walk on the river bed, not the surface
            queries_alone[key] = report.step(f"{prefix}{key} solid to queries alone",
                                             lambda: _solid_to_queries_all(placed))
        if info.get("grass"):  # D159.1's channel: the lightmap UVs Interchange makes must come after it (D159.3)
            uv_sets[key] = report.step(f"{prefix}{key} UV channels", lambda: _uv_channels(meshes))
        if placed and key in wide:  # a region-wide mesh's distance field is too coarse to light with (#29, verify.py)
            distance_fields[key] = report.step(f"{prefix}{key} out of distance-field lighting",
                                               lambda: _no_distance_field_lighting(placed))
        if placed:
            spawned[key] = placed
    trees = None
    if manifest.get("trees"):
        trees = report.step(f"{prefix}trees", lambda: _place_trees(manifest["trees"], src, content, actors, offset, prefix))
    cars = None
    if (manifest.get("cars") or {}).get("count"):  # #157: after the ground they stand on and the trunks
        cars = report.step(f"{prefix}cars", lambda: _place_cars(manifest["cars"], src, actors, offset, prefix))
    return {"spawned": spawned, "imported": imported, "materials": materials, "triangles": triangles, "trees": trees,
            "cars": cars, "distance_fields": distance_fields, "half_uvs": uvs, "colours_lost": colours,
            "water": waters, "queries_alone": queries_alone, "uv_sets": uv_sets}


def solid_to_queries(comp):
    """A mesh the walker passes through (water: the walker wades the river bed) that object queries still meet (D159.3):
    the grass graph's rays, which ask for WorldStatic objects, stop at it, so no grass grows under it; every trace
    channel (the pawn's moves, the camera, visibility traces) passes through, as with no collision. An object query
    reads a shape's object type alone, never its responses (Chaos CollisionFilterData.cpp, ObjectTypeNarrowFilter).
    First the mesh's own profile is let go of (#185): a StaticMeshActor's component uses its mesh's (BlockAll) while
    use_default_collision is set, as AStaticMeshActor sets it, and takes it back at every register, a level's load
    included (UStaticMeshComponent::UpdateCollisionFromStaticMesh), so a saved level's river blocked the walker."""
    comp.set_editor_property("use_default_collision", False)
    comp.set_collision_object_type(unreal.CollisionChannel.ECC_WORLD_STATIC)
    comp.set_collision_response_to_all_channels(unreal.CollisionResponseType.ECR_IGNORE)
    comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_ONLY)


def query_state(comp):
    """(collision enabled, object type, response to visibility, response to the pawn): what solid_to_queries sets and
    the tools' traces change and put back."""
    ch = unreal.CollisionChannel
    return (comp.get_collision_enabled(), comp.get_collision_object_type(),
            comp.get_collision_response_to_channel(ch.ECC_VISIBILITY), comp.get_collision_response_to_channel(ch.ECC_PAWN))


def set_query_state(comp, state):
    enabled, object_type, visibility, pawn = state
    ch = unreal.CollisionChannel
    comp.set_collision_response_to_channel(ch.ECC_VISIBILITY, visibility)
    comp.set_collision_response_to_channel(ch.ECC_PAWN, pawn)
    comp.set_collision_object_type(object_type)
    comp.set_collision_enabled(enabled)


def _solid_to_queries_all(placed):
    """solid_to_queries on each actor's mesh; returns how many are not so read back (0 expected)."""
    for a in placed:
        solid_to_queries(a.static_mesh_component)
    return sum(1 for a in placed if not solid_to_queries_alone(a.static_mesh_component))


def solid_to_queries_alone(comp):
    """Whether the component is as solid_to_queries leaves it (read back), its mesh's profile let go of (#185)."""
    return (comp.get_editor_property("use_default_collision") is False
            and query_state(comp) == (unreal.CollisionEnabled.QUERY_ONLY, unreal.CollisionChannel.ECC_WORLD_STATIC,
                                      unreal.CollisionResponseType.ECR_IGNORE, unreal.CollisionResponseType.ECR_IGNORE))


def _uv_channels(meshes):
    """[[UV channels, the channel lightmap UVs are built into, lightmap coordinate index]] of each mesh's LOD0, read
    back (D159.3). The first counts the source mesh's own UV sets (UStaticMesh::GetNumUVChannels reads the mesh
    description; the lightmap UVs are made only in the build's copy of it)."""
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    return [[sms.get_num_uv_channels(m, 0), sms.get_lod_build_settings(m, 0).get_editor_property("dst_lightmap_index"),
             m.get_editor_property("light_map_coordinate_index")] for m in meshes]


def _no_distance_field_lighting(placed):
    """Take the actors out of distance-field lighting; returns how many still affect it (read back: 0 expected)."""
    for a in placed:
        a.static_mesh_component.set_editor_property("affect_distance_field_lighting", False)
    return sum(1 for a in placed if a.static_mesh_component.get_editor_property("affect_distance_field_lighting"))


def _verify_region(manifest, placed, ground, offset, data):
    """Measure where the region's actors landed (minus its offset) and check them against its manifest."""
    measured = {}
    for key, lst in placed["spawned"].items():
        m = _measure(lst)
        m["centre"] = [c - o for c, o in zip(m["centre"], offset)]
        measured[key] = m
    data["measured_bounds_cm"] = measured
    data["imported_meshes"] = placed["imported"]
    data["materials"] = placed["materials"]
    data["triangles"] = placed["triangles"]
    if placed["trees"] is not None:
        data["trees"] = placed["trees"]
    if placed["cars"] is not None:
        data["cars"] = placed["cars"]
    data["distance_fields"] = placed["distance_fields"]
    data["half_uvs"], data["colours_lost"] = placed["half_uvs"], placed["colours_lost"]
    data["water"] = placed["water"]
    data["queries_alone"], data["uv_sets"] = placed["queries_alone"], placed["uv_sets"]
    return verify.evaluate(manifest, measured, {k: m for k, m in placed["materials"].items() if m is not None}, ground,
                           {k: n for k, n in placed["triangles"].items() if n is not None}, placed["trees"],
                           {k: n for k, n in placed["distance_fields"].items() if n is not None},
                           half_uvs=placed["half_uvs"], colours_lost=placed["colours_lost"], water=placed["water"],
                           cars=placed["cars"] or {}, queries_alone=placed["queries_alone"],
                           uv_sets=placed["uv_sets"])


def _world_manifest():
    path = os.path.join(_repo_root(), "build", "world", "manifest.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def world_level_path(world_id):
    return f"{CONTENT_ROOT}/Maps/L_{_asset_name(world_id)}"


def build_world():
    """Every region at its offset in one level (L_<world>), each verified in place; Play starts there.
    Writes Saved/Vuckfield/report_world.json."""
    report = _Report("world")
    try:
        _build_world(report)
    except Exception:  # noqa: BLE001 - fatal step already recorded; still write the report
        pass
    finally:
        path = report.write()
        line = report.data.get("summary", "VUCKFIELD BUILD world: FAIL - see report")
        (unreal.log if report.data["verdict"] == "PASS" else unreal.log_error)(line)
        unreal.log(f"Vuckfield: report written to {path}")
    return report.data["verdict"]


def _build_world(report):
    wm = report.step("load world manifest", _world_manifest, fatal=True)
    report.data["player"] = report.step("walking player assets", player.ensure_player)
    level_path = world_level_path(wm["world"])
    report.data["level"] = level_path
    with unreal.ScopedSlowTask(len(wm["regions"]) + 4, f"Building {wm['name']}") as task:
        task.make_dialog(False)
        les, actors = report.step("open or create level", lambda: _open_or_create_level(level_path), fatal=True)
        report.data["regions"] = {}
        verdicts = []
        for region in wm["regions"]:
            rid, offset = region["id"], region["offset_cm"]
            task.enter_progress_frame(1, f"Placing {region['name']}")
            manifest = report.step(f"{rid}: load manifest", lambda: _load_manifest(rid))
            if not manifest:
                verdicts.append(False)
                continue
            src = os.path.join(_regions_build_dir(), rid)
            placed = _place_region(manifest, src, _region_content(rid), actors, report, offset, prefix=f"{rid}/")
            out = report.data["regions"][rid] = {"offset_cm": offset}
            ground = out["ground"] = report.step(f"{rid}: ground under street viewpoints",
                                                 lambda: _ground_checks(manifest, offset))
            result = report.step(f"{rid}: verify", lambda: _verify_region(manifest, placed, ground, offset, out))
            if result:
                out.update({k: result[k] for k in ("verdict", "checks")})
                verdicts.append(result["verdict"] == "PASS")
            else:
                verdicts.append(False)
        task.enter_progress_frame(1, "Surround")
        report.data["surround"] = report.step("surround", lambda: _place_surround(actors, wm))
        task.enter_progress_frame(1, "Lighting")
        report.step("lighting", lambda: _spawn_environment(actors))
        report.data["build_stamp"] = report.step("build stamp", lambda: _stamp_build(actors, report.data))
        task.enter_progress_frame(1, "Player start")
        report.step("player start", lambda: _place_world_start(actors, wm.get("player_start")))
        task.enter_progress_frame(1, "Saving")
        report.step("save level", lambda: _save_level(les))
        if report.data["surround"]:
            report.step("remove earlier surround imports", lambda: _remove_stale(
                SURROUND_CONTENT, _import_folder(report.data["surround"]["file"], SURROUND_CONTENT).split("/")[-1]))
    report.data["verdict"] = "PASS" if verdicts and all(verdicts) else "FAIL"
    failed = [r for r, v in zip((r["id"] for r in wm["regions"]), verdicts) if not v]
    report.data["summary"] = (f"VUCKFIELD BUILD world: PASS - {len(verdicts)} regions in place" if not failed
                              else f"VUCKFIELD BUILD world: FAIL - regions failed: {', '.join(failed)}")
    _decide(report, "world")
    unreal.log(f"Vuckfield: built {level_path}")


def _place_world_start(actors, player_start):
    if not player_start:
        raise RuntimeError("world manifest has no player_start")
    x, y, z = player_start["location_cm"]
    rot = unreal.Rotator(roll=0, pitch=0, yaw=player_start["yaw_deg"])
    _spawn(actors, unreal.PlayerStart, "PlayerStart", "Gameplay",
           location=unreal.Vector(x, y, z + PLAYER_START_LIFT_CM), rotation=rot)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(
        unreal.Vector(x, y, z + CAMERA_HEIGHT_CM), unreal.Rotator(roll=0, pitch=-15, yaw=player_start["yaw_deg"]))


def _place_surround(actors, wm):
    """The coarse ground round the world (#17) from build/world/surround.json, if `python -m vuckfield surround`
    made one (build_headless.ps1 does): without it the sky's empty lower half shows past the world's edge and reads
    as sea. The pipeline leaves a hole where the regions are and keeps it under their aprons (D37). No distance-field
    lighting (a mesh 30 km across gets a voxel every few hundred metres, the over-occlusion of #29) and no shadows
    (it lies under the world and far off)."""
    path = os.path.join(_repo_root(), "build", "world", "surround.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        info = json.load(f)
    made_for = (info.get("surround_version"), info.get("regions"), info.get("origin_bng"))
    world_is = (SURROUND_VERSION, [r["id"] for r in wm["regions"]], wm.get("origin_bng"))
    if made_for != world_is:  # e.g. a region added since: the old surround would cover it at full height
        raise RuntimeError(f"surround.json (version, regions, origin) {made_for} does not fit the world {world_is}: "
                           "python -m vuckfield surround")
    src = os.path.join(os.path.dirname(path), info["file"])
    meshes = _import_glb(src, SURROUND_CONTENT)
    for m in meshes:
        _prepare_mesh(m, wide=True)
    if _half_precision_uvs(meshes):  # its UVs run to ~2,500 tiles (from the world origin): float16 draws one colour
        raise RuntimeError(f"surround: {_half_precision_uvs(meshes)} of {len(meshes)} meshes keep float16 UVs (#102)")
    placed = [_spawn(actors, m, f"surround_{i}", "Surround") for i, m in enumerate(meshes)]
    for a in placed:
        comp = a.static_mesh_component
        comp.set_editor_property("affect_distance_field_lighting", False)
        comp.set_editor_property("cast_shadow", False)
    triangles = sum(m.get_num_triangles(0) for m in meshes)
    if abs(triangles - info["triangles"]) > verify.MAX_TRIANGLE_LOSS * info["triangles"]:
        raise RuntimeError(f"surround: {triangles} triangles in Unreal, {info['triangles']} in {info['file']}")
    return {"file": src, "triangles": triangles, "rings": [r["cell_m"] for r in info["rings"]], "actors": len(placed)}


def _instanced(holder, mesh, collide):
    """An instanced mesh component of `mesh` added to the actor holder. Colliding ones block like everything else;
    the others (tree crowns, cars' tyres) do not, and are out of distance-field lighting."""
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    root = sds.k2_gather_subobject_data_for_instance(holder)[0]
    handle, fail = sds.add_new_subobject(unreal.AddNewSubobjectParams(
        parent_handle=root, new_class=unreal.InstancedStaticMeshComponent))
    comp = lib.get_object(lib.get_data(handle))
    if comp is None:
        raise RuntimeError(f"could not add an instanced mesh component: {fail}")
    comp.set_static_mesh(mesh)
    comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS if collide
                               else unreal.CollisionEnabled.NO_COLLISION)
    if not collide:
        # A crown of cards has a solid distance field: Lumen and sky occlusion then see each crown as an opaque
        # blob, and everything inside it went black (median luminance 2 -> 15 with this off, river-uck).
        comp.set_editor_property("affect_distance_field_lighting", False)
    return comp


def _ground_z(x, y, z_from, z_to):
    """The first blocking hit's z (cm) on the line from (x, y, z_from) down to z_to (simple collision, as the walker
    meets it), or None."""
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    hit = unreal.SystemLibrary.line_trace_single(
        world, unreal.Vector(x, y, z_from), unreal.Vector(x, y, z_to),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
    fields = hit.to_tuple() if hit is not None else None
    return z_from - fields[3] if fields and fields[0] else None


def _place_cars(cars, src, actors, offset=(0.0, 0.0, 0.0), prefix=""):
    """The region's parked cars (#157) as stand-ins (parked.py), after the ground they stand on is placed."""
    return parked.place(cars, src, actors, offset, prefix, _spawn, _instanced, _ground_z)


def _place_trees(trees, src, content, actors, offset=(0.0, 0.0, 0.0), prefix=""):
    """One 'Trees' actor with an instanced mesh per prototype (trunk; crown variants), one instance per
    LIDAR tree, scaled (crown radius, crown radius, height). Trunks collide like everything else; crowns
    do not, so the walker passes under them. Returns counts for the verifier."""
    protos = {}
    for key, info in trees["prototypes"].items():
        (mesh,) = _import_glb(os.path.join(src, info["file"]), f"{content}/trees/{key}")
        _prepare_mesh(mesh)
        if key.startswith("crown_"):
            _use_foliage(mesh, key)
        protos[key] = mesh
    with open(os.path.join(src, trees["file"]), encoding="utf-8") as f:
        rows = json.load(f)["trees"]

    holder = _spawn(actors, unreal.Actor, f"{prefix}Trees", f"{prefix}Trees")

    def component(mesh, collide):
        return _instanced(holder, mesh, collide)

    def transform(row):
        x, y, z, h, r, _, yaw = row
        x, y, z = x + offset[0], y + offset[1], z + offset[2]
        return unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(roll=0, pitch=0, yaw=yaw),
                                unreal.Vector(r, r, h))

    counts = {"expected": len(rows),
              "foliage": sum(1 for k, m in protos.items() if k.startswith("crown_") and _on_foliage(m)),
              "half_uvs": _half_precision_uvs(list(protos.values()))}
    trunk = component(protos["trunk"], True)
    trunk.add_instances([transform(t) for t in rows], False, True)
    counts["trunk"] = trunk.get_instance_count()
    for key in sorted(k for k in protos if k.startswith("crown_")):
        variant = int(key.split("_")[1])
        comp = component(protos[key], False)
        comp.add_instances([transform(t) for t in rows if t[5] == variant], False, True)
        counts[key] = comp.get_instance_count()
        counts["no_distance_field"] = counts.get("no_distance_field", 0) + int(
            not comp.get_editor_property("affect_distance_field_lighting"))
    return counts


def _foliage_material():
    """The master material for tree crowns, built here in Python (no hand-made asset): masked and two-sided like
    the glTF one, but with the Two Sided Foliage shading model, so sunlight passes through leaves and a crown
    seen from below shows green instead of near-black (#0024; the default-lit glTF material left 73-97 % of
    under-crown pixels below 25/255). Rebuilt every run, so a change here always lands."""
    lib, mel = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    if lib.does_asset_exist(FOLIAGE_MATERIAL):
        mat = lib.load_asset(FOLIAGE_MATERIAL)
        materials.clear(mat, mel)  # one delete_all leaves about half the last build's nodes (#175)
    else:
        folder, name = FOLIAGE_MATERIAL.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material,
                                                                       unreal.MaterialFactoryNew())
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 0)
    tex.set_editor_property("parameter_name", "LeafTexture")
    tex.set_editor_property("texture", unreal.load_asset("/Engine/EngineResources/DefaultTexture"))
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -700, 320)
    tint.set_editor_property("constant", unreal.LinearColor(*SUBSURFACE_TINT, 1.0))
    through = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -350, 320)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -350, 160)
    rough.set_editor_property("r", 0.85)
    mel.connect_material_property(tex, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(tex, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    mel.connect_material_expressions(tex, "RGB", through, "A")
    mel.connect_material_expressions(tint, "", through, "B")
    mel.connect_material_property(through, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    lib.save_asset(FOLIAGE_MATERIAL)
    return mat


_FOLIAGE = []  # the master, built once per editor session


def _use_foliage(mesh, key):
    """Put a crown on an instance of the foliage master carrying the leaf/needle texture glTF brought in."""
    lib, mel = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    if not _FOLIAGE:
        _FOLIAGE.append(_foliage_material())
    imported = mesh.get_editor_property("static_materials")[0].get_editor_property("material_interface")
    if _on_foliage(mesh):  # re-used import: already switched
        return
    tex = mel.get_material_instance_texture_parameter_value(imported, "BaseColorTexture")
    if tex is None:
        raise RuntimeError(f"{key}: imported crown material has no BaseColorTexture")
    folder = mesh.get_path_name().rsplit("/", 1)[0]
    path = f"{folder}/MI_{key}_foliage"
    mi = (lib.load_asset(path) if lib.does_asset_exist(path) else
          unreal.AssetToolsHelpers.get_asset_tools().create_asset(f"MI_{key}_foliage", folder,
                                                                   unreal.MaterialInstanceConstant,
                                                                   unreal.MaterialInstanceConstantFactoryNew()))
    mi.set_editor_property("parent", _FOLIAGE[0])
    mel.set_material_instance_texture_parameter_value(mi, "LeafTexture", tex)
    mel.update_material_instance(mi)
    lib.save_asset(path)
    mesh.set_material(0, mi)
    lib.save_loaded_asset(mesh)


def _on_foliage(mesh):
    mi = mesh.get_editor_property("static_materials")[0].get_editor_property("material_interface")
    parent = mi.get_editor_property("parent") if isinstance(mi, unreal.MaterialInstance) else None
    return parent is not None and parent.get_path_name().split(".")[0] == FOLIAGE_MATERIAL


# A glb material's texture slots, by the material instance parameter Interchange's glTF import sets for each
# (UE 5.8 InterchangeGLTFMaterial.cpp; M_Default has "<parameter>_TilingMethod" for each too).
GLTF_MAPS = {"baseColorTexture": "BaseColorTexture", "metallicRoughnessTexture": "MetallicRoughnessTexture",
             "normalTexture": "NormalTexture", "occlusionTexture": "OcclusionTexture"}
# glTF sampler wrap -> Interchange's TilingMethod (0 repeat, 1 clamp, 2 mirror); glTF's default is REPEAT.
GLTF_WRAP = {10497: 0, 33071: 1, 33648: 2}


def _glb_json(path, binary=False):
    """A glb's JSON chunk (and its binary chunk, if asked), or None (no file, not a glb)."""
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        magic, _, _, json_len, json_type = struct.unpack("<4sIIII", f.read(20))
        if magic != b"glTF" or json_type != 0x4E4F534A:
            return None
        doc = json.loads(f.read(json_len))
        if not binary:
            return doc
        head = f.read(8)
        return doc, (f.read(struct.unpack("<I", head[:4])[0]) if len(head) == 8 else b"")


def _white(doc, data, index):
    """Is every value of a colour accessor 1 (white)? Unreal reports a mesh whose colours are all white as having
    none (StaticMeshEditorSubsystem.has_vertex_colors), so such a primitive cannot be checked and changes nothing."""
    try:
        a = doc["accessors"][index]
        view = doc["bufferViews"][a["bufferView"]]
    except (KeyError, IndexError, TypeError):  # unreadable: count it as coloured, so the check still looks
        return False
    size = {5121: 1, 5123: 2, 5126: 4}.get(a["componentType"])
    width = {"VEC3": 3, "VEC4": 4}.get(a["type"])
    if not size or not width or view.get("byteStride", size * width) != size * width:
        return False
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    raw = data[start:start + a["count"] * width * size]
    if size == 4:
        return all(v == 1.0 for v in struct.unpack(f"<{len(raw) // 4}f", raw))
    return raw == bytes([255]) * len(raw)


def _glb_mesh_colours(path):
    """[(glTF mesh name or None, its primitives with vertex colours (COLOR_0) that are not all white, its primitives)]
    for each of the glb's meshes; [] if it cannot be read."""
    got = _glb_json(path, binary=True)
    if not got:
        return []
    doc, data = got
    rows = []
    for m in doc.get("meshes", []):
        prims = m.get("primitives", [])
        rows.append((m.get("name"), sum(1 for p in prims if "COLOR_0" in p.get("attributes", {})
                                        and not _white(doc, data, p["attributes"]["COLOR_0"])), len(prims)))
    return rows


def _glb_has_colours(path):
    """"all" if every primitive of the glb has vertex colours (COLOR_0) that are not all white, "some", or None."""
    rows = _glb_mesh_colours(path)
    coloured, prims = sum(n for _, n, _ in rows), sum(total for _, _, total in rows)
    return None if not coloured else "all" if coloured == prims else "some"


def _glb_maps(path):
    """{material name: {parameter: (image name, (u, v) tiling)}} for each of a glb's materials with a texture.
    A name that cannot be followed fails the check rather than passing unseen: an unnamed image is "" (Interchange
    names those by position) and an unnamed material "#<index>" (no Unreal material is called that)."""
    doc = _glb_json(path)
    if doc is None:
        return {}
    out = {}
    for i, mat in enumerate(doc.get("materials", [])):
        refs = {**mat, **mat.get("pbrMetallicRoughness", {})}
        maps = {}
        for key, param in GLTF_MAPS.items():
            if refs.get(key) is None:
                continue
            tex = doc["textures"][refs[key]["index"]]
            source = tex.get("source")
            # Interchange names the texture asset after the glTF texture, else its image (GLTFAsset.cpp)
            image = tex.get("name") or ((doc["images"][source].get("name") or "") if source is not None else "")
            sampler = doc["samplers"][tex["sampler"]] if "sampler" in tex else {}
            maps[param] = (image, tuple(GLTF_WRAP.get(sampler.get(w, 10497), 0) for w in ("wrapS", "wrapT")))
        if maps:
            out[mat.get("name") or f"#{i}"] = maps
    return out


def _measure_materials(meshes, maps=None):
    """Material slots of one file's meshes: how many show a texture imported with it, how many fell
    back to an engine material (a glb material Interchange did not bring in), how many textured
    materials M_x do not show their own texture T_x (the pipeline names images after materials; not asked of one
    whose glb material has no base colour map, such as water's normal-only M_water, #156), and, from the
    glb's own materials (`maps`, _glb_maps's):
    - "unmapped": a normal, metallic-roughness or occlusion map (the textures lane's T_x_N, T_x_ORM) that the
      Unreal material does not sample or does not hold in that map's parameter, or a glb material with one that
      no slot is named after (renamed or truncated on import: not followed, so not vouched for);
    - "untiled": a map whose Interchange TilingMethod is not its glb sampler's wrap (a mirrored facade, D70,
      would seam every repeat).
    trimesh writes only the materials some mesh uses, so each should have a slot. "problems" names the first few."""
    mel = unreal.MaterialEditingLibrary
    maps = maps or {}
    slots = textured = default = mismatched = unmapped = untiled = 0
    seen, problems = set(), []
    for mesh in meshes:
        for slot in mesh.get_editor_property("static_materials"):
            mi = slot.get_editor_property("material_interface")
            slots += 1
            if mi is None or not mi.get_path_name().startswith(CONTENT_ROOT):
                default += 1
                continue
            ours = [t.get_name() for t in mel.get_material_used_textures(mi) if t.get_path_name().startswith(CONTENT_ROOT)]
            name = mi.get_name()
            seen.add(name)
            if ours:
                textured += 1
                # M_x shows T_x where it has a base colour map; one the glb gives only other maps (M_water's T_water_N,
                # #156) is held to those under "unmapped". A material the glb does not name is still asked for T_x.
                wants_base = name not in maps or "BaseColorTexture" in maps[name]
                if name.startswith("M_") and wants_base and "T_" + name[2:] not in ours:
                    mismatched += 1
            lost = []  # sampled (used textures) and in its own slot (one ORM image fills two)
            for p, (image, _) in maps.get(name, {}).items():
                if p != "BaseColorTexture":
                    set_to = mel.get_material_instance_texture_parameter_value(mi, p)
                    if image not in ours or set_to is None or set_to.get_name() != image:
                        lost.append(f"{image or '(unnamed image)'} as {p}")
            if lost:
                unmapped += 1
                problems.append(f"{name} does not use {', '.join(lost)}")
            for p, (_, want) in maps.get(name, {}).items():
                c = mel.get_material_instance_vector_parameter_value(mi, f"{p}_TilingMethod")
                got = (round(c.r), round(c.g))
                if got != want:
                    untiled += 1
                    problems.append(f"{name} {p} tiling {got}, glb {want}")
                    break
    for name in sorted(set(maps) - seen):
        if set(maps[name]) - {"BaseColorTexture"}:
            unmapped += 1
            problems.append(f"{name}: no material of that name")
        if any(want != (0, 0) for _, want in maps[name].values()):
            untiled += 1
            problems.append(f"{name}: no material of that name to tile")
    return {"slots": slots, "textured": textured, "default": default, "mismatched": mismatched, "unmapped": unmapped,
            "untiled": untiled, "problems": problems[:8]}


def _ground_checks(manifest, offset=(0.0, 0.0, 0.0)):
    """Trace straight down from each street-level viewpoint (simple collision, as a walking character
    would) and record how far below the eye the first blocking hit is. offset: the region's place in a
    world level."""
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    out = []
    for vp in manifest.get("viewpoints", []):
        if not vp.get("street_level"):
            continue
        x, y, z = (c + o for c, o in zip(vp["location_cm"], offset))
        hit = unreal.SystemLibrary.line_trace_single(
            world, unreal.Vector(x, y, z), unreal.Vector(x, y, z - 5000.0),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
        fields = hit.to_tuple() if hit is not None else None
        blocking = bool(fields and fields[0])
        actor = fields[9] if blocking else None
        out.append({"id": vp["id"], "hit": blocking, "eye_m": vp["eye_m"],
                    "distance_m": round(fields[3] / 100.0, 3) if blocking else 0.0,
                    "actor": actor.get_actor_label() if actor else None})
    return out


def _measure(actor_list):
    """Combined world-space AABB of actors, as {"centre": [x, y, z], "extent": [x, y, z]} in cm."""
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for a in actor_list:
        origin, extent = a.get_actor_bounds(False)
        for i, (o, e) in enumerate(((origin.x, extent.x), (origin.y, extent.y), (origin.z, extent.z))):
            lo[i], hi[i] = min(lo[i], o - e), max(hi[i], o + e)
    return {"centre": [(l + h) / 2 for l, h in zip(lo, hi)], "extent": [(h - l) / 2 for l, h in zip(lo, hi)]}


def _bounds_centre(actor_list):
    c = _measure(actor_list)["centre"]
    return unreal.Vector(c[0], c[1], c[2])


def _place_start(actors, spawned, start_view=None, player_start=None):
    """Start above the region's `start_view` landmark looking toward its `look_at` one; without a
    start_view (or if a landmark failed to import), above the terrain centre looking north."""
    start_view = start_view or {}
    start_key = f"landmark_{start_view.get('from')}"
    target_key = f"landmark_{start_view.get('look_at')}"
    if start_key in spawned:
        start = _bounds_centre(spawned[start_key])
    else:
        start = _bounds_centre(spawned["terrain"])
    start = unreal.Vector(start.x, start.y, start.z + CAMERA_HEIGHT_CM)
    yaw = -90.0  # north is -Y
    pitch = -15.0
    if target_key in spawned:
        t = _bounds_centre(spawned[target_key])
        yaw = math.degrees(math.atan2(t.y - start.y, t.x - start.x))
    rot = unreal.Rotator(roll=0, pitch=pitch, yaw=yaw)
    if player_start:  # the walker spawns on the road, from the pipeline (routes.player_start)
        x, y, z = player_start["location_cm"]
        _spawn(actors, unreal.PlayerStart, "PlayerStart", "Gameplay",
               location=unreal.Vector(x, y, z + PLAYER_START_LIFT_CM),
               rotation=unreal.Rotator(roll=0, pitch=0, yaw=player_start["yaw_deg"]))
    else:
        _spawn(actors, unreal.PlayerStart, "PlayerStart", "Gameplay", location=start, rotation=rot)
    unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(start, rot)
