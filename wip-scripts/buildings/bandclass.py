"""How common the compromise band is (#80's one storey per building): buildings with a wing left a blank band of at
least B m under its eaves at the building's storey that its own storey would fill to under 0.5 m, from probe153.py's
JSON of every building.

usage: python -I bandclass.py <checkout> <p153 json> [...]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "pipeline"))
from vuckfield import roofs, textures  # noqa: E402

LINTEL = textures.WINDOW_REACH["y"][1] / textures.STOREY_M


def band(e, h):
    n = roofs._storeys(e + 1e-6, h)
    return (e - h * (n - 1 + LINTEL)) if n else e


for B in (0.75, 1.0):
    tot = hit = hit153 = 0
    for path in sys.argv[2:]:
        for r in json.load(open(path)):
            tot += 1
            area = sum(a for _, a, *_ in r["wings"])
            bad = False
            for e, a, *_ in r["wings"]:
                own = roofs._storey_height(e, r["lift"])
                if a >= 0.25 * area and band(e, r["storey"]) >= B and band(e, own) < 0.5:
                    bad = True
            hit += bad
            hit153 += bad and abs(r["storey"] - r["storey_main"]) > 1e-6
    print(f"band >= {B} m on a wing of a quarter of the roof or more, its own storey filling it: {hit} of {tot} "
          f"buildings ({hit153} of them D153.1's)")
