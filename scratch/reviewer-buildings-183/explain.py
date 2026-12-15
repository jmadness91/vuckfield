"""Join glbcmp.json (buildings drawn differently) with reads.json (where D183.1 reads them) and the manifests' roof
seam pairs: for each changed building, whether it is reached, a reached building's touching neighbour, and which
materials changed (counts before -> after).

usage: python -I explain.py <glbcmp.json> <reads.json> <A regions> <B regions> region [...]
"""
import json
import sys
from pathlib import Path

g = json.loads(Path(sys.argv[1]).read_text())
r = json.loads(Path(sys.argv[2]).read_text())
A, B = Path(sys.argv[3]), Path(sys.argv[4])
for rid in sys.argv[5:]:
    if rid not in g:
        continue
    rows = {str(x["id"]): x for x in r.get(rid, {}).get("rows", [])}
    reached = {k for k, x in rows.items() if x["new"]}
    v8e = {k for k, x in rows.items() if x["v8e"]}
    ma = json.loads((A / rid / "manifest.json").read_text())
    mb = json.loads((B / rid / "manifest.json").read_text())
    pairs_a = {tuple(sorted(map(str, p[:2]))) for p in ma.get("roof_seam_pairs", [])}
    pairs_b = {tuple(sorted(map(str, p[:2]))) for p in mb.get("roof_seam_pairs", [])}
    print(f"== {rid}: {len(g[rid])} drawn differently; reached (d4d1ede) {len(reached)}: {sorted(reached)}; "
          f"8e192e5 only: {sorted(v8e - reached)}")
    print(f"   reached but drawn alike: {sorted(reached - set(g[rid]))}")
    for k, x in sorted(g[rid].items()):
        tag = "REACHED" if k in reached else ("8e-only" if k in v8e else "-")
        if k in rows:
            q = rows[k]
            tag += f" top {q['top']:.2f} far {q['far']:.2f} read ({q['reach'][0]:+.2f},{q['reach'][1]:+.2f})"
        mats = {m: v for m, v in x["materials"].items()}
        print(f"  {k} [{x['building']}] {x['name']!r} {tag} top {x['top'][0]} -> {x['top'][1]}")
        print(f"      {mats}")
        lost = sorted(set(x["mats_a"]) - set(x["mats_b"]))
        new = sorted(set(x["mats_b"]) - set(x["mats_a"]))
        if lost or new:
            print(f"      materials lost {lost} gained {new}")
    print(f"   roof seam pairs: {len(pairs_a)} -> {len(pairs_b)}; lost {sorted(pairs_a - pairs_b)} new {sorted(pairs_b - pairs_a)}")
