"""Parked cars' stand-ins (#157; unreal/Content/Python/vuckfield_ue/parked.py): the shape of each body, a car turned
onto its wheel plane by buildings' stance (UE's FRotator), cars.json read by field name, the editor's placing under a
fake unreal, the verifier's check, and the sight tests (cameras.py, pick_cameras.py) seeing the cars as solid."""
import importlib.util
import json
import math
import random
import types
from pathlib import Path

import numpy as np
import pytest

from vuckfield import cars as pipeline_cars

ROOT = Path(__file__).resolve().parents[2]
UE = ROOT / "unreal" / "Content" / "Python" / "vuckfield_ue"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


parked = load("parked", UE / "parked.py")
verify = load("ue_verify_parked", UE / "verify.py")
MATERIALS = load("ue_materials_parked", UE / "materials.py")
BODIES = [{"name": b[0], "length_m": b[1], "width_m": b[2], "height_m": b[3], "half_wheelbase_m": b[5],
           "half_track_m": b[6]} for b in pipeline_cars.BODIES]  # as the manifest's cars.bodies (D157.6)
OLD_BODIES = [{k: v for k, v in b.items() if not k.startswith("half_")} for b in BODIES]  # a build before D157.6
PALETTE = [{"name": p[0], "srgb": list(p[1])} for p in pipeline_cars.PALETTE]
FIELDS = ["x_cm", "y_cm", "ground_z_cm", "yaw_deg", "body", "colour", "where"]


def body_index(name):
    return next(i for i, b in enumerate(BODIES) if b["name"] == name)


# ---- the shape --------------------------------------------------------------------------------------------------
def test_every_body_the_pipeline_makes_has_its_own_profile():
    """cars.py's BODIES and PROFILES name the same shapes: a new body there needs its belt line and cabin here."""
    assert {b["name"] for b in BODIES} == set(parked.PROFILES)


def _tyres(body):
    return sorted((round(c[0], 9), round(c[1], 9)) for kind, c, _ in parked.parts(body) if kind == "tyre")


def _four(along, across):
    return sorted((round(sx * along, 9), round(sy * across, 9)) for sx in (1, -1) for sy in (1, -1))


@pytest.mark.parametrize("body", BODIES, ids=lambda b: b["name"])
def test_the_tyres_stand_at_the_manifests_wheel_points(body):
    """D157.6: each tyre's middle at a wheel point the manifest publishes (half the wheelbase along, half the track
    across), where buildings read the wheel plane the car stands on."""
    assert _tyres(body) == _four(body["half_wheelbase_m"], body["half_track_m"])
    odd = {**body, "half_wheelbase_m": 1.0, "half_track_m": 0.5}  # read from the body, not made again here
    assert _tyres(odd) == _four(1.0, 0.5)


@pytest.mark.parametrize("body", OLD_BODIES, ids=lambda b: b["name"])
def test_a_build_before_the_wheel_points_stands_its_tyres_at_the_profiles_axles(body):
    p, W = parked.PROFILES[body["name"]], body["width_m"]
    assert _tyres(body) == _four(p["axle"] * body["length_m"], W / 2 + parked.TYRE_PROUD_M - parked.TYRE_W_M / 2)


