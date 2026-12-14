"""Drives (#157, D157.2): the households' hard standing roads.glb draws (streets.drive_mesh), and what a drive keeps off
(hedges.build's cover, cars.place(hedges=))."""
import json
import math

import numpy as np
import pytest
import shapely
import trimesh

import regions  # tests/regions.py: real-data tests need locally built regions (D17)
from vuckfield import cars, streets, world
from vuckfield.osm import Way
from vuckfield.region import Region

E0, N0 = 547600.0, 119800.0  # a real origin: rounding and float noise as the town has them


def _region(max_e=E0 + 200.0):
    return Region(id="t", name="t", min_e=E0 - 200, min_n=N0 - 200, max_e=max_e, max_n=N0 + 200, origin_e=E0,
                  origin_n=N0, mesh_spacing_m=2.0)


class _Slope:
    """Ground that rises 5 % to the east and 10 % to the north: a top drawn at a constant height would miss it."""

    def sample(self, e, n):
        return 40.0 + 0.05 * (np.asarray(e, float) - E0) + 0.1 * (np.asarray(n, float) - N0)


class _Flat:
    def sample(self, e, n):
        return np.full(np.shape(e), 40.0)


def _bng(mesh: trimesh.Trimesh, region: Region) -> np.ndarray:
    v = np.asarray(mesh.vertices)  # glTF: x east, y up, z south
    return np.column_stack([v[:, 0] + region.origin_e, -v[:, 2] + region.origin_n, v[:, 1]])


def _upright(tri_xy: np.ndarray) -> np.ndarray:
    """Which triangles ((n, 3, 2) plan coordinates) are a skirt's: each has a vertex straight over another."""
    d = [np.linalg.norm(tri_xy[:, i] - tri_xy[:, j], axis=1) < 1e-6 for i, j in ((0, 1), (1, 2), (2, 0))]
    return d[0] | d[1] | d[2]


# --- how a drive is drawn -------------------------------------------------------------------------------------------

def test_a_drives_lift_is_the_pavements_on_its_edge_and_the_tarmacs_from_a_metre_off():
    """Flush with a pavement it meets (0.15 m over the ground behind it, where the streets graded the ground down to the
    pavement's foot), falling evenly to the tarmac's 0.03 m over DRIVE_RAMP_M (1 m); with no paving near, 0.03 m."""
    assert (streets.LIFT_PAVED_M, streets.DRIVE_LIFT_M, streets.DRIVE_RAMP_M) == (0.15, 0.03, 1.0)
    paved = shapely.box(E0 - 10, N0 - 2, E0 + 10, N0)
    xy = [(E0, N0 - 1.0), (E0, N0), (E0 + 3.0, N0 + 0.25), (E0, N0 + 0.5), (E0, N0 + 1.0), (E0, N0 + 3.0),
          (E0 + 10.3, N0 - 0.4)]  # past the pavement's end: 0.3 m from it
    assert streets.drive_lift(xy, paved) == pytest.approx([0.15, 0.15, 0.12, 0.09, 0.03, 0.03, 0.114], abs=1e-9)
    assert streets.drive_lift(xy, shapely.Polygon()) == pytest.approx([0.03] * len(xy), abs=1e-12)
    assert streets.drive_lift(xy, None) == pytest.approx([0.03] * len(xy), abs=1e-12)


