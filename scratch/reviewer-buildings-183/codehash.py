"""The build's code hash (inputs.parts' "code") of a copy's pipeline. usage: python -I codehash.py <copy>"""
import sys
from pathlib import Path

copy = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(copy / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import inputs  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to(copy), vuckfield.__file__
print(copy.name, inputs._tree([inputs.PIPELINE / "vuckfield", inputs.PIPELINE / "pyproject.toml"]))
