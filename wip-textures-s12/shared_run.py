"""Reviewer #100: one captured meshes.shared_roofs call through a code root; saves the roofs it returns and its stats.
usage: python -I shared_run.py <code root> <capture.pkl> <out.pkl>"""
import ctypes
import os
import pickle
import sys
import time
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
os.environ["VUCKFIELD_PHOTOS"] = "0"
code = Path(sys.argv[1])
sys.path.insert(0, str(code / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import meshes  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((code / "pipeline").resolve()), vuckfield.__file__
d = pickle.load(open(sys.argv[2], "rb"))
args, kw = list(d["args"]), dict(d["kwargs"])
stats = {}
if len(args) >= 7:
    args[6] = stats
else:
    kw["stats"] = stats
t = time.time()
got = meshes.shared_roofs(*args, **kw)
pickle.dump({"roofs": got, "stats": stats}, open(sys.argv[3], "wb"))
print(Path(sys.argv[2]).stem, len(got), stats, f"{time.time() - t:.0f} s", flush=True)
