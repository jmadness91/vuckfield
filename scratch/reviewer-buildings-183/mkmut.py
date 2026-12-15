"""A mutated copy of a copy's pipeline: usage python -I mkmut.py <src copy> <dst copy> <file under pipeline> <old> <new>
(old must occur exactly once; CRLF read as LF)."""
import shutil
import sys
from pathlib import Path

src, dst, rel, old, new = sys.argv[1:]
src, dst = Path(src), Path(dst)
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src / "pipeline", dst / "pipeline", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(src / "regions", dst / "regions")
shutil.copy2(src / "world.json", dst / "world.json")
p = dst / "pipeline" / rel
text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
old, new = old.replace("\\n", "\n"), new.replace("\\n", "\n")
assert text.count(old) == 1, (rel, text.count(old))
p.write_text(text.replace(old, new), encoding="utf-8")
print("mutated", p)
