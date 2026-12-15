"""Try variants of 172-drive-pavers' drives-up-the-lane shot; print what cameras.py check says of each."""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(r"c:\source\vuckfield-textures")
SRC = REPO / "world-builder" / "cameras" / "172-drive-pavers.json"
OUT = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s20\cams")
OUT.mkdir(exist_ok=True)
PY = REPO / "pipeline" / ".venv" / "Scripts" / "python.exe"

VARIANTS = [
    ("547612,119585,2.7", "547606,119630,0.3"),
    ("547612,119585,2.7", "547607,119625,0.3"),
    ("547612,119590,2.7", "547606,119635,0.3"),
    ("547613,119585,2.7", "547608,119640,0.3"),
    ("547611,119585,2.7", "547605,119640,0.3"),
    ("547612,119585,3.2", "547606,119640,0.3"),
]
spec = json.loads(SRC.read_text())
for i, (frm, look) in enumerate(VARIANTS):
    s = json.loads(json.dumps(spec))
    s["cameras"] = [c for c in s["cameras"] if c["id"] == "drives-up-the-lane"]
    s["cameras"][0]["from"], s["cameras"][0]["look"] = frm, look
    p = OUT / f"172-try{i}.json"
    p.write_text(json.dumps(s, indent=2))
    r = subprocess.run([str(PY), "-I", str(REPO / "unreal" / "Scripts" / "cameras.py"), "check", str(p)],
                       capture_output=True, text=True, cwd=REPO)
    said = [l for l in r.stdout.splitlines() if "drives-up-the-lane:" in l]
    print(i, frm, look, "|", said[0].split(":", 1)[1].strip() if said else (r.stdout + r.stderr)[-300:])
sys.exit(0)
