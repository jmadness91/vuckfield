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


def test_a_region_built_against_a_neighbours_old_shift_is_refused(tmp_path):
    regions_dir = fake_build(tmp_path)
    for rid, own, seen in (("a", (-1.8, 1.5), (-1.8, 1.0)), ("b", (-1.8, 1.2), (-1.8, 1.5))):  # b was rebuilt since
        m = json.loads((regions_dir / rid / "manifest.json").read_text())
        other = "b" if rid == "a" else "a"
        m["osm_alignment"] = {"dx_east_m": own[0], "dy_north_m": own[1],
                              "nearby": {other: {"dx_east_m": seen[0], "dy_north_m": seen[1]}}}
        (regions_dir / rid / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="region a was built with an older OSM shift for b"):
        world.build(DEF, regions_dir, tmp_path / "world")


def test_offsets_follow_unreal_axes_east_x_north_minus_y():
    origin = {"e": 1000, "n": 2000}
    assert world.offset_cm({"e": 1000, "n": 2300}, origin) == [0.0, -30000.0, 0.0]  # 300 m north
    assert world.offset_cm({"e": 950, "n": 1900}, origin) == [-5000.0, 10000.0, 0.0]  # 50 m west, 100 m south


def test_a_step_at_the_seam_is_refused_too(tmp_path):
    regions_dir = fake_build(tmp_path)
    m = json.loads((regions_dir / "b" / "manifest.json").read_text())
    m["walks"][0]["points_cm"][0][2] += 20.0  # b's walk starts 20 cm higher than a's ends
    (regions_dir / "b" / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="do not meet"):
        world.build(DEF, regions_dir, tmp_path / "world")


class _Slope:
    """Ground rising 5 cm per metre east, so a height mismatch at a cut would show."""

    def sample(self, e, n):
        return 10.0 + 0.05 * np.asarray(e, dtype=float)


def _box_region(rid, min_e, max_e):
    from vuckfield.region import Region
    return Region(id=rid, name=rid, min_e=min_e, min_n=0, max_e=max_e, max_n=200, origin_e=(min_e + max_e) / 2,
                  origin_n=100, mesh_spacing_m=2.0)


def test_a_road_crossing_a_seam_at_a_slant_is_drawn_up_to_the_line_from_both_sides():
    """The bug the reviewer measured: square road ends through each region's crossing point left 2 m of
    New Barn Lane undrawn. Each region draws exactly its side of the line, at the same heights (D22, D23)."""
    from vuckfield import streets
    from vuckfield.osm import Way
    road = Way(1, {"highway": "residential"}, [(40.0, 60.0), (160.0, 85.5)])  # crosses e = 100 at 12 degrees
    a, b, both = _box_region("a", 0, 100), _box_region("b", 100, 200), _box_region("ab", 0, 200)
    def drawn(region):
        plan = streets.plan([road], [], [], region)
        meshes_ = [streets.surface_mesh(g, region, _Slope(), lift, "tarmac")
                   for g, lift in ((plan.carriageway, streets.LIFT_CARRIAGEWAY_M), (plan.paved, streets.LIFT_PAVED_M))]
        tops = []
        for m in meshes_:
            up = m.faces[m.face_normals[:, 1] > 0.5]
            v = m.vertices  # glTF y-up local -> BNG (e, n, z)
            tops.append((np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]]),
                         m.area_faces[m.face_normals[:, 1] > 0.5].sum(), up))
        return tops
    for (va, aa, fa), (vb, ab, fb), (_, aab, _) in zip(drawn(a), drawn(b), drawn(both)):
        assert va[fa][:, :, 0].max() <= 100.0 + 1e-6 and vb[fb][:, :, 0].min() >= 100.0 - 1e-6
        assert aa + ab == pytest.approx(aab, rel=1e-6)  # nothing missing, nothing doubled
        cut_a, cut_b = va[np.unique(fa)], vb[np.unique(fb)]
        cut_a, cut_b = cut_a[np.abs(cut_a[:, 0] - 100) < 1e-6], cut_b[np.abs(cut_b[:, 0] - 100) < 1e-6]
        # The same stretch of the line, at the same height on both sides.
        assert [cut_a[:, 1].min(), cut_a[:, 1].max()] == pytest.approx([cut_b[:, 1].min(), cut_b[:, 1].max()], abs=1e-6)
        assert np.ptp(np.concatenate([cut_a[:, 2], cut_b[:, 2]])) < 1e-4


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


def _shared_line(ra, rb, axis, value):
    """The stretch of the line axis=value that two regions share (forge-rise meets west-park on E 546900 only from
    N 120500 to 120700; the line goes on, along west-park|town-centre's seam), and its range along the line."""
    import shapely
    lo, hi = ((max(ra.min_n, rb.min_n), min(ra.max_n, rb.max_n)) if axis == "e"
              else (max(ra.min_e, rb.min_e), min(ra.max_e, rb.max_e)))
    ends = [(value, lo), (value, hi)] if axis == "e" else [(lo, value), (hi, value)]
    return shapely.LineString(ends), lo, hi


