"""capm.py over every capture in a folder, 3 at a time at below-normal priority; then the totals.
usage: python -I capm_all.py <code root> <capture dir> <out dir> [jobs]"""
import ctypes
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
HERE = Path(__file__).resolve().parent
code, cap, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
jobs = int(sys.argv[4]) if len(sys.argv) > 4 else 3
out.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, VUCKFIELD_PHOTOS="0")
procs = []
for p in sorted(cap.glob("*.pkl")):
    procs.append(subprocess.Popen([sys.executable, "-I", str(HERE / "capm.py"), code, str(p), str(out / f"{p.stem}.json")],
                                  stdout=open(out / f"{p.stem}.log", "w"), stderr=subprocess.STDOUT, env=env))
    if len(procs) >= jobs:
        procs.pop(0).wait()
for p in procs:
    p.wait()
T = Counter()
for p in sorted(out.glob("*.json")):
    d = json.loads(p.read_text())
    for k, v in d["total"].items():
        T[k] += v
    print(p.stem, {k: round(v, 2) for k, v in d["total"].items()})
print("ALL", {k: round(v, 2) for k, v in T.items()})
