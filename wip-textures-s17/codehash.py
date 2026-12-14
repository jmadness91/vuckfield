"""The code part of a build's inputs for the vuckfield this python imports (PYTHONPATH), and where it lives.
    python codehash.py"""
from vuckfield import inputs

print(inputs.PIPELINE, inputs._tree([inputs.PIPELINE / "vuckfield", inputs.PIPELINE / "pyproject.toml"]))
