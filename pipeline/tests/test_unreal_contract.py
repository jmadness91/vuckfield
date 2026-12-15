"""The Unreal contract (tier 1 of the checks, #103): what the editor's checks would catch, predicted from the built glbs.

Runs on every push, without Unreal, in seconds: each glb is read once (its JSON and the accessors these tests need, no
trimesh) and summed up per primitive. What it predicts:
- placement (vuckfield_ue.verify, 25 cm): a file's manifest bounds are the box of the triangles it draws (57152eb);
- full detail (0.5 %): the manifest's triangle count is the glb's, and Unreal's degenerate-triangle pass would drop
  few of them;
- the map check (_measure_materials): every material and map named as the check follows them (M_x shows T_x, normal
  maps T_*_N, occlusion and metallic-roughness one T_*_ORM image), one wrap per material, images Unreal mips
  (power-of-two PNG or JPEG);
- UVs Unreal can hold (#102): finite and within UV_MAX tiles, where float32 still resolves ~1/1024 of a tile;
- normals: unit length wherever a triangle 1 mm high or more uses them, and no more than a few such triangles' corners
  facing against the triangle (a black line along a wall, #78), except on two-sided materials (leaf cards);
- vertex colours (COLOR_0, the textures lane's ground tints): within 0..1.
Skips when VUCKFIELD_TEST_BUILD=0 (docs-only pushes) and on a stale build/ (a pipeline input changed since it was
built). KNOWN lists faults already filed: each must still be there (strict), so a fix is noticed and its entry goes.
"""
from __future__ import annotations

import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

import regions
from vuckfield import inputs

ROOT = Path(__file__).resolve().parents[2]
WORLD = ROOT / "build" / "world"
INPUTS = ["pipeline/vuckfield", "pipeline/pyproject.toml", "regions", "world.json"]

BOUNDS_TOL_M = 0.011          # the manifest rounds bounds to 1 cm
MAX_TRIANGLE_LOSS = 0.005     # vuckfield_ue.verify.MAX_TRIANGLE_LOSS
SAME_POINT_M = 1e-6           # two corners this close: Unreal's degenerate pass drops the triangle
UV_MAX = 8192.0               # tiles; float32 resolves 2**-10 of a tile up to here
NORMAL_LENGTH_TOL = 1e-3
FLIPPED_DOT = -0.5            # a vertex normal this far against its triangle's own normal is flipped
FLIPPED_PER_10K = 2.0         # flipped corners allowed per 10,000 of a (file, material) on one-sided materials,
FLIPPED_MIN = 12              # or this many (four triangles), whichever is more
SLIVER_M = 1e-3               # a triangle thinner than 1 mm draws nothing, and its own normal is noise (#78)
NAME = re.compile(r"^[A-Za-z0-9_-]+$")  # what Interchange keeps as it is (it replaces . , space and the like)
MAPS = {"baseColorTexture": "", "normalTexture": "_N", "metallicRoughnessTexture": "_ORM", "occlusionTexture": "_ORM"}
REPEAT = 10497

# Faults already filed, as (region or "world", file, material, kind) -> the issue. Each must still occur (strict).
KNOWN: dict = {  # #104 (town-centre's platform wall UVs at 224,000 tiles) fixed by textures.compact_uv
}

needs_build = pytest.mark.skipif(os.environ.get("VUCKFIELD_TEST_BUILD", "1") == "0",
                                 reason="VUCKFIELD_TEST_BUILD=0: no fresh build/ to read")

# --- reading a glb ---------------------------------------------------------------------------------------------------

_spec = importlib.util.spec_from_file_location("glbs", ROOT / "unreal" / "Scripts" / "glbs.py")
glbs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(glbs)
read_glb, accessor, image_size = glbs.read_glb, glbs.accessor, glbs.image_size


