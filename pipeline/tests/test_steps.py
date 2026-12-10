"""Front steps (#81): steps.py on synthetic ground, at a real origin and turned (lessons: rotated, not at (0, 0)).
Clearances are written out here (0.3 m, 1.2 m, 0.05 m), not read from steps, so a changed constant fails."""
import math
from typing import NamedTuple

import numpy as np
import pytest
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import Polygon, box

from vuckfield import roofs, steps

ORIGIN = (547900.0, 120700.0)


class Ground:
    """A plane: z = z0 + gx * (e - E0) + gy * (n - N0)."""

    def __init__(self, z0=20.0, gx=0.0, gy=0.0):
        self.z0, self.gx, self.gy = z0, gx, gy

    def sample(self, e, n):
        return self.z0 + self.gx * (np.asarray(e) - ORIGIN[0]) + self.gy * (np.asarray(n) - ORIGIN[1])


def _house(deg=0.0, quad=1.8):
    """A 10 x 8 m house south of its front wall (n = ORIGIN's), its door's sill `quad` wide on the middle, all turned
    by deg about the door's middle. rot turns any other shape the same way."""
    rot = lambda g: affinity.rotate(g, deg, origin=ORIGIN)  # noqa: E731
    house = rot(box(ORIGIN[0] - 5, ORIGIN[1] - 8, ORIGIN[0] + 5, ORIGIN[1]))
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    foot = np.array([[-quad / 2, 0.0], [quad / 2, 0.0]]) @ np.array([[c, s], [-s, c]]) + ORIGIN
    return house, foot, rot


@pytest.mark.parametrize("deg", [0.0, 23.0, 151.0])
@pytest.mark.parametrize("over", [0.4, 1.0, 1.12])
def test_a_flight_reaches_its_ground_on_equal_risers(deg, over):
    house, foot, _ = _house(deg)
    f = steps.plan(1, foot, 20.0 + over, house, Ground())
    tops = [z for _, _, z in f.treads]
    n = math.ceil(over / 0.18 - 1e-9)
    assert len(f.treads) == n and not f.short
    rises = -np.diff(tops + [20.0])
    assert rises == pytest.approx(np.full(n, over / n)) and rises.max() <= 0.18 + 1e-9
    assert f.treads[0][:2] == pytest.approx((0.0, 0.6)) and tops[0] == 20.0 + over
    assert f.depth == pytest.approx(0.6 + (n - 1) * 0.28)
    assert f.hi - f.lo == pytest.approx(1.3) and f.bottom <= 20.0 - 0.5 + 1e-9
    # it stands out from the wall, not into the house
    assert f.footprint().intersection(house).area < 1e-6 and f.footprint().distance(house) < 1e-6


@pytest.mark.parametrize("quad", [1.8, 1.2])
def test_a_flight_is_as_wide_whatever_its_door_quad(quad):
    # textures' batch 2 draws a door quad 1.2 m wide: the flight stays 1.3 m, on its middle
    _, foot, _ = _house(quad=quad)
    house = box(ORIGIN[0] - 5, ORIGIN[1] - 8, ORIGIN[0] + 5, ORIGIN[1])
    f = steps.plan(1, foot, 20.5, house, Ground())
    assert (f.lo, f.hi) == pytest.approx((-0.65, 0.65)) and f.mid == pytest.approx(ORIGIN)


def test_no_step_under_a_sill_within_step_min_of_its_ground():
    house, foot, _ = _house()
    assert steps.plan(1, foot, 0.15, house, Ground(z0=0.0)) is None  # 0.15 m over: no step (exactly)
    f = steps.plan(1, foot, 0.16, house, Ground(z0=0.0))
    assert len(f.treads) == 1 and f.treads[0][2] == pytest.approx(0.16)  # a landing block


def test_ground_falling_across_the_door():
    # the sill on the high end (D74); the flight's solid reaches under the low end, its treads level
    house, foot, _ = _house()
    g = Ground(gx=-0.2)  # falling 0.36 m across the 1.8 m door
    sill = float(np.max(g.sample(foot[:, 0], foot[:, 1])))
    f = steps.plan(1, foot, sill, house, g)
    assert f is not None and f.bottom < float(np.min(g.sample(foot[:, 0], foot[:, 1]))) - 0.5 + 1e-9


def test_a_flight_follows_ground_falling_away_to_meet_it():
    # ground falling 0.2 m a metre from the wall: the flight runs on until its last tread is a riser over the ground
    house, foot, _ = _house()
    g = Ground(gy=-0.2)
    f = steps.plan(1, foot, 20.4, house, g)
    k = len(f.treads)
    rise = (f.sill - f.treads[-1][2]) / (k - 1)
    ground = float(g.sample(ORIGIN[0], ORIGIN[1] + f.depth))
    assert not f.short and f.treads[-1][2] - ground == pytest.approx(rise) and rise <= 0.18 + 1e-9 and k > 3


