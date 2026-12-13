"""The flags laid along the street (#127 step 3): the UVs of what streets.paved_meshes draws in a material of LAID.

Flags are laid in courses along the kerb, the first course whole against it. Each face of a top in a LAID material is
laid along the guide it lies nearest, its triangles cut where that changes (`lay`), so two streets' flags meet in a
straight mitre, as cut flags do at a corner. A guide (`chains`) is a street's way, from streets.Streets.guides:
- a carriageway's (`road`), which the paving lies beside;
- a footway's (`foot`), which it lies on.
Its lines of one width run on into each other where they meet end to end (through a junction, the two that carry
straight on), and are split where they turn by more than SPLIT_DEG (a corner's mitre again).

On its guide (`uv`), u runs along it and v across it:
- u: normals interpolated between the guide's vertices, so u stays continuous round a bend;
- v: beside a carriageway, out from its kerb (|d| less half its width, d the distance from its centreline), so the
  first course is whole at the kerb; on a footway, d, so its courses lie alike either side of its middle.
Where a guide crosses a line of the GRID_M grid, u is a whole number of flags, the flags between two such crossings
stretched to fit (so the joints lie alike whichever way a guide runs). Every region's edge lies on that grid (D32.2),
and D22 warps a way alike near a seam, so two regions lay a seam's flags alike wherever they hold the same guide
near it.
"""
from __future__ import annotations

import numpy as np
import shapely

from . import textures

LAID = frozenset({"paving"})        # materials laid along a guide: concrete flags
FLAG_M = textures.PAVING_TILE_M / 6  # a flag's side: the photograph holds 6 x 6 (photos.KINDS["paving"])
GRID_M = 25.0                       # u is a whole number of flags where a guide crosses a line of this grid...
ANCHOR_GAP_M = 5.0                  # ...but at a crossing this close to another (near the grid's corners): the
                                    # flags between two crossings are then stretched by at most FLAG_M / 2 / this
SPLIT_DEG = 45.0                    # a guide that turns more than this at a vertex is two: their flags meet in a mitre
MIN_SEGMENT_M = 1e-3                # a guide's vertices closer than this are one; no cut leaves an edge shorter


def chains(guides) -> list[tuple[np.ndarray, float, str]]:
    """[(vertices (k, 2) BNG, half width, kind)]: the guides' lines of one (half width, kind), run on into each other
    where they meet end to end (`_joined`: a street's ways, and through a junction the two that carry straight on),
    then split where they turn by more than SPLIT_DEG, a closed one also at its start and half way round. Which way
    a chain runs is immaterial: its flags' joints lie alike either way (`uv`). guides: [(line (BNG, any of its
    parts), half width, kind)], streets.Streets.guides."""
    groups: dict[tuple, list] = {}
    for line, half, kind in guides:
        if line is None or line.is_empty:
            continue
        parts = [_clean(np.asarray(p.coords)[:, :2]) for p in shapely.get_parts(line)
                 if p.geom_type == "LineString" and p.length > 0]
        groups.setdefault((float(half), kind), []).extend(p for p in parts if len(p) >= 2)
    out = []
    for (half, kind), lines in groups.items():
        for p in _joined(lines):
            out += [(c, half, kind) for c in _split(p)]
    return out


def _clean(p: np.ndarray) -> np.ndarray:
    """p less any vertex within MIN_SEGMENT_M of the one before."""
    keep = np.ones(len(p), bool)
    keep[1:] = np.linalg.norm(np.diff(p, axis=0), axis=1) >= MIN_SEGMENT_M
    return p[keep]


