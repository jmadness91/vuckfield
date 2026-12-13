"""Roof coverings (#95): courses from each slope's eaves, or a shared gable's ridge (D106.1), no tiles on low slopes,
ridge and hip caps."""
import math
from collections import Counter

import numpy as np
import pytest
import shapely
import shapely.affinity
from shapely.geometry import Polygon

from vuckfield import meshes, roofs, textures
from vuckfield.osm import Way

import regions  # tests/regions.py: real-data tests need locally built regions (D17)
from test_roofs import FOOTPRINTS, ROW_AT, _row_fits, _row_lidar, _row_ways
from test_wings import CROSS_PLAN, CROSS_ROOF, GROUND, L_PLAN, L_ROOF

FAR = (547_000.0, 121_000.0)  # coordinates the size of a real region's, far from its origin's


def _placed(poly, deg):
    """A test outline turned by `deg` and moved out to FAR (lessons: real outlines, rotated, at the real origin)."""
    return shapely.affinity.translate(shapely.affinity.rotate(poly, deg, origin=(0, 0)), *FAR)


def _slope_sin(part):
    """Per triangle: sin of its pitch."""
    t = part.verts[part.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return np.hypot(n[:, 0], n[:, 1]) / np.linalg.norm(n, axis=1)


@pytest.mark.parametrize("deg", [0, 23, 61, 137])
@pytest.mark.parametrize("shape", ["gabled", "gabled_x", "hipped"])
def test_every_slope_starts_a_whole_course_at_its_eaves(shape, deg):
    """v is the distance up each slope from its own eave line: 0 along the eaves (a whole course there, not one cut
    anywhere, as when v counted from a line through the origin), never below, and the true slope length above."""
    roof = roofs.Roof(shape, 30.0, 5.0, 3.0, "lidar")
    top = roofs.building_part_groups(_placed(FOOTPRINTS["rectangle"], deg), roof, 29.5, FAR)["roof"]
    at_eave = np.isclose(top.verts[:, 2], 35.0, atol=1e-6)
    assert at_eave.sum() >= 4 and np.allclose(top.uv[at_eave, 1], 0.0, atol=1e-4)  # (the 0.1 mm grid)
    assert (top.uv[:, 1] >= -1e-6).all()
    sin = _slope_sin(top)
    for k, f in enumerate(top.faces):
        assert np.allclose(top.uv[f, 1], (top.verts[f, 2] - 35.0) / sin[k], atol=1e-3)  # (slivers' pitch: grid)


@pytest.mark.parametrize("deg", [0, 61, 137])
def test_a_shared_gables_courses_are_counted_down_from_its_ridge(deg):
    """D106.1: on a gable its neighbours share (#96: Wing.shared), v is 0 at the ridge and negative below it, its
    height under the ridge over the sine of its pitch: the true slope length."""
    poly = _placed(FOOTPRINTS["rectangle"], deg)
    frame = roofs.Frame.of(poly)
    roof = roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar", (roofs.Wing(frame, "gabled", 5.0, 3.0, shared=True),))
    top = roofs.building_part_groups(poly, roof, 29.5, FAR)["roof"]
    at_ridge = np.isclose(top.verts[:, 2], 38.0, atol=1e-6)
    assert at_ridge.sum() >= 2 and np.allclose(top.uv[at_ridge, 1], 0.0, atol=1e-4)
    assert (top.uv[:, 1] <= 1e-6).all()
    sin = _slope_sin(top)
    for k, f in enumerate(top.faces):
        assert np.allclose(top.uv[f, 1], (top.verts[f, 2] - 38.0) / sin[k], atol=1e-3)


def _at(part, pts):
    """(z, v) of a roof part at plan points (local metres; nan off it), from the triangle each is most inside."""
    t = part.verts[part.faces]
    z, v, best = (np.full(len(pts), x) for x in (np.nan, np.nan, -np.inf))
    tris = shapely.polygons(t[:, :, :2])
    for p, k in zip(*shapely.STRtree(tris).query(shapely.points(pts), predicate="dwithin", distance=0.005)):
        a, b, c = t[k, :, :2]
        m = np.column_stack([b - a, c - a])
        if abs(np.linalg.det(m)) < 1e-12:
            continue
        l1, l2 = np.linalg.solve(m, pts[p] - a)
        lam = np.array([1 - l1 - l2, l1, l2])
        if lam.min() > best[p]:
            best[p], z[p], v[p] = lam.min(), lam @ t[k, :, 2], lam @ part.uv[part.faces[k], 1]
    return z, v


def _party_wall_v(ways, fitted, origin):
    """For each pair of touching houses: every 0.1 m along their party wall where both roofs stand within 1 mm, both
    houses' v there."""
    tops = {w.id: roofs.building_part_groups(w.polygon(), fitted[w.id], GROUND - 0.5, origin)["roof"] for w in ways}
    out = []
    for i, a in enumerate(ways):
        for b in ways[i + 1:]:
            line = a.polygon().boundary.intersection(b.polygon().buffer(1e-6))  # (outlines a hair apart)
            if line.length < 1.0:
                continue
            pts = np.array([line.interpolate(s).coords[0] for s in np.arange(0.05, line.length, 0.1)]) - origin
            za, va = _at(tops[a.id], pts)
            zb, vb = _at(tops[b.id], pts)
            meet = np.isfinite(za) & np.isfinite(zb) & (np.abs(za - zb) < 1e-3)
            out.append((a.id, b.id, va[meet], vb[meet]))
    return out


@pytest.mark.parametrize("off,steeper,depths", [(0.0, 1.0, (8.0, 8.0)), (0.1, 1.0, (8.0, 8.0)),
                                                (0.0, 1.25, (8.0, 8.0)), (0.0, 1.0, (8.0, 9.3))])
def test_houses_sharing_a_gable_lay_their_courses_on_one_line_at_their_party_walls(off, steeper, depths):
    """#106: #96 fits a semi's or a terrace's houses to one shared gable, each drawn as one gabled wing widened to centre
    the ridge or as two lean-tos meeting at it, every wing marked `shared`. Courses counted from each wing's own eave
    missed at the party wall wherever the eaves stand at different heights on the shared plane (a house deeper than its
    neighbour, a ridge off its box's middle); from the shared ridge they meet: both houses draw one v along the wall.
    (The two cases of equal depths and a centred ridge have equal eaves, so they guard the flags only.)"""
    ways = _row_ways(2, widths=(5.5, 8.4)) if depths[0] == depths[1] else [  # the second house deeper
        _row_ways(1, depth=depths[0])[0], _row_ways(2, depth=depths[1])[1]]
    dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.0), ridges=(8.5, 8.5), off=off, steeper=steeper,
                          depth=min(depths))
    _, shared, _, _, stats = _row_fits(ways, dtm, dsm)
    assert stats["houses"] == 2 and stats["refused"] == 0
    assert all(w.shared for way in ways for w in shared[way.id].wings)
    walls = _party_wall_v(ways, shared, np.asarray(ROW_AT))
    assert len(walls) == 1
    _, _, va, vb = walls[0]
    assert len(va) > 40
    assert np.allclose(va, vb, atol=1e-3)  # (a hundredth of a clay course: the pitches agree to about 4e-5)


