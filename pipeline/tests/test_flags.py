"""#127 step 3: the flags laid along the street (flags.py): guides joined into chains, the frame along a chain, the
anchors that keep two regions' joints alike, and the cut where the nearest chain changes."""
import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, MultiLineString

from vuckfield import flags


def _line(*pts):
    return LineString([tuple(map(float, p)) for p in pts])


def _ends(chains):
    return sorted(tuple(sorted((tuple(np.round(c[0], 6)), tuple(np.round(c[-1], 6))))) for c, _, _ in chains)


def _jacobians(xy, uv, faces):
    """Each face's d uv / d xy (2 x 2)."""
    a, b, c = faces[:, 0], faces[:, 1], faces[:, 2]
    X = np.stack([xy[b] - xy[a], xy[c] - xy[a]], axis=2)
    U = np.stack([uv[b] - uv[a], uv[c] - uv[a]], axis=2)
    return U @ np.linalg.inv(X)


def _grid(x0, x1, y0, y1, step=1.0):
    """A triangulated grid (counter-clockwise faces), as conform draws a top."""
    xs, ys = np.arange(x0, x1 + 1e-9, step), np.arange(y0, y1 + 1e-9, step)
    X, Y = np.meshgrid(xs, ys)
    xy = np.column_stack([X.ravel(), Y.ravel()])
    nx = len(xs)
    faces = []
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1
            faces += [[a, b, d], [a, d, c]]
    return xy, np.asarray(faces)


def _signed_area(xy, faces):
    t = xy[faces]
    return ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
            - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) / 2


# --- chains ---------------------------------------------------------------------------------------------------------

def test_chains_run_a_street_on_through_a_junction_and_leave_its_side_street_apart():
    west, east = _line((0, 0), (50, 0.5)), _line((50, 0.5), (100, 0))
    side = _line((50, 0.5), (55, 40))
    for e in (east, _line((100, 0), (50, 0.5))):  # however its ways run
        chains = flags.chains([(west, 3.0, "road"), (e, 3.0, "road"), (side, 3.0, "road")])
        assert len(chains) == 2
        main = max(chains, key=lambda c: len(c[0]))[0]
        assert len(main) == 3 and {tuple(main[0]), tuple(main[-1])} == {(0.0, 0.0), (100.0, 0.0)}
    # a crossroads: both streets straight through
    north, south = _line((50, 0.5), (51, 40)), _line((49, -40), (50, 0.5))
    chains = flags.chains([(west, 3.0, "road"), (east, 3.0, "road"), (north, 3.0, "road"), (south, 3.0, "road")])
    assert _ends(chains) == [((0.0, 0.0), (100.0, 0.0)), ((49.0, -40.0), (51.0, 40.0))]
    # neither another width nor a footway runs on into a carriageway
    for other in ((east, 2.0, "road"), (east, 3.0, "foot")):
        assert len(flags.chains([(west, 3.0, "road"), other])) == 2


def test_chains_split_where_a_street_turns_a_corner_and_a_ring_twice():
    corner = flags.chains([(_line((0, 0), (50, 0), (52, 50)), 3.0, "road")])
    assert _ends(corner) == [((0.0, 0.0), (50.0, 0.0)), ((50.0, 0.0), (52.0, 50.0))]  # turns 88 deg
    bend = flags.chains([(_line((0, 0), (50, 0), (90, 30)), 3.0, "road")])  # turns 37 deg: one chain
    assert len(bend) == 1 and len(bend[0][0]) == 3
    turn = np.radians(50)
    assert len(flags.chains([(_line((0, 0), (50, 0), (50 + 40 * np.cos(turn), 40 * np.sin(turn))), 3.0, "road")])) == 2
    a = np.radians(np.arange(0, 360, 30))
    ring = flags.chains([(LineString(np.column_stack([np.cos(a), np.sin(a)]).tolist() + [[1.0, 0.0]]), 3.0, "road")])
    assert len(ring) == 2                              # a roundabout's way: u cannot run round it
    assert sum(LineString(c).length for c, _, _ in ring) == pytest.approx(12 * 2 * np.sin(np.radians(15)))
    # a way's parts (off its decks) stay apart; a part whose vertices lie within a millimetre is no chain
    parts = flags.chains([(MultiLineString([[(0, 0), (40, 0)], [(60, 0), (100, 0)], [(70, 5), (70, 5.0005)]]),
                           3.0, "road")])
    assert _ends(parts) == [((0.0, 0.0), (40.0, 0.0)), ((60.0, 0.0), (100.0, 0.0))]