def test_the_wheel_points_move_the_tyres_from_the_profiles_axles_by_millimetres():
    """The importer's axle shares were within 6 mm of the wheel points (buildings' test, D157.6): the tyres move along
    the car by no more, and not across."""
    for new, old in zip(BODIES, OLD_BODIES):
        moved = [(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(_tyres(new), _tyres(old))]
        assert max(m[0] for m in moved) <= 0.006 and max(m[1] for m in moved) == pytest.approx(0.0, abs=1e-9), new


@pytest.mark.parametrize("body", BODIES + [{"name": "a-new-body", "length_m": 4.2, "width_m": 1.8, "height_m": 1.5}],
                         ids=lambda b: b["name"])
def test_a_body_fills_its_size_from_the_wheel_plane_to_its_roof(body):
    """Length, width and height as cars.py gives them; tyres on the wheel plane (z 0), their outer faces just proud of
    the body's sides; glass on the body at the belt line, the roof on the glass, its top at the car's height."""
    L, W, H = body["length_m"], body["width_m"], body["height_m"]
    ps = parked.parts(body)
    assert all(s > 0 for _, _, size in ps for s in size)
    lo = lambda c, s, i: c[i] - s[i] / 2  # noqa: E731
    hi = lambda c, s, i: c[i] + s[i] / 2  # noqa: E731
    assert min(lo(c, s, 2) for _, c, s in ps) == pytest.approx(0.0, abs=1e-9)
    assert max(hi(c, s, 2) for _, c, s in ps) == pytest.approx(H)
    solid = [(k, c, s) for k, c, s in ps if k != "tyre"]
    assert min(lo(c, s, 0) for _, c, s in solid) == pytest.approx(-L / 2)
    assert max(hi(c, s, 0) for _, c, s in solid) == pytest.approx(L / 2)
    assert max(hi(c, s, 1) for _, c, s in solid) == pytest.approx(W / 2)
    body_box = ps[0]
    assert body_box[0] == "paint" and lo(body_box[1], body_box[2], 2) == pytest.approx(parked.CLEARANCE_M)
    glass = [p for p in ps if p[0] == "glass"]
    assert len(glass) == 1 and lo(glass[0][1], glass[0][2], 2) == pytest.approx(hi(body_box[1], body_box[2], 2))
    roof = ps[2]
    assert roof[0] == "paint" and lo(roof[1], roof[2], 2) == pytest.approx(hi(glass[0][1], glass[0][2], 2))
    tyres = [p for p in ps if p[0] == "tyre"]
    assert len(tyres) == 4
    for _, c, s in tyres:
        assert s[0] == s[2] and lo(c, s, 2) == pytest.approx(0.0, abs=1e-9)  # round, standing on the plane
        assert abs(c[1]) + s[1] / 2 == pytest.approx(W / 2 + parked.TYRE_PROUD_M)
    assert sorted((c[0] > 0, c[1] > 0) for _, c, _ in tyres) == [(False, False), (False, True), (True, False),
                                                                 (True, True)]


def test_a_van_has_a_cab_of_glass_and_a_painted_load_box_behind_it():
    van = BODIES[body_index("van")]
    ps = parked.parts(van)
    (glass,) = [p for p in ps if p[0] == "glass"]
    load_box = ps[3]
    assert load_box[0] == "paint"
    assert glass[1][0] > 0 > load_box[1][0]  # the cab forward of the middle, the load behind
    assert load_box[1][0] - load_box[2][0] / 2 == pytest.approx(-van["length_m"] / 2)
    assert load_box[1][0] + load_box[2][0] / 2 == pytest.approx(glass[1][0] - glass[2][0] / 2)
    assert load_box[1][2] + load_box[2][2] / 2 == pytest.approx(van["height_m"])


# ---- the turn ---------------------------------------------------------------------------------------------------
def test_the_rotation_is_ues_frotationmatrix_and_reads_back():
    """FRotationMatrix's rows for known turns (UE's left-handed frame: yaw 90 turns x onto y; pitch up lifts x; roll
    right lowers y), and FMatrix::Rotator reads every turn back."""
    np.testing.assert_allclose(parked.rotation(0, 90, 0), [[0, 1, 0], [-1, 0, 0], [0, 0, 1]], atol=1e-12)
    np.testing.assert_allclose(parked.rotation(30, 0, 0)[0], [math.cos(math.pi / 6), 0, 0.5], atol=1e-12)
    assert parked.rotation(0, 0, 30)[1][2] == pytest.approx(-0.5)  # positive roll: the right side (+y) goes down
    rng = random.Random(157)
    for _ in range(500):
        r = (rng.uniform(-60, 60), rng.uniform(-179, 179), rng.uniform(-60, 60))
        np.testing.assert_allclose(parked.rotator(parked.rotation(*r)), r, atol=1e-9)


def row(body="family_hatch", yaw=30.0, z=4500.0, stance=None, x=1200.0, y=-800.0, colour=2):
    r = {"x_cm": x, "y_cm": y, "ground_z_cm": z, "yaw_deg": yaw, "body": body_index(body), "colour": colour,
         "where": 0}
    if stance:
        r.update(zip(parked.STANCE, stance))
    return r


@pytest.mark.parametrize("yaw", [0.0, 37.0, 120.0, 200.0, 300.0])
@pytest.mark.parametrize("grad", [(0.0, 0.0), (0.08, -0.03), (-0.12, 0.10), (0.0, 0.15)])
@pytest.mark.parametrize("body", ["city_car", "compact_suv", "van"])
def test_a_car_on_a_slope_stands_all_four_tyres_on_its_wheel_plane(yaw, grad, body):
    """Buildings' stance (#157): pitch = atan(the plane's rise along the nose), roll = atan2(its rise to the left,
    hypot(1, the rise along the nose)), the car turned by FRotator(pitch, yaw, roll) about the middle of its wheel
    plane. Every tyre then touches that plane at its lowest point, its axle along the car's y, and the body's floor
    lies parallel to it, CLEARANCE_M over it."""
    gx, gy = grad  # the plane's rise per unit east (x) and south (y)
    nose = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw)))
    left = (math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)))
    s_nose, s_left = gx * nose[0] + gy * nose[1], gx * left[0] + gy * left[1]
    pitch = math.degrees(math.atan(s_nose))
    roll = math.degrees(math.atan2(s_left, math.hypot(1.0, s_nose)))
    r = row(body, yaw, stance=(4510.0, pitch, roll))
    plane = lambda p: 4510.0 + gx * (p[0] - r["x_cm"]) + gy * (p[1] - r["y_cm"])  # noqa: E731
    car = parked.rotation(pitch, yaw, roll)
    normal = np.array([-gx, -gy, 1.0]) / math.sqrt(gx * gx + gy * gy + 1.0)
    np.testing.assert_allclose(car[2], normal, atol=1e-9)
    parts = parked.instances(r, BODIES)
    tyres = [p for p in parts if p["kind"] == "tyre"]
    assert len(tyres) == 4
    for t in tyres:
        axis = parked.rotation(*t["rotator"])[2]  # the cylinder's own z, after its turn
        np.testing.assert_allclose(axis, car[1], atol=1e-9)
        radius_cm = t["scale"][0] * 50.0
        assert t["scale"][0] == t["scale"][1]  # round in the cylinder's own x and y
        bottom = np.array(t["location_cm"]) - radius_cm * np.array(car[2])
        assert bottom[2] == pytest.approx(plane(bottom), abs=0.01)
    floor = parts[0]
    centre = np.array(floor["location_cm"])
    under = centre - 50.0 * floor["scale"][2] * np.array(car[2])  # the body box's floor below its middle
    height_over_plane = (under - np.array([r["x_cm"], r["y_cm"], 4510.0])) @ normal
    assert height_over_plane == pytest.approx(parked.CLEARANCE_M * 100, abs=0.01)
    assert floor["rotator"] == (pitch, yaw, roll)