class _Drawn:
    """steps.DrawnGround's streets: a pavement drawn `lift` over the ground, read only DRIVE_READ_M or more inside its
    plan (its very edge is not a top to read: the drawn edge lies on the 1 mm grid, the plan's need not)."""

    def __init__(self, paved, ground, lift):
        self.inner, self.ground, self.lift = paved.buffer(-streets.DRIVE_READ_M + 1e-4), ground, lift

    def streets(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        on = shapely.contains_xy(self.inner, e, n)
        return np.where(on, self.ground.sample(e, n) + self.lift, -np.inf)


@pytest.mark.parametrize("lift, edge", [(0.066, 0.066), (0.15, 0.15), (0.30, 0.15), (0.0, 0.03), (-np.inf, 0.15)])
def test_a_drive_meets_its_pavement_as_drawn_where_its_kerb_caps_it_lower(lift, edge):
    """Where the pavement is drawn lower than LIFT_PAVED_M (its kerb caps it, streets._kerb_cap: 6.6 cm at a Nursery
    Lane drive's mouth, which stood 8.4 cm over it), the drive meets it there, falling as evenly to the tarmac's 0.03 m
    a metre in; never above LIFT_PAVED_M nor under DRIVE_LIFT_M (a top on the ground would fight the grass's), and
    LIFT_PAVED_M where nothing is drawn. The pavement's top is read inside it, at the point nearest, on ground that
    slopes."""
    ground = _Slope()
    paved = shapely.box(E0 - 10, N0 - 2, E0 + 10, N0)
    drawn = _Drawn(paved, ground, lift)
    xy = [(E0, N0), (E0 + 3.0, N0 + 0.25), (E0, N0 + 0.5), (E0, N0 + 1.0), (E0, N0 + 3.0), (E0 + 10.3, N0 - 0.4)]
    ramp = np.array([1.0, 0.75, 0.5, 0.0, 0.0, 0.7])
    assert streets.drive_lift(xy, paved, ground, drawn) == pytest.approx(0.03 + (edge - 0.03) * ramp, abs=1e-9)
    assert streets.drive_lift(xy, paved, ground, None) == pytest.approx(0.03 + 0.12 * ramp, abs=1e-9)


def test_a_drive_is_drawn_flush_with_its_pavement_as_drawn():
    """drive_mesh hands the drawn streets on: the drive's mouth at the capped pavement's 6.6 cm over sloping ground."""
    region, ground = _region(), _Slope()
    pavement = shapely.box(E0 - 20, N0 - 1.3, E0 + 20, N0 + 0.7)
    drive = shapely.box(E0 + 0.3, N0 + 0.7, E0 + 2.9, N0 + 6.3)
    m = streets.drive_mesh([drive], region, ground, pavement, _Drawn(pavement, ground, 0.066))
    v = _bng(m, region)
    mouth = (np.abs(v[:, 1] - (N0 + 0.7)) < 1e-6) & (v[:, 2] - ground.sample(v[:, 0], v[:, 1]) > 0)
    assert mouth.sum() >= 2
    assert v[mouth, 2] - ground.sample(v[mouth, 0], v[mouth, 1]) == pytest.approx(0.066, abs=1e-9)


@pytest.mark.parametrize("deg", [0.0, 23.0])
def test_a_drive_is_drawn_on_the_ground_flush_with_its_pavement_with_a_skirt_all_round(deg):
    """A 2.6 x 5.6 m drive off a pavement's back, aslant the terrain's grid: its top covers it exactly (the ground's own
    triangles, nothing past it), each vertex drive_lift over the sloping ground; one skirt down into the ground along
    its whole outline, the pavement's side too (the pavement's own edge stands there, back to back); in its own
    material (M_drive: not the pavement's, which parked cars must keep off)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    rot = lambda x, y: (E0 + 0.3 + x * c - y * s, N0 + 0.7 + x * s + y * c)  # noqa: E731
    pavement = shapely.Polygon([rot(-20, -2), rot(20, -2), rot(20, 0), rot(-20, 0)])
    drive = shapely.Polygon([rot(0, 0), rot(2.6, 0), rot(2.6, 5.6), rot(0, 5.6)])
    region, ground = _region(), _Slope()
    m = streets.drive_mesh([drive], region, ground, pavement)
    assert m.visual.material.name == f"M_{streets.DRIVE_MATERIAL}" == "M_drive"
    v = _bng(m, region)
    tri = v[np.asarray(m.faces)]
    wall = _upright(tri[:, :, :2])
    tops = shapely.union_all(shapely.polygons(tri[~wall][:, :, :2]))
    assert tops.symmetric_difference(drive).area < 1e-6
    top = np.unique(np.asarray(m.faces)[~wall])
    want = ground.sample(v[top, 0], v[top, 1]) + streets.drive_lift(v[top, :2], pavement)
    assert np.abs(v[top, 2] - want).max() < 1e-6
    # the skirts: each wall's vertices on the outline, its foot SKIRT_BELOW_M under the ground, its top on the top's
    sv = v[np.unique(np.asarray(m.faces)[wall])]
    assert shapely.distance(shapely.points(sv[:, :2]), drive.exterior).max() < 1e-6
    under = sv[:, 2] - ground.sample(sv[:, 0], sv[:, 1])
    foot = np.abs(under + streets.SKIRT_BELOW_M) < 1e-6
    assert (foot | (np.abs(under - streets.drive_lift(sv[:, :2], pavement)) < 1e-6)).all()
    # and they run the whole outline: the walls' top edges, in plan, add up to its length
    head = [t[np.abs(t[:, 2] - ground.sample(t[:, 0], t[:, 1]) + streets.SKIRT_BELOW_M) > 1e-6][:, :2]
            for t in tri[wall]]
    run = shapely.line_merge(shapely.union_all([shapely.LineString(h) for h in head if len(h) == 2]))
    assert run.length == pytest.approx(drive.length, abs=1e-6)


def test_a_drive_across_the_regions_edge_is_cut_there_with_no_skirt_along_it():
    """The region draws what lies inside its box (as every street surface, D22), and no skirt along its edge; every
    drive handed over, a second one 12 m west too."""
    region = _region(max_e=E0 + 2.0)
    drive = shapely.box(E0 + 0.3, N0 + 0.7, E0 + 2.9, N0 + 6.3)
    other = shapely.box(E0 - 12.3, N0 + 0.7, E0 - 9.7, N0 + 6.3)
    m = streets.drive_mesh([drive, other], region, _Flat(), shapely.Polygon())
    v = _bng(m, region)
    tri = v[np.asarray(m.faces)]
    wall = _upright(tri[:, :, :2])
    assert shapely.union_all(shapely.polygons(tri[~wall][:, :, :2])).symmetric_difference(shapely.union_all(
        [drive, other]).intersection(shapely.box(region.min_e, region.min_n, region.max_e, region.max_n))).area < 1e-6
    assert np.abs(tri[~wall][:, :, 2] - (40.0 + streets.DRIVE_LIFT_M)).max() < 1e-6
    assert not (np.abs(tri[wall][:, :, 0] - region.max_e) < 1e-6).all(axis=1).any()  # no skirt along the edge
    assert (np.abs(tri[wall][:, :, 1] - (N0 + 0.7)) < 1e-6).all(axis=1).any()  # one along the south side


def test_a_drives_texture_runs_in_the_worlds_phase(monkeypatch):
    """Its top's UVs are the world's plan over the material's tile, whole tiles apart, whatever the tile (a block
    paving's 0.7 m here, which a region's origin, a whole metre, is not a whole number of): a drive across a seam would
    meet its own texture. Skirts run along their edge (_skirt), as the paving's."""
    from vuckfield import textures
    monkeypatch.setitem(textures.SPECS, streets.DRIVE_MATERIAL, textures.Spec(0.7, 0.9))
    region = _region()
    m = streets.drive_mesh([shapely.box(E0 + 0.3, N0 + 0.7, E0 + 2.9, N0 + 6.3)], region, _Flat(), shapely.Polygon())
    v = _bng(m, region)
    top = np.unique(np.asarray(m.faces)[~_upright(v[np.asarray(m.faces)][:, :, :2])])
    uv = np.asarray(m.visual.uv)[top] * 0.7
    off = np.mod(uv - v[top, :2] + 0.35, 0.7) - 0.35  # how far each is from a whole number of tiles
    assert np.abs(off).max() < 1e-6


