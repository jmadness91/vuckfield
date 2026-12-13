"""Reviewer #100: the killed mutants against each new test alone (which test kills which). TESTS from the env var
ALONE_TEST (a node id under pipeline/)."""
import os
import runpy
from pathlib import Path

HERE = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3"
            r"\scratchpad\textures-s12")
TESTS = [os.environ["ALONE_TEST"]]
a = runpy.run_path(str(HERE / "spec100.py"))["MUTANTS"]
b = runpy.run_path(str(HERE / "review" / "spec_rev.py"))["MUTANTS"]
keep_a = ("M3", "M4", "M5", "M7", "M8", "M9", "M12", "M13", "M14", "M15")
keep_b = ("R3", "R6", "R7", "R13", "R15", "R17", "R18")
MUTANTS = [m for m in a if m[0].split()[0] in keep_a] + [m for m in b if m[0].split()[0] in keep_b]