def test_without_buildings_stance_a_car_stands_level_on_the_ground_under_its_middle():
    r = row(yaw=90.0, z=4321.0)
    parts = parked.instances(r, BODIES, offset=(100.0, -200.0, 50.0))
    assert all(p["rotator"] == (0.0, 90.0, 0.0) for p in parts if p["kind"] != "tyre")
    tyres = [p for p in parts if p["kind"] == "tyre"]
    for t in tyres:
        assert t["location_cm"][2] - t["scale"][0] * 50.0 == pytest.approx(4321.0 + 50.0)
    xs = [p["location_cm"][0] for p in parts]
    ys = [p["location_cm"][1] for p in parts]
    # yaw 90: the nose points south (+y); the car's middle is its row's point, moved by the offset
    assert (min(xs) + max(xs)) / 2 == pytest.approx(1200.0 + 100.0, abs=1.0)
    assert max(ys) - min(ys) > max(xs) - min(xs)


def test_boxes_are_the_parts_corners_where_the_editor_draws_them():
    """cameras.py's solids: each part's 8 corners round the location the editor gives it."""
    r = row(stance=(4500.0, 4.0, -2.0))
    boxes = parked.boxes(r, BODIES)
    parts = parked.instances(r, BODIES)
    assert len(boxes) == len(parts)
    for corners, p in zip(boxes, parts):
        np.testing.assert_allclose(np.mean(corners, axis=0), p["location_cm"], atol=1e-6)
        size = 100.0 * np.array(p["size"])
        span = np.ptp(np.array(corners) @ np.array(parked.rotation(4.0, 30.0, -2.0)).T, axis=0)
        np.testing.assert_allclose(span, size, atol=1e-6)


# ---- cars.json ----------------------------------------------------------------------------------------------------
def test_rows_are_read_by_field_name_and_a_stance_is_all_or_nothing():
    doc = {"fields": ["colour", "x_cm", "body", "y_cm", "yaw_deg", "ground_z_cm"], "cars": [[3, 10.0, 1, 20.0, 45.0, 99.0]]}
    (r,) = parked.rows(doc)
    assert (r["x_cm"], r["y_cm"], r["colour"], r["body"]) == (10.0, 20.0, 3, 1)
    assert parked.stance(r) == (99.0, 0.0, 0.0)
    with pytest.raises(ValueError, match="yaw_deg"):
        parked.rows({"fields": ["x_cm", "y_cm", "ground_z_cm", "body", "colour"], "cars": []})
    with pytest.raises(ValueError, match="all three or none"):
        parked.rows({"fields": FIELDS + ["wheels_z_cm", "pitch_deg"], "cars": []})
    doc = {"fields": FIELDS + list(parked.STANCE), "cars": [[0, 0, 100.0, 0, 0, 0, 0, 96.5, 2.0, -1.0]]}
    assert parked.stance(parked.rows(doc)[0]) == (96.5, 2.0, -1.0)


def test_the_pipelines_cars_json_reads():
    """The fields cars.py writes (FIELDS) are the ones this reads; with buildings' stance or without."""
    assert set(parked.REQUIRED) <= set(pipeline_cars.FIELDS)
    stance = [f for f in parked.STANCE if f in pipeline_cars.FIELDS]
    assert stance in ([], list(parked.STANCE))


# ---- in the editor (a fake unreal) ------------------------------------------------------------------------------
class Obj:
    def __init__(self, kind, **props):
        self.kind, self.props = kind, dict(props)

    def set_editor_property(self, k, v):
        self.props[k] = v

    def get_editor_property(self, k):
        return self.props[k]


