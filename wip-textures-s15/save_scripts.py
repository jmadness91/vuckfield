"""Commit the s15 tools and #156 drafts under wip-textures-s15/ on origin/main's tree, through a temporary index (no
checkout, no stash), and push it as wip/textures-s15-scripts.

    python -I save_scripts.py
"""
import os
import subprocess
import tempfile
from pathlib import Path

REPO = r"c:\source\vuckfield-textures"
HERE = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s15")
FILES = ["i156-draft.py", "water_n.py", "crownview.py", "sheet.py", "fill.py", "opacity.py", "compose.py",
         "variants.sh", "cvall.sh", "prev.sh", "prev158.py", "m9.py", "means.py", "solve_needles.py", "fakestats.py",
         "save_scripts.py"]
MSG = """WIP #156 drafts and #158 tools (textures, session 15)

i156-draft.py: the planned textures.py additions for T_water_N (WATER_TILE_M 4 m, NORMAL_ONLY, _ripples: an FFT
ripple height field, exactly periodic, OpenGL normals); water_n.py: the prototype that writes the map and a lit 2x2
preview. #158: crownview.py (VARIANT env overrides), fill.py (opaque share inside each crown's outline), prev.sh +
prev158.py (preview build and render_glb of 158-leaf-cards.json's cameras), m9.py (cost over every tree),
solve_needles.py (NEEDLE_COLOUR by bisection), fakestats.py (the card test's measures, fake vs real sets).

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
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},wip-textures-s15/{f}", env=env)
    tree = git("write-tree", env=env)
    commit = git("commit-tree", tree, "-p", "origin/main", "-F", "-", data=MSG.encode())
    git("push", "-q", "origin", f"{commit}:refs/heads/wip/textures-s15-scripts")
    print("pushed", commit, "as wip/textures-s15-scripts")
