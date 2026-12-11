"""A check's phases from the editor log (lessons.md, Unreal: split a run's time into phases before blaming the change).

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\phases.py unreal\\Saved\\Logs\\Vuckfield.log

Prints the log's start, then each run of consecutive VUCKFIELD markers of one kind (per level for shots, walks and
cameras): from, to, minutes, kind, level, how many, the first one's text. Sum the runs into the phases that
unreal-checks.md records (befores, imports, levels + world, shots, afters, walks).
"""
import re
import sys
from datetime import datetime

LOG = sys.argv[1]
pat = re.compile(r"^\[(\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d):(\d{3})\]\[\s*\d+\]LogPython: (VUCKFIELD [A-Z_]+|Vuckfield: [a-z]+)\s*(.*)$")
events = []
first = None
for line in open(LOG, encoding="utf-8", errors="replace"):
    if first is None and line.startswith("["):
        m0 = re.match(r"^\[(\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d)", line)
        if m0:
            first = datetime.strptime(m0.group(1), "%Y.%m.%d-%H.%M.%S")
    m = pat.match(line)
    if not m:
        continue
    t = datetime.strptime(m.group(1), "%Y.%m.%d-%H.%M.%S")
    kind = m.group(3).split()[-1]
    rest = m.group(4)
    level = ""
    mm = re.match(r"([a-z0-9_-]+)[/ :]", rest)
    if mm:
        level = mm.group(1)
    if kind == "CAMERA":
        level = " ".join(rest.split()[:2])[:40]
    events.append((t, kind, level, rest[:90]))
print("log starts", first)
runs = []
for t, kind, level, rest in events:
    key = (kind, level if kind in ("SHOT", "WALK", "CAMERA") else "")
    if runs and runs[-1][0] == key:
        runs[-1][2] = t
        runs[-1][3] += 1
    else:
        runs.append([key, t, t, 1, rest])
for key, a, b, n, rest in runs:
    print(f"{a:%H:%M:%S}-{b:%H:%M:%S} {(b - a).total_seconds() / 60:5.1f} min  {key[0]:10s} {key[1]:28s} x{n:3d}  {rest[:70]}")
