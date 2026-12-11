"""#127 step 2 (textures' push, on town's paved_by): streets.py's skirts take textures.kerb_uv (u along the rim, v down
from its top; one split per closed rim, textures.rim_starts) and PAVED_MATERIALS is set. Exact text, once each; prints
what it could not find. Written against town's wip/town-127 (5f25717): re-read streets.py after the rebase.

usage: python -I patch127b_streets.py <pipeline/vuckfield/streets.py>"""
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
subs = [
    # the closed rims' starts, with the sharp turns: the skirt's vertices split there
    ("    sharp = (deg != 2) | ((d_in * d_out).sum(axis=1) < np.cos(np.radians(SKIRT_CREASE_DEG)))\n"
     "    edge = np.repeat(np.arange(len(rim)), 2)\n",
     "    sharp = (deg != 2) | ((d_in * d_out).sum(axis=1) < np.cos(np.radians(SKIRT_CREASE_DEG)))\n"
     "    sharp |= textures.rim_starts(rim, tv, sharp)  # a closed rim's kerb starts somewhere (textures.kerb_uv)\n"
     "    edge = np.repeat(np.arange(len(rim)), 2)\n"),
    ("def _skirt(tv: np.ndarray, rim: np.ndarray, region: Region, surface) -> tuple[np.ndarray, np.ndarray]:\n"
     '    """(vertices, faces) of the skirt from the rim\'s edges down into the ground; faces j and j + len(rim) are rim edge\n'
     '    j\'s quad."""\n',
     "def _skirt(tv: np.ndarray, rim: np.ndarray, region: Region, surface\n"
     "           ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:\n"
     '    """(vertices, faces, uv in metres) of the skirt from the rim\'s edges down into the ground; faces j and\n'
     "    j + len(rim) are rim edge j's quad. uv: metres along the rim's top from where its chain starts, and down from\n"
     '    the top (textures.kerb_uv: a kerb\'s units and joints run along it, #127)."""\n'),
    ("    return np.concatenate([upper, lower]), sf\n",
     "    return np.concatenate([upper, lower]), sf, textures.kerb_uv(local, upper, lower)\n"),
    ("        sv, sf = _skirt(tv, rim, region, surface)\n", "        sv, sf, suv = _skirt(tv, rim, region, surface)\n"),
    ("            parts.append((sv, np.vstack(skirt_faces[mat]), _skirt_uv(sv)))\n",
     "            parts.append((sv, np.vstack(skirt_faces[mat]), suv))\n"),
]
missing = 0
for old, new in subs:
    if t.count(old) != 1:
        print("NOT FOUND ONCE:", old.splitlines()[0][:90], t.count(old))
        missing += 1
        continue
    t = t.replace(old, new)
if missing:
    raise SystemExit(1)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("patched", p)
