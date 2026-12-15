"""Remove session 19's archive copies: unlink every junction first (never follow it), then delete."""
import os
import shutil
import stat
import subprocess
import sys

ROOT = r"C:\Users\jnutk\AppData\Local\Temp\claude\s\328368272640\scratchpad\textures-s19"
NAMES = ["pv", "pv172", "pvC", "var1", "var2"]


def junctions(path):
    out = subprocess.run(["cmd", "/c", "dir", "/AL", "/S", "/B", path], capture_output=True, text=True)
    return [l.strip() for l in out.stdout.splitlines() if l.strip()]


def is_link(p):
    st = os.lstat(p)
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


for name in NAMES:
    top = os.path.join(ROOT, name)
    if not os.path.isdir(top):
        print("absent", top)
        continue
    for j in junctions(top):
        if not is_link(j):
            sys.exit(f"not a reparse point, refusing: {j}")
        os.rmdir(j)  # removes the link only
        print("unlinked", j)
    left = junctions(top)
    if left:
        sys.exit(f"junctions left in {top}: {left[:3]}")

    def onerr(func, p, exc):
        if is_link(p):
            sys.exit(f"reparse point met during delete: {p}")
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(top, onerror=onerr)
    print("deleted", top)
