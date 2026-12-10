"""Front doors laid out along their wall's whole run (#105): on real-sized outlines at a real origin, turned (lessons:
rotated, not at (0, 0)). A gable end is cut into two pieces at its ridge, and its middle, where meshes.front_door puts
the door's point on most walls, is on the cut; read along the piece, noise of 5e-5 m in the point, or a ridge moved
across the wall (#96), moved the door by up to 6 m."""
import math

import numpy as np
import pytest
import trimesh
from shapely import affinity
from shapely.geometry import Polygon

from vuckfield import roofs, textures

ORIGIN = (547900.0, 120700.0)
GROUND, EAVE, RISE = 20.0, 5.6, 3.0
DEPTH = 14.0  # deeper than any gable end here is wide, so the ridge runs north-south
NOISE_M = 5e-5  # the noise in a door's point along its wall (the outline's snapping, the wings' noding)
SNAPPED_M = 2e-4  # where a door is drawn, give or take the outline snapped to the 0.1 mm grid (roofs.GRID_M)


class House:
    """A house DEPTH deep whose gable end, `width` wide, faces south (the ridge runs north-south), its south-west corner
    10 m east and north of ORIGIN, all turned by deg about ORIGIN."""

    def __init__(self, width: float, deg: float, kink: float = 0.0):
        self.width, self.deg, self.kink = width, deg, kink
        x0, y0 = ORIGIN[0] + 10.0, ORIGIN[1] + 10.0
        self.sw = np.array([x0, y0])
        # kink: the south wall turning by this many degrees at its middle (an outline's node on a near-straight wall)
        mid = (x0 + width / 2, y0 - width / 2 * math.tan(math.radians(kink / 2)))
        ring = [(x0, y0)] + ([mid] if kink else []) + [(x0 + width, y0), (x0 + width, y0 + DEPTH), (x0, y0 + DEPTH)]
        self.poly = affinity.rotate(Polygon(ring), deg, origin=ORIGIN)
        self.frame = roofs.Frame.of(self.poly)

    def turn(self, p):
        """A point given unturned (BNG) turned as the house is."""
        c, s = math.cos(math.radians(self.deg)), math.sin(math.radians(self.deg))
        d = np.asarray(p, float) - ORIGIN
        return np.array([ORIGIN[0] + c * d[0] - s * d[1], ORIGIN[1] + s * d[0] + c * d[1]])

    def along(self, local):
        """Local points (minus ORIGIN, turned) as metres along the south wall from its west end."""
        c, s = math.cos(math.radians(self.deg)), math.sin(math.radians(self.deg))
        d = np.asarray(local, float) + ORIGIN - self.turn(self.sw)
        return d[..., 0] * c + d[..., 1] * s

    def across(self, local):
        """Local points' distance north of the south wall's line (turned with the house)."""
        c, s = math.cos(math.radians(self.deg)), math.sin(math.radians(self.deg))
        d = np.asarray(local, float) + ORIGIN - self.turn(self.sw)
        return -d[..., 0] * s + d[..., 1] * c

    def door_point(self, t: float, noise: float = 0.0):
        """The point `t` of the way along the south wall (on a kinked wall, its node at 0.5), moved by `noise`."""
        drop = (0.5 - abs(t - 0.5)) * self.width * math.tan(math.radians(self.kink / 2))
        return tuple(self.turn(self.sw + [self.width * t + noise, -drop]))

    def ridge_shift(self, split: float) -> float:
        """How far across its box to move the ridge for the gable end to be cut `split` metres along the south wall."""
        f = self.frame
        b = np.array([-f.uy, f.ux])
        e = np.array([math.cos(math.radians(self.deg)), math.sin(math.radians(self.deg))])
        return (split - self.width / 2) / float(b @ e)

    def roofs(self, shift: float = 0.0):
        """The same roof drawn three ways: the plain gable (its ridge in the middle; with a shift, one gabled wing whose
        box is widened, as #96 centres a shared ridge) and two lean-tos meeting at the ridge (#31), at one height."""
        f = self.frame
        if shift == 0.0:
            plain = roofs.Roof("gabled", GROUND, EAVE, RISE, "lidar")
        else:
            cx, cy = f.from_ab(0.0, shift)  # (its box from one eave to past the other: the ridge `shift` across)
            half = f.hw + abs(shift)
            eave = EAVE + RISE - RISE * half / f.hw
            plain = roofs.Roof("gabled", GROUND, eave, RISE * half / f.hw, "lidar",
                               (roofs.Wing(roofs.Frame(float(cx), float(cy), f.ux, f.uy, f.hl, half), "gabled", eave,
                                           RISE * half / f.hw),))
        r = roofs.Ridge(-f.hw, f.hw, shift, EAVE + RISE, RISE / f.hw, RISE / f.hw)
        leans = roofs.Roof("gabled", GROUND, min(r.eaves), EAVE + RISE - min(r.eaves), "lidar",
                           roofs.ridge_wings(f, "a", r))
        return {"gable": plain, "lean-tos": leans}

    def parts(self, roof, door, clad=False):
        return roofs.building_part_groups(self.poly, roof, GROUND - 0.5, ORIGIN, floor_z=GROUND, facade=True,
                                          door=door, clad=clad)


