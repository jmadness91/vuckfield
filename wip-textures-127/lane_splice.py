"""Replace the lane file's Now / Done / Next sections (from '## Now' up to '## Known, not fixed') with a new block, and
its 'Last updated' line.

usage: python -I lane_splice.py <lane file> <block file> <last updated text>"""
import sys
from pathlib import Path

lane, block, updated = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
text = lane.read_text(encoding="utf-8")
new = block.read_text(encoding="utf-8").rstrip("\n") + "\n\n"
start, end = text.index("## Now\n"), text.index("## Known, not fixed\n")
text = text[:start] + new + text[end:]
lines = text.split("\n")
lines = [f"Last updated: {updated}" if line.startswith("Last updated:") else line for line in lines]
lane.write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(len(lines), "lines")
