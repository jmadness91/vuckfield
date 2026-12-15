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

import copy
from dataclasses import dataclass, field

import mapbox_earcut
import numpy as np
import shapely
import trimesh
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.geometry import Point, box
from shapely.ops import substring

from . import bridges, flags, meshes, textures
from .osm import SHOP_AMENITIES, Way
from .region import Region

PAVEMENT_M = 2.0
FILLET_M = 4.0            # kerb radius at junction corners
REACH_M = 30.0            # ways this far past the region edge still shape what is drawn inside it
SKIRT_BELOW_M = 0.05      # skirts reach this far into the ground, so no sliver of sky shows under an edge
SKIRT_CREASE_DEG = 60.0   # a skirt's quads either side of a rim vertex share it unless the rim turns more
TILE_CELLS = 16
MIN_EDGE_M, MIN_WIDTH_M = 2e-3, 1e-3  # slivers from cutting on the terrain grid (well above float32 noise)
KERB_REACH_M = PAVEMENT_M + 1.0   # paving this close to a carriageway is a pavement beside it (#40)
PAVEMENT_CROSSFALL = 0.04         # a pavement rises at most this much per metre from its kerb (1:25)...
PAVEMENT_RISE_M = 0.03            # ...plus this; where the drawn ground climbs faster (a bank), it covers it
LIFT_CARRIAGEWAY_M = meshes.LIFT_ROAD_M
LIFT_PAVED_M = meshes.LIFT_FOOTWAY_M
KERB_M = LIFT_PAVED_M - LIFT_CARRIAGEWAY_M
# A house's drive (#157, D157.2; cars.place(drives=)): private ground, not in the plan, drawn in roads.glb
DRIVE_MATERIAL = "drive"        # textures.SPECS'; its look the textures lane's to choose (a stand-in for now)
DRIVE_LIFT_M = LIFT_CARRIAGEWAY_M  # its top this far over the ground, as the tarmac's...
DRIVE_RAMP_M = 1.0              # ...but flush with a pavement it meets (LIFT_PAVED_M), falling to that over this far
PAVEMENT_CLASSES = {"primary", "secondary", "tertiary", "unclassified", "residential",
                    "primary_link", "secondary_link", "tertiary_link"}
FRONTAGE_GAP_M = 4.0           # a building this close to a main road's pavement fronts onto it
SHOP_GAP_M = 6.0               # the pavement runs up to a frontage (shop, or such a building) this close
PRIVATE_CLASSES = {"service", "track"}  # driveways, yards, parking aisles: not what a front door faces
MAIN_CLASSES = {"primary", "secondary", "tertiary", "primary_link", "secondary_link", "tertiary_link"}
KERB_OVERLAP_M = 0.3            # a pavement band starts this far inside the carriageway, which then cuts it
SEPARATE_SIDEWALK_SHARE = 0.5  # a side whose band is this much covered by a mapped sidewalk gets no band
NO_ROOM_MARGIN_M = 0.5          # no_room's strip reaches this far past a band's outer edge (#85)
KERBED_SLIVER_M = 0.01          # what only driveways cover is taken this much wider out of the kerbs (#90, `plan`)
RAMP_M = 1.5                    # a pavement that ends with nothing past it ramps down to the road over this much (#89)
END_PROBE_M = 1.0               # ...unless paving or carriageway lies this far past its end
END_SIDE_M = 0.1                # ...or paving this far to either side of that (it carries on beside the end)
END_TAPER_M = 0.5               # a ramp's sides rise back to the full lift over this, so paving touching one has no step
NOTCH_M = 8.0                   # two ends facing each other this close are a notch's sides at a bend, not ends
ENDS_REACH_M = 8.0              # band ends are kept this far past the region's edge (a seam vertex reads those within
                                # a cell's diagonal + RAMP_M + END_TAPER_M of it; well inside REACH_M)
BEND_MAX_DEG = 135.0            # two ways ending at a node and turning by less than this are a bend: its pavement goes
                                # round the outside (#101, bend_fills)
BEND_SEG_DEG = 22.5             # ...as an arc in steps of this (quad_segs=4, as `band` rounds a way's own bends)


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


def kerbed(way: Way) -> bool:
    """Is paving beside this carriageway its pavement (#90)? Not a driveway's (service=driveway: one property's way in)
    unless it has one: a band of its own (`sidewalks`: by its tags, or by its class, as The Nightingales, a residential
    road also tagged service=driveway, harlands 548190/120045), or a sidewalk OSM maps on its own. Paving beside a
    driveway alone is a path, on its own ground. An estate's service road, a yard or a parking aisle may have one: path
    1342907535 runs 0.3 m from service road 60145736 for 50 m (nursery-lane 547482/119849), a pavement in all but tags."""
    t = way.tags
    return (t.get("service") != "driveway" or any(sidewalks(way))
            or "separate" in (t.get(k) for k in ("sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right")))


def no_room(floor_lines, widths: dict) -> object:
    """Where a kept floor line's floor (#19 step (a), floors.py) leaves no room beside its road for a pavement on
    either side ((`floor_width_m` less the road's width) / 2 under PAVEMENT_M), the strip along the line as far out as
    the road's pavements reach and NO_ROOM_MARGIN_M on, cut square at the line's ends: no pavement band is drawn in it
    (#85). A sunken lane that narrow has none; a footway on its bank, where OSM maps one, is its own way and is drawn
    as that. The ground is still shaped as for the bands (Streets.paved_near keeps them): without their cut, the
    carriageway's edge rode up the bank again (Rocks Road W: carriageway over 25 deg 0.3 -> 11.9 m^2). widths: OSM id
    -> road width, for the lines' ways (a line none of whose ways is known lies too far away to matter)."""
    strips = []
    for f in floor_lines:
        known = [widths[i] for i in f["ways"] if widths.get(i)]
        if not known:
            continue
        road = max(known)
        if (f["floor_width_m"] - road) / 2 >= PAVEMENT_M:
            continue
        strips.append(shapely.LineString(f["floor"]).buffer(road / 2 + PAVEMENT_M + NO_ROOM_MARGIN_M,
                                                            cap_style="flat", quad_segs=4))
    return shapely.union_all(strips) if strips else shapely.GeometryCollection()


KEPT_IN_M = 0.5    # a kept no-pavement strip reaches this far into the carriageway from its kerb line (a band starts
                   # KERB_OVERLAP_M inside it)...
KEPT_OUT_M = PAVEMENT_M + FRONTAGE_GAP_M + NO_ROOM_MARGIN_M  # ...and this far out: the band, and a gap paved up to it
KEPT_REACH_M = 30.0  # a kept strip lies within this of its keeper's box (test_no_pavement)...
KEPT_NEARBY_M = REACH_M + KEPT_REACH_M  # ...so a region reads those of the regions this near (inputs.REACH_M holds it)


def kept_strips(regions) -> object:
    """Where these regions keep that no pavement band is drawn (`no_pavement` in a region's JSON, #97): a bank stands
    on the band that the 2 m grid cannot draw. At the Framfield Road terrace (hempstead 547903/120761, its west end
    town-centre's) the houses stand 3 m over the road, a metre behind the band; levelling and grading may not cut their
    ground (D66, D85), so the grid's triangles from the band's back edge rose to the house fronts and the bank covered
    the band's back half in a sawtooth, up to 1.3 m deep. Each entry is a decision (D97.1), taken where the band lay
    under the drawn ground, and on along the 1 m DTM's bank (a climb over 1 m across the band) so that the band's
    ramps at its ends (#89) do not lie under it either: its `kerb` line (the band on its left, cut square at its
    ends), kept by the region whose box holds its middle and read by every region within KEPT_NEARBY_M (build.py), so
    neighbours at a seam drop the same band (D22). The strip runs from KEPT_IN_M inside the kerb to KEPT_OUT_M out;
    plan() cuts the bands and frontage fills on it as on a no-room strip (#85), and the ground is still levelled and
    graded as for them, but behind the new band ends (Streets.band_ends), where the grading reads the ramps."""
    strips = []
    for r in regions:
        for s in getattr(r, "no_pavement", None) or ():
            kerb = shapely.LineString(s["kerb"])
            strips += [shapely.buffer(kerb, KEPT_OUT_M, single_sided=True, join_style="mitre"),
                       shapely.buffer(kerb, -KEPT_IN_M, single_sided=True, join_style="mitre")]
    return shapely.union_all(strips) if strips else shapely.GeometryCollection()


def band_caps(line, side: float, half: float) -> list:
    """The square ends of the band `plan` draws on one side of `line` (as band() offsets and buffers it): a segment
    across each end of each part's offset curve, a little longer than the band is wide."""
    d, r = side * (half + (PAVEMENT_M - KERB_OVERLAP_M) / 2), (PAVEMENT_M + KERB_OVERLAP_M) / 2
    caps = []
    for p in getattr(line, "geoms", [line]):
        if p.length <= 0:
            continue
        oc = p.offset_curve(d, quad_segs=4)
        for q in getattr(oc, "geoms", [oc]):
            c = np.asarray(q.coords)
            if len(c) < 2 or q.is_ring:
                continue
            for end, nxt in ((c[0], c[1]), (c[-1], c[-2])):
                t = (nxt - end) / max(np.linalg.norm(nxt - end), 1e-12)
                n = np.array([-t[1], t[0]]) * r * 1.05
                caps.append(shapely.LineString([end - n, end + n]))
    return caps


def band_ends(drawn, carriageway, cuts) -> object:
    """Where a pavement ends with nothing carried on past it (#89): the drawn paving's rim along `cuts` (lines a band
    was cut square on: its own ends, a no-room strip's edges), off the carriageway, with no carriageway END_PROBE_M
    past its middle and no paving anywhere within END_PROBE_M past it, nor END_SIDE_M either side of that. Each is
    kept as its chord, the paving on its left (_ramped ramps the band behind it). Not an end: two bands meeting at a
    bend, which leave a notch on its outer side whose sides are caps (paving past them; or, where the notch is wider
    than END_PROBE_M, as at a sharp bend, two ends facing each other within NOTCH_M whose lines cross in the
    carriageway, at the node: nursery-lane 547665/119922; two dead ends facing each other across a gap are ends); the
    step where a road's width changes, its wider band's cap standing out past the narrower band (North Row,
    town-centre 547446/121746: paving carries on beside it); a side road's mouth (carriageway past it)."""
    polys = _polygons(drawn)
    if not polys or not cuts:
        return shapely.GeometryCollection()
    drawn = shapely.MultiPolygon(polys)  # a collection's lines and points have no rim
    rim = drawn.boundary.difference(carriageway.buffer(0.02, quad_segs=2))
    on = rim.intersection(shapely.union_all(cuts).buffer(0.02, quad_segs=2))
    keep = []
    for g in shapely.get_parts(shapely.line_merge(shapely.union_all([g for g in shapely.get_parts(on)
                                                                         if g.geom_type == "LineString"]))
                               if not on.is_empty else shapely.GeometryCollection()):
        if g.geom_type != "LineString" or g.length < 0.3:
            continue
        c = np.asarray(g.coords)
        a, b = c[0], c[-1]
        m = np.asarray(g.interpolate(0.5, normalized=True).coords[0])
        t = (b - a) / max(np.linalg.norm(b - a), 1e-12)
        n = np.array([-t[1], t[0]])
        if not drawn.contains(shapely.Point(*(m + 0.1 * n))):  # the paving on the chord's left
            a, b, t, n = b, a, -t, -n
        if carriageway.contains(shapely.Point(*(m - END_PROBE_M * n))):
            continue
        past = shapely.Polygon([a - END_SIDE_M * t - 0.02 * n, b + END_SIDE_M * t - 0.02 * n,
                                b + END_SIDE_M * t - END_PROBE_M * n, a - END_SIDE_M * t - END_PROBE_M * n])
        if drawn.intersection(past).area > 1e-3:
            continue
        keep.append(shapely.LineString([a, b]))
    if len(keep) > 1:  # a notch's two sides: each past the other, facing it, their lines crossing at the node
        c = np.array([np.asarray(g.coords) for g in keep])
        mid = c.mean(axis=1)
        t = (c[:, 1] - c[:, 0]) / np.maximum(np.linalg.norm(c[:, 1] - c[:, 0], axis=1), 1e-12)[:, None]
        out = np.column_stack([t[:, 1], -t[:, 0]])  # away from the band, on the chord's right
        v = mid[None, :, :] - mid[:, None, :]  # [i, j]: i's middle to j's
        facing = ((np.linalg.norm(v, axis=2) < NOTCH_M) & (np.einsum("ijk,ik->ij", v, out) > 0)
                  & (np.einsum("ijk,jk->ij", -v, out) > 0) & (out @ out.T < 0))
        notch = np.zeros(len(keep), bool)
        for i, j in zip(*np.nonzero(np.triu(facing | facing.T))):
            # both caps are square to their ways at the node the ways share, inside the carriageway; two dead ends
            # facing each other across a gap (Teal Lane, harlands 548024/120508) are near parallel: no node
            den = t[i, 0] * t[j, 1] - t[i, 1] * t[j, 0]
            if abs(den) < np.sin(np.radians(5)):
                continue
            w_ = c[j, 0] - c[i, 0]
            x = c[i, 0] + t[i] * (w_[0] * t[j, 1] - w_[1] * t[j, 0]) / den
            if carriageway.contains(shapely.Point(*x)) and np.linalg.norm(x - mid[i]) < NOTCH_M:
                notch[[i, j]] = True
        keep = [g for g, x in zip(keep, notch) if not x]
    return shapely.MultiLineString(keep) if keep else shapely.GeometryCollection()


