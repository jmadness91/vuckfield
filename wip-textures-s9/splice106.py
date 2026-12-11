"""Splice new106tests.py in front of test_roof_covers.py's tests from test_courses_meet_at_a_hip on.

usage: python -I splice106.py <new head .py> <tests/test_roof_covers.py>"""
import sys
from pathlib import Path

head = Path(sys.argv[1]).read_text(encoding="utf-8")
p = Path(sys.argv[2])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
mark = "\n\ndef test_courses_meet_at_a_hip():"
assert t.count(mark) == 1
out = head.rstrip("\n") + "\n" + mark + t.split(mark, 1)[1]
head = head.replace("\r\n", "\n")
p.write_bytes(out.replace("\n", "\r\n").encode() if crlf else out.encode())
print("spliced", len(out.splitlines()), "lines")