def _arc(centre, start_deg):
    """A quarter circle of radius 2 in 30 deg steps from start_deg: a kerb's rounded corner."""
    a = np.radians(np.arange(start_deg, start_deg + 91, 30))
    return list(zip(centre[0] + 2 * np.cos(a), centre[1] + 2 * np.sin(a)))


def test_chains_join_the_straightest_pair_at_a_fork_and_close_a_ring_at_its_corner():
    into = _line((-40, 0), (0, 0))
    sharp, gentle = _line((0, 0), (40, -40 * np.tan(np.radians(40)))), _line((0, 0), (40, 40 * np.tan(np.radians(10))))
    chains = flags.chains([(into, 3.0, "road"), (sharp, 3.0, "road"), (gentle, 3.0, "road")])
    assert _ends(chains) == _ends([(np.array(into.coords[:1] + gentle.coords[1:]), 3.0, "road"),
                                   (np.array(sharp.coords), 3.0, "road")])  # on into the branch turning 10 deg, not 40
    # a ring of two ways, round but for the corner where they meet (90 deg): one ring, split at the corner and half
    # way round; not also where its first way starts
    first = [(10.0, 5.0)] + _arc((8, 8), 0) + _arc((2, 8), 90) + [(0.0, 0.0)]
    second = [(0.0, 0.0)] + _arc((8, 2), -90) + [(10.0, 5.0)]
    ring = flags.chains([(LineString(first), 1.0, "foot"), (LineString(second), 1.0, "foot")])
    assert len(ring) == 2 and all({tuple(np.round(c[0], 9)), tuple(np.round(c[-1], 9))} & {(0.0, 0.0)}
                                  for c, _, _ in ring)
    assert sum(LineString(c).length for c, _, _ in ring) == pytest.approx(LineString(first + second).length)


# --- the frame along a chain ----------------------------------------------------------------------------------------

def _chain(points, half=3.0, kind="road"):
    return (np.asarray(points, float), half, kind)


def test_frame_inverts_the_quads_its_vertices_normals_sweep():
    """x = a + t (b - a) + d ((1 - t) N_a + t N_b) on each segment (N a vertex's mitre normal) gives back s = s_a +
    t |b - a| and d: u stays continuous round a bend, on its outside and its inside, and d is the distance from
    each segment's own line."""
    ang = np.radians(np.linspace(0, 80, 9))
    p = np.column_stack([1000 + 40 * np.sin(ang), 2000 + 40 * (1 - np.cos(ang))])  # a bend, 10 deg a vertex
    e = np.diff(p, axis=0)
    length = np.linalg.norm(e, axis=1)
    t = e / length[:, None]
    n = np.column_stack([-t[:, 1], t[:, 0]])
    N = np.vstack([n[:1], (n[:-1] + n[1:]) / np.einsum("ij,ij->i", n[:-1] + n[1:], n[1:])[:, None], n[-1:]])
    s0 = np.concatenate([[0], np.cumsum(length)])
    rng = np.random.default_rng(1)
    j = rng.integers(0, len(e), 400)
    tt = rng.uniform(0, 1, 400)
    d = rng.uniform(-9, 9, 400)
    x = p[j] + tt[:, None] * e[j] + d[:, None] * ((1 - tt)[:, None] * N[j] + tt[:, None] * N[j + 1])
    s, dd = flags._frame(x, p)
    assert np.abs(s - (s0[j] + tt * length[j])).max() < 1e-9
    assert np.abs(dd - d).max() < 1e-9


