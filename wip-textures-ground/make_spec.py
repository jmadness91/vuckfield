"""The ground batch's camera spec (world level): world viewpoints by name, and BNG from/look cameras turned into the
world frame's experiment.ps1 cameras (heights over the region's DTM). usage: python -I make_spec.py <repo> <out.json>"""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "pipeline"))
sys.path.insert(0, str(root / "pipeline" / "tools"))
import render_glb as rg  # noqa: E402

from vuckfield import sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

world = json.loads((root / "world.json").read_text())
origin = (world["origin_bng"]["e"], world["origin_bng"]["n"])
manifest = json.loads((root / "build" / "world" / "manifest.json").read_text())
vps = {v["id"]: v for v in manifest["viewpoints"]}

VIEWPOINTS = [("g01-forge-aerial", "forge-rise--aerial"), ("g02-harlands-aerial", "harlands--aerial"),
              ("g03-ringles-aerial", "ringles-cross--aerial"), ("g04-west-park-aerial", "west-park--aerial"),
              ("g05-boothland-wood", "forge-rise--seam-south-boothland-wood")]
CUSTOM = [  # id, region (for its DTM), from (E, N, h over ground), look (E, N, h over ground)
    ("g06-pleasure-ground", "forge-rise", (547110, 120230, 1.7), (547120, 120450, 1.2)),
    ("g07-hempstead-meadow-east", "hempstead", (548600, 121700, 1.7), (548900, 121750, 1.0)),
    ("g08-new-town-gardens", "new-town", (547450, 120350, 35.0), (547520, 120420, 0.0)),
    ("g09-views-wood", "ringles-cross", (548026, 122542, 1.7), (548100, 122600, 1.5)),
    ("g10-hempstead-fields-edge", "hempstead", (548400, 121000, 60.0), (549000, 121300, 0.0)),
]
cams = []
for cid, vid in VIEWPOINTS:
    v = vps[vid]
    cams.append({"id": cid, "location_cm": [round(c, 1) for c in v["location_cm"]],
                 "pitch": round(v["rotation_deg"]["pitch"], 2), "yaw": round(v["rotation_deg"]["yaw"], 2)})
for cid, rid, frm, look in CUSTOM:
    t = Terrain.from_geotiff(sources.fetch_dtm(Region.load(rid)))
    ze = float(t.sample(frm[0], frm[1])) + frm[2]
    zl = float(t.sample(look[0], look[1])) + look[2]
    pitch, yaw = rg.unreal_angles((frm[0], frm[1], ze), (look[0], look[1], zl))
    x, y, z = rg.bng_to_unreal(frm[0], frm[1], ze, origin)
    cams.append({"id": cid, "location_cm": [round(x, 1), round(y, 1), round(z, 1)], "pitch": round(pitch, 2),
                 "yaw": round(yaw, 2)})
spec = {"name": "ground-batch", "level": "world", "viewpoints": [], "cameras": cams, "variants": ["base"],
        "settle_s": 8.0}
Path(sys.argv[2]).write_text(json.dumps(spec, indent=2) + "\n")
for c in cams:
    print(f'{c["id"]}={",".join(str(v) for v in c["location_cm"])},{c["pitch"]},{c["yaw"]}')