@pytest.mark.parametrize("deg", [0.0, 23.0])
@pytest.mark.parametrize("over", [0.16, 0.5, 1.12])
def test_a_flight_is_a_closed_solid_with_no_needles(deg, over):
    # review of #81: earcut laid zero-area needles along the treads' corners, which stand in a line
    house, foot, _ = _house(deg)
    f = steps.plan(1, foot, 20.0 + over, house, Ground())
    p = steps.part(f, ORIGIN)
    tri = p.verts[p.faces]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    assert area.min() > 1e-3
    mesh = trimesh.Trimesh(p.verts, p.faces, process=True)
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0
    expect = (f.hi - f.lo) * sum((d1 - d0) * (z - f.bottom) for d0, d1, z in f.treads)
    assert mesh.volume == pytest.approx(expect, rel=1e-9)
    assert len(p.uv) == len(p.verts)
    up = mesh.face_normals[:, 2] > 0.99  # tread tops face up
    assert np.allclose(np.unique(np.round(mesh.triangles_center[up, 2], 6)),
                       sorted(np.round(np.array([z for _, _, z in f.treads]), 6)))
    # and each vertex normal, area-weighted as meshes draws them, agrees with its own face (#78)
    m = trimesh.Trimesh(p.verts, p.faces, process=False)
    n = trimesh.geometry.weighted_vertex_normals(len(m.vertices), m.faces, m.face_normals,
                                                 np.repeat(m.area_faces[:, None], 3, axis=1))
    assert np.einsum("fij,fj->fi", n[m.faces], m.face_normals).min() > 0.999


@pytest.mark.parametrize("deg", [0.0, 151.0])
def test_a_flight_keeps_off_a_carriageway(deg):
    house, foot, rot = _house(deg)
    road = rot(box(ORIGIN[0] - 20, ORIGIN[1] + 1.53, ORIGIN[0] + 20, ORIGIN[1] + 8))
    f = steps.plan(1, foot, 21.0, house, Ground(), roads=road)  # 2.0 m deep as it would be: steeper, 1.18 m
    assert not f.short and f.footprint().distance(road) >= 0.3 - 1e-6
    assert len(f.treads) == 5 and f.treads[0][1] == pytest.approx(0.3)
    near = rot(box(ORIGIN[0] - 20, ORIGIN[1] + 0.9, ORIGIN[0] + 20, ORIGIN[1] + 8))
    f = steps.plan(1, foot, 21.0, house, Ground(), roads=near)
    assert f.short and f.footprint().distance(near) >= 0.3 - 1e-6


@pytest.mark.parametrize("gap, depth", [(0.55, 0.25), (0.4, None), (0.0, None)])
def test_a_doorstep_by_a_carriageway_keeps_its_clearance_or_is_not_drawn(gap, depth):
    # review of #81: a doorstep was forced 0.15 m deep even on the carriageway itself. A carriageway is a hard limit:
    # a doorstep as deep as its 0.3 m clearance leaves, at least 0.15 m; with less room, none (counted)
    house, foot, _ = _house()
    road = box(ORIGIN[0] - 20, ORIGIN[1] + gap, ORIGIN[0] + 20, ORIGIN[1] + 8)
    f = steps.plan(1, foot, 20.4, house, Ground(), roads=road)
    assert f.short
    if depth is None:
        assert f.treads == () and steps.part(f, ORIGIN).faces.size == 0
    else:
        assert len(f.treads) == 1 and f.depth == pytest.approx(depth, abs=0.05)
        assert f.footprint().distance(road) >= 0.3 - 1e-6


def test_a_door_on_a_party_wall_gets_no_step():
    # review of #81: doors front_door put on a wall shared with the next house drew a doorstep inside it
    house, foot, _ = _house()
    neighbour = box(ORIGIN[0] - 5, ORIGIN[1], ORIGIN[0] + 5, ORIGIN[1] + 8)
    f = steps.plan(1, foot, 20.5, house, Ground(), others=neighbour)
    assert f.short and f.treads == ()


@pytest.mark.parametrize("deg", [0.0, 151.0])
def test_a_flight_stops_short_of_a_building_its_own_or_another(deg):
    house, foot, rot = _house(deg)
    shed = rot(box(ORIGIN[0] + 0.4, ORIGIN[1] + 1.2, ORIGIN[0] + 3, ORIGIN[1] + 4))  # covers one edge of the flight
    f = steps.plan(1, foot, 21.0, house, Ground(), others=shed)
    assert f.footprint().distance(shed) >= 0.05 - 1e-6 and f.depth > 0.3
    # a courtyard 1.5 m deep in front of a door on its wall (the house's own outline)
    court = rot(Polygon(box(ORIGIN[0] - 10, ORIGIN[1] - 8, ORIGIN[0] + 10, ORIGIN[1] + 6).exterior.coords,
                        [box(ORIGIN[0] - 3, ORIGIN[1], ORIGIN[0] + 3, ORIGIN[1] + 1.5).exterior.coords]))
    f = steps.plan(1, foot, 21.0, court, Ground())
    assert f.footprint().intersection(court).area < 1e-6 and f.depth <= 1.5 - 0.05 + 1e-6