def test_sharing_flags_a_complex_roofs_new_lean_tos_and_not_its_other_wings():
    """D106.1 through roofs.shared_gable: a semi whose first half is a complex roof (its gable and a lower flat wing at
    the back) shares the gable with its neighbour. The gable becomes two lean-tos spliced in among the other wings,
    both flagged `shared` (their courses from the ridge); the flat wing is not (it keeps its own); the neighbour's one
    widened gable is."""
    from vuckfield import meshes
    ways = _row_ways(2)
    dtm, dsm = _row_lidar(ways, eaves=(5.0, 5.08), ridges=(8.5, 8.6))
    alone = {w.id: roofs.fit_roof(w, dtm, dsm) for w in ways}
    a = alone[ways[0].id]
    assert not a.wings and a.shape in ("gabled", "gabled_x")
    f = roofs.Frame.of(ways[0].polygon())
    back = roofs.Wing(roofs.Frame(f.cx, f.cy, f.ux, f.uy, 0.5 * f.hl, 0.5 * f.hw), "flat", 2.0, 0.0)
    alone[ways[0].id] = roofs.complex_roof([back, roofs.Wing(f, a.shape, a.eave, a.rise)], a.ground, a.source)
    stats = {}
    shared = meshes.shared_roofs(ways, alone, dtm, dsm, stats=stats)
    assert stats["houses"] == 2 and stats["refused"] == 0
    r = shared[ways[0].id]
    kinds = [(w.shape, w.shared) for w in r.wings]
    assert ("flat", False) in kinds and len(kinds) == 3
    assert sorted(k for k in kinds if k[0] != "flat") in ([("shed", True)] * 2, [("shed_x", True)] * 2), kinds
    assert all(w.shared for w in shared[ways[1].id].wings) and shared[ways[1].id].wings


def test_a_complex_roofs_shared_gable_counts_from_its_ridge_and_its_other_wings_from_their_eaves():
    """D106.1, a complex roof that #96 gives a shared gable as two lean-tos (`shared`) under a higher wing of its own
    across their ridge: the lean-tos' courses count down from their ridge (8 m), even on the slope pieces the higher
    wing cuts off below it, which do not reach the ridge; the higher wing's count up from its own eaves (7 m), not
    from the roof's highest ridge, the first wing's, or a piece's own top."""
    ground = 30.0
    pair = roofs.ridge_wings(roofs.Frame(FAR[0] + 5.0, FAR[1] + 4.0, 1.0, 0.0, 5.0, 4.0), "a",
                             roofs.Ridge(-4.0, 4.0, 0.0, 8.0, 0.75, 0.75))
    tower = roofs.Wing(roofs.Frame(FAR[0] + 5.0, FAR[1] + 4.0, 1.0, 0.0, 5.0, 2.0), "gabled", 7.0, 3.0)
    wings = [tower] + [roofs.Wing(w.frame, w.shape, w.eave, w.rise, shared=True) for w in pair]
    roof = roofs.complex_roof(wings, ground)
    assert roof.ridge == pytest.approx(10.0) and roof.wings[0] is tower
    top = roofs.building_part_groups(shapely.box(FAR[0], FAR[1], FAR[0] + 10.0, FAR[1] + 8.0), roof, ground - 0.5,
                                     FAR)["roof"]
    t = top.verts[top.faces]
    c = t.mean(axis=1)
    area = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    local = [roofs.Wing(w.frame.shifted(-FAR[0], -FAR[1]), w.shape, w.eave, w.rise, w.shared) for w in wings]
    heights = np.array([roofs._wing_z(w, ground, c[:, 0], c[:, 1]) for w in local])
    inside = np.array([(np.abs(w.frame.to_ab(c[:, 0], c[:, 1])[0]) <= w.frame.hl + 1e-9)
                       & (np.abs(w.frame.to_ab(c[:, 0], c[:, 1])[1]) <= w.frame.hw + 1e-9) for w in local])
    drawn_by = np.argmax(np.where(inside, heights, -np.inf), axis=0)  # the upper envelope
    origin = np.array([ground + (w.ridge if w.shared else w.eave) for w in local])[drawn_by]
    sin = _slope_sin(top)
    cut = 0
    for k, f in enumerate(top.faces):
        if area[k] < 0.01:
            continue
        assert np.allclose(top.uv[f, 1], (top.verts[f, 2] - origin[k]) / sin[k], atol=1e-3), (k, drawn_by[k])
        cut += drawn_by[k] > 0 and t[k, :, 2].max() < ground + 8.0 - 0.5  # a lean-to's piece well below its ridge
    assert cut >= 2 and (drawn_by == 0).sum() >= 2


def test_courses_meet_at_a_hip():
    """A hip's two slopes of one pitch put the same course at the same height: v agrees at every corner they share."""
    top = roofs.building_part_groups(_placed(FOOTPRINTS["rectangle"], 31), roofs.Roof("hipped", 30.0, 5.0, 3.0,
                                                                                         "lidar"), 29.5, FAR)["roof"]
    by_point: dict[tuple, set] = {}
    for p, (_, v) in zip(np.round(top.verts, 4), top.uv):
        by_point.setdefault(tuple(p), set()).add(round(float(v), 4))
    assert all(len(vs) == 1 for vs in by_point.values())