def _raw_ways(ra, rb):
    """Both regions' raw OSM ways (ownership and crossings are decided on raw OSM, D21), by id."""
    from vuckfield import osm
    out = {}
    for r in (ra, rb):
        if not (r.cache_dir / "map.osm").exists():
            pytest.skip(f"{r.id}: OSM not cached")
        out.update({w.id: w for w in osm.read_ways(r.cache_dir / "map.osm")})
    return out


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
    building whose raw-OSM centroid lies in either region, among those crossing the stretch of the seam the two
    share, drawn by one. Raw OSM puts no building across some seams (new-barn-lane|forge-rise, west-park|forge-rise):
    there is then nothing to drop."""
    if not (regions.built(a) and regions.built(b)):
        pytest.skip(f"{a} and {b} must be built")
    import shapely
    from vuckfield.region import Region
    A, B = set(regions.manifest(a)["building_ids"]), set(regions.manifest(b)["building_ids"])
    twice = sorted(A & B)
    assert not twice, f"drawn by both {a} and {b}: {twice}"
    ra, rb = Region.load(a), Region.load(b)
    line, _, _ = _shared_line(ra, rb, axis, value)
    covered = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in (ra, rb)])
    candidates = {i: w for i, w in _raw_ways(ra, rb).items()
                  if "building" in w.tags and w.closed and w.polygon().is_valid and w.polygon().area >= 4.0
                  and w.polygon().intersects(line) and covered.contains(w.polygon().centroid)}
    dropped = sorted(i for i in candidates if i not in A and i not in B)
    assert not dropped, f"cross the {a}|{b} seam inside the world but neither region draws them: {dropped}"


@pytest.mark.parametrize("a, b, axis, value", SEAMS, ids=[f"{a}|{b}" for a, b, _, _ in SEAMS])
def test_a_deck_near_a_seam_is_a_deck_to_both_regions(a, b, axis, value):
    """#32: a region shapes its ground as far as the street plan reaches past its edge (streets.REACH_M), so a bridge
    its neighbour draws within that reach must be a deck to it too (bridges.find_decks' reach), or it levels the
    ground round the road as if on the ground: ringles-cross's track bridge 682003870, 8.5 m south of budletts' edge in
    raw OSM, stepped the seam's terrain 0.010 m. Each region lists the decks it draws (`bridges`) and those past its
    edge it shapes round (`bridges_past_edge`), never one in both; every deck one draws whose raw bridge way lies within
    REACH_M less 5 m (more than any region's OSM shift) of the other's box is in the other's lists."""
    if not (regions.built(a) and regions.built(b)):
        pytest.skip(f"{a} and {b} must be built")
    import shapely
    from vuckfield import streets
    from vuckfield.region import Region
    M = {r: regions.manifest(r) for r in (a, b)}
    # regions.built: from the inputs they read now, so a manifest without the key is this code's fault
    assert all("bridges_past_edge" in m for m in M.values()), "the manifest lists no decks past the edge"
    listed = {}
    for r, m in M.items():
        drawn, past = {d["bridge_way"] for d in m["bridges"]}, set(m["bridges_past_edge"])
        assert not drawn & past, f"{r} lists decks as both drawn and past its edge: {sorted(drawn & past)}"
        listed[r] = drawn | past
    ways = _raw_ways(Region.load(a), Region.load(b))
    for mine, other in ((a, b), (b, a)):
        o = Region.load(other)
        near = shapely.box(o.min_e, o.min_n, o.max_e, o.max_n).buffer(streets.REACH_M - 5.0, join_style="mitre")
        missing = sorted(d["bridge_way"] for d in M[mine]["bridges"]
                         if d["bridge_way"] in ways and ways[d["bridge_way"]].line().intersects(near)
                         and d["bridge_way"] not in listed[other])
        assert not missing, f"{mine} draws decks {missing} within reach of {other}, which shapes its ground as if none"


def test_ringles_cross_track_bridge_is_drawn_by_one_region_and_shaped_round_by_both():
    """#32's case, named: the deck of track bridge 682003870 (8.5 m south of budletts in raw OSM) is drawn by
    ringles-cross and lies past budletts' edge."""
    if not (regions.built("ringles-cross") and regions.built("budletts")):
        pytest.skip("ringles-cross and budletts must be built")
    rc, bud = regions.manifest("ringles-cross"), regions.manifest("budletts")
    assert "bridges_past_edge" in bud, "the manifest lists no decks past the edge"
    assert 682003870 in {d["bridge_way"] for d in rc["bridges"]}
    assert 682003870 in bud["bridges_past_edge"]
    assert 682003870 not in {d["bridge_way"] for d in bud["bridges"]}


def test_houses_sharing_a_roof_across_a_seam_take_one_material():
    """#69: a semi split by a seam is drawn half by each region (D21). Each region matches its half with the other
    (manifest roof_seam_pairs: [this house, that one, both materials as chosen here, one roof?]); the region drawing
    the other half must list the same pair and choose the same materials, and a pair sharing a roof (D60) must be
    drawn in one material. Over every built region, corners too; and the pairs must be there to check (most of
    across_seam, counted apart from them: houses touching a house another region draws)."""
    d = json.loads((ROOT / "world.json").read_text())
    built = [r for r in d["regions"] if regions.built(r)]
    if len(built) < 2:
        pytest.skip("needs the world's regions built")
    M = {r: regions.manifest(r) for r in built}
    if any("roof_seam_pairs" not in m for m in M.values()):
        pytest.skip("built before #69: rebuild")
    drawn_by = {i: r for r, m in M.items() for i in m["building_ids"]}
    listed = {r: {(p[0], p[1]): p for p in m["roof_seam_pairs"]} for r, m in M.items()}
    checked = 0
    for r in built:
        for (mine, theirs), p in listed[r].items():
            other = drawn_by.get(theirs)
            if other is None:
                continue  # outside the world (Sand Ridge, past nursery-lane): nobody draws it
            q = listed[other].get((theirs, mine))
            assert q is not None, f"{r} pairs {mine} with {theirs}, which {other} draws without pairing it back"
            assert (p[2], p[3], p[4]) == (q[3], q[2], q[4]), f"{r} and {other} choose apart: {p} against {q}"
            assert not p[4] or p[2] == p[3], f"one roof across the {r}|{other} seam in two materials: {p}"
            checked += 1
    across = sum(m["counts"]["roof_pairs"]["across_seam"] for m in M.values())
    assert checked >= 0.8 * across - 4, f"only {checked} seam pairs listed against {across} houses touching across"


def _road_triangles(region_id, axis, value, band=8.0):
    """Every road, footway and landmark-road triangle a built region draws within `band` m of the line
    axis=value, in BNG: (k, 3, 3) of (e, n, z)."""
    from vuckfield.region import Region
    m = regions.manifest(region_id)
    o = m["coordinates"]["origin_bng"]
    road_landmarks = {f"landmark_{lm['id']}" for lm in Region.load(region_id).landmarks if lm["osm"].startswith("highway=")}
    tris = []
    for key in ["roads", *sorted(road_landmarks)]:
        mesh = trimesh.load(regions.path(region_id) / m["files"][key]["file"], force="mesh")
        v = mesh.vertices  # glTF: x east, y up, z south
        bng = np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]])[mesh.faces]
        c = bng[:, :, 0 if axis == "e" else 1]
        tris.append(bng[(c.min(axis=1) <= value + band) & (c.max(axis=1) >= value - band)])
    return np.concatenate(tris)


def _cover(tris, along, axis, value):
    """For points on the line at `along`: covered by any triangle, and the drawn height there."""
    pts = np.column_stack([np.full_like(along, value), along] if axis == "e" else [along, np.full_like(along, value)])
    hit, z = np.zeros(len(pts), bool), np.full(len(pts), np.nan)
    for t in tris:
        a, b, c = t[:, :2]
        den = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(den) < 1e-9:
            continue
        px, py = pts[:, 0] - a[0], pts[:, 1] - a[1]
        u = (px * (c[1] - a[1]) - py * (c[0] - a[0])) / den
        w = ((b[0] - a[0]) * py - (b[1] - a[1]) * px) / den
        inside = (u >= -1e-7) & (w >= -1e-7) & (u + w <= 1 + 1e-7)
        zz = t[0, 2] + u * (t[1, 2] - t[0, 2]) + w * (t[2, 2] - t[0, 2])
        z = np.where(inside & ~(hit & (z > zz)), zz, z)  # the top surface where roads overlap
        hit |= inside
    return hit, z


