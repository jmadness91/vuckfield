import numpy as np
import pytest
import trimesh
from shapely.geometry import LineString

from vuckfield import glb, meshes
from vuckfield.osm import Way
from vuckfield.region import REGIONS_DIR, Region, lonlat_to_bng
from vuckfield.terrain import Terrain, _fill_gaps

import regions  # tests/regions.py: real-data tests need locally built regions (D17)


def make_region(**kw):
    base = dict(id="t", name="t", min_e=0, min_n=0, max_e=100, max_n=100, origin_e=50, origin_n=50,
                mesh_spacing_m=10.0)
    base.update(kw)
    return Region(**base)


def flat(h=10.0):
    # 120x120 m at 1 m, top-left at (-10, 110)
    return Terrain(np.full((120, 120), h), west=-10, north=110, res=1.0)


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_shipped_regions_are_valid(region_id):
    Region.load(region_id)  # validate() raises on bad bbox/origin/landmarks


def test_region_rejects_landmark_outside_bbox():
    r = make_region(landmarks=[{"id": "x", "name": "x", "osm": "a=b", "lat": 51.5, "lon": -0.1}])
    with pytest.raises(ValueError, match="landmark"):
        r.validate()


def test_framework_check_passes():
    import subprocess, sys
    root = REGIONS_DIR.parent
    out = subprocess.run([sys.executable, str(root / "world-builder" / "check.py")], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout


def _wb_check():
    import importlib.util
    spec = importlib.util.spec_from_file_location("wb_check", REGIONS_DIR.parent / "world-builder" / "check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ue_repo(tmp_path, drop=(), add=True):
    """A git repo with this checkout's two ignore files (less the lines in `drop`), our importer's file and two packs
    as Fab and the launcher would add them, `git add -A`'d unless not `add`."""
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "unreal").mkdir()
    for rel in (".gitignore", "unreal/.gitignore"):
        lines = (REGIONS_DIR.parent / rel).read_text().splitlines()
        (tmp_path / rel).write_text("\n".join(x for x in lines if (rel, x) not in drop) + "\n")
    for rel in ("Python/vuckfield_ue/a.py", "Fab/Megascans/3D/oak/oak.uasset", "Vehicle/sedan/sedan.uasset",
                "PythonExtra/x.uasset"):
        p = tmp_path / "unreal" / "Content" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    if add:
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def _git_ls(repo):
    import subprocess
    return subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True).stdout.split()


def test_ue_only_packs_stay_untracked_and_our_python_is_committed(tmp_path):
    """D155.2: whatever folder a pack lands in under unreal/Content is ignored; the importer's Python is not."""
    repo = _ue_repo(tmp_path)
    assert [t for t in _git_ls(repo) if t.startswith("unreal/Content")] == ["unreal/Content/Python/vuckfield_ue/a.py"]
    assert _wb_check().check_unreal_content_not_tracked(repo) == []


@pytest.mark.parametrize("forced, expect", [
    (["Fab/Megascans/3D/oak/oak.uasset"], ["unreal/Content/Fab/Megascans/3D/oak/oak.uasset"]),
    (["PythonExtra/x.uasset"], ["unreal/Content/PythonExtra/x.uasset"]),  # Python/ is a folder, not a prefix
    ([f"Vehicle/v{i}.uasset" for i in range(7)], [f"unreal/Content/Vehicle/v{i}.uasset" for i in range(5)]
     + ["... and 2 more"]),
])
def test_a_tracked_pack_file_fails_the_check(tmp_path, forced, expect):
    import subprocess
    repo = _ue_repo(tmp_path)
    for rel in forced:
        p = repo / "unreal" / "Content" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        subprocess.run(["git", "add", "-f", str(p)], cwd=repo, check=True, capture_output=True)
    errors = _wb_check().check_unreal_content_not_tracked(repo)
    assert [e.split(":")[0] for e in errors] == expect
    assert all("D155.1" in e and "git rm --cached" in e for e in errors[:5])


