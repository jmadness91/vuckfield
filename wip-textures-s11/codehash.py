"""The `code` part of inputs.parts for a region, as the checkout at argv[1] computes it (its own vuckfield).
usage: python -I codehash.py <checkout> <region>"""
import sys
from pathlib import Path

copy = Path(sys.argv[1])
sys.path.insert(0, str(copy / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import inputs  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((copy / "pipeline").resolve()), vuckfield.__file__
print(vuckfield.__file__, inputs.parts(sys.argv[2]))