@pytest.mark.parametrize("a, b, axis, value", SEAMS, ids=[f"{a}|{b}" for a, b, _, _ in SEAMS])
def test_roads_carry_on_across_every_seam_without_a_gap_or_step(a, b, axis, value):
    """Along the seam line, both regions draw road over exactly the same stretches, at the same height.
    Found 2 m of New Barn Lane missing when each region shifted OSM by its own offset (D22). Where raw OSM takes no
    road across the shared stretch (west-park|forge-rise), both must still draw alike, but nothing need be drawn."""
    if not (regions.built(a) and regions.built(b)):
        pytest.skip(f"{a} and {b} must be built")
    from vuckfield import osm
    from vuckfield.region import Region
    ra, rb = Region.load(a), Region.load(b)
    line, lo, hi = _shared_line(ra, rb, axis, value)
    step = 0.02
    along = np.arange(lo + step / 2, hi, step)
    ha, za = _cover(_road_triangles(a, axis, value), along, axis, value)
    hb, zb = _cover(_road_triangles(b, axis, value), along, axis, value)
    if any(w.line().intersects(line) for w in osm.roads(list(_raw_ways(ra, rb).values()))):
        assert ha.sum() > 100, "no road crosses this seam: is the seam where the test thinks it is?"
    differ = np.flatnonzero(ha != hb)
    runs = np.split(differ, np.flatnonzero(np.diff(differ) > 1) + 1) if len(differ) else []
    worst = max((len(r) for r in runs), default=0) * step
    where = along[max(runs, key=len)[0]] if runs else None
    assert worst <= 0.1, f"road drawn on one side only for {worst:.2f} m at {axis}={value}, {where:.1f} along"
    both = ha & hb
    step_m = np.abs(za[both] - zb[both]).max(initial=0.0)
    assert step_m < 0.02, f"road surface steps {step_m:.3f} m across the {a}|{b} seam"


def test_water_carries_on_across_every_seam_at_the_same_level():
    """The River Uck crosses town-centre|west-park. Each region fitted its level on its own surface, which
    repeats its edge past the region, and the river stepped 1.4 m at the seam (GroundBeyond fixed it); then 0.15 m,
    each fitting over its own reach (#37: the level is now pinned where the river crosses an edge); then 0.023 m at the
    Uck and Framfield Stream confluence, and a sliver drawn by one side only (#50)."""
    if not all(regions.built(r) for a, b, _, _ in SEAMS for r in (a, b)):
        pytest.skip("every world region must be built")

    def on_line(rid, axis, value, lo, hi):
        """{position along the seam (mm): water height} for water vertices on the seam's shared stretch."""
        m = regions.manifest(rid)
        if "water" not in m["files"]:
            return {}
        o = m["coordinates"]["origin_bng"]
        v = trimesh.load(regions.path(rid) / m["files"]["water"]["file"], force="mesh").vertices
        e, n, z = v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]
        across, along = (e, n) if axis == "e" else (n, e)
        on = (np.abs(across - value) < 1e-3) & (along >= lo) & (along <= hi)
        return {int(round(a * 1000)): h for a, h in zip(along[on], z[on])}

    from vuckfield.region import Region
    crossed = []
    for a, b, axis, value in SEAMS:
        ra, rb = Region.load(a), Region.load(b)
        lo, hi = ((max(ra.min_n, rb.min_n), min(ra.max_n, rb.max_n)) if axis == "e"
                  else (max(ra.min_e, rb.min_e), min(ra.max_e, rb.max_e)))
        za, zb = on_line(a, axis, value, lo, hi), on_line(b, axis, value, lo, hi)
        if za or zb:
            crossed.append(f"{a}|{b}")
            ka, kb = np.array(sorted(za)), np.array(sorted(zb))
            # #50: the same stretches from both sides (each side's seam vertices are the other's, to 2 mm)
            for mine, other, side in ((ka, kb, a), (kb, ka, b)):
                gap = np.abs(mine[:, None] - other[None, :]).min(axis=1) if len(other) else np.full(len(mine), np.inf)
                assert (gap <= 2).all(), (f"water on the {a}|{b} seam at {mine[gap > 2][:3] / 1000} drawn by {side} "
                                          f"only")
            shared = sorted(set(za) & set(zb))
            assert len(shared) >= 2, f"water on the {a}|{b} seam drawn from one side only"
            step = max(abs(za[k] - zb[k]) for k in shared)
            assert step < 0.005, f"water steps {step:.3f} m across the {a}|{b} seam"
    assert crossed, "no water crosses any seam: the River Uck crosses town-centre|west-park"


def test_water_flows_alike_across_every_seam():
    """#156: both sides of a seam give its water vertices the same flow (COLOR_0: direction and speed), so a material
    panning along it shows no line there. A speed read from the fitted level's fall differed by 0.22 m/s at
    harlands|hempstead (each region fits over its own reach); a direction would differ where one side reversed a
    line the other did not."""
    if not all(regions.built(r) for a, b, _, _ in SEAMS for r in (a, b)):
        pytest.skip("every world region must be built")
    from vuckfield.region import Region

    def on_line(rid, axis, value, lo, hi):
        """{position along the seam (mm): COLOR_0 of every vertex there (k, 4)} on the seam's shared stretch (a
        position holds two or three vertices, one per face fan)."""
        got = regions.water_vertices(rid)
        if got is None:
            return {}
        e, n, _, c, _ = got
        across, along = (e, n) if axis == "e" else (n, e)
        on = (np.abs(across - value) < 1e-3) & (along >= lo) & (along <= hi)
        out = {}
        for a, col in zip(along[on], c[on]):
            out.setdefault(int(round(a * 1000)), []).append(col.astype(int))
        return {k: np.array(v) for k, v in out.items()}

    crossed = []
    for a, b, axis, value in SEAMS:
        ra, rb = Region.load(a), Region.load(b)
        lo, hi = ((max(ra.min_n, rb.min_n), min(ra.max_n, rb.max_n)) if axis == "e"
                  else (max(ra.min_e, rb.min_e), min(ra.max_e, rb.max_e)))
        ca, cb = on_line(a, axis, value, lo, hi), on_line(b, axis, value, lo, hi)
        shared = sorted(set(ca) & set(cb))
        if shared:
            crossed.append(f"{a}|{b}")
            worst = max(np.abs(ca[k][:, None] - cb[k][None, :]).max() for k in shared)
            assert worst <= 1, f"water flows differently across the {a}|{b} seam: COLOR_0 {worst} apart"
            assert any((ca[k][:, 2] > 0).all() for k in shared), f"no water moves on the {a}|{b} seam"
    assert {"town-centre|west-park", "harlands|hempstead"} <= set(crossed), crossed


class _FallsPastTheEdge:
    """Level ground to e = 100, then falling 0.5 m per metre east: a building hanging over the edge would float."""

    def sample(self, e, n):
        e = np.asarray(e, dtype=float)
        return 10.0 - 0.5 * np.clip(e - 100.0, 0.0, None) + 0 * np.asarray(n, dtype=float)


def _edge_house():
    from vuckfield.osm import Way
    return Way(7, {"building": "house"}, [(94.0, 40.0), (106.0, 40.0), (106.0, 52.0), (94.0, 52.0), (94.0, 40.0)])


def _terrain_with_apron(neighbours=()):
    import shapely
    from vuckfield import meshes
    region = _box_region("a", 0, 100)
    ground = _FallsPastTheEdge()
    surface = meshes.TerrainSurface(region, ground)
    beyond = meshes.GroundBeyond(region, surface, ground)
    world_area = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in (region, *neighbours)])
    cells = meshes.apron_cells(beyond.grid, [_edge_house().polygon()], world_area)
    return region, surface, beyond, cells, meshes.terrain_mesh(region, surface, (beyond.grid, cells))