class Comp(Obj):
    def __init__(self, holder, mesh, collide):
        super().__init__("ism", mesh=mesh, collide=collide)
        self.holder, self.material, self.transforms = holder, None, []

    def set_material(self, i, m):
        assert i == 0
        self.material = m

    def add_instances(self, ts, return_indices, world_space):
        assert world_space
        self.transforms += ts

    def get_instance_count(self):
        return len(self.transforms)


def fake_unreal(centred=True, half=50.0):
    """centred: the engine shapes centred on their pivots (else from z 0 up); half: their half size, cm."""
    u = types.SimpleNamespace()
    u.assets, u.saved, u.events = {}, [], []
    box = types.SimpleNamespace(min=types.SimpleNamespace(x=-half, y=-half, z=-half if centred else 0.0),
                                max=types.SimpleNamespace(x=half, y=half, z=half if centred else 2 * half))
    shape = lambda name: types.SimpleNamespace(name=name, get_bounding_box=lambda: box)  # noqa: E731
    u.load_asset = lambda path: {parked.CUBE: shape("cube"), parked.CYLINDER: shape("cylinder")}.get(path)
    u.Actor = "Actor"
    u.Vector = lambda *a: tuple(a)
    u.Rotator = lambda roll, pitch, yaw: ("rot", pitch, yaw, roll)
    u.Transform = lambda loc, rot, scale: {"loc": loc, "rot": rot, "scale": scale}
    u.LinearColor = lambda *a: a
    for name in ("Material", "MaterialFactoryNew", "MaterialInstanceConstant", "MaterialInstanceConstantFactoryNew",
                 "MaterialExpressionVectorParameter", "MaterialExpressionScalarParameter"):
        setattr(u, name, type(name, (), {}))
    u.MaterialProperty = types.SimpleNamespace(MP_BASE_COLOR="base", MP_ROUGHNESS="rough")

    def create_asset(name, folder, cls, factory):
        a = Obj(cls, name=name)
        u.assets[f"{folder}/{name}"] = a
        return a

    u.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: types.SimpleNamespace(create_asset=create_asset))
    u.EditorAssetLibrary = types.SimpleNamespace(does_asset_exist=lambda p: p in u.assets,
                                                 load_asset=lambda p: u.assets[p], save_asset=u.saved.append)
    links = {}

    def connect(node, out, prop):
        links[prop] = node
        return True

    def param(mi, kind):
        def set_(m, name, value):
            m.props[(kind, name)] = value
        return set_

    def create_expression(m, cls, x, y):
        m.__dict__.setdefault("nodes", []).append(Obj(cls))
        return m.nodes[-1]

    def delete_all_as_ue58(m):  # (n - 1) // 2 of n left, bounded: test_ue_water.delete_all_as_ue58 says why
        m.deletes = getattr(m, "deletes", 0) + 1
        assert m.deletes < 100, "delete_all_material_expressions called without end"
        slots, live = list(m.nodes), list(m.nodes)
        for i in range(len(slots)):
            if any(n is slots[i] for n in live):
                live = [n for n in live if n is not slots[i]]
                slots[:len(live)] = live
        m.nodes[:] = live

    u.MaterialEditingLibrary = types.SimpleNamespace(
        delete_all_material_expressions=delete_all_as_ue58,
        get_num_material_expressions=lambda m: len(m.__dict__.get("nodes", [])),
        create_material_expression=create_expression,
        connect_material_property=connect, recompile_material=lambda m: None,
        set_material_instance_vector_parameter_value=param(None, "vector"),
        set_material_instance_scalar_parameter_value=param(None, "scalar"),
        update_material_instance=lambda mi: None)
    u.links = links
    return u


@pytest.fixture
def editor(monkeypatch):
    def make(centred=True, half=50.0):
        u = fake_unreal(centred, half)
        monkeypatch.setattr(parked, "unreal", u)
        monkeypatch.setattr(parked, "_MASTER", [])
        monkeypatch.setattr(parked, "materials", MATERIALS)  # loaded on its own, parked.py has no package
        return u
    return make


def write_cars(tmp_path, rows_, fields=FIELDS):
    (tmp_path / "cars.json").write_text(json.dumps({"fields": fields, "cars": rows_}))
    return {"file": "cars.json", "count": len(rows_), "bodies": BODIES, "palette": PALETTE}


def place(u, tmp_path, cars, ground=lambda x, y, z0, z1: (z0 + z1) / 2, offset=(0.0, 0.0, 0.0), prefix=""):
    holders, comps = [], []

    def spawn(actors, cls, label, folder):
        u.events.append(("spawn", label))
        h = types.SimpleNamespace(label=label, folder=folder, cls=cls)
        holders.append(h)
        return h

    def instanced(holder, mesh, collide):
        c = Comp(holder, mesh, collide)
        comps.append(c)
        return c

    def traced(x, y, z0, z1):
        u.events.append(("trace", x, y, z0, z1))
        return ground(x, y, z0, z1)

    out = parked.place(cars, str(tmp_path), "actors", offset, prefix, spawn, instanced, traced)
    return out, holders, comps


