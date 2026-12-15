"""drives_m2 and the drive's texture source in each built region's manifest.   python -I drives_m2.py <build/regions>"""
import json
import sys
from pathlib import Path

for d in sorted(Path(sys.argv[1]).iterdir()):
    m = d / "manifest.json"
    if not m.exists():
        continue
    j = json.loads(m.read_text())

    def find(o, key):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == key:
                    yield v
                yield from find(v, key)
        elif isinstance(o, list):
            for v in o:
                yield from find(v, key)
    print(d.name, list(find(j, "drives_m2")), j.get("textures", {}).get("drive"))
