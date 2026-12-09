"""Sum the reviewer's measures over regions for roots A (sliver rule off) and B (on)."""
import json
from pathlib import Path

D = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\s4\rv")
R = ["forge-rise", "harlands", "hempstead", "new-barn-lane", "new-town", "nursery-lane", "ridgewood", "ringles-cross",
     "town-centre", "west-park"]


def js(p):
    t = p.read_text()
    return json.loads(t[t.index("{"):])


for v in ("A", "D"):
    tot = {"convex_crease_m": 0, "uncapped_m": 0, "cap_crease_m": 0, "ridge_or_hip_m": 0, "pitch_break_m": 0,
           "valley_m": 0, "other_m": 0, "one_sided_m": 0}
    for r in R:
        m = js(D / f"out_missing_{v}_{r}.json")
        k = js(D / f"out_kinds_{v}_{r}.json")
        o = js(D / f"out_onesided_{v}_{r}.txt")
        tot["convex_crease_m"] += m["convex_tiled_crease_m"]
        tot["uncapped_m"] += m["uncapped_m"]
        tot["cap_crease_m"] += k["crease_len_m"]
        for key in ("ridge_or_hip_m", "pitch_break_m", "valley_m", "other_m"):
            tot[key] += k[key]
        tot["one_sided_m"] += o["one_sided_m"]
    print(v, {key: round(val, 1) for key, val in tot.items()})
