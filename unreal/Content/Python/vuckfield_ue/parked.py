"""Parked cars' stand-ins (#157): each row of a region's cars.json drawn as a car of boxes, until a car pack (#160).

The shape, from the manifest's `bodies` (length, width without mirrors, height; since D157.6 the wheel points, half
the wheelbase and half the track) and PROFILES (per body name):
- a painted body from CLEARANCE_M up to the belt line, as long and wide as the car;
- a cabin of dark glass on it, shorter, set back and a little narrower (a van's is a cab at the front, with a painted
  load box behind it);
- a painted roof slab on the cabin, its top at the car's height;
- four tyres standing on the wheel plane at the body's wheel points, their outer faces just proud of its sides.

Where: cars.json's rows, read by field name, in trees.json's frame: x_cm east and y_cm south of the region's origin,
heights in AOD cm. A car stands at (x_cm, y_cm, wheels_z_cm), turned by FRotator(pitch_deg, yaw_deg, roll_deg) about
the middle of its wheel plane (buildings' stance on #157: the plane through the four wheels' ground points). A
cars.json without those columns stands each car level on ground_z_cm, the ground under its middle.

The frame is Unreal's: x east, y south, z up; a car's own x is its nose, y its right, z up. Rotations follow UE's
FRotationMatrix and FMatrix::Rotator (rotation(), rotator()), so a part's turn composes with the car's here, in
Python, where the tests can reach it; the editor only adds the instances.

The geometry needs no editor (cameras.py and pick_cameras.py read the cars as solid boxes through boxes()); place()
does, and is handed the importer's spawn, instanced-component and ground-trace helpers.
"""
from __future__ import annotations

import json
import math
import os

try:
    import unreal
except ImportError:  # cameras.py, pick_cameras.py and the tests read the shapes outside the editor
    unreal = None
try:
    from . import materials
except ImportError:  # loaded on its own, as those do: they build no material (the tests set it)
    materials = None

CLEARANCE_M = 0.16  # the body's underside over the wheel plane
ROOF_M = 0.05  # the roof slab's thickness
TYRE_W_M = 0.22
TYRE_PROUD_M = 0.01  # a tyre's outer face stands this far out of the body's side, so it shows as a wheel
# Per body name (cars.py's BODIES): belt line (the side windows' foot) as a share of the height, about 0.65 on a car
# (a Golf's ~0.97 m of 1.46 m); the cabin's length and its middle (+ forward) as shares of the length; each side of
# the cabin in from the body's by `inset` of the width (the glass leans in: ~1.45 m across on a 1.8 m car); the wheel
# radius (m); each axle this share of the length from the middle, for a manifest without the wheel points (before
# D157.6). A van's cabin is its cab; its load box (cargo) is painted.
PROFILES = {
    "city_car": {"belt": 0.64, "cabin": 0.56, "cabin_at": -0.04, "inset": 0.09, "wheel_r": 0.28, "axle": 0.32},
    "supermini": {"belt": 0.65, "cabin": 0.52, "cabin_at": -0.06, "inset": 0.09, "wheel_r": 0.30, "axle": 0.31},
    "family_hatch": {"belt": 0.66, "cabin": 0.52, "cabin_at": -0.07, "inset": 0.09, "wheel_r": 0.31, "axle": 0.31},
    "compact_suv": {"belt": 0.67, "cabin": 0.55, "cabin_at": -0.06, "inset": 0.09, "wheel_r": 0.34, "axle": 0.31},
    "executive_saloon": {"belt": 0.66, "cabin": 0.44, "cabin_at": -0.04, "inset": 0.09, "wheel_r": 0.32, "axle": 0.30},
    "estate": {"belt": 0.66, "cabin": 0.60, "cabin_at": -0.10, "inset": 0.09, "wheel_r": 0.32, "axle": 0.30},
    "mpv": {"belt": 0.62, "cabin": 0.66, "cabin_at": -0.05, "inset": 0.09, "wheel_r": 0.32, "axle": 0.31},
    "van": {"belt": 0.58, "cabin": 0.20, "cabin_at": 0.27, "inset": 0.03, "wheel_r": 0.34, "axle": 0.30,
            "cargo": True},
}
DEFAULT_PROFILE = PROFILES["family_hatch"]  # a body the table does not name (a new one in cars.py) still draws
REQUIRED = ("x_cm", "y_cm", "ground_z_cm", "yaw_deg", "body", "colour")
STANCE = ("wheels_z_cm", "pitch_deg", "roll_deg")  # all three, or none (then level on ground_z_cm)
KINDS = ("paint", "glass", "tyre")  # one instanced mesh per material: paint per palette colour, glass, tyre