def bend_fills(sided: dict, halves: dict, ways: list[Way], reach_box) -> list[tuple]:
    """The pavement round the outside of a bend where two ways meet (#101): (polygon, way, way) for each.

    Where two carriageway ways end at one node, each one's band is cut square there (`band`). On the inside of the
    bend they overlap; on the outside they left a wedge of grass from the kerb to the back edge, each side a block end
    with its kerb face (Mallard Drive, harlands 548188/120157). Where the two turn by under BEND_MAX_DEG from one into
    the other and both kept a band on the outside (`sided`: way id -> the sides, +1 its own left, -1 its right, that
    kept one), the fill carries the band round the node: the ring between `band`'s edges (KERB_OVERLAP_M inside the
    kerb to PAVEMENT_M out), from one band's end cap to the other's, as a way's own bend is rounded. Where the road
    also widens there, the ring is the narrower band's, and the wider band's cap stands out past it, as where a road
    widens on the straight (not an end, `band_ends`; North Row): a ring from one width to the other drew a sliver along
    the wider cap where the turn is slight, and made a piece of that cap an end (Millwood Lane, budletts
    547302/123776, 2 deg, 2 m to 5.5 m). None where another carriageway at the node (ending there or
    running through it) leaves it on the outside of the bend: a side road's mouth is there (at a T-junction, only the
    two ways of the road it joins make a bend, on the side away from it). halves: way id -> half its width; ways: the
    carriageways near the region; reach_box: only nodes in it (the street plan's reach), where `band`'s line, the way
    clipped to it, ends at the node."""
    at: dict[tuple, list] = {}
    through: dict[tuple, list] = {}
    for w in ways:
        at.setdefault(bridges._key(w.coords[0]), []).append((w, 1.0))
        at.setdefault(bridges._key(w.coords[-1]), []).append((w, -1.0))
        for p in w.coords[1:-1]:
            through.setdefault(bridges._key(p), []).append(w)

    def rot(v):
        return np.array([-v[1], v[0]])

    def cross(u, v):
        return u[0] * v[1] - u[1] * v[0]

    def away(c):  # the unit direction of a line's first step off its first point (None if it has none)
        d = c[1:] - c[0]
        far = np.nonzero(np.hypot(d[:, 0], d[:, 1]) > 1e-6)[0]
        return d[far[0]] / np.hypot(*d[far[0]]) if far.size else None

    fills = []
    for k, ends in at.items():
        if len(ends) < 2:
            continue
        node = np.asarray(ends[0][0].coords[0 if ends[0][1] > 0 else -1], float)
        if not shapely.contains_xy(reach_box, *node):
            continue
        legs = []  # every way leaving the node: (way, its direction away from it, sense)
        for w, sense in ends:
            t = away(np.asarray(w.coords, float)[:: int(sense)])
            if t is not None:
                legs.append((w, t, sense))
        for w in through.get(k, []):
            c = np.asarray(w.coords, float)
            i = int(np.argmin(np.hypot(*(c - node).T)))
            legs += [(w, t, 0.0) for t in (away(c[i:]), away(c[i::-1])) if t is not None]
        for x, (wa, ta, sa_) in enumerate(legs):
            for y in range(x + 1, len(legs)):
                wb, tb, sb_ = legs[y]
                if not sa_ or not sb_ or not sided.get(wa.id) or not sided.get(wb.id):
                    continue  # two ends of ways that kept a band (a way running through bends with its own band)
                turn = np.degrees(np.arccos(np.clip(-ta @ tb, -1.0, 1.0)))  # 0 straight on
                if not 1e-3 < turn < BEND_MAX_DEG:
                    continue
                # any other way leaving the node on the outside of the bend (not in the angle between the two, under
                # 180 deg) is a side road there: its mouth, not grass, lies between the bands
                s = cross(ta, tb)
                if any(cross(ta, t) * s <= 0 or cross(t, tb) * s <= 0
                       for z, (_, t, _) in enumerate(legs) if z not in (x, y)):
                    continue
                # in along a, out along b: the outside of the bend is on the right of a left turn, and on the left of
                # a right one; each way's own left is the other hand to it where it runs in to the node
                hand = 1.0 if cross(-ta, tb) > 0 else -1.0
                oa, ob = rot(ta) * hand, -rot(tb) * hand
                sa = 1.0 if (rot(ta) * sa_) @ oa > 0 else -1.0
                sb = 1.0 if (rot(tb) * sb_) @ ob > 0 else -1.0
                if sa not in sided[wa.id] or sb not in sided[wb.id]:
                    continue
                sweep = np.arctan2(cross(oa, ob), oa @ ob)
                f = np.linspace(0.0, 1.0, max(1, int(np.ceil(abs(np.degrees(sweep)) / BEND_SEG_DEG))) + 1)
                th = np.arctan2(oa[1], oa[0]) + sweep * f
                u = np.column_stack([np.cos(th), np.sin(th)])
                h = min(halves[wa.id], halves[wb.id])
                outer, inner = node + u * (h + PAVEMENT_M), node + u * (h - KERB_OVERLAP_M)
                fills.append((shapely.Polygon(np.vstack([outer, inner[::-1]])), wa, wb))
    return fills


def deck_footprint(deck: bridges.Deck):
    """Where the deck carries the road: not on the ground, so not part of the merged surfaces."""
    return deck.footprint()


@dataclass
class Streets:
    carriageway: object                      # tarmac, everything but the landmark roads
    landmarks: dict = field(default_factory=dict)  # landmark id -> its carriageway
    paved: object = None                      # pavements and paths, KERB_M higher: what is drawn (#85: no_room)
    decks: list = field(default_factory=list)
    band_ends: object = None                  # where a pavement ends with nothing past it, uncut (#89, band_ends)
    roads_near: object = None                 # carriageways (landmarks included) and paved surfaces as far as
    paved_near: object = None                 # REACH_M past the edge: what a building near a seam faces, and
                                              # the ground is shaped for (with bands not drawn, #85)
    drawn_near: object = None                 # `paved` as far: what is drawn of paved_near (#159, textures' bare set)
    public_near: object = None               # the carriageways of public roads only (not service ways, tracks)
    centrelines: list = field(default_factory=list)  # each carriageway's way as far as roads_near, off any deck
    no_room: object = None                    # where no band is drawn for want of room (no_room, #85), uncut
    kerbed_near: object = None                # roads_near less what only driveways cover (`kerbed`, #90): paving
                                              # within KERB_REACH_M of it is a pavement (`pavements`)
    paved_by: dict = field(default_factory=dict)  # `paved` by what it is made of (#127): SURFACES -> a partition
    guides: list = field(default_factory=list)  # each way paving can be laid along (#127 step 3, flags.chains): (line
                                                # as `centrelines` takes it, half its width, `road` or `foot`)
    ways: list = field(default_factory=list)    # each carriageway's (way, line as `guides` takes it, width): what
                                                # markings.py reads (its tags: oneway, class, maxspeed; #127 step 4)


SURFACES = ("footway", "paving", "path")  # Streets.paved_by's pieces (#127): what the paved surface is made of
FLAGS = {"paving_stones", "paved", "sett", "concrete", "concrete:plates", "bricks", "cobblestone",
         "unhewn_cobblestone"}            # a footway tagged with one of these is flags (`paving`)...
UNSEALED = {"unpaved", "ground", "dirt", "earth", "gravel", "fine_gravel", "compacted", "grass", "mud", "sand",
            "woodchips", "pebblestone", "rock", "grass_paver"}  # ...unsealed (`path`); any other, sealed (`footway`)
RURAL_CLASSES = {"path", "footway", "bridleway"}  # untagged, these are unsealed out of the town (not a sidewalk)
RURAL_STEP_M = 10.0             # ...judged in equal pieces of each segment between two nodes, at most this long
SHOP_REACH_M = SHOP_GAP_M + PAVEMENT_M  # paving this close to a shop is flags: its pavement, and the gap paved up to it
SHOP_MITRE = 1.42               # ...its reach mitred at a square corner, bevelled at a sharper one (not 28 m out)
FLAGS_GAP_M = 35.0              # a sealed stretch of the bands between two of flags, shorter than this (half its
                                # outline), is flags too: the frontages tagged as nothing between a street's shops (#147)
FLAGS_MEET_M = 0.5              # ...where it meets the flags along this much of its outline, at two places or more
LABEL_GROW_M = 0.05             # each rule's area reaches this far past what it covers, so no piece's edge runs a
                                # hair from `paved`'s own (a sliver GEOS can misread), and ...
LABEL_GRID_M = 1e-3             # ...is cut on this grid, so no two of its vertices lie closer (slivers when meshed)
SLIVER_M = 0.1                  # a piece's part narrower than this joins the piece beside it (`_strays`): a whole part
                                # (2 x area / outline), or a strip of a larger one (where no disc this wide fits)...
STRIP_M2 = 1e-4                 # ...of at least this area (#142)...
STRIP_SHARE = 1.5               # ...that runs along the other piece this many times as far as along its own (so the
                                # corner of one piece poking into another, 90 deg or blunter, stays square), in at most
STRIP_PASSES = 3                # this many passes (a strip given away can leave one of the piece it joins)
PIECES_REACH_M = 10.0           # the pieces are cut and tidied this far past the region's edge, then clipped to it, so
                                # both regions at a seam give a strip across it to the same piece (D22)
RIM_M = 1e-4                    # a top's edge this close to `paved`'s outline is on it: it has a skirt
# The materials (#127 step 2, the textures lane's): each piece's top (a footway's asphalt, flags, an unsealed path's
# earth and gravel); and its skirts, by where they stand (a `kerb` on a carriageway's edge, an `edge` elsewhere: a
# pavement's back, a path's sides) and the piece they hang from. A footway's or flags' skirt is a precast kerb on
# either side (at a pavement's back, an edging of the same units); a path's is its own earth, both sides (#134).
PAVED_MATERIALS = {"footway": "footway", "paving": "paving", "path": "path"}
SKIRT_MATERIALS = {(side, piece): "path" if piece == "path" else "kerb" for side in ("kerb", "edge")
                   for piece in SURFACES}


def surface_of(way: Way) -> str | None:
    """The piece of `paved` a footway's tagged `surface` puts its body in (SURFACES); None if untagged."""
    s = way.tags.get("surface")
    if s is None:
        return None
    return "paving" if s in FLAGS else "path" if s in UNSEALED else "footway"


def _rural(way: Way, half: float, town):
    """Where an untagged way of RURAL_CLASSES runs out of the town: its body (half its width, LABEL_GROW_M on) along
    each piece whose middle `town` says is not the town's, the pieces each segment between two nodes cut into equal
    lengths of at most RURAL_STEP_M; square across between two pieces, round at a node between two unsealed ones and
    at the way's ends. Each piece is a function of its segment's two nodes and of place alone: both regions at a seam
    warp the nodes near it alike (D22), so they cut a path there alike, however they warp it further off."""
    c = np.asarray(way.coords, float)
    a, b = c[:-1], c[1:]
    length = np.linalg.norm(b - a, axis=1)
    pieces, ends = [], []  # each piece's two points; its segment's index
    for s in np.flatnonzero(length > 1e-9):
        n = max(int(np.ceil(length[s] / RURAL_STEP_M - 1e-9)), 1)
        t = np.linspace(0.0, 1.0, n + 1)[:, None]
        p = a[s] + t * (b[s] - a[s])
        pieces += [(p[k], p[k + 1]) for k in range(n)]
        ends += [s] * n
    if not pieces:
        return shapely.Polygon()
    mid = np.array([(p + q) / 2 for p, q in pieces])
    rural = ~np.asarray(town(mid[:, 0], mid[:, 1]), bool)
    if not rural.any():
        return shapely.Polygon()
    r = half + LABEL_GROW_M
    out = [shapely.LineString(pieces[k]).buffer(r, cap_style="flat", quad_segs=4) for k in np.flatnonzero(rural)]
    # a node between two unsealed pieces (a bend's outside), and the way's own ends
    for k in range(len(pieces) + 1):
        before, after = (rural[k - 1] if k else None), (rural[k] if k < len(pieces) else None)
        if (before is None and after) or (after is None and before) or (before and after):
            out.append(Point(pieces[k][0] if k < len(pieces) else pieces[-1][1]).buffer(r, quad_segs=4))
    return shapely.union_all(out)


def paved_by(paved, foot_ways, bands, fills=None, shops=(), town=None, clip=None) -> dict:
    """`paved` cut by what it is made of (#127): SURFACES -> (Multi)Polygon, disjoint, together `paved` (to float
    noise). foot_ways: (way, body, width) of each way of meshes.FOOTWAY_CLASSES; bands: the pavement bands drawn
    (with #101's bend fills); fills: the frontage gaps paved; shops: their outlines (`plan`'s frontages); town: (e, n)
    -> whether points are in the town (ground.Ground.in_town), or None: all of it; clip: the region's box, which the
    pieces are clipped to once tidied (`paved` reaching PIECES_REACH_M past it), or None. The first rule that holds:
    1. a footway's own tagged surface (surface_of), flags or sealed: a sidewalk mapped over a band keeps its own;
    2. within SHOP_REACH_M of a shop (mitred: the flags end square past the last one's wall), bands and fills: flags;
       and so is a short stretch of them between two such (_flag_gaps, #147);
    3. the rest of the bands and fills: sealed (`footway`);
    4. a tagged unsealed footway: after the bands, so a gravel path ends at a pavement's back, not across it;
    5. within SHOP_REACH_M of a shop, anything else: flags;
    6. an untagged way of RURAL_CLASSES out of the town (_rural): unsealed;
    7. the rest: sealed.
    A part of a piece narrower than SLIVER_M (where two rules' edges, or a rule's and `paved`'s, run close) joins the
    piece beside it (_strays): moved in the rules' areas, from which the pieces are cut again."""
    empty = shapely.Polygon()
    paved = _polygonal(paved)
    if paved.is_empty:
        return {k: empty for k in SURFACES}
    tagged = {k: [] for k in SURFACES}
    rural = []
    for w, body, width in foot_ways:
        k = surface_of(w)
        if k is not None:
            tagged[k].append(body)
        elif (town is not None and w.tags.get("highway") in RURAL_CLASSES
              and w.tags.get("footway") not in ("sidewalk", "crossing")):
            rural.append(_rural(w, width / 2, town))

    def grown(gs):
        gs = [g for g in gs if g is not None and not g.is_empty]
        return shapely.union_all(gs).buffer(LABEL_GROW_M, quad_segs=4) if gs else empty

    shop = (shapely.union_all(list(shops)).buffer(SHOP_REACH_M, join_style="mitre", mitre_limit=SHOP_MITRE)
            if len(shops) else empty)
    banded = grown([*bands, fills])
    gaps = _flag_gaps(_polygonal(banded.intersection(paved, grid_size=LABEL_GRID_M)), shop, clip)
    rules = [("paving", grown(tagged["paving"])), ("footway", grown(tagged["footway"])),
             ("paving", banded.intersection(shop)), ("paving", gaps), ("footway", banded),
             ("path", grown(tagged["path"])), ("paving", shop), ("path", shapely.union_all(rural) if rural else empty)]
    area = {k: [] for k in SURFACES}
    taken = empty
    for k, g in rules:
        if g.is_empty:
            continue
        g = shapely.set_precision(g, LABEL_GRID_M)
        area[k].append(g.difference(taken, grid_size=LABEL_GRID_M))
        taken = shapely.union_all([taken, g], grid_size=LABEL_GRID_M)
    flags = shapely.union_all(area["paving"], grid_size=LABEL_GRID_M) if area["paving"] else empty
    unsealed = shapely.union_all(area["path"], grid_size=LABEL_GRID_M) if area["path"] else empty
    unsealed = unsealed.difference(flags, grid_size=LABEL_GRID_M)  # on one grid, sharing their edges exactly
    pieces = _cut(paved, flags, unsealed)
    for _ in range(STRIP_PASSES):
        moves = _strays(pieces)
        if not moves:
            break
        flags, unsealed = _relabel(flags, unsealed, moves)
        pieces = _cut(paved, flags, unsealed)
    if clip is not None:
        pieces = {k: _polygonal(g.intersection(clip)) for k, g in pieces.items()}
    return pieces