def test_frame_runs_straight_on_past_a_chains_ends():
    p = np.array([[0.0, 0.0], [10.0, 0.0], [20.0, 3.0]])
    s, d = flags._frame(np.array([[-4.0, 2.5], [-4.0, -1.0]]), p)
    assert s == pytest.approx([-4.0, -4.0]) and d == pytest.approx([2.5, -1.0])
    t = np.array([10.0, 3.0]) / np.hypot(10, 3)
    n = np.array([-t[1], t[0]])
    x = np.array([[20.0, 3.0]]) + 5 * t + 2 * n
    s, d = flags._frame(x, p)
    assert s == pytest.approx([10 + np.hypot(10, 3) + 5]) and d == pytest.approx([2.0])


def test_frame_takes_a_point_from_its_own_segment_where_a_chain_curls_back_past_its_start():
    """A chain turning 40 deg at each of five vertices (a turning head drawn as one way): beside its last segment a
    point lies in its first segment's quad too, run on past the chain's start 25 m off; it takes the nearest."""
    h = np.radians(np.arange(0, 201, 40))
    p = np.vstack([[0.0, 0.0], np.cumsum(10 * np.column_stack([np.cos(h), np.sin(h)]), axis=0)])
    e = np.diff(p, axis=0) / 10
    n = np.column_stack([-e[:, 1], e[:, 0]])
    rng = np.random.default_rng(4)
    j = np.repeat(np.arange(len(e)), 40)
    tt, d = rng.uniform(0.3, 0.9, len(j)), rng.uniform(-1.5, 1.5, len(j))
    x = p[j] + 10 * tt[:, None] * e[j] + d[:, None] * n[j]
    assert (x[j == len(e) - 1, 0] < 0).sum() > 10          # the test holds points past the start's line
    s, dd = flags._frame(x, p)
    assert np.abs(dd - d).max() < 1e-9
    assert ((s >= 10 * j) & (s <= 10 * (j + 1))).all()


def test_uv_lays_courses_out_from_the_kerb_on_either_side_and_a_footways_about_its_middle():
    th = 0.37
    t, n = np.array([np.cos(th), np.sin(th)]), np.array([-np.sin(th), np.cos(th)])
    p = np.array([1010.0, 1007.0]) + np.outer([0.0, 60.0], t)
    rng = np.random.default_rng(2)
    along, off = rng.uniform(0, 60, 300), rng.choice([-1, 1], 300) * rng.uniform(3.0, 9.0, 300)
    x = p[0] + np.outer(along, t) + np.outer(off, n)
    uv = flags.uv(x, _chain(p, 3.0, "road"))
    assert uv[:, 1] == pytest.approx(np.abs(off) - 3.0)       # 0 at the kerb, either side
    foot = flags.uv(x, _chain(p, 3.0, "foot"))
    assert foot[:, 1] == pytest.approx(off)                   # a footway's: d itself, whichever way it runs
    assert foot[:, 0] == pytest.approx(uv[:, 0])
    # u runs along the street: at most stretched to whole flags between two anchors
    order = np.argsort(along)
    du = np.diff(uv[order, 0]) / np.diff(along[order])
    assert np.all(np.abs(du - 1) <= flags.FLAG_M / 2 / flags.ANCHOR_GAP_M + 1e-9)