def _bng(mesh, region):
    v = mesh.vertices  # glTF y-up local -> BNG (e, n, z)
    return np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]])


def test_a_building_past_the_worlds_edge_stands_on_ground_drawn_there():
    """#20: a region draws a building by its centroid (D21), so one on the world's edge hung up to 10 m over nothing,
    its walls stopping at the edge's height. The region now draws the ground under it (and APRON_PAD_M round it) on
    its own grid carried on past the edge, with a skirt round it, and the walls reach that ground."""
    import shapely
    from vuckfield import meshes
    region, surface, beyond, cells, mesh = _terrain_with_apron()
    v = _bng(mesh, region)
    rows, cols = surface.Z.shape
    up = mesh.face_normals[:, 1] > 0.5  # glTF y-up: the ground; the rest is the skirt
    tris = v[mesh.faces[up]]
    drawn = shapely.union_all(shapely.polygons(np.concatenate([tris[:, :, :2], tris[:, :1, :2]], axis=1)))
    assert drawn.covers(_edge_house().polygon().buffer(meshes.APRON_PAD_M - 0.01))
    assert drawn.area == pytest.approx(100 * 200 + cells.sum() * 4.0)  # nothing drawn twice
    ground = v[np.unique(mesh.faces[up])]
    assert ground[:, 0].max() == pytest.approx(108.0) and ground[:, 0].max() < 100 + meshes.REACH_BEYOND_M
    assert np.allclose(ground[:, 2], _FallsPastTheEdge().sample(ground[:, 0], ground[:, 1]))  # the DTM at every vertex
    # one surface: the apron uses the region's own vertices on the edge, so no ground point is drawn twice
    assert len(np.unique(np.round(ground[:, :2], 6), axis=0)) == len(ground)
    assert len(v) > rows * cols and np.array_equal(v[:rows * cols, 2], surface.Z.ravel())  # the grid comes first
    # the skirt: round the apron's open edge only (not along the region's own edge), APRON_SKIRT_M deep, facing out
    side = mesh.faces[~up]
    assert len(side) and np.abs(mesh.face_normals[~up][:, 1]).max() < 1e-9
    mid = v[side].mean(axis=1)
    assert (mid[:, 0] > 100.0).all()
    out_e = mesh.face_normals[~up][:, 0]
    east_face = np.abs(mid[:, 0] - 108.0) < 1e-6
    assert east_face.any() and (out_e[east_face] > 0.99).all()  # the far side faces east, away from the apron
    sv = v[np.unique(side)]
    dz = np.round(sv[:, 2] - _FallsPastTheEdge().sample(sv[:, 0], sv[:, 1]), 6)
    assert set(dz.tolist()) == {0.0, -meshes.APRON_SKIRT_M}  # from the apron's edge to APRON_SKIRT_M below it
    walls = trimesh.util.concatenate(meshes.building_meshes([_edge_house()], region, beyond))
    lowest = _bng(walls, region)[:, 2].min()
    assert lowest <= 10.0 - 0.5 * 6.0 - meshes.BUILDING_SINK_M + 1e-6  # into the ground 6 m past the edge, at 7 m
    floating = trimesh.util.concatenate(meshes.building_meshes([_edge_house()], region, surface))
    assert _bng(floating, region)[:, 2].min() > lowest + 2.5  # what it was: the edge's 10 m repeated


def test_ground_past_the_edge_stops_where_the_dtm_raster_does():
    """Nursery-lane's cached DTM reaches 10 m past its box, not 64 m: past that a raster only repeats its edge, so
    the ground beyond (and any apron) stops at the last whole grid cell with data."""
    from vuckfield import meshes
    from vuckfield.terrain import Terrain
    region = _box_region("a", 0, 100)
    dtm = Terrain(np.full((220, 120), 10.0), west=-10.0, north=210.0, res=1.0)  # 10 m past every edge
    beyond = meshes.GroundBeyond(region, meshes.TerrainSurface(region, dtm), dtm)
    assert beyond.reaches == (8.0, 8.0, 8.0, 8.0)  # cell centres to 9.5 m out: four whole 2 m cells
    assert beyond.extent().bounds == (-8.0, -8.0, 108.0, 208.0)
    import shapely
    cells = meshes.apron_cells(beyond.grid, [_edge_house().polygon()], shapely.box(0, 0, 100, 200),
                               limit=beyond.extent())
    assert cells.any() and beyond.extent().covers(shapely.union_all(
        [shapely.box(beyond.grid.es[j], beyond.grid.ns[i], beyond.grid.es[j] + 2, beyond.grid.ns[i] + 2)
         for i, j in zip(*np.nonzero(cells))]))


def test_a_building_stands_in_the_lowest_ground_along_its_walls_not_just_at_its_corners():
    """Uckfield Police Station (town-centre|new-town seam): the ground dips 0.5 m between two corners, and the wall
    over the dip stood 0.5 m above it when the base was read at the corners only."""
    from vuckfield import meshes
    from vuckfield.osm import Way

    class Ditch:  # 10 m everywhere but a ditch across the house's south wall at e = 50
        def sample(self, e, n):
            e = np.asarray(e, dtype=float)
            return 10.0 - np.clip(1.0 - np.abs(e - 50.0) / 2.0, 0.0, None) + 0 * np.asarray(n, dtype=float)

    region = _box_region("a", 0, 100)
    surface = meshes.TerrainSurface(region, Ditch())
    house = Way(8, {"building": "house"}, [(40.0, 40.0), (60.0, 40.0), (60.0, 50.0), (40.0, 50.0), (40.0, 40.0)])
    walls = trimesh.util.concatenate(meshes.building_meshes([house], region, surface))
    assert _bng(walls, region)[:, 2].min() == pytest.approx(9.0 - meshes.BUILDING_SINK_M)  # the ditch's floor, 9 m


def test_no_ground_is_drawn_past_an_edge_where_a_neighbour_is():
    """At a seam the neighbour's terrain covers the building's far side already (and draws the same heights)."""
    region, surface, beyond, cells, mesh = _terrain_with_apron(neighbours=[_box_region("b", 100, 200)])
    assert not cells.any() and len(mesh.vertices) == surface.Z.size
    from vuckfield import meshes
    walls = trimesh.util.concatenate(meshes.building_meshes([_edge_house()], region, beyond))
    assert _bng(walls, region)[:, 2].min() == pytest.approx(7.0 - meshes.BUILDING_SINK_M)  # on b's ground


def test_a_region_drawing_ground_where_another_region_now_is_is_refused(tmp_path):
    regions_dir = fake_build(tmp_path)
    for rid, (w, e) in (("a", (900, 1100)), ("b", (1100, 1300))):
        m = json.loads((regions_dir / rid / "manifest.json").read_text())
        o = m["coordinates"]["origin_bng"]
        m["coordinates"]["extent_local_m"] = {"x_east": [w - o["e"], e - o["e"]], "y_north": [-100, 100]}
        m["terrain_apron"] = {"cells": 6, "boxes_bng": [[1100.0, 1990.0, 1104.0, 1996.0]] if rid == "a" else []}
        (regions_dir / rid / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="region a draws ground past its edge where b now is"):
        world.build(DEF, regions_dir, tmp_path / "world")


