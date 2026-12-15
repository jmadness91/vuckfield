"""Replace D157.6 (the last entry of decisions.md) with the draft. usage: put_d1576.py <decisions.md> <draft.md>"""
import sys
from pathlib import Path

path, draft = Path(sys.argv[1]), Path(sys.argv[2])
text = path.read_text(encoding="utf-8")
head = "## D157.6: "
i = text.index(head)
assert text.count(head) == 1 and "\n## " not in text[i + 1:], "D157.6 is not the last entry"
new = draft.read_text(encoding="utf-8").rstrip("\n") + "\n"
path.write_text(text[:i] + new, encoding="utf-8", newline="\n")
print("replaced", len(text) - i, "chars with", len(new))
