"""Printable ASCII runs (>= 5 chars) in binary files that match a regex. usage: python -I ustrings.py <regex> <file>..."""
import re
import sys

pat = re.compile(sys.argv[1], re.I)
for path in sys.argv[2:]:
    data = open(path, "rb").read()
    found = sorted({m.group().decode("ascii") for m in re.finditer(rb"[\x20-\x7e]{5,}", data) if pat.search(m.group().decode("ascii"))})
    print("==", path.split("/")[-1], len(found))
    for s in found[:80]:
        print("  ", s[:120])
