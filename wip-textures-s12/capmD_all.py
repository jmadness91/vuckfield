"""Reviewer #100: the author's capm.py (read, not changed) with its side offset D set to another value, over every capture
in a folder, 2 at a time at below-normal priority; then the totals. An offset other than the rule's CAP_SIDE_M (3 cm)
is a measure independent of the rule. usage: python -I capmD_all.py <D> <code root> <capture dir> <out dir> [jobs]
(child mode: python -I capmD_all.py --one <D> <code root> <capture.pkl> <out.json>)"""
import ctypes
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
CAPM = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3"
            r"\scratchpad\textures-s12\m\capm.py")
if sys.argv[1] == "--one":
    D = float(sys.argv[2])
    src = CAPM.read_text(encoding="utf-8")
    assert src.count("D = 0.03\n") == 1
    src = src.replace("D = 0.03\n", f"D = {D!r}\n")
    sys.argv = [str(CAPM), *sys.argv[3:]]
    exec(compile(src, str(CAPM), "exec"), {"__name__": "__main__"})
    sys.exit(0)
D, code, cap, out = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
jobs = int(sys.argv[5]) if len(sys.argv) > 5 else 2
out.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, VUCKFIELD_PHOTOS="0")
procs = []
for p in sorted(cap.glob("*.pkl")):
    procs.append(subprocess.Popen([sys.executable, "-I", __file__, "--one", D, code, str(p), str(out / f"{p.stem}.json")],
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
print("D", D, code, "ALL", {k: round(v, 2) for k, v in T.items()})
