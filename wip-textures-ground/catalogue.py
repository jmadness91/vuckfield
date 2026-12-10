"""Search the downloaded catalogues (untrusted JSON: read only, printed as data).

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
        dims = a.get("dimensions")
        print(f"  {k:32s} {a.get('name', '')[:30]:30s} dims_mm={dims} cats={a.get('categories')} tags={a.get('tags', [])[:8]}")
for f in ("acg_grass.json", "acg_ground.json"):
    j = json.loads((d / f).read_text(encoding="utf-8"))
    print("==", f, len(j.get("foundAssets", [])))
    for a in j.get("foundAssets", []):
        text = " ".join([a.get("assetId", ""), a.get("displayName", ""), " ".join(a.get("tags", []) or [])])
        if pat.search(text):
            print(f"  {a.get('assetId', ''):22s} {a.get('displayName', '')[:28]:28s} cat={a.get('displayCategory')} "
                  f"dims={a.get('dimensionX')}x{a.get('dimensionY')} method={a.get('creationMethod')} tags={(a.get('tags') or [])[:8]}")