def _flag_gaps(banded, shop, clip=None):
    """The parts of `banded` (the bands and fills as drawn) out of the shops' reach `shop` that meet the flags within
    it at two places or more, each FLAGS_MEET_M of their outline, and are shorter than FLAGS_GAP_M (half their
    outline): the pavement before frontages tagged as nothing between two shops' flags (#147). A part that touches or
    crosses `clip`'s edge stays out: each region at a seam sees a different length of it, and both see it there (D22)."""
    if shop.is_empty or banded.is_empty:
        return shapely.Polygon()
    flagged = _polygonal(banded.intersection(shop, grid_size=LABEL_GRID_M))
    sealed = _polygonal(banded.difference(shop, grid_size=LABEL_GRID_M))
    if flagged.is_empty or sealed.is_empty:
        return shapely.Polygon()
    edge = clip.boundary if clip is not None else None
    out = []
    for p in shapely.get_parts(sealed):
        if p.length / 2 >= FLAGS_GAP_M or (edge is not None and p.intersects(edge)):
            continue
        # the outline the two share (cut on one grid, so exactly), as one line per place: GEOS hands an L back in two
        # where the part's ring starts at its corner (west-park, Bell Lane)
        lines = [g for g in shapely.get_parts(p.boundary.intersection(flagged))
                 if g.geom_type == "LineString" and g.length > 0]
        meets = shapely.get_parts(shapely.line_merge(shapely.MultiLineString(lines))) if lines else []
        if sum(1 for m in meets if m.length >= FLAGS_MEET_M) >= 2:
            out.append(p)
    return shapely.union_all(out) if out else shapely.Polygon()


def _cut(paved, flags, unsealed) -> dict:
    """Each piece cut from `paved` by the rules' areas (disjoint, on one grid), whose edges cross it (not run along
    it): SURFACES -> (Multi)Polygon."""
    return {"footway": _polygonal(paved.difference(flags).difference(unsealed)),
            "paving": _polygonal(paved.intersection(flags)), "path": _polygonal(paved.intersection(unsealed))}


def _strays(pieces: dict) -> list:
    """[(part, piece)]: each part of a piece narrower than SLIVER_M (where two rules' edges, or a rule's and `paved`'s,
    run close), with the piece it joins, so no hairline of another material is drawn:
    - a whole part of 2 x area / outline under SLIVER_M;
    - a strip of a larger part: what an opening by a disc SLIVER_M across takes from it (a neck, a fin, a tapering
      tip), in parts of at least STRIP_M2 (#142).
    Each joins the piece whose body (what the opening keeps) its outline runs along most, if that is another's and it
    runs along it STRIP_SHARE times as far as along its own (a whole part runs along none of its own); a whole part
    beside no body, the piece it shares the most outline with (a sliver at a spike of `paved`, beside another piece's
    strip: ridgewood 548126/119399); one beside no other piece stays. A disc, not a mitred square: a mitre puts a
    tapering tip back (ringles-cross 548349/122052, a footway's tip round a path's end)."""
    r = SLIVER_M / 2
    bodies, parts = {}, []
    for k in SURFACES:
        kept = []
        for c in _polygons(pieces.get(k)):
            if 2 * c.area / max(c.length, 1e-12) < SLIVER_M:
                parts.append((k, c, True))
                continue
            body = c.buffer(-r, quad_segs=4).buffer(r, quad_segs=4)
            # 10 um over: the opening's edges stray from the part's own by float noise, which left a strip a hair-thin
            # tail metres along its body (town-centre 547250/121161), counted as running along it
            body = body.buffer(1e-5, join_style="mitre")
            kept.append(body)
            parts += [(k, p, False) for p in _polygons(c.difference(body)) if p.area >= STRIP_M2]
        if kept:
            bodies[k] = shapely.union_all(kept)
    for g in bodies.values():
        shapely.prepare(g)
    moves = []
    for k, p, whole in parts:
        along = _along(p, bodies)
        if whole and not any(along.values()):
            along = _along(p, {j: g for j, g in pieces.items() if j != k and g is not None and not g.is_empty})
        j = max(along, key=along.get) if along else None
        if j is not None and j != k and along[j] > 0 and along[j] >= STRIP_SHARE * along.get(k, 0.0):
            moves.append((p, j))
    return moves


def _along(p, geoms: dict) -> dict:
    """How far polygon p's outline runs along each of geoms (within 1e-6 m), read every 5 mm: {key: m}."""
    rings = [np.asarray(shapely.segmentize(r, 0.005).coords) for r in (p.exterior, *p.interiors)]
    a, b = np.vstack([c[:-1] for c in rings]), np.vstack([c[1:] for c in rings])
    mid, step = shapely.points((a + b) / 2), np.linalg.norm(b - a, axis=1)
    return {k: float(step[shapely.dwithin(g, mid, 1e-6)].sum()) for k, g in geoms.items()}


def _relabel(flags, unsealed, moves):
    """The rules' areas (flags, unsealed) with each part of `moves` given to its piece: grown 2 x LABEL_GRID_M and cut
    on that grid, so it covers the part's own edges (on `paved`'s outline, or across a strip's ends) though they are
    off the grid; the 2 mm it reaches past them go with it. Each part's area leaves the one it is not given to, so the
    two stay disjoint."""
    g = LABEL_GRID_M
    for j in SURFACES:
        ps = [p for p, to in moves if to == j]
        if not ps:
            continue
        q = shapely.set_precision(shapely.union_all(ps).buffer(2 * g, join_style="mitre"), g)
        flags = shapely.union_all([flags, q], grid_size=g) if j == "paving" else flags.difference(q, grid_size=g)
        unsealed = (shapely.union_all([unsealed, q], grid_size=g) if j == "path"
                    else unsealed.difference(q, grid_size=g))
    return flags, unsealed


def partition_error(s: Streets) -> float:
    """How far Streets.paved_by is from a partition of `paved`: m^2 of the pieces' union's symmetric difference from
    it, and of their overlaps (the pieces' areas less their union's)."""
    pieces = [g for g in (s.paved_by or {}).values() if g is not None and not g.is_empty]
    if not pieces:
        return float(_polygonal(s.paved).area)
    union = shapely.union_all(pieces)
    return float(union.symmetric_difference(_polygonal(s.paved)).area + abs(sum(g.area for g in pieces) - union.area))


def _polygonal(g):
    """g's polygons (not its lines or points, nor any of no area), as one geometry; an empty Polygon if none."""
    polys = [p for p in _polygons(g) if p.area > 1e-9]
    return shapely.union_all(polys) if polys else shapely.Polygon()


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
         frontages: list[Way] = (), floor_lines=(), town=None, no_pavement=None) -> Streets:
    """roads: drawn road ways (warped, D22); buildings: every building way near the region (owned or not, so
    neighbours cut pavements alike; one whose way names a shop's trade is a shop to `paved_by`'s flags, #147);
    landmark_ways: landmark id -> way ids drawn in its own colour; frontages:
    shops, which the pavement runs up to across a gap under SHOP_GAP_M; so does any building within
    FRONTAGE_GAP_M of the pavement of a main road (MAIN_CLASSES), as along the High Street; floor_lines: the kept
    floor lines the roads were moved onto (floors.stretches): where one leaves no room, no pavement band is drawn
    (`paved` leaves it out; `paved_near`, which shapes the ground and faces doors, keeps it; no_room, #85); town:
    (e, n) -> whether points are in the town (ground.py's cover), where an untagged path is sealed (`paved_by`, #127),
    or None: everywhere; no_pavement: the kept strips where a bank stands on the band (kept_strips, #97), cut as a
    no-room strip is, but not one to the shaping (Streets.no_room, whose cut `levelled` holds, stays #85's)."""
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

    carriage, foot, bands, sidewalk_lines, bodies, main_bands, public, caps = [], [], [], [], {}, [], [], []
    near_roads, sided, foot_ways, foot_lines = [], {}, [], []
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
            foot_ways.append((w, body, width))  # by its surface (#127)
            foot_lines.append((off_decks(w, line), width / 2, "foot"))  # flags are laid along it (#127 step 3)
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
    # from every road the region's map holds, not only those near: a line's ways share one width, and every region
    # its strip reaches holds one of them (test_floors), so neighbours draw the same strip (D22)
    narrow = no_room(floor_lines, {w.id: width_of(w) for w in roads}) if floor_lines else shapely.GeometryCollection()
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
            mine.append((b, side))
        if w.tags.get("junction") in ("roundabout", "circular") and len(mine) == 2:
            mine.remove(min(mine, key=lambda bs: bs[0].area))  # no pavement round the island: the inner band is smaller
        caps += [c for _, side in mine for c in band_caps(line, side, width / 2)]
        sided[w.id] = {side for _, side in mine}
        mine = [b for b, _ in mine]
        bands += mine
        if w.tags.get("highway") in MAIN_CLASSES:
            main_bands += mine
    # #101: round the outside of a bend where two ways meet, the bands carry on (off either way's decks, as they are)
    for fill, wa, wb in bend_fills(sided, {w.id: width / 2 for w, _, width in near_roads},
                                   [w for w, _, _ in near_roads], reach):
        fill = off_decks(wb, off_decks(wa, fill))
        if not fill.is_empty:
            bands.append(fill)

    carriageway = shapely.union_all(carriage) if carriage else shapely.GeometryCollection()
    junction_ways = [w for w, _, _ in near_roads]
    carriageway = _fillet(carriageway, _junctions(junction_ways), FILLET_M, reach, on_decks)
    # #90: paving beside a driveway alone is no pavement (`kerbed`): public footpath 440496148, 2.75 m off driveway
    # 714065396 (harlands 548109/119788), was levelled with it, 0.55 m up, and footway 417724171 then fell 0.98 m in
    # the first 5 m off it. The kerbs are the carriageway's edges less those of what only driveways cover; at a
    # driveway's mouth the road's own edge and its rounded corners stay kerbs. What only driveways cover is taken
    # KERBED_SLIVER_M wider, or the merged carriageway's edge left slivers along them, millimetres wide, each a kerb
    # whose reach kept paving beside the driveway a pavement (4.6 m^2 of footway 445228695, new-town 547388/120192).
    alone = [bodies[w.id] for w, _, _ in near_roads if not kerbed(w)]
    kerbed_near = carriageway
    if alone:
        alone = shapely.union_all(alone)
        rest = [bodies[w.id] for w, _, _ in near_roads if kerbed(w)]
        only = alone.difference(shapely.union_all(rest)) if rest else alone
        kerbed_near = carriageway.difference(only.buffer(KERBED_SLIVER_M, join_style="mitre"))
    built = shapely.union_all([b.polygon() for b in buildings if b.closed and b.polygon().is_valid
                               and b.polygon().intersects(reach)]) if buildings else shapely.GeometryCollection()
    shops_near = [w.polygon() for w in frontages if w.closed and w.polygon().is_valid and w.polygon().intersects(reach)]
    polys = (np.array([b.polygon() for b in buildings if b.closed and b.polygon().is_valid], dtype=object)
             if buildings else np.empty(0, dtype=object))

    def surfaced(bands_, main_, keep_out=None):
        """The paved surface of these bands and every path, with the frontage gaps paved (below; none in
        `keep_out`), less the carriageway and the buildings; and those gaps' fill."""
        paved_ = shapely.union_all(bands_ + foot) if (bands_ or foot) else shapely.GeometryCollection()
        fill = shapely.GeometryCollection()
        fronts = list(shops_near)
        if main_ and len(polys):
            fronts += list(polys[shapely.dwithin(polys, shapely.union_all(main_), FRONTAGE_GAP_M)])
        if fronts and not paved_.is_empty:
            # Shops, and buildings close to a main road, front onto the pavement: pave a gap under SHOP_GAP_M between
            # the two (a closing of pavement + frontages), not a grass strip a town centre does not have. Kept near
            # both, so a yard between two buildings behind the street stays as it is.
            shops = shapely.union_all(fronts)
            local = shapely.union_all([paved_.intersection(shops.buffer(1.5 * SHOP_GAP_M)), shops])
            r = SHOP_GAP_M / 2
            closed = local.buffer(r, join_style="mitre").buffer(-r, join_style="mitre")
            fill = closed.difference(local).intersection(shops.buffer(SHOP_GAP_M)).intersection(
                paved_.buffer(SHOP_GAP_M))
            if keep_out is not None:
                fill = fill.difference(keep_out)
            paved_ = shapely.union_all([paved_, fill])
        return paved_.difference(carriageway).difference(built), fill  # a path under a bridge stays, on the ground

    paved, fills = surfaced(bands, main_bands)
    # #85: no band is drawn where a sunken lane's floor leaves no room for it, nor a frontage gap paved up to one
    # (a path crossing there still is); the ground is shaped for the bands all the same (paved_near), so the
    # carriageway's edge stays cut out of the bank. So too on a kept strip where a bank stands on the band (#97)
    drawn, drawn_bands = paved, bands
    cut = narrow
    if no_pavement is not None and not no_pavement.is_empty:
        cut = shapely.union_all([narrow, no_pavement])
    if not cut.is_empty and any(b.intersects(cut) for b in bands):
        drawn_bands = [b.difference(cut) for b in bands]
        drawn, fills = surfaced(drawn_bands, [b.difference(cut) for b in main_bands], cut)

    # #89: where a band ends with nothing past it (its own square end, a no-room strip's), it ramps down to the road
    cuts = caps + ([cut.boundary] if not cut.is_empty else [])
    ends = band_ends(drawn, carriageway, cuts)
    if not ends.is_empty:  # whole (a chord keeps its direction), those ENDS_REACH_M past the edge: all a ramp, and
        # grading behind one (`graded`), at a vertex on a seam can read, so both neighbours shape and draw it alike
        near = [g for g in shapely.get_parts(ends) if g.intersects(bbox.buffer(ENDS_REACH_M, join_style="mitre"))]
        ends = shapely.MultiLineString(near) if near else shapely.GeometryCollection()
    lines = [(off_decks(w, line), width / 2, "road") for w, line, width in near_roads]
    out = Streets(carriageway=None, decks=list(decks), roads_near=carriageway, paved_near=paved, drawn_near=drawn,
                  public_near=shapely.union_all(public) if public else shapely.GeometryCollection(),
                  centrelines=[c for c, _, _ in lines if not c.is_empty],
                  no_room=narrow, band_ends=ends, kerbed_near=kerbed_near,
                  guides=[g for g in lines + foot_lines if not g[0].is_empty],
                  ways=[(w, g[0], width) for (w, _, width), g in zip(near_roads, lines) if not g[0].is_empty])
    for lid, ids in (landmark_ways or {}).items():
        mine = [bodies[i] for i in ids if i in bodies]
        if not mine:
            continue
        lg = carriageway.intersection(shapely.union_all(mine))
        carriageway = carriageway.difference(lg)
        out.landmarks[lid] = lg.intersection(bbox)
    out.carriageway = carriageway.intersection(bbox)
    out.paved = drawn.intersection(bbox)
    # #147: a building whose own way names a shop's trade (an amenity of SHOP_AMENITIES, as a shop point inside it
    # would) is a shop to the flags too. `meshes.is_shop` reads `shop` and such an amenity on the way (#148), so build
    # gives these as frontages anyway; this keeps them shops for a caller that does not
    trades = [b.polygon() for b in buildings if b.closed and b.tags.get("amenity") in SHOP_AMENITIES
              and meshes.has_windows(b) and b.polygon().is_valid and b.polygon().intersects(reach)]
    out.paved_by = paved_by(drawn.intersection(bbox.buffer(PIECES_REACH_M, join_style="mitre")), foot_ways,
                            drawn_bands, fills, shops_near + trades, town, clip=bbox)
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