def _grid_crossings(p):
    """Every point where polyline p crosses a line of the grid, and its metres along p."""
    out = []
    line = LineString(p)
    lo, hi = p.min(axis=0), p.max(axis=0)
    for k in np.arange(np.ceil(lo[0] / flags.GRID_M), np.floor(hi[0] / flags.GRID_M) + 1):
        g = line.intersection(_line((k * flags.GRID_M, lo[1] - 1), (k * flags.GRID_M, hi[1] + 1)))
        out += [line.project(q) for q in getattr(g, "geoms", [g]) if not q.is_empty]
    for k in np.arange(np.ceil(lo[1] / flags.GRID_M), np.floor(hi[1] / flags.GRID_M) + 1):
        g = line.intersection(_line((lo[0] - 1, k * flags.GRID_M), (hi[0] + 1, k * flags.GRID_M)))
        out += [line.project(q) for q in getattr(g, "geoms", [g]) if not q.is_empty]
    return np.sort(out)


def test_anchors_are_a_chains_grid_crossings_but_those_near_another():
    p = np.array([[1003.0, 2001.0], [1030.0, 2015.0], [1070.0, 2036.0], [1160.0, 2034.0], [1240.0, 2074.6]])
    # (its second segment passes the grid's corner at E 1050 N 2025: two crossings a metre apart)
    every = _grid_crossings(p)
    gap = np.diff(every)
    lone = np.ones(len(every), bool)
    lone[1:] &= gap >= flags.ANCHOR_GAP_M
    lone[:-1] &= gap >= flags.ANCHOR_GAP_M
    assert (~lone).sum() >= 2 and lone.sum() >= 6                # the test holds both kinds
    anchors = flags._anchors(p)
    assert anchors == pytest.approx(every[lone], abs=1e-6)
    whole = flags._anchored(anchors, anchors) / flags.FLAG_M
    assert whole == pytest.approx(np.round(whole), abs=1e-9)     # a whole number of flags at each anchor
    # a segment along a grid line crosses none of that grid's lines (its next one crosses at its start)
    along = np.array([[1050.0, 2003.0], [1050.0, 2070.0], [1080.0, 2100.0]])
    r = 30 * np.sqrt(2)
    with np.errstate(divide="raise", invalid="raise"):          # no 0 / 0 along the line it lies on
        assert flags._anchors(along) == pytest.approx([22, 47, 67, 67 + r / 6, 67 + r * 5 / 6, 67 + r])


def test_two_regions_lay_a_streets_joints_alike_however_far_each_sees_it_and_whichever_way_it_runs():
    """Each region holds a way as far as its reach (and the chain from there): the joints near the seam lie alike."""
    ang = np.radians(np.linspace(0, 60, 31))
    p = np.column_stack([546900 + 300 * np.sin(ang), 120700 + 300 * (1 - np.cos(ang))])  # a long bend, 2 deg a vertex
    a, b = p[:22], p[8:][::-1]                     # west's sees it to its east reach, east's from its west, reversed
    rng = np.random.default_rng(3)
    k = rng.integers(13, 18, 200)                  # between anchors both see
    x = p[k] + rng.uniform(-6, 6, (200, 2))       # beside the street, where both see it
    ua, ub = flags.uv(x, _chain(a))[:, 0], flags.uv(x, _chain(b))[:, 0]
    fa, fb = ua / flags.FLAG_M, -ub / flags.FLAG_M
    frac = (fa - fb) - np.round(fa - fb)
    assert np.abs(frac).max() < 1e-6


# --- the cut where the nearest chain changes ------------------------------------------------------------------------

MAIN = (np.array([[-50.0, 0.0], [50.0, 0.0]]), 3.0, "road")          # a street east-west, 6 m wide
SIDE = (np.array([[0.0, 0.0], [0.0, 50.0]]), 2.5, "road")            # a side street north from its centreline


def _placed(xy, cuts):
    """The vertices with the cut's new ones."""
    a, b = cuts[:, 0].astype(int), cuts[:, 1].astype(int)
    return np.vstack([xy, xy[a] + cuts[:, 2:3] * (xy[b] - xy[a])])


