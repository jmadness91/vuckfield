"""#100: the s4 reviewer's glb measures (kinds4: caps on pitch breaks/valleys; onesided: caps with one half; missing:
convex tiled creases the caps do not cover) over every region of a build root, one subprocess each at below-normal
priority. The scripts read `c:\\source\\vuckfield-textures\\build`; this copies them with the root swapped.

usage: python -I glbmeasures.py <build root (folder holding build/regions)> <out dir>"""
import ctypes
import json
import re
import subprocess
import sys
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
HERE = Path(__file__).resolve().parent
root, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
NAMES = ("kinds4", "onesided", "missing")
for name in NAMES:
    src = (HERE / f"{name}.py").read_text()
    src = src.replace(r'r"c:\source\vuckfield-textures"', f'r"{root}"')
    src = src.replace(r'rf"c:\source\vuckfield-textures\build', f'rf"{root}\\build')
    src = src.replace("os.path.join(os.path.dirname(os.path.abspath(__file__)), f\"kinds4_{region}_all.json\")",
                      f"r\"{out}\\kinds4_\" + region + \"_all.json\"")
    src = src.replace("sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))", f"sys.path.insert(0, r\"{HERE}\")")
    assert "vuckfield-textures" not in src or str(root).lower().endswith("vuckfield-textures"), name
    (out / f"{name}.py").write_text(src)
regions = sorted(p.name for p in (root / "build" / "regions").iterdir() if (p / "buildings.glb").exists())
py = sys.executable
for r in regions:
    for name in NAMES:
        with open(out / f"{name}_{r}.json", "w") as f:
            subprocess.run([py, "-I", str(out / f"{name}.py"), r], stdout=f, stderr=subprocess.STDOUT, cwd=out)
    print(r, flush=True)
tot = {"break_m": 0.0, "valley_m": 0.0, "one_sided_m": 0.0, "apex_m": 0.0, "convex_m": 0.0, "uncapped_m": 0.0}
for r in regions:
    k = (out / f"kinds4_{r}.json").read_text()
    try:
        d = json.loads(k[:k.rindex("}") + 1])
        tot["break_m"] += d["pitch_break_m"]
        tot["valley_m"] += d["valley_m"]
    except Exception as e:  # noqa: BLE001
        print(r, "kinds4 failed", k[-300:])
    o = (out / f"onesided_{r}.json").read_text()
    m = re.search(r"\{.*\}", o)
    if m:
        d = json.loads(m.group(0))
        tot["one_sided_m"] += d["one_sided_m"]
        tot["apex_m"] += d["apex_len_m"]
    else:
        print(r, "onesided failed", o[-300:])
    s = (out / f"missing_{r}.json").read_text()
    try:
        d = json.loads(s[s.index("{"):s.rindex("}") + 1])
        tot["convex_m"] += d["convex_tiled_crease_m"]
        tot["uncapped_m"] += d["uncapped_m"]
    except Exception:  # noqa: BLE001
        print(r, "missing failed", s[-300:])
print({k: round(v, 2) for k, v in tot.items()})