def test_no_drive_draws_nothing():
    region = _region()
    assert streets.drive_mesh([], region, _Flat(), shapely.Polygon()) is None
    assert streets.drive_mesh([shapely.Polygon()], region, _Flat(), shapely.Polygon()) is None
    far = shapely.box(E0 + 300, N0, E0 + 303, N0 + 5)  # wholly past the region's box
    assert streets.drive_mesh([far], region, _Flat(), shapely.Polygon()) is None


# --- what a drive keeps off ----------------------------------------------------------------------------------------

def _street_and_house():
    """Main Street (residential) along E; a detached house 101 north of it, its front 12 m from the street's middle,
    with room for a drive either side of the path from its door."""
    main = Way(1, {"highway": "residential", "name": "Main Street"}, [(E0 - 100, N0), (E0 + 100, N0)])
    house = Way(101, {"building": "detached"}, [(E0 - 4, N0 + 12), (E0 + 4, N0 + 12), (E0 + 4, N0 + 19),
                                                (E0 - 4, N0 + 19), (E0 - 4, N0 + 12)])
    doors = {101: (np.array([(E0 - 0.5, N0 + 12.0), (E0 + 0.5, N0 + 12.0)]), None)}
    region = _region()
    plan = streets.plan([main], [house], [], region)
    return region, plan, shapely.union_all([plan.roads_near, plan.paved_near]), main, house, doors


