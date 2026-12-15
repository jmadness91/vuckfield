"""List ambientCG survey results: id, size in cm, tags.   python -I survey.py <full_json file>..."""
import json
import sys

for p in sys.argv[1:]:
    d = json.load(open(p, encoding="utf-8"))
    for a in d["foundAssets"]:
        tags = a.get("tags", [])
        if not any(t in tags for t in ("herringbone", "brick", "block", "blocks", "pavement", "driveway", "pavers")):
            continue
        dims = (a.get("dimensionX"), a.get("dimensionY"))
        print(a["assetId"], dims, a.get("creationMethod"), ",".join(t for t in tags if not t.isdigit())[:120])