def _door(house, g) -> np.ndarray:
    """The drawn door's foot (its first two corners, as meshes.door_ground reads them), along the south wall."""
    v = g["door"].verts
    assert len(v), "no door drawn"
    return np.sort(house.along(v[:2, :2]))


def _open(g) -> set:
    """The open edges of a house's parts joined (vertices merged to 1e-5 m), each as its two ends rounded."""
    p = roofs.Part.join(list(g.values()))
    m = trimesh.Trimesh(p.verts, p.faces, process=False)
    m.merge_vertices(digits_vertex=5)
    single = trimesh.grouping.group_rows(m.edges_sorted, require_count=1)
    return {tuple(sorted(map(tuple, np.round(m.vertices[e], 4)))) for e in m.edges_sorted[single]}


def _closes_as_without(house, roof, door, **kw) -> bool:
    """The house with the door closes as well as without it: no open edge it has not (a widened gable's box, which
    the tests build here, leaves a hair at an eave corner of its own)."""
    return _open(house.parts(roof, door, **kw)) <= _open(house.parts(roof, None, **kw))


def _bay(width: float, j: int) -> np.ndarray:
    """Bay j's door (DOOR_REACH) along a wall `width` long laid out alone."""
    bays, margin = roofs._bays(width)
    return margin + j * textures.BAY_M + np.array(textures.DOOR_REACH["x"])


@pytest.mark.parametrize("deg", [23.0, 151.0])
@pytest.mark.parametrize("width, t, bay", [(8.5, 0.5, 1), (7.0, 0.5, 1), (8.5, 0.25, 0), (12.0, 0.25, 1)])
def test_a_door_stays_in_its_bay_whatever_the_ridge_and_the_noise(deg, width, t, bay):
    """#105: the door is in the bay of its wall's run nearest its point, whichever piece of the gable end the point
    lies on, wherever the ridge cuts the wall (0.55 m off the middle, as #96 moved ridges), whether the gable is one
    wing or two lean-tos at the same heights, and with noise in the point. 8.5 m: three bays, the middle one across the
    ridge (before: two bays over, 6 m, by the noise); 7 m: two bays, the middle on a tie, the later bay; 12 m: four
    bays, a quarter along on a tie."""
    house = House(width, deg)
    want = _bay(width, bay)
    for shift in (0.0, 0.3, -0.3, 0.55):
        for name, roof in house.roofs(house.ridge_shift(width / 2 + shift) if shift else 0.0).items():
            for noise in (0.0, NOISE_M, -NOISE_M):
                got = _door(house, house.parts(roof, house.door_point(t, noise)))
                assert got == pytest.approx(want, abs=SNAPPED_M), f"{name}, ridge {shift:+}, noise {noise:+}"