def test_a_flat_roof_is_laid_along_its_building():
    """Felt's rolls run along the building's length, whatever way it is turned: u along its frame's long side."""
    poly = _placed(FOOTPRINTS["rectangle"], 37)
    flat = roofs.building_part_groups(poly, roofs.Roof("flat", 30.0, 5.0, 0.0, "lidar"), 29.5, FAR)["roof_flat"]
    u = flat.uv[:, 0]
    assert np.ptp(u) == pytest.approx(10.0, abs=1e-3) and np.ptp(flat.uv[:, 1]) == pytest.approx(7.0, abs=1e-3)


def test_slopes_too_low_for_tiles_are_their_own_group():
    """Under 12 degrees a slope is no place for plain tiles (about 35) or slate (about 20): 'roof_low'."""
    rect = FOOTPRINTS["rectangle"]  # 10 x 7: 3.5 m from eaves to ridge
    for rise, low in ((3.5 * math.tan(math.radians(11.5)), True), (3.5 * math.tan(math.radians(12.5)), False)):
        g = roofs.building_part_groups(rect, roofs.Roof("gabled", 0.0, 5.0, rise, "lidar"), -0.5, (0.0, 0.0))
        assert bool(len(g["roof_low"].faces)) is low and bool(len(g["roof"].faces)) is not low
        caps = roofs.ridge_caps(rect, roofs.Roof("gabled", 0.0, 5.0, rise, "lidar"), (0.0, 0.0))
        assert (len(caps.faces) > 0) is not low  # no cap on slopes that are not tiled


def _meshes(poly, roof, tags=None, override=None, wid=7):
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    way = Way(wid, tags or {"building": "house"}, list(poly.exterior.coords))
    roof = roofs.Roof(roof.shape, surface.sample(*poly.centroid.coords[0]).item(), roof.eave, roof.rise, "lidar",
                      roof.wings)
    return {m.visual.material.name: m for m in meshes.building_meshes([way], region, surface, {wid: roof},
                                                                       override=override)}


def test_low_slopes_are_felt_on_a_small_building_and_sheet_on_a_big_one():
    low = roofs.Roof("gabled", 0.0, 4.0, 0.4, "lidar")
    small = _meshes(shapely.box(30, 30, 40, 37), low)
    big = _meshes(shapely.box(20, 20, 50, 40), low, {"building": "retail"})
    assert "M_roof_felt" in small and not {"M_roof_metal", "M_roof_clay", "M_roof_slate"} & set(small)
    assert "M_roof_metal" in big and not {"M_roof_felt", "M_roof_clay", "M_roof_slate"} & set(big)
    assert not [m for m in (*small, *big) if "ridge" in m]


@pytest.mark.parametrize("material", ["roof_clay", "roof_slate"])
def test_a_tiled_roofs_caps_take_its_ridge_material(material):
    roof = roofs.Roof("hipped", 0.0, 5.0, 3.0, "lidar")
    tag = {"roof_clay": "clay", "roof_slate": "slate"}[material]
    got = _meshes(shapely.box(30, 30, 40, 37), roof, {"building": "house", "roof:material": tag})
    assert {f"M_{material}", f"M_{textures.ridge_of(material)}"} <= set(got)
    landmark = _meshes(shapely.box(30, 30, 40, 37), roof, {"building": "house", "roof:material": tag},
                       override="landmark")
    assert set(landmark) == {"M_landmark"}  # a landmark's caps are its red too


