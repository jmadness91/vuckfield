"""Does test_built_tarmac_is_worn_and_its_seams_match catch a build without build.py's wear hook? A region's manifest
says "tarmac" (built with #127's code) over (a) the worn roads.glb of the preview copy: must pass; (b) main's unworn
roads.glb, as a build without the hook would draw it: must fail.

usage: python -I hookcheck.py <pipeline dir> <worn build dir> <unworn build dir> <work dir> <region>"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]) / "tests"))
import regions  # noqa: E402

worn, unworn, work, rid = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5]
import test_ground  # noqa: E402

for label, src in (("worn", worn), ("unworn", unworn)):
    d = work / label / "regions" / rid
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for f in ("manifest.json", "roads.glb"):
        shutil.copy2(src / "regions" / rid / f, d / f)
    m = json.loads((d / "manifest.json").read_text())
    m.setdefault("textures", {})["tarmac"] = "procedural"
    (d / "manifest.json").write_text(json.dumps(m))
    regions.path = lambda r, base=work / label: base / "regions" / r
    regions.built = lambda r, base=work / label: (base / "regions" / r / "manifest.json").exists()
    try:
        test_ground.test_built_tarmac_is_worn_and_its_seams_match()
        print(label, "passed")
    except AssertionError as e:
        print(label, "FAILED:", str(e)[:80])