@pytest.mark.parametrize("deg", [23.0, 151.0])
@pytest.mark.parametrize("clad", [False, True])
@pytest.mark.parametrize("split", [4.25, 3.70, 4.80, 3.652, 4.8495, 3.6505, 4.83])
def test_a_door_across_a_gable_ends_ridge_closes_the_house(deg, clad, split):
    """#105: a door across the cut at a gable end's ridge is one quad (its foot's corners first) over both pieces, and
    the house still closes: the door's foot and head take the cut's corners, each piece cuts its share of the notch
    and of the plain cell round it. The cut anywhere under the door: in its middle, 0.55 m off it, 2 mm and 2 cm in
    from the door's sides, and 0.5 mm in (within JOINT_SNAP_M: the door's side moves onto it, no hair-thin notch)."""
    house = House(8.5, deg)
    lo, hi = _bay(8.5, 1)
    for name, roof in house.roofs(house.ridge_shift(split)).items():
        g = house.parts(roof, house.door_point(0.5), clad=clad)
        foot = _door(house, g)
        snapped = min(abs(split - lo), abs(split - hi)) <= 1e-3  # (JOINT_SNAP_M, written out: 0.5 mm in, not 2 mm)
        assert foot == pytest.approx([lo, hi], abs=1e-3 + SNAPPED_M if snapped else SNAPPED_M), name
        assert snapped == (min(abs(foot - split)) < SNAPPED_M), f"{name}: the door's side moved onto the cut or not"
        assert _closes_as_without(house, roof, house.door_point(0.5), clad=clad), f"{name}: open, cut at {split} m"
        v = g["door"].verts
        assert np.isclose(v[:, 2], GROUND).sum() >= 2 and np.allclose(v[:2, 2], GROUND)
        assert _quads(g) == 1, f"{name}: the door drawn more than once"


def _quads(g) -> int:
    """How many doors a house's "door" part draws (its faces' connected sets, vertices merged)."""
    m = trimesh.Trimesh(g["door"].verts, g["door"].faces, process=False)
    m.merge_vertices(digits_vertex=5)
    return len(trimesh.graph.connected_components(m.face_adjacency, min_len=1, nodes=np.arange(len(m.faces))))


@pytest.mark.parametrize("off, bay", [(-0.03, 0), (-0.003, 1), (0.003, 1), (0.03, 1)])
def test_a_tie_is_two_bays_within_a_centimetre_of_the_point(off, bay):
    """#105: a 7 m gable end's middle is a boundary between its two bays. A point within TIE_M (1 cm, written out here)
    of it is on the tie, which the later bay takes; 3 cm before it, the earlier bay is nearer."""
    house = House(7.0, 23.0)
    for name, roof in house.roofs().items():
        got = _door(house, house.parts(roof, house.door_point(0.5, off)))
        assert got == pytest.approx(_bay(7.0, bay), abs=SNAPPED_M), name


@pytest.mark.parametrize("side", ["start", "end"])
@pytest.mark.parametrize("inside", [-0.003, 0.003, 0.03])
def test_a_cells_side_near_a_cut_is_moved_onto_it(side, inside):
    """#105 review: a side of the plain cell round the door that ends within DOOR_EDGE_M (5 cm) of a cut, either side
    of it (3 mm past it, 3 mm and 3 cm inside the cell), is moved onto the cut (it is plain wall), so no strip of
    facade a few mm wide is left beside it: its start (the door in a 7 m wall's later bay) or its end (in its first,
    a quarter along). The house closes as it does without the door, and the door is drawn once."""
    house = House(7.0, 23.0)
    (w0, w1), m = textures.WINDOW_REACH["x"], roofs.BLANK_MARGIN_M
    if side == "start":
        t, (lo, hi) = 0.5, _bay(7.0, 1)
        edge, split, near = 3.5 + w0 - m, 3.5 + w0 - m + inside, lambda s: s < lo
    else:
        t, (lo, hi) = 0.25, _bay(7.0, 0)
        edge, split, near = 0.5 + w1 + m, 0.5 + w1 + m - inside, lambda s: s > hi
    for name, roof in house.roofs(house.ridge_shift(split)).items():
        g = house.parts(roof, house.door_point(t))
        assert _door(house, g) == pytest.approx([lo, hi], abs=SNAPPED_M), name
        assert _closes_as_without(house, roof, house.door_point(t)), name
        assert _quads(g) == 1
        plain = g["plain"].verts[g["plain"].faces]
        s, z = house.along(plain[:, :, :2]), plain[:, :, 2]
        cell = (z.max(axis=1) < GROUND + 3.0) & (z.min(axis=1) > GROUND - 1e-6) & near(s.mean(axis=1)) \
            & (np.abs(s.mean(axis=1) - edge) < 0.3)  # the cell round the door, its side towards the cut
        got = s[cell].min() if side == "start" else s[cell].max()
        assert cell.any() and got == pytest.approx(split, abs=SNAPPED_M), f"{name}: the cell's side not on the cut"
        tri = g["facade"].verts[g["facade"].faces]
        s, z = house.along(tri[:, :, :2]).mean(axis=1), tri[:, :, 2].mean(axis=1)
        between = (s > split) & (s < lo) if side == "start" else (s > hi) & (s < split)
        assert not (between & (z > GROUND) & (z < GROUND + 1.5)).any(), f"{name}: facade in the cell"