def _cdt(poly) -> tuple[np.ndarray, np.ndarray]:
    """A polygon's constrained Delaunay triangulation: every vertex kept, none added. Where a vertex lies nearly in
    line with its neighbours, earcut clips the ear across it, a triangle under a millimetre wide that sliver_free
    drops, leaving a slit in the drawn top; this one joins the vertex to one across the polygon instead (#145)."""
    tris = shapely.get_parts(shapely.constrained_delaunay_triangles(poly))
    corners = shapely.get_coordinates(tris).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    verts, inverse = np.unique(corners, axis=0, return_inverse=True)
    return verts, inverse.reshape(-1, 3)


def _cell_triangles(region: Region, j0: int, j1: int, i0: int, i1: int):
    """The terrain mesh's triangles for cells [j0, j1) east x [i0, i1) north: (k, 3, 2) BNG, split on the
    SW-NE diagonal exactly as meshes.terrain_mesh / TerrainSurface.sample."""
    s = region.mesh_spacing_m
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
    e0, n0 = region.min_e + jj.ravel() * s, region.min_n + ii.ravel() * s
    a = np.column_stack([e0, n0])
    b, c, d = a + [s, 0], a + [0, s], a + [s, s]
    return np.concatenate([np.stack([a, b, d], axis=1), np.stack([a, d, c], axis=1)])


def conform(geom, region: Region, cdt: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Triangulate a (Multi)Polygon so that every triangle lies inside one terrain triangle, each part by earcut or,
    with `cdt`, constrained Delaunay (_cdt: what the street tops draw, #145).
    Returns (verts (k, 2) BNG, faces (m, 3)), faces counter-clockwise seen from above."""
    triangulate = _cdt if cdt else _earcut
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
                        v, f = triangulate(p)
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


def kerbside_cap(verts: np.ndarray, kerb, ground, kerbs=None) -> np.ndarray:
    """_kerb_cap, when `kerbs` (Streets.kerbed_near) is given only at the vertices within KERB_REACH_M of it: paving
    beside a driveway alone (#90) is a path, not graded down to a cap, and lies on its ground. Where every carriageway
    is kerbed this is _kerb_cap exactly (it caps nothing further from `kerb`)."""
    cap = _kerb_cap(verts, kerb, ground)
    if kerbs is not None and len(verts):
        shapely.prepare(kerbs)
        cap[~shapely.dwithin(kerbs, shapely.points(np.asarray(verts)[:, :2]), KERB_REACH_M)] = np.inf
    return cap


GRADE_MAX_M = 1.0               # the ground under and behind a pavement is lowered at most this much (#40, D58)
VERGE_M = LIFT_PAVED_M - 0.05   # ...behind its back edge, to this far over the pavement's ground: grass to its top
SHOW_M = 0.05                   # ...or only as far as keeps the ground this far under the pavement's top (D61)
PATH_SLOPE_MAX = 1.0            # grading leaves no path steeper than this (rise over run) or than it was (#65, D61)
PATH_ROUNDS = 8                 # ...in at most this many rounds: 8 triangles reach 23 m, inside REACH_M
MIN_HOLD_M2 = 1e-4              # a terrain triangle holds a surface if they share more than this (not just an edge)


def pavements(streets: Streets):
    """The paving beside a kerb, as far past the region's edge as a neighbour sees it: within KERB_REACH_M of a
    carriageway, where a pavement rises from its kerb no faster than PAVEMENT_CROSSFALL (D52); not of one only a
    driveway covers (Streets.kerbed_near, #90)."""
    kerbs = streets.kerbed_near if streets.kerbed_near is not None else streets.roads_near
    if streets.paved_near is None or streets.paved_near.is_empty or kerbs is None or kerbs.is_empty:
        return shapely.GeometryCollection()
    return streets.paved_near.intersection(kerbs.buffer(KERB_REACH_M - 0.01, quad_segs=4))


def _grid_triangles(grid, i0: int, i1: int, j0: int, j1: int) -> np.ndarray:
    """The terrain triangles of `grid`'s cells [i0, i1) north x [j0, j1) east, split on the SW-NE diagonal as
    meshes.TerrainSurface.sample: their corners as (row, column), (k, 3, 2); cell (i, j)'s south-east triangle is
    number (i - i0) * (j1 - j0) + j - j0, its north-west one that plus the number of cells."""
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1))
    a = np.column_stack([ii.ravel(), jj.ravel()])
    b, c, d = a + [0, 1], a + [1, 0], a + [1, 1]
    return np.concatenate([np.stack([a, b, d], axis=1), np.stack([a, d, c], axis=1)])


def _held(geom, tri: np.ndarray, s: float) -> np.ndarray:
    """Each triangle's (k, 3, 2 BNG) part of polygonal `geom` (None where it holds none), cut tile by tile as
    `conform` cuts a surface, so no triangle is cut against the whole of a town's streets."""
    out = np.full(len(tri), None, dtype=object)
    if geom is None or geom.is_empty or not len(tri):
        return out
    keys, inverse = np.unique(np.floor(tri.min(axis=1) / (TILE_CELLS * s)).astype(np.int64), axis=0,
                              return_inverse=True)
    inverse = inverse.ravel()
    order = np.argsort(inverse, kind="stable")
    bounds = np.searchsorted(inverse[order], np.arange(len(keys) + 1))
    polys = shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))
    for k in range(len(keys)):
        idx = order[bounds[k]:bounds[k + 1]]
        (x0, y0), (x1, y1) = tri[idx].min(axis=(0, 1)), tri[idx].max(axis=(0, 1))
        part = _polygons(geom.intersection(box(x0, y0, x1, y1)))
        if not part:
            continue
        cut = shapely.intersection(polys[idx], shapely.MultiPolygon(part))
        keep = shapely.area(cut) > MIN_HOLD_M2
        out[idx[keep]] = cut[keep]
    return out


LEVEL_MAX_M = 1.0               # a street's ground moves at most this much, up or down, to lie level across (#19, D66)
# ...but on open ground it is cut down by up to this much (#75): a bank more than 1 m over the street within its
# triangles held a corner of them up, and the road's edge, the kerb and the pavement tilted up to it on the 2 m grid
# (Eastbourne Road N 547994/119807: the kerb swinging 0.05-0.48 m). Not against a building or water (`walls`,
# `spare`), nor in a sunken lane with no room for its pavements (`Streets.no_room`, #85), whose banks stay as D78 left
# them: a deep cut there is a notch in a bank no pavement runs along (D58).
LEVEL_CUT_MAX_M = 2.5
HOLD_M = 5.7     # ...nor within this of them (two cells and their diagonal): a corner cut deep beside one held up
                 # tilted the kerb between them (the Framfield Road terrace: 0.12 -> 0.71 m)
TAPER_M = 4.0    # ...and past that, or a cell past a no-room strip, the cut's limit grows to its full depth over this:
                 # a limit that jumped from 1 to 2.5 m within a cell set a kerb swinging there (Snatts Road: 0.34 m)
LEVEL_BLEND_M = 4.0             # ...to a blend of the centrelines no further than this past the nearest (junctions)
BANK_SLOPE = 0.7                # the open ground round what levelling and grading moved follows it no steeper than this
BANK_ROUNDS = 3                 # ...this many cells out
# Levelling and the banks leave no path steeper than SHAPE_PATH_SLOPE (1:2), or than it was; D61's own grading keeps
# PATH_SLOPE_MAX (1:1, the owner's call). At 1:1, 371 m^2 of paths ramped past 1:2 to meet a levelled street, at 1:2
# 98 (D61 alone: 76), for 43 m^2 more paving under the ground.
SHAPE_PATH_SLOPE = 0.5
# The ground against a building's wall rises at most this much (#73, D74): uncapped (LEVEL_MAX_M), a new-town house
# lost its front door; at 0.5 m every door stays, and the pavements keep most of what rising against the wall gains.
WALL_RISE_M = 0.5


def _segments(lines) -> tuple[np.ndarray, np.ndarray]:
    """((k, 2, 2) every segment of these (Multi)LineStrings (and collections holding them), (k,) which line each is
    of)."""
    segs, ids = [], []
    for i, g in enumerate(lines):
        for p in shapely.get_parts(g):
            for q in shapely.get_parts(p) if p.geom_type in ("LineString", "MultiLineString") else []:
                c = np.asarray(q.coords)[:, :2]
                if len(c) > 1:
                    segs.append(np.stack([c[:-1], c[1:]], axis=1))
                    ids.append(np.full(len(c) - 1, i))
    if not segs:
        return np.empty((0, 2, 2)), np.empty(0, int)
    return np.concatenate(segs), np.concatenate(ids)


def _star(corners: np.ndarray, i0: int, i1: int, j0: int, j1: int) -> np.ndarray:
    """(k, 6): the six triangles (_grid_triangles' numbers for the window [i0, i1) x [j0, j1)) round each corner (row,
    column): cell (i, j)'s two, (i, j - 1)'s south-east one, (i - 1, j)'s north-west one and (i - 1, j - 1)'s two; -1
    where that cell is outside the window."""
    w, cells = j1 - j0, (i1 - i0) * (j1 - j0)
    ci = corners[:, :1] - i0 + np.array([0, 0, 0, -1, -1, -1])
    cj = corners[:, 1:] - j0 + np.array([0, 0, -1, 0, -1, -1])
    return np.where((ci < 0) | (ci >= i1 - i0) | (cj < 0) | (cj >= w), -1,
                    ci * w + cj + np.array([0, cells, 0, cells, 0, cells]))


def _street_level(grid, pts: np.ndarray, segs: np.ndarray, ids: np.ndarray) -> np.ndarray:
    """The street's level at each point: the ground (`grid`) at the nearest point of each centreline no more than
    LEVEL_BLEND_M further from it than the nearest one, weighted from 1 at the nearest down to 0 at that distance. On
    one road that is the ground at the nearest point of its centreline; where two meet, it passes smoothly from one to
    the other, as their centrelines meet at the same height."""
    tree = shapely.STRtree(shapely.linestrings(segs))
    p = shapely.points(pts)
    first = shapely.distance(p, tree.geometries[tree.query_nearest(p, all_matches=False)[1]])
    pv, ps = tree.query(p, predicate="dwithin", distance=first + LEVEL_BLEND_M)
    a, b = segs[ps, 0], segs[ps, 1]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", pts[pv] - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12), 0, 1)
    k = a + t[:, None] * ab
    d = np.hypot(*(pts[pv] - k).T)
    order = np.lexsort((d, ids[ps], pv))  # each point's nearest stretch of each centreline
    keep = order[np.r_[True, (np.diff(pv[order]) != 0) | (np.diff(ids[ps][order]) != 0)]]
    w = np.clip(1 - (d[keep] - first[pv[keep]]) / LEVEL_BLEND_M, 0, 1)
    h = np.asarray(grid.sample(k[keep, 0], k[keep, 1]), float)
    num, den = np.zeros(len(pts)), np.zeros(len(pts))
    np.add.at(num, pv[keep], w * h)
    np.add.at(den, pv[keep], w)
    return num / den


