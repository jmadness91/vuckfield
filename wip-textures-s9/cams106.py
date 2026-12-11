"""#106's cameras: for each party wall (BNG point on it, the roof's height there, the slope's unit normal), a camera
8 m out down the slope, 0.6 m over the roof's height at the wall, looking at that point. Prints camera-file lines."""
import json
import math

WALLS = [  # id, note, (E, N, z), normal
    ("towncentre-459236763", "town-centre 459236762/459236763 (clay): courses 0.50 of a course apart at the wall before",
     (547736.75, 120717.92, 32.53), (-0.104, 0.574, 0.812)),
    ("towncentre-522967733", "town-centre 522967731/522967733 (clay): 0.48 of a course apart before",
     (547579.82, 120862.61, 30.12), (0.035, 0.471, 0.881)),
    ("harlands-452836126", "harlands 452836118/452836126 (slate): 0.46 of a course apart before",
     (547923.96, 119548.38, 52.13), (-0.153, 0.263, 0.952)),
    ("newtown-454072596", "new-town 454072595/454072596 (clay): 0.37 of a course apart before",
     (547823.16, 120549.44, 36.65), (0.679, 0.138, 0.721)),
    ("ringles-484605859", "ringles-cross 484605847/484605859 (clay): 0.49 of a course apart before",
     (548137.16, 122173.54, 41.05), (-0.47, 0.109, 0.876)),
]
for cid, note, (e, n, z), (nx, ny, _nz) in WALLS:
    h = math.hypot(nx, ny)
    dx, dy = nx / h, ny / h  # downhill
    tanp = h / _nz
    le, ln, lz = e + 1.5 * dx, n + 1.5 * dy, z - 1.5 * tanp  # on the camera side, 1.5 m down the slope
    f = (e + 8 * dx, n + 8 * dy, lz + 1.2)
    print("    " + json.dumps({"id": cid, "from": f"{f[0]:.1f},{f[1]:.1f},{f[2]:.2f}aod",
                               "look": f"{le:.1f},{ln:.1f},{lz:.2f}aod", "note": note}) + ",")