def test_a_flight_leaves_a_footway_clear_on_every_line():
    # review of #81: the footway was read on its widest line; a kerb at an angle to the wall leaves less on the others
    house, foot, _ = _house()
    paved = box(ORIGIN[0] - 20, ORIGIN[1], ORIGIN[0] + 20, ORIGIN[1] + 3.5)  # a 3.5 m pavement against the wall
    f = steps.plan(1, foot, 21.0, house, Ground(), paved=paved)
    assert 3.5 - f.depth >= 1.2 - 1e-6 and len(f.treads) == math.ceil(1.0 / 0.18)  # to the ground under the paving
    kerb = Polygon([(ORIGIN[0] - 20, ORIGIN[1] + 1.2), (ORIGIN[0] + 20, ORIGIN[1] + 5.2), (ORIGIN[0] + 20, ORIGIN[1] + 9),
                    (ORIGIN[0] - 20, ORIGIN[1] + 9)])  # its far side 3.0 m out at the door's middle, 2.95 at its west end
    pavement = Polygon([(ORIGIN[0] - 20, ORIGIN[1]), (ORIGIN[0] + 20, ORIGIN[1]), *list(kerb.exterior.coords)[1::-1]])
    f = steps.plan(1, foot, 21.0, house, Ground(), roads=kerb, paved=pavement)
    for s in (f.lo, 0.0, f.hi):
        p = np.asarray(f.mid) + np.asarray(f.along) * s + np.asarray(f.out) * f.depth
        line = shapely.LineString([p, p + np.asarray(f.out) * 9])
        assert line.intersection(pavement).length >= 1.2 - 0.06  # (read every 0.05 m)


def test_a_flight_stops_where_the_ground_falls_away_faster_than_steps():
    # ground falling 0.8 m a metre away from the wall (a bank): no flight runs on down it; RISERS_MAX, counted short
    house, foot, _ = _house()
    f = steps.plan(1, foot, 20.5, house, Ground(gy=-0.8))
    assert len(f.treads) == 8 and f.short
    assert -np.diff([z for _, _, z in f.treads]) == pytest.approx(np.full(7, 0.18))
    assert f.depth <= 0.6 + 7 * 0.28 + 1e-9


def test_flights_side_by_side_are_trimmed_apart():
    house, foot, _ = _house()
    a = steps.plan(1, foot, 21.0, house, Ground())
    b = steps.plan(2, foot + [1.0, 0.0], 21.0, house, Ground())  # next door's, 1 m along the same wall
    assert a.footprint().intersects(b.footprint())
    (a2, b2), trimmed, left = steps.apart([a, b])
    assert trimmed == 1 and left == 0
    assert a2.footprint().distance(b2.footprint()) == pytest.approx(0.02)
    assert a2.hi == pytest.approx(0.5 - 0.01) and b2.lo == pytest.approx(-0.5 + 0.01)
    # and three in a row: the middle one trimmed on both sides
    c = steps.plan(3, foot + [2.0, 0.0], 21.0, house, Ground())
    out, trimmed, left = steps.apart([a, b, c])
    assert trimmed == 2 and left == 0 and (out[1].lo, out[1].hi) == pytest.approx((-0.49, 0.49))


@pytest.mark.parametrize("turn", [5.0, 12.0, -12.0])
def test_flights_at_an_angle_are_trimmed_apart_or_counted(turn):
    # review of #81: b's wall turned towards a's; a trim on a's axis alone left them overlapping, counted as apart
    house, foot, _ = _house()
    a = steps.plan(1, foot, 21.0, house, Ground())
    house_b, foot_b, _ = _house(turn)
    b = steps.plan(2, foot_b + [1.1, 0.0], 21.0, affinity.translate(house_b, 1.1, 0.0), Ground())
    out, trimmed, left = steps.apart([a, b])
    assert left == 1 or out[0].footprint().distance(out[1].footprint()) >= 0.01 - 1e-9
    assert steps.apart([a, b])[1] == trimmed  # and nothing counted trimmed unless trimmed: apart twice changes none
    again, trimmed2, _ = steps.apart(out)
    assert trimmed2 == 0 or again != out


def _paving(rot, d0=0.0, d1=2.5, lift=0.15, z0=20.0, gx=0.0, gy=0.0, skirt=True):
    """A paved band in front of _house's wall, from d0 to d1 out and 20 m along it, `lift` over Ground(z0, gx, gy),
    as streets.surface_mesh draws it: a draped top and a skirt down into the ground, glTF y-up, local to ORIGIN."""
    band = rot(box(ORIGIN[0] - 10, ORIGIN[1] + d0, ORIGIN[0] + 10, ORIGIN[1] + d1))
    corners = np.asarray(band.exterior.coords)[:4]
    g = Ground(z0, gx, gy)
    z = g.sample(corners[:, 0], corners[:, 1]) + lift
    top = np.column_stack([corners[:, 0] - ORIGIN[0], z, ORIGIN[1] - corners[:, 1]])
    verts, faces = [top], [[0, 1, 2], [0, 2, 3]]
    if skirt:
        verts.append(top - [0, 0.3, 0])
        faces += [[0, 4, 5], [0, 5, 1]]
    mesh = trimesh.Trimesh(np.vstack(verts), faces, process=False)
    if mesh.face_normals[0, 1] < 0:
        mesh.invert()
    return mesh


