"""#127 step 2 (textures' push, on town's paved_by): streets.py's skirts take textures.kerb_uv (u along the rim, v down
from its top; one split per closed rim, textures.rim_starts) at both call sites (surface_mesh, paved_meshes); the
materials tables are set; meshes' footway decks are `footway`. Exact text, once each; prints what it could not find.

usage: python -I patch127_streets.py <pipeline/vuckfield>"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
EDITS = {
    "streets.py": [
        ("from . import bridges, meshes\n", "from . import bridges, meshes, textures\n", 1),
        ("    sharp = (deg != 2) | ((d_in * d_out).sum(axis=1) < np.cos(np.radians(SKIRT_CREASE_DEG)))\n"
         "    edge = np.repeat(np.arange(len(rim)), 2)\n",
         "    sharp = (deg != 2) | ((d_in * d_out).sum(axis=1) < np.cos(np.radians(SKIRT_CREASE_DEG)))\n"
         "    sharp |= textures.rim_starts(rim, tv, sharp)  # a closed rim's kerb starts somewhere (textures.kerb_uv)\n"
         "    edge = np.repeat(np.arange(len(rim)), 2)\n", 1),
        ("def _skirt(tv: np.ndarray, rim: np.ndarray, region: Region, surface) -> tuple[np.ndarray, np.ndarray]:\n"
         '    """(vertices, faces) of the skirt from the rim\'s edges down into the ground; faces j and j + len(rim) are rim edge\n'
         '    j\'s quad."""\n',
         "def _skirt(tv: np.ndarray, rim: np.ndarray, region: Region, surface\n"
         "           ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:\n"
         '    """(vertices, faces, uv in metres) of the skirt from the rim\'s edges down into the ground; faces j and\n'
         "    j + len(rim) are rim edge j's quad. uv: metres along the rim's top from where its chain starts, and down from\n"
         '    the top (textures.kerb_uv: a kerb\'s units and joints run along it, #127)."""\n', 1),
        ("    return np.concatenate([upper, lower]), sf\n",
         "    return np.concatenate([upper, lower]), sf, textures.kerb_uv(local, upper, lower)\n", 1),
        ("def _skirt_uv(sv: np.ndarray) -> np.ndarray:\n"
         "    return np.column_stack([sv[:, 0] + sv[:, 1], sv[:, 2]])  # metres along (roughly) and up\n\n\n", "", 1),
        ("        sv, sf = _skirt(tv, rim, region, surface)\n", "        sv, sf, suv = _skirt(tv, rim, region, surface)\n", 2),
        ("        parts.append((sv, sf, _skirt_uv(sv)))\n", "        parts.append((sv, sf, suv))\n", 1),
        ("            parts.append((sv, np.vstack(skirt_faces[mat]), _skirt_uv(sv)))\n",
         "            parts.append((sv, np.vstack(skirt_faces[mat]), suv))\n", 1),
        ("    sv = None\n", "    sv = suv = None\n", 1),
        ("# The materials (the textures lane's to set, #127 step 2): each piece's top; and its skirts, by where they stand (a\n"
         "# `kerb` on a carriageway's edge, an `edge` elsewhere: a pavement's back, a path's sides) and the piece they hang from\n"
         'PAVED_MATERIALS = {"footway": "paving", "paving": "paving", "path": "paving"}\n'
         'SKIRT_MATERIALS = {(side, piece): "paving" for side in ("kerb", "edge") for piece in SURFACES}\n',
         "# The materials (#127 step 2, the textures lane's): each piece's top (a footway's asphalt, flags, an unsealed path's\n"
         "# earth and gravel); and its skirts, by where they stand (a `kerb` on a carriageway's edge, an `edge` elsewhere: a\n"
         "# pavement's back, a path's sides) and the piece they hang from. A footway's or flags' skirt is a precast kerb on\n"
         "# either side (at a pavement's back, an edging of the same units); a path's is its own earth, both sides (#134).\n"
         'PAVED_MATERIALS = {"footway": "footway", "paving": "paving", "path": "path"}\n'
         'SKIRT_MATERIALS = {(side, piece): "path" if piece == "path" else "kerb" for side in ("kerb", "edge")\n'
         "                   for piece in SURFACES}\n", 1),
    ],
    "meshes.py": [
        ('ROAD_MATERIAL = {"road": "tarmac", "footway": "paving", "structure": "paving"}\n',
         'ROAD_MATERIAL = {"road": "tarmac", "footway": "footway", "structure": "paving"}  # footway: as its approaches (#127)\n',
         1),
    ],
}
bad = 0
for rel, subs in EDITS.items():
    p = root / rel
    raw = p.read_bytes()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new, count in subs:
        if t.count(old) != count:
            print(f"{rel}: found {t.count(old)}, not {count}: {old.splitlines()[0][:90]}")
            bad += 1
            continue
        t = t.replace(old, new)
    p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