def levelled(grid, streets: Streets, world=None, spare=None, walls=None) -> np.ndarray:
    """The heights of `grid` (meshes.TerrainSurface: the region's grid carried on past its edge) with every street
    level across (#19). Each corner of a terrain triangle that holds carriageway, or pavement beside it (`pavements`),
    goes to the street's level there (_street_level: the ground at the nearest point of its centreline,
    Streets.centrelines), by at most LEVEL_MAX_M up or down (on open ground down by LEVEL_CUT_MAX_M: _cut_limit, #75):
    the street is then level across, kerb to kerb and to the back of its pavements, and still climbs along the road
    as its centreline does. The triangles round it take up the
    difference: a cut bank on the high side, a fill on the low one. A road's edge lay on the 2 m grid's bank wherever
    OSM draws the road off the LIDAR's flat strip, or wider than it is: 7,420 m^2 of carriageway was steeper than
    15 deg, up to 51 deg (Belmont Road, Eastbourne Road, Rocks Road), 92 % of it across the road.
    With `world` (the world's regions, a polygon), a vertex not inside it stays where it is (as in `graded`); with
    `spare` (build.py: `under` a building, and `spared` by water or a deck), a vertex is not raised: a fill under a
    house buried it, one beside a stream raised its water. With `walls` (build.py: the other corners of the triangles
    that hold a building), a vertex rises by at most WALL_RISE_M: the ground may rise against a house's wall, so the
    pavement in front of it stays level with the road (#73), but not so far that the house loses its front door,
    whose sill stands on the highest ground across it (meshes.door_ground). Both regions at a seam level its vertices
    alike: from the same centrelines, ground, buildings and water."""
    Z = np.array(grid.Z, dtype=float, copy=True)
    roads, (segs, ids) = streets.roads_near, _segments(streets.centrelines)
    if roads is None or roads.is_empty or not len(segs):
        return Z
    s = grid.spacing
    rows, cols = Z.shape
    x0, y0, x1, y1 = roads.bounds
    j0, j1 = max(int(np.floor((x0 - grid.es[0]) / s)) - 2, 0), min(int(np.ceil((x1 - grid.es[0]) / s)) + 2, cols - 1)
    i0, i1 = max(int(np.floor((y0 - grid.ns[0]) / s)) - 2, 0), min(int(np.ceil((y1 - grid.ns[0]) / s)) + 2, rows - 1)
    if j1 <= j0 or i1 <= i0:
        return Z
    rc = _grid_triangles(grid, i0, i1, j0, j1)
    tri = np.stack([grid.es[rc[..., 1]], grid.ns[rc[..., 0]]], axis=-1)
    tree = shapely.STRtree(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))
    walk = pavements(streets)
    held = []
    for g in (roads, walk):
        if g.is_empty:
            continue
        near = np.unique(tree.query(np.array(_polygons(g), dtype=object), predicate="intersects")[1])
        held.append(near[shapely.is_geometry(_held(g, tri[near], s))])
    near = np.unique(np.concatenate(held)) if held else np.empty(0, int)
    if not len(near):
        return Z
    corners = np.unique(rc[near].reshape(-1, 2), axis=0)
    pts = np.column_stack([grid.es[corners[:, 1]], grid.ns[corners[:, 0]]])
    if world is not None:
        inside = shapely.contains_xy(world, pts[:, 0], pts[:, 1])
        corners, pts = corners[inside], pts[inside]
    r, c = corners[:, 0], corners[:, 1]
    z = Z[r, c]
    rise = np.clip(_street_level(grid, pts, segs, ids) - z, -_cut_limit(grid, streets, pts, r, c, spare, walls),
                   LEVEL_MAX_M)
    if walls is not None:
        rise = np.where(walls[r, c], np.minimum(rise, WALL_RISE_M), rise)
    if spare is not None:
        rise = np.where(spare[r, c], np.minimum(rise, 0.0), rise)
    Z[r, c] = z + rise
    if streets.paved_near is not None and not streets.paved_near.is_empty:
        star = _star(corners, i0, i1, j0, j1)
        tids = np.unique(star[star >= 0])
        paths = shapely.is_geometry(_held(_paths(streets, walk), tri[tids], s))
        if paths.any():
            Z = _no_steeper(Z, grid.Z, rc[tids[paths]], tids[paths] >= (i1 - i0) * (j1 - j0), s, SHAPE_PATH_SLOPE)
    return Z


def spared(grid, geom) -> np.ndarray:
    """(rows, cols) of `grid`: True at each corner of a terrain triangle that holds part of polygonal `geom`."""
    out = np.zeros(grid.Z.shape, bool)
    if geom is None or geom.is_empty:
        return out
    s = grid.spacing
    rows, cols = out.shape
    x0, y0, x1, y1 = geom.bounds
    j0, j1 = max(int(np.floor((x0 - grid.es[0]) / s)), 0), min(int(np.ceil((x1 - grid.es[0]) / s)), cols - 1)
    i0, i1 = max(int(np.floor((y0 - grid.ns[0]) / s)), 0), min(int(np.ceil((y1 - grid.ns[0]) / s)), rows - 1)
    if j1 <= j0 or i1 <= i0:
        return out
    rc = _grid_triangles(grid, i0, i1, j0, j1)
    tri = np.stack([grid.es[rc[..., 1]], grid.ns[rc[..., 0]]], axis=-1)
    near = np.unique(shapely.STRtree(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))).query(
        np.array(_polygons(geom), dtype=object), predicate="intersects")[1])
    near = near[shapely.is_geometry(_held(geom, tri[near], s))]
    out[rc[near][..., 0].ravel(), rc[near][..., 1].ravel()] = True
    return out


def under(grid, geom) -> np.ndarray:
    """(rows, cols) of `grid`: True at each vertex inside polygonal `geom` (a building's footprint). Unlike `spared`,
    the corners of a triangle that only holds part of it are left out: the ground may rise against a building's wall,
    never under it (#73). A street levelled against a house front, its corners held, fell to the house: harlands
    547890/120506's pavement lay 0.81 m under the road (D66)."""
    out = np.zeros(grid.Z.shape, bool)
    if geom is None or geom.is_empty:
        return out
    E, N = np.meshgrid(grid.es, grid.ns)
    x0, y0, x1, y1 = geom.bounds
    box_ = (E >= x0) & (E <= x1) & (N >= y0) & (N <= y1)
    out[box_] = shapely.contains_xy(geom, E[box_], N[box_])
    return out


def shape(grid, streets: Streets, world=None, spare=None, walls=None) -> tuple[np.ndarray, np.ndarray]:
    """(each street levelled across, and the ground as drawn) on `grid` (the region's grid carried on past its edge,
    as it was): `levelled`; then `graded` (D58, D61), the pavements' kerbs reading the levelled ground; then `banked`.
    spare: the vertices that may not be raised; walls: those that may rise by at most WALL_RISE_M (`levelled`)."""
    level = levelled(grid, streets, world, spare, walls)
    kerb = copy.copy(grid)
    kerb.Z = level
    return level, banked(graded(kerb, streets, kerb, world), grid, streets, world, spare, walls)


def _cut_limit(grid, streets: Streets, pts: np.ndarray, r: np.ndarray, c: np.ndarray, spare=None,
               walls=None) -> np.ndarray:
    """How far levelling may cut each corner (r, c) at `pts` down (#75): LEVEL_CUT_MAX_M on open ground; LEVEL_MAX_M
    within HOLD_M of a corner in `walls` or `spare` (a building's, water's or a deck's triangles) and within a cell of a
    sunken lane with no room for its pavements (Streets.no_room); growing from one to the other over TAPER_M."""
    if LEVEL_CUT_MAX_M <= LEVEL_MAX_M:
        return np.full(len(pts), LEVEL_MAX_M)
    share = np.ones(len(pts))
    held = np.zeros(grid.Z.shape, bool)
    for flags in (walls, spare):
        if flags is not None:
            held |= flags
    if held.any():
        dist = ndimage.distance_transform_edt(~held) * grid.spacing  # metres to the nearest held vertex
        share = np.minimum(share, np.clip((dist[r, c] - HOLD_M) / TAPER_M, 0, 1))
    if streets.no_room is not None and not streets.no_room.is_empty:
        d = shapely.distance(streets.no_room, shapely.points(pts))
        share = np.minimum(share, np.clip((d - grid.spacing * np.sqrt(2)) / TAPER_M, 0, 1))
    return LEVEL_MAX_M + (LEVEL_CUT_MAX_M - LEVEL_MAX_M) * share


def banked(Z: np.ndarray, grid, streets: Streets, world=None, spare=None, walls=None) -> np.ndarray:
    """Heights Z of `grid` (levelled and graded from grid.Z: `levelled`, `graded`) with the open ground round what they
    moved following it, BANK_ROUNDS cells out: no mesh edge from a moved vertex is steeper than BANK_SLOPE, or than it
    was, as far as two neighbours that pull apart allow (then halfway between). Levelling a street on a slope cuts its
    high side and fills its low one by up to LEVEL_CUT_MAX_M and LEVEL_MAX_M, and grading cuts up to GRADE_MAX_M more
    behind a pavement;
    within one 2 m cell that drew 4,400 m^2 of new terrain steeper than 45 deg in the eight regions (D58 and D61 alone:
    886 m^2). A vertex moves at most as far as the neighbour it follows. No corner of a terrain triangle that holds
    carriageway or a pavement beside it moves, nor a vertex not inside `world`; none in `spare` rises, and none in
    `walls` more than WALL_RISE_M over the ground as it was (`levelled`): the street keeps its level, the world's edge
    its height, a house's footprint and the water theirs. A path follows too,
    but no triangle that holds one ends up steeper than SHAPE_PATH_SLOPE or than it was before (_no_steeper, as D61):
    kept still, the corners of a paved patch behind a pavement left a crease where the bank behind it met it
    (nursery-lane 547548, 119631)."""
    Z0 = grid.Z
    s = grid.spacing
    rows, cols = Z.shape
    keep = np.zeros(Z.shape, bool)
    moved = np.argwhere(np.abs(Z - Z0) > 1e-9)
    if not len(moved):
        return Z
    pad = BANK_ROUNDS + 2
    i0, j0 = max(int(moved[:, 0].min()) - pad, 0), max(int(moved[:, 1].min()) - pad, 0)
    i1, j1 = min(int(moved[:, 0].max()) + pad, rows - 1), min(int(moved[:, 1].max()) + pad, cols - 1)
    rc = _grid_triangles(grid, i0, i1, j0, j1)
    tri = np.stack([grid.es[rc[..., 1]], grid.ns[rc[..., 0]]], axis=-1)
    tree = shapely.STRtree(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1)))
    walk = pavements(streets)
    paths = np.empty(0, int)
    for g, kept in ((streets.roads_near, True), (walk, True), (_paths(streets, walk), False)):
        if g is None or g.is_empty:
            continue
        near = np.unique(tree.query(np.array(_polygons(g), dtype=object), predicate="intersects")[1])
        near = near[shapely.is_geometry(_held(g, tri[near], s))]
        if kept:
            keep[rc[near][..., 0].ravel(), rc[near][..., 1].ravel()] = True
        else:
            paths = near
    if world is not None:
        E, N = np.meshgrid(grid.es, grid.ns)
        keep |= ~shapely.contains_xy(world, E, N)
    Z1, Z = Z, Z.copy()
    for _ in range(BANK_ROUNDS):
        moved = np.abs(Z - Z0) > 1e-9
        lo, hi = np.full(Z.shape, -np.inf), np.full(Z.shape, np.inf)
        # each vertex v and its neighbour u = v + (di, dj) along the mesh's edges (cells split SW-NE)
        for di, dj in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1)):
            vs = (slice(max(-di, 0), rows - max(di, 0)), slice(max(-dj, 0), cols - max(dj, 0)))
            us = (slice(max(di, 0), rows - max(-di, 0)), slice(max(dj, 0), cols - max(-dj, 0)))
            rise = np.maximum(BANK_SLOPE * s * np.hypot(di, dj), np.abs(Z0[vs] - Z0[us]))
            m = moved[us]
            lo[vs] = np.where(m, np.maximum(lo[vs], Z[us] - rise), lo[vs])
            hi[vs] = np.where(m, np.minimum(hi[vs], Z[us] + rise), hi[vs])
        torn = lo > hi  # two neighbours pull apart: halfway between
        new = np.clip(Z, lo, hi)
        new[torn] = (lo[torn] + hi[torn]) / 2
        if walls is not None:
            new = np.where(walls, np.minimum(new, np.maximum(Z1, Z0 + WALL_RISE_M)), new)
        if spare is not None:
            new = np.where(spare, np.minimum(new, Z1), new)
        Z = np.where(keep, Z, new)
    if len(paths):  # a path follows too, no steeper than SHAPE_PATH_SLOPE or than it was (D61)
        Z = _no_steeper(Z, Z1, rc[paths], paths >= (i1 - i0) * (j1 - j0), s, SHAPE_PATH_SLOPE)
    return Z


def _paths(streets: Streets, walk):
    """The paving that is not beside a kerb: paths, and paving further than KERB_REACH_M from a carriageway."""
    if streets.paved_near is None or streets.paved_near.is_empty:
        return shapely.GeometryCollection()
    return streets.paved_near.difference(walk)


