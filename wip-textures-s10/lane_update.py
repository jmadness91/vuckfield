"""Replace the lane file's Now / Done / Next sections (up to the next "## " after Next) with lane_now.md, and its
"Last updated" line. Prints what it replaced.

usage: python -I lane_update.py <lane file>"""
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
new = (Path(__file__).parent / "lane_now.md").read_text(encoding="utf-8").rstrip("\n") + "\n\n"
start = t.index("## Now\n")
nxt = t.index("## Next\n")
end = t.index("\n## ", nxt + 1) + 1
t = t[:start] + new + t[end:]
t, n = re.subn(r"^Last updated: .*$", "Last updated: 2026-12-11 (session 10)", t, count=1, flags=re.M)
assert n == 1
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("replaced", end - start, "chars")
