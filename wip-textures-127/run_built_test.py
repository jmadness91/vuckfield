"""Run test_ground.test_built_tarmac_is_worn_and_its_seams_match on another build dir (the preview copy).

usage: python -I run_built_test.py <pipeline dir> <build dir>"""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]) / "tests"))
import regions  # noqa: E402

out = Path(sys.argv[2])
regions.path = lambda rid: out / "regions" / rid
regions.built = lambda rid: (out / "regions" / rid / "manifest.json").exists()
import test_ground  # noqa: E402

import shapely
_orig = shapely.box
test_ground.test_built_tarmac_is_worn_and_its_seams_match()
import inspect
src = inspect.getsource(test_ground.test_built_tarmac_is_worn_and_its_seams_match).replace("assert not bad, bad[:10]", "print(\"seams\", seams, \"checked\", checked, \"bad\", len(bad), \"worn\", worn)")
ns = dict(vars(test_ground))
exec(src.replace("def test_built_tarmac_is_worn_and_its_seams_match():", "def _t():"), ns)
ns["_t"]()
print("passed")
