"""Commit the s14 look-first tools under wip-textures-s14/ on origin/main's tree, through a temporary index (no
checkout, no stash), and push it as wip/textures-158-scripts.

    python -I save_scripts.py
"""
import os
import subprocess
import tempfile
from pathlib import Path

REPO = r"c:\source\vuckfield-textures"
HERE = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s14")
FILES = ["crownview.py", "sheet.py", "compose.py", "cvall.sh", "opacity.py", "save_scripts.py"]
MSG = """WIP #158: look-first tools for the broadleaf cards (textures, session 14)

crownview.py: a CPU ray-caster of single crowns (trilinear mips, alpha cut at 0.5, sun shadows through the crown) at
the pixel size of a 1920 px, 90 degree view; sheet.py: each LEAVES card and its mips cut at 0.5, with measures;
opacity.py: opaque crown pixels against main; cvall.sh and compose.py: render and pair main, s13 and the branch.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
"""


def git(*args, env=None, data=None):
    r = subprocess.run(["git", "-C", REPO, *args], env=env, input=data, capture_output=True, check=True)
    return r.stdout.decode().strip()


with tempfile.TemporaryDirectory() as d:
    env = dict(os.environ, GIT_INDEX_FILE=str(Path(d) / "index"))
    git("read-tree", "origin/main", env=env)
    for f in FILES:
        blob = git("hash-object", "-w", str(HERE / f))
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},wip-textures-s14/{f}", env=env)
    tree = git("write-tree", env=env)
    commit = git("commit-tree", tree, "-p", "origin/main", "-F", "-", data=MSG.encode())
    git("push", "-q", "origin", f"{commit}:refs/heads/wip/textures-158-scripts")
    print("pushed", commit, "as wip/textures-158-scripts")