@functools.lru_cache(maxsize=None)
def summary(path: Path) -> dict:
    """Everything the tests ask of one glb, read once: per primitive its material and measures; the materials' maps;
    the images' sizes."""
    doc, binary = read_glb(path)
    mats = doc.get("materials", [])
    prims, used_lo, used_hi = [], np.full(3, np.inf), np.full(3, -np.inf)
    for mesh in doc.get("meshes", []):
        for p in mesh["primitives"]:
            at = p["attributes"]
            pos = accessor(doc, binary, at["POSITION"]).astype(np.float64)
            idx = (accessor(doc, binary, p["indices"]).astype(np.int64) if "indices" in p
                   else np.arange(len(pos))).reshape(-1, 3)
            mat = mats[p["material"]] if "material" in p else {}
            out = {"material": mat.get("name"), "double_sided": bool(mat.get("doubleSided")), "triangles": len(idx),
                   "mode": p.get("mode", 4)}
            if len(idx):
                used = pos[np.unique(idx)]
                used_lo, used_hi = np.minimum(used_lo, used.min(0)), np.maximum(used_hi, used.max(0))
            T = pos[idx]
            same = lambda a, b: np.linalg.norm(T[:, a] - T[:, b], axis=1) < SAME_POINT_M  # noqa: E731
            out["degenerate"] = int((same(0, 1) | same(1, 2) | same(0, 2)).sum())
            uv = accessor(doc, binary, at["TEXCOORD_0"]) if "TEXCOORD_0" in at else None
            out["uv_max"] = float(np.abs(uv).max()) if uv is not None and len(uv) else 0.0
            out["uv_finite"] = bool(uv is None or np.isfinite(uv).all())
            if "NORMAL" in at:
                nrm = accessor(doc, binary, at["NORMAL"]).astype(np.float64)
                face = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
                area2 = np.linalg.norm(face, axis=1)
                longest = np.max([np.linalg.norm(T[:, a] - T[:, b], axis=1) for a, b in ((0, 1), (1, 2), (2, 0))], 0)
                real = area2 > SLIVER_M * np.maximum(longest, 1e-12)  # height = 2 area / longest side
                corners = idx[real]
                length = np.linalg.norm(nrm[np.unique(corners)], axis=1)
                out["normal_length_off"] = float(np.abs(length - 1).max()) if len(length) else 0.0
                unit = face[real] / area2[real, None]
                cn = nrm[corners]
                dot = np.einsum("tij,tj->ti", cn, unit) / np.maximum(np.linalg.norm(cn, axis=2), 1e-12)
                out["flipped"], out["corners"] = int((dot < FLIPPED_DOT).sum()), int(dot.size)
            else:
                out["normal_length_off"], out["flipped"], out["corners"] = None, 0, 0
            if "COLOR_0" in at:
                c = accessor(doc, binary, at["COLOR_0"]).astype(np.float64)
                out["colour_range"] = (float(c.min()), float(c.max())) if len(c) else (0.0, 1.0)
                out["colour_width"] = c.shape[1] if c.ndim == 2 else 1
            prims.append(out)
    textures, images, samplers = doc.get("textures", []), doc.get("images", []), doc.get("samplers", [])
    materials = []
    for i, m in enumerate(mats):
        refs = {**m, **m.get("pbrMetallicRoughness", {})}
        maps = {}
        for key in MAPS:
            if refs.get(key) is not None:
                tex = textures[refs[key]["index"]]
                src = tex.get("source")
                name = tex.get("name") or ((images[src].get("name") or "") if src is not None else "")
                s = samplers[tex["sampler"]] if "sampler" in tex else {}
                maps[key] = {"image": name, "source": src, "wrap": (s.get("wrapS", REPEAT), s.get("wrapT", REPEAT))}
        materials.append({"name": m.get("name"), "index": i, "maps": maps})
    sizes = []
    for i, im in enumerate(images):
        view = doc["bufferViews"][im["bufferView"]] if "bufferView" in im else None
        head = bytes(binary[view.get("byteOffset", 0): view.get("byteOffset", 0) + min(view["byteLength"], 65536)]) \
            if view else b""
        sizes.append({"name": im.get("name"), "index": i, "mime": im.get("mimeType"), "size": image_size(head)})
    return {"prims": prims, "materials": materials, "images": sizes,
            "drawn_box": None if not np.isfinite(used_lo).all() else (used_lo.tolist(), used_hi.tolist())}


# --- which builds ----------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def newest_input() -> float:
    """The newest modification time of anything a build reads from the repo. Git rewrites only the files a commit,
    checkout or rebase changes, so a build made after an edit is fresh until someone pulls new pipeline code."""
    newest = 0.0
    for rel in INPUTS:  # the surround's rule; regions are judged by their records (region_files)
        p = ROOT / rel
        files = [f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts] if p.is_dir() else [p]
        newest = max([newest] + [f.stat().st_mtime for f in files if f.exists()])
    return newest


def _stale(made: float) -> bool:
    return made + 1.0 < newest_input()  # a second's grace: filesystems round times


def _built_at(manifest: dict) -> float:
    from datetime import datetime
    return datetime.fromisoformat(manifest["built_at"]).timestamp()


def built_regions() -> list[str]:
    return sorted(p.parent.name for p in (ROOT / "build" / "regions").glob("*/manifest.json"))


