"""Print what an ambientCG catalogue JSON (api v2 full_json) says of named assets.

usage: python -I acg_info.py <acg json> <asset> [...]"""
import json
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
assets = d.get("foundAssets", d) if isinstance(d, dict) else d
for a in assets:
    if a.get("assetId") in sys.argv[2:]:
        print({k: v for k, v in a.items() if k not in ("downloadFolders", "previewImage", "previewLinks", "maps")})
