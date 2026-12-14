"""#97: kept stretches where no pavement band is drawn, a bank standing on it (`no_pavement` in a region's JSON,
streets.kept_strips, D97.1)."""
import json

import numpy as np
import pytest
import shapely
from shapely.geometry import Point

from vuckfield import inputs, meshes, streets
from vuckfield.osm import Way
from vuckfield.region import Region

# A tertiary road through BNG 547900/120760 at the Framfield terrace's bearing, 24 deg north of east, in a region round
# it: a rotated road at BNG coordinates, not a straight one at the origin (lesson D32.1).
E0, N0 = 547900.0, 120760.0
ALONG = np.array([np.cos(np.radians(24.0)), np.sin(np.radians(24.0))])
LEFT = np.array([-ALONG[1], ALONG[0]])


def at(s, d):
    """The point s metres along the road (east-north-east) and d metres to its left (north-north-west)."""
    p = np.array([E0, N0]) + s * ALONG + d * LEFT
    return float(p[0]), float(p[1])


def _region():
    return Region(id="t", name="t", min_e=547800, min_n=120660, max_e=548000, max_n=120860, origin_e=547900,
                  origin_n=120760, mesh_spacing_m=2.0)


def _house(i, s0, s1, d0, depth=8.0):
    ring = [at(s0, d0), at(s1, d0), at(s1, d0 + depth), at(s0, d0 + depth), at(s0, d0)]
    return Way(i, {"building": "house"}, ring)


class _Keeper:
    def __init__(self, entries):
        self.no_pavement = entries


STREET = Way(1, {"highway": "tertiary"}, [at(s, 0.0) for s in range(-80, 81, 10)])
HALF = meshes.road_width(STREET) / 2
S0, S1 = -10.0, 12.0  # the kept stretch, along the road
KERB = [at(s, HALF) for s in (S0, 1.0, S1)]  # the band (the left one) on its left


def _plans():
    """(without, with) the kept stretch: a terrace a metre behind the left band inside the stretch, another house
    beyond it, a footway crossing the stretch to the kerb."""
    terrace = _house(5, -8.0, 0.0, HALF + streets.PAVEMENT_M + 1.0)
    beyond = _house(6, 20.0, 30.0, HALF + streets.PAVEMENT_M + 1.0)
    path = Way(3, {"highway": "footway"}, [at(8.0, HALF), at(8.0, HALF + 12.0)])  # 8 m off it: no gap paved
    args = ([STREET, path], [terrace, beyond], [], _region())
    strip = streets.kept_strips([_Keeper([{"kerb": KERB}])])
    return streets.plan(*args), streets.plan(*args, no_pavement=strip), strip


def test_a_kept_strip_runs_from_inside_the_kerb_out_past_the_frontage_cut_square():
    strip = streets.kept_strips([_Keeper([{"kerb": KERB}]), _Keeper([])])
    assert strip.geom_type == "Polygon" and strip.is_valid
    inside = [at(0.0, HALF - streets.KEPT_IN_M + 0.05), at(0.0, HALF + streets.KEPT_OUT_M - 0.05),
              at(S0 + 0.05, HALF + 1.0), at(S1 - 0.05, HALF + 1.0)]
    outside = [at(0.0, HALF - streets.KEPT_IN_M - 0.05), at(0.0, HALF + streets.KEPT_OUT_M + 0.05),
               at(S0 - 0.05, HALF + 1.0), at(S1 + 0.05, HALF + 1.0), at(0.0, -HALF - 1.0)]
    assert all(strip.contains(Point(p)) for p in inside)
    assert not any(strip.contains(Point(p)) for p in outside)
    assert streets.KEPT_OUT_M >= streets.PAVEMENT_M + streets.FRONTAGE_GAP_M  # a gap paved up to the band too
    two = streets.kept_strips([_Keeper([{"kerb": KERB}]), _Keeper([{"kerb": [at(40.0, -HALF), at(30.0, -HALF)]}])])
    assert two.contains(Point(at(35.0, -HALF - 1.0))) and two.contains(Point(at(0.0, HALF + 1.0)))
    assert streets.kept_strips([_Keeper([]), object()]).is_empty


