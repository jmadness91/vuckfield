"""Commit the session's scratch scripts under wip-textures-s18/ on top of origin/main, without touching the worktree,
and push them to wip/textures-s18-scripts. Args: repo, scratch folder."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

repo, scratch = Path(sys.argv[1]), Path(sys.argv[2])
keep = sorted([p for p in scratch.iterdir() if p.is_file() and p.suffix in {".py", ".sh"}]
              + [scratch / n for n in ("d159_2.md", "d171.md", "test159_new.txt", "brief_rv171.md", "c172.md",
                                       "c174_split.md", "issue_parkwood.md", "msg159d.txt")]
              + [scratch / "acg" / n for n in ("cands.json", "paving.json")])
keep = [p for p in keep if p.exists()]
fd, index = tempfile.mkstemp(prefix="s18idx")
os.close(fd)
os.remove(index)
env = {**os.environ, "GIT_INDEX_FILE": index}


def git(*args, inp=None):
    r = subprocess.run(["git", "-C", str(repo), *args], env=env, input=inp, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


git("read-tree", "origin/main")
for p in keep:
    sha = git("hash-object", "-w", str(p))
    rel = p.relative_to(scratch).as_posix()
    git("update-index", "--add", "--cacheinfo", f"100644,{sha},wip-textures-s18/{rel}")
tree = git("write-tree")
msg = ("WIP textures s18 scripts: #171 measures and previews, #159 (D159.2) test and mutation spec, #172 candidates\n\n"
       "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n")
commit = git("commit-tree", tree, "-p", "origin/main", "-F", "-", inp=msg)
git("push", "-q", "origin", f"{commit}:refs/heads/wip/textures-s18-scripts")
os.remove(index)
print(f"pushed {commit[:7]} with {len(keep)} files:", ", ".join(p.name for p in keep))
