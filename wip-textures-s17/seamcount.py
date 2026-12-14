"""#159: the built seams' grass, counted: test_ground.py's seam test run with its last assertion turned into a print
(how many seam vertices were checked, which were excused).   cd pipeline && python -I seamcount.py"""
import sys
from pathlib import Path

pipe = Path(r"c:\source\vuckfield-textures\pipeline")
sys.path[:0] = [str(pipe), str(pipe / "tests")]
src = (pipe / "tests" / "test_ground.py").read_text(encoding="utf-8")
old = "    assert len(excused) < 0.01 * checked, excused\n"
assert src.count(old) == 1
src = src.replace(old, "    print('seams', len(pairs), 'checked', checked, 'excused', len(excused), excused)\n")
ns = {"__name__": "seamcount", "__file__": str(pipe / "tests" / "test_ground.py")}
exec(compile(src, "test_ground.py", "exec"), ns)
ns["test_seams_share_their_ground_colour_and_grass"]()