def graded(grid, streets: Streets, kerb_ground, world=None) -> np.ndarray:
    """The heights of `grid` (meshes.TerrainSurface: the region's grid carried on past its edge) with the ground under
    and just behind every pavement beside a kerb (`pavements`) lowered, by at most GRADE_MAX_M, so that no bank the 2 m
    grid draws covers it (#40, D58). D52 let the bank cover the pavement instead: its edge then zigzagged across the
    paving along the terrain's triangles (Rocks Road), and 8,760 m^2 of paving lay under the ground, up to 2.75 m
    (Snatts Road). Each corner of a terrain triangle that holds such a pavement goes down to the pavement's ground
    there (_kerb_cap, from the ungraded `kerb_ground`), or, behind its back edge, towards VERGE_M over that ground at
    the nearest point of the pavement, only as far as the pavement in its triangles needs (_just_enough). What else
    is drawn on these triangles keeps its shape (#65, D61):
    - a corner in a carriageway stays where it is, and one of a triangle that holds carriageway goes no lower than
      that carriageway's lowest point in it was: a road's edge the bank tilted up is levelled, none sags below it;
    - no triangle that holds other paving (a path, or paving further than KERB_REACH_M from a carriageway) ends up
      steeper than PATH_SLOPE_MAX or than it was (_no_steeper);
    - with `world` (the world's regions, a polygon), a vertex not inside it stays where it is: the world's outer edge
      and the ground past it, which the surround (D41) meets at the ungraded heights.
    Both regions at a seam grade its vertices alike: from the same streets and the same ungraded ground."""
    Z = np.array(grid.Z, dtype=float, copy=True)
    walk = pavements(streets)
    if walk.is_empty:
        return Z
    s = grid.spacing
    rows, cols = Z.shape
    x0, y0, x1, y1 = walk.bounds
    # one cell more all round, so every triangle round a corner of one that holds the pavement is in the window
    j0, j1 = max(int(np.floor((x0 - grid.es[0]) / s)) - 1, 0), min(int(np.ceil((x1 - grid.es[0]) / s)) + 1, cols - 1)
    i0, i1 = max(int(np.floor((y0 - grid.ns[0]) / s)) - 1, 0), min(int(np.ceil((y1 - grid.ns[0]) / s)) + 1, rows - 1)
    if j1 <= j0 or i1 <= i0:
        return Z
    rc = _grid_triangles(grid, i0, i1, j0, j1)
    tri = np.stack([grid.es[rc[..., 1]], grid.ns[rc[..., 0]]], axis=-1)
    near = np.unique(shapely.STRtree(shapely.polygons(np.concatenate([tri, tri[:, :1]], axis=1))).query(
        np.array(_polygons(walk), dtype=object), predicate="intersects")[1])
    pieces = _held(walk, tri[near], s)
    near, pieces = near[shapely.is_geometry(pieces)], pieces[shapely.is_geometry(pieces)]
    if not len(near):
        return Z
    corners = np.unique(rc[near].reshape(-1, 2), axis=0)
    e, n = grid.es[corners[:, 1]], grid.ns[corners[:, 0]]
    free = ~shapely.contains_xy(streets.roads_near, e, n)  # a carriageway's own ground stays as it is
    if world is not None:
        free &= shapely.contains_xy(world, e, n)
    corners = corners[free]
    # The six triangles round each corner (i, j): cell (i, j)'s two, (i, j - 1)'s south-east one, (i - 1, j)'s
    # north-west one and (i - 1, j - 1)'s two; -1 where that cell is outside the window.
    w, cells = j1 - j0, (i1 - i0) * (j1 - j0)
    ci = corners[:, :1] - i0 + np.array([0, 0, 0, -1, -1, -1])
    cj = corners[:, 1:] - j0 + np.array([0, 0, -1, 0, -1, -1])
    star = np.where((ci < 0) | (ci >= i1 - i0) | (cj < 0) | (cj >= w), -1,
                    ci * w + cj + np.array([0, cells, 0, cells, 0, cells]))
    ids = np.unique(star[star >= 0])
    road = _held(streets.roads_near, tri[ids], s)
    floor = np.full(len(ids), -np.inf)
    holds = np.flatnonzero(shapely.is_geometry(road))
    if len(holds):
        xy, which = shapely.get_coordinates(road[holds], return_index=True)
        low = np.full(len(holds), np.inf)
        np.minimum.at(low, which, grid.sample(xy[:, 0], xy[:, 1]))  # linear in the triangle: lowest at a vertex
        floor[holds] = low  # the carriageway's lowest point in the triangle, as it was
    least = np.where(star >= 0, floor[np.searchsorted(ids, np.maximum(star, 0))], -np.inf).max(axis=1)
    pts = np.column_stack([grid.es[corners[:, 1]], grid.ns[corners[:, 0]]])
    # Where each corner reads the pavement's ground: at itself, or behind the back edge at the nearest point of it.
    at, over = pts.copy(), np.zeros(len(pts))
    behind = np.flatnonzero(~shapely.contains_xy(walk, pts[:, 0], pts[:, 1]))
    if len(behind):
        rings = [r for p in _polygons(walk) for r in [p.exterior, *p.interiors]]
        segs = np.concatenate([np.stack([np.asarray(r.coords)[:-1], np.asarray(r.coords)[1:]], axis=1) for r in rings])
        (vi, si) = shapely.STRtree(shapely.linestrings(segs)).query_nearest(shapely.points(pts[behind]),
                                                                           all_matches=False)
        a, b = segs[si, 0], segs[si, 1]
        ab = b - a
        t = np.clip(np.einsum("ij,ij->i", pts[behind][vi] - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12),
                    0, 1)
        at[behind[vi]] = a + t[:, None] * ab
        # VERGE_M over the pavement's ground; at a ramped end (#89) the same share of it as the ramp keeps of its lift:
        # at the end, the grass at the pavement's ground, as beside a road's edge
        over[behind[vi]] = VERGE_M * _ramp_share(at[behind[vi]], streets.band_ends)
    z = Z[corners[:, 0], corners[:, 1]]
    target = _kerb_cap(at, streets.roads_near, kerb_ground) + over
    Z[corners[:, 0], corners[:, 1]] = np.minimum(z, np.maximum.reduce([target, z - GRADE_MAX_M, least]))
    if len(behind):
        Z = _just_enough(Z, grid.Z, corners[behind], rc[near], tri[near], pieces, streets.roads_near, kerb_ground,
                         streets.band_ends)
    paths = shapely.is_geometry(_held(streets.paved_near.difference(walk), tri[ids], s))
    if paths.any():
        Z = _no_steeper(Z, grid.Z, rc[ids[paths]], ids[paths] >= cells, s, PATH_SLOPE_MAX)
    return Z


