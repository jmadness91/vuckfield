"""Commit this folder's small text files (scripts, drafts, briefs; not images, copies or logs over 200 kB) to a wip
branch as wip-textures-s19/<name>, on origin/main, through a temporary index: no checkout, the worktree untouched.
Pushes it.   python -I savescripts.py <branch>"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

W = r"C:\source\vuckfield-textures"
HERE = Path(__file__).resolve().parent
branch = sys.argv[1]
keep = [p for p in sorted(HERE.iterdir()) if p.is_file() and p.suffix in (".py", ".sh", ".md", ".txt")
        and p.stat().st_size < 200_000]


def git(*a, env=None, inp=None):
    r = subprocess.run(["git", "-C", W, *a], capture_output=True, text=True, env=env, input=inp)
    if r.returncode:
        raise SystemExit(f"git {a}: {r.stderr}")
    return r.stdout.strip()


with tempfile.TemporaryDirectory() as t:
    env = dict(os.environ, GIT_INDEX_FILE=str(Path(t) / "index"))
    git("read-tree", "origin/main", env=env)
    for p in keep:
        sha = git("hash-object", "-w", str(p))
        git("update-index", "--add", "--cacheinfo", f"100644,{sha},wip-textures-s19/{p.name}", env=env)
    tree = git("write-tree", env=env)
commit = git("commit-tree", tree, "-p", "origin/main", "-m", "WIP textures s19 scratch scripts and drafts")
git("push", "-q", "origin", f"{commit}:refs/heads/{branch}")
print(branch, commit, len(keep), "files")