@pytest.mark.parametrize("drop, ok, ours_ignored", [
    ([(".gitignore", "unreal/Content/*")], True, False),  # either file ignores the packs: the rule is git's answer
    ([(".gitignore", "unreal/Content/*"), ("unreal/.gitignore", "Content/*")], False, False),
    ([("unreal/.gitignore", "!Content/Python/")], True, True),  # the nearer file's Content/* wins over the root's !
    ([(".gitignore", "!unreal/Content/Python/")], True, False),
])
def test_an_ignore_that_lets_a_pack_in_or_our_python_out_fails_the_check(tmp_path, drop, ok, ours_ignored):
    wb = _wb_check()
    errors = wb.check_unreal_content_not_tracked(_ue_repo(tmp_path, drop, add=False))  # the ignores alone
    packs = [e.split(":")[0] for e in errors if "D155.2" in e and "not git-ignored" in e]
    assert packs == ([] if ok else wb.UE_PACK_PROBES)
    assert any(e.startswith(wb.UE_OURS_PROBE + ": git-ignored") for e in errors) == ours_ignored
    assert len(errors) == len(packs) + ours_ignored


def test_the_ue_content_rule_is_part_of_the_check_and_says_when_git_cannot_answer(tmp_path, monkeypatch):
    wb = _wb_check()
    assert wb.check_unreal_content_not_tracked(tmp_path) == []  # not a git checkout (an exported copy)
    monkeypatch.setattr(wb, "UE_PACK_PROBES", ["../outside.uasset"])  # git check-ignore exits 128 on it
    assert [e.split(" (")[0] for e in wb.check_unreal_content_not_tracked(_ue_repo(tmp_path))] == [
        "git check-ignore failed"]
    monkeypatch.setattr(wb, "check_unreal_content_not_tracked", lambda root=None: ["sentinel"])
    assert "sentinel" in wb.check()


def test_region_rejects_origin_outside_bbox():
    with pytest.raises(ValueError):
        make_region(origin_e=500).validate()


def test_nursery_lane_bng_is_in_uckfield():
    e, n = lonlat_to_bng(0.1005170, 50.9573983)
    assert 547_500 < e < 547_700 and 119_550 < n < 119_750


def test_terrain_bilinear_on_slope():
    cols = np.arange(4, dtype=float)
    t = Terrain(np.tile(cols, (4, 1)), west=0, north=4, res=1.0)
    # cell centres at x=0.5..3.5 carry 0..3, so x=2.0 is halfway between 1 and 2
    assert t.sample(2.0, 2.0) == pytest.approx(1.5)


def test_fill_gaps_removes_nans():
    a = np.array([[1.0, np.nan], [3.0, 5.0]])
    filled = _fill_gaps(a, np.isnan(a))
    assert not np.isnan(filled).any()
    assert filled[0, 1] == pytest.approx(3.0)


def test_axis_conversion_is_a_rotation_not_a_mirror():
    assert np.linalg.det(meshes.Z_UP_TO_Y_UP[:3, :3]) == pytest.approx(1.0)
    north = meshes.Z_UP_TO_Y_UP[:3, :3] @ [0, 1, 0]
    assert list(north) == [0, 0, -1]  # north is glTF -z


def _up_facing(mesh):
    # after conversion, glTF up is +y
    return (mesh.face_normals[:, 1] > 0.9).mean()


def test_terrain_faces_point_up():
    m = meshes.terrain_mesh(make_region(), meshes.TerrainSurface(make_region(), flat()))
    assert _up_facing(m) == 1.0
    assert m.vertices[:, 1].min() == pytest.approx(10.0)


def test_road_ribbon_faces_up_and_has_width():
    region = make_region()
    way = Way(1, {"highway": "residential"}, [(10, 50), (90, 50)])
    [m] = meshes.road_meshes([way], region, flat())
    assert _up_facing(m) == 1.0
    width = m.vertices[:, 2].max() - m.vertices[:, 2].min()
    assert width == pytest.approx(meshes.ROAD_WIDTH_M["residential"])
    assert m.vertices[:, 1].min() == pytest.approx(10.0 + meshes.LIFT_ROAD_M)


