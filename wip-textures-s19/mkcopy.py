"""Make (or remake) an archive copy of the textures worktree at <commit> in <copy dir> whose data/cache is its own
folder: a junction to each entry of the shared cache but textures, and textures/ its own folder with a junction to
each shared set plus a real copy of each extra set folder given (so a set not yet in the shared cache is read only
here, and nothing in the shared cache changes). Each region's alignment.json and build/textures are copied from the
worktree's build.   python -I mkcopy.py <copy dir> <commit> [extra set folder]...
Remove a copy with `python -I mkcopy.py --remove <copy dir>`: junctions are removed with rmdir first, never followed."""
import os
import shutil
import subprocess
import sys
import tarfile
import io
from pathlib import Path

W = Path(r"C:\source\vuckfield-textures")
SHARED = Path(r"C:\source\vuckfield\data\cache")


def is_junction(p: Path) -> bool:
    try:
        return p.is_junction() or p.is_symlink()
    except OSError:
        return False


def unjunction(root: Path) -> None:
    """Remove every junction under root/data (not following them)."""
    data = root / "data"
    if not data.exists():
        return
    for dirpath, dirnames, _ in os.walk(data, topdown=True, followlinks=False):
        keep = []
        for d in dirnames:
            p = Path(dirpath) / d
            if is_junction(p):
                os.rmdir(p)  # removes the link only
            else:
                keep.append(d)
        dirnames[:] = keep


def remove(root: Path) -> None:
    unjunction(root)
    for dirpath, dirnames, _ in os.walk(root / "data", followlinks=False):
        for d in dirnames:
            assert not is_junction(Path(dirpath) / d), d
    shutil.rmtree(root)


if sys.argv[1] == "--remove":
    remove(Path(sys.argv[2]))
    print("removed", sys.argv[2])
    sys.exit(0)

root, commit, extras = Path(sys.argv[1]), sys.argv[2], [Path(p) for p in sys.argv[3:]]
if root.exists():
    remove(root)
root.mkdir(parents=True)
tar = subprocess.run(["git", "-C", str(W), "archive", commit, "pipeline", "regions", "world.json"],
                     check=True, capture_output=True).stdout
with tarfile.open(fileobj=io.BytesIO(tar)) as t:
    t.extractall(root, filter="data")
cache = root / "data" / "cache"
(cache / "textures").mkdir(parents=True)
for e in SHARED.iterdir():
    if e.name == "textures":
        continue
    subprocess.run(["cmd", "/c", "mklink", "/J", str(cache / e.name), str(e)], check=True, capture_output=True)
for s in (SHARED / "textures").iterdir():
    subprocess.run(["cmd", "/c", "mklink", "/J", str(cache / "textures" / s.name), str(s)], check=True,
                   capture_output=True)
for x in extras:
    assert not (cache / "textures" / x.name).exists(), x.name
    shutil.copytree(x, cache / "textures" / x.name)
for d in (W / "build" / "regions").iterdir():
    (root / "build" / "regions" / d.name).mkdir(parents=True)
    shutil.copy2(d / "alignment.json", root / "build" / "regions" / d.name / "alignment.json")
shutil.copytree(W / "build" / "textures", root / "build" / "textures")
print("made", root, "at", commit, "with", [x.name for x in extras])