def _ground_at(tris, pts):
    """Height of the up-facing triangles `tris` ((k, 3, 3) BNG) at points (m, 2); NaN where none covers a point."""
    z = np.full(len(pts), np.nan)
    for t in tris:
        a, b, c = t[:, :2]
        den = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(den) < 1e-9:
            continue
        px, py = pts[:, 0] - a[0], pts[:, 1] - a[1]
        u = (px * (c[1] - a[1]) - py * (c[0] - a[0])) / den
        w = ((b[0] - a[0]) * py - (b[1] - a[1]) * px) / den
        inside = (u >= -1e-7) & (w >= -1e-7) & (u + w <= 1 + 1e-7)
        z[inside] = (t[0, 2] + u * (t[1, 2] - t[0, 2]) + w * (t[2, 2] - t[0, 2]))[inside]
    return z


def _drawn_at(tris, pts):
    """The height of the triangles `tris` (t, 3, 3; BNG) over points (e, n); NaN where none lies."""
    import shapely
    tree = shapely.STRtree(shapely.polygons(np.concatenate([tris[:, :, :2], tris[:, :1, :2]], axis=1)))
    pi, ti = tree.query(shapely.points(pts[:, :2]), predicate="dwithin", distance=1e-9)
    out = np.full(len(pts), np.nan)
    a, b, c, p = tris[ti, 0], tris[ti, 1], tris[ti, 2], pts[pi, :2]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    ok = np.abs(d) > 1e-12
    l1 = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1])) / np.where(ok, d, 1)
    l2 = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1]) - (p[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / np.where(ok, d, 1)
    z = (1 - l1 - l2) * a[:, 2] + l1 * b[:, 2] + l2 * c[:, 2]
    out[pi[ok]] = z[ok]
    return out


def test_every_building_past_the_worlds_edge_stands_on_its_regions_ground():
    """#20 on the built world: every vertex of a building that lies outside every region of the world lies over its
    own region's terrain (the apron), and every such building's walls reach down into that ground all along the
    part of them past the edge (the footprints warped as the build warped them, D22); its base is the lowest ground
    along its walls as GroundBeyond has it, not the region's edge repeated (the 0.5 m sink alone hid that)."""
    import shapely
    from vuckfield import align, meshes, osm, sources
    from vuckfield.region import Region
    from vuckfield.terrain import Terrain
    d = json.loads((ROOT / "world.json").read_text())
    if not all(regions.built(r) for r in d["regions"]):
        pytest.skip("every world region must be built")
    rs = [Region.load(r) for r in d["regions"]]
    world_area = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n) for r in rs])
    checked, walls_checked = 0, 0
    for r in rs:
        m = regions.manifest(r.id)
        keys = ["buildings", *(f"landmark_{lm['id']}" for lm in r.landmarks if not lm["osm"].startswith("highway="))]
        pts = []
        for key in keys:
            if key in m["files"]:
                mesh = trimesh.load(regions.path(r.id) / m["files"][key]["file"], force="mesh")
                pts.append(_bng(mesh, r))
        pts = np.unique(np.round(np.concatenate(pts), 3), axis=0)
        past = pts[~shapely.contains_xy(world_area.buffer(0.01), pts[:, 0], pts[:, 1])]
        if not len(past):
            continue
        terrain = trimesh.load(regions.path(r.id) / m["files"]["terrain"]["file"], force="mesh")
        tris = _bng(terrain, r)[terrain.faces[terrain.face_normals[:, 1] > 0.5]]  # the ground, not the skirt
        drawn = tris  # the ground as drawn (graded under pavements, D58), the apron past the edge included
        c = tris.mean(axis=1)
        tris = tris[(c[:, 0] < r.min_e) | (c[:, 0] > r.max_e) | (c[:, 1] < r.min_n) | (c[:, 1] > r.max_n)]
        apron = shapely.union_all(shapely.polygons(np.concatenate([tris[:, :, :2], tris[:, :1, :2]], axis=1)))
        bare = past[~shapely.contains_xy(apron.buffer(1e-3), past[:, 0], past[:, 1])]
        assert not len(bare), f"{r.id}: {len(bare)} building vertices past the world's edge over no ground, e.g. {bare[:3]}"
        assert m["counts"]["buildings_past_world_edge"] > 0
        checked += len(past)
        # Walls: each such building's base (its lowest vertex at its corners) below the apron all along its walls.
        a = m["osm_alignment"]
        field = align.ShiftField([(r, (a["dx_east_m"], a["dy_north_m"]))] + [
            (Region.load(o), (v["dx_east_m"], v["dy_north_m"])) for o, v in a.get("nearby", {}).items()])
        ids = set(m["building_ids"])
        mine = [w for w in osm.read_ways(r.cache_dir / "map.osm") if w.id in ids]
        dtm = Terrain.from_geotiff(sources.fetch_dtm(r))
        beyond = meshes.GroundBeyond(r, meshes.TerrainSurface(r, dtm), dtm)
        for w in align.warp_ways(mine, field):
            poly = shapely.make_valid(w.polygon())
            if poly.difference(world_area).area < 1e-6:
                continue
            ring = np.asarray(w.polygon().exterior.coords)
            near = np.min(np.hypot(pts[:, None, 0] - ring[None, :, 0], pts[:, None, 1] - ring[None, :, 1]), axis=1)
            # Its base: the lowest ground along its walls as GroundBeyond has it, less the sink; a wall bottom there
            # (a terraced neighbour sharing a corner may stand lower, so not just the lowest vertex at its corners).
            along = np.asarray(w.polygon().exterior.segmentize(meshes.WALL_STEP_M).coords)
            ground = np.asarray(beyond.sample(along[:, 0], along[:, 1]), dtype=float)
            ground = np.where(np.isnan(z := _drawn_at(drawn, along)), ground, z)  # as drawn where it is drawn
            base = float(ground.min()) - meshes.BUILDING_SINK_M
            assert np.any(np.abs(pts[near < 0.05, 2] - base) < 0.01), (
                f"{r.id}: building {w.id} has no wall bottom at {base:.2f} m, the lowest ground beyond its walls")
            wall = np.asarray(w.polygon().exterior.segmentize(0.25).coords)
            wall = wall[~shapely.contains_xy(world_area, wall[:, 0], wall[:, 1])]
            ground = _ground_at(tris, wall)
            assert not np.isnan(ground).any(), f"{r.id}: building {w.id}'s wall past the edge over no ground"
            gap = base - ground.min()
            assert gap <= 1e-3, f"{r.id}: building {w.id}'s walls stop {gap:.2f} m above the ground past the edge"
            walls_checked += 1
    if not checked:
        pytest.skip("no building crosses the world's outer edge")
    assert walls_checked > 0


class _River:
    """A river cut 5 m deep from e = 92 to 108 (the DTM has no deck there); 20 m either side."""

    def sample(self, e, n):
        e = np.asarray(e, dtype=float)
        return np.where((e > 92) & (e < 108), 15.0, 20.0) + 0 * np.asarray(n, dtype=float)


