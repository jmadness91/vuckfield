"""Sum m106b.py's per-region results by the file names' tag (<region>-<tag>.json).

usage: python -I sum106.py <dir>"""
import json
import sys
from collections import defaultdict
from pathlib import Path

by = defaultdict(list)
for f in sorted(Path(sys.argv[1]).glob("*.json")):
    by[f.stem.rsplit("-", 1)[1]].append(json.loads(f.read_text()))
for tag, rows in by.items():
    w = sum(r["walls_meeting_same_tiles"] for r in rows)
    w1 = sum(r["walls_meeting_same_tiles"] * (r["walls_median_within_0.1"] or 0) for r in rows)
    w2 = sum(r["walls_meeting_same_tiles"] * (r["walls_median_within_0.25"] or 0) for r in rows)
    s = sum(r["samples"] for r in rows)
    s1 = sum(r["samples"] * (r["samples_within_0.1"] or 0) for r in rows)
    e = [r["houses_lowest_v_whole_course_within_0.05"] for r in rows if r["houses_lowest_v_whole_course_within_0.05"]
         is not None]
    print(f"{tag}: {len(rows)} regions, walls {w}: within 0.1 {w1 / w:.3f}, within 0.25 {w2 / w:.3f}; samples {s}: "
          f"within 0.1 {s1 / s:.3f}; houses' lowest v a whole course (per region) {min(e):.2f}-{max(e):.2f}")