def test_place_draws_each_car_whole_with_one_instanced_mesh_a_material(editor, tmp_path):
    """Three cars, two of one colour: paint per colour on the cube, glass and tyres each one component; tyres on the
    cylinder and out of collision; every part of every car instanced where instances() puts it."""
    u = editor()
    rows_ = [[100.0, 200.0, 4500.0, 0.0, body_index("supermini"), 0, 0],
             [900.0, 200.0, 4510.0, 90.0, body_index("van"), 0, 1],
             [100.0, 900.0, 4490.0, 180.0, body_index("estate"), 5, 2]]
    cars = write_cars(tmp_path, rows_)
    out, holders, comps = place(u, tmp_path, cars, offset=(1000.0, 2000.0, 0.0), prefix="nursery-lane/")
    assert [h.label for h in holders] == ["nursery-lane/Cars"]
    want = {"paint": 2 + 3 + 2, "glass": 3, "tyre": 12}  # body and roof; a van's load box too
    assert out["placed"] == out["want"] == want and out["expected"] == 3 and out["stance"] == "ground"
    by = {(c.props["mesh"].name, c.material.props["name"]): c for c in comps}
    assert set(by) == {("cube", "MI_Car_black"), ("cube", "MI_Car_red"), ("cube", "MI_Car_glass"),
                       ("cylinder", "MI_Car_tyre")}
    assert [c.props["collide"] for c in comps if c.props["mesh"].name == "cylinder"] == [False]
    assert all(c.props["collide"] for c in comps if c.props["mesh"].name == "cube")
    assert by[("cube", "MI_Car_black")].get_instance_count() == 2 + 3  # the supermini's and the van's
    assert by[("cube", "MI_Car_red")].get_instance_count() == 2
    expected = [p for r in rows_ for p in parked.instances(dict(zip(FIELDS, r)), BODIES, (1000.0, 2000.0, 0.0))]
    got = [t for c in comps for t in c.transforms]
    assert len(got) == len(expected)
    for p in expected:
        rot = ("rot", *p["rotator"])
        assert any(np.allclose(t["loc"], p["location_cm"]) and np.allclose(t["rot"][1:], rot[1:])
                   and np.allclose(t["scale"], p["scale"]) for t in got), p
    red = u.assets[f"{parked.INSTANCES}/MI_Car_red"]
    assert red.props[("vector", "Colour")][:3] == pytest.approx(
        tuple(parked.srgb_to_linear(v) for v in PALETTE[5]["srgb"]))
    assert red.props["parent"] is u.assets[parked.MATERIAL]
    assert set(u.links) == {"base", "rough"}


def test_m_car_rebuilt_over_the_saved_asset_holds_only_its_own_nodes(editor):
    """Each session rebuilds M_Car over the saved asset. UE 5.8's delete_all_material_expressions leaves (n - 1) // 2
    of n nodes (materials.py, #175): today's two go in one call, but a saved M_Car of more (an earlier or later graph)
    must not leave its nodes beside the new ones."""
    u = editor()
    parked._master()
    saved = u.assets[parked.MATERIAL]
    saved.nodes += [Obj("old") for _ in range(5)]  # the saved asset, a bigger graph than this one
    for session in range(3):
        parked._MASTER.clear()
        mat = parked._master()
        assert mat is saved and [n.kind.__name__ for n in mat.nodes] == ["MaterialExpressionVectorParameter",
                                                                         "MaterialExpressionScalarParameter"], session


def test_the_ground_under_each_car_is_traced_before_any_car_stands_there(editor, tmp_path):
    """A trace from 3 m over each car's ground_z_cm to 3 m under it, before the cars' actor is spawned (else a car's
    own body would be the hit); the gaps are reported per car, None where nothing was hit."""
    u = editor()
    rows_ = [[0.0, 0.0, 4500.0, 0.0, 0, 1, 0], [500.0, 0.0, 4600.0, 0.0, 0, 1, 0], [900.0, 0.0, 4700.0, 0.0, 0, 1, 0]]
    cars = write_cars(tmp_path, rows_)
    hits = {0.0: lambda z0, z1: 4527.0, 500.0: lambda z0, z1: None, 900.0: lambda z0, z1: 4725.0 + 180.0}
    out, _, _ = place(u, tmp_path, cars, ground=lambda x, y, z0, z1: hits[x - 10.0](z0, z1),
                      offset=(10.0, -20.0, 25.0))
    assert out["ground_gaps_cm"] == [2.0, None, 180.0]  # against ground_z_cm + the offset's z
    kinds = [e[0] for e in u.events]
    assert kinds == ["trace", "trace", "trace", "spawn"]
    lines = [e[1:] for e in u.events if e[0] == "trace"]  # 3 m over each car's ground to 3 m under, at its middle
    assert lines == [(x + 10.0, -20.0, z + 25.0 + 300.0, z + 25.0 - 300.0)
                     for x, z in ((0.0, 4500.0), (500.0, 4600.0), (900.0, 4700.0))]