def _cap_parts(poly, roof, origin=(0.0, 0.0)):
    caps = roofs.ridge_caps(poly, roof, origin)
    t = caps.verts[caps.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    top = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
    return caps, t[top], t[~top]


def _covered(tops, xy):
    return any(shapely.Polygon(t[:, :2]).buffer(1e-6).covers(shapely.Point(xy)) for t in tops)


def test_caps_run_along_ridges_and_hips_but_not_valleys():
    """The L roof: its two ridges are capped. Its inner corner's crease is a valley, and so is its outer corner's:
    the roof drawn is the two wings' upper envelope, where the south slope of one and the west slope of the other
    both rise away from the diagonal (#95 review: a test read from anywhere in a slope called it a hip). A hipped
    roof's four hips and its ridge are capped."""
    roof = roofs.complex_roof(L_ROOF, GROUND)
    _, tops, _ = _cap_parts(L_PLAN, roof)
    for xy in ((47.5, 43.0), (43.0, 50.0)):
        assert _covered(tops, xy), xy
    for xy in ((44.5, 44.5), (41.5, 41.5)):  # the valleys
        assert min(shapely.Point(xy).distance(shapely.Polygon(t[:, :2])) for t in tops) > 0.5, xy
    _, tops, _ = _cap_parts(FOOTPRINTS["rectangle"], roofs.Roof("hipped", GROUND, 5.0, 3.0, "lidar"))
    for xy in ((5.0, 3.5), (1.75, 1.75), (8.25, 1.75), (1.75, 5.25), (8.25, 5.25)):  # the ridge, the hips
        assert _covered(tops, xy), xy


@pytest.mark.parametrize("deg", [0, 17, 74])
@pytest.mark.parametrize("case", ["gabled", "hipped", "l_plan", "cross_gable"])
def test_caps_stand_on_their_own_slopes_and_overlap_nowhere(case, deg):
    """Each cap's top is CAP_FOOT_M to CAP_RISE_M over the slope it is drawn on, highest on the crease; its closing
    faces reach down onto that slope; no two pieces of cap cover the same ground (they would flicker)."""
    if case in ("gabled", "hipped"):
        poly, roof = FOOTPRINTS["rectangle"], roofs.Roof(case, GROUND, 5.0, 3.0, "lidar")
    else:
        poly, ws = {"l_plan": (L_PLAN, L_ROOF), "cross_gable": (CROSS_PLAN, CROSS_ROOF)}[case]
        roof = roofs.complex_roof(ws, GROUND)
    if deg:
        c = poly.centroid
        poly = shapely.affinity.rotate(poly, deg, origin=c)
        if roof.wings:
            turned = []
            for w in roof.wings:
                cx, cy = shapely.affinity.rotate(shapely.Point(w.frame.cx, w.frame.cy), deg, origin=c).coords[0]
                a = math.radians(deg)
                ux = w.frame.ux * math.cos(a) - w.frame.uy * math.sin(a)
                uy = w.frame.ux * math.sin(a) + w.frame.uy * math.cos(a)
                turned.append(roofs.Wing(roofs.Frame(cx, cy, ux, uy, w.frame.hl, w.frame.hw), w.shape, w.eave, w.rise))
            roof = roofs.complex_roof(turned, GROUND)
    caps, tops, sides = _cap_parts(poly, roof)
    assert len(tops)
    _, _, faces = roofs._local_roof(poly, roof, (0.0, 0.0))

    def roof_z(p):
        zs = [roofs._plane_z(plane, p[:2]) for f, plane, _ in faces if f.buffer(1e-4).covers(shapely.Point(p[:2]))]
        return min(zs), max(zs)

    for t in tops:
        for p in t:
            lo, hi = roof_z(p)
            assert lo + roofs.CAP_FOOT_M - 2e-3 <= p[2] <= hi + roofs.CAP_RISE_M + 2e-3
    for t in sides:
        assert min(p[2] - roof_z(p)[1] for p in t) < 2e-3  # each closing face reaches down to the roof
    plan = [shapely.Polygon(t[:, :2]) for t in tops]
    assert sum(p.area for p in plan) == pytest.approx(shapely.union_all(plan).area, rel=1e-3, abs=1e-4)


def test_both_slopes_caps_meet_on_the_ridge_with_one_texture():
    """The two halves of a cap share the crease: the same corners there, at CAP_RISE_M over the ridge, with the same
    u (measured along the crease from the origin), so the ridge tiles' joints line up across the apex."""
    caps = roofs.ridge_caps(_placed(FOOTPRINTS["rectangle"], 29), roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar"), FAR)
    apex = np.isclose(caps.verts[:, 2], 38.0 + roofs.CAP_RISE_M, atol=1e-6)
    assert apex.sum() >= 4
    pts = {}
    for p, uv in zip(np.round(caps.verts[apex], 4), caps.uv[apex]):
        pts.setdefault(tuple(p), set()).add((round(float(uv[0]), 4), round(float(uv[1]), 4)))
    assert all(len(v) == 1 for v in pts.values()) and all(next(iter(v))[1] == 0.0 for v in pts.values())
    assert caps.uv[:, 1].max() <= textures.RIDGE_CAP_M + 1e-6  # one texture across: it never wraps there


def test_caps_leave_the_roof_and_walls_as_they_were():
    """A separate part: building_part_groups' shell is the same with or without caps (no vertex added or moved)."""
    for poly, roof in ((L_PLAN, roofs.complex_roof(L_ROOF, GROUND)),
                       (FOOTPRINTS["rectangle"], roofs.Roof("hipped", GROUND, 5.0, 3.0, "lidar"))):
        g = roofs.building_part_groups(poly, roof, GROUND - 0.5, (0.0, 0.0))
        assert "ridge" not in g and len(roofs.ridge_caps(poly, roof, (0.0, 0.0)).faces)


@pytest.mark.parametrize("region", sorted(p.stem for p in __import__("vuckfield.region", fromlist=["x"])
                                          .REGIONS_DIR.glob("*.json")))
def test_built_roofs_are_metric_and_capped(region):
    """On the built buildings.glb: every roof covering's texture at one metre per metre over its tile, courses level;
    a tiled covering drawn means its caps are drawn too."""
    import trimesh
    if not regions.built(region):
        pytest.skip(f"{region} not built")
    scene = trimesh.load(regions.path(region) / "buildings.glb", force="scene")
    names = set()
    for g in scene.geometry.values():
        name = g.visual.material.name.removeprefix("M_")
        names.add(name)
        if name not in textures.ROOF_TILE or name == "roof_felt":
            continue
        P, T, f = g.vertices, g.visual.uv, g.faces
        dp = np.stack([P[f[:, 1]] - P[f[:, 0]], P[f[:, 2]] - P[f[:, 0]]], axis=2)
        dt = np.stack([T[f[:, 1]] - T[f[:, 0]], T[f[:, 2]] - T[f[:, 0]]], axis=2)
        ok = np.abs(np.linalg.det(dt)) > 1e-10
        J = dp[ok] @ np.linalg.inv(dt[ok])
        tile = np.asarray(textures.SPECS[name].tile_m, float)
        # triangles at least 10 cm wide: float32 corners 400 m from the origin sit 3e-5 m apart, which moves a 5 cm wide
        # one's Jacobian by up to 0.25 % (1 cm: 0.5 %, the review)
        area = 0.5 * np.linalg.norm(np.cross(dp[ok][:, :, 0], dp[ok][:, :, 1]), axis=1)
        t3 = P[f[ok]]
        longest = np.max(np.linalg.norm(t3 - np.roll(t3, 1, axis=1), axis=2), axis=1)
        big = 2 * area / np.maximum(longest, 1e-12) >= 0.10
        assert np.allclose(np.linalg.norm(J[big][:, :, 0], axis=1), tile[0], rtol=2e-3), name
        assert np.allclose(np.linalg.norm(J[big][:, :, 1], axis=1), tile[1], rtol=2e-3), name
        assert np.allclose(J[big][:, 1, 0], 0.0, atol=2e-3 * tile[0]), name  # glTF y is up: u runs level
    for covering, ridge in ((c, r) for r, c in textures.RIDGES.items()):
        assert (covering in names) <= (ridge in names), f"{region}: {covering} drawn without its caps"


def _crease_m(faces):
    """Crease length found per slope (_creases over _cap_slopes), for faces [(polygon, (c, gx, gy))] of one wing."""
    slopes = roofs._cap_slopes([(p, np.asarray(pl, float)) for p, pl in faces], [0] * len(faces))
    return sorted(sum(float(np.hypot(*(b - a))) for a, b in s) for s in roofs._creases(slopes).values())


def test_creases_are_ridges_and_hips_only():
    """#95 review: a crease is where each slope falls away from it on its own side, read beside the crease. A valley
    and a change of pitch where both slopes fall the same way (a catslide's kink) get no cap; a slope the network cut
    into pieces (its union came back clockwise and its creases went unpaired) gets its whole ridge."""
    south, north = shapely.box(0, 0, 10, 3), shapely.box(0, 3, 10, 6)
    assert _crease_m([(south, (0, 0, 1)), (north, (6, 0, -1))]) == pytest.approx([10, 10])        # a ridge
    assert _crease_m([(south, (3, 0, -1)), (north, (-3, 0, 1))]) == []                           # a valley
    assert _crease_m([(south, (0, 0, 1)), (north, (2.1, 0, 0.3))]) == []                         # a kink
    pieces = [(shapely.box(0, 0, 4, 3), (0, 0, 1)), (shapely.box(4, 0, 10, 3), (0, 0, 1)),
              (shapely.box(0, 3, 7, 6), (6, 0, -1)), (shapely.box(7, 3, 10, 6), (6, 0, -1))]
    assert _crease_m(pieces) == pytest.approx([10, 10])                                         # slopes in pieces


@pytest.mark.parametrize("deg", [0, 41])
def test_a_cross_gables_ridges_are_capped_and_its_valleys_are_not(deg):
    """The cross gable: the main wing's ridge either side of the cross wing, and the cross wing's ridge, are capped;
    none of the four valleys where the cross wing's slopes meet the main roof's is."""
    roof = roofs.complex_roof(CROSS_ROOF, GROUND)
    poly = CROSS_PLAN
    if deg:
        c = poly.centroid
        poly = shapely.affinity.rotate(poly, deg, origin=c)
        turned = []
        for w in roof.wings:
            cx, cy = shapely.affinity.rotate(shapely.Point(w.frame.cx, w.frame.cy), deg, origin=c).coords[0]
            a = math.radians(deg)
            turned.append(roofs.Wing(roofs.Frame(cx, cy, w.frame.ux * math.cos(a) - w.frame.uy * math.sin(a),
                                                 w.frame.ux * math.sin(a) + w.frame.uy * math.cos(a), w.frame.hl,
                                                 w.frame.hw), w.shape, w.eave, w.rise))
        roof = roofs.complex_roof(turned, GROUND)
    _, tops, _ = _cap_parts(poly, roof)
    _, _, faces = roofs._local_roof(poly, roof, (0.0, 0.0))
    slopes = roofs._cap_slopes([(f, p) for f, p, _ in faces], [k for _, _, k in faces])
    on = sum(float(np.hypot(*(b - a))) for s in roofs._creases(slopes).values() for a, b in s) / 2
    # every edge between two tiled slopes that both fall away from it
    tiled = [(f, p) for f, p, _ in faces if math.hypot(p[1], p[2]) >= roofs.LOW_PITCH]
    assert on > 0
    capped = shapely.union_all([shapely.Polygon(t[:, :2]) for t in tops])
    for s in roofs._creases(slopes).values():
        for a, b in s:
            mid = shapely.Point((a + b) / 2)
            assert capped.buffer(1e-3).covers(mid)
    # the valleys: points where a cross slope meets a main slope, both rising away from the line
    valleys = 0
    for i, (fi, pi) in enumerate(tiled):
        for fj, pj in tiled[i + 1:]:
            line = fi.intersection(fj)
            if line.length < 0.5:
                continue
            mid = np.asarray(line.interpolate(0.5, normalized=True).coords[0])
            ri = np.asarray(fi.representative_point().coords[0])
            if roofs._plane_z(pj, ri) < roofs._plane_z(pi, ri) - 1e-6:  # j's plane carried over i is below it: valley
                valleys += 1
                assert capped.distance(shapely.Point(mid)) > 0.05
    assert valleys >= 2


def test_a_flat_piece_tilted_by_rounding_is_laid_flat():
    """#95 review: a flat piece whose corners' heights were made one with its neighbours' (1e-5 m apart) had v over its
    sine of 3e-5: felt smeared, its Jacobians 0.03 to 700. Its plane is flat: plan metres."""
    v3 = np.array([[0, 0, 5.0], [6, 0, 5.00003], [6, 4, 5.0], [0, 4, 5.00002]])
    f = np.array([[0, 1, 2], [0, 2, 3]])
    uv = roofs._roof_uv(v3, f, 4.0, None, True)
    assert np.allclose(uv, v3[:, :2])


def test_a_big_houses_low_roof_is_felt_not_sheet():
    """#95 review: sheet is for big buildings that are no house (a supermarket, a unit); The Quarry House, a 221 m^2
    house under a 5 degree lean-to, was all corrugated steel."""
    low = roofs.Roof("gabled", 0.0, 4.0, 0.4, "lidar")
    got = _meshes(shapely.box(20, 20, 50, 40), low, {"building": "house"})
    assert "M_roof_felt" in got and "M_roof_metal" not in got


@pytest.mark.parametrize("flip", [False, True])
def test_both_halves_of_a_cap_are_drawn_beside_a_sliver_neck(flip):
    """Buildings' review of #95: the band's side was chosen once per merged crease line by a 1 cm probe off its first
    segment, and an undirected merge can start a line at either end. Where that segment runs beside a neck of the
    slope thinner than the probe, the whole band went to the wrong slope and was clipped away: half a cap missing along
    the ridge. Each segment comes with its slope on its left; the merge keeps their direction."""
    neck = [(0, 3), (0, 2.995), (0.5, 2.995), (0.5, 0), (10, 0), (10, 3), (0.5, 3)]  # south: 5 mm deep for 0.5 m
    top = [(0, 3), (0.5, 3), (10, 3), (10, 6), (0, 6)]                                # north, split where the neck ends
    south = Polygon(neck if not flip else [(10 - x, y) for x, y in neck])
    north = Polygon(top if not flip else [(10 - x, y) for x, y in top])
    faces = [(south, np.array([0.0, 0.0, 1.0])), (north, np.array([6.0, 0.0, -1.0]))]
    caps = roofs._caps(faces, [0, 1])
    t = caps.verts[caps.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    tops = t[n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)]
    for xy in ((5.0, 2.95), (5.0, 3.05), (8.0, 2.95), (8.0, 3.05)):  # both halves along the ridge
        assert _covered(tops, xy), xy
    # #100: beside the neck, CAP_SIDE_M out is past the outline: the crease is judged on its own slope there
    assert _covered(tops, (9.75, 3.03) if flip else (0.25, 3.03))


def test_a_band_that_only_touches_its_slope_along_a_line_is_capped(monkeypatch):
    """#123: budletts' house w678496780, a hipped wing under a gabled one. One band's clip against its slope came back
    as a polygon and a line where they only touch: a GeometryCollection, whose boundary is None (shapely 2.2), so the
    build crashed. Only its polygons are the band's edge: every crease is capped on both sides, and every edge of the
    caps that is not on a crease is closed down to the roof."""
    footprint = Polygon([(547611.5543448774, 123482.96472695025), (547602.3150824489, 123481.6218336513),
                         (547601.4596534768, 123487.48424946386), (547610.6989054884, 123488.8271414352)])
    ux, uy, hw = 0.9896017089350093, 0.14383482774665288, 2.9622
    roof = roofs.Roof("complex", 44.84037282736132, 4.157530025312302, 2.7282869025985343, "lidar", (
        roofs.Wing(roofs.Frame(547606.5069991638, 123485.22448829837, ux, uy, 4.6698, hw), "hipped",
                   4.157530025312302, 2.5301022436971117),
        roofs.Wing(roofs.Frame(547607.9913871011, 123485.44023841414, ux, uy, 3.1698147796955616, hw), "gabled",
                   4.62488674102097, 2.260930186889866)))
    origin = (547670.0, 123450.0)
    poly, _, faces = roofs._local_roof(footprint, roof, origin)
    slopes = roofs._cap_slopes([(f, pl) for f, pl, _ in faces], [k for _, _, k in faces])
    creases = roofs._creases(slopes)
    seen, areal = [], roofs._areal
    monkeypatch.setattr(roofs, "_areal", lambda g: (seen.append(g.geom_type), areal(g))[1])
    _, tops, sides = _cap_parts(footprint, roof, origin)
    assert "GeometryCollection" in seen  # the case itself: the bands placed bring a line along
    lines = shapely.MultiLineString([[p0[:2], p1[:2]] for segs in creases.values() for p0, p1 in segs])
    walls = [shapely.LineString(t[:, :2]) for t in sides]  # a closing face seen from above: a line
    edge = shapely.union_all([shapely.Polygon(t[:, :2]) for t in tops])
    edge = edge.buffer(1e-4, join_style="mitre").buffer(-1e-4, join_style="mitre").boundary  # no 1e-16 m^2 slit
    closed = 0
    for g in shapely.get_parts(edge):
        c = np.asarray(g.coords)
        for q0, q1 in zip(c[:-1], c[1:]):
            m = shapely.Point((q0 + q1) / 2)
            if np.linalg.norm(q1 - q0) < 1e-3 or lines.distance(m) < 1e-4:
                continue
            assert any(w.distance(m) < 1e-5 for w in walls), (q0, q1)
            closed += 1
    assert closed >= 4
    checked = 0
    for segs in creases.values():
        for p0, p1 in segs:
            p0, p1 = np.asarray(p0)[:2], np.asarray(p1)[:2]
            if np.linalg.norm(p1 - p0) < roofs.CAP_MIN_LINE_M:
                continue
            t = (p1 - p0) / np.linalg.norm(p1 - p0)
            left = np.array([-t[1], t[0]])  # each segment comes with its slope on its left
            for f in (0.25, 0.5, 0.75):
                xy = p0 + f * (p1 - p0) + 0.03 * left
                if poly.buffer(-0.05).contains(shapely.Point(xy)):
                    assert _covered(tops, xy), (p0, p1, f)
                    checked += 1
    assert checked >= 6


def test_caps_main_drew_despite_a_clip_with_a_line_are_drawn_as_before(monkeypatch):
    """#123 review: main tolerated a clip with a line where a later band absorbed it (town-centre's house at
    547365/121349). Keeping only a clip's polygons reordered that cap's vertices; only the outline reads them: its caps
    are main's, the arrays as they were (_areal as identity is main's)."""
    footprint = Polygon([(547362.6770761854, 121352.67874558692), (547368.3094671313, 121351.03622765935),
                         (547366.503405178, 121344.875511413), (547360.871008354, 121346.51803140598)])
    ux, uy, hw = -0.28131838427535427, -0.9596144885675205, 2.9335
    roof = roofs.Roof("complex", 39.25177138084102, 3.0435501299806016, 2.4500559395368247, "lidar", (
        roofs.Wing(roofs.Frame(547364.5902377426, 121348.77712953267, ux, uy, 3.2142, hw), "gabled",
                   3.0435501299806016, 2.450055939536825),
        roofs.Wing(roofs.Frame(547364.1682601662, 121347.33770779982, ux, uy, 1.7142, hw), "gabled",
                   4.354929031783486, 1.1340119989385362)))
    origin = (547400.0, 121350.0)
    seen, areal = [], roofs._areal
    monkeypatch.setattr(roofs, "_areal", lambda g: (seen.append(g.geom_type), areal(g))[1])
    got = roofs.ridge_caps(footprint, roof, origin)
    monkeypatch.setattr(roofs, "_areal", lambda g: g)
    main = roofs.ridge_caps(footprint, roof, origin)
    assert len(got.faces) and len(seen)
    for a, b in ((got.verts, main.verts), (got.faces, main.faces), (got.uv, main.uv)):
        assert a.shape == b.shape and np.array_equal(a, b)


def test_a_clips_polygons_are_kept_and_its_lines_and_points_dropped():
    """#123: _areal keeps a collection's polygons (also those of a multipolygon in it), and returns anything else as
    it is, so a clip that was a polygon is drawn exactly as before."""
    a, b = shapely.box(0, 0, 1, 1), shapely.box(2, 0, 3, 1)
    mixed = shapely.GeometryCollection([shapely.MultiPolygon([a, b]), shapely.LineString([(1, 0), (2, 0)]),
                                        shapely.Point(5, 5)])
    got = roofs._areal(mixed)
    assert got.boundary is not None and got.area == pytest.approx(2.0) and got.equals(shapely.MultiPolygon([a, b]))
    flat = shapely.GeometryCollection([shapely.LineString([(1, 0), (2, 0)]), a, b])  # as GEOS returns: line first
    assert roofs._areal(flat).equals(shapely.MultiPolygon([a, b]))
    for g in (a, shapely.MultiPolygon([a, b]), shapely.Polygon()):
        assert roofs._areal(g) is g


def test_caps_leave_the_roof_and_walls_as_they_were_in_the_build(monkeypatch):
    """Buildings' review of #95: compare the meshes drawn with caps against those drawn without them: every other
    material's vertices, faces and UVs are the same."""
    roof = roofs.complex_roof(CROSS_ROOF, GROUND)
    with_caps = _meshes(CROSS_PLAN, roof)
    monkeypatch.setattr(roofs, "ridge_caps", lambda *a, **k: roofs.Part(np.empty((0, 3)), np.empty((0, 3), int),
                                                                        np.empty((0, 2))))
    without = _meshes(CROSS_PLAN, roof)
    assert set(with_caps) - set(without) == {f"M_{textures.ridge_of(m)}" for m in ("roof_clay", "roof_slate")
                                             if f"M_{m}" in with_caps}
    for name, m in without.items():
        assert np.array_equal(m.vertices, with_caps[name].vertices) and np.array_equal(m.faces, with_caps[name].faces)
        assert np.array_equal(m.visual.uv, with_caps[name].visual.uv), name


# #100: caps on a change of pitch, one-sided caps, slots and notches where creases meet


def _tops(caps):
    t = caps.verts[caps.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return t[n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)]


def _open_edges(caps, faces):
    """Buildings' measure of #95 (analyse2): edges of the caps that only one triangle uses, more than 3 mm over the
    roof, and not met by another such edge within 0.5 mm: a slot or a notch one can see into."""
    V, F = caps.verts, caps.faces
    key = {}
    idx = np.array([key.setdefault(tuple(np.round(p, 5)), i) for i, p in enumerate(V)])
    count = Counter(tuple(sorted(e)) for f in idx[F] for e in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])))
    one = [e for e, c in count.items() if c == 1]

    def over(p):
        zs = [roofs._plane_z(pl, p[:2]) for f, pl in faces if f.distance(shapely.Point(p[:2])) <= 2e-3]
        below = [z for z in zs if z <= p[2] + 3e-3]
        return p[2] - max(below) if below else np.nan

    A, B = np.array([V[i] for i, _ in one]), np.array([V[j] for _, j in one])
    AB = B - A
    L2 = np.maximum((AB ** 2).sum(1), 1e-18)
    out = []
    for k, (i, j) in enumerate(one):
        if not max(over(V[i]), over(V[j])) > 3e-3:
            continue
        met = True
        for pt in V[i] + np.array([0.25, 0.5, 0.75])[:, None] * (V[j] - V[i]):
            tt = np.clip(((pt - A) * AB).sum(1) / L2, 0, 1)
            dd = np.linalg.norm(A + tt[:, None] * AB - pt, axis=1)
            dd[k] = np.inf
            met &= bool(dd.min() < 5e-4)
        if not met:
            out.append((V[i], V[j]))
    return out