def parts(body: dict) -> list[tuple[str, tuple, tuple]]:
    """A body's parts in its own frame, metres: [(kind, centre (x nose, y right, z up), size (x, y, z))]. The wheel
    plane is z = 0, the car's middle x = y = 0. A tyre's size is (diameter, width, diameter), its axis along y."""
    p = PROFILES.get(body["name"], DEFAULT_PROFILE)
    L, W, H = body["length_m"], body["width_m"], body["height_m"]
    belt = p["belt"] * H
    cab_l, cab_x, cab_w = p["cabin"] * L, p["cabin_at"] * L, W * (1 - 2 * p["inset"])
    out = [("paint", (0.0, 0.0, (CLEARANCE_M + belt) / 2), (L, W, belt - CLEARANCE_M)),
           ("glass", (cab_x, 0.0, (belt + H - ROOF_M) / 2), (cab_l, cab_w, H - ROOF_M - belt)),
           ("paint", (cab_x, 0.0, H - ROOF_M / 2), (cab_l, cab_w, ROOF_M))]
    if p.get("cargo"):  # a van's load box: from the cab's back to the tail, belt to roof, the body's width
        back, tail = cab_x - cab_l / 2, -L / 2
        out.append(("paint", ((back + tail) / 2, 0.0, (belt + H) / 2), (back - tail, W, H - belt)))
    # the tyres' middles: the manifest's wheel points (D157.6: where buildings read the wheel plane), else (a build
    # before it) the axle share and the track that puts the tyres' outer faces TYRE_PROUD_M out of the sides
    r = p["wheel_r"]
    ax = body.get("half_wheelbase_m", p["axle"] * L)
    y = body.get("half_track_m", W / 2 + TYRE_PROUD_M - TYRE_W_M / 2)
    out += [("tyre", (sx * ax, sy * y, r), (2 * r, TYRE_W_M, 2 * r)) for sx in (1, -1) for sy in (1, -1)]
    return out


