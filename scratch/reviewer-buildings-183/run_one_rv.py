"""Call test functions of a copy's pipeline tests directly (skip marks ignored), reading the shared LIDAR cache.

usage: python -I -B run_one_rv.py <copy> <cache dir> <module> <function> [<function> ...]
Exit 0 when every one passes; prints PASS / FAIL and the assertion for each.
"""
import sys
import time
import traceback
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
sys.path.insert(0, str(copy / "pipeline" / "tests"))
import vuckfield  # noqa: E402
from vuckfield import region as region_mod  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
region_mod.CACHE_DIR = Path(sys.argv[2])
mod = __import__(sys.argv[3])
bad = 0
for name in sys.argv[4:]:
    t = time.time()
    try:
        getattr(mod, name)()
        print(f"PASS {name} ({time.time() - t:.1f} s)")
    except BaseException as exc:  # Skipped is a BaseException
        bad += 1
        print(f"FAIL {name}: {type(exc).__name__}: {str(exc)[:300]}")
        traceback.print_exc(limit=-2)
sys.exit(1 if bad else 0)
