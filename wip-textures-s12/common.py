"""Shared setup: put a chosen vuckfield copy on sys.path, point its data paths at the textures worktree."""
import os, sys
from pathlib import Path
TEX = Path(r"c:\source\vuckfield-textures")
def use(code_dir):
    os.environ.setdefault("VUCKFIELD_PHOTOS", "0")
    sys.path.insert(0, str(Path(code_dir)))
    import vuckfield.region as R
    assert Path(R.__file__).resolve().is_relative_to(Path(code_dir).resolve()), R.__file__
    R.REPO_ROOT = TEX
    R.REGIONS_DIR = TEX / "regions"
    R.CACHE_DIR = TEX / "data" / "cache"
    R.BUILD_DIR = TEX / "build" / "regions"
    return R