def test_a_crease_beside_a_hair_thin_slope_is_judged_on_the_roof_past_it():
    """#100, town-centre's house 460995822: two wings' ridges 0.5 m apart, and of the second wing's near slope only a
    strip 1 mm wide is drawn. That strip and the far slope fall away from their line, but 3 cm out the roof is the
    first wing's slope, falling towards it: a change of pitch, where an 8.8 m cap lay. The first ridge keeps its cap."""
    faces = [(shapely.box(0, 0, 10, 3), np.array([0.0, 0.0, 1.0])),               # first wing, south: up to y = 3
             (shapely.box(0, 3, 10, 3.5), np.array([6.0, 0.0, -1.0])),            # ... north, down to 2.5 at y = 3.5
             (shapely.box(0, 3.5, 10, 3.501), np.array([-1.175, 0.0, 1.05])),     # second wing's strip, 1 mm
             (shapely.box(0, 3.501, 10, 7), np.array([6.1771, 0.0, -1.05]))]      # ... its far slope
    strip, far = faces[2][1], faces[3][1]
    assert strip[2] > 0 > far[2] and 0.001 < roofs.CAP_SIDE_M  # the case: each falls away from the line on its side
    tops = _tops(roofs._caps(faces, [0, 0, 1, 1]))
    for xy in ((5.0, 2.95), (5.0, 3.05), (0.5, 3.05), (9.5, 2.95)):
        assert _covered(tops, xy), xy
    assert min(shapely.Polygon(t[:, :2]).distance(shapely.LineString([(0, 3.5005), (10, 3.5005)])) for t in tops) > 0.3


