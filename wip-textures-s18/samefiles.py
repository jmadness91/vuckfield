"""Which built files differ between two build/regions folders (sha1), per region; manifest keys that differ (ignoring
times and code hashes).   python -I samefiles.py <a build/regions> <b build/regions>"""
import hashlib
import json
import sys
from pathlib import Path

a_root, b_root = Path(sys.argv[1]), Path(sys.argv[2])
SKIP = {"built_at", "build_seconds", "inputs", "code", "seconds", "generated"}


def walk(x, y, path=""):
    if isinstance(x, dict) and isinstance(y, dict):
        for k in sorted(set(x) | set(y)):
            if k in SKIP:
                continue
            yield from walk(x.get(k), y.get(k), f"{path}.{k}")
    elif x != y:
        yield path


for rd in sorted(p for p in b_root.iterdir() if (p / "manifest.json").exists()):
    ad = a_root / rd.name
    diff = []
    for f in sorted(rd.iterdir()):
        if f.suffix in (".glb", ".json", ".png") and f.name not in ("manifest.json", "inputs.json", "alignment.json"):
            other = ad / f.name
            if not other.exists() or hashlib.sha1(f.read_bytes()).digest() != hashlib.sha1(other.read_bytes()).digest():
                diff.append(f.name)
    keys = list(walk(json.loads((ad / "manifest.json").read_text()), json.loads((rd / "manifest.json").read_text())))
    print(f"{rd.name}: files differ {diff}; manifest keys differ {keys[:8]}{' ...' if len(keys) > 8 else ''}")