def _just_enough(Z, Z0, behind, rc, tri, pieces, roads, kerb_ground, ends=None):
    """Z with the corners `behind` the pavement's back edge ((k, 2) rows and columns, lowered fully in Z from Z0)
    lowered only as far as the pavement in their triangles needs: in each triangle (corners rc (t, 3, 2), BNG tri,
    the pavement's part of it `pieces`), they are lowered by one share of their full lowering, the least that keeps
    the ground SHOW_M under the pavement's top at every vertex of that part (where it lies under its kerb's cap;
    elsewhere the pavement lies on the ground). A corner takes the largest share any of its triangles needs. The
    ground is linear in a triangle and so is the pavement between its vertices, so this holds all over it. Within a
    ramp (`ends`, Streets.band_ends, #89) the allowance over the cap shrinks with the ramp's lift (_ramp_share): at an
    end the ground may reach the pavement's ground, which the ramp's top stands LIFT_CARRIAGEWAY_M over."""
    var = np.zeros(Z.shape, bool)
    var[behind[:, 0], behind[:, 1]] = True
    xy, which = shapely.get_coordinates(pieces, return_index=True)
    a, b, c = tri[which, 0], tri[which, 1], tri[which, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    w1 = ((xy[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (xy[:, 1] - a[:, 1])) / det
    w2 = ((b[:, 0] - a[:, 0]) * (xy[:, 1] - a[:, 1]) - (xy[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / det
    wts = np.clip(np.column_stack([1 - w1 - w2, w1, w2]), 0, 1)
    r, k = rc[which][..., 0], rc[which][..., 1]
    v = var[r, k]
    start = (wts * np.where(v, Z0[r, k], Z[r, k])).sum(axis=1)  # the ground with none of their lowering
    span = (wts * np.where(v, Z0[r, k] - Z[r, k], 0.0)).sum(axis=1)  # ...less this with all of it
    room = _kerb_cap(xy, roads, kerb_ground) + (LIFT_PAVED_M - SHOW_M) * _ramp_share(xy, ends)  # inf past the
    # kerb's reach: no need
    need = np.where(span > 1e-9, (start - room) / np.maximum(span, 1e-9), 0.0)  # no weight there: no help either
    share = np.zeros(len(tri))
    np.maximum.at(share, which, np.clip(np.nan_to_num(need, nan=0.0, posinf=1.0, neginf=0.0), 0, 1))
    take = np.zeros(Z.shape)
    np.maximum.at(take, (rc[..., 0].ravel(), rc[..., 1].ravel()), np.repeat(share, 3))
    return np.where(var, Z0 - take * (Z0 - Z), Z)


def _gradients(Z: np.ndarray, rc: np.ndarray, upper: np.ndarray, s: float) -> np.ndarray:
    """(k, 2) east and north gradients of the terrain triangles with corners rc (k, 3, 2 as _grid_triangles)."""
    z = Z[rc[..., 0], rc[..., 1]]
    gx = np.where(upper, z[:, 1] - z[:, 2], z[:, 1] - z[:, 0]) / s
    gy = np.where(upper, z[:, 2] - z[:, 0], z[:, 2] - z[:, 1]) / s
    return np.column_stack([gx, gy])


def _no_steeper(Z, Z0, rc, upper, s, limit, rounds: int = PATH_ROUNDS):
    """Z with the corners of the triangles rc lowered less, so that none is steeper than it was at Z0 or than `limit`
    (a slope, rise over run). Each round, every triangle still too steep takes back the same share of its corners'
    lowering, the least that brings it within; in the last two rounds, all of it. A corner changes only if it is a
    corner of a triangle that changed the round before, so after at most `rounds` rounds each vertex depends only on
    triangles within that many of it: both regions at a seam see them (PATH_ROUNDS) and grade it alike."""
    Z = Z.copy()
    g0 = _gradients(Z0, rc, upper, s)
    lim2 = np.maximum((g0 ** 2).sum(axis=1), limit ** 2) * (1 + 1e-9)
    for round_ in range(rounds):
        g = _gradients(Z, rc, upper, s)
        bad = (g ** 2).sum(axis=1) > lim2 + 1e-12
        if not bad.any():
            break
        r, k = rc[bad][..., 0].ravel(), rc[bad][..., 1].ravel()
        if round_ >= rounds - 2:
            Z[r, k] = Z0[r, k]
            continue
        # |g0 + share * (g - g0)| is the limit at the largest share of the lowering that keeps the triangle within it
        d = g[bad] - g0[bad]
        qa, qb, qc = (d ** 2).sum(axis=1), 2 * (g0[bad] * d).sum(axis=1), (g0[bad] ** 2).sum(axis=1) - lim2[bad]
        share = np.clip((-qb + np.sqrt(np.maximum(qb ** 2 - 4 * qa * qc, 0))) / np.maximum(2 * qa, 1e-18), 0, 1)
        scale = np.ones(Z.shape)
        np.minimum.at(scale, (r, k), np.repeat(share * 0.999, 3))
        Z = Z0 - (Z0 - Z) * scale
    return Z


def sliver_free(triangles: np.ndarray, areas: np.ndarray) -> np.ndarray:
    """Triangles to keep: no edge under MIN_EDGE_M and no thinner than MIN_WIDTH_M (2 x area / longest edge)."""
    edges = np.linalg.norm(np.roll(triangles, -1, axis=1) - triangles, axis=2)
    return (edges.min(axis=1) >= MIN_EDGE_M) & (2 * areas >= MIN_WIDTH_M * edges.max(axis=1))


def _ramp_share(xy: np.ndarray, ends) -> np.ndarray:
    """Each point's share of a pavement's full lift over the road's (#89): 1, but within RAMP_M behind a band's end
    (`ends`, Streets.band_ends: chords with the band on their left) its distance behind the chord over RAMP_M, so the
    band's last RAMP_M falls to the road's level. More than END_SIDE_M past the chord's ends its sides rise back to 1
    over END_TAPER_M: paving touching a side (a footway, an end cut at a slant) meets the ramp without a step, and a
    path further off keeps its level. Within END_SIDE_M of a chord (the rim's corners lie within 2 cm of it, and its
    kerb end 2 cm short of the kerb; band_ends keeps any other paving further off) a point reads as on it."""
    out = np.ones(len(xy))
    segs = _segments([ends])[0] if ends is not None and not ends.is_empty else np.empty((0, 2, 2))
    if not len(segs) or not len(xy):
        return out
    a, b = segs[:, 0], segs[:, 1]
    length = np.maximum(np.linalg.norm(b - a, axis=1), 1e-12)
    t = (b - a) / length[:, None]
    n = np.column_stack([-t[:, 1], t[:, 0]])  # into the band
    w, s = END_SIDE_M, END_SIDE_M + END_TAPER_M
    strips = shapely.polygons(np.stack([a - s * t - w * n, b + s * t - w * n, b + s * t + RAMP_M * n,
                                        a - s * t + RAMP_M * n], axis=1))
    vi, si = shapely.STRtree(strips).query(shapely.points(xy[:, :2]), predicate="intersects")
    if not len(vi):
        return out
    p = xy[vi, :2] - a[si]
    along, behind = np.einsum("ij,ij->i", p, t[si]), np.einsum("ij,ij->i", p, n[si])
    side = np.maximum(np.maximum(-along, along - length[si]) - w, 0.0)  # the chord stops 2 cm short of the kerb
    np.minimum.at(out, vi, np.clip(np.maximum(behind / RAMP_M, side / END_TAPER_M), 0.0, 1.0))
    return out


def _ramped(verts: np.ndarray, lift: float, ends) -> np.ndarray:
    """Each vertex's lift: `lift`, falling to LIFT_CARRIAGEWAY_M over the last RAMP_M before a band's end (_ramp_share),
    so a pavement that ends meets the road's level there instead of ending in a kerb face (#89)."""
    return LIFT_CARRIAGEWAY_M + (lift - LIFT_CARRIAGEWAY_M) * _ramp_share(verts, ends)


def _whole(faces: np.ndarray) -> np.ndarray:
    """Faces whose three vertex indices all differ. Merging vertices under 0.1 mm apart (an outline's near-duplicate
    points, a cut landing on one of its own vertices) can leave a face with two of one: it has no area, and the outline
    edge it lay along, counted three times, loses its skirt (#127 rv127, #143). No such face is drawn: drop it before
    the outline is read."""
    f = np.asarray(faces)
    return (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])


def _merged(top: trimesh.Trimesh) -> tuple[trimesh.Trimesh, np.ndarray]:
    """`top` with its vertices merged within 0.1 mm, less the faces that leaves with no area (_whole); and which of
    its faces are kept."""
    top.merge_vertices(digits_vertex=4)
    whole = _whole(top.faces)
    return (top if whole.all() else trimesh.Trimesh(top.vertices, np.asarray(top.faces)[whole], process=False)), whole


def _welded(top: trimesh.Trimesh, region: Region) -> np.ndarray:
    """`top`'s faces (in order, as many) with each cluster of vertices joined by edges under MIN_EDGE_M made one.
    Two vertices that close (a cut on a cell line beside a corner or an outline's own vertex, two near-duplicates)
    leave a triangle sliver_free drops whatever the triangulation, and a slit in the top (#145). The one kept is on
    the region's edge (which never moves: the neighbour meets it there, D22), else on most of the terrain's cell lines
    (so the faces stay on their terrain triangle), else the least in x, then y; a face left with two of one vertex is
    not _whole. Where moving a vertex would turn a face over (a thin one beside it), it stays. Weld a whole surface's
    top at once: welded alone, a piece would move a vertex its neighbour keeps."""
    v, f = np.asarray(top.vertices), np.asarray(top.faces)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    short = e[np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1) < MIN_EDGE_M]
    if not len(short):
        return f
    _, cluster = connected_components(coo_matrix((np.ones(len(short)), (short[:, 0], short[:, 1])),
                                                 shape=(len(v), len(v))), directed=False)
    s = region.mesh_spacing_m
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    x, y = v[:, 0] - x0, v[:, 1] - y0

    def on(q):
        return np.abs(q - s * np.round(q / s)) < 1e-6
    edge = (np.abs(v[:, 0] - x0) < 1e-6) | (np.abs(v[:, 0] - x1) < 1e-6) | (np.abs(v[:, 1] - y0) < 1e-6) | (
        np.abs(v[:, 1] - y1) < 1e-6)
    rank = on(x).astype(int) + on(y) + on(x - y) + 3 * edge
    order = np.lexsort((v[:, 1], v[:, 0], -rank))
    _, first = np.unique(cluster[order], return_index=True)  # each cluster's best vertex
    to = np.where(edge, np.arange(len(v)), order[first][cluster])
    up = _plan_area(v, f) > 0
    while True:  # each pass keeps more vertices where they were, so it ends (at worst with none moved)
        g = to[f]
        over = up & _whole(g) & (_plan_area(v, g) < 0)
        if not over.any():
            return g
        stay = f[over].ravel()
        to[stay] = stay


def _plan_area(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Each face's signed area seen from above (x east, y north): positive counter-clockwise."""
    a, b, c = v[f[:, 0], :2], v[f[:, 1], :2], v[f[:, 2], :2]
    return ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2


def _top(geom, region: Region, surface, lift: float, kerb=None, kerb_ground=None, ends=None,
         kerbs=None) -> trimesh.Trimesh | None:
    """A street surface's top, draped `lift` above the terrain on its own triangles (conform), its vertices merged
    (see surface_mesh for kerb, kerb_ground, ends and kerbs). Every height is a function of position alone, so two
    tops drawn from pieces of one surface meet without a crack (#127)."""
    verts, faces = conform(geom, region, cdt=True)
    if not len(faces):
        return None
    ground = np.asarray(surface.sample(verts[:, 0], verts[:, 1]), dtype=float)
    if kerb is not None and not kerb.is_empty:
        ground = np.minimum(ground, kerbside_cap(verts, kerb, kerb_ground if kerb_ground is not None else surface,
                                                 kerbs))
    x, y = region.to_local(verts[:, 0], verts[:, 1])
    top = trimesh.Trimesh(np.column_stack([x, y, ground + _ramped(verts, lift, ends)]), faces, process=False)
    return _merged(top)[0]  # pieces cut from neighbouring terrain triangles meet within 0.1 mm


def _rim(top: trimesh.Trimesh, region: Region) -> tuple[np.ndarray, np.ndarray]:
    """The top's outline as directed edges (the surface on the left of each), but for the region's own edge; and the
    face each edge belongs to."""
    tv = np.asarray(top.vertices)
    edges = np.asarray(top.edges)  # directed, in face order (row r is face r // 3's): the surface lies to the left
    key = np.sort(edges, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    row = np.flatnonzero(counts[inverse.ravel()] == 1)
    rim = edges[row]
    x0, y0 = region.to_local(region.min_e, region.min_n)
    x1, y1 = region.to_local(region.max_e, region.max_n)
    a, b = tv[rim[:, 0]], tv[rim[:, 1]]
    on_edge = np.zeros(len(rim), bool)
    for axis, value in ((0, x0), (0, x1), (1, y0), (1, y1)):
        on_edge |= (np.abs(a[:, axis] - value) < 1e-6) & (np.abs(b[:, axis] - value) < 1e-6)
    return rim[~on_edge], row[~on_edge] // 3


def _skirt(tv: np.ndarray, rim: np.ndarray, region: Region, surface, below: float = SKIRT_BELOW_M
           ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(vertices, faces, uv in metres) of the skirt from the rim's edges down to `below` under the ground; faces j
    and j + len(rim) are rim edge j's quad. uv: metres along the rim's top from where its chain starts, and down from
    the top (textures.kerb_uv: a kerb's units and joints run along it, #127). hedges.py's walls are skirts too."""
    # One top and one bottom vertex per rim vertex, shared by the skirt quads either side of it, so a kerb
    # shades smoothly round a bend; but where the rim turns more than SKIRT_CREASE_DEG, or other than two rim
    # edges meet, each quad keeps its own: at a hairpin (a spike in the outline) two quads face opposite ways,
    # and a normal averaged from both turned against each (46 skirt faces in the world, #78's family). Two
    # quads' averaged normal can only point against one where the rim turns more than 90 deg: 60 is a margin.
    ends = rim.ravel()
    deg = np.bincount(ends, minlength=len(tv))
    d = tv[rim[:, 1], :2] - tv[rim[:, 0], :2]
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-12)[:, None]
    d_in, d_out = np.zeros((len(tv), 2)), np.zeros((len(tv), 2))
    d_in[rim[:, 1]], d_out[rim[:, 0]] = d, d
    sharp = (deg != 2) | ((d_in * d_out).sum(axis=1) < np.cos(np.radians(SKIRT_CREASE_DEG)))
    sharp |= textures.rim_starts(rim, tv, sharp)  # a closed rim's kerb starts somewhere (textures.kerb_uv)
    edge = np.repeat(np.arange(len(rim)), 2)
    key = np.column_stack([ends, np.where(sharp[ends], edge, -1)])
    _, first, local = np.unique(key, axis=0, return_index=True, return_inverse=True)
    ids = ends[first]
    local = local.reshape(-1, 2)
    upper = tv[ids]
    lower = upper.copy()
    lower[:, 2] = np.minimum(np.asarray(surface.sample(upper[:, 0] + region.origin_e,
                                                       upper[:, 1] + region.origin_n), dtype=float) - below,
                             upper[:, 2])  # under a bank that covers the pavement: none (dropped as slivers)
    k = len(ids)
    ia, ib = local[:, 0], local[:, 1]
    # Outward is to the right of a -> b, away from the surface.
    sf = np.concatenate([np.column_stack([ia, k + ia, k + ib]), np.column_stack([ia, k + ib, ib])])
    return np.concatenate([upper, lower]), sf, textures.kerb_uv(local, upper, lower)


def _drawn(parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]], material: str) -> trimesh.Trimesh | None:
    """(vertices, faces, uv) parts as one mesh of `material`, less its slivers."""
    vs, fs, uvs, n = [], [], [], 0
    for v, f, uv in parts:
        if not len(f):
            continue
        vs.append(v)
        fs.append(f + n)
        uvs.append(uv)
        n += len(v)
    if not fs:
        return None
    mesh = trimesh.Trimesh(np.vstack(vs), np.vstack(fs), process=False)
    # Slivers from cutting the outline on the terrain grid: Unreal drops them on import, which would read as
    # lost detail (verify.MAX_TRIANGLE_LOSS), and nobody can see a triangle under a millimetre wide.
    keep = sliver_free(mesh.triangles, mesh.area_faces)
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces[keep], process=False)
    return meshes._finish(mesh, material, uv_m=np.vstack(uvs))


def surface_mesh(geom, region: Region, surface, lift: float, material: str, kerb=None,
                 kerb_ground=None, ends=None, kerbs=None) -> trimesh.Trimesh | None:
    """A street surface draped `lift` above the terrain, with a skirt down into the ground along every edge
    except the region's own (the neighbour carries on from there, D22). kerb: the carriageway (as far past the
    edge as a neighbour sees it, Streets.roads_near) beside a pavement, which then rises from its kerb no faster
    than PAVEMENT_CROSSFALL (kerb_ground: the ground there, meshes.GroundBeyond; default `surface`), #40. ends: where
    a pavement ends with nothing past it (Streets.band_ends): it ramps down to the road's level there (#89).
    kerbs: the carriageway whose edges are kerbs (Streets.kerbed_near); paving further than KERB_REACH_M from it is
    not capped at a kerb (#90)."""
    top = _top(geom, region, surface, lift, kerb, kerb_ground, ends, kerbs)
    if top is None:
        return None
    tf = _welded(top, region)
    top = trimesh.Trimesh(top.vertices, tf[_whole(tf)], process=False)
    tv, tf = np.asarray(top.vertices), np.asarray(top.faces)
    parts = [(tv, tf, tv[:, :2])]
    rim, _ = _rim(top, region)
    if len(rim):
        sv, sf, suv = _skirt(tv, rim, region, surface)
        parts.append((sv, sf, suv))
    return _drawn(parts, material)


DRIVE_READ_M = 0.02  # a pavement's drawn top is read this far inside its plan, off the edge the drive meets


def drive_lift(xy: np.ndarray, paved, surface=None, drawn=None) -> np.ndarray:
    """A drive's top over the ground at points xy (BNG): on paving's edge (`paved`) the pavement's own, so it meets the
    pavement flush, falling to DRIVE_LIFT_M at DRIVE_RAMP_M from it, and DRIVE_LIFT_M beyond. The pavement's own lift
    is its drawn top (drawn: steps.DrawnGround's streets, read DRIVE_READ_M inside it at the point nearest) over the
    ground (`surface`): lower than LIFT_PAVED_M where its kerb caps it (_kerb_cap; 8 cm lower at a Nursery Lane drive's
    mouth), kept between DRIVE_LIFT_M and LIFT_PAVED_M; LIFT_PAVED_M where nothing is drawn there or no drawn is
    given."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    if paved is None or paved.is_empty or not len(xy):
        return np.full(len(xy), DRIVE_LIFT_M)
    pts = shapely.points(xy)
    d = shapely.distance(pts, paved)
    edge = np.full(len(xy), LIFT_PAVED_M)
    near = d < DRIVE_RAMP_M
    inner = paved.buffer(-DRIVE_READ_M)
    if drawn is not None and surface is not None and near.any() and not inner.is_empty:
        at = shapely.get_coordinates(shapely.get_point(shapely.shortest_line(pts[near], inner), 1))
        top = np.asarray(drawn.streets(at[:, 0], at[:, 1]), float) - np.asarray(surface.sample(at[:, 0], at[:, 1]),
                                                                                  float)
        edge[near] = np.where(np.isfinite(top), np.clip(top, DRIVE_LIFT_M, LIFT_PAVED_M), LIFT_PAVED_M)
    return DRIVE_LIFT_M + (edge - DRIVE_LIFT_M) * np.clip(1.0 - d / DRIVE_RAMP_M, 0.0, 1.0)


DRIVE_EDGE_MATERIAL = "kerb"  # a drive's skirt: its edging, up to ~0.4 m high where it stands over lowered ground (#174)


def drive_tops(xy: np.ndarray, geom, ground: np.ndarray, paved, surface=None, drawn=None, survey=None) -> np.ndarray:
    """Each drive vertex's top (AOD; xy BNG (k, 2), ground the shaped ground there, geom the drives' union), #174.
    Without the survey: drive_lift over the ground, as #157 drew them. On a hillside the streets lower the ground behind
    a pavement on its uphill side, a grid cell deep, then climb back to the survey (_just_enough, #40): 0.35-0.52 m under
    it on Nursery Lane, then a 22-38 % bank, which a drive on the ground took as a V and a ridge a parked car's floor
    cut into (buildings' D157.6). So, with `survey` (the ground before the streets shaped it, meshes.TerrainSurface),
    each drive (each part of geom) has a top of its own: the higher of
    - drive_lift over the ground (flush with the pavement at its mouth, DRIVE_LIFT_M over the ground a metre in), and
    - its line: from the pavement's drawn top at the nearest point of `paved` (as drive_lift reads it), rising by the
      least grade that keeps it DRIVE_LIFT_M over the ground at every vertex of the drive off the paving's edge (on it,
      0 / 0; a vertex near it never sets the grade: the pavement's top stands DRIVE_LIFT_M or more over the ground
      there); but never over the survey + DRIVE_LIFT_M, so past the bank's top the drive lies on the ground. Its
      nearest paving need not be its mouth: a footway along its side reads as one (none on Nursery Lane; D174.1).
    The ground is linear in each of the drive's triangles (conform) and so is the top: over the ground at each vertex,
    it is over it everywhere. Where the streets lowered nothing (the survey at or under the ground) the top is
    drive_lift's, as it was. A drive across a region's edge takes its line from its vertices inside (drives are one
    region's, D157.2)."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    base = ground + drive_lift(xy, paved, surface, drawn)
    if survey is None or paved is None or paved.is_empty or not len(xy):
        return base
    pts = shapely.points(xy)
    d = shapely.distance(pts, paved)
    inner = paved.buffer(-DRIVE_READ_M)
    if inner.is_empty:
        return base
    # the line starts on the paving's edge at the nearest point (`foot`), as high over the ground there as the pavement's
    # drawn top stands over its own ground DRIVE_READ_M inside (drive_lift's `edge`): at the mouth, drive_lift's own top
    at = shapely.get_coordinates(shapely.get_point(shapely.shortest_line(pts, inner), 1))
    foot = shapely.get_coordinates(shapely.get_point(shapely.shortest_line(pts, paved), 1))
    if surface is not None:
        under = np.asarray(surface.sample(at[:, 0], at[:, 1]), float)
        foot_ground = np.asarray(surface.sample(foot[:, 0], foot[:, 1]), float)
    else:
        under = foot_ground = ground
    drawn_top = (np.asarray(drawn.streets(at[:, 0], at[:, 1]), float) if drawn is not None and surface is not None
                 else np.full(len(xy), np.nan))
    mouth = foot_ground + np.where(np.isfinite(drawn_top), np.clip(drawn_top - under, DRIVE_LIFT_M, LIFT_PAVED_M),
                                   LIFT_PAVED_M)
    ceiling = np.asarray(survey.sample(xy[:, 0], xy[:, 1]), float) + DRIVE_LIFT_M
    parts = shapely.get_parts(geom)
    which = np.full(len(xy), -1)
    vi, pi = shapely.STRtree(parts).query(pts, predicate="dwithin", distance=1e-6)
    which[vi] = pi
    out = base.copy()
    for k in range(len(parts)):
        mine = which == k
        far = mine & (d > MIN_EDGE_M)
        if not far.any():
            continue
        grade = float(np.max((ground[far] + DRIVE_LIFT_M - mouth[far]) / d[far]))
        line = mouth[mine] + grade * d[mine]
        out[mine] = np.maximum(base[mine], np.minimum(line, ceiling[mine]))
    return out


def _standing(geom, region: Region, surface, tops, material: str, edge: str) -> list[trimesh.Trimesh]:
    """Hard standing drawn as the paving is, on the ground's own triangles (conform) and cut at the region's edge: its
    top at tops(vertices (k, 2) BNG, the ground there) AOD, in `material`, its UVs planar in the world's phase (a piece
    across a seam meets its texture); and a skirt into the ground on every edge but the region's own, in `edge`. Its
    meshes ([] if there is nothing to draw)."""
    if geom is None or geom.is_empty:
        return []
    verts, faces = conform(geom, region, cdt=True)
    if not len(faces):
        return []
    ground = np.asarray(surface.sample(verts[:, 0], verts[:, 1]), dtype=float)
    x, y = region.to_local(verts[:, 0], verts[:, 1])
    top, _ = _merged(trimesh.Trimesh(np.column_stack([x, y, tops(verts, ground)]), faces, process=False))
    tf = _welded(top, region)
    top = trimesh.Trimesh(top.vertices, tf[_whole(tf)], process=False)
    tv, tf = np.asarray(top.vertices), np.asarray(top.faces)
    out = [_drawn([(tv, tf, _planar_uv(tv[:, :2], region, material))], material)]
    rim, _ = _rim(top, region)
    if len(rim):
        out.append(_drawn([_skirt(tv, rim, region, surface)], edge))
    return [m for m in out if m is not None]


def drive_mesh(drives, region: Region, surface, paved, drawn=None, survey=None) -> list[trimesh.Trimesh]:
    """The drives' hard standing (#157, D157.2; cars.place(drives=), BNG Polygons): private ground, which no door, kerb
    or piece of the pavements reads (it is not in the plan). Drawn by _standing, its top drive_tops (paved:
    Streets.paved_near; drawn: the street surfaces as drawn, steps.DrawnGround; survey: the ground before the streets
    shaped it), in DRIVE_MATERIAL; its skirt in DRIVE_EDGE_MATERIAL (#174: an edging course, up to ~0.4 m high beside
    ground the streets lowered)."""
    geom = shapely.union_all([d for d in drives if not d.is_empty]) if drives else shapely.Polygon()
    if geom.is_empty:
        return []
    near = paved.intersection(geom.buffer(DRIVE_RAMP_M + 1.0)) if paved is not None else None
    return _standing(geom, region, surface,
                     lambda xy, ground: drive_tops(xy, geom, ground, near, surface, drawn, survey),
                     DRIVE_MATERIAL, DRIVE_EDGE_MATERIAL)


CAR_PARK_MATERIAL = "car_park"        # textures.SPECS'; its look the textures lane's (#177: a tarmac stand-in)
CAR_PARK_EDGE_MATERIAL = "kerb"       # its skirt, an edging course as the drive's (3 cm: it lies on the ground)
CAR_PARK_LIFT_M = LIFT_CARRIAGEWAY_M  # its top this far over the ground, as its aisles' tarmac: flush with them
OFF_THE_GROUND = {"underground", "multi-storey", "rooftop"}  # `parking=` of a car park not drawn on the ground


def is_car_park(way: Way) -> bool:
    """A car park on the ground: a closed `amenity=parking` way, not a building's, under ground, in a multi-storey or
    on a roof (#177; in the town all 64 are `parking=surface` or untagged)."""
    t = way.tags
    return (t.get("amenity") == "parking" and way.closed and "building" not in t
            and t.get("parking") not in OFF_THE_GROUND)


CAR_PARK_SLOPE_MAX = 0.3  # no car park is laid steeper (rise over run): its outline over such ground runs up a bank


def steep(region: Region, surface, area, limit: float, reach: float = 0.0) -> object:
    """The terrain triangles of the region's grid (meshes.terrain_mesh's: SW-NE split cells), carried on `reach` past
    its edge (whole cells), over `area`'s bounds whose plane, on `surface`'s heights, rises faster than `limit`, as one
    BNG geometry (empty if none)."""
    if area is None or area.is_empty:
        return shapely.Polygon()
    s = region.mesh_spacing_m
    pad = int(np.ceil(reach / s - 1e-9))
    cols, rows = int(round((region.max_e - region.min_e) / s)), int(round((region.max_n - region.min_n) / s))
    minx, miny, maxx, maxy = area.bounds
    j0 = max(int(np.floor((minx - region.min_e) / s)), -pad)
    j1 = min(int(np.ceil((maxx - region.min_e) / s)), cols + pad)
    i0 = max(int(np.floor((miny - region.min_n) / s)), -pad)
    i1 = min(int(np.ceil((maxy - region.min_n) / s)), rows + pad)
    if j0 >= j1 or i0 >= i1:
        return shapely.Polygon()
    tri = _cell_triangles(region, j0, j1, i0, i1)
    z = np.asarray(surface.sample(tri[..., 0], tri[..., 1]), float)
    u, v = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    du, dv = z[:, 1] - z[:, 0], z[:, 2] - z[:, 0]
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    rise = np.hypot((du * v[:, 1] - dv * u[:, 1]) / det, (dv * u[:, 0] - du * v[:, 0]) / det)
    up = tri[rise > limit]
    if not len(up):
        return shapely.Polygon()
    return shapely.union_all(shapely.polygons(np.concatenate([up, up[:, :1]], axis=1)))


def car_parks(ways: list[Way], keep_off=(), region: Region | None = None, survey=None, reach: float = 0.0) -> object:
    """The car parks' hard standing (#177, BNG): every car park's area (is_car_park; warped ways, densified as the
    roads are, so both regions at a seam warp it alike) less `keep_off`, what else is drawn there or keeps it off: the
    street plan's drawn surfaces (its aisles and footways stay as they are), buildings, water, decks, the railway, the
    drives and the 2020 survey's hedges (planted beds); and with `survey` (the ground before the streets shaped it, as
    far as `reach` past the region's edge), less the terrain triangles it shows steeper than CAR_PARK_SLOPE_MAX
    (`steep`): a bank or a wall the outline runs over (Uckfield Station's south side, up to 105 %), where the streets'
    grading of the ground beside it (up to 1.9 m there) is no car park's either. Past the edge it is what the neighbour
    draws (no grass grows there either, #159). Empty if there is none."""
    parks = [shapely.make_valid(w.polygon()) for w in ways if is_car_park(w)]
    if not parks:
        return shapely.Polygon()
    area = shapely.union_all(parks)
    off = [g for g in keep_off if g is not None and not g.is_empty]
    if survey is not None and region is not None:
        off.append(steep(region, survey, area, CAR_PARK_SLOPE_MAX, reach))
    off = [g for g in off if not g.is_empty]
    if off:
        area = area.difference(shapely.union_all(off))
    return shapely.MultiPolygon(_polygons(area)) if not area.is_empty else shapely.Polygon()


def car_park_mesh(geom, region: Region, surface) -> list[trimesh.Trimesh]:
    """The car parks' hard standing (car_parks) drawn by _standing: its top CAR_PARK_LIFT_M over the ground, flush with
    its aisles' tarmac (a pavement's own kerb stands over it), in CAR_PARK_MATERIAL; its skirt in
    CAR_PARK_EDGE_MATERIAL. Drawn after the doors, steps and trees read the streets: it reshapes no ground and moves
    nothing on it (#177)."""
    return _standing(geom, region, surface, lambda xy, ground: ground + CAR_PARK_LIFT_M, CAR_PARK_MATERIAL,
                     CAR_PARK_EDGE_MATERIAL)


def paved_meshes(streets: Streets, region: Region, surface, kerb_ground=None, materials: dict | None = None,
                 skirts: dict | None = None) -> list[trimesh.Trimesh]:
    """`Streets.paved` as surface_mesh draws it (KERB_M over the road, capped at its kerb, ramped at its ends), one
    top for each piece of `Streets.paved_by` and a skirt on `paved`'s own outline only: none where two pieces meet,
    which lie at one height there, sharing their vertices (#127). materials: piece -> its top's material
    (PAVED_MATERIALS); skirts: (side, piece) -> material (SKIRT_MATERIALS), side `kerb` on a carriageway's edge
    (Streets.roads_near), `edge` elsewhere, piece the one it hangs from. One mesh per material.
    Each face of a top in a material of flags.LAID is laid along the guide it lies nearest (`Streets.guides`;
    flags.lay cuts the triangles where that changes, flags.uv; #127 step 3), with vertices of its own where it meets
    a face laid along another; every other top's UVs are planar, in metres from the world's grid of the material's
    tile (`_planar_uv`), so a seam's two regions draw its texture alike."""
    materials = PAVED_MATERIALS if materials is None else materials
    skirts = SKIRT_MATERIALS if skirts is None else skirts
    pieces = streets.paved_by or {"footway": streets.paved}
    tops = [(k, t) for k, g in pieces.items() if g is not None and not g.is_empty
            and (t := _top(g, region, surface, LIFT_PAVED_M, kerb=streets.roads_near, kerb_ground=kerb_ground,
                           ends=streets.band_ends, kerbs=streets.kerbed_near)) is not None]
    if not tops:
        return []
    n = np.cumsum([0] + [len(t.vertices) for _, t in tops])
    top = trimesh.Trimesh(np.vstack([t.vertices for _, t in tops]),
                          np.vstack([np.asarray(t.faces) + n[i] for i, (_, t) in enumerate(tops)]), process=False)
    kind = np.concatenate([np.full(len(t.faces), k, dtype=object) for k, t in tops])
    top, whole = _merged(top)  # the pieces' shared outlines: one vertex, at one height
    kind = kind[whole]
    f0, tf = np.asarray(top.faces), _welded(top, region)  # as one top (#145)
    # how far each kept vertex's cluster reached: an outline edge from it lies off `paved`'s outline by up to that
    reach = np.zeros(len(top.vertices))
    np.maximum.at(reach, tf.ravel(), np.linalg.norm(top.vertices[f0.ravel()] - top.vertices[tf.ravel()], axis=1))
    whole = _whole(tf)
    top, kind = trimesh.Trimesh(top.vertices, tf[whole], process=False), kind[whole]
    tv, tf = np.asarray(top.vertices), np.asarray(top.faces)
    # #127 step 3: the faces of a LAID material are cut where the guide they lie nearest changes (on the triangles
    # drawn, so the surface stays as it is) and each laid along its own
    drawn = list(dict.fromkeys(k for k, _ in tops))  # the pieces, in order
    chains = flags.chains(streets.guides)
    to_lay = np.zeros(len(tf), bool)
    for k in drawn:
        if materials[k] in flags.LAID:
            to_lay |= kind == k
    origin = np.array([region.origin_e, region.origin_n])
    cuts, tf, parent, laid = flags.lay(tv[:, :2] + origin, tf, to_lay, chains, MIN_EDGE_M, MIN_WIDTH_M)
    if len(cuts):
        a, b, t = cuts[:, 0].astype(np.int64), cuts[:, 1].astype(np.int64), cuts[:, 2]
        tv = np.vstack([tv, tv[a] + t[:, None] * (tv[b] - tv[a])])  # on the face's own plane: nothing moves
        reach = np.concatenate([reach, np.maximum(reach[a], reach[b])])
        top = trimesh.Trimesh(tv, tf, process=False)
    kind = kind[parent]
    rim, face = _rim(top, region)
    top_parts: dict[str, list] = {}
    for mat in dict.fromkeys(materials[k] for k in drawn):
        mine = np.zeros(len(tf), bool)
        for k in drawn:
            if materials[k] == mat:
                mine |= kind == k
        plain = mine & (laid < 0)
        if plain.any():
            top_parts.setdefault(mat, []).append((tv, tf[plain], _planar_uv(tv[:, :2], region, mat)))
        for c in dict.fromkeys(laid[mine & (laid >= 0)]):
            used, f = np.unique(tf[mine & (laid == c)], return_inverse=True)
            top_parts.setdefault(mat, []).append((tv[used], f.reshape(-1, 3),
                                                  flags.uv(tv[used, :2] + origin, chains[c])))
    if len(rim):
        mid = shapely.points((tv[rim[:, 0], :2] + tv[rim[:, 1], :2]) / 2 + [region.origin_e, region.origin_n])
        # where two pieces meet the top has no outline, but a T-junction or a sliver between them can leave one
        slack = RIM_M + np.maximum(reach[rim[:, 0]], reach[rim[:, 1]])  # as far as the weld moved its ends (#145)
        on = shapely.dwithin(_polygonal(streets.paved).boundary, mid, slack)
        rim, face, slack = rim[on], face[on], slack[on]
    skirt_faces: dict[str, list] = {}
    sv = suv = None
    if len(rim):
        sv, sf, suv = _skirt(tv, rim, region, surface)
        mid = shapely.points((tv[rim[:, 0], :2] + tv[rim[:, 1], :2]) / 2 + [region.origin_e, region.origin_n])
        roads = _polygonal(streets.roads_near)
        kerb = shapely.dwithin(roads.boundary, mid, slack) if not roads.is_empty else np.zeros(len(rim), bool)
        side = np.where(kerb, "kerb", "edge").astype(object)
        of = np.concatenate([side + ":" + kind[face]] * 2)  # faces j and j + len(rim) are rim edge j's quad
        for key in dict.fromkeys(of):
            s, k = key.split(":")
            skirt_faces.setdefault(skirts[(s, k)], []).append(sf[of == key])
    out = []
    for mat in dict.fromkeys([*top_parts, *skirt_faces]):
        parts = list(top_parts.get(mat, []))
        if mat in skirt_faces:
            parts.append((sv, np.vstack(skirt_faces[mat]), suv))
        if (m := _drawn(_compact(parts), mat)) is not None:
            out.append(m)
    return out


def _planar_uv(xy: np.ndarray, region: Region, material: str) -> np.ndarray:
    """uv in metres for points xy (local): planar, as far from the world's grid of `material`'s tile as from the
    region's origin (so two regions' tiles meet in phase at their seam; compact_uv then moves each by whole tiles)."""
    return xy + np.mod([region.origin_e, region.origin_n], meshes._tile(material))


def _compact(parts):
    """Each (vertices, faces, uv) with only the vertices its faces use."""
    out = []
    for v, f, uv in parts:
        used, f = np.unique(f, return_inverse=True)
        out.append((v[used], f.reshape(-1, 3), uv[used]))
    return out


def street_meshes(streets: Streets, region: Region, surface, roads: list[Way],
                  landmark_ways: dict[str, set[int]] | None = None,
                  beyond=None, kerb_ground=None) -> tuple[list[trimesh.Trimesh], dict[str, list]]:
    """(meshes for roads.glb, {landmark id: meshes}): the merged surfaces, the road markings painted on the tarmac and
    the landmark roads (markings.marking_mesh, #127 step 4: in roads.glb), plus each deck's span as a ribbon
    over the deck with its slab (in the landmark's colour if it carries a landmark road), cut exactly on the
    region's edge; beyond (meshes.GroundBeyond): the ground under a span past the edge, as the neighbour has it;
    kerb_ground: the ground the pavements' kerb heights are read from (the ungraded ground, D58; default `beyond`)."""
    from . import markings  # it reads this module's meshing
    tarmac = surface_mesh(streets.carriageway, region, surface, LIFT_CARRIAGEWAY_M, "tarmac")
    out = ([tarmac] if tarmac is not None else []) + paved_meshes(
        streets, region, surface, kerb_ground=kerb_ground if kerb_ground is not None else beyond)
    marks = markings.marking_mesh(streets, region, surface)  # #127 step 4: on the tarmac and the landmark roads
    if marks is not None:
        out.append(marks)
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