def test_no_band_or_frontage_gap_is_drawn_on_a_kept_strip_but_the_ground_is_shaped_for_them():
    """#97: on a kept strip the left band is not drawn, nor the gap paved up to the terrace behind it; the ground is
    still shaped for the band (paved_near), and the levelling's hold of a no-room strip (#85) is not taken."""
    without, plan, strip = _plans()
    for s in (-9.0, -3.0, 0.0, 5.0, 11.5):
        band = Point(at(s, HALF + 1.0))
        assert without.paved.contains(band) and not plan.paved.contains(band), s
        assert plan.paved_near.contains(band), s
    gap = Point(at(-4.0, HALF + streets.PAVEMENT_M + 0.5))
    assert without.paved.contains(gap) and not plan.paved.contains(gap)  # the terrace's frontage gap
    assert plan.paved.contains(Point(at(8.0, HALF + 6.0))) and plan.paved.contains(Point(at(8.0, HALF + 0.5)))  # path
    for s in (S0 - 2.0, S1 + 2.0):  # past the stretch's ends the band carries on, cut square
        assert plan.paved.contains(Point(at(s, HALF + 1.0))), s
    assert plan.paved.contains(Point(at(0.0, -HALF - 1.0)))  # the other side's band
    assert plan.paved.contains(Point(at(25.0, HALF + streets.PAVEMENT_M + 0.5)))  # the next house's gap, as before
    assert plan.no_room.is_empty and without.no_room.is_empty
    # drawn_near (#159, textures' bare set): what is drawn, as far as paved_near reaches: the box's part is `paved`
    box = shapely.box(547800, 120660, 548000, 120860)
    assert plan.drawn_near.intersection(box).symmetric_difference(plan.paved).area < 1e-6
    kept = Point(at(0.0, HALF + 1.0))
    assert not plan.drawn_near.contains(kept) and plan.paved_near.contains(kept)
    assert plan.drawn_near.difference(plan.paved_near).area < 1e-6
    small = Region(id="s", name="s", min_e=547800, min_n=120660, max_e=547950, max_n=120860, origin_e=547900,
                   origin_n=120760, mesh_spacing_m=2.0)
    cut = streets.plan([STREET], [], [], small)
    past = Point(at(70.0, HALF + 1.0))  # E 547963.5: past the box's east edge, as paved_near reaches
    assert cut.drawn_near.contains(past) and cut.paved_near.contains(past) and not cut.paved.contains(past)
    # a box whose east edge crosses the kept stretch: past the edge the strip is cut as inside (a neighbour sees it so)
    edge_e = at(1.0, HALF + 1.0)[0]
    edged = Region(id="e", name="e", min_e=547800, min_n=120660, max_e=edge_e, max_n=120860, origin_e=547850,
                   origin_n=120760, mesh_spacing_m=2.0)
    over = streets.plan([STREET], [], [], edged, no_pavement=strip)
    beyond, inside = Point(at(5.0, HALF + 1.0)), Point(at(-5.0, HALF + 1.0))
    assert beyond.x > edge_e > inside.x
    for p in (beyond, inside):
        assert not over.drawn_near.contains(p) and over.paved_near.contains(p), p
    assert over.drawn_near.contains(Point(at(S1 + 2.0, HALF + 1.0)))  # past the stretch's end, past the edge: drawn
    changed = plan.paved.symmetric_difference(without.paved)
    assert changed.difference(strip.buffer(1e-6)).area < 1e-6  # nothing changes past it
    # inside it only the path is drawn: nor a gap paved from the terrace to the band past the strip's end (2 m off)
    body = shapely.LineString([at(8.0, HALF), at(8.0, HALF + 12.0)]).buffer(0.9 + 1e-3)
    assert plan.paved.intersection(strip).difference(body).area < 1e-6
    assert streets.partition_error(plan) < 1e-6
    # a kerb line kept a little off the carriageway's edge (OSM moved, a new alignment: test_each_kept_stretch...)
    # still leaves no sliver of the band along the kerb
    off = streets.kept_strips([_Keeper([{"kerb": [at(s, HALF + 0.3) for s in (S0, S1)]}])])
    shifted = streets.plan([STREET], [], [], _region(), no_pavement=off)
    assert not shifted.paved.contains(Point(at(0.0, HALF + 0.1))) and shifted.paved.contains(Point(at(0.0, -HALF - 0.1)))


