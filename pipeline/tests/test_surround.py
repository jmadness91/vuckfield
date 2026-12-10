"""The coarse ground round the world (#17): rings that never stand above a finer layer, with no crack to the sky.

Synthetic terrain runs everywhere (CI too); the same checks on the real cached DTMs run where they are cached.
The synthetic terrain is rough on purpose: smooth hills let the first version (rings sunk by fixed drops) pass while
on real data its rings stood up to 3 m above the regions and 20 m above the finer ring (reviewer, 2026-12-07).
"""
import dataclasses
import json

import numpy as np
import pytest
import shapely

import regions  # tests/regions.py
from vuckfield import meshes, surround, world
from vuckfield.region import Region
from vuckfield.terrain import Terrain

WORLD = world.load_definition()
REGIONS = [Region.load(r) for r in WORLD["regions"]]
BOXES = [(r.min_e, r.min_n, r.max_e, r.max_n) for r in REGIONS]
UNION = shapely.union_all([shapely.box(*b) for b in BOXES])


def smooth(e, n):
    e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    return 55 + 20 * np.sin(e / 900.0) * np.cos(n / 700.0)


def rough(e, n):
    """Weald-like hills, 2.5 m bumps a few metres across, and a 15 m deep valley 60 m wide that a coarse cell spans."""
    e, n = np.asarray(e, dtype=float), np.asarray(n, dtype=float)
    valley = 15.0 * np.clip(1 - np.abs(e - 547013.0) / 30.0, 0, None)
    return smooth(e, n) + 2.5 * np.sin(e / 3.1) * np.cos(n / 4.7) - valley


def raster(height, box, cell, margin=2):
    """A DTM over box at `cell`, each cell one point of the surface (as the WCS picks one pixel)."""
    west, south, east, north = box[0] - margin * cell, box[1] - margin * cell, box[2] + margin * cell, box[3] + margin * cell
    es = np.arange(west, east, cell) + cell / 2
    ns = np.arange(north, south, -cell) - cell / 2
    E, N = np.meshgrid(es, ns)
    return Terrain(height(E, N), west, north, cell)


def sources_for(height):
    """As surround.default_sources: each region's grid carried on past its edge (its apron's reach)."""
    reach = meshes.REACH_BEYOND_M
    surfaces = {r.id: meshes.TerrainSurface(r, raster(height, (r.min_e - reach, r.min_n - reach, r.max_e + reach,
                                                               r.max_n + reach), 1.0), margin_m=reach) for r in REGIONS}
    return (lambda box, cell: raster(height, box, cell)), (lambda r: surfaces[r.id])


# Ground past nursery-lane's west edge under an edge building (#20): outside every region, against the outline.
APRON = {"nursery-lane": [[547382.0, 119788.0, 547400.0, 119806.0]]}


def test_the_finest_ring_lies_under_ground_drawn_past_the_edge():
    terrain_for, surface_for = sources_for(rough)
    layers = surround.layers(REGIONS, terrain_for, surface_for, APRON)
    (w, s, e, n), = APRON["nursery-lane"]
    E, N = np.meshgrid(np.arange(w, e + 0.5, 0.5), np.arange(s, n + 0.5, 0.5))
    nl = next(r for r in REGIONS if r.id == "nursery-lane")
    over = layers[0].grid.sample(E, N) - surface_for(nl).sample(E, N)
    assert over.max() < 0, f"the ring stands {over.max():.2f} m above the apron"
    assert_rings_fit(layers, surface_for)  # and the skirts still reach below the lowered ring
    plain = surround.layers(REGIONS, terrain_for, surface_for)[0].grid
    unlowered = plain.sample(E, N) - surface_for(nl).sample(E, N)
    assert unlowered.max() > 0  # so the test means something: without the apron the ring would cut through it
    # By the least it must: no deeper than its worst cut plus the margin (not down to the box's lowest point: pits)
    drop = (plain.Z - layers[0].grid.Z).max()
    assert drop <= unlowered.max() + surround.OUTLINE_MARGIN_M + 1e-9


def test_a_hole_in_the_regions_gets_an_edge_and_a_skirt():
    """Regions round an unbuilt block (reviewer: a region south of west-park would make one): the ring fills the
    hole and meets its edge like the outside one."""
    terrain_for, surface_for = sources_for(rough)
    nl = next(r for r in REGIONS if r.id == "nursery-lane")
    outer, hole = shapely.box(547400, 119500, 547800, 120150), shapely.box(547500, 119700, 547650, 119850)
    layer = surround.ring_layer(surround.ring_boxes([(547400, 119500, 547800, 120150)])[0], surround.RINGS[0],
                                terrain_for((547000, 119000, 548200, 120700), 25.0), outer.difference(hole),
                                surface_for(nl).sample, 1.0)
    assert len(layer.skirts) == 2
    for pts, top, bottom in layer.skirts:
        edge = layer.grid.sample(pts[:, 0], pts[:, 1])
        assert (edge <= top + 1e-6).all() and (bottom <= edge - surround.SKIRT_BELOW_M + 1e-6).all()
    g, h = layer.grid, surround.RINGS[0].cell_m / 2
    in_hole = shapely.contains_xy(hole, g.E[:-1, :-1] + h, g.N[:-1, :-1] + h)
    assert in_hole.any() and layer.keep[in_hole].all()  # the hole is drawn by the ring


