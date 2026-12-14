"""Replace the D159.1 draft (decisions.md, from its heading to the next '## D' or the end; and its index line) with
d159.md.   python -I put_d159.py"""
import re
from pathlib import Path

W = Path(r"c:\source\vuckfield-textures\world-builder\memory")
new = (Path(__file__).parent / "d159.md").read_text(encoding="utf-8").rstrip("\n") + "\n"
assert "PLACEHOLDER" not in new, "fill the placeholders first"
dec = W / "decisions.md"
text = dec.read_text(encoding="utf-8")
start = text.index("## D159.1:")
m = re.compile(r"^## D", re.M).search(text, start + 5)
end = m.start() if m else len(text)
tail = text[end:]
text = text[:start] + new + ("\n" + tail if tail else "")
dec.write_text(text, encoding="utf-8", newline="\n")
title = new.splitlines()[0].removeprefix("## D159.1: ")
idx = W / "decisions-index.md"
lines = idx.read_text(encoding="utf-8").splitlines()
k = [i for i, l in enumerate(lines) if l.startswith("- **D159.1**")]
assert len(k) == 1
lines[k[0]] = f"- **D159.1** 2026-12-14: {title}"
idx.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("D159.1 replaced;", title)