def rotation(pitch: float, yaw: float, roll: float) -> tuple[tuple, tuple, tuple]:
    """UE's FRotationMatrix(FRotator(pitch, yaw, roll)), degrees, as its three rows: the turned x, y and z axes."""
    p, y, r = (math.radians(a) for a in (pitch, yaw, roll))
    sp, cp, sy, cy, sr, cr = math.sin(p), math.cos(p), math.sin(y), math.cos(y), math.sin(r), math.cos(r)
    return ((cp * cy, cp * sy, sp),
            (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
            (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp))


def rotator(m) -> tuple[float, float, float]:
    """UE's FMatrix::Rotator: (pitch, yaw, roll), degrees, of a rotation given as its three rows."""
    x, y, z = m
    pitch = math.degrees(math.atan2(x[2], math.hypot(x[0], x[1])))
    yaw = math.degrees(math.atan2(x[1], x[0]))
    sy = rotation(pitch, yaw, 0.0)[1]
    roll = math.degrees(math.atan2(_dot(z, sy), _dot(y, sy)))
    return pitch, yaw, roll


def _dot(a, b):
    return sum(i * j for i, j in zip(a, b))


def _turn(v, m):
    """v (in the frame m's rows are the axes of) in the outer frame: v.x X + v.y Y + v.z Z."""
    return tuple(v[0] * m[0][i] + v[1] * m[1][i] + v[2] * m[2][i] for i in range(3))


TYRE_TURN = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # FRotator(roll=90): a cylinder's axis onto y


def rows(doc: dict) -> list[dict]:
    """cars.json's rows as dicts by its `fields`. A missing required field, or a stance given in part, is an error."""
    fields = doc["fields"]
    missing = [f for f in REQUIRED if f not in fields]
    if missing:
        raise ValueError(f"cars.json lacks {missing} (fields: {fields})")
    stance = [f for f in STANCE if f in fields]
    if stance and len(stance) != len(STANCE):
        raise ValueError(f"cars.json gives {stance} of {list(STANCE)}: all three or none")
    return [dict(zip(fields, row)) for row in doc["cars"]]


def stance(row: dict) -> tuple[float, float, float]:
    """(z_cm, pitch_deg, roll_deg) the car stands at: its wheel plane, else level on the ground under its middle."""
    if "wheels_z_cm" in row:
        return float(row["wheels_z_cm"]), float(row["pitch_deg"]), float(row["roll_deg"])
    return float(row["ground_z_cm"]), 0.0, 0.0


def instances(row: dict, bodies: list[dict], offset=(0.0, 0.0, 0.0)) -> list[dict]:
    """A car's parts placed: [{"kind", "location_cm" (x, y, z), "rotator" (pitch, yaw, roll), "scale" (x, y, z) in
    metres (the engine's cube and cylinder are 1 m), "size" (x, y, z) m}], offset cm from the region's origin."""
    z, pitch, roll = stance(row)
    yaw = float(row["yaw_deg"])
    car = rotation(pitch, yaw, roll)
    origin = (row["x_cm"] + offset[0], row["y_cm"] + offset[1], z + offset[2])
    out = []
    for kind, centre, size in parts(bodies[int(row["body"])]):
        d = _turn(centre, car)
        at = tuple(o + 100.0 * c for o, c in zip(origin, d))
        if kind == "tyre":  # a cylinder's axis is its z: turned onto the car's y, so its round faces are the sides
            turned = tuple(_turn(axis, car) for axis in TYRE_TURN)
            out.append({"kind": kind, "location_cm": at, "rotator": rotator(turned),
                        "scale": (size[0], size[2], size[1]), "size": size})
        else:
            out.append({"kind": kind, "location_cm": at, "rotator": (pitch, yaw, roll), "scale": size, "size": size})
    return out


BOX_FACES = ((0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2),
             (2, 4, 6), (1, 3, 5), (3, 7, 5))


def boxes(row: dict, bodies: list[dict]) -> list[list[tuple]]:
    """Each part of a car as a box's 8 corners in the region's frame, cm (x east, y south, z up), tyres as boxes
    round their cylinders: the sight tests' solids."""
    z, pitch, roll = stance(row)
    car = rotation(pitch, float(row["yaw_deg"]), roll)
    origin = (row["x_cm"], row["y_cm"], z)
    out = []
    for _, centre, size in parts(bodies[int(row["body"])]):
        corners = []
        for sz in (-1, 1):
            for sy in (-1, 1):
                for sx in (-1, 1):
                    local = (centre[0] + sx * size[0] / 2, centre[1] + sy * size[1] / 2, centre[2] + sz * size[2] / 2)
                    corners.append(tuple(o + 100.0 * c for o, c in zip(origin, _turn(local, car))))
        out.append(corners)
    return out


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


# ---- In the editor -----------------------------------------------------------------------------------------------
CUBE = "/Engine/BasicShapes/Cube.Cube"  # 1 m, centred on its pivot
CYLINDER = "/Engine/BasicShapes/Cylinder.Cylinder"  # 1 m across and 1 m tall along z, centred on its pivot
MATERIAL = "/Game/Vuckfield/Materials/M_Car"
INSTANCES = "/Game/Vuckfield/Materials/Cars"
PAINT_ROUGHNESS = 0.35
GLASS = ((0.012, 0.014, 0.018), 0.08)  # linear colour, roughness: dark tinted glass with sharp reflections
TYRE = ((0.018, 0.018, 0.018), 0.9)
_MASTER = []  # M_Car, built once an editor session


def _master():
    """M_Car: opaque, lit; base colour the vector parameter Colour, roughness the scalar Roughness. Rebuilt the first
    time a session needs it, so a change here always lands (as M_Foliage)."""
    if _MASTER:
        return _MASTER[0]
    lib, mel = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    if lib.does_asset_exist(MATERIAL):
        mat = lib.load_asset(MATERIAL)
        materials.clear(mat, mel)  # one delete_all leaves about half the last build's nodes (#175)
    else:
        folder, name = MATERIAL.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material,
                                                                       unreal.MaterialFactoryNew())
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    colour = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -400, 0)
    colour.set_editor_property("parameter_name", "Colour")
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -400, 200)
    rough.set_editor_property("parameter_name", "Roughness")
    rough.set_editor_property("default_value", PAINT_ROUGHNESS)
    if not (mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
            and mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)):
        raise RuntimeError("M_Car: could not connect its parameters")
    mel.recompile_material(mat)
    lib.save_asset(MATERIAL)
    _MASTER.append(mat)
    return mat