def test_drawn_ground_reads_the_street_meshes_exactly():
    # #92: the paving's height where it is drawn (its top faces, not its skirts), the terrain where it is higher or
    # nothing is drawn
    _, _, rot = _house(23.0)
    g = Ground(gx=0.05, gy=-0.03)
    drawn = steps.DrawnGround(g, [_paving(rot, gx=0.05, gy=-0.03)], ORIGIN)
    band = rot(box(ORIGIN[0] - 10, ORIGIN[1], ORIGIN[0] + 10, ORIGIN[1] + 2.5))
    rng = np.random.default_rng(92)
    p = rng.uniform(-6, 6, (400, 2)) + ORIGIN
    on = shapely.contains_xy(band, p[:, 0], p[:, 1])
    assert 50 < on.sum() < 350
    want = g.sample(p[:, 0], p[:, 1]) + np.where(on, 0.15, 0.0)
    assert drawn.sample(p[:, 0], p[:, 1]) == pytest.approx(want, abs=1e-9)
    assert np.isneginf(drawn.streets(p[~on, 0], p[~on, 1])).all()
    # paving drawn lower than the terrain (the kerb caps it on a bank): the terrain, which is drawn over it
    low = steps.DrawnGround(Ground(), [_paving(rot, lift=-0.1)], ORIGIN)
    assert low.sample(p[on, 0], p[on, 1]) == pytest.approx(np.full(on.sum(), 20.0))


@pytest.mark.parametrize("deg", [0.0, 151.0])
def test_a_door_onto_paving_is_planned_on_the_paving(deg):
    # #92: planned on the terrain, a landing block over paving drawn 0.15 m over it stood within a centimetre of it
    house, foot, rot = _house(deg)
    drawn = steps.DrawnGround(Ground(), [_paving(rot)], ORIGIN)
    # 0.17 m over the terrain, 0.02 m over the paving: no step (D80's landing block would lie 2 cm over it)
    assert steps.plan(1, foot, 20.17, house, Ground()) is not None
    assert not steps.needed(foot, 20.17, drawn, house)
    assert steps.plan(1, foot, 20.17, house, Ground(), drawn=drawn) is None
    # 0.17 m over the paving: a landing block, its top that far over it
    f = steps.plan(1, foot, 20.32, house, Ground(), drawn=drawn)
    assert len(f.treads) == 1 and f.treads[0][2] - 20.15 == pytest.approx(0.17)
    # a flight down to the paving, its last riser standing on it, not buried in it; the solid runs on under the
    # terrain all the same
    f = steps.plan(1, foot, 21.0, house, Ground(), drawn=drawn)
    n = math.ceil(0.85 / 0.18 - 1e-9)
    assert len(f.treads) == n and not f.short
    rises = -np.diff([z for _, _, z in f.treads] + [20.15])
    assert rises == pytest.approx(np.full(n, 0.85 / n)) and f.bottom <= 20.0 - 0.5 + 1e-9


@pytest.mark.parametrize("deg", [0.0, 151.0])
@pytest.mark.parametrize("start, lift, depth", [(0.42, 0.15, 0.4), (0.42, 0.18, 0.4), (0.42, 0.12, 0.6),
                                                (0.12, 0.15, 0.1), (0.03, 0.15, None)])
def test_a_flight_ends_where_it_meets_a_pavement(deg, start, lift, depth):
    # #92: a pavement past a strip of lower ground by the wall, at about the sill's level (here 0.17 m over the
    # ground): the landing runs up to it, not on over it within 2 cm (a z-fight), filling the strip however narrow; with
    # a pavement up to the door (at the first reading, 5 cm out) none; one 3 cm or more under the landing (lift 0.12)
    # runs under it
    house, foot, rot = _house(deg)
    drawn = steps.DrawnGround(Ground(), [_paving(rot, d0=start, lift=lift)], ORIGIN)
    f = steps.plan(1, foot, 20.17, house, Ground(), drawn=drawn)
    if depth is None:  # the pavement at the door: it needs none
        assert f is None
        return
    assert len(f.treads) == 1 and f.depth == pytest.approx(depth)
    band = rot(box(ORIGIN[0] - 10, ORIGIN[1] + start, ORIGIN[0] + 10, ORIGIN[1] + 2.5))
    under = f.footprint().intersection(band).area
    assert under < 1e-6 or 20.17 - (20.0 + lift) >= 0.03 - 1e-9


@pytest.mark.parametrize("deg", [0.0, 23.0])
def test_lower_treads_end_where_they_meet_a_pavement(deg):
    # a footpath 1-1.3 m out, beyond it lower ground: the flight's foot is on that ground, 0.6 m under the sill, so its
    # fourth tread would lie flush on the path (0.15 m up); the flight ends at the third, 0.15 m over the path
    house, foot, rot = _house(deg)
    drawn = steps.DrawnGround(Ground(), [_paving(rot, d0=1.0, d1=1.3)], ORIGIN)
    plain = steps.plan(1, foot, 20.6, house, Ground(), drawn=steps.DrawnGround(Ground(), [], ORIGIN))
    assert len(plain.treads) == 4 and plain.treads[-1][2] == pytest.approx(20.15)
    f = steps.plan(1, foot, 20.6, house, Ground(), drawn=drawn)
    assert f.treads == plain.treads[:3] and f.depth == pytest.approx(1.16)
    for d0, d1, z in f.treads:
        p = (np.asarray(f.mid) + np.asarray(f.out) * np.linspace(d0 + 0.01, d1 - 0.01, 20)[:, None, None]
             + np.asarray(f.along) * np.linspace(f.lo, f.hi, 7)[None, :, None]).reshape(-1, 2)
        s = drawn.streets(p[:, 0], p[:, 1])
        assert np.all(~np.isfinite(s) | (s <= z - 0.03 + 1e-9))


