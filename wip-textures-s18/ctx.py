"""Trees' context counts (manifest trees.contexts) of regions in two builds.   python -I ctx.py <a> <b> <region>..."""
import json
import sys
from pathlib import Path

for r in sys.argv[3:]:
    a, b = (json.loads((Path(x) / r / "manifest.json").read_text())["trees"]["contexts"] for x in sys.argv[1:3])
    print(r, a, "->", b)
