"""Directions of probe_shift.py's shifts, and how many of the refits fit better (rms), from its output.

usage: python -I dirs.py <pshift txt>
"""
import math
import re
import sys
from collections import Counter

c = Counter()
better = worse = same = 0
gains = []
for line in open(sys.argv[1]):
    m = re.search(r"share ([\d.]+) -> ([\d.]+) at \(([-+\d.]+),([-+\d.]+)\)", line)
    if not m:
        continue
    x, y = float(m.group(3)), float(m.group(4))
    ang = (math.degrees(math.atan2(y, x)) + 360) % 360
    c[int(((ang + 22.5) % 360) // 45)] += 1
    r = re.findall(r"rms ([\d.]+|nan)", line)
    if len(r) == 2 and "nan" not in r:
        d = float(r[1]) - float(r[0])
        gains.append(d)
        if d < -0.05:
            better += 1
        elif d > 0.05:
            worse += 1
        else:
            same += 1
names = ["E", "NE", "N", "NW", "W", "SW", "S", "SE"]
print("directions:", {names[k]: v for k, v in sorted(c.items())})
print(f"refit rms: better by > 0.05: {better}, worse by > 0.05: {worse}, within 0.05: {same}")
