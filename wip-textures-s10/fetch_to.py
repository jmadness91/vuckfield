"""Run tools/fetch_textures.py with photos.TEXTURES_DIR pointed at <dir> (a scratch folder, not data/cache/textures):
the pinned sets fetched and checked there, with their SOURCE.json, ready to be copied into the cache in a push turn.

usage: python -I fetch_to.py <repo> <dir> [fetch_textures args]"""
import runpy
import sys
from pathlib import Path

repo, out = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(repo / "pipeline"))
from vuckfield import photos  # noqa: E402

out.mkdir(parents=True, exist_ok=True)
photos.TEXTURES_DIR = out
sys.argv = [str(repo / "pipeline" / "tools" / "fetch_textures.py"), *sys.argv[3:]]
runpy.run_path(sys.argv[0], run_name="__main__")
