"""Commit the s16 tools under wip-textures-s16/ on origin/main's tree, through a temporary index (no checkout, no
stash), and push it as wip/textures-s16-scripts.

    python -I save_scripts.py
"""
import os
import subprocess
import tempfile
from pathlib import Path

REPO = r"c:\source\vuckfield-textures"
HERE = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad\textures-s16")
FILES = ["ripples.py", "prev156.py", "variants.sh", "strip.py", "smoke.py", "measure_map.py", "measure_band.py",
         "imgsize.py", "pv156.sh", "pvtest.sh", "whichvf.py", "mut_a.py", "mut_b.py", "mut_e.py", "save_scripts.py",
         "docgate.sh", "lanecommit.sh", "look159.py", "measure159.py", "seam159.py",
         "cmp159.py", "builtmut159.py", "mut_g.py", "which159.py", "tags159.py", "smoke159.py"]
MSG = """WIP tools of textures session 16 (#156 step 3)

ripples.py: ripple normal-map variants (band, power, rms) with a lit 2x2 tiling; prev156.py: re-texture a built
water.glb with a map and world-phase UVs, no rebuild (writes the glb's own UVs: v south as stored); variants.sh:
render each variant on town-centre's river cameras, paired with main; strip.py: stack one view's crops;
measure_map.py / measure_band.py: the map tests' measures (curl in the ripple band, band ends over the rounding
noise, the slope spectrum's power law); pv156.sh: a preview build from a git archive (data/cache junction, the
worktree's alignment.json files); pvtest.sh: pytest inside that copy; mut_a/b/e.py: the mutation specs;
lanecommit.sh + docgate.sh: land the lane file alone on main while the lane branch holds pipeline WIP, gated in a copy;
#159: look159.py (the grass channel as maps from above), measure159.py (grass under drawn triangles), seam159.py,
cmp159.py (a build against the baseline, accessor by accessor), builtmut159.py (breaks a built copy: can the built
tests fail?), mut_g.py, which159.py (OSM areas under a map pixel), tags159.py (land use read as countryside).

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
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},wip-textures-s16/{f}", env=env)
    tree = git("write-tree", env=env)
    commit = git("commit-tree", tree, "-p", "origin/wip/textures-s16-scripts", "-F", "-", data=MSG.encode())
    git("push", "-q", "origin", f"{commit}:refs/heads/wip/textures-s16-scripts")
    print("pushed", commit, "as wip/textures-s16-scripts")