def test_a_frontage_gap_is_paved_up_to_the_band_drawn_only():
    """D78's lesson at a kept strip. A house within FRONTAGE_GAP_M of the band only where it is dropped fronts no
    pavement, so no gap is paved between it and a path 3 m past it, beyond the strip. A house across the strip's end
    fronts the band past the end: its gaps are paved up to that band and to the path a metre off it, but not inside
    the strip. With the band drawn, all three are paved."""
    house = _house(5, -4.0, 4.0, HALF + streets.PAVEMENT_M + 1.0)  # over FRONTAGE_GAP_M from the band past either end
    across = _house(7, S1 - 2.0, S1 + 6.0, HALF + streets.PAVEMENT_M + 1.0)
    path = Way(3, {"highway": "footway"}, [at(8.0, HALF), at(8.0, HALF + 12.0)])
    args = ([STREET, path], [house, across], [], _region())
    strip = streets.kept_strips([_Keeper([{"kerb": KERB}])])
    without, plan = streets.plan(*args), streets.plan(*args, no_pavement=strip)
    between, gap_in, gap_out = (Point(at(5.5, HALF + 9.0)), Point(at(S1 - 2.5, HALF + 4.0)),
                                Point(at(S1 + 3.0, HALF + 2.5)))
    assert strip.contains(gap_in) and not strip.contains(between) and not strip.contains(gap_out)
    assert all(without.paved.contains(p) for p in (between, gap_in, gap_out))
    assert not plan.paved.contains(between) and not plan.paved.contains(gap_in) and plan.paved.contains(gap_out)


def test_the_band_ramps_down_to_the_road_at_each_end_of_a_kept_strip():
    """#89 at a kept strip's square ends: the band that stops there has nothing past it, so it ramps to the road's
    level over its last RAMP_M; the other side's band does not."""
    without, plan, strip = _plans()
    ends = [g for g in shapely.get_parts(plan.band_ends)]
    assert len(shapely.get_parts(without.band_ends)) + 2 == len(ends)
    for s in (S0, S1):
        across = shapely.LineString([at(s, HALF), at(s, HALF + streets.PAVEMENT_M)])
        assert any(g.hausdorff_distance(across) < 0.1 for g in ends), s
    lift = streets._ramped(np.array([at(S0 - 0.1, HALF + 1.0), at(S0 - 3.0, HALF + 1.0), at(0.0, -HALF - 1.0)]),
                           streets.LIFT_PAVED_M, plan.band_ends)
    assert lift[0] < streets.LIFT_CARRIAGEWAY_M + 0.01 and lift[1] == pytest.approx(streets.LIFT_PAVED_M)
    assert lift[2] == pytest.approx(streets.LIFT_PAVED_M)


def test_a_region_keeps_its_no_pavement_stretches_and_checks_them(tmp_path, monkeypatch):
    import vuckfield.region as reg
    base = json.loads((reg.REGIONS_DIR / "hempstead.json").read_text())
    monkeypatch.setattr(reg, "REGIONS_DIR", tmp_path)
    good = {"road": "x", "ways": [1], "kerb": [[548000.0, 121000.0], [548010.0, 121000.0]], "why": "#97"}
    base["no_pavement"] = [good]
    (tmp_path / "hempstead.json").write_text(json.dumps(base))
    assert Region.load("hempstead").no_pavement[0]["kerb"][1] == [548010.0, 121000.0]
    for bad in (dict(good, ways=[]), dict(good, ways=[True]), dict(good, ways=["1"]), dict(good, why=""),
                {k: v for k, v in good.items() if k != "why"}, dict(good, kerb=[[548000.0, 121000.0]]),
                dict(good, kerb=[[548000.0], [548010.0, 121000.0]]),
                dict(good, kerb=[[547000.0, 121000.0], [547010.0, 121000.0]])):  # its middle in town-centre
        base["no_pavement"] = [bad]
        (tmp_path / "hempstead.json").write_text(json.dumps(base))
        with pytest.raises(ValueError):
            Region.load("hempstead")