def test_a_pavement_rising_across_a_flight_does_not_end_it():
    # a pavement rising steeply across the flight (along the wall) comes up to its lower treads on one or two lines
    # of five: it crosses them, as ground falling across a door does; ending the flight there would leave the door
    # high over the low side (#81's worst door, 1.12 m, lost its flight so)
    house, foot, rot = _house()
    drawn = steps.DrawnGround(Ground(), [_paving(rot, d0=0.42, gx=0.6)], ORIGIN)
    f = steps.plan(1, foot, 21.0, house, Ground(), drawn=drawn)
    assert len(f.treads) == 5 and f.depth == pytest.approx(1.72)


def test_no_risers_too_low_to_be_steps():
    # the ground falls by the wall and rises again (a pavement at the sill's level 0.75 m out): not a landing and a
    # 5 mm step (the drawn ground at the flight's foot lies 1 cm under the sill), but one landing up to the pavement
    house, foot, rot = _house()
    drawn = steps.DrawnGround(Ground(), [_paving(rot, d0=0.77, lift=0.19)], ORIGIN)
    f = steps.plan(1, foot, 20.2, house, Ground(), drawn=drawn)
    assert len(f.treads) == 1 and f.depth == pytest.approx(0.75)


REGIONS_DIR = __import__("pathlib").Path(__file__).resolve().parents[2] / "regions"


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_doors_over_their_ground_stand_on_steps(region_id):
    """#81 on the built regions: every drawn door whose sill stands more than STEP_MIN_M over the lowest ground across
    it has a flight under it, or is counted as having no room for one; buildings.glb draws as many closed solids, each
    with its highest face against a drawn door, and no two touching. (The counts are the build's own; the glb is what is
    drawn. The next test reads the sills and their ground from the glbs too.)"""
    import regions
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    counts = regions.manifest(region_id)["counts"]
    assert counts["front_steps"] + counts["front_steps_none"] == counts["front_doors_over_ground"]
    assert counts["front_steps_short"] <= counts["front_steps"] and counts["front_steps_touching"] == 0
    scene = trimesh.load(regions.path(region_id) / "buildings.glb", force="scene", process=False)
    paving = [g for g in scene.geometry.values() if g.visual.material.name == "M_paving"]
    doors = [g for g in scene.geometry.values() if g.visual.material.name.startswith("M_door_")]
    if not counts["front_steps"]:
        assert not paving
        return
    solids = trimesh.util.concatenate(paving)
    solids.merge_vertices(merge_tex=True, merge_norm=True)
    solids = solids.split(only_watertight=False)
    assert len(solids) == counts["front_steps"]
    assert all(s.is_watertight and s.is_winding_consistent and s.volume > 0 for s in solids)
    # y-up in the glb: plan is (x, -z). A door is an upright quad on its wall, so its edges in plan lie along the wall
    # under it; a flight's landing (its highest face) must touch one
    lines = []
    for g in doors:
        e = g.vertices[g.edges_unique][:, :, [0, 2]] * [1, -1]
        lines += [shapely.LineString(seg) for seg in e if np.hypot(*(seg[1] - seg[0])) > 0.1]
    tree = shapely.STRtree(lines)
    plans = []
    for s in solids:
        top = s.vertices[np.isclose(s.vertices[:, 1], s.vertices[:, 1].max())]
        landing = shapely.MultiPoint(top[:, [0, 2]] * [1, -1]).convex_hull
        assert len(tree.query(landing, predicate="dwithin", distance=0.02)), f"{region_id}: a flight by no door"
        plans.append(shapely.MultiPoint(s.vertices[:, [0, 2]] * [1, -1]).convex_hull)
    near = shapely.STRtree(plans)
    assert not [(i, j) for i, j in zip(*near.query(plans, predicate="intersects")) if i < j]


def _street_tops(path, material=None):
    """roads.glb's top faces (not the skirts): plan triangles (x, -z), their heights (y) and slopes (rise over run);
    only those of `material` (its glTF name) if given, None if it has none."""
    scene = trimesh.load(path, force="scene", process=False)
    tri = [g.vertices[g.faces] for g in scene.geometry.values() if material in (None, g.visual.material.name)]
    if not tri:
        return None
    tri = np.concatenate(tri)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(normal, axis=1)
    up = (length > 1e-12) & (normal[:, 1] > 0.2 * length)
    slope = np.hypot(normal[up, 0], normal[up, 2]) / normal[up, 1]
    return np.stack([tri[up][:, :, 0], -tri[up][:, :, 2]], axis=2), tri[up][:, :, 1], slope


