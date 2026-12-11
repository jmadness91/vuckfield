"""Preview build (#127 step 2, before the push turn): build regions with the worktree's pipeline into a scratch build
root, the photo sets read from a scratch folder (every set in data/cache/textures, copied, plus the new ones from
<cand>), NOT data/cache/textures (a file there makes every region of every worktree stale). Maps are kept in the
scratch root's textures/, not build/textures. Neighbours' alignments are read from the worktree's build/ (read only).

usage: python -I pv127_build.py <repo> <cand dir> <scratch root> <region> [<region> ...]"""
import json
import shutil
import sys
import time
from pathlib import Path

root, cand, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ids = sys.argv[4:]
sys.path.insert(0, str(root / "pipeline"))
import vuckfield  # noqa: E402
from vuckfield import photos, region, textures  # noqa: E402
from vuckfield.build import build  # noqa: E402

assert Path(vuckfield.__file__).resolve().is_relative_to((root / "pipeline").resolve()), vuckfield.__file__
tex = out / "photo_sets"
if not tex.exists():
    tex.mkdir(parents=True)
    for d in (root / "data" / "cache" / "textures").iterdir():
        if d.is_dir():
            shutil.copytree(d, tex / d.name)
    for name in ("ambientcg-Asphalt031", "polyhaven-concrete_pavement_02", "polyhaven-gravel_ground_01"):
        shutil.copytree(cand / name, tex / name)
photos.TEXTURES_DIR = tex
photos.clear_caches()
textures.clear_caches()
textures.DISK_CACHE = out / "textures"
for n in ("footway", "paving", "path", "kerb"):
    assert textures.is_photo(n), n
(out / "regions").mkdir(parents=True, exist_ok=True)
if not (out / "world").exists():
    shutil.copytree(root / "build" / "world", out / "world")
for rid in ids:
    t = time.time()
    m = build(rid, out_dir=out / "regions" / rid)
    print(rid, f"{time.time() - t:.0f} s", json.dumps(m["counts"].get("paved_m2")), flush=True)
