"""Fill d106.md's MEASURES line, and put the entry in decisions.md in place of the D106.1 block there (this branch's own,
not yet pushed: the skill's rule 7 lets an unpushed entry be rewritten).

usage: python -I fill106.py <d106.md> <decisions.md>"""
import sys
from pathlib import Path

MEASURES = """- party walls of two touching houses with the same tiles, read every 0.25 m where their roofs meet within 1 cm (the
  reviewer's `rev106m.py`, its walls as #96 counts them), median within a tenth of a course: in one plane (normals
  within 0.1 degree, 868 walls) 65.4 % -> 99.5 %, within a quarter 92.5 % -> 100 %, 296 better and none worse; within
  1 degree (930) 63.4 % -> 97.2 %, the 900 on a shared ridge 64.3 % -> 99.4 %. Three walls got worse: each has a
  house whose other neighbour shares its ridge, so it now counts from that ridge.
- the 4 one-plane walls left over a tenth: three shared walls whose roofs stand 5 to 7 mm apart at the wall (#96's
  geometry), and one pair #96 did not share.
- eave length on a whole course (within 0.05): roofs not on a shared ridge, 105,089 m, 74.7 % -> 74.6 % (as before);
  houses on a shared ridge, 18,212 m, 53.7 % -> 11.9 %.
- the lean-tos of a free gable now meet course for course at their ridge: edges between two wings of one pitch within
  a tenth of a course 28.8 % -> 93.8 % (1,131 edges)."""

d = Path(sys.argv[1]).read_text(encoding="utf-8")
assert d.count("- MEASURES\n") == 1
d = d.replace("- MEASURES\n", MEASURES + "\n")
p = Path(sys.argv[2])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
start = t.index("## D106.1:")
end = t.find("\n## ", start + 5)
end = len(t) if end < 0 else end + 1
t = t[:start] + d.rstrip("\n") + "\n" + t[end:]
assert t.count("## D106.1:") == 1
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("D106.1 rewritten")