def test_roads_are_clipped_to_region():
    region = make_region()
    way = Way(1, {"highway": "service"}, [(-50, 50), (150, 50)])
    [m] = meshes.road_meshes([way], region, flat())
    assert m.vertices[:, 0].min() >= -50 - 2 and m.vertices[:, 0].max() <= 50 + 2


def test_unknown_highway_is_skipped():
    way = Way(1, {"highway": "proposed"}, [(10, 50), (90, 50)])
    assert meshes.road_meshes([way], make_region(), flat()) == []


def test_buildings_export_walls_and_roofs_on_terrain():
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    square = [(40, 40), (50, 40), (50, 48), (40, 48), (40, 40)]
    way = Way(1, {"building": "house", "building:material": "brick", "roof:material": "slate"}, square)
    parts = {m.visual.material.name: m for m in meshes.building_meshes([way], region, surface)}
    # gable walls, facades, roof and its ridge's cap (#95)
    assert set(parts) == {"M_brick_red", "M_facade_brick_red", "M_roof_slate", "M_roof_ridge_slate"}
    walls, roof = trimesh.util.concatenate([parts["M_brick_red"], parts["M_facade_brick_red"]]), parts["M_roof_slate"]
    assert parts["M_facade_brick_red"].visual.material.baseColorTexture is not None
    # glTF y-up: walls start below ground (sunk), roof ridge above the default eave.
    assert walls.vertices[:, 1].min() == pytest.approx(10.0 - meshes.BUILDING_SINK_M)
    assert roof.vertices[:, 1].max() > 10.0 + 5.2


def _height_on_triangles(mesh, east, north):
    """Height of a y-up mesh at (east, north) by brute-force barycentric lookup (small meshes only)."""
    tri = mesh.vertices[mesh.faces]  # glTF: x east, y up, z south
    ax, an = tri[:, 0, 0], -tri[:, 0, 2]
    bx, bn = tri[:, 1, 0], -tri[:, 1, 2]
    cx, cn = tri[:, 2, 0], -tri[:, 2, 2]
    den = (bn - cn) * (ax - cx) + (cx - bx) * (an - cn)
    w1 = ((bn - cn) * (east - cx) + (cx - bx) * (north - cn)) / den
    w2 = ((cn - an) * (east - cx) + (ax - cx) * (north - cn)) / den
    w3 = 1 - w1 - w2
    k = np.flatnonzero((w1 >= -1e-9) & (w2 >= -1e-9) & (w3 >= -1e-9))[0]
    return w1[k] * tri[k, 0, 1] + w2[k] * tri[k, 1, 1] + w3[k] * tri[k, 2, 1]


def test_surface_matches_terrain_mesh_triangles():
    # Roads/buildings are draped on TerrainSurface; it must agree with the drawn triangles exactly.
    rng = np.random.default_rng(1)
    region = make_region()
    t = Terrain(rng.uniform(0, 20, (120, 120)), west=-10, north=110, res=1.0)
    surface = meshes.TerrainSurface(region, t)
    mesh = meshes.terrain_mesh(region, surface)
    for e, n in rng.uniform(1, 99, (200, 2)):
        expected = _height_on_triangles(mesh, e - region.origin_e, n - region.origin_n)
        assert surface.sample(e, n) == pytest.approx(expected, abs=1e-9)