def _joined(lines: list[np.ndarray]) -> list[np.ndarray]:
    """The polylines run on into each other: at each point where line ends meet (to MIN_SEGMENT_M), the two that
    turn least are joined, if under SPLIT_DEG, then the next two, and so on (a T-junction's through street, both
    of a crossroads' streets; a side street stays apart). Deterministic in the lines' order."""
    key = lambda q: (round(float(q[0]) / MIN_SEGMENT_M), round(float(q[1]) / MIN_SEGMENT_M))  # noqa: E731
    at: dict[tuple, list] = {}
    for i, p in enumerate(lines):
        at.setdefault(key(p[0]), []).append((i, 0))
        at.setdefault(key(p[-1]), []).append((i, 1))
    mate: dict[tuple, tuple] = {}
    cos_max = np.cos(np.radians(SPLIT_DEG))
    for ends in at.values():
        if len(ends) < 2:
            continue
        away = {}
        for i, end in ends:
            p = lines[i]
            d = p[1] - p[0] if end == 0 else p[-2] - p[-1]
            away[(i, end)] = d / np.linalg.norm(d)
        pairs = sorted(((float(-away[a] @ away[b]), a, b) for x, a in enumerate(ends) for b in ends[x + 1:]
                        if a[0] != b[0] or len(lines[a[0]]) > 2), key=lambda c: (-c[0], c[1], c[2]))
        for cos, a, b in pairs:  # cos of the turn from a's line into b's: 1 runs straight on
            if cos > cos_max and a not in mate and b not in mate:
                mate[a], mate[b] = b, a
    out, done = [], set()

    def walk(i, end):
        """From line i entered at `end`, through each mate: the polyline."""
        pts = []
        while i not in done:
            done.add(i)
            p = lines[i] if end == 0 else lines[i][::-1]
            pts.append(p if not pts else p[1:])
            nxt = mate.get((i, 1 - end))
            if nxt is None:
                break
            i, end = nxt
        return np.vstack(pts)

    for i in range(len(lines)):  # from every free end first, then what is left: rings
        for end in (0, 1):
            if i not in done and (i, end) not in mate:
                out.append(walk(i, end))
    for i in range(len(lines)):
        if i not in done:
            out.append(walk(i, 0))
    return out