def test_a_door_taller_than_its_cell_closes_the_house_across_a_cut():
    """#105 review: on a house of low storeys the door (a storey of its own, DOOR_STOREY_M at least) stands taller than
    the plain cell round it, so its sides take the cell's top; across the cut at the ridge too."""
    house = House(8.5, 151.0)
    roof = roofs.Roof("gabled", GROUND, 4.2, RISE, "lidar")  # two storeys of 2.1 m: the cell's top under the door's
    g = house.parts(roof, house.door_point(0.5))
    v = g["door"].verts
    assert len(v) > 6 and _door(house, g) == pytest.approx(_bay(8.5, 1), abs=SNAPPED_M)
    assert len(np.unique(np.round(v[:, 2], 6))) == 4  # foot, the cell's top, the head; and the fan's middle
    assert _closes_as_without(house, roof, house.door_point(0.5)) and _quads(g) == 1


@pytest.mark.parametrize("up", [1.0, 4.0])
def test_a_buried_window_cell_leaves_the_doors_bay_to_the_door(up):
    """#105 review: where the ground stands over the ground-floor windows' sills (#88), their bays are drawn as plain
    cells, but not the door's bay, laid out on the run: the walls draw no more than they do without the door."""
    house = House(8.5, 23.0)
    roof = house.roofs()["gable"]

    def ground(x, y):  # 1 m up the walls: over every ground-floor sill; 4 m: the first floor's too (the review)
        return np.full(np.shape(x), GROUND + up)

    def area(g):
        p = roofs.Part.join([g[k] for k in ("plain", "ground", "facade", "door")])
        t = p.verts[p.faces]
        return 0.5 * float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum())
    kw = dict(floor_z=GROUND, facade=True, wall_ground=ground)
    with_door = roofs.building_part_groups(house.poly, roof, GROUND - 0.5, ORIGIN, door=house.door_point(0.5), **kw)
    without = roofs.building_part_groups(house.poly, roof, GROUND - 0.5, ORIGIN, door=None, **kw)
    lo, hi = _bay(8.5, 1)
    assert _door(house, with_door) == pytest.approx([lo, hi], abs=SNAPPED_M)
    assert area(with_door) == pytest.approx(area(without), abs=1e-6)
    for role in ("plain", "ground", "facade"):  # nothing but the door drawn where the door is
        t = with_door[role].verts[with_door[role].faces]
        s, z = house.along(t[:, :, :2]).mean(axis=1), t[:, :, 2].mean(axis=1)
        on = np.abs(house.across(t[:, :, :2])).max(axis=1) < 0.01  # on the south wall
        over = on & (s > lo + 0.01) & (s < hi - 0.01) & (z > GROUND + 0.01) & (z < GROUND + 1.9)
        assert not over.any(), f"{role} drawn over the door: {over.sum()} triangles"