@regions.needs("nursery-lane")
def test_region_1_roads_never_below_terrain():
    # Reviewer finding: 43 road vertices were below the 2 m terrain mesh (draped on the 1 m DTM).
    import trimesh
    region = Region.load("nursery-lane")
    d = REGIONS_DIR.parent / "build" / "regions" / "nursery-lane"
    tv = trimesh.load(d / "terrain.glb", force="mesh").vertices
    # Rebuild the drawn surface from the committed terrain.glb itself (grid order is row-major S->N; the grid's
    # vertices come first, then any apron's past the world's edge, #20).
    s = region.mesh_spacing_m
    tv = tv[:int(round((region.max_e - region.min_e) / s + 1) * round((region.max_n - region.min_n) / s + 1))]
    surface = meshes.TerrainSurface.__new__(meshes.TerrainSurface)
    surface.spacing = region.mesh_spacing_m
    surface.es = np.unique(np.round(tv[:, 0], 6)) + region.origin_e
    surface.ns = np.unique(np.round(-tv[:, 2], 6)) + region.origin_n
    surface.Z = tv[:, 1].reshape(len(surface.ns), len(surface.es))
    from scipy.spatial import cKDTree
    from vuckfield import streets
    parts = [(f, g) for f in ["roads.glb", "landmark_nursery-lane.glb"]
             for g in trimesh.load(d / f, force="scene").geometry.values()]
    surfaces = []
    for f, g in parts:
        v = g.vertices[np.unique(g.faces[g.face_normals[:, 1] > 0.5])]  # the surfaces, not the skirts
        surfaces.append((f, g.visual.material.name, v, v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n))
    paved = {f"M_{m}" for m in streets.PAVED_MATERIALS.values()}  # the pavement's tops (#127: footway, flags, path)
    kerbs = cKDTree(np.vstack([np.column_stack([e, n]) for _, mat, _, e, n in surfaces if mat not in paved]))
    for f, mat, v, e, n in surfaces:
        inside = (e > region.min_e) & (e < region.max_e) & (n > region.min_n) & (n < region.max_n)
        gap = v[inside, 1] - surface.sample(e[inside], n[inside])
        low = gap < meshes.LIFT_ROAD_M - 1e-3
        if mat in paved:  # a pavement beside its kerb may go under a bank the 2 m grid draws in its band (#40),
            d_kerb, _ = kerbs.query(np.column_stack([e[inside], n[inside]]))  # graded down within GRADE_MAX_M (D58)
            beside = d_kerb <= streets.KERB_REACH_M + 1.5  # carriageway vertices lie up to a cell's diagonal apart
            low &= ~beside | (gap < -streets.GRADE_MAX_M)  # so its top not by more than that, here
        assert not low.any(), f"{f} {mat}: road vertex {gap[low].min():.3f} m relative to terrain"


def test_textures_and_uv_scale_survive_glb_round_trip(tmp_path):
    import trimesh

    from vuckfield import textures
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    square = [(40, 40), (50, 40), (50, 48), (40, 48), (40, 40)]
    way = Way(1, {"building": "house", "building:material": "brick", "roof:material": "slate"}, square)
    walls = next(m for m in meshes.building_meshes([way], region, surface) if m.visual.material.name == "M_brick_red")
    path = tmp_path / "b.glb"
    path.write_bytes(glb.name_images(trimesh.Scene([walls]).export(file_type="glb")))
    [m] = trimesh.load(path, force="scene").geometry.values()
    assert m.visual.material.baseColorTexture.size == textures.image("brick_red").size  # 256 px, or 1K photographic
    # Plain wall UVs (the gable triangles, the plinth under the floor, #83) are metres / tile along each wall's run
    # from its first bay (#80): the 10 m long walls' three 3 m bays are centred, so they run from -0.5 m to 9.5 m.
    assert m.visual.uv[:, 0].max() == pytest.approx(9.5 / textures.SPECS["brick_red"].tile_m[0], abs=1e-3)


def seam_breaks(name: str) -> list[str]:
    """The axes along which texture `name` wraps with a seam stronger than any boundary inside it (e.g. a mortar
    line); test_foliage runs it on the photographic foliage cards too. Water's normal map (its one map, #156)."""
    from vuckfield import textures
    a = np.asarray(textures.maps(name)[1] if name in textures.NORMAL_ONLY else textures.image(name), dtype=float)
    out = []
    for img, axis in ((a, "v"), (a.transpose(1, 0, 2), "u")):  # rows, then columns
        if axis in textures.ONE_TILE.get(name, ""):
            continue  # its UVs stay inside one tile along this axis: it never wraps there
        if axis == "v" and name in textures.MIRROR_V:
            continue  # sampled mirrored in v (D76): each edge meets only itself
        seam = np.abs(img[0] - img[-1]).mean()
        interior = np.abs(np.diff(img, axis=0)).mean(axis=(1, 2)).max()
        if seam > 1.05 * interior + 1:
            out.append(axis)
    return out


