"""A camera file's from/look cameras as render_glb.py arguments (one file of words, for r127.sh).

usage: python -I cams127.py <cameras json> <out args file>"""
import json
import sys
from pathlib import Path

cams = json.loads(Path(sys.argv[1]).read_text())["cameras"]
words = []
for c in cams:
    if "from" not in c or "look" not in c:
        raise SystemExit(f"{c['id']}: only from/look cameras")
    words += ["--from", c["from"], "--look", c["look"], "--name", c["id"]]
Path(sys.argv[2]).write_text(" ".join(words) + "\n")
print(len(cams), "cameras")