def test_a_crease_along_a_tapering_slope_is_capped_where_the_roof_beside_it_falls_away():
    """#100: a slope tapering to nothing along a ridge (0 to 6 cm wide over 10 m), a valley past it. The crease is
    judged every CAP_STEP_M along it: capped where the roof CAP_SIDE_M out falls away on both sides, from about
    x = 2.6 m on, not where 3 cm out is the slope past the valley (town-centre 498944426: 1.7 m of cap on a break)."""
    strip = Polygon([(0, 3), (10, 3), (10, 3.06)])
    faces = [(shapely.box(0, 0, 10, 3), np.array([0.0, 0.0, 1.0])),
             (strip, np.array([6.0, 0.0, -1.0])),
             (Polygon([(0, 3), (10, 3.06), (10, 6), (0, 6)]), np.array([0.0, -0.012, 1.0]))]  # meets the strip
    assert faces[2][0].covers(shapely.Point(1, 3.03)) and strip.covers(shapely.Point(8, 3.03))  # the case
    slopes = roofs._cap_slopes(faces, [0, 0, 0])
    xs = [p[0] for segs in roofs._creases(slopes).values() for seg in segs for p in seg]
    assert 2.0 < min(xs) < 3.0 and max(xs) == pytest.approx(10.0)
    tops = _tops(roofs._caps(faces, [0, 0, 0]))
    for xy in ((8.0, 3.02), (8.0, 2.95), (4.0, 2.95)):
        assert _covered(tops, xy), xy
    assert not _covered(tops, (1.0, 2.98)) and not _covered(tops, (1.5, 2.95))


