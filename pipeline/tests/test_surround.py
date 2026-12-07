"""The coarse ground round the world (#17), on synthetic terrain: no download, so it runs in CI too."""
import json

import numpy as np
import shapely

from vuckfield import surround, world
from vuckfield.terrain import Terrain

BOXES = [(547400, 119500, 547800, 120150), (547200, 120150, 547800, 120700), (546900, 120700, 547900, 122000),
         (547800, 119500, 548600, 120700)]  # the four regions of 2026-12-07


def hills(box, cell):
    """A rolling synthetic DTM over box (plus a margin), 30-80 m like the Weald round Uckfield."""
    west, south, east, north = box[0] - 2 * cell, box[1] - 2 * cell, box[2] + 2 * cell, box[3] + 2 * cell
    es = np.arange(west, east, cell) + cell / 2
    ns = np.arange(north, south, -cell) - cell / 2
    E, N = np.meshgrid(es, ns)
    return Terrain(55 + 20 * np.sin(E / 900.0) * np.cos(N / 700.0), west, north, cell)


def test_rings_nest_and_each_outline_lies_on_the_next_rings_grid():
    boxes = surround.ring_boxes(BOXES)
    inner = shapely.union_all([shapely.box(*b) for b in BOXES])
    for ring, box, nxt in zip(surround.RINGS, boxes, list(surround.RINGS[1:]) + [None]):
        assert shapely.box(*box).contains(inner)
        assert all(v % ring.cell_m == 0 for v in box)
        if nxt:  # so the coarser ring has vertices exactly on this ring's outline: no gap between them
            assert all(v % nxt.cell_m == 0 for v in box)
        inner = shapely.box(*box)
    assert all(v % surround.RINGS[0].cell_m == 0 for b in BOXES for v in b)  # region outlines on the finest grid


def test_vertices_sink_under_the_finer_layer_and_on_its_outline_only():
    finer = shapely.union_all([shapely.box(*b) for b in BOXES])
    ring = surround.RINGS[0]
    e = np.array([547500.0, 547800.0, 547400.0, 547300.0, 547200.0, 549000.0])
    n = np.array([119800.0, 120150.0, 119500.0, 120400.0, 120400.0, 120000.0])
    # inside; on the seam between regions (inside the union); on the outline (twice); outside
    assert surround.drops(e, n, finer, ring).tolist() == [ring.drop_m, ring.drop_m, ring.edge_drop_m, ring.drop_m,
                                                          ring.edge_drop_m, 0.0]


def test_ring_faces_up_and_sits_on_the_terrain_outside_the_finer_layer():
    finer = shapely.union_all([shapely.box(*b) for b in BOXES])
    box = surround.ring_boxes(BOXES)[0]
    terrain = hills(box, 25.0)
    mesh = surround.ring_mesh(box, surround.RINGS[0], terrain, finer, (547400, 120750))
    assert (mesh.face_normals[:, 1] > 0).all()  # glTF y-up: every triangle faces the sky
    v = mesh.vertices
    e, n, z = v[:, 0] + 547400, -v[:, 2] + 120750, v[:, 1]
    outside = ~shapely.intersects_xy(finer, e, n)
    assert np.allclose(z[outside], terrain.sample(e[outside], n[outside]))
    assert np.allclose(z[~outside & shapely.contains_xy(finer, e, n)],
                       terrain.sample(e, n)[~outside & shapely.contains_xy(finer, e, n)] - surround.RINGS[0].drop_m)


def test_build_writes_glb_and_manifest(tmp_path, monkeypatch):
    definition = world.load_definition()
    out = surround.build(definition, out_dir=tmp_path, terrain_for=lambda box, cell: hills(box, cell))
    assert (tmp_path / "surround.glb").stat().st_size > 0
    saved = json.loads((tmp_path / "surround.json").read_text())
    assert saved["triangles"] == out["triangles"] == sum(r["triangles"] for r in out["rings"])
    assert len(out["rings"]) == len(surround.RINGS)
    assert out["triangles"] < 250_000  # coarse: about as much as one region's terrain
    reach = surround.RINGS[-1].reach_m
    assert out["bounds_local_m"]["x_east"][1] - out["bounds_local_m"]["x_east"][0] >= 2 * reach