@pytest.mark.parametrize("region_id", built_regions() or ["(none built)"])
def test_cars_json_gives_the_importer_every_field_it_reads_by_name(region_id):
    """#157 (D157.3, D157.4): a region's cars.json, where its manifest gives cars, has the columns the importer's
    stand-ins read by name (vuckfield_ue/parked.py: REQUIRED; buildings' stance all three or none), one row a car,
    every body and colour an index into the manifest's bodies and palette, every number finite."""
    if region_id == "(none built)" or not regions.built(region_id):
        pytest.skip("not built")
    m = regions.manifest(region_id)
    cars = m.get("cars") or {}
    if not cars.get("count"):
        pytest.skip(f"{region_id} draws no cars")
    why = inputs.stale(region_id)
    if why:
        pytest.skip(f"{region_id}: built from other inputs ({', '.join(why)}): python -m vuckfield build changed")
    spec = importlib.util.spec_from_file_location("parked_contract", ROOT / "unreal" / "Content" / "Python"
                                                  / "vuckfield_ue" / "parked.py")
    parked = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parked)
    doc = json.loads((regions.path(region_id) / cars["file"]).read_text(encoding="utf-8"))
    rows = parked.rows(doc)  # raises on a missing column or a stance in part
    assert len(rows) == cars["count"]
    assert all(set(parked.STANCE) <= set(r) for r in rows), "buildings' stance (D157.3) missing"
    for b in cars["bodies"]:  # the wheel points too (D157.6): the importer draws the tyres there, PROFILES only before
        assert {"name", "length_m", "width_m", "height_m", "half_wheelbase_m", "half_track_m"} <= set(b)
        assert 0 < b["half_wheelbase_m"] < b["length_m"] / 2 and 0 < b["half_track_m"] < b["width_m"] / 2, b
    assert all(len(p["srgb"]) == 3 for p in cars["palette"])
    for r in rows:
        assert 0 <= int(r["body"]) < len(cars["bodies"]) and 0 <= int(r["colour"]) < len(cars["palette"]), r
        assert all(np.isfinite(float(r[k])) for k in parked.REQUIRED + parked.STANCE), r


def region_files(region_id: str) -> list[tuple[str, Path, dict]]:
    """(file name, path, manifest entry) of every glb the region's manifest lists, trees' prototypes too; skips the
    test when the region is not built or its build is stale."""
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    m = regions.manifest(region_id)
    why = inputs.stale(region_id)  # what the build read against its inputs now (D108.2), not file times
    if why:
        pytest.skip(f"{region_id}: built from other inputs ({', '.join(why)}): python -m vuckfield build changed")
    folder = regions.path(region_id)
    out = [(f["file"], folder / f["file"], f) for f in m["files"].values() if f["file"].endswith(".glb")]
    out += [(p["file"], folder / p["file"], {}) for p in (m.get("trees") or {}).get("prototypes", {}).values()]
    return out


def world_files() -> list[tuple[str, Path, dict]]:
    info = WORLD / "surround.json"
    if not info.exists():
        pytest.skip("no surround built (python -m vuckfield surround)")
    glb = WORLD / json.loads(info.read_text())["file"]
    if _stale(glb.stat().st_mtime):
        pytest.skip("the surround is older than the pipeline's inputs (python -m vuckfield surround)")
    return [(glb.name, glb, {})]


PARTS = built_regions() + ["world"]


def files(part: str):
    return world_files() if part == "world" else region_files(part)


def judge(part: str, faults: dict, kinds: set[str]) -> None:
    """faults: {(file, material, kind): detail} of the kinds a test judges. Known ones (KNOWN) must still be there;
    no others may be."""
    known = {k[1:]: v for k, v in KNOWN.items() if k[0] == part and k[3] in kinds}
    new = {k: v for k, v in faults.items() if k not in known}
    gone = {k: v for k, v in known.items() if k not in faults}
    assert not new, f"{part}: {new}"
    assert not gone, f"{part}: fixed, so drop from KNOWN: {gone}"


# --- the contract ----------------------------------------------------------------------------------------------------