def test_a_crease_is_capped_on_both_sides_or_neither():
    """#100: each slope merges its own crease lines, and a line under CAP_MIN_LINE_M got no cap. Where a wing's edge
    crosses a ridge 0.2 m from its end, the near slope's line runs on to the end (10 m) and the far one's is 0.2 m
    long: half a cap there (12 m of one-sided caps in the ten regions). Both halves are drawn."""
    faces = [(shapely.box(0, 0, 10, 3), np.array([0.0, 0.0, 1.0])),
             (shapely.box(0, 3, 9.8, 6), np.array([6.0, 0.0, -1.0])),
             (shapely.box(9.8, 3, 10, 6), np.array([6.0, 0.0, -1.0]))]  # the same plane, another wing's
    slopes = roofs._cap_slopes(faces, [0, 0, 1])
    lengths = sorted(round(sum(float(np.hypot(*(b - a))) for a, b in s), 6) for s in roofs._creases(slopes).values())
    assert lengths == [0.2, 9.8, 10.0] and 0.2 < roofs.CAP_MIN_LINE_M  # the case
    tops = _tops(roofs._caps(faces, [0, 0, 1]))
    for xy in ((9.9, 3.03), (9.9, 2.97), (5.0, 3.03), (5.0, 2.97)):
        assert _covered(tops, xy), xy