def test_lay_cuts_a_corner_on_the_mitre_from_where_the_kerbs_meet():
    xy, faces = _grid(2.5, 14.5, 3.3, 15.3)  # the paving in the corner, north-east (no vertex on the mitre)
    cuts, out, parent, chain = flags.lay(xy, faces, np.ones(len(faces), bool), [MAIN, SIDE])
    every = _placed(xy, cuts)
    assert len(cuts) > 10
    new = every[len(xy):]
    assert np.abs((new[:, 1] - 3.0) - (new[:, 0] - 2.5)).max() < 1e-9  # on the mitre from the kerbs' corner
    assert (_signed_area(every, out) > 0).all()
    assert _signed_area(every, out).sum() == pytest.approx(_signed_area(xy, faces).sum())
    assert (parent >= 0).all() and len(np.unique(parent)) == len(faces)
    side = (every[out][:, :, 1] - 3.0) - (every[out][:, :, 0] - 2.5)  # > 0: the side street's kerb is nearer
    assert (side[chain == 1] >= -1e-9).all() and (side[chain == 0] <= 1e-9).all()
    assert (chain == 0).any() and (chain == 1).any()


@pytest.mark.parametrize("side", [SIDE[0], SIDE[0][::-1]])
def test_lay_keeps_the_far_pavement_on_the_main_street_where_a_side_street_starts_on_its_centreline(side):
    """However wide the side street, a point past its end (behind its start, or past its last vertex) is not its."""
    kinked = (np.array([[-50.0, 0.0], [0.0, 0.0], [50.0, 4.0]]), 3.0, "road")  # turns left at the side street's node
    xy, faces = _grid(-6.0, 6.0, -12.0, -3.0, 0.5)                  # the far pavement: round the bend's outside
    _, _, _, chain = flags.lay(xy, faces, np.ones(len(faces), bool), [kinked, (side, 4.0, "road")])
    assert (chain == 0).all()