def _place(region, plan, surfaces, house, doors, ways, hedges, slice_, wanted=2):
    real = cars.household_cars
    cars.household_cars = lambda i: wanted
    try:
        drives = []
        out, stats = cars.place(region, plan, surfaces, [house], [house], doors, _Flat(), ways, [], [], slice_,
                                drives, hedges=hedges)
        return out, stats, drives
    finally:
        cars.household_cars = real


def test_a_drive_keeps_off_a_hedge_as_off_a_trunk():
    """The survey saw the hedge; the drive is inferred from room, so the drive gives way (D157.2): a shrub where the
    nearest spot to the door's path would be moves the drive along the street, wholly off it, cars and all. A hedge
    out of the drive's way changes nothing."""
    region, plan, surfaces, main, house, doors = _street_and_house()
    slice_ = {"streets": ("Main Street",), "parks": ()}
    out0, stats0, drives0 = _place(region, plan, surfaces, house, doors, [main, house], [], slice_)
    assert stats0["drive_spots"] == 2 and len(drives0) == 1
    first = next(c for c in out0 if c.where == 0).footprint()
    shrub = shapely.box(*first.centroid.buffer(0.6).bounds)
    away = shapely.box(E0 + 40, N0 + 8, E0 + 42, N0 + 10)
    out, stats, drives = _place(region, plan, surfaces, house, doors, [main, house], [away, shrub], slice_)
    assert stats["drive_spots"] >= 1 and len(drives) == 1 and drives[0].intersection(shrub).area == 0
    assert all(c.footprint().intersection(shrub).area == 0 for c in out)
    assert drives[0].symmetric_difference(drives0[0]).area > 1.0  # it moved
    _, stats2, drives2 = _place(region, plan, surfaces, house, doors, [main, house], [away], slice_)
    assert stats2 == stats0 and drives2[0].equals_exact(drives0[0], 1e-9)


def test_a_car_parks_bays_keep_off_a_hedge():
    """A planted island in a car park takes the bays it would have held, as a tree's trunk does."""
    park = Way(500, {"amenity": "parking"}, [(E0, N0), (E0 + 60, N0), (E0 + 60, N0 + 26), (E0, N0 + 26), (E0, N0)])
    aisle = Way(501, {"highway": "service", "service": "parking_aisle"}, [(E0 - 5, N0 + 13), (E0 + 65, N0 + 13)])
    region = _region()
    plan = streets.plan([aisle], [], [], region)
    surfaces = shapely.union_all([plan.roads_near, plan.paved_near])
    island = shapely.box(E0 + 20, N0 + 17, E0 + 30, N0 + 25)
    slice_ = {"streets": (), "parks": (500,)}
    kiosk = Way(502, {"building": "kiosk"}, [(E0 + 200, N0 + 200), (E0 + 201, N0 + 200), (E0 + 201, N0 + 201),
                                             (E0 + 200, N0 + 201), (E0 + 200, N0 + 200)])
    out0, stats0, _ = _place(region, plan, surfaces, kiosk, {}, [park, aisle], [], slice_)
    out, stats, _ = _place(region, plan, surfaces, kiosk, {}, [park, aisle], [island], slice_)
    assert any(c.footprint().intersects(island) for c in out0)
    assert stats["bays"] == stats0["bays"] - 5  # 2.4 m bays laid from the aisle's start (-5): 19.0..31.0 meet it
    assert not any(c.footprint().intersects(island) for c in out)


