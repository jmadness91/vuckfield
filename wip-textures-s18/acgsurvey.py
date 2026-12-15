"""#172: list ambientCG assets from a saved API answer whose tags or name suggest block paving or gravel: id, tags,
dimensions, creation method.   python -I acgsurvey.py <paving.json>"""
import json
import sys

d = json.loads(open(sys.argv[1], encoding="utf-8").read())
for a in d["foundAssets"]:
    tags = a.get("tags", [])
    want = {"herringbone", "brick", "bricks", "block", "pavers", "paving", "cobblestone", "gravel", "driveway"}
    hit = sorted(want & {t.lower() for t in tags})
    dims = a.get("dimensionX"), a.get("dimensionY"), a.get("dimensionZ")
    print(a["assetId"], a.get("dataType"), a.get("creationMethod"), dims, hit, [t for t in tags][:10])