class _DeckSeen(_River):
    """The surface model keeps the deck along the road."""

    def __init__(self, road):
        self.road = road

    def sample(self, e, n):
        import shapely
        on = shapely.distance(self.road, shapely.points(np.asarray(e, float), np.asarray(n, float))) < 4.0
        return np.where(on, 20.0, super().sample(e, n))


def _slanted_bridge():
    """A secondary road crossing e = 100 at 12 degrees, on a bridge from e = 88 to 112."""
    from shapely.geometry import LineString
    from vuckfield.osm import Way

    def at(e):
        return (e, 60.0 + (e - 40.0) * 25.5 / 120.0)
    return LineString([at(40.0), at(160.0)]), [Way(1, {"highway": "secondary"}, [at(40.0), at(88.0)]),
                                               Way(2, {"highway": "secondary", "bridge": "yes"}, [at(88.0), at(112.0)]),
                                               Way(3, {"highway": "secondary"}, [at(112.0), at(160.0)])]


def _drawn_with_deck(region):
    from vuckfield import bridges, meshes, streets
    line, roads = _slanted_bridge()
    ground = _River()
    surface = meshes.TerrainSurface(region, ground)
    beyond = meshes.GroundBeyond(region, surface, ground)
    (deck,) = bridges.find_decks(roads, surface, _DeckSeen(line), meshes.road_width, region, beyond)
    out, _ = streets.street_meshes(streets.plan(roads, [], [deck], region), region, surface, roads, beyond=beyond)
    tris = np.concatenate([_bng(m, region)[m.faces] for m in out])
    normals = np.concatenate([m.face_normals for m in out])  # glTF: x east, y up, z south
    areas = np.concatenate([m.area_faces for m in out])
    return deck, tris, normals, areas


def test_a_bridge_crossing_a_seam_is_drawn_up_to_the_line_from_both_sides():
    """#28: a deck's span was clipped on its centreline and drawn square from there, so on a slanted seam half its
    end fell short and half crossed into the neighbour (and its slab with it). It is now drawn whole and cut exactly
    on the region's edge; both regions find the same deck, so the two halves meet at the same height."""
    a, b, both = _box_region("a", 0, 100), _box_region("b", 100, 200), _box_region("ab", 0, 200)
    (da, ta, ka, aa), (db, tb, kb, ab), (dab, tab, kab, aab) = (_drawn_with_deck(r) for r in (a, b, both))
    na, nb, nab = ka[:, 1], kb[:, 1], kab[:, 1]
    assert (da.c0, da.c1, da.z0, da.z1) == pytest.approx((db.c0, db.c1, db.z0, db.z1))
    assert da.z0 == pytest.approx(20.0) and da.z1 == pytest.approx(20.0)
    assert ta[:, :, 0].max() <= 100.0 + 1e-6 and tb[:, :, 0].min() >= 100.0 - 1e-6
    for pick in (lambda n: n > 0.5, lambda n: n < -0.5):  # the road (and deck) on top; the slab's underside
        assert aa[pick(na)].sum() + ab[pick(nb)].sum() == pytest.approx(aab[pick(nab)].sum(), rel=1e-6)
    along = np.arange(0.01, 200.0, 0.02)
    ha, za = _cover(ta[na > 0.5], along, "e", 100.0)
    hb, zb = _cover(tb[nb > 0.5], along, "e", 100.0)
    assert ha.sum() > 300 and np.array_equal(ha, hb)  # the same stretch of the line, from both sides
    assert np.abs(za[ha] - zb[hb]).max() < 1e-4
    deck_at_seam = ha & (za > 20.0)
    across = 7.0 / np.cos(np.arctan(25.5 / 120.0))
    assert deck_at_seam.sum() * 0.02 == pytest.approx(across, abs=0.1)  # its width
    # each half's slab is closed at the cut (a deck cut on the world's edge is not hollow): a cap on the line,
    # facing out of its region, as wide as the deck and as deep as the slab
    from vuckfield import meshes
    for t, k, ar, east in ((ta, ka, aa, 1.0), (tb, kb, ab, -1.0)):
        cap = (np.abs(t[:, :, 0] - 100.0) < 1e-6).all(axis=1) & (k[:, 0] * east > 0.99)
        assert ar[cap].sum() == pytest.approx(across * meshes.DECK_THICKNESS_M, rel=1e-3)


class _Channel:
    """The River Uck's channel, falling westward 1 cm per metre (15 m at e = 100), with bad readings from e = 15 to 35
    (16.5 m) that only a region reaching west of e = 40 sees."""

    def sample(self, e, n):
        e = np.asarray(e, dtype=float)
        return np.where((e >= 15) & (e <= 35), 16.5, 14.0 + 0.01 * e) + 0 * np.asarray(n, dtype=float)


def _river_levels(region, pins=True, seams=None):
    from shapely.geometry import LineString
    from vuckfield import meshes, water
    from vuckfield.osm import Way
    ground = _Channel()
    surface = meshes.TerrainSurface(region, ground)
    beyond = meshes.GroundBeyond(region, surface, ground)
    river = Way(5, {"waterway": "river"}, [(-300.0, 100.0), (500.0, 100.0)])
    if pins:
        import shapely
        seam = shapely.MultiLineString([[(100.0, 0.0), (100.0, 200.0)]]) if seams is None else seams
        _, (p,), _ = water.build(region, [river], surface, beyond, seams=seam)
    else:
        line = river.line().intersection(beyond.extent())
        p = water.Profile(line, water.width(river) / 2, beyond)
    return p


def test_a_river_crossing_a_seam_meets_its_neighbour_at_the_same_level():
    """#37: each region fitted its never-rising level over its own reach (60 m past its edge); one saw bad readings
    downstream that the other did not, and the River Uck stepped 0.15 m at town-centre|west-park. Now each pins the
    level where the river crosses its edge to the median reading round the crossing, which both read alike."""
    a, b = _box_region("a", 0, 100), _box_region("b", 100, 200)
    old_a, old_b = _river_levels(a, pins=False), _river_levels(b, pins=False)
    assert abs(float(old_a.at([100.0], [100.0])[0]) - float(old_b.at([100.0], [100.0])[0])) > 0.05  # the bug: 0.1 m
    pa, pb = _river_levels(a), _river_levels(b)
    za, zb = float(pa.at([100.0], [100.0])[0]), float(pb.at([100.0], [100.0])[0])
    assert za == pytest.approx(zb, abs=1e-6) and za == pytest.approx(15.0, abs=0.02)
    for p in (pa, pb):
        assert (np.diff(p.c) > 0).all() and (np.diff(p.z) <= 1e-9).all()  # still never rising
    # either side of the seam, where both reach, the levels agree too
    for e in (95.0, 105.0):
        assert float(pa.at([e], [100.0])[0]) == pytest.approx(float(pb.at([e], [100.0])[0]), abs=0.05)
    # only seams are pinned: a's west edge (e = 0) is the world's edge, where nothing has to meet it and a pin would
    # only take whatever the ground reads there (here the bad readings, 15 m from it)
    from shapely.geometry import Point
    assert [round(c, 3) for c, _ in pa.pins] == [round(float(pa.line.project(Point(100.0, 100.0))), 3)]