def test_the_cell_round_a_door_runs_on_over_the_next_piece():
    """#105: where the door ends just short of the cut at the ridge, the plain cell round it (its bay's ground-floor
    window, which the facade tile draws there) runs on over the next piece, so no strip of that window shows beside the
    door; laid out on one piece, the cell stopped DOOR_EDGE_M short of the piece's end."""
    house = House(7.0, 23.0)  # two bays: the door in the later, 4.4-5.6 m; its cell from about 4.25 m
    lo, hi = _bay(7.0, 1)
    c0 = 3.5 + textures.WINDOW_REACH["x"][0] - roofs.BLANK_MARGIN_M
    split = (c0 + lo) / 2  # the cut between the cell's start and the door's
    for name, roof in house.roofs(house.ridge_shift(split)).items():
        g = house.parts(roof, house.door_point(0.5))
        assert _door(house, g) == pytest.approx([lo, hi], abs=SNAPPED_M)
        assert _closes_as_without(house, roof, house.door_point(0.5)), name
        tri = g["facade"].verts[g["facade"].faces]
        s, z = house.along(tri[:, :, :2]).mean(axis=1), tri[:, :, 2].mean(axis=1)
        cell = (s > c0 + 1e-3) & (s < lo - 1e-3) & (z > GROUND) & (z < GROUND + 1.5)  # (the cell's top is ~2.4 m up)
        assert not cell.any(), f"{name}: facade (its window) drawn in the door's cell, {cell.sum()} triangles"
        plain = g["plain"].verts[g["plain"].faces]
        s, z = house.along(plain[:, :, :2]).mean(axis=1), plain[:, :, 2].mean(axis=1)
        assert ((s > c0) & (s < split) & (z > GROUND) & (z < GROUND + 1.5)).any(), f"{name}: no plain wall there"


@pytest.mark.parametrize("kink, across", [(0.5, True), (3.0, False)])
def test_a_door_crosses_only_a_straight_joint(kink, across):
    """#105: a door stands across a joint of its run only where the pieces turn by less than DOOR_TURN_DEG (a door bent
    by more would show the bend); past that, the bay nearest its point whose door lies on one piece. 0.5 degrees: the
    middle bay, across the node; 3 degrees: one bay over."""
    house = House(8.5, 23.0, kink=kink)
    roof = house.roofs()["gable"]
    g = house.parts(roof, house.door_point(0.5))
    foot = _door(house, g)
    middle = _bay(8.5, 1)
    if across:
        assert foot == pytest.approx(middle, abs=0.01)
    else:
        assert abs(foot.mean() - middle.mean()) == pytest.approx(textures.BAY_M, abs=0.05)
    assert _closes_as_without(house, roof, house.door_point(0.5))


def _two_wings(house, split, west, east):
    """The house's roof as two wings in line along its south wall, split `split` m along it, ridges east-west (the
    south wall their eave side), eaves `west` and `east`: one run whose pieces' door heights differ where one wing's
    facade top clamps them (#133)."""
    c, s = math.cos(math.radians(house.deg)), math.sin(math.radians(house.deg))
    ws = []
    for x0, x1, eave in ((0.0, split, west), (split, house.width, east)):
        cx, cy = house.turn(house.sw + [(x0 + x1) / 2, DEPTH / 2])
        ws.append(roofs.Wing(roofs.Frame(float(cx), float(cy), c, s, (x1 - x0) / 2, DEPTH / 2), "gabled", eave, RISE))
    return roofs.complex_roof(ws, GROUND)


def _run_tops(house, roof, at):
    """The door heights (_door_heights) each piece of the south wall's run reports, as _door_on_run reads them."""
    got = []
    orig = roofs._door_on_run

    def spy(walls, frames, i, door_s, heights_of):
        f = frames[i]
        members = sorted((m for m, g in enumerate(frames) if g.chain == f.chain), key=lambda m: frames[m].s_off)
        got.extend(heights_of(m) for m in members)
        return orig(walls, frames, i, door_s, heights_of)
    roofs._door_on_run = spy
    try:
        house.parts(roof, house.door_point(at / house.width))
    finally:
        roofs._door_on_run = orig
    return got