@needs_build
@pytest.mark.parametrize("part", [p for p in PARTS if p != "world"])
def test_each_file_draws_the_triangles_and_box_its_manifest_gives(part):
    """vuckfield_ue's placement check compares Unreal's bounds (what it draws) with bounds_local_m, 25 cm; and its
    full-detail check Unreal's LOD0 triangles with `triangles`, 0.5 %, after Unreal drops degenerate triangles."""
    for name, path, entry in files(part):
        s = summary(path)
        if "bounds_local_m" in entry and s["drawn_box"]:
            (x0, y0, z0), (x1, y1, z1) = s["drawn_box"]  # glTF: x east, y up, z south
            got = {"x_east": (x0, x1), "y_north": (-z1, -z0), "z": (y0, y1)}
            for axis, (lo, hi) in got.items():
                assert entry["bounds_local_m"][axis] == pytest.approx([lo, hi], abs=BOUNDS_TOL_M), (part, name, axis)
        tris = sum(p["triangles"] for p in s["prims"])
        if "triangles" in entry:
            assert tris == entry["triangles"], (part, name)
        assert all(p["mode"] == 4 for p in s["prims"]), (part, name, "triangles only")
        dropped = sum(p["degenerate"] for p in s["prims"])
        assert dropped <= MAX_TRIANGLE_LOSS * max(tris, 1), (part, name, f"{dropped} of {tris} degenerate")


@needs_build
@pytest.mark.parametrize("part", PARTS)
def test_materials_and_maps_are_named_as_the_map_check_follows_them(part):
    for name, path, _ in files(part):
        s = summary(path)
        mats = [m["name"] for m in s["materials"]]
        assert all(m and NAME.match(m) for m in mats), (part, name, mats)
        assert len(set(mats)) == len(mats), (part, name, "a material named twice")
        named = {}
        for im in s["images"]:
            assert im["name"] and NAME.match(im["name"]), (part, name, im)
            assert named.setdefault(im["name"], im["index"]) == im["index"], (part, name, f"two images {im['name']}")
        for m in s["materials"]:
            assert not map_faults(m), (part, name, m["name"], map_faults(m))


def map_faults(m: dict) -> list[str]:
    """What the map check (_measure_materials) could not follow in one of summary()'s materials: a base colour map
    that is not M_x's own T_x (a material with none, such as water's M_water with textures' T_water_N, #156, is asked
    for no T_x), a normal map not T_*_N, occlusion and metallic-roughness not one T_*_ORM image, maps tiling
    differently, or maps on a material not named M_*."""
    maps, out = m["maps"], []
    for key, suffix in MAPS.items():
        if key in maps:
            image = maps[key]["image"]
            want = f"T_{m['name'][2:]}" if key == "baseColorTexture" else None
            if not ((image == want) if want else (image.startswith("T_") and image.endswith(suffix))):
                out.append(f"{key} {image}")
    if "metallicRoughnessTexture" in maps and "occlusionTexture" in maps and \
            maps["metallicRoughnessTexture"]["source"] != maps["occlusionTexture"]["source"]:
        out.append("occlusion and metallic-roughness from two images")
    if len({v["wrap"] for v in maps.values()}) > 1:
        out.append("maps tile differently")
    if maps and not m["name"].startswith("M_"):
        out.append("maps on a material not named M_*")
    return out


def test_a_normal_only_material_is_named_as_the_map_check_follows_it(tmp_path):
    """#156: textures' water.glb gives M_water a normal map and no base colour. Written as the pipeline writes it
    (glb.name_images), its map is T_water_N and nothing asks for a T_water; a base colour still has to be T_x."""
    import trimesh
    from PIL import Image

    from vuckfield import glb
    flat = Image.new("RGB", (4, 4), (128, 128, 255))
    parts = []
    for name, maps in (("M_water", {"normalTexture": flat}), ("M_brick", {"baseColorTexture": flat})):
        m = trimesh.creation.box()
        m.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(m.vertices), 2)),
                                                 material=trimesh.visual.material.PBRMaterial(name=name, **maps))
        parts.append(m)
    path = tmp_path / "water.glb"
    path.write_bytes(glb.name_images(trimesh.Scene(parts).export(file_type="glb")))
    got = {m["name"]: m for m in summary.__wrapped__(path)["materials"]}
    assert {k: v["image"] for k, v in got["M_water"]["maps"].items()} == {"normalTexture": "T_water_N"}
    assert map_faults(got["M_water"]) == [] and map_faults(got["M_brick"]) == []
    renamed = {**got["M_brick"], "name": "M_render"}  # M_render showing T_brick: the check would count it mismatched
    assert map_faults(renamed) == ["baseColorTexture T_brick"]
    bad = {**got["M_water"], "maps": {"normalTexture": {**got["M_water"]["maps"]["normalTexture"], "image": "T_water"}}}
    assert map_faults(bad) == ["normalTexture T_water"]
    assert map_faults({**got["M_water"], "name": "water"}) == ["maps on a material not named M_*"]
    orm = {"image": "T_brick_ORM", "source": 2, "wrap": (REPEAT, REPEAT)}
    walls = {"name": "M_brick", "maps": {"metallicRoughnessTexture": orm, "occlusionTexture": orm}}
    assert map_faults(walls) == []
    assert map_faults({**walls, "maps": {**walls["maps"], "occlusionTexture": {**orm, "source": 3}}}) == [
        "occlusion and metallic-roughness from two images"]
    assert map_faults({**walls, "maps": {**walls["maps"], "occlusionTexture": {**orm, "wrap": (REPEAT, 33648)}}}) == [
        "maps tile differently"]  # a facade mirrored in v in one map only: a seam every two storeys (D70)


