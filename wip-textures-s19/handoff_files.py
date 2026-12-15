"""Write the lane file and insert this session's lessons at the end of lessons.md's Textures section, CRLF kept.
   python -I handoff_files.py <checkout> <lane_draft.md> <lessons19.md>"""
import sys
from pathlib import Path

root, lane_draft, lessons = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])


def read(p):
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), ("\r\n" if "\r\n" in raw else "\n")


lane = root / "world-builder" / "lanes" / "textures.md"
_, eol = read(lane)
text = lane_draft.read_bytes().decode("utf-8").replace("\r\n", "\n").strip("\n") + "\n"
lane.write_bytes(text.replace("\n", eol).encode("utf-8"))
print("lane file", len(text.splitlines()), "lines")

target = root / "world-builder" / "memory" / "lessons.md"
body, eol = read(target)
add = lessons.read_bytes().decode("utf-8").replace("\r\n", "\n").strip("\n")
first = add.splitlines()[0]
if first in body:
    raise SystemExit("already there: " + first)
mark = "\n## Unreal\n"
i = body.index(mark)
head = body[:i].rstrip("\n")
assert body.index("\n## Textures\n") < i
out = head + "\n" + add + "\n\n" + body[i + 1:]
target.write_bytes(out.replace("\n", eol).encode("utf-8"))
print("lessons inserted:", len(add.splitlines()), "lines before ## Unreal")