@pytest.mark.parametrize("deg", [23.0, 151.0])
@pytest.mark.parametrize("west, east, differ", [(3.0, 2.5, 1), (2.16, 2.10, 0)])
def test_a_door_does_not_cross_into_a_wing_of_other_door_heights(deg, west, east, differ):
    """#133: a 12 m south wall of two wings in line, split 8 m along it, one run (one storey of windows each) whose
    door heights differ: eaves 3.0 m west and 2.5 m east, the east wing's facade top clamping its cell 10 cm lower;
    2.16 m and 2.10 m (single-storey wings), the east one's under the door's lintel, clamping its head 4 cm lower. The
    door's point on the joint: its nearest bay (6.9-8.1 m) lies across the joint, so the door goes to the nearest bay
    whose door lies on one wing (9.9-11.1 m); a point at 5 m keeps its own bay. Eaves alike, it stands across."""
    house = House(12.0, deg)
    roof = _two_wings(house, 8.0, west, east)
    tops = _run_tops(house, roof, 8.0)
    assert len(tops) == 2 and None not in tops  # one run
    assert abs(tops[0][differ] - tops[1][differ]) > 0.03 and tops[0][1 - differ] == tops[1][1 - differ]
    assert _door(house, house.parts(roof, house.door_point(8.0 / 12.0))) == pytest.approx(_bay(12.0, 3),
                                                                                         abs=SNAPPED_M)
    assert _door(house, house.parts(roof, house.door_point(5.0 / 12.0))) == pytest.approx(_bay(12.0, 1),
                                                                                         abs=SNAPPED_M)
    assert _closes_as_without(house, roof, house.door_point(8.0 / 12.0))
    alike = _two_wings(house, 8.0, west, west)
    assert _door(house, house.parts(alike, house.door_point(8.0 / 12.0))) == pytest.approx(_bay(12.0, 2),
                                                                                          abs=SNAPPED_M)


@pytest.mark.parametrize("deg", [23.0, 151.0])
@pytest.mark.parametrize("split, at, bay", [(8.13, 7.5, 3), (8.16, 7.5, 2), (9.87, 10.5, 2), (9.84, 10.5, 3)])
def test_a_door_keeps_door_edge_m_from_a_wing_of_other_door_heights(deg, split, at, bay):
    """#133: the stretch of pieces at the door's heights ends at the joint with the other wing; a door must stand
    DOOR_EDGE_M (5 cm) inside it, at either end. Eaves 3.0 m west and 2.5 m east. Bay 2's door ends at 8.1 m: 3 cm
    short of a joint at 8.13 m it goes to the next bay, on the east wing; 6 cm short (8.16 m) it stays. Bay 3's starts
    at 9.9 m: 3 cm past a joint at 9.87 m it goes back to bay 2, on the west wing; 6 cm past (9.84 m) it stays."""
    house = House(12.0, deg)
    roof = _two_wings(house, split, 3.0, 2.5)
    tops = _run_tops(house, roof, at)
    assert len(tops) == 2 and abs(tops[0][1] - tops[1][1]) > 0.05
    got = _door(house, house.parts(roof, house.door_point(at / 12.0)))
    assert got == pytest.approx(_bay(12.0, bay), abs=SNAPPED_M)
    assert _closes_as_without(house, roof, house.door_point(at / 12.0))


@pytest.mark.parametrize("deg", [23.0, 151.0])
@pytest.mark.parametrize("west, east, apart", [(2.6, 2.42, 1), (2.142, 2.16, 0)])
def test_a_door_across_wings_a_hair_apart_takes_one_height(deg, west, east, apart):
    """#133: eaves 2.6 m and 2.42 m clamp the two wings' cells 0.7 mm apart, 2.142 m and 2.16 m their doors' heads
    0.6 mm apart (single-storey wings): within Z_TOL_M they are one height, so the door stands across their joint,
    its notch and the plain cell round it at one height on both pieces (each at its own would leave a step at the
    joint): the house closes as it does without the door, the door one quad."""
    house = House(12.0, deg)
    roof = _two_wings(house, 8.0, west, east)
    tops = _run_tops(house, roof, 8.0)
    assert len(tops) == 2 and max(abs(a - b) for a, b in zip(*tops)) < roofs.Z_TOL_M
    assert tops[0][apart] != tops[1][apart] and tops[0][1 - apart] == tops[1][1 - apart]
    g = house.parts(roof, house.door_point(8.0 / 12.0))
    assert _door(house, g) == pytest.approx(_bay(12.0, 2), abs=SNAPPED_M)  # across the joint at 8 m
    assert _closes_as_without(house, roof, house.door_point(8.0 / 12.0)) and _quads(g) == 1
