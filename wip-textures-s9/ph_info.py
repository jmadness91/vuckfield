"""Print Poly Haven catalogue entries (dimensions, tags) for named assets and those whose id matches substrings.

usage: python -I ph_info.py <ph_textures.json> <asset or substring> [...]"""
import json
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
for q in sys.argv[2:]:
    for k, v in d.items():
        if k == q or (q.startswith("~") and q[1:] in k):
            print(k, "dims(mm)", v.get("dimensions"), "| cat", v.get("categories"), "| tags", v.get("tags"))
