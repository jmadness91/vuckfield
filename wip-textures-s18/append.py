"""Append a text file to another, in the target's line endings, with exactly one blank line between.
    python -I append.py <target> <text file>"""
import sys
from pathlib import Path

target = Path(sys.argv[1])
body = target.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in body else "\n"
add = Path(sys.argv[2]).read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n")
out = body.rstrip("\r\n") + nl + nl + add.replace("\n", nl) + nl
target.write_bytes(out.encode("utf-8"))
print("appended", len(add), "chars")
