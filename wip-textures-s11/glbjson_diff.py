"""The JSON chunks of two glbs: the differing lines, and whether the binary chunks are the same bytes.

usage: python -I glbjson_diff.py <a.glb> <b.glb>"""
import difflib
import json
import struct
import sys


def chunks(path):
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    js = json.loads(raw[20:20 + n])
    rest = raw[20 + n:]
    return js, rest


a, ra = chunks(sys.argv[1])
b, rb = chunks(sys.argv[2])
print("binary chunks equal:", ra == rb, len(ra), len(rb))
la = json.dumps(a, indent=1, sort_keys=True).splitlines()
lb = json.dumps(b, indent=1, sort_keys=True).splitlines()
for line in list(difflib.unified_diff(la, lb, lineterm="", n=2))[:60]:
    print(line)