STEP_MIN = 0.15  # steps.STEP_MIN_M, written out so a changed constant fails
# A glb's vertices are float32: read from them, a door's height over its ground was within 2e-5 m of the build's own
# in the ten regions; a door within this of STEP_MIN may be read either side of it
FLOAT32_M = 1e-4
# What leaves a flight no room for even a doorstep (steps.plan), written out: read every 5 cm out from the wall on 5
# lines across 1.3 m on the door's middle (steps.READ_M, LINES, WIDTH_M), a building within 0.2 m (BUILDING_CLEAR_M +
# LANDING_MIN_M), a carriageway within 0.45 m (ROAD_CLEAR_M + LANDING_MIN_M), or a street surface 5 cm out within
# 3 cm under the sill (CLEAR_M) on 3 of the lines (MEET_LINES): the pavement comes up to the door
NO_ROOM_BUILDING_M, NO_ROOM_ROAD_M, NO_ROOM_MEET_M = 0.2, 0.45, 0.03


def _glb_tops(path, material=None):
    """A glb's top faces (_street_tops' plan and heights; only those of `material` if given) with an STRtree of the
    plan triangles; None if it has none."""
    tops = _street_tops(path, material)
    if tops is None:
        return None
    plan, top, _ = tops
    return plan, top, shapely.STRtree(shapely.polygons(np.concatenate([plan, plan[:, :1]], axis=1)))


def _glb_heights(tops, p):
    """The highest of _glb_tops' faces over each point (nan where none)."""
    out = np.full(len(p), np.nan)
    if tops is None:
        return out
    plan, top, tree = tops
    pi, ti = tree.query(shapely.points(p), predicate="intersects")
    a, b, c = plan[ti, 0], plan[ti, 1], plan[ti, 2]
    u, w, x = b - a, c - a, p[pi] - a
    den = u[:, 0] * w[:, 1] - w[:, 0] * u[:, 1]
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1.0)
    l1 = (x[:, 0] * w[:, 1] - w[:, 0] * x[:, 1]) / den
    l2 = (u[:, 0] * x[:, 1] - x[:, 0] * u[:, 1]) / den
    h = top[ti, 0] + l1 * (top[ti, 1] - top[ti, 0]) + l2 * (top[ti, 2] - top[ti, 0])
    keep = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
    np.fmax.at(out, pi[keep], h[keep])
    return out


class BuiltDoor(NamedTuple):
    over: float  # how far its sill stands over the lowest ground across it (nan: not read)
    foot: np.ndarray  # its two lowest corners in plan (local x, y)
    sill: float
    out: np.ndarray  # a unit vector in plan out from its wall
    no_room: str | None  # what the glbs draw in front of it that leaves a flight no room (None: nothing)


def built_doors(directory, carriageways=()) -> list[BuiltDoor]:
    """#81 read from a built region's glbs alone: each drawn door in buildings.glb. Its quad starts at its floor (D81),
    so its two lowest corners are its foot and their height the sill. Out is the side of its wall that its building's
    floors (buildings.glb's faces looking down) are not on. Its ground as steps.over reads it: the terrain drawn on the
    wall (terrain.glb) at 9 points from jamb to jamb and, where higher, the street surfaces drawn 5 cm out from them
    (roads.glb); over is nan where the terrain is not drawn under all 9 points (a door at or past the region's edge).
    no_room: "building", "carriageway" or "pavement" where one of them stands in front of it as NO_ROOM_* reads them
    (the carriageways: roads.glb's tarmac and the glbs `carriageways` names, the landmark roads)."""
    scene = trimesh.load(directory / "buildings.glb", force="scene", process=False)
    floors, doors = [], []
    for g in scene.geometry.values():
        name = g.visual.material.name
        if name.startswith("M_door_"):
            doors.append(g)
        elif not name.startswith("M_roof") and name != "M_paving":
            down = g.face_normals[:, 1] < -0.99
            floors += [shapely.Polygon(t[:, [0, 2]] * [1, -1]) for t in g.triangles[down]]
    footprints = shapely.union_all(shapely.make_valid(np.array(floors, dtype=object)), grid_size=1e-4)
    shapely.prepare(footprints)
    terrain, streets = _glb_tops(directory / "terrain.glb"), _glb_tops(directory / "roads.glb")
    roads = [_glb_tops(directory / "roads.glb", "M_tarmac")] + [_glb_tops(p) for p in carriageways]
    ds = np.arange(1, 10) * 0.05  # out from the wall, to NO_ROOM_ROAD_M
    out = []
    for g in doors:
        for c in trimesh.graph.connected_components(g.face_adjacency, min_len=1, nodes=np.arange(len(g.faces))):
            v = g.vertices[np.unique(g.faces[c])]
            sill = float(v[:, 1].min())
            foot = v[np.argsort(v[:, 1], kind="stable")[:2]][:, [0, 2]] * [1, -1]  # (#105)
            t = (foot[1] - foot[0]) / np.hypot(*(foot[1] - foot[0]))
            n = np.array([t[1], -t[0]])
            q = foot[0] + np.linspace(0.0, 1.0, 9)[:, None] * (foot[1] - foot[0])
            if (shapely.contains_xy(footprints, *(q + 0.1 * n).T).sum()
                    > shapely.contains_xy(footprints, *(q - 0.1 * n).T).sum()):
                n = -n
            ground = _glb_heights(terrain, q)
            over = math.nan
            if np.isfinite(ground).all():
                over = sill - float(np.min(np.fmax(ground, _glb_heights(streets, q + 0.05 * n))))
            lines = foot.mean(axis=0) + np.linspace(-0.65, 0.65, 5)[:, None] * np.array([n[1], -n[0]])
            pts = lines[None] + ds[:, None, None] * n  # (d, line, 2)
            near = pts[ds <= NO_ROOM_BUILDING_M + 1e-9].reshape(-1, 2)
            far = pts.reshape(-1, 2)
            no_room = None
            if shapely.contains_xy(footprints, near[:, 0], near[:, 1]).any():
                no_room = "building"
            elif any(np.isfinite(_glb_heights(r, far)).any() for r in roads):
                no_room = "carriageway"
            elif (_glb_heights(streets, pts[0]) >= sill - NO_ROOM_MEET_M - FLOAT32_M).sum() >= 3:
                no_room = "pavement"
            out.append(BuiltDoor(over, foot, sill, n, no_room))
    return out


