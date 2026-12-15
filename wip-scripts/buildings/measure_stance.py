"""Parked cars' tyres and floors against the drawn ground (#157, D157.6), as unreal's importer stands them: each car at
cars.json's wheels_z_cm turned by pitch and roll (vuckfield_ue/parked.py), each drawn tyre's foot against the ground
as drawn under it (terrain and roads, test_ue_cameras' Scene), the body's floor corners and middle likewise. The same
reading as unreal's `test_built_cars_stand_their_tyres_on_the_ground_and_keep_their_floors_out_of_it`, reported as a
distribution by where the car stands (drive, kerb, park) instead of one assert.

usage: python -I measure_stance.py <checkout> [<build dir>] [--json out.json]
  checkout: whose parked.py and test helpers to use; build dir: default <checkout>/build (holds regions/<id>/).
  Bodies' tyre points come from the manifest's cars.bodies as parked.parts reads them (half_wheelbase_m and
  half_track_m once D157.6 publishes them, else parked.PROFILES' axles).
"""
import importlib.util
import json
import sys
from pathlib import Path

argv = [a for a in sys.argv[1:] if not a.startswith("--")]
out_json = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
if out_json in argv:
    argv.remove(out_json)
checkout = Path(argv[0]).resolve()
build = Path(argv[1]).resolve() if len(argv) > 1 else checkout / "build"
sys.path.insert(0, str(checkout / "pipeline"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


UE = checkout / "unreal" / "Content" / "Python" / "vuckfield_ue"
parked = load("parked", UE / "parked.py")
camtest = load("test_ue_cameras_built", checkout / "pipeline" / "tests" / "test_ue_cameras.py")
scene = camtest.cameras.Scene(build)

rows_out = []
for man in sorted((build / "regions").glob("*/manifest.json")):
    rid = man.parent.name
    m = json.loads(man.read_text(encoding="utf-8"))
    if not (m.get("cars") or {}).get("count"):
        continue
    doc = json.loads((man.parent / m["cars"]["file"]).read_text(encoding="utf-8"))
    o = m["coordinates"]["origin_bng"]
    oe, on = o["e"], o["n"]
    bodies, where = m["cars"]["bodies"], m["cars"].get("where", ["drive", "kerb", "park"])
    for r in parked.rows(doc):
        z, pitch, roll = parked.stance(r)
        car = parked.rotation(pitch, float(r["yaw_deg"]), roll)
        tyres = []
        for kind, centre, _ in parked.parts(bodies[int(r["body"])]):
            if kind == "tyre":
                x, y, h = (a + 100.0 * b for a, b in zip((r["x_cm"], r["y_cm"], z),
                                                          parked._turn((centre[0], centre[1], 0.0), car)))
                tyres.append(h / 100.0 - scene.ground(oe + x / 100.0, on - y / 100.0))
        body = parked.boxes(r, bodies)[0][:4]
        floors = [h / 100.0 - scene.ground(oe + x / 100.0, on - y / 100.0)
                  for x, y, h in body + [tuple(sum(c[i] for c in body) / 4 for i in range(3))]]
        rows_out.append({"region": rid, "x_cm": r["x_cm"], "y_cm": r["y_cm"], "where": where[int(r["where"])],
                         "body": bodies[int(r["body"])]["name"], "pitch": pitch, "roll": roll,
                         "tyres": [round(t, 4) for t in tyres], "floors": [round(f, 4) for f in floors]})

if not rows_out:
    raise SystemExit(f"no cars in {build}")
print(f"{len(rows_out)} cars in {build}")
for w in ("drive", "kerb", "park", None):
    sel = [r for r in rows_out if w is None or r["where"] == w]
    if not sel:
        continue
    ty = [t for r in sel for t in r["tyres"]]
    fl = [f for r in sel for f in r["floors"]]
    worst_t = max(sel, key=lambda r: max(abs(t) for t in r["tyres"]))
    worst_f = min(sel, key=lambda r: min(r["floors"]))
    print(f"{w or 'all':6s} cars {len(sel):3d}  tyres {min(ty):+.3f}..{max(ty):+.3f} m, "
          f"off >2 cm {sum(abs(t) > 0.02 for t in ty)}/{len(ty)}, >3 cm {sum(abs(t) > 0.03 for t in ty)} "
          f"(worst {worst_t['region']} x_cm {worst_t['x_cm']} {worst_t['body']}); "
          f"floors lowest {min(fl):+.3f} m, in the ground {sum(f < 0 for f in fl)}/{len(fl)}, "
          f"deeper than 0.10 m {sum(f < -0.10 for f in fl)} (worst {worst_f['region']} x_cm {worst_f['x_cm']} "
          f"{worst_f['body']})")
if out_json:
    Path(out_json).write_text(json.dumps(rows_out, indent=1))
