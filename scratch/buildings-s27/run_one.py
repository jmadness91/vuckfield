"""Call one test function of a checkout's pipeline tests directly, its skip marks ignored (a real-data test whose
region's build is stale but whose cache is all it reads).

usage: python -I run_one.py <checkout> <module> <function>
"""
import sys
import time
from pathlib import Path

checkout = Path(sys.argv[1])
sys.path.insert(0, str(checkout / "pipeline"))
sys.path.insert(0, str(checkout / "pipeline" / "tests"))
import vuckfield  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(checkout.resolve()), vuckfield.__file__
mod = __import__(sys.argv[2])
t = time.time()
getattr(mod, sys.argv[3])()
print(f"{sys.argv[3]} passed in {time.time() - t:.1f} s")
