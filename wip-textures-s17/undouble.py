"""Drop the first draft's D159.1 heading and date line that a rebase's union merge left above the new entry, and its
index line; keep a blank line before the entry.   python -I undouble.py"""
from pathlib import Path

W = Path(r"c:\source\vuckfield-textures\world-builder\memory")
OLD = "## D159.1: The terrain carries the grass as TEXCOORD_1, u its density and v its length, from the ground's covers; none within 1 m of anything drawn over the ground"
dec = W / "decisions.md"
lines = dec.read_text(encoding="utf-8").splitlines()
i = lines.index(OLD)
assert lines[i + 1].startswith("2026-12-14. #159, textures' half: unreal's") and lines[i + 2].startswith("## D159.1:")
del lines[i:i + 2]
if lines[i - 1].strip():
    lines.insert(i, "")
dec.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
idx = W / "decisions-index.md"
il = idx.read_text(encoding="utf-8").splitlines()
old = "- **D159.1** 2026-12-14: " + OLD.removeprefix("## D159.1: ")
assert il.count(old) == 1
il.remove(old)
idx.write_text("\n".join(il) + "\n", encoding="utf-8", newline="\n")
print("undoubled")
