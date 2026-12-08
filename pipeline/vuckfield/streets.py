"""Streets as merged surfaces: carriageways, pavements with a kerb, and paths (#0007, D23).

Every road way is buffered to its width and the strips are unioned, so a junction is one surface instead of
overlapping strips, and its corners are rounded to a kerb radius (FILLET_M). Roads with pavements (by class
unless OSM `sidewalk` tags say otherwise, and not on a side where a separately mapped sidewalk runs) get a
PAVEMENT_M band each side; footways and paths join the same paved surface, which sits KERB_M above the
carriageway. Buildings are cut out of the paved surface.

Each surface is cut exactly on the region edge (D22) and on the terrain mesh's own triangles, so it lies on the
ground everywhere at a small lift; a skirt from its edge down into the ground closes the gap, and between
pavement and carriageway that skirt is the kerb. Bridge decks are not on the ground: their spans are left out
of the merged surfaces and drawn as ribbons over the deck (bridges.py, meshes.road_meshes).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import mapbox_earcut
import numpy as np
import shapely
import trimesh
from shapely.geometry import Point, box
from shapely.ops import substring

from . import bridges, meshes
from .osm import Way
from .region import Region

PAVEMENT_M = 2.0
FILLET_M = 4.0            # kerb radius at junction corners
REACH_M = 30.0            # ways this far past the region edge still shape what is drawn inside it
SKIRT_BELOW_M = 0.05      # skirts reach this far into the ground, so no sliver of sky shows under an edge
TILE_CELLS = 16
MIN_EDGE_M, MIN_WIDTH_M = 2e-3, 1e-3  # slivers from cutting on the terrain grid (well above float32 noise)
KERB_REACH_M = PAVEMENT_M + 1.0   # paving this close to a carriageway is a pavement beside it (#40)
PAVEMENT_CROSSFALL = 0.04         # a pavement rises at most this much per metre from its kerb (1:25)...
PAVEMENT_RISE_M = 0.03            # ...plus this; where the drawn ground climbs faster (a bank), it covers it
LIFT_CARRIAGEWAY_M = meshes.LIFT_ROAD_M
LIFT_PAVED_M = meshes.LIFT_FOOTWAY_M
KERB_M = LIFT_PAVED_M - LIFT_CARRIAGEWAY_M
PAVEMENT_CLASSES = {"primary", "secondary", "tertiary", "unclassified", "residential",
                    "primary_link", "secondary_link", "tertiary_link"}
FRONTAGE_GAP_M = 4.0           # a building this close to a main road's pavement fronts onto it
SHOP_GAP_M = 6.0               # the pavement runs up to a frontage (shop, or such a building) this close
PRIVATE_CLASSES = {"service", "track"}  # driveways, yards, parking aisles: not what a front door faces
MAIN_CLASSES = {"primary", "secondary", "tertiary", "primary_link", "secondary_link", "tertiary_link"}
KERB_OVERLAP_M = 0.3            # a pavement band starts this far inside the carriageway, which then cuts it
SEPARATE_SIDEWALK_SHARE = 0.5  # a side whose band is this much covered by a mapped sidewalk gets no band


def sidewalks(way: Way) -> tuple[bool, bool]:
    """(left, right): does this road get a pavement band on that side? OSM tags win; else by class.
    'separate' means the sidewalk is its own footway way, already drawn."""
    t = way.tags
    default = t.get("highway") in PAVEMENT_CLASSES
    both = t.get("sidewalk:both")
    side = {"left": t.get("sidewalk:left", both), "right": t.get("sidewalk:right", both)}
    s = t.get("sidewalk")
    if s in ("both", "yes"):
        side = {"left": side["left"] or "yes", "right": side["right"] or "yes"}
    elif s in ("left", "right"):
        other = "right" if s == "left" else "left"
        side = {s: side[s] or "yes", other: side[other] or "no"}
    elif s in ("no", "none", "separate"):
        side = {"left": side["left"] or s, "right": side["right"] or s}
    return tuple((v == "yes") if v is not None else default for v in (side["left"], side["right"]))


def deck_footprint(deck: bridges.Deck):
    """Where the deck carries the road: not on the ground, so not part of the merged surfaces."""
    return substring(deck.line, deck.c0, deck.c1).buffer(deck.half_width, cap_style="flat")


@dataclass
class Streets:
    carriageway: object                      # tarmac, everything but the landmark roads
    landmarks: dict = field(default_factory=dict)  # landmark id -> its carriageway
    paved: object = None                      # pavements and paths, KERB_M higher
    decks: list = field(default_factory=list)
    roads_near: object = None                 # carriageways (landmarks included) and paved surfaces as far as
    paved_near: object = None                 # REACH_M past the edge: what a building near a seam faces
    public_near: object = None                # the carriageways of public roads only (not service ways, tracks)


def _junctions(ways: list[Way]) -> list[tuple[float, float]]:
    """Nodes where three or more carriageway segments meet."""
    degree: dict[tuple, int] = {}
    for w in ways:
        for p in (w.coords[0], w.coords[-1]):
            degree[bridges._key(p)] = degree.get(bridges._key(p), 0) + 1
        for p in w.coords[1:-1]:
            degree[bridges._key(p)] = degree.get(bridges._key(p), 0) + 2
    return [p for p, d in degree.items() if d >= 3]


def _fillet(carriageway, junctions, radius: float, reach_box, avoid):
    """Round each junction's inside corners to `radius` (a closing, done only near junctions so that two
    parallel roads elsewhere never merge). Nothing is added inside `avoid` (bridge spans)."""
    adds = []
    for p in junctions:
        if not reach_box.contains(Point(p)):
            continue
        disk = Point(p).buffer(4 * radius, quad_segs=8)
        local = carriageway.intersection(disk)
        if local.is_empty:
            continue
        closed = local.buffer(radius, quad_segs=4).buffer(-radius, quad_segs=4).intersection(disk)
        extra = closed.difference(local)
        if not avoid.is_empty:
            extra = extra.difference(avoid)
        if not extra.is_empty:
            adds.append(extra)
    return shapely.union_all([carriageway, *adds]) if adds else carriageway


def plan(roads: list[Way], buildings: list[Way], decks: list, region: Region,
         landmark_ways: dict[str, set[int]] | None = None, width_of=meshes.road_width,
         frontages: list[Way] = ()) -> Streets:
    """roads: drawn road ways (warped, D22); buildings: every building way near the region (owned or not, so
    neighbours cut pavements alike); landmark_ways: landmark id -> way ids drawn in its own colour; frontages:
    shops, which the pavement runs up to across a gap under SHOP_GAP_M; so does any building within
    FRONTAGE_GAP_M of the pavement of a main road (MAIN_CLASSES), as along the High Street."""
    bbox = box(region.min_e, region.min_n, region.max_e, region.max_n)
    reach = bbox.buffer(REACH_M, join_style="mitre")
    footprints = {d.bridge_id: deck_footprint(d) for d in decks}
    on_decks = shapely.union_all(list(footprints.values())) if footprints else shapely.GeometryCollection()

    def off_decks(way, g):
        for d in bridges.decks_for(way, decks):
            g = g.difference(footprints[d.bridge_id])
        return g

    def strip(way, line, distance):
        return off_decks(way, line.buffer(distance, quad_segs=4))

    def band(way, line, side, half):
        """The pavement on one side (+1 left, -1 right), from a little inside the kerb to PAVEMENT_M out; cutting
        the carriageway away later leaves the kerb exactly on the carriageway's edge. (An offset curve, because
        GEOS fills a closed ring's one-sided buffer on the inside, which loses a roundabout's outer side.)"""
        d, r = side * (half + (PAVEMENT_M - KERB_OVERLAP_M) / 2), (PAVEMENT_M + KERB_OVERLAP_M) / 2
        parts = [p.offset_curve(d, quad_segs=4).buffer(r, cap_style="flat", quad_segs=4)
                 for p in getattr(line, "geoms", [line]) if p.length > 0]
        return off_decks(way, shapely.union_all(parts)) if parts else shapely.GeometryCollection()

    carriage, foot, bands, sidewalk_lines, bodies, main_bands, public = [], [], [], [], {}, [], []
    near_roads = []
    for w in roads:
        width = width_of(w)
        if width is None or len(w.coords) < 2:
            continue
        line = w.line().intersection(reach)
        if line.is_empty:
            continue
        body = strip(w, line, width / 2)
        if w.tags.get("highway") in meshes.FOOTWAY_CLASSES:
            foot.append(body)
            if w.tags.get("footway") == "sidewalk":
                sidewalk_lines.append(line)
            continue
        bodies[w.id] = body
        carriage.append(body)
        if w.tags.get("highway") not in PRIVATE_CLASSES:
            public.append(body)
        near_roads.append((w, line, width))
    mapped = (shapely.union_all([l.buffer(1.5) for l in sidewalk_lines]) if sidewalk_lines
              else shapely.GeometryCollection())
    for w, line, width in near_roads:
        mine = []
        for side, want in zip((1.0, -1.0), sidewalks(w)):
            if not want:
                continue
            b = band(w, line, side, width / 2)
            if b.is_empty:
                continue
            own = b.difference(bodies[w.id])  # the pavement part, outside the carriageway
            if not mapped.is_empty and own.intersection(mapped).area >= SEPARATE_SIDEWALK_SHARE * own.area:
                continue
            mine.append(b)
        if w.tags.get("junction") in ("roundabout", "circular") and len(mine) == 2:
            mine.remove(min(mine, key=lambda b: b.area))  # no pavement round the island: the inner band is smaller
        bands += mine
        if w.tags.get("highway") in MAIN_CLASSES:
            main_bands += mine

    carriageway = shapely.union_all(carriage) if carriage else shapely.GeometryCollection()
    junction_ways = [w for w, _, _ in near_roads]
    carriageway = _fillet(carriageway, _junctions(junction_ways), FILLET_M, reach, on_decks)
    built = shapely.union_all([b.polygon() for b in buildings if b.closed and b.polygon().is_valid
                               and b.polygon().intersects(reach)]) if buildings else shapely.GeometryCollection()
    paved = shapely.union_all(bands + foot) if (bands or foot) else shapely.GeometryCollection()
    fronts = [w.polygon() for w in frontages if w.closed and w.polygon().is_valid and w.polygon().intersects(reach)]
    if main_bands and buildings:
        main = shapely.union_all(main_bands)
        polys = np.array([b.polygon() for b in buildings if b.closed and b.polygon().is_valid], dtype=object)
        fronts += list(polys[shapely.dwithin(polys, main, FRONTAGE_GAP_M)])
    if fronts and not paved.is_empty:
        # Shops, and buildings close to a main road, front onto the pavement: pave a gap under SHOP_GAP_M between
        # the two (a closing of pavement + frontages), not a grass strip a town centre does not have. Kept near
        # both, so a yard between two buildings behind the street stays as it is.
        shops = shapely.union_all(fronts)
        local = shapely.union_all([paved.intersection(shops.buffer(1.5 * SHOP_GAP_M)), shops])
        r = SHOP_GAP_M / 2
        closed = local.buffer(r, join_style="mitre").buffer(-r, join_style="mitre")
        fill = closed.difference(local).intersection(shops.buffer(SHOP_GAP_M)).intersection(paved.buffer(SHOP_GAP_M))
        paved = shapely.union_all([paved, fill])
    paved = paved.difference(carriageway).difference(built)  # a path under a bridge stays, on the ground

    out = Streets(carriageway=None, decks=list(decks), roads_near=carriageway, paved_near=paved,
                  public_near=shapely.union_all(public) if public else shapely.GeometryCollection())
    for lid, ids in (landmark_ways or {}).items():
        mine = [bodies[i] for i in ids if i in bodies]
        if not mine:
            continue
        lg = carriageway.intersection(shapely.union_all(mine))
        carriageway = carriageway.difference(lg)
        out.landmarks[lid] = lg.intersection(bbox)
    out.carriageway = carriageway.intersection(bbox)
    out.paved = paved.intersection(bbox)
    return out


# --- meshing on the terrain's own triangles -------------------------------------------------------

def _polygons(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for part in getattr(g, "geoms", []) for p in _polygons(part)]


def _earcut(poly) -> tuple[np.ndarray, np.ndarray]:
    rings = [np.asarray(poly.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in poly.interiors]
    rings = [r for r in rings if len(r) >= 3]
    verts = np.vstack(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    faces = mapbox_earcut.triangulate_float64(verts, ends).reshape(-1, 3)
    return verts, faces


def _cell_triangles(region: Region, j0: int, j1: int, i0: int, i1: int):
    """The terrain mesh's triangles for cells [j0, j1) east x [i0, i1) north: (k, 3, 2) BNG, split on the
    SW-NE diagonal exactly as meshes.terrain_mesh / TerrainSurface.sample."""
    s = region.mesh_spacing_m
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
    e0, n0 = region.min_e + jj.ravel() * s, region.min_n + ii.ravel() * s
    a = np.column_stack([e0, n0])
    b, c, d = a + [s, 0], a + [0, s], a + [s, s]
    return np.concatenate([np.stack([a, b, d], axis=1), np.stack([a, d, c], axis=1)])


def conform(geom, region: Region) -> tuple[np.ndarray, np.ndarray]:
    """Triangulate a (Multi)Polygon so that every triangle lies inside one terrain triangle.
    Returns (verts (k, 2) BNG, faces (m, 3)), faces counter-clockwise seen from above."""
    s = region.mesh_spacing_m
    cols, rows = int(round((region.max_e - region.min_e) / s)), int(round((region.max_n - region.min_n) / s))
    vs, fs, count = [], [], 0
    for poly in _polygons(geom):
        minx, miny, maxx, maxy = poly.bounds
        ja, jb = max(int(np.floor((minx - region.min_e) / s)), 0), min(int(np.ceil((maxx - region.min_e) / s)), cols)
        ia, ib = max(int(np.floor((miny - region.min_n) / s)), 0), min(int(np.ceil((maxy - region.min_n) / s)), rows)
        for j0 in range(ja, jb, TILE_CELLS):
            for i0 in range(ia, ib, TILE_CELLS):
                j1, i1 = min(j0 + TILE_CELLS, jb), min(i0 + TILE_CELLS, ib)
                e0, n0 = region.min_e + j0 * s, region.min_n + i0 * s
                tile = box(e0, n0, region.min_e + j1 * s, region.min_n + i1 * s)
                part = poly.intersection(tile)
                if part.is_empty:
                    continue
                tris = _cell_triangles(region, j0, j1, i0, i1)
                if abs(part.area - tile.area) < 1e-6:  # wholly covered: the terrain's own triangles
                    vs.append(tris.reshape(-1, 2))
                    fs.append(count + np.arange(len(tris) * 3).reshape(-1, 3))
                    count += len(tris) * 3
                    continue
                cells = shapely.polygons(np.concatenate([tris, tris[:, :1]], axis=1))
                hits = shapely.intersection(cells, part)
                for g in hits[~shapely.is_empty(hits)]:
                    for p in _polygons(g):
                        if p.area < 1e-8:
                            continue
                        v, f = _earcut(p)
                        vs.append(v)
                        fs.append(f + count)
                        count += len(v)
    if not vs:
        return np.empty((0, 2)), np.empty((0, 3), dtype=int)
    verts, faces = np.vstack(vs), np.vstack(fs)
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    cw = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) < 0
    faces[cw] = faces[cw][:, ::-1]
    return verts, faces


def _kerb_cap(verts: np.ndarray, kerb, ground) -> np.ndarray:
    """The highest ground a pavement may lie on at each vertex: the ground at the nearest point of the kerb (the
    carriageway's outline, within KERB_REACH_M) plus PAVEMENT_RISE_M and PAVEMENT_CROSSFALL per metre from it;
    no limit further away. On a bank the 2 m grid does not resolve, the drawn ground climbs up to a metre inside a
    pavement band, and draping the pavement on it drew a sawtooth of paving up the bank (Rocks Road, #40)."""
    cap = np.full(len(verts), np.inf)
    rings = [r for p in _polygons(kerb) for r in [p.exterior, *p.interiors]]
    if not rings or not len(verts):
        return cap
    segs = np.concatenate([np.stack([np.asarray(r.coords)[:-1], np.asarray(r.coords)[1:]], axis=1) for r in rings])
    tree = shapely.STRtree(shapely.linestrings(segs))
    pts = shapely.points(verts)
    (vi, si), d = tree.query_nearest(pts, max_distance=KERB_REACH_M, return_distance=True, all_matches=False)
    if not len(vi):
        return cap
    a, b = segs[si, 0], segs[si, 1]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", verts[vi] - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12), 0, 1)
    k = a + t[:, None] * ab
    cap[vi] = np.asarray(ground.sample(k[:, 0], k[:, 1]), float) + PAVEMENT_RISE_M + PAVEMENT_CROSSFALL * d
    return cap


GRADE_MAX_M = 1.0               # the ground under and behind a pavement is lowered at most this much (#40, D58)
VERGE_M = LIFT_PAVED_M - 0.05   # ...behind its back edge, to this far over the pavement's ground: grass to its top


def pavements(streets: Streets):
    """The paving beside a kerb, as far past the region's edge as a neighbour sees it: within KERB_REACH_M of a
    carriageway, where a pavement rises from its kerb no faster than PAVEMENT_CROSSFALL (D52)."""
    if streets.paved_near is None or streets.paved_near.is_empty or streets.roads_near is None             or streets.roads_near.is_empty:
        return shapely.GeometryCollection()
    return streets.paved_near.intersection(streets.roads_near.buffer(KERB_REACH_M - 0.01, quad_segs=4))


def graded(grid, streets: Streets, kerb_ground) -> np.ndarray:
    """The heights of `grid` (meshes.TerrainSurface: the region's grid carried on past its edge) with the ground under
    and just behind every pavement beside a kerb (`pavements`) lowered, by at most GRADE_MAX_M, so that no bank the 2 m
    grid draws covers it (#40, D58). Each vertex of a terrain cell the pavement overlaps, except one in a
    carriageway, goes down to the pavement's ground there (_kerb_cap, from the ungraded `kerb_ground`), or, behind
    its back edge, to VERGE_M over that ground at the nearest point of the pavement. D52 let the bank cover the
    pavement instead: its edge then zigzagged across the paving along the terrain's triangles (Rocks Road), and
    8,760 m^2 of paving lay under the ground, up to 2.75 m (Snatts Road). Both regions at a seam grade its vertices
    alike: from the same streets and the same ungraded ground."""
    Z = np.array(grid.Z, dtype=float, copy=True)
    walk = pavements(streets)
    if walk.is_empty:
        return Z
    s = grid.spacing
    rows, cols = Z.shape
    x0, y0, x1, y1 = walk.bounds
    j0, j1 = max(int(np.floor((x0 - grid.es[0]) / s)), 0), min(int(np.ceil((x1 - grid.es[0]) / s)), cols - 1)
    i0, i1 = max(int(np.floor((y0 - grid.ns[0]) / s)), 0), min(int(np.ceil((y1 - grid.ns[0]) / s)), rows - 1)
    if j1 <= j0 or i1 <= i0:
        return Z
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
    jj, ii = jj.ravel(), ii.ravel()
    cells = shapely.box(grid.es[jj], grid.ns[ii], grid.es[jj] + s, grid.ns[ii] + s)
    hit = np.unique(shapely.STRtree(cells).query(np.array(_polygons(walk), dtype=object), predicate="intersects")[1])
    if not len(hit):
        return Z
    corners = np.unique(np.concatenate([np.column_stack([ii[hit] + di, jj[hit] + dj])
                                        for di in (0, 1) for dj in (0, 1)]), axis=0)
    e, n = grid.es[corners[:, 1]], grid.ns[corners[:, 0]]
    free = ~shapely.contains_xy(streets.roads_near, e, n)  # a carriageway's own ground stays as it is
    corners, pts = corners[free], np.column_stack([e[free], n[free]])
    target = np.full(len(pts), np.inf)
    inside = shapely.contains_xy(walk, pts[:, 0], pts[:, 1])
    if inside.any():
        target[inside] = _kerb_cap(pts[inside], streets.roads_near, kerb_ground)
    out = np.flatnonzero(~inside)
    if len(out):
        rings = [r for p in _polygons(walk) for r in [p.exterior, *p.interiors]]
        segs = np.concatenate([np.stack([np.asarray(r.coords)[:-1], np.asarray(r.coords)[1:]], axis=1) for r in rings])
        (vi, si) = shapely.STRtree(shapely.linestrings(segs)).query_nearest(shapely.points(pts[out]),
                                                                           all_matches=False)
        a, b = segs[si, 0], segs[si, 1]
        ab = b - a
        t = np.clip(np.einsum("ij,ij->i", pts[out][vi] - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12),
                    0, 1)
        target[out[vi]] = _kerb_cap(a + t[:, None] * ab, streets.roads_near, kerb_ground) + VERGE_M
    z = Z[corners[:, 0], corners[:, 1]]
    Z[corners[:, 0], corners[:, 1]] = np.maximum(np.minimum(z, target), z - GRADE_MAX_M)
    return Z


def sliver_free(triangles: np.ndarray, areas: np.ndarray) -> np.ndarray:
    """Triangles to keep: no edge under MIN_EDGE_M and no thinner than MIN_WIDTH_M (2 x area / longest edge)."""
    edges = np.linalg.norm(np.roll(triangles, -1, axis=1) - triangles, axis=2)
    return (edges.min(axis=1) >= MIN_EDGE_M) & (2 * areas >= MIN_WIDTH_M * edges.max(axis=1))


def surface_mesh(geom, region: Region, surface, lift: float, material: str, kerb=None,
                 kerb_ground=None) -> trimesh.Trimesh | None:
    """A street surface draped `lift` above the terrain, with a skirt down into the ground along every edge
    except the region's own (the neighbour carries on from there, D22). kerb: the carriageway (as far past the
    edge as a neighbour sees it, Streets.roads_near) beside a pavement, which then rises from its kerb no faster
    than PAVEMENT_CROSSFALL (kerb_ground: the ground there, meshes.GroundBeyond; default `surface`), #40."""
    verts, faces = conform(geom, region)
    if not len(faces):
        return None
    ground = np.asarray(surface.sample(verts[:, 0], verts[:, 1]), dtype=float)
    if kerb is not None and not kerb.is_empty:
        ground = np.minimum(ground, _kerb_cap(verts, kerb, kerb_ground if kerb_ground is not None else surface))
    x, y = region.to_local(verts[:, 0], verts[:, 1])
    top = trimesh.Trimesh(np.column_stack([x, y, ground + lift]), faces, process=False)
    top.merge_vertices(digits_vertex=4)  # pieces cut from neighbouring terrain triangles meet within 0.1 mm
    tv = np.asarray(top.vertices)
    edges = np.asarray(top.edges)  # directed, in face order: the surface lies to the left of each
    key = np.sort(edges, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    rim = edges[counts[inverse.ravel()] == 1]
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    a, b = tv[rim[:, 0]], tv[rim[:, 1]]
    on_edge = np.zeros(len(rim), bool)
    for axis, value in ((0, x0), (0, x1), (1, y0), (1, y1)):
        on_edge |= (np.abs(a[:, axis] - value) < 1e-6) & (np.abs(b[:, axis] - value) < 1e-6)
    rim = rim[~on_edge]
    parts = [top]
    uvs = [tv[:, :2]]
    if len(rim):
        # One top and one bottom vertex per rim vertex, shared by the skirt quads either side of it.
        ids, local = np.unique(rim, return_inverse=True)
        local = local.reshape(-1, 2)
        upper = tv[ids]
        lower = upper.copy()
        lower[:, 2] = np.minimum(np.asarray(surface.sample(upper[:, 0] + region.origin_e,
                                                           upper[:, 1] + region.origin_n), dtype=float) - SKIRT_BELOW_M,
                                 upper[:, 2])  # under a bank that covers the pavement: none (dropped as slivers)
        k = len(ids)
        ia, ib = local[:, 0], local[:, 1]
        # Outward is to the right of a -> b, away from the surface.
        sf = np.concatenate([np.column_stack([ia, k + ia, k + ib]), np.column_stack([ia, k + ib, ib])])
        sv = np.concatenate([upper, lower])
        parts.append(trimesh.Trimesh(sv, sf, process=False))
        uvs.append(np.column_stack([sv[:, 0] + sv[:, 1], sv[:, 2]]))  # metres along (roughly) and up
    mesh = trimesh.util.concatenate(parts)
    # Slivers from cutting the outline on the terrain grid: Unreal drops them on import, which would read as
    # lost detail (verify.MAX_TRIANGLE_LOSS), and nobody can see a triangle under a millimetre wide.
    keep = sliver_free(mesh.triangles, mesh.area_faces)
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces[keep], process=False)
    return meshes._finish(mesh, material, uv_m=np.vstack(uvs))


def street_meshes(streets: Streets, region: Region, surface, roads: list[Way],
                  landmark_ways: dict[str, set[int]] | None = None,
                  beyond=None, kerb_ground=None) -> tuple[list[trimesh.Trimesh], dict[str, list]]:
    """(meshes for roads.glb, {landmark id: meshes}): the merged surfaces, plus each deck's span as a ribbon
    over the deck with its slab (in the landmark's colour if it carries a landmark road), cut exactly on the
    region's edge; beyond (meshes.GroundBeyond): the ground under a span past the edge, as the neighbour has it;
    kerb_ground: the ground the pavements' kerb heights are read from (the ungraded ground, D58; default `beyond`)."""
    out = [m for m in (surface_mesh(streets.carriageway, region, surface, LIFT_CARRIAGEWAY_M, "tarmac"),
                       surface_mesh(streets.paved, region, surface, LIFT_PAVED_M, "paving", kerb=streets.roads_near,
                                    kerb_ground=kerb_ground if kerb_ground is not None else beyond)) if m is not None]
    landmarks = {lid: [m] for lid, g in streets.landmarks.items()
                 if (m := surface_mesh(g, region, surface, LIFT_CARRIAGEWAY_M, "landmark")) is not None}
    by_id = {w.id: w for w in roads}
    for deck in streets.decks:
        span = substring(deck.line, deck.c0, deck.c1)
        bridge = by_id.get(deck.bridge_id)
        if bridge is None or span.length < 1e-3:
            continue
        lid = next((lid for lid, ids in (landmark_ways or {}).items() if deck.way_ids & set(ids)), None)
        way = Way(deck.bridge_id, bridge.tags, list(span.coords))
        parts = meshes.road_meshes([way], region, beyond if beyond is not None else surface,
                                   material="landmark" if lid else None, decks=[deck])
        (landmarks.setdefault(lid, []) if lid else out).extend(parts)
    return out, landmarks