EVERY = sorted(p.stem for p in (ROOT / "regions").glob("*.json"))


@pytest.mark.parametrize("region_id", EVERY)
def test_every_walk_stays_inside_its_own_region(region_id):
    """Review of ridgewood's join: nursery-lane's to-ridgewood leg was routed by footways into ridgewood, 43 m past
    nursery-lane's edge, along New Road and back up Lewes Road to the seam point, at heights from nursery-lane's own
    surface (up to 2.4 m over ridgewood's road); the walker turned back 22 m short of the seam. A region's walk
    is drawn on its own surface, so every point of it lies in its own bbox; a leg reaches a seam only where it
    ends on it."""
    from vuckfield.region import Region
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    r = Region.load(region_id)
    o = regions.manifest(region_id)["coordinates"]["origin_bng"]
    for w in regions.manifest(region_id).get("walks", []):
        p = np.asarray(w["points_cm"], float)
        e, n = o["e"] + p[:, 0] / 100, o["n"] - p[:, 1] / 100
        out = (e < r.min_e - 0.01) | (e > r.max_e + 0.01) | (n < r.min_n - 0.01) | (n > r.max_n + 0.01)
        assert not out.any(), (f"walk {w['id']}: {out.sum()} of {len(p)} points outside {region_id}, e.g. "
                               f"({e[out][0]:.1f}, {n[out][0]:.1f})")


@pytest.mark.parametrize("a, b, axis, value", SEAMS, ids=[f"{a}|{b}" for a, b, _, _ in SEAMS])
def test_a_tree_on_a_seam_is_drawn_once(a, b, axis, value):
    """#48: each region found a crown peak in its own edge cells, so a tree on a seam was drawn twice, its trunks
    0.7-1.7 m apart (31 pairs). Now each region searches past its edge and keeps the trees whose peak it holds: no
    two trunks drawn by the two regions stand within 2 m of each other near the seam."""
    from scipy.spatial import cKDTree
    if not (regions.built(a) and regions.built(b)):
        pytest.skip("both regions must be built")

    def trunks(rid):
        o = regions.manifest(rid)["coordinates"]["origin_bng"]
        rows = json.loads((regions.path(rid) / "trees.json").read_text())["trees"]
        p = np.array([[r[0] / 100 + o["e"], -r[1] / 100 + o["n"]] for r in rows]).reshape(-1, 2)
        return p[np.abs(p[:, 0 if axis == "e" else 1] - value) < 10]
    pa, pb = trunks(a), trunks(b)
    if not len(pa) or not len(pb):
        return
    d, i = cKDTree(pb).query(pa)
    close = d < 2.0
    assert not close.any(), (f"{close.sum()} trees drawn by both {a} and {b}, e.g. at "
                              f"{pa[close][:3].round(1).tolist()} and {pb[i[close]][:3].round(1).tolist()}")


HIDDEN_SHARE = 0.002     # of the paving the world draws, at most this much lies under the ground drawn (D58, D61)...
HIDDEN_REGION_SHARE = 0.007  # ...and in any one region this much
DEEP_SHARE = 3e-5        # ...and this much more than GRADE_MAX_M under


def _drawn_grid(region):
    """A built region's terrain grid read back from terrain.glb (the grid's vertices first, row-major south to north,
    then any apron's, #20): the exact surface drawn, sampled as meshes.TerrainSurface."""
    from vuckfield import meshes
    m = regions.manifest(region.id)
    o = m["coordinates"]["origin_bng"]
    v = trimesh.load(regions.path(region.id) / m["files"]["terrain"]["file"], force="mesh", process=False).vertices
    s = region.mesh_spacing_m
    cols, rows = int(round((region.max_e - region.min_e) / s)) + 1, int(round((region.max_n - region.min_n) / s)) + 1
    g = meshes.TerrainSurface.__new__(meshes.TerrainSurface)
    g.spacing, g.es, g.ns = s, region.min_e + s * np.arange(cols), region.min_n + s * np.arange(rows)
    g.Z = v[:rows * cols, 1].reshape(rows, cols)
    E, N = np.meshgrid(g.es, g.ns)
    assert np.abs(v[:rows * cols, 0] + o["e"] - E.ravel()).max() < 1e-3  # the grid's vertices, in order
    assert np.abs(o["n"] - v[:rows * cols, 2] - N.ravel()).max() < 1e-3
    return g


def _paving_under_the_ground(region):
    """(paving drawn m^2, m^2 of it under the ground drawn, m^2 more than GRADE_MAX_M under, the deepest point
    (depth, e, n)) in a built region: its top faces sampled on 10 points each, not only at their vertices."""
    from vuckfield import streets
    o = regions.manifest(region.id)["coordinates"]["origin_bng"]
    grid = _drawn_grid(region)
    scene = trimesh.load(regions.path(region.id) / "roads.glb", force="scene")
    tops = []
    for g in scene.geometry.values():
        if getattr(g.visual.material, "name", "")[2:] not in streets.PAVED_MATERIALS.values():  # its tops (#127)
            continue
        up = g.face_normals[:, 1] > 0.5  # glTF y-up: the surface, not its skirts
        t = g.vertices[g.faces[up]]
        tops.append(np.stack([t[..., 0] + o["e"], o["n"] - t[..., 2], t[..., 1]], axis=-1))
    t = np.concatenate(tops)
    area = 0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
                        - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1]))
    bary = np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)], float) / 3  # 10 points
    bary = (bary + 1 / 3) / 2  # pulled half way to the centroid, so no point sits on an edge
    p = np.einsum("sk,tkd->tsd", bary, t)
    depth = grid.sample(p[..., 0], p[..., 1]) - p[..., 2]
    w = np.broadcast_to(area[:, None] / len(bary), depth.shape)
    k = np.unravel_index(np.argmax(depth), depth.shape)
    return (float(area.sum()), float(w[depth > 0].sum()), float(w[depth > streets.GRADE_MAX_M].sum()),
            (float(depth[k]), float(p[k][0]), float(p[k][1])))


def test_hardly_any_paving_lies_under_the_ground_drawn():
    """#40, #65 on the built world. D52 let the 2 m grid's banks cover 8,757 m^2 of paving (3.1 %), up to 2.75 m deep;
    D58 grades the ground under and behind pavements down to them, and D61 spares what else stands on it. Under the
    ground now, at most:
    - HIDDEN_SHARE of the paving drawn (measured 2026-12: 484 m^2 of 280,000, 0.17 %);
    - HIDDEN_REGION_SHARE in any one region (harlands 0.47 %);
    - DEEP_SHARE more than GRADE_MAX_M under (0.002 %). That is where a bank stood over 2 m above an untagged
      default pavement, more than grading may cut (Snatts Road, Castle Rise), and on the world's edge, which is
      not graded (hempstead E 548750)."""
    from vuckfield.region import Region
    d = json.loads((ROOT / "world.json").read_text())
    if not all(regions.built(r) for r in d["regions"]):
        pytest.skip("every world region must be built")
    total = hidden = deep = 0.0
    for rid in d["regions"]:
        paved, under, very, worst = _paving_under_the_ground(Region.load(rid))
        assert under <= HIDDEN_REGION_SHARE * paved, (
            f"{rid}: {under:.0f} m^2 of {paved:.0f} m^2 of paving under the ground, deepest {worst[0]:.2f} m at "
            f"({worst[1]:.1f}, {worst[2]:.1f})")
        total, hidden, deep = total + paved, hidden + under, deep + very
    assert total > 100_000
    assert hidden <= HIDDEN_SHARE * total, f"{hidden:.0f} m^2 of {total:.0f} m^2 of paving under the ground"
    assert deep <= DEEP_SHARE * total, f"{deep:.1f} m^2 of paving more than its grading limit under the ground"