@needs_build
@pytest.mark.parametrize("part", PARTS)
def test_every_image_is_one_unreal_can_mip(part):
    """Unreal gives a texture that is not a power of two on each side no mipmaps: it shimmers at a distance."""
    for name, path, _ in files(part):
        for im in summary(path)["images"]:
            size = im["size"]
            assert size, (part, name, im["name"], "not a PNG or JPEG")
            assert all(v and not v & (v - 1) for v in size), (part, name, im["name"], size)


@needs_build
@pytest.mark.parametrize("part", PARTS)
def test_uvs_stay_where_unreal_can_hold_them(part):
    """#102: float16 rounded region UVs (~800 tiles) by up to half a tile; even float32 is coarse past UV_MAX."""
    faults = {}
    for name, path, _ in files(part):
        for p in summary(path)["prims"]:
            if not p["uv_finite"] or p["uv_max"] > UV_MAX:
                key = (name, p["material"], "uv")
                faults[key] = max(faults.get(key, 0.0), p["uv_max"])
    judge(part, faults, {"uv"})


@needs_build
@pytest.mark.parametrize("part", PARTS)
def test_normals_are_unit_and_face_their_triangles(part):
    """#78: a vertex normal facing into the house drew a black line along 3 Shepherds Way's eaves in Unreal."""
    flips, faults = {}, {}
    for name, path, _ in files(part):
        for p in summary(path)["prims"]:
            if p["normal_length_off"] is None or p["normal_length_off"] > NORMAL_LENGTH_TOL:
                faults[(name, p["material"], "normal")] = p["normal_length_off"]
            if not p["double_sided"]:
                f = flips.setdefault((name, p["material"]), [0, 0])
                f[0], f[1] = f[0] + p["flipped"], f[1] + p["corners"]
    for (name, mat), (bad, corners) in flips.items():
        if bad > max(FLIPPED_MIN, FLIPPED_PER_10K * corners / 1e4):
            faults[(name, mat, "flipped")] = f"{bad} of {corners} corners"
    judge(part, faults, {"flipped", "normal"})


@needs_build
@pytest.mark.parametrize("part", PARTS)
def test_vertex_colours_are_colours(part):
    for name, path, _ in files(part):
        for p in summary(path)["prims"]:
            if "colour_range" in p:
                lo, hi = p["colour_range"]
                assert p["colour_width"] in (3, 4) and -1e-6 <= lo and hi <= 1 + 1e-6, (part, name, p["material"], lo, hi)


def test_known_faults_name_their_issue():
    assert all(re.fullmatch(r"#\d+", v) for v in KNOWN.values())
    assert all(k[3] in ("uv", "flipped", "normal") for k in KNOWN)


def test_a_stray_flip_and_a_huge_uv_are_caught(tmp_path):
    """The reader on a glb made here: one triangle's normals flipped, its UVs at 100,000 tiles."""
    import trimesh
    m = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [0, 0, -1], [1, 0, -1]], [[0, 1, 2], [1, 3, 2]], process=False)
    m.visual = trimesh.visual.TextureVisuals(uv=[[0, 0], [1, 0], [0, 1], [100000, 1]],
                                             material=trimesh.visual.material.PBRMaterial(name="M_x"))
    normals = np.tile([0.0, 1.0, 0.0], (4, 1))
    normals[3] = [0.0, -1.0, 0.0]
    m.vertex_normals = normals
    path = tmp_path / "x.glb"
    m.export(path, include_normals=True)
    s = summary.__wrapped__(path)
    (p,) = s["prims"]
    assert p["uv_max"] == pytest.approx(100000) and p["flipped"] == 1 and p["corners"] == 6
    assert p["normal_length_off"] < 1e-6 and p["degenerate"] == 0 and p["triangles"] == 2
    assert s["materials"][0]["name"] == "M_x"


def test_staleness_follows_the_newest_input():
    newest = newest_input()
    assert newest > 0 and not _stale(newest) and _stale(newest - 60)


