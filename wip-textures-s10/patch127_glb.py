"""#127 step 2 review note 4: glb.name_images gives each texture its material's wrap: MIRROR_V mirrored in v (as
before), and an axis that never leaves one tile (textures.ONE_TILE: the kerb's v, the ridge caps' v, the platform
edge's u, the platform wall's v) clamped to its edge, so a filter or a mip never blends that tile's two ends (the kerb's
top with its deepest row). Exact text, once each.

usage: python -I patch127_glb.py <pipeline/vuckfield/glb.py>"""
import sys
from pathlib import Path

SUBS = [
    ("REPEAT, MIRRORED_REPEAT = 10497, 33648\n",
     "REPEAT, MIRRORED_REPEAT, CLAMP_TO_EDGE = 10497, 33648, 33071\n"),
    ("def _pad(b: bytes, fill: bytes) -> bytes:\n",
     "def wrap(x: str) -> tuple[int, int]:\n"
     '    """(wrapS, wrapT) of material M_x\'s textures: mirrored in v for a textures.MIRROR_V material; clamped along an\n'
     "    axis whose UVs never leave one tile (textures.ONE_TILE), so filtering and mips never blend the tile's two ends\n"
     '    (the kerb\'s top with its deepest row, #127); else repeated."""\n'
     "    one = textures.ONE_TILE.get(x)\n"
     "    return (CLAMP_TO_EDGE if one == \"u\" else REPEAT,\n"
     "            MIRRORED_REPEAT if x in textures.MIRROR_V else CLAMP_TO_EDGE if one == \"v\" else REPEAT)\n\n\n"
     "def _pad(b: bytes, fill: bytes) -> bytes:\n"),
    ("    four door colours of a wall share its normal map), named after the first material by name that uses them, but a\n"
     "    base colour never is (the in-editor check wants M_x to show its own T_x); and a textures.MIRROR_V material's\n"
     '    textures repeat mirrored in v."""\n',
     "    four door colours of a wall share its normal map), named after the first material by name that uses them, but a\n"
     "    base colour never is (the in-editor check wants M_x to show its own T_x); and each texture takes its material's\n"
     '    wrap (`wrap`: a MIRROR_V material\'s mirrored in v, a ONE_TILE axis clamped)."""\n'),
    ("            wanted.append((ref, f\"T_{x}{suffix}\" if x else old.get(\"name\", \"\"), data, mime, x in textures.MIRROR_V,\n",
     "            wanted.append((ref, f\"T_{x}{suffix}\" if x else old.get(\"name\", \"\"), data, mime, wrap(x),\n"),
    ("    images, texs, index = [], [], {}\n"
     "    for ref, name, data, mime, mirror, own in wanted:\n"
     "        key = (hashlib.sha256(data).hexdigest(), mime, mirror, own)\n",
     "    images, texs, index, samplers = [], [], {}, {}\n"
     "    for ref, name, data, mime, wraps, own in wanted:\n"
     "        key = (hashlib.sha256(data).hexdigest(), mime, wraps, own)\n"),
    ("            if mirror:\n"
     "                tex[\"sampler\"] = 0\n",
     "            if wraps != (REPEAT, REPEAT):  # glTF's default: no sampler\n"
     "                tex[\"sampler\"] = samplers.setdefault(wraps, len(samplers))\n"),
    ("    if any(\"sampler\" in t for t in texs):\n"
     "        doc[\"samplers\"] = [{\"wrapS\": REPEAT, \"wrapT\": MIRRORED_REPEAT}]\n",
     "    if samplers:\n"
     "        doc[\"samplers\"] = [{\"wrapS\": s, \"wrapT\": t} for s, t in samplers]  # in the order first used\n"),
]
p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
bad = 0
for old, new in SUBS:
    if t.count(old) != 1:
        print(f"found {t.count(old)}: {old.splitlines()[0][:90]}")
        bad += 1
        continue
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