STEEP_SHARE = 0.0033     # of the carriageway the world draws, at most this much steeper than 15 deg (#19)...
STEEPER_SHARE = 0.0008   # ...and this much steeper than 25 deg


def _carriageway_slopes(region):
    """(area, tan of the slope) of every top face of a built region's carriageway: roads.glb's tarmac and its road
    landmarks' (the skirts, vertical, left out)."""
    o = regions.manifest(region.id)["coordinates"]["origin_bng"]
    files = ["roads.glb"] + [f"landmark_{lm['id']}.glb" for lm in region.landmarks if lm["osm"].startswith("highway=")]
    tops = []
    for f in files:
        for g in trimesh.load(regions.path(region.id) / f, force="scene").geometry.values():
            if getattr(g.visual.material, "name", "") not in ("M_tarmac", "M_landmark"):
                continue
            t = g.vertices[g.faces[g.face_normals[:, 1] > 1e-3]]
            tops.append(np.stack([t[..., 0] + o["e"], o["n"] - t[..., 2], t[..., 1]], axis=-1))
    t = np.concatenate(tops)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return 0.5 * np.abs(n[:, 2]), np.hypot(n[:, 0], n[:, 1]) / np.abs(n[:, 2])


def test_hardly_any_carriageway_is_steep():
    """#19 on the built world: a road's edge lay on the 2 m grid's bank wherever OSM draws it off the LIDAR's flat
    strip, or wider than it is, and 6,445 m^2 of carriageway (1.5 %) was steeper than 15 deg, 1,638 m^2 than 25 deg,
    up to 51 deg (Belmont Road, Eastbourne Road, Rocks Road). Each street is now levelled across (D66): measured
    2026-12, 1,273 m^2 (0.30 %) over 15 deg and 278 m^2 (0.065 %) over 25 deg. What stays steep is where levelling it
    would fill more than LEVEL_MAX_M or cut more than LEVEL_CUT_MAX_M (#75; Rocks Road, Bird in Eye Hill), where a
    house, water or a deck stops the fill or holds the cut, and where two streets meet on a slope. Losing the blend
    between streets (LEVEL_BLEND_M) costs about 160 m^2."""
    from vuckfield.region import Region
    d = json.loads((ROOT / "world.json").read_text())
    if not all(regions.built(r) for r in d["regions"]):
        pytest.skip("every world region must be built")
    area = steep = steeper = 0.0
    for rid in d["regions"]:
        a, s = _carriageway_slopes(Region.load(rid))
        area, steep, steeper = area + a.sum(), steep + a[s > np.tan(np.radians(15))].sum(), \
            steeper + a[s > np.tan(np.radians(25))].sum()
    assert area > 300_000
    assert steep <= STEEP_SHARE * area, f"{steep:.0f} m^2 of {area:.0f} m^2 of carriageway steeper than 15 deg"
    assert steeper <= STEEPER_SHARE * area, f"{steeper:.0f} m^2 of {area:.0f} m^2 of carriageway steeper than 25 deg"


NORMAL_FILES = ("terrain", "roads", "water", "rail")  # the town lane's glbs, and road landmarks (streets.py too)
AGAINST_DOT = -0.5     # a vertex normal more than 120 deg off its face points against it (#78's black line: -1)...
SOFT_DOT = -0.01       # ...and past 90.6 deg it is just past (a level face at dot -0.000 is float rounding)...
SOFT_FLIPS = 20        # ...which this many faces at most may be


def test_no_vertex_normal_points_against_its_face():
    """Normals check (#78's family) on the built world: no triangle over 0.01 m^2 in the terrain, roads, water, rail or
    road-landmark glbs has a vertex NORMAL (as the glb stores it, which Unreal lights by: the glTF import keeps it)
    more than 120 deg off the face, signed (an unsigned angle hides a flip). On d01a57c's build 104 faces had one past
    90 deg and 16 past 120 deg, down to dot -1.0:
    - water: folds where an edge is held down to its bank (43; now every water normal points straight up);
    - roads: 46 skirt quads either side of a hairpin in an outline, sharing vertices (now split at sharp turns), and
      14 steps a few centimetres tall inside a tilted paving surface (left: 11);
    - rail: a fold under the Uck deck's slab (left, dot -0.49 -> -0.26 with area-weighted normals).
    Left: 11 faces past SOFT_DOT (dot -0.28 at worst), steps shaded with their surface's normal, as smooth shading
    does. A regression of the skirts brings back about 20 past SOFT_DOT; of the water, 16 past AGAINST_DOT."""
    from vuckfield.region import Region
    d = json.loads((ROOT / "world.json").read_text())
    if not all(regions.built(r) for r in d["regions"]):
        pytest.skip("every world region must be built")
    bad, soft, n_bad = [], 0, 0
    for rid in d["regions"]:
        m = regions.manifest(rid)
        o = m["coordinates"]["origin_bng"]
        keys = list(NORMAL_FILES) + [k for k in m["files"] if k.startswith("landmark_")
                                     and any(lm["id"] == k[len("landmark_"):] and lm["osm"].startswith("highway=")
                                             for lm in Region.load(rid).landmarks)]
        for key in keys:
            f = m["files"].get(key)
            if not isinstance(f, dict) or "file" not in f:
                continue
            scene = trimesh.load(regions.path(rid) / f["file"], force="scene", process=False)
            for node in scene.graph.nodes_geometry:
                tf, gname = scene.graph[node]
                g = scene.geometry[gname]
                v, vn = trimesh.transform_points(g.vertices, tf), g.vertex_normals @ tf[:3, :3].T
                t = v[g.faces]
                fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                area = np.linalg.norm(fn, axis=1) / 2
                ok = area > 0.01
                dots = np.einsum("fij,fj->fi", vn[g.faces[ok]], fn[ok] / (2 * area[ok])[:, None])
                soft += int((dots < SOFT_DOT).any(axis=1).sum())
                against = np.flatnonzero((dots < AGAINST_DOT).any(axis=1))
                n_bad += len(against)
                for i in against[:3]:
                    c = t[ok][i].mean(axis=0)
                    bad.append(f"{rid} {key} at {c[0] + o['e']:.1f}/{o['n'] - c[2]:.1f} ({dots[i].min():.2f})")
    assert not n_bad, f"{n_bad} faces with a normal against them, e.g. {bad[:6]}"
    assert soft <= SOFT_FLIPS, f"{soft} faces with a normal past 90 deg from them"