# --- the renderer asks for nothing its shader model cannot do (D176.1) ----------------------------------------------
CONFIG = ROOT / "unreal" / "Config"
RENDERER = "/Script/Engine.RendererSettings"
# Where a project names the shader formats it compiles for (UE 5.8: D3D12TargetedShaderFormats, the one Project
# Settings writes; TargetedRHIs is its deprecated predecessor, still read by the editor's SM6 warning). The engine's
# BaseEngine.ini adds PCD3D_SM5 and the project adds nothing (D13 keeps SM5).
SHADER_FORMATS = {"targetedrhis", "d3d12targetedshaderformats", "vulkantargetedshaderformats"}
# Switches that need SM6 on D3D12: virtual shadow maps (on under SM5, the editor warns at every open and they never
# run, #176), ray tracing and Lumen's hardware ray tracing (D36 rejected it for needing SM6).
SM6_ONLY = {"r.shadow.virtual.enable", "r.raytracing", "r.lumen.hardwareraytracing"}
ON = {"1", "true"}


def ini_lines(path: Path) -> list[tuple[str, str, str]]:
    """(section, key as written, with any + - . ! sign, value) for each setting of a UE ini; ';' comments skipped."""
    out, section = [], ""
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif "=" in line:
            key, value = line.split("=", 1)
            out.append((section, key.strip(), value.strip()))
    return out


def setting(key: str, value: str) -> tuple[str, str] | None:
    """(name, value) a line adds, the name lower case as UE matches it; a device profile's `+CVars=r.X=1` as (r.x,
    1); None for a line that removes or clears (-key, !key)."""
    if key[:1] in "-!":
        return None
    name = key.lstrip("+.").lower()
    if name == "cvars" and "=" in value:
        name, value = (part.strip() for part in value.split("=", 1))
        name = name.lower()
    return name, value


def test_the_renderer_asks_for_nothing_sm5_cannot_do():
    """D176.1: no ini under unreal/Config adds an SM6 shader format (D13 keeps SM5) or turns on a switch that needs
    SM6, and virtual shadow maps are written off where the renderer reads them (r.Shadow.Virtual.Enable=1 warned
    "SM6 is required to use Virtual Shadow Maps" at every open, 2026-12-14). Moving to SM6 is #176's option 2:
    its own decision, and this test changes with it."""
    settings = []
    for p in sorted(CONFIG.rglob("*.ini")):
        for section, key, value in ini_lines(p):
            if (added := setting(key, value)) is not None:
                settings.append((p.relative_to(CONFIG).as_posix(), section, *added))
    assert settings, CONFIG
    targeted = [s for s in settings if s[2] in SHADER_FORMATS and "SM6" in s[3].upper()]
    assert not targeted, targeted
    on = [s for s in settings if s[2] in SM6_ONLY and s[3].lower() in ON]
    assert not on, on
    vsm = [s[3] for s in settings if s[:3] == ("DefaultEngine.ini", RENDERER, "r.shadow.virtual.enable")]
    assert vsm == ["0"], vsm


def test_an_ini_is_read_as_unreal_reads_it(tmp_path):
    """The reader above: a byte-order mark, sections, comments, signed array keys, values holding '='; and what a
    line adds: names in any case, a device profile's CVars, removals and clears adding nothing."""
    import codecs
    ini = tmp_path / "x.ini"
    ini.write_bytes(codecs.BOM_UTF8 + b"[/Script/A]\nr.X=1\n  ; r.Y=1\n[/Script/B.C]\n+TargetedRHIs=PCD3D_SM6\nk=a=b\n")
    assert ini_lines(ini) == [("/Script/A", "r.X", "1"), ("/Script/B.C", "+TargetedRHIs", "PCD3D_SM6"),
                              ("/Script/B.C", "k", "a=b")]
    assert setting("+D3D12TargetedShaderFormats", "PCD3D_SM6") == ("d3d12targetedshaderformats", "PCD3D_SM6")
    assert setting(".TargetedRHIs", "PCD3D_SM6") == ("targetedrhis", "PCD3D_SM6")
    assert setting("r.shadow.Virtual.Enable", "1") == ("r.shadow.virtual.enable", "1")
    assert setting("+CVars", "r.RayTracing=1") == ("r.raytracing", "1")
    assert setting("-D3D12TargetedShaderFormats", "PCD3D_SM6") is None
    assert setting("!D3D12TargetedShaderFormats", "ClearArray") is None


# --- build_headless.ps1 records its step for the other lanes (D108.12) ------------------------------------------------
# pushq.py status tells the lanes what may run beside a check from the step the script records: `check pipeline` at
# its start, `check unreal` where the pipeline step ends, `check end` on every way out. Read from the file by
# PowerShell's own parser (structure) and the helper run with a stubbed python (its arguments).