def test_a_tiny_segment_is_mitred_over():
    """#100: a segment under CAP_TINY_M between two long ones takes, at both its ends, the mitre of the long ones (the
    point d out from both); the long segments' own ends are as a plain mitre puts them."""
    c = np.array([[0.0, 0.0], [5.0, 5.0], [5.0, 5.001], [0.0, 10.001]])
    t = np.diff(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    nrm = np.column_stack([-t[:, 1], t[:, 0]])
    d = np.full(3, 0.1)
    o = roofs._mitred(c, nrm, d)
    assert np.array_equal(o[1], o[2])
    for s in (0, 2):  # o[1] lies d off the first long segment's line and the last's
        assert abs(float((o[1] - c[s]) @ nrm[s])) == pytest.approx(0.1, abs=1e-9)
    plain = roofs._mitred(c[[0, 1, 3]], nrm[[0, 2]], d[:2])
    assert np.allclose(plain[1], o[1], atol=1e-3) and np.array_equal(o[0], plain[0]) and np.array_equal(o[3], plain[2])
    o = roofs._mitred(c[1:], nrm[1:], d[1:])  # a line that starts with one: both its ends d off the long one
    assert np.allclose(o[0] - c[1], o[1] - c[2], atol=1e-12)
    assert abs(float((o[0] - c[1]) @ nrm[2])) == pytest.approx(0.1)


def test_caps_close_where_four_hips_meet_with_a_millimetre_hip_between_them():
    """#100, nursery-lane 452751860: where four hips meet, the network left the east and west slopes sharing a hip
    1 mm long. Each slope's band turned along it twice, its pieces' heights parted, and the caps there had notches and
    slots one could see into (67.6 m of open cap edges in 177 buildings). Mitred over, the caps are closed."""
    b, a, h = (5.0, 4.9995), (5.0, 5.0005), 3.0
    faces = [(Polygon([(0, 0), (10, 0), b]), np.array([0.0, 0.0, h / 4.9995])),                      # south
             (Polygon([(10, 10), (0, 10), a]), np.array([h * 10 / 4.9995, 0.0, -h / 4.9995])),      # north
             (Polygon([(0, 0), b, a, (0, 10)]), np.array([0.0, h / 5, 0.0])),                       # west
             (Polygon([(10, 0), (10, 10), a, b]), np.array([2 * h, -h / 5, 0.0]))]                  # east
    slopes = roofs._cap_slopes(faces, [0, 0, 0, 0])
    tiny = [s for segs in roofs._creases(slopes).values() for s in segs if np.hypot(*(s[1] - s[0])) < roofs.CAP_TINY_M]
    assert len(tiny) == 2  # the case: the west and east slopes' 1 mm hip, once from each side
    caps = roofs._caps(faces, [0, 0, 0, 0])
    assert len(caps.faces) and _open_edges(caps, faces) == []
    tops = _tops(caps)
    for xy in ((2.5, 2.45), (7.5, 2.45), (2.5, 7.55), (7.5, 7.55), (5.0, 4.9)):
        assert _covered(tops, xy), xy


def test_where_two_bands_on_a_slope_meet_the_higher_closes_down_onto_the_lower():
    """#100, nursery-lane's house 454728274 (a cross gable on a hipped roof): two crease lines on one slope meet where
    their bands overlap, and the second is cut back to the first. Their tops part there (each falls from its own line),
    and the edge between them was left open: a slot 0.18 m long, 9 cm deep. The higher one closes down onto the
    lower."""
    footprint = Polygon([(547581.452347824, 119815.45065949734), (547587.0821108222, 119812.97361930193),
                         (547583.7741365518, 119805.4903543718), (547578.1443674547, 119807.96739825899)])
    ux, uy = -0.4043085569167673, -0.9146226494045954
    roof = roofs.Roof("complex", 60.73219016790512, 5.1389485686955405, 3.096670102463718, "lidar", (
        roofs.Wing(roofs.Frame(547581.1724340789, 119811.10741605017, ux, uy, 4.0962, 1.5), "gabled_x",
                   5.213769890164168, 3.0218487809950902),
        roofs.Wing(roofs.Frame(547582.6132382008, 119810.47050665926, ux, uy, 4.096202319215519, 3.0753), "hipped",
                   5.1389485686955405, 2.277677275519759)))
    origin = (547600.0, 119800.0)
    _, _, faces = roofs._local_roof(footprint, roof, origin)
    caps = roofs.ridge_caps(footprint, roof, origin)
    assert len(caps.faces) and _open_edges(caps, [(f, pl) for f, pl, _ in faces]) == []
    plan = [shapely.Polygon(t[:, :2]) for t in _tops(caps)]
    assert sum(p.area for p in plan) == pytest.approx(shapely.union_all(plan).area, rel=1e-3, abs=1e-4)
