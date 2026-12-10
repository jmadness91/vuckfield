"""Search downloaded CC0 catalogues (untrusted JSON: read only, printed as data).

usage: python -I catalogue.py <dir> <regex over id/name/tags/categories>"""
import json
import re
import sys
from pathlib import Path

d, pat = Path(sys.argv[1]), re.compile(sys.argv[2], re.I)
ph = json.loads((d / "ph_textures.json").read_text(encoding="utf-8"))
print("== Poly Haven")
for k, a in sorted(ph.items()):
    text = " ".join([k, a.get("name", ""), *a.get("tags", []), *a.get("categories", [])])
    if pat.search(text):
        print(f"  {k:30s} {a.get('name', '')[:28]:28s} dims_mm={a.get('dimensions')} cats={a.get('categories')} "
              f"tags={a.get('tags', [])[:8]}")
seen = set()
for f in sorted(d.glob("acg_*.json")):
    j = json.loads(f.read_text(encoding="utf-8"))
    for a in j.get("foundAssets", []):
        aid = a.get("assetId", "")
        if aid in seen:
            continue
        text = " ".join([aid, a.get("displayName", ""), " ".join(a.get("tags", []) or [])])
        if pat.search(text):
            seen.add(aid)
            print(f"  acg {aid:22s} {a.get('displayName', '')[:26]:26s} cat={a.get('displayCategory')} "
                  f"dims={a.get('dimensionX')}x{a.get('dimensionY')} method={a.get('creationMethod')} "
                  f"tags={(a.get('tags') or [])[:8]}")