HEADLESS = ROOT / "unreal" / "Scripts" / "build_headless.ps1"
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")
needs_powershell = pytest.mark.skipif(POWERSHELL is None, reason="no PowerShell")

PS_FACTS = r"""param([string]$Ps1)
$ErrorActionPreference = "Stop"
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Ps1, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw "parse errors: $($errors -join '; ')" }
$L = "System.Management.Automation.Language"
function Span($a) { @{ start = $a.Extent.StartOffset; end = $a.Extent.EndOffset; line = $a.Extent.StartLineNumber } }
function InFunction($a) {
  for ($p = $a.Parent; $p; $p = $p.Parent) { if ($p -is [System.Management.Automation.Language.FunctionDefinitionAst]) { return $p.Name } }
  return $null
}
function Next($a) {  # the statement after $a in its own block
  $s = @($a.Parent.Statements); $i = [array]::IndexOf($s, $a)
  if ($i -ge 0 -and $i + 1 -lt $s.Count) { return $s[$i + 1].Extent.Text } else { return $null }
}
$facts = @{
  top = @($ast.EndBlock.Statements | ForEach-Object { (Span $_) + @{ text = $_.Extent.Text } })
  tries = @($ast.FindAll({ $args[0] -is [System.Management.Automation.Language.TryStatementAst] }, $true) | ForEach-Object {
    @{ body = (Span $_.Body); catches = $_.CatchClauses.Count
       finally = $(if ($_.Finally) { Span $_.Finally } else { $null })
       finally_statements = @($(if ($_.Finally) { $_.Finally.Statements | ForEach-Object { $_.Extent.Text } })) } })
  calls = @($ast.FindAll({ $args[0] -is [System.Management.Automation.Language.CommandAst] }, $true) | ForEach-Object {
    (Span $_) + @{ name = $_.GetCommandName(); text = $_.Extent.Text; func = (InFunction $_) } })
  exits = @($ast.FindAll({ $args[0] -is [System.Management.Automation.Language.ExitStatementAst] }, $true) | ForEach-Object {
    (Span $_) + @{ func = (InFunction $_) } })
  after_tpipeline = @($ast.FindAll({ $args[0] -is [System.Management.Automation.Language.AssignmentStatementAst] -and
    $args[0].Extent.Text -eq '$tPipeline = Get-Date' }, $true) | ForEach-Object { Next $_ })
}
$facts | ConvertTo-Json -Depth 8 -Compress
"""

# The helper and what it reads, from the file, run with stubs: python records its arguments, then exits 5 or throws
# (as PS 5.1 does when pushq.py writes to stderr under the lane's `*>&1 | Tee-Object`); git answers, says nothing or
# throws. Join-Path is stubbed: on Linux (CI) the real one refuses a C: drive. "none" stands for an empty value
# (PowerShell -File drops an empty argument).
PS_HELPER = r"""param([string]$Ps1, [string]$Switch, [string]$RegionList, [string]$Git, [string]$Python)
$ErrorActionPreference = "Stop"
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Ps1, [ref]$tokens, [ref]$errors)
$top = @($ast.EndBlock.Statements)
$from = @($top | Where-Object { $_.Extent.Text -like '$pushq = *' })[0]
$to = @($top | Where-Object { $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -eq "Set-CheckStep" })[0]
$block = ($top[[array]::IndexOf($top, $from)..[array]::IndexOf($top, $to)] | ForEach-Object { $_.Extent.Text }) -join "`n"
$repo = "C:\repo"; $Regions = @($RegionList -split "," | Where-Object { $_ -ne "none" })
$Quick = $Switch -eq "Quick"; $Full = $Switch -eq "Full"; $Changed = $Switch -eq "Changed"; $Rebuild = $Switch -eq "Rebuild"
function Join-Path($Path, $ChildPath) { "$Path\$ChildPath" }
function git { if ($Git -eq "throw") { throw "fatal: not a git repository" } elseif ($Git -ne "none") { $Git } }
$script:calls = @()
$py = { $script:calls += ,($args -join " "); if ($Python -eq "throws") { throw "Traceback from pushq" }
        $global:LASTEXITCODE = $(if ($Python -eq "ok") { 0 } else { 5 }) }
Invoke-Expression $block
foreach ($phase in "pipeline", "unreal", "end") {
  $global:LASTEXITCODE = 3
  Set-CheckStep $phase
  Write-Host "exit code after ${phase}: $LASTEXITCODE"
}
$script:calls | ForEach-Object { Write-Host "python: $_" }
Write-Host "pid: $PID"
"""


def _powershell(tmp_path, script, *args):
    harness = tmp_path / "harness.ps1"
    harness.write_text(script, encoding="utf-8")
    r = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness), *args],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def _inside(a, span):
    return span is not None and span["start"] <= a["start"] and a["end"] <= span["end"]