def finer_layers(layers, surface_for):
    """(geometry, profile, fine step) of what each ring lies round."""
    out = [(UNION, surround.regions_profile(REGIONS, surface_for), surround.REGION_OUTLINE_STEP_M)]
    for layer, ring in zip(layers, surround.RINGS):
        out.append((shapely.box(*layer.box), layer.grid.sample, ring.cell_m))
    return out


def assert_rings_fit(layers, surface_for):
    for layer, ring, (finer, profile, fine) in zip(layers, surround.RINGS, finer_layers(layers, surface_for)):
        g, h = layer.grid, ring.cell_m / 2
        drawn = shapely.points(g.E[:-1, :-1][layer.keep] + h, g.N[:-1, :-1][layer.keep] + h)
        assert not shapely.contains(finer, drawn).any(), "a ring cell drawn over a finer layer"
        assert (~layer.keep).sum() == shapely.contains_xy(finer, g.E[:-1, :-1] + h, g.N[:-1, :-1] + h).sum()
        for loop, (pts, top, bottom) in zip(surround.outline_loops(finer), layer.skirts):
            edge = g.sample(pts[:, 0], pts[:, 1])  # the ring's own edge along the outline
            assert np.allclose(top, profile(pts[:, 0], pts[:, 1]))
            over = edge - top
            assert over.max() <= 1e-6, f"{ring.cell_m:g} m ring edge {over.max():.2f} m above the finer edge"
            assert (bottom <= edge - surround.SKIRT_BELOW_M + 1e-6).all(), "skirt stops short of the ring: a crack"


def test_rings_nest_and_each_outline_lies_on_the_next_rings_grid():
    boxes = surround.ring_boxes(BOXES)
    inner = UNION
    for ring, box, nxt in zip(surround.RINGS, boxes, list(surround.RINGS[1:]) + [None]):
        assert shapely.box(*box).contains(inner)
        assert all(v % ring.cell_m == 0 for v in box)
        if nxt:  # so the coarser ring has vertices exactly on this ring's outline: no gap between them
            assert all(v % nxt.cell_m == 0 for v in box)
        inner = shapely.box(*box)


def test_every_region_lies_on_the_finest_rings_grid():
    """Every defined region, joined or not: budletts was defined on E 548340 / N 123902 (lines off buildings, D40) and
    passed while it stood alone; its join could not build the surround (D32.2). Its bbox is checked when defined."""
    from vuckfield.region import REGIONS_DIR
    defined = [Region.load(p.stem) for p in sorted(REGIONS_DIR.glob("*.json"))]
    assert {r.id for r in REGIONS} <= {r.id for r in defined}
    surround.check_aligned(defined)  # the real regions/*.json
    with pytest.raises(ValueError, match="25 m grid"):
        surround.check_aligned([dataclasses.replace(REGIONS[0], max_e=REGIONS[0].max_e + 10)])
    with pytest.raises(ValueError):  # 25 m-aligned but an odd 25 m across: a 2 m mesh would stop 1 m short
        surround.check_aligned([dataclasses.replace(REGIONS[0], max_e=REGIONS[0].max_e + 25)])


def test_rings_fit_round_rough_terrain():
    terrain_for, surface_for = sources_for(rough)
    assert_rings_fit(surround.layers(REGIONS, terrain_for, surface_for), surface_for)


def test_where_the_edge_is_smooth_the_ring_meets_it():
    """No ledge at the world's edge: on smooth ground the ring's outline is the regions' edge (less the margin)."""
    terrain_for, surface_for = sources_for(smooth)
    layer = surround.layers(REGIONS, terrain_for, surface_for)[0]
    for pts, top, _ in layer.skirts:
        gap = top - layer.grid.sample(pts[:, 0], pts[:, 1])
        assert gap.max() < surround.OUTLINE_MARGIN_M + 0.05


def test_away_from_the_outline_rings_are_the_resampled_terrain():
    terrain_for, surface_for = sources_for(rough)
    layer = surround.layers(REGIONS, terrain_for, surface_for)[0]
    g = layer.grid
    far = ~shapely.intersects_xy(UNION.buffer(1.0), g.E, g.N)
    assert far.sum() > 0.5 * g.Z.size
    assert np.allclose(g.Z[far], terrain_for(layer.box, surround.RINGS[0].cell_m).sample(g.E[far], g.N[far]))