def _split(p: np.ndarray) -> list[np.ndarray]:
    """p's vertices less any within MIN_SEGMENT_M of the one before, in pieces split at every vertex where p turns by
    more than SPLIT_DEG; a closed p also at its start and half way round (u cannot run round a ring)."""
    p = _clean(p)
    if len(p) < 2:
        return []
    closed = len(p) > 3 and np.linalg.norm(p[0] - p[-1]) < MIN_SEGMENT_M
    t = np.diff(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    cos = np.einsum("ij,ij->i", t[:-1], t[1:])
    cuts = list(np.flatnonzero(cos < np.cos(np.radians(SPLIT_DEG))) + 1)
    if closed:
        cuts.append((len(p) - 1) // 2)
    cuts = sorted(set(cuts) - {0, len(p) - 1})
    return [p[a:b + 1] for a, b in zip([0, *cuts], [*cuts, len(p) - 1])]


def lay(xy: np.ndarray, faces: np.ndarray, laid: np.ndarray, chains_: list, min_edge: float = MIN_SEGMENT_M,
        min_width: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A top's triangles cut where the chain its laid faces lie nearest changes, and each laid face's chain.
    Nearest by `_score`: a point's distance from a chain's kerb (its centreline's less its half width: so a corner's
    cut runs from where two kerbs meet, as a mitre does), plus how far it lies past a chain's end it is nearest (so a
    side street that starts on the main street's centreline does not take the far pavement's flags).
    xy: (n, 2) BNG, the top's vertices; faces: (m, 3), counter-clockwise; laid: (m,) bool, the faces to lay.
    Returns (cuts, faces, parent, chain):
    - cuts (k, 3): each new vertex as (a, b, t), at a + t (b - a) on the edge a-b: where the scores of the two chains
      its ends lie nearest are equal (linear between them: exact where each chain's nearest part is straight);
    - faces (m', 3): into the n vertices, then the k new;
    - parent (m',): the face each came from (one cut edge splits it in 2, two in 3, three in 4);
    - chain (m',): the chain each laid face lies nearest (at its centroid), into chains_; -1 if not laid.
    An edge is cut only where both its parts are at least min_edge long; every face on it is cut (laid or not), so no
    vertex lies on another face's edge. No triangle the cuts make has an edge under min_edge or is thinner than
    min_width (twice its area over its longest edge), in plan: streets.paved_meshes passes its sliver_free limits,
    which a triangle in plan meets only if it meets them drawn, so the drawn top loses no triangle to them. Where a
    cut would make one, its face's edges stay whole (and so its neighbours' across them), and the face is laid along
    the chain at its centroid. No chains: nothing is cut, and no face is laid."""
    xy, faces = np.asarray(xy, float), np.asarray(faces, np.int64).reshape(-1, 3)
    laid = np.asarray(laid, bool)
    m = len(faces)
    if not chains_ or not laid.any():
        return np.empty((0, 3)), faces, np.arange(m), np.full(m, -1)
    ch = _Chains(chains_)
    used = np.unique(faces[laid])
    label = np.full(len(xy), -1)
    best = np.full(len(xy), np.nan)
    label[used], best[used] = ch.nearest(xy[used])
    # the laid faces' edges whose ends lie nearest different chains
    e = np.sort(faces[laid][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    e = np.unique(e, axis=0)
    e = e[label[e[:, 0]] != label[e[:, 1]]]
    a, b = e[:, 0], e[:, 1]
    ga = best[a] - ch.score(xy[a], label[b])  # < 0: a nearer its own chain
    gb = ch.score(xy[b], label[a]) - best[b]  # > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        t = ga / (ga - gb)
    length = np.linalg.norm(xy[b] - xy[a], axis=1)
    cut = np.isfinite(t) & (t * length >= min_edge) & ((1 - t) * length >= min_edge)
    a, b, t = a[cut], b[cut], t[cut]
    n = len(xy)
    key = a * n + b
    order = np.argsort(key)
    key, a, b, t = key[order], a[order], b[order], t[order]
    at = xy[a] + t[:, None] * (xy[b] - xy[a])
    # each face's three edges (v0-v1, v1-v2, v2-v0), as keys
    fk = np.sort(faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 3, 2), axis=2)
    fk = fk[..., 0] * n + fk[..., 1]
    on = np.ones(len(key), bool)
    while True:  # drop the cuts on any face they would leave a sliver in, until none would
        idx = np.flatnonzero(on)
        out, parent, mid = _cut(faces, fk, key[idx], n)
        every = np.vstack([xy, at[idx]])
        tri = every[out]
        edge = np.linalg.norm(np.roll(tri, -1, axis=1) - tri, axis=2)
        p, q = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        twice = np.abs(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0])
        thin = ((edge.min(axis=1) < min_edge) | (twice < min_width * edge.max(axis=1))) & (mid[parent] >= 0).any(axis=1)
        if not thin.any():
            break
        bad = mid[parent[thin]]
        on[idx[np.unique(bad[bad >= 0]) - n]] = False
    a, b, t = a[idx], b[idx], t[idx]
    chain = np.full(len(out), -1)
    mine = laid[parent]
    if mine.any():
        chain[mine] = ch.nearest(every[out[mine]].mean(axis=1))[0]
    return np.column_stack([a, b, t]), out, parent, chain


def _cut(faces: np.ndarray, fk: np.ndarray, key: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(faces, parent, mid): faces split at the new vertices on their edges (keys fk (m, 3), the edges cut `key`,
    sorted; the new vertex on key[i] is n + i), each new face's parent, and each old face's new vertex on each edge
    (or -1). One cut edge splits a face in 2, two in 3, three in 4; all counter-clockwise as the face."""
    mid = np.full(fk.shape, -1)
    if len(key):
        pos = np.minimum(np.searchsorted(key, fk), len(key) - 1)
        mid = np.where(key[pos] == fk, n + pos, -1)
    whole = (mid < 0).all(axis=1)
    out, parent = [faces[whole]], [np.flatnonzero(whole)]
    for f in np.flatnonzero(~whole):
        v, c = list(faces[f]), list(mid[f])
        cuts = sum(x >= 0 for x in c)
        for _ in range(3):  # turn the face: one cut, on edge 0; two, on edges 0 and 1
            if (cuts == 1 and c[0] >= 0) or (cuts == 2 and c[2] < 0) or cuts == 3:
                break
            v, c = v[1:] + v[:1], c[1:] + c[:1]
        if cuts == 1:
            new = [[v[0], c[0], v[2]], [c[0], v[1], v[2]]]
        elif cuts == 2:
            new = [[c[0], v[1], c[1]], [v[0], c[0], c[1]], [v[0], c[1], v[2]]]
        else:
            new = [[v[0], c[0], c[2]], [v[1], c[1], c[0]], [v[2], c[2], c[1]], [c[0], c[1], c[2]]]
        out.append(np.asarray(new, np.int64))
        parent.append(np.full(len(new), f))
    return np.vstack(out), np.concatenate(parent), mid


class _Chains:
    """The chains as lines, for `lay`'s scores."""

    def __init__(self, chains_: list):
        self.lines = np.array([shapely.LineString(c) for c, _, _ in chains_], dtype=object)
        self.tree = shapely.STRtree(self.lines)
        self.half = np.array([h for _, h, _ in chains_], float)
        self.length = shapely.length(self.lines)
        self.p0 = np.array([c[0] for c, _, _ in chains_])
        self.p1 = np.array([c[-1] for c, _, _ in chains_])
        t0 = np.array([c[1] - c[0] for c, _, _ in chains_])
        t1 = np.array([c[-1] - c[-2] for c, _, _ in chains_])
        self.t0 = t0 / np.linalg.norm(t0, axis=1)[:, None]
        self.t1 = t1 / np.linalg.norm(t1, axis=1)[:, None]

    def score(self, xy: np.ndarray, which: np.ndarray) -> np.ndarray:
        """Each point's score against chain which[i]: its distance from the chain less the chain's half width, plus
        how far it lies past the chain's end along the end's own direction, where that end is its nearest point."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        which = np.asarray(which, np.int64)
        pts = shapely.points(xy)
        lines = self.lines[which]
        s = shapely.line_locate_point(lines, pts)
        behind = np.where(s <= 1e-9, np.maximum(np.einsum("ij,ij->i", self.p0[which] - xy, self.t0[which]), 0), 0.0)
        past = np.where(s >= self.length[which] - 1e-9,
                        np.maximum(np.einsum("ij,ij->i", xy - self.p1[which], self.t1[which]), 0), 0.0)
        return shapely.distance(pts, lines) - self.half[which] + behind + past

    def nearest(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(chain, score) of the chain each point scores least against (ties: the first chain). Only a chain within
        twice the nearest's distance and both half widths can: the nearest scores at most twice its distance."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        pts = shapely.points(xy)
        (_, _), dist = self.tree.query_nearest(pts, return_distance=True, all_matches=False)
        src, cand = self.tree.query(pts, predicate="dwithin", distance=2 * dist + 2 * self.half.max() + 0.01)
        sc = self.score(xy[src], cand)
        order = np.lexsort((cand, sc, src))  # per point: least score, then the first chain
        src, cand, sc = src[order], cand[order], sc[order]
        first = np.unique(src, return_index=True)[1]
        out = np.full(len(xy), -1)
        best = np.full(len(xy), np.inf)
        out[src[first]], best[src[first]] = cand[first], sc[first]
        return out, best


def uv(xy: np.ndarray, chain: tuple) -> np.ndarray:
    """(n, 2) uv in metres of points xy (n, 2) BNG laid along `chain` ((vertices, half width, kind), `chains`): u
    along it (a whole number of flags at each of its anchors), v out from its kerb."""
    p, half, kind = chain
    s, d = _frame(np.asarray(xy, float), p)
    u = _anchored(s, _anchors(p))
    v = np.abs(d) - half if kind == "road" else d
    return np.column_stack([u, v])


def _frame(x: np.ndarray, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(s, d): each point's metres along the polyline p from its start and its distance from it (left positive). Each
    segment a -> b owns the quad its vertices' normals sweep (a vertex's the mitre of its two segments', so the line
    d out runs parallel to each segment, d from it): x = a + t (b - a) + d ((1 - t) N_a + t N_b), s = s_a + t |b - a|;
    the first and last segments run on past p's ends. A point in several takes the one it lies nearest (|d| least: a
    chain that curls back). A point in none takes its nearest point on p: a guard, never met in 3.6 M random points
    round 1,000 chains turning under SPLIT_DEG at each vertex (past where one segment's normals cross, another's
    quad or a run-on end holds the point)."""
    e = np.diff(p, axis=0)
    length = np.linalg.norm(e, axis=1)
    t = e / length[:, None]
    n = np.column_stack([-t[:, 1], t[:, 0]])
    normal = np.empty_like(p)
    normal[0], normal[-1] = n[0], n[-1]
    if len(p) > 2:
        b = n[:-1] + n[1:]
        normal[1:-1] = b / np.einsum("ij,ij->i", b, n[1:])[:, None]
    s0 = np.concatenate([[0.0], np.cumsum(length)])
    m = len(e)
    first, last = np.arange(m) == 0, np.arange(m) == m - 1
    grow = np.einsum("ij,ij->i", normal[1:] - normal[:-1], t)  # how fast a segment's quad widens with d
    s_out, d_out = np.empty(len(x)), np.empty(len(x))
    block = max(1, 2_000_000 // max(m, 1))
    for k in range(0, len(x), block):
        q = x[k:k + block, None, :] - p[None, :-1, :]           # (points, segments, 2)
        d = np.einsum("ijk,jk->ij", q, n)
        along = np.einsum("ijk,jk->ij", q, t)
        den = length[None, :] + d * grow[None, :]
        w = q - d[..., None] * normal[None, :-1, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            tt = np.einsum("ijk,jk->ij", w, t) / den
        # past p's ends its end segments run on straight (their outer normal is their own: the same line at t 0, 1)
        past = (first[None, :] & (along < 0)) | (last[None, :] & (along > length[None, :]))
        tt = np.where(past, along / length[None, :], tt)
        ok = past | ((den > 1e-9) & (tt >= -1e-9) & (tt <= 1 + 1e-9))
        score = np.where(ok, np.abs(d), np.inf)
        j = np.argmin(score, axis=1)
        r = np.arange(len(j))
        found = np.isfinite(score[r, j])
        s_k = s0[j] + tt[r, j] * length[j]
        d_k = d[r, j]
        if not found.all():  # nearest point on p
            tau = np.clip(np.einsum("ijk,jk->ij", q, t) / length[None, :], 0.0, 1.0)
            gap = np.linalg.norm(q - tau[..., None] * e[None, :, :], axis=2)
            jn = np.argmin(gap, axis=1)
            miss = ~found
            s_k[miss] = s0[jn[miss]] + tau[r[miss], jn[miss]] * length[jn[miss]]
            d_k[miss] = np.sign(d[r[miss], jn[miss]]) * gap[r[miss], jn[miss]]
        s_out[k:k + block], d_out[k:k + block] = s_k, d_k
    return s_out, d_out


def _anchors(p: np.ndarray) -> np.ndarray:
    """The metres along the polyline p at which it crosses a line of the GRID_M grid, less every crossing within
    ANCHOR_GAP_M of another; ascending."""
    e = np.diff(p, axis=0)
    s0 = np.concatenate([[0.0], np.cumsum(np.linalg.norm(e, axis=1))])
    found = []
    for axis in (0, 1):
        a, b = p[:-1, axis], p[1:, axis]
        k0, k1 = np.ceil(np.minimum(a, b) / GRID_M), np.floor(np.maximum(a, b) / GRID_M)
        for j in np.flatnonzero((k1 >= k0) & (a != b)):
            g = np.arange(k0[j], k1[j] + 1) * GRID_M
            found.append(s0[j] + (g - a[j]) / (b[j] - a[j]) * (s0[j + 1] - s0[j]))
    if not found:
        return np.empty(0)
    s = np.sort(np.concatenate(found))
    s = s[np.r_[True, np.diff(s) > 1e-9]]  # a vertex on a line: both its segments cross there
    gap = np.diff(s)
    keep = np.ones(len(s), bool)
    keep[1:] &= gap >= ANCHOR_GAP_M
    keep[:-1] &= gap >= ANCHOR_GAP_M
    return s[keep]


def _anchored(s: np.ndarray, anchors: np.ndarray, module: float = FLAG_M) -> np.ndarray:
    """s mapped so that each anchor falls on a whole number of modules (flags) from the first: between two anchors
    stretched to the whole number nearest (at least one), past the first and last as it is. markings.py lays its
    dashes with it too."""
    if not len(anchors):
        return s
    flags = np.maximum(np.round(np.diff(anchors) / module), 1.0)
    at = np.concatenate([[0.0], np.cumsum(flags * module)])
    u = np.interp(s, anchors, at)
    return np.where(s < anchors[0], s - anchors[0], np.where(s > anchors[-1], at[-1] + s - anchors[-1], u))