def _instance(name, colour, roughness):
    """MI_Car_<name> on M_Car with its colour (linear) and roughness, made or updated, saved."""
    lib, mel = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    path = f"{INSTANCES}/MI_Car_{name}"
    mi = (lib.load_asset(path) if lib.does_asset_exist(path) else
          unreal.AssetToolsHelpers.get_asset_tools().create_asset(f"MI_Car_{name}", INSTANCES,
                                                                   unreal.MaterialInstanceConstant,
                                                                   unreal.MaterialInstanceConstantFactoryNew()))
    mi.set_editor_property("parent", _master())
    mel.set_material_instance_vector_parameter_value(mi, "Colour", unreal.LinearColor(*colour, 1.0))
    mel.set_material_instance_scalar_parameter_value(mi, "Roughness", roughness)
    mel.update_material_instance(mi)
    lib.save_asset(path)
    return mi


def _centred(mesh, half_cm):
    """Is an engine shape what INSTANCES' scales assume: centred on its pivot, half_cm (x, y, z) to each side?"""
    box = mesh.get_bounding_box()
    lo, hi = box.min, box.max
    return all(abs(l + h) < 1.0 and abs((h - l) / 2 - e) < 1.0
               for l, h, e in ((lo.x, hi.x, half_cm[0]), (lo.y, hi.y, half_cm[1]), (lo.z, hi.z, half_cm[2])))


def place(cars, src, actors, offset, prefix, spawn, instanced, ground):
    """Draw a region's cars: one actor `<prefix>Cars`, one instanced mesh per material, every car's parts. cars: the
    manifest's `cars` entry; src: the region's build folder; spawn and instanced: the importer's _spawn and
    _instanced; ground(x, y, z_from, z_to): the first blocking hit's z (cm) on a line down, or None, traced before
    any car is placed. Returns counts for the verifier."""
    with open(os.path.join(src, cars["file"]), encoding="utf-8") as f:
        cars_rows = rows(json.load(f))
    bodies, palette = cars["bodies"], cars["palette"]
    out = {"expected": len(cars_rows),
           "stance": "wheels" if cars_rows and "wheels_z_cm" in cars_rows[0] else "ground"}
    gaps = []  # the drawn ground the editor finds under each car's middle less the pipeline's (a hedge: metres up)
    for r in cars_rows:
        x, y, gz = r["x_cm"] + offset[0], r["y_cm"] + offset[1], r["ground_z_cm"] + offset[2]
        hit = ground(x, y, gz + 300.0, gz - 300.0)
        gaps.append(None if hit is None else round(hit - gz, 1))
    out["ground_gaps_cm"] = gaps  # verify.py judges them (CAR_GROUND_CM)
    cube, cylinder = unreal.load_asset(CUBE), unreal.load_asset(CYLINDER)
    out["shapes_centred"] = bool(cube and cylinder and _centred(cube, (50.0, 50.0, 50.0))
                                 and _centred(cylinder, (50.0, 50.0, 50.0)))
    if not out["shapes_centred"]:
        raise RuntimeError(f"{CUBE} or {CYLINDER} is not a 1 m shape centred on its pivot: the cars' parts would shift")
    holder = spawn(actors, unreal.Actor, f"{prefix}Cars", f"{prefix}Cars")
    materials = {("tyre", None): _instance("tyre", *TYRE), ("glass", None): _instance("glass", *GLASS)}
    transforms = {}  # (kind, colour index or None) -> [Transform]
    for r in cars_rows:
        colour = int(r["colour"])
        for part in instances(r, bodies, offset):
            key = (part["kind"], colour if part["kind"] == "paint" else None)
            p, yw, rl = part["rotator"]
            transforms.setdefault(key, []).append(unreal.Transform(
                unreal.Vector(*part["location_cm"]), unreal.Rotator(roll=rl, pitch=p, yaw=yw),
                unreal.Vector(*part["scale"])))
    placed = {k: 0 for k in KINDS}
    for (kind, colour), ts in sorted(transforms.items(), key=lambda kv: (kv[0][0], -1 if kv[0][1] is None else kv[0][1])):
        if (kind, colour) not in materials:
            c = palette[colour]
            materials[(kind, colour)] = _instance(c["name"], tuple(srgb_to_linear(v) for v in c["srgb"]),
                                                  PAINT_ROUGHNESS)
        comp = instanced(holder, cylinder if kind == "tyre" else cube, kind != "tyre")  # the walker meets bodies
        comp.set_material(0, materials[(kind, colour)])
        comp.add_instances(ts, False, True)
        placed[kind] += comp.get_instance_count()
    want = {k: 0 for k in KINDS}
    for r in cars_rows:
        for kind, _, _ in parts(bodies[int(r["body"])]):
            want[kind] += 1
    out.update(placed=placed, want=want, components=len(transforms))
    return out