def built_landings(directory) -> list[tuple[shapely.Polygon, float]]:
    """Each flight in a built region's buildings.glb (its "paving" solids) as its landing, its highest face, in plan
    (local x, y) and that face's height."""
    scene = trimesh.load(directory / "buildings.glb", force="scene", process=False)
    paving = [g for g in scene.geometry.values() if g.visual.material.name == "M_paving"]
    if not paving:
        return []
    solids = trimesh.util.concatenate(paving)
    solids.merge_vertices(merge_tex=True, merge_norm=True)
    out = []
    for s in solids.split(only_watertight=False):
        z = float(s.vertices[:, 1].max())
        top = s.vertices[np.isclose(s.vertices[:, 1], z)]
        out.append((shapely.MultiPoint(top[:, [0, 2]] * [1, -1]).convex_hull, z))
    return out


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_doors_over_their_ground_read_from_the_glbs(region_id):
    """#81 on the built regions, read from the glbs alone (the test above takes the build's own counts):
    - each flight's landing stands at its nearest door, level with its sill, on the door's outside (reaching more than
      5 cm out from the wall, nowhere more than 2 cm into it), across its leaf (0.5 m either side of its middle); no
      door has two;
    - no door whose sill stands within STEP_MIN of its ground has a flight;
    - each door whose sill stands more than STEP_MIN over it and has no flight has something in front of it that
      leaves one no room (BuiltDoor.no_room), and there are no more of them than the build counts (front_steps_none).
      That reason is read from this region's glbs alone: a landmark building (its own glb), and the next region's
      buildings and carriageways past the seam, which steps.plan also keeps clear of, are not read; if a bare door at
      one of them trips this, that is why.
    A door is judged where its region's terrain is drawn under it: all but a few at the regions' edges (56 of 6,181 on
    54ec7a7's build), which must lie on them. Their ground is the next region's; read on its terrain.glb, the ground
    the build stood one of them on stood 9 cm higher (#126; once fixed, they can be judged there). One within
    FLOAT32_M of STEP_MIN is not judged."""
    import regions
    from vuckfield.region import Region
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    counts = regions.manifest(region_id)["counts"]
    if "doors_on_terrain" not in counts:  # a build from before #94: its sills read the terrain alone
        pytest.skip(f"{region_id} built before #94 (no doors_on_terrain): rebuild")
    r = Region.load(region_id)
    lanes = [regions.path(region_id) / f"landmark_{lm['id']}.glb" for lm in r.landmarks
             if lm["osm"].startswith("highway=")]
    doors = built_doors(regions.path(region_id), [p for p in lanes if p.exists()])
    assert len(doors) == counts["front_doors"]
    over = np.array([d.over for d in doors])
    feet = [shapely.LineString(d.foot) for d in doors]
    # a door not read lies on the region's edge: part of its foot within 5 cm of it, or past it
    inner = shapely.box(r.min_e - r.origin_e, r.min_n - r.origin_n, r.max_e - r.origin_e,
                        r.max_n - r.origin_n).buffer(-0.05, join_style="mitre")
    off = [i for i in np.flatnonzero(~np.isfinite(over)) if inner.contains(feet[i])]
    assert not off, f"{region_id}: doors with no terrain drawn under them, inside the region: {off[:5]}"
    tree = shapely.STRtree(feet)
    landed = np.zeros(len(doors), int)
    for landing, top in built_landings(regions.path(region_id)):
        i = int(tree.nearest(landing))
        d = doors[i]
        at = f"{region_id}: the flight at {np.round(d.foot.mean(0), 1).tolist()}"
        assert feet[i].distance(landing) <= 0.02, f"{at} stands by no door"
        assert abs(top - d.sill) < FLOAT32_M, f"{at}: its landing at {top:.3f}, the sill {d.sill:.3f}"
        p = shapely.get_coordinates(landing) - d.foot.mean(0)
        out, along = p @ d.out, p @ np.array([d.out[1], -d.out[0]])
        assert out.min() > -0.02 and out.max() > 0.05, f"{at}: not on the door's outside ({out.min():.3f})"
        assert along.min() < -0.5 and along.max() > 0.5, f"{at}: not across its leaf ({along.min():.3f})"
        landed[i] += 1
    assert landed.max(initial=0) <= 1, f"{region_id}: doors with two flights: {np.flatnonzero(landed > 1)[:5]}"
    read = np.isfinite(over)
    high = read & (over > STEP_MIN + FLOAT32_M)
    low = read & (over < STEP_MIN - FLOAT32_M)

    def where(sel):  # (over, local x, y) of the doors selected
        return [(round(float(over[i]), 3), *np.round(doors[i].foot.mean(0), 1).tolist()) for i in np.flatnonzero(sel)]
    lifted = where(low & (landed > 0))
    assert not lifted, f"{region_id}: flights at doors within {STEP_MIN} m of their ground (over, x, y): {lifted[:5]}"
    bare = high & (landed == 0)
    room = where(bare & np.array([d.no_room is None for d in doors]))
    assert not room, f"{region_id}: doors over their ground with no flight, and room for one (over, x, y): {room[:5]}"
    assert bare.sum() <= counts["front_steps_none"], f"{region_id}: doors over their ground, no flight: {where(bare)}"