@needs_powershell
def test_a_check_records_its_steps_and_ends_them_on_every_way_out(tmp_path):
    f = json.loads(_powershell(tmp_path, PS_FACTS, "-Ps1", str(HEADLESS)))
    steps = [c for c in f["calls"] if c["name"] == "Set-CheckStep"]
    assert sorted(c["text"] for c in steps) == ["Set-CheckStep end", "Set-CheckStep pipeline", "Set-CheckStep unreal"]
    end = next(c for c in steps if c["text"] == "Set-CheckStep end")
    (outer,) = [t for t in f["tries"] if _inside(end, t["finally"])]
    assert not _inside(end, outer["body"]) and end["func"] is None
    # unconditionally, and no catch beside it: an error still fails the run (exit 1) after the record ends
    assert outer["finally_statements"] == ["Set-CheckStep end"] and outer["catches"] == 0
    # the pipeline step is recorded right before the try whose finally ends it: nothing can leave in between
    i = next(k for k, s in enumerate(f["top"]) if s["start"] <= outer["body"]["start"] < s["end"])
    assert f["top"][i - 1]["text"] == "Set-CheckStep pipeline"
    # every way out of the script, and every step that does work, lies inside that try: its finally ends the record
    script_exits = [e for e in f["exits"] if e["func"] is None]
    assert script_exits and all(_inside(e, outer["body"]) for e in script_exits), script_exits
    stops = [c for c in f["calls"] if c["name"] == "Stop-Run"]
    assert stops and all(_inside(c, outer["body"]) for c in stops)
    work = [c for c in f["calls"] if c["func"] is None and (c["text"].startswith("& $py") or "Start-Process" in c["text"])]
    assert len(work) > 10, [c["text"] for c in work]
    assert all(_inside(c, outer["body"]) for c in work), [c["text"] for c in work if not _inside(c, outer["body"])]
    # the Unreal step begins where the pipeline step's time is taken
    assert f["after_tpipeline"] == ["Set-CheckStep unreal"]
    unreal = next(c for c in steps if c["text"] == "Set-CheckStep unreal")
    assert _inside(unreal, outer["body"])


@needs_powershell
@pytest.mark.parametrize("switch, regions, git, python, tier, sha", [
    ("Quick", "none", "abc1234", "exit5", "Quick", "abc1234"),
    ("Full", "none", "abc1234", "exit5", "Full", "abc1234"),
    ("Changed", "none", "abc1234", "exit5", "Changed", "abc1234"),
    ("Rebuild", "town-centre", "abc1234", "exit5", "Rebuild", "abc1234"),
    ("none", "town-centre,harlands", "abc1234", "exit5", "Regions", "abc1234"),
    ("none", "none", "abc1234", "exit5", "Plain", "abc1234"),
    ("Quick", "none", "none", "exit5", "Quick", "unknown"),  # git said nothing
    ("Full", "none", "throw", "exit5", "Full", "unknown"),   # git failed
    ("Full", "none", "abc1234", "throws", "Full", "abc1234"),  # pushq.py wrote to stderr (PS 5.1 under *>&1) or failed
    ("Quick", "none", "abc1234", "ok", "Quick", "abc1234"),    # recorded: nothing said, the run's code kept
])
def test_each_step_calls_pushq_check_and_keeps_the_exit_code(tmp_path, switch, regions, git, python, tier, sha):
    out = _powershell(tmp_path, PS_HELPER, "-Ps1", str(HEADLESS), "-Switch", switch, "-RegionList", regions,
                      "-Git", git, "-Python", python)
    pushq = r"C:\repo\world-builder\pushq.py"
    (pid,) = [l.split(": ")[1] for l in out.splitlines() if l.startswith("pid: ")]
    assert int(pid) > 0  # the script's own process: pushq.py status calls a record stale once it has gone (D108.12)
    assert [l for l in out.splitlines() if l.startswith("python: ")] == [
        f"python: -I {pushq} check pipeline --tier {tier} --sha {sha} --pid {pid}",
        f"python: -I {pushq} check unreal",
        f"python: -I {pushq} check end"]
    for phase in ("pipeline", "unreal", "end"):  # a failed record is said, and never changes the run's exit code
        assert f"exit code after {phase}: 3" in out, out
        if python == "ok":
            assert "WARNING" not in out, out
        else:
            assert (f"WARNING: pushq.py check {phase} failed: Traceback from pushq" if python == "throws"
                    else f"WARNING: pushq.py check {phase} said 5") in out, out
