"""From probe153.py's JSON (every building): for each whose storey D153.1's lift changed, each wing's band (eaves
minus its top row's lintel) before and after, and what a hypothetical rule would do.

usage: python -I bands.py <checkout> <p153 json> [...]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "pipeline"))
from vuckfield import roofs, textures  # noqa: E402

LINTEL = textures.WINDOW_REACH["y"][1] / textures.STOREY_M


def band(e, h):
    n = roofs._storeys(e, h)
    return n, (e - h * (n - 1 + LINTEL)) if n else e


tot = 0
for path in sys.argv[2:]:
    rows = json.load(open(path))
    for r in rows:
        if abs(r["storey"] - r["storey_main"]) < 1e-6:
            continue
        tot += 1
        h0, h1 = r["storey_main"], r["storey"]
        ws = []
        for e, a, *_ in r["wings"]:
            n0, b0 = band(e, h0)
            n1, b1 = band(e, h1)
            ws.append(f"{e:.2f}m/{a:.0f}m2 rows {n0}->{n1} band {b0:.2f}->{b1:.2f}")
        print(f"{Path(path).stem[5:]:13s} {r['id']} {r['name'][:28]:28s} lift {r['lift']:.2f} storey {h0:.2f}->{h1:.2f}"
              f" | " + "; ".join(ws))
print(tot, "buildings")