def flush_treads(directory, gap=0.02, share=0.05, level=None, over=False):
    """The treads of the flights in a built region's buildings.glb that lie within `gap` of a street surface drawn in
    its roads.glb (over or under them; `over`: standing over it) over more than `share` of their top, read on a 2.5 cm
    grid 2 cm inside it; level: only street faces no steeper than that. [((local x, y), top, share)]."""
    scene = trimesh.load(directory / "buildings.glb", force="scene", process=False)
    paving = [g for g in scene.geometry.values() if g.visual.material.name == "M_paving"]
    if not paving:
        return []
    solids = trimesh.util.concatenate(paving)
    solids.merge_vertices(merge_tex=True, merge_norm=True)
    solids = solids.split(only_watertight=False)
    plan, top, slope = _street_tops(directory / "roads.glb")
    if level is not None:
        plan, top, slope = plan[slope <= level], top[slope <= level], slope[slope <= level]
    reach = shapely.union_all([shapely.MultiPoint(s.vertices[:, [0, 2]] * [1, -1]).convex_hull.buffer(0.1)
                               for s in solids])
    tris = shapely.polygons(np.concatenate([plan, plan[:, :1]], axis=1))
    keep = shapely.intersects(tris, reach)
    plan, top, tree = plan[keep], top[keep], shapely.STRtree(tris[keep])
    flush = []
    for s in solids:
        up = s.face_normals[:, 1] > 0.99
        levels = np.round(s.triangles_center[up, 1], 5)
        for z in np.unique(levels):
            face = shapely.union_all([shapely.Polygon(t[:, [0, 2]] * [1, -1])
                                      for t in s.triangles[np.flatnonzero(up)[levels == z]]])
            inner = face.buffer(-0.02) if not face.buffer(-0.02).is_empty else face
            x0, y0, x1, y1 = inner.bounds
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1e-9, 0.025), np.arange(y0, y1 + 1e-9, 0.025))
            p = np.column_stack([gx.ravel(), gy.ravel()])
            p = p[shapely.contains_xy(inner, p[:, 0], p[:, 1])]
            if not len(p):
                continue
            pi, ti = tree.query(shapely.points(p), predicate="intersects")
            a, b, c = plan[ti, 0], plan[ti, 1], plan[ti, 2]
            u, v, w = b - a, c - a, p[pi] - a
            den = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
            ok = np.abs(den) > 1e-12
            den = np.where(ok, den, 1.0)
            l1 = (w[:, 0] * v[:, 1] - v[:, 0] * w[:, 1]) / den
            l2 = (u[:, 0] * w[:, 1] - w[:, 0] * u[:, 1]) / den
            h = top[ti, 0] + l1 * (top[ti, 1] - top[ti, 0]) + l2 * (top[ti, 2] - top[ti, 0])
            near = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6) & (np.abs(h - z) < gap)
            if over:
                near &= h <= z
            part = len(np.unique(pi[near])) / len(p)
            if part > share:
                flush.append((tuple(np.round(p.mean(0), 1)), round(float(z), 2), round(part, 2)))
    return flush


@pytest.mark.parametrize("region_id", sorted(p.stem for p in REGIONS_DIR.glob("*.json")))
def test_built_flights_stand_clear_of_the_drawn_streets(region_id):
    """#92 on the built regions: over a street surface drawn in roads.glb within 1:10 of level, no tread of any flight
    in buildings.glb stands within 2 cm of it, nor lies within 1 cm of it (over or under), over more than 5 % of its
    top (planned on the terrain, landing blocks over paving lay within 1 cm of it: a z-fight). A steeper surface
    crosses a tread along a line, as the terrain does at a door on ground falling across it (D80), and is not read."""
    import regions
    if not regions.built(region_id):
        pytest.skip(f"{region_id} not built")
    over = flush_treads(regions.path(region_id), gap=0.02, level=0.1, over=True)
    near = flush_treads(regions.path(region_id), gap=0.01, level=0.1)
    assert not over, f"{region_id}: treads within 2 cm over the drawn streets (local x, y; top; share): {over[:5]}"
    assert not near, f"{region_id}: treads within 1 cm of the drawn streets (local x, y; top; share): {near[:5]}"