def test_textures_tile_seamlessly():
    from vuckfield import textures
    assert {name: bad for name in textures.SPECS if (bad := seam_breaks(name))} == {}


def test_region_start_view_must_name_landmarks():
    with pytest.raises(ValueError, match="start_view"):
        make_region(start_view={"from": "nowhere", "look_at": "nowhere"}).validate()
    make_region(start_view=None).validate()


@regions.needs("nursery-lane")
def test_committed_manifest_fixture_matches_a_fresh_build():
    """Unit tests use tests/fixtures/nursery-lane.manifest.json; when the manifest's shape changes, refresh
    it: cp build/regions/nursery-lane/manifest.json pipeline/tests/fixtures/nursery-lane.manifest.json"""
    fixture, built = regions.fixture_manifest("nursery-lane"), regions.manifest("nursery-lane")
    assert fixture["manifest_version"] == built["manifest_version"]
    assert set(fixture) == set(built) and set(fixture["files"]) == set(built["files"])


def test_bounds_are_those_of_the_drawn_triangles():
    """A file's bounds_local_m are what Unreal draws: the vertices a triangle uses. landmark_forge-close.glb held 28
    vertices no triangle used, out to x_east 87.43 m, while its triangles start at 92.05 m, and the Unreal check of
    5886c88 measured it 234.5 cm off its manifest."""
    from vuckfield import build
    drawn = trimesh.Trimesh([[92.0, 1.0, -3.0], [95.0, 2.0, -3.0], [92.0, 1.5, -6.0]], [[0, 1, 2]], process=False)
    stray = trimesh.Trimesh(np.vstack([drawn.vertices, [[87.4, -5.0, 20.0]]]), drawn.faces, process=False)
    assert build._bounds_local([stray]) == build._bounds_local([drawn])
    assert build._bounds_local([stray, drawn])["x_east"] == [92.0, 95.0]


# Every built file's bounds against its drawn triangles: test_unreal_contract.py (tier 1 of the checks, #103).


def test_a_landmark_named_only_on_its_site_draws_the_buildings_on_it():
    """Uckfield Community Hospital and Harlands school: OSM names the grounds (amenity=hospital), not the
    buildings on them. A named building still wins; a building off the site is not drawn as the landmark."""
    from vuckfield.build import _landmark_hits
    sq = lambda x, y, s: [(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]  # noqa: E731
    site = Way(1, {"amenity": "hospital", "name": "H"}, sq(0, 0, 50))
    on, off = Way(2, {"building": "hospital"}, sq(10, 10, 10)), Way(3, {"building": "yes"}, sq(60, 0, 10))
    road = Way(4, {"highway": "service", "name": "H"}, [(0, -5), (50, -5)])
    lm = {"id": "h", "name": "H", "osm": "amenity=hospital"}
    assert [w.id for w in _landmark_hits(lm, [road], [on, off], [site, on, off, road])] == [2]
    named = Way(5, {"building": "yes", "amenity": "hospital", "name": "H"}, sq(20, 30, 10))
    assert [w.id for w in _landmark_hits(lm, [road], [on, off, named], [site, on, off, named])] == [5]
    assert _landmark_hits({**lm, "osm": "highway=service"}, [road], [on], [site, on, road]) == [road]
    assert _landmark_hits({**lm, "name": "Elsewhere"}, [road], [on, off], [site, on, off]) == []
    # Another landmark's building on the site stays that landmark's alone.
    chapel = Way(6, {"building": "chapel", "amenity": "place_of_worship", "name": "C"}, sq(30, 10, 8))
    assert [w.id for w in _landmark_hits(lm, [], [on, chapel], [site, on, chapel], taken=frozenset({6}))] == [2]
    # The named building exists but a neighbour owns it (D21): draw nothing, so the build reports it.
    assert _landmark_hits(lm, [], [on], [site, on, named]) == []
