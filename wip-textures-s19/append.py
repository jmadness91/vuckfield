"""Append a decision draft to decisions.md, with one blank line before it, in the file's own line endings.
   python -I append.py <decisions.md> <draft.md>"""
import sys
from pathlib import Path

target, draft = Path(sys.argv[1]), Path(sys.argv[2])
raw = target.read_bytes().decode("utf-8")
eol = "\r\n" if "\r\n" in raw else "\n"
text = raw.replace("\r\n", "\n")
add = draft.read_bytes().decode("utf-8").replace("\r\n", "\n").strip("\n") + "\n"
if add.splitlines()[0] in text:
    raise SystemExit("already there: " + add.splitlines()[0])
out = text.rstrip("\n") + "\n\n" + add
target.write_bytes(out.replace("\n", eol).encode("utf-8"))
print("appended", add.splitlines()[0], "eol", repr(eol))
