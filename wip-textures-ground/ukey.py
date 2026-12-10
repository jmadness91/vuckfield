"""Bytes after each occurrence of a key in a binary file. usage: python -I ukey.py <key substring> <file> [n]"""
import sys

key, path = sys.argv[1].encode(), sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 80
data = open(path, "rb").read()
i = data.find(key)
while i >= 0:
    print(repr(data[i:i + len(key) + n]))
    i = data.find(key, i + 1)
