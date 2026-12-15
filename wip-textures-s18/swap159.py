"""Replace the #159 bare-set test in test_ground.py with rv159c's version (test159_new.txt). Args: test file, new text."""
import re
import sys
from pathlib import Path

path, new = Path(sys.argv[1]), Path(sys.argv[2]).read_text(encoding="utf-8")
raw = path.read_bytes()
crlf = b"\r\n" in raw
text = raw.decode("utf-8").replace("\r\n", "\n")
name = "def test_no_grass_on_what_is_drawn_and_grass_on_a_band_the_ground_is_only_shaped_for():"
start = text.index(name)
m = re.compile(r"\n(?=(def |@pytest|class |# ))").search(text, start + len(name))
end = m.start() + 1 if m else len(text)
# keep the blank lines between this test and the next
body = text[start:end].rstrip("\n")
gap = text[start + len(body):end]
out = text[:start] + new.rstrip("\n") + gap + text[end:]
assert out.count(name) == 1
path.write_bytes((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
print("replaced", len(body.splitlines()), "lines with", len(new.rstrip("\n").splitlines()), "crlf" if crlf else "lf")
