"""Reviewer #100: shared_roofs' results through main and the change compared, per region: stats, and the houses whose
roof differs (in one and not the other, or another roof). usage: python -I shared_cmp.py <dir> region [region ...]"""
import pickle
import sys
from pathlib import Path

d = Path(sys.argv[1])
for reg in sys.argv[2:]:
    a = pickle.load(open(d / f"{reg}_main.pkl", "rb"))
    b = pickle.load(open(d / f"{reg}_new.pkl", "rb"))
    ra, rb = a["roofs"], b["roofs"]
    only_a = sorted(set(ra) - set(rb))
    only_b = sorted(set(rb) - set(ra))
    differ = sorted(k for k in set(ra) & set(rb) if ra[k] != rb[k])
    diff_stats = {k: (a["stats"].get(k), b["stats"].get(k)) for k in set(a["stats"]) | set(b["stats"])
                  if a["stats"].get(k) != b["stats"].get(k)}
    print(reg, "houses", len(ra), "->", len(rb), "only main", only_a[:10], "only change", only_b[:10],
          "other roof", differ[:10], "stats differing", diff_stats)
