"""Crop the top-left of an image to a square of n px and save it resized to 768.   python -I crop.py <in> <out> <n>"""
import sys

from PIL import Image

im = Image.open(sys.argv[1]).convert("RGB")
n = int(sys.argv[3])
print(im.size)
im.crop((0, 0, n, n)).resize((768, 768)).save(sys.argv[2])