# --- as built -------------------------------------------------------------------------------------------------------

def _glb(rid: str, key: str):
    """(vertices BNG (k, 3), faces (f, 3)) of a built region's glb."""
    m = regions.manifest(rid)
    scene = trimesh.load(regions.path(rid) / m["files"][key]["file"], force="scene")
    o = m["coordinates"]["origin_bng"]
    vs, fs, n = [], [], 0
    for g in scene.dump():
        v = np.asarray(g.vertices)
        vs.append(np.column_stack([v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1]]))
        fs.append(np.asarray(g.faces) + n)
        n += len(v)
    return np.vstack(vs), np.vstack(fs)


def _cars(rid: str):
    """Each car's (where, footprint BNG, ground under its middle AOD m) as cars.json gives it."""
    m = regions.manifest(rid)
    data = json.loads((regions.path(rid) / m["cars"]["file"]).read_text())
    f = data["fields"]
    o = m["coordinates"]["origin_bng"]
    out = []
    for row in data["cars"]:
        r = dict(zip(f, row))
        b = m["cars"]["bodies"][r["body"]]
        yaw = math.radians(r["yaw_deg"])
        nose = np.array([math.cos(yaw), -math.sin(yaw)])  # Unreal's yaw: 0 east, 90 south
        c = np.array([o["e"] + r["x_cm"] / 100, o["n"] - r["y_cm"] / 100])
        out.append((m["cars"]["where"][r["where"]], cars.rectangle(c, nose, b["length_m"], b["width_m"]),
                    r["ground_z_cm"] / 100))
    return out


def _tops(v, f):
    """The plan of a glb's faces that look up (not skirts or walls)."""
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    up = n[:, 2] > 0.2 * np.linalg.norm(n, axis=1)
    return shapely.union_all(shapely.polygons(tri[up][:, :, :2]))


def _with_cars():
    """(built regions with parked cars, as built from the inputs as they are now; those built from other inputs)."""
    from vuckfield import inputs
    ids = [rid for rid in world.load_definition()["regions"] if regions.built(rid)]
    ids = [rid for rid in ids if regions.manifest(rid).get("cars", {}).get("count")]
    stale = {rid: why for rid in ids if (why := inputs.stale(rid))}
    return [rid for rid in ids if rid not in stale], stale


def _drawn_roads(rid: str):
    """(the drives' tops, every other street surface's) in roads.glb, as steps.DrawnGround reads them, and the drives'
    plan."""
    from vuckfield import steps
    m = regions.manifest(rid)
    o = m["coordinates"]["origin_bng"]
    parts = trimesh.load(regions.path(rid) / m["files"]["roads"]["file"], force="scene").dump()
    drive = [g for g in parts if g.visual.material.name == f"M_{streets.DRIVE_MATERIAL}"]
    rest = [g for g in parts if g.visual.material.name != f"M_{streets.DRIVE_MATERIAL}"]
    plan = shapely.union_all([_tops(np.column_stack([g.vertices[:, 0] + o["e"], -g.vertices[:, 2] + o["n"],
                                                     g.vertices[:, 1]]), np.asarray(g.faces)) for g in drive])
    return (steps.DrawnGround(None, drive, (o["e"], o["n"])), steps.DrawnGround(None, rest, (o["e"], o["n"])), plan)


