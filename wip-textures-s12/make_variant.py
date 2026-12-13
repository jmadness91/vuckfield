"""Reviewer #100: a copy of the change's pipeline/vuckfield with one text replaced (a design variant to measure).
usage: python -I make_variant.py <src root> <dst root> <old> <new>"""
import shutil
import sys
from pathlib import Path

src, dst, old, new = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
shutil.copytree(src / "pipeline" / "vuckfield", dst / "pipeline" / "vuckfield",
                ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
f = dst / "pipeline" / "vuckfield" / "roofs.py"
text = f.read_text(encoding="utf-8")
assert text.count(old) == 1, text.count(old)
f.write_text(text.replace(old, new), encoding="utf-8")
print("variant at", dst)