def test_lay_cuts_every_face_on_a_cut_edge_laid_or_not_and_nothing_with_no_guide():
    xy, faces = _grid(2.5, 14.5, 3.3, 15.3)
    centre = xy[faces].mean(axis=1)
    laid = centre[:, 0] < 8.5
    cuts, out, parent, chain = flags.lay(xy, faces, laid, [MAIN, SIDE])
    assert (chain[~laid[parent]] == -1).all() and (chain[laid[parent]] >= 0).all()
    assert np.bincount(parent, minlength=len(faces))[~laid].max() > 1  # a face not laid, cut where a laid one is
    every = _placed(xy, cuts)
    # no vertex lies inside another face's edge (a T-junction: a crack when drawn)
    e = np.unique(np.sort(out[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
    a, b = every[e[:, 0]], every[e[:, 1]]
    for v in every:
        ab, av = b - a, v - a
        t = np.einsum("ij,ij->i", av, ab) / np.einsum("ij,ij->i", ab, ab)
        off = np.abs(ab[:, 0] * av[:, 1] - ab[:, 1] * av[:, 0]) / np.linalg.norm(ab, axis=1)
        assert not ((t > 1e-9) & (t < 1 - 1e-9) & (off < 1e-9)).any()
    assert (~laid[parent]).any() and len(out) > len(faces)
    cuts, out, parent, chain = flags.lay(xy, faces, laid, [])
    assert len(cuts) == 0 and (out == faces).all() and (chain == -1).all() and (parent == np.arange(len(faces))).all()


def test_nearest_finds_a_chain_farther_off_than_the_nearest_that_scores_less():
    """10 m past a footway's end (its score 10 + 10 behind it - 1) a street's kerb 14 m off scores less (15 - 1)."""
    end = (np.array([[0.0, 0.0], [10.0, 0.0]]), 1.0, "foot")
    street = (np.array([[35.0, -50.0], [35.0, 50.0]]), 1.0, "road")
    chain, score = flags._Chains([end, street]).nearest(np.array([[20.0, 0.0]]))
    assert chain.tolist() == [1] and score == pytest.approx([14.0])


def test_lay_cuts_a_face_between_three_streets_in_four():
    """Each vertex of one face nearest another street (three meeting at 120 deg): its three edges cut, it becomes a
    face at each corner, laid along that corner's street, and one between them, all counter-clockwise."""
    u = [np.array([np.cos(np.radians(a)), np.sin(np.radians(a))]) for a in (90, 210, 330)]
    arms = [(np.array([6 * v, 40 * v]), 1.0, "road") for v in u]
    xy, faces = np.array([5 * v for v in u]), np.array([[0, 1, 2]])
    cuts, out, parent, chain = flags.lay(xy, faces, np.ones(1, bool), arms)
    every = _placed(xy, cuts)
    assert len(cuts) == 3 and len(out) == 4 and (parent == 0).all()
    assert (_signed_area(every, out) > 0).all()
    assert _signed_area(every, out).sum() == pytest.approx(_signed_area(xy, faces).sum())
    for k in range(3):
        assert chain[(out == k).any(axis=1)].tolist() == [k]


@pytest.mark.parametrize("off, from_normal, sliver", [(0.0019, 25, "short"), (0.0005, 80, "thin")])
def test_lay_leaves_a_face_whole_where_its_cut_would_make_a_sliver(off, from_normal, sliver):
    """A vertex `off` beside the corner's mitre, its two edges crossing the mitre `from_normal` deg from its normal:
    cut, the triangle at the vertex would have an edge under 2 mm (short) or be under 1 mm thin (as streets'
    sliver_free drops). With those limits the face stays whole; with lay's own, it is cut and the sliver is there."""
    d, m = np.array([1.0, 1.0]) / np.sqrt(2), np.array([1.0, -1.0]) / np.sqrt(2)
    v = np.array([8.5, 9.0]) + off * m                  # (8.5, 9) is on the mitre y - 3 = x - 2.5
    a = np.radians(from_normal)
    xy = np.array([v, v + 5 * (-np.cos(a) * m + np.sin(a) * d), v + 5 * (-np.cos(a) * m - np.sin(a) * d)])
    faces = np.array([[0, 1, 2]]) if _signed_area(xy, np.array([[0, 1, 2]]))[0] > 0 else np.array([[0, 2, 1]])
    cuts, out, _, _ = flags.lay(xy, faces, np.ones(1, bool), [MAIN, SIDE])
    tri = _placed(xy, cuts)[out[(out == 0).any(axis=1)]][0]   # the triangle cut off at the vertex
    edge = np.linalg.norm(np.roll(tri, -1, axis=0) - tri, axis=1)
    width = 2 * abs(_signed_area(tri, np.array([[0, 1, 2]]))[0]) / edge.max()
    assert len(cuts) == 2 and (edge.min() < 2e-3 if sliver == "short" else width < 1e-3)
    assert edge.min() >= 2e-3 if sliver == "thin" else width >= 1e-3   # the other limit alone would not catch it
    cuts, out, _, chain = flags.lay(xy, faces, np.ones(1, bool), [MAIN, SIDE], min_edge=2e-3, min_width=1e-3)
    assert len(cuts) == 0 and (out == faces).all() and len(chain) == 1


def test_lay_cuts_no_edge_shorter_than_a_millimetre_where_vertices_lie_on_the_mitre():
    xy, faces = _grid(2.5, 14.5, 3.0, 15.0)
    xy[:, 0] = 17.0 - xy[:, 0]          # the same vertices, the diagonals across the mitre (y - 3 = x - 2.5), not on it
    faces = faces[:, ::-1]
    on = np.abs((xy[:, 1] - 3.0) - (xy[:, 0] - 2.5)) < 1e-12
    assert on.sum() >= 10
    cuts, out, parent, chain = flags.lay(xy, faces, np.ones(len(faces), bool), [MAIN, SIDE])
    every = _placed(xy, cuts)
    assert len(cuts) > 10
    t = every[out]
    assert np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2).min() >= flags.MIN_SEGMENT_M
    assert (_signed_area(every, out) > 0).all()