# --- the kept stretches, on the regions' data -------------------------------------------------------------------

def _kept():
    """(region id, entry) of every stretch a region keeps, joined to the world or not yet."""
    from vuckfield.region import REGIONS_DIR
    return [(p.stem, s) for p in sorted(REGIONS_DIR.glob("*.json")) for s in Region.load(p.stem).no_pavement]


def _strip(entry):
    return streets.kept_strips([_Keeper([entry])])


def _box(r):
    return shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)


def test_every_region_a_kept_strip_reaches_reads_it():
    """A strip lies within KEPT_REACH_M of its keeper's box, and build.py reads the strips of every region within
    KEPT_NEARBY_M: so every region whose streets reach a strip (streets.REACH_M) reads it and drops the same band
    (D22), and `build changed` rebuilds them when it changes (inputs.REACH_M: their definitions are its inputs)."""
    from vuckfield.region import REGIONS_DIR
    assert streets.KEPT_NEARBY_M >= streets.REACH_M + streets.KEPT_REACH_M
    assert streets.KEPT_NEARBY_M <= inputs.REACH_M
    kept = _kept()
    assert kept, "no no_pavement stretch kept (#97: the Framfield Road terrace)"
    for rid, s in kept:
        keeper = Region.load(rid)
        strip = _strip(s)
        assert strip.difference(_box(keeper).buffer(streets.KEPT_REACH_M, join_style="mitre")).is_empty, s["road"]
        for p in sorted(REGIONS_DIR.glob("*.json")):
            other = Region.load(p.stem)
            if other.id == rid or not strip.intersects(_box(other).buffer(streets.REACH_M, join_style="mitre")):
                continue
            gap = _box(other).distance(_box(keeper))
            assert gap <= streets.KEPT_NEARBY_M, f"{s['road']}: {other.id} draws over it but is {gap:.0f} m off {rid}"


BANK_M = 1.0  # D97.1: a stretch is kept where the 1 m DTM climbs more than this across the band


def test_each_kept_stretch_still_stands_on_a_bank_beside_its_road():
    """What is kept still fits the data it was taken from (lesson D77): along each kept kerb line, the 1 m DTM at the
    band's outer edge (PAVEMENT_M out) stands more than BANK_M over the ground at the kerb at most points (the
    Framfield terrace: a median of 1.13 m, over 1 m at 84% of 32 points, 1.83 m the most), and the kerb line follows
    the edge of the carriageway of its ways as the region draws them (half the road's width off its centreline,
    within 0.1 m). An OSM refresh that moves the road, or a new alignment, would leave the strip off the band: take it
    again then."""
    import regions
    from test_floors import _drawn_ways
    from vuckfield import sources
    from vuckfield.terrain import Terrain
    unbuilt = set()
    for rid, s in _kept():
        r = Region.load(rid)
        if not (r.cache_dir / "dtm_1m.tif").exists():  # (a checkout with no data: mutate.py's copy)
            unbuilt.add(rid)
            continue
        kerb = shapely.LineString(s["kerb"])
        c = np.arange(0.5, kerb.length - 0.4, 1.0)
        p = np.asarray(shapely.get_coordinates(shapely.line_interpolate_point(kerb, c)))
        q = np.asarray(shapely.get_coordinates(shapely.line_interpolate_point(kerb, c + 0.01)))
        t = (q - p) / np.linalg.norm(q - p, axis=1)[:, None]
        left = np.column_stack([-t[:, 1], t[:, 0]])
        dtm = Terrain.from_geotiff(sources.fetch_dtm(r))
        climb = dtm.sample(*(p + streets.PAVEMENT_M * left).T) - dtm.sample(*p.T)
        assert np.median(climb) > BANK_M and (climb > BANK_M).mean() >= 0.6, (
            f"{s['road']} ({rid}): the DTM climbs {np.median(climb):.2f} m across the band (median), over {BANK_M} m "
            f"at {(climb > BANK_M).mean():.0%} of the points")
        if not regions.built(rid):
            unbuilt.add(rid)  # its alignment is the built region's
            continue
        ways = _drawn_ways(rid, s)
        assert set(ways) == set(s["ways"]), f"{s['road']}: ways {set(s['ways']) - set(ways)} gone from {rid}'s map"
        off = [abs(shapely.distance(w.line(), shapely.points(p)) - meshes.road_width(w) / 2) for w in ways.values()]
        assert np.min(off, axis=0).max() <= 0.1, f"{s['road']} ({rid}): its kerb line has left the carriageway's edge"
    if unbuilt:
        pytest.skip(f"the other stretches pass; their kerbs not checked, not built: {sorted(unbuilt)}")


