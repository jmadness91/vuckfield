"""Compare a copy's files with a git commit's, ignoring CRLF vs LF. Usage: cmp_tree.py <repo> <sha> <copy> <paths...>"""
import subprocess
import sys
from pathlib import Path

repo, sha, copy, *paths = sys.argv[1:]
names = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", sha, "--", *paths],
                       capture_output=True, text=True, check=True).stdout.split()
bad = 0
for n in names:
    want = subprocess.run(["git", "-C", repo, "show", f"{sha}:{n}"], capture_output=True, check=True).stdout
    p = Path(copy) / n
    if not p.exists():
        print("MISSING", n)
        bad += 1
        continue
    got = p.read_bytes()
    if want.replace(b"\r\n", b"\n") != got.replace(b"\r\n", b"\n"):
        print("DIFF", n)
        bad += 1
print(f"files {len(names)} differ {bad}")
