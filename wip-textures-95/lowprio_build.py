"""Build regions one after another at below-normal priority, in one process (one import of the pipeline):
python -I lowprio_build.py <region>... (run from pipeline/, with its venv)."""
import ctypes
import sys
import time

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
from vuckfield.cli import main  # noqa: E402

for r in sys.argv[1:]:
    t = time.time()
    code = main(["build", r])
    print(f"BUILT {r} exit {code} {time.time() - t:.0f}s", flush=True)
