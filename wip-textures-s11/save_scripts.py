"""Save scratch scripts on a pushed wip branch without touching the worktree: a commit on origin/main's tree plus the
files under <folder>/, made with a temporary index, pushed to origin/<branch>.

usage: python -I save_scripts.py <repo> <branch> <folder> <message file> <file> [file ...]"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

repo, branch, folder, msg = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
files = [Path(f).resolve() for f in sys.argv[5:]]


def git(*args, env=None, inp=None):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, env=env, input=inp)
    if r.returncode:
        sys.exit(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
    git("read-tree", "origin/main", env=env)
    names = set()
    for f in files:
        name = f.name
        if name in names:
            sys.exit(f"two files named {name}")
        names.add(name)
        blob = git("hash-object", "-w", str(f))
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{folder}/{name}", env=env)
    tree = git("write-tree", env=env)
    commit = git("commit-tree", tree, "-p", "origin/main", "-F", msg)
    git("push", "-q", "origin", f"{commit}:refs/heads/{branch}")
    print(branch, commit, len(files), "files")
