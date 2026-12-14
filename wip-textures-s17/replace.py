"""Replace `old` with `new` exactly once in a file (CRLF read as LF).   python -I replace.py <file> <old> <new>"""
import sys
from pathlib import Path

path, old, new = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
text = path.read_bytes().decode().replace("\r\n", "\n")
if text.count(old) != 1:
    sys.exit(f"{path}: {old!r} found {text.count(old)} times")
path.write_text(text.replace(old, new), newline="\n")
print("replaced in", path)
