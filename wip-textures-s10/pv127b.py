"""Preview build from a `git archive` copy (#127 step 2), so the worktree stays free to edit and rebase: the copy's
pipeline builds <regions> into <out>/regions, reading the copy's data/cache (a junction to the shared cache), the
photo sets from <sets> (never data/cache/textures), neighbours' alignments from <worktree>/build/regions (read only),
maps kept in <out>/textures.

usage: python -I pv127b.py <copy> <worktree> <sets> <out> <region> [<region> ...]"""
import json
import shutil
import sys
import time
from pathlib import Path

copy, tree, sets, out = (Path(a) for a in sys.argv[1:5])
ids = sys.argv[5:]
sys.path.insert(0, str(copy / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import photos, region, textures  # noqa: E402
from vuckfield.build import build  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((copy / "pipeline").resolve()), vuckfield.__file__
region.BUILD_DIR = tree / "build" / "regions"
photos.TEXTURES_DIR = sets
photos.clear_caches()
textures.clear_caches()
textures.DISK_CACHE = out / "textures"
for n in ("footway", "paving", "path", "kerb"):
    assert textures.is_photo(n), n
(out / "regions").mkdir(parents=True, exist_ok=True)
if not (out / "world").exists():
    shutil.copytree(tree / "build" / "world", out / "world")
for rid in ids:
    t = time.time()
    m = build(rid, out_dir=out / "regions" / rid)
    print(rid, f"{time.time() - t:.0f} s", json.dumps(m["counts"].get("paved_m2")), flush=True)
