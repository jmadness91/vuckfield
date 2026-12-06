import json
from pathlib import Path

import numpy as np
import pytest
import trimesh

from vuckfield import world

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


def fake_build(tmp_path, a_end=(10000.0, 0.0), b_start=(10000.0, 0.0)):
    """Two regions side by side: a (origin 1000, 2000) and b (origin 1200, 2000), 200 m east of it.
    a's walk ends at its local (100 m, 0), b's starts at its local (-100 m, 0): the same BNG point."""
    def manifest(rid, origin, walk):
        return {"region": rid, "name": rid.upper(), "coordinates": {"origin_bng": origin},
                "player_start": {"location_cm": [0.0, 0.0, 500.0], "yaw_deg": 0.0}, "walks": [walk]}
    a = manifest("a", {"e": 1000, "n": 2000}, {"id": "east", "length_m": 100.0,
                                               "points_cm": [[0.0, 0.0, 500.0], [a_end[0], a_end[1], 500.0]]})
    b = manifest("b", {"e": 1200, "n": 2000}, {"id": "on", "length_m": 50.0,
                                               "points_cm": [[b_start[0] - 20000.0, b_start[1], 500.0], [-5000.0, 0.0, 500.0]]})
    for m in (a, b):
        d = tmp_path / "regions" / m["region"]
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps(m))
    return tmp_path / "regions"


DEF = {"id": "w", "name": "W", "origin_bng": {"e": 1000, "n": 2000}, "regions": ["a", "b"], "start_region": "a",
       "walks": [{"id": "across", "legs": [["a", "east"], ["b", "on"]]}]}


def test_regions_sit_at_their_bng_offsets(tmp_path):
    w = world.build(DEF, fake_build(tmp_path), tmp_path / "world")
    assert {r["id"]: r["offset_cm"] for r in w["regions"]} == {"a": [0.0, 0.0, 0.0], "b": [20000.0, 0.0, 0.0]}
    assert (tmp_path / "world" / "manifest.json").exists()


def test_a_walk_across_the_seam_is_one_continuous_route(tmp_path):
    (walk,) = world.build(DEF, fake_build(tmp_path), tmp_path / "world")["walks"]
    pts = np.array(walk["points_cm"])
    assert pts[:, 0].tolist() == [0.0, 10000.0, 15000.0]  # the seam point once, then on into b
    assert walk["seam_gaps_m"] == [0.0] and walk["length_m"] == 150.0


def test_legs_that_do_not_meet_are_refused(tmp_path):
    with pytest.raises(ValueError, match="do not meet"):
        world.build(DEF, fake_build(tmp_path, b_start=(10000.0, 300.0)), tmp_path / "world")  # 3 m apart


def test_missing_leg_or_unbuilt_region_is_refused(tmp_path):
    bad = {**DEF, "walks": [{"id": "x", "legs": [["a", "nope"]]}]}
    with pytest.raises(ValueError, match="no walk"):
        world.build(bad, fake_build(tmp_path), tmp_path / "world")
    with pytest.raises(FileNotFoundError, match="not built"):
        world.build({**DEF, "regions": ["a", "c"]}, fake_build(tmp_path / "x"), tmp_path / "world")


def _edge_heights(region_id, axis, value):
    """Terrain vertices of a built region lying on the BNG line axis=value: {(e, n): height}."""
    m = regions.manifest(region_id)
    o = m["coordinates"]["origin_bng"]
    v = trimesh.load(regions.path(region_id) / "terrain.glb", force="mesh").vertices  # x east, y up, z south
    e, n, z = v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]
    on = np.abs((e if axis == "e" else n) - value) < 1e-3
    return {(round(a, 2), round(b, 2)): h for a, b, h in zip(e[on], n[on], z[on])}


def _seams():
    """Shared edges between the world's regions: (a, b, axis, value, overlap range)."""
    d = json.loads((ROOT / "world.json").read_text())
    boxes = {r: json.loads((ROOT / "regions" / f"{r}.json").read_text())["bbox_bng"] for r in d["regions"]}
    out = []
    for i, a in enumerate(d["regions"]):
        for b in d["regions"][i + 1:]:
            A, B = boxes[a], boxes[b]
            for lo, hi in (("max_n", "min_n"), ("min_n", "max_n")):
                if A[lo] == B[hi] and min(A["max_e"], B["max_e"]) > max(A["min_e"], B["min_e"]):
                    out.append((a, b, "n", A[lo]))
            for lo, hi in (("max_e", "min_e"), ("min_e", "max_e")):
                if A[lo] == B[hi] and min(A["max_n"], B["max_n"]) > max(A["min_n"], B["min_n"]):
                    out.append((a, b, "e", A[lo]))
    return out


SEAMS = _seams() if (ROOT / "world.json").exists() else []


@pytest.mark.parametrize("a, b, axis, value", SEAMS, ids=[f"{a}|{b}" for a, b, _, _ in SEAMS])
def test_terrain_meets_without_a_step_at_every_seam(a, b, axis, value):
    if not (regions.built(a) and regions.built(b)):
        pytest.skip(f"{a} and {b} must be built")
    ha, hb = _edge_heights(a, axis, value), _edge_heights(b, axis, value)
    shared = sorted(set(ha) & set(hb))
    assert len(shared) > 50, f"only {len(shared)} shared seam vertices: grids misaligned?"
    step = max(abs(ha[k] - hb[k]) for k in shared)
    assert step < 0.01, f"terrain steps up to {step:.3f} m across the {a}|{b} seam"


@pytest.mark.parametrize("a, b, axis, value", SEAMS, ids=[f"{a}|{b}" for a, b, _, _ in SEAMS])
def test_no_building_is_drawn_twice_or_dropped_at_a_seam(a, b, axis, value):
    """On what the builds actually drew (manifest building_ids): no building in both regions, and every
    building whose raw-OSM centroid lies in either region, among those crossing the seam, drawn by one."""
    if not (regions.built(a) and regions.built(b)):
        pytest.skip(f"{a} and {b} must be built")
    import shapely
    from vuckfield import osm
    from vuckfield.region import Region
    A, B = set(regions.manifest(a)["building_ids"]), set(regions.manifest(b)["building_ids"])
    twice = sorted(A & B)
    assert not twice, f"drawn by both {a} and {b}: {twice}"
    ra, rb = Region.load(a), Region.load(b)
    line = shapely.LineString([(value, -1e7), (value, 1e7)] if axis == "e" else [(-1e7, value), (1e7, value)])
    covered = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in (ra, rb)])
    candidates = {}
    for r in (ra, rb):
        if not (r.cache_dir / "map.osm").exists():
            pytest.skip(f"{r.id}: OSM not cached")
        for w in osm.read_ways(r.cache_dir / "map.osm"):
            if "building" in w.tags and w.closed and w.polygon().is_valid and w.polygon().area >= 4.0                     and w.polygon().intersects(line) and covered.contains(w.polygon().centroid):
                candidates[w.id] = w
    assert candidates, "no buildings cross this seam: is the seam where the test thinks it is?"
    dropped = sorted(i for i in candidates if i not in A and i not in B)
    assert not dropped, f"cross the {a}|{b} seam inside the world but neither region draws them: {dropped}"
