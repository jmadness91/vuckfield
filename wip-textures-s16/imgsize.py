"""Print each image's name, type and bytes in a glb.  python -I imgsize.py <glb>..."""
import json
import struct
import sys

for p in sys.argv[1:]:
    data = open(p, "rb").read()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    for im in doc.get("images", []):
        print(p, im.get("name"), im["mimeType"], doc["bufferViews"][im["bufferView"]]["byteLength"])
