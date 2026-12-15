"""Gate checks for #172 / #159 on the built regions: manifest textures.drive and M_drive's images in roads.glb."""
import json
import struct
import sys
from pathlib import Path

BUILD = Path(r"c:\source\vuckfield-textures\build\regions")
bad = 0


def glb_json(path):
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + length])


for region in sorted(p.name for p in BUILD.iterdir() if (p / "manifest.json").exists()):
    man = json.loads((BUILD / region / "manifest.json").read_text())
    tex = man.get("textures", {})
    drive, park = tex.get("drive"), tex.get("car_park")
    g = glb_json(BUILD / region / "roads.glb")
    images = [i.get("name") for i in g.get("images", [])]
    mats = {m["name"]: m for m in g.get("materials", [])}
    line = f"{region:15s} drive={drive} car_park={park}"
    if "M_drive" in mats:
        m = mats["M_drive"]
        idx = []
        for key in ("normalTexture", "occlusionTexture"):
            if key in m:
                idx.append(images[g["textures"][m[key]["index"]]["source"]])
        pbr = m.get("pbrMetallicRoughness", {})
        for key in ("baseColorTexture", "metallicRoughnessTexture"):
            if key in pbr:
                idx.append(images[g["textures"][pbr[key]["index"]]["source"]])
        line += f" M_drive images={sorted(set(idx))}"
        if "T_drive_N" not in idx or "T_drive_ORM" not in idx:
            bad += 1
            line += "  <-- MISSING"
    else:
        line += " (no M_drive)"
    if drive != "ambientcg:PavingStones118":
        bad += 1
        line += "  <-- drive set"
    print(line)
sys.exit(1 if bad else 0)