UNDER_M = 0.1  # #97's done-when: no paving at the terrace lies more than this under the ground drawn
ENDS_M = 3.0   # ...measured this far past each strip, where the band ramps down (#89) to its cut end


def test_no_paving_lies_under_the_ground_at_a_kept_stretch():
    """#97 on the built world. At the Framfield terrace the band lay under the drawn ground: in hempstead 28.1 m^2 more
    than 0.1 m under (22.0 more than 0.3 m), the deepest 1.30 m at 547908/120760; in town-centre 10.4 m^2 (0.66 m),
    on main at f923385 (`scratchpad\\town-s22\\under97.py`). Now none is drawn on the strip, and the band's
    ramped ends past it lie on the ground (streets.band_ends)."""
    import regions
    import trimesh
    from test_world import _drawn_grid
    bary = (np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)], float) / 3 + 1 / 3) / 2
    kept = [(f"{s['road']} from E {s['kerb'][0][0]:.0f}", _strip(s)) for _, s in _kept()]
    assert kept
    unchecked, measured = set(), 0
    for p in sorted(regions.ROOT.joinpath("regions").glob("*.json")):
        r = Region.load(p.stem)
        mine = [(name, s.buffer(ENDS_M, join_style="mitre").intersection(_box(r))) for name, s in kept
                if s.buffer(ENDS_M).intersects(_box(r))]
        if not mine:
            continue
        if not regions.built(r.id):
            unchecked.add(r.id)  # the other regions are still measured
            continue
        o = regions.manifest(r.id)["coordinates"]["origin_bng"]
        tops = []
        for g in trimesh.load(regions.path(r.id) / "roads.glb", force="scene").geometry.values():
            if getattr(g.visual.material, "name", "")[2:] in streets.PAVED_MATERIALS.values():  # its tops (#127)
                t = g.vertices[g.faces[g.face_normals[:, 1] > 0.5]]
                tops.append(np.stack([t[..., 0] + o["e"], o["n"] - t[..., 2], t[..., 1]], axis=-1))
        t = np.concatenate(tops)
        q = np.einsum("sk,tkd->tsd", bary, t)
        depth = _drawn_grid(r).sample(q[..., 0], q[..., 1]) - q[..., 2]
        w = np.broadcast_to(0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
                                         - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1]))[:, None] / len(bary),
                            depth.shape)
        for name, zone in mine:
            inside = shapely.contains_xy(zone, q[..., 0], q[..., 1])
            under = float(w[inside & (depth > UNDER_M)].sum())
            k = np.unravel_index(np.argmax(np.where(inside, depth, -np.inf)), depth.shape)
            assert under == 0.0, (f"{name} ({r.id}): {under:.2f} m^2 of paving more than {UNDER_M} m under the ground, "
                                  f"the deepest {depth[k]:.2f} m at {q[k][0]:.1f}/{q[k][1]:.1f}")
            measured += 1
    if unchecked:
        pytest.skip(f"the other regions pass ({measured} measured); not built or stale: {sorted(unchecked)}")
