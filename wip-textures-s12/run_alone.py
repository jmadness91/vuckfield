"""Reviewer #100: spec_alone.py's mutants against each new test alone; prints a table test x mutant (k = killed).
usage: python -I run_alone.py (from anywhere; runs mutate.py of the textures worktree on a copy)"""
import ctypes
import os
import re
import subprocess
import sys
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
WT = Path(r"c:\source\vuckfield-textures")
REV = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3"
           r"\scratchpad\textures-s12\review")
TESTS = ["test_a_crease_beside_a_hair_thin_slope_is_judged_on_the_roof_past_it",
         "test_a_crease_along_a_tapering_slope_is_capped_where_the_roof_beside_it_falls_away",
         "test_a_crease_is_capped_on_both_sides_or_neither",
         "test_a_tiny_segment_is_mitred_over",
         "test_caps_close_where_four_hips_meet_with_a_millimetre_hip_between_them",
         "test_where_two_bands_on_a_slope_meet_the_higher_closes_down_onto_the_lower",
         "test_both_halves_of_a_cap_are_drawn_beside_a_sliver_neck"]
rows = {}
for t in TESTS:
    env = dict(os.environ, ALONE_TEST=f"tests/test_roof_covers.py::{t}")
    r = subprocess.run([sys.executable, "-I", str(WT / "world-builder" / "mutate.py"), str(REV / "spec_alone.py"),
                        "--work", str(REV / "mutD")], cwd=WT, env=env, capture_output=True, text=True)
    for line in r.stdout.splitlines():
        m = re.match(r"^(\S+) .*?\s(killed|SURVIVED|passes|FAILS|NOT APPLIED)", line)
        if m:
            rows.setdefault(m.group(1), {})[t] = m.group(2)
    print(t, "done", flush=True)
names = list(rows)
print("mutant".ljust(10), " ".join(f"T{i + 1}" for i in range(len(TESTS))))
for n in names:
    print(n.ljust(10), " ".join(("k " if rows[n].get(t) == "killed" else ". " if rows[n].get(t) == "SURVIVED"
                                 else "? ") + " " for t in TESTS))
for i, t in enumerate(TESTS):
    print(f"T{i + 1} = {t}")