def test_mesh_faces_up_and_skirts_face_out():
    terrain_for, surface_for = sources_for(rough)
    layer = surround.layers(REGIONS, terrain_for, surface_for)[0]
    origin = (547400, 120750)
    mesh = surround.ring_mesh(layer, origin)
    nrm = mesh.face_normals  # glTF y-up: east x, up y, north -z
    ground, wall = nrm[:, 1] > 0.5, np.abs(nrm[:, 1]) < 1e-6
    assert (ground | wall).all() and ground.sum() == 2 * layer.keep.sum()
    c = mesh.triangles_center[wall]
    out = np.column_stack([c[:, 0] + origin[0] + 0.5 * nrm[wall, 0], -c[:, 2] + origin[1] - 0.5 * nrm[wall, 2]])
    back = np.column_stack([c[:, 0] + origin[0] - 0.5 * nrm[wall, 0], -c[:, 2] + origin[1] + 0.5 * nrm[wall, 2]])
    assert not shapely.intersects_xy(UNION, out[:, 0], out[:, 1]).any()  # a step out lands outside the world
    assert shapely.contains_xy(UNION, back[:, 0], back[:, 1]).all()       # and a step back lands inside it


def test_texture_coordinates_are_from_the_world_origin_and_keep_the_grass_tiling():
    """#102: absolute BNG metres are ~94,000 tiles, past Unreal's float16 UVs and coarse in float32. From the world
    origin they stay within the contract's limit (test_unreal_contract.UV_MAX), and one metre is still 1/tile (the
    outer ring's grass Ring.uv_scale times larger: 1.4 m tiles, ground batch)."""
    from vuckfield import meshes
    terrain_for, surface_for = sources_for(rough)
    for ring, layer in zip(surround.RINGS, surround.layers(REGIONS, terrain_for, surface_for)):
        mesh = surround.ring_mesh(layer, (547400, 120750), ring.uv_scale)
        uv = np.asarray(mesh.visual.uv)
        assert np.abs(uv).max() < 8192
        ground = np.flatnonzero(mesh.face_normals[:, 1] > 0.5)[:50]
        for f in mesh.faces[ground]:  # ground cells: uv = (east, north) metres from the origin / tile
            east, north = mesh.vertices[f, 0], -mesh.vertices[f, 2]
            assert np.allclose(uv[f] * meshes._tile("grass") * ring.uv_scale, np.column_stack([east, north]),
                               atol=1e-6)
        # skirts (D32.2): u = east + north from the origin, so it runs a metre a metre along the loop with no seam,
        # v the height
        walls = np.flatnonzero(np.abs(mesh.face_normals[:, 1]) < 1e-6)
        assert len(walls)
        for f in mesh.faces[walls[:: max(len(walls) // 200, 1)]]:
            east, up, north = mesh.vertices[f, 0], mesh.vertices[f, 1], -mesh.vertices[f, 2]
            assert np.allclose(uv[f] * meshes._tile("grass") * ring.uv_scale, np.column_stack([east + north, up]),
                               atol=1e-6)


def test_build_writes_glb_and_manifest(tmp_path):
    terrain_for, surface_for = sources_for(rough)
    out = surround.build(WORLD, out_dir=tmp_path, terrain_for=terrain_for, surface_for=surface_for, aprons=APRON)
    assert (tmp_path / "surround.glb").stat().st_size > 0
    saved = json.loads((tmp_path / "surround.json").read_text())
    assert saved["triangles"] == out["triangles"] == sum(r["triangles"] for r in out["rings"])
    assert saved["regions"] == WORLD["regions"] and saved["surround_version"] == surround.SURROUND_VERSION
    assert out["triangles"] < 250_000  # coarse: about as much as one region's terrain
    reach = surround.RINGS[-1].reach_m
    assert out["bounds_local_m"]["x_east"][1] - out["bounds_local_m"]["x_east"][0] >= 2 * reach


def test_rings_fit_round_the_real_data():
    """The real cached DTMs (EA WCS resamples, regions' 1 m DTMs), where this machine has them."""
    boxes = surround.ring_boxes(BOXES)
    cached = [surround.CACHE_DIR / "surround" / f"dtm_{ring.cell_m:g}m_{b[0]:.0f}_{b[1]:.0f}_{b[2]:.0f}_{b[3]:.0f}.tif"
              for ring, b in zip(surround.RINGS, boxes)]
    cached += [r.cache_dir / "dtm_1m.tif" for r in REGIONS]
    if not all(p.exists() for p in cached):
        pytest.skip("surround or region DTMs not cached here (python -m vuckfield surround fetches them)")
    terrain_for, surface_for = surround.default_sources()
    surfaces = {r.id: surface_for(r) for r in REGIONS}
    if not all(regions.built(r.id) for r in REGIONS):  # stale ones too, with VUCKFIELD_TEST_BUILD=0 (D108.2)
        pytest.skip("regions not built here, or built from other inputs (their manifests list the aprons)")
    aprons = surround.built_aprons(REGIONS)
    layers = surround.layers(REGIONS, terrain_for, lambda r: surfaces[r.id], aprons)
    assert_rings_fit(layers, lambda r: surfaces[r.id])
    for r in REGIONS:  # against each apron's drawn ground itself, at 0.5 m
        for w, s, e, n in aprons[r.id]:
            E, N = np.meshgrid(np.arange(w, e + 0.25, 0.5), np.arange(s, n + 0.25, 0.5))
            over = (layers[0].grid.sample(E, N) - surfaces[r.id].sample(E, N)).max()
            assert over < 0, f"the ring stands {over:.2f} m above {r.id}'s apron at {(w, s, e, n)}"