@pytest.mark.parametrize("centred, half", [(False, 50.0), (True, 100.0), (True, 49.0)])
def test_engine_shapes_that_are_not_centred_metres_stop_the_cars(editor, tmp_path, centred, half):
    """Off its pivot, or not 1 m (2 m; 98 cm): every part's scale assumes a centred metre."""
    u = editor(centred=centred, half=half)
    cars = write_cars(tmp_path, [[0.0, 0.0, 4500.0, 0.0, 0, 1, 0]])
    with pytest.raises(RuntimeError, match="centred"):
        place(u, tmp_path, cars)
    assert ("spawn", "Cars") not in u.events


def test_buildings_stance_is_used_when_cars_json_carries_it(editor, tmp_path):
    u = editor()
    cars = write_cars(tmp_path, [[0.0, 0.0, 4500.0, 45.0, 1, 1, 0, 4480.0, 3.0, -2.0]], FIELDS + list(parked.STANCE))
    out, _, comps = place(u, tmp_path, cars)
    assert out["stance"] == "wheels"
    body = next(t for c in comps if c.props["mesh"].name == "cube" for t in c.transforms)
    assert body["rot"] == ("rot", 3.0, 45.0, -2.0)


# ---- the verifier -----------------------------------------------------------------------------------------------
MANIFEST = {"files": {}, "cars": {"count": 2}}


def counts(**kw):
    parts = {"paint": 6, "glass": 2, "tyre": 8}
    out = {"expected": 2, "placed": dict(parts), "want": dict(parts), "ground_gaps_cm": [0.5, -3.0], "stance": "ground"}
    out.update(kw)
    return out


def car_check(cars, manifest=MANIFEST):
    res = verify.evaluate(manifest, {}, cars=cars)
    return next((c for c in res["checks"] if c["name"].startswith("every parked car")), None)


@pytest.mark.parametrize("cars, ok", [
    (counts(), True),
    (counts(ground_gaps_cm=[0.5, verify.CAR_GROUND_CM]), True),
    (counts(ground_gaps_cm=[0.5, verify.CAR_GROUND_CM + 0.1]), False),  # in a hedge, or floating
    (counts(ground_gaps_cm=[0.5, -40.0]), False),
    (counts(ground_gaps_cm=[0.5, None]), False),  # no ground under it
    (counts(ground_gaps_cm=[0.5]), False),  # a car not traced
    (counts(ground_gaps_cm=None), False),
    (counts(expected=1), False),  # cars.json and the manifest disagree
    (counts(placed={"paint": 6, "glass": 2, "tyre": 7}), False),  # a part lost
    (counts(placed={"paint": 0, "glass": 0, "tyre": 0}, want={"paint": 0, "glass": 0, "tyre": 0}), False),
    ({}, False),  # the importer reported none
])
def test_the_verifier_wants_every_car_whole_and_on_its_ground(cars, ok):
    c = car_check(cars)
    assert c is not None and c["ok"] is ok, c


def test_a_region_without_cars_or_a_caller_without_the_count_is_not_checked():
    assert car_check({}, {"files": {}, "cars": {"count": 0}}) is None
    assert car_check({}, {"files": {}}) is None
    assert car_check(None) is None  # an older caller (the other verifier tests) passes nothing


# ---- the cars as built (real data: skips without a current build) -----------------------------------------------
TYRE_GROUND_M = 0.15  # a tyre's foot off the drawn ground, either way: worst 0.139 m on nursery-lane (rv157)
FLOOR_INTO_M = 0.10  # a body's floor into the drawn ground: worst 0.092 m (a drive's mouth, graded 0.12 m in 1 m)
WALK_CLEAR_M = 0.15  # a walk's line to a car's colliding parts: the walker's capsule (0.34 m) glances, not blocked


def built_cars():
    """[(region id, manifest, rows, origin (e, n))] for every current build whose manifest gives cars."""
    from vuckfield import inputs
    out = []
    for man in sorted((ROOT / "build" / "regions").glob("*/manifest.json")):
        rid = man.parent.name
        m = json.loads(man.read_text(encoding="utf-8"))
        if not (m.get("cars") or {}).get("count") or inputs.stale(rid):
            continue
        doc = json.loads((man.parent / m["cars"]["file"]).read_text(encoding="utf-8"))
        o = m["coordinates"]["origin_bng"]
        out.append((rid, m, parked.rows(doc), (o["e"], o["n"])))
    if not out:
        pytest.skip("no current build with cars: python -m vuckfield build changed")
    return out


