"""How many footway=crossing ways a region's captured plan inputs hold, and their road width.

usage: python -I crosscount.py <pipeline> <cap dir> <region> [region ...]"""
import pickle
import sys
from collections import Counter
from pathlib import Path

pipe, cap = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(pipe))
import vuckfield  # noqa: E402
from vuckfield import meshes  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(pipe.resolve()), vuckfield.__file__
for rid in sys.argv[3:]:
    d = pickle.loads((cap / f"{rid}.pkl").read_bytes())
    roads = d["plan_args"][0]
    xs = [w for w in roads if w.tags.get("footway") == "crossing" or w.tags.get("highway") == "crossing"]
    print(rid, len(roads), "ways;", len(xs), "crossings;",
          Counter((w.tags.get("highway"), meshes.road_width(w)) for w in xs).most_common(5))