def test_built_cars_stand_off_the_hedges_and_drive_cars_on_their_drive():
    """Over every built region with parked cars: no car stands in a hedge (3 drive cars did on nursery-lane, up to
    2.5 m^2, before drives kept off them), and each drive car stands on the drive roads.glb draws: every point of its
    footprint (0.1 m in) on one of roads.glb's tops, the drive's (it is off every street surface), and its ground_z_cm
    the drive's top under its middle (so the cars' stance reads the drive, not the ground 3 cm under it). And every
    drive meets the pavement beside it flush, as drawn: within 1 cm, read 1 cm either side of its outline every 5 cm
    (one mouth stood 8.4 cm over a pavement its kerb capped lower, over 1.1 m)."""
    ids, stale = _with_cars()
    if not ids:
        pytest.skip("no built region with parked cars" + (f" built from the inputs as they are (stale: {sorted(stale)})"
                                                          if stale else ""))
    for rid in ids:
        hv = _glb(rid, "hedges") if "hedges" in regions.manifest(rid)["files"] else None
        hedge = _tops(*hv) if hv is not None else shapely.Polygon()
        roads = _tops(*_glb(rid, "roads"))
        shapely.prepare(roads)
        drive_top, street_top, drive_plan = _drawn_roads(rid)
        drawn = regions.manifest(rid)["counts"].get("drives_m2", 0.0)
        on_drives = 0
        for where, fp, z in _cars(rid):
            assert fp.intersection(hedge).area < 1e-6, (rid, where, fp.centroid.wkt)
            if where != "drive":
                continue
            on_drives += 1
            inner = fp.buffer(-0.1, join_style="mitre")
            xy = shapely.get_coordinates(shapely.points(np.stack(np.meshgrid(
                np.linspace(inner.bounds[0], inner.bounds[2], 12), np.linspace(inner.bounds[1], inner.bounds[3], 12)),
                axis=-1).reshape(-1, 2)))
            xy = xy[shapely.contains_xy(inner, xy[:, 0], xy[:, 1])]
            off = ~shapely.contains_xy(roads, xy[:, 0], xy[:, 1])
            assert not off.any(), (rid, fp.centroid.wkt, int(off.sum()))
            c = fp.centroid
            assert abs(z - drive_top.streets(np.array([c.x]), np.array([c.y]))[0]) < 0.005, (rid, c.wkt, z)
        assert drawn > 0 or not on_drives, rid
        # flush: each 5 cm of the drives' outline, the drive's top 1 cm in against the street's 1 cm out
        steps_ = []
        for ring in shapely.get_rings(shapely.get_parts(drive_plan)):  # a MultiPolygon's own rings are none
            p = shapely.line_interpolate_point(ring, np.arange(0.025, ring.length, 0.05))
            q = shapely.line_interpolate_point(ring, np.arange(0.025, ring.length, 0.05) + 0.001)
            a, b = shapely.get_coordinates(p), shapely.get_coordinates(q)
            t = (b - a) / np.linalg.norm(b - a, axis=1)[:, None]
            nrm = np.column_stack([t[:, 1], -t[:, 0]])
            into = shapely.contains_xy(drive_plan, *(a + 0.01 * nrm).T)
            nrm[~into] *= -1
            inside, outside = a + 0.01 * nrm, a - 0.01 * nrm
            dz, sz = drive_top.streets(*inside.T), street_top.streets(*outside.T)
            beside = np.isfinite(dz) & np.isfinite(sz)
            steps_.append(np.abs(dz - sz)[beside])
        steps_ = np.concatenate(steps_) if steps_ else np.zeros(0)
        assert len(steps_) >= 20 * on_drives, (rid, len(steps_))  # every drive meets a pavement (nursery-lane's 8: 572)
        assert not len(steps_) or steps_.max() < 0.01, (rid, round(float(steps_.max()), 3), int((steps_ >= 0.01).sum()))
    if stale:  # the rest were checked; say what was not
        pytest.skip(f"checked {ids}; not {sorted(stale)}, built from other inputs: python -m vuckfield build changed")