def test_built_cars_stand_their_tyres_on_the_ground_and_keep_their_floors_out_of_it():
    """#157 (rv157 note 2): each drawn tyre's foot (the wheel plane under its middle, turned as the importer turns the
    car) within TYRE_GROUND_M of the drawn ground (terrain, roads), and the body's floor corners and middle no deeper
    than FLOOR_INTO_M into it. Since D157.6 buildings fit the plane at the wheel points and the tyres stand there, so
    what is left is the ground's twist under a car and Scene's own reading (it takes the landmark roads as solid, not
    ground); a frame or sign slip is metres off. TYRE_GROUND_M tightens once measured on a build with D157.6."""
    built = built_cars()  # skips first, without a build
    camtest = load("test_ue_cameras_built", ROOT / "pipeline" / "tests" / "test_ue_cameras.py")
    scene = camtest.cameras.Scene(ROOT / "build")
    tyres, floors = [], []
    for rid, m, rows_, (oe, on) in built:
        bodies = m["cars"]["bodies"]
        for r in rows_:
            z, pitch, roll = parked.stance(r)
            car = parked.rotation(pitch, float(r["yaw_deg"]), roll)
            for kind, centre, _ in parked.parts(bodies[int(r["body"])]):
                if kind == "tyre":
                    x, y, h = (a + 100.0 * b for a, b in zip((r["x_cm"], r["y_cm"], z), parked._turn(
                        (centre[0], centre[1], 0.0), car)))
                    tyres.append((rid, r["x_cm"], h / 100.0 - scene.ground(oe + x / 100.0, on - y / 100.0)))
            body = parked.boxes(r, bodies)[0][:4]
            for x, y, h in body + [tuple(sum(c[i] for c in body) / 4 for i in range(3))]:
                floors.append((rid, r["x_cm"], h / 100.0 - scene.ground(oe + x / 100.0, on - y / 100.0)))
    worst = max(tyres, key=lambda t: abs(t[2]))
    assert abs(worst[2]) <= TYRE_GROUND_M, f"a tyre {worst[2]:+.3f} m off the ground ({worst[0]}, x_cm {worst[1]})"
    low = min(floors, key=lambda f: f[2])
    assert low[2] >= -FLOOR_INTO_M, f"a floor {-low[2]:.3f} m into the ground ({low[0]}, x_cm {low[1]})"


def test_built_walks_pass_the_parked_cars():
    """#157 (rv157 note 3): every walk (the region's and the world's) keeps its line WALK_CLEAR_M off each car's
    colliding parts (body, cabin, roof; tyres do not collide), so the walker's capsule at most glances off one and
    slides by. Nursery-lane's six kerb cars stand 0.27-0.85 m from eight walks' lines (2026-12-14)."""
    from shapely.geometry import LineString, MultiPoint
    world = json.loads((ROOT / "build" / "world" / "manifest.json").read_text(encoding="utf-8")) \
        if (ROOT / "build" / "world" / "manifest.json").exists() else {"regions": [], "walks": []}
    near = []
    for rid, m, rows_, _ in built_cars():
        bodies = m["cars"]["bodies"]
        hulls = []
        for r in rows_:
            pts = [(c[0] / 100.0, c[1] / 100.0) for (kind, _, _), box in zip(parked.parts(bodies[int(r["body"])]),
                                                                             parked.boxes(r, bodies))
                   if kind != "tyre" for c in box]
            hulls.append((r["x_cm"], r["y_cm"], MultiPoint(pts).convex_hull))
        off = next((w["offset_cm"] for w in world["regions"] if w["id"] == rid), None)
        walks = [(f"{rid}/{w['id']}", [(p[0] / 100.0, p[1] / 100.0) for p in w["points_cm"]]) for w in m.get("walks", [])]
        if off is not None:
            walks += [(f"world/{w['id']}", [((p[0] - off[0]) / 100.0, (p[1] - off[1]) / 100.0) for p in w["points_cm"]])
                      for w in world.get("walks", [])]
        for name, pts in walks:
            line = LineString(pts)
            near += [(round(line.distance(h), 2), name, x, y) for x, y, h in hulls]
    assert near, "no walk to measure"
    assert min(near)[0] >= WALK_CLEAR_M, f"a walk passes a car at {min(near)}"


# ---- the sight tests --------------------------------------------------------------------------------------------
def region_with_a_car(tmp_path, stance=None, x=0.0, y=0.0, yaw=0.0):
    d = tmp_path / "regions" / "c"
    d.mkdir(parents=True)
    camtest = load("test_ue_cameras_helpers", ROOT / "pipeline" / "tests" / "test_ue_cameras.py")
    g = [(x, y, 30.0) for y in (-100, 100) for x in (-100, 100)]
    camtest.glb(d / "terrain.glb", [("M_tarmac", g, [[0, 1, 2], [1, 3, 2]])])
    fields = FIELDS + (list(parked.STANCE) if stance else [])
    r = [x, y, 3000.0, yaw, body_index("van"), 0, 1] + (list(stance) if stance else [])
    (d / "cars.json").write_text(json.dumps({"fields": fields, "cars": [r]}))
    (d / "manifest.json").write_text(json.dumps({
        "region": "c", "coordinates": {"origin_bng": {"e": 547500, "n": 120750},
                                       "extent_local_m": {"x_east": [-100, 100], "y_north": [-100, 100]}},
        "cars": {"file": "cars.json", "count": 1, "bodies": BODIES, "palette": PALETTE}}))
    return camtest, d


def test_a_parked_car_is_solid_to_the_sight_test(tmp_path):
    """A van (5 m long east-west, 1.95 m tall) at the region's origin: a line through it is blocked, its side is
    what a camera aimed at it meets, and an eye inside it is moved out."""
    camtest, _ = region_with_a_car(tmp_path)
    cameras = camtest.cameras
    scene = cameras.Scene(tmp_path)
    o = camtest.ORIGIN
    through = {"id": "t", "from": (547500.0, 120740.0, 1.2, "ground"), "look": (547500.0, 120760.0, 0.3, "ground")}
    out = cameras.place(scene, through, o)  # 10 m south, looking at the road 10 m north of the van
    assert out["moved"] and "c/cars car" in out["how"]
    side = {"id": "s", "from": (547500.0, 120740.0, 1.2, "ground"), "look": (547500.0, 120750.9, 1.2, "ground")}
    out = cameras.place(scene, side, o)
    assert not out["moved"] and "meets c/cars car at" in out["how"]
    inside = {"id": "i", "from": (547500.0, 120750.0, 1.2, "ground"), "look": (547530.0, 120750.0, 1.0, "ground")}
    assert "MOVED (the eye is in a car)" in cameras.place(scene, inside, o)["how"]


def test_the_sight_tests_place_and_turn_a_car_as_the_importer_does(tmp_path):
    """A van 10 m east and 6 m south of the region's origin (x_cm 1000, y_cm 600), nose 30 degrees south of east
    (bearing 120): its body's floor corners in BNG are where the importer's frame puts them, in cameras.py's
    triangles and in pick_cameras' plan box."""
    camtest, d = region_with_a_car(tmp_path, x=1000.0, y=600.0, yaw=30.0)
    van = BODIES[body_index("van")]
    L, W = van["length_m"], van["width_m"]
    e0, n0 = 547500.0 + 10.0, 120750.0 - 6.0
    nose = (math.cos(math.radians(30.0)), -math.sin(math.radians(30.0)))  # (east, north)
    right = (-math.sin(math.radians(30.0)), -math.cos(math.radians(30.0)))  # the car's y (south of its nose)
    corners = [(e0 + a * L / 2 * nose[0] + b * W / 2 * right[0], n0 + a * L / 2 * nose[1] + b * W / 2 * right[1])
               for a in (1, -1) for b in (1, -1)]
    T = camtest.cameras.car_triangles(json.loads((d / "cars.json").read_text()), BODIES, (547500.0, 120750.0))
    floor = T.reshape(-1, 3)[np.isclose(T.reshape(-1, 3)[:, 2], 30.0 + parked.CLEARANCE_M)]
    for c in corners:
        assert np.min(np.hypot(floor[:, 0] - c[0], floor[:, 1] - c[1])) < 1e-6, c
    pick = load("pick_cameras_parked_turned", ROOT / "unreal" / "Scripts" / "pick_cameras.py")
    (e_lo, n_lo, e_hi, n_hi, _), = pick.cars_tops(str(d), 547500.0, 120750.0)
    es, ns = [c[0] for c in corners], [c[1] for c in corners]
    assert e_lo <= min(es) and e_hi >= max(es) and n_lo <= min(ns) and n_hi >= max(ns)
    assert (e_lo + e_hi) / 2 == pytest.approx(e0, abs=0.05) and (n_lo + n_hi) / 2 == pytest.approx(n0, abs=0.05)


def test_pick_cameras_sees_a_parked_car_as_tall_as_it_stands(tmp_path):
    camtest, d = region_with_a_car(tmp_path, stance=(3010.0, 0.0, 0.0))
    pick = load("pick_cameras_parked", ROOT / "unreal" / "Scripts" / "pick_cameras.py")
    (e_lo, n_lo, e_hi, n_hi, top), = pick.cars_tops(str(d), 547500.0, 120750.0)
    assert top == pytest.approx(30.1 + 1.95)
    assert e_hi - e_lo == pytest.approx(5.0, abs=0.01) and n_hi - n_lo == pytest.approx(2.0 + 2 * 0.01, abs=0.01)
    assert (e_lo + e_hi) / 2 == pytest.approx(547500.0) and (n_lo + n_hi) / 2 == pytest.approx(120750.0)
    w = pick.Window([(str(d), 547500.0, 120750.0)], 547500.0, 120750.0)  # the grid the line tests read
    assert w.cell(w.top, 547500.2, 120750.2) == pytest.approx(30.1 + 1.95)  # over the car: its roof
    assert w.cell(w.top, 547500.2, 120755.2) == pytest.approx(30.0)  # 5 m off: the ground alone
    assert w.cell(w.ground, 547500.2, 120750.2) == pytest.approx(30.0)  # the terrain grid stays the terrain
